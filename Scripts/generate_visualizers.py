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


def waveform(index, *, bars=BARS, bar_width=BAR_WIDTH, gap=GAP,
             color=(225, 238, 255), height_scale=1.0):
    theta = tau * (index % FRAMES) / FRAMES
    core = Image.new("RGB", (WIDTH, HEIGHT), "black")
    draw = ImageDraw.Draw(core)
    left = (WIDTH - (bars * bar_width + (bars - 1) * gap)) // 2
    for bar in range(bars):
        phase = bar / bars
        amplitude = (0.25 + 0.75 * sin(phase * 3.14159265)) * (
            0.4 + 0.32 * sin(3 * theta - 12 * phase) + 0.22 * sin(7 * theta + 21 * phase)
        )
        height = max(2, round((7 + 42 * amplitude) * height_scale))
        x = left + bar * (bar_width + gap)
        draw.rounded_rectangle((x, CENTER_Y-height, x+bar_width-1, CENTER_Y+height),
                               radius=bar_width // 2, fill=color)
    return Image.composite(core, core.filter(ImageFilter.GaussianBlur(5)), core.convert("L"))


def main():
    variants = {
        "visualizer_waveform": waveform,
        "visualizer_thin_white": partial(waveform, bars=62, bar_width=3, gap=9,
                                         color=(245, 248, 255), height_scale=0.67),
        "visualizer_warm_gold": partial(waveform, bars=54, bar_width=6, gap=9,
                                        color=(255, 192, 97), height_scale=0.9),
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
