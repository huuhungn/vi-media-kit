# procutil.py - run child processes without flashing a console window (windowed exe builds on Windows)
"""Use in place of `subprocess.run/Popen` for ffmpeg, nvidia-smi...: adds CREATE_NO_WINDOW on Windows."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


def tim_ffmpeg(ffmpeg: str) -> str | None:
    """Absolute path of ffmpeg, given a path or a bare name to look up on PATH; None if there is no such program."""
    p = ffmpeg if ffmpeg and os.path.isfile(ffmpeg) else shutil.which(ffmpeg or "")
    return os.path.abspath(p) if p else None


def run(cmd, **kw):
    if _FLAGS:
        kw.setdefault("creationflags", _FLAGS)
    return subprocess.run(cmd, **kw)


def popen(cmd, **kw):
    if _FLAGS:
        kw.setdefault("creationflags", _FLAGS)
    return subprocess.Popen(cmd, **kw)
