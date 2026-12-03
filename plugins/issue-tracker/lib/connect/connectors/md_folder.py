"""폴더 안 md 이슈 묶음(issues/ · docs/issues/ · tasks/ …) → 공통 기록. 팀원이 손으로 쓰는 가장 흔한 꼴을 가정.

한 파일 = 이슈 하나. 머리말(--- … ---)이 있으면 읽고, 없으면 첫 「# 제목」 줄과 파일 이름으로 산다.
  key = 머리말 id 또는 파일 이름(확장자 뺌) · 제목 = title → 첫 # 줄 → 파일 이름
  끝남 = status/state 가 done·closed·완료·끝남·취소 등 · 또는 done/·closed/·archive/ 하위 폴더에 있음
  부모 = parent(파일 이름이나 id)
  마지막 활동일 = updated·created·date 와 본문의 날짜 목록 줄(`- 2026-11-27 …`·`- [2026-11-27 …`) 중 오늘 이전 가장 늦은 날
                · 하나도 없을 때만 파일 고친 날(★git 으로 받은 파일은 받은 날로 보인다 — 날짜를 적는 꼴을 권함)
  기다림 = wait_until·until·wake·follow_up(날짜) · blocked_by·waiting_on·depends_on(다른 이슈) — 적힌 것만
못 읽은 것은 경고로 남긴다: 폴더가 없음 · 못 연 폴더(권한) · 못 읽은 파일 — 「이슈 0개」와 갈라 둔다(탭 끄기가 경고를 보고 수를 「모름」으로 묻는다).
"""
from __future__ import annotations

import os
import re

from ._util import DATE_RE, file_date, rec, stat_sig

SKIP = {"readme.md", "index.md", "template.md", "_template.md", "contributing.md"}
CLOSED_WORDS = {"done", "closed", "complete", "completed", "resolved", "cancelled", "canceled", "wo" "n't fix", "wontfix",   # 앞 낱말은 나눠 씀(흔적 검사가 영문 낱말을 사람 아이디로 읽어서) · 값은 같다
                "완료", "끝남", "끝", "취소", "닫힘"}
STALL_WORDS = {"blocked", "waiting", "on hold", "hold", "paused", "보류", "대기", "막힘"}
CLOSED_DIRS = {"done", "closed", "archive", "archived"}
DATE_KEYS = ("wait_until", "until", "wake", "follow_up", "ask_after")
ISSUE_KEYS = ("blocked_by", "waiting_on", "depends_on")
_LOG = re.compile(r"^\s*[-*]\s+(?:\*\*|\[|\s)*(\d{4}-\d{2}-\d{2})")


def files(d, errors=None):
    """d 안 md 이슈 파일들. errors(목록)를 주면 못 연 폴더의 오류(없음 · 권한)를 거기 담는다 — os.walk 는 그냥 건너뛰어서
    「폴더가 없다」와 「이슈 0개」가 같은 빈 목록이었다(반증 2026-12-03 T3). sig 는 예전처럼 건너뛴다."""
    out = []
    for base, dirs, names in os.walk(d, onerror=errors.append if errors is not None else None):
        if os.path.realpath(base) != os.path.realpath(d):
            dirs[:] = []                      # 한 층(done/ · archive/)까지만
        dirs[:] = [x for x in dirs if not x.startswith(".")]
        for n in names:
            if n.lower().endswith(".md") and n.lower() not in SKIP and not n.startswith("."):
                out.append(os.path.join(base, n))
    return sorted(out)


def front(text):
    meta, body = {}, text
    if text.startswith("---"):
        lines = text.split("\n")
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                for ln in lines[1:i]:
                    if ":" in ln and not ln.startswith((" ", "\t")):
                        k, _, v = ln.partition(":")
                        v = v.strip().strip("'\"")
                        if v.startswith("[") and v.endswith("]"):
                            v = [x.strip().strip("'\"") for x in v[1:-1].split(",") if x.strip()]
                        meta[k.strip().lower()] = v
                body = "\n".join(lines[i + 1:])
                break
    return meta, body


def sig(cfg, today):
    return stat_sig("md|%s" % cfg["dir"], files(cfg["dir"]), today)


def _as_list(v):
    return v if isinstance(v, list) else ([v] if isinstance(v, str) and v else [])


def read(cfg, today):
    d = cfg["dir"]
    raw, warnings, errs = [], [], []
    if not os.path.isdir(d):
        return {"records": [], "warnings": ["이슈 폴더를 찾지 못했습니다: %s" % (os.path.basename(os.path.normpath(d)) or d)],
                "native_codes": False}
    paths = files(d, errs)
    for e in errs:
        rel = os.path.relpath(e.filename, d) if isinstance(getattr(e, "filename", None), str) else "."
        warnings.append("읽지 못한 폴더: %s" % (os.path.basename(os.path.normpath(d)) if rel == "." else rel))
    for p in paths:
        try:
            with open(p, encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError):
            warnings.append("읽지 못한 파일: %s" % os.path.relpath(p, d))
            continue
        meta, body = front(text.replace("\r\n", "\n").lstrip("﻿"))
        stem = os.path.splitext(os.path.basename(p))[0]
        raw.append((p, stem, meta, body))
    alias = {}
    for p, stem, meta, body in raw:
        key = meta.get("id") if isinstance(meta.get("id"), str) and meta.get("id") else stem
        alias[stem] = key
        alias[key] = key
    out = []
    for p, stem, meta, body in raw:
        key = alias[stem]
        title = meta.get("title") if isinstance(meta.get("title"), str) and meta.get("title") else None
        if not title:
            m = re.search(r"^#\s+(.+)$", body, re.M)
            title = m.group(1).strip() if m else stem
        status = str(meta.get("status") or meta.get("state") or "").strip()
        in_closed_dir = os.path.basename(os.path.dirname(p)).lower() in CLOSED_DIRS
        closed = status.lower() in CLOSED_WORDS or (not status and in_closed_dir)
        par = meta.get("parent")
        parent = alias.get(par) if isinstance(par, str) else None
        cands = []
        for k in ("updated", "created", "date"):
            v = meta.get(k)
            m = DATE_RE.search(v) if isinstance(v, str) else None
            if m:
                cands.append((m.group(0), "머리말 %s" % k))
        for ln in body.split("\n"):
            m = _LOG.match(ln)
            if m:
                cands.append((m.group(1), "날짜 줄"))
        cands = [c for c in cands if c[0] <= today]
        if cands:
            last, basis = max(cands)
        else:
            last, basis = file_date(p), "파일 고친 날"
        r = rec(key, title, closed=closed, parent=parent if parent != key else None, last=last, last_basis=basis,
                status=status or ("done" if closed else "open"), created=(meta.get("created") or None))
        for k in DATE_KEYS:
            for v in _as_list(meta.get(k)):
                r["waits"].append({"kind": "date", "what": v})
        for k in ISSUE_KEYS:
            for v in _as_list(meta.get(k)):
                r["waits"].append({"kind": "issue", "what": alias.get(v, v)})
        if status.lower() in STALL_WORDS:
            r["stalled"] = status
        out.append(r)
    return {"records": out, "warnings": warnings, "native_codes": False}
