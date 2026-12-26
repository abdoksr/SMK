"""Contrôles locaux du diaporama de vues 3D, sans service externe."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

if __package__:
    from .encode_video import encode
else:
    from encode_video import encode


class VideoTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.mp4 = self.folder / "vues SMK.mp4"

    def test_gap(self):
        for n in (1, 3):
            (self.folder / f"frame-{n:04d}.png").touch()
        with self.assertRaisesRegex(ValueError, "0002"):
            encode(self.folder, self.mp4)
        self.assertFalse(self.mp4.exists())

    def test_invalid_duration(self):
        for duration in (0, -2, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                encode(self.folder, self.mp4, duration)

    def test_no_overwrite(self):
        self.mp4.write_bytes(b"SMK")
        with self.assertRaises(FileExistsError):
            encode(self.folder, self.mp4)
        self.assertEqual(self.mp4.read_bytes(), b"SMK")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg / ffprobe requis")
    def test_mixed_sizes(self):
        for n, pattern in enumerate(("red:s=240x120", "blue:s=90x150"), 1):
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color={pattern}",
                            "-frames:v", "1", "-update", "1", str(self.folder / f"frame-{n:04d}.png")],
                           check=True)
        subprocess.run([sys.executable, str(Path(__file__).with_name("encode_video.py")),
                        str(self.folder), str(self.mp4), "--seconds", "0.5"], check=True)
        result = subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(self.mp4)])
        video, = json.loads(result)["streams"]
        self.assertEqual((video["codec_name"], video["width"], video["height"]), ("h264", 1920, 1080))
        self.assertEqual(int(video["nb_frames"]), 24)
        self.assertAlmostEqual(float(video["duration"]), 1)
        pixels = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(self.mp4),
                                          "-vf", "crop=2:2,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
        self.assertEqual(len(pixels), 24 * 3)
        for index in range(24):
            self.assertGreater(pixels[3 * index + (0 if index < 12 else 2)], 225)


if __name__ == "__main__":
    unittest.main()
