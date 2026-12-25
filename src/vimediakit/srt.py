# srt.py - read/write SRT subtitles (newly written, standalone)
"""Cue = one subtitle cue. `parse_srt` tolerates CRLF, missing sequence numbers, missing blank
lines between cues, and '.' instead of ',' in timestamps."""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Cue:
    idx: int
    start: float
    end: float
    text: str = ""
    dich: str = ""
    meta: dict = field(default_factory=dict)


_TS = re.compile(r"(-)?(?:(\d{1,6}):)?(\d{1,2}):(\d{1,2})(?:[.,:](\d+))?")
# in a timing line a time needs hours or a fraction, so that dialogue such as "10:30 --> 11:45" stays text
_TS_SRC = r"-?(?:\d{1,6}:\d{1,2}:\d{1,2}(?:[.,]\d+|:\d{3})?|\d{1,2}:\d{1,2}[.,]\d+)"
_TIMING = re.compile(rf"(?<!\S)({_TS_SRC})\s*-->\s*({_TS_SRC})(?!\S)")
_VTT_TAG = re.compile(r"</?(?:v|c|lang|ruby|rt)(?:[.\s][^<>]*)?>|<\d+:[\d:.]+>")


def fmt_time(sec: float) -> str:
    """Seconds → 'HH:MM:SS,mmm' (rounded to the millisecond, never negative)."""
    ms = max(0, round(float(sec) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def parse_time(text: str) -> float:
    """'[-][H:]MM:SS[,fraction]' → seconds (digits after the millisecond are dropped)."""
    m = _TS.fullmatch(text.strip())
    if not m:
        raise ValueError(f"Mốc thời gian không hợp lệ: {text!r}")
    sign, h, mi, s, frac = m.groups()
    sec = int(h or 0) * 3600 + int(mi) * 60 + int(s) + int((frac or "0")[:3].ljust(3, "0")) / 1000
    return -sec if sign else sec


def tach_dong(raw: str) -> list[str]:
    """Split into lines, accepting LF, CRLF, CR and the doubled CRCRLF that some tools write."""
    return re.sub(r"(?<!\r)\r+\n|\r", "\n", raw).split("\n")


def la_dong_moc(line: str, trong_loi: bool = False) -> re.Match | None:
    """The match for a 'start --> end' timing line, otherwise None. Between cues the line may start with a label ("#1", "Cue 1:");
    within the text of a cue (`trong_loi`) only a number may come first, because anything else is dialogue."""
    m = _TIMING.search(line) if "-->" in line else None
    if m and trong_loi and (dau := line[:m.start()].strip()) and not dau.isdecimal():
        return None
    return m


def bo_dong_trong(text: str | None) -> str:
    """Cue text without blank lines: a blank line ends the cue in both SRT and WebVTT, so the rest would be lost."""
    return "\n".join(x for x in tach_dong((text or "").strip()) if x.strip())


def bo_the_vtt(c: Cue) -> str:
    """Cue text without the tags only WebVTT has (voice, class, language, ruby, inline timestamps); <i>, <b>, <u> stay.
    Cues that were not read from a .vtt file are returned as they are: there '<c>' is something the user typed."""
    return _VTT_TAG.sub("", c.text or "") if c.meta.get("nguon") == "vtt" else c.text or ""


def parse_srt(raw: str) -> list[Cue]:
    raw = raw.lstrip("\ufeff")
    la_vtt = raw.lstrip().upper().startswith("WEBVTT")
    cues: list[Cue] = []
    blocks: list[list[str]] = []  # text lines of each cue
    text: list[str] | None = None  # the block still open; None after the blank line that ends it
    truoc = ""  # previous line
    so_dau = False  # the previous non-blank line is a number outside the text of any cue
    co_so = False  # the first cue has a sequence number, so the others should have one too
    tre = False  # the text of the last cue only came after a blank line
    for line in tach_dong(raw):
        line = line.strip()
        m = la_dong_moc(line, trong_loi=text is not None and bool(text or truoc))
        if m:
            co_so = co_so or (not cues and so_dau)
            # the number of this cue was taken for text of the previous one, for lack of a proper blank line
            if co_so and not so_dau and blocks and blocks[-1] and blocks[-1][-1].isdecimal() and (text or tre):
                blocks[-1].pop()
            start, end = max(0.0, parse_time(m.group(1))), parse_time(m.group(2))
            cues.append(Cue(len(cues) + 1, start, max(start, end)))
            text = []
            blocks.append(text)
            tre = so_dau = False
        elif not line:
            if text or la_vtt:  # in .srt a blank line right after the timing line does not end the cue
                text = None
        elif text is not None:
            tre = tre or (not text and not truoc)
            text.append(line)
            so_dau = False
        else:
            so_dau = line.isdecimal()
            tre = False
        truoc = line
    for c, lines in zip(cues, blocks, strict=True):
        c.text = "\n".join(lines)
    return cues


def to_srt(cues: list[Cue]) -> str:
    out = []
    for i, c in enumerate(cues, 1):
        out.append(f"{i}\n{fmt_time(c.start)} --> {fmt_time(c.end)}\n{bo_dong_trong(bo_the_vtt(c))}\n")
    return "\n".join(out)
