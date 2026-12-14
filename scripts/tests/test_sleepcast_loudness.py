"""Protect the source, previous auditions and narration boundaries."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sleepcast_loudness as cast


class CastTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.src = Path(folder.name) / "Rain.wav"
        self.src.write_bytes(b"source")

    def test_gain_names(self):
        for gain, suffix in [(5, "plus5p0"), (5.01, "plus5p01"), (5.04, "plus5p04"), (-1.5, "minus1p5")]:
            self.assertEqual(cast.default_output_path(self.src, gain).name, f"Rain-{suffix}db.mp3")

    def test_existing_versions(self):
        for version in ("", "-v2"):
            (self.src.parent / f"Rain-plus5p04db{version}.mp3").write_bytes(b"old")
        self.assertEqual(cast.default_output_path(self.src, 5.04).name, "Rain-plus5p04db-v3.mp3")

    @patch.object(cast.subprocess, "run")
    def test_explicit_destinations_are_protected(self, run):
        existing = self.src.with_suffix(".mp3")
        existing.write_bytes(b"test")
        with self.assertRaises(FileExistsError):
            cast.render_linear_gain(self.src, existing, 5)
        with self.assertRaises(ValueError):
            cast.render_linear_gain(self.src, self.src, 5)
        run.assert_not_called()
        self.assertEqual(existing.read_bytes(), b"test")
        self.assertEqual(self.src.read_bytes(), b"source")

    @patch.object(cast, "find_ffmpeg", return_value="ffmpeg")
    @patch.object(cast.subprocess, "run")
    def test_race_protection(self, run, _):
        run.return_value.returncode = 0
        cast.render_linear_gain(self.src, self.src.with_suffix(".mp3"), 5.01)
        args = run.call_args.args[0]
        self.assertIn("-n", args)
        self.assertNotIn("-y", args)
        self.assertIn("volume=5.01dB", args)

    def test_invalid_gain(self):
        for gain in (float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                cast.default_output_path(self.src, gain)

    def test_extended_voice_and_tail(self):
        parts = cast.build_segments(39, 39)
        self.assertTrue(any(p.start == 16 and p.start + p.duration == 39 * 60
                            for p in parts if p.label.startswith("voice_main")))
        self.assertEqual(min(p.start for p in parts if p.label.startswith("tail_bgm")), 39 * 60)
        with self.assertRaises(ValueError):
            cast.build_segments(39, 33)
