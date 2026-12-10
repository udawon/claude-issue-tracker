#!/usr/bin/env python3
"""glow — 이슈 창 「지금 일하는 중」 표시(작업 중 · 뒤에서 작업 중 · 답 기다림). 표준 라이브러리만 · python3.9 호환 · 네트워크 0.

판정(이 파일)과 그리기(window/issue_window.html)를 나눈다. 훅(hooks/hook.py)이 사건을 적고(record), 창 자료 입구
(lib/connect/feed.py)가 10초마다 view() 로 지금 켤 것을 셈해 attach() 로 나무 마디에 붙여 meta.glow 로 싣는다. 창은 그 값만 그린다
— 다른 창(윈도우 창 등)도 같은 meta.glow 를 받으면 같은 표시를 그릴 수 있다.

세 가지(원님 결정 2026-12-03 · ISS-2026-12-03-tracker-active-glow):
  a 작업 중        지금 대화에서 Claude 가 그 이슈로 일하는 중(밝게 · 점이 숨 쉼)
  b 뒤에서 작업 중  뒤에서 도는 담당(백그라운드 에이전트)이 그 이슈로 일하는 중 · 사람이 안 보는 자동 작업(claude -p 등)의 본 대화도 여기
  w 답 기다림       Claude 가 실제로 묻고 답을 기다림(다른 색)
  한 이슈에 둘 이상이면 w > a > b (접힌 가지 색 우선순위와 같은 순서 · PM 결정).

켜고 끄는 사건(1단계 신호 실험 추천 · 실측 근거는 이슈 outbox run-20261203-134401 · run-20261203-140138):
  ┌ 사건(훅)                         ┬ 하는 일
  │ UserPromptSubmit 사람 말          │ 차례 엶 · 그 세션의 답 기다림 모두 끔 · 지금 이슈 = 글 속 첫 이슈 번호(없으면 없음)
  │ UserPromptSubmit 완료 알림         │ 그 담당 끔(어떤 status 든) · 차례 엶 · 지금 이슈 = 끝난 담당의 이슈(없으면 글 속 첫 번호)
  │ UserPromptSubmit 그 밖 기계 글     │ 차례 엶 · 지금 이슈 = 글 속 첫 번호(예약 깨우기 등 · 답 기다림은 그대로)
  │ PostToolUse 모든 도구(본 대화)     │ 차례 엶 · 지금 이슈 = 도구 입력 속 첫 번호(없으면 그대로) · issue_new 는 만든 이름
  │   Agent·Task(백그라운드로 띄움)    │ + 담당 켬(설명 속 첫 번호 · 없으면 띄울 글 앞부분)
  │   SendMessage                     │ + 아는 담당이면 다시 켬(모르면 요약·글 속 첫 번호로)
  │   TaskStop                        │ + 그 담당 끔
  │   AskUserQuestion                 │ + 질문 도구로 건 답 기다림 끔(답함)
  │ PostToolUse(담당 안 · agent_id)   │ 그 담당이 살아 있다는 표시만(본 대화의 지금 이슈는 안 바꿈)
  │ PreToolUse AskUserQuestion        │ 답 기다림 켬(질문 글 속 첫 번호 · 없으면 지금 이슈)
  │ Stop(차례 끝)                     │ 차례 닫음(작업 중 끔) · 마지막 답이 묻는 꼴이면 답 기다림 켬(답 속 첫 번호 · 없으면 지금 이슈)
  │                                   │ · 진행 중 목록(background_tasks)에 없는 담당 끔 · 목록에만 있는 담당 켬(설명 속 번호)
  │ Notification idle_prompt          │ 차례 닫음(입력 기다림 화면 · 끄기만 하는 사건)
  │ PostToolUseFailure(is_interrupt)  │ 차례 닫음(도구가 멈춤) · StopFailure(차례가 오류로 끝남)도 차례 닫음
  │ SessionStart(새 프로그램)          │ 그 세션의 옛 기록을 비움(옛 프로그램의 담당·답 기다림은 끝난 것)
  │ SessionEnd                        │ 그 세션 기록을 지움(전부 끔)
  └ SubagentStop                      ┴ 쓰지 않음(제 백그라운드 일을 남긴 담당에게도 오고 TaskStop 때는 안 옴 · 1단계 실측)
  창이 읽을 때마다(view): claude 프로그램(번호 + 시작 시각)이 사라졌으면 그 세션 전부 끔(강제 종료 · 터미널 닫기 · 1단계 실측
  10초 안) · 그 세션에 10분(QUIET) 사건이 없으면 작업 중 끔 · 그 세션 대화 기록 끝이 「사용자가 멈춤」 줄이면 작업 중 끔(interrupted ·
  2026-12-10 격리 실측: Esc 로 도구·글쓰기를 멈추면 claude 2.1.332 는 Stop · PostToolUseFailure · idle_prompt 를 하나도 안 보내고 85초 동안
  켜져 있었다 — 기록 끝의 「[Request interrupted by user…」 줄만 남는다. 끄기만 하는 안전장치라 기록 꼴이 바뀌면 10분 규칙으로 돌아간다) · 담당은 제 사건이 10분 없거나 띄운 지 6시간이면 끔 ·
  답 기다림은 24시간(WAIT_MAX)이면 끔 · 끝난(끝남·취소) 이슈는 어떤 표시도 안 붙음(attach).
  PMCC 연결(PM 이슈 파일)이면 결정 장부의 열린 결정·확인(items · kind=wait 는 뺌 · 물은 지 24시간 안)도 답 기다림(ledger_waits).

「확실하지 않으면 켜지 않는다」(꺼야 할 때 안 꺼지는 것이 가장 나쁜 실패): 이슈 번호를 못 찾으면 아무 줄도 켜지 않는다(이웃 이슈로 짐작
안 함) · 「진행」 상태 칸만으로는 켜지 않는다(1단계 실측 정밀도 0.139) · 묻는 꼴은 답 끝 세 줄만 보고 「이의 있으시면」 같은 고르기
말은 뺀다(asks). 이슈를 이름(번호)으로 붙이므로 「○○ 밑으로」 옮겨도 빛이 옮긴 줄을 따라간다(자리 번호 A-1 로 붙이지 않음).

남기는 곳: <기록 자리>/glow.json(600 · 폴더 700). 세션 번호 · 담당 번호는 소금 친 지문(sha256 앞 16자)으로만, 프롬프트 · 답 글 ·
도구 입력은 남기지 않는다 — 이슈 번호 · 시각 · claude 프로그램 번호와 시작 시각 · 폴더 열쇠와 이름 · 대화 기록이 있는 폴더 자리와
그 파일 이름의 지문(Esc 확인용 · 파일 이름 = 세션 번호라 이름은 안 남김)만. 이틀 사건이 없는 세션은 지운다.
끄기: ISSUE_TRACKER_GLOW=0 · false · off · no 면 적지도 보이지도 않는다.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import json
import os
import re
import sys
import tempfile
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import oscompat  # noqa: E402  잠금 · 바꿔 쓰기(윈도우)

FILE = "glow.json"
LOCK = ".glow.lock"
QUIET = 600                  # 10분: 그 세션 · 담당에 사건이 없으면 끔(1단계 실측: 실제 작업 중 사건 간격 최대 311초 · 5분이면 한 번 끊김)
AGENT_MAX = 6 * 3600         # 담당은 띄운 지 6시간이면 끔(1단계 추천)
WAIT_MAX = 24 * 3600         # 답 기다림 상한 24시간(장부 결정 253건 해제 시간 · 12시간이면 밤 질문이 출근 전에 꺼짐 · PM 결정)
DROP = 48 * 3600             # 이틀 사건이 없는 세션 기록은 지운다(크기)
SEEN_STEP = 10               # 「살아 있음」 시각은 10초에 한 번만 새로 적는다(도구마다 파일을 쓰지 않게 · 조용해서 끄는 시각이 최대 10초 이를 수 있음 · 늦지는 않음)
SCAN_MAX = 32 * 1024         # 이슈 번호는 도구 입력 · 글 앞 32KB 안에서만 찾는다
OFF = ("0", "false", "off", "no")
KINDS = ("a", "b", "w")
RANK = {"w": 3, "a": 2, "b": 1}
OWN_PREFIX = "mcp__plugin_issue-tracker_tracker__"
AGENT_TOOLS = ("Agent", "Task")
ASK_TOOL = "AskUserQuestion"
LEDGER_SKIP_KINDS = ("wait",)    # 원님 신호 기다림(풀지 않고 미룬 것)은 답을 기다리는 질문이 아니다
CLI_NEW = re.compile(r"issue-tracker[\"']?\s+new\b")
LIVE_SOURCES = ("startup", "resume")   # 새 claude 프로그램이 이 세션을 연 것(compact · clear 는 같은 프로그램)


def enabled(env=None):
    env = os.environ if env is None else env
    return str(env.get("ISSUE_TRACKER_GLOW", "")).strip().lower() not in OFF


def _issue_re():
    import schedules                      # 이슈 번호 꼴의 정본은 예약 칸 한 곳(이 추적기 ISS-YYMMDD-이름 · PMCC ISS-YYYY-MM-DD-이름 · MISC-…)
    return schedules.ISSUE_RE


def first_ref(text):
    """글 속 첫 이슈 번호 · 없으면 None."""
    if not text:
        return None
    m = _issue_re().search(str(text)[:SCAN_MAX])
    return m.group(0) if m else None


def _dump(v):
    try:
        s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    except (TypeError, ValueError):
        s = str(v)
    return s[:SCAN_MAX]


# ─── 묻는 꼴(답 기다림 ①) ─────────────────────────────────────
# 2단계 실험(run-20261203-140138): 옛 글 모양 「?|까요|주십시오|주세요|정해 주|골라 주」 PMCC 정밀도 0.90 · 재현율 0.55.
# 놓친 것은 「「X」라고 하시면 진행하겠습니다」 꼴(PMCC 헌법 §2 말투)과 「결정이 필요한 것이 … 정해야 합니다」 · 확인 부탁.
# 잘못 켠 꼴은 「기다려 주십시오」 · 「이의 있으시면 말씀 주세요」 · 「답하지 않으셔도 됩니다」 · 「여쭙겠습니다」(예고).
# 답 끝 세 줄(코드 · 표 구분 줄 뺌)만 본다 — 본문 중간의 물음은 이미 답한 것일 수 있다(정밀도 우선).
_ASK = re.compile(
    r"[?？]"
    r"|까요"
    r"|주십시오|주세요|주시겠|주실 수|주시면\s*(?:진행|바로|그대로|이어|반영|고치|올리)"
    r"|(?:라고|이라고|고)\s*(?:하시면|말씀하시면|답하시면|해\s*주시면)"
    r"|(?:정해|골라|선택해|결정해|확인해|알려|답해|돌려|눌러|열어|써)\s*(?:주|봐\s*주)"
    r"|(?:결정|선택|확인|답|답변|승인|판단)(?:이|이\s*꼭)?\s*필요"
    r"|(?:정하셔야|고르셔야|정해야|골라야|확인하셔야)\s*(?:합니다|해요)"
    r"|(?:확인|검토|시험|테스트|선택|결정|답변|회신|승인)\s*부탁"
    r"|\b(?:let me know|please (?:confirm|choose|pick|decide|reply|answer|check|review|test|try|approve)|which (?:one|option)|"
    r"should i|shall i|do you want|would you like)\b", re.I)
_NOT_ASK = re.compile(
    r"이의(?:가)?\s*있으시면|필요\s*없으시면|필요하시면|원하시면|답하지\s*않으셔도|답\s*안\s*하셔도|안\s*하셔도\s*됩|"
    r"기다려\s*주|잠시만|여쭙겠|여쭐게|말씀드리겠|알려\s*드리겠|보고드리겠|"
    r"\bif you (?:want|need|prefer|like)\b|\bno need to\b|\bfeel free\b|\bno action needed\b", re.I)
_SENT = re.compile(r"(?<=[.!?。？])\s+|(?<=다\.)|(?<=요\.)")


def asks(text):
    """마지막 답이 사람에게 고르기·확인·정보를 청하는 꼴인가(답 끝 세 줄만 · 고르기 말 · 예고 · 기다려 달라는 말은 뺌)."""
    if not isinstance(text, str) or not text.strip():
        return False
    lines, fence = [], False
    for raw in text[-6000:].splitlines():
        line = raw.strip()
        if line.startswith("```"):
            fence = not fence
            continue
        if fence or not line or re.fullmatch(r"[-=*_|:#>~\s]+", line):
            continue
        lines.append(line)
    for line in lines[-3:]:
        for sent in _SENT.split(line):
            if sent.strip() and _ASK.search(sent) and not _NOT_ASK.search(sent):
                return True
    return False


# ─── 저장 ─────────────────────────────────────────────────────
def empty():
    return {"v": 1, "salt": os.urandom(8).hex(), "sess": {}}


def _path(data_dir):
    return os.path.join(data_dir, FILE)


def load(data_dir):
    try:
        with open(_path(data_dir), encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("sess"), dict) or not isinstance(d.get("salt"), str):
        return None
    return d


def _save(data_dir, d):
    fd, tmp = tempfile.mkstemp(prefix=".glow-", dir=data_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False, separators=(",", ":"))
        os.chmod(tmp, 0o600)
        oscompat.replace(tmp, _path(data_dir))
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


@contextlib.contextmanager
def _tx(data_dir):
    """잠그고 읽어 고친 뒤 통째로 바꿔 쓴다. 깨진 파일은 빈 기록으로 다시 시작한다(빛이 꺼지는 쪽으로 틀린다)."""
    os.makedirs(data_dir, mode=0o700, exist_ok=True)
    with contextlib.suppress(OSError):
        os.chmod(data_dir, 0o700)
    lk = os.open(os.path.join(data_dir, LOCK), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        oscompat.lock(lk)
        d = load(data_dir) or empty()
        box = {"db": d, "write": False}
        yield box
        if box["write"]:
            _save(data_dir, box["db"])
    finally:
        oscompat.unlock(lk)
        os.close(lk)


def fp(db, text):
    return hashlib.sha256((db.get("salt", "") + "|" + str(text)).encode("utf-8")).hexdigest()[:16]


def _now(env=None, at=None):
    if at is not None:
        return float(at)
    env = os.environ if env is None else env
    v = (env.get("ISSUE_TRACKER_NOW") or "").strip()
    if v:
        try:
            d = dt.datetime.fromisoformat(v.replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.astimezone()
            return d.timestamp()
        except ValueError:
            pass
    return time.time()


# ─── 훅 쪽: 사건 하나를 기록에 반영(순수 함수 · 파일 없음) ─────────────────
class Ctx:
    """apply 가 바깥에서 받아야 하는 값(시험이 바꿔 끼운다). 필요할 때만 부른다(도구마다 프로그램 번호를 읽지 않게)."""

    def __init__(self, at, why="", proc=None, folder=None, bg=None):
        self.at = at
        self.why = why                   # UserPromptSubmit: 사람 말이 아니면 그 까닭(follow.why_machine) · 사람 말 = ""
        self.proc = proc or (lambda: (None, None))     # → (claude 프로그램 번호, 시작 시각)
        self.folder = folder or (lambda: (None, None))  # → (폴더 열쇠, 폴더 이름)
        self.bg = bg or (lambda: False)  # → 사람이 안 보는 자동 작업인가(issues_core.headless)


def _new_session(db, sk, ctx):
    pid, pst = ctx.proc()
    key, name = ctx.folder()
    s = {"seen": ctx.at, "open": None, "cur": None, "waits": {}, "agents": {}, "pid": pid, "pst": pst,
         "key": key, "name": name, "bg": bool(ctx.bg())}
    db["sess"][sk] = s
    return s


def _ok_sess(s):
    if not isinstance(s, dict):
        return False
    if not isinstance(s.get("waits"), dict):
        s["waits"] = {}
    if not isinstance(s.get("agents"), dict):
        s["agents"] = {}
    return True


def _touch(obj, at):
    """「살아 있음」 시각 — SEEN_STEP 보다 늦었을 때만 새로 적는다 → 적었으면 True."""
    old = obj.get("seen")
    if not isinstance(old, (int, float)) or at - old >= SEEN_STEP or at < old:
        obj["seen"] = at
        return True
    return False


def _resp(p):
    r = p.get("tool_response")
    if isinstance(r, list):               # MCP 꼴: [{type:text, text:…}]
        return " ".join(str(x.get("text", "")) for x in r if isinstance(x, dict))[:SCAN_MAX]
    return r


def _note_transcript(db, s, p):
    """그 세션 대화 기록의 자리(폴더 + 파일 이름의 지문)를 적는다 → 바뀌었으면 True. 파일 이름이 세션 번호라 이름 그대로는 안 남긴다.
    창 쪽(interrupted)이 Esc 로 멈춘 차례를 알아보려고 그 파일 끝만 읽는다(끄기만 하는 안전장치)."""
    tp = p.get("transcript_path")
    if not isinstance(tp, str) or not tp:
        return False
    new = {"dir": os.path.dirname(tp), "f": fp(db, os.path.basename(tp))}
    if s.get("tp") == new:
        return False
    s["tp"] = new
    return True


def _bg_entries(tasks):
    """턴 끝 진행 중 목록(background_tasks)이 믿을 만한 모양이면 [(번호, 담당인가, 설명)] · 아니면 None(칸 없음 ≠ 빈 목록)."""
    if not isinstance(tasks, list):
        return None
    out = []
    for t in tasks:
        if not isinstance(t, dict) or not isinstance(t.get("id"), str) or not t["id"]:
            return None
        typ = str(t.get("type") or "")
        out.append((t["id"], "agent" in typ, t.get("description") if isinstance(t.get("description"), str) else ""))
    return out


def apply(db, event, p, ctx):
    """사건 하나를 기록(db)에 반영한다 → 고쳤으면 True. 무엇을 고쳐야 할지 모르면(세션 번호 없음 등) 아무것도 안 한다."""
    sid = p.get("session_id") if isinstance(p, dict) else None
    if not isinstance(sid, str) or not sid:
        return False
    at = ctx.at
    sess = db["sess"]
    sk = fp(db, sid)
    s = sess.get(sk) if _ok_sess(sess.get(sk)) else None
    aid = p.get("agent_id") or p.get("agentId")
    changed = _prune(db, at)

    if event == "SessionEnd":
        return sess.pop(sk, None) is not None or changed
    if event == "SessionStart":
        if s is None or p.get("source") not in LIVE_SOURCES:
            return changed
        pid, pst = ctx.proc()             # 새 claude 프로그램이 이 세션을 엶 — 옛 프로그램의 차례 · 담당 · 답 기다림은 끝난 것
        sess[sk] = {"seen": at, "open": None, "cur": None, "waits": {}, "agents": {}, "pid": pid, "pst": pst,
                    "key": s.get("key"), "name": s.get("name"), "bg": bool(s.get("bg"))}
        return True
    if event in ("Notification", "PostToolUseFailure", "StopFailure"):
        if s is None or not s.get("open") or (event == "Notification" and p.get("notification_type") != "idle_prompt") \
                or (event == "PostToolUseFailure" and (p.get("is_interrupt") is not True or aid)):
            return changed
        s["open"] = None                  # 입력 기다림 화면 · 사용자가 도구를 멈춤 · 차례가 오류로 끝남 = 차례 닫음(끄기만)
        s["cur"] = None
        return True
    if aid:                               # 담당 안 사건: 그 담당이 살아 있다는 표시만(본 대화의 지금 이슈는 안 바꿈)
        if s is None:
            return changed
        a = s["agents"].get(fp(db, aid))
        if isinstance(a, dict):           # 뒤에서 도는 담당: 그 담당만 살아 있음(본 대화의 「작업 중」을 붙잡지 않게 — 차례 끝을 놓쳤을 때
            return _touch(a, at) or changed   # 담당이 한 시간 일하면 본 대화도 한 시간 켜져 있었다 · 자기 검토)
        return _touch(s, at) or changed   # 모르는 담당 = 본 대화가 기다리는 앞 담당(띄움 응답 전) — 본 대화가 일하는 중

    if event == "UserPromptSubmit":
        prompt = p.get("prompt") if isinstance(p.get("prompt"), str) else ""
        if s is None:
            s = _new_session(db, sk, ctx)
        elif not s.get("pid"):
            s["pid"], s["pst"] = ctx.proc()
        _note_transcript(db, s, p)
        cur = None
        if prompt.lstrip().startswith("<task-notification"):
            import schedules
            for tid in schedules.notices(prompt):        # 완료 알림: 그 담당은 끝(completed · killed · failed 모두 · 1단계 실측)
                a = s["agents"].pop(fp(db, tid), None)
                if cur is None and isinstance(a, dict) and a.get("issue"):
                    cur = a["issue"]
        elif not ctx.why:                 # 사람 말: 답을 기다리던 것은 모두 끝(답했거나 다른 이야기로 넘어감)
            s["waits"] = {}
        s["cur"] = cur or first_ref(prompt)
        s["open"] = at
        s["seen"] = at
        return True
    if event == "PreToolUse":
        if p.get("tool_name") != ASK_TOOL:
            return changed
        if s is None:
            s = _new_session(db, sk, ctx)
        ref = first_ref(_dump(p.get("tool_input"))) or s.get("cur")
        _touch(s, at)
        if ref and not s.get("bg"):
            s["waits"][ref] = {"at": at, "how": "tool"}
        return True
    if event == "PostToolUse":
        name = p.get("tool_name") if isinstance(p.get("tool_name"), str) else ""
        inp = p.get("tool_input") if isinstance(p.get("tool_input"), dict) else {}
        if s is None:
            s = _new_session(db, sk, ctx)
            changed = True
        if not s.get("tp"):
            changed = _note_transcript(db, s, p) or changed
        ref = first_ref(_dump(inp))
        if name == OWN_PREFIX + "issue_new" or (name in ("Bash", "PowerShell") and CLI_NEW.search(str(inp.get("command") or ""))):
            ref = first_ref(_dump(_resp(p))) or ref       # 새로 만든 이슈의 이름은 답에 있다
        if name == ASK_TOOL:              # 질문 도구에 답함
            for k in [k for k, w in s["waits"].items() if isinstance(w, dict) and w.get("how") == "tool"]:
                del s["waits"][k]
                changed = True
        elif name in AGENT_TOOLS:
            r = p.get("tool_response") if isinstance(p.get("tool_response"), dict) else {}
            new_id = r.get("agentId") if isinstance(r.get("agentId"), str) else None
            if new_id and (r.get("isAsync") is True or r.get("status") == "async_launched"):
                issue = first_ref(inp.get("description")) or first_ref(inp.get("prompt"))
                s["agents"][fp(db, new_id)] = {"issue": issue, "at": at, "seen": at}
                changed = True
        elif name == "SendMessage":
            to = inp.get("to") if isinstance(inp.get("to"), str) else None
            if to:
                hk = fp(db, to)
                a = s["agents"].get(hk)
                if isinstance(a, dict):
                    a["seen"], a["at"] = at, at
                    changed = True
                else:
                    issue = first_ref(inp.get("summary")) or first_ref(inp.get("message"))
                    if issue:
                        s["agents"][hk] = {"issue": issue, "at": at, "seen": at}
                        changed = True
        elif name == "TaskStop":
            tid = inp.get("task_id") or inp.get("shell_id")
            if isinstance(tid, str) and s["agents"].pop(fp(db, tid), None) is not None:
                changed = True
        if ref and s.get("cur") != ref:
            s["cur"] = ref
            changed = True
        if not s.get("open"):
            s["open"] = at                # 차례가 닫혔다고 적은 뒤 온 도구(턴 끝 확인이 막아 이어 일함 등)
            changed = True
        return _touch(s, at) or changed
    if event == "Stop":
        if s is None:
            return changed
        msg = p.get("last_assistant_message") if isinstance(p.get("last_assistant_message"), str) else ""
        ref = first_ref(msg) or s.get("cur")
        if ref and not s.get("bg") and asks(msg):
            s["waits"][ref] = {"at": at, "how": "ask"}
        s["open"], s["cur"] = None, None
        ents = _bg_entries(p.get("background_tasks")) if "background_tasks" in p else None
        if ents is not None:
            running = {fp(db, i) for i, _, _ in ents}
            for hk in [hk for hk in s["agents"] if hk not in running]:
                del s["agents"][hk]       # 진행 중 목록에서 빠진 담당 = 끝남
            for i, is_agent, desc in ents:
                hk = fp(db, i)
                if is_agent and hk not in s["agents"]:
                    issue = first_ref(desc)
                    if issue:             # 띄울 때를 놓친 담당(이 판을 켜기 전에 띄움 등) — 설명에 번호가 있을 때만
                        s["agents"][hk] = {"issue": issue, "at": at, "seen": at}
        s["seen"] = at
        return True
    return changed


def _prune(db, at):
    """오래된 것을 지운다(크기) → 지웠으면 True. 켜고 끄는 판정은 view 가 시각으로 한다(이 함수는 지우기만)."""
    hit = False
    for sk in list(db["sess"]):
        s = db["sess"][sk]
        if not _ok_sess(s) or not isinstance(s.get("seen"), (int, float)) or at - s["seen"] > DROP:
            del db["sess"][sk]
            hit = True
            continue
        for k in [k for k, w in s["waits"].items() if not isinstance(w, dict) or not isinstance(w.get("at"), (int, float))
                  or at - w["at"] > WAIT_MAX]:
            del s["waits"][k]
            hit = True
        for k in [k for k, a in s["agents"].items() if not isinstance(a, dict) or not isinstance(a.get("at"), (int, float))
                  or at - a["at"] > AGENT_MAX + QUIET]:
            del s["agents"][k]
            hit = True
    return hit


WANT_EVENTS = ("UserPromptSubmit", "PostToolUse", "Stop", "SessionEnd", "StopFailure")


def wants(event, p):
    """훅이 이 사건을 적을 만한가(파일을 열기 전에)."""
    if not isinstance(p, dict) or not isinstance(p.get("session_id"), str):
        return False
    if event in WANT_EVENTS:
        return True
    if event == "SessionStart":
        return p.get("source") in LIVE_SOURCES and not p.get("agent_type")
    if event == "Notification":
        return p.get("notification_type") == "idle_prompt"
    if event == "PostToolUseFailure":
        return p.get("is_interrupt") is True
    if event == "PreToolUse":
        return p.get("tool_name") == ASK_TOOL
    return False


def record(data_dir, event, p, env=None, at=None, why="", proc=None, folder=None, bg=None):
    """훅 사건 하나를 glow.json 에 적는다 → 적었으면 True. 바뀐 것이 없으면(10초 안에 또 온 도구 등) 파일을 안 쓴다."""
    env = os.environ if env is None else env
    if not enabled(env) or not wants(event, p):
        return False
    ctx = Ctx(_now(env, at), why=why or "", proc=proc or (lambda: own_proc()), folder=folder or (lambda: folder_of(p, env)),
              bg=bg or (lambda: headless(env)))
    snap = load(data_dir)
    if snap is not None and event not in ("UserPromptSubmit", "Stop", "SessionEnd", "SessionStart"):
        trial = json.loads(json.dumps(snap))          # 먼저 잠그지 않고 셈해 본다(도구마다 잠그지 않게)
        if not apply(trial, event, p, Ctx(ctx.at, ctx.why, lambda: (None, None), lambda: (None, None), lambda: False)):
            return False
    elif snap is None and event in ("SessionEnd", "SessionStart", "Notification", "PostToolUseFailure", "StopFailure"):
        return False                      # 기록이 없으면 끌 것도 없다(세션 시작마다 파일을 만들지 않게)
    with _tx(data_dir) as box:
        box["write"] = apply(box["db"], event, p, ctx)
    return box["write"]


def own_proc():
    """훅을 띄운 claude 프로그램(번호, 시작 시각) · 못 읽으면 (None, None) — 예약 칸의 「살아 있나」와 같은 길(schedules)."""
    try:
        import schedules
        pid = schedules.claude_pid()
        st = schedules.proc_start(pid) if pid else None
        return (pid, st) if st is not None else (None, None)
    except Exception:  # noqa: BLE001
        return None, None


def folder_of(p, env):
    """그 세션 폴더의 열쇠 · 이름(따라가기 신호 follow.json 과 같은 계산 · 경로는 안 남김)."""
    try:
        start = env.get("CLAUDE_PROJECT_DIR") or p.get("cwd")
        if not isinstance(start, str) or not start:
            return None, None
        conn = os.path.join(_HERE, "connect")
        if conn not in sys.path:
            sys.path.insert(0, conn)
        import registry
        root = registry.project_root(start)
        return registry.folder_key(root), registry.folder_name(root)
    except Exception:  # noqa: BLE001
        return None, None


def headless(env):
    try:
        import issues_core as ic
        return bool(ic.headless(env))
    except Exception:  # noqa: BLE001
        return False


# ─── 창 쪽: 지금 켤 것 ──────────────────────────────────────────
def _put(m, ref, k):
    if ref and k in RANK and RANK[k] > RANK.get(m.get(ref), 0):
        m[ref] = k


def alive_check(start=None):
    """(번호, 시작 시각) → 살아 있나. 번호를 모르면 None(모름 · 조용한 시간으로만 끈다)."""
    if start is None:
        import schedules
        start = schedules.proc_start

    def check(pid, pst):
        if not pid or pst is None:
            return None
        return start(pid) == pst
    return check


INTERRUPT_MARK = "[Request interrupted by user"     # claude 2.1.332 가 Esc 뒤 대화 기록 끝에 남기는 사람 줄(도구 중 · 글쓰기 중 모두 · 격리 실측)
TAIL = 64 * 1024


def _ts(v):
    if not isinstance(v, str):
        return None
    try:
        return dt.datetime.fromisoformat(v.strip().replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def interrupted(db, tp, since):
    """그 세션 대화 기록 끝의 마지막 사람·Claude 줄이 since 뒤에 남은 「사용자가 멈춤」 줄인가. 못 찾거나 못 읽으면 False
    (모름 = 끄지 않고 10분 규칙에 맡김). 기록 파일 꼴은 내부 형식이라 바뀌면 이 안전장치만 조용히 멈춘다(켜는 쪽으로는 안 틀림)."""
    if not isinstance(tp, dict) or not isinstance(tp.get("dir"), str) or not isinstance(tp.get("f"), str):
        return False
    try:
        path = None
        with os.scandir(tp["dir"]) as it:
            for e in it:
                if e.name.endswith(".jsonl") and fp(db, e.name) == tp["f"]:
                    path = e.path
                    break
        if not path:
            return False
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - TAIL))
            data = fh.read()
    except OSError:
        return False
    for raw in reversed(data.split(b"\n")):
        try:
            row = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(row, dict) or row.get("type") not in ("user", "assistant"):
            continue
        msg = row.get("message") if isinstance(row.get("message"), dict) else {}
        c = msg.get("content")
        text = c if isinstance(c, str) else " ".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text") \
            if isinstance(c, list) else ""
        if row.get("type") == "user" and text.lstrip().startswith(INTERRUPT_MARK):
            t = _ts(row.get("timestamp"))
            return t is not None and since is not None and t >= since - 1
        return False                      # 마지막 줄이 보통 줄(새 말 · 도구 결과 · 답) = 멈춘 것 아님
    return False


def view(data_dir, env=None, now=None, alive=None, stopped=None):
    """→ {"refs": {이슈 번호: a|b|w}, "keys": {폴더 열쇠: {이슈 번호: a|b|w}}}. 꺼야 할 것은 여기서 다 뺀다.
    stopped(db, tp, since) → 그 차례를 사용자가 Esc 로 멈췄나(기본 interrupted · 시험이 바꿔 끼운다)."""
    env = os.environ if env is None else env
    out = {"refs": {}, "keys": {}}
    if not enabled(env):
        return out
    db = load(data_dir)
    if db is None:
        return out
    t = _now(env, now)
    alive = alive or alive_check()
    stopped = stopped or interrupted
    for s in db["sess"].values():
        if not _ok_sess(s) or not isinstance(s.get("seen"), (int, float)):
            continue
        if alive(s.get("pid"), s.get("pst")) is False:
            continue                      # claude 프로그램이 사라짐(강제 종료 · 터미널 닫기) — 그 세션 전부 끔
        lit = []
        if s.get("open") and s.get("cur") and t - s["seen"] < QUIET and not stopped(db, s.get("tp"), s.get("open")):
            lit.append((s["cur"], "b" if s.get("bg") else "a"))
        for a in s["agents"].values():
            if isinstance(a, dict) and a.get("issue") and isinstance(a.get("seen"), (int, float)) \
                    and t - a["seen"] < QUIET and t - a.get("at", 0) < AGENT_MAX:
                lit.append((a["issue"], "b"))
        if not s.get("bg"):
            for ref, w in s["waits"].items():
                if isinstance(w, dict) and isinstance(w.get("at"), (int, float)) and t - w["at"] < WAIT_MAX:
                    lit.append((ref, "w"))
        key = s.get("key") if isinstance(s.get("key"), str) else ""
        for ref, k in lit:
            if isinstance(ref, str):
                _put(out["refs"], ref, k)
                _put(out["keys"].setdefault(key, {}), ref, k)
    return out


def _asked_ts(v):
    if not isinstance(v, str):
        return None
    try:
        d = dt.datetime.fromisoformat(v.strip().replace(" ", "T").replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.astimezone()                # 장부 시각은 이 컴퓨터 시각(분 단위)
    return d.timestamp()


def ledger_waits(path, env=None, now=None):
    """PMCC 결정 장부의 열린 결정·확인 → {이슈 번호: "w"}(물은 지 24시간 안 · kind=wait 와 「원님 신호 기다림」 목록은 뺌).
    장부를 못 읽거나 모양이 다르면 빈 사전(켜지 않는 쪽)."""
    env = os.environ if env is None else env
    if not enabled(env) or not path:
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError, RecursionError):
        return {}
    items = d.get("items") if isinstance(d, dict) else None
    if not isinstance(items, list):
        return {}
    t = _now(env, now)
    out = {}
    for q in items:
        if not isinstance(q, dict) or not isinstance(q.get("issue"), str) or q.get("kind") in LEDGER_SKIP_KINDS:
            continue
        ts = _asked_ts(q.get("asked_at"))
        if ts is None or not (0 <= t - ts < WAIT_MAX) and not (ts > t and ts - t < 120):
            continue                      # 시각을 모르면 켜지 않는다 · 분 단위라 「조금 뒤」(최대 2분)는 지금으로 본다
        out[q["issue"]] = "w"
    return out


def merge(v, key, extra):
    """view 결과에 한 폴더의 덧붙일 표시(장부 답 기다림 등)를 합친다(제자리 · 우선순위 w > a > b)."""
    for ref, k in (extra or {}).items():
        _put(v["refs"], ref, k)
        _put(v["keys"].setdefault(key or "", {}), ref, k)
    return v


def sig(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def attach(v, payload, tab_keys=()):
    """나무 자료에 붙일 meta.glow → {"rows": {마디 번호: a|b|w}, "tabs": {폴더 열쇠: {a, b, w 수}}}.
    마디의 번호(id) 또는 이름(code)이 켤 이슈 번호와 같고 끝나지 않은 마디만 켠다(이 추적기 기록은 id=IT-n · code=이름 ·
    PMCC 는 id=이슈 번호 · code=자리 번호). 탭 수는 그 폴더에서 일한 세션 것만 센다(번호를 그 폴더 나무와 맞대 보지 않음)."""
    refs = v.get("refs") or {}
    rows = {}
    for t in payload.get("trees") or []:
        for n in t.get("nodes") or []:
            if not isinstance(n, dict) or n.get("state") == "끝남" or not isinstance(n.get("id"), str):
                continue
            for ref in (n.get("id"), n.get("code")):
                if isinstance(ref, str) and ref in refs:
                    _put(rows, n["id"], refs[ref])
    tabs = {}
    for key in tab_keys:
        c = {}
        for k in (v.get("keys") or {}).get(key, {}).values():
            c[k] = c.get(k, 0) + 1
        if c:
            tabs[key] = c
    return {"rows": rows, "tabs": tabs}
