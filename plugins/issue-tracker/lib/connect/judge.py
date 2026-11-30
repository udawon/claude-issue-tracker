"""judge — 어느 연결 대상에서 읽었든 같은 규칙으로 잊힘을 판정한다(시제품 · connect-any).

공통 기록(record) 한 장 = 이슈 하나:
  key(그 대상 안에서 유일) · title · closed(bool) · parent(key|None) · detached(bool) ·
  last('YYYY-MM-DD'|None · 그 대상이 아는 「마지막으로 손댄 날」) · last_basis · status(원래 낱말) ·
  waits[ {kind:'date', what:날짜} | {kind:'issue', what:key} | {kind:'external', what, open:bool, met_at} ] ·
  stalled(원래 상태 낱말이 멈춤을 뜻하지만 기다리는 것이 안 적힌 경우 — 보이기만 함)

규칙(세 체계 차이를 하나로 고른 것 — 이유는 보고서 1절):
  ① 문턱: 진행 0~7일 · 잊혀져가는 8~14일 · 잊혀진 15일부터(세 체계 공통 · 사용자 확정 8)
  ② 마지막 활동일: 대상이 준 날짜. 열린 이슈는 **창에 그려지는 자기 아래 이슈의 가장 늦은 날까지 올린다**
     (떼어 낸 서브는 연결 대상이 parent 를 비워 넘긴다 — 그리는 나무와 올리는 나무가 늘 같게)
     (플러그인·Mindshare 는 쓸 때 이미 올림 · PMCC 이슈 창만 안 올렸다 — 팀원 배포 준비 검증에서 「날마다 서브를
      다루는 메인이 8일째 잊혀져가는」 실측)
  ③ 보류 = 무엇을 기다리는지 적혀 있고 아직 안 채워짐. 상태 낱말(blocked·보류·연기·waiting)만으로는 보류가 아니다
     (PMCC 11/29 실측: 상태만 근거인 보류 12건 중 8건이 33~93일 조용히 숨음)
  ④ 7일 안에 손댄 이슈는 기다림이 있어도 진행 — 기다림은 hold_reasons 로 표시만 한다(PMCC 11/29 기본값)
  ⑤ 조건이 채워지면 채워진 날과 마지막 활동일 중 늦은 날부터 다시 센다
  ⑥ 깨진 조건(없는 이슈 · 자기 자신 · 서로 기다림 · 없는 날짜)은 기다림이 아니다 — broken_conditions 로 보인다
표준 라이브러리만 · 3.9 문법.
"""
from __future__ import annotations

import datetime as dt
import re

ST_DONE, ST_RUN, ST_HOLD, ST_FADING, ST_GONE = "끝남", "진행", "보류", "잊혀져가는", "잊혀진"
STATE_ORDER = (ST_DONE, ST_RUN, ST_HOLD, ST_FADING, ST_GONE)
FORGOTTEN = (ST_FADING, ST_GONE)
RUN_MAX_DAYS, FADING_MAX_DAYS = 7, 14
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def valid_date(s) -> bool:
    if not isinstance(s, str) or not _DATE.match(s):
        return False
    try:
        dt.date.fromisoformat(s)
    except ValueError:
        return False
    return True


def days_between(a: str, b: str) -> int:
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days


def by_days(days: int) -> str:
    if days <= RUN_MAX_DAYS:
        return ST_RUN
    return ST_FADING if days <= FADING_MAX_DAYS else ST_GONE


def _children(recs: dict) -> dict:
    kids = {}
    for k, r in recs.items():
        p = r.get("parent")
        if p and p != k and p in recs:      # 올림은 창에 그려지는 부모 줄 그대로(떼어 낸 서브는 대상이 parent 를 비워 준다)
            kids.setdefault(p, []).append(k)
    return kids


def judge(records: list, today: str) -> dict:
    recs = {}
    for r in records:
        recs.setdefault(r["key"], r)          # 같은 key 는 첫 장만(대상 쪽이 경고를 낸다)
    kids = _children(recs)

    def own_last(k):
        d = recs[k].get("last")
        return min(d, today) if valid_date(d) else None

    # ② 아래로 내려가며 가장 늦은 날(고리 방어 — 이미 본 마디는 다시 안 감)
    sub_last = {}

    def deepest(k):
        if k in sub_last:
            return sub_last[k]
        best, seen, stack = None, {k}, list(kids.get(k, []))
        while stack:
            n = stack.pop()
            if n in seen:
                continue
            seen.add(n)
            d = own_last(n)
            if d and (best is None or d > best):
                best = d
            stack.extend(kids.get(n, []))
        sub_last[k] = best
        return best

    def is_closed(k):
        return bool(recs[k].get("closed"))

    deps = {}
    for k, r in recs.items():
        if not is_closed(k):
            deps[k] = [w["what"] for w in r.get("waits") or [] if w.get("kind") == "issue"
                       and w.get("what") in recs and w.get("what") != k and not is_closed(w["what"])]

    def waits_back(src, dst):
        seen, stack = set(), [src]
        while stack:
            n = stack.pop()
            if n == dst:
                return True
            if n in seen:
                continue
            seen.add(n)
            stack.extend(deps.get(n, []))
        return False

    out = {}
    for k, r in recs.items():
        last, basis = own_last(k), r.get("last_basis") or ""
        rec = {"hold_reasons": [], "broken_conditions": []}
        if last is None:
            last, basis, rec["no_date"] = today, "날짜 없음", True
        if is_closed(k):
            rec.update(state=ST_DONE, days=max(0, days_between(last, today)), last=last, last_basis=basis,
                       since=last, since_basis="마지막 활동")
            out[k] = rec
            continue
        d = deepest(k)
        if d and d > last:
            last, basis = d, "서브 활동"
        holds, met = rec["hold_reasons"], []
        for w in r.get("waits") or []:
            kind, what = w.get("kind"), w.get("what")
            if kind == "date":
                if not valid_date(what):
                    rec["broken_conditions"].append(str(what))
                elif what > today:
                    holds.append({"src": "date", "what": what})
                else:
                    met.append(what)
            elif kind == "issue":
                if what == k or what not in recs:
                    rec["broken_conditions"].append(str(what))
                elif is_closed(what):
                    m = own_last(what)
                    if m:
                        met.append(m)
                elif waits_back(what, k):
                    rec["broken_conditions"].append("LOOP:" + str(what))
                else:
                    holds.append({"src": "issue", "what": what})
            elif kind == "external":
                if w.get("open"):
                    holds.append({"src": w.get("src") or "external", "what": what})
                elif valid_date(w.get("met_at")):
                    met.append(w["met_at"])
            else:
                rec["broken_conditions"].append(str(what))
        since, since_basis = last, "마지막 활동"
        met = [m for m in met if m <= today]
        if met and max(met) > since:
            since, since_basis = max(met), "조건 채워진 날"
        days = max(0, days_between(since, today))
        if days <= RUN_MAX_DAYS:
            state = ST_RUN
        elif holds:
            state = ST_HOLD
        else:
            state = by_days(days)
        rec.update(state=state, days=days, last=last, last_basis=basis, since=since, since_basis=since_basis)
        if r.get("stalled"):
            rec["stalled"] = r["stalled"]
        out[k] = rec
    return out
