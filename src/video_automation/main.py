"""Windows desktop interface for the VideoAutomation queue."""
from dataclasses import replace
from pathlib import Path
import sys

from PySide6.QtCore import QLocale, QThreadPool, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFormLayout, QGridLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from video_automation.effect_library import LibraryScan
from video_automation.jobs import NONE, RANDOM, VideoJob
from video_automation.settings import Settings
from video_automation.widgets import OrderedSources, ScanSources, time_label


FOLDERS = {
    "audio": "Audio Source 1",
    "audio_secondary": "Audio Source 2",
    "images": "Image Source",
    "output": "Output",
    "used_audio": "Used Audio",
    "used_images": "Used Images",
    "ffmpeg_dir": "FFmpeg",
}


SOURCE_FIELDS = {"audio": ("audio", "audio_secondary"), "images": ("images",)}
USED_FIELDS = {"audio": "used_audio", "images": "used_images"}
SOURCE_TITLES = {"audio": "Audio 1", "audio_secondary": "Audio 2", "images": "Background Images"}


class MainWindow(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings or Settings.load()
        self.jobs = []
        self.states = {}
        self.active = []
        self.rows = {panel: [] for panel in SOURCE_TITLES}
        self.sources = {}
        self.source_boxes = {}
        self.audio_sorts = {}
        self.selection = {kind: [] for kind in SOURCE_FIELDS}
        self.folders = {}
        self.scans = {panel: 0 for panel in SOURCE_TITLES}
        self.scan_tasks = {}
        self.last_batch_summary = ""
        self.scan_pool = QThreadPool(self)
        self.scan_pool.setMaxThreadCount(3)
        self.editing = None
        self.worker = None
        self.library = None
        self.library_scan = 0
        self._close_requested = False

        self.setWindowTitle("VideoAutomation")
        self.resize(1130, 860)
        central = QWidget()
        layout = QVBoxLayout(central)
        self.setCentralWidget(central)

        self.editor = QWidget()
        layout.addWidget(self.editor, 4)
        editor_layout = QVBoxLayout(self.editor)
        editor_layout.addWidget(self._settings_panel())

        sources = QHBoxLayout()
        editor_layout.addLayout(sources, 1)
        for kind, panels in SOURCE_FIELDS.items():
            for key in panels:
                box = self.source_boxes[key] = QGroupBox(SOURCE_TITLES[key])
                panel = QVBoxLayout(box)
                if kind == "audio":
                    panel.addLayout(self._audio_sort_control(key))
                source = self.sources[key] = OrderedSources(self.selection[kind])
                panel.addWidget(source)
                sources.addWidget(box, 2 if kind == "audio" else 1)

        controls = QHBoxLayout()
        editor_layout.addLayout(controls)
        self.choices = {}
        for kind, title in (("overlay", "Overlay"), ("sticker", "Waveform"), ("motion", "Motion")):
            controls.addWidget(QLabel(title))
            combo = self.choices[kind] = QComboBox()
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
            self._populate_choice(kind)
            controls.addWidget(combo)
        controls.addWidget(self._button("Reload Effects", self.reload_effects))
        self.save_job = self._button("Add Video", self.add_job)
        controls.addWidget(self.save_job)
        self.cancel_edit = self._button("Cancel Edit", self.reset_form)
        controls.addWidget(self.cancel_edit)
        self.cancel_edit.setEnabled(False)

        table_bar = QHBoxLayout()
        layout.addLayout(table_bar)
        table_bar.addWidget(QLabel("Video Queue"), 1)
        self.edit_button = self._button("Edit Video", self.edit_job)
        self.remove_button = self._button("Remove Video", self.remove_job)
        table_bar.addWidget(self.edit_button)
        table_bar.addWidget(self.remove_button)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(("No.", "Video Name", "Audio", "Duration", "Images", "Effects", "Status"))
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 45)
        self.table.setColumnWidth(1, 220)
        self.table.setColumnWidth(5, 220)
        layout.addWidget(self.table, 2)

        status = QHBoxLayout()
        layout.addLayout(status)
        self.start = self._button("Start", self.start_render)
        self.stop = self._button("Stop", self.stop_render)
        self.stop.setEnabled(False)
        status.addWidget(self.start)
        status.addWidget(self.stop)
        status.addWidget(self._button("Open Output", self.open_output))
        self.current = QProgressBar()
        self.current.setFormat("Current Video  %p%")
        self.total = QProgressBar()
        self.total.setFormat("Batch  %v/%m")
        status.addWidget(self.current, 1)
        status.addWidget(self.total, 1)
        self.status = QLabel("Choose a source folder to get started.")
        layout.addWidget(self.status)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(1000)
        layout.addWidget(self.log, 1)

        self.refresh_sources()
        self.reload_effects()

    @staticmethod
    def _button(label, callback):
        button = QPushButton(label)
        button.clicked.connect(callback)
        return button

    def _settings_panel(self):
        panel = QGroupBox("Folders and Encoding")
        grid = QGridLayout(panel)
        for index, (name, label) in enumerate(FOLDERS.items()):
            row, column = divmod(index, 2)
            base = column * 3
            grid.addWidget(QLabel(label), row, base)
            field = self.folders[name] = QLineEdit(getattr(self.settings, name))
            field.editingFinished.connect(self.persist_settings)
            grid.addWidget(field, row, base + 1)
            grid.addWidget(self._button("Browse", lambda _, key=name: self.choose_folder(key)), row, base + 2)

        encoding = QHBoxLayout()
        self.encoder = QComboBox()
        self.encoder.addItem("CPU · x264", "libx264")
        self.encoder.addItem("NVIDIA · NVENC", "h264_nvenc")
        self.encoder.setCurrentIndex(max(0, self.encoder.findData(self.settings.encoder)))
        self.crf = QSpinBox()
        self.crf.setRange(0, 51)
        self.crf.setValue(self.settings.crf)
        self.bitrate = QLineEdit(self.settings.bitrate)
        self.bitrate.setPlaceholderText("e.g. 9500k")
        for item in (self.encoder, QLabel("CRF / CQ"), self.crf, QLabel("Optional Bitrate"), self.bitrate):
            encoding.addWidget(item)
        self.refresh_button = self._button("Refresh Sources", self.refresh_sources)
        encoding.addWidget(self.refresh_button)
        grid.addLayout(encoding, (len(FOLDERS) + 1) // 2, 0, 1, 6)
        self.encoder.currentIndexChanged.connect(self.persist_settings)
        self.crf.valueChanged.connect(self.persist_settings)
        self.bitrate.editingFinished.connect(self.persist_settings)
        return panel

    def _audio_sort_control(self, panel):
        row = QHBoxLayout()
        row.addWidget(QLabel("Sort by"))
        combo = self.audio_sorts[panel] = QComboBox()
        for label, value in (("Name", "name"), ("Length: Shortest First", "shortest"),
                             ("Length: Longest First", "longest")):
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
        selected = QFileDialog.getExistingDirectory(
            self, FOLDERS[name], field.text(),
            QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontUseNativeDialog,
        )
        if not selected:
            return
        field.setText(selected)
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
        try:
            self.settings.save()
        except OSError as error:
            self.statusBar().showMessage(f"Could not save settings: {error}", 8000)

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
            directory = self.folders[panel].text().strip()
            if directory:
                task = ScanSources(self.scans[panel], panel, (directory,), ffmpeg_dir)
                self.scan_tasks[panel] = task
                task.signals.finished.connect(self.scan_finished)
                self.scan_pool.start(task)
        self.update_sources()

    def scan_finished(self, token, panel, rows, warnings):
        if token != self.scans[panel]:
            return
        self.scan_tasks.pop(panel, None)
        self.rows[panel] = rows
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
                state = "Scanning…" if panel in self.scan_tasks else f"{counts[panel]} {'file' if counts[panel] == 1 else 'files'}"
                self.source_boxes[panel].setTitle(f"{SOURCE_TITLES[panel]} · {state}")
        self.save_job.setEnabled(not self.scan_tasks)
        if self.worker is None:
            self.status.setText(self.last_batch_summary or (
                "Scanning source folders…" if self.scan_tasks else
                f"Audio 1: {counts['audio']} · Audio 2: {counts['audio_secondary']} · Images: {counts['images']}"
            ))

    def _populate_choice(self, kind, selected=RANDOM):
        combo = self.choices[kind]
        combo.clear()
        combo.addItem("Random", RANDOM)
        if kind != "motion":
            combo.addItem("None", NONE)
        if self.library:
            for entry in self.library.entries(kind):
                combo.addItem(entry.title, entry.id)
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
            QMessageBox.warning(self, "Invalid Video", str(error))
            return
        if self.editing is None:
            self.jobs.append(job)
        else:
            self.states.pop(self.jobs[self.editing], None)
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
        self.save_job.setText("Save Video")
        self.cancel_edit.setEnabled(True)

    def reset_form(self):
        self.editing = None
        self.update_sources({})
        for kind in self.choices:
            self._populate_choice(kind)
        self.save_job.setText("Add Video")
        self.cancel_edit.setEnabled(False)

    def remove_job(self):
        index = self.table.currentRow()
        if 0 <= index < len(self.jobs):
            self.states.pop(self.jobs.pop(index), None)
            self.reset_form()
            self.refresh_table()

    def refresh_table(self):
        durations = {path: seconds for panel in SOURCE_FIELDS["audio"] for path, seconds, _ in self.rows[panel]}
        self.table.setRowCount(len(self.jobs))
        for index, job in enumerate(self.jobs):
            seconds = [durations.get(path) for path in job.audio]
            duration = time_label(sum(seconds)) if all(value is not None for value in seconds) else "—"
            choices = []
            for kind, combo in self.choices.items():
                value = getattr(job, kind)
                item = combo.findData(value)
                choices.append(combo.itemText(item) if item >= 0 else value)
            row = (index + 1, job.name, len(job.audio), duration, len(job.images), " / ".join(choices),
                   self.states.get(job, "Pending"))
            for column, value in enumerate(row):
                self.table.setItem(index, column, QTableWidgetItem(str(value)))

    def open_output(self):
        directory = self.folders["output"].text().strip()
        if directory and Path(directory).is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(directory))

    def start_render(self):
        from video_automation.render_worker import RenderWorker

        if self.worker or self.library is None:
            self.status.setText("Loading the effect library.")
            return
        self.active = [(index, job) for index, job in enumerate(self.jobs)
                       if self.states.get(job) != "Completed"]
        if not self.active:
            self.status.setText("Add a video to the queue before starting.")
            return
        if not self.folders["output"].text().strip():
            self.status.setText("Choose an output folder.")
            return
        self.set_used_folder_defaults()
        self.persist_settings()

        for _, job in self.active:
            self.states[job] = "Not Started"
        self.refresh_table()
        self.total.setRange(0, len(self.active))
        self.total.setValue(0)
        self.current.setValue(0)
        self.status.setText("Checking the batch…")
        self.batch_positions = {index: position for position, (index, _) in enumerate(self.active, 1)}
        self.worker = RenderWorker(self.active, replace(self.settings), self.library, self)
        self.worker.progress_changed.connect(self.render_progress)
        self.worker.job_finished.connect(self.job_finished)
        self.worker.batch_finished.connect(self.batch_finished)
        self.worker.finished.connect(self.worker_finished)
        self.set_rendering(True)
        self.worker.start()

    def set_rendering(self, running):
        for widget in (self.editor, self.edit_button, self.remove_button, self.start):
            widget.setEnabled(not running)
        self.stop.setEnabled(running)

    def render_progress(self, index, value, message):
        position = self.batch_positions[index]
        self.status.setText(f"{position}/{len(self.active)} · {self.jobs[index].name} · {message}")
        self.current.setValue(value)
        self.table.setItem(index, 6, QTableWidgetItem("Rendering" if value else "Checking"))
        if value == 0:
            self.log.appendPlainText(f"{self.jobs[index].name}: {message}")

    def job_finished(self, report):
        self.states[self.jobs[report.index]] = report.status
        self.table.setItem(report.index, 6, QTableWidgetItem(report.status))
        self.total.setValue(self.total.value() + 1)
        summary = f"{report.status} · {report.name} · {report.elapsed:.1f} s"
        if report.output:
            summary += f" → {report.output.name} · {time_label(report.duration)}"
        for detail in (report.effects, report.error, *report.warnings, f"Log: {report.log}"):
            if detail:
                summary += "\n" + detail
        self.log.appendPlainText(summary)

    def batch_finished(self, reports, error):
        if error:
            self.log.appendPlainText(f"Could not run the batch: {error}")
        counts = {status: sum(item.status == status for item in reports)
                  for status in ("Completed", "Failed", "Canceled")}
        summary = (f"{counts['Completed']} completed · {counts['Failed']} failed · "
                   f"{counts['Canceled']} canceled · {len(self.active) - len(reports)} not started")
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
            self.status.setText("Stopping…")
            self.worker.cancel()

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            answer = QMessageBox.question(self, "Stop Rendering", "Stop the current batch and close VideoAutomation?")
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
    QLocale.setDefault(QLocale("en_US"))
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
