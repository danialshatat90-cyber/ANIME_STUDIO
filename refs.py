"""Reference images.
  python refs.py generate --script s.json --budget 1 --yes
  python refs.py add characters Sami photo.png
  python refs.py approve --all   |   python refs.py approve Sami
  python refs.py redo characters Sami
"""
import argparse
import json
import subprocess
from decimal import Decimal
from pathlib import Path

from core.budget import Ledger
from core.refs import PRICE, RefStore, generate_missing
from core.storage import write_json
from core.validation import validate_script
from core.wan import WanClient

p = argparse.ArgumentParser()
p.add_argument("action", choices=["generate", "add", "approve", "redo"])
p.add_argument("args", nargs="*")
p.add_argument("--script")
p.add_argument("--budget", type=Decimal)
p.add_argument("--yes", action="store_true")
p.add_argument("--all", action="store_true")
p.add_argument("--output", default="production")
a = p.parse_args()
try:
    store = RefStore(Path(a.output))
    if a.action == "generate":
        if not a.script:
            p.error("--script مطلوب")
        script = validate_script(json.loads(Path(a.script).read_text(encoding="utf-8")))
        count = len(store.missing(script))
        print(f"صور ناقصة: {count}، التكلفة: {count * PRICE}$")
        if count and a.yes:
            if a.budget is None:
                p.error("--budget مطلوب")
            for path in generate_missing(WanClient(), store, script,
                                         Ledger(store.root / "ledger.json", a.budget)):
                print(f"راجع: {path}")
    elif a.action == "add":
        kind, name, source = a.args
        if kind not in store.data:
            p.error("النوع: characters أو locations")
        print(f"راجع: {store.add(kind, name, Path(source))}")
    elif a.action == "approve":
        if not (a.args or a.all):
            p.error("حدد أسماء أو --all")
        print(f"اعتمدت: {store.approve(None if a.all else a.args)}")
    else:
        kind, name = a.args
        del store.data[kind][name]
        write_json(store.manifest, store.data)
        print("حُذف الاعتماد؛ أعد generate.")
except (RuntimeError, ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
    p.exit(1, f"خطأ: {exc}\n")
