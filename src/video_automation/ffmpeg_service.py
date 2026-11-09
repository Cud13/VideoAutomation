
import os
import subprocess
import sys
import json

from pathlib import Path


# Đường dẫn FFmpeg trên Windows.
# Có thể thay đổi bằng biến môi trường FFMPEG_BIN_DIR.
from .paths import PROJECT_ROOT


# Ưu tiên đường dẫn được cấu hình qua biến môi trường.
configured_ffmpeg_dir = os.environ.get("FFMPEG_BIN_DIR")

if configured_ffmpeg_dir:
    FFMPEG_BIN_DIR = Path(configured_ffmpeg_dir)

# Khi chạy bản EXE, sử dụng FFmpeg được đóng gói kèm.
elif getattr(sys, "frozen", False):
    FFMPEG_BIN_DIR = PROJECT_ROOT / "ffmpeg"

# Khi chạy source, sử dụng FFmpeg cài trên Windows.
else:
    FFMPEG_BIN_DIR = Path(r"C:\Tools\FFmpeg\bin")


FFMPEG_PATH = FFMPEG_BIN_DIR / "ffmpeg.exe"
FFPROBE_PATH = FFMPEG_BIN_DIR / "ffprobe.exe"

def run_hidden(command, **kwargs):
    """Chạy tiến trình phụ mà không tạo cửa sổ CMD trên Windows."""

    return subprocess.run(
        command,
        creationflags=getattr(
            subprocess,
            "CREATE_NO_WINDOW",
            0
        ),
        **kwargs
    )


# Lưu kết quả kiểm tra để không phải thử NVENC mỗi lần render.
_NVENC_AVAILABLE: bool | None = None
_NVENC_ERROR = ""


def is_nvenc_available() -> bool:
    """
    Kiểm tra FFmpeg có thực sự khởi tạo được NVIDIA NVENC không.

    Không chỉ kiểm tra encoder có trong danh sách,
    mà thực hiện thử mã hóa một frame để xác nhận.
    """

    global _NVENC_AVAILABLE, _NVENC_ERROR

    if _NVENC_AVAILABLE is not None:
        return _NVENC_AVAILABLE

    command = [
        str(FFMPEG_PATH),
        "-hide_banner",
        "-loglevel", "error",

        "-f", "lavfi",
        "-i", "color=c=black:s=1280x720:r=30:d=1",

        "-frames:v", "1",
        "-an",

        "-c:v", "h264_nvenc",
        "-preset", "p4",
        "-f", "null",
        "NUL"
    ]

    try:
        result = run_hidden(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=20
        )

        _NVENC_AVAILABLE = result.returncode == 0
        _NVENC_ERROR = result.stderr.strip()

    except (OSError, subprocess.TimeoutExpired) as error:
        _NVENC_AVAILABLE = False
        _NVENC_ERROR = str(error)

    return _NVENC_AVAILABLE


# Thư mục gốc của project.
SRC_ROOT = PROJECT_ROOT / "src"

if SRC_ROOT.is_dir() and str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from .timeline import build_timeline

def check_tool(tool_path: Path) -> str:
    """Kiểm tra công cụ có tồn tại và lấy thông tin phiên bản."""

    if not tool_path.is_file():
        raise FileNotFoundError(
            f"Không tìm thấy công cụ: {tool_path}"
        )

    result = run_hidden(
        [str(tool_path), "-version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr)

    return result.stdout.splitlines()[0]


def get_media_duration(media_path: Path) -> float:
    """Đọc thời lượng file media bằng FFprobe."""

    if not media_path.is_file():
        raise FileNotFoundError(
            f"Khong tim thay file: {media_path}"
        )

    command = [
        str(FFPROBE_PATH),
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "json",
        str(media_path)
    ]

    result = run_hidden(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"FFprobe loi: {result.stderr}"
        )

    try:
        data = json.loads(result.stdout)
        duration = float(data["format"]["duration"])
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        raise RuntimeError(
            "Khong doc duoc thoi luong media."
        ) from error

    if duration <= 0:
        raise RuntimeError("Thoi luong media khong hop le.")

    return duration


def render_test_video(output_path: Path) -> None:
    """
    Tạo video thử nghiệm 5 giây bằng FFmpeg.

    Video:
    - Độ phân giải: 1920x1080
    - FPS: 30
    - Hình ảnh: Nền màu
    - Âm thanh: Sóng sine 440 Hz
    - Video codec: H.264
    - Audio codec: AAC
    """

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    command = [
        str(FFMPEG_PATH),

        "-hide_banner",
        "-y",

        # Tạo nguồn hình ảnh thử nghiệm.
        "-f", "lavfi",
        "-i", "color=c=blue:s=1920x1080:r=30:d=5",

        # Tạo nguồn âm thanh thử nghiệm.
        "-f", "lavfi",
        "-i", "sine=frequency=440:sample_rate=48000:duration=5",

        # Chọn luồng video và audio.
        "-map", "0:v:0",
        "-map", "1:a:0",

        # Cấu hình video.
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "28",
        "-pix_fmt", "yuv420p",

        # Cấu hình audio.
        "-c:a", "aac",
        "-b:a", "128k",

        # Giới hạn thời lượng.
        "-t", "5",

        "-movflags", "+faststart",

        str(output_path)
    ]

    print("Dang khoi chay FFmpeg...")

    result = run_hidden(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False
    )

    if result.returncode != 0:
        raise RuntimeError(
            "FFmpeg render that bai:\n" + result.stderr[-4000:]
        )

    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise RuntimeError("Video khong duoc tao hoac file rong.")

    print(f"Render thanh cong: {output_path}")
    print(f"Dung luong: {output_path.stat().st_size / 1024:.2f} KB")


def render_image_audio_test(
    image_path: Path,
    audio_path: Path,
    output_path: Path
) -> None:
    """Tạo video từ một ảnh thật và một file audio thật."""

    # Kiểm tra file nguồn.
    for source in (image_path, audio_path):
        if not source.is_file():
            raise FileNotFoundError(
                f"Khong tim thay file: {source}"
            )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    # Không tự động ghi đè video cũ.
    command = [
        str(FFMPEG_PATH),
        "-hide_banner",
        "-n",

        # Đọc và lặp ảnh liên tục ở 30 FPS.
        "-loop", "1",
        "-framerate", "30",
        "-i", str(image_path),

        # Đọc audio gốc.
        "-i", str(audio_path),

        # Chọn luồng hình ảnh và âm thanh.
        "-map", "0:v:0",
        "-map", "1:a:0",

        # Resize và crop để đạt chính xác 1920x1080.
        "-vf",
        "scale=1920:1080:force_original_aspect_ratio=increase,"
        "crop=1920:1080,setsar=1",

        # Cấu hình video.
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-r", "30",

        # Giữ nguyên luồng audio AAC, không mã hóa lại.
        "-c:a", "copy",

        # Kết thúc video khi audio kết thúc.
        "-shortest",
        "-movflags", "+faststart",

        str(output_path)
    ]

    print("Bat dau render anh + audio that...")

    result = run_hidden(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False
    )

    if result.returncode != 0:
        raise RuntimeError(
            "Render that bai:\n" + result.stderr[-4000:]
        )

    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise RuntimeError("Video khong duoc tao hoac file rong.")

    print(f"Render thanh cong: {output_path}")
    print(f"Dung luong: {output_path.stat().st_size / 1024:.2f} KB")


def render_timeline_video(
    audio_path: Path,
    image_paths: list[Path],
    output_path: Path
) -> None:
    """Render video từ timeline gồm 8 đoạn hình ảnh."""

    if not audio_path.is_file():
        raise FileNotFoundError(f"Khong tim thay audio: {audio_path}")

    if output_path.exists():
        raise FileExistsError(
            f"Video da ton tai, khong ghi de: {output_path}"
        )

    # Đọc thời lượng audio.
    audio_duration = get_media_duration(audio_path)

    # Xây dựng timeline 8 đoạn.
    segments = build_timeline(audio_duration, image_paths)

    output_path.parent.mkdir(parents=True, exist_ok=True)

    command = [
        str(FFMPEG_PATH),
        "-hide_banner",
        "-n"
    ]

    filter_parts = []
    concat_inputs = []

    fps = 30
    frame_duration = 1 / fps

    # Tạo 8 input hình ảnh.
    for index, segment in enumerate(segments):

        if not segment.image_path.is_file():
            raise FileNotFoundError(
                f"Khong tim thay anh: {segment.image_path}"
            )

        # Giới hạn input để tránh loop vô hạn.
        input_duration = segment.duration + frame_duration

        command.extend([
            "-loop", "1",
            "-framerate", str(fps),
            "-t", f"{input_duration:.9f}",
            "-i", str(segment.image_path)
        ])

        filters = []

        # Lật ngang nếu timeline yêu cầu Mirror.
        if segment.mirrored:
            filters.append("hflip")

        # Resize, crop và chuẩn hóa hình ảnh.
        filters.extend([
            "scale=1920:1080:force_original_aspect_ratio=increase",
            "crop=1920:1080",
            "setsar=1",
            "fps=30",
            f"trim=duration={segment.duration:.9f}",
            "setpts=PTS-STARTPTS",
            "format=yuv420p"
        ])

        filter_parts.append(
            f"[{index}:v:0]{','.join(filters)}[v{index}]"
        )

        concat_inputs.append(f"[v{index}]")

    # Input audio đứng sau 8 input hình ảnh.
    audio_input_index = len(segments)

    command.extend([
        "-i", str(audio_path)
    ])

    # Ghép 8 đoạn hình ảnh theo đúng thứ tự.
    filter_parts.append(
        "".join(concat_inputs)
        + f"concat=n={len(segments)}:v=1:a=0"
        + "[joined]"
    )

    # Giữ frame cuối nếu cần bù phần lẻ do giới hạn 30 FPS.
    filter_parts.append(
        "[joined]tpad=stop_mode=clone:stop_duration=0.1[vout]"
    )

    command.extend([
        "-filter_complex",
        ";".join(filter_parts),

        "-map", "[vout]",
        "-map", f"{audio_input_index}:a:0",

        # Video H.264.
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-r", str(fps),

        # Giữ nguyên audio gốc.
        "-c:a", "copy",

        # Giới hạn theo thời lượng audio.
        "-t", f"{audio_duration:.9f}",

        "-movflags", "+faststart",

        str(output_path)
    ])

    print("\n=== TIMELINE RENDER ===")
    print(f"Audio duration: {audio_duration:.6f} seconds")
    print(f"Segments: {len(segments)}")

    for segment in segments:
        mirror_text = " (MIRROR)" if segment.mirrored else ""

        print(
            f"Segment {segment.position}: "
            f"{segment.image_path.name}{mirror_text} | "
            f"{segment.start:.3f} - {segment.end:.3f}"
        )

    print("\nDang render video...")

    result = run_hidden(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False
    )

    if result.returncode != 0:
        raise RuntimeError(
            "Timeline render that bai:\n"
            + result.stderr[-5000:]
        )

    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise RuntimeError("Video khong duoc tao hoac file rong.")

    print("\nRENDER THANH CONG!")
    print(f"Output: {output_path}")
    print(f"Size: {output_path.stat().st_size / 1024:.2f} KB")


def check_video(output_path: Path) -> None:
    """Đọc thông tin video bằng FFprobe."""

    command = [
        str(FFPROBE_PATH),
        "-v", "error",
        "-show_entries",
        "format=duration:stream=codec_type,codec_name,width,height,r_frame_rate",
        "-of", "default=noprint_wrappers=1",
        str(output_path)
    ]

    result = run_hidden(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False
    )

    if result.returncode != 0:
        raise RuntimeError(
            "FFprobe kiem tra that bai:\n" + result.stderr
        )

    print("\nTHONG TIN VIDEO:")
    print(result.stdout)



def main() -> int:
    try:
        print("=== VIDEO AUTOMATION - TIMELINE TEST ===\n")

        print("FFmpeg:", check_tool(FFMPEG_PATH))
        print("FFprobe:", check_tool(FFPROBE_PATH))

        image_path = (
            PROJECT_ROOT
            / "assets"
            / "test_media"
            / "test.jpg"
        )

        audio_path = (
            PROJECT_ROOT
            / "assets"
            / "test_media"
            / "test.m4a"
        )

        output_path = (
            PROJECT_ROOT
            / "output"
            / "timeline_test.mp4"
        )

        render_timeline_video(
            audio_path=audio_path,
            image_paths=[image_path],
            output_path=output_path
        )

        check_video(output_path)

        print("\nTIMELINE TEST HOAN TAT!")
        return 0

    except (
        FileNotFoundError,
        FileExistsError,
        RuntimeError,
        ValueError
    ) as error:
        print(f"\nLOI: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
