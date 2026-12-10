"""Inspect input audio and prepare lossless concatenation."""
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from .file_ops import write_concat


@dataclass(frozen=True)
class AudioInfo:
    path: Path
    codec: str
    profile: str
    rate: int
    channels: int
    layout: str
    time_base: str
    duration: Fraction

    @property
    def signature(self):
        return self.codec, self.profile, self.rate, self.channels, self.layout, self.time_base

    def describe(self):
        return (f"{self.path.name}: {self.codec} {self.profile}, {self.rate} Hz, "
                f"{self.layout or str(self.channels) + ' channels'}, time base {self.time_base}")


def inspect_audio(runner, tools, path, log) -> AudioInfo:
    data = runner.probe(
        tools.ffprobe, path,
        "stream=codec_name,profile,sample_rate,channels,channel_layout,time_base:format=duration",
        log, "a:0",
    )
    try:
        item = data["streams"][0]
        duration = Fraction(data["format"]["duration"])
        info = AudioInfo(path, item["codec_name"], item.get("profile", ""), int(item["sample_rate"]),
                         item["channels"], item.get("channel_layout", ""), item["time_base"], duration)
    except (KeyError, IndexError, TypeError, ValueError, ZeroDivisionError) as error:
        raise ValueError(f"Could not read audio properties: {path.name}") from error
    if duration <= 0 or info.codec not in {"aac", "mp3"}:
        raise ValueError(f"Unsupported audio format or invalid duration: {info.describe()}")
    return info


def validate_group(infos: list[AudioInfo]) -> None:
    first = infos[0]
    mismatched = [item for item in infos[1:] if item.signature != first.signature]
    if mismatched:
        raise ValueError("Audio files cannot be joined with stream copy. " +
                         " | ".join(item.describe() for item in (first, *mismatched)))


def prepare_audio(infos: list[AudioInfo], work: Path) -> list:
    validate_group(infos)
    if len(infos) == 1:
        return ["-i", infos[0].path]
    audio_list = work / "audio.ffconcat"
    write_concat(audio_list, [(item.path, None) for item in infos])
    return ["-f", "concat", "-safe", "0", "-i", audio_list]
