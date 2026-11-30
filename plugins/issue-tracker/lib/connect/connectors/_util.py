"""연결 대상 공용 — 시각 → 이 컴퓨터 날짜 · 파일 지문."""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import re

DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def local_date(stamp):
    """ISO 시각 → 이 컴퓨터 시간대 날짜(플러그인 issues_core.local_date 와 같은 기준). 날짜만 있으면 그대로."""
    if not stamp or not isinstance(stamp, str):
        return None
    s = stamp.strip().replace("Z", "+00:00")
    if len(s) == 10 and DATE_RE.fullmatch(s):
        return s
    try:
        d = dt.datetime.fromisoformat(s)
    except ValueError:
        m = DATE_RE.match(s)
        return m.group(0) if m else None
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.astimezone().date().isoformat()


def file_date(path):
    try:
        return dt.datetime.fromtimestamp(os.path.getmtime(path)).date().isoformat()
    except OSError:
        return None


def stat_sig(tag, paths, today):
    h = hashlib.sha1(("%s|%s|" % (tag, today)).encode("utf-8"))
    for p in paths:
        try:
            st = os.stat(p)
            h.update(("%s|%d|%d\n" % (p, st.st_size, st.st_mtime_ns)).encode("utf-8"))
        except OSError:
            h.update(("%s|-\n" % p).encode("utf-8"))
    return h.hexdigest()[:16]


def rec(key, title, **kw):
    r = {"key": key, "title": title, "closed": False, "parent": None, "detached": False, "last": None,
         "last_basis": "", "waits": [], "status": ""}
    r.update(kw)
    return r
