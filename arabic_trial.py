"""One 5s paid clip to judge Arabic speech.
python arabic_trial.py --budget 1.5 --yes [--audio-url https://.../line.mp3]
"""
import argparse
from decimal import Decimal
from pathlib import Path

from core.budget import Ledger, estimate_video
from core.wan import WanClient, generate_shot, make_payload

p = argparse.ArgumentParser()
p.add_argument("--line", default="انظر يا صديقي، هناك مدينة كاملة تحت البحر!")
p.add_argument("--audio-url", help="رابط عام لملف mp3/wav مدته 1-15 ثانية")
p.add_argument("--budget", type=Decimal, required=True)
p.add_argument("--yes", action="store_true")
a = p.parse_args()
prompt = f'anime style, medium close-up of a teenage boy speaking Arabic: "{a.line}"'
media = None
name = "native"
if a.audio_url:
    prompt += ". His voice and lip movements follow Audio 1."
    media, name = [{"type": "reference_audio", "url": a.audio_url}], "ref_audio"
print(f"التكلفة: {estimate_video([{'seconds': 5}], '720P')[0]}$")
if a.yes:
    folder = Path("production/trial")
    folder.mkdir(parents=True, exist_ok=True)
    clip = folder / f"{name}.mp4"
    try:
        generate_shot(WanClient(), make_payload(prompt, 5, "720P", media), clip,
                      Ledger(folder / "ledger.json", a.budget))
    except (RuntimeError, ValueError, OSError) as exc:
        p.exit(1, f"خطأ: {exc}\n")
    print(f"جاهز: {clip}")
