
import math


# Độ mạnh chuyển động tối đa.
ZOOM_AMOUNT = 0.06

# Độ phân giải video đầu ra.
OUTPUT_WIDTH = 1920
OUTPUT_HEIGHT = 1080

# Xử lý ở độ phân giải gấp 2 lần trước khi downscale.
WORK_SCALE = 2
WORK_WIDTH = OUTPUT_WIDTH * WORK_SCALE
WORK_HEIGHT = OUTPUT_HEIGHT * WORK_SCALE

DEFAULT_FPS = 30


def get_motion_filter(
    motion_name: str,
    duration: float,
    fps: int = DEFAULT_FPS
) -> str | None:
    """Tạo FFmpeg filter cho hiệu ứng chuyển động."""

    supported_motions = {
        "static",
        "slow_zoom_in",
        "slow_zoom_out",
        "slow_pan"
    }

    if motion_name not in supported_motions:
        raise ValueError(
            f"Motion preset khong ton tai: {motion_name}"
        )

    if (
        not isinstance(duration, (int, float))
        or isinstance(duration, bool)
        or not math.isfinite(duration)
        or duration <= 0
    ):
        raise ValueError("Thoi luong motion khong hop le.")

    if (
        not isinstance(fps, int)
        or isinstance(fps, bool)
        or fps <= 0
    ):
        raise ValueError("FPS khong hop le.")

    if motion_name == "static":
        return None

    frame_count = max(2, math.ceil(duration * fps))
    last_frame = frame_count - 1

    if motion_name == "slow_zoom_in":

        zoom_expression = (
            f"1+{ZOOM_AMOUNT:.4f}*on/{last_frame}"
        )

        x_expression = "iw/2-(iw/zoom/2)"
        y_expression = "ih/2-(ih/zoom/2)"

    elif motion_name == "slow_zoom_out":

        zoom_expression = (
            f"1.06-{ZOOM_AMOUNT:.4f}*on/{last_frame}"
        )

        x_expression = "iw/2-(iw/zoom/2)"
        y_expression = "ih/2-(ih/zoom/2)"

    else:  # slow_pan

        zoom_expression = "1.06"

        x_expression = (
            f"(iw-iw/zoom)*on/{last_frame}"
        )

        y_expression = "ih/2-(ih/zoom/2)"

    return (
        f"zoompan="
        f"z='{zoom_expression}':"
        f"x='{x_expression}':"
        f"y='{y_expression}':"
        f"d=1:"
        f"s={WORK_WIDTH}x{WORK_HEIGHT}:"
        f"fps={fps}"
    )
