"""Download failures a user really meets: full disk, captive portal, a stale .part file, cancelling while waiting."""
import errno
import threading
import time
import types

import pytest
from test_tai_model import MODEL, REPO, SHA, _Handler, _snap, server  # noqa: F401 - `server` is a fixture

from vimediakit import modeldl


def _part(tmp_path, data):
    s = _snap(tmp_path)
    s.mkdir(parents=True)
    (s / "model.bin.part").write_bytes(data)
    return s


def test_full_disk_stops_at_once_with_a_clear_message(server, tmp_path, monkeypatch):  # noqa: F811
    class _Full:
        def __init__(self, fh):
            self.fh = fh

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.fh.close()

        def write(self, _b):
            raise OSError(errno.ENOSPC, "No space left on device")

    def full(path, *a, **k):
        fh = open(path, *a, **k)
        return _Full(fh) if str(path).endswith("model.bin.part") else fh

    monkeypatch.setattr(modeldl, "open", full, raising=False)
    logs = []
    with pytest.raises(modeldl.TaiModelError, match="đầy"):
        modeldl.tai("x", REPO, str(tmp_path), on_log=logs.append)
    assert not any("thử lại" in m for m in logs)


def test_resume_counts_the_part_already_on_disk(server, tmp_path, monkeypatch):  # noqa: F811
    _part(tmp_path, MODEL[:-1000])
    monkeypatch.setattr(modeldl.shutil, "disk_usage", lambda p: types.SimpleNamespace(free=200 * 1048576 + 5000))
    modeldl.tai("x", REPO, str(tmp_path))
    assert (_snap(tmp_path) / "model.bin").read_bytes() == MODEL


def test_not_enough_space_is_still_refused(server, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(modeldl.shutil, "disk_usage", lambda p: types.SimpleNamespace(free=200 * 1048576 + 5000))
    with pytest.raises(modeldl.TaiModelError, match="Không đủ chỗ"):
        modeldl.tai("x", REPO, str(tmp_path))


def test_range_refused_restarts_the_file(server, tmp_path, monkeypatch):  # noqa: F811
    """A .part file the server cannot continue (416) must be dropped, not retried until the attempts run out."""
    s = _part(tmp_path, b"stale")
    real = _Handler.do_GET

    def do_get(self):
        if self.headers.get("Range"):
            self.send_response(416)
            self.send_header("Content-Length", "0")
            self.end_headers()
        else:
            real(self)
    monkeypatch.setattr(_Handler, "do_GET", do_get)
    modeldl.tai("x", REPO, str(tmp_path))
    assert (s / "model.bin").read_bytes() == MODEL


@pytest.mark.parametrize("body", [b"<html>Sign in to the Wi-Fi</html>", b"[]"])
def test_captive_portal_answer_is_a_vietnamese_error(server, tmp_path, monkeypatch, body):  # noqa: F811
    def do_get(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    monkeypatch.setattr(_Handler, "do_GET", do_get)
    with pytest.raises(modeldl.KhongTruyCap):
        modeldl.tai("x", REPO, str(tmp_path))


def test_cancel_while_another_download_of_the_same_model_runs(tmp_path):
    lock = modeldl._locks.setdefault(REPO, threading.Lock())
    got = []

    def run():
        try:
            modeldl.tai("x", REPO, str(tmp_path), should_cancel=lambda: True)
        except modeldl.TaiModelError as e:
            got.append(str(e))
    with lock:
        t = threading.Thread(target=run, daemon=True)
        t.start()
        t.join(3)
        assert got and "huỷ" in got[0]


def test_cancel_during_the_pause_between_attempts(server, tmp_path, monkeypatch):  # noqa: F811
    _Handler.cut_once = True
    slept = []
    monkeypatch.setattr(modeldl.time, "sleep", slept.append)
    with pytest.raises(modeldl.TaiModelError, match="huỷ"):
        modeldl.tai("x", REPO, str(tmp_path), should_cancel=lambda: bool(slept))
    assert sum(slept) < 1


@pytest.mark.parametrize("ep", ["http://localhost.example.com", "http://127.0.0.1.example.com", "ftp://localhost", "http://[bad"])
def test_plain_http_only_for_this_machine(ep):
    with pytest.raises(modeldl.TaiModelError, match="https"):
        modeldl._check_endpoint(ep)


def test_local_and_https_endpoints_are_accepted():
    for ep in ("https://hf-mirror.example", "http://localhost:8080", "http://127.0.0.1:9/x", "HTTPS://huggingface.co"):
        modeldl._check_endpoint(ep)


def test_paths_with_spaces_and_accents(server, tmp_path):  # noqa: F811
    d = tmp_path / "Mô hình tiếng Việt"
    snap = modeldl.tai("x", REPO, str(d))
    assert "Mô hình" in snap and SHA in snap


def test_part_larger_than_the_file_does_not_count_as_downloaded(server, tmp_path, monkeypatch):  # noqa: F811
    _part(tmp_path, MODEL + b"x")
    monkeypatch.setattr(modeldl.shutil, "disk_usage", lambda p: types.SimpleNamespace(free=200 * 1048576 + 5000))
    with pytest.raises(modeldl.TaiModelError, match="Không đủ chỗ"):
        modeldl.tai("x", REPO, str(tmp_path))


@pytest.mark.parametrize(("ctype", "length"), [("text/html", None), ("application/octet-stream", "20")])
def test_sign_in_page_does_not_touch_the_partial_file(server, tmp_path, monkeypatch, ctype, length):  # noqa: F811
    s = _part(tmp_path, MODEL[:-1000])
    real = _Handler.do_GET
    page = b"<html>Sign in</html>"  # 20 bytes

    def do_get(self):
        if "/resolve/" not in self.path:
            return real(self)
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        if length:
            self.send_header("Content-Length", length)
        self.end_headers()
        self.wfile.write(page)
    monkeypatch.setattr(_Handler, "do_GET", do_get)
    with pytest.raises(modeldl.TaiModelError, match="nội dung khác"):
        modeldl.tai("x", REPO, str(tmp_path))
    assert (s / "model.bin.part").read_bytes() == MODEL[:-1000]
    assert not (s / "config.json").exists()


def test_cancel_on_a_slow_connection(server, tmp_path, monkeypatch):  # noqa: F811
    stop = threading.Event()
    real = _Handler.do_GET

    def do_get(self):
        if not self.path.endswith("model.bin"):
            return real(self)
        self.send_response(200)
        self.send_header("Content-Length", str(len(MODEL)))
        self.end_headers()
        for _ in range(60):
            if stop.wait(0.1):
                return
            self.wfile.write(b"x" * 100)
            self.wfile.flush()
    monkeypatch.setattr(_Handler, "do_GET", do_get)
    t = time.monotonic()
    try:
        with pytest.raises(modeldl.TaiModelError, match="huỷ"):
            modeldl.tai("x", REPO, str(tmp_path), should_cancel=lambda: time.monotonic() - t > 0.7)
    finally:
        stop.set()
    assert time.monotonic() - t < 4
