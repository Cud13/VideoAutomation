
from pathlib import Path
import math
import random
import subprocess
import shutil

from PIL import Image, ImageDraw, ImageFilter


# =========================
# CẤU HÌNH
# =========================

WIDTH = 960
HEIGHT = 540
FPS = 30
DURATION = 6
FRAME_COUNT = FPS * DURATION

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "assets" / "overlays"

FFMPEG = Path(
    r"C:\Tools\FFmpeg\bin\ffmpeg.exe"
)


# =========================
# TẠO HIỆU ỨNG MƯA
# =========================




def create_rain(frame_index):
    image = Image.new("RGB", (WIDTH, HEIGHT), "black")
    draw = ImageDraw.Draw(image)

    rng = random.Random(100)

    # Mưa gần: vệt dài, sáng và rõ
    for _ in range(180):
        x_start = rng.randint(0, WIDTH)
        y_start = rng.randint(0, HEIGHT)

        speed = rng.randint(22, 34)
        length = rng.randint(20, 42)

        y = (y_start + frame_index * speed) % HEIGHT
        x = (x_start - frame_index * 5) % WIDTH

        brightness = rng.randint(125, 205)

        draw.line(
            (x, y, x - 7, y + length),
            fill=(brightness, brightness, brightness),
            width=rng.choice([1, 2, 2])
        )

    # Mưa xa: nhiều vệt nhỏ, mảnh hơn
    for _ in range(350):
        x = rng.randint(0, WIDTH)
        y_start = rng.randint(0, HEIGHT)

        y = (y_start + frame_index * 25) % HEIGHT

        brightness = rng.randint(65, 120)

        draw.line(
            (x, y, x - 2, y + 10),
            fill=(brightness, brightness, brightness),
            width=1
        )

    # Làm mềm cạnh các vệt mưa
    return image.filter(ImageFilter.GaussianBlur(radius=0.7))



# =========================
# TẠO HIỆU ỨNG TUYẾT
# =========================


def create_snow(frame_index):
    # Vẽ ở độ phân giải gấp 2 để hạt tuyết mịn hơn
    scale = 2
    high_width = WIDTH * scale
    high_height = HEIGHT * scale

    image = Image.new(
        "RGB",
        (high_width, high_height),
        "black"
    )
    draw = ImageDraw.Draw(image)

    rng = random.Random(200)

    # Tuyết xa: hạt nhỏ, mờ và rơi chậm
    for _ in range(100):
        x_start = rng.randint(0, WIDTH)
        y_start = rng.randint(0, HEIGHT)

        size = rng.uniform(0.8, 1.5)
        speed = rng.uniform(1.0, 2.0)

        sway = math.sin(
            frame_index * 0.045 + x_start
        ) * 3

        x = (x_start + sway) % WIDTH
        y = (y_start + frame_index * speed) % HEIGHT

        brightness = rng.randint(90, 155)

        radius = size * scale
        draw.ellipse(
            (
                int((x - size) * scale),
                int((y - size) * scale),
                int((x + size) * scale),
                int((y + size) * scale)
            ),
            fill=(brightness, brightness, brightness)
        )

    # Tuyết trung cảnh: hạt rõ và có kích thước đa dạng
    for _ in range(65):
        x_start = rng.randint(0, WIDTH)
        y_start = rng.randint(0, HEIGHT)

        size = rng.uniform(1.5, 2.8)
        speed = rng.uniform(2.0, 3.5)
        drift = rng.uniform(-0.25, 0.25)

        sway = math.sin(
            frame_index * 0.04 + x_start / 20
        ) * 5

        x = (x_start + frame_index * drift + sway) % WIDTH
        y = (y_start + frame_index * speed) % HEIGHT

        brightness = rng.randint(170, 225)
        radius = size * scale

        # Quầng sáng nhẹ quanh hạt tuyết
        draw.ellipse(
            (
                int((x - size - 0.7) * scale),
                int((y - size - 0.7) * scale),
                int((x + size + 0.7) * scale),
                int((y + size + 0.7) * scale)
            ),
            fill=(brightness // 3,) * 3
        )

        draw.ellipse(
            (
                int((x - size) * scale),
                int((y - size) * scale),
                int((x + size) * scale),
                int((y + size) * scale)
            ),
            fill=(brightness, brightness, brightness)
        )

    # Tuyết gần: hạt lớn hơn, sáng hơn
    for _ in range(18):
        x_start = rng.randint(0, WIDTH)
        y_start = rng.randint(0, HEIGHT)

        size = rng.uniform(3.0, 5.0)
        speed = rng.uniform(3.0, 5.0)
        drift = rng.uniform(-0.4, 0.4)

        x = (
            x_start + frame_index * drift
            + math.sin(frame_index * 0.035 + x_start) * 8
        ) % WIDTH

        y = (y_start + frame_index * speed) % HEIGHT

        radius = size * scale

        # Hạt tuyết lớn có viền mềm
        draw.ellipse(
            (
                int((x - size - 1.5) * scale),
                int((y - size - 1.5) * scale),
                int((x + size + 1.5) * scale),
                int((y + size + 1.5) * scale)
            ),
            fill=(65, 65, 65)
        )

        draw.ellipse(
            (
                int((x - size) * scale),
                int((y - size) * scale),
                int((x + size) * scale),
                int((y + size) * scale)
            ),
            fill=(240, 240, 240)
        )

    # Thu nhỏ bằng Lanczos để làm mịn cạnh hạt
    return image.resize(
        (WIDTH, HEIGHT),
        Image.Resampling.LANCZOS
    )



# =========================
# TẠO HIỆU ỨNG SƯƠNG MÙ
# =========================



def create_fog(frame_index):
    image = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 255))
    fog = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(fog)

    rng = random.Random(300)

    # Lớp sương xa: dải rộng, chuyển động vừa phải
    for _ in range(20):
        x_start = rng.randint(-400, WIDTH + 400)
        y_start = rng.randint(80, HEIGHT)

        width = rng.randint(280, 560)
        height = rng.randint(80, 160)

        speed = rng.uniform(1.2, 2.0)
        phase = rng.uniform(0, math.pi * 2)

        x = (
            x_start + frame_index * speed + 400
        ) % (WIDTH + 800) - 400

        y = y_start + math.sin(
            frame_index * 0.045 + phase
        ) * 15

        alpha = rng.randint(40, 70)

        draw.ellipse(
            (x, y, x + width, y + height),
            fill=(220, 225, 230, alpha)
        )

    # Lớp sương gần: dày hơn, chuyển động nhanh hơn
    for _ in range(28):
        x_start = rng.randint(-300, WIDTH + 300)
        y_start = rng.randint(160, HEIGHT + 80)

        width = rng.randint(220, 460)
        height = rng.randint(65, 135)

        speed = rng.uniform(2.0, 3.6)
        phase = rng.uniform(0, math.pi * 2)

        x = (
            x_start + frame_index * speed + 300
        ) % (WIDTH + 600) - 300

        y = y_start + math.sin(
            frame_index * 0.055 + phase
        ) * 20

        alpha = rng.randint(85, 130)

        draw.ellipse(
            (x, y, x + width, y + height),
            fill=(225, 230, 235, alpha)
        )

    # Làm các dải sương hòa vào nhau
    fog = fog.filter(
        ImageFilter.GaussianBlur(radius=30)
    )

    image = Image.alpha_composite(image, fog)

    return image.convert("RGB")


# =========================
# TẠO HIỆU ỨNG ÁNH NẮNG
# =========================



def create_sunlight(frame_index):
    image = Image.new(
        "RGBA",
        (WIDTH, HEIGHT),
        (0, 0, 0, 255)
    )

    source_x = int(WIDTH * 0.08)
    source_y = int(HEIGHT * 0.05)

    phase = 2 * math.pi * frame_index / FRAME_COUNT

    pulse = 0.88 + 0.12 * math.sin(phase)

    # =========================
    # NGUỒN SÁNG
    # =========================

    glow = Image.new(
        "RGBA",
        (WIDTH, HEIGHT),
        (0, 0, 0, 0)
    )

    glow_draw = ImageDraw.Draw(glow)

    glow_draw.ellipse(
        (
            source_x - 180,
            source_y - 150,
            source_x + 450,
            source_y + 450
        ),
        fill=(255, 205, 125, int(45 * pulse))
    )

    glow = glow.filter(
        ImageFilter.GaussianBlur(radius=100)
    )

    # =========================
    # CÁC LUỒNG ÁNH SÁNG
    # =========================

    rays = Image.new(
        "RGBA",
        (WIDTH, HEIGHT),
        (0, 0, 0, 0)
    )

    rays_draw = ImageDraw.Draw(rays)

    # Góc chiếu, độ rộng tia và độ sáng
    ray_settings = [
        (20, 52, 55),
        (32, 62, 62),
        (45, 56, 52),
        (58, 48, 42),
    ]

    # Tạo chuyển động dao động nhẹ cho từng tia nắng
    animated_ray_settings = [
        (
            angle + 2.0 * math.sin(phase + index * 0.55),
            width,
            brightness
        )
        for index, (angle, width, brightness)
        in enumerate(ray_settings)
    ]
    for index, (angle_degrees, width, brightness) in enumerate(animated_ray_settings):
        angle = math.radians(angle_degrees)

        direction_x = math.cos(angle)
        direction_y = math.sin(angle)

        # Tính chiều dài để tia chạm cạnh khung hình
        distance_x = (
            WIDTH - source_x
        ) / direction_x

        distance_y = (
            HEIGHT - source_y
        ) / direction_y

        distance = min(distance_x, distance_y) * 0.96

        end_x = source_x + direction_x * distance
        end_y = source_y + direction_y * distance

        # Vector vuông góc với hướng chiếu
        perpendicular_x = -direction_y
        perpendicular_y = direction_x

        start_width = 3 + index
        end_width = width

        # Tạo tia hình quạt, hẹp ở nguồn và rộng dần
        points = [
            (
                source_x + perpendicular_x * start_width,
                source_y + perpendicular_y * start_width
            ),
            (
                end_x + perpendicular_x * end_width,
                end_y + perpendicular_y * end_width
            ),
            (
                end_x - perpendicular_x * end_width,
                end_y - perpendicular_y * end_width
            ),
            (
                source_x - perpendicular_x * start_width,
                source_y - perpendicular_y * start_width
            )
        ]

        rays_draw.polygon(
            points,
            fill=(
                255,
                225,
                165,
                int(brightness * pulse)
            )
        )

    # Làm mềm mép ngoài nhưng giữ được thân tia
    rays = rays.filter(
        ImageFilter.GaussianBlur(radius=16)
    )

    # =========================
    # LÕI TIA SÁNG
    # =========================

    core = Image.new(
        "RGBA",
        (WIDTH, HEIGHT),
        (0, 0, 0, 0)
    )

    core_draw = ImageDraw.Draw(core)

    for index, (angle_degrees, width, brightness) in enumerate(animated_ray_settings):
        angle = math.radians(angle_degrees)

        dx = math.cos(angle)
        dy = math.sin(angle)

        distance = min(
            (WIDTH - source_x) / dx,
            (HEIGHT - source_y) / dy
        ) * 0.96

        end_x = source_x + dx * distance
        end_y = source_y + dy * distance

        px = -dy
        py = dx

        core_width = width * 0.25

        points = [
            (source_x - px * 1.5, source_y - py * 1.5),
            (end_x + px * core_width, end_y + py * core_width),
            (end_x - px * core_width, end_y - py * core_width),
            (source_x + px * 1.5, source_y + py * 1.5)
        ]

        core_draw.polygon(
            points,
            fill=(
                255,
                245,
                215,
                int(brightness * 0.55 * pulse)
            )
        )

    core = core.filter(
        ImageFilter.GaussianBlur(radius=8)
    )

    # =========================
    # GHÉP CÁC LỚP ÁNH SÁNG
    # =========================

    light = Image.alpha_composite(glow, rays)
    light = Image.alpha_composite(light, core)

    image = Image.alpha_composite(image, light)

    return image.convert("RGB")



# =========================
# XUẤT VIDEO OVERLAY
# =========================

def export_overlay(name, generator):
    print(f"Dang tao overlay: {name}")

    temp_dir = OUTPUT_DIR / f"temp_{name}"

    if temp_dir.exists():
        shutil.rmtree(temp_dir)

    temp_dir.mkdir(parents=True)

    try:
        for frame_index in range(FRAME_COUNT):
            frame = generator(frame_index)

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

    overlays = [
        ("rain", create_rain),
        ("snow", create_snow),
        ("fog", create_fog),
        ("sunlight", create_sunlight)
    ]

    for name, generator in overlays:
        export_overlay(name, generator)

    print("\nDa tao xong 4 overlay!")


if __name__ == "__main__":
    main()
