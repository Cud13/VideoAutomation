
import sys
import unittest

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from video_automation.effects.motion import (
    get_motion_filter,
    DEFAULT_FPS
)


class TestMotionEffects(unittest.TestCase):

    def test_static_returns_none(self):
        result = get_motion_filter("static", 10)

        self.assertIsNone(result)

    def test_zoom_in(self):
        result = get_motion_filter(
            "slow_zoom_in",
            duration=6
        )

        self.assertIn("zoompan", result)
        self.assertIn("1+0.0600*on/", result)
        self.assertIn("d=1", result)
        self.assertIn("s=3840x2160", result)

    def test_zoom_out(self):
        result = get_motion_filter(
            "slow_zoom_out",
            duration=6
        )

        self.assertIn("zoompan", result)
        self.assertIn("1.06-0.0600*on/", result)
        self.assertIn("d=1", result)

        self.assertIn("s=3840x2160", result)

    def test_slow_pan(self):
        result = get_motion_filter(
            "slow_pan",
            duration=6
        )

        self.assertIn("zoompan", result)
        self.assertIn("iw-iw/zoom", result)
        self.assertIn("fps=30", result)
        self.assertIn("s=3840x2160", result)

    def test_duration_controls_motion_speed(self):
        short_filter = get_motion_filter(
            "slow_zoom_in",
            duration=6
        )

        long_filter = get_motion_filter(
            "slow_zoom_in",
            duration=60
        )

        # Đoạn dài hơn phải có mẫu số lớn hơn,
        # giúp chuyển động chậm hơn theo từng frame.
        self.assertNotEqual(short_filter, long_filter)

    def test_invalid_motion(self):
        with self.assertRaises(ValueError):
            get_motion_filter("unknown_motion", 10)

    def test_invalid_duration(self):
        invalid_durations = [
            0,
            -1,
            float("nan"),
            float("inf")
        ]

        for duration in invalid_durations:
            with self.subTest(duration=duration):
                with self.assertRaises(ValueError):
                    get_motion_filter(
                        "slow_zoom_in",
                        duration
                    )

    def test_invalid_fps(self):
        invalid_fps = [0, -1, 30.5, True]

        for fps in invalid_fps:
            with self.subTest(fps=fps):
                with self.assertRaises(ValueError):
                    get_motion_filter(
                        "slow_zoom_in",
                        duration=10,
                        fps=fps
                    )


if __name__ == "__main__":
    unittest.main()
