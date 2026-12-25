"""Damaged, unusual and foreign subtitle files: nothing the user wrote may disappear silently."""
import time

import pytest

from vimediakit import subtitles as SUB
from vimediakit.srt import Cue, parse_srt, parse_time, to_srt

T1 = "00:00:01,000 --> 00:00:02,000"
T2 = "00:00:03,000 --> 00:00:04,000"


def _rows(raw):
    return [(c.start, c.end, c.text) for c in parse_srt(raw)]


def test_missing_blank_line_between_cues():
    want = [(1.0, 2.0, "A"), (3.0, 4.0, "B")]
    assert _rows(f"1\n{T1}\nA\n2\n{T2}\nB\n") == want
    assert _rows(f"{T1}\nA\n{T2}\nB\n") == want


def test_number_as_cue_text_is_kept():
    raw = f"1\n{T1}\n2026\n\n2\n{T2}\nB\n"
    assert _rows(raw) == [(1.0, 2.0, "2026"), (3.0, 4.0, "B")]
    assert SUB.srt_thanh_van_ban(raw) == "2026\nB"


def test_bom_directly_before_the_timing_line():
    assert _rows(f"\ufeff{T1}\nA") == [(1.0, 2.0, "A")]
    assert SUB.srt_thanh_van_ban(f"\ufeff{T1}\nA") == "A"


def test_doubled_carriage_returns():
    raw = f"1\r\r\n{T1}\r\r\nA\r\r\na\r\r\n\r\r\n2\r\r\n{T2}\r\r\nB\r\r\n"
    assert _rows(raw) == [(1.0, 2.0, "A\na"), (3.0, 4.0, "B")]
    assert SUB.srt_thanh_van_ban(raw) == "A a\nB"


def test_unusual_timestamps():
    assert _rows("1\n-00:00:01,000 --> 00:00:02,000\nA") == [(0.0, 2.0, "A")]
    assert _rows("1\n00:00:01.123456 --> 00:00:02.5\nA") == [(1.123, 2.5, "A")]
    assert _rows("100:00:00,000 --> 100:00:01,000\nA") == [(360000.0, 360001.0, "A")]
    assert _rows("00:00:05,000 --> 00:00:04,000\nA") == [(5.0, 5.0, "A")]
    assert parse_time("01:02.5") == 62.5
    assert _rows("9" * 5000 + ":00:00,000 --> 00:00:01,000\nA") == []


def test_arrow_inside_the_text_is_text():
    assert _rows(f"1\n{T1}\nHà Nội --> Huế\n") == [(1.0, 2.0, "Hà Nội --> Huế")]


def test_long_line_without_spaces_is_not_quadratic():
    t = time.perf_counter()
    assert parse_srt("a" * 60_000 + "-->") == []
    assert parse_srt("1" * 60_000 + "-->") == []
    assert parse_srt("\r" * 200_000) == []
    assert time.perf_counter() - t < 10


@pytest.mark.parametrize("fmt", ["srt", "vtt"])
def test_blank_line_inside_a_cue_survives_a_round_trip(tmp_path, fmt):
    p = SUB.ghi([Cue(1, 1, 2, "A\n\nB\r\nC"), Cue(2, 3, 4, "D")], str(tmp_path / f"a.{fmt}"))
    assert [c.text for c in SUB.doc(p)] == ["A\nB\nC", "D"]


def test_vtt_short_timestamps_ids_notes_and_settings(tmp_path):
    p = tmp_path / "a.vtt"
    p.write_bytes(b"\xef\xbb\xbfWEBVTT - title\r\nKind: captions\r\n\r\nNOTE hidden\r\n\r\nintro\r\n"
                  b"00:01.000 --> 01:02.000 align:start line:0\r\nx &amp; y &lt; z\r\n")
    assert [(c.start, c.end, c.text) for c in SUB.doc(str(p))] == [(1.0, 62.0, "x & y < z")]


def test_vtt_escapes_text_but_keeps_tags(tmp_path):
    text = "a < b & c --> d <i>e</i> <v An>f</v>"
    out = SUB.to_vtt([Cue(1, 1, 2, text)])
    assert out.splitlines()[3] == "a &lt; b &amp; c --&gt; d <i>e</i> <v An>f</v>"
    p = SUB.ghi([Cue(1, 1, 2, text)], str(tmp_path / "a.vtt"))
    assert SUB.doc(p)[0].text == text


def test_vtt_only_tags_do_not_reach_srt_and_txt(tmp_path):
    p = tmp_path / "a.vtt"
    p.write_text("WEBVTT\n\n00:01.000 --> 00:02.000\n<v An>Xin <00:00:01.500><c.vang>chào</c></v> <i>bạn</i>\n", encoding="utf-8")
    cues = SUB.doc(str(p))
    assert to_srt(cues).splitlines()[2] == "Xin chào <i>bạn</i>"
    assert SUB.to_txt(cues) == "Xin chào <i>bạn</i>\n"
    assert "<v An>Xin <00:00:01.500><c.vang>chào</c></v>" in SUB.to_vtt(cues)


def test_text_that_only_looks_like_a_tag_is_kept(tmp_path):
    text = "Chọn <1> hoặc <2>, in <c>"
    assert to_srt([Cue(1, 1, 2, text)]).splitlines()[2] == text
    assert SUB.to_txt([Cue(1, 1, 2, text)]) == text + "\n"
    assert SUB.to_vtt([Cue(1, 1, 2, '<font color="red">Thẻ</font> <div> <1>')]).splitlines()[3] == "Thẻ &lt;div> &lt;1>"
    p = SUB.ghi([Cue(1, 1, 2, "Thẻ <div>")], str(tmp_path / "a.vtt"))
    assert SUB.doc(p)[0].text == "Thẻ <div>"


def test_times_with_an_arrow_in_dialogue_are_text():
    text = "Tàu chạy 10:30 --> 11:45 nhé\n10:30 --> 11:45\nHết"
    assert _rows(f"1\n{T1}\n{text}") == [(1.0, 2.0, text)]


def test_number_in_a_file_without_sequence_numbers_is_text():
    assert _rows(f"{T1}\n2026\n{T2}\nB") == [(1.0, 2.0, "2026"), (3.0, 4.0, "B")]


def test_blank_line_after_every_line():
    raw = f"1\n\n{T1}\n\nA\n\n2\n\n{T2}\n\nB\n"
    assert _rows(raw) == [(1.0, 2.0, "A"), (3.0, 4.0, "B")]
    assert SUB.srt_thanh_van_ban(raw) == "A\nB"


def test_empty_cue_does_not_take_the_next_number():
    assert _rows(to_srt([Cue(1, 1, 2, ""), Cue(2, 3, 4, "B")])) == [(1.0, 2.0, ""), (3.0, 4.0, "B")]


def test_empty_cues_do_not_take_the_header_of_the_next_block(tmp_path):
    assert _rows(f"1\n{T1}\n\n2\n\n{T2}\nB") == [(1.0, 2.0, ""), (3.0, 4.0, "B")]
    assert _rows(f"1\n{T1}\n2026\n\n{T2}\nB") == [(1.0, 2.0, "2026"), (3.0, 4.0, "B")]
    for header in ("id-2", "NOTE internal comment\n"):
        assert _rows(f"WEBVTT\n\n{T1}\n\n{header}\n{T2}\nB") == [(1.0, 2.0, ""), (3.0, 4.0, "B")]


def test_labels_before_the_times():
    for a, b in (("#1", "#2"), ("Cue 1:", "Cue 2:"), ("1", "2")):
        raw = f"{a} {T1}\nA\n\n{b} {T2}\nB"
        assert _rows(raw) == [(1.0, 2.0, "A"), (3.0, 4.0, "B")]
        assert SUB.srt_thanh_van_ban(raw) == "A\nB"
    assert len(_rows(f"1\n{T1}\nTừ {T2}")) == 1


def test_srt_markup_in_vtt():
    def vtt(text):
        return SUB.to_vtt([Cue(1, 1, 2, text)]).split("\n", 3)[3]
    assert vtt('<font color="red">\nXin chào\n</font>') == "Xin chào\n"
    assert vtt("<I>Hi</I><br>B") == "<i>Hi</i>\nB\n"
    assert vtt("cài <fontconfig> đi") == "cài &lt;fontconfig> đi\n"


def test_colon_before_the_milliseconds():
    raw = "1\n00:00:01:000 --> 00:00:02:500\nA"
    assert _rows(raw) == [(1.0, 2.5, "A")]
    assert SUB.srt_thanh_van_ban(raw) == "A"


def test_text_file_encodings_that_must_not_be_guessed_wrong(tmp_path):
    p = tmp_path / "a.srt"
    p.write_bytes(f"1\n{T1}\nA\n\n".encode() * 20 + b"\0" * 4096)
    assert len(SUB.doc(str(p))) == 20
    p.write_bytes("T\ufffdi OK".encode())
    assert SUB.doc_van_ban(str(p)) == "T\ufffdi OK"


@pytest.mark.parametrize("enc", ["utf-16-le", "utf-16-be"])
def test_utf16_without_bom(tmp_path, enc):
    s = f"1\n{T1}\nViệt Nam đẹp lắm\n"
    p = tmp_path / "a.srt"
    p.write_bytes(s.encode(enc))
    assert SUB.doc_van_ban(str(p)) == s


def test_cp1258_is_returned_in_composed_form(tmp_path):
    p = tmp_path / "a.txt"
    # Windows-1258 stores the tone marks as separate combining characters
    p.write_bytes("Tiê\u0301ng Viê\u0323t ơ\u0309 Huê\u0301".encode("cp1258"))
    assert SUB.doc_van_ban(str(p)) == "Tiếng Việt ở Huế"


def test_one_damaged_byte_does_not_garble_a_utf8_file(tmp_path):
    s = "Việt Nam đẹp lắm"
    p = tmp_path / "a.txt"
    p.write_bytes(s.encode("utf-8") + "ế".encode()[:2])
    assert SUB.doc_van_ban(str(p)) == s + "\ufffd"


def test_truncated_utf16_file(tmp_path):
    p = tmp_path / "a.txt"
    p.write_bytes("Việt".encode("utf-16") + b"x")
    assert SUB.doc_van_ban(str(p)) == "Việt"


def test_empty_file(tmp_path):
    p = tmp_path / "a.srt"
    p.write_bytes(b"")
    assert SUB.doc(str(p)) == []


def test_merge_and_split_keep_the_translation():
    cues = [Cue(1, 0, 1, "a b", dich="x y"), Cue(2, 1, 2, "c", dich="z")]
    assert SUB.gop_cau(cues, 0)[0].dich == "x y z"
    assert [c.dich for c in SUB.tach_cau(cues, 0, 1)] == ["x y", "", "z"]


def test_failed_write_keeps_the_old_file_and_leaves_no_temp(tmp_path):
    p = tmp_path / "a.srt"
    p.write_text("old", encoding="utf-8")
    with pytest.raises(UnicodeEncodeError):
        SUB.ghi([Cue(1, 0, 1, "\ud800")], str(p))
    assert p.read_text(encoding="utf-8") == "old"
    assert [x.name for x in tmp_path.iterdir()] == ["a.srt"]
