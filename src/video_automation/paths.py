
import sys

from pathlib import Path


def get_project_root() -> Path:
    """
    Trả về thư mục chứa tài nguyên của ứng dụng.

    Khi chạy source:
        Trả về thư mục gốc VideoAutomation.

    Khi chạy PyInstaller:
        Trả về thư mục tài nguyên bên trong bundle.
    """

    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)

    return Path(__file__).resolve().parents[2]


PROJECT_ROOT = get_project_root()
