
import sys

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QLabel,
    QPushButton,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QComboBox,
    QVBoxLayout,
    QHBoxLayout,
    QGroupBox,
    QFileDialog,
    QProgressBar,
    QMessageBox
)


# =========================
# IMPORT PROJECT MODULES
# =========================

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_ROOT = PROJECT_ROOT / "src"

if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from video_automation.render_worker import RenderWorker


# =========================
# CẤU HÌNH
# =========================

AUDIO_EXTENSIONS = {
    ".mp3",
    ".m4a",
    ".aac"
}

IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp"
}


class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Video Automation")
        self.resize(1000, 760)
        self.setMinimumSize(850, 650)

        # Worker phải được giữ tham chiếu
        # trong suốt thời gian render.
        self.render_worker = None

        self.is_rendering = False
        self.last_report = None

        # =========================
        # CENTRAL WIDGET
        # =========================

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(14)

        # =========================
        # HEADER
        # =========================

        title = QLabel("VIDEO AUTOMATION")
        title.setObjectName("title")

        subtitle = QLabel(
            "Công cụ tự động tạo video từ hình ảnh và âm thanh"
        )
        subtitle.setObjectName("subtitle")

        main_layout.addWidget(title)
        main_layout.addWidget(subtitle)

        # =========================
        # 1. FOLDER SELECTION
        # =========================

        folder_group = QGroupBox("1. Nguồn dữ liệu")

        folder_layout = QVBoxLayout(folder_group)
        folder_layout.setSpacing(10)

        # Audio folder
        self.audio_folder_edit = QLineEdit()
        self.audio_folder_edit.setReadOnly(True)
        self.audio_folder_edit.setPlaceholderText(
            "Chưa chọn thư mục Audio"
        )

        self.audio_folder_button = QPushButton("Chọn thư mục")
        self.audio_folder_button.clicked.connect(
            self.choose_audio_folder
        )

        folder_layout.addLayout(
            self.create_folder_row(
                "Audio:",
                self.audio_folder_edit,
                self.audio_folder_button
            )
        )

        # Image folder
        self.image_folder_edit = QLineEdit()
        self.image_folder_edit.setReadOnly(True)
        self.image_folder_edit.setPlaceholderText(
            "Chưa chọn thư mục Images"
        )

        self.image_folder_button = QPushButton("Chọn thư mục")
        self.image_folder_button.clicked.connect(
            self.choose_image_folder
        )

        folder_layout.addLayout(
            self.create_folder_row(
                "Images:",
                self.image_folder_edit,
                self.image_folder_button
            )
        )

        # Output folder
        self.output_folder_edit = QLineEdit()
        self.output_folder_edit.setReadOnly(True)
        self.output_folder_edit.setPlaceholderText(
            "Chưa chọn thư mục Output"
        )

        self.output_folder_button = QPushButton("Chọn thư mục")
        self.output_folder_button.clicked.connect(
            self.choose_output_folder
        )

        folder_layout.addLayout(
            self.create_folder_row(
                "Output:",
                self.output_folder_edit,
                self.output_folder_button
            )
        )

        main_layout.addWidget(folder_group)

        # =========================
        # 2. AUDIO SELECTION
        # =========================

        audio_group = QGroupBox("2. Chọn các file Audio")

        audio_layout = QVBoxLayout(audio_group)

        self.audio_list = QListWidget()
        self.audio_list.setMinimumHeight(190)

        self.audio_list.itemChanged.connect(
            self.update_selected_audio_count
        )

        audio_layout.addWidget(self.audio_list)

        # Các nút chọn nhanh
        audio_button_layout = QHBoxLayout()

        self.select_all_button = QPushButton("Chọn tất cả")
        self.select_all_button.clicked.connect(
            self.select_all_audio
        )

        self.clear_button = QPushButton("Bỏ chọn tất cả")
        self.clear_button.clicked.connect(
            self.clear_all_audio
        )

        self.selected_audio_label = QLabel(
            "Đã chọn: 0 audio"
        )

        audio_button_layout.addWidget(
            self.select_all_button
        )

        audio_button_layout.addWidget(
            self.clear_button
        )

        audio_button_layout.addStretch()

        audio_button_layout.addWidget(
            self.selected_audio_label
        )

        audio_layout.addLayout(audio_button_layout)

        main_layout.addWidget(
            audio_group,
            stretch=1
        )

        # =========================
        # 3. VIDEO SETTINGS
        # =========================

        settings_group = QGroupBox("3. Thiết lập video")

        settings_layout = QHBoxLayout(settings_group)

        image_label = QLabel("Số ảnh cho mỗi video:")

        self.image_count_combo = QComboBox()

        self.image_count_combo.addItem("1 ảnh", 1)
        self.image_count_combo.addItem("2 ảnh", 2)
        self.image_count_combo.addItem("4 ảnh", 4)

        self.image_count_combo.setCurrentIndex(0)

        self.image_count_combo.currentIndexChanged.connect(
            self.update_ready_state
        )

        settings_layout.addWidget(image_label)

        settings_layout.addWidget(
            self.image_count_combo
        )

        settings_layout.addStretch()

        main_layout.addWidget(settings_group)

        # =========================
        # 4. RENDER STATUS
        # =========================

        status_group = QGroupBox("4. Tiến trình")

        status_layout = QVBoxLayout(status_group)

        self.status_label = QLabel(
            "Chọn thư mục dữ liệu để bắt đầu."
        )

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)

        status_layout.addWidget(self.status_label)
        status_layout.addWidget(self.progress_bar)

        main_layout.addWidget(status_group)

        # =========================
        # RENDER BUTTON
        # =========================

        self.render_button = QPushButton(
            "BẮT ĐẦU RENDER"
        )

        self.render_button.setObjectName(
            "renderButton"
        )

        self.render_button.setEnabled(False)

        self.render_button.clicked.connect(
            self.start_render
        )

        main_layout.addWidget(self.render_button)

        # =========================
        # STYLESHEET
        # =========================

        self.setStyleSheet("""
            QMainWindow {
                background-color: #F5F7FB;
            }

            QLabel#title {
                font-size: 25px;
                font-weight: bold;
                color: #1E293B;
            }

            QLabel#subtitle {
                font-size: 13px;
                color: #64748B;
                margin-bottom: 5px;
            }

            QGroupBox {
                font-size: 14px;
                font-weight: bold;
                color: #334155;
                border: 1px solid #DCE3ED;
                border-radius: 9px;
                margin-top: 10px;
                padding: 12px;
                background-color: white;
            }

            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 5px;
            }

            QLineEdit {
                padding: 8px;
                border: 1px solid #DCE3ED;
                border-radius: 5px;
                background-color: #F8FAFC;
                color: #475569;
            }

            QPushButton {
                padding: 9px 15px;
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                background-color: white;
                color: #334155;
                font-weight: 600;
            }

            QPushButton:hover {
                background-color: #EFF6FF;
                border-color: #93C5FD;
            }

            QPushButton:disabled {
                background-color: #E2E8F0;
                color: #94A3B8;
            }

            QPushButton#renderButton {
                background-color: #2563EB;
                color: white;
                font-size: 15px;
                font-weight: bold;
                padding: 13px;
                border: none;
                border-radius: 7px;
            }

            QPushButton#renderButton:hover {
                background-color: #1D4ED8;
            }

            QPushButton#renderButton:disabled {
                background-color: #94A3B8;
                color: white;
            }

            QListWidget {
                border: 1px solid #DCE3ED;
                border-radius: 5px;
                background-color: #FAFCFF;
                padding: 5px;
            }

            QComboBox {
                min-width: 100px;
                padding: 7px;
                border: 1px solid #CBD5E1;
                border-radius: 5px;
                background-color: white;
            }

            QProgressBar {
                height: 16px;
                border: 1px solid #DCE3ED;
                border-radius: 7px;
                background-color: #F1F5F9;
                text-align: center;
            }

            QProgressBar::chunk {
                background-color: #2563EB;
                border-radius: 6px;
            }
        """)

    # =========================
    # TẠO DÒNG CHỌN FOLDER
    # =========================

    def create_folder_row(
        self,
        label_text,
        line_edit,
        button
    ):

        layout = QHBoxLayout()

        label = QLabel(label_text)
        label.setFixedWidth(65)

        layout.addWidget(label)
        layout.addWidget(line_edit, stretch=1)
        layout.addWidget(button)

        return layout

    # =========================
    # CHỌN THƯ MỤC AUDIO
    # =========================

    def choose_audio_folder(self):

        folder = QFileDialog.getExistingDirectory(
            self,
            "Chọn thư mục Audio"
        )

        if not folder:
            return

        self.audio_folder_edit.setText(folder)

        self.load_audio_files(Path(folder))

    def load_audio_files(self, folder):

        self.audio_list.clear()

        audio_files = sorted(
            path for path in folder.iterdir()
            if (
                path.is_file()
                and path.suffix.lower() in AUDIO_EXTENSIONS
            )
        )

        for audio_path in audio_files:

            item = QListWidgetItem(audio_path.name)

            item.setData(
                Qt.ItemDataRole.UserRole,
                str(audio_path)
            )

            item.setFlags(
                item.flags()
                | Qt.ItemFlag.ItemIsUserCheckable
            )

            item.setCheckState(
                Qt.CheckState.Unchecked
            )

            self.audio_list.addItem(item)

        self.update_selected_audio_count()

        if not audio_files:
            self.status_label.setText(
                "Không tìm thấy file MP3, M4A hoặc AAC."
            )

    # =========================
    # CHỌN THƯ MỤC IMAGES
    # =========================

    def choose_image_folder(self):

        folder = QFileDialog.getExistingDirectory(
            self,
            "Chọn thư mục Images"
        )

        if not folder:
            return

        self.image_folder_edit.setText(folder)

        self.update_ready_state()

    # =========================
    # CHỌN THƯ MỤC OUTPUT
    # =========================

    def choose_output_folder(self):

        folder = QFileDialog.getExistingDirectory(
            self,
            "Chọn thư mục Output"
        )

        if not folder:
            return

        self.output_folder_edit.setText(folder)

        self.update_ready_state()

    # =========================
    # LẤY AUDIO ĐÃ CHỌN
    # =========================

    def get_selected_audio_files(self):

        selected_files = []

        for index in range(self.audio_list.count()):

            item = self.audio_list.item(index)

            if item.checkState() == Qt.CheckState.Checked:

                audio_path = item.data(
                    Qt.ItemDataRole.UserRole
                )

                selected_files.append(
                    Path(audio_path)
                )

        return selected_files

    # =========================
    # LẤY DANH SÁCH ẢNH
    # =========================

    def get_available_images(self):

        folder_text = self.image_folder_edit.text()

        if not folder_text:
            return []

        folder = Path(folder_text)

        if not folder.is_dir():
            return []

        return sorted(
            path for path in folder.iterdir()
            if (
                path.is_file()
                and path.suffix.lower() in IMAGE_EXTENSIONS
            )
        )

    # =========================
    # CHỌN TẤT CẢ AUDIO
    # =========================

    def select_all_audio(self):

        self.audio_list.blockSignals(True)

        for index in range(self.audio_list.count()):

            item = self.audio_list.item(index)

            item.setCheckState(
                Qt.CheckState.Checked
            )

        self.audio_list.blockSignals(False)

        self.update_selected_audio_count()

    # =========================
    # BỎ CHỌN TẤT CẢ AUDIO
    # =========================

    def clear_all_audio(self):

        self.audio_list.blockSignals(True)

        for index in range(self.audio_list.count()):

            item = self.audio_list.item(index)

            item.setCheckState(
                Qt.CheckState.Unchecked
            )

        self.audio_list.blockSignals(False)

        self.update_selected_audio_count()

    # =========================
    # CẬP NHẬT SỐ AUDIO ĐƯỢC CHỌN
    # =========================

    def update_selected_audio_count(self):

        selected_count = len(
            self.get_selected_audio_files()
        )

        self.selected_audio_label.setText(
            f"Đã chọn: {selected_count} audio"
        )

        self.update_ready_state()

    # =========================
    # KIỂM TRA DỮ LIỆU
    # =========================

    def update_ready_state(self):

        if self.is_rendering:
            self.render_button.setEnabled(False)
            return

        selected_audio = self.get_selected_audio_files()

        required_images = self.image_count_combo.currentData()

        available_images = self.get_available_images()

        output_text = self.output_folder_edit.text()

        output_valid = (
            bool(output_text)
            and Path(output_text).is_dir()
        )

        ready = (
            bool(selected_audio)
            and len(available_images) >= required_images
            and output_valid
        )

        self.render_button.setEnabled(ready)

        if not selected_audio:
            self.status_label.setText(
                "Hãy chọn ít nhất một file Audio."
            )

        elif len(available_images) < required_images:
            self.status_label.setText(
                f"Không đủ ảnh để bắt đầu. "
                f"Cần {required_images}, hiện có {len(available_images)} ảnh."
            )

        elif not output_valid:
            self.status_label.setText(
                "Hãy chọn thư mục lưu video."
            )

        else:
            self.status_label.setText(
                "Đã chọn đủ thông tin. Sẵn sàng render."
            )

    # =========================
    # KHÓA / MỞ CÁC ĐIỀU KHIỂN
    # =========================

    def set_controls_enabled(self, enabled):

        self.audio_folder_button.setEnabled(enabled)
        self.image_folder_button.setEnabled(enabled)
        self.output_folder_button.setEnabled(enabled)

        self.audio_list.setEnabled(enabled)

        self.select_all_button.setEnabled(enabled)
        self.clear_button.setEnabled(enabled)

        self.image_count_combo.setEnabled(enabled)

        self.render_button.setEnabled(
            enabled and False
        )

    # =========================
    # BẮT ĐẦU RENDER
    # =========================

    def start_render(self):

        if self.is_rendering:
            return

        audio_files = self.get_selected_audio_files()

        image_folder = Path(
            self.image_folder_edit.text()
        )

        output_folder = Path(
            self.output_folder_edit.text()
        )

        images_per_video = self.image_count_combo.currentData()

        # Kiểm tra dữ liệu lần cuối.
        if not audio_files:
            QMessageBox.warning(
                self,
                "Thiếu Audio",
                "Hãy chọn ít nhất một file Audio."
            )
            return

        available_images = self.get_available_images()

        if len(available_images) < images_per_video:
            QMessageBox.warning(
                self,
                "Không đủ ảnh",
                "Số lượng ảnh hiện tại không đủ để bắt đầu render."
            )
            return

        if not output_folder.is_dir():
            QMessageBox.warning(
                self,
                "Output không hợp lệ",
                "Hãy chọn thư mục Output hợp lệ."
            )
            return

        # =========================
        # XÁC NHẬN RENDER
        # =========================

        confirmation = QMessageBox.question(
            self,
            "Xác nhận Render",
            (
                f"Số video dự kiến: {len(audio_files)}\n"
                f"Số ảnh mỗi video: {images_per_video}\n"
                f"Số ảnh hiện có: {len(available_images)}\n\n"
                "Bắt đầu render?"
            ),
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes
        )

        if confirmation != QMessageBox.StandardButton.Yes:
            return

        # =========================
        # KHỞI TẠO WORKER
        # =========================

        self.is_rendering = True
        self.last_report = None

        self.progress_bar.setValue(0)

        self.status_label.setText(
            "Đang khởi tạo quá trình render..."
        )

        self.set_controls_enabled(False)

        self.render_button.setText(
            "ĐANG RENDER..."
        )

        self.render_worker = RenderWorker(
            audio_files=audio_files,
            image_folder=image_folder,
            output_folder=output_folder,
            images_per_video=images_per_video
        )

        # Kết nối tín hiệu tiến trình.
        self.render_worker.progress_changed.connect(
            self.on_progress_changed
        )

        # Kết nối báo cáo cuối cùng.
        self.render_worker.batch_finished.connect(
            self.on_batch_finished
        )

        # Kết nối khi worker kết thúc.
        self.render_worker.finished.connect(
            self.on_worker_finished
        )

        self.render_worker.start()

    # =========================
    # NHẬN TIẾN TRÌNH
    # =========================

    def on_progress_changed(self, percentage, message):

        self.progress_bar.setValue(percentage)

        self.status_label.setText(message)

    # =========================
    # NHẬN BÁO CÁO
    # =========================

    def on_batch_finished(self, report):

        self.last_report = report

    # =========================
    # WORKER KẾT THÚC
    # =========================

    def on_worker_finished(self):

        self.is_rendering = False

        # Giữ worker tham chiếu đến khi thread kết thúc.
        worker = self.render_worker

        self.render_worker = None

        if worker is not None:
            worker.deleteLater()

        self.render_button.setText(
            "BẮT ĐẦU RENDER"
        )

        self.progress_bar.setValue(100)

        # Tải lại danh sách audio.
        # Các file đã dùng đã được chuyển vào Da_su_dung.
        audio_folder_text = self.audio_folder_edit.text()

        if audio_folder_text:
            audio_folder = Path(audio_folder_text)

            if audio_folder.is_dir():
                self.load_audio_files(audio_folder)

        self.set_controls_enabled(True)

        self.update_ready_state()

        self.status_label.setText(
            "Đã kết thúc quá trình xử lý. Xem báo cáo kết quả."
        )

        if self.last_report:

            QMessageBox.information(
                self,
                "Kết quả Render",
                self.last_report
            )

        else:

            QMessageBox.warning(
                self,
                "Kết quả Render",
                "Worker đã kết thúc nhưng không nhận được báo cáo."
            )

    # =========================
    # KHÔNG ĐÓNG CỬA SỔ KHI ĐANG RENDER
    # =========================

    def closeEvent(self, event):

        if (
            self.render_worker is not None
            and self.render_worker.isRunning()
        ):

            QMessageBox.warning(
                self,
                "Đang Render",
                "Video vẫn đang được render.\n"
                "Hãy chờ quá trình hoàn tất trước khi đóng cửa sổ."
            )

            event.ignore()
            return

        event.accept()


def main():

    app = QApplication(sys.argv)

    window = MainWindow()
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
