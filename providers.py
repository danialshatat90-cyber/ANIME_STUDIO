"""Local media-provider boundary. Demo generation requires only FFmpeg."""
from __future__ import annotations

import subprocess
from pathlib import Path


def generate_clip(prompt: str, seconds: float, out_path: Path, demo: bool = False) -> None:
    if not demo:
        raise RuntimeError(
            "محرك الفيديو المحلي لم يُربط بعد. هذه النسخة لا تستدعي خدمات سحابية. "
            "سنضيف موصل ComfyUI المحلي في مرحلة محرك التحريك."
        )

    colors = ["navy", "maroon", "darkgreen", "purple"]
    color = colors[sum(map(ord, prompt)) % len(colors)]
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
         f"color=c={color}:s=1280x720:d={seconds}:r=24", "-an", "-pix_fmt", "yuv420p",
         str(out_path)],
        check=True,
    )
