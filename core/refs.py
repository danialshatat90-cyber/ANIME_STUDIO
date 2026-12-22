"""Series-wide reference images for characters and locations.
https://www.alibabacloud.com/help/en/model-studio/qwen-image-api
"""
from __future__ import annotations

import base64
import hashlib
import json
import urllib.request
import subprocess
from PIL import Image, UnidentifiedImageError
from decimal import Decimal
from pathlib import Path

from core.budget import Ledger
from core.storage import read_json, write_json
from core.wan import WanError, _retry

MODEL = "qwen-image-2.0"
PRICE = Decimal("0.035")  # Singapore list price per image; verify before large runs
SIZES = {"characters": "1728*2368", "locations": "2688*1536"}
PROMPTS = {
    "characters": "anime style character reference, one character only, full body, front view, "
                  "plain white background, no text. {}",
    "locations": "anime style background art, wide view, no people, no text. {}",
}


class RefStore:
    def __init__(self, output: Path):
        self.root = output / "refs"
        self.manifest = self.root / "manifest.json"
        self.data = read_json(self.manifest, {"characters": {}, "locations": {}})

    def has(self, kind: str, name: str) -> bool:
        item = self.data[kind].get(name)
        return bool(item) and (self.root / item["file"]).exists()

    def add(self, kind: str, name: str, source: Path) -> Path:
        """Store any image as an opaque JPEG (Wan rejects transparency). Needs approval."""
        self.root.mkdir(parents=True, exist_ok=True)
        file = f"{kind}_{hashlib.sha1(name.encode()).hexdigest()[:10]}.jpg"
        # Pillow avoids requiring FFmpeg for image normalization on Android.
        try:
            with Image.open(source) as image:
                image.convert("RGB").save(self.root / file, format="JPEG", quality=94, optimize=True)
        except UnidentifiedImageError:
            # Keep compatibility with legacy tests and unusual image formats supported by FFmpeg.
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(source),
                            "-frames:v", "1", "-pix_fmt", "yuvj420p", "-q:v", "2",
                            str(self.root / file)], check=True)
        self.data[kind][name] = {"file": file, "approved": False}
        write_json(self.manifest, self.data)
        return self.root / file

    def approve(self, names: list[str] | None = None) -> int:
        count, found = 0, set()
        for items in self.data.values():
            for name, item in items.items():
                if names is None or name in names:
                    item["approved"], count = True, count + 1
                    found.add(name)
        if names and set(names) - found:
            raise ValueError(f"أسماء غير موجودة: {', '.join(set(names) - found)}")
        write_json(self.manifest, self.data)
        return count

    def missing(self, script: dict) -> list[tuple[str, dict]]:
        return [(kind, item) for kind in SIZES for item in script.get(kind, [])
                if not self.has(kind, item["name"])]

    def check(self, script: dict) -> None:
        """Every shot needs a location and approved images, before any video spend."""
        problems = []
        for index, shot in enumerate(script["shots"], 1):
            if not shot.get("location"):
                problems.append(f"اللقطة {index} بلا location")
                continue
            wanted = [("characters", n) for n in shot.get("characters", [])]
            wanted.append(("locations", shot["location"]))
            if len(wanted) > 10:
                problems.append(f"اللقطة {index}: أكثر من 10 صور مرجعية")
            for kind, name in wanted:
                if not (self.has(kind, name) and self.data[kind][name]["approved"]):
                    problems.append(f"صورة غير موجودة أو غير معتمدة: {name}")
        if problems:
            raise RuntimeError("؛ ".join(dict.fromkeys(problems)))

    def for_shot(self, shot: dict) -> tuple[list[dict], str]:
        """Return Wan media entries and the prompt text that names them."""
        wanted = [("characters", n) for n in shot.get("characters", [])]
        wanted.append(("locations", shot["location"]))
        media, notes = [], []
        for number, (kind, name) in enumerate(wanted, 1):
            raw = (self.root / self.data[kind][name]["file"]).read_bytes()
            media.append({"type": "reference_image",
                          "url": "data:image/jpeg;base64," + base64.b64encode(raw).decode()})
            role = "character" if kind == "characters" else "location"
            notes.append(f"Image {number} is the {role} {name}.")
        return media, " ".join(notes) + " Keep their appearance exactly."


def generate_missing(client, store: RefStore, script: dict, ledger: Ledger) -> list[Path]:
    made = []
    for kind, item in store.missing(script):
        name = item["name"]
        payload = {"model": MODEL, "input": {"messages": [{"role": "user", "content": [
            {"text": PROMPTS[kind].format(item["look"])}]}]},
            "parameters": {"size": SIZES[kind], "prompt_extend": False, "watermark": False}}
        request = urllib.request.Request(
            f"{client.base}/services/aigc/multimodal-generation/generation",
            data=json.dumps(payload).encode(), method="POST",
            headers={**client.auth, "Content-Type": "application/json"})
        ledger.charge(name, PRICE)
        try:
            body = _retry(lambda: client.open(request, 300), lambda e: e.status == 429, client.sleep)
        except WanError as exc:
            if exc.status and 400 <= exc.status < 500:
                ledger.charge(f"{name} refund", -PRICE)
            raise
        url = json.loads(body)["output"]["choices"][0]["message"]["content"][0]["image"]
        store.root.mkdir(parents=True, exist_ok=True)
        temporary = store.root / "download.png"
        client.download(url, temporary)
        made.append(store.add(kind, name, temporary))
        temporary.unlink()
    return made
