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
    # .exe only: file names passed to a .cmd or .bat wrapper would be interpreted by cmd.exe
    name = ffmpeg + ".exe" if sys.platform == "win32" and not ffmpeg.lower().endswith(".exe") else ffmpeg
    for d in os.environ.get("PATH", "").split(os.pathsep):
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
