# diagnostics.py - bundle diagnostics into one zip file to send to support (contains no API keys, user text or audio)
"""`xuat(data_dir, out_zip)`: app logs (credentials redacted), machine/version info, list of models/caches (name + size), and settings with
sensitive values redacted."""
from __future__ import annotations

import json
import os
import platform
import re
import sys
import time
import zipfile

from ._tep import ghi_nguyen_tu

_SECRET = re.compile(r"key|token|secret|cookie|password|passwd|auth|credential", re.I)
# an optional scheme, then a quoted value (also from repr(bytes), escaped JSON, or cut off at the end of the line) or a bare word
_VALUE = r"""(?:(?:bearer|basic|digest|token)\s+)?(?:b?(?P<q>\\*["'])(?:(?!(?<!\\)(?P=q))[^\n])*(?:(?P=q)|$)|[^\s"',;&]+)"""
_SECRET_TEXT = [(re.compile(p, re.I | re.M), r) for p, r in (
    # headers: everything up to the end of the line
    (r"""((?:cookie|authorization)[\w-]{0,40}\\{0,9}["']?\s{0,5}[:=]).*""", r"\1 ***"),
    # name=value and "name": "value"; not KeyError, tokenizer, keyboard, author
    (r"""((?:key|token|secret|password|passwd|auth(?!or)|credential)(?!error|izer|board)[\w-]{0,40}\\{0,9}["']?\s{0,5}[:=]\s{0,5})"""
     + _VALUE, r"\1***"),
    (r"\b(bearer\s+)" + _VALUE, r"\1***"),
    (r"(://[^/\s:@]{0,200}:)[^/\s@]{1,200}@", r"\1***@"),
    (r"\b(?:sk-|hf_|gh[pousr]_|AIza)[\w-]{10,}", "***"),
)]


def che_van_ban(text: str) -> str:
    """Replace credentials in free text (log lines, URLs) with '***'."""
    for pat, thay in _SECRET_TEXT:
        text = pat.sub(thay, text)
    return text


def che_bi_mat(obj):
    """Recursively replace every value whose key name looks sensitive, and credentials inside other strings, with '***'."""
    if isinstance(obj, dict):
        return {k: ("***" if _SECRET.search(str(k)) and v not in (None, "", False) else che_bi_mat(v)) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [che_bi_mat(v) for v in obj]
    if isinstance(obj, str):
        return che_van_ban(obj)
    return obj


def _tree(root: str, max_depth: int = 3) -> list[str]:
    out = []
    base = root.rstrip("\\/").count(os.sep)
    for d, dirs, files in os.walk(root):
        depth = d.count(os.sep) - base
        if depth >= max_depth:
            dirs[:] = []
        rel = os.path.relpath(d, root)
        for f in files:
            p = os.path.join(d, f)
            try:
                sz = os.path.getsize(p)
            except OSError:
                sz = -1
            out.append(f"{os.path.join(rel, f) if rel != '.' else f}\t{sz}")
        if len(out) > 2000:
            out.append("... (cắt bớt)")
            break
    return out


def thong_tin_may(app_version: str = "") -> dict:
    info = {
        "thoi_diem": time.strftime("%Y-%m-%d %H:%M:%S"),
        "python": sys.version.split()[0],
        "frozen": bool(getattr(sys, "frozen", False)),
        "he_dieu_hanh": platform.platform(),
    }
    if app_version:
        info["phien_ban_app"] = app_version
    try:
        from . import hwprofile
        hw = hwprofile.detect()
        info["phan_cung"] = {"cpu_cores": hw.cpu_cores, "cpu_threads": hw.cpu_threads, "ram_gb": hw.ram_gb,
                             "gpu": hw.gpu_name, "vram_mb": hw.vram_mb, "cuda_ready": hw.cuda_ready}
        info["goi_y"] = hwprofile.recommend(hw).ghi_chu
    except Exception as e:
        info["phan_cung"] = f"lỗi: {e}"
    for mod in ("faster_whisper", "ctranslate2", "edge_tts", "piper", "PySide6", "onnxruntime", "av"):
        try:
            m = __import__(mod)
            info.setdefault("thu_vien", {})[mod] = getattr(m, "__version__", "?")
        except Exception:
            info.setdefault("thu_vien", {})[mod] = "không có"
    return info


def xuat(data_dir: str, out_zip: str, settings: dict | None = None, app_version: str = "") -> str:
    """Create out_zip and return its path. Never raises because of a single bad entry."""
    os.makedirs(os.path.dirname(os.path.abspath(out_zip)), exist_ok=True)
    with ghi_nguyen_tu(out_zip) as tmp, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("may.json", json.dumps(thong_tin_may(app_version), ensure_ascii=False, indent=2))
        if settings is None:
            try:
                with open(os.path.join(data_dir, "settings.json"), encoding="utf-8-sig") as f:
                    settings = json.load(f)
            except (OSError, ValueError):
                settings = {}
        z.writestr("thiet_lap.json", json.dumps(che_bi_mat(settings), ensure_ascii=False, indent=2, default=lambda o: che_van_ban(str(o))))
        logs = os.path.join(data_dir, "logs")
        if os.path.isdir(logs):
            for f in sorted(os.listdir(logs)):
                p = os.path.join(logs, f)
                if os.path.isfile(p) and os.path.getsize(p) < 5_000_000:
                    try:
                        with open(p, encoding="utf-8", errors="surrogateescape", newline="") as fh:
                            z.writestr(f"logs/{f}", che_van_ban(fh.read()).encode("utf-8", "surrogateescape"))
                    except OSError:
                        pass
        for sub in ("whisper_models", "piper_models", "cuda", "tts_cache", "tts_out"):
            d = os.path.join(data_dir, sub)
            if os.path.isdir(d):
                z.writestr(f"danh_sach/{sub}.txt", "\n".join(_tree(d)))
    return out_zip
