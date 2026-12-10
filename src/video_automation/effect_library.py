"""Load an expandable effect manifest and resolve seeded job choices."""
from dataclasses import dataclass
from fractions import Fraction
import json
import math
from pathlib import Path
import random
import secrets
from subprocess import TimeoutExpired

from PySide6.QtCore import QObject, QRunnable, Signal

from .ffmpeg_service import find_tools, probe
from .jobs import NONE, RANDOM
from .paths import PROJECT_ROOT
from .render_pipeline import Layer
from .render_plan import FPS, HEIGHT, MOTION_OPTIONS, WIDTH

DEFAULT_MANIFEST = PROJECT_ROOT / "config" / "effects.json"
BLENDS = {"screen", "addition", "lighten", "normal", "multiply", "overlay"}


@dataclass(frozen=True)
class Effect:
    id: str
    kind: str
    title: str
    layer: Layer | None = None


def load_layer(row, root, tools):
    path = (root / row["path"]).resolve()
    blend = row.get("blend", "screen")
    opacity = float(row.get("opacity", 1.0))
    contrast = float(row.get("contrast", 0.0))
    color_strength = float(row.get("color_strength", 0.0))
    if blend not in BLENDS or not math.isfinite(opacity) or not 0 <= opacity <= 1:
        raise ValueError("invalid blend mode or opacity")
    if not math.isfinite(contrast) or not 0 <= contrast <= 1:
        raise ValueError("contrast must be between 0 and 1")
    if not math.isfinite(color_strength) or not 0 <= color_strength <= 1:
        raise ValueError("color strength must be between 0 and 1")
    if not path.is_file():
        raise FileNotFoundError(path)
    data = probe(
        path, "stream=width,height,avg_frame_rate,r_frame_rate,duration,nb_frames:format=duration",
        tool=tools.ffprobe, stream="v:0",
    )
    video = data["streams"][0]
    if (video["width"], video["height"]) != (WIDTH, HEIGHT):
        raise ValueError(f"expected {WIDTH}×{HEIGHT}, got {video['width']}×{video['height']}")
    if any(Fraction(video[key]) != FPS for key in ("avg_frame_rate", "r_frame_rate")):
        raise ValueError(f"expected {FPS} fps")
    duration = Fraction(video.get("duration", data["format"].get("duration", "0")))
    frames = int(video["nb_frames"]) if video.get("nb_frames", "N/A") != "N/A" else round(duration * FPS)
    declared = Fraction(str(row.get("seconds", duration)))
    if frames <= 0 or abs(declared * FPS - frames) > 1:
        raise ValueError("manifest duration does not match the file")
    return Layer(path, frames, blend, opacity, contrast, color_strength)


def load_motion(row, _root, _tools):
    if row["id"] not in MOTION_OPTIONS:
        raise ValueError("unknown motion preset")
    return None


VALIDATORS = {"overlay": load_layer, "sticker": load_layer, "motion": load_motion}


class EffectLibrary:
    def __init__(self, effects=()):
        self.effects = tuple(effects)

    def entries(self, kind):
        return tuple(effect for effect in self.effects if effect.kind == kind)

    def select(self, job, seed=None):
        seed = secrets.randbits(64) if seed is None else seed
        rng = random.Random(seed)
        layers, labels = [], []
        motion = "static"
        for kind in ("overlay", "sticker", "motion"):
            value = getattr(job, kind)
            options = self.entries(kind)
            if value == NONE and kind != "motion":
                labels.append(f"{kind}=None")
                continue
            if value == RANDOM:
                if not options:
                    raise ValueError(f"No valid {kind} options available for Random.")
                effect = rng.choice(options)
            else:
                effect = next((entry for entry in options if entry.id == value), None)
                if effect is None:
                    raise ValueError(f"Effect not found in the library: {value}")
            labels.append(f"{kind}={effect.title}")
            if kind == "motion":
                motion = effect.id
            elif effect.layer:
                layers.append(effect.layer)
        return motion, tuple(layers), f"Seed {seed} · " + " · ".join(labels)


def load_library(tools, manifest=DEFAULT_MANIFEST, root=PROJECT_ROOT):
    warnings, effects = [], []
    try:
        rows = json.loads(manifest.read_text(encoding="utf-8"))["effects"]
        if not isinstance(rows, list):
            raise ValueError("effects must be a list")
    except (OSError, TypeError, KeyError, ValueError) as error:
        return EffectLibrary(), [f"Could not load the effect library: {error}"]
    seen = set()
    for row in rows:
        try:
            if not row.get("enabled", True):
                continue
            id_, kind, title = row["id"], row["type"], row["title"]
            if not all(isinstance(value, str) and value.strip() for value in (id_, kind, title)):
                raise ValueError("id, type and title must be non-empty strings")
            if id_ in {NONE, RANDOM} or (kind, id_) in seen:
                raise ValueError(f"duplicate or reserved ID: {id_}")
            layer = VALIDATORS[kind](row, root, tools)
            effects.append(Effect(id_, kind, title, layer))
            seen.add((kind, id_))
        except (AttributeError, IndexError, KeyError, OSError, TypeError, ValueError, RuntimeError, ZeroDivisionError, TimeoutExpired) as error:
            label = row.get("id", "?") if isinstance(row, dict) else "?"
            warnings.append(f"Skipping effect {label}: {error}")
    return EffectLibrary(effects), warnings


class LibrarySignals(QObject):
    finished = Signal(int, object, list)


class LibraryScan(QRunnable):
    def __init__(self, token, directory):
        super().__init__()
        self.token = token
        self.directory = directory
        self.signals = LibrarySignals()

    def run(self):
        try:
            library, warnings = load_library(find_tools(self.directory))
        except OSError as error:
            library, warnings = EffectLibrary(), [str(error)]
        self.signals.finished.emit(self.token, library, warnings)
