
# Color Grading - Version 3
# V2 được giữ lại để đối chiếu và rollback.

COLOR_PRESET_VERSION = "V3"


COLOR_FILTERS_V2 = {
    "natural": (
        "eq=brightness=0:"
        "contrast=1.00:"
        "saturation=0.96:"
        "gamma=1.00"
    ),

    "warm_cinematic": (
        "eq=brightness=0.003:"
        "contrast=1.02:"
        "saturation=0.98:"
        "gamma=1.01,"
        "colorbalance="
        "rs=0.012:gs=0.004:bs=-0.012:"
        "rm=0.012:gm=0.004:bm=-0.010"
    ),

    "cool_cinematic": (
        "eq=brightness=0.002:"
        "contrast=1.01:"
        "saturation=0.92:"
        "gamma=1.02,"
        "colorbalance="
        "rs=-0.005:gs=0:bs=0.008:"
        "rm=-0.008:gm=0:bm=0.010"
    ),

    "vintage": (
        "eq=brightness=0.025:"
        "contrast=1.04:"
        "saturation=1.10:"
        "gamma=1.08,"
        "colorbalance="
        "rs=0.010:gs=0.006:bs=-0.010:"
        "rm=0.008:gm=0.004:bm=-0.008"
    )
}


# V3: Cấu hình đang sử dụng để render preview.
COLOR_FILTERS = {
    # Giữ nguyên Natural V2.
    "natural": COLOR_FILTERS_V2["natural"],

    # Warm V3: bổ sung sắc ấm nhẹ cho highlights và midtones.
    "warm_cinematic": (
        COLOR_FILTERS_V2["warm_cinematic"]
        + ",colorbalance="
        "rh=0.008:gh=0.002:bh=-0.008:"
        "rm=0.003:bm=-0.004"
    ),

    # Cool V3: bổ sung sắc xanh ở shadows và midtones.
    "cool_cinematic": (
        COLOR_FILTERS_V2["cool_cinematic"]
        + ",colorbalance="
        "rs=-0.003:bs=0.008:"
        "rm=-0.004:bm=0.006"
    ),

    # Giữ nguyên Vintage V2, chờ kiểm tra thêm.
    "vintage": COLOR_FILTERS_V2["vintage"]
}

# Lưu lại cấu hình V3 để đối chiếu.
COLOR_FILTERS_V3 = dict(COLOR_FILTERS)


# Khôi phục chính xác cấu hình Color V3 đã chốt.
COLOR_FILTERS = dict(COLOR_FILTERS_V3)

COLOR_PRESET_VERSION = "V3"

def get_color_filter(color_name: str) -> str:
    """Lấy chuỗi FFmpeg filter theo tên preset."""

    if color_name not in COLOR_FILTERS:
        raise ValueError(
            f"Color preset khong ton tai: {color_name}"
        )

    return COLOR_FILTERS[color_name]
