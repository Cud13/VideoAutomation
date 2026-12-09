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
    def __init__(self):
        super().__init__()
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setAlternatingRowColors(True)
        self.paths = []
        self.itemChanged.connect(self._changed)

    def set_sources(self, rows, occupied, selected):
        self.blockSignals(True)
        self.clear()
        self.paths = list(selected)
        seen = set()
        for path, duration, image in rows:
            seen.add(path)
            self._add(path, duration, image, occupied)
        for path in selected:
            if path not in seen:
                self._add(path, None, None, occupied)
        self._renumber()
        self.blockSignals(False)

    def _add(self, path, duration, image, occupied):
        text = path.name
        if duration is not None:
            text += f"  ·  {time_label(duration)}"
        item = QListWidgetItem(text)
        item.setToolTip(str(path))
        item.setData(Qt.ItemDataRole.UserRole, path)
        item.setData(Qt.ItemDataRole.UserRole + 1, text)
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
        self.blockSignals(True)
        self._renumber()
        self.blockSignals(False)

    def _renumber(self):
        order = {path: i for i, path in enumerate(self.paths, 1)}
        for i in range(self.count()):
            item = self.item(i)
            number = order.get(item.data(Qt.ItemDataRole.UserRole))
            label = item.data(Qt.ItemDataRole.UserRole + 1)
            item.setText(f"{number}. {label}" if number else label)

    def move_current(self, step):
        item = self.currentItem()
        path = item.data(Qt.ItemDataRole.UserRole) if item else None
        if path not in self.paths:
            return
        old = self.paths.index(path)
        new = old + step
        if 0 <= new < len(self.paths):
            self.paths[old], self.paths[new] = self.paths[new], self.paths[old]
            self.blockSignals(True)
            self._renumber()
            self.blockSignals(False)


class ScanSignals(QObject):
    finished = Signal(int, str, list, list)


class ScanSources(QRunnable):
    def __init__(self, token, kind, directory, ffmpeg_dir):
        super().__init__()
        self.token = token
        self.kind = kind
        self.directory = directory
        self.ffmpeg_dir = ffmpeg_dir
        self.signals = ScanSignals()
        self.cancelled = Event()

    def run(self):
        rows, warnings = [], []
        try:
            is_audio = self.kind == "audio"
            extensions = AUDIO_EXTENSIONS if is_audio else IMAGE_EXTENSIONS
            tool = find_tools(self.ffmpeg_dir).ffprobe if is_audio else None
            paths = sorted(Path(self.directory).iterdir(), key=lambda path: path.name.casefold())
            for path in paths:
                if self.cancelled.is_set():
                    return
                if not path.is_file() or path.suffix.lower() not in extensions:
                    continue
                try:
                    if is_audio:
                        data = probe(path, "format=duration", tool=tool)
                        rows.append((path.absolute(), float(data["format"]["duration"]), None))
                    else:
                        reader = QImageReader(str(path))
                        reader.setAutoTransform(True)
                        size = reader.size().scaled(120, 72, Qt.AspectRatioMode.KeepAspectRatio)
                        reader.setScaledSize(size)
                        image: QImage = reader.read()
                        if image.isNull():
                            raise ValueError(reader.errorString())
                        rows.append((path.absolute(), None, image))
                except (OSError, ValueError, KeyError, RuntimeError, TimeoutExpired) as error:
                    warnings.append(f"{path.name}: {error}")
        except (OSError, ValueError, RuntimeError) as error:
            warnings.append(str(error))
        self.signals.finished.emit(self.token, self.kind, rows, warnings)
