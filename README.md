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

1. Chọn **Audio Source 1** và thư mục ảnh. Nếu cần ghép audio từ hai thư mục, chọn thêm **Audio Source 2**. File hiện trong hai khung **Audio 1** và **Audio 2**. Tích theo thứ tự muốn ghép, kể cả khi chuyển qua lại giữa hai khung. Dùng **Sort by** riêng ở từng khung để sắp xếp theo tên hoặc theo thời lượng. Bấm **Refresh Sources** sau khi thêm hoặc xóa file trong các thư mục.
2. Chọn hiệu ứng hoặc dùng **Random** rồi bấm **Add Video**. Dùng **Edit Video** để đổi file hoặc hiệu ứng. Thứ tự tích quyết định thứ tự ghép audio và hiển thị ảnh.
3. Chọn Output và hai thư mục đã dùng. Mặc định, app gợi ý thư mục `Used` trong nguồn ảnh và nguồn audio đầu tiên có đường dẫn. Audio từ cả hai nguồn dùng chung đích **Used Audio**.
4. Bấm **Start**. App render lần lượt, báo lý do nếu một video lỗi và tiếp tục với video còn lại. Dùng **Stop** để hủy video đang chạy và dừng lô.
5. Xem kết quả ở báo cáo cuối lô. Log cho từng video nằm trong `logs` ở Output. Dùng **Open Output** để xem các file đã hoàn thành.

Audio luôn được stream copy. File trong một nhóm phải có thông số phù hợp. File nguồn chỉ được chuyển sau khi MP4 được chốt và qua kiểm tra. Tên trùng được thêm hậu tố. App lưu thư mục, encoder, CRF/CQ và bitrate trong `%APPDATA%/VideoAutomation/settings.json`.

Video xuất H.264 High, 1920×1080, 30 fps. Mặc định là CPU x264, CRF 18. Có thể chọn NVENC nếu máy hỗ trợ. Để so tốc độ, đo từ khi bấm **Start** đến khi app chốt MP4 và đối chiếu chất lượng hình ảnh ở các điểm nối.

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
