
from pathlib import Path
import subprocess


PROJECT_ROOT = Path(__file__).resolve().parents[1]

from video_automation.ffmpeg_service import find_tools

IMAGE_PATH = PROJECT_ROOT / "assets" / "test_media" / "test.jpg"
OVERLAY_DIR = PROJECT_ROOT / "assets" / "overlays"
OUTPUT_DIR = PROJECT_ROOT / "output" / "overlay_previews"

OVERLAYS = [
    "rain",
    "snow",
    "fog",
    "sunlight"
]

DURATION = 6
FPS = 30


def create_preview(name):
    overlay_path = OVERLAY_DIR / f"{name}.mp4"
    output_path = OUTPUT_DIR / f"{name}_preview.mp4"

    if not overlay_path.exists():
        raise FileNotFoundError(f"Khong tim thay: {overlay_path}")

    print(f"Dang preview: {name}")


    filter_complex = (
        "[0:v]"
        "scale=1920:1080:force_original_aspect_ratio=increase,"
        "crop=1920:1080,"
        "setsar=1,"
        "format=gbrp[base];"

        "[1:v]"
        "scale=1920:1080,"
        "setsar=1,"
        "format=gbrp[effect];"

        "[base][effect]"
        "blend=all_mode=screen:shortest=1,"
        "format=yuv420p[out]"
    )


    command = [
        str(find_tools().ffmpeg),
        "-y",

        "-loop", "1",
        "-framerate", str(FPS),
        "-i", str(IMAGE_PATH),

        "-stream_loop", "-1",
        "-i", str(overlay_path),

        "-filter_complex", filter_complex,
        "-map", "[out]",

        "-t", str(DURATION),
        "-r", str(FPS),

        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "20",
        "-pix_fmt", "yuv420p",

        str(output_path)
    ]

    subprocess.run(
        command,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE
    )

    print(f"Da tao: {output_path.name}")


def main():
    if not find_tools().ffmpeg.exists():
        raise FileNotFoundError(f"Khong tim thay FFmpeg: {find_tools().ffmpeg}")

    if not IMAGE_PATH.exists():
        raise FileNotFoundError(f"Khong tim thay anh mau: {IMAGE_PATH}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for name in OVERLAYS:
        create_preview(name)

    print("\nDa tao xong 4 video preview!")


if __name__ == "__main__":
    main()
