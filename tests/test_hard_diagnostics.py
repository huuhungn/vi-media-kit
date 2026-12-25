"""The support bundle must not leak credentials, and error messages must point at the real cause."""
import json
import pathlib
import sys
import time
import urllib.error
import zipfile

import pytest

from vimediakit import diagnostics, errors, history

LOG = """\
2026-01-01 INFO app: api_key=SECRET-1 model=small
GET https://api.example.com/v1?token=SECRET-2&lang=vi
Authorization: Bearer SECRET-3
Cookie: sid=SECRET-4; other=SECRET-5
{"password": "SECRET-6 with spaces", "lang": "vi"}
Proxy http://user:SECRET-7@proxy.local:8080
using sk-SECRET8SECRET8 and hf_SECRET9SECRET9
Authorization: Token SECRET-10
headers={'authorization': 'Digest username="SECRET-11", response="SECRET-12"'}
{"api_key": "SECRET \\" SECRET-13"}
body="{\\"token\\": \\"SECRET-14\\"}"
token=b'SECRET-15' password='SECRET it is
KeyError: 'phu_de'
tokenizer: vocabulary.txt
Đã đọc xong 12 câu
"""


def _bundle(tmp_path, settings=None):
    out = diagnostics.xuat(str(tmp_path / "data"), str(tmp_path / "out.zip"), settings)
    with zipfile.ZipFile(out) as z:
        return {n: z.read(n).decode("utf-8", "surrogateescape") for n in z.namelist()}


def test_logs_in_the_bundle_are_redacted(tmp_path):
    logs = tmp_path / "data" / "logs"
    logs.mkdir(parents=True)
    (logs / "app.log").write_bytes(LOG.encode() + b"\xff raw byte\n")
    log = _bundle(tmp_path)["logs/app.log"]
    assert "SECRET" not in log
    for kept in ("model=small", "lang=vi", "proxy.local:8080", "KeyError: 'phu_de'", "tokenizer: vocabulary.txt", "Đã đọc xong 12 câu",
                 "\udcff raw byte"):
        assert kept in log


@pytest.mark.parametrize("line", [
    "X-Auth-Token: Bearer SECRET", "auth=Basic SECRET", "token = Bearer 'SECRET x'", r"{\'token\': \'SECRET\'}",
    r'"{\"token\": \"a\\\"SECRET\"}"', r'{\"token\": \"' + "SECRET" * 200 + r'\"}', r'{\"token\": \"SECRET cut off',
    r'{\\\"token\\\": \\\"SECRET\\\"}',
    "api_keys=['SECRET', 'SECRET']", '{"api_keys": ["SECRET"]}', "auth=('user', 'SECRET')", "tokens={'hf': 'SECRET'}",
    "run --api-key SECRET", "['--api-key', 'SECRET']", "('x-api-key', 'SECRET')", "('Authorization', 'Basic SECRET')",
    "https://SECRET@host/x", "http://user:p@SECRET@proxy", "https://x/?sig=SECRET", "https://x/?a=1&Signature=SECRET", "pwd=SECRET",
    "sent Bearer SECRET", "http://user:12#SECRET@proxy",
    "http://user:12?SECRET@proxy", "hf_SECRET1234567_x", "ghp_SECRET1234567.", "sk-SECRET-abc-123456",
    "http://user:a?SECRET@proxy", "http://user:a#SECRET@proxy", "redis://:SECRET@host", "http://user:a?SECRET@SECRET@proxy",
    "Mật khẩu: SECRET", "password: ab,SECRET cd SECRET", "github_pat_SECRET1234567", "sk_live_SECRET1234567",
    "eyJhbGciOiJI.SECRET.SECRET"])
def test_credential_spellings(line):
    out = diagnostics.che_van_ban(f"{line}\nnext line")
    assert "SECRET" not in out and out.endswith("\nnext line")


def test_useful_log_text_is_kept():
    text = ("max_tokens=4096 keyint=250\nkeyframes: 12\nhotkey: Ctrl+S\nMissing API key:\n2026-01-01 ERROR x\nthe author: An\n"
            "https://example.com/a@b?design=1\n"
            '{"url":"http://localhost:8080","status":500,"user":"a@b.com"}\n'
            "File x.py, line 3, in hf_hub_download\nHF_HUB_DISABLE_XET=1 hf_transfer_enabled sk-learn-contrib\n"
            "http://host:8080?mail=a@b.com\n")
    assert diagnostics.che_van_ban(text) == text


def test_numeric_credentials_are_redacted():
    assert diagnostics.che_van_ban("token=123456 api_key: 42") == "token=*** api_key: ***"


def test_utf16_text_appended_to_a_utf8_log_is_redacted(tmp_path):
    logs = tmp_path / "data" / "logs"
    logs.mkdir(parents=True)
    (logs / "a.log").write_bytes("đã chạy\n".encode() + "token=SECRET\n".encode("utf-16-le"))
    assert _bundle(tmp_path)["logs/a.log"] == "đã chạy\ntoken=***\n"


def test_utf16_log_is_redacted(tmp_path):
    logs = tmp_path / "data" / "logs"
    logs.mkdir(parents=True)
    (logs / "ps.log").write_bytes("token=SECRET đã chạy".encode("utf-16"))
    assert _bundle(tmp_path)["logs/ps.log"] == "token=*** đã chạy"


@pytest.mark.skipif(sys.platform == "darwin", reason="macOS refuses such file names")
def test_file_names_that_are_not_unicode_do_not_stop_the_bundle(tmp_path):
    for d in ("logs", "tts_out"):
        (tmp_path / "data" / d).mkdir(parents=True)
        (tmp_path / "data" / d / "x\udc80.txt").write_bytes(b"token=SECRET")
    files = _bundle(tmp_path)
    assert files["logs/x?.txt"] == "token=***" and files["danh_sach/tts_out.txt"] == "x?.txt\t12"


def test_settings_that_json_cannot_hold_do_not_stop_the_bundle(tmp_path):
    data = json.loads(_bundle(tmp_path, {("a", 1): 2, "name": "x\udc80", "ok": True})["thiet_lap.json"])
    assert data == {"name": "x?", "ok": True}


def test_settings_strings_are_redacted_and_odd_values_do_not_stop_the_bundle(tmp_path):
    s = {"url": "https://x.example/?api_key=SECRET", "nested": ({"token": "SECRET"},), "folder": pathlib.Path("phim"), "size": 3,
         "err": RuntimeError("token=SECRET")}
    data = json.loads(_bundle(tmp_path, s)["thiet_lap.json"])
    assert data == {"url": "https://x.example/?api_key=***", "nested": [{"token": "***"}], "folder": "phim", "size": 3,
                    "err": "token=***"}


def test_settings_file_with_bom_is_read(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "settings.json").write_bytes(b"\xef\xbb\xbf" + b'{"lang": "vi"}')
    assert json.loads(_bundle(tmp_path)["thiet_lap.json"]) == {"lang": "vi"}


def test_redaction_is_fast_on_a_huge_line():
    t = time.perf_counter()
    diagnostics.che_van_ban("a" * 1_000_000 + "-" * 1_000_000 + "key" * 100_000 + "://" * 100_000)
    assert time.perf_counter() - t < 5


def test_failed_writes_leave_no_temp_file(tmp_path, monkeypatch):
    def full(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(diagnostics.json, "dumps", full)
    with pytest.raises(OSError):
        diagnostics.xuat(str(tmp_path), str(tmp_path / "out.zip"), {})
    monkeypatch.setattr(history.json, "dump", full)
    with pytest.raises(OSError):
        history.add(str(tmp_path), "a.mp3", "x")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(("code", "word"), [(401, "từ chối"), (407, "từ chối"), (403, "từ chối"), (404, "Không tìm thấy"), (429, "quá nhiều"), (503, "sự cố"), (413, "không chấp nhận")])
def test_http_errors_are_not_reported_as_a_lost_connection(code, word):
    msg = errors.thong_bao(urllib.error.HTTPError("https://x.example", code, "x", {}, None))
    assert word in msg and str(code) in msg and "Kiểm tra mạng" not in msg


def test_path_too_long_is_not_reported_as_a_missing_file():
    e = FileNotFoundError("x")  # Windows raises error 206 as FileNotFoundError
    e.winerror = 206
    assert "quá dài" in errors.thong_bao(e)
