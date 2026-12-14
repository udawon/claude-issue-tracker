"""close_ask — 끝난 것 같은 열린 이슈를 묶어 한 번에 묻기 · 날짜를 적은 보류는 그날 알리기(0.12.0 · 2026-12-14 사용자 결정 「가」).

왜(2026-12-14 조사): 이 추적기에는 일이 끝났음을 스스로 알아채는 기능이 없었다. 닫는 길은 issues_core.update_issue 하나이고, 규칙 3번이
「사용자가 끝났다고 분명히 말한 이슈만 상태를 바꾼다」라서 Claude 가 일을 마쳐도 닫지 않는다(그 규칙은 그대로 둔다). 사용자가 다음 일로
넘어가면 아무도 닫지 않아 끝난 일이 열린 채 쌓였다. 「12/11 에 볼 것」처럼 날짜를 정한 일도 그날 알려 주는 길이 없었다.
결정 「가」: 이슈 정리 때와 하루 첫 대화 때 끝난 것 같은 열린 이슈를 골라 「이 N건 닫을까요?」를 한 번에 묻고, 사용자 한 번 답으로
닫는다. 날짜를 정한 일은 그날 알린다.

나눈 일:
  · 후보 고르기(candidates · 순수 함수)는 이 파일이, 묻기와 닫기는 Claude 가 한다. 이 파일은 자동으로 닫지 않는다. 닫기는 사용자가 답한 뒤
    Claude 가 issue_update 로 한다(닫는 길은 여전히 하나 · 열린 아래 일이 생겼으면 평소 닫기 가르기 그대로). 「답한 뒤에만」은 규약이다
    (도구 앞 관문 없음 · issue_update 의 닫기는 전부터 규칙 3번 규약뿐).
  · 후보 신호 셋(이 폴더 · 열린 이슈 · 열린 아래 일이 없음 · 기다리는 보류가 아님):
      kids  = 아래 일이 있고 모두 닫혔고 하나 이상은 끝남(전부 취소면 아님 · 일을 그만둔 것이지 끝낸 것이 아니다)
      ready = Claude 가 issue_update(ready=true)로 「일을 마치고 확인을 기다림」을 적었고 그 뒤 손대지 않음(rdy ≥ t1)
      stale = 진행 상태로 STALE_DAYS 일째부터 손대지 않음(issues_core.classify 의 날 수 · 잊혀진 문턱 15일과 같다)
    처음 설계는 「메모에 닫기 예고 낱말」이었으나 이 추적기 기록에는 메모 칸이 없다(말 · 답 글을 안 남김). 그래서 Claude 가 일을 마친 순간
    표시를 남기는 ready 로 바꿨다. 8~14일(잊혀져가는)을 넣지 않은 까닭: 잠시 쉬는 일까지 「닫을까요」로 물으면 목록이 길어지고, 그 구간은
    이미 잊힘 알림이 알린다.
  · 「아직 안 끝났어」(keep): 적은 날과 그 이슈 자신의 모습(제목 · 상태 · 부모 · 보류 · 확인 표시 · 파생 표시의 지문)을 적어 두고,
    KEEP_DAYS 일이 지나거나 그 모습이 바뀌기 전에는 묻지 않는다. 손댄 시각(t1)으로 묶지 않는 까닭(검증 2026-12-14 A): 서브를 만들거나
    끝내면 위 메인의 손댄 시각도 옮겨져(_touch_above), 서브를 차례로 끝내는 긴 메인이 「아직」 다음 날부터 날마다 다시 물렸다.
    그 이슈 자신이 바뀌면(사용자가 그 이슈를 다시 다룸 · Claude 가 새로 「확인을 기다림」을 적음) 새 신호라 바로 다시 묻는다.
    keep 은 손댄 날을 옮기지 않는다(옮기면 잊힘 알림이 가려진다). 7일인 까닭: 진행 문턱(0~7일)과 같은 한 주 · 끝난 메인이 그보다 오래 열려
    있지 않게. 14일이면 긴 메인을 덜 묻지만 정말 끝난 메인도 두 주를 더 연다.
  · 오늘 볼 일(due): 이미 있는 「날짜까지 보류」(hold.until = 날짜)를 넓혀 쓴다. 그날을 포함해 8일(지난 날 수 0~DUE_DAYS) 동안, 그날 뒤로
    손대지 않았으면 알린다(그 뒤는 잊힘 알림 몫 · 8일째부터 잊혀져가는). 새 날짜 칸을 만들지 않은 까닭: 옛 판도 그대로 읽고, 「그날까지 조용히 · 그날부터 다시」가
    보류 기한의 뜻과 같다. 메모 글에서 날짜를 뽑지 않는다(오탐).
  · 하루 한 번: 폴더 이름마다 하루 첫 대화 자리를 쓴 날(slot)과 그날 물은 이슈(day · asked)를 따로 적는다. 세션 시작은 그날 한 번만
    묻고(slot), 어느 길로 묻든 그날 이미 물은 이슈는 다시 싣지 않는다(「아니오」·「나중에」 한 날은 다시 안 물음 · 「나중에」나 답 없음은 다음 날
    다시). 둘을 가른 까닭: 정리 끝에 붙는 물음(오늘 볼 일은 안 실음)이 그날 자리를 써 버리면 그날 볼 일을 못 알린다. 물을 것이 없으면 쓰지 않는다.
  · 기록: issues.json 의 closing[<폴더 이름>] = {slot, day, asked[번호…], keep{번호: {at 적은 시각, own 그 이슈 모습의 지문}}}.
    말 원문 · 제목은 남기지 않는다(지문은 sha256 앞 16자).
  · 끄는 값 ISSUE_TRACKER_CLOSE_ASK=0 이면 닫기 물음(하루 첫 대화 · 정리 끝)을 안 한다. 오늘 볼 일은 사용자가 날짜를 정한 일이라 그대로
    알린다(규칙 글을 끄면 ISSUE_TRACKER_GUIDE=off 둘 다 없음 · 훅이 본다).
표준 라이브러리만 · 3.9.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os

import issues_core as ic

OFF_ENV = "ISSUE_TRACKER_CLOSE_ASK"
OFF = ("0", "false", "off", "no")
KEY = "closing"
HEAD = "[이슈 추적기 · 닫기 후보]"
DUE_HEAD = "[이슈 추적기 · 오늘 볼 일]"
PASTE = "[붙일 글]"
STALE_DAYS = ic.FADING_MAX_DAYS + 1     # 15 = 잊혀진 문턱(judge 규칙 ①)
DUE_DAYS = ic.RUN_MAX_DAYS              # 7 = 지난 날 수 0~7(그날 포함 8일) · 그 뒤는 잊혀져가는(잊힘 알림 몫)
KEEP_DAYS = 7                           # 「아직 안 끝났어」가 그 이슈를 묻지 않는 날 수(적은 날부터 · 그 이슈 자신이 바뀌면 그 전에 풀림)
OWN = ("title", "st", "pa", "hold", "rdy", "dfrom")   # 「그 이슈 자신의 모습」 — 아래 일 작업은 이 칸을 안 바꾼다(손댄 시각 t1 · kids · cw 는 뺌)
SHOW_MAX = 7                            # 한 번에 묻는 수(넘으면 「외 N건은 다음에」 · 센 순서대로)
TITLE_CUT = 28
WHY_READY, WHY_KIDS, WHY_STALE = "ready", "kids", "stale"
_ORDER = {WHY_READY: 0, WHY_KIDS: 1, WHY_STALE: 2}


def asking_off(env=None):
    env = os.environ if env is None else env
    return str(env.get(OFF_ENV, "1")).strip().lower() in OFF


# ─── 기록 자리 ──────────────────────────────────────────────────
def _rec(db, proj, make=False):
    root = db.get(KEY)
    if not isinstance(root, dict):
        if not make:
            return {}
        root = db[KEY] = {}
    st = root.get(proj)
    if not isinstance(st, dict):
        if not make:
            return {}
        st = root[proj] = {}
    return st


def _keeps(db, proj):
    k = _rec(db, proj).get("keep")
    return k if isinstance(k, dict) else {}


def own_mark(it):
    """그 이슈 자신의 모습 지문(OWN 칸만 · 제목 원문을 기록에 따로 남기지 않게 sha256 앞 16자)."""
    raw = json.dumps({k: it.get(k) for k in OWN}, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _kept(it, rec, at):
    """「아직 안 끝났어」가 아직 살아 있나: 적은 꼴이 맞고 · 그 이슈 모습이 그대로이고 · KEEP_DAYS 가 안 지남. 앞 꼴(손댄 시각 글)은 안 믿는다."""
    if not isinstance(rec, dict) or rec.get("own") != own_mark(it):
        return False
    t = ic.parse_t(rec.get("at")) if isinstance(rec.get("at"), str) else None
    return t is not None and ic.days_between(t, at) < KEEP_DAYS


def _asked_today(db, at, proj):
    st = _rec(db, proj)
    if st.get("day") != ic.local_date(at).isoformat() or not isinstance(st.get("asked"), list):
        return set()
    return {n for n in st["asked"] if type(n) is int}


# ─── 후보 ──────────────────────────────────────────────────────
def _below(idx, n):
    """n 아래 모든 일(고리 방어)."""
    out, seen, stack = [], {n}, list(idx.get(n, []))
    while stack:
        c = stack.pop()
        if c["n"] in seen:
            continue
        seen.add(c["n"])
        out.append(c)
        stack.extend(idx.get(c["n"], []))
    return out


def _waiting(it, rec):
    """기다리는 보류인가(앞 날짜까지 · 열린 부모를 기다림) — 사용자가 기다리라고 한 일은 묻지 않는다."""
    return it["st"] == ic.ST_HOLD and rec.get("state") == ic.V_HOLD and rec.get("hold_reason") not in (None, "나중에(조건 없음)")


def _date_hold(it):
    h = it.get("hold")
    u = h.get("until") if isinstance(h, dict) else None
    if it["st"] != ic.ST_HOLD or not isinstance(u, str) or not ic._ok_date(u):
        return None
    return dt.datetime.strptime(u, "%Y-%m-%d").date()


def _ready(it):
    r, t1 = ic.parse_t(it.get("rdy")) if isinstance(it.get("rdy"), str) else None, ic.parse_t(it.get("t1"))
    return bool(r and t1 and r >= t1)


def candidates(db, at, proj, skip=()):
    """이 폴더의 닫기 후보 [{it, why, text}] — 센 신호 순서(ready · kids · stale), 같은 신호 안에서는 오래된 것부터. skip = 뺄 번호."""
    states = ic.classify(db, at)
    idx = ic.kid_index(db)
    keeps = _keeps(db, proj)
    out = []
    for it in db["issues"].values():
        if it.get("proj") != proj or it["st"] in ic.CLOSED or it["n"] in skip:
            continue
        if _kept(it, keeps.get(str(it["n"])), at):
            continue
        rec = states.get(it["n"]) or {}
        if _waiting(it, rec):
            continue
        below = _below(idx, it["n"])
        if any(x["st"] not in ic.CLOSED for x in below):
            continue                                       # 열린 아래 일이 있으면 그 아래 일이 후보다
        if _ready(it):
            why, text = WHY_READY, "일을 마치고 확인을 기다림"
        elif below and any(x["st"] == ic.ST_DONE for x in below):
            why, text = WHY_KIDS, "아래 일 %d개가 모두 끝남" % len(below)
        elif it["st"] == ic.ST_RUN and rec.get("days", 0) >= STALE_DAYS:
            why, text = WHY_STALE, "%d일째 손대지 않음" % rec["days"]
        else:
            continue
        out.append({"it": it, "why": why, "text": text, "days": rec.get("days", 0)})
    out.sort(key=lambda c: (_ORDER[c["why"]], -c["days"], c["it"]["n"]))
    return out


def due_items(db, at, proj):
    """오늘 볼 일 [{it, late}] — 날짜까지 보류였고 그날이 됐거나 DUE_DAYS 일 안으로 지났고, 그날 뒤로 손대지 않은 이 폴더 이슈.
    닫기 후보이기도 하면 후보 쪽에만 싣는다(한 이슈는 한 줄)."""
    today = ic.local_date(at)
    cand = {c["it"]["n"] for c in candidates(db, at, proj)}
    out = []
    for it in db["issues"].values():
        if it.get("proj") != proj or it["st"] in ic.CLOSED or it["n"] in cand:
            continue
        d = _date_hold(it)
        if d is None or d > today or (today - d).days > DUE_DAYS:
            continue
        t1 = ic.parse_t(it.get("t1"))
        if t1 is not None and ic.local_date(t1) >= d:
            continue                                       # 그날 뒤로 이미 다룸
        out.append({"it": it, "late": (today - d).days})
    out.sort(key=lambda d: (-d["late"], d["it"]["n"]))
    return out


# ─── 글 ────────────────────────────────────────────────────────
def _cut(s):
    s = str(s or "")
    return s if len(s) <= TITLE_CUT else s[:TITLE_CUT - 1] + "…"


def _words(tools):
    if tools == "cli":
        return {"close": "`issue-tracker set <이슈 번호> --status 끝남`",
                "keep": '`issue-tracker organize --keep "<이슈 번호>"`(번호마다 --keep 하나)',
                "until": "`issue-tracker set <이슈 번호> --status 보류 --until YYYY-MM-DD`"}
    return {"close": "issue_update(code=<이슈 번호>, status=끝남)", "keep": 'issue_organize(keep=["<이슈 번호>", …])',
            "until": "issue_update(code=<이슈 번호>, status=보류, until=YYYY-MM-DD)"}


def _due_line(dues):
    parts = ["%s(%s)" % (_cut(d["it"]["title"]), "오늘" if d["late"] == 0 else "%d일 지남" % d["late"]) for d in dues[:SHOW_MAX]]
    more = " 외 %d건" % (len(dues) - SHOW_MAX) if len(dues) > SHOW_MAX else ""
    return "[이슈] 오늘 볼 일 %d건: %s%s" % (len(dues), " · ".join(parts), more)


def _question(shown, total):
    n = len(shown)
    lines = ["[이슈] 끝난 것 같은데 아직 열려 있는 이슈가 %d건 있습니다. 닫을까요?" % total]
    lines += ["%d. %s(%s)" % (k, _cut(c["it"]["title"]), c["text"]) for k, c in enumerate(shown, 1)]
    if total > n:
        lines.append("외 %d건은 다음에 여쭙니다." % (total - n))
    if n == 1:
        lines.append("「닫아」 · 「아직 안 끝났어」 · 「나중에」 중에서 답해 주세요.")
    else:
        lines.append("「전부 닫아」 · 번호로 골라 「%s 닫아」 · 「아직 안 끝났어」 · 「나중에」 중에서 답해 주세요."
                     % ("1, %d" % n if n >= 3 else "1"))
    return lines


def block(proj, cands, dues, tools="mcp"):
    """Claude 에게 주는 글: 할 일 · 번호와 이슈 이름의 짝 · [붙일 글] 다음에 사람에게 그대로 붙일 줄들."""
    w = _words(tools)
    shown = cands[:SHOW_MAX]
    head = HEAD if shown else DUE_HEAD
    what = ("끝난 것 같은데 열려 있는 이슈" if shown else "") + (" · " if shown and dues else "") + ("날짜가 된 보류 이슈" if dues else "")
    out = ["%s 이 폴더(%s)의 %s를 사용자에게 알립니다. 사용자의 이번 말에 먼저 답한 뒤, 이번 답 맨 끝에 맨 아래 「붙일 글」 머리표 줄 "
           "다음 줄들을 한 번만 그대로 붙이세요(머리표 줄은 옮기지 않음 · 제목 · 까닭 · 번호는 고치지 않음)." % (head, proj, what)]
    if shown:
        out.append("· 번호와 이슈: " + " · ".join("%d = %s" % (k, c["it"]["code"]) for k, c in enumerate(shown, 1)))
        out.append("· 닫기는 사용자가 답한 뒤에만 합니다. 「전부 닫아」 → 목록의 이슈마다 %s · 번호를 고르면 그 번호만 · 「아직 안 끝났어」"
                   "(전부 또는 번호) → %s 로 적습니다(일주일 동안 묻지 않음) · 「나중에」나 다른 이야기 → 아무것도 하지 않습니다"
                   "(다음 날 첫 대화에서 다시 묻습니다)." % (w["close"], w["keep"]))
        out.append("· 닫은 뒤에는 「[이슈] 닫음 N건(제목 …) · 되돌리려면 「다시 열어」」 한 줄로 알립니다. 도구가 열린 아래 일 가르기 표나 "
                   "물음을 돌려주면 평소 닫기 규칙대로 합니다.")
    if dues:
        out.append("· 오늘 볼 일: " + " · ".join("%s(보류 기한 %s)" % (d["it"]["code"], d["it"]["hold"]["until"]) for d in dues[:SHOW_MAX])
                   + ". 알리기만 합니다. 사용자가 끝났다고 하면 닫고, 다른 날로 미루라고 하면 %s 로 바꿉니다." % w["until"])
    out.append(PASTE)
    if dues:
        out.append(_due_line(dues))
    if shown:
        out += _question(shown, len(cands))
    return "\n".join(out)


# ─── 묻는 때 ────────────────────────────────────────────────────
def _pick(db, at, proj, env, skip=()):
    cands = [] if asking_off(env) else candidates(db, at, proj, skip=skip)
    return cands, due_items(db, at, proj)


def _mark(db, at, proj, cands, slot=False):
    st = _rec(db, proj, make=True)
    today = ic.local_date(at).isoformat()
    asked = _asked_today(db, at, proj)
    if slot:
        st["slot"] = today
    st["day"] = today
    st["asked"] = sorted(asked | {c["it"]["n"] for c in cands[:SHOW_MAX]})
    keeps = _keeps(db, proj)
    if keeps:                                              # 끝났거나 없어졌거나 모습이 바뀌었거나 기한이 지난 「아직」은 버린다
        live = {k: v for k, v in keeps.items()
                if isinstance(db["issues"].get(k), dict) and db["issues"][k]["st"] not in ic.CLOSED
                and _kept(db["issues"][k], v, at)}
        if live:
            st["keep"] = live
        else:
            st.pop("keep", None)


def daily_due(db, at, proj, env=None):
    """하루 첫 대화에 물을 것이 있나(읽기만 · 훅이 쓰기 전에 본다). 그날 이미 물은 이슈는 세지 않는다."""
    if not proj or _rec(db, proj).get("slot") == ic.local_date(at).isoformat():
        return False
    cands, dues = _pick(db, at, proj, env, skip=_asked_today(db, at, proj))
    return bool(cands or dues)


def take_daily(db, at, proj, tools="mcp", env=None):
    """하루 첫 대화: 물을 것이 있으면 그날 몫을 적고 Claude 에게 줄 글 · 아니면 None(쓰지 않음)."""
    if not daily_due(db, at, proj, env):
        return None
    cands, dues = _pick(db, at, proj, env, skip=_asked_today(db, at, proj))
    _mark(db, at, proj, cands, slot=True)
    return block(proj, cands, dues, tools)


def flow_tail(db, at, proj, tools="mcp", env=None):
    """이슈 정리가 끝날 때 붙일 물음(그날 이미 물은 이슈는 뺌 · 오늘 볼 일은 안 붙임 · 끄는 값이면 없음) → "" 또는 "\\n\\n" + 글."""
    if not proj or asking_off(env):
        return ""
    cands = candidates(db, at, proj, skip=_asked_today(db, at, proj))
    if not cands:
        return ""
    _mark(db, at, proj, cands)
    return "\n\n" + block(proj, cands, [], tools)


def on_request(db, at, proj, tools="mcp"):
    """사용자가 청함(issue_organize(closing=true) · organize --closing): 그날 물었어도 지금 후보 전부 · 오늘 볼 일 포함."""
    cands, dues = candidates(db, at, proj), due_items(db, at, proj)
    if not cands and not dues:
        return "[이슈 추적기] 이 폴더(%s)에 끝난 것 같은 열린 이슈도, 오늘 볼 일도 없습니다. 사용자가 청한 것이면 한 줄로만 알리세요." % proj
    _mark(db, at, proj, cands)
    return block(proj, cands, dues, tools)


def keep(db, at, proj, refs, tools="mcp"):
    """「아직 안 끝났어」: 이 폴더의 열린 이슈들을 KEEP_DAYS 일 동안(그 이슈 자신이 바뀌면 그 전까지) 닫기 후보로 묻지 않게 적는다.
    하나라도 틀리면 아무것도 안 적는다."""
    if not isinstance(refs, (list, tuple)):              # 글 하나 · 숫자 하나로 와도 받는다(도구 칸은 목록이지만 막지 않게)
        refs = [refs] if refs not in (None, "") else []
    refs = [str(r).strip() for r in refs if str(r if r is not None else "").strip()]
    errs, got = [], []
    if not refs:
        errs.append("적을 이슈 번호가 없습니다")
    for r in refs:
        it = ic.find(db, r)
        if it is None:
            errs.append("%s: 그런 이슈가 없거나 여럿입니다" % r)
        elif it.get("proj") != proj:
            errs.append("%s: 다른 폴더의 이슈입니다" % r)
        elif it["st"] in ic.CLOSED:
            errs.append("%s: 이미 %s 상태입니다" % (r, it["st"]))
        else:
            got.append(it)
    if errs:
        raise ic.TrackerError("이슈 추적기: 「아직 안 끝났어」를 적지 않았습니다(아무것도 바꾸지 않았습니다). " + " · ".join(errs[:8]) + ".")
    st = _rec(db, proj, make=True)
    k = st.get("keep") if isinstance(st.get("keep"), dict) else {}
    for it in got:
        k[str(it["n"])] = {"at": ic.iso(at), "own": own_mark(it)}
    st["keep"] = k
    return ("[이슈 추적기] 「아직 안 끝났어」로 적었습니다(%s). 이 이슈들은 %d일 동안, 또는 그 이슈 자신을 바꾸기 전까지는 닫기 후보로 "
            "묻지 않습니다. 사용자에게 따로 알리지 않아도 됩니다." % (" · ".join("#%d %s" % (it["n"], _cut(it["title"])) for it in got), KEEP_DAYS))
