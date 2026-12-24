"""Run the real Qt queue with synthetic media in an isolated directory."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from video_automation.ffmpeg_service import find_tools, run_hidden
from video_automation.language import VI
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

    def test_resolution_saved_and_restored(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {"APPDATA": directory}):
            window = MainWindow(Settings())
            self.assertEqual(window.resolution.currentData(), 1080)
            window.resolution.setCurrentIndex(window.resolution.findData(720))
            window.close()
            restored = MainWindow()
            self.assertEqual(restored.resolution.currentData(), 720)
            restored.close()

    def test_space_only_previews_images(self):
        from video_automation.widgets import OrderedSources
        for gallery in (False, True):
            selection, previews = [], []
            view = OrderedSources(selection, gallery=gallery)
            path = Path("photo.jpg" if gallery else "track.mp3")
            view.set_sources([(path, None, None)], set())
            view.setCurrentRow(0)
            view.preview.connect(previews.append)
            QTest.keyClick(view, Qt.Key.Key_Space)
            self.assertEqual(previews, [path] if gallery else [])
            self.assertEqual(selection, [])
            view.close()

    def test_resize_restore_and_reset(self):
        from PySide6.QtCore import QPoint
        with TemporaryDirectory() as directory, patch.dict(os.environ, {"APPDATA": directory}):
            window = MainWindow(Settings())
            window.resize(1300, 850)
            window.show()
            self.app.processEvents()
            for splitter, delta in ((window.columns, QPoint(65, 0)), (window.sections, QPoint(0, 45))):
                handle = splitter.handle(1)
                self.assertEqual(splitter.handleWidth(), 1)
                self.assertEqual(handle.cursor().shape(), Qt.SizeHorCursor if delta.x() else Qt.SizeVerCursor)
                center = handle.rect().center()
                before = splitter.sizes()[0]
                QTest.mousePress(handle, Qt.LeftButton, pos=center)
                QTest.mouseMove(handle, center + delta)
                QTest.mouseRelease(handle, Qt.LeftButton, pos=center)
                self.assertGreater(splitter.sizes()[0], before + 20)
            expected = window.columns.sizes(), window.sections.sizes()
            window.close()
            restored = MainWindow()
            restored.resize(1300, 850)
            restored.show()
            self.app.processEvents()
            for splitter, sizes in zip((restored.columns, restored.sections), expected):
                for actual, saved in zip(splitter.sizes(), sizes):
                    self.assertLessEqual(abs(actual - saved), 2)
            QTest.mouseDClick(restored.columns.handle(2), Qt.LeftButton)
            self.assertLessEqual(max(restored.columns.sizes()) - min(restored.columns.sizes()), 2)
            restored.reset_layout()
            self.assertFalse(Settings.load().section_sizes)
            restored.close()

    def test_theme_and_folder_paths(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {"APPDATA": directory}):
            window = MainWindow(Settings())
            window.show()
            self.assertFalse(window.dark_mode.isChecked())
            light = window.styleSheet()
            for key in window.sources:
                field = window.folders[key]
                self.assertTrue(field.isVisible())
                field.setText(directory)
                self.assertEqual(field.toolTip(), directory)
            window.dark_mode.click()
            self.assertNotEqual(light, window.styleSheet())
            window.close()
            restored = MainWindow()
            self.assertTrue(restored.dark_mode.isChecked())
            restored.dark_mode.click()
            self.assertEqual(light, restored.styleSheet())
            restored.close()
            self.assertFalse(Settings.load().dark_mode)

    def test_columns_scroll_and_restore_pending_job(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {"APPDATA": directory}):
            window = MainWindow(Settings())
            window.resize(1000, 680)
            window.show()
            self.wait_for(lambda: not window.scan_tasks)
            for key in window.sources:
                ext = ".png" if key == "images" else ".mp3"
                rows = [(Path(directory) / f"{key}{i}{ext}", None if key == "images" else 20, None)
                        for i in range(80)]
                window.rows[key] = rows
                window.media_rows[key] = {p: (d, im) for p, d, im in rows}
            window.update_sources()
            self.app.processEvents()
            images = window.sources["images"]
            images.verticalScrollBar().setValue(540)
            images.item(10).setCheckState(Qt.Checked)
            window.sources["audio"].item(0).setCheckState(Qt.Checked)
            self.assertEqual(images.verticalScrollBar().value(), 540)
            self.assertEqual(window.sources["audio"].verticalScrollBar().value(), 0)
            window.video_name.setText("Bình minh")
            window.add_job()
            self.assertEqual(window.jobs[0].name, "Bình minh")
            window.close()
            restored = MainWindow()
            self.assertEqual(restored.jobs, window.jobs)
            restored.table.selectRow(0)
            restored.remove_job()
            self.assertFalse(Settings.load().queue)
            restored.close()

    def wait_for(self, condition):
        deadline = time.monotonic() + 25
        while not condition() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertTrue(condition(), "Qt did not finish the requested operation")

    def test_batch_uses_two_audio_sources_and_preserves_invalid_inputs(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            audio, audio_secondary, images, output, used_audio, used_images = [
                root / name for name in ("audio", "audio 2", "images", "output", "used audio", "used images")
            ]
            audio.mkdir()
            audio_secondary.mkdir()
            images.mkdir()
            tracks = ((audio, "A", 44100, 300), (audio, "B", 48000, 400),
                      (audio, "D", 44100, 500), (audio_secondary, "D", 44100, 600))
            for folder, name, rate, frequency in tracks:
                result = run_hidden([
                    self.tools.ffmpeg, "-v", "error", "-f", "lavfi",
                    "-i", f"sine=d=0.75:r={rate}:f={frequency}", "-c:a", "aac", folder / (name + ".m4a"),
                ], capture_output=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr)
            for name, color in (("A", "white"), ("B", "black")):
                Image.new("RGB", (320, 180), color).save(images / (name + ".png"))
            settings = Settings(str(audio), str(images), str(output), str(used_audio), str(used_images),
                                audio_secondary=str(audio_secondary))
            with patch("video_automation.main.Settings.save"):
                window = MainWindow(settings)
                window.show()
                try:
                    self.wait_for(lambda: window.library is not None and len(window.rows["audio"]) == 3
                                  and len(window.rows["audio_secondary"]) == 1
                                  and len(window.rows["images"]) == 2)
                    rendered_tracks = (audio_secondary / "D.m4a", audio / "D.m4a")
                    expected_audio = tuple(path.read_bytes() for path in rendered_tracks)
                    self.assertEqual(window.sources["audio_secondary"].count(), 1)
                    self.assertEqual(window.refresh_button.text(), "Làm mới nguồn" if VI else "Refresh Sources")
                    self.assertEqual(window.choices["sticker"].itemText(0), "Ngẫu nhiên" if VI else "Random")
                    thick = window.choices["sticker"].findData("visualizer_thick_white")
                    self.assertEqual(window.choices["sticker"].itemText(thick), "Trắng dày" if VI else "Thick White Waveform")
                    for audio_choices, image_index in (
                        ((("audio", 0), ("audio", 1)), 0),
                        ((("audio_secondary", 0), ("audio", 2)), 1),
                    ):
                        for panel, index in audio_choices:
                            window.sources[panel].item(index).setCheckState(Qt.CheckState.Checked)
                        gallery = window.sources["images"]
                        image_item = gallery.item(image_index)
                        QTest.mouseClick(gallery.viewport(), Qt.MouseButton.LeftButton,
                                         pos=gallery.visualItemRect(image_item).center())
                        self.assertEqual(image_item.checkState(), Qt.CheckState.Checked)
                        self.assertIn(image_item.data(Qt.ItemDataRole.UserRole).name, window.draft_images.text())
                        for kind, value in (("overlay", "orange_bokeh"), ("sticker", "visualizer_waveform"),
                                            ("motion", "zoom_loop")):
                            field = window.choices[kind]
                            field.setCurrentIndex(field.findData(value))
                        window.save_job.click()
                    self.assertEqual(window.table.rowCount(), 2)
                    self.assertEqual(window.jobs[1].audio, rendered_tracks)
                    window.start.click()
                    self.wait_for(lambda: window.worker is None)
                    self.assertEqual(window.table.item(0, 6).text(), "Lỗi" if VI else "Failed")
                    self.assertEqual(window.table.item(1, 6).text(), "Hoàn tất" if VI else "Completed", window.log.toPlainText())
                    self.assertTrue((audio / "A.m4a").is_file())
                    self.assertTrue((audio / "B.m4a").is_file())
                    self.assertTrue((images / "A.png").is_file())
                    self.assertTrue((output / "D.mp4").is_file())
                    self.assertNotEqual(window.table.item(1, 3).text(), "—")
                    self.assertEqual((used_audio / "D.m4a").read_bytes(), expected_audio[0])
                    self.assertEqual((used_audio / "D_1.m4a").read_bytes(), expected_audio[1])
                    self.assertTrue((used_images / "B.png").is_file())
                    self.assertTrue(all(not path.exists() for path in rendered_tracks))
                    self.assertFalse(list(output.rglob("*.part")))
                    self.assertEqual(len(list((output / "logs").glob("*.log"))), 2)
                finally:
                    if window.worker:
                        window.stop_render()
                        self.wait_for(lambda: window.worker is None)
                    window.scan_pool.waitForDone()
                    window.close()
                    self.app.processEvents()

    def test_refresh_images_only(self):
        with TemporaryDirectory() as directory, patch("video_automation.main.Settings.save"):
            root = Path(directory)
            first = root / "first.png"
            Image.new("RGB", (32, 18)).save(first)
            window = MainWindow(Settings(images=directory))
            try:
                self.wait_for(lambda: not window.scan_tasks)
                photos = window.sources["images"]
                photos.item(0).setCheckState(Qt.Checked)
                audio = window.sources["audio"]
                audio.set_sources([(root/"test.mp3", 5, None)], set())
                item = audio.item(0)
                item.setCheckState(Qt.Checked)
                tokens = window.scans.copy()
                Image.new("RGB", (32, 18)).save(root/"second.png")
                window.refresh_images_button.click()
                self.wait_for(lambda: not window.scan_tasks)
                self.assertEqual(photos.count(), 2)
                self.assertEqual(window.selection["images"], [first])
                self.assertIs(audio.item(0), item)
                self.assertEqual(item.checkState(), Qt.Checked)
                for key in ("audio", "audio_secondary"):
                    self.assertEqual(tokens[key], window.scans[key])
            finally:
                window.scan_pool.waitForDone()
                window.close()

    def test_refresh_button_updates_both_audio_panels_and_keeps_valid_checks(self):
        with TemporaryDirectory() as directory, patch("video_automation.main.Settings.save"):
            root = Path(directory)
            first = root / "Nguồn một"
            second = root / "Nguồn hai"
            first.mkdir()
            second.mkdir()
            keep = first / "keep.m4a"
            remove = second / "remove.m4a"
            result = run_hidden([
                self.tools.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=d=0.3",
                "-c:a", "aac", keep,
            ], capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            data = keep.read_bytes()
            remove.write_bytes(data)
            window = MainWindow(Settings(audio=str(first), audio_secondary=str(second)))
            window.show()
            try:
                self.wait_for(lambda: not window.scan_tasks)
                self.assertEqual([view.count() for view in window.sources.values()], [1, 1, 0])
                window.sources["audio_secondary"].item(0).setCheckState(Qt.CheckState.Checked)
                window.sources["audio"].item(0).setCheckState(Qt.CheckState.Checked)
                (first / "new-one.m4a").write_bytes(data)
                (second / "new-two.m4a").write_bytes(data)
                remove.unlink()
                window.refresh_button.click()
                self.wait_for(lambda: not window.scan_tasks)
                self.assertEqual([row[0].name for row in window.rows["audio"]], ["keep.m4a", "new-one.m4a"])
                self.assertEqual([row[0].name for row in window.rows["audio_secondary"]], ["new-two.m4a"])
                self.assertEqual(window.selection["audio"], [keep])
                self.assertEqual(window.sources["audio"].item(0).checkState(), Qt.CheckState.Checked)
                self.assertIn("Âm thanh 1: 2 · Âm thanh 2: 1" if VI else "Audio 1: 2 · Audio 2: 1", window.status.text())
            finally:
                window.scan_pool.waitForDone()
                window.close()
                self.app.processEvents()

    def test_sort_by_length_is_independent_and_keeps_audio_selection_order(self):
        with TemporaryDirectory() as directory, patch("video_automation.main.Settings.save"):
            root = Path(directory)
            first, second = root / "first", root / "second"
            first.mkdir()
            second.mkdir()
            long_track = first / "A long.m4a"
            short_track = first / "Z short.m4a"
            for path, seconds in ((long_track, 0.8), (short_track, 0.3)):
                result = run_hidden([
                    self.tools.ffmpeg, "-v", "error", "-f", "lavfi", "-i", f"sine=d={seconds}",
                    "-c:a", "aac", path,
                ], capture_output=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr)
                (second / path.name).write_bytes(path.read_bytes())
            settings = Settings(audio=str(first), audio_secondary=str(second))
            window = MainWindow(settings)
            window.show()

            def filenames(panel):
                files = window.sources[panel]
                return [files.item(i).data(Qt.ItemDataRole.UserRole).name for i in range(files.count())]

            def sort(panel, order):
                combo = window.audio_sorts[panel]
                combo.setCurrentIndex(combo.findData(order))

            expected = (second / short_track.name, long_track)
            try:
                self.wait_for(lambda: not window.scan_tasks)
                self.assertEqual(filenames("audio"), [long_track.name, short_track.name])
                self.assertEqual(filenames("audio_secondary"), [long_track.name, short_track.name])
                window.sources["audio_secondary"].item(1).setCheckState(Qt.CheckState.Checked)
                window.sources["audio"].item(0).setCheckState(Qt.CheckState.Checked)
                self.assertEqual(window.draft_audio_title.text(), "Âm thanh · 2 tệp" if VI else "Audio · 2 files")
                self.assertIn("Nguồn âm thanh 2" if VI else "Audio Source 2", window.draft_audio.item(0).text())
                self.assertIn("Nguồn âm thanh 1" if VI else "Audio Source 1", window.draft_audio.item(1).text())
                sort("audio", "shortest")
                self.assertEqual(filenames("audio"), [short_track.name, long_track.name])
                self.assertEqual(filenames("audio_secondary"), [long_track.name, short_track.name])
                sort("audio_secondary", "shortest")
                sort("audio", "longest")
                window.refresh_button.click()
                self.wait_for(lambda: not window.scan_tasks)
                self.assertEqual(filenames("audio"), [long_track.name, short_track.name])
                self.assertEqual(filenames("audio_secondary"), [short_track.name, long_track.name])
                self.assertEqual(tuple(window.selection["audio"]), expected)
                self.assertEqual(window.sources["audio"].item(0).checkState(), Qt.CheckState.Checked)
                self.assertEqual(window.sources["audio_secondary"].item(0).checkState(), Qt.CheckState.Checked)
                self.assertEqual((settings.audio_sort, settings.audio_secondary_sort), ("longest", "shortest"))
            finally:
                window.scan_pool.waitForDone()
                window.close()
                self.app.processEvents()
