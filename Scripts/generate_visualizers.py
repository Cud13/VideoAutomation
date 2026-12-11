"""Generate 1080p waveform stickers with baked-in placement."""
import argparse
from functools import partial
from math import cos, pi, sin, tau

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from video_automation.effect_generation import FRAMES, export_asset
from video_automation.paths import PROJECT_ROOT
from video_automation.render_plan import HEIGHT, WIDTH

CENTER_Y = HEIGHT - 130
BARS = 54
BAR_WIDTH = 7
GAP = 8
WAVEFORM_SCALE = 1.5


def waveform(index, *, bars=BARS, bar_width=BAR_WIDTH, gap=GAP,
             color=(225, 238, 255), height_scale=1.0):
    theta = tau * (index % FRAMES) / FRAMES
    core = Image.new("RGB", (WIDTH, HEIGHT), "black")
    draw = ImageDraw.Draw(core)
    span = bars * bar_width + (bars - 1) * gap
    left = (WIDTH - span * WAVEFORM_SCALE) / 2
    for bar in range(bars):
        phase = bar / bars
        amplitude = (0.25 + 0.75 * sin(phase * 3.14159265)) * (
            0.4 + 0.32 * sin(3 * theta - 12 * phase) + 0.22 * sin(7 * theta + 21 * phase)
        )
        height = round(max(2, round((7 + 42 * amplitude) * height_scale)) * WAVEFORM_SCALE)
        x = left + bar * (bar_width + gap) * WAVEFORM_SCALE
        start = round(x)
        end = round(x + bar_width * WAVEFORM_SCALE) - 1
        draw.rounded_rectangle((start, CENTER_Y-height, end, CENTER_Y+height),
                               radius=(end - start + 1) // 2, fill=color)
    return Image.composite(core, core.filter(ImageFilter.GaussianBlur(5)), core.convert("L"))


def thick_ivory(frame_number):
    time = tau * (frame_number % FRAMES) / FRAMES
    width, height, scale = 1100, 162, 2
    center_y = HEIGHT - 135
    count, pitch, bar_width = 41, 25.2, 16
    core = Image.new("RGB", (width * scale, height * scale))
    draw = ImageDraw.Draw(core)
    bar_y = height * scale / 2
    radius = bar_width * scale / 2
    breath = 0.49 + 0.15 * sin(2 * time - 0.33) + 0.08 * sin(3 * time + 0.4)

    for index in range(count):
        position = 2 * index / (count - 1) - 1
        envelope = cos(pi * position / 2) ** 1.15
        phrase = 0.14 * sin(3 * time - 8.6 * position) + 0.085 * cos(4 * time + 13.5 * position)
        detail = 0.074 * sin(21 * position + 2 * time) + 0.042 * cos(30 * position - 3 * time)
        level = breath + phrase + detail
        half_height = 8 + envelope * (12 + 43 * level)
        bar_x = (width / 2 + (index - (count - 1) / 2) * pitch) * scale
        cream = tuple(round(channel * (0.83 + 0.17 * envelope)) for channel in (247, 237, 217))
        draw.rounded_rectangle(
            (bar_x - radius, bar_y - half_height * scale,
             bar_x + radius, bar_y + half_height * scale),
            radius=radius,
            fill=cream,
        )
    core = core.resize((width, height), Image.Resampling.LANCZOS)
    bloom = core.filter(ImageFilter.GaussianBlur(4.2)).point(lambda value: round(value * 0.16))
    frame = Image.new("RGB", (WIDTH, HEIGHT))
    frame.paste(ImageChops.add(core, bloom), ((WIDTH - width) // 2, center_y - height // 2))
    return frame


def main():
    variants = {
        "visualizer_waveform": waveform,
        "visualizer_thin_white": partial(waveform, bars=62, bar_width=3, gap=9,
                                         color=(245, 248, 255), height_scale=0.67),
        "visualizer_warm_gold": partial(waveform, bars=54, bar_width=6, gap=9,
                                        color=(255, 192, 97), height_scale=0.9),
        "visualizer_thick_white": partial(waveform, bars=42, bar_width=14, gap=7,
                                          color=(242, 248, 255), height_scale=1.25),
        "visualizer_thick_cyan": partial(waveform, bars=36, bar_width=17, gap=6,
                                         color=(118, 235, 255), height_scale=1.1),
        "visualizer_thick_ivory": thick_ivory,
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", metavar="sticker", nargs="*")
    args = parser.parse_args()
    output = PROJECT_ROOT / "assets" / "stickers"
    for name in args.names or variants:
        if name not in variants:
            parser.error(f"unknown sticker {name!r}")
        export_asset(output / (name + ".mp4"), variants[name])


if __name__ == "__main__":
    main()
