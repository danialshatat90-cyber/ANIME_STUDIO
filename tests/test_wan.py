import shutil
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from core.budget import BudgetExceeded, Ledger
from core.wan import WanError, generate_shot, make_payload
from providers import generate_clip


class Fake:
    def __init__(self, *statuses, error=None):
        self.statuses, self.error, self.submits = list(statuses), error, 0

    def submit(self, payload):
        self.submits += 1
        if self.error:
            raise self.error
        return "t"

    def wait(self, task_id):
        status = self.statuses.pop(0)
        if status is None:
            raise WanError("timeout")
        return {"task_status": status, "video_url": "u"}

    def download(self, url, path):
        generate_clip("x", 2, path, demo=True)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg missing")
class WanTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.clip = Path(tmp.name) / "s.mp4"
        self.ledger = Ledger(Path(tmp.name) / "l.json", Decimal("1"))
        self.payload = make_payload("p", 2, "720P")

    def run_shot(self, client):
        generate_shot(client, self.payload, self.clip, self.ledger)

    def test_resume_does_not_resubmit(self):
        first, second = Fake(None), Fake("SUCCEEDED")
        with self.assertRaises(WanError):
            self.run_shot(first)
        self.run_shot(second)
        self.run_shot(second)
        self.assertEqual((second.submits, self.ledger.spent), (0, Decimal("0.20")))

    def test_failed_task_refunded_and_retried(self):
        client = Fake("FAILED", "SUCCEEDED")
        self.run_shot(client)
        self.assertEqual((client.submits, self.ledger.spent), (2, Decimal("0.20")))

    def test_three_failures_stop(self):
        client = Fake("FAILED", "FAILED", "FAILED")
        with self.assertRaises(RuntimeError):
            self.run_shot(client)
        self.assertEqual((client.submits, self.ledger.spent), (3, 0))

    def test_unknown_submit_is_never_repeated(self):
        client = Fake(error=WanError("timeout"))
        for _ in range(2):
            with self.assertRaises(RuntimeError):
                self.run_shot(client)
        self.assertEqual((client.submits, self.ledger.spent), (1, Decimal("0.20")))

    def test_budget_blocks_before_submit(self):
        self.ledger.limit = Decimal("0.1")
        client = Fake()
        with self.assertRaises(BudgetExceeded):
            self.run_shot(client)
        self.assertEqual(client.submits, 0)
