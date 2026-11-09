
import random
import shutil

from pathlib import Path

from PySide6.QtCore import QThread, Signal

from .render_pipeline import render_effects_video


IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp"
}


class RenderWorker(QThread):
    """Chạy quá trình render video ở luồng riêng."""

    # Phát phần trăm tiến trình và nội dung trạng thái.
    progress_changed = Signal(int, str)

    # Phát báo cáo tổng kết sau khi hoàn thành.
    batch_finished = Signal(str)

    def __init__(
        self,
        audio_files: list[Path],
        image_folder: Path,
        output_folder: Path,
        images_per_video: int
    ):
        super().__init__()

        self.audio_files = list(audio_files)
        self.image_folder = image_folder
        self.output_folder = output_folder
        self.images_per_video = images_per_video

    # =========================
    # TÌM ẢNH CHƯA SỬ DỤNG
    # =========================

    def get_available_images(self):
        """Chỉ lấy ảnh trực tiếp trong thư mục Images."""

        return sorted(
            path
            for path in self.image_folder.iterdir()
            if (
                path.is_file()
                and path.suffix.lower() in IMAGE_EXTENSIONS
            )
        )

    # =========================
    # CHUYỂN FILE VÀO DA_SU_DUNG
    # =========================

    @staticmethod
    def move_to_used_folder(source_path: Path):
        """Chuyển file vào Da_su_dung, không ghi đè file cũ."""

        if not source_path.exists():
            raise FileNotFoundError(
                f"File nguon khong con ton tai: {source_path}"
            )

        used_folder = source_path.parent / "Da_su_dung"
        used_folder.mkdir(parents=True, exist_ok=True)

        destination = used_folder / source_path.name

        # Tránh ghi đè nếu tên file đã tồn tại.
        counter = 1

        while destination.exists():
            destination = (
                used_folder
                / f"{source_path.stem}_{counter}{source_path.suffix}"
            )
            counter += 1

        shutil.move(
            str(source_path),
            str(destination)
        )

        return destination

    # =========================
    # CHẠY RENDER
    # =========================

    def run(self):

        total = len(self.audio_files)

        completed = 0
        failed = []
        skipped = []
        warnings = []

        insufficient_audio_count = 0
        remaining_image_count = 0

        try:
            available_images = self.get_available_images()

            # Kiểm tra số lượng ảnh có đủ dựng ít nhất một video.
            if len(available_images) < self.images_per_video:
                self.batch_finished.emit(
                    "Không đủ ảnh để bắt đầu render.\n"
                    f"Cần: {self.images_per_video} ảnh.\n"
                    f"Hiện có: {len(available_images)} ảnh."
                )
                return

            self.output_folder.mkdir(
                parents=True,
                exist_ok=True
            )

            rng = random.Random()

            # Xử lý lần lượt từng audio.
            for index, audio_path in enumerate(self.audio_files):

                current_number = index + 1

                # Nếu không đủ ảnh cho video tiếp theo, dừng.
                if len(available_images) < self.images_per_video:

                    insufficient_audio_count = total - index
                    remaining_image_count = len(available_images)

                    break

                output_path = (
                    self.output_folder
                    / f"{audio_path.stem}.mp4"
                )

                # Không ghi đè video đã tồn tại.
                if output_path.exists():

                    skipped.append(audio_path.name)

                    percentage = int(
                        current_number / total * 100
                    )

                    self.progress_changed.emit(
                        percentage,
                        f"Bo qua video da ton tai: {audio_path.name}"
                    )

                    continue

                # Chọn ảnh ngẫu nhiên, không trùng trong video.
                selected_images = rng.sample(
                    available_images,
                    self.images_per_video
                )

                self.progress_changed.emit(
                    int(index / total * 100),
                    f"Dang render video {current_number}/{total}: "
                    f"{audio_path.name}"
                )

                try:
                    # Gọi bộ dựng video đã hoàn thành.
                    render_effects_video(
                        audio_path=audio_path,
                        image_paths=selected_images,
                        output_path=output_path
                    )

                except Exception as error:

                    # Render thất bại: giữ nguyên file nguồn.
                    failed.append(
                        (audio_path.name, str(error))
                    )

                    print(
                        f"Render that bai: {audio_path.name}"
                    )

                    print(error)

                    percentage = int(
                        current_number / total * 100
                    )

                    self.progress_changed.emit(
                        percentage,
                        f"Render that bai: {audio_path.name}"
                    )

                    continue

                # =========================
                # RENDER THÀNH CÔNG
                # =========================

                completed += 1

                print(
                    f"Render thanh cong: {audio_path.name}"
                )

                # Chỉ chuyển file nguồn sau khi đã xuất video.
                used_files = [
                    audio_path,
                    *selected_images
                ]

                for source_path in used_files:

                    try:
                        self.move_to_used_folder(source_path)

                    except Exception as error:

                        warnings.append(
                            f"{source_path.name}: {error}"
                        )

                # Cập nhật kho ảnh còn khả dụng.
                available_images = [
                    path
                    for path in available_images
                    if path.exists()
                ]

                percentage = int(
                    current_number / total * 100
                )

                self.progress_changed.emit(
                    percentage,
                    f"Hoan thanh video {current_number}/{total}"
                )

            # =========================
            # TỔNG KẾT
            # =========================

            report = [
                "DA HOAN TAT QUA TRINH RENDER!",
                "",
                f"Tổng audio được chọn: {total}",
                f"Render thành công: {completed}",
                f"Render thất bại: {len(failed)}",
                f"Bỏ qua do video đã tồn tại: {len(skipped)}"
            ]

            if insufficient_audio_count:
                report.extend([
                    "",
                    "KHONG DU ANH DE TIEP TUC:",
                    f"Còn {insufficient_audio_count} audio chưa render.",
                    f"Số ảnh còn lại: {remaining_image_count}",
                    f"Số ảnh cần cho mỗi video: {self.images_per_video}"
                ])

            if failed:
                report.append("")
                report.append("CÁC VIDEO BỊ LỖI:")

                for filename, error in failed:
                    report.append(
                        f"- {filename}: {error[:250]}"
                    )

            if skipped:
                report.append("")
                report.append("CÁC VIDEO ĐÃ TỒN TẠI:")

                for filename in skipped:
                    report.append(f"- {filename}")

            if warnings:
                report.append("")
                report.append(
                    "CANH BAO KHI CHUYEN FILE NGUON:"
                )

                for warning in warnings:
                    report.append(f"- {warning}")

            self.batch_finished.emit(
                "\n".join(report)
            )

        except Exception as error:

            self.batch_finished.emit(
                "Quá trình render gặp lỗi:\n"
                f"{error}"
            )
