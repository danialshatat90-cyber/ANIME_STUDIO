"""Safe, backward-compatible local project storage."""
from __future__ import annotations

import json
import copy
from pathlib import Path
from typing import Any


DEFAULT_BIBLE = {"schema_version": 1, "characters": {}, "episodes": []}


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"ملف JSON تالف: {path} (السطر {exc.lineno})") from exc


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def load_bible(path: Path) -> dict:
    bible = read_json(path, copy.deepcopy(DEFAULT_BIBLE))
    if not isinstance(bible, dict):
        raise ValueError("ملف bible.json يجب أن يحتوي على كائن JSON.")
    bible.setdefault("schema_version", 1)
    bible.setdefault("characters", {})
    bible.setdefault("episodes", [])
    if not isinstance(bible["characters"], dict) or not isinstance(bible["episodes"], list):
        raise ValueError("بنية bible.json غير صالحة.")
    return bible


def next_episode_number(bible: dict, output_root: Path) -> int:
    used = {int(item["number"]) for item in bible["episodes"] if isinstance(item, dict) and str(item.get("number", "")).isdigit()}
    n = 1
    while n in used or (output_root / f"episode_{n:02d}" / "episode.mp4").exists():
        n += 1
    return n


def record_episode(bible: dict, number: int, script: dict, video_path: str) -> None:
    existing = next((item for item in bible["episodes"] if isinstance(item, dict) and item.get("number") == number), None)
    record = {"number": number, "title": script["title"], "summary": script["summary"], "video": video_path}
    if existing is None:
        bible["episodes"].append(record)
    else:
        existing.update(record)
