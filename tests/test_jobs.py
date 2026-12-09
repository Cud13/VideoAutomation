from pathlib import Path
import unittest

from video_automation.jobs import VideoJob


class TestJobs(unittest.TestCase):
    def test_uses_first_audio_name(self):
        self.assertEqual(VideoJob((Path("B.m4a"), Path("A.m4a")), (Path("x.jpg"),)).name, "B")

    def test_audio_and_images_cannot_be_shared(self):
        job = VideoJob((Path("A.m4a"),), (Path("x.jpg"),))
        for invalid in (
            VideoJob((Path("A.m4a"),), (Path("y.jpg"),)),
            VideoJob((Path("B.m4a"),), (Path("x.jpg"),)),
        ):
            with self.assertRaises(ValueError):
                invalid.validate([job])

    def test_empty_and_duplicate_inputs(self):
        for job in (
            VideoJob((), (Path("x.jpg"),)),
            VideoJob((Path("A.m4a"),), ()),
            VideoJob((Path("A.m4a"), Path("A.m4a")), (Path("x.jpg"),)),
        ):
            with self.assertRaises(ValueError):
                job.validate()
