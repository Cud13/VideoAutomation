
import sys
import unittest

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from video_automation.effects.color import (
    COLOR_FILTERS,
    get_color_filter
)


class TestColorEffects(unittest.TestCase):

    def test_four_color_presets_exist(self):
        self.assertEqual(len(COLOR_FILTERS), 4)

    def test_all_filters_are_valid_strings(self):
        for name, filter_value in COLOR_FILTERS.items():
            with self.subTest(color=name):
                self.assertIsInstance(filter_value, str)
                self.assertTrue(filter_value.strip())

    def test_get_color_filter(self):
        result = get_color_filter("warm_cinematic")

        self.assertIn("colorbalance", result)
        self.assertIn("eq", result)

    def test_invalid_color(self):
        with self.assertRaises(ValueError):
            get_color_filter("unknown_color")


if __name__ == "__main__":
    unittest.main()
