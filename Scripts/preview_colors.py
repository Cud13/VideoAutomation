
import subprocess
import sys

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from video_automation.ffmpeg_service import FFMPEG_PATH
from video_automation.effects.color import COLOR_FILTERS


def main():
    image_path = (
        PROJECT_ROOT / "assets" / "test_media" / "test.jpg"
    )

    output_dir = (
        PROJECT_ROOT
        / "output"
        / "color_previews"
        / "v3_1_candidate"
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    if not image_path.is_file():
        raise FileNotFoundError(f"Khong tim thay anh: {image_path}")

    for name, color_filter in COLOR_FILTERS.items():

        output_path = output_dir / f"{name}.jpg"

        command = [
            str(FFMPEG_PATH),
            "-hide_banner",
            "-loglevel", "error",
            "-y",
            "-i", str(image_path),

            "-vf",
            "scale=1920:1080:"
            "force_original_aspect_ratio=increase,"
            "crop=1920:1080,"
            + color_filter,

            "-frames:v", "1",
            "-q:v", "2",
            "-update", "1",
            str(output_path)
        ]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False
        )

        if result.returncode != 0:
            raise RuntimeError(
                f"Loi render {name}:\n{result.stderr}"
            )

        print(f"OK: {output_path.name}")

    print("\nDa tao xong 4 anh preview!")


if __name__ == "__main__":
    main()
