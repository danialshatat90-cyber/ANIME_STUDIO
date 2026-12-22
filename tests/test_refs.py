import json
import shutil
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from core.budget import Ledger
from core.refs import RefStore, generate_missing
from core.validation import validate_script
from providers import generate_clip


class Fake:
    base, auth, calls = "https://x", {}, 0
    sleep = staticmethod(lambda s: None)

    def open(self, request, timeout=60):
        self.calls += 1
        return json.dumps({"output": {"choices": [{"message": {"content": [{"image": "u"}]}}]}}).encode()

    def download(self, url, path):
        generate_clip("x", 1, path.with_suffix(".mp4"), demo=True)
        path.with_suffix(".mp4").replace(path)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg missing")
class RefTests(unittest.TestCase):
    def test_generate_once_approve_then_use(self):
        script = validate_script(json.loads(Path("script_example.json").read_text(encoding="utf-8")))
        with tempfile.TemporaryDirectory() as tmp:
            client, ledger = Fake(), Ledger(Path(tmp) / "l.json", Decimal("1"))
            generate_missing(client, RefStore(Path(tmp)), script, ledger)
            store = RefStore(Path(tmp))
            generate_missing(client, store, script, ledger)
            self.assertEqual((client.calls, ledger.spent), (2, Decimal("0.070")))
            with self.assertRaises(RuntimeError):
                store.check(script)
            store.approve()
            store.check(script)
            media, notes = store.for_shot(script["shots"][0])
            self.assertEqual(len(media), 2)
            self.assertIn("Image 2 is the location Sea", notes)
