from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from PIL import Image

from video_automation.audio import AudioInfo, validate_group
from video_automation.ffmpeg_service import find_tools, run_hidden
from video_automation.file_ops import write_concat
from video_automation.jobs import VideoJob
from video_automation.processes import Cancelled, RenderProcess
from video_automation.render_pipeline import render_job, verify


class TestAudioGroup(unittest.TestCase):
    def test_incompatible_rate(self):
        first = AudioInfo(Path("first.m4a"), "aac", "LC", 44100, 2, "stereo", "1/44100", Fraction(1))
        second = AudioInfo(Path("second.m4a"), "aac", "LC", 48000, 2, "stereo", "1/48000", Fraction(1))
        with self.assertRaisesRegex(ValueError, r"second.m4a.*48000"):
            validate_group([first, second])


class TestOutputVerification(unittest.TestCase):
    def test_rejects_wrong_pixel_format_and_packet_count(self):
        runner = Mock()
        runner.probe.return_value = {
            "streams": [{
                "codec_type": "video", "codec_name": "h264", "profile": "High",
                "width": 1920, "height": 1080, "r_frame_rate": "30/1",
                "pix_fmt": "yuv444p", "nb_read_packets": "29",
            }],
        }
        with self.assertRaisesRegex(ValueError, r"nb_read_packets='29'.*pix_fmt='yuv444p'"):
            verify(runner, Mock(), Path("output.mp4"), Fraction(1), "aac", 30, Path("render.log"))


class TestLoopRender(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.tools = find_tools()
        except FileNotFoundError as error:
            raise unittest.SkipTest(str(error)) from error

    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.output = self.root / "output"
        self.log = self.root / "render.log"
        audio = []
        images = []
        for index in range(2):
            sound = self.root / f"Tiếng Việt #{index}' audio.m4a"
            self.ffmpeg("-f", "lavfi", "-i", f"sine=d=2.12:f={400 + index * 100}",
                        "-c:a", "aac", sound)
            audio.append(sound)
            image = self.root / f"Ảnh #{index}'.png"
            Image.new("RGB", (320, 180), ("red", "blue")[index]).save(image)
            images.append(image)
        self.job = VideoJob(tuple(audio), tuple(images))

    def ffmpeg(self, *arguments):
        result = run_hidden(
            [self.tools.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", *arguments],
            capture_output=True, encoding="utf-8", errors="replace", timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def test_two_audio_two_images_copy(self):
        runner = RenderProcess()
        result = render_job(self.job, self.output, self.tools, runner, self.log, loop_frames=60)
        self.assertEqual(result.frames, 128)
        self.assertTrue(result.output.is_file())
        concat = self.root / "original.ffconcat"
        write_concat(concat, [(path, None) for path in self.job.audio])
        md5 = ("-map", "0:a:0", "-c:a", "copy", "-f", "md5", "-")
        original = self.ffmpeg("-f", "concat", "-safe", "0", "-i", concat, *md5)
        actual = self.ffmpeg("-i", result.output, *md5)
        self.assertEqual(actual, original)
        self.assertFalse(list(self.output.rglob("*.part")))

    def test_jpeg_and_png_publish_and_copy_audio(self):
        jpeg = self.root / "cover.jpg"
        with Image.open(self.job.images[0]) as image:
            image.save(jpeg)
        source = self.job.audio[0]
        job = VideoJob((source,), (jpeg, self.job.images[1]))
        result = render_job(job, self.output, self.tools, RenderProcess(), self.log)
        self.assertEqual(result.frames, 64)
        self.assertTrue(result.output.is_file())
        md5 = ("-map", "0:a:0", "-c:a", "copy", "-f", "md5", "-")
        self.assertEqual(self.ffmpeg("-i", result.output, *md5), self.ffmpeg("-i", source, *md5))

    def test_cancel_during_render_cleans_work(self):
        runner = RenderProcess()

        def cancel(percent, stage):
            if percent > 3:
                runner.cancel()

        with self.assertRaises(Cancelled):
            render_job(self.job, self.output, self.tools, runner, self.log, loop_frames=60, progress=cancel)
        self.assertEqual(list(self.output.iterdir()), [])
        self.assertTrue(all(path.is_file() for path in (*self.job.audio, *self.job.images)))
