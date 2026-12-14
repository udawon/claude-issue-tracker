"""organize — 이미 있는 이슈 정리(ISS-2026-12-09-tracker-self-organize · 사용자 결정 DEC-20261209-278 「가」).

왜(2026-12-09 조사): 플러그인을 켜도 이미 있는 이슈를 스스로 다시 묶는 기능이 없었다. 이미 있는 이슈를 옮기는 길은 사용자가
「○○ 밑으로」라고 할 때 하나뿐이라, 사용자가 이슈를 몇 개 지정하고 메인인지 서브인지 말해야 정리가 시작됐다.
결정 「가」: Claude 가 열린 이슈 전체를 보고 메인·서브 안을 한 번에 만들어 보이고, 사용자가 「좋아」 하거나 고칠 곳만 말하면 그때
옮긴다. 승인 전에는 하나도 옮기지 않는다.

나눈 일:
  · 어느 이슈를 어디로 옮길지(뜻으로 묶기)는 Claude 가 정한다 — 제목만 보고 기계가 묶으면 틀린다. 이 파일은 그 안을 받아 ① 통째로
    따져 보고(고리 · 3단 넘김 · 끝난 이슈 · 다른 폴더) ② 사람에게 보일 꼴로 한 번에 그리고 ③ 「좋아」 뒤 한 번에 옮기고 ④ 한 번 되돌린다.
  · 기록: issues.json 의 org[<폴더 이름>] = {plan(답을 기다리는 안) · undo(마지막 정리 전 모습) · nudge(마지막 제안 · 그때 메인) ·
    nudged(제안을 낸 시각 · 그 흐름의 조용한 접기를 알아보려고 · 한 번 보면 지움)}.
    Mindshare 폴더의 제안 기록은 org["ms:<폴더 열쇠>"](장부에는 쓰지 않는다 · 그 폴더 정리는 Mindshare 명령으로 · ms_turn).
  · 승인 전 안 옮김: 도구는 「보인 안(plan)」만 옮긴다. 훅이 붙는 화면(터미널 · IDE · 앱 Code)에서는 그 안을 보인 그 세션 · 그 폴더
    (전체 경로)의 사람 말이 안 뒤에 와야 옮기기를 허락한다(검증 2026-12-09 결함 ①② · PM 크리티컬). 안에는 표지(id) · 보인 폴더(where)를
    적고, 같은 세션의 PostToolUse 훅이 도구 결과의 표지를 읽어 보인 세션(sid)을 붙인다(stamp). 사람 말이 오면 UserPromptSubmit 이 그 세션
    것일 때만 heard 를 적고(mark_heard), PreToolUse 가 apply 앞에서 대조한다(apply_blocked). 훅이 없는 화면(앱 일반 대화)은 도구 설명의
    규약뿐이다(도구 서버는 훅이 있는 화면인지 모른다 · 이름이 같은 다른 폴더에서 보인 안만 도구가 거절).
  · 제안(nudge): 이 폴더의 부모 없는 열린 메인이 NUDGE_MIN_MAINS 개 이상이면 한 번. 그 뒤로는 그때 없던 메인이 NUDGE_NEW_MAINS 개
    넘게 새로 생기고 하루가 지나야 다시 한다(같은 폴더에 조르지 않게). 안이 답을 기다리는 동안은 하지 않는다.
  · 다른 프로그램이 띄운 자동 작업(issues_core.headless)에서는 보기 · 안 · 옮기기 · 되돌리기 · 제안 모두 하지 않는다(사용자 기준 Q7).
  · 닫기 후보(0.12.0 · lib/close_ask): 정리가 끝날 때(옮김 · 옮길 것 없음 · 접기) 끝난 것 같은 열린 이슈를 한 번에 묻는 글을 결과 끝에
    붙인다(close_tail). 같은 도구의 closing=true 는 지금 후보를 묻는 글 · keep=[번호들] 은 「아직 안 끝났어」를 적는다. 닫기는 하지 않는다
    (사용자가 답한 뒤 Claude 가 issue_update 로).
표준 라이브러리만 · 3.9.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import secrets

import issues_core as ic

TOOL_NAME = "issue_organize"
NUDGE_MIN_MAINS = 5        # 부모 없는 열린 메인이 이만큼이면 한 번 제안(그보다 적으면 목록이 한눈에 들어와 묶어 얻는 것보다 읽는 값이 크다)
NUDGE_NEW_MAINS = 3        # 다시 제안하려면 마지막 제안 때 없던 메인이 이만큼 새로 생겨야 한다
NUDGE_GAP_SEC = 86400      # 그리고 마지막 제안에서 하루가 지나야 한다
PLAN_TTL_SEC = 7 * 86400   # 답을 기다리는 안은 이레 지나면 버린다(오래된 안을 「좋아」 한마디로 옮기지 않게)
VIEW_MAX = 120             # 보기에 싣는 열린 이슈 줄 수 상한(넘으면 최근에 손댄 것부터 · 「외 N개」)
TITLE_CUT = 28             # 사람에게 보일 안의 제목 글자 수
DETAIL_MAX = 160           # 옮긴 뒤 알림 한 줄의 글자 수 상한
KEYS = ("pa", "dfrom", "det", "hold", "cw")       # 옮기기가 바꾸는 칸(되돌리기가 이것만 되살린다 · 손댄 날 t1 은 안 되살림)
TOP_WORDS = ("main", "메인", "top", "맨 위", "맨위", "none", "null", "")

TAG = "itplan-"            # 도구 결과에 싣는 안 표지(PostToolUse 훅이 읽어 그 안에 「보인 세션」을 붙인다 · 영문 · 사람에게 보일 안에는 없음)
_TAG_RE = re.compile(r"itplan-([0-9a-f]{8})")
PLAN_HEAD = "[이슈 정리 안]"
NUDGE_HEAD = "[이슈 추적기 · 정리 제안]"
POINT_HEAD = "[이슈 추적기 · 이슈 정리]"
HEADLESS_TEXT = ("이슈 추적기: 다른 프로그램이 띄운 자동 작업이라 이슈 정리를 하지 않았습니다(보기 · 안 · 옮기기 · 되돌리기 모두). "
                 "정리는 사람이 연 대화에서 합니다.")


# ─── 알아보기 ───────────────────────────────────────────────────
# 「이슈 정리해 줘」류(이슈를 지정하지 않아도). 이슈 낱말 뒤 가까이(같은 줄 · 14자 안)에 정리 낱말이 올 때만 — 「회의록 정리해줘」처럼
# 결과물을 정리하는 말은 새 일이다. 「이슈로 만들고 정리해줘」(이슈로 = 만들기)는 아니다. 틀려도 값이 작다(콕 집는 한 줄이 「맞으면」이라 적음).
_ASK = (
    re.compile(r"(?:이슈|일감)(?!\s*로)[^\n]{0,14}?(?:정리|묶어|묶자|묶을|묶는|재배치|재정리|정돈|구조\s*(?:를|좀)?\s*잡|"
               r"메인\s*[·/와과,]?\s*서브)"),
    re.compile(r"(?i)\b(?:re)?organi[sz]e\b[^\n]{0,24}\bissues?\b|\bissues?\b[^\n]{0,24}\b(?:re)?organi[sz]e\b|"
               r"\b(?:group|clean\s*up|tidy(?:\s*up)?)\b[^\n]{0,16}\bissues?\b"),
)


def asked(prompt):
    """사람 말이 이미 있는 이슈의 정리를 청하는 말로 보이나(글자 규칙 · Claude 가 뜻으로 다시 본다)."""
    s = str(prompt or "")
    if s.lstrip().startswith(ic.NOT_HUMAN_PREFIX):
        return False
    return any(r.search(s) for r in _ASK)


# ─── 기록 자리 ──────────────────────────────────────────────────
def ms_key(folder_key):
    return "ms:%s" % folder_key


def _org(db, key, make=False):
    org = db.get("org")
    if not isinstance(org, dict):
        if not make:
            return {}
        org = db["org"] = {}
    st = org.get(key)
    if not isinstance(st, dict):
        if not make:
            return {}
        st = org[key] = {}
    return st


def _issue(db, n):
    return db["issues"].get(str(n))


def _rows(db, proj):
    """이 폴더의 열린 이슈."""
    return [it for it in db["issues"].values() if it.get("proj") == proj and it["st"] not in ic.CLOSED]


def _roots(db, proj):
    """이 폴더의 부모 없는 열린 메인 = 열린 목록의 맨 위 줄(부모가 없거나, 부모가 끝났거나 다른 폴더)."""
    ids = {it["n"] for it in _rows(db, proj)}
    return [it for it in _rows(db, proj) if it.get("pa") not in ids]


def mains(db, proj):
    return sorted(it["n"] for it in _roots(db, proj))


def _cut(s, n=TITLE_CUT):
    s = str(s or "")
    return s if len(s) <= n else s[:n - 1] + "…"


def _words(tools):
    if tools == "cli":
        return {"view": "`issue-tracker organize`",
                "plan": '`issue-tracker organize --move "<옮길 #번호>=<새 부모 #번호 또는 main>"`(옮길 것마다 --move 하나)',
                "apply": "`issue-tracker organize --apply`", "drop": '`--drop "<#번호>"`',
                "change": '`--change "<#번호>=<새 부모 #번호 또는 main>"`',
                "dismiss": "`issue-tracker organize --dismiss`", "undo": "`issue-tracker organize --undo`"}
    return {"view": "issue_organize()", "plan": 'issue_organize(moves={"<옮길 #번호>": "<새 부모 #번호 또는 main>", …})',
            "apply": "issue_organize(apply=true)", "drop": 'drop=["<#번호>"]', "change": 'change={"<#번호>": "<새 부모 #번호 또는 main>"}',
            "dismiss": "issue_organize(dismiss=true)", "undo": "issue_organize(undo=true)"}


# ─── 안 읽기 · 따지기 ───────────────────────────────────────────
def _pick(db, proj, ref, errs, what):
    """번호(#n · 전체 이름 · 코드명) → 이 폴더의 열린 이슈 또는 None(까닭을 errs 에)."""
    it = ic.find(db, ref)
    if it is None:
        errs.append("%s %s: 그런 이슈가 없거나 여럿입니다" % (what, ref))
    elif it.get("proj") != proj:
        errs.append("%s %s: 다른 폴더의 이슈입니다(이 폴더 이슈끼리만 옮김)" % (what, ref))
    elif it["st"] in ic.CLOSED:
        errs.append("%s %s: 이미 %s 상태입니다(열린 이슈끼리만 옮김)" % (what, ref, it["st"]))
    else:
        return it
    return None


def _target(db, proj, ref, errs):
    """옮길 자리: None(맨 위 · 메인) 또는 이슈 번호 n. 못 읽으면 False(까닭은 errs)."""
    if ref is None or (isinstance(ref, str) and ref.strip().lower() in TOP_WORDS):
        return None
    it = _pick(db, proj, ref, errs, "새 부모")
    return it["n"] if it else False


def _read_moves(db, proj, moves, errs):
    """{번호: 새 부모 번호 | "main"} → {n: 새 부모 n 또는 None}."""
    out = {}
    if moves is None:
        return out
    if not isinstance(moves, dict):
        errs.append("moves 는 {\"#번호\": \"#새 부모\" 또는 \"main\"} 꼴로 줍니다")
        return out
    for k, v in moves.items():
        it = _pick(db, proj, k, errs, "옮길 이슈")
        to = _target(db, proj, v, errs)
        if it is None or to is False:
            continue
        if it["n"] in out and out[it["n"]] != to:
            errs.append("%s: 자리가 둘입니다" % k)
            continue
        out[it["n"]] = to
    return out


def _parent_fn(db, final):
    def up(n):
        if n in final:
            return final[n]
        it = _issue(db, n)
        return it.get("pa") if it else None
    return up


def _depth(db, up, n):
    """up(부모 함수)으로 본 단(1 = 메인). 고리면 None."""
    seen, k, x = set(), 0, n
    while x is not None:
        if x in seen:
            return None
        seen.add(x)
        k += 1
        x = up(x)
        if x is not None and _issue(db, x) is None:
            break
    return k


def _check(db, proj, final):
    """옮긴 뒤 모습을 통째로 본다 → 까닭 목록(비면 됨). 고리 · 3단 넘김(옛 깊은 나무는 지금보다 깊어지지만 않으면 됨)."""
    errs = []
    up = _parent_fn(db, final)
    for n in sorted(final):
        if _depth(db, up, n) is None:
            errs.append("#%d: 자기 아래로 옮기게 되어 고리가 생깁니다" % n)
    if errs:
        return errs
    for it in db["issues"].values():
        if it.get("proj") != proj:
            continue
        new, old = _depth(db, up, it["n"]), ic.level_of(db, it)
        if new is None:                    # 안과 상관없이 기록에 이미 있던 고리(손으로 고친 기록 등) — 위에서 옮길 이슈만 본다
            continue
        if new != old and new > ic.MAX_LEVEL and new > old:
            errs.append("#%d 「%s」가 %d단이 됩니다(메인 · 서브 · 엑스트라 3단까지)" % (it["n"], _cut(it["title"], 16), new))
    return errs


def _no_ops(db, final):
    return {n: to for n, to in final.items() if to != _issue(db, n).get("pa")}


def _refuse(errs):
    raise ic.TrackerError("이슈 추적기: 정리 안을 받지 않았습니다(아무것도 바꾸지 않았습니다). " + " · ".join(errs[:8])
                          + (" 외 %d" % (len(errs) - 8) if len(errs) > 8 else "") + ". 안을 고쳐 다시 주세요.")


# ─── 사람에게 보일 안 ───────────────────────────────────────────
def _from_text(db, n):
    pa = _issue(db, n).get("pa")
    return "메인" if pa is None else "#%d 밑" % pa


def plan_text(db, proj, final):
    """메인별로 묶어 바뀌는 이슈만 한 줄씩(번호 · 짧은 제목 · 지금 자리 → 새 단). 바뀌는 이슈의 새 자리를 보이려고 그 윗일은 머리로만
    싣는다(표시 없음). 그대로인 이슈는 맨 위 줄의 수로만."""
    up = _parent_fn(db, final)
    rows = _rows(db, proj)
    open_ids = {it["n"] for it in rows}
    shown = set()
    for n in final:
        x = n
        while x is not None and x in open_ids and x not in shown:
            shown.add(x)
            x = up(x)
    kids = {}
    for n in shown:
        p = up(n)
        kids.setdefault(p if p in shown else None, []).append(n)
    out = ["%s 이 폴더(%s) 열린 이슈 %d개 · 옮김 %d · 그대로 %d" % (PLAN_HEAD, proj, len(rows), len(final), len(rows) - len(final))]
    stack = [(n, 0) for n in sorted(kids.get(None, []), reverse=True)]
    while stack:
        n, d = stack.pop()
        it = _issue(db, n)
        pad = "  " * d + ("└ " if d else "")
        tail = ""
        if n in final:
            tail = " (지금 %s → %s)" % (_from_text(db, n), ic.level_name(_depth(db, up, n)))
        out.append("%s#%d %s%s" % (pad, n, _cut(it["title"]), tail))
        stack.extend((c, d + 1) for c in sorted(kids.get(n, []), reverse=True))
    first = min(final)
    out.append("좋으면 「좋아」, 고칠 곳이 있으면 그것만 말씀해 주세요(예: 「#%d 따로 둬」). 「좋아」 전에는 하나도 옮기지 않습니다." % first)
    return "\n".join(out)


def _ask_text(tools, plan_id):
    w = _words(tools)
    return ("[이슈 추적기] 위 정리 안을 고치지 말고 그대로 사용자에게 보여 주세요(메시지 하나 · 한 번). 사용자가 답하기 전에는 옮기지 "
            "않습니다. 「좋아」 → %s · 고칠 곳만 말하면 %s 에 %s(그대로 둘 번호) · %s(사용자가 말한 새 자리 · main = 메인) · "
            "「그대로 둬」 → %s. 사용자가 고친 곳 밖은 바꾸지 않습니다. 옮기기는 이 안을 보인 이 대화에서 사용자가 답한 뒤에만 됩니다"
            "(안 표지 %s%s)." % (w["apply"], w["apply"], w["drop"], w["change"], w["dismiss"], TAG, plan_id))


def sid_key(session_id):
    """세션 번호 → 기록에 남길 열쇠(sha256 앞 16자 · 원문은 안 남김 · ms_turn 과 같은 꼴). 없으면 None."""
    s = str(session_id or "").strip()
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16] if s else None


def where_of(folder):
    """폴더 → 기록에 남길 열쇠(실제 경로의 sha256 앞 16자 · registry.folder_key 와 같은 꼴). 이름이 같은 다른 폴더와 가른다."""
    if not folder:
        return None
    try:
        return hashlib.sha256(os.path.realpath(str(folder)).encode("utf-8")).hexdigest()[:16]
    except (TypeError, ValueError, OSError):
        return None


# ─── 보기 · 안 · 옮기기 · 되돌리기 · 접기 ─────────────────────────
def view_text(db, at, proj, tools="mcp"):
    """Claude 에게 주는 이 폴더 열린 이슈 전체(번호 · 단 · 제목 · 들여쓰기 = 아래 일)와 안 만드는 법."""
    w = _words(tools)
    rows = _rows(db, proj)
    if not rows:
        return "[이슈 정리] 이 폴더(%s)에 열린 이슈가 없습니다. 정리할 것이 없습니다." % (proj or "?")
    ids = {it["n"] for it in rows}
    pick = sorted(rows, key=lambda it: (ic.parse_t(it.get("t1")) or at), reverse=True)[:VIEW_MAX]
    keep = {it["n"] for it in pick}
    for it in pick:                                   # 고른 일의 열린 윗일은 함께(부모 없이 아래 일만 실리지 않게)
        x = it.get("pa")
        while x in ids and x not in keep:
            keep.add(x)
            x = _issue(db, x).get("pa")
    kids = {}
    for it in rows:
        if it["n"] in keep:
            kids.setdefault(it.get("pa") if it.get("pa") in keep else None, []).append(it["n"])
    lines, stack = [], [(n, 0) for n in sorted(kids.get(None, []), reverse=True)]
    while stack:
        n, d = stack.pop()
        it = _issue(db, n)
        up = ""
        if d == 0 and it.get("pa") is not None:
            up = " ← #%s 밑(그 이슈는 끝났거나 다른 폴더)" % it["pa"]
        lines.append("%s#%d [%s] %s%s" % ("  " * d, n, ic.level_name(ic.level_of(db, it)), _cut(it["title"], 60), up))
        stack.extend((c, d + 1) for c in sorted(kids.get(n, []), reverse=True))
    more = len(rows) - len(keep)
    out = ["[이슈 정리] 이 폴더(%s)의 열린 이슈 %d개(메인 %d) · 번호 [단] 제목 · 들여쓰기 = 아래 일:"
           % (proj, len(rows), len(_roots(db, proj)))] + lines + (["외 %d개(최근에 손대지 않은 것)" % more] if more > 0 else [])
    plan = _live_plan(db, at, proj)
    if plan:
        out.append("답을 기다리는 정리 안이 있습니다(옮김 %d). 사용자가 좋다고 했으면 %s." % (len(plan["moves"]), w["apply"]))
    out += [
        "안 만들기: 「무엇에 관한 일인가」로 묶는다. 같은 대상 · 결과물의 부분 → 그 메인의 서브 · 서브를 하다 생긴 일 → 그 서브 밑 엑스트라 · "
        "3단까지. 같은 일로 보이면 묶고(사용자가 안을 보고 고친다), 관계가 안 보이는 일은 그대로 둔다. 사용자에게 이슈를 하나씩 묻거나 "
        "메인 · 서브를 되묻지 않는다.",
        "%s 로 넘기면 사용자에게 보일 안이 돌아온다(아직 안 옮김). 옮길 것이 없으면 %s 하고, 사용자가 청한 정리면 「묶을 것이 없습니다」 "
        "한 줄만." % (w["plan"], w["dismiss"]),
    ]
    return "\n".join(out)


def _live_plan(db, at, proj):
    plan = _org(db, proj).get("plan")
    if not isinstance(plan, dict) or not isinstance(plan.get("moves"), dict):
        return None
    t = ic.parse_t(plan.get("at"))
    if t is None or (at - t).total_seconds() > PLAN_TTL_SEC:
        return None
    return plan


def register(db, at, proj, moves, tools="mcp", where=None):
    """Claude 의 안을 받아 따지고(틀리면 통째로 거절 · 안도 안 남김) 사람에게 보일 글을 돌려준다. 아무것도 옮기지 않는다.
    안에는 표지(id · 도구 결과에 실음) · 보인 폴더(where · 전체 경로 열쇠)를 적는다. 보인 세션(sid)은 같은 세션의 PostToolUse 훅이 도구
    결과의 표지를 읽어 붙인다(stamp) — 도구 서버는 /clear 뒤의 세션 번호를 모른다(설치본: /clear 가 세션 번호를 새로 짓고 도구 서버는 그대로)."""
    errs = []
    final = _read_moves(db, proj, moves, errs)
    if errs:
        _refuse(errs)
    final = _no_ops(db, final)
    errs = _check(db, proj, final)
    if errs:
        _refuse(errs)
    st = _org(db, proj, make=True)
    if not final:
        quiet = nudge_silent(db, at, proj)
        st.pop("plan", None)
        _baseline(db, at, proj, mains(db, proj))
        return ("[이슈 추적기] 옮길 것이 없습니다(모두 지금 자리 그대로). 사용자가 청한 정리면 「묶을 것이 없습니다」 한 줄만 알리세요."
                + ("" if quiet else close_tail(db, at, proj, tools)))
    st.pop("nudged", None)                                # 안을 보였다 = 사용자와 이야기하는 흐름(조용한 제안 흐름이 아님)
    pid = secrets.token_hex(4)
    st["plan"] = {"at": ic.iso(at), "id": pid, "where": where, "moves": {str(n): to for n, to in final.items()},
                  "from": {str(n): _issue(db, n).get("pa") for n in final}}
    return plan_text(db, proj, final) + "\n" + _ask_text(tools, pid)


def _snap(db):
    """옮기기가 바꿀 수 있는 칸의 모습(모든 폴더 · 닫기 기록을 가진 윗일이 드물게 다른 폴더에 있어도 되돌리게)."""
    return {k: {kk: copy.deepcopy(v.get(kk)) for kk in KEYS} for k, v in db["issues"].items()}


def _move_one(db, n, to, at):
    it = _issue(db, n)
    if to is None:
        ic._detach(db, it, at)            # 맨 위로 = 「메인으로」와 같은 꼴(옛 부모 이름 · 떼어 낸 날 · 「부모가 끝날 때까지」 보류는 채워짐)
    else:
        ic._move(db, it, _issue(db, to), at)


def _apply_final(db, at, proj, final):
    """final 을 한 번에 옮긴다(이미 _check 를 지난 것). 바뀐 이슈의 앞뒤 모습을 돌려준다(되돌리기 기록)."""
    before = _snap(db)
    for n in sorted(final, key=lambda x: (_depth(db, _parent_fn(db, final), x) or 0), reverse=True):
        _move_one(db, n, final[n], at)
    after = _snap(db)
    return [{"n": int(k), "before": before[k], "after": after[k]} for k in sorted(before, key=int) if before[k] != after[k]]


def _detail(final):
    groups = {}
    for n, to in sorted(final.items()):
        groups.setdefault(to, []).append(n)
    parts = ["%s → %s" % ("·".join("#%d" % n for n in ns), "메인" if to is None else "#%d 밑" % to)
             for to, ns in sorted(groups.items(), key=lambda kv: (kv[0] is None, kv[0] or 0))]
    s, shown = "", 0
    for p in parts:
        nxt = p if not s else s + " · " + p
        if len(nxt) > DETAIL_MAX - 60:
            break
        s, shown = nxt, shown + 1
    if shown < len(parts):
        s += " 외 %d묶음" % (len(parts) - shown)
    return s


def _target_why(db, it, to):
    """새 부모 to(번호 · None = 메인) 밑으로 it 를 둘 수 없으면 짧은 까닭, 되면 None. 판정은 일반 옮기기와 같은 ic.target_refusal."""
    if to is None:
        return None
    tgt = _issue(db, to)
    if tgt is None:
        return "#%s 없음" % to
    if ic.target_refusal(it, tgt) is None:
        return None
    return "#%d %s" % (tgt["n"], tgt["st"] if tgt["st"] in ic.CLOSED else "다른 폴더")


def _skipped_text(skipped, word):
    return " · %s %d(%s)" % (word, len(skipped), " · ".join("#%d: %s" % (n, why) for n, why in skipped[:10])
                              + (" 외 %d" % (len(skipped) - 10) if len(skipped) > 10 else ""))


def apply(db, at, proj, drop=(), change=None, tools="mcp", where=None):
    """답을 기다리는 안을 한 번에 옮긴다. drop = 그대로 둘 번호(사용자가 「따로」라고 한 것) · change = 사용자가 말한 새 자리.
    안을 보인 뒤 옮길 이슈의 자리가 바뀌었거나 닫혔으면 아무것도 안 바꾸고 거절한다(안을 다시 보인다). 다른 폴더(이름이 같아도)에서 보인
    안은 옮기지 않는다(where). 안을 보인 뒤 새 부모가 끝나거나 취소됐으면 그 항목만 안 옮기고 까닭을 알린다(일반 옮기기와 같은 검사 ·
    검증 2026-12-09 결함 ④ · 나머지는 사용자가 본 그대로라 옮긴다)."""
    w = _words(tools)
    plan = _live_plan(db, at, proj)
    if not plan:
        raise ic.TrackerError("이슈 추적기: 답을 기다리는 정리 안이 없습니다(없거나 이레가 지나 버렸습니다). 아무것도 옮기지 않았습니다. "
                              "%s 로 안을 다시 만들어 사용자에게 보이세요." % w["view"])
    if where and plan.get("where") and plan["where"] != where:
        raise ic.TrackerError("이슈 추적기: 이 정리 안은 이름이 같은 다른 폴더에서 보인 안이라 여기서 옮기지 않았습니다(아무것도 바꾸지 "
                              "않았습니다). 이 폴더에서 %s 로 안을 다시 만들어 사용자에게 보이세요." % w["view"])
    errs, final, skipped = [], {}, []
    for k, to in plan["moves"].items():
        it = _issue(db, k)
        was = plan.get("from", {}).get(k)
        if it is None or it["st"] in ic.CLOSED or it.get("proj") != proj:
            errs.append("#%s: 안을 보인 뒤 닫혔거나 없어졌습니다" % k)
        elif it.get("pa") != was:
            errs.append("#%s: 안을 보인 뒤 자리가 바뀌었습니다" % k)
        else:
            why = _target_why(db, it, to)
            if why:
                skipped.append((int(k), "새 부모 " + why))
            else:
                final[int(k)] = to
    if errs:
        raise ic.TrackerError("이슈 추적기: 정리 안을 옮기지 않았습니다(아무것도 바꾸지 않았습니다). " + " · ".join(errs)
                              + ". %s 로 안을 다시 만들어 사용자에게 보이세요." % w["view"])
    if isinstance(drop, str):
        drop = [drop]
    for ref in drop or ():
        it = _pick(db, proj, ref, errs, "그대로 둘 이슈")
        if it is not None:
            final.pop(it["n"], None)
    final.update(_read_moves(db, proj, change, errs))
    if errs:
        _refuse(errs)
    final = _no_ops(db, final)
    errs = _check(db, proj, final)
    if errs:
        _refuse(errs)
    st = _org(db, proj, make=True)
    st.pop("plan", None)
    skip = _skipped_text(skipped, "안 옮김") if skipped else ""
    if not final:
        _baseline(db, at, proj, mains(db, proj))
        return ("[이슈] 정리할 것이 없어 아무것도 옮기지 않았습니다%s\n[이슈 추적기] 위 한 줄을 사용자에게 그대로 알리세요." % skip
                + close_tail(db, at, proj, tools))
    items = _apply_final(db, at, proj, final)
    st["undo"] = {"at": ic.iso(at), "items": items}
    _baseline(db, at, proj, mains(db, proj))
    return ("[이슈] 정리했습니다 · 옮김 %d(%s)%s · 되돌리려면 「정리 되돌려」\n[이슈 추적기] 위 한 줄을 사용자에게 그대로 알리세요. "
            "「정리 되돌려」면 %s." % (len(final), _detail(final), skip, w["undo"]) + close_tail(db, at, proj, tools))


def undo(db, at, proj, tools="mcp"):
    """마지막 정리를 되돌린다(한 번). 정리 뒤에 다시 옮기거나 바꾼 이슈는 건드리지 않고 알린다. 되돌린 모습에 고리나 3단 넘김이
    생기면 아무것도 안 바꾸고 거절한다. 옛 부모가 그 사이 끝났거나 취소됐으면 그 이슈는 끝난 이슈 밑으로 돌려놓지 않고 지금 자리에 둔다
    (일반 옮기기와 같은 검사 · 검증 2026-12-09 결함 ⑥ · 맨 위로 올리지 않는 까닭: 사용자가 가진 적 없는 세 번째 모습을 만들지 않는다 ·
    한 줄에 이름을 대므로 「메인으로」·「○○ 밑으로」 한마디로 고친다)."""
    st = _org(db, proj)
    rec = st.get("undo") if isinstance(st, dict) else None
    if not isinstance(rec, dict) or not isinstance(rec.get("items"), list):
        raise ic.TrackerError("이슈 추적기: 되돌릴 정리가 없습니다(이 폴더에서 정리한 적이 없거나 이미 되돌렸습니다). 아무것도 바꾸지 않았습니다.")
    back, left, stay = [], [], []
    for r in rec["items"]:
        it = _issue(db, r.get("n"))
        if it is None or not isinstance(r.get("after"), dict) or not isinstance(r.get("before"), dict):
            continue
        now_v = {kk: it.get(kk) for kk in KEYS}
        old_pa = r["before"].get("pa")
        if json.dumps(now_v, sort_keys=True) != json.dumps(r["after"], sort_keys=True):
            left.append(it["n"])           # 정리 뒤에 다시 옮기거나 바꿨다 — 건드리지 않는다
        else:
            why = _target_why(db, it, old_pa) if old_pa != it.get("pa") and it["st"] not in ic.CLOSED else None
            if why:
                stay.append((it["n"], "옛 부모 " + why))   # 끝난 · 취소된 옛 부모 밑으로는 안 돌려놓음
            else:
                back.append(r)
    # 되살릴 부모 칸으로 본 모습을 옮기기와 같은 규칙으로 따진다(고리 · 3단 넘김). 다른 칸은 모양에 안 닿는다
    errs = _check(db, proj, {r["n"]: r["before"].get("pa") for r in back})
    if errs:
        raise ic.TrackerError("이슈 추적기: 그 뒤에 바뀐 것과 겹쳐 되돌리지 않았습니다(아무것도 바꾸지 않았습니다). " + " · ".join(errs[:4]))
    for r in back:
        dst = _issue(db, r["n"])
        for kk in KEYS:
            if r["before"].get(kk) is None:
                dst.pop(kk, None)
            else:
                dst[kk] = copy.deepcopy(r["before"][kk])
        if dst["st"] not in ic.CLOSED:
            dst["t1"] = ic.iso(at)
    back = [r["n"] for r in back]
    st.pop("undo", None)
    line = "[이슈] 정리를 되돌렸습니다 · 제자리로 %d" % len(back)
    if back:
        line += "(%s)" % ("·".join("#%d" % n for n in back[:20]) + (" 외" if len(back) > 20 else ""))
    if left:
        line += " · 그 뒤 다시 옮겨 그대로 둠 %d(%s)" % (len(left), "·".join("#%d" % n for n in left[:10]))
    if stay:
        line += _skipped_text(stay, "지금 자리 그대로")
    return line + "\n[이슈 추적기] 위 한 줄을 사용자에게 그대로 알리세요."


def dismiss(db, at, proj, tools="mcp"):
    """안을 접는다(사용자가 「그대로 둬」 · Claude 가 묶을 것을 못 찾음). 지금 메인을 기준으로 다시 조르지 않는다."""
    quiet = nudge_silent(db, at, proj)                    # 안을 지우기 전에 본다(안을 본 뒤 「그대로 둬」는 이야기 흐름)
    _org(db, proj, make=True).pop("plan", None)
    _baseline(db, at, proj, mains(db, proj))
    return ("[이슈 추적기] 정리 안을 접었습니다(아무것도 옮기지 않음). 이 폴더에 새 메인 이슈가 %d개 넘게 쌓이기 전에는 다시 제안하지 "
            "않습니다. 사용자가 청한 정리였으면 한 줄로만 알리세요." % (NUDGE_NEW_MAINS - 1)
            + ("" if quiet else close_tail(db, at, proj, tools)))


def run(store, at, proj, args, tools="mcp", where=None):
    """도구 · 터미널 명령의 본체. 보기는 읽기만, 나머지는 기록 하나를 잠그고 바꾼다. where = 부른 폴더의 전체 경로 열쇠(where_of)."""
    args = args if isinstance(args, dict) else {}
    if args.get("closing") or args.get("keep"):   # 닫기 후보(lib/close_ask · 0.12.0): 지금 후보를 묻는 글 · 「아직 안 끝났어」 적기
        import close_ask as CA
        with store.tx() as db:
            if args.get("keep"):
                return CA.keep(db, at, proj, args.get("keep"), tools)
            return CA.on_request(db, at, proj, tools)
    if args.get("undo"):
        with store.tx() as db:
            return undo(db, at, proj, tools)
    if args.get("dismiss"):
        with store.tx() as db:
            return dismiss(db, at, proj, tools)
    if args.get("apply"):
        with store.tx() as db:
            return apply(db, at, proj, drop=args.get("drop") or (), change=args.get("change"), tools=tools, where=where)
    if args.get("moves") is not None:
        with store.tx() as db:
            return register(db, at, proj, args.get("moves"), tools, where=where)
    return view_text(store.load(), at, proj, tools)


# ─── 승인 전 안 옮김(훅) ────────────────────────────────────────
# 검증 2026-12-09 결함 ①②(PM 크리티컬): 「사람이 답했다」가 폴더 이름 단위라 같은 폴더의 다른 대화 · 이름이 같은 다른 폴더 · claude -p
# 자동 작업의 말로도 관문이 열렸다. 이제 안을 보인 그 세션 · 그 폴더(전체 경로)의 사람 말만 연다. 사람 말 판정은 훅이 하고(follow.why_machine
# = issues_core.machine_session · 자동 작업 판정과 한 함수), 여기서는 세션 · 폴더 열쇠만 맞춘다.
def tags_in(obj):
    """도구 결과(문자열이든 내용 덩어리 목록이든)에 실린 안 표지들."""
    try:
        text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        text = str(obj)
    return _TAG_RE.findall(text or "")


def stamp(db, plan_id, session_id):
    """표지가 plan_id 인 답 기다리는 안에 「보인 세션」을 붙인다(처음 한 번만 · 다른 세션이 덮지 못함) → 붙였나."""
    sid = sid_key(session_id)
    if not sid or not plan_id:
        return False
    for st in (db.get("org") or {}).values():
        plan = st.get("plan") if isinstance(st, dict) else None
        if isinstance(plan, dict) and plan.get("id") == plan_id and not plan.get("sid"):
            plan["sid"] = sid
            return True
    return False


def _same_place(plan, sid, where):
    return bool(sid) and plan.get("sid") == sid and not (where and plan.get("where") and plan["where"] != where)


def mark_heard(db, at, proj, session_id, where=None):
    """사람 말이 왔다: 그 말이 안을 보인 그 세션 · 그 폴더의 것이고 안보다 늦으면 답을 받을 수 있게 적는다 → 적었나."""
    plan = _live_plan(db, at, proj)
    sid = sid_key(session_id)
    if not plan or plan.get("heard") or not _same_place(plan, sid, where):
        return False
    t = ic.parse_t(plan.get("at"))
    if t is None or t >= at:
        return False
    plan["heard"] = {"at": ic.iso(at), "sid": sid}
    return True


def heard_pending(db, at, proj, session_id, where=None):
    """이 세션의 사람 말을 적을 안이 있나(훅이 쓰기 전에 읽기만으로 본다)."""
    plan = _live_plan(db, at, proj)
    return bool(plan and not plan.get("heard") and _same_place(plan, sid_key(session_id), where))


def apply_blocked(db, at, proj, session_id, where=None):
    """옮기기를 막을 까닭 또는 None. 안이 없으면 None(도구가 거절한다). 막는 경우: 다른 폴더에서 보인 안 · 보인 세션을 모름(표지를 못 읽음)
    · 다른 대화에서 보인 안 · 그 대화의 사람 말이 안 뒤에 아직 없음."""
    plan = _live_plan(db, at, proj)
    if not plan:
        return None
    sid = sid_key(session_id)
    again = " 이 대화에서 안을 다시 만들어 보여 주고 사용자의 답(「좋아」 또는 고칠 곳)을 받은 뒤에 옮기세요. 답을 받기 전에는 하나도 옮기지 않습니다."
    if where and plan.get("where") and plan["where"] != where:
        return "이슈 추적기: 이 정리 안은 이름이 같은 다른 폴더에서 보인 안입니다." + again
    if not plan.get("sid"):
        return "이슈 추적기: 이 정리 안을 어느 대화에서 보였는지 확인하지 못했습니다." + again
    if plan["sid"] != sid:
        return "이슈 추적기: 이 정리 안은 다른 대화에서 보인 안입니다(그 대화의 사용자 답만 받습니다)." + again
    heard = plan.get("heard")
    if not (isinstance(heard, dict) and heard.get("sid") == sid):
        return ("이슈 추적기: 이 정리 안에 사용자가 아직 답하지 않았습니다. 안을 그대로 보여 주고 사용자의 답(「좋아」 또는 고칠 곳)을 "
                "받은 뒤에 옮기세요. 답을 받기 전에는 하나도 옮기지 않습니다.")
    return None


# ─── 정리 끝의 닫기 물음 ─────────────────────────────────────────
def close_tail(db, at, proj, tools="mcp"):
    """정리가 끝날 때(옮김 · 옮길 것 없음 · 접기) 끝난 것 같은 열린 이슈를 한 번에 묻는 글을 붙인다(lib/close_ask.flow_tail · 0.12.0 사용자
    결정 「가」 · 그날 이미 물은 이슈는 뺌 · 끄는 값 ISSUE_TRACKER_CLOSE_ASK=0 이면 없음). 그 부분이 깨져도 정리 결과는 그대로."""
    try:
        import close_ask as CA
        return CA.flow_tail(db, at, proj, tools)
    except Exception:  # noqa: BLE001
        return ""


def nudge_silent(db, at, proj):
    """정리 제안이 「묶을 것이 없으면 dismiss 만 하고 아무 말도 하지 마세요」라고 한 흐름인가 — 오늘 제안을 냈고(nudged) 그 뒤 보인 안이
    없음. 그러면 정리 끝 닫기 물음을 붙이지 않는다(그날 물은 것으로도 안 적음 · 다음 대화 자리에 맡김 · 검증 2026-12-14 B: 두 글이 한
    결과에 같이 나가 Claude 가 「아무 말도」를 따르면 그날 물음이 조용히 사라졌다). 표시는 한 번 보면 지운다(그 뒤 사용자가 청한 정리는 묻는다)."""
    st = _org(db, proj)
    if not isinstance(st, dict) or "nudged" not in st:
        return False
    v = st.pop("nudged", None)
    t = ic.parse_t(v) if isinstance(v, str) else None
    # 「그 뒤 보인 안이 없음」은 register 가 안을 남길 때 이 표시를 지우는 것으로 지킨다(안이 답을 기다리는 동안은 제안 자체를 안 냄 ·
    # nudge_due). 같은 뜻의 검사를 여기 또 두면 어느 쪽을 지워도 시험이 못 잡아 뺐다(결함 넣기 2026-12-14)
    return t is not None and ic.local_date(t) == ic.local_date(at)


# ─── 제안 ──────────────────────────────────────────────────────
def _baseline(db, at, key, now_mains):
    _org(db, key, make=True)["nudge"] = {"at": ic.iso(at), "mains": list(now_mains)}


def set_baseline(db, at, proj):
    """지금 메인을 제안 기준으로 둔다(처음 켤 때 「예」로 만든 바로 뒤 · 보인 모양을 받았으니 바로 또 권하지 않음)."""
    if proj:
        _baseline(db, at, proj, mains(db, proj))


def nudge_due(db, at, key, now_mains):
    if len(now_mains) < NUDGE_MIN_MAINS:
        return False
    if _live_plan(db, at, key):            # 안이 답을 기다리는 중
        return False
    st = _org(db, key)
    last = st.get("nudge") if isinstance(st, dict) else None
    if not isinstance(last, dict):
        return True
    t = ic.parse_t(last.get("at"))
    seen = set(last.get("mains") or []) if isinstance(last.get("mains"), list) else set()
    if len([m for m in now_mains if m not in seen]) < NUDGE_NEW_MAINS:
        return False
    return t is None or (at - t).total_seconds() >= NUDGE_GAP_SEC


def nudge_text(n, tools="mcp"):
    w = _words(tools)
    return ("%s 이 폴더에 부모 없는 열린 메인 이슈가 %d개입니다. 이번 답에서 사용자 말에 먼저 답한 뒤, 답 끝에 %s 로 열린 이슈 전체를 "
            "보고 묶을 것이 있으면 정리 안을 한 번 보여 주세요(묻지 말고 안을 바로 · 사용자에게 이슈를 하나씩 묻지 않음). 묶을 것이 없으면 "
            "%s 만 하고 아무 말도 하지 마세요. 「좋아」 전에는 옮기지 않습니다." % (NUDGE_HEAD, n, w["view"], w["dismiss"]))


def take_nudge(db, at, proj, tools="mcp"):
    """제안할 때면 기록하고 Claude 에게 줄 글 · 아니면 None(쓰지 않음)."""
    now_mains = mains(db, proj)
    if not nudge_due(db, at, proj, now_mains):
        return None
    _baseline(db, at, proj, now_mains)
    _org(db, proj, make=True)["nudged"] = ic.iso(at)     # 이 제안 흐름의 조용한 접기에는 닫기 물음을 안 붙인다(nudge_silent)
    return nudge_text(len(now_mains), tools)


def ms_take(db, at, folder_key, now_mains):
    """Mindshare 폴더: 제안할 때면 기록하고 True(글은 ms_turn 이 그 폴더 명령으로 짓는다)."""
    key = ms_key(folder_key)
    if not nudge_due(db, at, key, now_mains):
        return False
    _baseline(db, at, key, now_mains)
    return True


# ─── 글 ────────────────────────────────────────────────────────
def point_text(tools="mcp"):
    w = _words(tools)
    return ("%s 이번 말은 이미 있는 이슈의 정리를 청하는 말로 보인다. 맞으면 사용자에게 이슈를 하나씩 묻거나 메인 · 서브를 되묻지 말고 "
            "%s 로 이 폴더 열린 이슈 전체를 보고 정리 안을 한 번에 보인다. 「좋아」 전에는 옮기지 않는다." % (POINT_HEAD, w["view"]))


def refusal_text(base, conn=None, folder=None):
    """이 폴더에서 정리를 거절하는 글: 그 폴더가 다른 곳에 연결돼 있으면 그곳 방식으로 정리하는 법을 붙인다(Mindshare 는 move · split)."""
    kind = (conn or {}).get("kind") if isinstance(conn, dict) else None
    if kind == "mindshare_ledger":
        try:
            import ms_turn as MT
            return base + "\n" + MT.organize_text(MT.front(folder) if folder else None)
        except Exception:  # noqa: BLE001 — 글을 못 지어도 거절은 그대로
            return base
    if kind and kind != "plugin_store":
        return base + " 이슈 정리도 그곳에서 합니다(이 추적기는 그곳 이슈를 읽기만 합니다)."
    return base


TOOL = {
    "name": TOOL_NAME,
    "description": (
        "이 폴더의 이미 있는 이슈를 정리한다(메인 · 서브 · 엑스트라로 다시 묶기). 사용자가 「이슈 정리해 줘」처럼 청하거나 이슈 추적기가 "
        "정리 제안을 줬을 때 쓴다. 사용자가 이슈를 지정하거나 메인 · 서브를 말하지 않아도 된다. 사용자에게 이슈를 하나씩 묻지 않는다.\n"
        "① 인자 없이 부르면 이 폴더 열린 이슈 전체(#번호 [단] 제목)를 돌려준다. ② moves={\"<옮길 #번호>\": \"<새 부모 #번호>\" 또는 "
        "\"main\"}(바뀌는 것만 · main = 메인)로 안을 주면 따져 보고 사용자에게 보일 정리 안 한 덩어리를 돌려준다. 아직 아무것도 옮기지 않는다. 그 안을 고치지 "
        "말고 그대로 보인다. ③ 사용자가 「좋아」라고 하면 apply=true 로 한 번에 옮긴다. 고칠 곳만 말하면 apply=true 에 drop=[그대로 둘 "
        "번호] · change={번호: 새 부모} 를 함께 준다. 사용자가 답하기 전에는 apply 하지 않는다. ④ 「정리 되돌려」면 undo=true(마지막 정리 "
        "한 번). 「그대로 둬」거나 묶을 것이 없으면 dismiss=true. 3단을 넘기거나 고리가 생기는 안 · 끝난 이슈 · 다른 폴더 이슈는 통째로 "
        "거절한다(아무것도 안 바뀜). 정리가 끝나면 끝난 것 같은 열린 이슈를 묻는 글이 결과 끝에 붙을 수 있다.\n"
        "⑤ 닫기 후보: closing=true 면 끝난 것 같은 열린 이슈(아래 일이 모두 끝남 · 일을 마치고 확인을 기다림 · 15일째 손대지 않음)와 "
        "날짜가 된 보류 이슈를 사용자에게 한 번에 물을 글을 돌려준다(아무것도 안 닫음). 사용자가 답한 것만 issue_update(status=끝남) 로 "
        "닫는다. 「아직 안 끝났어」면 keep=[이슈 번호들](일주일 동안 안 물음)."),
    "inputSchema": {"type": "object", "properties": {
        "moves": {"type": "object", "additionalProperties": {"type": "string"},
                  "description": "정리 안: {\"<옮길 이슈 번호>\": \"<새 부모 번호>\" 또는 \"main\"} · 바뀌는 것만"},
        "apply": {"type": "boolean", "description": "사용자가 답한 뒤 보인 안을 옮긴다"},
        "drop": {"type": "array", "items": {"type": "string"}, "description": "apply 때 그대로 둘 번호(사용자가 「따로」라고 한 것)"},
        "change": {"type": "object", "additionalProperties": {"type": "string"},
                   "description": "apply 때 사용자가 말한 새 자리 {번호: 새 부모 번호 또는 \"main\"}"},
        "undo": {"type": "boolean", "description": "마지막 정리를 되돌린다"},
        "dismiss": {"type": "boolean", "description": "정리 안을 접는다(옮기지 않음)"},
        "closing": {"type": "boolean", "description": "끝난 것 같은 열린 이슈를 사용자에게 한 번에 물을 글(아무것도 안 닫음)"},
        "keep": {"type": "array", "items": {"type": "string"},
                 "description": "사용자가 「아직 안 끝났어」라고 한 이슈 번호들(일주일 동안 · 그 이슈 자신이 바뀌기 전까지 닫기 후보로 안 물음)"}}},
}
