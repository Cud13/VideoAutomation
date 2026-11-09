
import sys
import unittest

from pathlib import Path

# Thêm thư mục src vào đường dẫn import.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from video_automation.timeline import build_timeline


class TestTimeline(unittest.TestCase):

    def setUp(self):
        self.duration = 32.809796

        self.images = [
            Path("A.jpg"),
            Path("B.jpg"),
            Path("C.jpg"),
            Path("D.jpg"),
        ]

    def test_one_image(self):
        segments = build_timeline(
            self.duration,
            [self.images[0]]
        )

        self.assertEqual(len(segments), 8)

        expected_mirror = [
            False, True, False, True,
            False, True, False, True
        ]

        actual_mirror = [
            segment.mirrored for segment in segments
        ]

        self.assertEqual(actual_mirror, expected_mirror)

    def test_two_images(self):
        segments = build_timeline(
            self.duration,
            self.images[:2]
        )

        expected = [
            self.images[0],
            self.images[1],
        ] * 4

        actual = [
            segment.image_path for segment in segments
        ]

        self.assertEqual(actual, expected)

    def test_four_images(self):
        segments = build_timeline(
            self.duration,
            self.images
        )

        expected = self.images * 2

        actual = [
            segment.image_path for segment in segments
        ]

        self.assertEqual(actual, expected)

    def test_total_duration(self):
        segments = build_timeline(
            self.duration,
            self.images
        )

        self.assertEqual(len(segments), 8)

        self.assertAlmostEqual(
            segments[-1].end,
            self.duration,
            places=10
        )

        self.assertAlmostEqual(
            sum(segment.duration for segment in segments),
            self.duration,
            places=10
        )

    def test_invalid_image_count(self):
        with self.assertRaises(ValueError):
            build_timeline(
                self.duration,
                [self.images[0], self.images[1], self.images[2]]
            )


if __name__ == "__main__":
    unittest.main()
