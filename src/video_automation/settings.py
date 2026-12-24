"""Load settings with safe defaults and save edits atomically."""
from dataclasses import asdict, dataclass, field, fields
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def settings_path() -> Path:
    return Path(os.environ.get("APPDATA", Path.home() / ".config")) / "VideoAutomation-GitHub" / "settings.json"


@dataclass
class Settings:
    audio: str = ""
    images: str = ""
    output: str = ""
    used_audio: str = ""
    used_images: str = ""
    ffmpeg_dir: str = ""
    encoder: str = "libx264"
    resolution: int = 1080
    crf: int = 18
    bitrate: str = ""
    audio_secondary: str = ""
    queue: list = field(default_factory=list)
    dark_mode: bool = False
    column_sizes: list = field(default_factory=list)
    section_sizes: list = field(default_factory=list)
    images_sort: str = "name"
    audio_sort: str = "name"
    audio_secondary_sort: str = "name"

    @classmethod
    def load(cls, path: Path | None = None):
        try:
            payload = json.loads((path or settings_path()).read_text(encoding="utf-8"))
            defaults = cls()
            return cls(**{
                field.name: payload[field.name]
                for field in fields(cls)
                if field.name in payload and type(payload[field.name]) is type(getattr(defaults, field.name))
            })
        except (OSError, ValueError, AttributeError, TypeError):
            return cls()

    def save(self, path: Path | None = None):
        path = path or settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as tmp:
                temporary = Path(tmp.name)
                json.dump(asdict(self), tmp, ensure_ascii=False, indent=2)
            temporary.replace(path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
