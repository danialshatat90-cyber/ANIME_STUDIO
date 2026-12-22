"""Wan 3.0 HTTP client and resumable, budget-guarded shot generation.
https://www.alibabacloud.com/help/en/model-studio/wan3-video-generation-api-reference
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from core.budget import MAX_ATTEMPTS, PRICES, Ledger, billable_seconds
from core.media import is_valid_clip
from core.storage import read_json, write_json


class WanError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status  # None means network error: outcome unknown


def _open(request, timeout=60) -> bytes:
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        raise WanError(f"HTTP {exc.code}: {exc.read().decode(errors='replace')[:300]}", exc.code) from exc
    except OSError as exc:
        raise WanError(f"خطأ شبكة: {exc}") from exc


def _retry(call, retryable, sleep, tries=5):
    for attempt in range(tries):
        try:
            return call()
        except WanError as exc:
            if attempt == tries - 1 or not retryable(exc):
                raise
            sleep(2 ** attempt * 2)


def _transient(exc: WanError) -> bool:
    return exc.status is None or exc.status == 429 or exc.status >= 500


class WanClient:
    def __init__(self, sleep=time.sleep, opener=_open, api_key=None, workspace_id=None):
        key = api_key or os.getenv("DASHSCOPE_API_KEY")
        workspace = workspace_id or os.getenv("DASHSCOPE_WORKSPACE_ID")
        if not key or not workspace:
            raise RuntimeError("اضبط DASHSCOPE_API_KEY و DASHSCOPE_WORKSPACE_ID.")
        self.base = f"https://{workspace}.ap-southeast-1.maas.aliyuncs.com/api/v1"
        self.auth = {"Authorization": f"Bearer {key}"}
        self.sleep, self.open = sleep, opener

    def submit(self, payload: dict) -> str:
        request = urllib.request.Request(
            f"{self.base}/services/aigc/video-generation/video-synthesis",
            data=json.dumps(payload).encode(), method="POST",
            headers={**self.auth, "Content-Type": "application/json", "X-DashScope-Async": "enable"})
        # Only 429 is retried: after a timeout or 5xx the task may already exist.
        body = _retry(lambda: self.open(request), lambda e: e.status == 429, self.sleep)
        try:
            return json.loads(body)["output"]["task_id"]
        except (ValueError, KeyError) as exc:
            raise WanError("رد غير متوقع من الخدمة.") from exc

    def wait(self, task_id: str, timeout: float = 1800) -> dict:
        request = urllib.request.Request(f"{self.base}/tasks/{task_id}", headers=self.auth)
        waited = 0
        while waited <= timeout:
            output = json.loads(_retry(lambda: self.open(request), _transient, self.sleep))["output"]
            if output["task_status"] not in ("PENDING", "RUNNING"):
                return output
            self.sleep(15)
            waited += 15
        raise WanError("انتهت مهلة الانتظار. أعد التشغيل لمتابعة المهمة نفسها.")

    def download(self, url: str, path: Path) -> None:
        path.write_bytes(_retry(lambda: self.open(url, 300), _transient, self.sleep))


def make_payload(prompt: str, seconds: float, resolution: str, media: list | None = None) -> dict:
    data = {"prompt": prompt}
    if media:
        data["media"] = media
    return {"model": "wan3.0-video", "input": data, "parameters": {
        "resolution": resolution, "ratio": "16:9", "duration": billable_seconds(seconds),
        "prompt_extend": False}}


def generate_shot(client, payload: dict, clip: Path, ledger: Ledger) -> None:
    """Create clip once. State on disk prevents paying twice after a crash."""
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    seconds = payload["parameters"]["duration"]
    cost = seconds * PRICES[payload["parameters"]["resolution"]]
    state_path = clip.with_suffix(".task.json")
    state = read_json(state_path, {})
    if state.get("hash") != digest:
        if state.get("pending"):
            raise RuntimeError(f"تغير الطلب وله مهمة معلقة: راجع {state_path}")
        state = {"hash": digest, "failures": 0}
    elif not state.get("pending") and is_valid_clip(clip, seconds, 0.5):
        return

    while True:
        if state.get("pending") and not state.get("task_id"):
            raise RuntimeError(
                f"طلب سابق مجهول النتيجة. تحقق من لوحة Alibaba ثم احذف {state_path}")
        if not state.get("pending"):
            if state["failures"] >= MAX_ATTEMPTS:
                raise RuntimeError(f"فشلت {clip.name} ثلاث مرات. عدّل وصف اللقطة.")
            ledger.charge(clip.name, cost)
            state.update(pending=True, task_id=None)
            write_json(state_path, state)
            try:
                state["task_id"] = client.submit(payload)
            except WanError as exc:
                if exc.status and 400 <= exc.status < 500:  # rejected, nothing created
                    ledger.charge(f"{clip.name} refund", -cost)
                    write_json(state_path, {**state, "pending": False})
                raise
            write_json(state_path, state)
        output = client.wait(state["task_id"])
        status = output["task_status"]
        if status == "SUCCEEDED":
            partial = clip.with_name(clip.stem + ".part.mp4")
            client.download(output["video_url"], partial)
            if not is_valid_clip(partial, seconds, 0.5):
                raise RuntimeError(f"المقطع المنزّل تالف؛ أعد التشغيل لتنزيله: {clip.name}")
            partial.replace(clip)
            write_json(state_path, {**state, "pending": False})
            return
        if status not in ("FAILED", "CANCELED"):
            raise RuntimeError(f"حالة المهمة {status}؛ تحقق من لوحة Alibaba: {state_path}")
        ledger.charge(f"{clip.name} refund", -cost)  # failed tasks are not billed
        state.update(pending=False, failures=state["failures"] + 1)
        write_json(state_path, state)
        print(f"فشلت المحاولة {state['failures']}: {output.get('code')} {output.get('message')}")
