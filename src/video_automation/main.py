"""Windows desktop interface for the VideoAutomation queue."""
from dataclasses import replace
from pathlib import Path
import sys

from PySide6.QtCore import QLocale, QSize, QThreadPool, QUrl, Qt
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDialog, QFileDialog, QFormLayout,
    QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
    QSizePolicy, QSpinBox, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

from video_automation.effect_library import LibraryScan
from video_automation.language import VI, tr, error_text
from video_automation.jobs import NONE, RANDOM, VideoJob
from video_automation.settings import Settings
from video_automation.ui_style import WORKSPACE_STYLE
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


class MainWindow(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings or Settings.load()
        self.jobs = []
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

        self.setWindowTitle("VideoAutomation")
        available = self.screen().availableGeometry()
        self.resize(min(1400, available.width()), min(945, available.height()))
        self.setMinimumSize(840, 590)
        self.setStyleSheet(WORKSPACE_STYLE)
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
        self.settings_button = self._button(tr("Settings"), self._show_settings)
        top.addWidget(self.settings_button)
        layout.addWidget(header)

        scroll = QScrollArea()
        scroll.setObjectName("workScroll")
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("workspaceBody")
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(17, 13, 17, 13)
        body_layout.setSpacing(12)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)

        self.editor = QWidget()
        editor_layout = QVBoxLayout(self.editor)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        editor_layout.setSpacing(12)
        title = QHBoxLayout()
        title.addWidget(self._label(tr("Media selection"), "workspaceTitle"), 1)
        self.refresh_button = self._button(tr("Refresh Sources"), self.refresh_sources)
        title.addWidget(self.refresh_button)
        editor_layout.addLayout(title)
        workspace = QHBoxLayout()
        workspace.setSpacing(12)
        sources = QVBoxLayout()
        sources.setSpacing(12)
        audio = QHBoxLayout()
        audio.setSpacing(12)
        for key in SOURCE_FIELDS["audio"]:
            audio.addWidget(self._source_panel(key, "audio"), 1)
        sources.addLayout(audio)
        sources.addWidget(self._source_panel("images", "images"))
        workspace.addLayout(sources, 1)
        workspace.addWidget(self._draft_panel())
        editor_layout.addLayout(workspace)
        body_layout.addWidget(self.editor)

        body_layout.addWidget(self._queue_panel())
        body_layout.addStretch(1)
        layout.addWidget(self._output_panel())
        self.settings_dialog = self._settings_panel()
        self._update_output_label()
        self.refresh_sources()
        self.reload_effects()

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
        header.addWidget(self._label(FOLDERS[key], "sectionTitle"), 1)
        header.addWidget(self._button(tr("Change folder"), lambda _, name=key: self.choose_folder(name)))
        layout.addLayout(header)
        field = self._folder_field(key)
        field.setObjectName("sourcePath")
        layout.addWidget(field)
        self.source_counts[key] = self._label("", "muted")
        if kind == "audio":
            sort = QHBoxLayout()
            sort.addWidget(self.source_counts[key])
            sort.addStretch()
            sort.addLayout(self._audio_sort_control(key))
            layout.addLayout(sort)
            columns = QHBoxLayout()
            columns.setContentsMargins(27, 0, 8, 0)
            columns.addWidget(self._label(tr("File name"), "muted"), 1)
            columns.addWidget(self._label(tr("Duration"), "muted"))
            layout.addLayout(columns)
        else:
            header.insertWidget(1, self.source_counts[key])
        source = self.sources[key] = OrderedSources(self.selection[kind], gallery=kind == "images")
        source.setAccessibleName(FOLDERS[key])
        source.paths_changed.connect(self._update_draft)
        source.setFixedHeight(173 if kind == "images" else 126)
        layout.addWidget(source)
        return panel

    def _draft_panel(self):
        panel, layout = self._panel()
        panel.setMinimumWidth(265)
        panel.setMaximumWidth(335)
        layout.addWidget(self._label(tr("Selected for this video"), "sectionTitle"))
        self.draft_duration = self._label("", "duration")
        layout.addWidget(self.draft_duration)
        self.draft_audio_title = self._label("", "muted")
        layout.addWidget(self.draft_audio_title)
        self.draft_audio = QListWidget()
        self.draft_audio.setObjectName("mediaList")
        self.draft_audio.setAccessibleName(tr("Selected audio files"))
        self.draft_audio.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.draft_audio.setFixedHeight(86)
        layout.addWidget(self.draft_audio)
        self.draft_images = self._label("", "muted")
        self.draft_images.setWordWrap(True)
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
        controls.addRow(self._button(tr("Reload Effects"), self.reload_effects))
        self.effects_toggle = self._disclosure(tr("Effects · Random"), effects)
        layout.addWidget(self.effects_toggle)
        layout.addWidget(effects)

        self.preview_image = self._label(tr("Select a background image"), "previewImage")
        self.preview_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_image.setFixedHeight(103)
        preview_toggle = self._disclosure(tr("Preview"), self.preview_image)
        preview_toggle.toggled.connect(self._update_preview)
        layout.addWidget(preview_toggle)
        layout.addWidget(self.preview_image)
        layout.addStretch(1)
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
        table_bar.addWidget(self.edit_button)
        table_bar.addWidget(self.remove_button)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels((tr("No."), tr("Video Name"), tr("Audio"), tr("Duration"), tr("Images"), tr("Effects"), tr("Status")))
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
        self.table.setFixedHeight(117)
        layout.addWidget(self.table)
        self.log = QPlainTextEdit()
        self.log.setObjectName("renderLog")
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(1000)
        self.log.setFixedHeight(100)
        layout.addWidget(self._disclosure(tr("Render log"), self.log))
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
        bar.addWidget(self.stop)
        layout.addLayout(bar)
        self.progress = QWidget()
        status = QHBoxLayout(self.progress)
        status.setContentsMargins(0, 0, 0, 0)
        self.current = QProgressBar()
        self.current.setFormat(tr("Current Video  %p%"))
        self.total = QProgressBar()
        self.total.setFormat(tr("Batch  %v/%m"))
        status.addWidget(self.current, 1)
        status.addWidget(self.total, 1)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.status = self._label(tr("Choose a source folder to get started."), "muted")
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
        self.encoder = QComboBox()
        self.encoder.addItem("CPU · x264", "libx264")
        self.encoder.addItem("NVIDIA · NVENC", "h264_nvenc")
        self.encoder.setCurrentIndex(max(0, self.encoder.findData(self.settings.encoder)))
        self.crf = QSpinBox()
        self.crf.setRange(0, 51)
        self.crf.setValue(self.settings.crf)
        self.bitrate = QLineEdit(self.settings.bitrate)
        self.bitrate.setPlaceholderText(tr("e.g. 9500k"))
        form.addRow(tr("Video encoder"), self.encoder)
        form.addRow("CRF / CQ", self.crf)
        form.addRow(tr("Optional bitrate"), self.bitrate)
        layout.addLayout(form)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self._button(tr("Done"), dialog.accept, "primary"))
        layout.addLayout(actions)
        self.encoder.currentIndexChanged.connect(self.persist_settings)
        self.crf.valueChanged.connect(self.persist_settings)
        self.bitrate.editingFinished.connect(self.persist_settings)
        dialog.finished.connect(self.persist_settings)
        return dialog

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
            self.refresh_sources()
        elif name == "ffmpeg_dir":
            self.refresh_sources()
            self.reload_effects()

    def persist_settings(self, *_):
        for name, field in self.folders.items():
            setattr(self.settings, name, field.text().strip())
        for panel, combo in self.audio_sorts.items():
            setattr(self.settings, f"{panel}_sort", combo.currentData())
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

    def refresh_sources(self, preserve_report=False):
        if not preserve_report:
            self.last_batch_summary = ""
        ffmpeg_dir = self.folders["ffmpeg_dir"].text().strip()
        for panel in self.sources:
            previous = self.scan_tasks.pop(panel, None)
            if previous:
                previous.cancelled.set()
            self.scans[panel] += 1
            self.rows[panel] = []
            self.media_rows[panel] = {}
            directory = self.folders[panel].text().strip()
            if directory:
                task = ScanSources(self.scans[panel], panel, (directory,), ffmpeg_dir, self.thumbnails)
                self.scan_tasks[panel] = task
                task.signals.finished.connect(self.scan_finished)
                self.scan_pool.start(task)
        self.update_sources()

    def scan_finished(self, token, panel, rows, warnings):
        if token != self.scans[panel]:
            return
        self.scan_tasks.pop(panel, None)
        self.rows[panel] = rows
        self.media_rows[panel] = {path: (duration, image) for path, duration, image in rows}
        if warnings:
            self.log.appendPlainText("\n".join(warnings))
        self.update_sources()
        if self.worker is None and not self.scan_tasks:
            self.refresh_table()

    def update_sources(self, selected=None):
        others = [job for index, job in enumerate(self.jobs) if index != self.editing]
        counts = {}
        for kind, panels in SOURCE_FIELDS.items():
            occupied = {path for job in others for path in getattr(job, kind)}
            rows_by_panel = {}
            available = set()
            for panel in panels:
                rows = [row for row in self.rows[panel] if row[0] not in available]
                rows_by_panel[panel] = rows
                available.update(path for path, _, _ in rows)
            selection = self.selection[kind]
            if selected is not None:
                selection[:] = selected.get(kind, ())
            selection[:] = [path for path in selection if path not in occupied and
                            (path in available or self.scan_tasks or self.editing is not None)]
            for index, panel in enumerate(panels):
                rows = rows_by_panel[panel]
                if kind == "audio":
                    order = self.audio_sorts[panel].currentData()
                    if order != "name":
                        rows = sorted(rows, key=lambda row: row[1], reverse=order == "longest")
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
            self.draft_audio.addItem(tr("Select audio from either source."))
        total = time_label(sum(durations)) if all(value is not None for value in durations) else "—"
        self.draft_duration.setText(f"{tr('Total audio duration')} · {total}")
        limit = 3
        displayed = ", ".join(path.name for path in images[:limit])
        if len(images) > limit:
            displayed += f" + {len(images) - limit} {tr('more')}"
        detail = displayed or tr("Choose one or more images.")
        self.draft_images.setText(f"{tr('Backgrounds')} · {len(images)}\n{detail}")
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

    def add_job(self):
        job = VideoJob(
            tuple(self.selection["audio"]), tuple(self.selection["images"]),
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

    def edit_job(self):
        index = self.table.currentRow()
        if not 0 <= index < len(self.jobs):
            return
        job = self.jobs[index]
        if self.states.get(job) == "Completed":
            return
        self.editing = index
        self.update_sources({"audio": job.audio, "images": job.images})
        for kind in self.choices:
            self._populate_choice(kind, getattr(job, kind))
        self.save_job.setText(tr("Save video"))
        self.cancel_edit.show()

    def reset_form(self):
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
            self.reset_form()
            self.refresh_table()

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

    def open_output(self):
        directory = self.folders["output"].text().strip()
        if directory and Path(directory).is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(directory))

    def start_render(self):
        from video_automation.render_worker import RenderWorker

        if self.worker or self.library is None:
            self.status.setText(tr("Loading the effect library."))
            return
        self.active = [(index, job) for index, job in enumerate(self.jobs)
                       if self.states.get(job) != "Completed"]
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
        self.batch_positions = {index: position for position, (index, _) in enumerate(self.active, 1)}
        self.worker = RenderWorker(self.active, replace(self.settings), self.library, self)
        self.worker.progress_changed.connect(self.render_progress)
        self.worker.job_finished.connect(self.job_finished)
        self.worker.batch_finished.connect(self.batch_finished)
        self.worker.finished.connect(self.worker_finished)
        self.set_rendering(True)
        self.worker.start()

    def set_rendering(self, running):
        for widget in (self.editor, self.settings_button, self.edit_button, self.remove_button, self.start):
            widget.setEnabled(not running)
        self.stop.setEnabled(running)
        self.progress.setVisible(running)

    def render_progress(self, index, value, message):
        position = self.batch_positions[index]
        self.status.setText(f"{position}/{len(self.active)} · {self.jobs[index].name} · {message}")
        self.current.setValue(value)
        self.table.setItem(index, 6, QTableWidgetItem(tr("Rendering") if value else tr("Checking")))
        if value == 0:
            self.log.appendPlainText(f"{self.jobs[index].name}: {message}")

    def job_finished(self, report):
        self.states[self.jobs[report.index]] = report.status
        if report.duration:
            duration = time_label(report.duration)
            self.job_durations[self.jobs[report.index]] = duration
            self.table.setItem(report.index, 3, QTableWidgetItem(duration))
        self.table.setItem(report.index, 6, QTableWidgetItem(tr(report.status)))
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
