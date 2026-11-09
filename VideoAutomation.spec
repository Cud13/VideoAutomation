
from pathlib import Path


# =========================
# PROJECT PATHS
# =========================

PROJECT_ROOT = Path(SPECPATH).resolve()

SOURCE_DIR = PROJECT_ROOT / "src"
FFMPEG_DIR = Path(r"C:\Tools\FFmpeg\bin")


# =========================
# KIỂM TRA TÀI NGUYÊN
# =========================

required_paths = [
    SOURCE_DIR / "video_automation" / "main.py",
    PROJECT_ROOT / "config" / "effects.json",
    PROJECT_ROOT / "assets" / "overlays",
    PROJECT_ROOT / "assets" / "stickers",
    FFMPEG_DIR / "ffmpeg.exe",
    FFMPEG_DIR / "ffprobe.exe",
]

for path in required_paths:
    if not path.exists():
        raise FileNotFoundError(
            f"Khong tim thay tai nguyen: {path}"
        )


# =========================
# DATA FILES
# =========================

datas = [
    # Cấu hình hiệu ứng.
    (
        str(PROJECT_ROOT / "config" / "effects.json"),
        "config"
    ),

    # Overlay assets.
    (
        str(PROJECT_ROOT / "assets" / "overlays"),
        "assets/overlays"
    ),

    # Audio Visualizer assets.
    (
        str(PROJECT_ROOT / "assets" / "stickers"),
        "assets/stickers"
    ),

    # FFmpeg executables.
    (
        str(FFMPEG_DIR / "ffmpeg.exe"),
        "ffmpeg"
    ),

    (
        str(FFMPEG_DIR / "ffprobe.exe"),
        "ffmpeg"
    ),
]


# =========================
# ANALYSIS
# =========================

a = Analysis(
    [str(SOURCE_DIR / "video_automation" / "main.py")],

    pathex=[
        str(SOURCE_DIR)
    ],

    binaries=[],
    datas=datas,

    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],

    noarchive=False,
    optimize=0
)


# =========================
# PYTHON ARCHIVE
# =========================

pyz = PYZ(a.pure)


# =========================
# WINDOWS EXECUTABLE
# =========================

exe = EXE(
    pyz,
    a.scripts,
    [],

    exclude_binaries=True,

    name="VideoAutomation",

    debug=False,
    bootloader_ignore_signals=False,

    strip=False,
    upx=False,

    console=False,

    disable_windowed_traceback=False,

    argv_emulation=False,
    target_arch=None,

    codesign_identity=None,
    entitlements_file=None,

    # Đặt tài nguyên trong thư mục _internal.
    contents_directory="_internal"
)


# =========================
# ONE-DIRECTORY PACKAGE
# =========================

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,

    strip=False,
    upx=False,
    upx_exclude=[],

    name="VideoAutomation"
)
