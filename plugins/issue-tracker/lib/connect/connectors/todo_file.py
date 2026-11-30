"""할 일 파일(TODO.md · TASKS.md · BACKLOG.md 의 체크 목록) → 공통 기록.

`- [ ] 일` = 열림 · `- [x] 일` = 끝남 · 들여쓰기 = 그 위 줄의 서브. 줄 끝 `(2026-11-20)`·`@2026-11-20` = 마지막 활동일.
날짜가 없으면 파일 고친 날(한 파일이라 모든 줄이 같은 날이 된다 — 거친 근사 · 보고서에 적음).
key = 부모 key + 제목의 해시 → 제목을 고치면 다른 이슈가 된다(번호도 바뀜 · 알려진 한계).
"""
from __future__ import annotations

import hashlib
import re

from ._util import file_date, rec, stat_sig

LINE = re.compile(r"^(\s*)[-*]\s+\[( |x|X)\]\s+(.+?)\s*$")
TAIL_DATE = re.compile(r"\s*(?:\((\d{4}-\d{2}-\d{2})\)|@(\d{4}-\d{2}-\d{2}))\s*$")


def sig(cfg, today):
    return stat_sig("todo|%s" % cfg["file"], [cfg["file"]], today)


def read(cfg, today):
    p = cfg["file"]
    try:
        with open(p, encoding="utf-8") as fh:
            lines = fh.read().replace("\r\n", "\n").split("\n")
    except (OSError, UnicodeDecodeError):
        return {"records": [], "warnings": ["할 일 파일을 읽지 못했습니다."], "native_codes": False}
    fdate = file_date(p)
    stack, out = [], []                       # stack = [(들여쓰기, key)]
    for ln in lines:
        m = LINE.match(ln)
        if not m:
            continue
        ind = len(m.group(1).replace("\t", "    "))
        text = m.group(3)
        dm = TAIL_DATE.search(text)
        when = (dm.group(1) or dm.group(2)) if dm else None
        title = TAIL_DATE.sub("", text).strip()
        while stack and stack[-1][0] >= ind:
            stack.pop()
        parent = stack[-1][1] if stack else None
        key = "T" + hashlib.sha1(("%s|%s" % (parent, title)).encode("utf-8")).hexdigest()[:10]
        closed = m.group(2).lower() == "x"
        out.append(rec(key, title, closed=closed, parent=parent, last=when or fdate,
                       last_basis="줄 날짜" if when else "파일 고친 날", status="done" if closed else "open"))
        stack.append((ind, key))
    return {"records": out, "warnings": [], "native_codes": False}
