"""Mindshare 장부(SQLite · issues/decisions 표) → 공통 기록. ★읽기만(사용자 허락 · 2026-11-30).

열기: 지난 실험 실측 함정 — WAL 장부에 -shm 이 없으면 `mode=ro` 가 실패한다 → -wal 이 비었으면 immutable=1.
마지막 활동일: last_activity_at(Mindshare 가 일이 생길 때 그 이슈와 조상 전부에 올림) → 이 컴퓨터 날짜.
기다림: 그 이슈의 결정이 대기·보류 → 열린 기다림 · 답변된 결정의 answered_at → 채워진 날.
상태 낱말 「보류」「막힘」「분류 대기」는 기다림이 아니다(stalled 로 보이기만) — 한 규칙 ③.
번호(AB-3)는 옮기면 바뀐다(옛 번호 former_ids) — 창의 「누르면 복사」가 10초 안 옛 번호를 줄 수 있음(알려진 한계).
떼어 낸 일: Mindshare 는 부모가 닫히면 아직 열린 파생 하위를 맨 위 메인으로 떼어 내고 새 번호를 붙인다(Mindshare
mindshare/storage.py _promote: parent_id=NULL · split_at · origin_parent_id = 떼어 낼 때의 부모 번호). split_at 이 있으면 detached,
옛 부모는 origin_parent_id 그대로(장부가 정본 · 다시 잇지 않음 · 그 칸이 없는 옛 장부·빈 값이면 빈 글 = 창은 「(떼어 냄)」만).
"""
from __future__ import annotations

import os
import sqlite3

from ._util import local_date, rec, stat_sig

TERMINAL = ("완료", "취소")
STALLED = ("보류", "막힘", "분류 대기")


def open_ro(path):
    full = os.path.abspath(path)
    wal = full + "-wal"
    has_wal = os.path.exists(wal) and os.path.getsize(wal) > 0
    conn = sqlite3.connect("file:%s?%s" % (full, "mode=ro" if has_wal else "mode=ro&immutable=1"), uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def sig(cfg, today):
    return stat_sig("ms", [cfg["db"], cfg["db"] + "-wal"], today)


def read(cfg, today):
    try:
        conn = open_ro(cfg["db"])
    except sqlite3.Error:
        return {"records": [], "warnings": ["Mindshare 장부를 열지 못했습니다."], "native_codes": True}
    try:
        icols = {r[1] for r in conn.execute("PRAGMA table_info(issues)")}
        rows = [dict(r) for r in conn.execute(
            "SELECT id,parent_id,title,status,created_at,last_activity_at,closed_at,split_at%s FROM issues"
            % (",origin_parent_id" if "origin_parent_id" in icols else ""))]
        dcols = {r[1] for r in conn.execute("PRAGMA table_info(decisions)")}
        dq = "SELECT issue_id,id,status%s FROM decisions" % (",answered_at" if "answered_at" in dcols else "")
        decs = [dict(r) for r in conn.execute(dq)]
    except sqlite3.Error:
        return {"records": [], "warnings": ["Mindshare 장부 모양이 달라 읽지 못했습니다."], "native_codes": True}
    finally:
        conn.close()
    ids = {r["id"] for r in rows}
    waits = {}
    for d in decs:
        if d["status"] in ("대기", "보류"):
            waits.setdefault(d["issue_id"], []).append({"kind": "external", "src": "ms_decision", "what": d["id"],
                                                        "open": True})
        elif d.get("answered_at"):
            waits.setdefault(d["issue_id"], []).append({"kind": "external", "src": "ms_decision", "what": d["id"],
                                                        "open": False, "met_at": local_date(d["answered_at"])})
    out = []
    for r in rows:
        closed = r["status"] in TERMINAL
        x = rec(r["id"], r["title"] or "", code=r["id"], closed=closed,
                parent=r["parent_id"] if r["parent_id"] in ids else None, detached=bool(r["split_at"]),
                last=local_date(r["last_activity_at"]) or local_date(r["created_at"]),
                last_basis="Mindshare 마지막 움직임", status=r["status"] or "", created=local_date(r["created_at"]),
                waits=waits.get(r["id"], []))
        if r["split_at"]:
            op = r.get("origin_parent_id")
            x["detached_from"] = op.strip() if isinstance(op, str) else ""
        if r["status"] in STALLED:
            x["stalled"] = r["status"]
        out.append(x)
    return {"records": out, "warnings": [], "native_codes": True}
