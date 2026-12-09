"""Windows desktop interface for the VideoAutomation queue."""
from dataclasses import replace
from pathlib import Path
import sys

from PySide6.QtCore import QThreadPool, QUrl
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
    "audio": "Nguồn audio",
    "images": "Nguồn ảnh",
    "output": "Output",
    "used_audio": "Audio đã dùng",
    "used_images": "Ảnh đã dùng",
    "ffmpeg_dir": "FFmpeg",
}


class MainWindow(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings or Settings.load()
        self.jobs = []
        self.states = {}
        self.active = []
        self.rows = {"audio": [], "images": []}
        self.sources = {}
        self.folders = {}
        self.scans = {"audio": 0, "images": 0}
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
        for kind, title in (("audio", "Chọn audio theo thứ tự ghép"), ("images", "Chọn ảnh theo thứ tự hiển thị")):
            box = QGroupBox(title)
            panel = QVBoxLayout(box)
            source = self.sources[kind] = OrderedSources()
            panel.addWidget(source)
            order = QHBoxLayout()
            order.addWidget(self._button("Lên", lambda _, widget=source: widget.move_current(-1)))
            order.addWidget(self._button("Xuống", lambda _, widget=source: widget.move_current(1)))
            panel.addLayout(order)
            sources.addWidget(box)

        controls = QHBoxLayout()
        editor_layout.addLayout(controls)
        self.choices = {}
        for kind, title in (("overlay", "Overlay"), ("sticker", "Sóng audio"), ("motion", "Chuyển động")):
            controls.addWidget(QLabel(title))
            combo = self.choices[kind] = QComboBox()
            self._populate_choice(kind)
            controls.addWidget(combo)
        controls.addWidget(self._button("Tải lại hiệu ứng", self.reload_effects))
        self.save_job = self._button("Thêm video", self.add_job)
        controls.addWidget(self.save_job)
        self.cancel_edit = self._button("Hủy sửa", self.reset_form)
        controls.addWidget(self.cancel_edit)
        self.cancel_edit.setEnabled(False)

        table_bar = QHBoxLayout()
        layout.addLayout(table_bar)
        table_bar.addWidget(QLabel("Hàng đợi video"), 1)
        self.edit_button = self._button("Sửa video", self.edit_job)
        self.remove_button = self._button("Xóa video", self.remove_job)
        table_bar.addWidget(self.edit_button)
        table_bar.addWidget(self.remove_button)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(("STT", "Tên video", "Audio", "Thời lượng", "Ảnh", "Hiệu ứng", "Trạng thái"))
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
        self.start = self._button("Bắt đầu", self.start_render)
        self.stop = self._button("Dừng", self.stop_render)
        self.stop.setEnabled(False)
        status.addWidget(self.start)
        status.addWidget(self.stop)
        status.addWidget(self._button("Mở Output", self.open_output))
        self.current = QProgressBar()
        self.current.setFormat("Video hiện tại  %p%")
        self.total = QProgressBar()
        self.total.setFormat("Cả lô  %v/%m")
        status.addWidget(self.current, 1)
        status.addWidget(self.total, 1)
        self.status = QLabel("Chọn thư mục nguồn để bắt đầu.")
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
        panel = QGroupBox("Thư mục và xuất video")
        grid = QGridLayout(panel)
        for index, (name, label) in enumerate(FOLDERS.items()):
            row, column = divmod(index, 2)
            base = column * 3
            grid.addWidget(QLabel(label), row, base)
            field = self.folders[name] = QLineEdit(getattr(self.settings, name))
            field.editingFinished.connect(self.persist_settings)
            grid.addWidget(field, row, base + 1)
            grid.addWidget(self._button("Chọn", lambda _, key=name: self.choose_folder(key)), row, base + 2)

        encoding = QHBoxLayout()
        self.encoder = QComboBox()
        self.encoder.addItem("CPU · x264", "libx264")
        self.encoder.addItem("NVIDIA · NVENC", "h264_nvenc")
        self.encoder.setCurrentIndex(max(0, self.encoder.findData(self.settings.encoder)))
        self.crf = QSpinBox()
        self.crf.setRange(0, 51)
        self.crf.setValue(self.settings.crf)
        self.bitrate = QLineEdit(self.settings.bitrate)
        self.bitrate.setPlaceholderText("Ví dụ 9500k")
        for item in (self.encoder, QLabel("CRF / CQ"), self.crf, QLabel("Bitrate tùy chọn"), self.bitrate):
            encoding.addWidget(item)
        encoding.addWidget(self._button("Làm mới nguồn", self.refresh_sources))
        grid.addLayout(encoding, 3, 0, 1, 6)
        self.encoder.currentIndexChanged.connect(self.persist_settings)
        self.crf.valueChanged.connect(self.persist_settings)
        self.bitrate.editingFinished.connect(self.persist_settings)
        return panel

    def choose_folder(self, name):
        field = self.folders[name]
        selected = QFileDialog.getExistingDirectory(self, FOLDERS[name], field.text())
        if not selected:
            return
        field.setText(selected)
        used = {"audio": "used_audio", "images": "used_images"}.get(name)
        if used and not self.folders[used].text():
            self.folders[used].setText(str(Path(selected) / "Da_su_dung"))
        self.persist_settings()
        if name in self.sources:
            self.refresh_sources()
        elif name == "ffmpeg_dir":
            self.refresh_sources()
            self.reload_effects()

    def persist_settings(self, *_):
        for name, field in self.folders.items():
            setattr(self.settings, name, field.text().strip())
        self.settings.encoder = self.encoder.currentData()
        self.settings.crf = self.crf.value()
        self.settings.bitrate = self.bitrate.text().strip()
        try:
            self.settings.save()
        except OSError as error:
            self.statusBar().showMessage(f"Không lưu được cài đặt: {error}", 8000)

    def refresh_sources(self, preserve_report=False):
        if not preserve_report:
            self.last_batch_summary = ""
        for kind in self.sources:
            previous = self.scan_tasks.pop(kind, None)
            if previous:
                previous.cancelled.set()
            self.scans[kind] += 1
            directory = self.folders[kind].text().strip()
            if directory:
                self.status.setText("Đang đọc thư mục nguồn…")
                task = ScanSources(self.scans[kind], kind, directory, self.folders["ffmpeg_dir"].text().strip())
                self.scan_tasks[kind] = task
                task.signals.finished.connect(self.scan_finished)
                self.scan_pool.start(task)
            else:
                self.rows[kind] = []
        self.update_sources()

    def scan_finished(self, token, kind, rows, warnings):
        if token != self.scans[kind]:
            return
        self.scan_tasks.pop(kind, None)
        self.rows[kind] = rows
        self.update_sources()
        if self.worker is None:
            self.status.setText(self.last_batch_summary or
                                f"{len(self.rows['audio'])} audio · {len(self.rows['images'])} ảnh")
        if warnings:
            self.log.appendPlainText("\n".join(warnings))
        if self.worker is None:
            self.refresh_table()

    def update_sources(self, selected=None):
        others = [job for index, job in enumerate(self.jobs) if index != self.editing]
        for kind, source in self.sources.items():
            occupied = {path for job in others for path in getattr(job, kind)}
            active = source.paths if selected is None else selected.get(kind, ())
            source.set_sources(self.rows[kind], occupied, [path for path in active if path not in occupied])

    def _populate_choice(self, kind, selected=RANDOM):
        combo = self.choices[kind]
        combo.clear()
        combo.addItem("Ngẫu nhiên", RANDOM)
        if kind != "motion":
            combo.addItem("Không", NONE)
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
            tuple(self.sources["audio"].paths), tuple(self.sources["images"].paths),
            **{kind: combo.currentData() for kind, combo in self.choices.items()},
        )
        try:
            job.validate(other for index, other in enumerate(self.jobs) if index != self.editing)
        except ValueError as error:
            QMessageBox.warning(self, "Kiểm tra video", str(error))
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
        if self.states.get(job) == "Thành công":
            return
        self.editing = index
        self.update_sources({"audio": job.audio, "images": job.images})
        for kind in self.choices:
            self._populate_choice(kind, getattr(job, kind))
        self.save_job.setText("Lưu video")
        self.cancel_edit.setEnabled(True)

    def reset_form(self):
        self.editing = None
        self.update_sources({})
        for kind in self.choices:
            self._populate_choice(kind)
        self.save_job.setText("Thêm video")
        self.cancel_edit.setEnabled(False)

    def remove_job(self):
        index = self.table.currentRow()
        if 0 <= index < len(self.jobs):
            self.states.pop(self.jobs.pop(index), None)
            self.reset_form()
            self.refresh_table()

    def refresh_table(self):
        durations = {path: seconds for path, seconds, _ in self.rows["audio"]}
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
                   self.states.get(job, "Chờ"))
            for column, value in enumerate(row):
                self.table.setItem(index, column, QTableWidgetItem(str(value)))

    def open_output(self):
        directory = self.folders["output"].text().strip()
        if directory and Path(directory).is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(directory))

    def start_render(self):
        from video_automation.render_worker import RenderWorker

        if self.worker or self.library is None:
            self.status.setText("Đang tải thư viện hiệu ứng.")
            return
        self.active = [(index, job) for index, job in enumerate(self.jobs)
                       if self.states.get(job) != "Thành công"]
        if not self.active:
            self.status.setText("Thêm video vào hàng đợi trước khi render.")
            return
        if not self.folders["output"].text().strip():
            self.status.setText("Hãy chọn thư mục Output.")
            return
        for used, source in (("used_audio", "audio"), ("used_images", "images")):
            if not self.folders[used].text().strip() and self.folders[source].text().strip():
                self.folders[used].setText(str(Path(self.folders[source].text()) / "Da_su_dung"))
        self.persist_settings()

        for _, job in self.active:
            self.states[job] = "Chưa chạy"
        self.refresh_table()
        self.total.setRange(0, len(self.active))
        self.total.setValue(0)
        self.current.setValue(0)
        self.status.setText("Đang kiểm tra lô…")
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
        self.table.setItem(index, 6, QTableWidgetItem("Đang render" if value else "Kiểm tra"))
        if value == 0:
            self.log.appendPlainText(f"{self.jobs[index].name}: {message}")

    def job_finished(self, report):
        self.states[self.jobs[report.index]] = report.status
        self.table.setItem(report.index, 6, QTableWidgetItem(report.status))
        self.total.setValue(self.total.value() + 1)
        summary = f"{report.status} · {report.name} · {report.elapsed:.1f} giây"
        if report.output:
            summary += f" → {report.output.name} · {time_label(report.duration)}"
        for detail in (report.effects, report.error, *report.warnings, f"Log: {report.log}"):
            if detail:
                summary += "\n" + detail
        self.log.appendPlainText(summary)

    def batch_finished(self, reports, error):
        if error:
            self.log.appendPlainText(f"Không thể chạy lô: {error}")
        counts = {status: sum(item.status == status for item in reports)
                  for status in ("Thành công", "Lỗi", "Đã hủy")}
        summary = (f"{counts['Thành công']} thành công · {counts['Lỗi']} lỗi · "
                   f"{counts['Đã hủy']} đã hủy · {len(self.active) - len(reports)} chưa chạy")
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
            self.status.setText("Đang dừng…")
            self.worker.cancel()

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            answer = QMessageBox.question(self, "Dừng render", "Dừng lô đang chạy và đóng ứng dụng?")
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
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
