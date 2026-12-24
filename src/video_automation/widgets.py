"""Source lists and background media discovery for the job editor."""
from collections import OrderedDict
from pathlib import Path
from subprocess import TimeoutExpired
from threading import Event, Lock

from PySide6.QtCore import QEvent, QObject, QPointF, QRunnable, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImageReader, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractItemView, QListView, QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate

from .ffmpeg_service import find_tools, probe
from .language import tr
from .jobs import AUDIO_EXTENSIONS, IMAGE_EXTENSIONS
from .ui_style import theme_color, ACCENT, ACCENT_SOFT, INK, LINE, MUTED, SELECTED_LINE, SOFT, SURFACE


PATH_ROLE = Qt.ItemDataRole.UserRole
DURATION_ROLE = PATH_ROLE + 1
PHOTO_ROLE = PATH_ROLE + 2


def time_label(seconds: float) -> str:
    minutes, secs = divmod(round(seconds), 60)
    hours, mins = divmod(minutes, 60)
    return f"{hours}:{mins:02}:{secs:02}"


class MediaDelegate(QStyledItemDelegate):
    def __init__(self, gallery, parent):
        super().__init__(parent)
        self.gallery = gallery

    def sizeHint(self, option, index):
        if self.gallery:
            width = self.parent().viewport().width() - 16
            return QSize(100, max(95, min(280, round(width * 9 / 16) + 14)))
        return QSize(100, 35)

    @staticmethod
    def _checked(index):
        return Qt.CheckState(index.data(Qt.ItemDataRole.CheckStateRole)) == Qt.CheckState.Checked

    def editorEvent(self, event, model, option, index):
        if not index.flags() & Qt.ItemFlag.ItemIsEnabled:
            return False
        click = (event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton
                 and option.rect.contains(event.position().toPoint()))
        keyboard = event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Select
        if not (click or keyboard):
            return False
        value = Qt.CheckState.Unchecked if self._checked(index) else Qt.CheckState.Checked
        return model.setData(index, value.value, Qt.ItemDataRole.CheckStateRole)

    def _color(self, value):
        return QColor(theme_color(value, self.dark))

    def _checkbox(self, painter, left, top, checked, enabled):
        outer = QRectF(left, top, 14, 14)
        painter.setPen(self._color(ACCENT if checked else "#a8b8ce" if enabled else LINE))
        painter.setBrush(self._color(ACCENT if checked else SURFACE if enabled else SOFT))
        painter.drawRoundedRect(outer, 3, 3)
        if checked:
            painter.setPen(QPen(self._color(SURFACE), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(QPointF(left + 3.6, top + 7.1), QPointF(left + 6.2, top + 9.6))
            painter.drawLine(QPointF(left + 6.2, top + 9.6), QPointF(left + 10.6, top + 4.6))

    def paint(self, painter, option, index):
        self.dark = self.parent().window().property("darkMode")
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        enabled = bool(index.flags() & Qt.ItemFlag.ItemIsEnabled)
        checked = self._checked(index)
        focus = bool(option.state & QStyle.StateFlag.State_HasFocus)
        path = index.data(PATH_ROLE)
        rect = QRectF(option.rect).adjusted(4, 3, -4, -3) if self.gallery else QRectF(option.rect).adjusted(0, 1, -1, -1)
        painter.setPen(self._color(ACCENT if focus and not self.gallery else SELECTED_LINE if checked else LINE))
        painter.setBrush(self._color(ACCENT_SOFT if checked else SOFT if self.gallery else SURFACE))
        painter.drawRoundedRect(rect, 7 if self.gallery else 5, 7 if self.gallery else 5)
        if self.gallery:
            self._paint_photo(painter, rect, index.data(PHOTO_ROLE), checked, enabled, focus)
        else:
            self._paint_audio(painter, rect, index.data(DURATION_ROLE), path, checked, enabled)
        painter.restore()

    def _paint_audio(self, painter, rect, duration, path, checked, enabled):
        self._checkbox(painter, rect.left() + 7, rect.center().y() - 7, checked, enabled)
        font = painter.font()
        font.setBold(checked)
        painter.setFont(font)
        painter.setPen(self._color(INK if enabled else MUTED))
        label = rect.adjusted(29, 0, -81, 0)
        name = painter.fontMetrics().elidedText(path.name, Qt.TextElideMode.ElideMiddle, max(0, int(label.width())))
        painter.drawText(label, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)
        status = tr("Queued") if not enabled else time_label(duration) if duration is not None else "—"
        painter.setPen(self._color(MUTED))
        painter.drawText(rect.adjusted(0, 0, -8, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, status)

    def _paint_photo(self, painter, rect, image, checked, enabled, focus):
        if image is not None and not image.isNull():
            painter.save()
            preview = rect.adjusted(3, 3, -3, -3)
            size = image.size().scaled(preview.size().toSize(), Qt.AspectRatioMode.KeepAspectRatio)
            target = QRectF(0, 0, size.width(), size.height())
            target.moveCenter(preview.center())
            clipping = QPainterPath()
            clipping.addRoundedRect(target, 5, 5)
            painter.setClipPath(clipping)
            painter.setOpacity(1.0 if enabled else 0.38)
            painter.drawImage(target, image, QRectF(image.rect()))
            painter.restore()
        if checked or focus:
            pen = QPen(self._color(ACCENT if checked else MUTED), 3 if checked else 1)
            if not checked:
                pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect, 7, 7)


class OrderedSources(QListWidget):
    paths_changed = Signal()
    preview = Signal(object)

    def __init__(self, selection, *, gallery=False):
        super().__init__()
        self.setObjectName("mediaList")
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setUniformItemSizes(True)
        self.setItemDelegate(MediaDelegate(gallery, self))
        self.gallery = gallery
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.paths = selection
        self.itemChanged.connect(self._changed)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.gallery and event.size().width() != event.oldSize().width():
            self.scheduleDelayedItemsLayout()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Space:
            if self.gallery and self.currentItem() and not event.isAutoRepeat():
                self.preview.emit(self.currentItem().data(PATH_ROLE))
            event.accept()
            return
        super().keyPressEvent(event)

    def set_sources(self, rows, occupied, missing=()):
        offset = self.verticalScrollBar().value()
        self.blockSignals(True)
        self.clear()
        for path, duration, image in rows:
            self._add(path, duration, image, occupied)
        for path in missing:
            self._add(path, None, None, occupied)
        self.doItemsLayout()
        self.verticalScrollBar().setValue(offset)
        self.blockSignals(False)

    def _add(self, path, duration, image, occupied):
        text = path.name
        if duration is not None:
            text += f"  ·  {time_label(duration)}"
        item = QListWidgetItem(text)
        item.setToolTip(str(path))
        item.setData(PATH_ROLE, path)
        item.setData(DURATION_ROLE, duration)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        if path in occupied:
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
        item.setCheckState(Qt.CheckState.Checked if path in self.paths else Qt.CheckState.Unchecked)
        if image is not None and not image.isNull():
            item.setData(PHOTO_ROLE, image)
        self.addItem(item)

    def _changed(self, item):
        path = item.data(PATH_ROLE)
        if item.checkState() == Qt.CheckState.Checked:
            if path not in self.paths:
                self.paths.append(path)
        elif path in self.paths:
            self.paths.remove(path)
        self.paths_changed.emit()


class ThumbnailCache:
    """Reuse a bounded number of scaled images across background scans."""

    def __init__(self):
        self._entries = OrderedDict()
        self._lock = Lock()

    def read(self, path):
        info = path.stat()
        stamp = (info.st_mtime_ns, info.st_size)
        with self._lock:
            cached = self._entries.get(path)
            if cached and cached[0] == stamp:
                self._entries.move_to_end(path)
                return cached[1]
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid():
            reader.setScaledSize(size.scaled(480, 300, Qt.AspectRatioMode.KeepAspectRatio))
        image = reader.read()
        if image.isNull():
            raise ValueError(reader.errorString())
        with self._lock:
            self._entries[path] = (stamp, image)
            self._entries.move_to_end(path)
            if len(self._entries) > 128:
                self._entries.popitem(last=False)
        return image


class ScanSignals(QObject):
    finished = Signal(int, str, list, list)


class ScanSources(QRunnable):
    def __init__(self, token, kind, directories, ffmpeg_dir, thumbnails=None):
        super().__init__()
        self.token = token
        self.kind = kind
        self.directories = directories
        self.ffmpeg_dir = ffmpeg_dir
        self.thumbnails = thumbnails if thumbnails is not None else ThumbnailCache()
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

    def _read_media(self, path, tool):
        if tool is not None:
            data = probe(path, "format=duration", tool=tool)
            return path, float(data["format"]["duration"]), None
        return path, None, self.thumbnails.read(path)
