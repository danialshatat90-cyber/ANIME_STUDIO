import tempfile
import unittest
from pathlib import Path
from core.storage import load_bible, next_episode_number, record_episode, write_json


class StorageTests(unittest.TestCase):
    def test_old_bible_is_upgraded_in_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bible.json"
            write_json(path, {"characters": {}, "episodes": []})
            bible = load_bible(path)
            self.assertEqual(bible["schema_version"], 1)

    def test_episode_is_not_duplicated(self):
        bible = {"characters": {}, "episodes": []}
        script = {"title": "A", "summary": "B"}
        record_episode(bible, 1, script, "episode_01/episode.mp4")
        record_episode(bible, 1, script, "episode_01/episode.mp4")
        self.assertEqual(len(bible["episodes"]), 1)

    def test_next_episode_uses_next_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bible = {"episodes": [{"number": 1}]}
            self.assertEqual(next_episode_number(bible, root), 2)


if __name__ == "__main__":
    unittest.main()
