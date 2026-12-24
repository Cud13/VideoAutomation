import io
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image

from video_automation import updater
from video_automation.ffmpeg_service import find_tools, run_hidden
from video_automation.jobs import VideoJob
from video_automation.planner import plan
from video_automation.render_worker import RenderWorker
from video_automation.settings import Settings


class Features(TestCase):
    def test_fallback(self):
        groups = plan({"a": 2400, "b": 2400}, {"c": 1800}, set(), 2, (90, 120))
        self.assertEqual(len(set(g[0] for g in groups)), 2)
        for group in groups:
            self.assertEqual(group[1], "c")
            self.assertEqual(len(set(group)), 3)
        with self.assertRaises(ValueError):
            plan({"a": 100}, {}, set(), 2, (1, 2))

    def test_update(self):
        name = f"VideoAutomation-Windows-x64-{updater.LANG}.zip"
        url = f"https://github.com/{updater.REPO}/releases/download/windows-new/{name}"
        data = io.BytesIO()
        with ZipFile(data, "w") as archive:
            archive.writestr("VideoAutomation/VideoAutomation.exe", "fixture")
            archive.writestr("VideoAutomation/_internal/config/effects.json", "{}")
            if updater.VI:
                archive.writestr("VideoAutomation/_internal/config/vi.json", "{}")
        raw = data.getvalue()
        asset = dict(name=name, size=len(raw), browser_download_url=url,
                     digest="sha256:" + hashlib.sha256(raw).hexdigest())
        release = dict(tag_name="windows-new", published_at="2026-01-01T12:00:00Z", assets=[asset])
        self.assertIsNone(updater.select_asset(release, "windows-new", 0, updater.LANG))
        self.assertIsNone(updater.select_asset(release, "old", 2000000000, updater.LANG))
        self.assertEqual(updater.select_asset(release, "old", 0, updater.LANG), asset)
        for corrupt in (False, True):
            stream = io.BytesIO(raw)
            stream.geturl = lambda: url
            with TemporaryDirectory() as tmp, patch.object(updater, "urlopen", return_value=stream):
                if corrupt:
                    asset["digest"] = "sha256:" + "0"*64
                    with self.assertRaises(ValueError):
                        updater.download(asset, Path(tmp), lambda n: None)
                else:
                    app = updater.download(asset, Path(tmp), lambda n: None)
                    self.assertTrue((app / updater.EXE).is_file())

    def test_unsafe_archive(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "release.zip"
            with ZipFile(path, "w") as archive:
                archive.writestr("../outside", "")
            with self.assertRaises(ValueError):
                updater.unpack(path, Path(tmp) / "package", "VI")

    def test_two_parallel_720p(self):
        try:
            tools = find_tools()
        except FileNotFoundError:
            self.skipTest("Requires FFmpeg")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            tracks = [root / f"{n}.m4a" for n in range(3)]
            run_hidden([tools.ffmpeg, "-v", "error", "-f", "lavfi", "-i",
                        "anullsrc=r=44100:cl=stereo", "-t", "1", "-c:a", "aac", tracks[0]], check=True)
            for track in tracks[1:]:
                track.write_bytes(tracks[0].read_bytes())
            photos = [root / f"{n}.png" for n in range(8)]
            for photo in photos:
                Image.new("RGB", (320, 180), "blue").save(photo)
            jobs = [(i, VideoJob((tracks[i], tracks[2]), tuple(photos[i*4:i*4+4]), automatic=True))
                    for i in range(2)]
            settings = Settings(output=str(root/"out"), used_audio=str(root/"audio"),
                                used_images=str(root/"images"), resolution=720)
            worker = RenderWorker(jobs, settings, SimpleNamespace(select=lambda j: ("static", [], "")))
            results = []
            worker.batch_finished.connect(lambda reports, err: results.append((reports, err)))
            with patch("video_automation.render_pipeline.os.cpu_count", return_value=16):
                worker.run()
            reports, error = results[0]
            self.assertFalse(error)
            self.assertEqual(len(reports), 2)
            for report in reports:
                self.assertEqual(report.status, "Completed", report.error)
                self.assertTrue(report.output.is_file())
            self.assertTrue(tracks[2].exists())
            self.assertEqual(len(list((root/"audio").glob("*.m4a"))), 2)
