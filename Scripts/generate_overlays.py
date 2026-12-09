"""Generate seamless orange bokeh, rain and snow assets at 1080p."""
from math import cos, sin, tau
from random import Random

from PIL import Image, ImageDraw, ImageFilter

from video_automation.effect_generation import FRAMES, export_asset
from video_automation.paths import PROJECT_ROOT
from video_automation.render_plan import HEIGHT, WIDTH


def make_overlay(style):
    rng = Random(style)
    count = {"orange_bokeh": 28, "rain": 200, "snow": 125}[style]
    particles = [(rng.randrange(WIDTH), rng.randrange(HEIGHT), rng.random(), rng.random(), rng.random())
                 for _ in range(count)]

    def render(index):
        angle = tau * index / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(frame)
        for x, y, size, phase, light in particles:
            theta = angle + tau * phase
            if style == "orange_bokeh":
                left = x + 38 * sin(theta)
                top = y + 52 * cos(theta)
                radius = 9 + 64 * size
                glow = (0.45 + 0.55 * light) * (0.6 + 0.35 * sin(theta))
                rgb = tuple(round(value * glow) for value in (247, 122, 42))
                draw.ellipse((left-radius, top-radius, left+radius, top+radius), fill=rgb)
            elif style == "rain":
                left = (x - WIDTH * index / FRAMES) % WIDTH
                top = (y + HEIGHT * (2 + int(light * 3)) * index / FRAMES) % HEIGHT
                length = 14 + 32 * size
                brightness = round(35 + light * 95)
                draw.line((left, top, left-0.28 * length, top+length),
                          fill=(brightness, brightness, min(255, brightness + 11)), width=1 + int(2 * size))
            else:
                left = (x + 28 * sin(theta)) % WIDTH
                top = (y + HEIGHT * index / FRAMES) % HEIGHT
                radius = 1 + round(4 * size)
                brightness = round(65 + light * 120)
                draw.ellipse((left-radius, top-radius, left+radius, top+radius), fill=(brightness,) * 3)
        if style == "orange_bokeh":
            frame = frame.filter(ImageFilter.GaussianBlur(13))
        return frame

    return render


def main():
    output = PROJECT_ROOT / "assets" / "overlays"
    for name in ("orange_bokeh", "rain", "snow"):
        export_asset(output / (name + ".mp4"), make_overlay(name))


if __name__ == "__main__":
    main()
