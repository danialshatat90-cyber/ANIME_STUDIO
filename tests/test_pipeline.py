import shutil
import tempfile
import unittest
from pathlib import Path

from core.media import concat, is_valid_clip
from core.pipeline import create_episode, make_demo_script
from core.storage import load_bible, write_json


class BibleTests(unittest.TestCase):
    def test_default_not_shared(self):
        load_bible(Path("missing.json"))["characters"]["x"] = 1
        self.assertEqual(load_bible(Path("missing.json"))["characters"], {})


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg missing")
class PipelineTests(unittest.TestCase):
    def test_corrupt_clip_is_regenerated(self):
        with tempfile.TemporaryDirectory() as tmp:
            clip = Path(tmp) / "episode_01" / "shot_001.mp4"
            clip.parent.mkdir()
            clip.write_bytes(b"broken")
            create_episode("x", 1, Path(tmp))
            self.assertTrue(is_valid_clip(clip, 3))


    def test_concat_uses_stream_copy_for_compatible_clips(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first, second = root / "one.mp4", root / "two.mp4"
            from providers import generate_clip
            generate_clip("first", 2, first, demo=True)
            generate_clip("second", 2, second, demo=True)
            output = root / "joined.mp4"
            concat([first, second], output)
            self.assertTrue(is_valid_clip(output, 4, 0.5))

    def test_other_idea_does_not_reuse_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_json(Path(tmp) / "episode_01" / "script.json", make_demo_script("old", 1))
            with self.assertRaises(RuntimeError):
                create_episode("new", 1, Path(tmp))
