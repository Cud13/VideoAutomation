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

    automatic: bool = False

    title: str = ""

    @property
    def name(self) -> str:
        return self.title or self.audio[0].stem

    def validate(self, others=()) -> None:
        if self.title and (len(self.title) > 140 or self.title.endswith((".", " ")) or
                           any(c in '<>:"/\\|?*' or ord(c) < 32 for c in self.title) or
                           Path(self.title + ".mp4").is_reserved()):
            raise ValueError("Invalid video name.")
        if not self.audio or not self.images:
            raise ValueError("Each video requires at least one audio file and one image.")
        others = tuple(others)
        self._validate_files(self.audio, (), "audio")
        for other in others:
            if self.automatic and other.automatic:
                self._validate_files(self.audio[:1], [VideoJob(other.audio[:1], ())], "audio")
            else:
                self._validate_files(self.audio, [other], "audio")
        self._validate_files(self.images, others, "images")

    @staticmethod
    def _validate_files(paths, others, attribute):
        used = {path.resolve() for job in others for path in getattr(job, attribute)}
        for path in paths:
            resolved = path.resolve()
            if resolved in used:
                raise ValueError(f"File already selected: {path.name}")
            used.add(resolved)
