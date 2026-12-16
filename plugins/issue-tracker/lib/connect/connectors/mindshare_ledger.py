"""Mindshare 장부(SQLite · issues/decisions 표) → 공통 기록. ★읽기만(사용자 허락 · 2026-11-30).

열기: 지난 실험 실측 함정 — WAL 장부에 -shm 이 없으면 `mode=ro` 가 실패한다 → -wal 이 비었으면 immutable=1.
마지막 활동일: last_activity_at(Mindshare 가 일이 생길 때 그 이슈와 조상 전부에 올림) → 이 컴퓨터 날짜.
기다림: 그 이슈의 결정이 대기·보류 → 열린 기다림 · 답변된 결정의 answered_at → 채워진 날.
상태 낱말 「보류」「막힘」「분류 대기」는 기다림이 아니다(stalled 로 보이기만) — 한 규칙 ③.
번호(AB-3)는 옮기면 바뀐다(옛 번호 former_ids) — 창의 「누르면 복사」가 10초 안 옛 번호를 줄 수 있음(알려진 한계).
떼어 낸 일: Mindshare 는 부모가 닫히면 아직 열린 파생 하위를 맨 위 메인으로 떼어 내고 새 번호를 붙인다(Mindshare
mindshare/storage.py _promote: parent_id=NULL · split_at · origin_parent_id = 떼어 낼 때의 부모 번호). split_at 이 있으면 detached,
옛 부모는 origin_parent_id 그대로(장부가 정본 · 다시 잇지 않음 · 그 칸이 없는 옛 장부·빈 값이면 빈 글 = 창은 「(파생)」만).

그 폴더의 Mindshare 훅 줄(0.8.0): Mindshare 설치기(mindshare/install.py)는 그 폴더 .claude/settings.json 에 훅 명령을
[파이썬, -P, -m, mindshare.cli, --project, 뿌리, --ledger, 장부, hook, 이름] 의 shlex.join 으로 적는다 — 빈칸·한글이 든 경로는
따옴표로 감싼다. hook_front 가 그 줄을 shlex 로 풀어 「hook 앞까지」(= 이 폴더에서 Mindshare 명령을 부르는 앞부분)와 장부 경로를
돌려준다. 연결 찾기(onboard.owned_of)와 Mindshare 폴더 규칙 글(ms_turn)이 같이 쓴다. 읽기만(설정 파일을 고치지 않는다).
옛 판은 --ledger 뒤를 빈칸까지 그대로 잘라 따옴표째 파일을 찾았다 → 빈칸·한글 경로 폴더는 연결이 안 됐다(2026-12-04 시험으로 재현).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shlex
import sqlite3

from ._util import local_date, rec, stat_sig

SETTINGS = ("settings.json", "settings.local.json")
_LEDGER_RE = re.compile(r"--ledger\s+(\S+)")


def _hook_commands(root):
    for name in SETTINGS:
        try:
            with open(os.path.join(root, ".claude", name), encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        hooks = data.get("hooks") if isinstance(data, dict) else None
        for groups in (hooks or {}).values() if isinstance(hooks, dict) else ():
            for g in groups if isinstance(groups, list) else []:
                for h in (g.get("hooks") or []) if isinstance(g, dict) else []:
                    cmd = h.get("command") if isinstance(h, dict) else None
                    if isinstance(cmd, str) and "mindshare.cli" in cmd:
                        yield cmd


def _split(cmd):
    """훅 명령 한 줄 → (hook 앞까지의 낱말 또는 None, 장부 경로 또는 None)."""
    try:
        args = shlex.split(cmd)
    except ValueError:
        args = None
    if args and "mindshare.cli" in args:
        front = args[:len(args) - 2] if len(args) >= 2 and args[-2] == "hook" else None
        ledger = None
        for i, a in enumerate(args):
            if a == "--ledger" and i + 1 < len(args):
                ledger = args[i + 1]
            elif a.startswith("--ledger="):
                ledger = a.split("=", 1)[1]
        if ledger and os.path.exists(ledger):
            return front, ledger
    m = _LEDGER_RE.search(cmd)                    # shlex 로 못 푼 꼴(윈도우 역사선 등): 옛 판처럼 낱말 하나 · 감싼 따옴표만 벗김
    if m:
        ledger = m.group(1).strip("'\"")
        if os.path.exists(ledger):
            return None, ledger
    return None, None


def hook_front(root):
    """그 폴더 Mindshare 훅 줄 → {"front": [hook 앞까지 낱말] 또는 None, "db": 있는 장부 경로} · 못 찾으면 None."""
    first = None
    for cmd in _hook_commands(root):
        front, ledger = _split(cmd)
        if ledger and front:
            return {"front": front, "db": ledger}
        if ledger and first is None:
            first = {"front": None, "db": ledger}
    return first


def settings_ledger(root):
    h = hook_front(root)
    return h["db"] if h else None


def command_prefix(root):
    """그 폴더에서 Mindshare 명령을 부르는 앞부분(셸에 그대로 붙여 쓸 한 줄 · shlex.join) 또는 None."""
    h = hook_front(root)
    return shlex.join(h["front"]) if h and h["front"] else None

TERMINAL = ("완료", "취소")
STALLED = ("보류", "막힘", "분류 대기")


def open_ro(path, timeout=5.0):
    full = os.path.abspath(path)
    wal = full + "-wal"
    has_wal = os.path.exists(wal) and os.path.getsize(wal) > 0
    conn = sqlite3.connect("file:%s?%s" % (full, "mode=ro" if has_wal else "mode=ro&immutable=1"), uri=True,
                           timeout=timeout)
    conn.row_factory = sqlite3.Row
    return conn


def made_since(path, since_iso, timeout=1.0):
    """since_iso(UTC ISO · Mindshare 시각 꼴) 뒤에 장부 issues 표에 생긴 이슈가 있나 → True/False · 못 읽으면 None.
    읽기만 한다. Mindshare 는 created_at 을 같은 꼴(UTC · 마이크로초)로 적고 자기도 글자 비교를 한다(ledger.auto_link_message)."""
    if not path or not os.path.isfile(path):
        return None
    try:
        conn = open_ro(path, timeout=timeout)
    except sqlite3.Error:
        return None
    try:
        return conn.execute("SELECT 1 FROM issues WHERE created_at >= ? LIMIT 1", (since_iso,)).fetchone() is not None
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def sig(cfg, today):
    return stat_sig("ms", [cfg["db"], cfg["db"] + "-wal"], today)


# ─── 이슈 창 「지금 일하는 중」(lib/glow · 2026-12-15) — 읽기만 · 못 읽으면 빈 값(켜지 않는 쪽) ─────────────
def known(cfg, toks, timeout=0.5):
    """낱말 목록 가운데 장부 issues 표에 지금 있는 번호 → 집합(닫힌 이슈 포함 · 옛 번호 former_ids 는 안 봄 — 옮기면 번호가 바뀌어
    옛 번호가 다른 이슈에 다시 붙을 수 있다). 훅이 도구마다 부르므로 낱말이 있을 때만 · 짧은 대기(timeout)로 연다."""
    toks = [t for t in toks or [] if isinstance(t, str)][:32]
    db = (cfg or {}).get("db")
    if not toks or not isinstance(db, str) or not os.path.isfile(db):
        return set()
    try:
        conn = open_ro(db, timeout=timeout)
    except sqlite3.Error:
        return set()
    try:
        q = "SELECT id FROM issues WHERE id IN (%s)" % ",".join("?" * len(toks))
        return {r[0] for r in conn.execute(q, toks)}
    except sqlite3.Error:
        return set()
    finally:
        conn.close()


def open_ids(cfg, timeout=1.0):
    """끝나지 않은(완료·취소 아님) 이슈 번호 집합 · 못 읽으면 None(창 탭 점 수 — 그 탭 줄에서 켜질 번호만 센다)."""
    db = (cfg or {}).get("db")
    if not isinstance(db, str) or not os.path.isfile(db):
        return None
    try:
        conn = open_ro(db, timeout=timeout)
    except sqlite3.Error:
        return None
    try:
        return {r[0] for r in conn.execute("SELECT id FROM issues WHERE status NOT IN (%s)" % ",".join("?" * len(TERMINAL)),
                                           TERMINAL)}
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def _epoch(v):
    if not isinstance(v, str) or not v.strip():
        return None
    try:
        d = dt.datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        return None                               # Mindshare 는 늘 UTC 꼴로 적는다 — 시간대 없는 값은 믿지 않는다
    return d.timestamp()


_FAMILY_SAID = """WITH RECURSIVE
  up(id, n) AS (SELECT ?, 0 UNION SELECT i.parent_id, up.n + 1 FROM issues i JOIN up ON i.id = up.id
                WHERE i.parent_id IS NOT NULL AND up.n < 32),
  dn(id) AS (SELECT ? UNION SELECT i.id FROM issues i JOIN dn ON i.parent_id = dn.id)
SELECT received_at FROM won_messages WHERE linked_issue_id IN (SELECT id FROM up UNION SELECT id FROM dn)"""


def _said_times(conn, issue):
    """그 이슈 가족(같은 이슈 · 조상 · 자손 — parent_id)에 연결된 사용자 말 시각 목록(시간대 있는 것만). 형제 이슈 · 연결 안 된 말
    (link 없음 · none)은 다른 이야기라 안 셈."""
    return [t for t in (_epoch(r[0]) for r in conn.execute(_FAMILY_SAID, (issue, issue))) if t is not None]


def live(cfg, now, wait_max, run_quiet, run_max, timeout=1.0, said_grace=None):
    """장부 기록으로 확실한 「지금」 → {이슈 번호: "w" | "b"}(읽기만 · 못 읽거나 칸이 없으면 빈 사전).
      w 답 기다림   decisions 의 status='대기'(Mindshare 가 사용자 답을 기다리는 결정 · '보류'는 사용자가 미룬 것이라 뺌) · 물은 지 wait_max 안 ·
                    said_grace 를 주면: 물은 뒤(폰으로 다시 보냈으면 그 뒤 · sent_at) 그 이슈 가족에 연결된 사용자 말(won_messages · Mindshare
                    턴 끝 훅이 사용자 말마다 이슈에 연결해 적는다)이 있고 그 말에서 said_grace 가 지났으면 끈다 — 대화로 답했는데 Claude 가 장부에
                    답을 안 적은 결정이 wait_max 까지 남지 않게(2026-12-16). 말 뒤 새로 물은 결정은 제 시각으로 다시 켠다
      b 뒤에서 작업 중  runs 의 ended_at 이 비었고 · 일꾼이 실제로 시작했고(worker_started_at · 자리 기다리는 실행은 뺌) · 살아 있음 기록
                    (heartbeat_at · 60초마다)이 run_quiet 안 · 시작한 지 run_max 안 — 강제 종료된 일꾼은 기록이 멈춰 run_quiet 뒤 꺼진다"""
    db = (cfg or {}).get("db")
    if not isinstance(db, str) or not os.path.isfile(db):
        return {}
    try:
        conn = open_ro(db, timeout=timeout)
    except sqlite3.Error:
        return {}
    out = {}
    try:
        dcols = {r[1] for r in conn.execute("PRAGMA table_info(decisions)")}
        if {"issue_id", "status", "created_at"} <= dcols:
            asked = {}
            for r in conn.execute("SELECT issue_id, created_at, %s FROM decisions WHERE status='대기'"
                                  % ("sent_at" if "sent_at" in dcols else "NULL")):
                t = _epoch(r[1])
                if isinstance(r[0], str) and t is not None and 0 <= now - t < wait_max:
                    asked.setdefault(r[0], []).append(max(t, _epoch(r[2]) or t))
            check = False                 # 사용자 말 표 · 부모 칸이 없는 장부는 예전 규칙(장부 해제 · wait_max)
            if asked and said_grace is not None:
                mcols = {r[1] for r in conn.execute("PRAGMA table_info(won_messages)")}
                icols = {r[1] for r in conn.execute("PRAGMA table_info(issues)")}
                check = {"received_at", "linked_issue_id"} <= mcols and {"id", "parent_id"} <= icols
            for issue, times in asked.items():
                if check:
                    try:
                        heard = _said_times(conn, issue)
                    except sqlite3.Error:      # 재귀 질의를 못 하는 옛 SQLite 등 — 그 결정은 예전 규칙(일꾼 빛까지 잃지 않게)
                        heard = []
                    if all(any(a < m <= now - said_grace for m in heard) for a in times):
                        continue          # 그 이슈의 열린 결정 모두 — 물은 뒤 그 이슈 이야기를 들은 지 said_grace 가 지남
                out[issue] = "w"
        rcols = {r[1] for r in conn.execute("PRAGMA table_info(runs)")}
        if {"issue_id", "started_at", "ended_at", "heartbeat_at", "worker_started_at"} <= rcols:
            for r in conn.execute("SELECT issue_id, started_at, heartbeat_at FROM runs "
                                  "WHERE ended_at IS NULL AND worker_started_at IS NOT NULL"):
                s, h = _epoch(r[1]), _epoch(r[2])
                if isinstance(r[0], str) and s is not None and h is not None and now - s < run_max \
                        and -60 < now - h < run_quiet and r[0] not in out:
                    out[r[0]] = "b"
    except sqlite3.Error:
        return {}
    finally:
        conn.close()
    return out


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
