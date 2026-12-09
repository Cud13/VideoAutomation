"""Generate 1080p waveform stickers with baked-in placement."""
import argparse
from functools import partial
from math import sin, tau

from PIL import Image, ImageDraw, ImageFilter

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
