"""issues_core — 이슈 추적기(명시형 ㉯)의 저장·규칙·보기. 표준 라이브러리만 · 네트워크 0 · python3.9 호환.

범용 이슈 추적기 4단계 시제품(운영 코드 아님).
이슈는 사용자가 맡긴 일을 Claude 가 알아서 만들고 메인 → 서브 → 엑스트라(3단)로 묶는다(guide_text · 만든 뒤 한 줄로 알림).
사용자가 「이슈로 만들어」라고 해도 되고, 「지워」·「메인으로」·「○○ 밑으로」로 되돌린다(취소 · 떼어 내기 · 옮기기).

저장(이 컴퓨터 안 한 파일 · ${CLAUDE_PLUGIN_DATA}/issues.json · 600):
  이슈마다 = 번호(n · 자리 번호 code) · 시각(t0 만든 · t1 마지막 손댐 · end 끝낸 · det 떼어 낸) · 제목(200자) ·
             상태(st · 보류면 hold = 무엇을 기다리나: until=parent|날짜|없음 · sat=조건이 채워진 시각) ·
             부모(pa) · 폴더 이름(proj — 경로 아님) · 자식 번호를 매긴 수(kids) · 만든 까닭(by: user|claude · 없으면 모름)
  그 밖 = welcomed(처음 안내를 띄운 시각) · adopted(옮겨 온 기록 자리 이름·시각) · stores_told(첫 화면에 알린 다른 기록 자리
         이름들 · 같은 목록이면 다시 알리지 않는다) · auto_told(0.6.0 「알아서 만듭니다」 안내를 띄운 시각 · 새 설치는 처음 안내 때) · window_told(맥이 아닌 컴퓨터의 창 안내) ·
         allow_told(윈도우의 「명령줄을 읽지 못해 자동 허용 안 함」 안내를 띄운 시각 · 한 번만) — 세션 번호는 남기지 않는다(5단계에서 focus 를 없앴다)
  연결 기억(connections.json · lib/connect/registry)과 따라가기 신호(follow.json · lib/connect/follow)는 같은 자리의 다른 파일
  저장하지 않는 것 = 프롬프트 원문 · 도구 출력 · 대화 본문 · 경로 · 세션 번호
  「마지막 손댐」(t1)은 도구로 그 이슈를 실제로 다룰 때만 옮긴다 — 만들기 · 상태·제목 바꾸기 · 같은 일 다시 꺼내기.
  서브·엑스트라를 다루면 그 위 열린 이슈도 다룬 것으로 센다(목록 보기는 아님 · 팀원 배포 준비 검증).
  끝난 이슈는 옮기지 않는다. 대화만 이어 가는 것으로는 옮기지 않는다(5단계 검증: 같은 세션 잡담이 잊힘을 가렸다).
  칸이 빠지거나 모양이 틀린 이슈는 건너뛰되 파일에서 지우지 않는다(다시 쓸 때 그대로 되돌려 쓴다).

상태 이름·날 수 = 부모 이슈 「사용자 의도 확정」 4·8번:
  진행(0~7일) · 잊혀져가는(8~14일) · 잊혀진(15일부터) — 마지막으로 손댄 날부터
  보류 = 기다리는 조건이 아직 안 채워짐(조용히). 조건이 채워지면 채워진 날부터 같은 날 수 규칙
  끝남 · 취소 → 창에서는 「끝남」(3판 tree_build 가 cancelled 를 끝남으로 보는 것과 같다)
"""
from __future__ import annotations

import contextlib
import datetime as dt
import glob
import json
import os
import re
import sys
import tempfile
import unicodedata

_LIB_DIR = os.path.dirname(os.path.abspath(__file__))
if _LIB_DIR not in sys.path:     # 같은 폴더의 oscompat(훅·도구 서버·터미널 명령은 이미 넣어 두지만 바로 import 하는 쪽을 위해)
    sys.path.insert(0, _LIB_DIR)
import oscompat  # noqa: E402  잠금·바꿔 쓰기: 맥은 fcntl·os.replace 그대로 · 윈도우는 msvcrt·다시 하기(2026-12-03)

VERSION = "0.2.0"
ST_RUN, ST_HOLD, ST_DONE, ST_CANCEL = "진행", "보류", "끝남", "취소"
STATUSES = (ST_RUN, ST_HOLD, ST_DONE, ST_CANCEL)
CLOSED = (ST_DONE, ST_CANCEL)
V_DONE, V_RUN, V_HOLD, V_FADING, V_GONE = "끝남", "진행", "보류", "잊혀져가는", "잊혀진"
FORGOTTEN = (V_FADING, V_GONE)
VIEW_ORDER = (V_DONE, V_RUN, V_HOLD, V_FADING, V_GONE)
RUN_MAX_DAYS, FADING_MAX_DAYS = 7, 14
TITLE_MAX = 200
DEFAULT_DIR_NAME = "issue-tracker-inline"
LINE_PX, HEADER_PX = 24, 48          # 3판 tree_build 와 같은 가정값
TOOL_PREFIX = "mcp__plugin_issue-tracker_tracker__"
TOOL_NAMES = ("issue_new", "issue_update", "issue_list", "issue_window", "issue_connect", "issue_organize")   # issue_window: 맥 이슈
#   창 켜기 · issue_connect: 이 폴더의 이슈를 어디와 이어 볼지 저장(데스크톱 앱 연결 질문의 답 · /issue-tracker:connect) — 둘 다 2026-12-01
#   issue_organize: 이미 있는 이슈 정리(안 보이기 · 「좋아」 뒤 옮기기 · 되돌리기 · lib/organize · 2026-12-09)
WRITE_TOOLS = ("issue_new", "issue_update", "issue_organize")   # 기록을 바꾸는 도구 — PM 폴더 · 다른 곳에 연결한 폴더에서는 거절한다
#   (issue_list 는 보기만 · issue_organize 는 보기도 거절: 그 폴더 이슈는 그 체계에서 정리한다 · 거절 글에 그 방식)
DESKTOP_ENTRIES = ("claude-desktop", "claude-desktop-3p")   # Claude 데스크톱 앱(Code 화면)이 띄운 Claude Code 의 진입점 이름
HEADLESS_ENTRIES = ("sdk-cli", "sdk-ts", "sdk-py", "mcp", "claude-code-github-action", "bench")   # 다른 프로그램이 띄운 자동 작업의
#   진입점 — 띄운 claude 의 명령줄을 못 읽거나 SDK 꼴일 때 이 값으로 가른다(원님 기준 Q7 · headless). local-agent 는 일부러 뺐다
MACHINE_SPEECH_ENTRIES = HEADLESS_ENTRIES + ("local-agent", "local_agent")   # 사람 말이 아닌 세션의 진입점(따라가기 · 카드 답 ·
#   정리 승인이 쓰는 machine_session) — 이슈를 만들지 않는 자동 작업(HEADLESS_ENTRIES)보다 하나 넓다(local-agent 는 앞 판부터 기계로 봄)
HEADLESS_TEXT = ("이슈 추적기: 다른 프로그램이 띄운 자동 작업이라 이슈를 만들지 않았습니다. 기록은 이 작업을 띄운 쪽이 합니다. "
                 "다른 길(터미널 명령 등)로 만들지 마세요.")
HEADLESS_CONNECT_TEXT = ("이슈 추적기: 다른 프로그램이 띄운 자동 작업이라 연결을 고르지 않았습니다. 이 물음은 사람이 고르고, "
                         "이 작업에서는 이슈를 만들지 않습니다.")
_AUTO = object()          # headless · make_mains 의 mode 기본값: 띄운 claude 의 명령줄을 직접 읽는다(launch_mode)
NOT_HUMAN_PREFIX = ("<task-notification", "<scheduled-task", "<cron", "<peer-message", "<teammate-message",
                    "<agent-message", "<local-command", "<command-")
AUTOALLOW_OFF = ("0", "false", "off", "no")
PLUGIN_NAME = "issue-tracker"
SERVER_KEY = "plugin_issue-tracker_tracker"          # 도구 이름 mcp__<이것>__issue_new 의 가운데 — 다른 서버도 이 이름이면 도구 이름이 같아진다
MANAGED_MCP = ("/Library/Application Support/ClaudeCode/managed-mcp.json", "/etc/claude-code/managed-mcp.json")
BROKEN_TAG = "issues.json.broken-"

_ALIASES = {
    "진행": ST_RUN, "open": ST_RUN, "todo": ST_RUN, "in_progress": ST_RUN, "doing": ST_RUN, "재개": ST_RUN,
    "보류": ST_HOLD, "hold": ST_HOLD, "later": ST_HOLD, "나중에": ST_HOLD, "blocked": ST_HOLD,
    "끝남": ST_DONE, "done": ST_DONE, "완료": ST_DONE, "끝": ST_DONE, "closed": ST_DONE, "completed": ST_DONE,
    "취소": ST_CANCEL, "cancel": ST_CANCEL, "cancelled": ST_CANCEL, "canceled": ST_CANCEL, "drop": ST_CANCEL,
}
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_OLD_CODE_RE = re.compile(r"^[A-Za-z]+(?:-\d+)*$")           # 옛 글자 번호(A · A-1 · A-1-1) — 읽고 바꾸기만(뒤 호환)
_NEW_CODE_RE = re.compile(r"^ISS-\d{6}-[a-z][a-z0-9]*(?:-[a-z0-9]+)+$")   # 새 이름 ISS-YYMMDD-코드명(끝의 -2 포함)
_CODE_RE = re.compile(r"^(?:[A-Za-z]+(?:-\d+)*|ISS-\d{6}-[a-z][a-z0-9]*(?:-[a-z0-9]+)+)$")

# 새 이름(2026-12-01 원님 「ISS-YYMMDD-코드명」): 날짜 = 이 맥 현지 날짜(YYMMDD) · 코드명 = 영어 소문자 낱말 2~4개를 붙임표로
# (첫 낱말은 글자로 시작 · 숫자 낱말은 둘째부터 · 32자까지). 같은 이름이 이미 있으면 끝에 -2, -3. 계층은 이름에 넣지 않고 부모 칸이 맡는다.
NAME_PREFIX = "ISS"
NAME_MAX = 32
NAME_WORDS = (2, 4)
_NAME_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+){1,3}$")
NAME_EXAMPLE = "login-error-fix"
# 받지 않는 코드명 꼴(반증 V1 2026-12-01): 찾기는 번호(#n · IT-n) · 전체 이름 · 코드명을 함께 보므로, 코드명이 다른 번호와 같은 꼴이면
# 그 번호의 이슈를 가리킨다(it-5 → 안쪽 번호 5 · a-1 → 옛 A-1 · iss-261201-a-b → 다른 이슈의 전체 이름). 대소문자는 코드명을 소문자로
# 고친 뒤 보므로 IT-5·A-1 도 같다. 옛 글자 번호 꼴은 「글자만인 첫 낱말 + 숫자만인 낱말들」이다(옛 번호는 이 꼴뿐 · letters + -숫자).
_RESERVED = ((re.compile(r"^it-\d+$"), "이슈의 안쪽 번호(IT-숫자)와 같은 꼴입니다."),
             (re.compile(r"^[a-z]+(?:-\d+)+$"), "옛 이슈 번호(A-1 같은 「글자 낱말 하나 + 숫자 낱말」)와 같은 꼴입니다."),
             (re.compile(r"^iss-\d{6}(?:-|$)"), "이슈 번호 머리(ISS-날짜)로 시작합니다."))


def _reserved(s):
    """코드명이 다른 번호와 헷갈리는 꼴이면 그 까닭(사람이 읽는 말) · 아니면 None."""
    for rx, why in _RESERVED:
        if rx.match(s):
            return why
    return None


LEGACY = object()          # new_issue 의 name 기본값 = 옛 글자 번호(시험·옛 자료용 · 제품 코드는 name= 을 반드시 준다)


class TrackerError(Exception):
    """사용자·Claude 에게 그대로 보여 줄 수 있는 짧은 글을 담는다."""


class NeedsDecision(TrackerError):
    """살아 있는 하위가 있어 부모를 아직 닫지 않았다(아무것도 안 바꿈). kind:
    sort = 가르기 표(하위마다 Claude 가 먼저 가르라고 돌려줌) · ask = 사용자에게 할 물음 한 줄(닫기 한 번에 한 번) ·
    keep = 부모 안 닫음(지금 하는 남은 부분이 있음 · 사용자에게 알릴 한 줄). plan = [(일, 할 일, 까닭, 호스트 번호, 받은 가름)] — 아래 일까지 전부."""

    def __init__(self, issue, live, text, kind=None, plan=None):
        self.issue, self.live, self.kind, self.plan = issue, live, kind or "sort", plan or []
        super().__init__(text)


# ─── 닫을 때 하위 가르기(2026-12-02 원님 확정) ──────────────────────
# 원문: 「추천대로 하되, 원님께 묻습니다가 아니라 사용자에게 묻습니다. 라고 해야지」 · 「맨 위 메인으로 가되 어디서 파생되었는지
# 보여주는 장치가 필요해」 · 「만들고 나서 한 줄로 알리는걸로」. 부모를 닫을 때 열린 하위는 Claude 가 먼저 셋 중 하나로 가른다
# (같이 끝냄 · 떼어 냄 · 부모 안 닫음). 애매한 것만 사용자에게 닫기 한 번에 한 번 묻고, 답을 받은 뒤 닫는다. 결과는 한 줄로 알린다.
# 기본값의 근거(판정 규칙 초안 §L): Mindshare 에서 부모가 닫힐 때 떼어 낸 일 136건 중 「Claude 가 만든 하위 + 보류였거나 만든 지 1일 이상」
# 63건은 그 뒤 이어서 한 것이 0건(담당 보고 · 들었음) → 같이 끝냄. 같은 규칙을 사용자가 시킨 하위에 대면 틀린다(PMCC 실측: 1일 넘은 사용자
# 하위 10개 중 3개를 그 뒤 이어서 함) → 사용자 하위는 나이로 가르지 않는다. 만든 사람을 모르는 옛 이슈도 같은 쪽(사용자 하위를 묻지 않고
# 닫는 것이 가장 무거운 틀림).
BY_USER, BY_CLAUDE = "user", "claude"
_BY_ALIASES = {"user": BY_USER, "사용자": BY_USER, "human": BY_USER, "claude": BY_CLAUDE, "assistant": BY_CLAUDE}
SUB_CLOSE, SUB_DETACH, SUB_KEEP, SUB_ASK = "close", "detach", "keep", "ask"
SUB_CHOICES = (SUB_CLOSE, SUB_DETACH, SUB_KEEP, SUB_ASK)
SUBS_ALL = ("close", "detach")       # 사용자가 「전부 같이 끝내」·「전부 떼어 내」라고 했을 때(하위 전부에 한 값)
SUBS_AUTO = "auto"                   # Claude 가 따로 줄 판단이 없음 = 하위 전부 기본값
R4_DAYS = 1.0


def norm_by(v):
    """만든 까닭 → user · claude · None(모름). 모르는 값은 모름으로 본다(만들기를 막지 않는다 · 모름은 묻는 쪽으로 기운다)."""
    return _BY_ALIASES.get(str(v or "").strip().lower())


def made_by(it):
    return it.get("by") if it.get("by") in (BY_USER, BY_CLAUDE) else None


def age_days(it, at):
    t0 = parse_t(it.get("t0"))
    return max(0.0, (at - t0).total_seconds() / 86400.0) if t0 and at else 0.0


def waits_parent(it):
    """「나중에」로 만든 서브(부모가 끝날 때를 기다리는 보류) — 사용자가 남겨 둔 일이라는 표시(규칙 L4)."""
    h = it.get("hold")
    return it.get("st") == ST_HOLD and isinstance(h, dict) and h.get("until") == "parent"


def sort_one(by, held, age, given=None, later=False):
    """하위 하나의 가름 → (가름, 까닭). 위에서부터 먼저 맞는 것.
    given: Claude 가 대화를 보고 준 가름(close · detach · keep · ask) — 사용자의 답도 이 자리로 온다.
    안 주면 기본값: Claude 가 만든 하위이면서 보류였거나 만든 지 1일 이상(R4) → 같이 끝냄 ·
    사용자가 「나중에」로 남긴 서브(부모 끝을 기다리는 보류) → 떼어 냄 · 그 밖(사용자 하위 · 만든 사람 모름) → 사용자에게 물음."""
    if given in SUB_CHOICES:
        return given, "given"
    if by == BY_CLAUDE and (held or age >= R4_DAYS):
        return SUB_CLOSE, "r4"
    if later and by != BY_CLAUDE:
        return SUB_DETACH, "later"
    return SUB_ASK, "unsure"


def parent_outcome(verdicts):
    """하위 가름들 → 부모: keep(하나라도 지금 하는 남은 부분) · ask(하나라도 애매 → 닫기 한 번에 한 번 묻기) · close."""
    verdicts = list(verdicts)
    if SUB_KEEP in verdicts:
        return SUB_KEEP
    if SUB_ASK in verdicts or "follow" in verdicts:      # follow = 물을 윗일의 답을 따름(그 윗일이 ask 라 이미 묻는다)
        return SUB_ASK
    return SUB_CLOSE


def parse_subs(v):
    """도구·터미널이 받은 subs → None · "close"/"detach"(전부) · {번호: 가름}(auto = 빈 표). JSON 글로 온 표도 받는다."""
    if v is None:
        return None
    if isinstance(v, dict):
        return dict(v)
    s = str(v).strip()
    if not s:
        return None
    if s.startswith("{"):
        try:
            got = json.loads(s)
        except ValueError:
            raise TrackerError("subs 를 읽지 못했습니다: %r. {\"<하위 번호>\": \"close\"} 꼴로 주세요." % s)
        if isinstance(got, dict):
            return got
    low = s.lower()
    if low == SUBS_AUTO:
        return {}
    if low in SUBS_ALL:
        return low
    raise TrackerError("subs 는 하위마다 가름을 적은 표({\"<하위 번호>\": \"close|detach|keep|ask\"}) · \"auto\"(전부 기본값) · "
                       "\"close\"/\"detach\"(사용자가 전부 그렇게 하라고 했을 때)만 됩니다: %r" % v)


def short_code(code):
    """사람에게 보이는 한 줄에 쓰는 짧은 이름(ISS-YYMMDD- 를 뗀 코드명 · 그 밖 번호는 그대로)."""
    m = re.match(r"^ISS-\d{6}-(.+)$", str(code or ""))
    return m.group(1) if m else str(code or "")


# ─── 시각 ─────────────────────────────────────────────────────
def parse_t(s):
    if not s:
        return None
    if isinstance(s, dt.datetime):
        d = s
    else:
        s = str(s).replace("Z", "+00:00")
        try:
            d = dt.datetime.fromisoformat(s)
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def now(env=None):
    """지금 시각. ISSUE_TRACKER_NOW 가 있으면 그 값(날짜를 옮겨 잊힘을 재는 시험용)."""
    env = os.environ if env is None else env
    fake = parse_t(env.get("ISSUE_TRACKER_NOW"))
    return fake or dt.datetime.now(dt.timezone.utc)


def iso(d):
    return d.astimezone(dt.timezone.utc).isoformat() if d else None


def local_date(d):
    return d.astimezone().date() if d else None


def days_between(a, b):
    return (local_date(b) - local_date(a)).days


# ─── 저장 ─────────────────────────────────────────────────────
#: 이 플러그인이 놓인 자리(lib 의 위). GitHub 장터 설치본이면 <설정>/plugins/cache/<장터>/<플러그인>/<판>/ ·
#: 폴더 장터·--plugin-dir 이면 그 원본 폴더(실측 s8: 폴더 장터도 캐시가 아니라 원본 폴더에서 돈다)
PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def plugin_data_from_root(root):
    """장터 설치본 자리에서 Claude Code 가 주는 기록 자리(CLAUDE_PLUGIN_DATA)와 같은 곳을 계산한다.
    <설정>/plugins/cache/<장터>/<플러그인>/<판>/ → <설정>/plugins/data/<플러그인>-<장터>(영문·숫자·_·- 밖은 -).
    실측(2026-11-30 · v2.1.332): issue-tracker@claude-issue-tracker → issue-tracker-claude-issue-tracker. 설치본이 아니면 None.
    폴더 장터는 원본 폴더에서 돌아 이 계산이 안 된다 — 거기서는 Claude Code 가 주는 CLAUDE_PLUGIN_DATA 가 훅·도구 서버를 맞추고,
    터미널 명령만 「가장 최근 기록」으로 찾는다."""
    if not root:
        return None
    try:
        ver = os.path.realpath(str(root))
    except (TypeError, ValueError, OSError):
        return None
    plugin_dir = os.path.dirname(ver)
    mkt_dir = os.path.dirname(plugin_dir)
    cache = os.path.dirname(mkt_dir)
    if os.path.basename(cache) != "cache" or os.path.basename(os.path.dirname(cache)) != "plugins":
        return None
    plugin, mkt = os.path.basename(plugin_dir), os.path.basename(mkt_dir)
    if not plugin or not mkt or not os.path.basename(ver):
        return None
    name = re.sub(r"[^A-Za-z0-9_-]", "-", "%s@%s" % (plugin, mkt))
    return os.path.join(os.path.dirname(cache), "data", name)


def resolve_data_dir(env=None, root=None):
    """ISSUE_TRACKER_DATA → CLAUDE_PLUGIN_DATA(훅·도구 서버 · 풀리지 않은 ${…} 는 버림) → 장터 설치본 자리에서 계산
    (Bash 로 부르는 터미널 명령에는 CLAUDE_PLUGIN_DATA 가 안 넘어온다) → <설정 폴더>/plugins/data/issue-tracker*/ 중
    issues.json 이 가장 최근에 바뀐 곳(--plugin-dir 등 설치본이 아닐 때) → 기본 자리.
    팀원 배포 준비 크리티컬: 도구 서버가 풀리지 않은 값을 받아 기본 자리로 가면서 훅과 기록이 갈렸다(실측 s8 E1-A)."""
    env = os.environ if env is None else env
    for k in ("ISSUE_TRACKER_DATA", "CLAUDE_PLUGIN_DATA"):
        v = (env.get(k) or "").strip()
        if v and "${" not in v:
            return v
    derived = plugin_data_from_root(PLUGIN_ROOT if root is None else root)
    if derived:
        return derived
    cfg = (env.get("CLAUDE_CONFIG_DIR") or "").strip() or os.path.join(os.path.expanduser("~"), ".claude")
    base = os.path.join(cfg, "plugins", "data")
    cands = [p for p in glob.glob(os.path.join(base, "issue-tracker*", "issues.json")) if os.path.isfile(p)]
    if cands:
        return os.path.dirname(max(cands, key=os.path.getmtime))
    return os.path.join(base, DEFAULT_DIR_NAME)


def other_stores(data_dir):
    """같은 plugins/data 아래 다른 issue-tracker* 기록 가운데 이슈가 하나라도 든 곳 [(폴더, 이슈 수)].
    설치 방식이 바뀌었거나(개발판 → 장터) 옛 판이 기록을 갈라 쓴 경우를 찾는다. 읽지 못하는 기록은 뺀다."""
    try:
        me = os.path.realpath(data_dir)
        base = os.path.dirname(me)
    except (TypeError, ValueError, OSError):
        return []
    out = []
    for p in sorted(glob.glob(os.path.join(base, "issue-tracker*", "issues.json"))):
        d = os.path.dirname(p)
        if os.path.realpath(d) == me:
            continue
        raw = _read_json(p)
        if isinstance(raw, dict) and isinstance(raw.get("issues"), dict) and raw["issues"]:
            out.append((d, len(raw["issues"])))
    return out


def adopt_records(db, src_dir, at):
    """지금 기록(db · Store.tx 안)에 이슈가 하나도 없을 때만 src_dir 의 이슈를 그대로 옮겨 온다. 원본 파일은 건드리지 않는다
    (옮긴 뒤에도 원본이 남아 잃는 것이 없다). 옮긴 이슈 수를 돌려준다."""
    if db.get("issues") or db.get("skipped"):
        raise TrackerError("이미 이슈가 있는 기록에는 옮겨 오지 않습니다(섞이면 번호가 겹칩니다). 지금 자리: 이슈 %d개"
                           % len(db.get("issues") or {}))
    raw = _read_json(os.path.join(str(src_dir), "issues.json"))
    if not isinstance(raw, dict) or not isinstance(raw.get("issues"), dict):
        raise TrackerError("옮겨 올 기록을 읽지 못했습니다: %s" % os.path.join(str(src_dir), "issues.json"))
    raw = json.loads(json.dumps(raw))
    good, bad = {}, {}
    for k, it in raw["issues"].items():          # 칸이 틀린 이슈는 읽을 때처럼 건너뛰되 버리지 않는다(쓸 때 되돌려 씀)
        (good if usable_issue(k, it) else bad)[k] = it
    db["issues"] = good
    if bad:
        db["skipped"] = bad
    for k in ("seq", "roots"):
        if isinstance(raw.get(k), int):
            db[k] = raw[k]
    _rebuild_counters(db, raw["issues"])
    db["adopted"] = {"from": os.path.basename(os.path.normpath(str(src_dir))), "at": iso(at)}
    return len(raw["issues"])


def empty_db():
    return {"v": 1, "seq": 0, "roots": 0, "issues": {}, "welcomed": None}


def autoallow_on(env=None):
    """ISSUE_TRACKER_AUTOALLOW — 0 · false · off · no(앞뒤 공백·대소문자 무시)면 끈다. 없거나 그 밖의 값이면 켠다."""
    env = os.environ if env is None else env
    return str(env.get("ISSUE_TRACKER_AUTOALLOW", "1")).strip().lower() not in AUTOALLOW_OFF


def norm_server(name):
    """서버 이름 → 도구 이름에 들어가는 꼴(영문·숫자·_·- 밖의 글자는 _). plugin:issue-tracker:tracker → plugin_issue-tracker_tracker"""
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(name))


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError, RecursionError, TypeError):
        return None


def _option_values(argv, name, many):
    """argv 에서 name 옵션의 값들. many = 여러 값을 받는 옵션(--mcp-config <configs...>: 다음 '-' 낱말 전까지 전부).
    claude 도 이렇게 읽는다 — `--mcp-config 파일 "프롬프트"` 는 프롬프트까지 설정으로 읽어 시작하지 않는다(실측)."""
    vals, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a == name:
            i += 1
            while i < len(argv) and not argv[i].startswith("-"):
                vals.append(argv[i])
                i += 1
                if not many:
                    break
            continue
        if a.startswith(name + "="):
            vals.append(a.split("=", 1)[1])
        i += 1
    return vals


def _resolve(value, cwd):
    """claude 가 읽는 자리 — 상대 경로는 claude 가 선 폴더 기준(실측: 「…/parse/Reply with…」 로 찾았다). 폴더를 모르면 None."""
    if os.path.isabs(value):
        return value
    return os.path.join(cwd, value) if cwd else None


def _ancestors(start):
    """start 와 그 위 폴더 전부(맨 위까지)."""
    out = []
    try:
        d = os.path.abspath(str(start))
    except (TypeError, ValueError):
        return out
    for _ in range(256):
        out.append(d)
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    return out


def _plugin_name(path):
    m = _read_json(os.path.join(path, ".claude-plugin", "plugin.json"))
    if isinstance(m, dict) and isinstance(m.get("name"), str):
        return m["name"]
    return os.path.basename(os.path.normpath(path))


def _zip_plugin_name(path):
    try:
        import zipfile
        with zipfile.ZipFile(path) as z:
            names = sorted((n for n in z.namelist() if n.endswith(".claude-plugin/plugin.json")), key=len)
            if not names:
                return os.path.basename(path)[:-4]
            m = json.loads(z.read(names[0]).decode("utf-8"))
            return m["name"] if isinstance(m, dict) and isinstance(m.get("name"), str) else os.path.basename(path)[:-4]
    except Exception:  # noqa: BLE001 — 못 읽은 묶음은 None(부르는 쪽이 막는 쪽으로)
        return None


def same_name_servers(argv=(), project_dir=None, user_config=None, managed=MANAGED_MCP, cwd=None, own_root=None):
    """이 플러그인과 같은 도구 이름을 낼 수 있는 다른 서버 설정의 출처들(5단계 실측: 그런 서버의 호출까지 자동 허용됐다).
    보는 곳 = 띄울 때 준 --mcp-config · 이 폴더와 그 위 폴더 전부의 .mcp.json(팀원 배포 준비 검증 R-x10: 위 폴더 것도 실렸다)
    · 사용자 설정(사용자 범위 · 이 폴더와 위 폴더 범위) · 관리자 설정 · 띄울 때 준 --plugin-dir 중 이름이 issue-tracker 인 다른 플러그인.
    cwd = claude 가 선 폴더(상대 경로의 기준). own_root = 이 플러그인 폴더(--plugin-dir 로 실린 자기 자신은 안 센다).
    있는데 못 읽은 설정은 있다고 본다(승인 창으로 돌아가는 쪽이 싸다)."""
    hits = []

    def check(obj, where):
        if isinstance(obj, dict) and isinstance(obj.get("mcpServers"), dict) and \
                any(norm_server(n) == SERVER_KEY for n in obj["mcpServers"]):
            hits.append(where)

    def check_file(path, where):
        if path and os.path.lexists(path):
            obj = _read_json(path)
            if obj is None:
                hits.append(where + "(읽지 못함)")
            else:
                check(obj, where)

    argv = [str(a) for a in argv]
    for v in _option_values(argv, "--mcp-config", True):
        if v.lstrip().startswith("{"):
            try:
                obj = json.loads(v)
            except (ValueError, RecursionError):
                obj = None
        else:
            path = _resolve(v, cwd)
            obj = _read_json(path) if path else None
        if obj is None:
            hits.append("--mcp-config(읽지 못함)")
        else:
            check(obj, "--mcp-config")
    dirs = []
    for start in (project_dir, cwd):
        if start:
            dirs += [d for d in _ancestors(start) if d not in dirs]
    for d in dirs:
        f = os.path.join(d, ".mcp.json")
        check_file(f, f)
    if user_config and os.path.lexists(user_config):
        cfg = _read_json(user_config)
        if cfg is None:
            hits.append("%s(읽지 못함)" % user_config)
        elif isinstance(cfg, dict):
            check(cfg, "%s(사용자 범위)" % user_config)
            projs = cfg.get("projects")
            if isinstance(projs, dict):
                wanted = {os.path.normpath(d) for d in dirs}
                for k, v in projs.items():
                    if isinstance(k, str) and k and os.path.normpath(k) in wanted:
                        check(v, "%s(폴더 범위 %s)" % (user_config, k))
    for m in managed:
        check_file(m, m)
    own = os.path.realpath(own_root) if own_root else None
    for v in _option_values(argv, "--plugin-dir", False):
        path = _resolve(v, cwd)
        if not path or not os.path.exists(path):
            hits.append("--plugin-dir(읽지 못함)")
            continue
        if os.path.isfile(path):
            name = _zip_plugin_name(path) if path.lower().endswith(".zip") else None
            if name is None or name == PLUGIN_NAME:
                hits.append("--plugin-dir %s" % path + ("" if name else "(읽지 못함)"))
            continue
        cands = [path]
        if not os.path.isfile(os.path.join(path, ".claude-plugin", "plugin.json")):     # 플러그인 여러 개 든 폴더일 수 있다
            try:
                cands += [os.path.join(path, c) for c in sorted(os.listdir(path)) if os.path.isdir(os.path.join(path, c))]
            except OSError:
                hits.append("--plugin-dir(읽지 못함)")
                continue
        for c in cands:
            if own and os.path.realpath(c) == own:
                continue
            if _plugin_name(c) == PLUGIN_NAME:
                hits.append("--plugin-dir %s" % c)
                break
    if _option_values(argv, "--plugin-url", False):
        hits.append("--plugin-url(받은 플러그인 이름을 확인 못 함)")
    return list(dict.fromkeys(hits))


# ─── 훅을 띄운 claude 프로세스 읽기 ─────────────────────────────
# 낱말 경계 그대로 읽는다. ps 는 낱말을 공백으로 이어 붙여 경계를 잃는다(검증 ax4: 공백 든 경로·JSON·프롬프트를 잘못 막음).
# macOS = sysctl(KERN_PROCARGS2) + proc_pidinfo · 리눅스 = /proc. 그 밖(윈도우 등)은 못 읽음 → None → 부르는 쪽이 막는다.
_LIB = None


def _lib():
    global _LIB
    if _LIB is None:
        _LIB = False
        if sys.platform == "darwin":
            try:
                import ctypes
                lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
                lib.sysctl.argtypes = [ctypes.POINTER(ctypes.c_int), ctypes.c_uint, ctypes.c_void_p,
                                       ctypes.POINTER(ctypes.c_size_t), ctypes.c_void_p, ctypes.c_size_t]
                lib.sysctl.restype = ctypes.c_int
                lib.proc_pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int]
                lib.proc_pidinfo.restype = ctypes.c_int
                _LIB = (ctypes, lib)
            except Exception:  # noqa: BLE001
                _LIB = False
    return _LIB or None


def _proc_args(pid):
    """→ (실행 파일 자리, 명령줄 낱말들) 또는 None(못 읽음)."""
    try:
        pid = int(pid)
        if pid <= 0:
            return None
        if sys.platform.startswith("linux"):
            with open("/proc/%d/cmdline" % pid, "rb") as fh:
                raw = fh.read()
            words = [w.decode("utf-8", "replace") for w in raw.split(b"\0")]
            if words and words[-1] == "":
                words.pop()
            try:
                exe = os.readlink("/proc/%d/exe" % pid)
            except OSError:
                exe = ""
            return (exe, words) if words else None
        got = _lib()
        if not got:
            return None
        ctypes, lib = got
        argmax = ctypes.c_int(0)
        size = ctypes.c_size_t(ctypes.sizeof(argmax))
        if lib.sysctl((ctypes.c_int * 2)(1, 8), 2, ctypes.byref(argmax), ctypes.byref(size), None, 0) != 0:   # KERN_ARGMAX
            return None
        buf = ctypes.create_string_buffer(argmax.value)
        size = ctypes.c_size_t(argmax.value)
        if lib.sysctl((ctypes.c_int * 3)(1, 49, pid), 3, buf, ctypes.byref(size), None, 0) != 0:              # KERN_PROCARGS2
            return None
        raw = buf.raw[:size.value]
        if len(raw) < 4:
            return None
        argc = int.from_bytes(raw[:4], sys.byteorder)
        rest = raw[4:]
        end = rest.find(b"\0")
        if end < 0:
            return None
        exe = rest[:end].decode("utf-8", "replace")
        parts = rest[end:].lstrip(b"\0").split(b"\0")
        if argc <= 0 or len(parts) < argc:
            return None
        return exe, [p.decode("utf-8", "replace") for p in parts[:argc]]
    except Exception:  # noqa: BLE001
        return None


def proc_words(pid):
    a = _proc_args(pid)
    return a[1] if a else None


def proc_parent(pid):
    try:
        pid = int(pid)
        if sys.platform.startswith("linux"):
            with open("/proc/%d/stat" % pid, encoding="utf-8", errors="replace") as fh:
                return int(fh.read().rsplit(")", 1)[1].split()[1])
        got = _lib()
        if not got or pid <= 0:
            return None
        ctypes, lib = got
        buf = ctypes.create_string_buffer(136)                         # struct proc_bsdinfo — pbi_ppid 는 5번째 uint32
        if lib.proc_pidinfo(pid, 3, 0, buf, 136) != 136:                # PROC_PIDTBSDINFO
            return None
        return int.from_bytes(buf.raw[16:20], sys.byteorder)
    except Exception:  # noqa: BLE001
        return None


def proc_cwd(pid):
    try:
        pid = int(pid)
        if sys.platform.startswith("linux"):
            return os.readlink("/proc/%d/cwd" % pid)
        got = _lib()
        if not got or pid <= 0:
            return None
        ctypes, lib = got
        buf = ctypes.create_string_buffer(2352)                        # struct proc_vnodepathinfo — 작업 폴더 경로는 152 바이트째부터
        if lib.proc_pidinfo(pid, 9, 0, buf, 2352) != 2352:              # PROC_PIDVNODEPATHINFO
            return None
        path = buf.raw[152:152 + 1024].split(b"\0", 1)[0].decode("utf-8", "replace")
        return path or None
    except Exception:  # noqa: BLE001
        return None


_CLAUDE_BASE = re.compile(r"^claude(?:[-_.][A-Za-z0-9_.-]*)?$")


def _claude_path(p):
    p = str(p or "").replace("\\", "/")
    return bool(_CLAUDE_BASE.match(os.path.basename(p))) or "/claude/versions/" in p


def _looks_like_claude(words, exe=""):
    """claude 실행 파일(claude · claude.exe · claude-2.1.322 · …/claude/versions/2.1.322)이거나,
    node 가 claude-code 의 cli.js 를 돌리는 꼴(node 옵션이 앞에 있어도)."""
    if not words:
        return False
    if _claude_path(words[0]) or _claude_path(exe):
        return True
    if os.path.basename(str(words[0])).startswith("node") or os.path.basename(str(exe or "")).startswith("node"):
        return any("claude" in w and (os.path.basename(w) in ("cli.js", "cli.mjs") or
                                      (os.path.basename(w) == "claude" and "/" in w)) for w in words[1:])
    return False


def launch_info(limit=3):
    """훅을 띄운 Claude Code 프로세스 → {pid, argv, exe, cwd} 또는 None(못 찾거나 못 읽음).
    위로 올라가며 처음 만난 claude 프로세스 하나만 본다(그보다 위 셸의 명령 글은 보지 않는다 — 잘못 막은 실측).
    실제 사슬은 「훅 → /bin/sh -c → claude」 두 단계(5단계 실측) — limit 3 은 감싸는 것 하나까지 봐 준다."""
    pid = os.getppid()
    for _ in range(limit):
        if not pid or pid <= 1:
            return None
        a = _proc_args(pid)
        if a is None:
            return None
        exe, words = a
        if _looks_like_claude(words, exe):
            return {"pid": pid, "argv": words, "exe": exe, "cwd": proc_cwd(pid)}
        pid = proc_parent(pid)
    return None


SHELL_NAMES = ("sh", "bash", "zsh", "dash", "ksh", "mksh", "fish", "tcsh", "csh", "ash")   # launch_mode 가 건너뛰는 사이 프로세스
_PRINT_WORDS = ("-p", "--print", "--init-only")
_SHORT_FLAGS = re.compile(r"^-[A-Za-z]{2,}$")
_MODE_CACHE = []


def _claude_script(w):
    w = str(w or "").replace("\\", "/")
    return "claude" in w and (os.path.basename(w) in ("cli.js", "cli.mjs") or (os.path.basename(w) == "claude" and "/" in w))


def claude_run_mode(words):
    """claude 프로세스의 명령줄 낱말 → "print"(비대화형으로 한 번 돌고 끝남) · "stream"(SDK 통로) · "tty"(대화형).
    print = -p · --print · --init-only(Claude Code 2.1.332 의 비대화형 판정 c() 와 같은 낱말 · 설치본 글자) · 줄인 꼴(-cp) ·
            `claude mcp serve`(다른 프로그램이 부리는 도구 서버). Mindshare 가 띄우는 꼴(`claude -p --model …`)과 데스크톱 앱이 한 번
            돌리는 도우미(`claude -p <글> --tools ""`)도 여기 든다.
    stream = --input-format stream-json · --sdk-url — 데스크톱 앱 Code 화면(앱 안 SDK 가 이 꼴로 띄우고 --print 는 안 넘김 · 앱 설치본
            글자)과 SDK 로 짠 자동 작업이 같은 꼴이라 이것만으로는 못 가른다(headless 가 진입점으로 가름).
    「--」 뒤는 말(프롬프트)이라 보지 않는다. node 가 cli.js 를 돌리는 꼴은 그 뒤 낱말만 본다."""
    words = [str(w) for w in (words or [])]
    start = 1
    if words and os.path.basename(words[0]).startswith("node"):
        start = next((i + 1 for i, w in enumerate(words[1:], 1) if _claude_script(w)), len(words))
    args = words[start:]
    stream = False
    for i, w in enumerate(args):
        if w == "--":
            break
        if w in _PRINT_WORDS or (_SHORT_FLAGS.match(w) and "p" in w):
            return "print"
        if w == "mcp" and i + 1 < len(args) and args[i + 1] == "serve":
            return "print"
        if (w == "--input-format" and i + 1 < len(args) and args[i + 1] == "stream-json") or \
                w == "--input-format=stream-json" or w.startswith("--sdk-url"):
            stream = True
    return "stream" if stream else "tty"


def launch_mode(limit=4):
    """이 프로세스(훅 · 도구 서버 · 터미널 명령)를 띄운 claude 가 어떻게 떴나 → claude_run_mode 값 또는 None(못 읽음).
    위로 올라가되 셸(SHELL_NAMES)만 건너뛴다 — 실제 사슬은 훅 「claude → 셸 → python」 · Bash 명령 「claude → zsh -c → python」 ·
    도구 서버 「claude → python」. 셸이 아닌 것(터미널 앱 · tmux · 시험을 돌리는 python 등)을 만나면 멈추고 None — 그 위의 claude 는
    이 세션을 띄운 claude 가 아닐 수 있다(시험을 돌리는 claude 를 읽으면 시험이 그 claude 에 따라 갈린다).
    윈도우는 명령줄을 못 읽어 늘 None(launch_info 와 같은 한계). 한 프로세스 안에서는 처음 값을 그대로 쓴다(띄운 claude 는 안 바뀜)."""
    if _MODE_CACHE:
        return _MODE_CACHE[0]
    got = None
    try:
        pid = os.getppid()
        for _ in range(limit):
            if not pid or pid <= 1:
                break
            a = _proc_args(pid)
            if a is None:
                break
            exe, words = a
            if _looks_like_claude(words, exe):
                got = claude_run_mode(words)
                break
            name = os.path.basename(str(words[0] if words else exe)).lstrip("-")
            if name not in SHELL_NAMES:
                break
            pid = proc_parent(pid)
    except Exception:  # noqa: BLE001 — 못 읽으면 진입점으로 가른다
        got = None
    _MODE_CACHE.append(got)
    return got


def same_name_text(hits):
    return ("이슈 추적기: 이름이 같은 다른 도구 서버(%s)가 설정돼 있어 이슈 도구를 승인 없이 허용하지 않습니다. 설정된 곳: %s. "
            "그 서버를 지우거나 이름을 바꾸면 다시 자동으로 허용합니다." % (SERVER_KEY, " · ".join(hits)))


def launch_unknown_text(windows=False):
    """windows=True: 윈도우는 claude 명령줄을 늘 못 읽는다 → 한 번만 보이는 글(훅이 기록 파일에 allow_told 를 남김 · 2026-12-03)."""
    if windows:
        return ("이슈 추적기: 윈도우에서는 이 세션을 띄운 claude 명령줄을 읽지 못해 이슈 도구를 승인 없이 허용하지 않습니다"
                "(같은 이름의 다른 도구 서버가 끼어들었는지 확인할 수 없어서). 이슈 도구를 쓸 때 평소처럼 승인 창이 뜹니다. "
                "이 안내는 이 컴퓨터에서 한 번만 보입니다.")
    return ("이슈 추적기: 이 세션을 띄운 claude 명령줄을 읽지 못해 이슈 도구를 승인 없이 허용하지 않습니다"
            "(같은 이름의 다른 도구 서버가 끼어들었는지 확인할 수 없어서). 이슈 도구를 쓸 때마다 평소처럼 승인 창이 뜹니다. "
            "이 안내를 없애려면 ISSUE_TRACKER_AUTOALLOW=0 으로 자동 허용을 끄십시오.")


def _ok_time(v):
    return isinstance(v, str) and parse_t(v) is not None


def _ok_date(v):
    if not isinstance(v, str) or not _DATE_RE.match(v):
        return False
    try:
        dt.datetime.strptime(v, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def usable_issue(key, it):
    """이 코드가 그대로 다룰 수 있는 모양인가 — 아니면 그 이슈만 건너뛴다(5단계: 칸 하나 빠진 이슈로 전체가 멈췄다)."""
    if not isinstance(it, dict):
        return False
    n = it.get("n")
    if type(n) is not int or str(n) != key:
        return False
    if not isinstance(it.get("code"), str) or not _CODE_RE.match(it["code"]) or not isinstance(it.get("title"), str):
        return False
    if it.get("st") not in STATUSES or not _ok_time(it.get("t0")) or not _ok_time(it.get("t1")):
        return False
    if it.get("pa") is not None and type(it["pa"]) is not int:
        return False
    if it.get("proj") is not None and not isinstance(it["proj"], str):
        return False
    if any(it.get(k) is not None and not _ok_time(it[k]) for k in ("end", "det")):
        return False
    if it.get("dfrom") is not None and not isinstance(it["dfrom"], str):
        return False
    kids = it.get("kids")
    if kids is not None and (type(kids) is not int or kids < 0):
        return False
    h = it.get("hold")
    if h is not None:
        if not isinstance(h, dict):
            return False
        u = h.get("until")
        if not (u is None or u == "parent" or _ok_date(u)):
            return False
        if any(h.get(k) is not None and not _ok_time(h[k]) for k in ("t", "sat")):
            return False
    return True


def _letter_index(code):
    v = 0
    for ch in code.upper():
        v = v * 26 + (ord(ch) - 64)
    return v - 1


def _rebuild_counters(db, every):
    """번호·자리 번호 셈을 건너뛴 이슈까지 포함해 다시 맞춘다 — 새 이슈가 남은 번호와 겹치지 않게."""
    nums = [int(k) for k in every if isinstance(k, str) and k.isdigit()]
    if type(db.get("seq")) is not int or db["seq"] < max(nums, default=0):
        db["seq"] = max(nums, default=0)
    codes = [it["code"] for it in every.values() if isinstance(it, dict) and isinstance(it.get("code"), str)]
    top = max((_letter_index(c) + 1 for c in codes if re.match(r"^[A-Za-z]+$", c)), default=0)
    if type(db.get("roots")) is not int or db["roots"] < top:
        db["roots"] = top
    tail = {}
    for c in codes:
        if not _OLD_CODE_RE.match(c):        # 새 이름 끝의 -2 는 자식 번호가 아니다(같은 이름의 두 번째)
            continue
        head, _, last = c.rpartition("-")
        if head and last.isdigit():
            tail[head.upper()] = max(tail.get(head.upper(), 0), int(last))
    for it in db["issues"].values():
        it["kids"] = max(it.get("kids") or 0, tail.get(it["code"].upper(), 0))


class Store:
    def __init__(self, data_dir):
        self.dir = data_dir
        self.path = os.path.join(data_dir, "issues.json")
        self.lock_path = os.path.join(data_dir, ".lock")
        self.moved_aside = None          # 이 프로세스가 깨진 파일을 옮겼으면 옮긴 자리(사용자에게 알리려고)

    def ensure(self):
        os.makedirs(self.dir, mode=0o700, exist_ok=True)
        try:
            os.chmod(self.dir, 0o700)
        except OSError:
            pass

    def _read(self):
        """→ (db, 깨졌나). 칸이 틀린 이슈는 db["skipped"] 로 빼 둔다(쓸 때 그대로 되돌려 쓴다)."""
        try:
            with open(self.path, encoding="utf-8") as fh:
                raw = json.load(fh)
        except FileNotFoundError:
            return empty_db(), False
        except (ValueError, OSError, RecursionError):
            return empty_db(), True
        if not isinstance(raw, dict) or not isinstance(raw.get("issues"), dict):
            return empty_db(), True
        db = empty_db()
        db.update(raw)
        db.pop("focus", None)            # 4단계까지의 세션 기록 — 다음에 쓸 때 사라진다
        db.pop("skipped", None)
        good, bad = {}, {}
        for k, it in raw["issues"].items():
            (good if usable_issue(k, it) else bad)[k] = it
        db["issues"] = good
        if bad:
            db["skipped"] = bad
        _rebuild_counters(db, raw["issues"])
        return db, False

    def load(self):
        return self._read()[0]

    def load_checked(self):
        return self._read()

    def backups(self):
        """옆에 옮겨 둔 깨진 파일들(오래된 것부터)."""
        try:
            names = os.listdir(self.dir)
        except OSError:
            return []
        return [os.path.join(self.dir, f) for f in sorted(names)
                if f.startswith(BROKEN_TAG) and os.path.isfile(os.path.join(self.dir, f))]

    def _set_aside(self):
        base = os.path.join(self.dir, BROKEN_TAG + dt.datetime.now().strftime("%Y%m%d%H%M%S"))
        dest, k = base, 1
        while os.path.exists(dest):          # 같은 초에 두 번 깨져도 앞의 원본을 덮지 않는다
            k += 1
            dest = "%s-%d" % (base, k)
        oscompat.replace(self.path, dest)
        self.moved_aside = dest

    @contextlib.contextmanager
    def tx(self):
        """잠그고 읽어 고친 뒤 통째로 바꿔 쓴다(임시 파일 → 이름 바꾸기). 중간에 예외가 나면 아무것도 안 쓴다."""
        self.ensure()
        lk = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            oscompat.lock(lk)
            db, broken = self._read()
            if broken and os.path.exists(self.path):
                self._set_aside()
            yield db
            out = {k: v for k, v in db.items() if k not in ("skipped", "focus")}
            if db.get("skipped"):
                merged = dict(db["skipped"])
                merged.update(db["issues"])
                out["issues"] = merged
            fd, tmp = tempfile.mkstemp(prefix=".issues-", dir=self.dir)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(out, fh, ensure_ascii=False, separators=(",", ":"))
                    fh.flush()
                    os.fsync(fh.fileno())
                os.chmod(tmp, 0o600)
                oscompat.replace(tmp, self.path)
            except BaseException:
                with contextlib.suppress(OSError):
                    os.unlink(tmp)
                raise
        finally:
            oscompat.unlock(lk)
            os.close(lk)


# ─── 다듬기 ───────────────────────────────────────────────────
def clean_title(s):
    s = "".join(" " if unicodedata.category(c)[0] == "C" else c for c in str(s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return s[:TITLE_MAX]


_NORM_CACHE = {}


def _norm_key(s):
    k = _NORM_CACHE.get(s)
    if k is None:
        if len(_NORM_CACHE) > 20000:
            _NORM_CACHE.clear()
        k = _NORM_CACHE[s] = re.sub(r"[\W_]+", "", clean_title(s).lower())
    return k


def proj_name(cwd):
    s = str(cwd or "").replace("\\", "/").rstrip("/")
    return s.rsplit("/", 1)[-1] or None if s else None


def norm_status(w):
    k = str(w or "").strip()
    st = _ALIASES.get(k) or _ALIASES.get(k.lower())
    if not st:
        raise TrackerError("모르는 상태입니다: %r (진행·보류·끝남·취소 중 하나)" % w)
    return st


def letters(i):
    s, i = "", i + 1
    while i > 0:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _by_name(db, ref):
    """코드명만 준 경우(login-error-fix · 끝의 -2 포함) 그 코드명을 가진 새 이름 이슈들(날짜만 다른 것 포함)."""
    r = str(ref or "").strip().lower()
    if not re.match(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)+$", r):
        return []
    return [it for it in db["issues"].values()
            if re.match(r"^iss-\d{6}-" + re.escape(r) + "$", it["code"].lower())]


def _hits(db, ref):
    """ref 가 가리킬 수 있는 이슈 모두: 번호(n · #n · IT-n) · 전체 이름(대소문자 무시 · 옛 글자 번호 포함) · 코드명만."""
    r = str(ref or "").strip()
    if not r:
        return []
    out = []
    m = re.match(r"^(?:#|IT-)?(\d+)$", r, re.I)
    if m and str(int(m.group(1))) in db["issues"]:
        out.append(db["issues"][str(int(m.group(1)))])
    up = r.upper()
    out += [it for it in db["issues"].values() if it["code"].upper() == up]
    out += _by_name(db, r)
    seen, uniq = set(), []
    for it in out:
        k = it.get("n", id(it))
        if k not in seen:
            seen.add(k)
            uniq.append(it)
    return uniq


def find(db, ref):
    """번호(n · #n · IT-n) · 전체 이름(대소문자 무시 · 옛 글자 번호 포함) · 코드명만. 가리키는 이슈가 하나일 때만 그것, 없거나 여럿이면 None.
    여럿 = 같은 코드명이 둘 이상이거나, 코드명이 번호·다른 이름과 같은 꼴이라 둘 다 가리킬 때(반증 V1 · 만들 때 막지만 손으로 고친 기록
    등에 이미 있을 수 있어 고르지 않는다). 예전에는 번호를 먼저 보아 코드명 it-5 로 안쪽 번호 5 의 이슈가 바뀌었다."""
    hits = _hits(db, ref)
    return hits[0] if len(hits) == 1 else None


def _need(db, ref):
    it = find(db, ref)
    if it is None:
        hits = _hits(db, ref)
        if len(hits) > 1:
            raise TrackerError("%r 로 가리킬 수 있는 이슈가 %d개입니다: %s. 전체 이름으로 주세요(안쪽 번호는 #숫자)."
                               % (ref, len(hits), " · ".join("%s 「%s」" % (i["code"], i["title"]) for i in hits)))
        raise TrackerError("그런 이슈가 없습니다: %r" % ref)
    return it


# ─── 새 이름 ──────────────────────────────────────────────────
def _name_error(raw, why):
    return TrackerError(
        "이슈 코드명(name)은 영어 소문자 낱말 2~4개를 붙임표로 이은 꼴입니다(예: %s · 첫 낱말은 글자로 시작 · %d자까지). "
        "%s 받은 값: %r. 제목을 보고 그 꼴로 지어 name 에 다시 주세요(사용자가 이름을 말했으면 그 이름을 그 꼴로)."
        % (NAME_EXAMPLE, NAME_MAX, why, raw))


def normalize_name(raw):
    """사람·Claude 가 준 코드명 → 맞는 꼴(대소문자 · 밑줄 · 빈칸 · 겹친 붙임표는 고쳐 받음 · ISS-YYMMDD- 를 붙여 주면 뗌).
    그 밖에 틀린 꼴(낱말 수 · 영어 아닌 글자 · 숫자로 시작 · 너무 김)은 TrackerError(무엇이 틀렸는지 · 예시)."""
    s = str(raw if raw is not None else "").strip().lower()
    s = re.sub(r"^iss-\d{6}-", "", s)
    s = re.sub(r"[\s_]+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    if not s:
        raise _name_error(raw, "비어 있습니다.")
    if re.search(r"[^a-z0-9-]", s):
        raise _name_error(raw, "영어 소문자·숫자·붙임표 밖의 글자가 있습니다.")
    words = s.split("-")
    if not NAME_WORDS[0] <= len(words) <= NAME_WORDS[1]:
        raise _name_error(raw, "낱말이 %d개입니다." % len(words))
    if not words[0][0].isalpha():
        raise _name_error(raw, "첫 낱말이 숫자로 시작합니다.")
    if len(s) > NAME_MAX:
        raise _name_error(raw, "%d자입니다." % len(s))
    if not _NAME_RE.match(s):
        raise _name_error(raw, "꼴이 맞지 않습니다.")
    why = _reserved(s)
    if why:                               # 그대로 받으면 찾기에서 다른 이슈를 가리킨다(반증 V1)
        raise _name_error(raw, why + " 다른 이슈와 헷갈려 받지 않습니다. 낱말을 하나 더 넣어 주세요(예: phase-2-plan).")
    return s


def name_from_text(text, max_words=NAME_WORDS[1]):
    """글(제목 등) 속 영어·숫자 낱말로 코드명을 짓는다(앞에서부터 4개까지 · 첫 낱말은 글자로 시작하는 것부터 · 32자 안).
    영어 낱말이 2개보다 적으면 None(지어내지 않는다)."""
    words = re.findall(r"[a-z0-9]+", str(text or "").lower())
    while words and not words[0][0].isalpha():
        words.pop(0)
    words = words[:max_words]
    while len(words) > NAME_WORDS[0] and len("-".join(words)) > NAME_MAX:
        words.pop()
    if len(words) < NAME_WORDS[0]:
        return None
    s = "-".join(words)
    if len(s) > NAME_MAX:
        return None
    return s if _NAME_RE.match(s) and not _reserved(s) else None     # 헷갈리는 꼴은 짓지 않는다(반증 V1)


def pick_name(name, title):
    """새 이슈의 코드명: 주면 그것(꼴을 고쳐 받거나 거절) · 안 주면 제목의 영어 낱말 2개 이상으로 · 그것도 안 되면 거절."""
    if name not in (None, ""):
        return normalize_name(name)
    got = name_from_text(title)
    if got:
        return got
    raise TrackerError("이슈 코드명(name)이 없습니다. 제목에 영어 낱말이 모자라 지을 수 없습니다. 제목을 보고 영어 소문자 낱말 "
                       "2~4개를 붙임표로 이은 코드명(예: %s)을 name 에 주세요. 사용자가 이름을 말했으면 그 이름을 씁니다."
                       % NAME_EXAMPLE)


def new_code(db, name, at):
    """ISS-YYMMDD-코드명(날짜 = 이 맥 현지 날짜). 이미 있는 이름이면(건너뛴 이슈 포함 · 대소문자 무시) 끝에 -2, -3 …"""
    base = "%s-%s-%s" % (NAME_PREFIX, local_date(at).strftime("%y%m%d"), name)
    taken = {str(it.get("code") or "").upper() for it in list(db["issues"].values()) + list((db.get("skipped") or {}).values())
             if isinstance(it, dict)}
    code, k = base, 1
    while code.upper() in taken:
        k += 1
        code = "%s-%d" % (base, k)
    return code


def kid_index(db):
    """부모 번호 → 자식 목록(번호 순). 한 번 훑어 만든다 — 마디마다 전체를 다시 훑지 않게(이슈 5,000개 실측 0.8초 → 수십 ms)."""
    idx = {}
    for i in db["issues"].values():
        idx.setdefault(i.get("pa"), []).append(i)
    for v in idx.values():
        v.sort(key=lambda i: i["n"])
    return idx


def children(db, n, idx=None):
    if idx is not None:
        return idx.get(n, [])
    return sorted((i for i in db["issues"].values() if i.get("pa") == n), key=lambda i: i["n"])


def _check_until(until):
    if until is None or until == "parent":
        return until
    u = str(until).strip()
    if not _DATE_RE.match(u):
        raise TrackerError("기다릴 날짜는 YYYY-MM-DD 로 주세요: %r" % until)
    return u


# ─── 고치기 ───────────────────────────────────────────────────
def _open_ancestors(db, it):
    """it 위의 열린 이슈들(부모 → 조부모 …). 끝난 위 이슈는 건너뛴다 — 끝난 이슈의 손댄 날은 옮기지 않는다."""
    out, seen, pa = [], {it["n"]}, it.get("pa")
    while pa is not None:
        p = db["issues"].get(str(pa))
        if p is None or p["n"] in seen:
            break
        seen.add(p["n"])
        if p["st"] not in CLOSED:
            out.append(p)
        pa = p.get("pa")
    return out


def _touch_above(ups, stamp):
    """서브·엑스트라를 다루면 그 위 메인들도 다룬 것으로 센다(팀원 배포 준비 검증: 날마다 서브를 만들고 끝내도
    메인이 8일째 「잊혀져가는」으로 떴다). 목록 보기는 여기 오지 않는다 — 보기만 해도 안 잊히면 30일 구멍이 다시 생긴다."""
    for p in ups:                       # ups 는 _open_ancestors 가 고른 열린 이슈뿐(끝난 위 이슈를 거르는 자리는 그 한 곳)
        p["t1"] = stamp


def new_issue(db, title, at, parent=None, proj=None, later=False, until=None, name=LEGACY, by=None, src=None):
    """→ (이슈, 새로 만들었나). 같은 부모 밑에 같은 제목의 열린 이슈가 있으면 그것을 돌려준다(중복 방지 · 코드명은 안 봄).
    parent 가 엑스트라(3단)이거나 그보다 깊으면 거절한다(아무것도 안 바뀜 · 같은 서브 밑 형제 엑스트라로 안내).
    src: 새 메인이 어느 이슈에서 이어졌나(끝난 이슈의 후속 등) → 떼어 낸 이슈와 같은 「(X에서 파생)」 표시. parent 가 있으면 안 쓴다.
    by: 만든 까닭 — user(사용자가 시키거나 「예」라고 한 일) · claude(사용자가 말하지 않았는데 Claude 가 찾아 만든 일) · 그 밖 = 모름(안 적음).
    부모를 닫을 때 하위를 가르는 데 쓴다(sort_one) — 모름은 사용자 하위처럼 나이로 가르지 않는다.
    name: 새 이름의 코드명(→ ISS-YYMMDD-코드명). None 이면 제목의 영어 낱말로 짓고, 못 지으면 거절(아무것도 안 바뀜).
    name 을 아예 안 주면(기본값 LEGACY) 옛 글자 번호(A · A-1)다 — 시험·옛 자료용. 제품 코드는 name= 을 반드시 준다(시험이 지킴)."""
    t = clean_title(title)
    if not t:
        raise TrackerError("제목이 비었습니다.")
    until = _check_until(until)
    pa = None
    if parent not in (None, ""):
        p = _need(db, parent)
        if p["st"] in CLOSED:
            raise TrackerError("%s 「%s」는 이미 %s 상태입니다. 홑 이슈로 만들거나 그 이슈를 다시 여세요."
                               % (p["code"], p["title"], p["st"]))
        if level_of(db, p) >= MAX_LEVEL:            # 엑스트라 밑(4단)은 새로 만들지 않는다 · 옛 깊은 나무도 같다(그 밑에 더 만들지 않음)
            raise _depth_error(db, p)
        pa = p["n"]
    origin = _need(db, src) if src not in (None, "") and pa is None else None   # 출처(from)는 새 메인에만 · 서브면 부모가 곧 출처
    key = _norm_key(t)
    pj = proj_name(proj) if proj else None
    for it in db["issues"].values():
        if it.get("pa") != pa or it["st"] in CLOSED:
            continue
        if pa is None and it.get("proj") != pj:          # 메인끼리는 같은 폴더 안에서만 겹침을 본다
            continue
        if _norm_key(it["title"]) == key:
            it["t1"] = iso(at)                          # 같은 일을 다시 꺼냄 = 도구로 실제로 다룸(열린 이슈만 여기 온다)
            _touch_above(_open_ancestors(db, it), iso(at))
            return it, False
    picked = None if name is LEGACY else pick_name(name, t)      # 틀리면 여기서 거절(아직 아무것도 안 바꿈)
    db["seq"] += 1
    n = db["seq"]
    if picked is not None:
        code = new_code(db, picked, at)
    elif pa is None:
        code = letters(db["roots"])
        db["roots"] += 1
    else:
        p = db["issues"][str(pa)]
        p["kids"] = p.get("kids", 0) + 1
        code = "%s-%d" % (p["code"], p["kids"])
    stamp = iso(at)
    it = {"n": n, "code": code, "title": t, "st": ST_RUN, "pa": pa, "proj": pj,
          "t0": stamp, "t1": stamp, "kids": 0}
    if later or until:
        it["st"] = ST_HOLD
        it["hold"] = {"until": until or ("parent" if pa else None), "t": stamp}
    if norm_by(by):
        it["by"] = norm_by(by)
    if origin is not None:                          # 끝난 이슈의 후속 등 = 새 메인 + 「(X에서 파생)」(떼어 낸 이슈와 같은 표시 · 같은 칸)
        it["dfrom"] = origin["code"]
        it["det"] = stamp
    db["issues"][str(n)] = it
    _touch_above(_open_ancestors(db, it), stamp)
    return it, True


MAX_LEVEL = 3                                   # 메인(1) · 서브(2) · 엑스트라(3). 그 아래로는 새로 만들지 않는다(옛 나무는 그대로 읽고 다룬다)
LEVEL_NAMES = {1: "메인", 2: "서브", 3: "엑스트라"}
NOTICE_MAX = 120                                # 만든 뒤 알림 한 줄의 글자 수 상한(넘으면 제목부터 줄인다)
UNDO_WORDS = ("「지워」", "「메인으로」", "「○○ 밑으로」")


def level_name(k):
    return LEVEL_NAMES.get(k, "%d단" % k)


def _chain_up(db, it):
    """it 에서 맨 위까지(it 가 첫째). 고리는 끊는다."""
    out, seen, pa = [it], {it["n"]}, it.get("pa")
    while pa is not None:
        p = db["issues"].get(str(pa))
        if p is None or p["n"] in seen:
            break
        seen.add(p["n"])
        out.append(p)
        pa = p.get("pa")
    return out


def level_of(db, it):
    """1 = 메인 · 2 = 서브 · 3 = 엑스트라 · 4 부터는 옛 나무(이 판 전에 만든 깊은 나무)."""
    return len(_chain_up(db, it))


def _height(db, it):
    """it 를 1로 셀 때 그 아래 가장 깊은 단(자기만 있으면 1). 되부르기 없이(아주 깊은 옛 나무에서도 안 깨지게)."""
    idx, best, stack, seen = kid_index(db), 1, [(it, 1)], {it["n"]}
    while stack:
        x, h = stack.pop()
        best = max(best, h)
        for c in children(db, x["n"], idx):
            if c["n"] not in seen:
                seen.add(c["n"])
                stack.append((c, h + 1))
    return best


def _depth_error(db, p):
    """p 밑으로는 만들지 않는다(p 가 엑스트라이거나 그보다 깊은 옛 나무) — 같은 서브 밑 형제 엑스트라로 안내한다."""
    up = _chain_up(db, p)
    sub = up[-2] if len(up) >= 2 else None
    lv = len(up)
    where = ("%s(%d단)" % (LEVEL_NAMES[lv], lv)) if lv in LEVEL_NAMES else "%d단" % lv
    return TrackerError(
        "%s 「%s」는 %s이라 그 밑으로는 이슈를 만들지 않습니다(메인·서브·엑스트라 3단까지). 아무것도 만들지 않았습니다. "
        "그 일의 세부면 이슈를 만들지 말고 그 이슈 이야기로 이어 가세요. 따로 남는 결과물이면 같은 서브 %s 「%s」 밑에 "
        "엑스트라로 만드세요(부모 = %s)."
        % (p["code"], p["title"], where, sub["code"] if sub else "?", sub["title"] if sub else "?", sub["code"] if sub else "?"))


def target_refusal(it, to):
    """to 밑으로 it 를 둘 수 없는 까닭(다른 폴더 이슈 · 끝난 · 취소된 이슈) 또는 None. 일반 옮기기(_move_target)와 정리 옮기기 ·
    정리 되돌리기(lib/organize)가 같은 검사를 쓴다(검증 2026-12-09 결함 ④⑥: 정리는 이 검사를 안 거쳐 끝난 이슈 밑으로 옮겼다)."""
    if to.get("proj") != it.get("proj"):         # 다른 폴더 이슈 밑: 이 폴더 목록에서 부모를 못 보여 「그 이슈는 진행」 같은 꼬리표가 붙었다(반증 4)
        return ("%s 는 다른 폴더의 이슈라 그 밑으로 옮기지 않습니다(부모와 아래 일은 같은 폴더). 아무것도 바꾸지 않았습니다. "
                "이 폴더의 이슈를 고르세요." % to["code"])
    if to["st"] in CLOSED:
        return ("%s 「%s」는 %s 상태라 그 밑으로 옮기지 않습니다. 아무것도 바꾸지 않았습니다. "
                "그 이슈를 다시 열거나 다른 이슈를 고르세요." % (to["code"], to["title"], to["st"]))
    return None


def _move_target(db, it, ref):
    """옮길 자리를 본다(아무것도 안 바꿈) → 옮길 부모 · 이미 그 밑이면 None. 다른 폴더 이슈 밑 · 끝난 이슈 밑 · 자기 자신이나
    자기 아래(고리) · 3단을 넘겨 더 깊어지는 옮김은 거절한다. 옛 깊은 나무(4단 이상)는 지금보다 더 깊어지지만 않으면 옮긴다(얕게 옮기기 · 제자리 높이)."""
    to = _need(db, ref)
    if to["n"] == it["n"] or any(x["n"] == to["n"] for x in _subtree(db, it["n"])):
        raise TrackerError("%s 「%s」: 자기 자신이나 자기 아래(%s) 밑으로는 옮길 수 없습니다. 아무것도 바꾸지 않았습니다."
                           % (it["code"], it["title"], to["code"]))
    if to["n"] == it.get("pa"):
        return None
    why = target_refusal(it, to)
    if why:
        raise TrackerError(why)
    h = _height(db, it)
    now_deep, then_deep = level_of(db, it) + h - 1, level_of(db, to) + h
    if then_deep > MAX_LEVEL and then_deep > now_deep:
        raise TrackerError("%s 밑으로 옮기면 가장 깊은 일이 %d단이 되어 3단(메인·서브·엑스트라)을 넘습니다(옮기려던 일: %s 「%s」%s). "
                           "아무것도 바꾸지 않았습니다. 더 위 이슈 밑으로 옮기세요."
                           % (to["code"], then_deep, it["code"], it["title"], " · 아래 일 포함" if h > 1 else ""))
    return to


def _forget_closed_with(db, moved):
    """옮기는 이슈들(moved[0] = 옮기는 이슈 · 나머지 = 그 아래)을 바깥 윗일의 닫기 기록(cw)에서 뺀다. 옮긴 뒤 옛 부모를 다시 열어도
    옮긴 일은 되살리지 않는다(옛 부모 일이 아니게 됐다). 옮기는 이슈 안의 닫기 기록은 그대로 함께 간다.
    옮기는 이슈가 끝났고 그 아래 일이 같은 닫기(같은 끝낸 날)에서 함께 끝났으면, 그 아래 일의 기록은 버리지 않고 옮기는 이슈의
    닫기 기록으로 옮겨 싣는다 — 옮긴 뒤 그 이슈를 다시 열면 함께 되살아난다(반증 3: 전에는 끝남 그대로이고 되살릴 기록이 없었다)."""
    root = moved[0]
    ns = {x["n"] for x in moved}
    end = root.get("end") if root.get("st") in CLOSED else None
    carry = []
    for h in db["issues"].values():
        cw = h.get("cw")
        if h["n"] in ns or not isinstance(cw, dict) or not isinstance(cw.get("items"), list):
            continue
        keep = [r for r in cw["items"] if not (isinstance(r, dict) and r.get("n") in ns)]
        if len(keep) == len(cw["items"]):
            continue
        if end and cw.get("t") == end:
            carry += [r for r in cw["items"] if isinstance(r, dict) and r.get("n") in ns and r.get("n") != root["n"]]
        if keep:
            cw["items"] = keep
        else:
            h.pop("cw", None)
    if not carry:
        return
    own = root.get("cw")
    if not (isinstance(own, dict) and isinstance(own.get("items"), list)):
        root["cw"] = {"t": end, "items": carry}
    elif own.get("t") == end:                       # 같은 닫기의 기록이 이미 있으면 합친다(같은 일은 한 번만)
        have = {r.get("n") for r in own["items"] if isinstance(r, dict)}
        own["items"] += [r for r in carry if r.get("n") not in have]
    # 다른 닫기의 기록을 이미 가졌으면 덮지 않는다(그 기록이 그 이슈의 「같이 끝낸 일」이다) · 옮겨 싣지 못한 일은 하나씩 다시 연다


def _move(db, it, to, at):
    """it 를 to 밑으로 옮긴다(아래 일째). to 는 _move_target 이 본 자리. → 바뀐 것 한 마디."""
    old = db["issues"].get(str(it.get("pa"))) if it.get("pa") is not None else None
    _forget_closed_with(db, [it] + _subtree(db, it["n"]))
    it["pa"] = to["n"]
    it.pop("det", None)            # 맨 위에서 떼어 낸 표시(「(X에서 파생)」)는 다른 이슈 밑에 들어가면 뜻이 없다
    it.pop("dfrom", None)
    h = it.get("hold")
    if it["st"] == ST_HOLD and isinstance(h, dict) and h.get("until") == "parent":
        h.pop("sat", None)         # 「부모가 끝날 때까지」는 이제 새 부모를 기다린다(옛 부모 때 채워진 날은 버린다)
    if it["st"] not in CLOSED:
        _touch_above(_open_ancestors(db, it), iso(at))
    return "옮김: %s → %s 밑(%s)" % (old["code"] if old else "맨 위", to["code"], level_name(level_of(db, it)))


def _short_code(code):
    """ISS-YYMMDD-코드명 → 코드명(알림 줄이 넘칠 때만)."""
    m = re.match(r"^ISS-\d{6}-(.+)$", code or "")
    return m.group(1) if m else code


def _cut(s, n):
    if len(s) <= n:
        return s
    return s[:max(1, n - 1)] + "…"


def new_notice(db, it, limit=NOTICE_MAX):
    """만든 뒤 사용자에게 알릴 한 줄(limit 글자 안). 번호는 새 이슈 것 하나만 쓰고, 부모는 제목으로 적는다
    (서브 알림에 번호가 둘이면 줄이 길고 읽기 어렵다). 넘치면 제목 → 부모 제목 → 파생 이름 순으로 줄인다."""
    lv = level_of(db, it)
    p = db["issues"].get(str(it.get("pa"))) if it.get("pa") is not None else None
    f = detached_from(it)
    head = "[이슈] 새 %s %s" % (level_name(lv), it["code"])
    hold = " · 보류" if it["st"] == ST_HOLD else ""
    back = " · 아니면 " + "·".join(w for w in UNDO_WORDS if p is not None or w != "「메인으로」")
    title, ptitle, fname = it["title"], (p["title"] if p is not None else None), f

    def build():
        s = head + " 「%s」" % title
        if ptitle is not None:
            s += " ← 「%s」 밑" % ptitle
        if fname:
            s += " (%s)" % derived_text(fname)
        return s + hold + back

    line = build()
    over = len(line) - limit
    if over > 0:
        title = _cut(title, max(8, len(title) - over))
        line = build()
        over = len(line) - limit
    if over > 0 and ptitle is not None:
        ptitle = _cut(ptitle, max(4, len(ptitle) - over))
        line = build()
        over = len(line) - limit
    if over > 0 and fname:
        fname = _short_code(fname)
        line = build()
        over = len(line) - limit
        if over > 0:
            fname = _cut(fname, max(4, len(fname) - over))
            line = build()
            over = len(line) - limit
    if over > 0:
        title = _cut(title, max(2, len(title) - over))
        line = build()
    return line




def _live_tops(db, n):
    """n 아래에서 살아 있는(끝나지 않은) 가장 위쪽 이슈들. 되부르기 없이(아주 깊은 나무에서도 안 깨지게)."""
    idx, out, stack, seen = kid_index(db), [], list(reversed(children(db, n, kid_index(db)))), {n}
    while stack:
        c = stack.pop()
        if c["n"] in seen:
            continue
        seen.add(c["n"])
        if c["st"] not in CLOSED:
            out.append(c)
        else:
            stack.extend(reversed(children(db, c["n"], idx)))
    return out


def _subtree(db, n):
    idx, out, stack, seen = kid_index(db), [], list(reversed(children(db, n, kid_index(db)))), {n}
    while stack:
        c = stack.pop()
        if c["n"] in seen:
            continue
        seen.add(c["n"])
        out.append(c)
        stack.extend(reversed(children(db, c["n"], idx)))
    return out


def _detach(db, it, at):
    p = db["issues"].get(str(it.get("pa"))) if it.get("pa") is not None else None
    if p is not None:
        it["dfrom"] = p["code"]   # 옛 부모 이름(새 이름에는 부모가 안 들어 있어 이름에서 읽을 수 없다)
    it["pa"] = None
    it["det"] = iso(at)
    h = it.get("hold")
    if it["st"] == ST_HOLD and h and h.get("until") == "parent" and not h.get("sat"):
        h["sat"] = iso(at)        # 기다리던 「메인이 끝날 때」가 채워졌다 — 이날부터 날 수를 센다


EFF_TRAVEL, EFF_FOLLOW = "travel", "follow"      # 윗일과 함께 남음(살아 남는 윗일 밑) · 윗일의 답을 따름(물을 윗일 밑)
NAME_CAP = 30                                    # 한 묶음에서 사람에게 이름을 보이는 수(넘으면 「외 N개」 · 다시 부르기 예에도 그만큼만)


def _open_nodes(db, it):
    """닫을 부모 it 아래의 열린 일 전부(깊이 우선 · 위가 먼저) → [(일, 호스트 번호)].
    호스트 = 가장 가까운 열린 윗일(그 사이가 모두 끝난 일이면 it). 되부르기 없이(아주 깊은 나무에서도 안 깨지게)."""
    idx = kid_index(db)
    out, seen = [], {it["n"]}
    stack = [(c, it["n"]) for c in reversed(children(db, it["n"], idx))]
    while stack:
        c, host = stack.pop()
        if c["n"] in seen:
            continue
        seen.add(c["n"])
        nxt = host
        if c["st"] not in CLOSED:
            out.append((c, host))
            nxt = c["n"]
        stack.extend((k, nxt) for k in reversed(children(db, c["n"], idx)))
    return out


def _close_plan(db, it, subs, at):
    """닫을 부모 it 아래 열린 일마다 가름 → [(일, 할 일, 까닭, 호스트 번호, 받은 가름)] (위가 먼저).
    subs: "close"/"detach" = 사용자가 「전부」라고 함(바로 밑 열린 일에만 · 그 아래 일은 따로) · 표 {번호: 가름} = Claude 판단 ·
    None = 표 없음(전부 기본값). 표에는 바로 밑 일도 그 아래 일(엑스트라)도 넣을 수 있다.
    할 일: close · detach · keep · ask · travel(살아 남는 윗일과 함께 그대로) · follow(물을 윗일의 답을 따름).
    지키는 것: 사용자·만든 사람 모름의 일은 그 번호에 close 가 주어졌을 때(또는 「전부」의 바로 밑 일)만 닫힌다 — 윗일에만 close 를
    주면 그 아래 사용자 일은 묻는다. Claude 가 만든 일은 기본값(보류였거나 1일 이상)으로 같이 끝날 수 있다."""
    nodes = _open_nodes(db, it)
    by_n = {d["n"]: d for d, _ in nodes}
    by_code = {d["code"].lower(): d for d, _ in nodes}       # 전체 번호는 바로 찾는다(찾기는 이슈마다 이름을 훑어 큰 표에서 느리다)
    given = {}
    for k, v in (subs if isinstance(subs, dict) else {}).items():
        g = str(v if v is not None else "").strip().lower()
        if g not in SUB_CHOICES:
            raise TrackerError("하위 %s 의 가름 %r 은 받지 않습니다. close(같이 끝냄) · detach(떼어 냄) · keep(부모 안 닫음) · "
                               "ask(사용자에게 물음) 중 하나로 주세요." % (k, v))
        hit = by_code.get(str(k).strip().lower()) or _need(db, k)
        if hit["n"] not in by_n:
            raise TrackerError("%s 는 %s 아래에서 가를 열린 일이 아닙니다. 가를 일: %s"
                               % (hit["code"], it["code"], " · ".join(d["code"] for d, _ in nodes[:NAME_CAP])
                                  + (" 외 %d개" % (len(nodes) - NAME_CAP) if len(nodes) > NAME_CAP else "")))
        given[hit["n"]] = g
    eff, plan = {}, []
    for d, host in nodes:
        if d["n"] in given:
            v, why = given[d["n"]], "given"
        elif subs in SUBS_ALL and host == it["n"]:
            v, why = subs, "all"
        else:
            v, why = sort_one(made_by(d), d["st"] == ST_HOLD, age_days(d, at), later=waits_parent(d))
        hv = SUB_CLOSE if host == it["n"] else eff[host]
        if hv == SUB_CLOSE:                                  # 윗일이 닫힌다 → 이 일의 가름 그대로
            e = v
        elif hv in (SUB_DETACH, EFF_TRAVEL, SUB_KEEP):       # 윗일이 살아 남는다 → 따로 준 판단만(떼어 냄은 윗일과 함께 남음)
            e = v if (why == "given" and v != SUB_DETACH) else EFF_TRAVEL
        else:                                                # 윗일을 묻는다 → 사용자 일은 같이 묻고, 나머지는 윗일의 답을 따른다
            e = v if (v == SUB_ASK or (why == "given" and v == SUB_KEEP)) else EFF_FOLLOW
        eff[d["n"]] = e
        plan.append((d, e, why, host, v))
    return plan


def _who(it):
    return {BY_USER: "사용자가 만든 일", BY_CLAUDE: "Claude 가 찾은 일"}.get(made_by(it), "만든 사람 모름")


def _named(it):
    return "%s 「%s」" % (it["code"], it["title"])


def _capped(items, fmt):
    shown = [fmt(x) for x in items[:NAME_CAP]]
    return " · ".join(shown) + (" 외 %d개" % (len(items) - NAME_CAP) if len(items) > NAME_CAP else "")


def _kids_of(plan):
    """호스트 번호 → 그 바로 밑 열린 일들(plan 순서)."""
    kids = {}
    for d, e, why, host, _v in plan:
        kids.setdefault(host, []).append(d)
    return kids


def _below(kids, d, effs=None, want=None):
    """d 아래 열린 일(위가 먼저) — 되부르기 없이. want 를 주면 할 일이 want 인 일로만 이어 내려간다
    (같이 끝낼 묶음 · 함께 갈 묶음이 다른 할 일의 일 밑으로 새지 않게)."""
    ok = (lambda x: True) if want is None else (lambda x: effs.get(x["n"]) in want)
    out, stack = [], [x for x in reversed(kids.get(d["n"], [])) if ok(x)]
    while stack:
        x = stack.pop()
        out.append(x)
        stack.extend(k for k in reversed(kids.get(x["n"], [])) if ok(k))
    return out


def _parent_code(db, d):
    p = db["issues"].get(str(d.get("pa"))) if d.get("pa") is not None else None
    return p["code"] if p else None


_EFF_WORD = {SUB_CLOSE: "같이 끝냄", SUB_DETACH: "떼어 냄", SUB_ASK: "사용자에게 물음", SUB_KEEP: "부모 안 닫음",
             EFF_TRAVEL: "윗일과 함께 그대로", EFF_FOLLOW: "윗일의 답을 따름"}
_DEFAULT_WORD = _EFF_WORD
NO_BASELESS_CLOSE = "사용자가 시킨 하위를 근거 없이 close 로 주지 않는다"
_RULE_LINES = (
    " close = 같이 끝냄: 사용자의 닫는 말이 이 일까지 덮는다 · 부모를 위한 일(단계·점검·시안·정리)이라 부모 결과가 나왔다 · 이미 해결됐다",
    " detach = 떼어 냄: 사용자가 시키거나 말한 별개 결과물이 아직 안 나왔고 사용자가 계속 원한다(최근에 그 얘기를 함 · 「나중에」로 남김 · "
    "남의 답을 기다림) · 부모가 이 일에 흡수돼 끝난다. 맨 위 이슈로 남고 「(옛 부모 번호에서 파생)」이 붙는다(그 아래 일은 함께 간다)",
    " keep = 부모 안 닫음: 지금 하고 있는 부모 일의 남은 부분이다(사용자가 이 대화에서 그 일을 고치라고 했다)",
    " 아래 일(서브의 서브)도 번호로 가를 수 있다. 사용자가 만든 일은 그 번호에 close 가 있어야 닫힌다(윗일에만 close 를 주면 그 아래 "
    "사용자 일은 도구가 묻는다).",
    " 판단이 안 서면 그 일은 빼고 부른다 → 기본값(Claude 가 만든 일이면서 보류였거나 만든 지 1일 넘음 = 같이 끝냄 · 사용자가 「나중에」로 "
    "남긴 일 = 떼어 냄 · 그 밖 = 사용자에게 물음). " + NO_BASELESS_CLOSE + ".",
)


def sort_sheet_text(db, it, plan, at, cli=False):
    """subs 없이 닫으려 할 때 — 열린 일마다 Claude 가 먼저 가르라는 표(도구 결과 글 · 모든 화면에서 Claude 가 읽는다)."""
    depth, rows = {it["n"]: -1}, []
    for d, e, why, host, _v in plan:
        depth[d["n"]] = depth.get(host, -1) + 1
        if len(rows) < NAME_CAP * 3:
            rows.append("%s- %s 「%s」: %s · %s · %d일째 → 판단을 안 주면 %s"
                        % ("  " * depth[d["n"]], d["code"], d["title"], _who(d), d["st"], int(age_days(d, at)),
                           _EFF_WORD.get(e, e)))
    if len(plan) > len(rows):
        rows.append("- 외 %d개(issue_list 로 봄)" % (len(plan) - len(rows)))
    ex = ('--sub %s=<close|detach|keep>' % plan[0][0]["code"]) if cli else ('subs={"%s": "<close|detach|keep>"}' % plan[0][0]["code"])
    auto, alls = ('--subs auto', '--subs close · --subs detach') if cli else ('subs="auto"', 'subs="close" · subs="detach"')
    return "\n".join(
        ["[이슈 추적기] 아직 아무것도 바꾸지 않았습니다. %s 「%s」 아래에 열린 일이 %d개 있습니다. 사용자에게 바로 묻지 말고, "
         "일마다 먼저 가른 뒤 다시 부르세요." % (it["code"], it["title"], len(plan))] + rows +
        ["가르는 법(위에서부터 먼저 맞는 것):"] + list(_RULE_LINES) +
        ["다시 부르기 예: %s(뺀 일은 기본값) · 모두 기본값이면 %s · 사용자가 「전부 같이 끝내」·「전부 떼어 내」라고 했으면 %s"
         "(바로 밑 일에만 쓰이고, 그 아래 사용자 일은 도구가 묻는다). 애매한 것이 남으면 도구가 사용자에게 할 물음 한 줄을 돌려준다"
         "(닫기 한 번에 한 번)." % (ex, auto, alls)])


def _bundles(plan, kids, want):
    """할 일이 want 인 일 가운데 맨 위의 것들 → [(일, 그 아래 일들)]. 아래 일은 이름을 말할 것(물을 묶음 · 같이 끝낼 묶음)."""
    effs = {d["n"]: e for d, e, why, host, _v in plan}
    out = []
    for d, e, why, host, _v in plan:
        if e in want and effs.get(host) not in want:
            out.append((d, _below(kids, d, effs, want)))
    return out


def _bundle_text(d, below, full=True, word="포함"):
    head = _named(d) if full else d["code"]
    if not below:
        return head
    return "%s(아래 %d개 %s: %s)" % (head, len(below), word, _capped(below, _named if full else (lambda x: x["code"])))


def ask_text(db, it, plan, cli=False):
    """애매한 일이 남았을 때 — 사용자에게 할 물음 한 줄(닫기 한 번에 하나)과 답을 받은 뒤 다시 부르는 법.
    물을 일은 맨 위 것끼리 묶고, 그 아래 일(같이 묻는 사용자 일 · 답을 따를 일)을 이름으로 말한다."""
    kids = _kids_of(plan)
    asks = _bundles(plan, kids, (SUB_ASK, EFF_FOLLOW))
    named_ask = set()
    for d, below in asks:
        named_ask.update(x["n"] for x in [d] + below[:NAME_CAP])
    closes = _bundles(plan, kids, (SUB_CLOSE,))
    dets = [d for d, e, why, host, _v in plan if e == SUB_DETACH]
    rest = []
    if closes:
        rest.append("같이 끝냄 %d: %s" % (sum(1 + len(b) for _, b in closes),
                                       " · ".join(_bundle_text(d, b, full=False) for d, b in closes)))
    if dets:
        rest.append("떼어 냄 %d: %s" % (len(dets), _capped(dets, lambda x: x["code"])))
    marks = sorted({derived_text(_parent_code(db, d)) for d, _ in asks})
    mark = ("「(%s)」이 붙습니다" % marks[0]) if len(marks) == 1 else "옛 부모 번호로 「(…에서 파생)」이 붙습니다"
    line = ("[이슈] %s 「%s」 닫기 전에 하나만 묻습니다. %s: 같이 끝낼까요, 따로 둘까요? (따로 두면 맨 위 이슈로 남고 %s)%s"
            % (it["code"], it["title"], " · ".join(_bundle_text(d, b) for d, b in asks), mark,
               " (그 밖에 %s)" % " · ".join(rest) if rest else ""))
    again = {d["code"]: _v for d, e, why, host, _v in plan if why in ("given", "all")}   # 받은 가름 그대로(할 일 follow·travel 은
    #                                                       도구가 받지 않는 값이라 싣지 않는다 · 반증 v8r ①)
    for d, e, why, host, _v in plan:
        if e == SUB_ASK and d["n"] in named_ask:
            again[d["code"]] = "<답: close 또는 detach>"
    tmpl = (" ".join("--sub %s=%s" % kv for kv in again.items()) if cli else "subs=" + json.dumps(again, ensure_ascii=False))
    return "\n".join([
        "[이슈 추적기] 아직 아무것도 바꾸지 않았습니다. 사용자에게 아래 한 줄을 고치지 말고 그대로 물으세요. 이번 닫기에서 묻는 것은 이것 하나뿐입니다.",
        line,
        "답을 받으면 다시 부르세요: %s (같이 끝냄 = close · 따로 둠 = detach · 묶음에 한 답이면 그 묶음의 번호마다 같은 값 · 일마다 답이 "
        "다르면 일마다). 사용자가 부모를 닫지 말라고 하면 부르지 않습니다." % tmpl])


def keep_text(it, plan):
    """하나라도 「부모 안 닫음」이면 — 아무것도 안 바꾸고 사용자에게 알릴 한 줄."""
    kept = [d for d, e, why, host, _v in plan if e == SUB_KEEP]
    return "\n".join([
        "[이슈 추적기] %s 는 닫지 않았습니다(아무것도 안 바꿈). 사용자에게 아래 한 줄을 그대로 알리세요." % it["code"],
        "[이슈] %s 「%s」 안 닫았습니다 · %s 아직 하는 중 · 닫으려면 「같이 끝내」·「떼어 내」"
        % (it["code"], it["title"], _capped(kept, _named))])


def closed_line(it, closed, detached, st):
    """가른 결과 한 줄(만들 때처럼 한 줄 알림 · 2026-12-02 결정 「만들고 나서 한 줄로 알리는걸로」).
    closed = [(맨 위로 같이 끝낸 일, 그 아래 같이 끝낸 일들)] · detached = [(떼어 낸 일, 함께 간 아래 일 수)] — 번호는 목록과 같은 전체 번호,
    출처 표시는 목록과 같은 함수(detached_from · derived_text)로 쓴다."""
    parts = ["[이슈] %s 「%s」 %s" % (it["code"], it["title"], st)]
    if closed:
        parts.append("같이 %s %d(%s)" % ("끝냄" if st == ST_DONE else "취소", sum(1 + len(b) for _, b in closed),
                                        " · ".join(_bundle_text(d, b, full=False) for d, b in closed)))
    if detached:
        marks = [derived_text(detached_from(d)) for d, _ in detached]
        names = ["%s%s" % (d["code"], "(아래 %d개 함께)" % n if n else "") for d, n in detached]
        if len(set(marks)) == 1:
            parts.append("떼어 냄 %d(%s → 맨 위 이슈 「(%s)」)" % (len(detached), " · ".join(names), marks[0]))
        else:
            parts.append("떼어 냄 %d(%s)" % (len(detached), " · ".join("%s → 맨 위 이슈 「(%s)」" % nm for nm in zip(names, marks))))
    parts.append("되돌리려면 「다시 열어」")
    return " · ".join(parts)


def _ok_hold(h):
    return (isinstance(h, dict) and (h.get("until") is None or h.get("until") == "parent" or _ok_date(h.get("until")))
            and all(h.get(k) is None or _ok_time(h[k]) for k in ("t", "sat")))


def _reopen_closed_with(db, it):
    """부모를 다시 열 때 — 그 닫기에서 같이 끝낸 일을 닫기 전 상태로 되살린다(보류였으면 보류 · 기다리던 것 그대로).
    그 뒤에 따로 다시 열었거나 다시 끝낸 일(끝낸 날이 다름)은 건드리지 않는다. → 되살린 일들."""
    cw = it.pop("cw", None)
    if not isinstance(cw, dict) or not isinstance(cw.get("items"), list):
        return []
    back = []
    for r in cw["items"]:
        x = db["issues"].get(str(r.get("n"))) if isinstance(r, dict) else None
        if not isinstance(x, dict) or x.get("st") not in CLOSED or x.get("end") != cw.get("t"):
            continue
        st = r.get("st") if r.get("st") in (ST_RUN, ST_HOLD) else ST_RUN
        x["st"] = st
        x.pop("end", None)
        if st == ST_HOLD and _ok_hold(r.get("hold")):
            x["hold"] = dict(r["hold"])
        else:
            x.pop("hold", None)
        back.append(x)
    return back


def _left_closed_below(db, it):
    """같이 끝낸 일 하나만 따로 다시 열 때 — 같은 닫기에서 끝난 그 아래 일들과, 그 닫기를 되살릴 기록(cw)을 가진 윗일.
    → (아래 일들, 윗일 또는 None). 그 일의 끝낸 날(end)과 같은 날에 끝난 아래 일만 센다."""
    end = it.get("end")
    if not end:
        return [], None
    below = [x for x in _subtree(db, it["n"]) if x.get("st") in CLOSED and x.get("end") == end]
    holder, p, seen = None, it, set()
    while p.get("pa") is not None and p["n"] not in seen:
        seen.add(p["n"])
        p = db["issues"].get(str(p["pa"]))
        if not isinstance(p, dict):
            break
        cw = p.get("cw")
        if isinstance(cw, dict) and cw.get("t") == end:
            holder = p
            break
    return below, holder


def update_issue(db, ref, at, status=None, title=None, subs=None, detach=False, until=None, report=None, move_to=None,
                 ready=False):
    """→ (이슈, 바뀐 것 목록). 열린 일이 아래에 있는 이슈를 끝내면 일마다 가른다(_close_plan · 2026-12-02 결정):
    subs 없음 = 가르기 표(NeedsDecision sort) · 하나라도 keep = 부모 안 닫음(NeedsDecision keep) · 하나라도 ask = 물음 한 줄
    (NeedsDecision ask) — 셋 다 아무것도 안 바꾼다. 다 갈리면 한꺼번에 처리하고, 같이 끝낸 일과 그 전 상태를 부모에 적어 둔다(cw ·
    부모를 다시 열면 되살림). report(사전)를 주면 알릴 한 줄(line)과 같이 끝낸·떼어 낸 일 번호(closed · detached)를 적어 준다.
    ready=True: 닫지 않고 「일을 마치고 확인을 기다림」만 적는다(rdy = 이 시각 · 0.12.0 닫기 후보 lib/close_ask). 그 뒤 이 이슈를 다시
    다루면(손댄 날이 옮겨지면) 표시는 저절로 풀린다. 끝난 이슈에는 안 붙이고, 닫거나 다시 열면 지운다."""
    it = _need(db, ref)
    stamp = iso(at)
    changes, sorted_out = [], None
    was_open, ups = it["st"] not in CLOSED, _open_ancestors(db, it)      # 떼어 내기 전의 위 이슈들
    subs = parse_subs(subs)                                              # 틀린 꼴은 여기서 거절(아직 아무것도 안 바꿈)
    until = _check_until(until)
    dest = None                                                          # 옮길 자리: None 안 옮김 · False 이미 그 밑 · 이슈
    if move_to not in (None, ""):                                        # 옮기기도 여기서 먼저 본다(거절이면 아무것도 안 바꿈)
        if detach:
            raise TrackerError("떼어 내기(detach)와 옮기기(parent)는 같이 주지 않습니다. 맨 위로 올리려면 detach 만, "
                               "다른 이슈 밑으로 옮기려면 parent 만 주세요. 아무것도 바꾸지 않았습니다.")
        dest = _move_target(db, it, move_to) or False
    new_st = norm_status(status) if status not in (None, "") else None
    if new_st in CLOSED and it["st"] not in CLOSED:
        live = _live_tops(db, it["n"])
        if live:
            plan = _close_plan(db, it, subs, at)
            effs = [e for _, e, _, _, _ in plan]
            out = parent_outcome(effs)
            cli = bool(report is not None and report.get("cli"))
            if subs is None:
                raise NeedsDecision(it, live, sort_sheet_text(db, it, plan, at, cli), "sort", plan)
            if out == SUB_KEEP:
                raise NeedsDecision(it, live, keep_text(it, plan), "keep", plan)
            if out == SUB_ASK:
                raise NeedsDecision(it, live, ask_text(db, it, plan, cli), "ask", plan)
            it.pop("cw", None)                              # 여기부터 바꾼다(물음·표·안 닫음은 위에서 이미 돌아감)
            kids = _kids_of(plan)
            effs_n = {d["n"]: e for d, e, _, _, _ in plan}
            closes = _bundles(plan, kids, (SUB_CLOSE,))
            cw, detached = [], []
            for d, e, why, host, _v in plan:
                if e == SUB_CLOSE:
                    rec_ = {"n": d["n"], "st": d["st"]}
                    if isinstance(d.get("hold"), dict):
                        rec_["hold"] = dict(d["hold"])
                    cw.append(rec_)
                    d["st"], d["end"] = new_st, stamp       # 끝낸 날은 end — 손댄 날(t1)은 옮기지 않는다
                    d.pop("hold", None)
                    d.pop("rdy", None)                      # 「확인을 기다림」은 닫히면 끝(다시 열어도 되살리지 않음)
                elif e == SUB_DETACH:
                    _detach(db, d, at)
                    detached.append((d, len(_below(kids, d, effs_n, (EFF_TRAVEL,)))))
            if cw:
                it["cw"] = {"t": stamp, "items": cw}
                changes.append("하위 %d개 같이 %s" % (len(cw), new_st))
            if detached:
                changes.append("하위 떼어 냄: " + ", ".join(d["code"] for d, _ in detached))
            sorted_out = (closes, detached)
        else:
            it.pop("cw", None)
    if title not in (None, ""):
        t = clean_title(title)
        if t and t != it["title"]:
            it["title"] = t
            changes.append("제목")
    if new_st and new_st != it["st"]:
        reopening = it["st"] in CLOSED and new_st not in CLOSED
        left, holder = _left_closed_below(db, it) if reopening else ([], None)
        it["st"] = new_st
        it.pop("rdy", None)                             # 닫기 · 다시 열기 · 보류로 바꾸기 = 새 상태(「확인을 기다림」은 그 전 이야기)
        if new_st in CLOSED:
            it["end"] = stamp
            it.pop("hold", None)
        else:
            it.pop("end", None)
            if new_st == ST_HOLD:
                it["hold"] = {"until": until or ("parent" if it.get("pa") else None), "t": stamp}
            else:
                it.pop("hold", None)
        changes.append(new_st)
        if reopening:
            back = _reopen_closed_with(db, it)
            if back:
                changes.append("같이 끝냈던 하위 %d개 되살림(%s)" % (len(back), _capped(back, lambda x: "%s %s" % (x["code"], x["st"]))))
            left = [x for x in left if x.get("st") in CLOSED]
            if left and holder:                         # 같이 끝낸 서브만 따로 다시 열었다(반증 v8r ④) · 되살릴 기록을 가진
                changes.append("아래 %d개는 끝남 그대로입니다(%s) · 함께 되살리려면 부모(%s)를 다시 여세요"   # 윗일이 있을 때만
                               % (len(left), _capped(left, lambda x: x["code"]), holder["code"]))
    elif until and it["st"] == ST_HOLD:
        it["hold"] = {"until": until, "t": stamp}
        changes.append("기다릴 날 " + until)
    if ready:
        if it["st"] in CLOSED:
            changes.append("이미 %s 이라 「확인을 기다림」 표시는 안 함" % it["st"])
        else:
            it["rdy"] = stamp                           # 아래에서 손댄 날(t1)도 이 시각이 된다 — 그 뒤 다루면 t1 이 앞서 표시가 풀린다
            changes.append("일을 마치고 확인을 기다림 표시(닫지 않음 · 다음 날 첫 대화에서 닫을지 묻습니다)")
    if detach and it.get("pa") is not None:
        _detach(db, it, at)
        changes.append("떼어 냄")
    if dest:
        changes.append(_move(db, it, dest, at))
    elif dest is False:
        changes.append("이미 %s 밑" % db["issues"][str(it["pa"])]["code"])
    if it["st"] not in CLOSED:          # 열린 이슈만 — 끝난 이슈의 손댄 날은 어떤 길로도 옮기지 않는다(5단계)
        it["t1"] = stamp
    if was_open or it["st"] not in CLOSED:   # 열려 있던(또는 다시 연) 서브를 다룸 = 위 메인도 다룸. 끝난 서브 제목만 고친 것은 아님
        _touch_above(ups, stamp)
    if sorted_out is not None and report is not None:      # 한 줄 알림은 맨 끝에(같은 부름에서 제목을 고쳤으면 새 제목)
        closes, detached = sorted_out
        report.update({"line": closed_line(it, closes, detached, new_st),
                       "closed": [x["code"] for d, b in closes for x in [d] + b],
                       "detached": [d["code"] for d, _ in detached]})
    return it, changes


def make_mains(store, items, at, proj, env=None, mode=_AUTO):
    """처음 켤 때 제안한 후보를 이슈로 만든다(카드 「예」 · 연결 도구 「예」 둘 다 이것 하나로). items = [(제목, 코드명)] 또는
    [(제목, 코드명, 부모 차례)] — 부모 차례는 같은 목록에서 앞선 후보의 자리(0부터)이고, 그 후보 밑 서브로 만든다(카드에 보인 모양 그대로 ·
    2026-12-09 「전부 메인으로 만들지 말고」). 부모 차례가 틀리거나 뒤에 있으면 메인으로 만든다.
    → 만든 것 글 목록 「ISS-… 「제목」」(서브는 「 ← 부모 번호 밑」). 코드명이 틀리면 그 후보는 제목에서 다시 짓고, 그래도 안 되면
    「first-issue」로 짓는다. 만든 뒤 그 폴더의 정리 제안 기준을 지금 메인으로 둔다(보인 모양을 「예」로 받았으니 바로 또 정리를 권하지 않음).
    다른 프로그램이 띄운 자동 작업(headless)이면 하나도 만들지 않고 TrackerError(HEADLESS_TEXT) — 부른 쪽이 연결 기억을 적기 전에 멈춘다."""
    if headless(env, mode):
        raise TrackerError(HEADLESS_TEXT)
    made, codes = [], []
    with store.tx() as db:
        for k, item in enumerate(items):
            title, name = item[0], item[1]
            under = item[2] if len(item) > 2 else None
            parent = codes[under] if type(under) is int and 0 <= under < len(codes) and codes[under] else None
            try:
                nm = normalize_name(name)
            except TrackerError:
                nm = name_from_text(title) or "first-issue"
            try:
                it, created = new_issue(db, title, at, parent=parent, proj=proj, name=nm, by=BY_USER)   # 사용자가 「예」라고 한 후보
            except TrackerError:
                if parent is None:
                    raise
                it, created = new_issue(db, title, at, proj=proj, name=nm, by=BY_USER)     # 부모 밑에 못 두면 메인으로(잃지 않게)
            codes.append(it["code"])
            made.append("%s 「%s」%s%s" % (it["code"], it["title"], " ← %s 밑" % parent if it.get("pa") is not None else "",
                                          "" if created else "(이미 있던 이슈)"))
        try:
            import organize as OG                 # 정리 제안 기준(같은 lib 폴더 · 깨져도 만들기는 그대로)
            OG.set_baseline(db, at, proj_name(proj) if proj else None)
        except Exception:  # noqa: BLE001
            pass
    return made


def touch(db, refs, at):
    stamp = iso(at)
    for r in refs:
        it = find(db, r)
        if it and it["st"] not in CLOSED:
            it["t1"] = stamp


# ─── 상태 판정 ────────────────────────────────────────────────
def _by_days(days):
    if days <= RUN_MAX_DAYS:
        return V_RUN
    return V_FADING if days <= FADING_MAX_DAYS else V_GONE


def classify(db, at):
    """→ {번호: {state, days, since, basis, hold_reason}}"""
    out = {}
    issues = db["issues"]
    for it in issues.values():
        last = parse_t(it.get("t1")) or parse_t(it.get("t0")) or at
        rec = {"since": last, "basis": "마지막 활동", "hold_reason": None}
        st = it["st"]
        if st in CLOSED:
            end = parse_t(it.get("end")) or last
            rec.update(state=V_DONE, days=max(0, days_between(end, at)), since=end, basis="끝낸 날")
        elif st == ST_HOLD:
            h = it.get("hold") or {}
            until = h.get("until")
            sat = parse_t(h.get("sat"))
            waiting = False
            if until == "parent":
                p = issues.get(str(it.get("pa"))) if it.get("pa") is not None else None
                if p is not None and p["st"] not in CLOSED:
                    waiting = True
                    rec["hold_reason"] = "%s 이 끝날 때까지" % p["code"]
                elif p is not None and not sat:
                    sat = parse_t(p.get("end"))
            elif until and _DATE_RE.match(until):
                d = dt.datetime.strptime(until, "%Y-%m-%d").date()
                if local_date(at) < d:
                    waiting = True
                    rec["hold_reason"] = "%s 까지" % until
                else:
                    sat = dt.datetime.combine(d, dt.time(12)).astimezone()
            if waiting:
                rec.update(state=V_HOLD, days=max(0, days_between(last, at)))
            elif sat:
                since = max(sat, last)
                days = max(0, days_between(since, at))
                rec.update(state=_by_days(days), days=days, since=since,
                           basis="조건 채워진 날" if since == sat else "마지막 활동")
            else:                                   # 기다릴 조건 없는 보류 — 일주일은 조용히, 그다음 잊힘으로
                days = max(0, days_between(last, at))
                rec.update(state=V_HOLD if days <= RUN_MAX_DAYS else _by_days(days), days=days)
                rec["hold_reason"] = "나중에(조건 없음)"
        else:
            days = max(0, days_between(last, at))
            rec.update(state=_by_days(days), days=days)
        out[it["n"]] = rec
    return out


# ─── 나무 ─────────────────────────────────────────────────────
def roots(db):
    return sorted((i for i in db["issues"].values()
                   if i.get("pa") is None or str(i.get("pa")) not in db["issues"]), key=lambda i: i["n"])


def preorder(db, root, idx=None):
    idx = kid_index(db) if idx is None else idx
    out, seen = [], set()
    stack = [(root, 0)]
    while stack:                        # 되부르기 없이 앞 순서(뿌리 → 첫 자식 → 그 자식 …)
        it, d = stack.pop()
        if it["n"] in seen:             # 손으로 고친 파일에 고리가 있어도 멈추지 않게
            continue
        seen.add(it["n"])
        out.append((it, d))
        stack.extend((c, d + 1) for c in reversed(children(db, it["n"], idx)))
    return out


def _counts(states, nums):
    c = {}
    for n in nums:
        s = states[n]["state"]
        c[s] = c.get(s, 0) + 1
    return {k: c[k] for k in VIEW_ORDER if k in c}


def _iid(it):
    return "IT-%d" % it["n"]


def _node(db, it, depth, st, idx=None):
    raw = {ST_RUN: "open", ST_HOLD: "hold", ST_DONE: "done", ST_CANCEL: "cancelled"}[it["st"]]
    pa = it.get("pa")
    parent = db["issues"].get(str(pa)) if pa is not None else None
    node = {"code": it["code"], "id": _iid(it), "depth": depth, "parent": _iid(parent) if parent else None,
            "children": [_iid(c) for c in children(db, it["n"], idx)], "state": st["state"], "days": st["days"],
            "title": it["title"], "status": raw, "status_normalized": False, "archived": False, "approx": False,
            "created": str(local_date(parse_t(it["t0"]))), "last_activity": str(local_date(parse_t(it["t1"]))),
            "since": str(local_date(st["since"])), "since_basis": st["basis"],
            "link_kind": "sub" if parent else None, "proj": it.get("proj")}
    if it.get("det"):
        node["detached"] = str(local_date(parse_t(it["det"])))
        node["detached_from"] = detached_from(it)
    if st["state"] == V_HOLD and st.get("hold_reason"):
        node["hold_reasons"] = [{"src": "plugin", "what": st["hold_reason"]}]
    return node


def _cards(db, at, proj=None):
    states = classify(db, at)
    idx = kid_index(db)
    cards, finished = [], []
    for r in roots(db):
        if proj and r.get("proj") != proj:
            continue
        sub = preorder(db, r, idx)
        nums = [it["n"] for it, _ in sub]
        is_open = any(states[n]["state"] != V_DONE for n in nums)
        recency = max(max(parse_t(it["t1"]) or at, parse_t(it.get("end")) or parse_t(it["t1"]) or at)
                      for it, _ in sub)
        card = {"root": r, "sub": sub, "nums": nums, "recency": recency, "idx": idx,
                "forgotten": [n for n in nums if states[n]["state"] in FORGOTTEN]}
        (cards if is_open else finished).append(card)
    cards.sort(key=lambda c: (c["recency"], c["root"]["n"]), reverse=True)       # 같은 때면 나중에 만든 나무 먼저
    finished.sort(key=lambda c: (c["recency"], c["root"]["n"]), reverse=True)
    return states, cards, finished


def tree_json(db, at, proj=None, height_px=500):
    """4판 창(v4.html)이 읽는 모양 — 3판 tree_build.tree_json 과 같은 열쇠. 나무는 최근 순(잊힘 먼저는 창이 한다)."""
    states, cards, finished = _cards(db, at, proj)
    budget = max(1, (height_px - HEADER_PX) // LINE_PX)

    def nodes(c):
        return [_node(db, it, d, states[it["n"]], c["idx"]) for it, d in c["sub"]]
    trees = [{"code": c["root"]["code"], "root": _iid(c["root"]), "recency": str(local_date(c["recency"])),
              "has_forgotten": bool(c["forgotten"]), "size": len(c["nums"]), "counts": _counts(states, c["nums"]),
              "nodes": nodes(c), "open": sum(1 for n in c["nums"] if states[n]["state"] != V_DONE)} for c in cards]
    fin = [{"code": c["root"]["code"], "root": _iid(c["root"]), "title": c["root"]["title"], "size": len(c["nums"]),
            "recency": str(local_date(c["recency"])), "nodes": nodes(c)} for c in finished]
    lines = []
    for t in trees:
        lines.append({"kind": "main", "id": t["root"], "code": t["code"], "depth": 0,
                      "state": t["nodes"][0]["state"], "root": t["root"]})
        for n in t["nodes"][1:]:
            lines.append({"kind": "node", "id": n["id"], "code": n["code"], "depth": n["depth"],
                          "state": n["state"], "root": t["root"]})
    if fin:
        lines.append({"kind": "finished_trees", "count": len(fin), "depth": 0})
    all_nums = [n for c in cards + finished for n in c["nums"]]
    open_n = sum(1 for n in all_nums if states[n]["state"] != V_DONE)
    return {
        "meta": {"as_of": str(local_date(at)), "source": "issue-tracker-plugin", "generator": "issue-tracker/lib/issues_core.py",
                 "version": VERSION, "commit": None, "lineage": "explicit", "hold": "plugin(나중에·날짜)",
                 "activity": "tool-or-session", "code_scheme": "first_seen", "broken_links": "drop",
                 "proj": proj, "thresholds": {"진행": "0~%d일" % RUN_MAX_DAYS,
                                               "잊혀져가는": "%d~%d일" % (RUN_MAX_DAYS + 1, FADING_MAX_DAYS),
                                               "잊혀진": "%d일부터" % (FADING_MAX_DAYS + 1)},
                 "assumptions": {"line_px": LINE_PX, "header_px": HEADER_PX, "height_px": height_px,
                                 "budget_lines": budget, "note": "3판 tree_build 와 같은 가정값"},
                 "counts": {"issues": len(all_nums), "open": open_n, "states": _counts(states, all_nums),
                            "visible_trees": len(trees), "finished_trees": len(fin), "approx_nodes": 0, "ghosts": 0,
                            "code_stale": 0, "status_unknown": [], "broken_links": 0, "cycles_broken": [],
                            "duplicate_ids": []}},
        "trees": trees,
        "finished_trees": fin,
        "view": {"budget": budget, "total_lines": len(lines), "overflow": len(lines) > budget, "folded_trees": [],
                 "trees": len(trees), "trees_with_forgotten": sum(1 for t in trees if t["has_forgotten"]),
                 "finished_trees": len(fin), "lines": lines},
    }


def trees_js(tree, key="plugin"):
    """4판 창이 file:// 로 읽게 — 이미 있는 window.ISSUE_TREES 를 지우지 않고 덧붙인다."""
    return ("// 이슈 추적기 플러그인 내보내기: 손으로 고치지 않는다\n"
            "window.ISSUE_TREES = Object.assign(window.ISSUE_TREES||{}, %s);\n"
            % json.dumps({key: tree}, ensure_ascii=False))


# ─── 글 ───────────────────────────────────────────────────────
def forgotten_parts(states, nums):
    """[잊혀진 a · 잊혀져가는 b] 글 조각(0 인 것은 뺌). 머리 줄·다른 폴더 줄·첫 줄 알림이 같은 꼴을 쓴다."""
    gone = sum(1 for n in nums if states[n]["state"] == V_GONE)
    fading = sum(1 for n in nums if states[n]["state"] == V_FADING)
    return (["%s %d" % (V_GONE, gone)] if gone else []) + (["%s %d" % (V_FADING, fading)] if fading else [])


def _label(st):
    return "%s %d일" % (st["state"], st["days"]) if st["state"] in FORGOTTEN else st["state"]


def detached_from(it):
    """떼어 낸 이슈의 옛 부모 이름. 떼어 낼 때 적어 둔 dfrom(이 판부터) → 없으면 옛 글자 번호에서 읽는다(A-1 → A).
    새 이름(ISS-YYMMDD-코드명)에는 부모가 안 들어 있어 이름에서 읽지 않는다."""
    if not it.get("det") or it.get("pa") is not None:
        return None
    if isinstance(it.get("dfrom"), str) and it["dfrom"]:
        return it["dfrom"]
    if "-" in it["code"] and _OLD_CODE_RE.match(it["code"]):
        return it["code"].rsplit("-", 1)[0]
    return None


# 파생 표시(2026-12-02 원님: 「떼어 낸 이슈의 경우 "파생"단어를 사용해줘」 → 같은 날 「생각해보니 '~~에서 파생' 이거면 충분할거 같아!」).
# 옛 부모 이름 뒤에 늘 「에서 파생」을 붙인다 — 받침과 상관없는 조사라 이름을 읽는 소리를 짐작하지 않는다.
# 이슈 창(window/issue_window.html 의 derivedText)이 같은 문구를 한 벌 더 갖는다. 두 쪽은 시험
# (checks/support.DERIVED_CASES · chk_name_rows DerivedWording)이 같은 답인지 맞대 본다 — 한쪽만 고치면 빨개진다.
def derived_text(name):
    """떼어 낸 이슈의 출처 글 — 「X에서 파생」 · 이름이 없으면 「파생」."""
    if not name:
        return "파생"
    return "%s에서 파생" % name


def _from(it):
    f = detached_from(it)
    return " (%s)" % derived_text(f) if f else ""


def _line(it, depth, st, width=44, title_min=24, title_min_marked=12):
    """한 줄: 들여쓰기 + 이름 + 제목 + 출처 표시. 길면 제목만 자른다 — 이름(ISS-YYMMDD-코드명은 46자까지)과 출처 표시
    「(X에서 파생)」는 자르지 않는다(창과 같이 표시를 지킨다 · 반증 2026-12-02 ㉯). 제목은 적어도 title_min 자(표시가 있으면
    title_min_marked 자)는 남긴다. 그래서 표시가 긴 줄은 폭을 넘을 수 있다."""
    pad = "  " * depth + ("└ " if depth else "")
    lead = "%s%-6s " % (pad, it["code"])
    mark = _from(it)
    title = it["title"]
    room = max(width + 20 - len(lead) - len(mark), title_min_marked if mark else title_min)
    if len(title) > room:
        title = title[:room - 1] + "…"
    return "%s%s%s  [%s]" % (lead, title, mark, _label(st))


START_HINT = ("아직 이슈가 없습니다. Claude 에게 일을 맡기면 알아서 이슈로 만듭니다(직접 만들기: /issue-tracker:new <제목>).")


def _others_line(db, states, proj, hint):
    """이 폴더만 보여 줄 때 덧붙이는 한 줄 — 다른 폴더는 수만 센다(제목은 대화에 넣지 않는다)."""
    rest = [it for it in db["issues"].values() if it.get("proj") != proj and states[it["n"]]["state"] != V_DONE]
    if not rest:
        return None
    parts = forgotten_parts(states, [it["n"] for it in rest])
    return "다른 폴더: 진행 중인 이슈 %d%s · 모두 보기: %s" % (len(rest), "".join(" · " + x for x in parts), hint)


def _bigtree():
    """큰 나무 규칙(lib/connect/bigtree · 이슈 창과 같은 규칙 함수). 이 파일은 connect 를 늘 올리지 않으므로 쓸 때만 올린다."""
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "connect")
    if here not in sys.path:
        sys.path.insert(0, here)
    import bigtree
    return bigtree


def _big_lines(db, c, states, B):
    """큰 나무 한 장 → 글 줄(이슈 창 목록의 처음 모습과 같은 규칙 · bigtree.list_lines):
    메인 · 잊힘 한 줄 · 같은 상태 형제는 한 줄 · 잊힘이 든 가지는 열고 나머지 가지는 「아래 N」."""
    by_id = {_iid(it): it for it, _ in c["sub"]}
    P = B.prep([_node(db, it, d, states[it["n"]], c["idx"]) for it, d in c["sub"]])
    out = []
    for ln in B.list_lines(P):
        d = ln["depth"]
        pad = "  " * d + ("└ " if d else "")
        if ln["kind"] in ("main", "node"):
            it = by_id[ln["n"]["id"]]
            text = _line(it, d, states[it["n"]])
            if ln.get("more") and not ln.get("open"):
                text += "  (아래 %d)" % ln["more"]
            out.append(text)
        elif ln["kind"] == "strip":
            out.append(pad + B.strip_text(ln["strip"]))
        else:
            out.append(pad + B.summary(ln["it"]))
    return out


def text_view(db, at, show_all=False, budget=30, proj=None, others_hint="/issue-tracker:issues all"):
    states, cards, finished = _cards(db, at, proj)
    others = _others_line(db, states, proj, others_hint) if proj else None
    if not cards and not finished:
        return "이슈 추적기\n" + START_HINT + ("\n" + others if others else "")
    cards.sort(key=lambda c: (0 if c["forgotten"] else 1))         # 잊힘이 든 나무 먼저(확정 10번 ㉡) · 안에서는 최근 순
    n_open = sum(1 for c in cards for n in c["nums"] if states[n]["state"] != V_DONE)
    parts = forgotten_parts(states, [n for c in cards for n in c["forgotten"]])
    out = ["이슈 추적기 · %s 기준 · 진행 중인 이슈 %d%s" % (local_date(at), n_open, "".join(" · " + x for x in parts))]
    if not cards:
        out.append("진행 중인 이슈가 없습니다.")
    body, folded = [], False
    B = None if show_all else _bigtree()
    for c in cards:
        # 큰 나무(이슈가 bigtree.BIG_TREE 보다 많음)는 이슈 창과 같은 규칙으로 묶는다(2026-12-02 결정 「추천 조합」 · 「모두」면 다 편다)
        if B is not None and B.folds_list(len(c["nums"]), len(c["forgotten"])):
            try:
                body.append(_big_lines(db, c, states, B))
                folded = True
                continue
            except Exception:  # noqa: BLE001 — 묶다가 깨지면 지금처럼 다 보인다
                pass
        body.append([_line(it, d, states[it["n"]]) for it, d in c["sub"]])
    total = sum(len(x) for x in body)
    if not show_all and total > budget:      # 넘치면 잊힘 없는 나무부터(아래·덜 최근부터) 한 줄로 접는다
        for i in range(len(cards) - 1, -1, -1):
            if total <= budget:
                break
            c = cards[i]
            if c["forgotten"] or len(body[i]) == 1:
                continue
            cnt = _counts(states, c["nums"][1:])
            total -= len(body[i]) - 1
            body[i] = [body[i][0] + "  (" + " · ".join("%s %d" % kv for kv in cnt.items()) + " 접힘)"]
    for b in body:
        out.extend(b)
    if folded:
        out.append("이슈가 많은 메인 이슈는 같은 상태 이슈를 한 줄로 묶었습니다 · 전부 보기: " + others_hint)
    if finished:
        shown = finished if show_all else finished[:5]
        out.append("끝난 메인 이슈 %d개%s" % (len(finished), "" if show_all or len(finished) <= 5 else " · 최근 5개 (--all 로 전부)"))
        for c in shown:
            for it, d in (c["sub"] if show_all else c["sub"][:1]):
                out.append("  " + _line(it, d, states[it["n"]]))
    if others:
        out.append(others)
    return "\n".join(out)


def model_list(db, at, proj=None, show_all=False):
    """Claude 에게 돌려줄 짧은 목록 — 이 폴더의 열린 나무(show_all 이면 전부)."""
    states, cards, finished = _cards(db, at, None if show_all else proj)
    if not cards and not (show_all and finished):
        return "진행 중인 이슈 없음" + (" (이 폴더 %s)" % proj if proj else "")
    out = []
    for c in cards + (finished if show_all else []):
        for it, d in c["sub"]:
            out.append("%s%s 「%s」 %s%s" % ("  " * d, it["code"], it["title"], _label(states[it["n"]]), _from(it)))
    return "\n".join(out)


def _recent(it):
    """최근에 손댄 순서의 열쇠(마지막 손댐 t1 · 못 읽으면 맨 뒤 · 같으면 나중에 만든 것 먼저)."""
    t = parse_t(it.get("t1"))
    return (t.timestamp() if t else float("-inf"), it["n"])


def _fit_row(build, title, limit=NOTICE_MAX):
    """줄 하나를 limit 글자 안으로(알림 한 줄과 같은 기준 · 제목만 줄이고 8자 밑으로는 안 줄임)."""
    line = build(title)
    over = len(line) - limit
    if over > 0:
        line = build(_cut(title, max(8, len(title) - over)))
    return line


def open_list_text(db, at, proj, limit=15):
    """모델에게 넣는 「이 폴더의 열린 이슈」 나무(세션 시작 · 매 말). 줄마다 단 이름([메인]·[서브]·[엑스트라] · 옛 깊은 나무는 [4단]…)과
    들여쓰기로 부모를 보인다 — 부모를 모르면 Claude 가 서브를 메인으로 만든다(4단계 실험).
    limit 줄은 최근에 손댄 일부터 채운다(반증 5: 오래된 것부터 채워 메인이 많으면 가장 새 메인이 안 보였다). 고른 일의 열린 윗일은
    함께 싣거나 아예 빼고(부모 없이 아래 일만 실리면 그 줄은 안 그려진다), 맨 위 줄과 형제는 가장 최근 일이 든 가지가 위
    (윗일보다 아래 일을 더 최근에 다룬 옛 기록도 그 가지가 위). 줄마다 알림 한 줄처럼 120자 안(긴 제목은 자름 · 반증 6).
    부모가 끝나 열린 줄의 맨 위가 된 일은 「← 부모 밑(그 이슈는 끝남)」, 부모가 다른 폴더에 있으면 「← 부모 밑(다른 폴더 이슈)」.
    다른 폴더 제목은 넣지 않는다(대화로 새지 않게). 다 못 실으면 「외 N개」."""
    states = classify(db, at)
    rows = [it for it in db["issues"].values() if it.get("proj") == proj and it["st"] not in CLOSED]
    if not rows:
        return "이 폴더(%s)의 열린 이슈: 없음" % (proj or "?")
    ids = {it["n"] for it in rows}
    up_of = {it["n"]: (it.get("pa") if it.get("pa") in ids else None) for it in rows}
    rank = {}                                                   # 고른 차례(작을수록 최근 일이 든 가지) · 그린 순서도 이것
    for it in sorted(rows, key=_recent, reverse=True):          # 최근에 손댄 일부터 · 그 열린 윗일과 함께
        chain, x = [], it["n"]
        while x is not None and x not in rank and x not in chain:
            chain.append(x)
            x = up_of[x]
        if chain and len(rank) + len(chain) <= limit:
            for c in chain:
                rank[c] = len(rank)
        if len(rank) >= limit:
            break
    pick = set(rank)
    order = lambda i: -rank[i["n"]]                             # noqa: E731  stack 이라 뒤에서 꺼낸다
    idx = {}
    for it in rows:
        if it["n"] in pick:
            idx.setdefault(up_of[it["n"]], []).append(it)
    out, seen, stack = [], set(), [(it, 0) for it in sorted(idx.get(None, []), key=order)]
    while stack:
        it, d = stack.pop()
        if it["n"] in seen:
            continue
        seen.add(it["n"])
        up = ""
        if d == 0 and it.get("pa") is not None:
            p = db["issues"].get(str(it.get("pa"))) or {}
            if p.get("st") in CLOSED:
                up = " ← %s 밑(그 이슈는 %s)" % (p.get("code", "?"), p["st"])
            elif p.get("proj") != proj:
                up = " ← %s 밑(다른 폴더 이슈)" % p.get("code", "?")
        head = "%s%s[%s] %s" % ("  " * d, "└ " if d else "", level_name(level_of(db, it)), it["code"])
        tail = "(%s)%s%s" % (_label(states[it["n"]]), _from(it), up)
        out.append(_fit_row(lambda t: "%s 「%s」%s" % (head, t, tail), it["title"]))
        stack.extend((c, d + 1) for c in sorted(idx.get(it["n"], []), key=order))
    more = len(rows) - len(out)
    return "이 폴더(%s)의 열린 이슈(최근에 손댄 것부터 · 들여쓰기 = 아래 일):\n%s%s" % (
        proj, "\n".join(out), "\n외 %d개" % more if more > 0 else "")


def notice(db, at, limit=2, extra=None, tail=None, tail_alone=False):
    """새 세션 첫 줄 — 잊혀진·잊혀져가는 이슈(모든 폴더). 없으면 None. 사용자 화면용(모델에 안 넣는다).
    extra: 연결한 곳(md 폴더·할 일 파일·GitHub)의 잊힌 이슈 [{text, state, days}] · 같은 한 줄에 섞는다(맡은 폴더는 안 넘어옴).
    tail: GitHub 사본이 몇 시각 기준인지(또는 아직 못 받음) · tail_alone 이면 잊힌 이슈가 없어도 그것만 알린다(아직 못 받음)."""
    states = classify(db, at)
    rows = [(0 if states[it["n"]]["state"] == V_GONE else 1, -states[it["n"]]["days"], 0, it["n"],
             "%s %s(%s)" % (it["code"], it["title"][:24], _label(states[it["n"]])), states[it["n"]]["state"])
            for it in db["issues"].values() if states[it["n"]]["state"] in FORGOTTEN]
    for i, x in enumerate(extra or []):
        if x.get("state") in FORGOTTEN:
            rows.append((0 if x["state"] == V_GONE else 1, -int(x.get("days") or 0), 1, i,
                         "%s(%s %d일)" % (x["text"], x["state"], int(x.get("days") or 0)), x["state"]))
    end = (". " + tail if tail else "") + ". 보기: /issue-tracker:issues"
    if not rows:
        return "이슈 추적기: 잊혀진·잊혀져가는 이슈 없음" + end if tail and tail_alone else None
    rows.sort()
    gone = sum(1 for r in rows if r[5] == V_GONE)
    parts = (["%s %d" % (V_GONE, gone)] if gone else []) + (["%s %d" % (V_FADING, len(rows) - gone)] if len(rows) - gone else [])
    names = " · ".join(r[4] for r in rows[:limit])
    more = " 외 %d" % (len(rows) - limit) if len(rows) > limit else ""
    return "이슈 추적기: %s. %s%s%s" % (" · ".join(parts), names, more, end)


def broken_text(where, moved):
    if moved:
        return ("이슈 추적기: 저장 파일을 읽을 수 없어 빈 목록으로 다시 시작합니다. 원본은 지우지 않고 옮겨 두었습니다 → %s"
                % where)
    return "이슈 추적기: 저장 파일을 읽을 수 없습니다(옮기지도 못했습니다) → %s" % where


def adopted_text(n, src_dir):
    return ("이슈 추적기: 다른 기록 자리(%s)에 있던 이슈 %d개를 이 자리로 옮겨 왔습니다(원래 파일은 그대로 둠)."
            % (os.path.basename(os.path.normpath(str(src_dir))), n))


def store_names(stores):
    """[(폴더, 이슈 수)] → 폴더 이름들(정렬). 경로가 아니라 이름만 남긴다(「한 번 알림」 표시에 쓴다)."""
    return sorted(os.path.basename(os.path.normpath(d)) for d, _ in stores)


def _stores_listed(stores):
    return " · ".join("%s(%d개)" % (os.path.basename(os.path.normpath(d)), n) for d, n in stores)


def stores_choice_text(stores, cli):
    """세션 첫 화면에 한 번 띄우는 안내. 「예:」 뒤 명령은 글자 그대로 쳐도 돈다(검증 결함 1: 이름만 보여 주고 전체 경로를 요구했다)."""
    first = store_names(stores)[0]
    return ("이슈 추적기: 다른 기록 자리 %d곳에 이슈가 있습니다. %s. 어느 것을 옮길지는 정하지 않았습니다. "
            "옮기려면 터미널에서 이름 하나를 골라 입력합니다. 예: python3 \"%s\" adopt %s · 다시 보기: python3 \"%s\" adopt"
            % (len(stores), _stores_listed(stores), cli, first, cli))


def stores_list_text(stores, cli):
    """adopt 를 이름 없이 부를 때 — 고를 곳 목록(첫 화면 안내는 한 번만 뜨므로 다시 보는 길)."""
    if not stores:
        return "다른 기록 자리에 이슈가 없습니다."
    return ("다른 기록 자리 %d곳: %s. 옮기려면: python3 \"%s\" adopt <이름> (지금 자리에 이슈가 없을 때만 · 원래 파일은 그대로 둡니다)"
            % (len(stores), _stores_listed(stores), cli))


def adopt_source(data_dir, given):
    """adopt 에 준 글 → 옮겨 올 기록 폴더. 이름만 주면(사선 없음) 지금 기록과 같은 자리(plugins/data) 아래에서 먼저 찾는다.
    지금 쓰는 기록 자리는 거절한다."""
    g = str(given or "").strip()
    if not g:
        raise TrackerError("옮겨 올 기록 자리의 이름을 주세요.")
    src = g
    try:
        me = os.path.realpath(str(data_dir))
        if "/" not in g and "\\" not in g and g not in (".", ".."):
            near = os.path.join(os.path.dirname(me), g)
            if os.path.isdir(near) or os.path.realpath(near) == me:   # 지금 자리 이름은 그 폴더가 아직 없어도 자기 자신
                src = near
        same = os.path.realpath(src) == me
    except (OSError, ValueError):
        same = False
    if same:
        raise TrackerError("지금 쓰는 기록 자리입니다(옮겨 올 곳이 아닙니다): %s" % os.path.basename(os.path.normpath(src)))
    return src


def backups_text(paths):
    return ("이슈 추적기: 예전에 읽지 못한 저장 파일이 남아 있습니다(%d개) → %s · 확인한 뒤 지우면 이 알림이 멈춥니다."
            % (len(paths), paths[-1]))


def skipped_text(count, path):
    return ("이슈 추적기: 저장 파일에서 모양이 틀린 이슈 %d개를 건너뛰었습니다(파일에는 그대로 남아 있습니다 → %s)."
            % (count, path))


WELCOME = ("이슈 추적기가 켜졌습니다. 맡기신 일은 Claude 가 알아서 이슈로 만들어(큰 일 밑에 작은 일 · 3단까지) 답 끝에 한 줄로 "
           "알립니다. 아니면 「지워」·「메인으로」·「○○ 밑으로」라고 하시면 됩니다. 보기: /issue-tracker:issues")
# 이미 쓰던 사용자가 0.6.0 을 받은 뒤 첫 사람 세션에 한 번(훅 · auto_told). 새로 설치한 사람은 WELCOME 이 같은 말을 한다.
# 끄는 법은 실제로 도는 길만 적는다: settings.json 의 "env" 값이 훅 · 도구 서버에 닿는다(격리 실측 · README 「설정」).
# README · docs/install.md 에 같은 문장을 그대로 둔다(시험이 대조).
AUTO_NEWS = ('이슈 추적기 0.6.0: 이제 Claude 가 맡긴 일을 알아서 이슈로 만들고 한 줄로 알립니다 · '
             '끄려면 ~/.claude/settings.json 의 "env" 에 "ISSUE_TRACKER_GUIDE": "off" 를 넣습니다')


def _tool_words(tools):
    """규칙 글 속 도구 부르는 꼴: mcp = 도구 서버 · cli = 터미널 명령(Bash)."""
    if tools == "cli":
        return {"new": '`issue-tracker new "<제목>" --name <코드명>`', "parent": "`--parent <번호>`", "no_parent": "--parent 없이",
                "later": "`--later`", "from": "`--from <끝난 이슈 번호>`", "list": "`issue-tracker list`", "by": "`--by user`",
                "cancel": "`issue-tracker set <번호> --status 취소`", "detach": "`issue-tracker set <번호> --detach`",
                "move": "`issue-tracker set <번호> --parent ○○`", "set": "`issue-tracker set`",
                "sort": "`--sub <하위 번호>=close|detach|keep`(뺀 하위는 기본값 · `--subs auto` = 모두 기본값)",
                "direct": "이슈 명령은 Bash 로 직접 부른다", "organize": "`issue-tracker organize`",
                "organize_undo": "`issue-tracker organize --undo`", "ready": "`issue-tracker set <번호> --ready`",
                "until": "`issue-tracker set <번호> --status 보류 --until <그날 YYYY-MM-DD>`",
                "closing": "`issue-tracker organize --closing`"}
    return {"new": "issue_new", "parent": "parent", "no_parent": "parent 없이", "later": "later=true",
            "from": "from=<끝난 이슈 번호>", "list": "issue_list", "by": "by=user", "cancel": "status=취소",
            "detach": "detach=true", "move": "issue_update(parent=○○)", "set": "issue_update",
            "sort": 'subs={"<하위 번호>": "close|detach|keep"}(뺀 하위는 기본값 · subs="auto" = 모두 기본값)',
            "direct": "이슈 도구는 직접 부른다", "organize": "issue_organize", "organize_undo": "issue_organize(undo=true)",
            "ready": "issue_update(ready=true)", "until": "issue_update(status=보류, until=<그날 YYYY-MM-DD>)",
            "closing": "issue_organize(closing=true)"}


def guide_text(status_mode="tell", tools="mcp", env=None):
    """이슈 자동 정리 규칙 전문(사용자가 「이슈로 만들어」라고 하지 않아도 Claude 가 만들고 3단으로 묶는다 · 만든 뒤 한 줄로 알린다).
    싣는 자리는 ISSUE_TRACKER_GUIDE 로 고른다: desc(issue_new 도구 설명) · start(세션 시작) · turn(매 말) · mcp(도구 서버 안내).
    문구의 바탕은 4단계 실험 시제품 v2(골드 44개 흐름 실측)다. 3·6·7번은 그 전 규칙에서 이어 온 것(상태 · 닫을 때 가르기 · 명령)."""
    w = _tool_words(tools)
    status_rule = ("3. 상태는 사용자가 끝났다·그만둔다·보류라고 분명히 말한 이슈만 바꾼다(일부만 말하면 그 일만)."
                   if status_mode != "ask" else
                   "3. 사용자가 어떤 이슈가 끝난 것 같으면 「<번호>를 끝남으로 바꿀까요?」라고 묻고, 예라고 하면 %s 로 바꾼다. "
                   "그만둠·보류도 사용자가 분명히 말한 이슈만 바꾼다." % w["set"])
    env = os.environ if env is None else env           # 닫기 물음을 끄면(ISSUE_TRACKER_CLOSE_ASK · lib/close_ask) 「묻는다」고 말하지 않는다
    asks = str(env.get("ISSUE_TRACKER_CLOSE_ASK", "1")).strip().lower() not in AUTOALLOW_OFF
    status_rule += (" 네 일이 다 끝났는데 사용자가 끝났다고 하지 않았으면 닫지 말고 %s 로 표시만 한다(%s). 사용자가 「○일에 다시 보자」처럼 "
                    "날짜를 정하면 %s(그날 첫 대화에 알린다)."
                    % (w["ready"], "다음 날 첫 대화에서 이슈 추적기가 닫을지 묻는다" if asks else
                       "사용자가 끝난 이슈를 닫자고 할 때 후보가 된다", w["until"]))
    return "\n".join([
        "[이슈 추적기 · 이슈 자동 정리] 사용자가 「이슈 만들어」라고 하지 않아도, 사용자가 맡긴 일은 네가 이슈로 만들고 "
        "메인 → 서브 → 엑스트라(3단)로 묶는다. 만들기 전에 묻지 않는다. 만들면 도구가 돌려준 알림 한 줄을 답 맨 끝에 그대로 붙인다"
        "(여럿이면 「 · 」로 이어 한 줄).",
        "1. 만들지 않을 때를 먼저 본다(하나라도 맞으면 만들지 않는다):",
        " · 인사·현황·목록 묻기 / 질문·설명 요청(「별개인데」가 붙어도 질문이면) / 짧은 답·승인·고르기(「응」「진행해」「1번」「추천대로」). "
        "다만 네가 앞 답에서 제안한, 따로 결과물이 남는 새 일을 사용자가 하자고 하면(「추천대로 진행해」「그걸로 해」) 그 일은 이슈로 만든다",
        " · 지금 이슈 결과물에 대한 지적·고침·다시 하기 / 이미 있는 이슈와 같은 일(그 이슈 이야기로 이어 간다)",
        " · 네가 일하다 스스로 찾은 결함·검토거리·다음 단계. 이슈로 만들지 않고 답에 한 줄로만 적는다(사용자가 고치라고 하면 그때 만든다)",
        " · 일하는 방식·규칙 지시(「앞으로 늘 ~해」). 다만 그 규칙을 파일·설정·시스템에 넣어 달라는 일은 이슈로 만든다 / "
        "사용자가 이슈로 만들지 말라고 함 / 문제를 말했을 뿐 맡기지 않음",
        " · 한 번에 끝나는 작은 일(서버 꺼 줘·파일 지워). 크기는 네가 본다: 결과물이 따로 남나 · 여러 번 오갈 일인가 · 남의 답을 기다리며 "
        "멈추나 · 나중에 다시 찾아볼 일인가 · 사용자가 「일」「작업」「이슈」라 부르나. 둘 이상이면 이슈로 만든다",
        "2. 새 일이면 자리를 정한다(지금 다루는 이슈 = 사용자가 마지막으로 이야기한 이슈):",
        " · 다루는 이슈가 없거나, 지금 이슈와 대상·결과물이 다른 일 → 새 메인(%s)" % w["no_parent"],
        " · 지금 메인 안에서 한 부분을 먼저 · 목록에 더함 · 앞 단계 · 사용자가 「~밑에」로 지정 → 그 메인의 서브(%s). "
        "「나중에」면 %s" % (w["parent"], w["later"]),
        " · 지금 서브를 하다 생긴 일 → 그 서브 밑 엑스트라. 지금 이슈가 엑스트라면 같은 서브 밑 형제 엑스트라. 엑스트라 밑으로는 만들지 않는다",
        " · 부모는 「어디서 봤나」가 아니라 「무엇에 관한 일인가」로 고른다. 끝난 이슈의 후속은 다시 열지 않고 새 메인 + %s" % w["from"],
        " · 한 말에 일이 둘이면 따로 본다. 다른 주제를 이야기하다 돌아와도 새로 만들지 않는다",
        status_rule,
        "4. 되돌리기: 「지워」 → %s · 「메인으로」 → %s · 「○○ 밑으로」 → %s." % (w["cancel"], w["detach"], w["move"]),
        "5. 지금 이슈 목록을 모르면 만들기 전에 %s 로 본다. 사용자가 맡긴 일은 %s 에 %s 를 주어 만든다." % (w["list"], w["new"], w["by"]),
        "6. 열린 하위가 있는 이슈를 끝낼 때는 사용자에게 바로 묻지 않고 하위마다 먼저 가른다: 같이 끝냄 close · 떼어 냄 detach"
        "(맨 위 이슈로 남고 「(부모에서 파생)」이 붙음) · 부모 안 닫음 keep. %s. %s 로 준다. 애매한 것만 닫기 한 번에 한 번 묻는다."
        % (NO_BASELESS_CLOSE, w["sort"]),
        "7. %s. /issue-tracker:… 명령은 사용자가 치는 것이라 Skill 로 부르지 않는다. " % w["direct"] +
        "이슈 일과 상관없는 질문에는 이 규칙을 말하지 않는다.",
        "8. 사용자가 이슈 정리를 청하면(「이슈 정리해 줘」 · 이슈를 지정하거나 메인·서브를 말하지 않아도) 하나씩 묻지 말고 %s 로 이 폴더 "
        "열린 이슈 전체를 보고 정리 안을 한 번에 보인다. 「좋아」 전에는 옮기지 않는다. 「정리 되돌려」 → %s. 끝난 이슈를 닫자고 하면"
        "(「끝난 거 닫아 줘」) %s 로 후보를 받아 한 번에 묻고, 답한 것만 닫는다."
        % (w["organize"], w["organize_undo"], w["closing"]),
    ])


def short_text(tools="mcp"):
    """매 말 넣는 짧은 규칙(UserPromptSubmit) — 전문은 세션 시작·도구 설명에 있다."""
    w = _tool_words(tools)
    return ("[이슈 추적기] 사용자가 맡긴 새 일이면 묻지 않고 이슈로 만들고(메인·서브·엑스트라 3단 · 지금 이슈 밑이면 %s) "
            "알림 한 줄을 답 끝에. 질문·짧은 승인·결과물 고침·네가 찾은 것·규칙 지시·작은 일·이미 있는 일은 만들지 않는다"
            "(네가 제안한 따로 남는 일을 하자는 승인, 규칙을 시스템에 넣어 달라는 일은 이슈)." % w["parent"])


AUTO_RULE = guide_text()
AUTO_SHORT = short_text()


def reminder_text(db, at, proj, status_mode="tell", tools="mcp", full=False):
    """매 말 넣는 글(UserPromptSubmit) = 짧은 규칙 + 이 폴더의 열린 나무. full 이면 규칙 전문(세션 시작·도구 서버 안내에 안 실을 때)."""
    return (guide_text(status_mode, tools) if full else short_text(tools)) + "\n" + open_list_text(db, at, proj)


def pm_folder(start):
    """start 가 PM 작업 방식 플러그인(pmcc-core)의 PM 폴더 안이면 그 뿌리, 아니면 None. 알아보는 규칙은 pmcc-core 와 같다
    (pmcc-core lib/pm_config.find_pm_root): .pmcc/config.json 자리에 무엇이든 있으면 PM 폴더 · 위로 올라가며 찾되
    .git 이 있는 폴더(제품 저장소)에서 멈춘다. 둘 다 「이슈」를 다루므로 PM 폴더에서는 이 추적기가 조용히 있는다."""
    if not start:
        return None
    try:
        d = os.path.abspath(str(start))
    except (TypeError, ValueError):
        return None
    for _ in range(64):
        try:
            if os.path.lexists(os.path.join(d, ".pmcc", "config.json")):
                return d
            if os.path.exists(os.path.join(d, ".git")):
                return None
        except OSError:
            return None
        up = os.path.dirname(d)
        if up == d:
            return None
        d = up
    return None


PM_REFUSAL_TEXT = ("이슈 추적기: 이 폴더는 PMCC 이슈를 씁니다(PM 작업 방식 pmcc-core 의 PM 폴더). 그래서 이 추적기로는 이슈를 "
                   "만들거나 바꾸지 않습니다. 이슈는 PM 방식으로 만드십시오. PM 방식이 승인 창에서 멈췄으면 다른 길(이 추적기의 "
                   "터미널 명령 등)로 돌아가지 말고 사용자에게 승인을 요청하십시오. 이 추적기의 이슈는 PM 폴더가 아닌 폴더에서 다룹니다. "
                   "보기는 여기서도 됩니다(/issue-tracker:issues all).")


def pm_refusal(*starts):
    """starts(CLAUDE_PROJECT_DIR · 작업 폴더 등) 가운데 하나라도 PM 폴더 안이면 만들기·바꾸기를 거절하는 글, 아니면 None.
    팀원 배포 준비 검증 r5: PM 폴더에서 pmcc-core 이슈 만들기가 승인 창에 막히자 모델이 이 추적기로 「A」를 만들었다
    — 이슈가 PMCC 밖으로 새면 이 추적기가 막으려던 「잊힘」을 오히려 만든다. 자리가 둘이면 하나라도 PM 폴더면 거절(막는 쪽)."""
    for s in starts:
        if pm_folder(s):
            return PM_REFUSAL_TEXT
    return None


def desktop(env=None):
    """Claude 데스크톱 앱(Code 화면)이 띄운 세션인가 — Claude Code 가 훅에 주는 진입점(CLAUDE_CODE_ENTRYPOINT)으로 가른다.
    2026-12-01 원님 맥 실측: 앱 Code 화면 세션 4개가 모두 claude-desktop. claude-desktop-3p 는 Claude Code 설치본 글자에서 찾은 같은
    앱의 다른 판 이름(실물 시험 안 함). 앱은 훅의 사람 화면 글(systemMessage)을 「Claude Code 알림」으로 접는다."""
    env = os.environ if env is None else env
    return (env.get("CLAUDE_CODE_ENTRYPOINT") or "").strip() in DESKTOP_ENTRIES


def headless(env=None, mode=_AUTO):
    """다른 프로그램이 띄운 자동 작업(헤드리스)인가. 원님 기준 Q7(2026-12-03): 「다른 프로그램이 띄운 자동 작업(헤드리스)에서는 이슈를
    만들지 않는다(띄운 쪽 장부가 기록)」. 그런 세션에서는 규칙 글을 어디에도 싣지 않고(guide_places 가 빈다) 새 이슈를 만들지 않는다
    (도구 issue_new · 터미널 명령 new · 처음 켤 때 제안 「예」 make_mains 가 HEADLESS_TEXT 로 · 연결 고르기는 HEADLESS_CONNECT_TEXT 로
    거절). 이미 있는 이슈 보기 · 바꾸기는 그대로 둔다.
    가르는 차례:
      ① 진입점(CLAUDE_CODE_ENTRYPOINT)이 비었으면 사람 — Claude Code 는 자기 진입점을 늘 넣으므로 빈 값은 Claude Code 밖(사람이
         터미널에서 친 명령 · 값을 지운 시험)이다. 시험용 예외 ISSUE_TRACKER_TEST_AS_HUMAN=1 도 사람(onboard · follow 와 같은 값).
      ② 띄운 claude 의 명령줄(mode · 기본은 launch_mode 로 직접 읽음): print → 자동 작업 · tty(대화형) → 사람.
      ③ stream(앱 Code 화면과 SDK 프로그램이 같이 쓰는 꼴)이거나 못 읽으면(None · 윈도우 · 셸 아닌 것이 낌) 진입점이 HEADLESS_ENTRIES
         에 있나로 가른다.
    ② 가 ③ 보다 먼저인 까닭(검증 2026-12-09 · a6c17d3 반증): 진입점은 물려받는 값이다. Claude Code 2.1.332 는 값이 이미 있으면 두고
    cli 일 때만 -p 에서 sdk-cli 로 바꾼다(설치본 글자). 그래서 앱 Code 화면(claude-desktop) · VS Code(claude-vscode) · local-agent
    세션 안에서 띄운 claude -p 는 그 값을 물려받아 진입점만으로는 사람으로 보였고(깨짐 A), 자동 작업이 띄운 터미널 · tmux 에서 사람이
    연 대화형 claude 는 sdk-cli 를 물려받아 걸러졌다(깨짐 B). 명령줄의 -p 는 물려받지 않는다.
    못 읽을 때 ③ 으로 기우는 까닭: 실제로 쌓인 피해(0.8.0 뒤 Mindshare 의 claude -p 가 만든 이슈 7건 · 원님 맥 대화 기록 621개 중
    sdk-cli 532)는 진입점만으로 잡히고, 진입점으로 잘못 거르는 길(깨짐 B)은 자동 작업이 띄운 터미널에서 사람이 claude 를 여는 드문 경우뿐이다
    — 사람 쪽으로만 기울면 윈도우에서 Q7 이 통째로 꺼진다.
    진입점 값: 원님 맥 대화 기록 621개는 sdk-cli 532 · cli 77(터미널 · IDE 안 터미널) · claude-desktop 12(앱 Code 화면)뿐이었다. 모르는
    값은 사람으로 본다(놓침보다 헛거름이 더 나쁘다). local-agent 는 다른 기계 목록(onboard.HEADLESS · follow · update_check ·
    window_launch)에는 있지만 Claude Code 2.1.332 가 claude-desktop · claude-desktop-3p 와 한 무리(데스크톱 앱)로 묶는 값이라 사람으로 본다."""
    env = os.environ if env is None else env
    ep = (env.get("CLAUDE_CODE_ENTRYPOINT") or "").strip()
    if not ep or env.get("ISSUE_TRACKER_TEST_AS_HUMAN") == "1":
        return False
    m = launch_mode() if mode is _AUTO else mode
    if m == "print":
        return True
    if m == "tty":
        return False
    return ep in HEADLESS_ENTRIES


def machine_session(env=None, entries=None):
    """이 세션의 말을 사람 말로 세지 않나 — 자동 작업 판정(headless · 띄운 claude 의 명령줄이 먼저)이거나 진입점이 기계 목록(entries ·
    기본 MACHINE_SPEECH_ENTRIES)이면 기계. 「사람이 답했다」(정리 승인 · lib/organize) · 따라가기 신호 · 처음 켤 때 카드 답을 한 함수로
    가른다(검증 2026-12-09 결함 ②: 사람 말 판정이 진입점만 봐서, 앱 Code · VS Code 안에서 띄운 claude -p 의 말이 사람 말로 셌다 —
    claude -p 는 그 진입점을 물려받는다). 두 판정의 합집합이라 어느 쪽보다 넓게 거른다(사람 말을 놓치는 쪽보다 기계 말을 사람 말로 세는
    쪽이 비싸다 · 승인 관문). 시험용 예외 ISSUE_TRACKER_TEST_AS_HUMAN=1 은 둘 다 사람."""
    env = os.environ if env is None else env
    if env.get("ISSUE_TRACKER_TEST_AS_HUMAN") == "1":
        return False
    if (env.get("CLAUDE_CODE_ENTRYPOINT") or "").strip() in (entries or MACHINE_SPEECH_ENTRIES):
        return True
    return headless(env)


def desktop_first_line_text(line):
    """앱에서 첫 화면 한 줄(켜졌습니다 · 잊힘 알림)을 Claude 첫 답 첫머리에 싣게 하는 지시(앱은 사람 화면 글을 접는다).
    사용자 지침이 첫머리(인사말 등)를 정해 두었으면 그 바로 다음 줄. 「맨 앞」이라 적으면 인사말 지침과 같은 자리를 다툰다
    (2026-12-01 원님 손 시험 뒤 · PM 발주)."""
    k = line.count("\n") + 1                       # 새 판 안내가 잊힘 알림과 같이 오면 두 줄(각각 그대로)
    what = "아래 한 줄을 고치지 말고 그대로 한 줄로" if k == 1 else "아래 %d줄을 고치지 말고 그대로 한 줄씩" % k
    return ("[이슈 추적기 · 첫 답 첫머리 한 줄] 이 사용자는 Claude 데스크톱 앱을 씁니다. 앱은 세션 시작 알림을 접어서 보여 줍니다. "
            "당신의 이번 첫 답 첫머리에 " + what + " 보여 주세요. "
            "사용자 지침이 정한 첫머리(인사말 등)가 있으면 그 바로 다음 줄에 보여 주세요. "
            "그다음 줄부터 사용자의 말에 답하세요. 첫 답 뒤로는 이 줄을 다시 꺼내지 마세요.\n" + line)


def guide_places(env=None):
    """규칙 글을 싣는 자리(ISSUE_TRACKER_GUIDE · 기본 desc,start,turn). 다른 프로그램이 띄운 자동 작업(headless)이면 설정과
    상관없이 빈 모음 — 훅의 세션 시작 · 매 말, 도구 서버의 issue_new 도구 설명 · 서버 안내가 모두 이 값 하나를 본다(원님 기준 Q7)."""
    env = os.environ if env is None else env
    if headless(env):
        return set()
    v = env.get("ISSUE_TRACKER_GUIDE")
    if v is None:
        v = "desc,start,turn"     # 자동 정리 규칙 실험 1안(DH): issue_new 도구 설명 + 세션 시작 전문 + 매 말 짧은 규칙. README 「설정」 절
    return {p.strip() for p in v.split(",") if p.strip()}


RULE_PLACES = ("mcp", "desc", "start", "turn")   # 규칙 글을 싣는 자리(off · 모르는 값은 어디에도 안 실음)


def rule_on(places):
    return any(x in places for x in RULE_PLACES)
