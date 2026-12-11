"""Generate looping overlay assets at 1080p."""
import argparse
from math import atan2, cos, exp, hypot, sin, tau
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from video_automation.effect_generation import FRAMES, SECONDS, export_asset, export_overlay_mix
from video_automation.paths import PROJECT_ROOT
from video_automation.render_plan import FPS, HEIGHT, WIDTH


def add_light(frame, sprite, x, y):
    """Add a black-backed light sprite without covering light from other particles."""
    left = round(x - sprite.width / 2)
    top = round(y - sprite.height / 2)
    region = frame.crop((left, top, left + sprite.width, top + sprite.height))
    frame.paste(ImageChops.add(region, sprite), (left, top))


def orange_bokeh():
    rng = Random("orange_bokeh")
    particles = [(rng.randrange(WIDTH), rng.randrange(HEIGHT), rng.random(),
                  rng.random(), rng.random()) for _ in range(28)]

    def render(index):
        angle = tau * (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(frame)
        for x, y, size, phase, light in particles:
            theta = angle + tau * phase
            left = x + 38 * sin(theta)
            top = y + 52 * cos(theta)
            radius = 9 + 64 * size
            glow = (0.45 + 0.55 * light) * (0.6 + 0.35 * sin(theta))
            rgb = tuple(round(value * glow) for value in (247, 122, 42))
            draw.ellipse((left-radius, top-radius, left+radius, top+radius), fill=rgb)
        return frame.filter(ImageFilter.GaussianBlur(13))

    return render


def rain():
    rng = Random("layered_rain")
    margin = 90
    span = HEIGHT + 2 * margin
    streaks = []
    for length, width, light in ((21, 0.9, 105), (40, 1.5, 144), (61, 2.2, 172)):
        scale = 4
        sprite = Image.new("RGB", (round(length * 0.32 + 8) * scale, (length + 8) * scale))
        draw = ImageDraw.Draw(sprite)
        for part in range(20):
            start, end = length * part / 20, length * (part + 1) / 20
            brightness = round(light * sin(tau * (part + 0.5) / 40) ** 1.45)
            draw.line(((4 + 0.32 * (length - start)) * scale, (4 + start) * scale,
                       (4 + 0.32 * (length - end)) * scale, (4 + end) * scale),
                      fill=(brightness, round(brightness * 1.06), round(brightness * 1.14)),
                      width=max(1, round(width * scale * (0.38 + 0.62 * part / 19))))
        streaks.append(sprite.resize((sprite.width // scale, sprite.height // scale), Image.Resampling.LANCZOS))
    drops = [(rng.randrange(WIDTH), rng.randrange(span), rng.random() * tau, rng.choices(
        (0, 1, 2), weights=(62, 29, 9), k=1)[0]) for _ in range(235)]

    def render(index):
        progress = (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        for left, height, phase, depth in drops:
            y = (height + span * (2 + depth) * progress) % span - margin
            x = left + (11 + 8 * depth) * sin(tau * progress + phase)
            add_light(frame, streaks[depth], x, y)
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
    count = 78
    lights = [(rng.uniform(55, WIDTH - 55), rng.uniform(55, HEIGHT - 55),
               (i + rng.random()) / count, rng.choice((5, 7, 9, 11)), rng.uniform(0.55, 1.0))
              for i in range(count)]
    glows = {}
    for radius in (5, 7, 9, 11):
        side = 6 * radius + 1
        glow = Image.new("RGB", (side, side))
        pixels = []
        for y in range(side):
            for x in range(side):
                distance = hypot(x - 3 * radius, y - 3 * radius) / radius
                core = exp(-3.5 * distance * distance)
                halo = exp(-1.25 * distance * distance)
                pixels.append((round(192 * core + 50 * halo), round(206 * core + 49 * halo),
                               round(84 * core + 15 * halo)))
        glow.putdata(pixels)
        glows[radius] = glow

    def render(index):
        progress = (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        for left, top, phase, radius, strength in lights:
            beat = (progress + phase) % 1
            pulse = 0.09 + 0.91 * max(0, cos(tau * beat)) ** 1.6
            angle = tau * beat
            x = left + 64 * sin(angle) + 17 * cos(2 * angle)
            y = top + 33 * cos(angle) + 12 * sin(2 * angle)
            intensity = strength * pulse
            if intensity > 0.05:
                add_light(frame, glows[radius].point(lambda value: round(value * intensity)), x, y)
        return frame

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
               rng.random(), rng.random() * tau, i % 3) for i in range(32)]
    side = 160
    outline = []
    for step in range(96):
        angle = tau * step / 96
        width = 0.78 + 0.22 * cos(angle)
        outline.append((80 + 67 * cos(angle), 79 + 52 * sin(angle) * width + 7 * cos(2 * angle)))

    mask = Image.new("L", (side, side))
    ImageDraw.Draw(mask).polygon(outline, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(0.9))
    textures = []
    for rose in ((226, 106, 150), (232, 132, 176), (220, 90, 132)):
        sprite = Image.new("RGB", (side, side))
        pixels = []
        for y in range(side):
            for x in range(side):
                bend = exp(-((y - 35 - 13 * sin(x / 36)) / 26) ** 2)
                edge = x / side
                pixels.append(tuple(round(value * (0.64 + 0.22 * edge) + 45 * bend) for value in rose))
        sprite.putdata(pixels)
        textures.append(Image.composite(sprite, Image.new("RGB", sprite.size), mask))

    def render(index):
        progress = (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        for left, top, size, phase, spin, variant in petals:
            age = (progress + phase) % 1
            x = left + 116 * age + 37 * sin(tau * age + spin)
            y = top + 245 * age + 15 * cos(tau * age + spin)
            angle = spin + 0.75 * sin(2 * tau * age + spin)
            lift = 0.28 + 0.72 * abs(cos(tau * age + spin))
            level = min(1, age * 7, (1 - age) * 7)
            sprite = textures[variant].resize((round(2.25 * size), max(1, round(2.25 * size * lift))),
                                              Image.Resampling.LANCZOS)
            sprite = sprite.rotate(-angle * 360 / tau, resample=Image.Resampling.BICUBIC, expand=True)
            add_light(frame, sprite.point(lambda value: round(value * level)), x, y)
        return frame

    return render


def blue_glimmers():
    rng = Random("blue_glimmers")
    count = 45
    stars = [(rng.uniform(37, WIDTH - 37), rng.uniform(37, HEIGHT - 37),
              (i + rng.random()) / count, rng.uniform(10, 28)) for i in range(count)]

    def render(index):
        progress = (index % FRAMES) / FRAMES
        core = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(core)
        for x, y, phase, radius in stars:
            age = (phase + progress) % 1
            pulse = max(0, cos(tau * age)) ** 4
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
    rng = Random("soap_bubbles")
    margin = 72
    span = HEIGHT + 2 * margin
    sizes = (10, 16, 22, 30, 39)
    sprites = {}
    scale = 3
    for radius in sizes:
        radius_high = radius * scale
        center = radius_high + 3 * scale
        side = 2 * center + 1
        bubble = Image.new("RGB", (side, side))
        pixels = []
        for y in range(side):
            for x in range(side):
                u = (x - center) / radius_high
                v = (y - center) / radius_high
                distance = hypot(u, v)
                angle = atan2(v, u)
                rim = exp(-((distance - 0.96) / 0.065) ** 2)
                crescent = max(0, cos(angle + 2.2)) ** 3
                color_shift = 0.5 + 0.5 * cos(angle - 0.78)
                gleam = exp(-((u + 0.39) / 0.23) ** 2 - ((v + 0.64) / 0.12) ** 2)
                glint = 26 * exp(-((u - 0.43) / 0.19) ** 2 - ((v - 0.65) / 0.11) ** 2)
                light = 72 * crescent * rim + 149 * gleam + glint
                pixels.append((round(light + rim * (34 + 39 * color_shift)),
                               round(light + rim * (53 + 9 * color_shift)),
                               round(light + rim * 79)))
        bubble.putdata(pixels)
        sprites[radius] = bubble.resize((round(side / scale),) * 2, Image.Resampling.LANCZOS)
    count = 34
    bubbles = [(rng.randrange(WIDTH), (i + rng.random()) * span / count,
                rng.choice(sizes), rng.uniform(0, tau)) for i in range(count)]

    def render(index):
        progress = (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        for left, bottom, radius, phase in bubbles:
            angle = tau * progress + phase
            x = left + (21 + radius * 0.68) * sin(angle)
            y = (bottom - progress * span) % span - margin
            add_light(frame, sprites[radius], x, y)
        return frame

    return render


def meteor_trails():
    rng = Random("meteor_trails")
    count = 11
    trails = [
        (rng.uniform(95, WIDTH - 540), rng.uniform(20, HEIGHT * 0.62),
         (i + rng.random() * 0.5) / count, rng.uniform(85, 180))
        for i in range(count)
    ]

    def render(index):
        progress = (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(frame)
        for left, top, phase, length in trails:
            travel = ((progress - phase) % 1) / 0.30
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



def butterfly_flight():
    rng = Random("butterfly_flight")
    sprites = {}
    scale = 3
    side = 128 * scale
    palettes = ((240, 155, 70), (154, 202, 242), (229, 179, 118))
    for variant, color in enumerate(palettes):
        for pose in range(8):
            spread = 0.36 + 0.64 * pose / 7
            image = Image.new("RGB", (side, side))
            draw = ImageDraw.Draw(image)
            for direction in (-1, 1):
                for center_x, center_y, radius_x, radius_y, shade in (
                    (22, 9, 20, 16, 0.63), (26, -13, 26, 21, 1.0),
                ):
                    wing = []
                    for step in range(64):
                        theta = tau * step / 64
                        x = center_x + radius_x * cos(theta)
                        y = center_y + radius_y * sin(theta) - 0.32 * x
                        wing.append(((64 + direction * x * spread) * scale, (64 + y) * scale))
                    draw.polygon(wing, fill=tuple(round(channel * shade * 0.44) for channel in color))
                    inner = [(64 * scale + 0.84 * (x - 64 * scale),
                              (64 + center_y) * scale + 0.84 * (y - (64 + center_y) * scale)) for x, y in wing]
                    draw.polygon(inner, fill=tuple(round(channel * shade) for channel in color))
                for offset in (21, 34):
                    x = (64 + direction * offset * spread) * scale
                    y = (36 + offset * -0.12) * scale
                    draw.ellipse((x-2.2*scale, y-1.5*scale, x+2.2*scale, y+1.5*scale),
                                 fill=tuple(min(255, channel + 40) for channel in color))
            draw.ellipse((62*scale, 43*scale, 66*scale, 69*scale), fill=(210, 180, 125))
            sprites[variant, pose] = image.resize((128, 128), Image.Resampling.LANCZOS)
    butterflies = [(rng.randrange(110, WIDTH - 110), rng.randrange(140, HEIGHT - 150), rng.random() * tau,
                    rng.uniform(60, 98), i % len(palettes)) for i in range(11)]

    def render(index):
        angle = tau * (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        for left, top, phase, size, variant in butterflies:
            t = angle + phase
            x = left + 86 * sin(t) + 15 * sin(3 * t)
            y = top + 42 * cos(t) + 14 * cos(2 * t)
            pose = min(7, round(7 * abs(cos(5 * angle + phase))))
            sprite = sprites[variant, pose].resize((round(size),) * 2, Image.Resampling.LANCZOS)
            sprite = sprite.rotate(25 * sin(t), resample=Image.Resampling.BICUBIC, expand=True)
            add_light(frame, sprite, x, y)
        return frame

    return render


def rain_on_glass():
    rng = Random("rain_on_glass")
    sizes = (7, 10, 14, 19)
    sprites = {}
    for radius in sizes:
        width, height = 4 * radius + 1, 5 * radius + 1
        image = Image.new("RGB", (width, height))
        pixels = []
        for y in range(height):
            v = (y - 2.5 * radius) / (1.55 * radius)
            for x in range(width):
                u = (x - 2 * radius) / radius
                distance = hypot(u / (0.86 + 0.20 * max(-1, min(1, v))), v)
                edge = exp(-((distance - 0.97) / 0.085) ** 2)
                reflection = exp(-((u + 0.28) / 0.24) ** 2 - ((v + 0.56) / 0.16) ** 2)
                level = 55 * edge + 174 * reflection
                pixels.append((round(level), round(level + 19 * edge), round(level + 37 * edge)))
        image.putdata(pixels)
        sprites[radius] = image
    drops = [(rng.randrange(30, WIDTH - 30), rng.randrange(65, HEIGHT - 180),
              rng.choice(sizes), rng.random(), i % 3 == 0) for i in range(43)]

    def render(index):
        progress = (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(frame)
        for left, top, radius, phase, slides in drops:
            age = (progress + phase) % 1
            if not slides:
                add_light(frame, sprites[radius], left, top)
                continue
            descent = 192 * age * age
            pulse = min(1, age * 6, (1 - age) * 6)
            x = left + 5 * sin(tau * age)
            y = top + descent
            for portion in range(3, 0, -1):
                level = round(68 * pulse * (1 - portion / 4))
                segment = min(16, descent / 4)
                draw.line((x, y-segment*portion, x, y-segment*(portion-1)),
                          fill=(level, level + round(8*pulse), level + round(17*pulse)), width=2)
            add_light(frame, sprites[radius].point(lambda value: round(value * pulse)), x, y)
        return frame

    return render


def water_reflections():
    width, height = 320, 180

    def render(index):
        theta = tau * (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (width, height))
        values = []
        for y in range(height):
            depth = min(1, max(0, (y - 27) / 97))
            bend = 0.72 * sin(y * 0.13 + theta)
            wave_y = y * 0.097 + 0.8 * sin(theta)
            for x in range(width):
                ridge = (sin(x * 0.094 + bend + 0.48 * sin(theta)) +
                         sin(wave_y + 0.88 * sin(x * 0.059 - theta)) +
                         0.32 * sin(x * 0.12 - y * 0.11 + theta))
                edge = exp(-((ridge - 0.17) / 0.12) ** 2)
                strength = depth * edge * (0.52 + 0.22 * sin(x * 0.024 + y * 0.033 + theta))
                values.append(tuple(round(channel * strength) for channel in (71, 177, 198)))
        frame.putdata(values)
        return frame.filter(ImageFilter.GaussianBlur(0.45)).resize((WIDTH, HEIGHT), Image.Resampling.BICUBIC)

    return render


def aurora_curtains():
    width, height = 480, 270

    def render(index):
        theta = tau * (index % FRAMES) / FRAMES
        frame = Image.new("RGB", (width, height))
        for base, phase, tint in ((76, 0.4, (43, 196, 136)), (110, 2.9, (91, 122, 205))):
            ribbon = Image.new("RGB", (width, height))
            draw = ImageDraw.Draw(ribbon)
            for x in range(0, width, 2):
                wave = x * 0.015 + phase + theta
                y = base + 19 * sin(wave) + 10 * sin(2 * wave + 1.2)
                tall = 36 + 14 * (0.5 + 0.5 * sin(wave * 2 + phase))
                glimmer = 0.60 + 0.18 * sin(wave * 4) + 0.14 * sin(wave * 9)
                horizontal = min(1, (x + 30) / 92, (width - x + 30) / 92)
                for band in range(9):
                    fade = (band + 1) / 9
                    color = tuple(round(channel * fade ** 2 * glimmer * horizontal) for channel in tint)
                    top = y - tall + tall * band / 9
                    draw.rectangle((x, top, x + 1, top + tall / 9 + 1), fill=color)
            frame = ImageChops.add(frame, ribbon.filter(ImageFilter.GaussianBlur(3)))
        return frame.resize((WIDTH, HEIGHT), Image.Resampling.BICUBIC)

    return render


def ease(value):
    value = min(1.0, max(0.0, value))
    return value * value * (3 - 2 * value)


def tint(rgb, strength):
    return tuple(round(channel * min(1, max(0, strength))) for channel in rgb)


def crooked_path(start, end, depth, roughness, rng):
    if not depth:
        return [start, end]
    x, y = start
    xx, yy = end
    fraction = rng.uniform(0.34, 0.66)
    bend = rng.uniform(-roughness, roughness)
    middle = (x + (xx - x) * fraction - (yy - y) * bend,
              y + (yy - y) * fraction + (xx - x) * bend)
    left = crooked_path(start, middle, depth - 1, roughness * 0.95, rng)
    right = crooked_path(middle, end, depth - 1, roughness * 0.95, rng)
    return left[:-1] + right


def lightning_channels(start, end, seed):
    rng = Random(seed)
    principal = crooked_path(start, end, 7, 0.23, rng)
    lines = [(principal, 3.6, 1.0)]
    for index, direction in ((17, -1), (34, 1), (47, -1), (65, 1), (77, -1), (96, 1)):
        x, y = principal[index]
        tip = x + direction * rng.uniform(125, 248), y + rng.uniform(70, 166)
        branch = crooked_path((x, y), tip, 5, 0.27, rng)
        lines.append((branch, rng.uniform(1.5, 2.5), rng.uniform(0.48, 0.76)))
        for fork_idx in (8, 15):
            fx, fy = branch[fork_idx]
            point = fx + direction * rng.uniform(22, 67), fy + rng.uniform(26, 75)
            lines.append((crooked_path((fx, fy), point, 3, 0.23, rng), 1.1, rng.uniform(0.25, 0.52)))

    ground = Image.new("RGB", (WIDTH, HEIGHT))
    veins = ImageDraw.Draw(ground)
    for points, width, light in reversed(lines):
        for index, (a, b) in enumerate(zip(points, points[1:])):
            thin = 1 - 0.70 * index / len(points)
            color = tint((222, 229, 255), light * (0.86 + 0.14 * thin))
            veins.line((*a, *b), fill=color, width=max(1, round(width * thin)))
    halo = ground.filter(ImageFilter.GaussianBlur(3.5)).point(lambda value: min(255, round(value * 2.9)))
    return ImageChops.add(ground, halo)


def cloud_glow(anchor, seed):
    rng = Random(seed)
    # Rounded cloud banks, broken up by soft fine texture at the edge.
    shape = Image.new("L", (WIDTH // 4, HEIGHT // 4))
    x, y = anchor[0] // 4, anchor[1] // 4
    for _ in range(27):
        left = x + rng.gauss(0, 48)
        top = y + rng.gauss(0, 16)
        width, height = rng.uniform(12, 53), rng.uniform(7, 23)
        distance = hypot((left - x) / 112, (top - y) / 34)
        level = round((0.6 + 0.4 * rng.random()) * 210 * max(0, 1 - distance * 0.47))
        orb = Image.new("L", shape.size)
        ImageDraw.Draw(orb).ellipse((left - width, top - height, left + width, top + height), fill=level)
        shape = ImageChops.lighter(shape, orb)
    shape = shape.filter(ImageFilter.GaussianBlur(4.2))
    texture = Image.new("L", (24, 17))
    texture.putdata([rng.randrange(85, 255) for _ in range(texture.width * texture.height)])
    texture = texture.resize(shape.size, Image.Resampling.BICUBIC)
    shape = ImageChops.multiply(shape, texture).resize((WIDTH, HEIGHT), Image.Resampling.BICUBIC)
    return ImageOps.colorize(shape, (0, 0, 0), (93, 122, 195))


def make_thunderstorm(destination):
    """Bake four lightning strikes and the existing rain into one overlay."""
    patterns = (
        (0.44, (447, 64), (675, 409), "left_cloud"),
        (1.88, (1545, 42), (1330, 376), "outer_right_cloud"),
        (3.29, (971, 71), (730, 355), "center_cloud"),
        (4.77, (1329, 50), (1210, 362), "right_cloud"),
    )
    events = [(delay, lightning_channels(start, end, seed), cloud_glow(start, seed))
              for delay, start, end, seed in patterns]

    def render(number):
        seconds = (number % FRAMES) / FPS
        result = Image.new("RGB", (WIDTH, HEIGHT))
        for delay, channels, clouds in events:
            time = (seconds - delay) % SECONDS
            if time >= 1.25:
                continue
            cloud_power = ease(time / 0.23) * (1 - ease((time - 0.26) / 0.95))
            strike_power = ease((time - 0.12) / 0.12) * (1 - ease((time - 0.29) / 0.40))
            cloud_light = clouds.point(lambda value: round(value * cloud_power))
            forks = channels.point(lambda value: round(value * strike_power))
            result = ImageChops.add(result, ImageChops.add(cloud_light, forks))
        return result

    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".va-lightning-") as directory:
        strikes = Path(directory) / "lightning.mp4"
        export_asset(strikes, render)
        export_overlay_mix(destination, strikes, destination.with_name("rain.mp4"), 1)


def refracted_glow(colors, phase):
    """Make an irregular, very soft reflection with overlapping color lobes."""
    width, height = 230, 150
    values = []
    for row in range(height):
        y = 2 * row / (height - 1) - 1
        for column in range(width):
            x = 2 * column / (width - 1) - 1
            fold = 0.26 * sin(2.85 * x + phase) + 0.12 * sin(5.9 * x - phase) + 0.11 * x
            cross = y - fold + 0.07 * sin(6 * y + 4.4 * x)
            feather = ease((1 - x * x - y * y) / 0.95)
            r, g, b = 0.0, 0.0, 0.0
            for cx, cy, spread_x, spread_y, color in colors:
                distance = ((x - cx) / spread_x)**2 + ((cross - cy) / spread_y)**2
                level = feather * exp(-1.3 * distance)
                r += color[0] * level
                g += color[1] * level
                b += color[2] * level
            grain = 0.92 + 0.05 * sin(x * 17 + y * 13 + phase) + 0.03 * cos(y * 21 - x * 11)
            values.append(tuple(round(min(152, channel * grain)) for channel in (r, g, b)))
    shape = Image.new("RGB", (width, height))
    shape.putdata(values)
    return shape.filter(ImageFilter.GaussianBlur(4.9))


def prism_sweep():
    cool_pink = refracted_glow((
        (-0.41, 0.13, 0.62, 0.47, (85, 38, 73)),
        (0.10, 0.06, 0.61, 0.48, (30, 77, 99)),
        (0.50, -0.36, 0.57, 0.57, (17, 79, 73)),
        (0.19, -0.22, 0.77, 0.24, (21, 28, 48)),
    ), 0.17)
    amber_blue = refracted_glow((
        (-0.43, -0.25, 0.65, 0.57, (89, 61, 35)),
        (0.35, 0.25, 0.59, 0.57, (27, 64, 93)),
        (0.01, 0.24, 0.77, 0.24, (35, 31, 49)),
        (0.38, -0.16, 0.50, 0.44, (74, 34, 51)),
    ), 1.80)
    turquoise = refracted_glow((
        (-0.26, -0.18, 0.68, 0.59, (35, 90, 92)),
        (0.51, 0.27, 0.61, 0.48, (47, 36, 86)),
        (-0.04, 0.40, 0.64, 0.30, (72, 62, 24)),
    ), 3.67)
    work_size = WIDTH // 2, HEIGHT // 2
    reflections = (
        # Wide off-screen placements keep the vignette diffuse across the rim.
        (cool_pink, 17, 151, 536, 350, 32, 0.20, 1.0),
        (amber_blue, 549, -55, 649, 330, -13, 2.50, 0.78),
        (turquoise, 937, 297, 525, 370, -37, 4.18, 0.97),
        (amber_blue, 251, 543, 604, 311, 10, 5.56, 0.71),
    )

    def render(frame_number):
        time = tau * (frame_number % FRAMES) / FRAMES
        canvas = Image.new("RGB", work_size)
        for sprite, x, y, width, height, angle, delay, strength in reflections:
            theta = time + delay
            stretch = 1 + 0.13 * sin(theta)
            depth = 1 + 0.11 * cos(theta - 0.84)
            dx = 93 * cos(theta) + 17 * cos(2 * theta)
            dy = 58 * sin(theta) + 12 * sin(2 * theta)
            field = sprite.resize((round(width * stretch), round(height * depth)), Image.Resampling.BICUBIC)
            field = field.rotate(angle + 14 * cos(theta), expand=True, resample=Image.Resampling.BICUBIC)
            level = strength * (0.70 + 0.30 * (0.5 + 0.5 * cos(theta + 0.65)))
            field = field.point(lambda channel: round(channel * level))
            left = round(x + dx - field.width / 2)
            top = round(y + dy - field.height / 2)
            crop = canvas.crop((left, top, left + field.width, top + field.height))
            canvas.paste(ImageChops.screen(crop, field), (left, top))
        return canvas.resize((WIDTH, HEIGHT), Image.Resampling.BICUBIC)

    return render


def fireworks():
    blooms = (
        (0.23, (400, 270), 202, (255, 128, 156), (255, 223, 158), "rose", 34),
        (0.68, (1340, 243), 167, (115, 216, 250), (176, 234, 255), "blue", 31),
        (1.51, (852, 220), 191, (246, 161, 66), (255, 227, 164), "gold", 33),
        (2.05, (1650, 422), 157, (196, 134, 250), (240, 202, 255), "violet", 31),
        (2.83, (258, 392), 143, (111, 231, 188), (184, 255, 204), "mint", 27),
        (3.38, (1119, 351), 227, (255, 145, 85), (255, 221, 151), "coral", 37),
        (4.55, (642, 300), 180, (129, 177, 255), (198, 220, 255), "indigo", 35),
    )
    sprays = []
    for launch, center, span, hue, highlight, seed, count in blooms:
        rng = Random(seed)
        streaks = []
        for rays, ring, delay in ((count, 1.0, 0.01), (count // 2, 0.58, 0.10)):
            for index in range(rays):
                bearing = tau * (index + rng.uniform(-0.38, 0.38)) / rays
                span_scale = rng.uniform(0.73, 1.09)
                duration = rng.uniform(0.90, 1.56)
                lag = delay + rng.uniform(0.00, 0.08)
                x = span * span_scale * ring * cos(bearing)
                y = span * span_scale * ring * sin(bearing)
                hue_offset = rng.uniform(0.71, 1.0) * (0.65 + 0.35 * ring)
                streaks.append((x, y, duration, lag, hue_offset))
        sprays.append((launch, center, hue, highlight, streaks, seed))

    def render(frame_number):
        time = SECONDS * (frame_number % FRAMES) / FRAMES
        soft = Image.new("RGB", (WIDTH, HEIGHT))
        sparks = Image.new("RGB", (WIDTH, HEIGHT))
        bloom_draw = ImageDraw.Draw(soft)
        draw = ImageDraw.Draw(sparks)
        for launch, (ox, oy), hue, highlight, streaks, seed in sprays:
            age = (time - launch) % SECONDS
            if age > 1.72:
                continue
            flash = ease(age / 0.08) * (1 - ease((age - 0.09) / 0.38))
            radius = 13 * flash
            bloom_draw.ellipse((ox - radius, oy - radius, ox + radius, oy + radius),
                               fill=tint(highlight, 0.62 * flash))
            for index, (vx, vy, duration, lag, power) in enumerate(streaks):
                life = (age - lag) / duration
                if not 0 < life < 1:
                    continue
                fade = ease(life * 13) * (1 - ease((life - 0.40) / 0.60)) * power
                trail = 0.35 + 0.032 * (index % 4)
                gravity = 89 if seed == "gold" else 64
                for step in range(14):
                    back = (14 - step) / 14
                    a, b = max(0, life - back * trail), max(0, life - (back - 1 / 14) * trail)
                    if b <= 0:
                        continue
                    outward_a, outward_b = 1 - (1 - a)**1.8, 1 - (1 - b)**1.8
                    px = ox + vx * outward_a
                    py = oy + vy * outward_a + gravity * a**2
                    qx = ox + vx * outward_b
                    qy = oy + vy * outward_b + gravity * b**2
                    strength = fade * (0.18 + 0.82 * (1 - back)**1.22)
                    bloom_draw.line((px, py, qx, qy), fill=tint(hue, 0.88 * strength),
                                    width=round(3 + 7 * (1 - back)))
                    draw.line((px, py, qx, qy), fill=tint(hue, strength), width=1 if back > 0.52 else 2)
                    if step == 13:
                        glint = 0.71 + 0.29 * sin(23 * life + index)
                        r = 1.2 + 0.46 * glint
                        draw.ellipse((qx-r, qy-r, qx+r, qy+r), fill=tint(highlight, fade * glint))
        return ImageChops.add(soft.filter(ImageFilter.GaussianBlur(2.7)), sparks)

    return render


def main():
    generators = {
        "orange_bokeh": orange_bokeh,
        "rain": rain,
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
        "butterfly_flight": butterfly_flight,
        "rain_on_glass": rain_on_glass,
        "water_reflections": water_reflections,
        "aurora_curtains": aurora_curtains,
        "prism_sweep": prism_sweep,
        "fireworks": fireworks,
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
    for name in args.names or (*generators, *mixes, "thunderstorm"):
        destination = output / (name + ".mp4")
        if name in generators:
            export_asset(destination, generators[name]())
        elif name in mixes:
            background, accent, opacity = mixes[name]
            export_overlay_mix(destination, output / (background + ".mp4"),
                               output / (accent + ".mp4"), opacity)
        elif name == "thunderstorm":
            make_thunderstorm(destination)
        else:
            parser.error(f"unknown overlay {name!r}")


if __name__ == "__main__":
    main()
