"""Windows desktop interface for the VideoAutomation queue."""
from dataclasses import replace, asdict
from pathlib import Path
import sys
import shutil
import time
import psutil
from PySide6.QtCore import QTimer, QProcess
from PySide6.QtGui import QIcon, QColor, QImageReader
from PySide6.QtWidgets import QButtonGroup

from PySide6.QtCore import QLocale, QSize, QThreadPool, QUrl, Qt
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout,
    QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSplitter, QSplitterHandle,
    QSizePolicy, QSpinBox, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

from video_automation.effect_library import LibraryScan
from video_automation.language import VI, tr, error_text
from video_automation.jobs import NONE, RANDOM, VideoJob
from video_automation.settings import Settings
from video_automation.ui_style import workspace_style, theme_color
from video_automation.widgets import OrderedSources, ScanSources, ThumbnailCache, time_label


FOLDERS = {
    "audio": tr("Audio Source 1"),
    "audio_secondary": tr("Audio Source 2"),
    "images": tr("Background images"),
    "output": tr("Output folder"),
    "used_audio": tr("Used audio folder"),
    "used_images": tr("Used image folder"),
    "ffmpeg_dir": tr("FFmpeg folder"),
}


SOURCE_FIELDS = {"audio": ("audio", "audio_secondary"), "images": ("images",)}
USED_FIELDS = {"audio": "used_audio", "images": "used_images"}
SOURCE_TITLES = {"audio": tr("Audio 1"), "audio_secondary": tr("Audio 2"), "images": tr("Background Images")}
EFFECT_TITLES = {"overlay": tr("Overlay"), "sticker": tr("Waveform"), "motion": tr("Motion")}


class Divider(QSplitterHandle):
    def paintEvent(self, event):
        # Keep Qt's expanded edge hit area without painting a grip.
        pass

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.splitter().reset_sizes()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)


class PanelSplitter(QSplitter):
    def __init__(self, orientation, settings, key, defaults):
        super().__init__(orientation)
        self.settings = settings
        self.key = key
        self.defaults = defaults
        self.setHandleWidth(1)
        self.setChildrenCollapsible(False)
        self.splitterMoved.connect(self.remember)

    def createHandle(self):
        handle = Divider(self.orientation(), self)
        handle.setCursor(Qt.CursorShape.SizeHorCursor if self.orientation() == Qt.Orientation.Horizontal
                         else Qt.CursorShape.SizeVerCursor)
        handle.setToolTip("Kéo để chỉnh kích thước · Nhấp đúp để đặt lại" if VI else
                          "Drag to resize · Double-click to reset")
        return handle

    def restore_sizes(self):
        sizes = getattr(self.settings, self.key)
        if len(sizes) != self.count() or not all(type(n) is int and 0 < n < 100000 for n in sizes):
            sizes = self.defaults
        self.setSizes(sizes)

    def remember(self, *_):
        setattr(self.settings, self.key, self.sizes())

    def reset_sizes(self):
        setattr(self.settings, self.key, [])
        self.setSizes(self.defaults)


class MainWindow(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings or Settings.load()
        self.jobs = []
        self.outputs = {}
        self.states = {}
        self.job_durations = {}
        self.active = []
        self.rows = {panel: [] for panel in SOURCE_TITLES}
        self.media_rows = {panel: {} for panel in SOURCE_TITLES}
        self.sources = {}
        self.source_counts = {}
        self.audio_sorts = {}
        self.selection = {kind: [] for kind in SOURCE_FIELDS}
        self.folders = {}
        self.scans = {panel: 0 for panel in SOURCE_TITLES}
        self.scan_tasks = {}
        self.last_batch_summary = ""
        self.scan_pool = QThreadPool(self)
        self.scan_pool.setMaxThreadCount(3)
        self.thumbnails = ThumbnailCache()
        self.editing = None
        self.worker = None
        self.library = None
        self.library_scan = 0
        self._close_requested = False

        self.setWindowTitle("VideoAutomation · GitHub")
        available = self.screen().availableGeometry()
        self.resize(min(1400, available.width()), min(945, available.height()))
        self.setMinimumSize(920, 630)
        self.setProperty("darkMode", self.settings.dark_mode)
        self.setStyleSheet(workspace_style(self.settings.dark_mode))
        central = QWidget()
        central.setObjectName("workspace")
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setCentralWidget(central)

        header, top = self._panel("topBar", QHBoxLayout, margins=(19, 8, 19, 8))
        mark = self._label("VA", "brandMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(33, 33)
        top.addWidget(mark)
        top.addWidget(self._label("VideoAutomation", "brand"), 1)
        self.stats = self._label("", "duration")
        top.addWidget(self.stats)
        self.gpu = "—"
        self.monitor = QProcess(self)
        self.monitor.finished.connect(self.gpu_read)
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.metrics)
        self.poll.start(3000)
        self.metrics()
        self.settings_button = self._button(tr("Settings"), self._show_settings)
        top.addWidget(self.settings_button)
        layout.addWidget(header)

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(10, 0, 10, 6)
        body_layout.setSpacing(8)
        layout.addWidget(body, 1)

        self.editor = QWidget()
        editor_layout = QVBoxLayout(self.editor)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        editor_layout.setSpacing(12)
        title = QHBoxLayout()
        title.addWidget(self._label("Tạo video" if VI else "Create video", "workspaceTitle"), 1)
        self.refresh_button = self._button(tr("Refresh Sources"), self.refresh_sources)
        self.toolbar = title
        title.addWidget(self.refresh_button)
        editor_layout.addLayout(title)
        self.columns = PanelSplitter(Qt.Orientation.Horizontal, self.settings,
                                     "column_sizes", [400, 400, 400, 400])
        for key in SOURCE_TITLES:
            panel = self._source_panel(key, "images" if key == "images" else "audio")
            panel.setMinimumWidth(170)
            self.columns.addWidget(panel)
        draft = self._draft_panel()
        draft.setMinimumWidth(220)
        self.columns.addWidget(draft)
        editor_layout.addWidget(self.columns, 1)
        self.sections = PanelSplitter(Qt.Orientation.Vertical, self.settings,
                                      "section_sizes", [800, 400])
        self.sections.addWidget(self.editor)
        self.sections.addWidget(self._queue_panel())
        body_layout.addWidget(self.sections)
        self.columns.restore_sizes()
        self.sections.restore_sizes()
        layout.addWidget(self._output_panel())
        self.settings_dialog = self._settings_panel()
        self._update_output_label()
        self.restore_queue()
        self.refresh_sources()
        self.reload_effects()

    def restore_queue(self):
        for record in self.settings.queue:
            try:
                if not isinstance(record, dict):
                    continue
                data = dict(record)
                for key in ("audio", "images"):
                    if not isinstance(data[key], list):
                        raise ValueError
                    data[key] = tuple(Path(value) for value in data[key])
                if type(data.get("automatic", False)) is not bool:
                    continue
                job = VideoJob(**data)
                if not all(isinstance(getattr(job, k), str) for k in ("title", "overlay", "motion", "sticker")):
                    continue
                job.validate(self.jobs)
                self.jobs.append(job)
            except (KeyError, TypeError, ValueError, OSError):
                continue
        self.refresh_table()

    def save_queue(self):
        records = []
        for job in self.jobs:
            if self.states.get(job) == "Completed":
                continue
            data = asdict(job)
            for key in ("audio", "images"):
                data[key] = list(map(str, data[key]))
            records.append(data)
        self.settings.queue = records
        try:
            self.settings.save()
            self.saved.setText(("Đã lưu" if VI else "Saved") if records else "")
        except OSError:
            self.saved.setText(tr("Could not save settings"))

    @staticmethod
    def _label(text, role):
        label = QLabel(text)
        label.setObjectName(role)
        label.setTextFormat(Qt.TextFormat.PlainText)
        return label

    @staticmethod
    def _panel(role="panel", layout_type=QVBoxLayout, margins=(12, 10, 12, 10)):
        panel = QFrame()
        panel.setObjectName(role)
        layout = layout_type(panel)
        layout.setContentsMargins(*margins)
        layout.setSpacing(7)
        return panel, layout

    @staticmethod
    def _button(label, callback, role=None):
        button = QPushButton(label)
        if role:
            button.setObjectName(role)
        button.clicked.connect(callback)
        return button

    @staticmethod
    def _disclosure(title, content):
        button = QToolButton()
        button.setObjectName("disclosure")
        button.setText(title)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        button.setArrowType(Qt.ArrowType.RightArrow)
        button.setCheckable(True)
        button.toggled.connect(content.setVisible)
        button.toggled.connect(lambda opened: button.setArrowType(
            Qt.ArrowType.DownArrow if opened else Qt.ArrowType.RightArrow))
        content.hide()
        return button

    def _folder_field(self, name):
        field = self.folders[name] = QLineEdit(getattr(self.settings, name))
        field.setAccessibleName(FOLDERS[name])
        field.setPlaceholderText(tr("Choose a folder"))
        field.editingFinished.connect(lambda: self._folder_edited(name))
        return field

    def _source_panel(self, key, kind):
        panel, layout = self._panel()
        header = QHBoxLayout()
        header.addWidget(self._label(tr("Images") if kind == "images" else SOURCE_TITLES[key], "sectionTitle"), 1)
        header.itemAt(0).widget().setMinimumHeight(28)
        if kind == "images":
            self.refresh_images_button = self._button(
                "↻ Làm mới" if VI else "↻ Refresh",
                lambda: self.refresh_sources(images_only=True))
            self.refresh_images_button.setToolTip("Chỉ làm mới ảnh" if VI else "Refresh images only")
            header.addWidget(self.refresh_images_button)
        browse = self._button("📁", lambda _, name=key: self.choose_folder(name))
        browse.setAccessibleName(tr("Change folder"))
        layout.addLayout(header)
        folder_row = QHBoxLayout()
        field = self._folder_field(key)
        field.setMinimumWidth(0)
        field.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        field.setToolTip(field.text())
        field.textChanged.connect(field.setToolTip)
        field.editingFinished.connect(lambda: field.end(False))
        browse.setToolTip(tr("Change folder"))
        folder_row.addWidget(field, 1)
        folder_row.addWidget(browse)
        layout.addLayout(folder_row)
        layout.addLayout(self._audio_sort_control(key))
        source = self.sources[key] = OrderedSources(self.selection[kind], gallery=kind == "images")
        source.setAccessibleName(FOLDERS[key])
        source.paths_changed.connect(self._update_draft)
        source.setMinimumHeight(82)
        layout.addWidget(source, 1)
        footer = QHBoxLayout()
        self.source_counts[key] = self._label("", "muted")
        footer.addWidget(self.source_counts[key], 1)
        if kind == "images":
            source.preview.connect(self.preview_image_file)
            footer.addWidget(self._label("Space · Xem ảnh" if VI else "Space · View", "muted"))
        layout.addLayout(footer)
        return panel

    def _draft_panel(self):
        panel, layout = self._panel()
        layout.addWidget(self._label("Video mới" if VI else "New video", "sectionTitle"))
        self.video_name = QLineEdit()
        self.video_name.setMaxLength(140)
        self.video_name.setToolTip(tr("Video Name"))
        self.video_name.setPlaceholderText("Theo tên audio đầu" if VI else "First track name")
        name_row = QHBoxLayout()
        name_row.addWidget(self._label(tr("Video Name"), "muted"))
        name_row.addWidget(self.video_name)
        layout.addLayout(name_row)
        self.draft_duration = self._label("", "duration")
        layout.addWidget(self.draft_duration)
        self.draft_audio_title = self._label("", "muted")
        layout.addWidget(self.draft_audio_title)
        self.draft_audio = QListWidget()
        self.draft_audio.setObjectName("mediaList")
        self.draft_audio.setAccessibleName(tr("Selected audio files"))
        self.draft_audio.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.draft_audio.setMinimumHeight(0)
        self.draft_audio.setMaximumHeight(70)
        self.draft_audio.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.draft_audio.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(self.draft_audio, 1)
        self.draft_images = self._label("", "muted")
        self.draft_images.setFixedHeight(20)
        self.draft_images.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        layout.addWidget(self.draft_images)

        effects = QWidget()
        controls = QFormLayout(effects)
        controls.setContentsMargins(2, 0, 2, 1)
        controls.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.choices = {}
        for kind, title in EFFECT_TITLES.items():
            combo = self.choices[kind] = QComboBox()
            combo.setAccessibleName(title)
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            self._populate_choice(kind)
            combo.currentIndexChanged.connect(self._update_effect_summary)
            controls.addRow(title, combo)
        self.effects_toggle = QToolButton(self)
        self.effects_toggle.hide()
        layout.addWidget(effects)
        self.preview_image = QLabel(self)
        self.preview_image.hide()
        self.save_job = self._button(tr("Add to queue"), self.add_job, "primary")
        layout.addWidget(self.save_job)
        self.cancel_edit = self._button(tr("Cancel edit"), self.reset_form)
        self.cancel_edit.hide()
        layout.addWidget(self.cancel_edit)
        return panel

    def _queue_panel(self):
        panel, layout = self._panel()
        table_bar = QHBoxLayout()
        layout.addLayout(table_bar)
        table_bar.addWidget(self._label(tr("Render queue"), "sectionTitle"))
        self.queue_count = self._label("", "muted")
        table_bar.addWidget(self.queue_count, 1)
        self.edit_button = self._button(tr("Edit Video"), self.edit_job)
        self.remove_button = self._button(tr("Remove Video"), self.remove_job)
        self.saved = self._label("", "muted")
        self.auto_button = self._button("Tạo hàng loạt" if VI else "Create batch", self.auto_batch)
        table_bar.addWidget(self.auto_button)
        table_bar.addWidget(self.saved)
        table_bar.addWidget(self.edit_button)
        table_bar.addWidget(self.remove_button)
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels((tr("No."), tr("Video Name"), tr("Audio"), tr("Duration"), tr("Images"), tr("Effects"), tr("Status"), "Thao tác" if VI else "Action"))
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setObjectName("renderQueue")
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(27)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        for column in (1, 5):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnHidden(0, True)
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(6, 132)
        self.table.setMinimumHeight(70)
        self.table.setIconSize(QSize(44, 25))
        self.table.verticalHeader().setDefaultSectionSize(34)
        layout.addWidget(self.table)
        self.log = QPlainTextEdit()
        self.log.setObjectName("renderLog")
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(1000)
        self.log.setFixedHeight(52)
        table_bar.insertWidget(2, self._disclosure(tr("Render log"), self.log))
        layout.addWidget(self.log)
        return panel

    def _output_panel(self):
        panel, layout = self._panel("outputBar", margins=(19, 7, 19, 7))
        bar = QHBoxLayout()
        self.output_path = self._label("", "muted")
        self.output_path.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        bar.addWidget(self.output_path, 1)
        bar.addWidget(self._button(tr("Open Output"), self.open_output))
        self.start = self._button("Xuất video" if VI else tr("Render queue"), self.start_render, "primary")
        self.stop = self._button(tr("Stop"), self.stop_render)
        self.stop.setEnabled(False)
        bar.addWidget(self.start)
        self.stop.setObjectName("stop")
        bar.addWidget(self.stop)
        layout.addLayout(bar)
        self.progress = QWidget()
        status = QHBoxLayout(self.progress)
        status.setContentsMargins(0, 0, 0, 0)
        self.current = QProgressBar()
        self.current.setFormat(("Tổng tiến độ  %p%" if VI else "Overall  %p%"))
        self.total = QProgressBar()
        self.total.setFormat(tr("Batch  %v/%m"))
        status.addWidget(self.current, 1)
        status.addWidget(self.total, 1)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.status = self._label(tr("Choose a source folder to get started."), "muted")
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.status)
        return panel

    def _settings_panel(self):
        dialog = QDialog(self)
        dialog.setObjectName("settingsDialog")
        dialog.setWindowTitle(tr("Settings"))
        dialog.setMinimumWidth(530)
        layout = QVBoxLayout(dialog)
        layout.addWidget(self._label(tr("Folders and encoding"), "sectionTitle"))
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for name in ("output", "used_audio", "used_images", "ffmpeg_dir"):
            row = QHBoxLayout()
            row.addWidget(self._folder_field(name), 1)
            row.addWidget(self._button(tr("Browse"), lambda _, key=name: self.choose_folder(key)))
            form.addRow(FOLDERS[name], row)
        self.folders["ffmpeg_dir"].setPlaceholderText(tr("Bundled FFmpeg"))
        self.resolution = QComboBox()
        for height in (720, 1080):
            self.resolution.addItem(f"{height}p", height)
        self.resolution.setCurrentIndex(max(0, self.resolution.findData(self.settings.resolution)))
        self.resolution.setParent(dialog)
        self.resolution.hide()
        self.quality = QButtonGroup(self)
        for i, label in enumerate(("720p", "1080p")):
            button = QPushButton(label)
            button.setCheckable(True)
            self.quality.addButton(button, i)
            button.setChecked(i == self.resolution.currentIndex())
            self.toolbar.insertWidget(1 + i, button)
        self.quality.idClicked.connect(self.resolution.setCurrentIndex)
        self.resolution.currentIndexChanged.connect(lambda i: self.quality.button(i).setChecked(True))
        self.encoder = QComboBox()
        self.encoder.addItem("CPU · x264", "libx264")
        self.encoder.addItem("NVIDIA · NVENC", "h264_nvenc")
        self.encoder.setCurrentIndex(max(0, self.encoder.findData(self.settings.encoder)))
        self.crf = QSpinBox()
        self.crf.setRange(0, 51)
        self.crf.setValue(self.settings.crf)
        self.bitrate = QLineEdit(self.settings.bitrate)
        self.bitrate.setPlaceholderText(tr("e.g. 9500k"))
        self.toolbar.addWidget(self.encoder)
        form.addRow(self._button(tr("Reload Effects"), self.reload_effects))
        self.dark_mode = QCheckBox("Chế độ tối" if VI else "Dark mode")
        self.dark_mode.setChecked(self.settings.dark_mode)
        self.dark_mode.toggled.connect(self.change_theme)
        form.addRow("Giao diện" if VI else "Appearance", self.dark_mode)
        form.addRow(self._button("Đặt lại bố cục" if VI else "Reset layout", self.reset_layout))
        form.addRow("CRF / CQ", self.crf)
        form.addRow(tr("Optional bitrate"), self.bitrate)
        layout.addLayout(form)
        actions = QHBoxLayout()
        self.update_button = self._button("Cập nhật" if VI else "Update", self.update_app)
        actions.addWidget(self.update_button)
        actions.addStretch()
        actions.addWidget(self._button(tr("Done"), dialog.accept, "primary"))
        layout.addLayout(actions)
        self.resolution.currentIndexChanged.connect(self.persist_settings)
        self.encoder.currentIndexChanged.connect(self.persist_settings)
        self.crf.valueChanged.connect(self.persist_settings)
        self.bitrate.editingFinished.connect(self.persist_settings)
        dialog.finished.connect(self.persist_settings)
        return dialog

    def reset_layout(self):
        self.columns.reset_sizes()
        self.sections.reset_sizes()
        self.persist_settings()

    def change_theme(self, dark):
        self.settings.dark_mode = dark
        self.setProperty("darkMode", dark)
        self.setStyleSheet(workspace_style(dark))
        for source in self.sources.values():
            source.viewport().update()
        for index in range(len(self.jobs)):
            self.row_action(index)
        self.persist_settings()

    updater = None

    def update_app(self):
        from video_automation.updater import UpdateWorker
        if self.worker or self.updater:
            return
        if (any(self.states.get(job) != "Completed" for job in self.jobs)
                or self.editing is not None or self.video_name.text().strip() or any(self.selection.values())):
            QMessageBox.information(self.settings_dialog, "VideoAutomation",
                "Hãy xử lý hàng đợi và bản nháp trước khi cập nhật." if VI else
                "Finish or clear the queue and draft before updating.")
            return
        self.persist_settings()
        self.updater = UpdateWorker(self)
        self.update_button.setText("Đang kiểm tra…" if VI else "Checking…")
        self.settings_dialog.setEnabled(False)
        self.updater.progress.connect(self.update_download)
        self.updater.finished.connect(self.update_done)
        self.updater.start()

    def update_download(self, percent):
        self.update_button.setText(("Đang tải" if VI else "Downloading") + f" {percent}%")

    def update_done(self):
        task, self.updater = self.updater, None
        task.deleteLater()
        if task.restarting:
            self.settings_dialog.accept()
            self.close()
            return
        self.settings_dialog.setEnabled(True)
        self.update_button.setText("Cập nhật" if VI else "Update")
        if task.error:
            QMessageBox.warning(self.settings_dialog, "VideoAutomation", task.error)
        else:
            QMessageBox.information(self.settings_dialog, "VideoAutomation",
                "Không có bản mới hơn." if VI else "No newer release is available.")

    def _show_settings(self):
        self.settings_dialog.open()

    def _audio_sort_control(self, panel):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self._label(tr("Sort by"), "fieldLabel"))
        combo = self.audio_sorts[panel] = QComboBox()
        for label, value in ((tr("Name"), "name"), (tr("Length: Shortest First"), "shortest"),
                             (tr("Length: Longest First"), "longest")):
            combo.addItem(label, value)
        if panel == "images":
            combo.clear()
            combo.addItem(tr("Name") + " A–Z", "name")
            combo.addItem(tr("Name") + " Z–A", "reverse")
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setCurrentIndex(max(0, combo.findData(getattr(self.settings, f"{panel}_sort"))))
        combo.currentIndexChanged.connect(self._audio_sort_changed)
        row.addWidget(combo, 1)
        return row

    def _audio_sort_changed(self):
        self.update_sources()
        self.persist_settings()

    def choose_folder(self, name):
        field = self.folders[name]
        parent = self.settings_dialog if self.settings_dialog.isVisible() else self
        selected = QFileDialog.getExistingDirectory(
            parent, FOLDERS[name], field.text(),
            QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontUseNativeDialog,
        )
        if not selected:
            return
        field.setText(selected)
        self._folder_edited(name)

    def _folder_edited(self, name):
        if self.folders[name].text().strip() == getattr(self.settings, name):
            return
        source = next((kind for kind, fields in SOURCE_FIELDS.items() if name in fields), None)
        if source:
            self.set_used_folder_defaults()
        self.persist_settings()
        if source:
            self.refresh_sources(images_only=name == "images")
        elif name == "ffmpeg_dir":
            self.refresh_sources()
            self.reload_effects()

    def persist_settings(self, *_):
        for name, field in self.folders.items():
            setattr(self.settings, name, field.text().strip())
        for panel, combo in self.audio_sorts.items():
            setattr(self.settings, f"{panel}_sort", combo.currentData())
        self.settings.resolution = self.resolution.currentData()
        self.settings.encoder = self.encoder.currentData()
        self.settings.crf = self.crf.value()
        self.settings.bitrate = self.bitrate.text().strip()
        self._update_output_label()
        try:
            self.settings.save()
        except OSError as error:
            self.statusBar().showMessage(f"{tr('Could not save settings')}: {error_text(str(error))}", 8000)

    def _update_output_label(self):
        output = self.folders["output"].text().strip()
        self.output_path.setText(f"{tr('Output folder')} · {output}" if output else tr("Output folder · Choose in Settings"))
        self.output_path.setToolTip(output)

    def source_directories(self, kind):
        return tuple(
            value for name in SOURCE_FIELDS[kind]
            if (value := self.folders[name].text().strip())
        )

    def set_used_folder_defaults(self):
        for kind, field in USED_FIELDS.items():
            directories = self.source_directories(kind)
            destination = self.folders[field]
            if directories and not destination.text().strip():
                destination.setText(str(Path(directories[0]) / "Used"))

    def refresh_sources(self, preserve_report=False, *, images_only=False):
        if not preserve_report:
            self.last_batch_summary = ""
        ffmpeg_dir = self.folders["ffmpeg_dir"].text().strip()
        for panel in (("images",) if images_only else self.sources):
            previous = self.scan_tasks.pop(panel, None)
            if previous:
                previous.cancelled.set()
            self.scans[panel] += 1
            directory = self.folders[panel].text().strip()
            if not images_only or not directory:
                self.rows[panel] = []
                self.media_rows[panel] = {}
            if directory:
                task = ScanSources(self.scans[panel], panel, (directory,), ffmpeg_dir, self.thumbnails)
                self.scan_tasks[panel] = task
                task.signals.finished.connect(self.scan_finished)
                self.scan_pool.start(task)
        if images_only and "images" in self.scan_tasks:
            self.source_counts["images"].setText(tr("Scanning…"))
            self.save_job.setEnabled(False)
        else:
            self.update_sources(images_only=images_only)

    def scan_finished(self, token, panel, rows, warnings):
        if token != self.scans[panel]:
            return
        self.scan_tasks.pop(panel, None)
        self.rows[panel] = rows
        self.media_rows[panel] = {path: (duration, image) for path, duration, image in rows}
        if warnings:
            self.log.appendPlainText("\n".join(warnings))
        self.update_sources(images_only=panel == "images")
        if self.worker is None and not self.scan_tasks:
            self.refresh_table()

    def update_sources(self, selected=None, *, images_only=False):
        others = [job for index, job in enumerate(self.jobs) if index != self.editing]
        counts = {}
        for kind, panels in SOURCE_FIELDS.items():
            if images_only and kind == "audio":
                counts.update({key: self.sources[key].count() for key in panels})
                continue
            occupied = {path for job in others for path in getattr(job, kind)}
            if kind == "audio" and self.editing is not None and self.jobs[self.editing].automatic:
                occupied = {p for j in others if not j.automatic for p in j.audio}
            rows_by_panel = {}
            available = set()
            for panel in panels:
                rows = [row for row in self.rows[panel] if row[0] not in available]
                rows_by_panel[panel] = rows
                available.update(path for path, _, _ in rows)
            selection = self.selection[kind]
            if selected is not None:
                selection[:] = selected.get(kind, ())
            scanning = any(key in self.scan_tasks for key in panels)
            selection[:] = [path for path in selection if path not in occupied and
                            (path in available or scanning or self.editing is not None)]
            for index, panel in enumerate(panels):
                rows = rows_by_panel[panel]
                if kind == "audio":
                    order = self.audio_sorts[panel].currentData()
                    if order != "name":
                        rows = sorted(rows, key=lambda row: row[1], reverse=order == "longest")
                elif self.audio_sorts[panel].currentData() == "reverse":
                    rows = rows[::-1]
                missing = ()
                if index == 0 and self.editing is not None:
                    missing = [path for path in selection if path not in available]
                self.sources[panel].set_sources(rows, occupied, missing)
                counts[panel] = len(rows)
                state = tr("Scanning…") if panel in self.scan_tasks else f"{counts[panel]} {tr('file' if counts[panel] == 1 else 'files')}"
                self.source_counts[panel].setText(state)
        self._update_draft()
        if self.worker is None:
            self.status.setText(self.last_batch_summary or (
                tr("Scanning source folders…") if self.scan_tasks else
                f"{tr('Audio 1')}: {counts['audio']} · {tr('Audio 2')}: {counts['audio_secondary']} · {tr('Images')}: {counts['images']}"
            ))

    def _audio_info(self, path):
        for panel in SOURCE_FIELDS["audio"]:
            row = self.media_rows[panel].get(path)
            if row is not None:
                return FOLDERS[panel], row[0]
        return tr("Audio"), None

    def _update_draft(self):
        audio = self.selection["audio"]
        images = self.selection["images"]
        self.video_name.setPlaceholderText(audio[0].stem if audio else ("Theo tên audio đầu" if VI else "First track name"))
        for key, view in self.sources.items():
            if key not in self.scan_tasks:
                selected = images if key == "images" else audio
                count = sum(path in self.media_rows[key] for path in selected)
                self.source_counts[key].setText(("Đã chọn " if VI else "Selected ") + f"{count}/{view.count()}")
        self.draft_audio_title.setText(f"{tr('Audio')} · {len(audio)} {tr('file' if len(audio) == 1 else 'files')}")
        self.draft_audio.clear()
        durations = []
        for path in audio:
            source, duration = self._audio_info(path)
            durations.append(duration)
            detail = f"{source} · {time_label(duration)}" if duration is not None else source
            item = QListWidgetItem(f"{path.name}\n{detail}")
            item.setToolTip(str(path))
            item.setSizeHint(QSize(0, 39))
            self.draft_audio.addItem(item)
        if not audio:
            self.draft_audio.addItem("Chọn âm thanh từ nguồn 1 hoặc 2" if VI else "Select audio from either source.")
        total = time_label(sum(durations)) if all(value is not None for value in durations) else "—"
        self.draft_duration.setText(f"{tr('Duration')} · {total}")
        summary = f"{tr('Backgrounds')} · {len(images)}"
        self.draft_images.setText(summary + (f" · {images[0].name}" if images else ""))
        self.draft_images.setToolTip("\n".join(str(path) for path in images))
        self.save_job.setEnabled(bool(audio and images and not self.scan_tasks and not self.worker))
        self._update_preview()

    def _update_preview(self):
        if self.preview_image.isHidden():
            return
        first = next(iter(self.selection["images"]), None)
        _, image = self.media_rows["images"].get(first, (None, None))
        if image is None or image.isNull():
            self.preview_image.setText(tr("Background unavailable") if first else tr("Select a background image"))
            return
        thumbnail = image.scaled(266, 96, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.preview_image.setPixmap(QPixmap.fromImage(thumbnail))

    def _update_effect_summary(self):
        all_random = all(combo.currentData() == RANDOM for combo in self.choices.values())
        self.effects_toggle.setText(tr("Effects · Random") if all_random else tr("Effects · Custom"))

    def _populate_choice(self, kind, selected=RANDOM):
        combo = self.choices[kind]
        combo.clear()
        combo.addItem(tr("Random"), RANDOM)
        if kind != "motion":
            combo.addItem(tr("None"), NONE)
        if self.library:
            for entry in self.library.entries(kind):
                combo.addItem(tr(entry.title), entry.id)
        combo.setCurrentIndex(max(0, combo.findData(selected)))

    def reload_effects(self):
        self.library_scan += 1
        task = LibraryScan(self.library_scan, self.folders["ffmpeg_dir"].text().strip())
        task.signals.finished.connect(self.effects_loaded)
        self.scan_pool.start(task)

    def effects_loaded(self, token, library, warnings):
        if token != self.library_scan:
            return
        self.library = library
        for kind, combo in self.choices.items():
            self._populate_choice(kind, combo.currentData())
        if warnings:
            self.log.appendPlainText("\n".join(warnings))

    def auto_batch(self):
        import random
        from video_automation.planner import plan
        if self.worker or self.scan_tasks or self.editing is not None:
            QMessageBox.warning(self, ("Tạo hàng loạt" if VI else "Create batch"), ("Hãy đợi quét xong và kết thúc chỉnh sửa video." if VI else "Wait for scanning to finish and close the video editor."))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(("Tạo video hàng loạt" if VI else "Create a batch"))
        form = QFormLayout(dialog)
        form.setVerticalSpacing(12)
        dialog.setMinimumWidth(420)
        def spin(label, default):
            box = QSpinBox()
            box.setRange(1, 10000)
            box.setValue(default)
            form.addRow(label, box)
            return box
        number = spin(("Số video" if VI else "Videos"), 1)
        images = spin(("Ảnh mỗi video" if VI else "Images per video"), 1)
        form.addRow(QLabel(("Thời lượng mỗi video" if VI else "Duration per video")))
        low = spin(("Tối thiểu (phút)" if VI else "Minimum (minutes)"), 90)
        high = spin(("Tối đa (phút)" if VI else "Maximum (minutes)"), 120)
        dual = bool(self.folders["audio_secondary"].text().strip())
        form.addRow(QLabel(("Audio đầu từ nguồn 1. Ưu tiên nguồn 2,\nthiếu thời lượng sẽ lấy thêm từ nguồn 1." if VI else "Start with source 1. Prefer source 2, then\nfill any remaining time from source 1.")
                           if dual else ("Tất cả audio từ nguồn 1." if VI else "All tracks from source 1.")))
        form.addRow(QLabel(("Chỉ chuyển audio mở đầu sang thư mục đã dùng." if VI else "Only opening tracks move to Used Audio.")))
        form.addRow(self._button(("Thêm vào hàng đợi" if VI else "Add to queue"), dialog.accept))
        while dialog.exec():
            manual = {p for j in self.jobs if not j.automatic for p in j.audio}
            def source(key):
                return {p: d for p,d,_ in self.rows[key] if p not in manual}
            used = {p for j in self.jobs for p in j.images}
            available = [p for p,_,_ in self.rows["images"] if p not in used]
            try:
                if len(available) < images.value()*number.value():
                    raise ValueError(("Không đủ ảnh chưa dùng cho cả loạt." if VI else "Not enough unused images for this batch."))
                groups = plan(source("audio"), source("audio_secondary") if dual else None,
                              {j.audio[0] for j in self.jobs}, number.value(),
                              (low.value(), high.value()))
                random.shuffle(available)
                additions = []
                for group in groups:
                    pics = tuple(available.pop() for _ in range(images.value()))
                    job = VideoJob(group, pics, automatic=True,
                                   **{k:c.currentData() for k,c in self.choices.items()})
                    job.validate()
                    additions.append(job)
            except ValueError as error:
                QMessageBox.warning(self, ("Tạo hàng loạt" if VI else "Create batch"), str(error))
                continue
            self.jobs.extend(additions)
            self.reset_form()
            self.refresh_table()
            self.save_queue()
            return

    def add_job(self):
        job = VideoJob(
            tuple(self.selection["audio"]), tuple(self.selection["images"]),
            title=self.video_name.text().strip(),
            automatic=self.editing is not None and self.jobs[self.editing].automatic,
            **{kind: combo.currentData() for kind, combo in self.choices.items()},
        )
        try:
            job.validate(other for index, other in enumerate(self.jobs) if index != self.editing)
        except ValueError as error:
            QMessageBox.warning(self, tr("Invalid Video"), error_text(str(error)))
            return
        if self.editing is None:
            self.jobs.append(job)
        else:
            previous = self.jobs[self.editing]
            self.states.pop(previous, None)
            self.job_durations.pop(previous, None)
            self.jobs[self.editing] = job
        self.reset_form()
        self.refresh_table()
        self.save_queue()

    def edit_job(self):
        index = self.table.currentRow()
        if not 0 <= index < len(self.jobs):
            return
        job = self.jobs[index]
        if self.states.get(job) == "Completed":
            return
        self.video_name.setText(job.title)
        self.editing = index
        self.update_sources({"audio": job.audio, "images": job.images})
        for kind in self.choices:
            self._populate_choice(kind, getattr(job, kind))
        self.save_job.setText(tr("Save video"))
        self.cancel_edit.show()

    def reset_form(self):
        self.video_name.clear()
        self.editing = None
        self.update_sources({})
        for kind in self.choices:
            self._populate_choice(kind)
        self.save_job.setText(tr("Add to queue"))
        self.cancel_edit.hide()

    def remove_job(self):
        index = self.table.currentRow()
        if 0 <= index < len(self.jobs):
            job = self.jobs.pop(index)
            self.states.pop(job, None)
            self.job_durations.pop(job, None)
            self.outputs.pop(job, None)
            self.reset_form()
            self.refresh_table()
            self.save_queue()

    def refresh_table(self):
        self.queue_count.setText(f"{len(self.jobs)} {'video' if len(self.jobs) == 1 else tr('videos')}")
        self.table.setRowCount(len(self.jobs))
        for index, job in enumerate(self.jobs):
            seconds = [self._audio_info(path)[1] for path in job.audio]
            if all(value is not None for value in seconds):
                self.job_durations[job] = time_label(sum(seconds))
            duration = self.job_durations.get(job, "—")
            choices = []
            for kind, combo in self.choices.items():
                value = getattr(job, kind)
                item = combo.findData(value)
                choices.append(combo.itemText(item) if item >= 0 else value)
            row = (index + 1, job.name, len(job.audio), duration, len(job.images), " / ".join(choices),
                   tr(self.states.get(job, "Pending")))
            for column, value in enumerate(row):
                self.table.setItem(index, column, QTableWidgetItem(str(value)))

            image = self.media_rows["images"].get(job.images[0], (None, None))[1]
            if image is not None:
                self.table.item(index, 1).setIcon(QIcon(QPixmap.fromImage(image)))
            self.row_action(index)

    def row_action(self, index):
        job = self.jobs[index]
        state = self.states.get(job)
        if state == "Completed":
            button = self._button("▶", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.outputs[job]))))
            self.table.item(index, 6).setForeground(QColor(theme_color("#59efc6", self.settings.dark_mode)))
        elif state in ("Failed", "Canceled"):
            button = self._button("Thử lại" if VI else "Retry", lambda: self.start_render(only=index))
            self.table.item(index, 6).setForeground(QColor(theme_color("#ff9687", self.settings.dark_mode)))
        else:
            button = self._button("Sửa" if VI else "Edit", lambda: self.edit_row(index))
        button.setEnabled(not self.worker or state == "Completed")
        button.setToolTip(("Mở video" if VI else "Open video") if state == "Completed" else button.text())
        self.table.setCellWidget(index, 7, button)

    def edit_row(self, index):
        if not self.worker:
            self.table.selectRow(index)
            self.edit_job()

    def metrics(self):
        self.stats.setText(f"CPU  {psutil.cpu_percent():.0f}%      RAM  {psutil.virtual_memory().percent:.0f}%      GPU  {self.gpu}    ")
        tool = shutil.which("nvidia-smi")
        if tool and self.monitor.state() == QProcess.ProcessState.NotRunning:
            self.monitor.start(tool, ["--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"])

    def gpu_read(self, *_):
        value = bytes(self.monitor.readAllStandardOutput()).strip().splitlines()
        self.gpu = value[0].decode() + "%" if value and value[0].isdigit() else "—"

    def preview_image_file(self, path):
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        if reader.size().isValid():
            reader.setScaledSize(reader.size().scaled(self.screen().availableGeometry().size() * .75, Qt.AspectRatioMode.KeepAspectRatio))
        image = reader.read()
        if image.isNull():
            self.status.setText(reader.errorString())
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(path.name)
        label = QLabel()
        label.setPixmap(QPixmap.fromImage(image))
        QVBoxLayout(dialog).addWidget(label)
        dialog.exec()
        dialog.deleteLater()

    def open_output(self):
        directory = self.folders["output"].text().strip()
        if directory and Path(directory).is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(directory))

    def start_render(self, checked=False, *, only=None):
        from video_automation.render_worker import RenderWorker

        if self.updater:
            return
        if self.worker or self.library is None:
            self.status.setText(tr("Loading the effect library."))
            return
        self.active = [(index, job) for index, job in enumerate(self.jobs)
                       if self.states.get(job) != "Completed" and (only is None or index == only)]
        if not self.active:
            self.status.setText(tr("Add a video to the queue before starting."))
            return
        if not self.folders["output"].text().strip():
            self.status.setText(tr("Choose an output folder in Settings."))
            return
        self.set_used_folder_defaults()
        self.persist_settings()

        for _, job in self.active:
            self.states[job] = "Not Started"
        self.refresh_table()
        self.total.setRange(0, len(self.active))
        self.total.setValue(0)
        self.current.setValue(0)
        self.status.setText(tr("Checking the batch…"))
        self.worker = RenderWorker(self.active, replace(self.settings), self.library, self)
        # A single retry must not move tracks needed by other pending rows.
        self.worker.reserved_audio = {p for i, j in enumerate(self.jobs)
                                      if only is not None and i != only and self.states.get(j) != "Completed"
                                      for p in j.audio}
        self.worker.progress_changed.connect(self.render_progress)
        self.worker.job_finished.connect(self.job_finished)
        self.worker.batch_finished.connect(self.batch_finished)
        self.worker.finished.connect(self.worker_finished)
        self.job_progress = {}
        self.finished_rows = set()
        self.started = time.monotonic()
        self.set_rendering(True)
        self.worker.start()

    def set_rendering(self, running):
        # Keep the splitter handles usable while the editor controls are locked.
        for widget in (self.settings_button, self.edit_button, self.remove_button, self.start,
                       self.refresh_button, self.auto_button, self.encoder, *self.quality.buttons(),
                       *(self.columns.widget(i) for i in range(self.columns.count()))):
            widget.setEnabled(not running)
        for index in range(len(self.jobs)):
            self.row_action(index)
        self.stop.setEnabled(running)
        self.progress.setVisible(running)

    def update_batch_progress(self):
        fraction = sum(self.job_progress.values()) / (100 * len(self.active))
        self.current.setValue(int(fraction * 100))
        running = len(self.job_progress) - len(self.finished_rows)
        text = f"Đang xuất {running} video" if VI else f"Rendering {running} videos"
        if .03 < fraction < 1:
            eta = time_label((time.monotonic() - self.started) * (1 - fraction) / fraction)
            text += (" · Còn khoảng " if VI else " · ETA ") + eta
        self.status.setText(text)

    def render_progress(self, index, value, message):
        if index in self.finished_rows:
            return
        self.job_progress[index] = max(value, self.job_progress.get(index, 0))
        self.update_batch_progress()
        self.table.setItem(index, 6, QTableWidgetItem(f"{tr('Rendering')} · {value}%" if value else tr("Checking")))
        if value:
            progress = self.table.cellWidget(index, 6)
            if progress is None:
                progress = QProgressBar()
                self.table.setCellWidget(index, 6, progress)
            if message.startswith(tr("Waiting for MP4")):
                progress.setFormat(tr("Waiting for MP4"))
            elif message.startswith(tr("Writing MP4")):
                progress.setFormat("MP4 · %p%")
            elif message.startswith(tr("Verifying output")):
                progress.setFormat(tr("Checking"))
            else:
                progress.setFormat("%p%")
            progress.setValue(int(value))
        if value == 0:
            self.log.appendPlainText(f"{self.jobs[index].name}: {message}")

    def job_finished(self, report):
        self.finished_rows.add(report.index)
        self.job_progress[report.index] = 100
        self.update_batch_progress()
        self.table.removeCellWidget(report.index, 6)
        self.states[self.jobs[report.index]] = report.status
        if report.duration:
            duration = time_label(report.duration)
            self.job_durations[self.jobs[report.index]] = duration
            self.table.setItem(report.index, 3, QTableWidgetItem(duration))
        self.table.setItem(report.index, 6, QTableWidgetItem(tr(report.status)))
        if report.output:
            self.outputs[self.jobs[report.index]] = report.output
        self.row_action(report.index)
        self.save_queue()
        self.total.setValue(self.total.value() + 1)
        summary = f"{tr(report.status)} · {report.name} · {report.elapsed:.1f} s"
        if report.output:
            summary += f" → {report.output.name} · {time_label(report.duration)}"
        for detail in (report.effects, error_text(report.error), *report.warnings, f"{tr('Log')}: {report.log}"):
            if detail:
                summary += "\n" + detail
        self.log.appendPlainText(summary)

    def batch_finished(self, reports, error):
        if error:
            self.log.appendPlainText(f"{tr('Could not run the batch')}: {error_text(str(error))}")
        counts = {status: sum(item.status == status for item in reports)
                  for status in ("Completed", "Failed", "Canceled")}
        summary = (f"{counts['Completed']} {tr('completed')} · {counts['Failed']} {tr('failed')} · "
                   f"{counts['Canceled']} {tr('canceled')} · {len(self.active) - len(reports)} {tr('not started')}")
        self.status.setText(summary)
        self.log.appendPlainText(summary)
        self.last_batch_summary = summary

    def worker_finished(self):
        worker = self.worker
        self.worker = None
        worker.deleteLater()
        self.set_rendering(False)
        if self._close_requested:
            self.close()
        else:
            summary = self.status.text()
            self.refresh_sources(preserve_report=True)
            self.status.setText(summary)

    def stop_render(self):
        if self.worker:
            self.stop.setEnabled(False)
            self.status.setText(tr("Stopping…"))
            self.worker.cancel()

    def closeEvent(self, event):
        if self.updater:
            event.ignore()
            return
        if self.worker and self.worker.isRunning():
            answer = QMessageBox.question(self, tr("Stop Rendering"), tr("Stop the current batch and close VideoAutomation?"))
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._close_requested = True
            self.stop_render()
            event.ignore()
            return
        for task in self.scan_tasks.values():
            task.cancelled.set()
        self.poll.stop()
        if self.monitor.state() != QProcess.ProcessState.NotRunning:
            self.monitor.kill()
            self.monitor.waitForFinished(500)
        self.scan_pool.clear()
        self.persist_settings()
        event.accept()


def main():
    QLocale.setDefault(QLocale("vi_VN" if VI else "en_US"))
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
