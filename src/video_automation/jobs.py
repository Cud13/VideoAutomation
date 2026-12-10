"""Ordered inputs and effect choices for the render queue."""
from dataclasses import dataclass
from pathlib import Path

AUDIO_EXTENSIONS = {".mp3", ".m4a", ".aac"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
RANDOM = "random"
NONE = "none"


@dataclass(frozen=True)
class VideoJob:
    audio: tuple[Path, ...]
    images: tuple[Path, ...]
    overlay: str = RANDOM
    sticker: str = RANDOM
    motion: str = RANDOM

    @property
    def name(self) -> str:
        return self.audio[0].stem

    def validate(self, others=()) -> None:
        if not self.audio or not self.images:
            raise ValueError("Each video requires at least one audio file and one image.")
        self._validate_files(self.audio, others, "audio")
        self._validate_files(self.images, others, "images")

    @staticmethod
    def _validate_files(paths, others, attribute):
        used = {path.resolve() for job in others for path in getattr(job, attribute)}
        for path in paths:
            resolved = path.resolve()
            if resolved in used:
                raise ValueError(f"File already selected: {path.name}")
            used.add(resolved)
