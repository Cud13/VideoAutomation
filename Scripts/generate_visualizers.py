"""Generate the 1080p waveform sticker with its baked-in placement."""
from math import sin, tau

from PIL import Image, ImageDraw, ImageFilter

from video_automation.effect_generation import FRAMES, export_asset
from video_automation.paths import PROJECT_ROOT
from video_automation.render_plan import HEIGHT, WIDTH

CENTER_Y = HEIGHT - 130
BARS = 54
BAR_WIDTH = 7
GAP = 8


def waveform(index):
    theta = tau * index / FRAMES
    core = Image.new("RGB", (WIDTH, HEIGHT), "black")
    draw = ImageDraw.Draw(core)
    left = (WIDTH - (BARS * BAR_WIDTH + (BARS - 1) * GAP)) // 2
    for bar in range(BARS):
        phase = bar / BARS
        amplitude = (0.25 + 0.75 * sin(phase * 3.14159265)) * (
            0.4 + 0.32 * sin(3 * theta - 12 * phase) + 0.22 * sin(7 * theta + 21 * phase)
        )
        height = 7 + round(42 * amplitude)
        x = left + bar * (BAR_WIDTH + GAP)
        draw.rounded_rectangle((x, CENTER_Y-height, x+BAR_WIDTH-1, CENTER_Y+height),
                               radius=3, fill=(225, 238, 255))
    return Image.composite(core, core.filter(ImageFilter.GaussianBlur(5)), core.convert("L"))


def main():
    export_asset(PROJECT_ROOT / "assets" / "stickers" / "visualizer_waveform.mp4", waveform)


if __name__ == "__main__":
    main()
