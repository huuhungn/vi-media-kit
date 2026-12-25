# Changelog

## Unreleased

- New command `python -m vimediakit in.srt out.vtt [--shift SECONDS]` (also installed as `vimediakit`) and `subtitles.doi_moc` to
  shift the times of all cues.
- Reading subtitles no longer loses cues when the blank line between them is missing, the lines end in CRCRLF, the file starts with
  a BOM, a time is negative, has no hours (`MM:SS.mmm`, usual in WebVTT) or has more than three decimals. A cue whose text is only a
  number is kept.
- WebVTT: `&amp;`, `&lt;`... are decoded on reading and written on export; voice, class and inline time tags no longer reach `.srt`
  and `.txt`.
- Text files: UTF-16 without a BOM is recognized, Windows-1258 text is returned in composed (NFC) form, and one damaged byte no longer
  turns a whole UTF-8 file into garbage.
- A blank line inside a cue is dropped on export instead of cutting the cue short. A failed export leaves no `.tmp` file.
- `gop_cau` and `tach_cau` keep the translation (`dich`).
- Model download: a full disk stops at once with a clear message instead of six "unstable network" retries; the free-space check counts
  the part already downloaded, so a resume on a nearly full disk works; a `.part` file the server refuses to continue is started again;
  a Wi-Fi sign-in page gives `KhongTruyCap` instead of a JSON error and never overwrites a partial download; cancelling also works
  while waiting and on a slow connection.
- `HF_ENDPOINT` accepts plain `http://` only for `localhost` and `127.0.0.1`, no longer for host names that merely start that way.
- Dubbing: cues out of order keep their own times, a damaged clip from the TTS is skipped like any other failed cue, and an error is
  raised instead of writing a silent file when no cue could be read.
- Video export: replacing the audio with a shorter track no longer cuts the end of the video; many ffmpeg errors no longer hang the
  export; ffmpeg is stopped when a callback raises; subtitles in any supported encoding and odd-sized videos work; the target can no
  longer overwrite the source video, subtitles or audio, also when the path is spelled differently.
- `ffmpeg` can be given as a bare name found on PATH.
- The diagnostic bundle now also redacts credentials inside log files and inside strings of the settings; before, only settings whose
  name looked sensitive were redacted. Values that are not JSON no longer stop the bundle.
- Error messages: HTTP errors (401, 403, 404, 429, 5xx) are no longer reported as a lost connection, and a path that is too long is no
  longer reported as a missing file.

## 0.1.1

- Add the MIT license and a third-party components section to the README.

## 0.1.0

- Initial release: srt, subtitles, dubbing (experimental), render_min (experimental), modeldl, hwprofile, diagnostics, errors, netmode,
  history, applog, procutil, mediainfo, jobs, theme.
- CI: ruff + pytest on Ubuntu and Windows, Python 3.11 and 3.13.
