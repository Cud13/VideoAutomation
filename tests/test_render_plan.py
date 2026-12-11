from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from video_automation.file_ops import move_used, publish, write_concat
from video_automation.render_pipeline import background_filter
from video_automation.render_plan import choose_loop, plan_segments


class TestRenderPlan(unittest.TestCase):
    def test_non_even_image_split_and_tail(self):
        segments = plan_segments(11, 3, 2)
        self.assertEqual([(s.start, s.frames, s.repeat, s.tail) for s in segments],
                         [(0, 3, 1, 1), (3, 3, 1, 1), (6, 5, 2, 1)])
        self.assertEqual(plan_segments(120, 1, 60)[0].repeat, 2)
        self.assertEqual([s.frames for s in plan_segments(9, 2, 60)], [4, 5])
        with self.assertRaises(ValueError):
            plan_segments(1, 2, 60)

    def test_layer_loop_lcm_and_fallback(self):
        self.assertEqual(choose_loop([180, 240]), (1440, True))
        self.assertEqual(choose_loop([179, 173]), (1800, False))

    def test_looping_pan_uses_one_axis_and_full_period(self):
        horizontal = background_filter("pan_horizontal_loop", 900, ())
        vertical = background_filter("pan_vertical_loop", 900, ())
        self.assertIn("x='(iw-iw/zoom)*(0.5+0.42*sin(2*PI*on/900))'", horizontal)
        self.assertIn("y='ih/2-(ih/zoom/2)'", horizontal)
        self.assertIn("x='iw/2-(iw/zoom/2)'", vertical)
        self.assertIn("y='(ih-ih/zoom)*(0.5+0.42*sin(2*PI*on/900))'", vertical)

    def test_looping_diagonal_pan_moves_both_axes_in_phase(self):
        diagonal = background_filter("pan_diagonal_loop", 900, ())
        self.assertIn("x='(iw-iw/zoom)*(0.5+0.42*sin(2*PI*on/900))'", diagonal)
        self.assertIn("y='(ih-ih/zoom)*(0.5+0.42*sin(2*PI*on/900))'", diagonal)

    def test_publish_move_and_quotes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "Truyện '#1.m4a"
            source.write_bytes(b"original")
            manifest = root / "list.txt"
            write_concat(manifest, [(source, None)])
            self.assertIn("Truyện '\\''#1.m4a", manifest.read_text(encoding="utf-8"))
            target = root / "used"
            target.mkdir()
            (target / source.name).write_bytes(b"previous")
            moved = move_used(source, target)
            self.assertEqual(moved.name, "Truyện '#1_1.m4a")
            self.assertEqual(moved.read_bytes(), b"original")
            self.assertEqual((target / source.name).read_bytes(), b"previous")
            self.assertFalse(source.exists())
            part = root / "sample.mp4.part"
            part.write_bytes(b"new")
            (target / "sample.mp4").write_bytes(b"old")
            self.assertEqual(publish(part, target, "sample.mp4").name, "sample_1.mp4")
