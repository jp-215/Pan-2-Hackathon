"""ffmpeg resolution for every module that touches video.

Prefers a system ffmpeg on PATH (e.g. `brew install ffmpeg`, or the Docker
image's apt package); otherwise falls back to the static binary bundled by the
imageio-ffmpeg wheel, so frame sampling, the monitor, chaining and the mock
renderer work on a fresh machine with nothing but `uv sync`.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def duration_s(video: Path) -> float:
    """Container duration in seconds (parsed from ffmpeg's banner: no ffprobe needed)."""
    proc = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(video)],
                          capture_output=True, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
    if not m:
        raise RuntimeError(f"could not read duration of {video}")
    h, mnt, s = m.groups()
    return int(h) * 3600 + int(mnt) * 60 + float(s)
