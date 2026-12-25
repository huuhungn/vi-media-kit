# dubbing.py - minimal dubbing: .srt subtitles → each cue read aloud by TTS → placed at the exact timestamps → one audio file
"""EXPERIMENTAL.

How it works: each cue is spoken with `synth(text) -> file path`; a clip longer than its time slot is sped up (atempo, at
most MAX_SPEEDUP) — if it is still too long it overflows (the next cue is pushed back, never overlapped). The result is
a mono 24 kHz WAV (or mp3/m4a depending on the target file extension, encoded with ffmpeg).

Pure Python + ffmpeg via procutil; `synth` is injected so tests need no network.
"""
from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Callable

import numpy as np
import soundfile as sf

from . import procutil
from ._tep import ghi_nguyen_tu
from .srt import Cue

SR = 24000
MAX_SPEEDUP = 1.6
MIN_CLIP_S = 0.05


class DubError(RuntimeError):
    """Dubbing error (the message is already in Vietnamese)."""


def _ff(ffmpeg: str, args: list[str], timeout: int = 600):
    r = procutil.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", *args], capture_output=True, timeout=timeout)
    if r.returncode != 0:
        tail = (r.stderr or b"").decode("utf-8", "replace").strip().splitlines()[-1:] or ["không rõ"]
        raise DubError(f"ffmpeg lỗi: {tail[0][:200]}")


def _atempo_chain(factor: float) -> str:
    """atempo only accepts 0.5–2.0 per stage."""
    parts = []
    f = factor
    while f > 2.0:
        parts.append("atempo=2.0")
        f /= 2.0
    parts.append(f"atempo={f:.4f}")
    return ",".join(parts)


def _load_clip(ffmpeg: str, src: str, work: str, tag: str, speed: float = 1.0) -> np.ndarray:
    wav = os.path.join(work, f"{tag}.wav")
    af = ["-af", _atempo_chain(speed)] if speed > 1.001 else []
    _ff(ffmpeg, ["-i", src, *af, "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", wav])
    data, sr = sf.read(wav, dtype="float32", always_2d=False)
    if sr != SR:
        raise DubError("Sai tần số lấy mẫu sau chuyển đổi")
    return data if data.ndim == 1 else data.mean(axis=1)


def _clip_hong(ffmpeg: str, src: str) -> bool:
    """Whether the clip itself cannot be decoded. False when only writing the result failed (full disk...)."""
    try:
        _ff(ffmpeg, ["-i", src, "-f", "null", "-"])
    except Exception:
        return True
    return False


def lap_thoi_gian(cues: list[Cue], clip_lens: list[float]) -> list[tuple[float, float]]:
    """From the clip lengths (speed-up already applied) → [(actual start, actual end)]; two clips are never allowed to overlap."""
    out = []
    cur = 0.0
    for c, ln in zip(cues, clip_lens, strict=True):
        st = max(c.start, cur)
        out.append((st, st + ln))
        cur = st + ln
    return out


def dub_cues(cues: list[Cue], synth: Callable[[str], str], ffmpeg: str, out_path: str,
             on_progress: Callable[[int, str], None] | None = None,
             should_cancel: Callable[[], bool] | None = None,
             on_log: Callable[[str], None] | None = None, total_dur: float | None = None) -> dict:
    """Return statistics: {'cues', 'doc', 'tang_toc', 'tran', 'dai_giay', 'bo_qua'}."""
    prog = on_progress or (lambda p, s: None)
    log = on_log or (lambda m: None)
    cancel = should_cancel or (lambda: False)
    items = sorted((c for c in cues if (c.text or "").strip()), key=lambda c: c.start)
    if not items:
        raise DubError("Không có câu nào có chữ để đọc.")
    ffmpeg = procutil.tim_ffmpeg(ffmpeg)
    if not ffmpeg:
        raise DubError("Không tìm thấy ffmpeg.")
    work = tempfile.mkdtemp(prefix="dub_")
    try:
        clips: list[np.ndarray] = []
        stats = {"cues": len(items), "doc": 0, "tang_toc": 0, "tran": 0, "bo_qua": 0}
        n = len(items)
        loi: Exception | None = None
        for i, c in enumerate(items):
            if cancel():
                raise DubError("Đã huỷ lồng tiếng.")
            prog(5 + int(80 * i / n), f"Đọc câu {i + 1}/{n}")
            try:
                src = synth(c.text.strip())
            except DubError:
                raise
            except Exception as e:
                loi = e
            else:
                try:
                    y = _load_clip(ffmpeg, src, work, f"c{i}")
                    loi = None if len(y) else DubError("TTS trả về âm thanh rỗng")
                except Exception as e:  # skip an empty or damaged file from the TTS; anything else would hit the other cues too
                    if not _clip_hong(ffmpeg, src):
                        raise
                    loi = e
            if loi:
                log(f"   ⚠ bỏ qua câu {i + 1}: {loi}")
                stats["bo_qua"] += 1
                clips.append(np.zeros(0, dtype="float32"))
                continue
            slot = max(MIN_CLIP_S, c.end - c.start)
            ln = len(y) / SR
            if ln > slot * 1.02:
                need = min(MAX_SPEEDUP, ln / slot)
                if need > 1.02:
                    y = _load_clip(ffmpeg, src, work, f"c{i}s", speed=need)
                    stats["tang_toc"] += 1
            stats["doc"] += 1
            clips.append(y)
        if not stats["doc"]:
            raise DubError(f"Không đọc được câu nào: {str(loi)[:200]}")
        prog(88, "Ghép theo mốc thời gian")
        spans = lap_thoi_gian(items, [len(y) / SR for y in clips])
        stats["tran"] = sum(1 for (st, _e), c in zip(spans, items, strict=True) if st > c.start + 0.25)
        end = max((e for _s, e in spans), default=0.0)
        if total_dur:
            end = max(end, total_dur)
        buf = np.zeros(int(end * SR) + SR // 2, dtype="float32")
        for (st, _e), y in zip(spans, clips, strict=True):
            a = int(st * SR)
            buf[a:a + len(y)] += y[:max(0, len(buf) - a)]
        np.clip(buf, -1.0, 1.0, out=buf)
        stats["dai_giay"] = round(len(buf) / SR, 2)
        ext = os.path.splitext(out_path)[1].lower()
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        with ghi_nguyen_tu(out_path, ".tmp" + ext) as tmp:
            if ext == ".wav":
                sf.write(tmp, buf, SR, subtype="PCM_16")
            else:
                wav = os.path.join(work, "mix.wav")
                sf.write(wav, buf, SR, subtype="PCM_16")
                _ff(ffmpeg, ["-i", wav, "-b:a", "128k", tmp])
        prog(100, "Xong")
        return stats
    finally:
        shutil.rmtree(work, ignore_errors=True)
