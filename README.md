# VideoAutomation

VideoAutomation ghép audio do bạn chọn với ảnh nền để xuất lô video MP4 trên Windows. App dùng PySide6, FFmpeg và FFprobe.

## Cài đặt

Dùng Python 3.13 tại thư mục repo.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m video_automation.main
```

Chọn thư mục chứa cả `ffmpeg.exe` và `ffprobe.exe` nếu app chưa tìm thấy hai chương trình. Khi chạy từ terminal có thể đặt `FFMPEG_BIN_DIR`. App cũng tìm trong thư mục `ffmpeg` cạnh chương trình, thư mục tài nguyên của bản đóng gói, `PATH` và thư mục cài FFmpeg của phiên bản VideoAutomation cũ.

## Tạo lô video

1. Dùng **Change folder** trong **Audio Source 1**, **Audio Source 2** và **Background images** để chọn nguồn. Hai nguồn audio có **Sort by** độc lập theo tên hoặc thời lượng. Bấm **Refresh Sources** sau khi thêm hoặc xóa file trong các thư mục.
2. Tích audio và ảnh theo thứ tự muốn dùng. Cột **Selected for this video** hiển thị các file đã chọn và tổng thời lượng audio. Mở **Preview** để xem nhanh ảnh nền hoặc mở **Effects** để chọn overlay, sóng audio và motion.
3. Bấm **Add to queue**. Dùng **Edit Video** để đổi file hoặc hiệu ứng của video đã xếp hàng. **Random** trong **Overlay** và **Waveform** chọn một mẫu có sẵn. Chọn **None** thủ công để tắt lớp tương ứng.
4. Mở **Settings** để chọn **Output folder**, các thư mục lưu file đã dùng và thông số encode. Mặc định, app gợi ý thư mục `Used` trong nguồn ảnh và nguồn audio đầu tiên có đường dẫn. Audio từ cả hai nguồn dùng chung **Used audio folder**.
5. Bấm **Render queue**. App render lần lượt, báo lý do nếu một video lỗi và tiếp tục với video còn lại. Dùng **Stop** để hủy video đang chạy và dừng lô.
6. Mở **Render log** để xem báo cáo. Log riêng cho từng video nằm trong thư mục `logs` ở **Output folder**. Dùng **Open Output** để xem các file đã hoàn thành.

Audio luôn được stream copy. File trong một nhóm phải có thông số phù hợp. File nguồn chỉ được chuyển sau khi MP4 được chốt và qua kiểm tra. Tên trùng được thêm hậu tố. App lưu thư mục, encoder, CRF/CQ và bitrate trong `%APPDATA%/VideoAutomation/settings.json`.

Video xuất H.264 High, 1920×1080, 30 fps. Mặc định là CPU x264, CRF 18. Có thể chọn NVENC nếu máy hỗ trợ. Để so tốc độ, đo từ khi bấm **Render queue** đến khi app chốt MP4 và đối chiếu chất lượng hình ảnh ở các điểm nối.

## Thư viện hiệu ứng

Video layer cần là MP4 1920×1080, 30 fps. Dùng nền đen với chế độ `screen`. Căn sticker trực tiếp trong asset. Sticker sóng có trục giữa cách đáy 130 px. Để tránh giật, tạo clip có chu kỳ khớp giữa cuối và đầu.

Đặt MP4 vào `assets/overlays` hoặc `assets/stickers`. Thêm mục vào mảng `effects` trong `config/effects.json` với `id`, `title`, `type`, `path` và `seconds`. Có thể chỉ định `blend`, `opacity` từ 0 đến 1 và `enabled`. Overlay dùng `screen` có thể đặt thêm `contrast` và `color_strength` từ 0 đến 1 để làm rõ viền và màu trên nền sáng. Bấm **Reload Effects** để kiểm tra và nạp lại. Log giao diện ghi lý do khi một asset bị bỏ qua.

Có thể tạo lại bộ asset đi kèm từ source.

```powershell
.\.venv\Scripts\python.exe -m Scripts.generate_overlays
.\.venv\Scripts\python.exe -m Scripts.generate_visualizers
```

## Chạy từ dòng lệnh và kiểm thử

```powershell
.\.venv\Scripts\python.exe -m video_automation.render_pipeline --audio "A.m4a" "B.m4a" --image "Cover.jpg" --output ".\output"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Lệnh render độc lập giữ các file nguồn tại chỗ. Kiểm thử render dùng file tự sinh và được bỏ qua khi FFmpeg chưa có.

## Đóng gói Windows

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm VideoAutomation.spec
```

Nếu muốn gói kèm FFmpeg, đặt `FFMPEG_BIN_DIR` trước khi build. Bản onedir nằm trong `dist/VideoAutomation`. Khi phân phối, giữ nguyên toàn bộ thư mục.
