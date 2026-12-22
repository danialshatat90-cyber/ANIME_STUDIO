"""Cost estimate and hard spending cap. Money is Decimal, never float."""
from __future__ import annotations

import math
from decimal import Decimal
from pathlib import Path

from core.storage import read_json, write_json

# wan3.0-video, Singapore list price per output second (checked 2026-12-22):
# https://www.alibabacloud.com/help/en/model-studio/wan3-0-video
PRICES = {"480P": Decimal("0.05"), "720P": Decimal("0.10"), "1080P": Decimal("0.20")}
MAX_ATTEMPTS = 3


class BudgetExceeded(RuntimeError):
    pass


def billable_seconds(seconds: float) -> int:
    """Wan 3.0 accepts whole seconds from 2 to 30."""
    if seconds > 30:
        raise ValueError("مدة اللقطة في Wan 3.0 لا تتجاوز 30 ثانية.")
    return max(2, math.ceil(seconds))


def estimate_video(shots: list[dict], resolution: str) -> tuple[Decimal, Decimal]:
    """Return (one attempt per shot, every shot using all attempts)."""
    once = sum(billable_seconds(s["seconds"]) for s in shots) * PRICES[resolution]
    return once, once * MAX_ATTEMPTS


class Ledger:
    """Persisted record of money committed. Charge BEFORE calling a paid API."""

    def __init__(self, path: Path, limit: Decimal):
        if not limit.is_finite() or limit <= 0:
            raise ValueError("الميزانية يجب أن تكون رقماً أكبر من صفر.")
        self.path, self.limit = path, limit
        self.entries = read_json(path, [])

    @property
    def spent(self) -> Decimal:
        return sum((Decimal(e["usd"]) for e in self.entries), Decimal(0))

    def charge(self, label: str, usd: Decimal) -> None:
        if self.spent + usd > self.limit:
            raise BudgetExceeded(
                f"تجاوز الميزانية: المصروف {self.spent}$ + {usd}$ أكبر من {self.limit}$.")
        self.entries.append({"label": label, "usd": str(usd)})
        write_json(self.path, self.entries)
