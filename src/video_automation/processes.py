"""Run cancellable subprocesses while streaming progress and preserving logs."""
import json
from pathlib import Path
import subprocess
from threading import Event, Lock, Thread
import time

from .ffmpeg_service import CREATE_NO_WINDOW


class Cancelled(Exception):
    pass


class RenderProcess:
    def __init__(self):
        self.event = Event()
        self.lock = Lock()
        self.processes = set()

    def check(self):
        if self.event.is_set():
            raise Cancelled("Rendering canceled.")

    def cancel(self):
        with self.lock:
            self.event.set()
            processes = tuple(self.processes)
        for process in processes:
            Thread(target=self._terminate, args=(process,), daemon=True).start()

    @staticmethod
    def _terminate(process):
        if process.poll() is not None:
            return
        if CREATE_NO_WINDOW:
            try:
                subprocess.run(
                    ["taskkill", "/T", "/F", "/PID", str(process.pid)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=CREATE_NO_WINDOW, timeout=5,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
        if process.poll() is None:
            process.kill()

    def run(self, command, log: Path, stage, progress=None, timeout=None):
        command = [str(arg) for arg in command]
        output = []
        cutoff = None if timeout is None else time.monotonic() + timeout
        with log.open("ab") as errors:
            errors.write(("\n" + stage + "\n" + json.dumps(command, ensure_ascii=False) + "\n").encode("utf-8"))
            errors.flush()
            start_offset = errors.tell()
            with self.lock:
                self.check()
                process = subprocess.Popen(
                    command, stdout=subprocess.PIPE, stderr=errors, stdin=subprocess.DEVNULL,
                    creationflags=CREATE_NO_WINDOW, encoding="utf-8", errors="replace",
                )
                self.processes.add(process)
            try:
                if progress is None:
                    stdout, _ = process.communicate(timeout=timeout)
                    output.append(stdout)
                else:
                    with process.stdout:
                        for line in process.stdout:
                            if cutoff is not None and time.monotonic() >= cutoff:
                                raise subprocess.TimeoutExpired(command, timeout)
                            key, _, value = line.strip().partition("=")
                            if key in {"frame", "out_time_us"} and value.lstrip("-").isdigit():
                                progress(key, int(value))
                    process.wait()
            except BaseException:
                if process.poll() is None:
                    process.kill()
                process.communicate() if progress is None else process.wait()
                raise
            finally:
                with self.lock:
                    self.processes.discard(process)
        self.check()
        if process.returncode:
            with log.open("rb") as errors:
                errors.seek(max(start_offset, log.stat().st_size - 8192))
                message = errors.read().decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"{stage}: {message or f'FFmpeg exited with code {process.returncode}'}")
        return "".join(output)

    def probe(self, tool, path, entries, log, stream=None, count=False):
        command = [tool, "-v", "error", "-show_entries", entries, "-of", "json"]
        if stream:
            command.extend(("-select_streams", stream))
        if count:
            command.append("-count_packets")
        return json.loads(self.run([*command, "-i", path], log, f"Probing {path.name}",
                                   timeout=None if count else 30))
