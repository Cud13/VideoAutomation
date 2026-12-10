import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from video_automation.effect_library import load_library
from video_automation.ffmpeg_service import find_tools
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
        self.assertEqual(len(library.entries("overlay")), 8)
        self.assertEqual(len(library.entries("sticker")), 5)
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
