
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"

if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))


from video_automation.render_pipeline import render_effects_video
from video_automation.ffmpeg_service import check_video, FFPROBE_PATH


def main():
    image_path = (
        PROJECT_ROOT
        / "assets"
        / "test_media"
        / "test.jpg"
    )

    audio_path = (
        PROJECT_ROOT
        / "assets"
        / "test_media"
        / "test.m4a"
    )

    output_path = (
        PROJECT_ROOT
        / "output"
        / "effects_test.mp4"
    )

    print("=== EFFECT RENDER TEST ===")

    render_effects_video(
        audio_path=audio_path,
        image_paths=[image_path],
        output_path=output_path,

        # Chọn cố định Waveform để kiểm tra.
        visualizer_name="visualizer_waveform",

        # Seed này giúp thử đủ 4 Color,
        # 4 Motion và 4 Overlay.
        seed=1475
    )

    check_video(output_path)

    print("\nEFFECT RENDER TEST HOAN TAT!")


if __name__ == "__main__":
    main()
