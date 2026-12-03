#!/usr/bin/env python3
"""schedules — 이슈 창 「예약」 칸(2단계 시제품). 표준 라이브러리만 · python3.9 호환 · 네트워크 0.

Claude 를 통해 걸어 둔 예약을 한곳에 모아 예약마다 ⓐ 지금 살아 있나 ⓑ 마지막에 언제 돌았나 ⓒ 다음은 언제인가 ⓓ 어느 이슈 때문인가
ⓔ 무엇을 하나(요약 한 줄)를 보인다. 보기만 한다 — 끄기·지우기 없음.

종류            잡는 길(2026-12-01 실측 · claude 2.1.332)                     「살아 있나」
  session 세션 예약  PostToolUse: CronCreate·CronDelete·ScheduleWakeup·CronList     건 세션의 claude 프로세스(번호 + 시작 시각)가 살아 있나.
                     Stop: session_crons(그 세션의 진짜 목록 · 매 턴)                  닫혔으면 「멈춤」 — 다시 열면(--resume) 만료 전 예약은 같은
                     UserPromptSubmit: 발화 = 예약 글과 똑같은 말(머리표 없음)          번호로 되살아난다(실측) · ScheduleWakeup 은 깨어날 시각 전에
                     ScheduleWakeup 도 session_crons 에 실린다(실측 · 번호는 새로 뽑음)  다시 열면 다시 걸린다(실행 파일 글자 · 실물 미검증)
  cloud 클라우드 예약 PostToolUse: RemoteTrigger 응답 {status, json, summary}의 json    세션 밖에서 읽는 공식 길이 없다 → 「마지막으로 본 때」 기준
  desktop 앱 예약    창이 읽을 때마다 데스크톱 앱의 scheduled-tasks.json 을 읽음         enabled + 앱이 떠 있나(앱이 꺼지면 안 돈다 · 문서)
  outside 바깥 예약  도구 schedule_note(Claude 가 직접 적음) · 그런 일로 보이는 Bash·  알 길 없음 → 걸 시각이 지나면 「확인 필요」
                     연결 도구 뒤에는 「적어 주세요」 한 줄(PostToolUse additionalContext) ·
                     Mindshare 검사 폴더는 도구 대신 터미널 명령 bin/issue-tracker schedule(같은 note)
  mac 맥 정기 작업   PostToolUse: 명령 머리가 launchctl load·bootstrap·submit·enable ·   launchctl print 의 state · last exit code ·
                     crontab 설치인 Bash(인자·따옴표 속 낱말은 아님 · 이름을 알 때만 줄)  맥에 없으면(113 · crontab 빔) 「끝남」
  timer 타이머       PostToolUse: 백그라운드 Bash 가 기다리기(sleep)·알리기만으로 1분 이상  건 세션이 살아 있나(세션 예약과 같은 길). 닫히면 「멈춤」
                     (backgroundTaskId) · Stop: background_tasks(진행 중 목록) ·           (다시 열어도 안 이어짐 · 2026-12-01 실측: 끄면 sleep 도 죽음)
                     UserPromptSubmit: <task-notification> 의 <task-id>·<status>          울릴 시각이 지났는데 아무 말이 없으면 「끝남(시각이 지남)」

남기는 곳: <기록 자리>/schedules.json(600 · 폴더 700). 예약 글 원문은 남기지 않는다 — 요약 한 줄(비밀값·연락처·주소 가림)과
소금 친 지문(발화 맞추기용)만. 세션 번호도 소금 친 지문으로만 남긴다. 프로세스 번호와 그 시작 시각은 남긴다(살아 있나를 보려고).
무엇이 깨져도 훅은 조용히 끝나고 창은 이 칸만 비운다(이슈 목록은 그대로).
"""
from __future__ import annotations

import contextlib
import datetime as dt
import glob
import hashlib
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import unicodedata

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import oscompat  # noqa: E402  잠금·바꿔 쓰기·윈도우 프로세스(2026-12-03)

FILE = "schedules.json"
LOCK = ".schedules.lock"
TOOL_NAME = "schedule_note"
SESSION_TOOLS = ("CronCreate", "CronDelete", "CronList", "ScheduleWakeup")
CLOUD_TOOL = "RemoteTrigger"
DESKTOP_PREFIX = "mcp__scheduled-tasks__"
OWN_PREFIX = "mcp__plugin_issue-tracker_tracker__"
SESSION_MAX_AGE_DAYS = 30                # 반복 세션 예약 만료(2.1.332 응답 maxAgeMs 2592000000 · 옛 판은 7일 → 응답 값을 우선)
WAKEUP_MAX_AGE_DAYS = 30
FADING_DAYS, GONE_DAYS = 8, 15           # 이슈와 같은 날 수: 사람이 마지막으로 다룬 날부터
SOON_DAYS = 3                            # 만료 며칠 전부터 알리나
KEEP_ENDED_HOURS = 24                    # 끝난 예약을 칸에 남겨 두는 시간
CHECK_AFTER_HOURS = 0                    # 바깥 예약: 걸 시각이 지나면 곧바로 「확인 필요」
TITLE_MAX = 36
KIND_LABEL = {"session": "세션 예약", "cloud": "클라우드 예약", "desktop": "앱 예약", "outside": "바깥 예약", "mac": "맥 정기 작업",
              "timer": "타이머"}
TIMER_MAX_SECS = 365 * 86400             # 타이머로 볼 가장 긴 기다림(1년) · 그 위는 타이머가 아니다. 상한이 없을 때 울릴 시각 계산(timedelta)이
                                         # OverflowError 로 터져 훅이 기록을 잃었다(반증 2026-12-03 R4 · sleep 99999999999999)
TIMER_MIN_SECS = 60                      # 타이머로 볼 가장 짧은 기다림(사람이 「N분 뒤」로 시키는 가장 작은 단위 · 이 맥 10/07~12/01 실측: 기다리기만 하는 백그라운드 sleep 은 짧아도 90초)
TIMER_GRACE = 5                          # 울릴 시각 앞뒤 몇 초까지 「울림」으로 보나(훅 시각이 sleep 시작보다 늦다 · 걸린 시간 실측 0.7초)
TIMER_REARM_MIN = 15 * 60                # 울린 뒤 이 안에 명령 속 같은 알릴 글·같은 길이로 다시 걸면 한 줄로 잇는다(실측 최대 12분 · 타이머 길이와 상관없이 15분)
DESKTOP_GLOBS = ("claude-code-sessions/*/*/scheduled-tasks.json", "local-agent-mode-sessions/*/*/scheduled-tasks.json")
APP_PROC = "Claude.app/Contents/MacOS/Claude"
LAUNCHCTL = "/bin/launchctl"
CRONTAB = "/usr/bin/crontab"
PS = "/bin/ps"
DESKTOP_MAX = 2_000_000


# ─── 시각 ─────────────────────────────────────────────────────
def parse_t(s):
    if s is None or s == "":
        return None
    if isinstance(s, dt.datetime):
        d = s
    elif isinstance(s, (int, float)):
        v = float(s)
        if v > 1e11:                     # 밀리초
            v /= 1000.0
        try:
            return dt.datetime.fromtimestamp(v, dt.timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    else:
        s = str(s).strip().replace("Z", "+00:00")
        if re.fullmatch(r"\d{10,13}(\.\d+)?", s):
            return parse_t(float(s))
        if re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}(:\d{2})?", s):
            s = s.replace(" ", "T")
        try:
            d = dt.datetime.fromisoformat(s)
        except ValueError:
            return None
    if d.tzinfo is None:                 # 시각만 적힌 것은 이 컴퓨터 시각으로 본다(Claude 가 「내일 08:00」을 적을 때)
        d = d.astimezone()
    return d


def now(env=None):
    env = os.environ if env is None else env
    return parse_t(env.get("ISSUE_TRACKER_NOW")) or dt.datetime.now(dt.timezone.utc)


def iso(d):
    return d.astimezone(dt.timezone.utc).isoformat() if d else None


def local(d):
    return d.astimezone() if d else None


def when_text(d, at):
    """사람이 읽는 시각: 오늘 08:00 · 내일 08:00 · 어제 08:00 · 12/3 08:00 · 2027/1/5 08:00."""
    if not d:
        return ""
    a, b = local(d), local(at)
    days = (a.date() - b.date()).days
    hm = a.strftime("%H:%M")
    if days == 0:
        return "오늘 " + hm
    if days == 1:
        return "내일 " + hm
    if days == -1:
        return "어제 " + hm
    if a.year == b.year:
        return "%d/%d %s" % (a.month, a.day, hm)
    return "%d/%d/%d %s" % (a.year, a.month, a.day, hm)


# ─── cron 다음 시각(분 시 일 월 요일 · 이 컴퓨터 시각) ─────────────────────────
_DOW = {"sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6}
_MON = {m: i + 1 for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"))}


def _field(txt, lo, hi, names=None):
    """cron 한 칸 → 숫자 모음. 요일 칸(hi=6)은 7(일요일)도 받는다."""
    top = hi + 1 if hi == 6 else hi

    def num(x):
        return names[x] if names and x in names else int(x)

    out = set()
    for part in str(txt).lower().split(","):
        step, stepped = 1, "/" in part
        if stepped:
            part, s = part.split("/", 1)
            step = int(s)
            if step <= 0:
                raise ValueError(txt)
        if part in ("*", "?"):
            a, b = lo, hi
        elif "-" in part:
            x, y = part.split("-", 1)
            a, b = num(x), num(y)
        else:
            a = num(part)
            b = top if stepped else a      # 「5/15」 = 5부터 15씩
        if a < lo or b > top or a > b:
            raise ValueError(txt)
        out.update(range(a, b + 1, step))
    return out


def cron_next(expr, after, tz=None):
    """after(시각) 뒤 처음 맞는 분 → 시각(UTC) 또는 None(못 읽음·400일 안에 없음). 일·요일이 둘 다 정해지면 둘 중 하나(표준 cron).
    tz 가 없으면 이 컴퓨터 시각으로 읽는다(세션·앱 예약) · 클라우드 예약 식은 UTC 로 읽는다(tz=UTC)."""
    try:
        f = str(expr).split()
        if len(f) != 5:
            return None
        mins, hours = sorted(_field(f[0], 0, 59)), sorted(_field(f[1], 0, 23))
        doms, mons = _field(f[2], 1, 31), _field(f[3], 1, 12, _MON)
        dows = {d % 7 for d in _field(f[4], 0, 6, _DOW)}
        dom_any, dow_any = f[2] in ("*", "?"), f[4] in ("*", "?")
    except (ValueError, TypeError):
        return None
    t = (after.astimezone(tz) if tz else local(after)).replace(second=0, microsecond=0) + dt.timedelta(minutes=1)
    day = t.replace(hour=0, minute=0)
    for i in range(400):
        d = day + dt.timedelta(days=i)
        cd = (d.isoweekday() % 7)
        if d.month not in mons:
            continue
        if dom_any and dow_any:
            ok = True
        elif dom_any:
            ok = cd in dows
        elif dow_any:
            ok = d.day in doms
        else:
            ok = d.day in doms or cd in dows
        if not ok:
            continue
        for h in hours:
            for m in mins:
                c = d.replace(hour=h, minute=m)
                if c >= t:
                    return c.astimezone(dt.timezone.utc)
    return None


def cron_text(expr):
    """자주 쓰는 꼴만 쉬운 말로. 나머지는 식 그대로."""
    f = str(expr or "").split()
    if len(f) != 5:
        return str(expr or "")
    m, h, dom, mon, dow = f
    if f == ["*", "*", "*", "*", "*"]:
        return "1분마다"
    if re.fullmatch(r"\*/\d+", m) and h == dom == mon == dow == "*":
        return "%s분마다" % m[2:]
    if m.isdigit() and h == "*" and dom == mon == dow == "*":
        return "매시 %s분" % m
    if m.isdigit() and h.isdigit() and dom == mon == "*" and dow == "*":
        return "매일 %02d:%02d" % (int(h), int(m))
    if m.isdigit() and h.isdigit() and dom == mon == "*" and dow in ("1-5", "mon-fri"):
        return "평일 %02d:%02d" % (int(h), int(m))
    days = "일월화수목금토일"
    if m.isdigit() and h.isdigit() and dom == mon == "*" and dow.isdigit() and int(dow) <= 7:
        return "매주 %s %02d:%02d" % (days[int(dow)], int(h), int(m))
    if re.fullmatch(r"\d+", m) and re.fullmatch(r"\*/\d+", h) and dom == mon == dow == "*":
        return "%s시간마다" % h[2:]
    if m.isdigit() and h.isdigit() and dom.isdigit() and mon.isdigit() and dow == "*":
        return "%s/%s %02d:%02d" % (mon, dom, int(h), int(m))
    return str(expr)


def cloud_when(expr, at):
    """클라우드 예약 식(UTC) → 이 컴퓨터 시각의 쉬운 말. 매일·매주 정한 시각만 옮기고, 나머지는 식 그대로 + (UTC)."""
    f = str(expr or "").split()
    if len(f) == 5 and f[0].isdigit() and f[1].isdigit() and f[2] == f[3] == "*" and (f[4] == "*" or (f[4].isdigit() and int(f[4]) <= 7)):
        off = local(at).utcoffset() or dt.timedelta(0)
        total = int(f[1]) * 60 + int(f[0]) + int(off.total_seconds() // 60)
        shift, mins = divmod(total, 1440)
        hm = "%02d:%02d" % divmod(mins, 60)
        if f[4] == "*":
            return "매일 " + hm
        return "매주 %s %s" % ("일월화수목금토"[(int(f[4]) + shift) % 7], hm)
    return cron_text(expr) + ("" if len(f) == 5 and not f[1].isdigit() else " (UTC)")    # 몇 시간마다 꼴은 시각대와 상관없다


# ─── 요약 한 줄(㉥) · 가리기 ─────────────────────────────────────
_MASKS = (
    (re.compile(r"-----BEGIN [A-Z ]+-----.*?(-----END [A-Z ]+-----|$)", re.S), "(비밀값)"),
    (re.compile(r"\b(?:xox[abprs]|xapp)-[A-Za-z0-9-]{8,}"), "(비밀값)"),
    (re.compile(r"\b(?:sk|pk|rk)-(?:ant-|proj-|live-|test-)?[A-Za-z0-9_-]{16,}"), "(비밀값)"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}"), "(비밀값)"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b|\bAIza[0-9A-Za-z_-]{30,}"), "(비밀값)"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}"), "(비밀값)"),
    (re.compile(r"(?i)\b(?:bearer|token|password|passwd|pwd|secret|api[_-]?key|비밀번호|암호|토큰)\s*[:=]?\s*\S{6,}"), "(비밀값)"),
    (re.compile(r"https?://\S+"), "(링크)"),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "(메일)"),
    (re.compile(r"(?<!\d)(?:\+?82[- ]?)?0?1[016789][- .]?\d{3,4}[- .]?\d{4}(?!\d)"), "(전화)"),
    (re.compile(r"(?<!\d)\d{6}[- ]?[1-4]\d{6}(?!\d)"), "(번호)"),
    (re.compile(r"(?<!\d)\d{4}[- ]\d{4}[- ]\d{4}[- ]\d{4}(?!\d)"), "(번호)"),
    (re.compile(r"\b[0-9a-f]{32,}\b|\b[A-Za-z0-9+/]{40,}={0,2}"), "(비밀값)"),
    (re.compile(r"\b[CDGUW][A-Z0-9]{8,}\b"), "(ID)"),
    (re.compile(r"(?:~|/(?:Users|private|tmp|var|home|opt|etc))/[^\s'\"]+"), "(경로)"),
)
ISSUE_RE = re.compile(r"\b(?:ISS-\d{6}-[a-z][a-z0-9]*(?:-[a-z0-9]+)+|ISS-\d{4}-\d{2}-\d{2}-[A-Za-z0-9][A-Za-z0-9-]*|MISC-\d{4}-\d{2}-\d{2}-[A-Za-z0-9-]+)")


def mask(text):
    s = str(text or "")
    for rx, rep in _MASKS:
        s = rx.sub(rep, s)
    return s


_EDGE = " ,·-:;" + chr(0x2013) + chr(0x2014)       # 줄표는 글자로 쓰지 않는다(화면 글 말투 시험이 코드 속 글자를 본다)
_SPLIT = re.compile(r"(?<=[.!?。])\s|\n|(?<=다\.)|(?<=요\.)|\s[\u2013\u2014]\s|\s·\s|;\s|:\s")
# 앞머리 때 말은 뺀다 — 때는 칸에 따로(다음 · 언제) 보인다. 빼고 남은 글이 4자 아래면 빼지 않는다
_WHEN_HEAD = re.compile(r"^\s*(?:(?:오늘|내일|모레|매일|매주|매달|매월|평일|주말|이번\s*주|다음\s*주|월말|월초)(?:\s*[월화수목금토일]요일)?|"
                        r"[월화수목금토일]요일|오전|오후|아침|저녁|밤|새벽|정오|자정|매시(?:\s*정각)?|"
                        r"\d{1,2}\s*시(?:\s*\d{1,2}\s*분|\s*반)?(?:\s*정각)?|\d{1,2}:\d{2}|"
                        r"\d+\s*(?:분|시간|일)\s*(?:마다|뒤|후)|\d{1,2}일)(?:에는|에|부터|쯤|마다|까지)?(?:\s+|$)")


def _cut(s, n=TITLE_MAX):
    s = re.sub(r"\s+", " ", s).strip(_EDGE)
    return s if len(s) <= n else s[:n - 1].rstrip(_EDGE + "(") + "…"


def _drop_when(s):
    out = s
    for _ in range(8):
        m = _WHEN_HEAD.match(out)
        if not m:
            break
        out = out[m.end():]
    return out if len(out.strip()) >= 4 else s       # 때 말뿐이었으면 그대로


def _tidy(text):
    """가리기 → 이슈 번호 빼기(번호는 칸에 따로 보인다) → 번호를 뺀 자리에 남는 구분자 정리."""
    s = mask(text)
    s = ISSUE_RE.sub("", s)
    # 번호를 뺀 자리에 남는 구분자 정리(실측 2026-12-01: PMCC 예약 글 머리표 「[긴 작업 점검 · <이슈 번호>]」가 「[긴 작업 점검 · ]」로 남았다)
    s = re.sub(r"\s*[·/]\s*(?:[·/]\s*)+", " · ", s)          # 겹친 구분자 하나로(먼저)
    s = re.sub(r"\s*[·/,]\s*(?=[\])])", "", s)                # 닫는 괄호 앞 구분자
    s = re.sub(r"(?<=[\[(])\s*[·/,]\s*", "", s)               # 여는 괄호 뒤 구분자
    s = re.sub(r"\[\s*\]|\(\s*\)", "", s)
    return s


def clean_title(text, n=TITLE_MAX):
    """Claude 가 지은 제목 → 칸에 보일 한 줄. 규칙 요약과 같은 가림·번호 빼기·앞머리 때 말 빼기만 하고 문장은 자르지 않는다."""
    s = re.sub(r"\s+", " ", _tidy(str(text or ""))).strip(_EDGE)
    return _cut(_drop_when(s), n)


def summarize(text, n=TITLE_MAX):
    """예약 글 → 요약 한 줄(규칙): 가리기 → 이슈 번호 빼기(따로 보임) → 머리표 [..] 는 남김 → 첫 문장(또는 첫 마디) → n 자.
    원문을 남기지 않으려고 쓰는 것이다(걸 때 Claude 가 지은 이름이 있으면 그것이 먼저)."""
    s = _tidy(text)
    s = re.sub(r"^\s*(?:/loop\s+\S+\s+|/loop\s+)", "", s)
    s = re.sub(r"[*_`>]+", "", s)
    s = re.sub(r"(?m)^\s*#+\s+", "", s)                # 마크다운 제목 표시만 뺀다(「#마케팅」 같은 채널 이름은 둔다)
    head = ""
    m = re.match(r"\s*\[([^\]\n]{1,160})\]\s*", s)
    if m:                                 # 머리표가 길면 첫 마디만(실측: 머리표 안에 번호·시각·메모가 40~74자 든 예약 9건)
        inner = m.group(1).strip()
        if len(inner) > 20:
            inner = _cut(re.split(r"\s*[·/,]\s*", inner, maxsplit=1)[0], 20)
        head, s = "[%s]" % inner, s[m.end():]
    s = _drop_when(s.strip())
    first = _SPLIT.split(s, maxsplit=1)[0].strip()
    if len(first) < 6:                    # 너무 짧게 잘렸으면 앞부분을 그대로
        first = s.strip()
    return _cut((head + " " + first).strip(), n)


# ─── 저장 ─────────────────────────────────────────────────────
def empty():
    return {"v": 1, "salt": os.urandom(8).hex(), "items": {}, "sessions": {}}


def _path(data_dir):
    return os.path.join(data_dir, FILE)


def load(data_dir):
    try:
        with open(_path(data_dir), encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("items"), dict):
        return None
    d.setdefault("sessions", {})
    if not isinstance(d["sessions"], dict):
        d["sessions"] = {}
    return d


@contextlib.contextmanager
def tx(data_dir):
    """잠그고 읽어 고친 뒤 통째로 바꿔 쓴다. 깨진 파일은 옆으로 옮기고 새로 시작한다(이슈 기록과 따로)."""
    os.makedirs(data_dir, mode=0o700, exist_ok=True)
    with contextlib.suppress(OSError):  # 이슈 기록(issues_core.Store.ensure)과 같이 폴더를 700 으로 맞춘다
        os.chmod(data_dir, 0o700)
    lk = os.open(os.path.join(data_dir, LOCK), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        oscompat.lock(lk)
        d = load(data_dir)
        if d is None:
            if os.path.exists(_path(data_dir)):
                with contextlib.suppress(OSError):
                    oscompat.replace(_path(data_dir), _path(data_dir) + ".broken-" + dt.datetime.now().strftime("%Y%m%d%H%M%S"))
            d = empty()
        yield d
        fd, tmp = tempfile.mkstemp(prefix=".schedules-", dir=data_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(d, fh, ensure_ascii=False, separators=(",", ":"))
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(tmp, 0o600)
            oscompat.replace(tmp, _path(data_dir))
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise
    finally:
        oscompat.unlock(lk)
        os.close(lk)


def fp(db, text):
    return hashlib.sha256((db.get("salt", "") + "|" + str(text)).encode("utf-8")).hexdigest()[:16]


def folder(name):
    """줄에 보일 폴더 이름: 합친 꼴(NFC). 맥은 한글 폴더 이름을 분해형(NFD)으로 넘기기도 해(feed.stored_path · 2026-12-01 실측)
    같은 폴더가 「지금 폴더」로 안 맞거나 자모가 갈린 채 보일 수 있다. 모르면 빈 글(창이 「폴더 모름」)."""
    return unicodedata.normalize("NFC", name) if isinstance(name, str) else ""


def proj_of(payload, env):
    for s in (env.get("CLAUDE_PROJECT_DIR"), payload.get("cwd") if isinstance(payload, dict) else None):
        if isinstance(s, str) and s:
            return os.path.basename(os.path.normpath(s.replace("\\", "/"))) or s   # 윈도우 훅 입력 cwd 는 역슬래시(issues_core.proj_name 과 같게)
    return ""


# ─── 프로세스(살아 있나) ───────────────────────────────────────
def proc_start(pid):
    """그 번호 프로세스의 시작 시각(초) 또는 None(없음·못 읽음). 번호가 다른 프로그램에 다시 쓰여도 시작 시각으로 가른다."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    if pid <= 0:
        return None
    if oscompat.windows():                # 윈도우: kernel32 로 시작 시각(읽기 권한만 · 끝난 프로세스는 None)
        return oscompat.proc_start_windows(pid)
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/%d/stat" % pid, encoding="utf-8", errors="replace") as fh:
                return int(fh.read().rsplit(")", 1)[1].split()[19])
        except (OSError, ValueError, IndexError):
            return None
    if sys.platform == "darwin":
        try:
            import ctypes
            lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
            buf = ctypes.create_string_buffer(136)              # struct proc_bsdinfo · pbi_start_tvsec = 120 바이트째 uint64
            if lib.proc_pidinfo(ctypes.c_int(pid), ctypes.c_int(3), ctypes.c_uint64(0), buf, ctypes.c_int(136)) != 136:
                return None
            return int.from_bytes(buf.raw[120:128], sys.byteorder)
        except Exception:  # noqa: BLE001
            return None
    return None


def claude_pid():
    """훅을 띄운 claude 프로세스 번호(issues_core.launch_info) 또는 None. 윈도우는 명령줄을 읽지 못해 launch_info 가 None 이라,
    프로세스 표를 거슬러 이름(claude*.exe)으로 찾는다(oscompat.claude_pid_windows · 예약 칸 「살아 있나」에만 · 도구 자동 허용은 아님)."""
    if oscompat.windows():
        try:
            return oscompat.claude_pid_windows()
        except Exception:  # noqa: BLE001
            return None
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.insert(0, here)
        import issues_core as ic
        info = ic.launch_info()
        return info["pid"] if info else None
    except Exception:  # noqa: BLE001
        return None


def _note_session(db, sess, pid, at, proj):
    if not sess:
        return
    s = db["sessions"].setdefault(sess, {})
    if pid:
        st = proc_start(pid)
        if st is not None:
            s["pid"], s["pst"] = pid, st
    s["seen"] = iso(at)
    if proj:
        s["proj"] = proj


def session_alive(db, sess, _start=proc_start):
    s = db.get("sessions", {}).get(sess) or {}
    if not s.get("pid"):
        return None                       # 모름(번호를 못 받음)
    st = _start(s["pid"])
    return st is not None and st == s.get("pst")


# ─── 이슈에 잇기(㉤) ──────────────────────────────────────────
def link_issue(text, explicit=None):
    """→ (이슈, 어떻게). 직접 준 것(「직접」) > 글 속 이슈 번호(「글」). 그 밖에는 잇지 않는다(빈칸).
    번호는 줄이지 않고 그대로 보인다(이 추적기 ISS-YYMMDD-이름 · PMCC ISS-YYYY-MM-DD-이름 · MISC-… · Claude 가 준 Mindshare AB-3 등).
    반증 1회차 S3ⓐ: 같은 폴더에서 6시간 안에 다룬 열린 이슈로 짐작해 잇던 길을 없앴다. 상관없는 예약에도 그 번호가 붙어
    사실처럼 보였다(틀린 번호보다 빈칸이 낫다)."""
    if explicit:
        return str(explicit)[:80], "직접"
    m = ISSUE_RE.search(str(text or ""))
    if m:
        return m.group(0), "글"
    return None, None


# ─── 훅이 부르는 곳 ───────────────────────────────────────────
# 바깥 예약 일깨움은 「도구가 명령의 머리 + 예약 발송 꼴 낱말」일 때만(outside_cmd). 2026-12-01 반증 뒤 다시 잼: 이 맥 대화 기록
# Bash 42,065건에서 낱말만 보던 옛 판단 22건 → 6건(전부 aside 가 머리). chat.scheduleMessage 가 든 명령 10건 가운데 실제로 aside 를 불러
# 예약한 3건은 3건 다 잡고, 나머지 7건(aside 에 넘길 글 준비 · 메모 · 로그 보기 · 기록 줄)은 일깨우지 않는다)
OUTSIDE_WORDS = re.compile(r"예약\s*(?:발송|전송|메시지|보내|해|걸|설정)|(?:DM|메시지|메일|발송|전송|보내기)\s*예약|"
                           r"schedule(?:d)?[\s_-]*(?:send|message|msg|mail|email)|send[_ -]?(?:at|later)|post[_ -]?at", re.I)
OUTSIDE_TOOLS = re.compile(r"\b(aside|osascript|sendmail|mail|gmail|slack[\w-]*)\b", re.I)
# 반증 S2: 낱말이 명령 어디에 있든 잡던 것을 「명령의 머리」로 가린다. grep·git commit·echo 의 인자·따옴표 속 낱말은 등록이 아니다.
MAC_WORDS = re.compile(r"launchctl|crontab")
NET_HEADS = ("curl", "wget", "http", "https", "xh")      # Slack API 를 직접 부르는 꼴(chat.scheduleMessage)
WRAP_HEADS = ("sudo", "env", "nohup", "command", "exec", "time", "nice", "caffeinate")
# 2026-12-03 Mindshare 실사용 꼴(조사 · 실제 기록 bd2583f5:16325 · 8248ce9d:2566 · bd2583f5:187 등): ① 지시 글을 파일로 쓰고
# aside "$(cat $S/파일)" 로 부른다(명령 글에 예약 낱말이 없다) ② timeout N aside … ③ bash -c / zsh -lc 로 감싼 꼴.
TIMEOUT_HEADS = ("timeout", "gtimeout")                  # timeout [옵션] 길이 명령 … (-s·-k 는 값을 받는다)
TIMEOUT_DUR = re.compile(r"^\d+(?:\.\d+)?[smhd]?$")
SHELL_HEADS = ("sh", "bash", "zsh", "dash", "ksh")       # <셸> [옵션] -c '<명령 글>' → 그 글 속 명령을 본다
SHELL_DEPTH = 3
# aside 에 넘긴 인자 속 "$(cat 파일)" · "$(< 파일)" — 그 파일(보통 파일 · FILE_MAX 이하)을 읽기만 해서 예약 낱말을 본다.
# 내용은 어디에도 남기지 않는다(낱말이 있나만 본다). 경로의 $VAR·${VAR} 는 같은 명령 앞에서 글자 그대로 넣은 값과 HOME 만 푼다.
FILE_SUBST = re.compile(r"\$\(\s*(?:cat\s+(?:--\s+)?|<\s*)([^\s()|;&<>`'\"]+)\s*\)")
FILE_MAX = 256 * 1024
_VAR = re.compile(r"\$\{([A-Za-z_]\w*)\}|\$([A-Za-z_]\w*)")
LABEL_OK = re.compile(r"^[A-Za-z0-9._@-]+$")
CLI_READ = re.compile(r"\s(?:list|ls|history)\s")      # slack 명령줄 도구의 목록 보기(aside 는 사람 말이라 이 낱말로 못 가린다)
NOTIFY_NOW = re.compile(r"\bdisplay\s+(?:notification|dialog|alert)\b", re.I)    # osascript 의 지금 띄우는 알림
MAKE_NEW = re.compile(r"\bmake\s+new\b", re.I)
HEREDOC = re.compile(r"(?<!<)<<-?\s*(['\"]?)([A-Za-z_]\w*)\1")
# 「확인한 뒤에라도」: aside 처럼 결과를 나중에(로그 파일로) 읽는 도구는 이 말이 닿을 때 Claude 가 아직 결과를 모른다
# (2026-12-01 격리 실측 5회차: 결과를 못 본 채 끝나 적지 않음) → 확인한 뒤에 적어도 되게 한다
NUDGE = ("이슈 추적기: 방금 Claude Code 밖에서 나중에 실행되는 일(예약 발송·알림·정기 작업)을 건 것으로 보입니다. 그렇다면 "
         "%sschedule_note 로 무엇을(제목 한 줄)·언제(when)·어떤 길로(via)·어느 이슈 때문인지(issue) 한 번 적어 주세요. "
         "예약이 걸렸는지 지금 모르면 결과를 확인한 뒤에라도 한 번 적어 주세요(이미 적었으면 다시 적지 않습니다). "
         "이슈 창 「예약」 칸에서 그 예약을 잊지 않게 보여 줍니다. 예약이 아니었으면 이 말은 무시하세요." % OWN_PREFIX)


# 세션 예약(CronCreate·ScheduleWakeup)을 건 순간: 칸에 보일 요약을 Claude 가 짓게 한다(PM 판정 ② · 원님 「지시 내용은 요약본으로」).
# 규칙 요약(summarize · 앞부분 36자)은 Claude 가 안 지었을 때의 대비로 남는다. 같은 예약에는 한 번만(Claude 가 지으면 ctitle) ·
# ScheduleWakeup 은 같은 글로 다시 깨울 때마다 묻지 않는다(글이 바뀔 때만 다시).
TITLE_NUDGE = ("이슈 추적기: 방금 건 예약이 이슈 창 「예약」 칸에 예약 글 앞부분으로 보이고 있습니다. "
               "%sschedule_note 를 id=%s 와 title=이 예약이 하는 일을 사람이 읽을 요약 한 줄(20자 안팎 · 때·이슈 번호·비밀값은 빼고)%s "
               "로 한 번만 불러 주세요. id 를 꼭 그대로 넣어 주세요(id 를 빼면 이 예약에 붙지 않고 새 바깥 예약 줄이 생깁니다). "
               "새 줄을 만들지 않고 그 예약의 제목만 바꿉니다. 사용자에게 이 일을 따로 말하지 않아도 됩니다.")
ISSUE_ASK = " · issue=어느 이슈 때문인지(이 폴더가 쓰는 이슈 번호 그대로 · 모르면 빼고)"


# Mindshare 검사가 걸린 폴더(2026-12-03 · 조사 + Mindshare 판정 함수 실측): 그 폴더의 PreToolUse 검사(mindshare.cli hook pretool)가
# 이름에 읽기 낱말(get·list·read …)이 없는 연결 도구를 쓰기로 보고 원님 승인 결정 번호 없이는 막는다(Mindshare policy.permission_request ·
# 승인은 한 번 쓰면 사라짐). schedule_note 도 그렇게 막힌다. 그 검사가 막는 Bash 는 발신·삭제·배포 목록(outgoing)과 시험 도구뿐이라
# 같은 일을 하는 터미널 명령 `issue-tracker schedule`(이 컴퓨터 안 기록만 바꿈)은 지나간다 → 그 폴더에서는 일깨움이 이 명령을 가리킨다.
# 막히는 도구 이름은 아예 말하지 않는다(부르면 막히고, 막히면 Claude 가 원님께 승인을 청하는 군말이 생기며 Mindshare 장부에 막힘 기록이 쌓인다).
MS_MARK = "mindshare.cli"
BIN_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "issue-tracker")
CLI_WHY = ("이 폴더는 Mindshare 검사가 연결 도구로 적기를 막아 같은 일을 하는 이 명령을 씁니다"
           "(이 컴퓨터 안 예약 칸 기록만 바꾸고 밖으로 보내는 것은 없습니다)")
NUDGE_CLI = ("이슈 추적기: 방금 Claude Code 밖에서 나중에 실행되는 일(예약 발송·알림·정기 작업)을 건 것으로 보입니다. 그렇다면 "
             "Bash 로 `%s --title \"<무엇을 누구에게 · 한 줄>\" --when \"YYYY-MM-DD HH:MM\" --via \"<어떤 길>\" --issue <이슈 번호>` "
             "를 한 번 불러 무엇을·언제·어떤 길로·어느 이슈 때문인지 적어 주세요(이슈를 모르면 --issue 를 빼고 · 반복이면 --when 에 cron 식). "
             + CLI_WHY + ". 예약이 걸렸는지 지금 모르면 결과를 확인한 뒤에라도 한 번 적어 주세요(이미 적었으면 다시 적지 않습니다). "
             "이슈 창 「예약」 칸에서 그 예약을 잊지 않게 보여 줍니다. 예약이 아니었으면 이 말은 무시하세요.")
TITLE_NUDGE_CLI = ("이슈 추적기: 방금 건 예약이 이슈 창 「예약」 칸에 예약 글 앞부분으로 보이고 있습니다. "
                   "Bash 로 `%s --id %s --title \"<이 예약이 하는 일 요약 한 줄>\"%s` 를 한 번만 불러 주세요"
                   "(제목은 사람이 읽을 20자 안팎 · 때·이슈 번호·비밀값은 빼고%s). --id 를 꼭 그대로 넣어 주세요"
                   "(빼면 이 예약에 붙지 않고 새 바깥 예약 줄이 생깁니다). 새 줄을 만들지 않고 그 예약의 제목만 바꿉니다. "
                   + CLI_WHY + ". 사용자에게 이 일을 따로 말하지 않아도 됩니다.")
ISSUE_ASK_CLI = (" --issue <이슈 번호>", " · --issue 는 이 폴더가 쓰는 이슈 번호 그대로, 모르면 빼고")


def cli_cmd(data_dir):
    """일깨움에 적는 터미널 명령 앞부분. 기록 자리를 그대로 넘긴다(Bash 에는 CLAUDE_PLUGIN_DATA 가 안 넘어와 훅과 자리가 갈릴 수 있다)."""
    return "python3 %s schedule --data %s" % (shlex.quote(BIN_PATH), shlex.quote(str(data_dir)))


def _ms_hook_in(path):
    text = _read_small(path, 1_000_000)
    if not text:
        return False
    try:
        data = json.loads(text)
    except ValueError:
        return False
    hooks = data.get("hooks") if isinstance(data, dict) else None
    groups = hooks.get("PreToolUse") if isinstance(hooks, dict) else None
    for g in groups if isinstance(groups, list) else []:
        hs = g.get("hooks") if isinstance(g, dict) else None
        for h in hs if isinstance(hs, list) else []:
            if isinstance(h, dict) and isinstance(h.get("command"), str) and MS_MARK in h["command"]:
                return True
    return False


def mcp_write_blocked(payload, env):
    """이 세션 폴더(CLAUDE_PROJECT_DIR · 없으면 훅 입력 cwd)의 .claude/settings.json·settings.local.json PreToolUse 에
    Mindshare 검사가 걸려 있나. 일깨움을 낼 때만 부른다(파일 두 개 · 예약과 상관없는 도구에서는 안 읽음)."""
    seen = []
    for f in (env.get("CLAUDE_PROJECT_DIR"), payload.get("cwd") if isinstance(payload, dict) else None):
        if not isinstance(f, str) or not f or f in seen:
            continue
        seen.append(f)
        if any(_ms_hook_in(os.path.join(f, ".claude", n)) for n in ("settings.json", "settings.local.json")):
            return True
    return False


def outside_nudge(data_dir, payload, env):
    """바깥 예약 일깨움 — Mindshare 검사가 걸린 폴더면 터미널 명령, 아니면 도구."""
    return NUDGE_CLI % cli_cmd(data_dir) if mcp_write_blocked(payload, env) else NUDGE


def title_nudge(rid, it, cli=None):
    """Claude 가 아직 제목을 안 지은 세션 예약이면 일깨움 글, 아니면 None. cli = 터미널 명령 앞부분(Mindshare 검사 폴더)."""
    if it.get("ctitle"):
        return None
    if cli:
        ask = ("", "") if it.get("issue") else ISSUE_ASK_CLI
        return TITLE_NUDGE_CLI % (cli, shlex.quote(rid), ask[0], ask[1])
    return TITLE_NUDGE % (OWN_PREFIX, rid, "" if it.get("issue") else ISSUE_ASK)


def _commands(cmd):
    """셸 명령 → 단순 명령마다 (머리 이름, 인자 목록). 따옴표를 풀고 ; && || | & ( ) 로 나눈다 · 넘겨주기(> <) 뒤 파일 이름은 뺀다 ·
    here 문서 본문은 명령이 아니므로 뺀다 · 앞의 VAR=값 과 sudo·env 같은 감싸개는 건너뛴다. 못 읽으면(따옴표가 안 닫힘) 빈 목록.
    타이머·맥 정기 작업이 쓰는 머리 규칙(실측으로 맞춤)이라 timeout·bash -c 는 벗기지 않는다(벗기는 것은 바깥 예약 일깨움만 · _parse)."""
    return [(h, a) for h, a, _ in _parse(cmd)]


def _set_var(vars_, name, value):
    """글자 그대로 넣은 값만 기억한다($ · 백틱이 든 값은 모름 → 지운다)."""
    if "$" in value or "`" in value:
        vars_.pop(name, None)
    else:
        vars_[name] = value


def _shell_body(args):
    """<셸> 의 인자 → -c 로 넘긴 명령 글(옵션 묶음 -lc · -c 따로 · -o 값 포함), 없으면 None(스크립트 파일 실행 등)."""
    k, has_c = 0, False
    while k < len(args) and args[k].startswith("-") and args[k] not in ("-", "--"):
        a = args[k]
        if a in ("-o", "-O"):
            k += 1
        elif not a.startswith("--") and "c" in a[1:]:
            has_c = True
        k += 1
    return args[k] if has_c and k < len(args) else None


def _parse(cmd, unwrap=False, depth=0, vars0=None):
    """_commands 와 같되 단순 명령마다 그때까지 글자 그대로 넣은 변수(S=/경로 · export S=…)를 함께 낸다.
    unwrap=True(바깥 예약 일깨움): timeout·gtimeout [옵션] 길이 를 건너뛰고, sh·bash·zsh … -c '<글>' 은 그 글 속 명령을 본다(SHELL_DEPTH 겹까지).
    명령 앞에만 붙인 VAR=값 은 그 명령의 인자 풀이에 안 쓰이고(셸 규칙) 다음 명령에도 안 남으므로 기억하지 않는다."""
    lines, keep, i = cmd.split("\n"), [], 0
    while i < len(lines):
        keep.append(lines[i])
        tags = [m.group(2) for m in HEREDOC.finditer(lines[i])]
        i += 1
        for tag in tags:
            while i < len(lines) and lines[i].strip() != tag:
                i += 1
            i += 1
    try:
        lx = shlex.shlex(" ; ".join(keep), posix=True, punctuation_chars=";&|()<>")
        lx.whitespace_split = True
        toks = list(lx)
    except ValueError:
        return []
    out, cur, skip = [], [], False
    for t in toks + [";"]:
        if t and set(t) <= set(";&|()<>"):
            if set(t) & set("<>"):
                skip = True               # 넘겨주기: 다음 낱말은 파일 이름
                continue
            if cur:
                out.append(cur)
            cur = []
            continue
        if skip:
            skip = False
            continue
        cur.append(t)
    res, vars_ = [], dict(vars0 or {})
    for c in out:
        j, pre = 0, {}
        while j < len(c):
            b = os.path.basename(c[j])
            m = re.match(r"^([A-Za-z_]\w*)=(.*)$", c[j], re.S)
            if m:
                pre[m.group(1)] = m.group(2)
                j += 1
            elif b in WRAP_HEADS:
                j += 1
                while j < len(c) and c[j].startswith("-"):
                    j += 2 if c[j] in ("-u", "-g") else 1
            elif unwrap and b in TIMEOUT_HEADS:
                j += 1
                while j < len(c) and c[j].startswith("-") and c[j] != "--":
                    j += 2 if c[j] in ("-s", "-k", "--signal", "--kill-after") else 1
                if j < len(c) and c[j] == "--":
                    j += 1
                if j < len(c) and TIMEOUT_DUR.match(c[j]):
                    j += 1
            elif unwrap and b in SHELL_HEADS and depth < SHELL_DEPTH and _shell_body(c[j + 1:]) is not None:
                res.extend(_parse(_shell_body(c[j + 1:]), unwrap, depth + 1, vars_))
                break
            else:
                if b == "export":
                    for a in c[j + 1:]:
                        m2 = re.match(r"^([A-Za-z_]\w*)=(.*)$", a, re.S)
                        if m2:
                            _set_var(vars_, m2.group(1), m2.group(2))
                res.append((b, c[j + 1:], dict(vars_)))
                break
        else:                             # 머리 없이 대입만(S=/경로) — 다음 명령부터 쓰인다
            for k, v in pre.items():
                _set_var(vars_, k, v)
    return res


def _read_small(path, limit=FILE_MAX):
    """보통 파일이고 limit 바이트 이하일 때만 글로 읽는다. 이름 있는 파이프·장치·폴더는 열기 전에 거르고, 열고 나서 한 번 더 본다
    (기다리지 않게 O_NONBLOCK). 아니면 None. 읽은 글은 돌려줄 뿐 어디에도 남기지 않는다."""
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            return None
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0))
    except (OSError, ValueError):
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > limit:
            return None
        buf = b""
        while len(buf) <= limit:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            buf += chunk
        if len(buf) > limit:
            return None
        return buf.decode("utf-8", "replace")
    except OSError:
        return None
    finally:
        os.close(fd)


def _expand(path, vars_):
    """경로 속 $VAR·${VAR}·~ 를 푼다: 같은 명령에서 글자 그대로 넣은 값과 HOME 만. 못 풀면 None(읽지 않음)."""
    home = os.path.expanduser("~")
    miss = []

    def sub(m):
        k = m.group(1) or m.group(2)
        if k in vars_:
            return vars_[k]
        if k == "HOME":
            return home
        miss.append(k)
        return ""
    p = _VAR.sub(sub, path)
    if miss:
        return None
    if p == "~" or p.startswith("~/"):
        p = home + p[1:]
    if not p or "$" in p or "`" in p or p.startswith("~"):
        return None
    return p


def _file_words(args, vars_, cwd, read):
    """바깥 도구에 넘긴 인자 속 "$(cat 파일)" · "$(< 파일)" 의 파일에 예약 발송 꼴 낱말이 있나(파일 하나라도)."""
    for a in args:
        for m in FILE_SUBST.finditer(a):
            p = _expand(m.group(1), vars_)
            if p is None:
                continue
            if not os.path.isabs(p):
                if not cwd:
                    continue              # 폴더를 모르면 상대 경로는 읽지 않는다
                p = os.path.join(cwd, p)
            text = (read or _read_small)(os.path.normpath(p))
            if text and OUTSIDE_WORDS.search(text):
                return True
    return False


def mac_regs(cmd):
    """맥 정기 작업을 실제로 거는 명령이면 [(종류, 이름 또는 None), …]. 종류 = launchd · crontab."""
    if not MAC_WORDS.search(cmd):
        return []
    out = []
    for head, args in _commands(cmd):
        if head == "launchctl" and args and args[0] in ("load", "bootstrap", "enable", "submit"):
            names = [os.path.basename(a)[:-6] for a in args[1:] if a.endswith(".plist")]
            if args[0] == "enable":
                names += [a.split("/")[-1] for a in args[1:] if re.match(r"^(?:gui|user|login)/[^/]+/.+|^system/.+", a)]
            if args[0] == "submit" and "-l" in args[:-1]:
                names.append(args[args.index("-l") + 1])
            names = [n for n in names if LABEL_OK.match(n)]
            if names:
                out.extend(("launchd", n) for n in names)
            else:
                out.append(("launchd", None))
        elif head == "crontab":
            rest, k = [], 0
            while k < len(args):
                if args[k] == "-u":
                    k += 2
                    continue
                rest.append(args[k])
                k += 1
            if rest and not any(a in ("-l", "-r") for a in rest):
                out.append(("crontab", "crontab"))
    return out


def outside_cmd(cmd, cwd=None, read=None):
    """Claude Code 밖에 예약을 거는 명령으로 보이나: 바깥 도구(aside·slack…·osascript·메일)가 명령의 머리이거나 Slack 을 부르는 curl 류가
    머리이고, 예약 발송 꼴 낱말이 명령 어딘가에 있거나(aside 에 넘기는 글은 here 문서에 있는 일이 많다 · 실측) 그 도구에 넘긴
    "$(cat 파일)" 의 파일 안에 있다(Mindshare 실사용 · 2026-12-03). timeout·gtimeout 과 bash/zsh -c 로 감싼 꼴은 벗겨 본다.
    grep·git commit·echo 의 인자·따옴표 속 도구 이름은 도구가 아니다. slack 명령줄 도구의 목록 보기와 osascript 의 지금 띄우는 알림은 아니다.
    cwd = 그 명령이 돈 폴더(상대 경로 파일용 · 없으면 상대 경로는 안 읽음) · read = 파일 읽기(시험·기록 재생용 · 기본은 _read_small)."""
    if not isinstance(cmd, str) or not OUTSIDE_TOOLS.search(cmd):
        return False
    words = bool(OUTSIDE_WORDS.search(cmd))
    if not words and "$(" not in cmd:
        return False
    for head, args, vars_ in _parse(cmd, unwrap=True):
        text = " %s " % " ".join(args)
        if not (OUTSIDE_TOOLS.search(head) or (head in NET_HEADS and OUTSIDE_TOOLS.search(text))):
            continue
        if head == "osascript" and NOTIFY_NOW.search(text) and not MAKE_NEW.search(text):
            continue
        if head.lower().startswith("slack") and CLI_READ.search(text):
            continue
        if words or _file_words(args, vars_, cwd, read):
            return True
    return False


# ─── 타이머(백그라운드 sleep · 2026-12-01 원님 손 시험) ─────────────────────────
# 「3분 뒤에 알려줘」에 Claude 가 CronCreate 대신 백그라운드 Bash `sleep 180` 을 걸었고 예약 칸이 못 잡았다. 무엇을 타이머로 보나는
# 이 맥 대화 기록(10/07~12/01)을 세어 정했다: sleep 이 든 Bash 953건 가운데 백그라운드는 129건 · 그중 반복문(while·until·for)
# 99건은 전부 무엇이 끝나길 기다리는 폴링 · sleep 뒤에 진짜 명령이 붙은 8건은 전부 빌드·서버·검사 기다리기 · 기다리기와 알리기만
# 있는 22건 중 담당 세션 8건은 전부 다른 담당 기다리기이고 본 세션 14건 중 13건이 사람을 위한 타이머(3분 알림 · 30분 진행 보고).
# 그래서 「본 세션 · 백그라운드 · 반복문 없음 · 기다리기(sleep)와 알리기(date·echo·printf·say·알림 띄우기 등)만 · 합 1분 이상」만 잡는다.
# 사람 말(「N분 뒤」)과 잇는 규칙은 쓰지 않는다: 진짜 타이머 13건 중 직전 사람 말에 그런 낱말이 있던 것은 2건뿐(나머지는 울린 뒤
# Claude 가 스스로 다시 건 것)이다.
TIMER_TELL = ("date", "echo", "printf", "true", ":", "say", "afplay", "terminal-notifier", "tput",
              "cd")                       # cd 는 기다리지도 확인하지도 않는다(Claude 가 명령 앞에 자주 붙인다)
_SLEEP_ARG = re.compile(r"^(\d+(?:\.\d+)?)([smhd]?)$")
_SUBST = re.compile(r"\$\((?!\s*date[\s)])|`")   # 명령 바꿔 넣기 $( … ) · 백틱 안에서 다른 명령이 돌 수 있다($(date …) 만 됨)


def timer_secs(cmd):
    """기다리기와 알리기만으로 된 명령이면 기다리는 초(합 · 1분 이상), 아니면 None."""
    if not isinstance(cmd, str) or "sleep" not in cmd or _SUBST.search(cmd):
        return None
    total, seen = 0.0, False
    for head, args in _commands(cmd):
        if head == "sleep":
            if not args:
                return None
            for a in args:
                m = _SLEEP_ARG.match(a)
                if not m:
                    return None           # 길이를 모름($DELAY 등)
                total += float(m.group(1)) * {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}[m.group(2)]
            seen = True
        elif head == "osascript":
            text = " %s " % " ".join(args)
            if not NOTIFY_NOW.search(text) or MAKE_NEW.search(text):
                return None
        elif head not in TIMER_TELL:
            return None                   # 반복문(while·until·for·do·done) · 빌드·확인 명령 · 파이프 받는 쪽 등
    return total if seen and TIMER_MIN_SECS <= total <= TIMER_MAX_SECS else None


_TELL_NOTE = re.compile(r"display\s+(?:notification|dialog|alert)\s+\"([^\"]*)\"")
_TELL_PLAIN = {"done", "ok", "waited", "finished", "complete", "completed", "끝", "완료", "종료", "알림", "타이머"}


def tell_text(cmd, whole=False):
    """타이머가 울릴 때 알릴 글(echo·printf·say 의 글 · 알림 띄우기의 글) → 한 줄. 짧거나(끝·done) 때만 담으면 빈 글.
    원님 2번 「지시 내용은 요약본으로」: 이 맥 실측 타이머 13건 중 12건에 알릴 글이 있었고 설명보다 내용을 담았다.
    whole=True 면 가리기·자르기 전 글 전체(빈칸만 고름)를 낸다 · 다시 걸기 잇기 열쇠(지문)로만 쓰고 기록에는 남기지 않는다."""
    bits = []
    for head, args in _commands(cmd):
        if head in ("echo", "printf", "say"):
            words, k = [], 0
            while k < len(args):          # 옵션은 뺀다(echo -n · say -v 목소리 · printf -v 변수)
                if args[k].startswith("-") and len(args[k]) > 1:
                    k += 2 if args[k] in ("-v", "-r", "-o", "-f", "-a", "-i", "-n") and head != "echo" else 1
                    continue
                words.append(args[k])
                k += 1
            bits.append(" ".join(words))
        elif head == "osascript":
            m = _TELL_NOTE.search(" ".join(args))
            if m:
                bits.append(m.group(1))
    return _tell_finish(bits, whole)


def _tell_finish(bits, whole, ps=False):
    """알릴 글 조각들 → 한 줄(짧거나 때만 담으면 빈 글 · whole 이면 가리기·자르기 전 글 전체). Bash · PowerShell 이 같이 쓴다.
    Bash 는 echo·printf 의 \\n 같은 이스케이프와 %s 같은 서식 자리를 지운다. PowerShell 은 역슬래시가 글자(윈도우 경로)라 그대로 둔다
    (반증 2026-12-03 R4: 「C:\\new\\table」 이 「C: ew able」 로 상했다 · PowerShell 이스케이프는 백틱이고 그 꼴은 이미 거른다)."""
    joined = " ".join(bits)
    text = joined if ps else re.sub(r"\$\([^)]*\)|\\[abfnrtv]|%[sdif]", " ", joined)
    t = clean_title(text)
    core = re.sub(r"[\W_]+", "", t)
    if len(core) < 4 or t.lower().strip(" .!") in _TELL_PLAIN:
        return ""
    return re.sub(r"\s+", " ", text).strip() if whole else t


# ─── PowerShell 타이머(윈도우 · 2026-12-03) ─────────────────────────
# 윈도우에서 PowerShell 도구가 켜져 있으면 Claude 는 PowerShell 을 주 셸로 쓴다(공식 문서 tools-reference 「PowerShell tool」).
# 그때 「3분 뒤에 알려줘」는 Bash 의 sleep 대신 Start-Sleep 꼴로 걸릴 것으로 본다(짐작 · 윈도우 실기 기록 없음). 규칙은 Bash 타이머와
# 같다: 백그라운드 · 본 세션 · 기다리기(Start-Sleep · sleep)와 알리기(Write-Host · Write-Output · echo · Get-Date · [console]::beep ·
# 폴더 옮기기)만 · 합 1분 이상. 반복문·조건({ }) · 관(|) · 변수·식($ · 괄호) · 백틱이 있으면 타이머로 보지 않는다(울릴 시각을 모름).
PS_SLEEP = ("start-sleep", "sleep")
PS_TELL = ("write-host", "write-output", "echo", "write", "out-host", "get-date", "set-location", "cd", "chdir", "sl")
PS_SAY = ("write-host", "write-output", "echo", "write", "out-host")
_PS_BEEP = re.compile(r"(?i)^\[console\]::beep\(\s*(?:\d+\s*,\s*\d+\s*)?\)$")
_PS_UNSAFE = re.compile(r"[{}|()&<>`@$\[\]]")
_PS_NUM = re.compile(r"^\d+(?:\.\d+)?$")


def _ps_statements(cmd):
    """PowerShell 명령 글 → [(문장, 따옴표 밖 글, 큰따옴표 안 글)] (; 와 줄바꿈으로 나눔). 따옴표가 안 닫히면 None."""
    out, cur, outside, dq, q = [], [], [], [], None
    for ch in cmd:
        if q:
            cur.append(ch)
            if ch == q:
                q = None
            elif q == '"':
                dq.append(ch)
            continue
        if ch in "'\"":
            q = ch
            cur.append(ch)
            continue
        if ch in ";\r\n":
            out.append(("".join(cur).strip(), "".join(outside), "".join(dq)))
            cur, outside, dq = [], [], []
            continue
        cur.append(ch)
        outside.append(ch)
    if q:
        return None
    out.append(("".join(cur).strip(), "".join(outside), "".join(dq)))
    return [x for x in out if x[0]]


def _ps_strip_comment(stmt):
    """PowerShell 주석을 뗀다: 따옴표 밖에서 낱말 첫머리(문장 처음 · 빈칸 뒤)의 # 부터 끝까지. 낱말 안의 #(회의#3)은 글자다
    (반증 2026-12-03 R4: shlex 는 낱말 안 # 부터 주석으로 봐 「회의#3 시작」 제목이 비었다). 문장 나누기(_ps_statements)는 그대로라
    주석 안 따옴표로 다음 줄을 가리는 꼴(주석 속임)은 예전처럼 한 문장으로 남는다(한계 · Bash 해석과 같은 원래 꼴)."""
    q = None
    for i, ch in enumerate(stmt):
        if q:
            if ch == q:
                q = None
            continue
        if ch in "'\"":
            q = ch
        elif ch == "#" and (i == 0 or stmt[i - 1].isspace()):
            return stmt[:i]
    return stmt


def _ps_words(stmt):
    lex = shlex.shlex(_ps_strip_comment(stmt), posix=True)
    lex.whitespace_split = True
    lex.commenters = ""                   # 주석은 위에서 낱말 첫머리 # 만 뗐다
    lex.escape = ""                       # 역슬래시는 글자(윈도우 경로) · PowerShell 의 이스케이프는 백틱(위에서 거름)
    try:
        return list(lex)
    except ValueError:
        return None


def _ps_commands(cmd):
    """→ [(머리 이름 소문자, 인자)] · 타이머로 볼 수 없는 꼴이 하나라도 있으면 None. [console]::beep(…) 은 ("beep", [])."""
    if not isinstance(cmd, str):
        return None
    stmts = _ps_statements(cmd)
    if not stmts:
        return None
    out = []
    for stmt, outside, dq in stmts:
        if _PS_BEEP.match(stmt):
            out.append(("beep", []))
            continue
        if _PS_UNSAFE.search(outside) or "$" in dq or "`" in dq:
            return None
        words = _ps_words(stmt)
        if not words:
            return None
        out.append((words[0].lower(), words[1:]))
    return out


def _ps_sleep_secs(args):
    """Start-Sleep 인자 → 초 · 모르면 None. 위치 인자 = 초 · -Seconds(-s · 앞글자 줄임) · -Milliseconds(-ms · 앞글자 줄임) ·
    -이름:값 꼴 · 그 밖(-Duration 등)은 모름."""
    vals, i = [], 0
    while i < len(args):
        a = args[i]
        unit = 1.0
        if a.startswith("-"):
            name, colon, val = a[1:].partition(":")
            low = name.lower()
            if low == "s" or (low and "seconds".startswith(low)):
                unit = 1.0
            elif low == "ms" or (low and "milliseconds".startswith(low)):
                unit = 0.001
            else:
                return None
            if not colon:
                i += 1
                if i >= len(args):
                    return None
                val = args[i]
        else:
            val = a
        vals.append((val, unit))
        i += 1
    if len(vals) != 1 or not _PS_NUM.match(vals[0][0]):
        return None
    return float(vals[0][0]) * vals[0][1]


def timer_secs_ps(cmd):
    """PowerShell: 기다리기와 알리기만으로 된 명령이면 기다리는 초(합 · 1분 이상), 아니면 None."""
    if not isinstance(cmd, str) or "sleep" not in cmd.lower():
        return None
    cmds = _ps_commands(cmd)
    if not cmds:
        return None
    total, seen = 0.0, False
    for head, args in cmds:
        if head in PS_SLEEP:
            secs = _ps_sleep_secs(args)
            if secs is None:
                return None
            total += secs
            seen = True
        elif head != "beep" and head not in PS_TELL:
            return None
    return total if seen and TIMER_MIN_SECS <= total <= TIMER_MAX_SECS else None


def tell_text_ps(cmd, whole=False):
    """PowerShell 타이머가 울릴 때 알릴 글(Write-Host · Write-Output · echo 의 글 · 색·구분자 옵션은 뺌) → 한 줄(tell_text 와 같은 규칙)."""
    bits = []
    for head, args in _ps_commands(cmd) or []:
        if head not in PS_SAY:
            continue
        words, k = [], 0
        while k < len(args):
            a = args[k]
            if a.startswith("-") and len(a) > 1:
                low = a[1:].split(":", 1)[0].lower()
                if any(x.startswith(low) for x in ("foregroundcolor", "backgroundcolor", "separator")) and ":" not in a:
                    k += 2
                    continue
                if any(x.startswith(low) for x in ("object", "inputobject")) and ":" not in a:
                    k += 1
                    continue
                k += 1                    # -NoNewline · -NoEnumerate 등 켜기만 하는 옵션
                continue
            words.append(a)
            k += 1
        bits.append(" ".join(words))
    return _tell_finish(bits, whole, ps=True)


def _tell(payload, whole=False):
    inp = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    cmd = str(inp.get("command") or "")
    return tell_text_ps(cmd, whole) if payload.get("tool_name") == "PowerShell" else tell_text(cmd, whole)


def _task_id(res):
    v = res.get("backgroundTaskId") if isinstance(res, dict) else None
    return v if isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", v) else None


def _is_timer_call(payload):
    """백그라운드로 건 본 세션(담당 세션 아님)의 타이머면 (명령, 초), 아니면 None."""
    inp = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    if inp.get("run_in_background") is not True or payload.get("agent_id") or payload.get("agentId"):
        return None
    cmd = inp.get("command") if isinstance(inp.get("command"), str) else ""
    secs = timer_secs_ps(cmd) if payload.get("tool_name") == "PowerShell" else timer_secs(cmd)
    return (cmd, secs) if secs else None


def dur_text(secs):
    s = int(round(float(secs)))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return "%d시간" % h + (" %d분" % m if m else "")
    if m:
        return "%d분" % m + (" %d초" % sec if sec else "")
    return "%d초" % sec


def _timer(db, payload, secs, at, proj):
    """타이머 한 줄을 적는다. 같은 세션에서 명령 속 같은 알릴 글을 같은 길이로 울린 뒤 15분 안에 다시 건 것이면 그 줄을 이어 쓴다."""
    inp = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    tid = _task_id(payload.get("tool_response"))
    if not tid:
        return                            # 번호가 없으면 끝을 맞출 길이 없다(판이 칸을 바꾸면 잡지 않는다 · 한계에 적음)
    sess = fp(db, payload.get("session_id")) if payload.get("session_id") else None
    ms = payload.get("duration_ms")
    start = at - dt.timedelta(milliseconds=float(ms)) if isinstance(ms, (int, float)) and 0 <= ms < 60000 else at
    fire = start + dt.timedelta(seconds=secs)
    desc = inp.get("description") if isinstance(inp.get("description"), str) else ""
    title = _tell(payload) or (clean_title(desc) if desc.strip() else "")
    # 잇기 열쇠: 명령 속 알릴 글 전체의 지문 · 제목은 36자에서 잘려 뒤가 다른 두 알림이 같아 보이므로 잘리기 전 글로.
    # 알릴 글이 없으면 잇지 않는다 · 설명은 Claude 가 매번 붙이는 이름이라 알릴 내용이 달라도 같다(「3분 타이머 실행」·「Timer」 ·
    # 검증 2회차 N1 · PM 기술 결정 2026-12-02: 틀린 「반복」 한 줄보다 하루 뒤 빠지는 끝남 줄이 쌓이는 쪽) → 설명은 제목 대비로만
    key = _tell(payload, whole=True)
    tfp = fp(db, "timer|" + key) if key else None
    issue, via = link_issue(desc + " " + str(inp.get("command") or ""))   # 직접 준 번호가 없으니 그 타이머 글(설명·명령) 속 번호만
    rid = "timer:%s:%s" % (sess, tid)
    # 다시 걸기 잇기(반증 1회차 V1 수리 · PM 기술 결정 2026-12-02): 같은 세션 + 명령 속 같은 알릴 글(없으면 잇지 않음) + 초까지 같은 길이 +
    # 앞 타이머가 울린 뒤 15분 안일 때만. 그 밖에는 언제나 새 줄이고 앞 줄의 끝남은 그대로 남는다(서로 다른 알림을 합쳐
    # 「N분마다 반복」으로 틀리게 보이고 앞 줄을 지웠다 · 앞 판은 길이 ±60초 · 창이 타이머 길이만큼이었다)
    prev, prev_end = None, None
    if rid not in db["items"] and tfp:
        for k, it in db["items"].items():
            if it.get("kind") != "timer" or it.get("sess") != sess or it.get("tfp") != tfp or \
                    int(round(float(it.get("secs") or 0))) != int(round(secs)):
                continue
            end = parse_t(it.get("gone")) if it.get("gone") else parse_t(it.get("fire_at"))
            rang = it.get("gone_why") == "울림" if it.get("gone") else (not it.get("lost") and end is not None and
                                                                      end <= at + dt.timedelta(seconds=TIMER_GRACE))
            # 건 프로그램이 죽어 멈춘 타이머(lost)는 울린 것으로 보지 않는다(반증 A1 · 같은 글로 다시 걸어도 「반복」으로 잇지 않음)
            if rang and end and dt.timedelta(0) <= at - end <= dt.timedelta(seconds=TIMER_REARM_MIN) and \
                    (prev_end is None or end > prev_end):
                prev, prev_end = k, end
    if prev:                              # 다시 걸기: 줄은 하나 · 번호·시각을 지금 것으로 · 마지막 울린 때를 남김
        it = db["items"].pop(prev)
        if not it.get("gone"):            # 알림·턴 끝 목록 없이 시각만 지난 것: 그 시각에 울린 것으로
            it["last"], it["fires"] = it.get("fire_at"), int(it.get("fires") or 0) + 1
        it["rearmed"] = True
    else:
        it = db["items"].get(rid) or {"created": iso(at)}
    it.update({"kind": "timer", "nid": tid, "tool": "PowerShell" if payload.get("tool_name") == "PowerShell" else "Bash", "sess": sess, "proj": proj or it.get("proj"), "secs": secs,
               "fire_at": iso(fire), "seen": iso(at), "touched": iso(at), "tfp": tfp})
    if not it.get("ctitle"):              # Claude 가 schedule_note 로 지은 제목이 있으면 그대로 · 없으면 알릴 글 · Bash 설명(Claude 가 쓴 것) · 길이
        it["title"] = title or "%s 타이머" % dur_text(secs)
    if issue and not (it.get("issue") and it.get("issue_via") == "직접"):
        it["issue"], it["issue_via"] = issue, via
    it.pop("gone", None)
    it.pop("gone_why", None)
    it.pop("gone_sure", None)
    it.pop("lost", None)
    db["items"][rid] = it
    return rid


def _end_timer(it, at, why, last=None):
    """타이머 끝 — 끝 알림을 받았거나 그 타이머를 건 프로그램이 살아 있는 채 진행 중 목록에서 빠진 때만 부른다(기록으로 확실 · 접어도 됨)."""
    it["gone"], it["gone_why"], it["gone_sure"] = iso(at), why, True
    it.pop("lost", None)
    if why == "울림":
        it["last"] = iso(last or at)
        it["fires"] = int(it.get("fires") or 0) + 1


_NOTICE_ID = re.compile(r"<task-id>\s*([A-Za-z0-9_-]{1,64})\s*</task-id>")
_NOTICE_ST = re.compile(r"<status>\s*([a-z_]+)\s*</status>")


def notices(prompt):
    """<task-notification> 글 → {번호: 상태}. 한 글에 알림이 여럿 묶여 와도 하나씩."""
    out = {}
    for block in str(prompt or "").split("<task-notification>")[1:]:
        block = block.split("</task-notification>", 1)[0]
        m = _NOTICE_ID.search(block)
        if m:
            st = _NOTICE_ST.search(block)
            out[m.group(1)] = st.group(1) if st else ""
    return out


def _bash_cwd(payload, env):
    """Bash 가 돈 폴더: 훅 입력 cwd(그때의 작업 폴더) · 없으면 CLAUDE_PROJECT_DIR."""
    for f in (payload.get("cwd") if isinstance(payload, dict) else None, env.get("CLAUDE_PROJECT_DIR")):
        if isinstance(f, str) and f:
            return f
    return None


def wants(payload):
    """PostToolUse 를 받을 만한가 — 파일을 열기 전에 가린다(Bash 는 거의 모든 턴에 불린다)."""
    name = payload.get("tool_name") if isinstance(payload, dict) else None
    if not isinstance(name, str) or name.startswith(OWN_PREFIX):
        return False
    if name in SESSION_TOOLS or name == CLOUD_TOOL or name.startswith(DESKTOP_PREFIX):
        return True
    if name == "Bash":
        inp = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
        cmd = inp.get("command") if isinstance(inp.get("command"), str) else ""
        return bool(mac_regs(cmd) or outside_cmd(cmd, cwd=_bash_cwd(payload, os.environ)) or _is_timer_call(payload))
    if name == "PowerShell":              # 윈도우 셸 도구: 타이머만(맥 정기 작업 · 바깥 예약 일깨움은 Bash 꼴 규칙이라 보지 않음)
        return bool(_is_timer_call(payload))
    low = name.lower()
    return name.startswith("mcp__") and ("schedul" in low or "remind" in low)


def _cron_row(db, rid, nid, prompt, cron, recurring, at, sess, proj, kind_tool, nxt=None, max_age_ms=None):
    it = db["items"].get(rid) or {}
    created = it.get("created") or iso(at)
    ph = fp(db, (prompt or "").strip())
    if it.get("ph") and it["ph"] != ph:   # 같은 자리에 다른 글(ScheduleWakeup 이 새 글로 다시 깨움): 제목·이슈를 새로
        for k in ("title", "ctitle", "issue", "issue_via"):
            it.pop(k, None)
    issue, via = (it.get("issue"), it.get("issue_via")) if it.get("issue") else link_issue(prompt)
    age_days = (max_age_ms / 86400000.0) if isinstance(max_age_ms, (int, float)) and max_age_ms > 0 else (
        SESSION_MAX_AGE_DAYS if kind_tool == "CronCreate" else WAKEUP_MAX_AGE_DAYS)
    it.update({"kind": "session", "nid": nid, "tool": kind_tool, "title": it.get("title") or summarize(prompt),
               "cron": cron, "recurring": bool(recurring), "sess": sess, "proj": proj or it.get("proj"),
               "created": created, "seen": iso(at), "ph": ph,
               "issue": issue, "issue_via": via, "touched": iso(at) if not it else it.get("touched", created)})
    if recurring:
        it["expires"] = it.get("expires") or iso(parse_t(created) + dt.timedelta(days=age_days))
    if nxt:
        it["next"] = iso(parse_t(nxt))
    if not recurring and nxt:
        it["fire_at"] = iso(parse_t(nxt))
    it.pop("gone", None)
    it.pop("gone_why", None)
    db["items"][rid] = it
    return it


def wake_cron(t):
    """다시 깨우기가 턴 끝 목록(session_crons)에 실리는 식: 깨어날 시각의 이 컴퓨터 시·분(실측 「4 19 * * *」 · 실행 파일 mSi)."""
    loc = local(t)
    return "%d %d * * *" % (loc.minute, loc.hour)


def post_tool(data_dir, payload, env=None, at=None, pid=None):
    """PostToolUse. → additionalContext 글 또는 None. 예약과 상관없는 도구면 파일을 열지도 않는다."""
    env = os.environ if env is None else env
    name = payload.get("tool_name") if isinstance(payload, dict) else None
    if not isinstance(name, str):
        return None
    inp = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    res = payload.get("tool_response")
    at = at or now(env)
    if name in ("Bash", "PowerShell"):
        cmd = inp.get("command") if isinstance(inp.get("command"), str) else ""
        tm = _is_timer_call(payload)
        if tm:                            # 타이머: 적기만 하고 Claude 에게 더 말하지 않는다(제목은 알릴 글·Claude 가 쓴 설명 · 턴이 안 늘어남)
            if not _task_id(res):
                return None               # 번호가 없으면 끝을 맞출 길이 없다(판이 칸을 바꾸면 잡지 않는다 · 한계에 적음)
            with tx(data_dir) as db:
                trid = _timer(db, payload, tm[1], at, proj_of(payload, env))
                if payload.get("session_id"):
                    sess = fp(db, payload["session_id"])
                    _note_session(db, sess, pid if pid is not None else claude_pid(), at, proj_of(payload, env))
                    owner = db["sessions"].get(sess) or {}
                    if trid in db["items"]:   # 이 타이머를 건 claude 프로그램(번호 + 시작 시각) — 울렸나를 그 프로그램이 살아 있나로 가린다(반증 A1)
                        db["items"][trid].pop("pid", None)
                        db["items"][trid].pop("pst", None)
                        if owner.get("pid"):
                            db["items"][trid]["pid"], db["items"][trid]["pst"] = owner["pid"], owner.get("pst")
            return None
        if name == "PowerShell":          # PowerShell 은 타이머만 본다(wants 와 같음)
            return None
        regs = mac_regs(cmd)
        if regs:
            names = sorted({n for _, n in regs if n})
            if names:                     # 이름을 모르면 줄을 만들지 않는다(가짜 「이름 모름」 줄) · 일깨움으로 Claude 가 적게 한다
                with tx(data_dir) as db:
                    for lb in names:
                        rid = "mac:" + lb
                        it = db["items"].get(rid) or {"created": iso(at)}
                        it.update({"kind": "mac", "nid": lb, "title": it.get("title") or (
                            "맥 crontab 정기 작업" if lb == "crontab" else "맥 정기 작업 " + lb)[:TITLE_MAX],
                            "proj": proj_of(payload, env), "touched": iso(at)})
                        it.pop("gone", None)
                        db["items"][rid] = it
            return outside_nudge(data_dir, payload, env)
        return outside_nudge(data_dir, payload, env) if outside_cmd(cmd, cwd=_bash_cwd(payload, env)) else None
    if name.startswith(OWN_PREFIX):
        return None
    proj = proj_of(payload, env)
    if name in SESSION_TOOLS:
        if isinstance(res, list):        # MCP 꼴 응답이 오면 글 안의 JSON 을 꺼낸다(내장 도구는 dict 로 온다 · 실측)
            res = _json_in(res)
        res = res if isinstance(res, dict) else {}
        nudge = None
        cli = cli_cmd(data_dir) if name in ("CronCreate", "ScheduleWakeup") and mcp_write_blocked(payload, env) else None
        with tx(data_dir) as db:
            sess = fp(db, payload.get("session_id")) if payload.get("session_id") else None
            _note_session(db, sess, pid if pid is not None else claude_pid(), at, proj)
            if name == "CronCreate" and res.get("id"):
                rid = "session:%s:%s" % (sess, res["id"])
                nudge = title_nudge(rid, _cron_row(db, rid, res["id"], inp.get("prompt"), inp.get("cron"),
                                                   inp.get("recurring", True) is not False, at, sess, proj, "CronCreate",
                                                   nxt=res.get("nextFireAt"), max_age_ms=res.get("maxAgeMs")), cli)
            elif name == "ScheduleWakeup":
                if inp.get("stop"):
                    for it in db["items"].values():
                        if it.get("sess") == sess and it.get("tool") == "ScheduleWakeup" and not it.get("gone"):
                            it["gone"], it["gone_why"], it["gone_sure"] = iso(at), "멈춤 요청", True
                elif res.get("scheduledFor") != 0:          # 0 = 걸리지 않음(실행 파일 2.1.332: 못 걸면 scheduledFor 0)
                    delay = inp.get("delaySeconds")
                    nxt = parse_t(res.get("scheduledFor")) or (at + dt.timedelta(seconds=float(delay)) if isinstance(delay, (int, float)) else None)
                    rid = "session:%s:wakeup" % sess      # 세션마다 하나(새로 걸면 앞의 것은 취소됨 · 실행 파일 2.1.332)
                    it = _cron_row(db, rid, None, inp.get("prompt") or inp.get("reason") or "스스로 다시 깨우기(/loop)",
                                   None, True, at, sess, proj, "ScheduleWakeup", nxt=iso(nxt) if nxt else None)
                    it["fire_at"], it["wcron"] = (iso(nxt), wake_cron(nxt)) if nxt else (None, None)
                    nudge = title_nudge(rid, it, cli)
            elif name == "CronDelete":
                nid = inp.get("id")
                it = db["items"].get("session:%s:%s" % (sess, nid))
                if it and not it.get("gone"):
                    it["gone"], it["gone_why"], it["gone_sure"] = iso(at), "지움", True       # 지우는 도구를 부른 것을 봄
            elif name == "CronList":
                jobs = res.get("jobs") if isinstance(res.get("jobs"), list) else []
                for j in jobs:
                    if isinstance(j, dict) and j.get("id"):
                        rid = "session:%s:%s" % (sess, j["id"])
                        it = _cron_row(db, rid, j["id"], j.get("prompt"), j.get("cron"), j.get("recurring", False) is True,
                                       at, sess, proj, "CronCreate", nxt=j.get("nextFireAt"))
                        it["touched"] = iso(at)            # 사람이 목록을 청해 봤다 = 다룬 것
        return nudge
    if name == CLOUD_TOOL:
        return _cloud(data_dir, inp, res, at, proj)
    if name.startswith(DESKTOP_PREFIX):  # 앱 예약 도구: 목록은 창이 파일로 읽는다. 여기서는 어느 이슈 때문인지만 이어 둔다
        if name.endswith(("create_scheduled_task", "update_scheduled_task")):
            tid = inp.get("taskId") or inp.get("id") or _json_in(res).get("id") or _json_in(res).get("taskId")
            text = " ".join(str(inp.get(k) or "") for k in ("prompt", "description", "displayName", "name"))
            issue, via = link_issue(text)
            if tid:
                with tx(data_dir) as db:
                    it = db["items"].get("desktop:" + str(tid)) or {"created": iso(at)}
                    it.update({"kind": "desktop-link", "nid": str(tid), "issue": it.get("issue") or issue,
                               "issue_via": it.get("issue_via") or via, "touched": iso(at), "proj": proj})
                    db["items"]["desktop:" + str(tid)] = it
        return None
    if "schedul" in name.lower() or "remind" in name.lower():   # 다른 연결 도구의 예약(예: …slack_schedule_message): 시각 칸이 있으면 적어 둔다
        when = next((inp.get(k) for k in ("post_at", "send_at", "scheduled_time", "scheduled_at", "fire_at", "at", "time")
                     if inp.get(k) not in (None, "")), None)
        text = " ".join(str(inp.get(k) or "") for k in ("text", "message", "title", "subject", "prompt"))
        if when is not None:
            with tx(data_dir) as db:
                rid = "outside:%s" % fp(db, name + "|" + str(when) + "|" + text)
                issue, via = link_issue(text)
                db["items"][rid] = {"kind": "outside", "nid": rid, "title": summarize(text) or name.split("__")[-1],
                                    "via": name.split("__")[1] if name.count("__") >= 2 else name, "fire_at": iso(parse_t(when)),
                                    "proj": proj, "issue": issue, "issue_via": via, "created": iso(at), "touched": iso(at)}
        return outside_nudge(data_dir, payload, env)
    return None


def _json_in(res):
    if isinstance(res, dict):
        return res
    if isinstance(res, list):
        for c in res:
            if isinstance(c, dict) and isinstance(c.get("text"), str):
                try:
                    v = json.loads(c["text"])
                    if isinstance(v, dict):
                        return v
                except ValueError:
                    continue
    if isinstance(res, str):
        try:
            v = json.loads(res)
            return v if isinstance(v, dict) else {}
        except ValueError:
            return {}
    return {}


def _triggers(obj, out):
    """RemoteTrigger 응답 json 안에서 예약처럼 생긴 것(id + cron_expression·run_once_at·next_run_at 중 하나)을 모두 찾는다."""
    if isinstance(obj, dict):
        if isinstance(obj.get("id"), str) and any(k in obj for k in ("cron_expression", "run_once_at", "next_run_at")):
            out.append(obj)
            return
        for v in obj.values():
            _triggers(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _triggers(v, out)


def _cloud(data_dir, inp, res, at, proj):
    action = str(inp.get("action") or "")
    body = res if isinstance(res, dict) else _json_in(res)
    raw = body.get("json")
    try:
        data = json.loads(raw) if isinstance(raw, str) else (raw if raw is not None else body)
    except ValueError:
        data = {}
    found = []
    _triggers(data, found)
    if not found and action not in ("list",):
        return None
    with tx(data_dir) as db:
        seen_ids = set()
        for t in found:
            rid = "cloud:" + t["id"]
            seen_ids.add(rid)
            it = db["items"].get(rid) or {"created": iso(at)}
            text = " ".join(str(t.get(k) or "") for k in ("name", "description", "prompt"))
            issue, via = (it.get("issue"), it.get("issue_via")) if it.get("issue") else link_issue(text)
            it.update({"kind": "cloud", "nid": t["id"], "title": _cut(mask(t.get("name") or "")) or summarize(text),
                       "cron": t.get("cron_expression") or None, "fire_at": iso(parse_t(t.get("run_once_at"))),
                       "next": iso(parse_t(t.get("next_run_at"))), "enabled": t.get("enabled", True) is not False,
                       "seen": iso(at), "touched": iso(at), "issue": issue, "issue_via": via,
                       "proj": it.get("proj") or (proj if action.startswith("create") else None)})   # 만든 폴더만(목록·실행으로 처음 본 폴더는 건 폴더가 아니다)
            it.pop("gone", None)
            db["items"][rid] = it
        if action == "list":             # 목록에 없는 옛 클라우드 예약 = 지워진 것
            for rid, it in db["items"].items():
                if it.get("kind") == "cloud" and rid not in seen_ids and not it.get("gone"):
                    it["gone"], it["gone_why"], it["gone_sure"] = iso(at), "목록에 없음", False   # 지웠는지 다른 까닭인지 모름
    return None


def crons_ok(crons):
    """턴 끝 목록이 믿을 만한 모양인가: 목록이고 줄마다 글자 번호(id)가 있다. 칸이 없거나 null 이거나 모양이 다르면 False
    (「칸 없음」 ≠ 「빈 목록」 · 2.1.332 는 예약이 없어도 빈 목록을 보낸다 · 판이 칸을 빼거나 바꾸면 맞추지 않는다)."""
    return isinstance(crons, list) and all(isinstance(c, dict) and isinstance(c.get("id"), str) and c["id"] for c in crons)


def _wake_of(db, wakes, c):
    """턴 끝 목록의 한 줄이 이 세션의 다시 깨우기면 그 기록 열쇠. 번호가 같거나 · 한 번짜리이면서 글 지문이나 식(깨어날 시·분)이 같을 때.
    글은 1000자에서 잘려 오므로(실행 파일 2.1.332) 긴 글은 식으로 맞춘다."""
    for k in wakes:
        if db["items"][k].get("nid") == c["id"]:
            return k
    if c.get("recurring") is True:
        return None
    ph = fp(db, str(c.get("prompt") or "").strip())
    sched = " ".join(str(c.get("schedule") or "").split())
    for k in wakes:
        it = db["items"][k]
        if it.get("ph") == ph or (it.get("wcron") and sched == it["wcron"]):
            return k
    return None


def tasks_ok(tasks):
    """턴 끝 진행 중 목록(background_tasks)이 믿을 만한 모양인가 — crons_ok 와 같은 규칙(칸 없음 ≠ 빈 목록)."""
    return crons_ok(tasks)


def _stop_timers(data_dir, payload, sid, env, at, pid, _start=proc_start):
    """Stop 의 background_tasks(이 세션에서 아직 도는 백그라운드 일)에 없는 타이머를 맞춘다. 칸이 없거나 모양이 다르면 맞추지 않는다.
    이 세션에 맞출 타이머가 없으면 파일을 건드리지 않는다.
    ★ 목록에 없다는 것만으로 「울림」이라 하지 않는다(반증 A1 · 2026-12-03 실제 claude 로 재현: 타이머를 건 claude 를 닫고 울릴 시각 뒤
    같은 세션을 --resume 으로 열자 첫 턴 끝에 「울림」으로 적혔다 · 다시 연 claude 의 진행 중 목록은 비어 있다).
    그 타이머를 건 claude 프로그램(번호 + 시작 시각)이 아직 살아 있을 때만 끝을 적는다: 시각이 지났으면 「울림」, 전이면 「울리기 전에 멈춤」.
    건 프로그램이 죽었으면 lost=dead(「멈춤 · 안 울림」 살펴볼 것 그대로) · 그 프로그램을 모르면 lost=unknown(「모름」).
    lost 는 끝이 아니다(gone 없음) — 울릴 시각 하루 뒤 칸에서 빠지는 규칙 · 끝 알림으로 끝나는 길은 그대로."""
    tasks = payload.get("background_tasks")
    if "background_tasks" not in payload or not tasks_ok(tasks):
        return
    db0 = load(data_dir)
    if db0 is None:
        return
    sess0 = fp(db0, sid)
    if not any(it.get("kind") == "timer" and it.get("sess") == sess0 and not it.get("gone") and not it.get("lost")
               for it in db0["items"].values()):
        return
    env = os.environ if env is None else env
    at = at or now(env)
    running = {t["id"] for t in tasks}
    cur = pid if pid is not None else claude_pid()
    cur_st = _start(cur) if cur else None          # 이 턴을 끝낸 프로그램 — 진행 중 목록은 이 프로그램의 것이다
    with tx(data_dir) as db:
        sess = fp(db, sid)
        _note_session(db, sess, cur, at, proj_of(payload, env))
        for it in db["items"].values():
            if it.get("kind") != "timer" or it.get("sess") != sess or it.get("gone") or it.get("lost") or it.get("nid") in running:
                continue
            # 건 프로그램을 모르면(번호를 못 읽은 기계 · 이 수리 전 옛 기록) 세션 기록으로 대신하지 않는다 — 다시 연 세션은 첫 턴에 세션 기록을
            # 새 프로그램으로 덮으므로(on_prompt) 그 값으로 가리면 반증 A1 이 그대로 난다. 「모름」으로 둔다(끝 알림이 오면 그것이 이긴다).
            opid, opst = it.get("pid"), it.get("pst")
            if not opid:
                it["lost"] = "unknown"
                continue
            if _start(opid) != opst:
                it["lost"] = "dead"
                continue
            if cur and cur_st is not None and (cur, cur_st) != (opid, opst):
                continue                    # 건 프로그램은 살아 있고 이 목록은 다른 프로그램 것(같은 세션을 두 곳에서 엶) — 그 프로그램의 턴 끝에 맞춘다
            fa = parse_t(it.get("fire_at"))
            if fa and fa <= at + dt.timedelta(seconds=TIMER_GRACE):
                _end_timer(it, at, "울림", last=min(fa, at))
            else:
                _end_timer(it, at, "울리기 전에 멈춤")


def on_stop(data_dir, payload, env=None, at=None, pid=None, _start=proc_start):
    """Stop: session_crons 가 그 세션의 진짜 목록이다. 기록과 맞춘다. 막는 출력은 내지 않는다.
    다시 깨우기(ScheduleWakeup)도 이 목록에 새로 뽑은 번호로 실린다(2026-12-01 격리 실측) → 그 번호와 잇는다."""
    env = os.environ if env is None else env
    if not isinstance(payload, dict):
        return
    sid = payload.get("session_id")
    if not isinstance(sid, str) or not sid:
        return
    _stop_timers(data_dir, payload, sid, env, at, pid, _start)
    if "session_crons" not in payload or not crons_ok(payload["session_crons"]):
        return                            # 칸 없음·모양 다름: 맞추지 않는다(살아 있는 예약을 「지움」으로 만들지 않는다)
    crons = payload["session_crons"]
    db0 = load(data_dir)
    if not crons and (db0 is None or not any(it.get("kind") == "session" and not it.get("gone") for it in db0["items"].values())):
        return                            # 예약이 없는 보통 턴: 파일을 건드리지 않는다
    at = at or now(env)
    proj = proj_of(payload, env)
    with tx(data_dir) as db:
        sess = fp(db, sid)
        mine = {rid: it for rid, it in db["items"].items() if it.get("kind") == "session" and it.get("sess") == sess}
        if not crons and not mine:
            return
        _note_session(db, sess, pid if pid is not None else claude_pid(), at, proj)
        wakes = [k for k, it in mine.items() if it.get("tool") == "ScheduleWakeup" and not it.get("gone")]
        live = set()
        for c in crons:
            rid = "session:%s:%s" % (sess, c["id"])
            old = db["items"].get(rid)
            if old and not old.get("gone"):
                live.add(rid)
                old["seen"] = iso(at)
                continue
            wk = _wake_of(db, wakes, c)
            if wk:                        # 다시 깨우기: 줄은 하나 그대로 · 번호만 지금 것으로
                live.add(wk)
                db["items"][wk]["nid"], db["items"][wk]["seen"] = c["id"], iso(at)
                continue
            live.add(rid)                 # 기록에 없던 것(플러그인을 켜기 전에 건 것 · 기록이 지워진 것 · 되살아난 것)
            _cron_row(db, rid, c["id"], c.get("prompt"), c.get("schedule"), c.get("recurring", False) is True,
                      at, sess, proj, "CronCreate")
        for rid, it in mine.items():
            if rid in live or it.get("gone"):
                continue
            fa, ex, lt = parse_t(it.get("fire_at")), parse_t(it.get("expires")), parse_t(it.get("last"))
            # 목록에서 빠진 것만 보고 까닭을 지어내지 않는다(2026-12-03 반증 뒤 PM 판정): 돈 것을 봤을 때만 「한 번 돌고 끝남」·
            # 「깨어난 뒤 다시 걸지 않음」(gone_sure · 접어도 됨). 그 밖은 「목록에서 빠짐」 류(칸에 그대로).
            sure = False
            if it.get("tool") == "ScheduleWakeup":            # 목록에서 빠진 다시 깨우기
                if fa and fa > at:
                    why = "깨기 전에 취소됨"
                elif fa and lt and lt >= fa - dt.timedelta(seconds=60):
                    why, sure = "깨어난 뒤 다시 걸지 않음", True
                else:
                    why = "시각이 지나 목록에서 빠짐" if fa else "목록에서 빠짐"
            elif not it.get("recurring") and (it.get("fires") or (fa and fa <= at)):
                why, sure = ("한 번 돌고 끝남", True) if it.get("fires") else ("시각이 지나 목록에서 빠짐", False)
            elif ex and ex <= at:
                why = "만료"
            else:
                why = "목록에서 빠짐"         # 지우는 도구를 부른 것을 봤으면 이미 「지움」으로 끝나 있다(PostToolUse CronDelete)
            it["gone"], it["gone_why"], it["gone_sure"] = iso(at), why, sure


def on_prompt(data_dir, payload, env=None, at=None, pid=None):
    """UserPromptSubmit: 세션 예약이 돌면 그 예약 글이 그대로 들어온다(머리표 없음 · 실측). 지문이 같으면 「돌았음」으로 적는다."""
    env = os.environ if env is None else env
    prompt = payload.get("prompt") if isinstance(payload, dict) else None
    sid = payload.get("session_id") if isinstance(payload, dict) else None
    if not isinstance(prompt, str) or not prompt.strip() or not isinstance(sid, str):
        return False
    db0 = load(data_dir)
    if db0 is None:
        return False
    if prompt.lstrip().startswith("<task-notification"):     # 백그라운드 일이 끝났다는 알림: 그 번호의 타이머만 끝낸다
        return _notice_timer(data_dir, db0, payload, prompt, sid, env, at, pid)
    sess, ph = fp(db0, sid), fp(db0, prompt.strip())
    if not any(it.get("ph") == ph and it.get("sess") == sess for it in db0["items"].values()):
        return False
    at = at or now(env)
    with tx(data_dir) as db:
        for it in db["items"].values():
            if it.get("ph") == ph and it.get("sess") == sess:
                it["fires"] = int(it.get("fires") or 0) + 1
                it["last"] = iso(at)
                it["seen"] = iso(at)
                if not it.get("recurring") and it.get("tool") == "CronCreate":
                    it["gone"], it["gone_why"], it["gone_sure"] = iso(at), "한 번 돌고 끝남", True   # 돈 것을 봄(예약 글이 들어옴)
        _note_session(db, sess, pid if pid is not None else claude_pid(), at, proj_of(payload, env))
    return True


def _notice_timer(data_dir, db0, payload, prompt, sid, env, at, pid):
    """<task-notification> 의 <task-id> 가 이 세션의 도는 타이머면 끝낸다(completed = 울림 · 그 밖 = 울리기 전에 멈춤).
    맞는 타이머가 없으면 파일을 건드리지 않는다."""
    ends = notices(prompt)
    sess0 = fp(db0, sid)
    if not any(it.get("kind") == "timer" and it.get("sess") == sess0 and it.get("nid") in ends and not it.get("gone")
               for it in db0["items"].values()):
        return False
    at = at or now(env)
    hit = False
    with tx(data_dir) as db:
        sess = fp(db, sid)
        for it in db["items"].values():
            if it.get("kind") == "timer" and it.get("sess") == sess and it.get("nid") in ends and not it.get("gone"):
                fa = parse_t(it.get("fire_at"))
                rang = ends[it["nid"]] == "completed" or (fa is not None and fa <= at + dt.timedelta(seconds=TIMER_GRACE))
                _end_timer(it, at, "울림" if rang else "울리기 전에 멈춤")    # 끝 명령이 실패해도 시각이 지났으면 울린 것
                hit = True
        _note_session(db, sess, pid if pid is not None else claude_pid(), at, proj_of(payload, env))
    return hit


# ─── 도구 schedule_note ───────────────────────────────────────
TOOL = {
    "name": TOOL_NAME,
    "description": ("Claude Code 밖에서 나중에 실행되는 일을 걸었을 때 그 예약을 이슈 창 「예약」 칸에 적는다(보기용 기록만 · 실제 예약은 "
                    "건드리지 않음). 예: aside·브라우저로 건 Slack 예약 발송, 메일 예약 발송, 캘린더 알림, 맥 정기 작업(launchd·crontab), "
                    "그 밖의 도구로 건 예약. CronCreate·ScheduleWakeup·RemoteTrigger·데스크톱 앱 예약·백그라운드 Bash 의 sleep 타이머는 저절로 "
                    "잡히므로 새로 적지 않는다. "
                    "다만 세션 예약을 건 직후 훅이 id 를 알려 주며 제목을 청하면 그 id 와 title 만 주어 한 번 부른다(새 줄 없이 제목만 바뀜 · "
                    "id 를 빼면 그 예약에 붙지 않고 새 바깥 예약으로 적힌다). "
                    "예약이 나갔는지 확인했거나 취소했으면 같은 id 로 result 를 준다. 사용자가 「예약 칸에 적어」라고 하지 않아도 예약을 건 "
                    "그 턴에 한 번 부른다."),
    "inputSchema": {"type": "object", "properties": {
        "title": {"type": "string", "description": "무엇을 누구에게 하는지 한 줄(36자 안팎 · 비밀값·연락처는 쓰지 않음). 예: 「팀장에게 회의 자료 DM」"},
        "when": {"type": "string", "description": "언제: 'YYYY-MM-DD HH:MM'(이 컴퓨터 시각) 또는 반복이면 cron 식 '0 8 * * 1-5'"},
        "via": {"type": "string", "description": "어떤 길로: 예 「Slack 예약 발송(aside)」 · 「Gmail 예약 발송」 · 「launchd」"},
        "issue": {"type": "string", "description": "어느 이슈 때문인지(이슈 번호 · 모르면 비움)"},
        "id": {"type": "string", "description": "결과를 적을 때: 처음 적을 때 돌려받은 예약 번호 · 제목만 적을 때: 훅이 알려 준 예약 번호"},
        "result": {"type": "string", "enum": ["sent", "failed", "cancelled"], "description": "결과를 적을 때: 나감 · 실패 · 취소"}},
        "required": []},
}


def note(data_dir, args, env=None, proj=None, at=None):
    """→ 돌려줄 글. 틀린 값이면 ValueError(까닭 글)."""
    env = os.environ if env is None else env
    at = at or now(env)
    args = args if isinstance(args, dict) else {}
    rid, result = (args.get("id") or "").strip(), args.get("result")
    if rid and not result and (args.get("title") or "").strip():     # 제목만 적기(세션 예약을 건 직후 훅이 청한 것 · 이름 고치기)
        title = clean_title(args.get("title"))
        if not title:
            raise ValueError("title 이 비었습니다(가린 뒤 남는 글이 없음).")
        with tx(data_dir) as db:
            key = _find(db, rid)
            if not key:
                raise ValueError("그 번호의 예약이 없습니다: %s" % rid)
            return _set_title(db["items"][key], title, args.get("issue"), at)
    if rid or result:
        if not rid or result not in ("sent", "failed", "cancelled"):
            raise ValueError("결과를 적으려면 id 와 result(sent·failed·cancelled)를 함께 주세요.")
        with tx(data_dir) as db:
            it = db["items"].get(rid) or db["items"].get("outside:" + rid)
            if not it:
                raise ValueError("그 번호의 예약이 없습니다: %s" % rid)
            it["result"], it["checked"], it["touched"] = result, iso(at), iso(at)
            if result in ("sent", "cancelled"):
                it["gone"], it["gone_why"] = iso(at), {"sent": "나감", "cancelled": "취소"}[result]
                if it.get("kind") in ("session", "timer"):   # 세션 예약·타이머는 Claude 가 적은 결과만으로 끝이 확실하지 않다(지우지 않고
                    it.setdefault("gone_sure", False)       # 「취소」만 적을 수 있음) · 0.7.0 처럼 펼침. 열쇠를 적어 앞 판 기록 다시 가리기와 가른다
            title = it.get("title")
        return "예약 칸에 결과를 적었습니다: %s 「%s」 → %s" % (rid, title, {"sent": "나감", "failed": "실패", "cancelled": "취소"}[result])
    title, when = _cut(mask(args.get("title") or "")), (args.get("when") or "").strip()
    if not title or not when:
        raise ValueError("예약을 적으려면 title(무엇을 누구에게)과 when(언제)을 주세요.")
    fire, cron = None, None
    if cron_next(when, at):
        cron = when
    else:
        fire = parse_t(when)
        if not fire:
            raise ValueError("when 을 읽지 못했습니다: 'YYYY-MM-DD HH:MM' 또는 cron 식으로 주세요.")
    issue, via = link_issue(title, args.get("issue"))
    with tx(data_dir) as db:              # id 가 없으면 언제나 바깥 예약(반증 S3ⓑ: 같은 식·시각의 세션 예약에 붙여 별개 예약이 사라졌다)
        rid = "outside:" + fp(db, "%s|%s|%s" % (title, when, args.get("via") or ""))[:10]
        it = db["items"].get(rid) or {"created": iso(at)}
        it.update({"kind": "outside", "nid": rid, "title": title, "via": _cut(mask(args.get("via") or ""), 30) or "바깥 예약",
                   "fire_at": iso(fire), "cron": cron, "recurring": bool(cron), "proj": proj, "issue": issue,
                   "issue_via": via, "touched": iso(at)})
        it.pop("gone", None)
        db["items"][rid] = it
    shown = when_text(fire, at) if fire else cron_text(cron)
    return "예약 칸에 적었습니다: %s 「%s」 · %s · %s%s. 나갔는지 확인하면 id=%s 로 result 를 적어 주세요." % (
        rid, title, shown, it["via"], (" · 이슈 " + issue) if issue else "", rid)


def _find(db, rid):
    """예약 번호 → 기록 열쇠. 전체 번호(session:…:…) · 바깥 예약 번호 · 맨 번호(CronCreate 가 돌려준 id)가 하나로 가리킬 때."""
    items = db["items"]
    for k in (rid, "outside:" + rid):
        if k in items and items[k].get("kind") != "desktop-link":
            return k
    hits = [k for k, it in items.items() if it.get("nid") == rid and it.get("kind") in ("session", "cloud", "outside", "mac", "timer")
            and not it.get("gone")]
    return hits[0] if len(hits) == 1 else None


def _set_title(it, title, issue, at):
    it["title"], it["ctitle"] = title, True
    if issue:
        it["issue"], it["issue_via"] = str(issue).strip()[:80], "직접"
    it["touched"] = it.get("touched") or iso(at)
    return "예약 칸 제목을 적었습니다: 「%s」%s" % (title, (" · 이슈 " + it["issue"]) if it.get("issue") else "")


# ─── 데스크톱 앱 · 맥 정기 작업(창이 읽을 때마다) ────────────────────
def desktop_dirs(env):
    """데스크톱 앱 자료 폴더들. ISSUE_TRACKER_DESKTOP_DIR 가 있으면 그것만(빈 값 = 안 찾음).
    윈도우(실기 확인 전 · 있는 폴더만): ① %LOCALAPPDATA%\\Claude-Data(공식 문서 desktop 「Windows virtual desktops」가 지키라고 적은
    앱 자료 폴더 · 그 안의 예약 파일 자리는 짐작) ② %APPDATA%\\Claude(옛 판 자리 · 짐작) ③ 스토어(MSIX) 판의
    %LOCALAPPDATA%\\Packages\\Claude_*\\LocalCache\\(Local\\Claude-Data · Roaming\\Claude)(3P 판 문서의 자리 꼴을 따라 짐작)."""
    v = env.get("ISSUE_TRACKER_DESKTOP_DIR")
    if v is not None:
        return [v] if v else []
    if oscompat.windows():
        local, roaming = env.get("LOCALAPPDATA") or "", env.get("APPDATA") or ""
        cands = []
        if local:
            cands.append(os.path.join(local, "Claude-Data"))
        if roaming:
            cands.append(os.path.join(roaming, "Claude"))
        if local:
            for pkg in sorted(glob.glob(os.path.join(local, "Packages", "Claude_*", "LocalCache"))):
                cands += [os.path.join(pkg, "Local", "Claude-Data"), os.path.join(pkg, "Roaming", "Claude")]
        return [d for d in cands if os.path.isdir(d)]
    return [os.path.join(os.path.expanduser("~"), "Library", "Application Support", "Claude")]


def desktop_tasks(env):
    """앱의 scheduled-tasks.json 들(코드 화면 · 코워크) → 예약 목록. 같은 번호는 하나로. 못 읽으면 빈 목록."""
    out, seen = [], set()
    for base in desktop_dirs(env):
        for pat in DESKTOP_GLOBS:
            for p in glob.glob(os.path.join(base, pat)):
                try:
                    if os.path.getsize(p) > DESKTOP_MAX:
                        continue
                    with open(p, encoding="utf-8") as fh:
                        d = json.load(fh)
                except (OSError, ValueError):
                    continue
                skips = d.get("recordedSkips") if isinstance(d.get("recordedSkips"), dict) else {}
                for t in d.get("scheduledTasks") or []:
                    if not isinstance(t, dict) or not t.get("id") or t["id"] in seen:
                        continue
                    seen.add(t["id"])
                    sk = skips.get(t["id"]) if isinstance(skips.get(t["id"]), list) else []
                    last_skip = sk[-1] if sk and isinstance(sk[-1], dict) else None
                    out.append({"id": str(t["id"]), "name": t.get("displayName") or "", "cron": t.get("cronExpression"),
                                "fire_at": parse_t(t.get("fireAt")), "enabled": t.get("enabled") is not False,
                                "last": parse_t(t.get("lastRunAt")), "created": parse_t(t.get("createdAt")),
                                "by_claude": t.get("madeByClaude") is True, "cwd": t.get("cwd") or "",
                                "skip": (last_skip or {}).get("reason")})
    return out


def app_running(ps_text=None):
    if ps_text is None:
        if oscompat.windows():            # 윈도우: ps 가 없다 · 앱 본체(Claude.exe)와 claude.exe 를 이름으로 못 가른다 → 모름
            return None
        try:
            ps_text = subprocess.run([PS, "-axo", "comm="], capture_output=True, text=True, encoding="utf-8", errors="replace",
                                     timeout=3).stdout
        except (OSError, subprocess.SubprocessError):
            return None
    return APP_PROC in ps_text


def mac_status(label, runner=None):
    """launchctl print gui/<uid>/<label> (crontab 이면 crontab -l) → {'loaded', 'running', 'exit', 'runs'} · 못 읽으면 None.
    읽기만 한다. 맥에 없음 = launchctl 113(Could not find service · 실측) · crontab 이 비었거나 없음. crontab 줄 내용은 남기지 않는다."""
    if not hasattr(os, "getuid"):          # 윈도우: 맥 정기 작업이 없다(launchctl · crontab · 사용자 번호 모두 없음) → 모름
        return None
    argv = [CRONTAB, "-l"] if label == "crontab" else [LAUNCHCTL, "print", "gui/%d/%s" % (os.getuid(), label)]
    try:
        if runner:
            out, rc = runner(argv)
        else:
            p = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3)
            out, rc = p.stdout, p.returncode
    except (OSError, subprocess.SubprocessError):
        return None
    if label == "crontab":
        lines = [ln for ln in (out or "").splitlines() if ln.strip() and not ln.lstrip().startswith("#")] if rc == 0 else []
        return {"loaded": bool(lines), "running": False, "exit": None, "runs": None}
    if rc == 113:
        return {"loaded": False}
    if rc != 0:
        return None
    st = re.search(r"\n\s*state = ([^\n]+)", out)
    ex = re.search(r"last exit code = (-?\d+)", out)
    rn = re.search(r"\n\s*runs = (\d+)", out)
    return {"loaded": True, "running": bool(st and st.group(1).strip() == "running"),
            "exit": int(ex.group(1)) if ex else None, "runs": int(rn.group(1)) if rn else None}


# ─── 창에 넣을 줄(view) ────────────────────────────────────────
def _forg(touched, at):
    t = parse_t(touched)
    if not t:
        return None, 0
    days = (local(at).date() - local(t).date()).days
    if days >= GONE_DAYS:
        return "잊혀진", days
    if days >= FADING_DAYS:
        return "잊혀져가는", days
    return None, days


_OLD_SURE = ("지움", "멈춤 요청")       # 앞 판 훅이 도구를 보고 적은 까닭(지움 = PostToolUse CronDelete · 멈춤 요청 = ScheduleWakeup stop)


def _gone_sure(it):
    """세션 예약·타이머의 끝남 줄을 접어도 되나(끝난 까닭이 기록으로 확실한가).
    0.7.0 부터 훅은 끝을 적을 때 gone_sure 를 함께 적는다 — 열쇠가 있으면 그 값만 따른다.
    열쇠가 없으면 앞 판 훅이 적은 끝(2026-12-03 실물: 0.6.0 훅이 CronDelete 를 보고 「지움」만 적은 세션 예약 3개가 0.7.0 창에서
    접히지 않았다 · 판을 올려도 먼저 열어 둔 세션은 앞 판 훅으로 계속 적을 수 있다)이거나 결과 적기(note)가 적은 끝이다.
    남은 까닭 글과 기록으로 지금 판과 같은 근거를 다시 가린다.
      세션 예약 — 접음: 지움 · 멈춤 요청 · 돈 것을 본(fires) 한 번짜리 · 깨어난 것을 본(마지막 ≥ 깰 시각 - 60초) 스스로 깨우기 · 나감·취소를 적은 것.
                  펼침: 만료 · 목록에서 빠짐 · 깨기 전에 취소됨 · 시각이 지나 목록에서 빠짐 · 돈 것을 못 본 한 번짜리 · 모르는 까닭.
        ★ 앞 판의 「지움」은 턴 끝 목록에서 빠진 반복 예약에도 짐작으로 붙었다(지금 판은 「목록에서 빠짐」) — 글만으로는 둘을 못 가른다.
          그래도 접는다: 짐작 「지움」 줄도 화면 글은 원래 「지움」(살펴볼 것 아님)이라 접어서 새로 감추는 신호가 없고, 2026-12-03 실측에서
          앞 판 「지움」 6건이 모두 대화 기록의 CronDelete 와 시각이 맞았다(한계 · README).
      타이머 — 앞 판은 다시 연 세션의 빈 진행 중 목록으로도 「울림」을 적었다(반증 A1) → 나감·취소를 적은 것만 접는다."""
    if "gone_sure" in it:
        return it.get("gone_sure") is True
    if it.get("result") in ("sent", "cancelled"):   # Claude 가 결과를 적은 것(schedule_note · 바깥 예약 줄과 같은 근거)
        return True
    if it.get("kind") != "session":
        return False
    why = it.get("gone_why")
    if why in _OLD_SURE:
        return True
    if why == "한 번 돌고 끝남":
        return bool(it.get("fires"))
    if why == "깨어난 뒤 다시 걸지 않음":
        fa, lt = parse_t(it.get("fire_at")), parse_t(it.get("last"))
        return bool(fa and lt and lt >= fa - dt.timedelta(seconds=60))
    return False


def _row(kind, title, state, alert, why, at, nxt=None, last=None, issue=None, proj=None, when=None, touched=None,
         sort=5, rid=None, long_running=False, fold=False):
    """fold = 창이 「끝난 예약 N개」 아래로 접어도 되나. 끝난 까닭이 기록으로 확실한 끝남만(지움 · 멈춤 요청 · 돈 것을 본 한 번짜리 ·
    나감·취소 · 울림 확인 · 울리기 전에 멈춤 확인 · 앱 예약 한 번 돎). 까닭 모를 끝남(맥에서 사라짐 · crontab 빔 · 만료 · 소식 없이
    시각이 지남 · 목록에서 빠짐)은 칸에 그대로 둔다(2026-12-03 반증 뒤 PM 판정 · 판정 자리는 여기 한 곳 · 창은 이 값만 따른다).
    세션 예약·타이머의 끝남은 _gone_sure 가 가린다(앞 판 기록 포함).
    「끝남」이 아니거나 살펴볼 것이면 언제나 False."""
    forg, days = (_forg(touched, at) if long_running else (None, 0))
    if forg:
        alert = True
    return {"id": rid, "kind": kind, "kind_label": KIND_LABEL.get(kind, kind), "title": title or "(이름 없음)", "state": state,
            "alert": bool(alert), "why": why or "", "next": when_text(nxt, at) if nxt else "", "last": when_text(last, at) if last else "",
            "issue": issue or "", "proj": folder(proj), "when": when or "", "forg": forg or "", "days": days,
            "fold": bool(fold) and state == "끝남" and not alert,
            "_sort": (0 if alert else 1, sort, iso(nxt) or "9999")}


def view(data_dir, at=None, env=None, proj=None, _start=proc_start, ps_text=None, launch_runner=None):
    """→ {"rows": [...], "alerts": n, "counts": {...}, "sig": 지문}. 무엇이 깨져도 빈 칸으로(창은 이슈를 계속 보인다)."""
    env = os.environ if env is None else env
    at = at or now(env)
    rows = []
    memo = {}

    def start(pid):                       # 같은 세션 예약 여럿이 같은 프로세스를 가리킨다 — 한 번만 묻는다
        if pid not in memo:
            memo[pid] = _start(pid)
        return memo[pid]
    db = load(data_dir) or empty()
    items = db.get("items", {})
    keep = at - dt.timedelta(hours=KEEP_ENDED_HOURS)
    for rid, it in items.items():
        try:
            rows.extend(_rows_for(rid, it, db, at, keep, start, launch_runner))
        except Exception:  # noqa: BLE001 — 한 줄이 깨져도 나머지는 보인다
            continue
    try:
        tasks = desktop_tasks(env)
    except Exception:  # noqa: BLE001
        tasks = []
    if tasks:
        running = app_running(ps_text) if any(t["enabled"] and t["by_claude"] for t in tasks) else None
        for t in tasks:
            if not t["by_claude"]:        # 원님 「claude를 통해 걸어놓은 예약만」 — 앱 화면에서 사람이 손으로 만든 예약은 넣지 않는다
                continue
            link = items.get("desktop:" + t["id"], {})
            nxt = t["fire_at"] if t["fire_at"] and not t["cron"] else (cron_next(t["cron"], at) if t["cron"] else None)
            if nxt and t["fire_at"] and not t["cron"] and nxt <= at:
                nxt = None
            if not t["enabled"]:
                st, alert, why = "꺼짐", False, "앱에서 꺼 둠"
            elif t["fire_at"] and not t["cron"] and t["last"]:
                st, alert, why = "끝남", False, "한 번 돌고 끝남"
            elif running is False:
                st, alert, why = "멈춤", True, "앱이 꺼져 있어 안 돎"
            elif t["skip"]:
                st, alert, why = "도는 중", True, "지난번 건너뜀: %s" % str(t["skip"])[:20]
            else:
                st, alert, why = "도는 중", False, "앱이 켜져 있는 동안 돎"
            if st == "끝남" and t["last"] and t["last"] < keep:
                continue
            rows.append(_row("desktop", _cut(mask(t["name"])) or "(이름 없음)", st, alert, why,
                             at, nxt=nxt, last=t["last"], issue=link.get("issue"),
                             proj=(os.path.basename(t["cwd"].rstrip("/")) if t["cwd"] else "") or link.get("proj"),   # 도는 폴더 · 없으면 Claude 가 만든 폴더
                             when=cron_text(t["cron"]) if t["cron"] else "한 번",
                             touched=link.get("touched") or iso(t["created"]), sort=3, rid="desktop:" + t["id"],
                             long_running=st == "도는 중" and bool(t["cron"]), fold=st == "끝남"))   # 앱 기록의 lastRunAt = 돈 것을 봄
    if proj:                              # 지금 보는 프로젝트를 앞으로(줄의 이름과 같은 꼴로 견준다 · 분해형 한글)
        want = folder(proj)
        for r in rows:
            r["_sort"] = (r["_sort"][0], 0 if r["proj"] == want else 1) + r["_sort"][1:]
    rows.sort(key=lambda r: r["_sort"])
    for r in rows:
        r.pop("_sort", None)
    counts = {}
    for r in rows:
        counts[r["state"]] = counts.get(r["state"], 0) + 1
    sig = hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    return {"rows": rows, "alerts": sum(1 for r in rows if r["alert"]), "counts": counts, "sig": sig}


def _rows_for(rid, it, db, at, keep, _start, launch_runner):
    kind = it.get("kind")
    gone = parse_t(it.get("gone"))
    if kind == "desktop-link":
        return []
    if gone and gone < keep:
        return []
    title, issue, proj = it.get("title"), it.get("issue"), it.get("proj")
    last = parse_t(it.get("last"))
    if kind == "session":
        when = cron_text(it.get("cron")) if it.get("cron") else ("스스로 다시 깨우기" if it.get("tool") == "ScheduleWakeup" else "한 번")
        if gone:
            return [_row("session", title, "끝남", False, it.get("gone_why", ""), at, last=last, issue=issue, proj=proj, when=when,
                         sort=9, rid=rid, fold=_gone_sure(it))]
        exp = parse_t(it.get("expires"))
        if exp and exp <= at:
            return [_row("session", title, "끝남", False, "만료(%s)" % when_text(exp, at), at, last=last, issue=issue, proj=proj,
                         when=when, sort=9, rid=rid)]
        alive = session_alive(db, it.get("sess"), _start)
        fa = parse_t(it.get("fire_at"))
        nx = parse_t(it.get("next"))
        nxt = (cron_next(it["cron"], at) if it.get("recurring") and it.get("cron") else None) or (fa if fa and fa > at else None) or \
            (nx if it.get("tool") == "ScheduleWakeup" and nx and nx > at else None)
        if alive:
            if exp and (exp - at).total_seconds() <= SOON_DAYS * 86400:
                return [_row("session", title, "도는 중", True, "%s 만료" % when_text(exp, at), at, nxt=nxt, last=last, issue=issue,
                             proj=proj, when=when, touched=it.get("touched"), sort=2, rid=rid, long_running=True)]
            return [_row("session", title, "도는 중", False, "세션이 열려 있는 동안 돎", at, nxt=nxt, last=last, issue=issue, proj=proj,
                         when=when, touched=it.get("touched"), sort=2, rid=rid, long_running=bool(it.get("recurring")))]
        if alive is None:
            return [_row("session", title, "모름", True, "세션이 열려 있는지 못 읽음", at, nxt=nxt, last=last, issue=issue, proj=proj,
                         when=when, sort=4, rid=rid)]
        if it.get("tool") == "ScheduleWakeup":
            wf = fa or nx
            why = ("세션이 닫혀 멈춤 · %s 전에 다시 열면 이어짐" % when_text(wf, at)) if wf and wf > at else \
                "세션이 닫혀 멈춤 · 그 시각에 안 깸(다시 열어도 안 돌아옴)"
        elif not it.get("recurring") and fa and fa <= at:
            why = "세션이 닫혀 있어 %s 에 안 돎" % when_text(fa, at)
        else:
            why = "세션이 닫혀 멈춤 · 다시 열면 이어짐" + ((" (%s 만료)" % when_text(exp, at)) if exp else "")
        return [_row("session", title, "멈춤", True, why, at, nxt=None, last=last, issue=issue, proj=proj, when=when, sort=1, rid=rid)]
    if kind == "timer":
        return _timer_rows(rid, it, db, at, keep, _start)
    if kind == "cloud":
        when = cloud_when(it.get("cron"), at) if it.get("cron") else "한 번"
        seen = parse_t(it.get("seen"))
        ago = (local(at).date() - local(seen).date()).days if seen else None
        if gone:
            return [_row("cloud", title, "끝남", False, it.get("gone_why", ""), at, issue=issue, proj=proj, when=when, sort=9, rid=rid)]
        nxt = parse_t(it.get("next"))
        if (not nxt or nxt <= at) and it.get("cron"):          # 마지막으로 본 「다음」이 지났으면 식으로 다시(클라우드 식은 UTC)
            nxt = cron_next(it["cron"], at, dt.timezone.utc)
        if not it.get("enabled", True):
            return [_row("cloud", title, "꺼짐", False, "꺼 둠 (마지막 확인 %s)" % (when_text(seen, at) if seen else "모름"), at,
                         issue=issue, proj=proj, when=when, sort=8, rid=rid)]
        why = "세션과 상관없이 돎 · 마지막 확인 %s" % (when_text(seen, at) if seen else "모름")
        stale = ago is not None and ago >= FADING_DAYS
        return [_row("cloud", title, "도는 중", stale, why, at, nxt=nxt if nxt and nxt > at else None, last=last, issue=issue,
                     proj=proj, when=when, touched=it.get("touched"), sort=3, rid=rid, long_running=True)]
    if kind == "outside":
        fa = parse_t(it.get("fire_at"))
        when = cron_text(it.get("cron")) if it.get("cron") else "한 번"
        via = it.get("via") or "바깥 예약"
        if it.get("result") == "failed":
            return [_row("outside", title, "실패", True, via + " · 나가지 않음", at, last=parse_t(it.get("checked")), issue=issue,
                         proj=proj, when=when, sort=0, rid=rid)]
        if gone:                          # 나감·취소 = Claude 가 결과를 적은 것(기록으로 확실)
            return [_row("outside", title, "끝남", False, via + " · " + it.get("gone_why", ""), at, last=parse_t(it.get("checked")) or fa,
                         issue=issue, proj=proj, when=when, sort=9, rid=rid, fold=it.get("result") in ("sent", "cancelled"))]
        if it.get("cron"):
            return [_row("outside", title, "도는 중", False, via + " · 이 컴퓨터에서 확인할 길 없음", at, nxt=cron_next(it["cron"], at),
                         issue=issue, proj=proj, when=when, touched=it.get("touched"), sort=3, rid=rid, long_running=True)]
        if fa and fa > at:
            return [_row("outside", title, "예정", False, via, at, nxt=fa, issue=issue, proj=proj, when=when, sort=4, rid=rid)]
        late = (at - fa).total_seconds() / 3600.0 if fa else 0
        forg = "잊혀진" if late >= GONE_DAYS * 24 else ("잊혀져가는" if late >= FADING_DAYS * 24 else "")
        r = _row("outside", title, "확인 필요", True, via + " · %s 이 지남 · 나갔는지 확인 안 됨" % (when_text(fa, at) if fa else "걸 시각"),
                 at, last=None, issue=issue, proj=proj, when=when, sort=0, rid=rid)
        r["forg"], r["days"] = forg, int(late // 24)
        return [r]
    if kind == "mac":
        lb = it.get("nid")
        if not lb or lb == "(이름 모름)":            # 옛 기록의 이름 모를 줄은 보이지 않는다(반증 S2)
            return []
        st = mac_status(lb, launch_runner)
        if st is None:
            return [_row("mac", title, "모름", True, "상태를 못 읽음 (이름 %s)" % lb, at, issue=issue, proj=proj, sort=4, rid=rid)]
        if not st.get("loaded"):                   # 맥에 없음 = 끝남 · 마지막으로 건 때부터 하루 뒤 칸에서 빠짐
            reg = parse_t(it.get("touched")) or parse_t(it.get("created"))
            if reg and reg < keep:
                return []
            return [_row("mac", title, "끝남", False, "crontab 이 비어 있음" if lb == "crontab" else "맥에 등록돼 있지 않음", at,
                         issue=issue, proj=proj, sort=9, rid=rid)]
        if lb == "crontab":
            return [_row("mac", title, "도는 중", False, "crontab 에 걸려 있음 · 맥이 켜져 있는 동안 돎", at, issue=issue, proj=proj,
                         touched=it.get("touched"), sort=3, rid=rid, long_running=True)]
        if st.get("exit") not in (None, 0):
            return [_row("mac", title, "실패", True, "마지막 종료 코드 %s" % st["exit"], at, issue=issue, proj=proj, sort=0, rid=rid,
                         when="실행 %s회" % st.get("runs") if st.get("runs") is not None else "")]
        return [_row("mac", title, "도는 중", False, "맥이 켜져 있는 동안 돎" + (" · 실행 %s회" % st["runs"] if st.get("runs") else ""), at,
                     issue=issue, proj=proj, touched=it.get("touched"), sort=3, rid=rid, long_running=True)]
    return []


def _timer_rows(rid, it, db, at, keep, _start):
    """타이머 줄. 끝남(알림·턴 끝 목록) · 도는 중 · 세션이 닫혀 멈춤(다시 열어도 안 이어짐) · 모름 · 울릴 시각이 지났는데 아무 말이
    없으면 끝남(시각이 지남). 울릴 시각 하루 뒤에는 칸에서 빠진다(한 번짜리라 더 할 일이 없다)."""
    title, issue, proj = it.get("title"), it.get("issue"), it.get("proj")
    secs = float(it.get("secs") or 0)
    when = ("%s마다 반복" % dur_text(secs)) if it.get("rearmed") else ("%s 뒤 한 번" % dur_text(secs))
    last, fa = parse_t(it.get("last")), parse_t(it.get("fire_at"))
    if it.get("gone"):
        return [_row("timer", title, "끝남", False, it.get("gone_why", ""), at, last=last, issue=issue, proj=proj, when=when,
                     sort=9, rid=rid, fold=_gone_sure(it))]
    if fa and fa < keep:
        return []
    srec = db.get("sessions", {}).get(it.get("sess")) or {}
    if it.get("pid"):                     # 건 프로그램이 살아 있나(다시 연 세션의 새 프로그램이 아니라 · 반증 A1)
        alive = it.get("lost") != "dead" and _start(it["pid"]) == it.get("pst")
        same = (srec.get("pid"), srec.get("pst")) == (it["pid"], it.get("pst"))   # 세션 「마지막으로 본 때」가 그 프로그램 것인가
    else:
        alive, same = (False if it.get("lost") == "dead" else session_alive(db, it.get("sess"), _start)), True
    if it.get("lost") == "unknown":
        return [_row("timer", title, "모름", True, "그 세션 프로그램을 못 읽어 울렸는지 모름", at, last=last, issue=issue, proj=proj,
                     when=when, sort=4, rid=rid)]
    if alive and fa and fa <= at:
        return [_row("timer", title, "끝남", False, "시각이 지남", at, last=last or fa, issue=issue, proj=proj, when=when,
                     sort=9, rid=rid)]
    if alive:
        return [_row("timer", title, "도는 중", False, "세션이 열려 있는 동안 돎", at, nxt=fa, last=last, issue=issue, proj=proj,
                     when=when, sort=2, rid=rid)]
    if alive is None:
        return [_row("timer", title, "모름", True, "세션이 열려 있는지 못 읽음", at, nxt=fa if fa and fa > at else None, last=last,
                     issue=issue, proj=proj, when=when, sort=4, rid=rid)]
    seen = parse_t(srec.get("seen"))
    if fa and fa <= at and seen and seen >= fa and same and it.get("lost") != "dead":
        return [_row("timer", title, "끝남", False, "시각이 지남", at, last=last or fa, issue=issue, proj=proj, when=when,
                     sort=9, rid=rid)]
    # 340 폭 창에서 둘째 줄이 잘려도 앞은 보이게 「다시 열어도 안 이어짐」(세션 예약의 「다시 열면 이어짐」과 갈리는 점)을 앞에 둔다(2026-12-01 실물 그림)
    why = ("세션이 닫혀 %s 에 안 울림" % when_text(fa, at)) if fa and fa <= at else \
        ("세션이 닫혀 멈춤 · 다시 열어도 안 이어짐" + (" · %s 에 안 울림" % when_text(fa, at) if fa else ""))
    return [_row("timer", title, "멈춤", True, why, at, nxt=None, last=last, issue=issue, proj=proj, when=when, sort=1, rid=rid)]


def sig(data_dir, at=None, env=None):
    """창의 「바뀌었나」 지문에 섞을 값 — 계산 결과(살아 있나·몇 분 남음 포함)의 지문."""
    try:
        return view(data_dir, at=at, env=env)["sig"]
    except Exception:  # noqa: BLE001
        return "x"
