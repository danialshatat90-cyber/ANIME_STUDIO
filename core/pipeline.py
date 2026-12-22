"""Episode production: script -> clips -> episode."""
from __future__ import annotations

from pathlib import Path

from core.budget import Ledger
from core.refs import RefStore
from core.media import concat, is_valid_clip, require_ffmpeg
from core.storage import load_bible, next_episode_number, read_json, record_episode, write_json
from core.validation import validate_script
from core.wan import generate_shot, make_payload
from providers import generate_clip


def make_demo_script(idea: str, shots: int) -> dict:
    return {
        "idea": idea, "title": "حلقة تجريبية",
        "summary": f"بداية قصة مستوحاة من الفكرة: {idea}",
        "characters": [{"name": "Sami", "look": "teenage boy, short black hair, red scarf"}],
        "shots": [{"seconds": 3, "visual": f"{idea}; anime shot {i + 1}",
                   "characters": ["Sami"], "dialogue": "..."} for i in range(shots)],
    }


def create_episode(idea: str, shots: int, output: Path, *,
                   script: dict | None = None, client=None, resolution: str = "720P",
                   budget=None) -> Path:
    """Demo when client is None, otherwise Wan. Safe to rerun after an interruption."""
    require_ffmpeg()
    bible_path = output / "bible.json"
    bible = load_bible(bible_path)
    number = next_episode_number(bible, output)
    episode = output / f"episode_{number:02d}"
    script_path = episode / "script.json"
    supplied = {**script, "idea": idea} if script else None
    script = read_json(script_path)
    if script and supplied and script != supplied:
        raise RuntimeError(f"السيناريو يختلف عن المحفوظ. عدّل {script_path} أو غيّر --output.")
    if script is None:
        script = supplied or make_demo_script(idea, shots)
        validate_script(script)
        write_json(script_path, script)
    validate_script(script)
    if script.get("idea") != idea:
        raise RuntimeError(
            f"يوجد إنتاج غير مكتمل بفكرة أخرى في {episode}. "
            "أعد تشغيله بفكرته، أو استخدم --output آخر.")

    for c in script["characters"]:
        bible["characters"].setdefault(c["name"], c["look"])

    refs = RefStore(output)
    if client:
        refs.check(script)
    clips = []
    for index, shot in enumerate(script["shots"], 1):
        clip = episode / f"shot_{index:03d}.mp4"
        if client or not is_valid_clip(clip, shot["seconds"]):
            looks = "; ".join(bible["characters"].get(n, n) for n in shot["characters"])
            prompt = f"anime style, {shot['visual']}. Characters: {looks}"
            if client:
                if shot.get("dialogue", "").strip(". "):
                    prompt += f'. Spoken dialogue in Arabic: "{shot["dialogue"]}"'
                media, notes = refs.for_shot(shot)
                generate_shot(client, make_payload(f"{notes} {prompt}", shot["seconds"],
                                                   resolution, media), clip,
                              Ledger(episode / "ledger.json", budget))
                clips.append(clip)
                continue
            partial = clip.with_name(clip.stem + ".part.mp4")
            generate_clip(prompt, shot["seconds"], partial, demo=True)
            partial.replace(clip)
        clips.append(clip)

    final = episode / "episode.mp4"
    concat(clips, final)
    record_episode(bible, number, script, str(final.relative_to(output)))
    write_json(bible_path, bible)
    return final
