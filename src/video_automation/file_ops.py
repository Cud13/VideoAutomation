"""Concat lists and collision-safe file publishing."""
import errno
import os
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile


def write_concat(path: Path, entries):
    lines = ["ffconcat version 1.0"]
    for source, seconds in entries:
        name = source.resolve().as_posix().replace("'", "'\\''")
        if "\n" in name or "\r" in name:
            raise ValueError("A file name contains a newline and cannot be added to the concat list.")
        lines.append(f"file '{name}'")
        if seconds is not None:
            lines.append(f"duration {seconds:.6f}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def publish(source: Path, folder: Path, filename: str) -> Path:
    """Publish without replacing an existing file, even with concurrent writers."""
    name = Path(filename)
    for index in range(100_000):
        dest = folder / (filename if index == 0 else f"{name.stem}_{index}{name.suffix}")
        try:
            if os.name == "nt":
                source.rename(dest)
            else:
                os.link(source, dest)
                source.unlink()
            return dest
        except FileExistsError:
            continue
    raise FileExistsError(f"Too many files with the same name: {filename}")


def move_used(source: Path, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    if source.parent.resolve() == dest.resolve():
        raise ValueError(f"The used-files folder is the same as the source folder: {source}")
    try:
        return publish(source, dest, source.name)
    except OSError as error:
        if error.errno != errno.EXDEV and getattr(error, "winerror", None) != 17:
            raise
    with NamedTemporaryFile(dir=dest, prefix=".va-copy-", delete=False) as temporary:
        stage = Path(temporary.name)
    try:
        shutil.copy2(source, stage)
        result = publish(stage, dest, source.name)
        source.unlink()
        return result
    finally:
        stage.unlink(missing_ok=True)
