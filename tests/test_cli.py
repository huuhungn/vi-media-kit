"""The command line: python -m vimediakit in.srt out.vtt [--shift SECONDS]."""
import os
import pathlib
import subprocess
import sys

import pytest

from vimediakit import subtitles as SUB
from vimediakit.__main__ import main
from vimediakit.srt import Cue

SRT = "1\r\n00:00:01,000 --> 00:00:02,000\r\nXin chào các bác\r\n\r\n2\r\n00:00:03,000 --> 00:00:04,000\r\nđây là tôi\r\n"


def test_converts_a_legacy_file_and_shifts_it(tmp_path, capsys):
    src, out = tmp_path / "phụ đề cũ.srt", tmp_path / "mới.vtt"
    src.write_bytes(SRT.encode("cp1258"))
    assert main([str(src), str(out), "--shift", "-1.5"]) == 0
    assert out.read_text(encoding="utf-8") == (
        "WEBVTT\n\n00:00:00.000 --> 00:00:00.500\nXin chào các bác\n\n00:00:01.500 --> 00:00:02.500\nđây là tôi\n")
    assert "2 câu" in capsys.readouterr().out


def test_shift_returns_new_cues_and_keeps_everything_else():
    cues = [Cue(1, 1, 2, "a", dich="b", meta={"k": 1})]
    new = SUB.doi_moc(cues, 1.5)
    assert new == [Cue(1, 2.5, 3.5, "a", dich="b", meta={"k": 1})]
    assert cues[0].start == 1
    new[0].meta["k"] = 2
    assert cues[0].meta == {"k": 1}
    assert [(c.start, c.end) for c in SUB.doi_moc(cues, -9)] == [(0, 0)]


def test_errors_are_short_and_write_nothing(tmp_path, capsys):
    out = tmp_path / "o.srt"
    assert main([str(tmp_path / "missing.srt"), str(out)]) == 1
    empty = tmp_path / "empty.srt"
    empty.write_bytes(b"")
    assert main([str(empty), str(out)]) == 1
    err = capsys.readouterr().err
    assert "Không tìm thấy file" in err and "Không đọc được câu" in err and "Traceback" not in err
    for bad in ([str(empty), str(tmp_path / "o.ass")], [str(empty), str(out), "--shift", "nan"],
                [str(empty), str(out), "--shift", "1e306"], [str(empty), str(empty)]):
        with pytest.raises(SystemExit):
            main(bad)
    assert not out.exists() and empty.read_bytes() == b""


def test_runs_as_a_module_on_a_legacy_console(tmp_path):
    (tmp_path / "a.srt").write_text(SRT, encoding="utf-8", newline="")
    src = pathlib.Path(__file__).parents[1] / "src"
    env = {**os.environ, "PYTHONPATH": str(src), "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
    for args in (["--help"], ["a.srt", "b.txt"]):
        r = subprocess.run([sys.executable, "-m", "vimediakit", *args], cwd=tmp_path, env=env, capture_output=True)
        assert r.returncode == 0, r.stderr
    assert (tmp_path / "b.txt").read_text(encoding="utf-8") == "Xin chào các bác\nđây là tôi\n"
