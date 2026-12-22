"""Input validation for episode scripts."""
from __future__ import annotations

from typing import Any


class ScriptValidationError(ValueError):
    """Raised when an episode script does not match the production schema."""


def validate_script(data: Any) -> dict:
    if not isinstance(data, dict):
        raise ScriptValidationError("السيناريو يجب أن يكون كائن JSON.")

    for field in ("title", "summary", "characters", "shots"):
        if field not in data:
            raise ScriptValidationError(f"حقل مطلوب مفقود: {field}")

    for field in ("title", "summary"):
        if not isinstance(data[field], str) or not data[field].strip():
            raise ScriptValidationError(f"الحقل {field} يجب أن يكون نصاً غير فارغ.")

    characters = data["characters"]
    shots = data["shots"]
    if not isinstance(characters, list):
        raise ScriptValidationError("characters يجب أن تكون قائمة.")
    if not isinstance(shots, list) or not shots:
        raise ScriptValidationError("shots يجب أن تكون قائمة تحتوي على لقطة واحدة على الأقل.")

    names: set[str] = set()
    for index, character in enumerate(characters, 1):
        if not isinstance(character, dict):
            raise ScriptValidationError(f"بيانات الشخصية رقم {index} غير صحيحة.")
        name, look = character.get("name"), character.get("look")
        if not isinstance(name, str) or not name.strip():
            raise ScriptValidationError(f"اسم الشخصية رقم {index} غير صالح.")
        if name in names:
            raise ScriptValidationError(f"اسم الشخصية مكرر: {name}")
        if not isinstance(look, str) or not look.strip():
            raise ScriptValidationError(f"وصف مظهر الشخصية {name} غير صالح.")
        names.add(name)

    locations = data.get("locations", [])
    if not isinstance(locations, list) or any(
            not isinstance(x, dict) or not all(isinstance(x.get(k), str) and x[k].strip()
                                               for k in ("name", "look")) for x in locations):
        raise ScriptValidationError("locations يجب أن تكون قائمة فيها name و look.")
    places = {x["name"] for x in locations}

    for index, shot in enumerate(shots, 1):
        if not isinstance(shot, dict):
            raise ScriptValidationError(f"بيانات اللقطة رقم {index} غير صحيحة.")
        if "location" in shot and shot["location"] not in places:
            raise ScriptValidationError(f"اللقطة رقم {index} تشير إلى مكان غير معرف.")
        seconds = shot.get("seconds")
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 0 < seconds <= 60:
            raise ScriptValidationError(f"مدة اللقطة رقم {index} يجب أن تكون أكبر من صفر وحتى 60 ثانية.")
        if not isinstance(shot.get("visual"), str) or not shot["visual"].strip():
            raise ScriptValidationError(f"الوصف البصري للّقطة رقم {index} مفقود.")
        shot_characters = shot.get("characters", [])
        if not isinstance(shot_characters, list) or any(not isinstance(x, str) for x in shot_characters):
            raise ScriptValidationError(f"قائمة شخصيات اللقطة رقم {index} غير صالحة.")
        unknown = [name for name in shot_characters if name not in names]
        if unknown:
            raise ScriptValidationError(
                f"اللقطة رقم {index} تشير إلى شخصيات غير معرفة: {', '.join(unknown)}"
            )
        if "dialogue" in shot and not isinstance(shot["dialogue"], str):
            raise ScriptValidationError(f"الحوار في اللقطة رقم {index} يجب أن يكون نصاً.")

    return data
