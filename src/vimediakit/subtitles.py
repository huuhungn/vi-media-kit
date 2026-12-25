# subtitles.py - export/read/edit subtitles: srt, vtt, txt; merge/split cues; read text files with the right encoding
"""Pure-Python part (no Qt) shared by the GUI and the tests. Cue/parse/write for SRT live in srt.py."""
from __future__ import annotations

import html
import os
import re
import unicodedata
from dataclasses import replace

from ._tep import ghi_nguyen_tu
from .srt import Cue, bo_dong_trong, bo_the_vtt, fmt_time, la_dong_moc, parse_srt, tach_dong, to_srt

FORMATS = ("srt", "vtt", "txt")


_CHU_VIET = set("aăâeêioôơuưyđ")
_DAU_THANH = str.maketrans("", "", "\u0300\u0301\u0303\u0309\u0323")


def _la_chu_viet(ch: str) -> bool:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", ch.lower()).translate(_DAU_THANH)) in _CHU_VIET


def doc_van_ban(path: str, chac_chan: bool = False) -> str:
    """Read a text file, trying in turn utf-16 (with or without a BOM), utf-8-sig, cp1258 (Windows Vietnamese), cp1252, latin-1.
    A UTF-8 file with a few damaged bytes is still read as UTF-8 (U+FFFD marks the damage).
    Any bytes are valid in the 8-bit encodings, so a Chinese or Russian file gives garbage there. With `chac_chan`, text from them
    that has letters outside the Vietnamese alphabet raises UnicodeError instead (a file of
    only a few characters can still be mistaken for Vietnamese)."""
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw[:len(raw) // 2 * 2].decode("utf-16", "replace")  # a truncated file may end in half a character
    be, le = raw[::2].count(0), raw[1::2].count(0)
    if max(be, le) * 5 > len(raw) and min(be, le) * 10 < max(be, le):  # Latin text in UTF-16: every other byte is zero
        try:
            return raw.decode("utf-16-le" if le > be else "utf-16-be")
        except UnicodeDecodeError:
            pass
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        utf8 = raw.decode("utf-8-sig", "replace")
    if sum(ch > "\x7f" for ch in utf8) > 2 * utf8.count("\ufffd"):  # legacy 8-bit text almost never forms valid multi-byte sequences
        return utf8
    for enc in ("cp1258", "cp1252"):
        try:
            text = unicodedata.normalize("NFC", raw.decode(enc))  # cp1258 stores tone marks as separate characters
        except UnicodeDecodeError:
            continue
        if chac_chan and not all(_la_chu_viet(ch) for ch in text if ch > "\x7f" and (ch.isalpha() or unicodedata.combining(ch))):
            break
        return text
    if chac_chan:
        raise UnicodeError(f"không nhận ra mã hoá của {os.path.basename(path)}")
    return raw.decode("latin-1")


def _la_moc(line: str) -> bool:
    """A timing line, including one whose times are too damaged to parse."""
    return bool(la_dong_moc(line) or re.match(r"[\d\s:.,]*-->[\d\s:.,]*$", line))


def srt_thanh_van_ban(raw: str, is_srt: bool = True) -> str:
    """Extract the text from .srt content (dropping sequence numbers + timestamps); anything that is not srt is returned unchanged."""
    if not (is_srt or "-->" in raw):
        return raw
    out: list[list[str]] = [[]]
    sau = ""  # next non-blank line
    for x in reversed(tach_dong(raw.lstrip("\ufeff"))):
        if not x.strip():
            out.append([])
            continue
        if not _la_moc(x) and not (x.strip().isdecimal() and _la_moc(sau)):
            out[-1].append(x)
        sau = x
    return "\n".join(" ".join(reversed(b)) for b in reversed(out) if b)


def _vtt_time(sec: float) -> str:
    return fmt_time(sec).replace(",", ".")


def _vtt_text(text: str) -> str:
    # SRT markup WebVTT does not have: <font>, <br>, upper-case tags
    text = re.sub(r"</?font(?:\s[^<>]*)?>", "", text or "", flags=re.I)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</?[BIU]>", lambda m: m[0].lower(), text)
    text = bo_dong_trong(text).replace("&", "&amp;").replace("-->", "--&gt;")
    return re.sub(r"<(?!/?(?:b|i|u|v|c|lang|ruby|rt)(?:[.\s][^<>]*)?>|\d+:[\d:.]+>)", "&lt;", text)


def to_vtt(cues: list[Cue]) -> str:
    out = ["WEBVTT", ""]
    for c in cues:
        out.append(f"{_vtt_time(c.start)} --> {_vtt_time(c.end)}")
        out.append(_vtt_text(c.text))
        out.append("")
    return "\n".join(out)


def to_txt(cues: list[Cue]) -> str:
    lines = (bo_the_vtt(c).strip() for c in cues)
    return "\n".join(x for x in lines if x) + "\n"


def render(cues: list[Cue], fmt: str) -> str:
    fmt = fmt.lower().lstrip(".")
    if fmt == "srt":
        return to_srt(cues)
    if fmt == "vtt":
        return to_vtt(cues)
    if fmt == "txt":
        return to_txt(cues)
    raise ValueError(f"Định dạng phụ đề không hỗ trợ: {fmt}")


def ghi(cues: list[Cue], path: str, fmt: str | None = None) -> str:
    """Atomic write (tmp → replace). fmt defaults to the file extension. Returns path."""
    fmt = fmt or os.path.splitext(path)[1]
    data = render(cues, fmt)
    with ghi_nguyen_tu(path) as tmp, open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(data)
    return path


def doc(path: str) -> list[Cue]:
    """Read .srt/.vtt into cues. Cues from a .vtt file carry meta["nguon"] = "vtt"."""
    raw = doc_van_ban(path)
    cues = parse_srt(raw)
    if raw.lstrip("\ufeff \t\r\n").upper().startswith("WEBVTT"):
        for c in cues:
            c.text = html.unescape(c.text)
            c.meta["nguon"] = "vtt"
    return cues


def danh_so(cues: list[Cue]) -> list[Cue]:
    for i, c in enumerate(cues, 1):
        c.idx = i
    return cues


def doi_moc(cues: list[Cue], giay: float) -> list[Cue]:
    """New cues with every time moved by `giay` seconds (negative = earlier). Times never go below zero, so a cue moved entirely
    before the start keeps its text with length zero."""
    return [replace(c, start=max(0.0, c.start + giay), end=max(0.0, c.end + giay), meta=dict(c.meta)) for c in cues]


def gop_cau(cues: list[Cue], i: int) -> list[Cue]:
    """Merge cue i with cue i+1 (keeping the time span from the start of i to the end of i+1)."""
    if not 0 <= i < len(cues) - 1:
        raise IndexError("Không có câu kế tiếp để gộp")
    a, b = cues[i], cues[i + 1]
    m = Cue(idx=a.idx, start=a.start, end=max(a.end, b.end), text=f"{(a.text or '').strip()} {(b.text or '').strip()}".strip(),
            dich=f"{(a.dich or '').strip()} {(b.dich or '').strip()}".strip(), meta=dict(a.meta))
    return danh_so(cues[:i] + [m] + cues[i + 2:])


def tach_cau(cues: list[Cue], i: int, vi_tri: int) -> list[Cue]:
    """Split cue i at character position `vi_tri`; the time is divided in proportion to the number of characters.
    The translation (`dich`) stays whole on the first half, because there is no matching position to split it at."""
    c = cues[i]
    text = c.text or ""
    left, right = text[:vi_tri].strip(), text[vi_tri:].strip()
    if not left or not right:
        raise ValueError("Vị trí tách phải nằm giữa câu")
    ratio = len(left) / max(1, len(left) + len(right))
    mid = c.start + (c.end - c.start) * ratio
    a = Cue(idx=c.idx, start=c.start, end=mid, text=left, dich=c.dich, meta=dict(c.meta))
    b = Cue(idx=c.idx + 1, start=mid, end=c.end, text=right, meta=dict(c.meta))
    return danh_so(cues[:i] + [a, b] + cues[i + 1:])


def ap_van_ban_da_sua(cues: list[Cue], van_ban: str) -> tuple[list[Cue], bool]:
    """Apply user-edited text (one cue per line) to the cues. Only applied when the number of lines matches the number of cues
    that have text; returns (cues, da_ap)."""
    lines = [x.strip() for x in van_ban.split("\n")]
    idx = [k for k, c in enumerate(cues) if (c.text or "").strip()]
    lines = [x for x in lines if x]
    if len(lines) != len(idx):
        return cues, False
    out = [Cue(idx=c.idx, start=c.start, end=c.end, text=c.text, dich=c.dich, meta=dict(c.meta)) for c in cues]
    for k, line in zip(idx, lines, strict=True):
        out[k].text = line
    return out, True


def tim_trong_lich_su(muc: list[dict], truy_van: str, truong: tuple[str, ...] = ("ten", "text", "file", "ghi_chu")) -> list[dict]:
    """Case- and diacritic-insensitive search over a list of history entries (dicts)."""
    def bo_dau(s: str) -> str:
        s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
        return "".join(ch for ch in s if unicodedata.category(ch) != "Mn").lower()
    q = bo_dau(truy_van).split()
    if not q:
        return list(muc)
    out = []
    for m in muc:
        hay = bo_dau(" ".join(str(m.get(k, "")) for k in truong))
        if all(t in hay for t in q):
            out.append(m)
    return out
