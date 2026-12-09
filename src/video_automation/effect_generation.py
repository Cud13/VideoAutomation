"""Encode generated 1080p frame sequences as looping effect assets."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .ffmpeg_service import CREATE_NO_WINDOW, find_tools
from .render_plan import FPS, HEIGHT, WIDTH

SECONDS = 6
FRAMES = FPS * SECONDS


def export_asset(destination: Path, create_frame):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".va-effect-") as directory:
        staging = Path(directory) / destination.name
        command = [
            find_tools().ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
            "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{WIDTH}x{HEIGHT}",
            "-framerate", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-crf", "16",
            "-preset", "fast", "-pix_fmt", "yuv420p", "-g", str(2 * FPS),
            "-movflags", "+faststart", staging,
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
