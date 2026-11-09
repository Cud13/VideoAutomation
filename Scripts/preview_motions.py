
import subprocess
import sys

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT / "src"))

from video_automation.ffmpeg_service import FFMPEG_PATH
from video_automation.effects.motion import (
    get_motion_filter,
    DEFAULT_FPS,
    OUTPUT_WIDTH,
    OUTPUT_HEIGHT,
    WORK_WIDTH,
    WORK_HEIGHT
)


def main():

    image_path = (
        PROJECT_ROOT
        / "assets"
        / "test_media"
        / "test.jpg"
    )

    # Tạo thư mục V2 để giữ lại preview cũ.
    output_dir = (
        PROJECT_ROOT
        / "output"
        / "motion_previews"
        / "v2_supersampling"
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    if not image_path.is_file():
        raise FileNotFoundError(
            f"Khong tim thay anh: {image_path}"
        )

    preview_duration = 6

    motions = [
        "static",
        "slow_zoom_in",
        "slow_zoom_out",
        "slow_pan"
    ]

    for motion in motions:

        output_path = output_dir / f"{motion}.mp4"

        motion_filter = get_motion_filter(
            motion,
            duration=preview_duration
        )

        # Static không cần xử lý ở độ phân giải cao.
        if motion_filter is None:

            filters = [
                (
                    f"scale={OUTPUT_WIDTH}:{OUTPUT_HEIGHT}:"
                    "force_original_aspect_ratio=increase:"
                    "flags=lanczos"
                ),
                f"crop={OUTPUT_WIDTH}:{OUTPUT_HEIGHT}",
                "setsar=1",
                f"fps={DEFAULT_FPS}",
                "format=yuv420p"
            ]

        else:

            # Chuẩn hóa ảnh ở độ phân giải làm việc 2x.
            filters = [
                (
                    f"scale={WORK_WIDTH}:{WORK_HEIGHT}:"
                    "force_original_aspect_ratio=increase:"
                    "flags=lanczos"
                ),
                f"crop={WORK_WIDTH}:{WORK_HEIGHT}",
                "setsar=1",

                # Giảm giới hạn căn tọa độ chroma 4:2:0.
                "format=yuv444p",

                # Xử lý chuyển động ở 4K.
                motion_filter,

                # Thu nhỏ về 1080p.
                (
                    f"scale={OUTPUT_WIDTH}:{OUTPUT_HEIGHT}:"
                    "flags=lanczos"
                ),

                # Chỉ chuyển sang 4:2:0 sau khi xử lý.
                "format=yuv420p"
            ]

        command = [
            str(FFMPEG_PATH),
            "-hide_banner",
            "-loglevel", "error",
            "-y",

            "-loop", "1",
            "-framerate", str(DEFAULT_FPS),
            "-i", str(image_path),

            "-vf", ",".join(filters),

            "-t", str(preview_duration),

            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "23",
            "-pix_fmt", "yuv420p",
            "-r", str(DEFAULT_FPS),

            "-an",
            "-movflags", "+faststart",

            str(output_path)
        ]

        print(f"\nDang render: {motion}")

        if motion_filter:
            print(
                f"Working resolution: "
                f"{WORK_WIDTH}x{WORK_HEIGHT}"
            )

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
                f"Render {motion} that bai:\n"
                + result.stderr[-4000:]
            )

        print(f"OK: {output_path.name}")

    print("\nDA HOAN THANH MOTION V2 PREVIEWS!")


if __name__ == "__main__":
    main()
