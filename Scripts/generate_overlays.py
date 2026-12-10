"""Generate looping overlay assets at 1080p."""
import argparse
from math import cos, sin, tau
from random import Random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from video_automation.effect_generation import FRAMES, export_asset, export_overlay_mix
from video_automation.paths import PROJECT_ROOT
from video_automation.render_plan import HEIGHT, WIDTH


def make_overlay(style):
    rng = Random(style)
    count = {"orange_bokeh": 28, "rain": 200}[style]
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
            else:
                left = (x - WIDTH * index / FRAMES) % WIDTH
                top = (y + HEIGHT * (2 + int(light * 3)) * index / FRAMES) % HEIGHT
                length = 14 + 32 * size
                brightness = round(35 + light * 95)
                draw.line((left, top, left-0.28 * length, top+length),
                          fill=(brightness, brightness, min(255, brightness + 11)), width=1 + int(2 * size))
        if style == "orange_bokeh":
            frame = frame.filter(ImageFilter.GaussianBlur(13))
        return frame

    return render


def snowfall():
    rng = Random("snowfall")
    flakes = [(rng.randrange(WIDTH), rng.randrange(HEIGHT), rng.random(),
               rng.random() * tau, rng.uniform(7, 15) if i < 26 else rng.uniform(1.4, 3.1), i < 26)
              for i in range(160)]

    def render(index):
        progress = (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(frame)
        for left, top, phase, spin, radius, crystal in flakes:
            age = (progress + phase) % 1
            x = left + 31 * sin(tau * age + spin)
            y = top + (260 if crystal else 170) * age - 130
            level = min(1, age * 7, (1 - age) * 7)
            color = tuple(round(value * level) for value in ((229, 245, 255) if crystal else (143, 166, 188)))
            if not crystal:
                draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=color)
                continue
            for branch in range(6):
                angle = spin + tau * age / 4 + tau * branch / 6
                dx, dy = cos(angle), sin(angle)
                draw.line((x, y, x + radius * dx, y + radius * dy), fill=color, width=2)
                tip_x = x + radius * 0.68 * dx
                tip_y = y + radius * 0.68 * dy
                for fork in (-0.68, 0.68):
                    draw.line((tip_x, tip_y, tip_x - radius * 0.33 * cos(angle + fork),
                               tip_y - radius * 0.33 * sin(angle + fork)), fill=color, width=1)
        return frame

    return render


def golden_dust():
    rng = Random("golden_dust")
    particles = [(rng.uniform(-85, WIDTH + 35), rng.uniform(0, HEIGHT * 0.9),
                  rng.random(), rng.uniform(1.6, 4.4), rng.uniform(0.57, 0.96))
                 for _ in range(205)]

    def render(index):
        progress = (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(frame)
        for left, top, phase, size, strength in particles:
            age = (phase + progress) % 1
            x = left + 190 * age
            y = top - 65 * age + 15 * sin(tau * (age + phase))
            glow = strength * min(1, age * 7, (1 - age) * 7)
            color = tuple(round(value * glow) for value in (255, 194, 76))
            draw.ellipse((x-size, y-size, x+size, y+size), fill=color)
        return frame

    return render


def fireflies():
    rng = Random("fireflies")
    lights = [(rng.uniform(55, WIDTH - 55), rng.uniform(55, HEIGHT - 55),
               rng.random(), rng.uniform(5.0, 10.0), rng.uniform(0.50, 1.0))
              for _ in range(37)]

    def render(index):
        progress = (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(frame)
        for left, top, phase, radius, strength in lights:
            beat = (progress + phase) % 1
            intensity = strength * (0.05 + 0.95 * max(0, cos(tau * beat)) ** 4)
            angle = tau * beat
            x = left + 64 * sin(angle) + 17 * cos(2 * angle)
            y = top + 33 * cos(angle) + 12 * sin(2 * angle)
            color = tuple(round(value * intensity) for value in (208, 255, 77))
            draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=color)
            core = radius * 0.33
            hot = tuple(round(value * intensity) for value in (246, 255, 161))
            draw.ellipse((x-core, y-core, x+core, y+core), fill=hot)
        return ImageChops.add(frame, frame.filter(ImageFilter.GaussianBlur(8)))

    return render


def low_mist():
    width, height = WIDTH // 2, HEIGHT // 2
    rng = Random("wisps")
    horizontal = Image.new("L", (520, 1))
    horizontal.putdata([round(255 * min(1, x / 58, (519 - x) / 58)) for x in range(520)])
    vertical = Image.new("L", (1, 140))
    vertical.putdata([round(255 * min(1, y / 24, (139 - y) / 24)) for y in range(140)])
    feather = ImageChops.multiply(horizontal.resize((520, 140)), vertical.resize((520, 140)))
    layers = []
    bands = [(-105, 17, 0.43), (485, 86, 0.49), (105, 151, 0.65), (595, 211, 0.56),
             (-90, 277, 0.68), (341, 310, 0.63), (52, 386, 0.8), (548, 414, 0.82)]
    for left, top, density in bands:
        raw = Image.new("L", (520, 140))
        draw = ImageDraw.Draw(raw)
        center = rng.uniform(55, 81)
        ribbon = [(x, center + 13 * sin(x / 59) + rng.uniform(-6, 6))
                  for x in range(32, 490, 21)]
        for x, y in ribbon:
            spread = rng.uniform(17, 29)
            draw.ellipse((x-39, y-spread, x+39, y+spread), fill=rng.randrange(83, 153))
        texture = Image.new("L", (21, 7))
        texture.putdata([rng.randrange(62, 230) for _ in range(21 * 7)])
        textured = ImageChops.multiply(raw.filter(ImageFilter.GaussianBlur(14)),
                                       texture.resize(raw.size, Image.Resampling.BICUBIC))
        wisp = ImageChops.multiply(textured, feather).point(lambda value: min(255, round(value * density * 1.35)))
        layers.append((left, top, rng.random() * tau, wisp))

    def render(index):
        theta = tau * (index % FRAMES) / FRAMES
        mist = Image.new("L", (width, height))
        for left, top, phase, wisp in layers:
            position = (round(left + 87 * sin(theta + phase)), round(top + 11 * cos(theta + phase)))
            layer = Image.new("L", mist.size)
            layer.paste(wisp, position)
            mist = ImageChops.add(mist, layer)
        tinted = Image.merge("RGB", (mist.point(lambda x: round(0.85 * x)),
                                     mist.point(lambda x: round(0.94 * x)), mist))
        return tinted.resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)

    return render


def falling_petals():
    rng = Random("rose_petals")
    petals = [(rng.uniform(0, WIDTH), rng.uniform(-85, HEIGHT), rng.uniform(13, 29),
               rng.random(), rng.random() * tau) for _ in range(32)]
    outline = [(-0.82, 0), (-0.53, -0.47), (-0.18, -0.69), (0.28, -0.65),
               (0.70, -0.37), (0.87, 0.10), (0.54, 0.58), (0.10, 0.70), (-0.48, 0.47)]

    def render(index):
        progress = (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(frame)
        for left, top, size, phase, spin in petals:
            age = (progress + phase) % 1
            x = left + 116 * age + 37 * sin(tau * age + spin)
            y = top + 245 * age + 15 * cos(tau * age + spin)
            angle = spin + 0.75 * sin(2 * tau * age + spin)
            dx, dy = cos(angle), sin(angle)
            lift = 0.44 + 0.56 * abs(cos(tau * age + spin))
            level = min(1, age * 7, (1 - age) * 7)
            color = tuple(round(value * level) for value in (254, 105, 162))
            points = [(x + u * size * dx - v * size * lift * dy,
                       y + u * size * dy + v * size * lift * dx) for u, v in outline]
            draw.polygon(points, fill=color)
            sheen = tuple(round(value * level) for value in (255, 185, 216))
            draw.line((points[1], points[2], points[3], points[4]), fill=sheen, width=2)
        return frame

    return render


def blue_glimmers():
    rng = Random("blue_glimmers")
    stars = [(rng.uniform(37, WIDTH - 37), rng.uniform(37, HEIGHT - 37),
              rng.random(), rng.uniform(10, 28)) for _ in range(32)]

    def render(index):
        progress = (index % FRAMES) / FRAMES
        core = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(core)
        for x, y, phase, radius in stars:
            age = (phase + progress) % 1
            pulse = max(0, cos(tau * age)) ** 6
            if pulse < .07:
                continue
            size = radius * (0.47 + 0.53 * pulse)
            arm = max(1, size * .13)
            points = ((x, y-size), (x+arm, y-arm), (x+size*.73, y),
                      (x+arm, y+arm), (x, y+size), (x-arm, y+arm),
                      (x-size*.73, y), (x-arm, y-arm))
            color = tuple(round(value * pulse) for value in (97, 209, 255))
            draw.polygon(points, fill=color)
            center = tuple(round(value * pulse) for value in (212, 244, 255))
            draw.ellipse((x-arm, y-arm, x+arm, y+arm), fill=center)
        return ImageChops.add(core, core.filter(ImageFilter.GaussianBlur(4)))

    return render


def autumn_leaves():
    rng = Random("autumn_leaves")
    colors = [(255, 174, 65), (243, 118, 48), (230, 95, 43), (252, 200, 89)]
    margin = 54
    span = HEIGHT + 2 * margin
    leaves = [
        (rng.randrange(WIDTH), rng.randrange(span), rng.uniform(11, 27),
         rng.random() * tau, rng.choice(colors))
        for _ in range(32)
    ]
    outline = [(-1, 0), (-0.50, -0.56), (-0.16, -0.39), (0.15, -0.68), (0.39, -0.34),
               (0.76, -0.40), (1, 0), (0.63, 0.48), (0.27, 0.35), (-0.08, 0.62), (-0.48, 0.38)]

    def render(index):
        progress = (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(frame)
        for left, top, size, phase, color in leaves:
            angle = tau * progress + phase
            x = left + 48 * sin(angle)
            y = (top + progress * span) % span - margin
            rotation = angle + 0.55 * sin(2 * angle)
            dx, dy = cos(rotation), sin(rotation)
            width = size * (0.26 + 0.74 * abs(cos(2 * angle)))
            points = [(x + u * size * dx - v * width * dy,
                       y + u * size * dy + v * width * dx) for u, v in outline]
            draw.polygon(points, fill=color)
            draw.line((x - 1.14 * size * dx, y - 1.14 * size * dy,
                       x + 0.76 * size * dx, y + 0.76 * size * dy),
                      fill=(255, 218, 132), width=2)
        return frame

    return render


def floating_bubbles():
    rng = Random("floating_bubbles")
    margin = 60
    span = HEIGHT + 2 * margin
    bubbles = [
        (rng.randrange(WIDTH), rng.randrange(span), rng.uniform(11, 38), rng.uniform(0, tau))
        for _ in range(28)
    ]

    def render(index):
        progress = (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(frame)
        for left, bottom, radius, phase in bubbles:
            angle = tau * progress + phase
            x = left + 35 * sin(angle)
            y = (bottom - progress * span) % span - margin
            bounds = (x - radius, y - radius, x + radius, y + radius)
            draw.ellipse(bounds, outline=(83, 180, 227), width=max(2, round(radius / 8)))
            draw.arc(bounds, start=197, end=277, fill=(220, 250, 255), width=max(3, round(radius / 6)))
            draw.arc(bounds, start=25, end=99, fill=(235, 156, 227), width=max(2, round(radius / 9)))
        return frame

    return render


def meteor_trails():
    rng = Random("meteor_trails")
    trails = [
        (rng.uniform(-90, WIDTH - 400), rng.uniform(20, HEIGHT * 0.62),
         (i + rng.random() * 0.5) / 8, rng.uniform(85, 180))
        for i in range(8)
    ]

    def render(index):
        progress = (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(frame)
        for left, top, phase, length in trails:
            travel = ((progress - phase) % 1) / 0.27
            if travel >= 1:
                continue
            glow = sin(tau * travel / 2)
            x = left + (330 + length) * travel
            y = top + (180 + 0.45 * length) * travel
            for section in range(7, 0, -1):
                distance = length * section / 7
                near = distance - length / 7
                intensity = glow * (1.04 - section / 8)
                color = tuple(round(value * intensity) for value in (164, 218, 255))
                draw.line((x - near, y - 0.52 * near, x - distance, y - 0.52 * distance),
                          fill=color, width=max(2, 8 - section))
            draw.ellipse((x - 5, y - 5, x + 5, y + 5),
                         fill=tuple(round(value * glow) for value in (230, 250, 255)))
        return ImageChops.add(frame, frame.filter(ImageFilter.GaussianBlur(5)))

    return render


def sunbeams():
    width, height = WIDTH // 2, HEIGHT // 2
    rays = [(188, 24, 0.7), (356, 31, 2.4), (554, 35, 4.6), (790, 38, 6.1)]
    falloff = Image.linear_gradient("L").resize((width, height), Image.Resampling.BILINEAR)
    falloff = falloff.point(lambda value: round(255 - 0.45 * value))
    falloff = Image.merge("RGB", (falloff, falloff, falloff))

    def render(index):
        theta = tau * (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (width, height))
        draw = ImageDraw.Draw(frame)
        origin = (width * 0.09 + 25 * sin(theta), -48)
        for offset, spread, phase in rays:
            tip = offset + 42 * sin(theta + phase)
            level = 0.73 + 0.23 * cos(theta + phase)
            color = tuple(round(value * level) for value in (201, 177, 109))
            draw.polygon((origin, (tip - spread, height + 54), (tip + spread, height + 54)), fill=color)
        softened = frame.filter(ImageFilter.GaussianBlur(9))
        return ImageChops.multiply(softened, falloff).resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)

    return render


def warm_light_leaks():
    width, height = WIDTH // 2, HEIGHT // 2

    def render(index):
        theta = tau * (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (width, height))
        draw = ImageDraw.Draw(frame)
        for x, phase, color in ((-24, 0.0, (234, 75, 38)), (width + 16, 2.9, (244, 131, 32))):
            y = height * (0.48 + 0.47 * sin(theta + phase))
            width_reach = 128 + 81 * (0.5 + 0.5 * cos(theta + phase))
            glow = 0.43 + 0.41 * (0.5 + 0.5 * sin(theta + phase + 1.2))
            draw.ellipse((x-width_reach, y-133, x+width_reach, y+133),
                         fill=tuple(round(value * glow) for value in color))
            draw.ellipse((x-48, y-70, x+48, y+70),
                         fill=tuple(round(value * glow) for value in (255, 188, 95)))
        return frame.filter(ImageFilter.GaussianBlur(36)).resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)

    return render


def main():
    generators = {
        "orange_bokeh": lambda: make_overlay("orange_bokeh"),
        "rain": lambda: make_overlay("rain"),
        "snow": snowfall,
        "gold_dust": golden_dust,
        "fireflies": fireflies,
        "low_mist": low_mist,
        "falling_petals": falling_petals,
        "blue_glimmers": blue_glimmers,
        "autumn_leaves": autumn_leaves,
        "floating_bubbles": floating_bubbles,
        "meteor_trails": meteor_trails,
        "sunbeams": sunbeams,
        "warm_light_leaks": warm_light_leaks,
    }
    mixes = {
        "golden_hour_mix": ("sunbeams", "gold_dust", 0.93),
        "firefly_mist_mix": ("low_mist", "fireflies", 1.0),
        "petals_warm_glow_mix": ("falling_petals", "warm_light_leaks", 0.72),
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", metavar="overlay", nargs="*")
    args = parser.parse_args()
    output = PROJECT_ROOT / "assets" / "overlays"
    for name in args.names or (*generators, *mixes):
        destination = output / (name + ".mp4")
        if name in generators:
            export_asset(destination, generators[name]())
        elif name in mixes:
            background, accent, opacity = mixes[name]
            export_overlay_mix(destination, output / (background + ".mp4"),
                               output / (accent + ".mp4"), opacity)
        else:
            parser.error(f"unknown overlay {name!r}")


if __name__ == "__main__":
    main()
