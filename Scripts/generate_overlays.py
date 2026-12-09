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
    count = 112 if dust else 52
    particles = []
    for _ in range(count):
        if dust:
            x, y = rng.uniform(40, WIDTH - 40), rng.uniform(40, HEIGHT * 0.74)
        else:
            x = rng.uniform(45, WIDTH - 45)
            y = rng.uniform(45, HEIGHT - 45)
        particles.append((x, y, rng.random() * tau, rng.uniform(0.5, 1.0)))

    def render(index):
        theta = tau * (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(frame)
        for x, y, phase, size in particles:
            angle = theta + phase
            left = x + (31 if dust else 37) * sin(angle)
            top = y + (19 if dust else 28) * cos(angle)
            glow = (0.73 + 0.24 * sin(angle + 0.6)) if dust else 0.18 + 0.82 * (0.5 + 0.5 * sin(angle)) ** 2
            radius = (2.8 + 3.2 * size) if dust else (4.0 + 4.2 * size)
            color = (255, 208, 108) if dust else (244, 255, 160)
            rgb = tuple(round(value * glow * size) for value in color)
            draw.ellipse((left-radius, top-radius, left+radius, top+radius), fill=rgb)
        halo = frame.filter(ImageFilter.GaussianBlur(2 if dust else 6))
        return ImageChops.add(frame, halo)

    return render


def low_mist():
    # Use several heights and vary density so the background remains visible.
    width, height = WIDTH // 2, HEIGHT // 2
    sprite = Image.new("L", (580, 170))
    ImageDraw.Draw(sprite).ellipse((53, 45, 527, 125), fill=116)
    sprite = sprite.filter(ImageFilter.GaussianBlur(26))
    clouds = [(-90, 8, 1.7, 0.50), (540, 74, 5.1, 0.57), (122, 146, 0.4, 0.76),
              (590, 222, 3.2, 0.67), (-115, 265, 2.3, 0.82), (295, 332, 4.5, 0.77),
              (40, height - 138, 5.0, 0.9), (565, height - 130, 1.0, 0.9)]
    wisps = [(left, top, phase, sprite.point(lambda x: round(x * density)))
             for left, top, phase, density in clouds]

    def render(index):
        angle = tau * (index % FRAMES) / FRAMES
        mist = Image.new("L", (width, height))
        for left, top, phase, wisp in wisps:
            position = (round(left + 78 * sin(angle + phase)),
                        round(top + 18 * cos(angle + phase)))
            layer = Image.new("L", mist.size)
            layer.paste(wisp, position)
            mist = ImageChops.add(mist, layer)
        tinted = Image.merge("RGB", (mist.point(lambda x: round(0.79 * x)),
                                     mist.point(lambda x: round(0.9 * x)), mist))
        return tinted.resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)

    return render


def falling_petals():
    rng = Random("petals")
    margin = 32
    particles = [(rng.uniform(0, WIDTH), rng.uniform(0, HEIGHT + 2 * margin),
                  rng.uniform(7, 16), rng.random() * tau, rng.uniform(0.68, 1.0))
                 for _ in range(43)]

    def render(index):
        phase = (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(frame)
        for x, y, size, offset, brightness in particles:
            angle = phase * tau + offset
            cx = x + 37 * sin(angle)
            cy = (y + (HEIGHT + 2 * margin) * phase) % (HEIGHT + 2 * margin) - margin
            angle_x, angle_y = cos(angle), sin(angle)
            width = size * (0.28 + 0.45 * abs(cos(angle * 2)))
            points = [(cx + dx * angle_x - dy * angle_y, cy + dx * angle_y + dy * angle_x)
                      for dx, dy in ((-size, 0), (-size * .4, -width), (size * .45, -width * .8),
                                     (size, 0), (size * .25, width), (-size * .54, width * .72))]
            draw.polygon(points, fill=tuple(round(value * brightness) for value in (255, 140, 184)))
        return frame

    return render


def blue_glimmers():
    rng = Random("blue_glimmers")
    glimmers = [(rng.uniform(25, WIDTH - 25), rng.uniform(25, HEIGHT - 25),
                 rng.random() * tau, rng.uniform(0.5, 1.0)) for _ in range(60)]

    def render(index):
        theta = tau * (index % FRAMES) / FRAMES
        core = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(core)
        for x, y, phase, strength in glimmers:
            angle = theta + phase
            x += 29 * cos(angle)
            y += 21 * sin(angle)
            intensity = strength * (0.24 + 0.76 * (0.5 + 0.5 * sin(2 * theta + phase)) ** 2)
            radius = 2 + 7 * intensity
            rgb = tuple(round(value * intensity) for value in (130, 218, 255))
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=rgb)
        return ImageChops.add(core, core.filter(ImageFilter.GaussianBlur(9)))

    return render


def main():
    generators = {
        "orange_bokeh": lambda: make_overlay("orange_bokeh"),
        "rain": lambda: make_overlay("rain"),
        "snow": lambda: make_overlay("snow"),
        "gold_dust": lambda: drifting_lights("gold_dust"),
        "fireflies": lambda: drifting_lights("fireflies"),
        "low_mist": low_mist,
        "falling_petals": falling_petals,
        "blue_glimmers": blue_glimmers,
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
