from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageChops

from video_automation.effect_library import load_library
from video_automation.ffmpeg_service import find_tools, run_hidden
from video_automation.jobs import NONE, VideoJob
from video_automation.paths import PROJECT_ROOT
from video_automation.render_pipeline import clip_command
from video_automation.settings import Settings


class TestEffectLibrary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.tools = find_tools()
        except FileNotFoundError as error:
            raise unittest.SkipTest(str(error)) from error

    def test_validate_bundled_and_keep_random_choices(self):
        library, warnings = load_library(self.tools)
        self.assertEqual(warnings, [])
        self.assertEqual(len(library.entries("overlay")), 16)
        self.assertEqual(len(library.entries("sticker")), 5)
        ids = {item.id for item in library.entries("overlay")}
        self.assertNotIn("rising_embers", ids)
        self.assertTrue({"autumn_leaves", "floating_bubbles",
                         "meteor_trails", "sunbeams", "warm_light_leaks", "gold_dust", "fireflies",
                         "low_mist", "falling_petals"} <= ids)
        for name in ("golden_hour_mix", "firefly_mist_mix", "petals_warm_glow_mix"):
            job = VideoJob((Path("test.m4a"),), (Path("test.jpg"),),
                           overlay=name, sticker=NONE, motion="static")
            _, layers, _ = library.select(job, seed=8)
            self.assertEqual(len(layers), 1)
            self.assertEqual((layers[0].path.name, layers[0].frames), (name + ".mp4", 180))
        self.assertTrue(all(item.layer.contrast > 0 for item in library.entries("overlay")))
        self.assertTrue(all(item.layer.color_strength > 0 for item in library.entries("overlay")))
        self.assertTrue(all(item.layer.contrast == item.layer.color_strength == 0
                            for item in library.entries("sticker")))
        self.assertEqual({item.id for item in library.entries("motion")},
                         {"static", "zoom_loop", "pan_horizontal_loop", "pan_vertical_loop"})
        job = VideoJob((Path("test.m4a"),), (Path("test.jpg"),))
        motion, layers, _ = library.select(job, seed=8)
        self.assertEqual((motion, layers), library.select(job, seed=8)[:2])
        self.assertEqual(len(layers), 2)
        self.assertEqual([layer.frames for layer in layers], [180, 180])
        args = clip_command(self.tools, Path("test.jpg"), "zoom_loop", layers, 12, 900, 192, [], Path("test.mkv"))
        graph = args[args.index("-filter_complex") + 1]
        self.assertEqual(graph.count("trim=start_frame=12"), 2)
        self.assertIn("on/900", graph)

    def test_screen_overlay_adds_local_contrast_on_white(self):
        library, _ = load_library(self.tools)
        fireflies = next(item.layer for item in library.entries("overlay") if item.id == "fireflies")
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            image = folder / "white.png"
            Image.new("RGB", (1920, 1080), "white").save(image)

            def render_frame(layer, name):
                output = folder / name
                command = clip_command(self.tools, image, "static", [layer], 1, 900, 60,
                                       ["-c:v", "png"], output)
                result = run_hidden(command, capture_output=True, timeout=25)
                self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
                with Image.open(output) as frame:
                    return frame.convert("RGB")

            before = render_frame(replace(fireflies, contrast=0, color_strength=0), "before.png")
            shadow = render_frame(replace(fireflies, color_strength=0), "shadow.png")
            after = render_frame(fireflies, "after.png")
            difference = ImageChops.difference(before, after).convert("L")
            self.assertGreater(difference.getextrema()[1], 18)
            self.assertGreater(ImageChops.difference(shadow, after).convert("L").getextrema()[1], 8)
            self.assertGreater(difference.histogram()[0], 0.9 * after.width * after.height)

    def test_ignore_invalid_manifest_entries(self):
        with TemporaryDirectory() as directory:
            manifest = Path(directory) / "manifest.json"
            manifest.write_text(json.dumps({"effects": [
                {"type": "overlay", "id": "missing", "title": "Missing", "path": "missing.mp4"},
                {"type": "overlay", "id": "wrong_size", "title": "Old", "path": "assets/overlays/fog.mp4"},
                {"type": "motion", "id": "static", "title": "Static"},
                {"type": "motion", "id": "static", "title": "Duplicate"},
            ]}), encoding="utf-8")
            library, warnings = load_library(self.tools, manifest, PROJECT_ROOT)
        self.assertEqual(len(warnings), 3)
        self.assertEqual(len(library.effects), 1)
        job = VideoJob((Path("test.m4a"),), (Path("test.jpg"),), overlay=NONE, sticker=NONE)
        self.assertEqual(library.select(job, seed=8)[:2], ("static", ()))


class TestSettings(unittest.TestCase):
    def test_settings_round_trip_and_corruption(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            options = Settings(audio="Nguồn chọn", audio_secondary="Nguồn 2", crf=21, encoder="h264_nvenc")
            options.save(path)
            self.assertEqual(Settings.load(path), options)
            path.write_text("{broken", encoding="utf-8")
            self.assertEqual(Settings.load(path), Settings())
