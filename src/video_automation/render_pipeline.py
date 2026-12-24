"""Render a short cycle per image, then mux the full video without re-encoding."""
import argparse
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from dataclasses import dataclass
from fractions import Fraction
from math import ceil
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
import time

from .audio import inspect_audio, prepare_audio
from .ffmpeg_service import find_tools
from .file_ops import publish, write_concat
from .jobs import VideoJob
from .processes import RenderProcess
from .render_plan import (
    FPS, GOP, HEIGHT, MAX_LAYERS, MOTION_OPTIONS, PAN_ZOOM, WIDTH, ZOOM_AMOUNT, choose_loop,
    plan_segments,
)


@dataclass(frozen=True)
class Layer:
    path: Path
    frames: int
    mode: str = "screen"
    opacity: float = 1.0
    contrast: float = 0.0

    color_strength: float = 0.0

    def filters(self, index, start, size=(WIDTH, HEIGHT)):
        width, height = size
        offset = start % self.frames
        media = f"[{index}:v:0]trim=start_frame={offset},setpts=N/{FPS}/TB,"
        if size != (WIDTH, HEIGHT):
            media += f"scale={width}:{height}:flags=bilinear,"
        base = f"base{index - 1}"
        light = f"layer{index}"
        output = f"base{index}"
        screen = self.mode == "screen" and self.opacity > 0
        shadow_strength = self.contrast * self.opacity if screen else 0
        color_strength = self.color_strength * self.opacity if screen else 0
        filters = []
        if shadow_strength or color_strength:
            filters.extend([
                f"{media}split[light{index}][matte_src{index}]",
                f"[matte_src{index}]scale={width // 2}:{height // 2}:flags=area,format=gray[matte{index}]",
            ])
            media = f"[light{index}]"
        matte = f"matte{index}"
        shadow = color = matte
        if shadow_strength and color_strength:
            shadow, color = f"shadow_src{index}", f"color_src{index}"
            filters.append(f"[{matte}]split[{shadow}][{color}]")

        if shadow_strength:
            # Screen approaches white on bright backgrounds. Keep a soft edge
            # in the areas where the overlay contains light.
            filters.extend([
                f"[{shadow}]lut=y='clip((val-12)*2,0,255)',dilation,boxblur=1:1,negate,"
                f"scale={width}:{height}:flags=bilinear,format=gbrp[shadow{index}]",
                f"[{base}][shadow{index}]blend=all_mode=multiply:"
                f"all_opacity={shadow_strength:.4f}:shortest=1[under{index}]",
            ])
            base = f"under{index}"

        if color_strength:
            # Add a little of the effect's own color where it has visible pixels.
            # Screen alone tends to wash out that color over near-white backgrounds.
            tone = ":".join(f"{channel}='clip(val*1.6+36,0,255)'" for channel in "rgb")
            filters.extend([
                f"{media}format=gbrp,split[{light}][tone_src{index}]",
                f"[tone_src{index}]lutrgb={tone}[tone{index}]",
                f"[{color}]lut=y='clip((val-12)*2.8,0,255)*{color_strength:.4f}',"
                f"scale={width}:{height}:flags=bilinear,format=gbrp[coverage{index}]",
                f"[{base}][{light}]blend=all_mode={self.mode}:"
                f"all_opacity={self.opacity}:shortest=1[screened{index}]",
                f"[screened{index}][tone{index}][coverage{index}]maskedmerge[{output}]",
            ])
        else:
            filters.extend([
                f"{media}format=gbrp[{light}]",
                f"[{base}][{light}]blend=all_mode={self.mode}:all_opacity={self.opacity}:shortest=1[{output}]",
            ])
        return filters


@dataclass(frozen=True)
class Result:
    output: Path
    duration: float
    frames: int
    timings: dict
    warnings: tuple[str, ...]


def encoder_args(encoder, crf, bitrate):
    if bitrate and not re.fullmatch(r"[1-9][0-9]*(?:[kKmM])?", bitrate):
        raise ValueError("Invalid bitrate. For example, enter 9500k.")
    if not 0 <= crf <= 51:
        raise ValueError("CRF/CQ must be between 0 and 51.")
    if encoder == "h264_nvenc":
        rate = ["-rc", "vbr", "-cq", str(crf), "-b:v", "0"]
        if bitrate:
            rate = ["-rc", "cbr", "-b:v", bitrate]
        specific = ["-preset", "p5", "-forced-idr", "1", *rate]
    elif encoder == "libx264":
        rate = ["-crf", str(crf)]
        if bitrate:
            rate = ["-b:v", bitrate, "-minrate", bitrate, "-maxrate", bitrate,
                    "-bufsize", bitrate, "-x264-params", "nal-hrd=cbr"]
        specific = ["-preset", "medium", "-sc_threshold", "0", *rate]
    else:
        raise ValueError(f"Unsupported encoder: {encoder}")
    return ["-c:v", encoder, *specific, "-profile:v", "high", "-pix_fmt", "yuv420p",
            "-r", str(FPS), "-g", str(GOP), "-keyint_min", str(GOP)]


def background_filter(motion, loop, layers, size=(WIDTH, HEIGHT)):
    width, height = size
    fmt = "gbrp" if layers else "yuv420p"
    scale = 1 if motion == "static" else 2
    w, h = width * scale, height * scale
    filters = [f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos",
               f"crop={w}:{h}", "setsar=1"]
    if motion != "static":
        angle = f"2*PI*on/{loop}"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
        if motion == "zoom_loop":
            zoom = f"1+{ZOOM_AMOUNT}*(1-cos({angle}))/2"
        else:
            zoom = str(PAN_ZOOM)
            position = f"0.5+0.42*sin({angle})"
            if motion in ("pan_horizontal_loop", "pan_diagonal_loop"):
                x = f"(iw-iw/zoom)*({position})"
            if motion in ("pan_vertical_loop", "pan_diagonal_loop"):
                y = f"(ih-ih/zoom)*({position})"
        filters.append(f"zoompan=z='{zoom}':x='{x}':y='{y}'"
                       f":d=1:s={width}x{height}:fps={FPS}")
    filters.extend((f"fps={FPS}", f"format={fmt}"))
    return ",".join(filters)


def clip_command(tools, image, motion, layers, count, loop, start, encode, destination, size=(WIDTH, HEIGHT)):
    command = [tools.ffmpeg, "-hide_banner", "-loglevel", "warning", "-nostdin",
               "-progress", "pipe:1", "-nostats", "-loop", "1", "-framerate", str(FPS), "-i", image]
    for layer in layers:
        command.extend(("-stream_loop", "-1", "-i", layer.path))
    graph = [f"[0:v]{background_filter(motion, loop, layers, size)}[base0]"]
    for index, layer in enumerate(layers, 1):
        graph.extend(layer.filters(index, start, size))
    graph.append(f"[base{len(layers)}]format=yuv420p[vout]")
    return [*command, "-filter_complex", ";".join(graph), "-map", "[vout]",
            "-an", "-frames:v", str(count), *encode, destination]


def verify(runner, tools, path, expected, audio_codec, frames, log, size=(WIDTH, HEIGHT)):
    data = runner.probe(
        tools.ffprobe, path,
        "stream=codec_type,codec_name,profile,width,height,r_frame_rate,pix_fmt,"
        "duration,nb_read_packets:format=duration", log, count=True,
    )
    streams = data.get("streams", [])
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), {})
    audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), {})
    required = {
        "codec_name": "h264",
        "profile": "High",
        "width": size[0],
        "height": size[1],
        "r_frame_rate": f"{FPS}/1",
        "nb_read_packets": str(frames),
    }
    mismatches = [
        f"{name}={video.get(name)!r} (expected {value!r})"
        for name, value in required.items() if video.get(name) != value
    ]
    # FFprobe can report full-range 8-bit YUV 4:2:0 under the legacy yuvj420p name.
    pixel_format = video.get("pix_fmt")
    if pixel_format not in ("yuv420p", "yuvj420p"):
        mismatches.append(f"pix_fmt={pixel_format!r} (expected 'yuv420p' or 'yuvj420p')")
    if mismatches:
        raise ValueError("Output video properties failed validation: " + ", ".join(mismatches))
    if audio.get("codec_name") != audio_codec:
        raise ValueError(f"Output audio codec does not match the source: {audio.get('codec_name')}")
    duration = Fraction(data["format"]["duration"])
    audio_duration = Fraction(audio["duration"])
    video_duration = Fraction(video["duration"])
    tolerance = Fraction(1, 2)
    if any(abs(value - expected) > tolerance for value in (duration, audio_duration)):
        raise ValueError(f"Output duration differs from the source audio: {float(duration):.3f} s.")
    # Matroska intermediates store timestamps to the nearest millisecond.
    if abs(video_duration - Fraction(frames, FPS)) > Fraction(2, 1000):
        raise ValueError(f"Video duration does not match its frame count: {float(video_duration):.3f} s.")


def render_job(job: VideoJob, output: Path, tools, runner: RenderProcess, log: Path, *,
               motion="static", layers=(), encoder="libx264", crf=18, bitrate="",
               progress=None, loop_frames=None, resolution=1080, video_workers=1) -> Result:
    if resolution not in (720, 1080):
        raise ValueError("Unsupported output resolution")
    output_size = (resolution * 16 // 9, resolution)
    job.validate()
    if motion not in MOTION_OPTIONS or len(layers) > MAX_LAYERS:
        raise ValueError("Invalid effect settings.")
    encode = encoder_args(encoder, crf, bitrate)
    warnings = []
    timings = {}
    report = progress or (lambda percent, label: None)
    report(0, "Checking inputs")
    start = time.perf_counter()
    infos = []
    for path in [*job.audio, *job.images]:
        runner.check()
        if not path.is_file():
            raise FileNotFoundError(f"File not found: {path}")
    for path in job.audio:
        infos.append(inspect_audio(runner, tools, path, log))
    duration = sum(info.duration for info in infos)
    total_frames = ceil(duration * FPS)
    loop, seamless = choose_loop([layer.frames for layer in layers])
    if loop_frames is not None:
        if loop_frames <= 0 or loop_frames % GOP:
            raise ValueError(f"Loop length must be a multiple of {GOP} frames.")
        loop = loop_frames
        seamless = all(loop % layer.frames == 0 for layer in layers)
    if not seamless:
        warnings.append("The effect periods do not fit the loop length. A jump may be visible at the loop boundary.")
    segments = plan_segments(total_frames, len(job.images), loop)

    output.mkdir(parents=True, exist_ok=True)
    for image in job.images:
        dimensions = runner.probe(tools.ffprobe, image, "stream=width,height", log, "v:0")
        size = dimensions["streams"][0]
        ratio = size["width"] / size["height"]
        if abs(ratio / (WIDTH / HEIGHT) - 1) > 0.02:
            warnings.append(f"{image.name}: image is outside the 16:9 aspect ratio and will be center-cropped.")
    # Use the reference output video bitrate when CRF makes the final size unknown.
    rate = 9_500_000
    if bitrate:
        multiplier = {"k": 1000, "m": 1_000_000}.get(bitrate[-1].lower(), 1)
        rate = int(bitrate[:-1] if multiplier != 1 else bitrate) * multiplier
    estimate = ceil(float(duration) * rate / 8) + sum(item.path.stat().st_size for item in infos)
    free = shutil.disk_usage(output).free
    if free < estimate * 1.1:
        warnings.append(f"Available space may be insufficient ({free / 2**30:.2f} GB free, {estimate / 2**30:.2f} GB estimated).")
    with log.open("a", encoding="utf-8") as journal:
        for warning in warnings:
            print(warning, file=journal)
            report(0, warning)

    with TemporaryDirectory(prefix=".va-render-", dir=output) as directory:
        work = Path(directory)
        audio_input = prepare_audio(infos, work)
        list_path = work / "video.ffconcat"
        part = work / (job.name + ".mp4.part")
        timings["Preparation"] = time.perf_counter() - start
        report(3, "Rendering loop clips")
        start = time.perf_counter()
        encoded_total = sum((loop if segment.repeat else 0) + segment.tail for segment in segments)
        tasks = []
        clips = []

        for index, (image, segment) in enumerate(zip(job.images, segments), 1):
            work_items = []
            if segment.repeat:
                work_items.append((work / f"loop_{index}.mkv", loop, segment.repeat, segment.start))
            if segment.tail:
                work_items.append((work / f"tail_{index}.mkv", segment.tail, 1,
                                   segment.start + segment.repeat * loop))
            for path, frames, repeat, phase in work_items:
                tasks.append((index, image, path, frames, phase))
                clips.extend([(path, frames / FPS)] * repeat)

        # Keep concat order independent of completion order.
        cores = os.cpu_count() or 1
        budget = max(1, cores // video_workers)
        workers = min(len(tasks), 4, max(1, budget // 2))
        lock = Lock()
        completed = 0

        def render_clip(task):
            nonlocal completed
            index, image, path, frames, phase = task
            previous = 0

            def clip_progress(key, value):
                nonlocal completed, previous
                if key == "frame":
                    with lock:
                        current = max(previous, min(frames, value))
                        completed += current - previous
                        previous = current
                        report(3 + 85 * completed / encoded_total,
                               f"Rendering image {index}/{len(job.images)}")

            command = clip_command(tools, image, motion, layers, frames, loop, phase,
                                   encode, path, output_size)
            if workers > 1 or video_workers > 1:
                threads = str(max(1, min(6, budget // workers)))
                command[1:1] = ["-filter_complex_threads", threads]
                if encoder == "libx264":
                    command[-1:-1] = ["-threads:v", threads]
            journal = path.with_suffix(".log")
            try:
                runner.check()
                runner.run(command, journal, f"Render {path.name}", clip_progress)
            finally:
                if journal.exists():
                    with lock, log.open("ab") as target:
                        target.write(journal.read_bytes())

        with ThreadPoolExecutor(max_workers=workers) as pool:
            for _ in pool.map(render_clip, tasks):
                runner.check()
        timings["Clip rendering"] = time.perf_counter() - start

        report(88, "Writing MP4")
        write_concat(list_path, clips)
        start = time.perf_counter()
        runner.run([
            tools.ffmpeg, "-hide_banner", "-loglevel", "warning", "-nostdin",
            "-progress", "pipe:1", "-nostats", "-f", "concat", "-safe", "0", "-i", list_path,
            *audio_input, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "copy",
            "-video_track_timescale", "90000", "-movflags", "+faststart", "-f", "mp4", part,
        ], log, "Combining video and audio", lambda key, value: (
            report(88 + 10 * min(1, max(0, value / (1_000_000 * float(duration)))), "Writing MP4")
            if key == "out_time_us" else None
        ))
        timings["MP4 assembly"] = time.perf_counter() - start

        report(98, "Verifying output")
        start = time.perf_counter()
        verify(runner, tools, part, duration, infos[0].codec, total_frames, log, output_size)
        with runner.lock:
            runner.check()
            final = publish(part, output, job.name + ".mp4")
        timings["Output verification"] = time.perf_counter() - start
    report(100, "Done")
    return Result(final, float(duration), total_frames, timings, tuple(warnings))


def main():
    parser = argparse.ArgumentParser(description="Render a video from ordered audio and images.")
    parser.add_argument("--audio", nargs="+", type=Path, required=True)
    parser.add_argument("--image", nargs="+", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ffmpeg-dir")
    parser.add_argument("--motion", choices=(*MOTION_OPTIONS, "random"), default="static")
    parser.add_argument("--overlay", default="none", help="Effect ID in the manifest")
    parser.add_argument("--sticker", default="none", help="Waveform ID in the manifest")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--encoder", choices=("libx264", "h264_nvenc"), default="libx264")
    parser.add_argument("--resolution", type=int, choices=(720, 1080), default=1080)
    parser.add_argument("--crf", type=int, default=18)
    parser.add_argument("--bitrate")
    options = parser.parse_args()
    options.output.mkdir(parents=True, exist_ok=True)
    runner = RenderProcess()
    try:
        job = VideoJob(tuple(options.audio), tuple(options.image), options.overlay, options.sticker, options.motion)
        tools = find_tools(options.ffmpeg_dir)
        motion, layers = options.motion, ()
        log = options.output / "videoautomation.log"
        if options.overlay != "none" or options.sticker != "none" or options.motion == "random":
            from .effect_library import load_library

            library, warnings = load_library(tools)
            motion, layers, choices = library.select(job, options.seed)
            with log.open("a", encoding="utf-8") as journal:
                journal.write("\n".join((*warnings, choices)) + "\n")
        result = render_job(
            job, options.output, tools, runner, log, motion=motion, layers=layers,
            resolution=options.resolution, encoder=options.encoder, crf=options.crf, bitrate=options.bitrate,
            progress=lambda value, stage: print(f"{value:5.1f}% {stage}"),
        )
        print(result.output)
    except KeyboardInterrupt:
        runner.cancel()
        return 130
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
