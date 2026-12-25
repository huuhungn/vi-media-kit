"""Dubbing and rendering with awkward inputs. The tests marked needs_ff run the real ffmpeg."""
import os
import subprocess
import sys

import numpy as np
import pytest
import soundfile as sf
from test_dub_render import FF, _tone, needs_ff

from vimediakit import dubbing, procutil, render_min
from vimediakit.srt import Cue


def _video(path, seconds=2, size="160x90", pix="yuv420p", codec="libx264"):
    subprocess.run([FF, "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc=size={size}:rate=10:duration={seconds}",
                    "-pix_fmt", pix, "-c:v", codec, str(path)], capture_output=True, check=True)
    return str(path)


@needs_ff
def test_ffmpeg_by_name_from_path(tmp_path):
    cues = [Cue(1, 0, 1, "a")]
    st = dubbing.dub_cues(cues, lambda t: _tone(str(tmp_path / "a.wav"), 0.3), "ffmpeg", str(tmp_path / "o.wav"))
    assert st["doc"] == 1


def test_bare_ffmpeg_name_is_not_taken_from_the_current_directory(tmp_path, monkeypatch):
    exe = tmp_path / "ffmpeg.exe"
    exe.write_bytes(b"x")
    exe.chmod(0o755)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", os.pathsep.join(["", "."]))
    assert procutil.tim_ffmpeg("ffmpeg.exe") is None
    assert procutil.tim_ffmpeg(os.path.join(".", "ffmpeg.exe")) == str(exe)
    monkeypatch.setenv("PATH", str(tmp_path))
    assert procutil.tim_ffmpeg("ffmpeg.exe") == str(exe)


@needs_ff
def test_dub_unsorted_cues_keep_their_times(tmp_path):
    cues = [Cue(1, 5.0, 6.0, "sau"), Cue(2, 1.0, 2.0, "trước")]
    out = str(tmp_path / "o.wav")
    st = dubbing.dub_cues(cues, lambda t: _tone(str(tmp_path / "a.wav"), 0.5), FF, out)
    y, sr = sf.read(out)
    assert st["tran"] == 0
    assert np.abs(y[int(1.1 * sr): int(1.4 * sr)]).max() > 0.2
    assert np.abs(y[int(5.1 * sr): int(5.4 * sr)]).max() > 0.2


@needs_ff
def test_dub_unreadable_clip_is_skipped(tmp_path):
    def synth(text):
        p = tmp_path / f"{text}.wav"
        if text == "b":
            p.write_bytes(b"")  # some TTS services answer with an empty file
            return str(p)
        return _tone(str(p), 0.3)
    st = dubbing.dub_cues([Cue(1, 0, 1, "a"), Cue(2, 1, 2, "b")], synth, FF, str(tmp_path / "o.wav"))
    assert st["doc"] == 1 and st["bo_qua"] == 1


@needs_ff
def test_dub_empty_audio_counts_as_a_failed_cue(tmp_path):
    with pytest.raises(dubbing.DubError, match="rỗng"):
        dubbing.dub_cues([Cue(1, 0, 1, "a")], lambda t: _tone(str(tmp_path / "a.wav"), 0), FF, str(tmp_path / "o.wav"))


@needs_ff
def test_dub_full_disk_is_not_taken_for_a_bad_clip(tmp_path, monkeypatch):
    real = dubbing._ff

    def ff(ffmpeg, args, *a, **k):
        if args[-1].endswith("c1.wav"):
            raise dubbing.DubError("ffmpeg lỗi: No space left on device")
        return real(ffmpeg, args, *a, **k)
    monkeypatch.setattr(dubbing, "_ff", ff)
    with pytest.raises(dubbing.DubError, match="No space left"):
        dubbing.dub_cues([Cue(1, 0, 1, "a"), Cue(2, 1, 2, "b")], lambda t: _tone(str(tmp_path / "a.wav"), 0.3), FF,
                         str(tmp_path / "o.wav"))
    assert not (tmp_path / "o.wav").exists()


@needs_ff
def test_render_ffmpeg_by_name_from_path(tmp_path):
    src = _video(tmp_path / "v.mp4", seconds=1)
    out = tmp_path / "o.mp4"
    render_min.render("ffmpeg", src, str(out), audio=_tone(str(tmp_path / "a.wav"), 0.5))
    assert out.stat().st_size > 1000


@pytest.mark.skipif(sys.platform != "win32", reason="cmd.exe wrappers exist only on Windows")
def test_bare_ffmpeg_name_skips_cmd_wrappers(tmp_path, monkeypatch):
    (tmp_path / "ffmpeg.cmd").write_text("@echo off")
    (tmp_path / "ffmpeg.bat").write_text("@echo off")
    monkeypatch.setenv("PATH", str(tmp_path))
    assert procutil.tim_ffmpeg("ffmpeg") is None


@needs_ff
def test_dub_fails_when_no_cue_could_be_read(tmp_path):
    def synth(text):
        raise RuntimeError("TTS hỏng")
    with pytest.raises(dubbing.DubError, match="TTS hỏng"):
        dubbing.dub_cues([Cue(1, 0, 1, "a")], synth, FF, str(tmp_path / "o.wav"))
    assert not (tmp_path / "o.wav").exists()


@needs_ff
def test_dub_failed_encode_leaves_no_temp(tmp_path):
    (tmp_path / "o.mp3").mkdir()  # the final rename fails
    with pytest.raises(OSError):
        dubbing.dub_cues([Cue(1, 0, 1, "a")], lambda t: _tone(str(tmp_path / "a.wav"), 0.3), FF, str(tmp_path / "o.mp3"))
    assert sorted(x.name for x in tmp_path.iterdir()) == ["a.wav", "o.mp3"]


@needs_ff
def test_render_short_audio_does_not_cut_the_video(tmp_path):
    src = _video(tmp_path / "v.mp4", seconds=4)
    out = str(tmp_path / "o.mp4")
    render_min.render(FF, src, out, audio=_tone(str(tmp_path / "a.wav"), 1.0))
    assert abs(render_min.duration_of(FF, out) - 4.0) < 0.3


@needs_ff
def test_render_long_audio_is_cut_at_the_end_of_the_video(tmp_path):
    src = _video(tmp_path / "v.mp4", seconds=2)
    out = str(tmp_path / "o.mp4")
    render_min.render(FF, src, out, audio=_tone(str(tmp_path / "a.wav"), 6.0))
    assert abs(render_min.duration_of(FF, out) - 2.0) < 0.5


@needs_ff
def test_render_odd_sized_video(tmp_path):
    src = _video(tmp_path / "v.mkv", size="161x91", pix="yuv444p", codec="ffv1")
    srt = tmp_path / "s.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nA\n", encoding="utf-8")
    out = tmp_path / "o.mp4"
    render_min.render(FF, src, str(out), srt=str(srt))
    assert out.stat().st_size > 1000


@pytest.fixture()
def fake_ffmpeg(tmp_path, monkeypatch):
    """Run a Python script in place of ffmpeg; returns a function that sets the script."""
    exe = tmp_path / "ffmpeg.exe"
    exe.write_bytes(b"x")
    exe.chmod(0o755)
    real = procutil.popen
    monkeypatch.setattr(render_min, "duration_of", lambda *a: 2.0)
    started = []

    def install(script):
        def popen(cmd, **kw):
            started.append(real([sys.executable, "-c", script, cmd[-1]], **kw))
            return started[-1]
        monkeypatch.setattr(procutil, "popen", popen)
        return str(exe), started
    yield install
    for p in started:
        if p.poll() is None:
            p.kill()


def _inputs(tmp_path, srt=b"1\n00:00:00,000 --> 00:00:01,000\nA\n"):
    (tmp_path / "v.mp4").write_bytes(b"x")
    (tmp_path / "s.srt").write_bytes(srt)
    return str(tmp_path / "v.mp4"), str(tmp_path / "s.srt")


def test_render_many_ffmpeg_errors_do_not_hang(tmp_path, fake_ffmpeg):
    ff, _ = fake_ffmpeg("import sys; sys.stderr.write('bad frame\\n' * 50000); sys.stderr.write('last words'); "
                        "print('out_time_us=1000000'); sys.exit(1)")
    v, s = _inputs(tmp_path)
    with pytest.raises(render_min.RenderError, match="last words"):
        render_min.render(ff, v, str(tmp_path / "o.mp4"), srt=s)


def test_render_stops_ffmpeg_when_a_callback_raises(tmp_path, fake_ffmpeg):
    ff, started = fake_ffmpeg("import time; print('out_time_us=1000000', flush=True); time.sleep(60)")
    v, s = _inputs(tmp_path)

    def prog(p, text):
        if p > 1:
            raise ValueError("window closed")
    with pytest.raises(ValueError, match="window closed"):
        render_min.render(ff, v, str(tmp_path / "o.mp4"), srt=s, on_progress=prog)
    assert started[0].poll() is not None


def test_render_gives_ffmpeg_utf8_subtitles(tmp_path, fake_ffmpeg):
    ff, _ = fake_ffmpeg("import shutil, sys; shutil.copyfile('sub.srt', sys.argv[1])")
    text = "1\n00:00:00,000 --> 00:00:01,000\nXin chào các bác, đây là tôi\n“ĐƯA ĐÓN Ơ\u0309 HUÊ\u0301”…\n"
    v, s = _inputs(tmp_path, text.encode("cp1258"))
    out = tmp_path / "o.mp4"
    render_min.render(ff, v, str(out), srt=s)
    assert out.read_bytes().decode("utf-8").splitlines()[2] == "Xin chào các bác, đây là tôi"


@pytest.mark.parametrize(("enc", "text"), [("gbk", "你好，今天天气很好"), ("cp1251", "Привет, как дела"),
                                             ("cp932", "こんにちは、今日はこの商品を見ましょう。"), ("cp1252", "Où ça, Noël ?")])
def test_render_refuses_subtitles_in_an_unknown_encoding(tmp_path, fake_ffmpeg, enc, text):
    ff, started = fake_ffmpeg("import sys; open(sys.argv[1], 'w').write('new')")
    v, s = _inputs(tmp_path, f"1\n00:00:00,000 --> 00:00:01,000\n{text}\n".encode(enc))
    with pytest.raises(render_min.RenderError, match="mã hoá"):
        render_min.render(ff, v, str(tmp_path / "o.mp4"), srt=s)
    assert not started and not (tmp_path / "o.mp4").exists()


def test_render_normalizes_line_ends_of_the_subtitles(tmp_path, fake_ffmpeg):
    ff, _ = fake_ffmpeg("import shutil, sys; shutil.copyfile('sub.srt', sys.argv[1])")
    v, s = _inputs(tmp_path, b"WEBVTT\r\n\r\n00:00.000 --> 00:01.000\r\nA\r\n")
    out = tmp_path / "o.mp4"
    render_min.render(ff, v, str(out), srt=s)
    assert out.read_bytes() == b"WEBVTT\n\n00:00.000 --> 00:01.000\nA\n"


def test_render_does_not_use_a_source_as_its_temporary_file(tmp_path, fake_ffmpeg):
    ff, _ = fake_ffmpeg("import sys; open(sys.argv[1], 'w').write('new')")
    _, s = _inputs(tmp_path)
    src = tmp_path / "clip.mp4.part"
    src.write_bytes(b"source")
    render_min.render(ff, str(src), str(tmp_path / "clip.mp4"), srt=s)
    assert src.read_bytes() == b"source" and (tmp_path / "clip.mp4").read_bytes() == b"new"


def test_render_never_overwrites_an_input(tmp_path, fake_ffmpeg):
    ff, _ = fake_ffmpeg("import sys; open(sys.argv[1], 'w').write('new')")
    v, s = _inputs(tmp_path)
    targets = [s, os.path.join(str(tmp_path), ".", "v.mp4")]
    if os.path.exists(os.path.join(str(tmp_path), "V.MP4")):  # case-insensitive file system
        targets.append(os.path.join(str(tmp_path), "V.MP4"))
    for out in targets:
        with pytest.raises(render_min.RenderError, match="trùng"):
            render_min.render(ff, v, out, srt=s)
