"""Locate FFmpeg and read media metadata."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from .paths import PROJECT_ROOT

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass(frozen=True)
class FFmpegTools:
    ffmpeg: Path
    ffprobe: Path


def find_tools(directory: str | Path | None = None) -> FFmpegTools:
    """Return an FFmpeg/FFprobe pair, preferring the user configuration."""
    suffix = ".exe" if os.name == "nt" else ""
    names = ("ffmpeg" + suffix, "ffprobe" + suffix)
    configured = directory or os.environ.get("FFMPEG_BIN_DIR")
    preferred = [Path(configured).expanduser()] if configured else []
    if getattr(sys, "frozen", False):
        preferred.append(Path(sys.executable).parent / "ffmpeg")
    preferred.append(PROJECT_ROOT / "ffmpeg")
    for folder in preferred:
        pair = [folder / name for name in names]
        if all(path.is_file() for path in pair):
            return FFmpegTools(*(path.resolve() for path in pair))
    paths = [shutil.which(name) for name in names]
    if all(paths):
        return FFmpegTools(*(Path(path) for path in paths))
    if os.name == "nt":
        # Compatibility fallback for existing Windows installations.
        legacy = Path(os.environ.get("SystemDrive", "C:") + "/") / "Tools" / "FFmpeg" / "bin"
        pair = [legacy / name for name in names]
        if all(path.is_file() for path in pair):
            return FFmpegTools(*pair)
    raise FileNotFoundError("Không tìm thấy FFmpeg và FFprobe. Hãy chọn thư mục chứa cả hai trong cài đặt.")


def run_hidden(command, **kwargs):
    return subprocess.run(command, creationflags=CREATE_NO_WINDOW, **kwargs)


def probe(path: Path, entries: str, *, tool: Path, stream: str | None = None) -> dict:
    command = [str(tool), "-v", "error", "-show_entries", entries, "-of", "json"]
    if stream:
        command.extend(("-select_streams", stream))
    result = run_hidden(
        [*command, "-i", str(path)], capture_output=True, encoding="utf-8",
        errors="replace", timeout=30,
    )
    if result.returncode:
        raise RuntimeError(f"{path.name}: {result.stderr.strip()}")
    return json.loads(result.stdout)


def get_media_duration(path: Path) -> float:
    data = probe(path, "format=duration", tool=find_tools().ffprobe)
    duration = float(data["format"]["duration"])
    if duration <= 0:
        raise ValueError(f"Thời lượng không hợp lệ: {path.name}")
    return duration


def is_nvenc_available() -> bool:
    result = run_hidden([
        str(find_tools().ffmpeg), "-v", "error", "-f", "lavfi", "-i", "color=s=1280x720",
        "-frames:v", "1", "-c:v", "h264_nvenc", "-f", "null", "-",
    ], capture_output=True, timeout=20)
    return result.returncode == 0


def check_video(path: Path) -> None:
    print(json.dumps(probe(path, "stream:format", tool=find_tools().ffprobe), indent=2))
