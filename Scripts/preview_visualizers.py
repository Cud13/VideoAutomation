
from pathlib import Path
import subprocess


PROJECT_ROOT = Path(__file__).resolve().parents[1]

from video_automation.ffmpeg_service import find_tools

IMAGE_PATH = PROJECT_ROOT / "assets" / "test_media" / "test.jpg"
STICKER_DIR = PROJECT_ROOT / "assets" / "stickers"
OUTPUT_DIR = PROJECT_ROOT / "output" / "visualizer_previews"

VISUALIZERS = [
    "visualizer_equalizer",
    "visualizer_waveform"
]

DURATION = 6
FPS = 30


def create_preview(name):
    sticker_path = STICKER_DIR / f"{name}.mp4"
    output_path = OUTPUT_DIR / f"{name}_preview.mp4"

    if not sticker_path.exists():
        raise FileNotFoundError(
            f"Khong tim thay: {sticker_path}"
        )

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
        "format=gbrp[sticker];"

        "[base][sticker]"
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
        "-i", str(sticker_path),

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
        raise FileNotFoundError(
            f"Khong tim thay FFmpeg: {find_tools().ffmpeg}"
        )

    if not IMAGE_PATH.exists():
        raise FileNotFoundError(
            f"Khong tim thay anh mau: {IMAGE_PATH}"
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for name in VISUALIZERS:
        create_preview(name)

    print("\nDa tao xong 2 video preview!")


if __name__ == "__main__":
    main()
