"""PyInstaller onedir build. Set FFMPEG_BIN_DIR to bundle optional FFmpeg tools."""
import os
from pathlib import Path
import warnings
import json
import time
import subprocess

tag = os.environ.get("VIDEOAUTOMATION_TAG")
if not tag:
    try:
        tag = "windows-" + subprocess.check_output(
            ["git", "rev-parse", "--short=7", "HEAD"], cwd=SPECPATH, text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        tag = "local"
metadata = Path(workpath) / "build.json"
metadata.parent.mkdir(parents=True, exist_ok=True)
metadata.write_text(json.dumps({"tag": tag, "built": time.time()}), encoding="utf8")

root = Path(SPECPATH).resolve()
source = root / "src"
datas = [
    (str(metadata), "config"),
    (str(root / "config" / "effects.json"), "config"),
    (str(root / "assets" / "overlays"), "assets/overlays"),
    (str(root / "assets" / "stickers"), "assets/stickers"),
]
if os.environ.get("VIDEOAUTOMATION_LANG") == "vi":
    datas.append((str(root / "config" / "vi.json"), "config"))
bin_dir = os.environ.get("FFMPEG_BIN_DIR")
ffmpeg_dir = Path(bin_dir) if bin_dir else root / "ffmpeg"
tools = [ffmpeg_dir / executable for executable in ("ffmpeg.exe", "ffprobe.exe")]
if all(tool.is_file() for tool in tools):
    datas += [(str(tool), "ffmpeg") for tool in tools]
else:
    warnings.warn("FFmpeg will be located by the application at runtime.")

a = Analysis(
    [str(source / "video_automation" / "main.py")],
    pathex=[str(source)],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True, name="VideoAutomation",
    debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
    console=False, contents_directory="_internal",
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="VideoAutomation")
