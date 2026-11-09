
from pathlib import Path
import math
import shutil
import subprocess

from PIL import Image, ImageDraw, ImageFilter


# =========================
# CẤU HÌNH
# =========================

WIDTH = 960
HEIGHT = 540

SCALE = 2
HIGH_WIDTH = WIDTH * SCALE
HIGH_HEIGHT = HEIGHT * SCALE

FPS = 30
DURATION = 6
FRAME_COUNT = FPS * DURATION

PROJECT_ROOT = Path(__file__).resolve().parents[1]

OUTPUT_DIR = PROJECT_ROOT / "assets" / "stickers"

FFMPEG = Path(r"C:\Tools\FFmpeg\bin\ffmpeg.exe")


# =========================
# TẠO MỘT FRAME VISUALIZER
# =========================

def create_visualizer_frame(style, frame_index):
    canvas = Image.new(
        "RGBA",
        (HIGH_WIDTH, HIGH_HEIGHT),
        (0, 0, 0, 255)
    )

    glow = Image.new(
        "RGBA",
        (HIGH_WIDTH, HIGH_HEIGHT),
        (0, 0, 0, 0)
    )

    core = Image.new(
        "RGBA",
        (HIGH_WIDTH, HIGH_HEIGHT),
        (0, 0, 0, 0)
    )

    glow_draw = ImageDraw.Draw(glow)
    core_draw = ImageDraw.Draw(core)

    count = 39
    bar_width = 6
    gap = 5

    total_width = count * bar_width + (count - 1) * gap
    start_x = (WIDTH - total_width) // 2

    # Chu kỳ animation lặp chính xác sau 6 giây
    phase = 2 * math.pi * frame_index / FRAME_COUNT

    for i in range(count):
        wave1 = (
            math.sin(phase * (1 + i % 3) + i * 0.48) + 1
        ) / 2

        wave2 = (
            math.sin(phase * (2 + i % 2) + i * 0.31) + 1
        ) / 2

        amplitude = 0.18 + 0.82 * (
            wave1 * 0.65 + wave2 * 0.35
        )

        x = start_x + i * (bar_width + gap)

        if style == "equalizer":
            # Kiểu 1: thanh âm thanh mọc từ dưới lên
            height = 6 + amplitude * 42

            top = HEIGHT - 57 - height
            bottom = HEIGHT - 57

        elif style == "waveform":
            # Kiểu 2: sóng âm đối xứng quanh trục giữa
            height = 4 + amplitude * 22

            center_y = HEIGHT - 65

            top = center_y - height
            bottom = center_y + height

        else:
            raise ValueError(f"Style khong hop le: {style}")

        # Chuyển tọa độ sang độ phân giải gấp 2
        rectangle = (
            int(x * SCALE),
            int(top * SCALE),
            int((x + bar_width) * SCALE),
            int(bottom * SCALE)
        )

        radius = int(bar_width * SCALE / 2)

        # Lớp phát sáng nhẹ
        glow_draw.rounded_rectangle(
            rectangle,
            radius=radius,
            fill=(255, 255, 255, 100)
        )

        # Lõi thanh màu trắng
        core_draw.rounded_rectangle(
            rectangle,
            radius=radius,
            fill=(245, 247, 255, 245)
        )

    # Làm mềm ánh sáng xung quanh các thanh
    glow = glow.filter(
        ImageFilter.GaussianBlur(radius=8)
    )

    canvas = Image.alpha_composite(canvas, glow)
    canvas = Image.alpha_composite(canvas, core)

    # Thu về kích thước 960x540 bằng Lanczos
    return canvas.resize(
        (WIDTH, HEIGHT),
        Image.Resampling.LANCZOS
    ).convert("RGB")


# =========================
# XUẤT VIDEO
# =========================

def export_visualizer(name, style):
    print(f"Dang tao visualizer: {name}")

    temp_dir = OUTPUT_DIR / f"temp_{name}"

    if temp_dir.exists():
        shutil.rmtree(temp_dir)

    temp_dir.mkdir(parents=True)

    try:
        for frame_index in range(FRAME_COUNT):
            frame = create_visualizer_frame(
                style,
                frame_index
            )

            frame.save(
                temp_dir / f"frame_{frame_index:04d}.png"
            )

        output_path = OUTPUT_DIR / f"{name}.mp4"

        command = [
            str(FFMPEG),
            "-y",
            "-framerate", str(FPS),
            "-i", str(temp_dir / "frame_%04d.png"),
            "-frames:v", str(FRAME_COUNT),
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "22",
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

    except subprocess.CalledProcessError as error:
        print(f"Loi FFmpeg khi tao {name}:")
        print(error.stderr.decode(errors="replace"))
        raise

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


# =========================
# CHẠY CHƯƠNG TRÌNH
# =========================

def main():
    if not FFMPEG.exists():
        raise FileNotFoundError(
            f"Khong tim thay FFmpeg: {FFMPEG}"
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    visualizers = [
        ("visualizer_equalizer", "equalizer"),
        ("visualizer_waveform", "waveform")
    ]

    for name, style in visualizers:
        export_visualizer(name, style)

    print("\nDa tao xong 2 Audio Visualizer!")


if __name__ == "__main__":
    main()
