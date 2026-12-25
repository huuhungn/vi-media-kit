# __main__.py - command line: convert, repair and shift a subtitle file
"""`python -m vimediakit in.srt out.vtt [--shift SECONDS]`. The output is always UTF-8; the format follows its extension."""
from __future__ import annotations

import argparse
import os
import sys

from . import subtitles
from .errors import thong_bao


def main(argv: list[str] | None = None) -> int:
    for f in (sys.stdout, sys.stderr):  # a Windows console with a legacy code page cannot print every Vietnamese letter
        if hasattr(f, "reconfigure"):
            f.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(prog="vimediakit", description="Chuyển đổi phụ đề giữa .srt, .vtt và .txt; tự nhận mã hoá, ghi ra UTF-8.")
    ap.add_argument("vao", help="file phụ đề nguồn (.srt hoặc .vtt)")
    ap.add_argument("ra", help="file đích (.srt, .vtt hoặc .txt)")
    ap.add_argument("--shift", type=float, default=0.0, metavar="GIAY", help="dời mọi mốc thời gian, ví dụ 1.5 hoặc -0.8")
    a = ap.parse_args(argv)
    if not abs(a.shift) <= 360_000:  # also false for nan
        ap.error("--shift phải là số giây, tối đa 360000 (100 giờ)")
    if os.path.splitext(a.ra)[1].lower().lstrip(".") not in subtitles.FORMATS:
        ap.error("file đích phải có đuôi .srt, .vtt hoặc .txt")
    try:
        if os.path.exists(a.ra) and os.path.samefile(a.vao, a.ra):  # not everything survives a conversion: keep the original
            ap.error("file đích phải khác file nguồn")
        cues = subtitles.doc(a.vao)
        if not cues:
            print(f"Không đọc được câu phụ đề nào trong {a.vao}. Kiểm tra lại file nguồn.", file=sys.stderr)
            return 1
        subtitles.ghi(subtitles.doi_moc(cues, a.shift), a.ra)
    except OSError as e:
        print(thong_bao(e), file=sys.stderr)
        return 1
    print(f"Đã ghi {len(cues)} câu vào {a.ra}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
