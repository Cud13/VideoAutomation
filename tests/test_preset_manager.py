
import sys
import unittest

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT / "src"))

from video_automation.preset_manager import (
    generate_effect_presets,
    load_effect_options
)


class TestPresetManager(unittest.TestCase):

    def setUp(self):
        self.options = load_effect_options()

    def test_generate_four_presets(self):
        presets = generate_effect_presets(seed=123)

        self.assertEqual(len(presets), 4)

    def test_presets_are_unique(self):
        presets = generate_effect_presets(seed=123)

        combinations = [
            (p.color, p.motion, p.overlay)
            for p in presets
        ]

        self.assertEqual(
            len(combinations),
            len(set(combinations))
        )

    def test_base_clip_numbers(self):
        presets = generate_effect_presets(seed=123)

        actual = [p.base_clip for p in presets]

        self.assertEqual(actual, [1, 2, 3, 4])

    def test_components_are_valid(self):
        presets = generate_effect_presets(seed=123)

        for preset in presets:
            self.assertIn(preset.color, self.options["color"])
            self.assertIn(preset.motion, self.options["motion"])
            self.assertIn(preset.overlay, self.options["overlay"])

    def test_seed_is_reproducible(self):
        first = generate_effect_presets(seed=123)
        second = generate_effect_presets(seed=123)

        self.assertEqual(first, second)

    def test_invalid_count(self):
        with self.assertRaises(ValueError):
            generate_effect_presets(count=0)

    def test_too_many_presets(self):
        with self.assertRaises(ValueError):
            generate_effect_presets(count=81)


if __name__ == "__main__":
    unittest.main()
