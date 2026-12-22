"""FFmpeg helpers."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path


def _tool(name: str) -> str | None:
    """Resolve bundled Android binaries first, then normal PATH executables."""
    candidates = []
    configured = os.getenv("ANIME_STUDIO_BIN_DIR")
    if configured:
        candidates.append(Path(configured) / name)
    candidates.extend((Path(__file__).resolve().parent.parent / "bin" / name,
                       Path.cwd() / "bin" / name))
    for candidate in candidates:
        if candidate.is_file():
            try:
                candidate.chmod(candidate.stat().st_mode | 0o111)
            except OSError:
                pass
            return str(candidate)
    return shutil.which(name)


def require_ffmpeg() -> None:
    missing = [name for name in ("ffmpeg", "ffprobe") if not _tool(name)]
    if missing:
        raise RuntimeError(
            "أدوات الوسائط غير موجودة: " + ", ".join(missing) +
            ". يجب تضمين نسخ Android ARM64 داخل مجلد bin في التطبيق؛ "
            "إعداد Buildozer وحده لا يثبتها. لم يتم إرسال أي طلب مدفوع.")


def is_valid_clip(path: Path, seconds: float, tolerance: float = 0.25) -> bool:
    """True if the file fully decodes and its duration matches."""
    if not path.exists() or path.stat().st_size == 0:
        return False
    probe = subprocess.run(
        [_tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
         "format=duration", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    try:
        duration = float(probe.stdout.strip())
    except ValueError:
        return False
    decode = subprocess.run([_tool("ffmpeg"), "-v", "error", "-i", str(path), "-f", "null", "-"],
                            capture_output=True, text=True)
    return decode.returncode == 0 and abs(duration - seconds) <= tolerance


def _stream_signature(path: Path) -> tuple:
    """Read stream layout so concat-copy never silently mixes incompatible clips."""
    result = subprocess.run(
        [_tool("ffprobe"), "-v", "error", "-show_entries",
         "stream=codec_type,codec_name,width,height,pix_fmt,sample_rate,channels,channel_layout",
         "-of", "json", str(path)], capture_output=True, text=True, check=True)
    streams = json.loads(result.stdout).get("streams", [])
    if not streams or not any(item.get("codec_type") == "video" for item in streams):
        raise RuntimeError(f"لا يحتوي المقطع على مسار فيديو صالح: {path.name}")
    fields = ("codec_type", "codec_name", "width", "height", "pix_fmt",
              "sample_rate", "channels", "channel_layout")
    return tuple(tuple(stream.get(key) for key in fields) for stream in streams)


def concat(clips: list[Path], output: Path) -> None:
    """Join compatible MP4 clips without requiring a GPL H.264 encoder on Android."""
    if not clips:
        raise ValueError("لا توجد مقاطع لدمجها.")
    signatures = [_stream_signature(clip) for clip in clips]
    if any(signature != signatures[0] for signature in signatures[1:]):
        raise RuntimeError(
            "تعذر دمج المقاطع دون إعادة ترميز: خصائص الصوت/الفيديو مختلفة بينها. "
            "لم يتم حذف المقاطع الأصلية؛ يلزم مسار تحويل متوافق مع هذه الصيغ.")
    listing = output.parent / "ffmpeg_concat.txt"
    def quote(path: Path) -> str:
        # ffconcat escaping: a single quote is represented by close/escape/reopen.
        return path.name.replace("'", "'\\''")
    listing.write_text("".join(f"file '{quote(c)}'\n" for c in clips), encoding="utf-8")
    partial = output.with_name(output.stem + ".part.mp4")
    subprocess.run(
        [_tool("ffmpeg"), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", listing.name,
         "-map", "0", "-c", "copy", "-movflags", "+faststart", partial.name],
        cwd=output.parent, check=True)
    partial.replace(output)
