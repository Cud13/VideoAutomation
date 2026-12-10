"""Encode generated 1080p frame sequences as looping effect assets."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .ffmpeg_service import CREATE_NO_WINDOW, find_tools, run_hidden
from .render_plan import FPS, HEIGHT, WIDTH

SECONDS = 6
FRAMES = FPS * SECONDS
ENCODE_OPTIONS = (
    "-an", "-c:v", "libx264", "-crf", "16", "-preset", "fast",
    "-pix_fmt", "yuv420p", "-g", str(2 * FPS), "-movflags", "+faststart",
)


def export_asset(destination: Path, create_frame):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".va-effect-") as directory:
        staging = Path(directory) / destination.name
        command = [
            find_tools().ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
            "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{WIDTH}x{HEIGHT}",
            "-framerate", str(FPS), "-i", "-", *ENCODE_OPTIONS, staging,
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE, creationflags=CREATE_NO_WINDOW) as process:
            try:
                with process.stdin:
                    for index in range(FRAMES):
                        process.stdin.write(create_frame(index).convert("RGB").tobytes())
            except BaseException:
                if process.poll() is None:
                    process.kill()
                raise
            if process.wait():
                raise RuntimeError(f"Không tạo được {destination.name}")
        staging.replace(destination)
    print(destination, flush=True)


def export_overlay_mix(destination: Path, background: Path, accent: Path, opacity: float):
    """Pre-composite two six-second overlays into one screen-blend asset."""
    graph = (
        "[0:v]format=gbrp[background];[1:v]format=gbrp[accent];"
        f"[background][accent]blend=all_mode=screen:all_opacity={opacity}:shortest=1,"
        "format=yuv420p[mixed]"
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".va-effect-") as directory:
        staging = Path(directory) / destination.name
        command = [
            find_tools().ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
            "-i", background, "-i", accent, "-filter_complex", graph, "-map", "[mixed]",
            "-frames:v", str(FRAMES), *ENCODE_OPTIONS, staging,
        ]
        result = run_hidden(command, capture_output=True, check=False, timeout=60)
        if result.returncode:
            message = result.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"Could not create {destination.name}: {message}")
        staging.replace(destination)
    print(destination, flush=True)
