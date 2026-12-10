"""Source lists and background media discovery for the job editor."""
from pathlib import Path
from subprocess import TimeoutExpired
from threading import Event

from PySide6.QtCore import QObject, QRunnable, Qt, Signal
from PySide6.QtGui import QIcon, QImage, QImageReader, QPixmap
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QAbstractItemView

from .ffmpeg_service import find_tools, probe
from .jobs import AUDIO_EXTENSIONS, IMAGE_EXTENSIONS


def time_label(seconds: float) -> str:
    minutes, secs = divmod(round(seconds), 60)
    hours, mins = divmod(minutes, 60)
    return f"{hours}:{mins:02}:{secs:02}"


class OrderedSources(QListWidget):
    def __init__(self, selection):
        super().__init__()
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setAlternatingRowColors(True)
        self.paths = selection
        self.itemChanged.connect(self._changed)

    def set_sources(self, rows, occupied, missing=()):
        self.blockSignals(True)
        self.clear()
        for path, duration, image in rows:
            self._add(path, duration, image, occupied)
        for path in missing:
            self._add(path, None, None, occupied)
        self.blockSignals(False)

    def _add(self, path, duration, image, occupied):
        text = path.name
        if duration is not None:
            text += f"  ·  {time_label(duration)}"
        item = QListWidgetItem(text)
        item.setToolTip(str(path))
        item.setData(Qt.ItemDataRole.UserRole, path)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        if path in occupied:
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
        item.setCheckState(Qt.CheckState.Checked if path in self.paths else Qt.CheckState.Unchecked)
        if image is not None and not image.isNull():
            item.setIcon(QIcon(QPixmap.fromImage(image)))
        self.addItem(item)

    def _changed(self, item):
        path = item.data(Qt.ItemDataRole.UserRole)
        if item.checkState() == Qt.CheckState.Checked:
            if path not in self.paths:
                self.paths.append(path)
        elif path in self.paths:
            self.paths.remove(path)


class ScanSignals(QObject):
    finished = Signal(int, str, list, list)


class ScanSources(QRunnable):
    def __init__(self, token, kind, directories, ffmpeg_dir):
        super().__init__()
        self.token = token
        self.kind = kind
        self.directories = directories
        self.ffmpeg_dir = ffmpeg_dir
        self.signals = ScanSignals()
        self.cancelled = Event()

    def run(self):
        rows, warnings = [], []
        try:
            audio = self.kind != "images"
            extensions = AUDIO_EXTENSIONS if audio else IMAGE_EXTENSIONS
            tool = find_tools(self.ffmpeg_dir).ffprobe if audio else None
            visited = set()
            for value in self.directories:
                if self.cancelled.is_set():
                    return
                try:
                    directory = Path(value).resolve()
                    if directory in visited:
                        continue
                    visited.add(directory)
                    for path in directory.iterdir():
                        if self.cancelled.is_set():
                            return
                        if not path.is_file() or path.suffix.lower() not in extensions:
                            continue
                        try:
                            rows.append(self._read_media(path, tool))
                        except (OSError, ValueError, KeyError, RuntimeError, TimeoutExpired) as error:
                            warnings.append(f"{path}: {error}")
                except (OSError, ValueError, RuntimeError) as error:
                    warnings.append(f"{value}: {error}")
        except (OSError, ValueError, RuntimeError) as error:
            warnings.append(str(error))
        rows.sort(key=lambda row: (row[0].name.casefold(), str(row[0].parent).casefold()))
        self.signals.finished.emit(self.token, self.kind, rows, warnings)

    @staticmethod
    def _read_media(path, tool):
        if tool is not None:
            data = probe(path, "format=duration", tool=tool)
            return path, float(data["format"]["duration"]), None
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        size = reader.size().scaled(120, 72, Qt.AspectRatioMode.KeepAspectRatio)
        reader.setScaledSize(size)
        image: QImage = reader.read()
        if image.isNull():
            raise ValueError(reader.errorString())
        return path, None, image
