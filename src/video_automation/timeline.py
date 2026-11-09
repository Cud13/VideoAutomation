
from dataclasses import dataclass
from pathlib import Path
import math


@dataclass
class TimelineSegment:
    """Thông tin một đoạn hình ảnh trên timeline."""

    position: int
    base_clip: int
    image_path: Path
    mirrored: bool
    start: float
    end: float
    duration: float


def build_timeline(
    audio_duration: float,
    image_paths: list[Path]
) -> list[TimelineSegment]:
    """
    Tạo timeline 8 đoạn từ 1, 2 hoặc 4 ảnh.

    Quy tắc:
    - 1 ảnh: A, mirror A, A, mirror A.
    - 2 ảnh: A, B, A, B.
    - 4 ảnh: A, B, C, D.

    Sau đó nhân bản 4 đoạn đầu thành 8 đoạn.
    Mỗi đoạn có thời lượng bằng nhau.
    """

    # Kiểm tra thời lượng audio.
    if not math.isfinite(audio_duration) or audio_duration <= 0:
        raise ValueError("Thoi luong audio khong hop le.")

    # Kiểm tra số lượng ảnh.
    image_count = len(image_paths)

    if image_count not in (1, 2, 4):
        raise ValueError("Chi chap nhan 1, 2 hoac 4 anh.")

    # Giai đoạn 1: Tạo 4 đoạn hình ảnh ban đầu.
    if image_count == 1:
        base_clips = [
            (image_paths[0], False),
            (image_paths[0], True),
            (image_paths[0], False),
            (image_paths[0], True),
        ]

    elif image_count == 2:
        base_clips = [
            (image_paths[0], False),
            (image_paths[1], False),
            (image_paths[0], False),
            (image_paths[1], False),
        ]

    else:
        base_clips = [
            (image_paths[0], False),
            (image_paths[1], False),
            (image_paths[2], False),
            (image_paths[3], False),
        ]

    # Giai đoạn 2: Nhân bản 4 đoạn thành 8 đoạn.
    segments = []

    segment_count = 8
    segment_duration = audio_duration / segment_count

    for index in range(segment_count):

        # Lấy lại đoạn tương ứng trong 4 đoạn ban đầu.
        base_index = index % 4

        image_path, mirrored = base_clips[base_index]

        # Tính mốc bắt đầu và kết thúc.
        start = audio_duration * index / segment_count
        end = audio_duration * (index + 1) / segment_count

        segment = TimelineSegment(
            position=index + 1,
            base_clip=base_index + 1,
            image_path=image_path,
            mirrored=mirrored,
            start=start,
            end=end,
            duration=end - start
        )

        segments.append(segment)

    return segments
