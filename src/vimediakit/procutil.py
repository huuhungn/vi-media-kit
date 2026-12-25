# procutil.py - run child processes without flashing a console window (windowed exe builds on Windows)
"""Use in place of `subprocess.run/Popen` for ffmpeg, nvidia-smi...: adds CREATE_NO_WINDOW on Windows."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


def tim_ffmpeg(ffmpeg: str) -> str | None:
    """Absolute path of ffmpeg, given a path or a bare name to look up on PATH; None if there is no such program.
    A bare name is never taken from the current directory, where a downloaded file could pose as ffmpeg."""
    if not ffmpeg:
        return None
    if os.path.dirname(ffmpeg):
        return os.path.abspath(ffmpeg) if os.path.isfile(ffmpeg) else None
    names = [ffmpeg]
    if sys.platform == "win32" and not os.path.splitext(ffmpeg)[1]:  # which() adds no extension to a full path before Python 3.12
        names = [ffmpeg + ext for ext in os.environ.get("PATHEXT", ".EXE").split(os.pathsep) if ext]
    for d in os.environ.get("PATH", "").split(os.pathsep):
        for name in names:
            if os.path.isabs(d) and (p := shutil.which(os.path.join(d, name))):
                return p
    return None


def run(cmd, **kw):
    if _FLAGS:
        kw.setdefault("creationflags", _FLAGS)
    return subprocess.run(cmd, **kw)


def popen(cmd, **kw):
    if _FLAGS:
        kw.setdefault("creationflags", _FLAGS)
    return subprocess.Popen(cmd, **kw)
