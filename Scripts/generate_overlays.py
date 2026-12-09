"""Generate looping overlay assets at 1080p."""
import argparse
from math import cos, sin, tau
from random import Random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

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


def drifting_lights(style):
    dust = style == "gold_dust"
    rng = Random(style)
    count = 95 if dust else 24
    particles = []
    for _ in range(count):
        if dust:
            x, y = rng.uniform(40, WIDTH - 40), rng.uniform(40, HEIGHT * 0.74)
        else:
            side = rng.choice((0.16, 0.84))
            x = WIDTH * (side + rng.uniform(-0.12, 0.12))
            y = rng.uniform(HEIGHT * 0.25, HEIGHT * 0.84)
        particles.append((x, y, rng.random() * tau, rng.uniform(0.5, 1.0)))

    def render(index):
        theta = tau * (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(frame)
        for x, y, phase, size in particles:
            angle = theta + phase
            left = x + (19 if dust else 30) * sin(angle)
            top = y + (12 if dust else 22) * cos(angle)
            glow = (0.58 + 0.34 * sin(angle + 0.6)) if dust else 0.10 + 0.90 * (0.5 + 0.5 * sin(angle)) ** 3
            radius = (1.6 + 2.4 * size) if dust else (2.4 + 3.1 * size)
            color = (255, 185, 91) if dust else (235, 245, 130)
            rgb = tuple(round(value * glow * size) for value in color)
            draw.ellipse((left-radius, top-radius, left+radius, top+radius), fill=rgb)
        halo = frame.filter(ImageFilter.GaussianBlur(2 if dust else 6))
        return ImageChops.add(frame, halo)

    return render


def low_mist():
    # Compose broad, soft sprites at half resolution. Keep the upper image clear.
    width, height = WIDTH // 2, HEIGHT // 2
    sprite = Image.new("L", (580, 170))
    ImageDraw.Draw(sprite).ellipse((53, 51, 527, 119), fill=93)
    sprite = sprite.filter(ImageFilter.GaussianBlur(26))
    clouds = [(-65, 0, 0.4), (175, 16, 2.1), (480, -6, 4.5), (680, 27, 5.0)]

    def render(index):
        angle = tau * (index % FRAMES) / FRAMES
        mist = Image.new("L", (width, height))
        for left, rise, phase in clouds:
            position = (round(left + 48 * sin(angle + phase)),
                        round(height - 150 + rise + 12 * cos(angle + phase)))
            layer = Image.new("L", mist.size)
            layer.paste(sprite, position)
            mist = ImageChops.add(mist, layer)
        tinted = Image.merge("RGB", (mist.point(lambda x: round(0.79 * x)),
                                     mist.point(lambda x: round(0.9 * x)), mist))
        return tinted.resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)

    return render


def main():
    generators = {
        "orange_bokeh": lambda: make_overlay("orange_bokeh"),
        "rain": lambda: make_overlay("rain"),
        "snow": lambda: make_overlay("snow"),
        "gold_dust": lambda: drifting_lights("gold_dust"),
        "fireflies": lambda: drifting_lights("fireflies"),
        "low_mist": low_mist,
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", metavar="overlay", nargs="*")
    args = parser.parse_args()
    output = PROJECT_ROOT / "assets" / "overlays"
    for name in args.names or generators:
        if name not in generators:
            parser.error(f"unknown overlay {name!r}")
        export_asset(output / (name + ".mp4"), generators[name]())


if __name__ == "__main__":
    main()
