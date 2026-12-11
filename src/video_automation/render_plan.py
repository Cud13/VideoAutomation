"""Frame-accurate segment planning."""
from dataclasses import dataclass
from fractions import Fraction
from math import ceil, lcm

WIDTH = 1920
HEIGHT = 1080
FPS = 30
GOP = 2 * FPS
MIN_LOOP = 30 * FPS
MAX_LOOP = 180 * FPS
FALLBACK_LOOP = 60 * FPS
ZOOM_AMOUNT = 0.04
PAN_ZOOM = 1.08
MOTION_OPTIONS = ("static", "zoom_loop", "pan_horizontal_loop", "pan_vertical_loop", "pan_diagonal_loop")
MAX_LAYERS = 6


@dataclass(frozen=True)
class Segment:
    start: int
    frames: int
    repeat: int
    tail: int


def plan_segments(total_frames: int, images: int, loop: int) -> list[Segment]:
    if loop <= 0 or not 0 < images <= total_frames:
        raise ValueError("Each image needs at least one video frame.")
    base, remainder = divmod(total_frames, images)
    segments = []
    for index in range(images):
        frames = base + (remainder if index == images - 1 else 0)
        repeat, tail = divmod(frames, loop)
        segments.append(Segment(base * index, frames, repeat, tail))
    return segments


def choose_loop(layer_frames: list[int]) -> tuple[int, bool]:
    if any(value <= 0 for value in layer_frames):
        raise ValueError("Invalid effect duration.")
    period = lcm(GOP, *layer_frames)
    loop = ceil(Fraction(MIN_LOOP, period)) * period
    if loop > MAX_LOOP:
        return FALLBACK_LOOP, False
    return loop, True
