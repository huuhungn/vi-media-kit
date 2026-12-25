# render_min.py - minimal video export: burn subtitles into the picture (hard-sub) and/or replace the audio track
"""EXPERIMENTAL.

ffmpeg runs with its cwd set to a temporary directory holding an ASCII-named subtitle file, to avoid escaping problems with `\\`, `:`
and Vietnamese diacritics in the `subtitles=` filter. Progress comes from `-progress pipe:1`; cancellable (stops ffmpeg).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable

from . import procutil
from ._tep import ghi_nguyen_tu
from .srt import tach_dong
from .subtitles import doc_van_ban

STYLE = "FontName=Arial,FontSize=22,PrimaryColour=&H00FFFFFF&,OutlineColour=&H00000000&,BorderStyle=1,Outline=2,Shadow=0,MarginV=28"

_CHAN = "pad=ceil(iw/2)*2:ceil(ih/2)*2"  # libx264 with yuv420p refuses odd sizes: add one row/column


class RenderError(RuntimeError):
    """Video export error (the message is already in Vietnamese)."""


def duration_of(ffmpeg: str, media: str) -> float:
    r = procutil.run([ffmpeg, "-hide_banner", "-i", media], capture_output=True, timeout=60)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", (r.stderr or b"").decode("utf-8", "replace"))
    if not m:
        return 0.0
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def build_cmd(ffmpeg: str, video: str, sub_name: str | None, audio: str | None, out: str, crf: int = 20) -> list[str]:
    # with new audio, apad + -shortest make the output exactly as long as the video
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-progress", "pipe:1", "-nostats", "-i", video]
    if audio:
        cmd += ["-i", audio]
    if sub_name:
        cmd += ["-vf", f"subtitles={sub_name}:force_style='{STYLE}',{_CHAN}", "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
                "-pix_fmt", "yuv420p"]
    else:
        cmd += ["-c:v", "copy"]
    if audio:
        cmd += ["-map", "0:v:0", "-map", "1:a:0", "-af", "apad", "-c:a", "aac", "-b:a", "160k", "-shortest"]
    else:
        cmd += ["-map", "0:v:0", "-map", "0:a?", "-c:a", "copy"]
    return cmd + ["-movflags", "+faststart", out]


def render(ffmpeg: str, video: str, out_path: str, srt: str | None = None, audio: str | None = None,
           on_progress: Callable[[int, str], None] | None = None,
           should_cancel: Callable[[], bool] | None = None) -> str:
    """Burn subtitles into the video (srt) and/or replace the audio (audio). Writes to a temporary file, then renames it."""
    prog = on_progress or (lambda p, s: None)
    cancel = should_cancel or (lambda: False)
    if not (srt or audio):
        raise RenderError("Chưa chọn phụ đề hoặc âm thanh để ghép.")
    ffmpeg = procutil.tim_ffmpeg(ffmpeg)
    if not ffmpeg:
        raise RenderError("Không tìm thấy ffmpeg.")
    for p, ten in ((video, "video"), (srt, "phụ đề"), (audio, "âm thanh")):
        if p and not os.path.isfile(p):
            raise RenderError(f"Không tìm thấy file {ten}: {os.path.basename(p)}")
        if p and os.path.exists(out_path) and os.path.samefile(out_path, p):
            raise RenderError(f"File đích trùng file {ten} gốc.")
    total = duration_of(ffmpeg, video)
    work = tempfile.mkdtemp(prefix="render_")
    tmp_out = os.path.join(work, "out.mp4")
    try:
        sub_name = None
        if srt:
            sub_name = "sub.srt"
            try:
                text = doc_van_ban(srt, chac_chan=True)
            except UnicodeError as e:
                raise RenderError("Không nhận ra mã hoá của file phụ đề. Hãy lưu lại file dạng UTF-8 rồi thử lại.") from e
            with open(os.path.join(work, sub_name), "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(tach_dong(text)))  # ffmpeg only reads UTF-8 with plain line ends reliably
        cmd = build_cmd(ffmpeg, os.path.abspath(video), sub_name, os.path.abspath(audio) if audio else None, tmp_out)
        # stderr goes to a file: a pipe nobody reads fills up on a damaged video and blocks ffmpeg forever
        with open(os.path.join(work, "err.txt"), "w+", encoding="utf-8", errors="replace") as ferr:
            proc = procutil.popen(cmd, cwd=work, stdout=subprocess.PIPE, stderr=ferr, text=True, encoding="utf-8", errors="replace")
            assert proc.stdout is not None
            try:
                prog(1, "Đang xuất video")
                for line in proc.stdout:
                    if cancel():
                        raise RenderError("Đã huỷ xuất video.")
                    m = re.match(r"out_time_(?:ms|us)=(\d+)", line)
                    if m and total > 0:
                        sec = int(m.group(1)) / 1_000_000
                        prog(min(98, 1 + int(97 * sec / total)), f"Đang xuất video {int(sec)}/{int(total)} s")
                rc = proc.wait()
            finally:  # cancelled, or a callback raised: never leave ffmpeg running
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                proc.stdout.close()
            ferr.seek(0)
            err = ferr.read()
        if rc != 0 or not os.path.isfile(tmp_out) or os.path.getsize(tmp_out) == 0:
            last = [x for x in err.strip().splitlines() if x.strip()][-1:] or ["không rõ"]
            raise RenderError(f"ffmpeg không xuất được video: {last[0][:200]}")
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        with ghi_nguyen_tu(out_path, ".part") as part:
            shutil.move(tmp_out, part)
        prog(100, "Xong")
        return out_path
    finally:
        shutil.rmtree(work, ignore_errors=True)
