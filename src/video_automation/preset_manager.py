
import json
import random

from dataclasses import dataclass
from itertools import product
from pathlib import Path


# Đường dẫn gốc của project.
from .paths import PROJECT_ROOT


DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "effects.json"


@dataclass(frozen=True)
class EffectPreset:
    """Một tổ hợp hiệu ứng dành cho một đoạn hình ảnh gốc."""

    base_clip: int
    color: str
    motion: str
    overlay: str


def load_effect_options(
    config_path: Path = DEFAULT_CONFIG_PATH
) -> dict:
    """Đọc danh sách effect từ file JSON."""

    if not config_path.is_file():
        raise FileNotFoundError(
            f"Khong tim thay config: {config_path}"
        )

    with config_path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    required_keys = ("color", "motion", "overlay")

    for key in required_keys:
        if key not in data:
            raise ValueError(
                f"Thieu thanh phan effect: {key}"
            )

        values = data[key]

        if (
            not isinstance(values, list)
            or not values
            or any(not isinstance(value, str) or not value.strip()
                   for value in values)
        ):
            raise ValueError(
                f"Danh sach {key} khong hop le."
            )

        if len(values) != len(set(values)):
            raise ValueError(
                f"Danh sach {key} co phan tu trung lap."
            )

    return data


def generate_effect_presets(
    count: int = 4,
    config_path: Path = DEFAULT_CONFIG_PATH,
    seed: int | None = None
) -> list[EffectPreset]:
    """
    Sinh ngẫu nhiên các tổ hợp effect không trùng nhau.

    Các thành phần riêng lẻ có thể trùng.
    Chỉ cấm trùng toàn bộ tổ hợp Color + Motion + Overlay.
    """

    if not isinstance(count, int) or isinstance(count, bool) or count <= 0:
        raise ValueError("So luong preset phai la so nguyen duong.")

    options = load_effect_options(config_path)

    # Tạo tất cả tổ hợp có thể.
    combinations = list(
        product(
            options["color"],
            options["motion"],
            options["overlay"]
        )
    )

    if count > len(combinations):
        raise ValueError(
            f"Chi co {len(combinations)} to hop, "
            f"khong the tao {count} preset."
        )

    # Chọn ngẫu nhiên, không hoàn lại.
    rng = random.Random(seed)

    selected = rng.sample(combinations, count)

    presets = []

    for index, combination in enumerate(selected, start=1):
        color, motion, overlay = combination

        presets.append(
            EffectPreset(
                base_clip=index,
                color=color,
                motion=motion,
                overlay=overlay
            )
        )

    return presets
