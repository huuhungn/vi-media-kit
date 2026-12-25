# Changelog

## Unreleased

- Reading subtitles no longer loses cues when the blank line between them is missing, the lines end in CRCRLF, the file starts with
  a BOM, a time is negative, has no hours (`MM:SS.mmm`, usual in WebVTT) or has more than three decimals. A cue whose text is only a
  number is kept.
- WebVTT: `&amp;`, `&lt;`... are decoded on reading and written on export; voice, class and inline time tags no longer reach `.srt`
  and `.txt`.
- Text files: UTF-16 without a BOM is recognized, Windows-1258 text is returned in composed (NFC) form, and one damaged byte no longer
  turns a whole UTF-8 file into garbage.
- A blank line inside a cue is dropped on export instead of cutting the cue short. A failed export leaves no `.tmp` file.
- `gop_cau` and `tach_cau` keep the translation (`dich`).

## 0.1.1

- Add the MIT license and a third-party components section to the README.

## 0.1.0

- Initial release: srt, subtitles, dubbing (experimental), render_min (experimental), modeldl, hwprofile, diagnostics, errors, netmode,
  history, applog, procutil, mediainfo, jobs, theme.
- CI: ruff + pytest on Ubuntu and Windows, Python 3.11 and 3.13.
