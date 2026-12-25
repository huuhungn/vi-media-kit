# _tep.py - internal: all-or-nothing file writes
from __future__ import annotations

import contextlib
import os
from collections.abc import Iterator


@contextlib.contextmanager
def ghi_nguyen_tu(path: str, duoi: str = ".tmp") -> Iterator[str]:
    """Yield a temporary path next to `path`; it replaces `path` on success and is deleted on any failure (disk full...)."""
    tmp, n = path + duoi, 0
    while os.path.exists(tmp):  # may be a file of the user: "clip.mp4.part" next to "clip.mp4"
        n += 1
        tmp = f"{path}.{n}{duoi}"
    try:
        yield tmp
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise
