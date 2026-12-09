"""Run the real Qt queue with synthetic media in an isolated directory."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from video_automation.ffmpeg_service import find_tools, run_hidden
from video_automation.main import MainWindow
from video_automation.settings import Settings


class TestBatchUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.tools = find_tools()
        except FileNotFoundError as error:
            raise unittest.SkipTest(str(error)) from error
        if os.name != "nt" and not os.environ.get("DISPLAY"):
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def wait_for(self, condition):
        deadline = time.monotonic() + 25
        while not condition() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertTrue(condition(), "Qt did not finish the requested operation")

    def test_complete_batch_and_preserve_invalid_inputs(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            audio, images, output, used_audio, used_images = [
                root / name for name in ("audio", "images", "output", "used audio", "used images")
            ]
            audio.mkdir()
            images.mkdir()
            for name, rate in (("A", 44100), ("B", 48000), ("C", 44100)):
                result = run_hidden([
                    self.tools.ffmpeg, "-v", "error", "-f", "lavfi",
                    "-i", f"sine=d=0.75:r={rate}", "-c:a", "aac", audio / (name + ".m4a"),
                ], capture_output=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr)
            for name, color in (("A", "white"), ("B", "black")):
                Image.new("RGB", (320, 180), color).save(images / (name + ".png"))
            settings = Settings(str(audio), str(images), str(output), str(used_audio), str(used_images))
            with patch("video_automation.main.Settings.save"):
                window = MainWindow(settings)
                window.show()
                try:
                    self.wait_for(lambda: window.library is not None and len(window.rows["audio"]) == 3
                                  and len(window.rows["images"]) == 2)
                    for audio_indices, image_index in (([0, 1], 0), ([2], 1)):
                        for index in audio_indices:
                            window.sources["audio"].item(index).setCheckState(Qt.CheckState.Checked)
                        window.sources["images"].item(image_index).setCheckState(Qt.CheckState.Checked)
                        for kind, value in (("overlay", "orange_bokeh"), ("sticker", "visualizer_waveform"),
                                            ("motion", "zoom_loop")):
                            field = window.choices[kind]
                            field.setCurrentIndex(field.findData(value))
                        window.save_job.click()
                    self.assertEqual(window.table.rowCount(), 2)
                    window.start.click()
                    self.wait_for(lambda: window.worker is None)
                    self.assertEqual(window.table.item(0, 6).text(), "Lỗi")
                    self.assertEqual(window.table.item(1, 6).text(), "Thành công", window.log.toPlainText())
                    self.assertTrue((audio / "A.m4a").is_file())
                    self.assertTrue((audio / "B.m4a").is_file())
                    self.assertTrue((images / "A.png").is_file())
                    self.assertTrue((output / "C.mp4").is_file())
                    self.assertTrue((used_audio / "C.m4a").is_file())
                    self.assertTrue((used_images / "B.png").is_file())
                    self.assertFalse((audio / "C.m4a").exists())
                    self.assertFalse(list(output.rglob("*.part")))
                    self.assertEqual(len(list((output / "logs").glob("*.log"))), 2)
                finally:
                    if window.worker:
                        window.stop_render()
                        self.wait_for(lambda: window.worker is None)
                    window.scan_pool.waitForDone()
                    window.close()
                    self.app.processEvents()
