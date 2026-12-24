"""Two-video render queue that reports progress to Qt."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
import time
from uuid import uuid4

from PySide6.QtCore import QThread, Signal

from .ffmpeg_service import find_tools
from .language import tr
from .file_ops import move_used
from .processes import Cancelled, RenderProcess
from .render_pipeline import encoder_args, render_job


@dataclass(frozen=True)
class JobReport:
    index: int
    name: str
    status: str
    elapsed: float
    log: Path
    output: Path | None = None
    duration: float = 0.0
    effects: str = ""
    error: str = ""
    warnings: tuple[str, ...] = ()


def prepare_folders(output, used_audio, used_images, jobs):
    source_dirs = {file.parent.resolve() for _, job in jobs for file in (*job.audio, *job.images)}
    if any(path.resolve() in source_dirs for path in (used_audio, used_images)):
        raise ValueError("Used-file folders must differ from source folders.")
    if output.resolve() in {used_audio.resolve(), used_images.resolve()}:
        raise ValueError("The output folder must differ from the used-file folders.")
    for folder in {output, used_audio, used_images}:
        folder.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=folder, prefix=".va-write-"):
            pass
    logs = output / "logs"
    logs.mkdir(exist_ok=True)
    return logs


class RenderWorker(QThread):
    progress_changed = Signal(int, int, str)
    job_finished = Signal(object)
    batch_finished = Signal(list, str)

    def __init__(self, jobs, settings, library, parent=None):
        super().__init__(parent)
        self.jobs = tuple(jobs)
        self.settings = settings
        self.library = library
        self.runner = RenderProcess()

    def cancel(self):
        self.runner.cancel()

    def run(self):
        reports = []
        try:
            self.runner.check()
            if not all((self.settings.output, self.settings.used_audio, self.settings.used_images)):
                raise ValueError("Choose an output folder and folders for used audio and images.")
            encoder_args(self.settings.encoder, self.settings.crf, self.settings.bitrate)
            tools = find_tools(self.settings.ffmpeg_dir)
            output = Path(self.settings.output)
            used_audio = Path(self.settings.used_audio)
            used_images = Path(self.settings.used_images)
            logs = prepare_folders(output, used_audio, used_images, self.jobs)
            batch = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:8]
            self.video_workers = min(2, max(1, len(self.jobs)))

            def execute(position, index, job):
                if not self.runner.event.is_set():
                    log = logs / f"{batch}-{position:03}.log"
                    return self.run_job(index, job, output, used_audio, used_images, log, tools)

            with ThreadPoolExecutor(max_workers=self.video_workers) as pool:
                futures = [pool.submit(execute, pos, i, job)
                           for pos, (i, job) in enumerate(self.jobs, 1)]
                for future in as_completed(futures):
                    report = future.result()
                    if report is not None:
                        reports.append(report)
                        self.job_finished.emit(report)
            # An opener may be a secondary track in another video.
            jobs = dict(self.jobs)
            completed = {r.index for r in reports if r.status == "Completed"}
            pending = {path for i, job in self.jobs
                       if i not in completed
                       for path in job.audio}
            pending.update(getattr(self, "reserved_audio", ()))
            for report in reports:
                job = jobs[report.index]
                if job.automatic and report.status == "Completed" and job.audio[0] not in pending:
                    move_used(job.audio[0], used_audio)
        except Cancelled:
            pass
        except Exception as error:
            self.batch_finished.emit(reports, str(error))
            return
        self.batch_finished.emit(reports, "")

    def run_job(self, index, job, output, used_audio, used_images, log, tools):
        start = time.perf_counter()
        label = ""
        warnings = []

        def progress(value, stage):
            elapsed = time.perf_counter() - start
            eta = f" · {tr('about')} {max(0, round(elapsed * (100 / value - 1)))} {tr('s remaining')}" if 3 < value < 99 else ""
            self.progress_changed.emit(index, round(value), tr(stage) + eta)

        try:
            self.progress_changed.emit(index, 0, tr("Checking inputs"))
            with log.open("w", encoding="utf-8") as journal:
                print(f"Video: {job.name}", file=journal)
                motion, layers, label = self.library.select(job)
                print(label, file=journal)
            result = render_job(
                job, output, tools, self.runner, log, layers=layers, motion=motion,
                encoder=self.settings.encoder, crf=self.settings.crf, bitrate=self.settings.bitrate,
                progress=progress, resolution=self.settings.resolution, video_workers=self.video_workers,
            )
        except Cancelled:
            return JobReport(index, job.name, "Canceled", time.perf_counter() - start, log, effects=label)
        except Exception as error:
            with log.open("a", encoding="utf-8") as journal:
                print(f"Error: {error}", file=journal)
            return JobReport(index, job.name, "Failed", time.perf_counter() - start, log,
                             effects=label, error=str(error))

        # A published output is valid. Finish this job's bookkeeping if the rest of the batch stops.
        warnings.extend(result.warnings)
        for files, destination in ((() if job.automatic else job.audio, used_audio), (job.images, used_images)):
            for path in files:
                try:
                    move_used(path, destination)
                except (OSError, ValueError) as error:
                    warnings.append(f"Could not move {path.name}: {error}")
        with log.open("a", encoding="utf-8") as journal:
            print(f"Output: {result.output}", file=journal)
            print(f"{result.frames} frames, {result.duration:.3f} seconds of audio", file=journal)
            for stage, seconds in result.timings.items():
                print(f"{stage}: {seconds:.3f} s", file=journal)
            for warning in warnings:
                print(warning, file=journal)
        return JobReport(index, job.name, "Completed", time.perf_counter() - start, log,
                         result.output, result.duration, label, warnings=tuple(warnings))
