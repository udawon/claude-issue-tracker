"""onboard: 처음 켠 폴더에서 이슈가 있을 만한 곳을 찾고, 진짜 고를 것이 있을 때만 **한 번** 묻고, 폴더별로 기억한다.

네 종류(discover 의 mode):
  owned   : 그 폴더를 맡은 체계가 분명함(PM 표시 .pmcc/config.json · PMCC 모양 · Mindshare 훅) → 묻지 않고 연결
  ask     : 이슈를 적어 둔 곳을 찾음(md 이슈 폴더 · 할 일 파일 · GitHub 이슈 흔적) → 카드 한 장으로 한 번 묻기
  propose : 이슈로 나눠 적는 곳은 없고 커밋 이력이 있음 → 이슈로 나눠 적는 방식 + 그 프로젝트에서 뽑은 첫 이슈 후보를
            한 장으로 제안(예 / 고쳐서 / 나중에). 동의 없이 아무것도 안 만든다. 「예」로 만든 이슈는 이 컴퓨터 기록에만 적는다.
            후보는 메인 · 서브 모양으로 보인다(shape · 커밋 묶음 이름이 든 브랜치는 그 묶음 밑 · 2026-12-09) — 「예」면 그 모양 그대로
  silent  : 아무것도 없음 → 묻지 않고 이 컴퓨터 기록으로 시작
찾기는 네트워크 0: 파일·.git/config·git log 만 본다(GitHub 이슈는 연결을 고른 뒤에 처음 읽는다). 노션은 찾지도 권하지도 않는다.
새로 연 세션만: 카드는 세션 시작 까닭(source)이 startup 인 세션에서만 띄우고 답을 받는다. 이어 열기(resume · fork)는
  첫 말이 앞 대화의 물음에 대한 답이기 쉽고(재검증 발견 1), /clear 는 같은 자리라 「다음 세션에 한 번 더」를 쓰면 안 된다(발견 2).
답 받기: 카드가 뜬 뒤 **첫 사람 말** 하나만 본다(기계 글은 세지 않는다). 그 말이 정해 둔 대답 꼴(_reply · TOKEN_MAX 자 이하:
  번호 「1」·「1번」·「1)」·「첫 번째」 · 예 쪽 「넵」·「예 만들어줘」·「좋습니다」 · 나중에 쪽 「나중에요」·「됐어」)이거나
  「고쳐서 …」 꼴이면 이 훅이 받는다(Claude 가 대신 고르지 않게). 답이 아니면(작업 요청 · 목록 밖의 말) 이번
  세션은 카드를 접고 더는 답을 받지 않는다(반증 2회차 B-1: 전에는 카드를 지나친 한참 뒤의 「응」이 후보를 전부 만들었다).
  접힌 카드는 다음에 새로 여는 세션에 한 번 더 보이고, 그때도 답이 없으면 「나중에」로 보고 이 컴퓨터 기록으로 둔다(how=unanswered).
헤드리스(claude -p · SDK)에서는 묻지도 기억하지도 않고, 다른 세션에 떠 있는 카드도 건드리지 않는다.
  다른 도구가 저장소에 띄우는 헤드리스 세션이 질문을 먹지 않게. (시험용 예외: ISSUE_TRACKER_TEST_AS_HUMAN=1)
대화 요약(compact)은 새 세션이 아니다: 다시 찾기 횟수를 안 쓰고, 카드를 새로 띄우거나 다시 보이지도 않는다(반증 2회차 D-1).
git 이 느려 찾기를 다 못 끝내면(한 번 GIT_TIMEOUT · 모두 FIND_BUDGET) 그 찾기의 나머지 git 은 부르지 않고, 「물을 것 없음」으로
  굳히지 않고 다음 세션에 다시 해 본다(how=retry · RETRY_MAX 번까지 · 그다음 세션은 뽑힌 만큼으로 정한다).
  찾은 만큼으로 정할 때 확인하지 못한 것(합쳤는지 못 본 브랜치)은 카드에 싣지 않는다(D-2). 할 일 파일·md 폴더처럼 git 없이
  정해지는 묻는 카드는 git 이 느려도 미루지 않는다(D-3 · GitHub 선택지만 빠질 수 있다).
제안 카드의 후보 글(커밋 제목 · README 줄 · 브랜치 이름)은 비밀값처럼 보이는 것을 가리고 싣는다(hide_secrets).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import stat
import subprocess
import time

import registry
import issues_core as ic          # registry 가 lib 를 경로에 올린다
from connectors import LABELS, md_folder, mindshare_ledger, todo_file

MD_DIRS = ("issues", "docs/issues", ".issues", "tasks", "docs/tasks", "backlog", ".github/issues")
TODO_FILES = ("TODO.md", "todo.md", "TASKS.md", "tasks.md", "BACKLOG.md", "backlog.md")
HEADLESS = {"sdk-cli", "sdk-ts", "sdk-py", "mcp", "claude-code-github-action", "local-agent", "local_agent", "bench"}
PROPOSE_MAX = 5
ASK_MAX = 3
GIT_TIMEOUT = 2.0          # git 한 번
FIND_BUDGET = 4.0          # 찾기 한 번에 git 을 기다리는 시간 모두(세션 시작 훅의 시간 상한은 10초)
RETRY_MAX = 2              # git 이 느려 못 뽑은 찾기를 다음 세션에 다시 해 보는 횟수
EDIT_PREFIX = "고쳐서"      # 카드 답으로 받는 긴 말은 이 꼴 하나(카드에 적힌 꼴)
HIDDEN = "[가림]"
TOKEN_MAX = 15             # 카드 답으로 보는 말의 길이 상한(받는 꼴 가운데 가장 긴 「네, 좋아요! 만들어 주세요」가 15자)
FRESH_SOURCES = ("startup", None)   # 카드를 띄우고 답을 받는 세션 시작 까닭: 새로 연 세션뿐(None = 까닭을 안 주는 판 · 시험)
ISSUE_REF = re.compile(r"(?i)\b(?:fix(?:e[sd])?|close[sd]?|resolve[sd]?|refs?)\s*:?\s+#\d+")
GH_URL = re.compile(r"github\.com[:/]+([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


# ─── 찾기 ──────────────────────────────────────────────────────
def _git(root, *args, probe=None):
    """git 한 번(읽기만). probe(찾기 한 번의 기록 · dict)를 주면 그 찾기 전체에 시간 상한을 둔다: 한 번이라도 시간이 넘으면
    probe["slow"] 를 남기고 그 찾기의 나머지 git 은 부르지 않는다(세션 시작이 git 을 여러 번 기다리지 않게)."""
    timeout = GIT_TIMEOUT
    if probe is not None:
        if probe.get("slow"):
            return None
        left = probe.setdefault("deadline", time.monotonic() + FIND_BUDGET) - time.monotonic()
        if left <= 0:
            probe["slow"] = True
            return None
        timeout = min(timeout, left)
    try:
        r = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        if probe is not None:
            probe["slow"] = True
        return None
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


# ─── 비밀값 가리기 ─────────────────────────────────────────────
# 제안 카드의 후보 글은 커밋 제목 · README 줄 · 브랜치 이름에서 그대로 온다. 그 글은 카드(화면 · 모델)와 연결 기억, 「예」면
# 이슈 제목에 남는다. 그래서 비밀값처럼 보이는 것은 싣기 전에 가린다(재검증 2026-11-30 결함 8). 가리는 쪽으로 기운다:
# 보통 글이 가끔 가려지는 것보다 비밀값이 남는 것이 비싸다.
# 반증 2회차(c.py 표본 48개 중 28개가 샜다)로 넓혔다: 따옴표 열쇠와 공백 든 따옴표 값 · =>·->·전각 쌍점 · 이름에
# password·secret·token 이 든 열쇠 이름 전체(DB_PASSWORD_PROD) · Stripe·ASIA·xapp- · AWS 비밀 키 40자 · 주소 속 토큰 ·
# 슬랙 웹훅 · 주소의 ?key=·token=·X-Amz-Signature= · Bearer·Basic 뒤 값 · pw·pass·passphrase·패스워드·키 · 「비밀번호 hunter2」.
_SECRET_PEM = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|$)")
_SECRET_PREFIXED = re.compile(
    r"(?<![A-Za-z0-9])(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_\-]{16,}"
    r"|xox[abposr]-[A-Za-z0-9\-]{10,}|xapp-[A-Za-z0-9\-]{10,}|sk-[A-Za-z0-9]{20,}|sk-(?:ant|proj)-[A-Za-z0-9_\-]{16,}"
    r"|(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{10,}|(?:AKIA|ASIA)[0-9A-Z]{16}|AIza[0-9A-Za-z_\-]{30,}|npm_[A-Za-z0-9]{30,}"
    r"|eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,})")
_SECRET_WEBHOOK = re.compile(r"(hooks\.slack\.com/services/|discord(?:app)?\.com/api/webhooks/)[^\s\"'<>)」]+")
_SECRET_URL_PASS = re.compile(r"(?<=://)[^/\s:@]+:[^/\s@]+(?=@)")                  # https://사람:비밀번호@곳
_SECRET_URL_USER = re.compile(r"(?<=://)[^/\s:@\[\]]{8,}(?=@)")                       # https://토큰@곳(쌍점 없음)
_SECRET_QUERY = re.compile(r"(?i)([?&;][A-Za-z0-9_.\-]*(?:key|token|secret|signature|sig|password|passwd|pwd|pass|auth"
                           r"|credential|code)[A-Za-z0-9_.\-]*=)([^&\s#\"'<>)」]+)")
_SECRET_AUTH = re.compile(r"(?<![A-Za-z0-9])(Bearer|bearer|BEARER|Basic|BASIC)(\s+)([A-Za-z0-9\-._~+/]{8,}=*)")
_SECRET_KV = re.compile(                         # 열쇠 이름 + 가르는 표 + (값은 앞보기로만 · 값 안의 다른 열쇠도 찾게)
    r"(?:(?<![A-Za-z0-9_\-.])(?P<q>[\"']?)(?P<name>[A-Za-z][A-Za-z0-9_\-.]*)(?P=q)"
    r"|(?P<kname>비밀번호|비번|암호|토큰|패스워드|(?<![가-힣])키))"
    r"\s*(?:=>|->|[:=：])\s*(?=(?P<v>\"(?:[^\"\\\n]|\\.|\"\")*\"?|'(?:[^'\\\n]|\\.|'')*'?|\S+))")
# 값은 빈칸까지 통째로 본다(쉼표·쌍반점·괄호·따옴표가 든 비밀번호 뒷부분이 남던 것 · 재검증 발견 4). 따옴표 값은 '' · \" 를 안에 둔다
_SECRET_KO_BARE = re.compile(r"(?:비밀번호|비번|암호|패스워드|토큰)(?:는|은|이|가|도|를|을|로|으로)?[ \t]+"
                             r"([A-Za-z0-9!@#$%^&*_+=.~\-,;()'\"]{4,})(?![A-Za-z0-9!@#$%^&*_+=.~\-,;()'\"])")   # 「비밀번호 hunter2」
# Basic·Bearer 뒤에 와도 제목으로 보고 살리는 낱말(사전). 사전 밖 낱말은 비밀값일 수 있어 가린다 — 애매하면 가리는 쪽
# (반증 2026-12-01 ①: 낱말 꼴이면 모두 살리던 판은 「Bearer SuperSecretPassword」를 안 가렸고, 「Football」 같은 흔한 비밀번호는
# 낱말 꼴로는 제목과 가를 수 없다). 비밀값으로 쓰이기 쉬운 낱말(password · secret · token · admin 등)은 넣지 않는다.
# 실측(공개 소스에서 떼어 둔 「Advanced·Simple … 낱말」 20종 중 10종이 사전 밖 → 가려짐 · 비밀값 표본 36개 중 남음 0).
_TITLE_WORDS = frozenset("""
authentication authorization authenticate authorize credentials challenge scheme schemes header headers realm
login logout signin signup access security permissions permission roles session sessions cookie cookies oauth
flow flows strategy strategies middleware provider providers protocol protocols handler handlers handling
overview introduction intro tutorial tutorials guide guides guideline guidelines concepts concept principles
fundamentals basics essentials examples example samples sample usage setup installation install configuration
configurations config settings options parameters reference references documentation docs readme changelog faq
notes instructions requirements commands command syntax grammar structure structures layout layouts template
templates pattern patterns features feature functionality functions function operations operation methods method
types type elements element components component controls control widgets widget properties property attributes
behavior behaviour information details summary workflow workflows pipeline pipelines integration implementation
validation verification testing tests test formatting format formats navigation routing routes encoding decoding
interface interfaces services service resource resources infrastructure statistics knowledge understanding
questions skills training version versions edition mode model models styles style styling theme themes colors
colours typography animation animations transitions rendering scripting programming algorithms algorithm
javascript typescript python markdown html css shell customization extensions extension plugins plugin modules
module packages package dependencies deployment monitoring logging debugging errors exceptions input inputs output
outputs forms form tables table buttons button checkbox checkboxes cards charts account accounts profile profiles
dashboard search filtering filters sorting pagination upload download storage database queries query caching
cache networking requests request responses response endpoint endpoints client clients server servers english
math mathematics concurrency threading asynchronous events event messages message objects object classes class
variables variable arithmetic operators expressions statements loops conditions conditionals strings numbers
lists arrays dictionaries collections iterators generators decorators utilities utility helpers helper tools
tooling shortcuts keyboard mouse touch gestures accessibility localization internationalization
translations support troubleshooting maintenance architecture design designs diagrams workspace
project projects application applications library libraries framework frameworks
""".split())
_TITLE_EXTS = frozenset("md txt rst html htm pdf json yaml yml toml py js ts tsx jsx css".split())


def _title_word(v):
    """Basic·Bearer 뒤 값이 제목 낱말이면 True(그대로 둔다). 끝 마침표 하나 · 파일 끝(.md 등) · 붙임표·빗금으로 이은 낱말은 허용하되
    이은 낱말이 모두 사전에 있어야 한다(「Tutorial.md」 · 「configuration/setup」 · 「Examples.」는 둠 · 「Pa-ss-word」는 가림)."""
    v = v[:-1] if v.endswith(".") else v
    m = re.fullmatch(r"(.+?)\.([a-z]{1,5})", v)
    if m and m.group(2) in _TITLE_EXTS:
        v = m.group(1)
    return all(re.fullmatch(r"[A-Za-z]+", w) and w.lower() in _TITLE_WORDS for w in re.split(r"[-/]", v))
_SECRET_AWS40 = re.compile(r"(?<![A-Za-z0-9+/._\-])(?=[A-Za-z0-9+/]*[+/])[A-Za-z0-9+/]{40}(?![A-Za-z0-9+/._\-=])")
_SECRET_LONG = re.compile(r"(?<![A-Za-z0-9])[A-Za-z0-9]{32,}(?![A-Za-z0-9])")      # 붙임표·빗금에서 끊는다(브랜치 이름·경로)
_SECRET_B64 = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{30,}={1,2}")              # 끝이 = 인 base64 덩어리
_NAME_WORDS = ("password", "passwd", "passphrase", "secret", "token", "credential")   # 이름 어디에 들어도 열쇠
_NAME_PARTS = {"pwd", "pw", "pass", "apikey"}                                         # 이름 조각이 이것이면 열쇠
_NAME_SPLIT = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")


def _secret_name(name):
    """열쇠 이름이 비밀값 열쇠인가. password·secret·token 이 어디에 들어도(DB_PASSWORD_PROD · accessToken) · 조각이 pw·pass·pwd ·
    key 가 다른 조각과 붙은 이름(api_key · apiKey · AWS_ACCESS_KEY_ID). key 하나만(「key=value 파서」)은 열쇠로 안 본다."""
    low = name.lower()
    if any(w in low for w in _NAME_WORDS):
        return True
    parts = [p.lower() for p in _NAME_SPLIT.findall(name)]
    return any(p in _NAME_PARTS for p in parts) or ("key" in parts and len(parts) >= 2)


def _random_looking(core):
    if re.fullmatch(r"[0-9a-fA-F]{32,}", core):
        return True
    up, lo, dg = (bool(re.search(rx, core)) for rx in (r"[A-Z]", r"[a-z]", r"[0-9]"))
    if up and lo and dg:
        return True
    return dg and (up or lo) and len(re.findall(r"[0-9]+", core)) >= 6     # 소문자+숫자처럼 글자와 숫자가 자주 바뀌는 덩어리


def _hide_kv(text):
    spans = []
    for m in _SECRET_KV.finditer(text):
        if m.group("kname") or _secret_name(m.group("name")):
            v, s = m.group("v"), m.end()
            if spans and s < spans[-1][1]:
                continue                                       # 앞 값 안에 든 열쇠: 앞 값을 이미 가린다
            q = v[0] if v[:1] in ("'", '"') else ""
            spans.append((s, s + len(v), q + HIDDEN + (q if q and len(v) > 1 and v.endswith(q) else "")))
    for s, e, rep in reversed(spans):
        text = text[:s] + rep + text[e:]
    return text


def _ko_bare(m):
    v = m.group(1)
    if re.search(r"[0-9!@#$%^&*_+=.~\-]", v) or (re.search(r"[a-z]", v) and re.search(r"[A-Z]", v)):
        return m.group(0)[:m.start(1) - m.start(0)] + HIDDEN
    return m.group(0)


def hide_secrets(text):
    """비밀값처럼 보이는 것을 HIDDEN 으로 바꾼다: 개인 키 덩어리 · 알려진 토큰 꼴 · 웹훅 주소 · 주소 속 비밀번호·토큰 · 주소의 비밀
    매개변수 · Bearer·Basic 뒤 값 · 비밀 열쇠 이름 뒤 값(따옴표 값은 통째로) · 「비밀번호 hunter2」 · AWS 비밀 키 40자 · 끝이 = 인
    30자 넘는 base64 · 무작위로 보이는 32자 넘는 덩어리. 붙임표·밑줄·빗금은 덩어리를 끊는다(브랜치 이름 · 경로가 안 가려지게).
    가리는 쪽으로 기운다. 그 밖의 글은 그대로."""
    if not text:
        return text
    text = _SECRET_PEM.sub(HIDDEN, text)
    text = _SECRET_WEBHOOK.sub(lambda m: m.group(1) + HIDDEN, text)
    text = _SECRET_URL_PASS.sub(HIDDEN, text)
    text = _SECRET_URL_USER.sub(lambda m: HIDDEN if re.search(r"[0-9]", m.group(0)) or len(m.group(0)) >= 16
                                else m.group(0), text)
    text = _SECRET_QUERY.sub(lambda m: m.group(1) + HIDDEN, text)
    text = _SECRET_PREFIXED.sub(HIDDEN, text)
    text = _SECRET_AUTH.sub(lambda m: m.group(0) if _title_word(m.group(3))   # 「Basic Authentication」은 제목(발견 5 · 반증 ①)
                            else m.group(1) + m.group(2) + HIDDEN, text)
    text = _hide_kv(text)
    text = _SECRET_KO_BARE.sub(_ko_bare, text)
    text = _SECRET_B64.sub(HIDDEN, text)
    text = _SECRET_AWS40.sub(lambda m: HIDDEN if _random_looking(m.group(0)) else m.group(0), text)
    return _SECRET_LONG.sub(lambda m: HIDDEN if _random_looking(m.group(0)) else m.group(0), text)


def candidate_name(c):
    """제안 후보 → 새 이슈 코드명(ISS-YYMMDD-<이것>). 어디서 왔는지로 짓는다: 브랜치 = 브랜치 이름 낱말 + branch ·
    커밋 묶음 = 묶음 이름 + work · TODO·FIXME = code-todo-cleanup · README 할 일 = 제목의 영어 낱말(없으면 readme-todo) ·
    옛 판이 저장해 둔 후보(어디서 왔는지 모름) = 제목의 영어 낱말(없으면 first-issue). 언제나 맞는 꼴을 돌려준다."""
    src, title = c.get("src"), str(c.get("title") or "")
    words = [w[:20] for w in re.findall(r"[a-z0-9]+", str(c.get("word") or "").lower())][:3]
    if src in ("branch", "group"):
        tail = "branch" if src == "branch" else "work"
        cand = words + [tail] if words and words[0][0].isalpha() else [tail] + words
        got = "-".join(cand)
    elif src == "todo":
        got = "code-todo-cleanup"
    else:
        got = ic.name_from_text(title) or ("readme-todo" if src == "readme" else "first-issue")
    try:
        return ic.normalize_name(got)
    except ic.TrackerError:
        return ic.name_from_text(got) or "first-issue"


def _pm_root(start):
    d = os.path.realpath(start)
    for _ in range(64):
        if os.path.lexists(os.path.join(d, ".pmcc", "config.json")):
            return d
        if os.path.exists(os.path.join(d, ".git")):
            return None
        up = os.path.dirname(d)
        if up == d:
            return None
        d = up
    return None


def _mindshare_ledger(root):
    """그 폴더 Mindshare 훅 줄의 장부 경로(있는 파일만) — 풀기는 connectors/mindshare_ledger.hook_front 한 곳(shlex · 0.8.0).
    옛 판은 --ledger 뒤를 빈칸까지 잘라 따옴표째 찾아 빈칸·한글 경로 폴더를 연결하지 못했다(chk_ms_turn LedgerPath)."""
    return mindshare_ledger.settings_ledger(root)


def owned_of(folder):
    pm = _pm_root(folder)
    if pm:
        return {"kind": "pmcc_files", "cfg": {"root": pm}, "label": "PM 이슈 파일", "evidence": ".pmcc/config.json"}
    root = registry.project_root(folder)
    issues = os.path.join(root, "issues")
    if os.path.isdir(os.path.join(root, "command-center")) and os.path.isdir(issues):
        try:                              # issues/ 가 없거나 못 읽으면 PM 이슈 파일 모양이 아니다(재검증 결함 6: 전에는 여기서 죽었다)
            names = os.listdir(issues)
        except OSError:
            names = []
        if any(n.startswith(("ISS-", "MISC-")) for n in names):
            return {"kind": "pmcc_files", "cfg": {"root": root}, "label": "PM 이슈 파일", "evidence": "command-center + issues"}
    db = _mindshare_ledger(root)
    if db:
        return {"kind": "mindshare_ledger", "cfg": {"db": db}, "label": "Mindshare 장부", "evidence": "Mindshare 훅"}
    return None


def _todo_files(root):
    """폴더 안의 할 일 파일 → [(실제 이름, 경로)]. 이름은 대소문자를 가리지 않고 맞추고, 같은 파일(맥은 대소문자를 안 가려
    TODO.md 와 todo.md 가 같은 파일 · 다른 이름의 링크)은 한 번만 낸다(재검증 결함 3: 같은 파일이 선택지에 두 번 나왔다)."""
    order = {}
    for i, n in enumerate(TODO_FILES):
        order.setdefault(n.lower(), i)
    try:
        names = os.listdir(root)
    except OSError:
        return []
    out, seen = [], set()
    for name in sorted((n for n in names if n.lower() in order), key=lambda n: (order[n.lower()], n)):
        p = os.path.join(root, name)
        try:
            st = os.stat(p)
        except OSError:
            continue
        if not stat.S_ISREG(st.st_mode) or (st.st_dev, st.st_ino) in seen:
            continue
        seen.add((st.st_dev, st.st_ino))
        out.append((name, p))
    return out


def candidates(root, env, probe=None):
    out = []
    for rel in MD_DIRS:
        d = os.path.join(root, rel)
        if os.path.isdir(d):
            n = len(md_folder.files(d))
            if n:
                out.append({"kind": "md_folder", "cfg": {"dir": d}, "label": "이슈 폴더 %s/" % rel,
                            "evidence": "md 파일 %d개" % n, "available": True, "score": 100 + n})
    for name, p in _todo_files(root):
        try:
            with open(p, encoding="utf-8") as fh:
                n = sum(1 for ln in fh.read().split("\n") if todo_file.LINE.match(ln))
        except (OSError, UnicodeDecodeError):
            n = 0
        if n:
            out.append({"kind": "todo_file", "cfg": {"file": p}, "label": "할 일 파일 %s" % name,
                        "evidence": "체크 항목 %d개" % n, "available": True, "score": 50 + n})
    url = (_git(root, "config", "--get", "remote.origin.url", probe=probe) or "").strip() \
        if os.path.exists(os.path.join(root, ".git")) else ""
    m = GH_URL.search(url)
    if m:
        repo = "%s/%s" % (m.group(1), m.group(2))
        log = _git(root, "log", "-200", "--format=%s", probe=probe) or ""
        # ★PR 번호는 세지 않는다 — 팀 저장소 커밋 제목의 #번호는 「Merge pull request #N」·「(PR #N)」·끝의 「(#N)」(PR 합치기)
        #   뿐이었다(2026-11-30 실측: 팀 프론트엔드 저장소 200개 중 이슈 낱말 연결 0). 이슈를 닫는 낱말이 붙은 것만 센다.
        refs = len(ISSUE_REF.findall(log))
        tmpl = os.path.isdir(os.path.join(root, ".github", "ISSUE_TEMPLATE"))
        has_gh = bool(shutil.which("gh", path=env.get("PATH")))
        ev = "커밋 제목에 이슈 연결(fixes #N 꼴) %d개" % refs + (" · 이슈 서식 있음" if tmpl else "")
        out.append({"kind": "github_issues", "cfg": {"repo": repo}, "label": "GitHub 이슈 %s" % repo, "evidence": ev,
                    "available": has_gh and (refs > 0 or tmpl), "score": 30 + refs,
                    "why_not": None if has_gh else "gh 가 없음" if (refs or tmpl) else "이슈를 쓴 흔적 없음"})
    out.sort(key=lambda c: -c["score"])
    return out


def proposal(root, today, probe=None):
    """이슈로 나눠 적지 않던 프로젝트 → 지금 진행 중으로 보이는 일 후보(최대 5 · 비밀값처럼 보이는 글은 가림)."""
    if not os.path.exists(os.path.join(root, ".git")):
        return None
    count = (_git(root, "rev-list", "--count", "--all", probe=probe) or "0").strip()
    if not count.isdigit() or int(count) < 2:
        return None
    cur = (_git(root, "symbolic-ref", "--short", "HEAD", probe=probe) or "").strip()
    default = cur or "main"
    for cand in ("main", "master", "dev", "develop"):
        if _git(root, "rev-parse", "--verify", "-q", cand, probe=probe) is not None:
            default = cand
            break
    items = []
    branches = (_git(root, "for-each-ref", "--sort=-committerdate", "--format=%(refname:short)\t%(committerdate:short)\t%(subject)",
                     "refs/heads", probe=probe) or "").splitlines()
    merged_out = _git(root, "branch", "--format=%(refname:short)", "--merged", default, probe=probe)
    merged = set((merged_out or "").split())
    # 합쳤는지 못 봤으면(시간이 모자람 · git 실패) 브랜치 후보는 싣지 않는다. 다 「아직 합치지 않은 브랜치」로 보여 이미 합친
    # 브랜치까지 틀리게 적히던 것(반증 2회차 D-2). 앞에서 시간이 모자랐으면(기준 브랜치를 못 봄) _git 이 None 을 주므로 여기 걸린다
    if merged_out is None:
        branches = []
    for ln in branches:
        name, when, subj = (ln.split("\t") + ["", ""])[:3]
        if name and name != default and name not in merged:
            items.append({"title": "「%s」 브랜치 마무리" % name, "why": "아직 합치지 않은 브랜치 · 마지막 커밋 %s 「%s」" % (when, subj),
                          "when": when, "src": "branch", "word": name})
    readme = os.path.join(root, "README.md")
    if os.path.isfile(readme):
        try:
            with open(readme, encoding="utf-8") as fh:
                readme_lines = fh.read().split("\n")
            for ln in readme_lines:
                mm = re.match(r"^\s*[-*]\s+\[ \]\s+(.+?)\s*$", ln)
                if mm and sum(1 for i in items if i["why"].startswith("README")) < 2:
                    items.append({"title": mm.group(1), "why": "README 에 체크 안 된 할 일", "when": None, "src": "readme"})
        except (OSError, UnicodeDecodeError):
            pass
    since = (dt.date.fromisoformat(today) - dt.timedelta(days=14)).isoformat()
    log = _git(root, "log", default, "--since=" + since, "--format=%ad\t%s", "--date=short", probe=probe) or ""
    groups = {}
    for ln in log.splitlines():
        when, _, subj = ln.partition("\t")
        mm = re.match(r"^\w+\(([^)]+)\)", subj)
        g = mm.group(1) if mm else None
        if g:
            groups.setdefault(g, []).append((when, subj))
    for g, rows in sorted(groups.items(), key=lambda kv: max(r[0] for r in kv[1]), reverse=True)[:2]:
        items.append({"title": "%s 작업 이어서" % g, "why": "최근 2주 커밋 %d개 · 마지막 %s 「%s」" % (len(rows), rows[0][0], rows[0][1]),
                      "when": rows[0][0], "src": "group", "word": g})
    # ★맥 git grep -E 는 \b 를 모른다(2026-11-30 실측 rc 1 · 0건) → -w 로 낱말 경계
    todo = _git(root, "grep", "-n", "-I", "-w", "-E", "TODO|FIXME", probe=probe) or ""
    spots = [ln for ln in todo.splitlines() if ln.strip()]
    if spots:
        first = spots[0].split(":", 2)
        ex = "%s:%s" % (first[0], first[1]) if len(first) >= 2 else spots[0][:40]
        items.append({"title": "코드에 남은 할 일 표시 정리 (TODO·FIXME %d곳)" % len(spots), "why": "예: %s" % ex, "when": None,
                      "src": "todo"})
    seen, out = set(), []
    for i in items:
        i["title"], i["why"] = hide_secrets(i["title"]), hide_secrets(i["why"])
        if i.get("word"):
            i["word"] = hide_secrets(i["word"])
        i["name"] = candidate_name(i)                 # 코드명은 가린 뒤의 글에서 짓는다(가린 값이 이름으로 새지 않게)
        if i["title"] not in seen:
            seen.add(i["title"])
            out.append(i)
    del out[PROPOSE_MAX:]
    out = shape(out)
    return {"candidates": out, "default_branch": default} if out else None


# 브랜치 이름 · 커밋 묶음 이름에서 묶음을 가를 때 빼는 낱말(일의 종류라서 무엇에 관한 일인지 말해 주지 않는다)
_KIND_WORDS = frozenset("feat feature fix bugfix hotfix chore docs doc test tests refactor build ci wip style perf main master "
                        "dev develop release revert merge update".split())


def _topic(word):
    return [w for w in re.findall(r"[a-z0-9]+", str(word or "").lower()) if w not in _KIND_WORDS]


def shape(cands):
    """제안 후보를 메인 · 서브 모양으로(2026-12-09 「전부 메인으로 만들지 말고 정리 안으로」). 기계가 확실히 아는 묶음 하나만 본다:
    최근 커밋 묶음 이름(feat(checkout) 의 checkout)이 낱말째 든 안 합친 브랜치는 그 묶음의 부분 → 그 묶음 밑 서브(under = 부모 차례).
    부모가 먼저 오게 차례를 바꾼다(번호 = 만드는 순서 · 「고쳐서 2번 빼고」의 번호도 이 차례). 뜻으로만 알 수 있는 묶음은 하지 않는다
    (README 할 일 · TODO 는 늘 메인) — 그건 만든 뒤 정리 제안(lib/organize)이 Claude 에게 맡긴다."""
    groups = [k for k, c in enumerate(cands) if c.get("src") == "group" and _topic(c.get("word"))]
    parent = {}
    for k, c in enumerate(cands):
        if c.get("src") != "branch":
            continue
        toks = set(_topic(c.get("word")))
        for g in groups:
            if all(w in toks for w in _topic(cands[g].get("word"))):
                parent[k] = g
                break
    order = []
    for k, c in enumerate(cands):
        if k in parent:
            continue
        order.append(k)
        order += [j for j in range(len(cands)) if parent.get(j) == k]
    out = []
    for k in order:
        c = dict(cands[k])
        c.pop("under", None)
        if k in parent:
            c["under"] = order.index(parent[k])
        out.append(c)
    return out


def _under(c):
    u = c.get("under") if isinstance(c, dict) else None
    return u if type(u) is int and u >= 0 else None


def discover(folder, env, owned_only=False, today=None):
    today = today or dt.date.today().isoformat()
    root = registry.project_root(folder)
    res = {"folder": root, "name": registry.folder_name(root), "owned": None, "candidates": [], "proposal": None}
    own = owned_of(folder)
    if own:
        res.update(mode="owned", owned=own)
        return res
    if owned_only:
        res["mode"] = "silent"
        return res
    probe = {}
    res["candidates"] = candidates(root, env, probe)
    if any(c["available"] for c in res["candidates"]):
        res["mode"] = "ask"
    else:
        res["proposal"] = proposal(root, today, probe)
        res["mode"] = "propose" if res["proposal"] else "silent"
    res["slow"] = bool(probe.get("slow"))          # git 이 시간 안에 못 끝나 다 못 봄(session_start 가 다음 세션에 다시)
    return res


# ─── 글 ────────────────────────────────────────────────────────
WAY = ("· 이슈 하나 = 한 가지 일입니다. 큰 일(메인 이슈) 아래에 그 일의 부분(서브 이슈)을, 서브를 하다 생긴 일을 "
       "그 아래에 한 단 더 둡니다. 이 추적기 기록은 이 3단까지 적고, 연결한 곳의 이슈는 그곳 단 수 그대로 보입니다.\n"
       "· 이 추적기 기록에 적는 폴더에서는 맡기신 일을 Claude 가 알아서 이슈로 만들고 답 끝에 한 줄로 알립니다. "
       "「이슈로 만들어」라고 하지 않아도 됩니다. 아니면 「지워」·「메인으로」·「○○ 밑으로」라고 하시면 됩니다.\n"
       "· 상태는 진행 · 보류 · 끝남 셋입니다. 보류에는 무엇을 기다리는지(날짜나 다른 이슈)를 함께 적습니다. "
       "그날이 오거나 그 일이 끝나면 다시 날을 셉니다.\n"
       "· 손대지 않은 지 8~14일이면 「잊혀져가는」, 15일부터 「잊혀진」으로 저절로 표시합니다. 이슈를 만들거나, 상태를 "
       "바꾸거나, 그 아래 이슈를 다룬 날이 손댄 날입니다.\n"
       "· 큰 일을 끝낼 때 아래 일이 남아 있으면 Claude 가 먼저 같이 끝냄 · 따로 떼어 냄 · 큰 일을 끝내지 않음으로 가르고, "
       "애매한 것만 한 번 묻습니다. 가른 결과는 한 줄로 알립니다. 떼어 낸 일은 목록에 「(큰 일에서 파생)」처럼 보입니다.")


def options(r):
    avail = [c for c in r["candidates"] if c["available"]][:ASK_MAX]
    opts = [{"kind": c["kind"], "cfg": c["cfg"],
             "label": "%s (%s). %s" % (c["label"], c["evidence"],
                                         "고르시면 그때 GitHub 에서 읽어 옵니다(읽기만)" if c["kind"] == "github_issues"
                                         else "읽기만 합니다"),
             "short": "%s(%s)" % (c["label"], c["evidence"])} for c in avail]
    opts.append({"kind": "plugin_store", "cfg": {}, "label": "이 컴퓨터에만 따로 적기 (이슈 추적기 기록)",
                 "short": "이 컴퓨터에만 따로 적기"})
    opts.append({"kind": "later", "cfg": {}, "label": "나중에 (그동안은 %d번처럼 이 컴퓨터에 적습니다)" % (len(opts)),
                 "short": "나중에"})
    return opts


ANSWER_NOTE = "바로 다음 말로 답해 주세요. 다른 일부터 말씀하시면 이번에는 넘어가고, 다음에 새로 여는 세션에서 한 번 더 여쭙니다."
AGAIN_NOTE = ("지난 세션에 답이 없어 한 번 더 여쭙니다. 바로 다음 말로 답해 주세요. 이번에도 답이 없으면 이 컴퓨터에 적고 "
              "다시 묻지 않습니다.")


HAVE_NOTE = ("이 폴더 이름으로 이 추적기 기록에 이미 적힌 이슈가 있습니다. 다른 곳을 고르시면 그 이슈는 지우지 않고 목록과 잊힘 "
             "알림에 그대로 보이지만, 이 폴더에서는 바꾸거나 끝낼 수 없습니다. 이 추적기에 이어 적으시려면 %d번을 고르세요.")


def _card(mode, items, again=False, have=False, store_no=None):
    """카드 글. items = 묻는 카드는 선택지 글 목록, 제안 카드는 후보(title·why) 목록. again = 다음 세션에 한 번 더 보이는 카드.
    have = 이 폴더 이름으로 이 추적기 기록에 이미 이슈가 있음(이어 연 세션에서 만든 것 등 · 반증 ②) — 묻는 카드는 다른 곳을 고르면
    그 이슈가 어떻게 되는지 알린다(store_no = 「이 컴퓨터에만 따로 적기」 번호)."""
    note = AGAIN_NOTE if again else ANSWER_NOTE
    if mode == "ask":
        lines = ["이슈 추적기: 이 폴더에서 일을 적어 둔 곳을 찾았습니다. 어느 것을 이슈 추적기에 보여 드릴까요? 번호로 답해 주세요."]
        for i, label in enumerate(items, 1):
            lines.append("  %d) %s" % (i, label))
        if have and store_no:
            lines.append(HAVE_NOTE % store_no)
        lines.append(note)
        return "\n".join(lines)
    if mode == "propose":
        lines = ["이슈 추적기: 이 폴더에는 일을 이슈로 나눠 적는 곳이 아직 없습니다. 최근 작업을 보니 지금 하고 계신 일이 "
                 "%d가지로 보입니다." % len(items) + _shape_note(items)]
        lines += _cand_lines(items)
        lines.append("이렇게 적어 두면 잊혀진 일이 저절로 보입니다:")
        lines.append(WAY)
        lines.append("기록은 이 컴퓨터 안에만 둡니다(저장소에 파일을 만들지 않습니다).")
        lines.append("위 %d가지를 이슈로 만들까요? 예 / 고쳐서 (예: 「고쳐서 2번 빼고」) / 나중에" % len(items))
        lines.append(note)
        return "\n".join(lines)
    return ""


def _shape_note(items):
    k = sum(1 for c in items if _under(c) is not None)
    return " %d가지는 다른 일의 부분이라 그 밑에 둡니다." % k if k else ""


def _cand_lines(items):
    """제안 후보 줄: 다른 후보의 부분이면 들여 쓰고 「N번 밑」(번호는 1부터)."""
    out = []
    for i, c in enumerate(items, 1):
        u = _under(c)
        if u is not None and u < i - 1:
            out.append("      %d. %s: %s (%d번 밑)" % (i, c.get("title"), c.get("why"), u + 1))
        else:
            out.append("  %d. %s: %s" % (i, c.get("title"), c.get("why")))
    return out


def _store_no(opts):
    return next((i for i, o in enumerate(opts, 1) if isinstance(o, dict) and o.get("kind") == "plugin_store"), None)


def card_text(r, have=False):
    if r["mode"] == "ask":
        opts = options(r)
        return _card("ask", [o["label"] for o in opts], have=have, store_no=_store_no(opts))
    if r["mode"] == "propose":
        return _card("propose", r["proposal"]["candidates"])
    return ""


def _context(mode, card):
    head = ("[이슈 추적기 · 처음 켠 폴더] 아래 카드는 세션 시작 알림으로 사용자에게 이미 보였습니다. 카드는 사용자의 바로 다음 말 "
            "하나만 답으로 받고, 그 답은 이슈 추적기가 알아서 처리합니다. 당신이 대신 고르지 마세요. 그 말이 답이 아니면 이번 "
            "세션에서는 카드를 접습니다. 그때는 카드를 다시 꺼내지 말고 사용자가 시킨 일을 하세요.")
    if mode == "ask":
        tail = "사용자가 번호로 답하면 이슈 추적기가 알아서 연결합니다."
    else:
        tail = ("사용자가 「예」라고 하면 이슈 추적기가 알아서 만듭니다. 「고쳐서 …」라고 하면 고친 목록대로 issue_new 도구로 "
                "한 건씩 만드세요(「N번 밑」으로 보인 후보는 그 후보 밑에 parent · 나머지는 메인 이슈로 · 이름(name)은 제목을 보고 "
                "영어 낱말로 · 사용자가 말한 대로만).")
    return "%s %s\n\n%s" % (head, tail, card)


def context_text(r, card):
    return _context(r["mode"], card)


def _fold_text(last):
    what = ("두 번 보여도 답이 없어 이 폴더는 이 컴퓨터 기록으로 씁니다. 다시 묻지 않습니다." if last
            else "카드는 이번 세션에서 접었고, 다음에 새로 여는 세션에서 한 번 더 보입니다.")
    return ("[이슈 추적기] 이 말은 연결 카드의 답으로 받지 않았습니다(카드는 바로 다음 말 하나만 답으로 받습니다). %s "
            "사용자가 카드에 답하려던 것이면 아직 연결하지 않았다고 한 줄로 알리세요. 아니면 카드 이야기는 꺼내지 말고 "
            "시킨 일만 하세요." % what)


# ─── 데스크톱 앱: 질문은 Claude 가 첫 답 끝에 · 답은 issue_connect 도구로 ───────────
# 앱은 사람이 첫 말을 보내는 순간 세션을 시작하고(카드가 첫 말과 같은 초에 떠 첫 말이 답으로 먹혔다), 훅의 사람 화면 글을
# 「Claude Code 알림」으로 접는다(2026-12-01 원님 맥 실측). 그래서 앱에서는 카드를 화면에 띄우지 않고 Claude 에게 넘기며,
# 「다음 말 하나가 답」 판정을 하지 않는다. 사람이 답하면 몇 번째 말이든 Claude 가 issue_connect 로 저장한다.
VIA_TOOL, VIA_HOOK = "tool", "hook"


def ask_via(env):
    """이 세션에서 카드 답을 누가 받나: 데스크톱 앱 = 도구(issue_connect) · 그 밖(터미널) = 훅(다음 말 하나)."""
    return VIA_TOOL if ic.desktop(env) else VIA_HOOK


def _short(o):
    return o.get("short") or o.get("label") or ""


def desk_question(mode, items, again=False, have=False, store_no=None):
    """앱에서 Claude 가 첫 답 끝에 붙일 질문(사람이 읽는 쉬운 말). items = 묻는 카드는 선택지(dict) 목록 · 제안 카드는 후보 목록."""
    lines = []
    if mode == "ask":
        cands = [o for o in items if o.get("kind") not in ("plugin_store", "later")]
        if len(cands) == 1:
            lines.append("이 폴더에서 일을 적어 둔 곳을 찾았습니다: %s. 이슈를 거기와 이어서 보여 드릴까요? "
                         "(예 / 아니요, 이 컴퓨터에만 적기 / 나중에)" % _short(cands[0]))
        else:
            lines.append("이 폴더에서 일을 적어 둔 곳을 찾았습니다. 이슈를 어디와 이어서 보여 드릴까요? 번호로 답해 주세요.")
            for i, o in enumerate(items, 1):
                lines.append("  %d) %s" % (i, _short(o)))
        if have and store_no:
            lines.append("이 폴더 이름으로 이미 적힌 이슈가 있습니다. 다른 곳을 고르시면 그 이슈는 지우지 않고 목록에 남지만, "
                         "이 폴더에서는 바꿀 수 없습니다.")
    elif mode == "propose":
        lines.append("이 폴더에는 일을 이슈로 나눠 적는 곳이 아직 없습니다. 최근 작업을 보니 지금 하시는 일이 %d가지로 보입니다."
                     % len(items) + _shape_note(items))
        lines += _cand_lines(items)
        lines.append("이 %d가지를 이 컴퓨터에 이슈로 적어 둘까요? 적어 두면 오래 손대지 않은 일을 알려 드립니다. "
                     "(예 / 고쳐서 (예: 「고쳐서 2번 빼고」) / 나중에)" % len(items))
    if again:
        lines.append("지난번에 답이 없어 한 번 더 여쭙니다. 이번에도 답이 없으면 이 컴퓨터에 적고 다시 묻지 않습니다"
                     "(나중에 /issue-tracker:connect 로 고를 수 있습니다).")
    return "\n".join(lines)


def _desk_map(mode, items):
    if mode == "propose":
        return ("「예」 → choice=\"yes\" · 「나중에」 → choice=\"later\" · 「고쳐서 …」 → 사용자 말대로 고친 목록을 issue_new 로 한 건씩 "
                "만들고(name 포함 · 「N번 밑」으로 보인 후보는 그 후보 밑에 parent · 나머지는 메인) issue_connect(choice=\"edit\") 를 "
                "한 번 부른다.")
    cands = [o for o in items if o.get("kind") not in ("plugin_store", "later")]
    store_no = _store_no(items) or len(items) - 1
    if len(cands) == 1:
        return ("「예」 → choice=\"1\" · 「아니요」나 「이 컴퓨터에만」 → choice=\"%d\" · 「나중에」 → choice=\"later\"." % store_no)
    return ("번호로 답하면 → choice=\"그 번호\" · 「나중에」 → choice=\"later\" · 「예」처럼 번호 없이 답하면 도구를 부르지 말고 "
            "몇 번인지 번호를 다시 물어 주세요(찾은 곳이 여럿이라 「예」로는 고를 수 없습니다).")


def desk_context(mode, items, question):
    """앱에서 Claude 에게 넘기는 지시(질문 + 답을 도구로 저장하는 법 + 폴더를 훑지 말라)."""
    return "\n".join([
        "[이슈 추적기 · 처음 연 폴더 · 데스크톱 앱] 이 사용자는 Claude 데스크톱 앱을 씁니다. 앱은 세션 시작 알림을 접어서 보여 주므로 "
        "아래 질문은 당신이 전합니다.",
        "· 지금 사용자가 한 말에 먼저 답하고, 첫 답 맨 끝에 맨 아래 [붙일 질문] 줄 다음의 글을 한 번만 붙이세요. 머리표 "
        "「[붙일 질문]」이나 그와 비슷한 머리말(「질문」 등)은 옮기지 마세요. 쉬운 말로 조금 다듬어도 되지만 찾은 곳 이름과 번호·선택지는 "
        "그대로 둡니다.",
        "· 사용자가 이 질문에 답하면(몇 번째 말이든) issue_connect 도구를 한 번 부르고, 도구가 돌려준 글을 한 줄로 알리세요. "
        + _desk_map(mode, items),
        "· 사용자가 다른 이야기를 하면 다시 묻지 마세요(답이 없으면 다음에 새로 여는 세션에서 한 번 더 묻습니다). 사용자 대신 고르지 "
        "마세요.",
        "· 이 폴더를 따로 열어 보거나 훑지 마세요. 아래 찾은 곳은 이슈 추적기가 파일 이름과 git 기록으로 찾은 것이고, 질문의 근거는 "
        "이것뿐입니다.",
        "· 답을 받기 전에 만드는 이슈는 이 컴퓨터의 이슈 추적기 기록에 적힙니다(잃는 것 없음).",
        "",
        "[붙일 질문]",
        question,
    ])


def _desk_shown(mode, p, again, have):
    items = (p.get("options") or []) if mode == "ask" else (p.get("candidates") or [])
    q = desk_question(mode, items, again=again, have=have, store_no=_store_no(p.get("options") or []))
    return desk_context(mode, items, q)


# ─── 흐름 ──────────────────────────────────────────────────────
def _headless(env):
    return (env.get("CLAUDE_CODE_ENTRYPOINT") or "") in HEADLESS and env.get("ISSUE_TRACKER_TEST_AS_HUMAN") != "1"


def _show_again(data_dir, root, p, session_id, now, have=False, via=VIA_HOOK):
    """앞 세션에 답 없이 지나간 카드를 이 세션에 한 번 더 보인다(찾기는 다시 안 함 · git 0). 그 사이 맡은 체계가 생겼으면 그쪽에 연결.
    via: 이 세션이 앱이면(tool) 카드를 화면에 안 띄우고 Claude 에게 질문으로 넘긴다 · 터미널이면(hook) 지금처럼 카드."""
    own = owned_of(root)
    if own:
        conn = registry.save_connection(data_dir, root, {"kind": own["kind"], "cfg": own["cfg"], "how": "auto", "at": now})
        return {"system": None, "context": None, "conn": conn, "mode": "owned"}
    pend = {k: v for k, v in p.items() if k != "folded"}
    pend.update(session=session_id, shown=2, at=now, via=via)
    if p["mode"] == "propose":            # 저장해 둔 후보를 다시 가린다(옛 판 9add7ea 가 안 가리고 둔 카드 · 재검증 발견 5)
        pend["candidates"] = [dict(c, title=hide_secrets(str(c.get("title") or "")), why=hide_secrets(str(c.get("why") or "")))
                              for c in p.get("candidates") or [] if isinstance(c, dict)]
    conn = registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "pending", "pending": pend,
                                                     "at": now})
    if via == VIA_TOOL:
        return {"system": None, "context": _desk_shown(p["mode"], pend, True, have), "conn": conn, "mode": p["mode"]}
    items = [o.get("label", "") for o in p.get("options") or []] if p["mode"] == "ask" else pend["candidates"]
    card = _card(p["mode"], items, again=True, have=have, store_no=_store_no(p.get("options") or []))
    return {"system": card, "context": _context(p["mode"], card), "conn": conn, "mode": p["mode"]}


def _same_name_elsewhere(data_dir, root):
    """같은 이름의 다른 폴더가 연결 기억에 있나(그러면 폴더 이름만으로 「이 폴더 이슈」를 가를 수 없다 · 재검증 발견 6)."""
    name, key = registry.folder_name(root), registry.folder_key(root)
    return any(isinstance(c, dict) and c.get("name") == name and k != key
               for k, c in registry.load(data_dir)["folders"].items())


def session_start(data_dir, folder, env, session_id, now=None, tracked=False, source=None):
    """tracked: 이 추적기 기록에 이 폴더 이름의 이슈가 이미 있음(앞 판부터 써 온 폴더). 그런 폴더는 처음 켠 폴더가 아니므로
    묻거나 제안하지 않고 이 추적기 기록으로 둔다(묻고 다른 곳을 고르면 그동안 적어 온 이슈가 안 보이게 된다).
    source: 훅이 받은 세션 시작 까닭(Claude Code 2.1.332: startup · resume · clear · compact · fork). 카드는 새로 연 세션
    (startup · 까닭을 안 주는 판은 None)에서만 띄우고 다시 보인다. 나머지는 카드도 다시 찾기 횟수도 쓰지 않는다:
      resume·fork : 하던 대화를 이어 열면 첫 말은 앞 대화의 물음에 대한 답이기 쉽다(재검증 발견 1 · 실제 설치에서 재현).
                    이어 열기는 세션 번호가 같다(2026-12-01 실측) — 카드를 띄운 그 세션을 이어 열었으면 그 세션의 답 받기를 닫는다
      clear      : 같은 자리의 세션이다. 「다음 세션에 한 번 더」를 여기서 쓰지 않는다(발견 2)
      compact    : 대화 요약은 새 세션이 아니다(반증 2회차 D-1 · 세션 번호가 같아 그 세션의 답 받기는 그대로)
    이어 연 세션은 카드를 못 본 세션이다. 거기서 만든 이슈로 폴더를 「이 추적기를 써 온 폴더」로 굳히지 않는다(반증 2026-12-01 ② · F2):
      연결 기억이 없으면 「처음 만난 것은 이어 연 세션(how=deferred)」과 그때 이미 이슈가 있었는지(tracked)만 적어 두고, 다음 새 세션은
      지금 폴더 이름이 아니라 그 값으로 정한다. 답을 기다리는 카드가 있으면 그 카드의 세션 번호를 비워, 그 뒤 만든 이슈를 「카드를 본
      세션에서 적었다(wrote)」로 세지 않는다(registry.note_written). 다시 찾는 중(retry)도 처음 만났을 때의 값을 이어 쓴다."""
    now = now or time.time()
    root = registry.project_root(folder)
    conn = registry.get_connection(data_dir, root)
    if _headless(env):                    # 묻지도 기억하지도 않고, 다른 세션에 떠 있는 카드도 건드리지 않는다(재검증 결함 2)
        return {"system": None, "context": None, "conn": conn}
    if source not in FRESH_SOURCES:
        if conn is None:
            conn = registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "deferred",
                                                             "tracked": bool(tracked), "at": now})
        elif source in ("resume", "fork") and conn.get("how") == "pending" and (conn.get("pending") or {}).get("session"):
            # 어느 세션을 이어 열든(카드를 띄운 세션 · 예전 다른 세션) 카드의 세션 번호를 비운다: 그 뒤로는 어느 세션에서도 답을 받지
            # 않고 다음 새 세션에 한 번 더 보인다. 그 사이 만든 이슈는 wrote 로 세지 않는다(반증 ②)
            conn = registry.save_connection(data_dir, root, dict(conn, pending=dict(conn["pending"], session=None)))
        return {"system": None, "context": None, "conn": conn}
    have = bool(tracked)                  # 지금 이 폴더 이름으로 이 추적기 기록에 이슈가 있나(카드에 알린다)
    if conn and conn.get("how") == "pending":
        p = conn.get("pending") or {}
        if p.get("session") == session_id:
            return {"system": None, "context": None, "conn": conn}
        shown = p.get("shown", 1)
        by_name = not p.get("wrote_only") and tracked and not _same_name_elsewhere(data_dir, root)
        # 앱 질문(via=tool)은 이 규칙을 안 쓴다: 질문이 첫 답 끝에 붙어, 첫 말이 「이슈로 만들어」면 이슈가 질문보다 먼저 생긴다.
        # 그 이슈로 굳히면 질문을 한 번밖에 못 본다(실제 claude 실측 2026-12-01 5회차). 다음 새 세션에 한 번 더 묻는다(이미 적힌 이슈 줄과 함께)
        if p.get("via") != VIA_TOOL and (p.get("wrote") or by_name):
            # 카드를 본 새 세션이 카드를 지나치고 이 폴더에서 이 추적기로 이슈를 적었음: 다시 묻지 않는다(다른 곳을 고르면 그 이슈를 이
            # 폴더에서 못 바꿈). 적은 표시(wrote · 도구 서버·터미널 명령이 남김 · 이어 연 세션 것은 안 셈)로 본다. 폴더 이름으로 보는 것은
            # 이 수리 전 판이 띄운 카드뿐이다(wrote_only 없음 · 그 판은 적은 표시를 안 남겼을 수 있다)
            conn = registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "tracked", "at": now})
            return {"system": None, "context": None, "conn": conn, "mode": "tracked"}
        if isinstance(shown, int) and shown < 2 and p.get("mode") in ("ask", "propose"):
            return _show_again(data_dir, root, p, session_id, now, have, ask_via(env))    # 다음 세션에 한 번 더(반증 2회차 B-1)
        conn = registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "unanswered",
                                                         "at": now})
        return {"system": None, "context": None, "conn": conn}
    tries = None
    if conn and conn.get("how") == "retry":
        tries = conn["tries"] if isinstance(conn.get("tries"), int) else RETRY_MAX
    if conn and conn.get("how") in ("retry", "deferred"):
        if isinstance(conn.get("tracked"), bool):    # 처음 만났을 때 적어 둔 값(그 뒤 이어 연 세션에서 만든 이슈로 넘겨짚지 않음)
            tracked = conn["tracked"]
    elif conn:
        return {"system": None, "context": None, "conn": conn}
    r = discover(root, env)
    if r["mode"] == "owned":
        conn = registry.save_connection(data_dir, root, {"kind": r["owned"]["kind"], "cfg": r["owned"]["cfg"],
                                                         "how": "auto", "at": now})
        return {"system": None, "context": None, "conn": conn, "mode": "owned"}
    if r.get("slow") and r["mode"] != "ask" and not tracked and (tries or 0) < RETRY_MAX:
        # git 이 느려 다 못 봤다: 「물을 것 없음」으로 굳히지 않고 다음 세션에 다시(재검증 결함 5). 그동안은 이 컴퓨터 기록으로 적는다.
        # 묻는 카드는 git 없이(md 폴더 · 할 일 파일) 정해졌으므로 미루지 않는다(반증 2회차 D-3 · GitHub 선택지만 빠질 수 있다)
        conn = registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "retry",
                                                         "tries": (tries or 0) + 1, "tracked": bool(tracked), "at": now})
        return {"system": None, "context": None, "conn": conn, "mode": "retry"}
    if r["mode"] == "silent" or tracked:
        how = "tracked" if tracked else "default"
        conn = registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": how, "at": now})
        return {"system": None, "context": None, "conn": conn, "mode": "tracked" if tracked else "silent"}
    via = ask_via(env)
    pend = {"session": session_id, "mode": r["mode"], "at": now, "shown": 1, "wrote_only": True, "via": via}
    if r["mode"] == "ask":
        pend["options"] = [{"kind": o["kind"], "cfg": o["cfg"], "label": o["label"], "short": o["short"]} for o in options(r)]
    else:
        pend["candidates"] = r["proposal"]["candidates"]
    conn = registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "pending",
                                                     "pending": pend, "at": now})
    if via == VIA_TOOL:                   # 앱: 화면 카드 없음 · Claude 가 첫 답 끝에 묻고 답은 issue_connect 로
        return {"system": None, "context": _desk_shown(r["mode"], pend, False, have), "conn": conn, "mode": r["mode"]}
    card = card_text(r, have)
    return {"system": card, "context": context_text(r, card), "conn": conn, "mode": r["mode"]}


def ensure_owned(data_dir, folder, now=None):
    """연결 기억이 없는 폴더가 PM·Mindshare 표시를 갖고 있으면 묻지 않고 연결해 둔다(PM 폴더는 플러그인이 조용히
    돌아서 세션 시작 연결이 안 불릴 수 있다. 2026-11-30 훅 직접 시험에서 f4-pm 연결이 비었던 것)."""
    root = registry.project_root(folder)
    if registry.get_connection(data_dir, root):
        return None
    own = owned_of(root)
    if not own:
        return None
    return registry.save_connection(data_dir, root, {"kind": own["kind"], "cfg": own["cfg"], "how": "auto",
                                                     "at": now or time.time()})


def _token(prompt):
    s = re.sub(r"[\s.!~,。]+$", "", (prompt or "").strip())
    s = re.sub(r"(?<=\S)\s*[ㅋㅎ]+$", "", s)                    # 끝의 웃음(넵 ㅎㅎ · 네 ㅋㅋ)은 문장부호처럼 꾸밈으로 본다
    s = re.sub(r"[\s.!~,。]+$", "", s).strip().lower()
    return s if len(s) <= TOKEN_MAX else None


# 카드 답으로 받는 꼴. 규칙 하나: 대답 낱말(예 쪽 · 나중에 쪽 · 번호) 하나나 둘, 그 뒤 짧은 동사 하나, 꾸밈(요 · 문장부호 · ㅋㅎ)
# 까지만 받는다. 목적어나 다른 말이 붙으면(「네 그럼 로그인 화면부터 봐줘」 · 「응 커밋해줘」) 답이 아니다. 「네?」처럼 물음표가
# 붙은 말도 답이 아니다(되묻는 말).
# 카드는 새로 연 세션에서만 답을 받으므로(이어 열기 수리 2026-12-01) 카드가 그 세션의 유일한 물음이다. 그래서 동사만 있는 말
# (「진행해줘」 · 「해줘」)과 한 글자 대답(「어」 · 「ㅇ」)도 카드에 대한 말로 받고, 승낙·알겠다는 말(「좋습니다」 · 「알겠어」 ·
# 「그렇게 해 주세요」)도 받는다(전에는 「괜찮습니다」는 받고 「좋습니다」는 접었다 · 반증 B-다).
# 나중에 쪽은 「나중에 · 다음에 · 이따」 뒤에만 동사가 붙는다. 「아니 해」 · 「됐어 해」처럼 거절 낱말 뒤의 「해」는 「그냥 해」로도
# 읽혀 답이 아니다(반증 B-나).
_GAP = r"[\s,.!~]+"
_YES_WORD = (r"(?:(?:예|네네|네|넵넵|넵|넹|응응|응|웅|ㅇㅇ|ㅇㅋ|ㅇ|어|그래|좋아|오케이|오키|okay|ok|yes|y|콜|알겠어|알았어)요?"
             r"|좋습니다|알겠습니다|알았습니다)")
_YES_VERB = (r"(?:그렇게\s*)?(?:(?:만들어|부탁해|부탁드려|진행해)(?:\s*(?:줘|주세요|요))?|해\s*(?:줘|주세요|요)?"
             r"|(?:진행|만들|부탁)?하자|만들자|진행(?:합시다)?|부탁(?:합니다|드립니다))")
_LATER_NEG = r"(?:(?:됐어|괜찮아|아니오|아니|아뇨|안\s*해|nope|no|n|ㄴㄴ)요?|괜찮습니다|됐습니다)"
_LATER_TIME = r"(?:나중에|다음에|이따가|이따)요?"
_LATER_VERB = r"(?:할게|할께|할래|볼게|해|하자)요?"
_NUM_WORD = r"(?:(?P<d>\d{1,3})\s*번?\)?|(?P<o>첫|두|세)\s*번째|(?P<c>첫|둘|셋)째)(?:으로|로)?(?:이요|요|이에요|입니다)?"
_NUM_VERB = r"(?:%s|(?:할게|할께|할래|갈게|갈래|가자)요?)" % _YES_VERB
_YES_RE = re.compile(r"(?:{w}(?:{g}{w})?(?:{g}{v})?|{v})".format(w=_YES_WORD, v=_YES_VERB, g=_GAP))
_LATER_RE = re.compile(r"(?:{n}(?:{g}{n})?(?:{g}{t}(?:{g}{v})?)?|{t}(?:{g}{v})?)".format(
    n=_LATER_NEG, t=_LATER_TIME, v=_LATER_VERB, g=_GAP))
_NUM_RE = re.compile(r"{n}(?:{g}{v})?".format(n=_NUM_WORD, v=_NUM_VERB, g=_GAP))   # 1 · 1번이요 · 1) · 첫 번째 · 1번으로 해 주세요
_ORDINAL = {"첫": 1, "두": 2, "둘": 2, "세": 3, "셋": 3}


def _reply(prompt):
    """카드 답의 종류: ("num", 번호) · ("yes", None) · ("later", None) · 답이 아니면 None."""
    tok = _token(prompt)
    if tok is None:
        return None
    m = _NUM_RE.fullmatch(tok)
    if m:
        d = m.group("d")
        return ("num", int(d) if d else _ORDINAL[m.group("o") or m.group("c")])
    if _YES_RE.fullmatch(tok):
        return ("yes", None)
    if _LATER_RE.fullmatch(tok):
        return ("later", None)
    return None


def user_prompt(data_dir, folder, env, session_id, prompt, now=None, creator=None, human=True):
    """카드가 뜬 뒤 첫 사람 말만 답으로 본다. human=False(완료 알림 · 예약 깨우기 같은 기계 글)는 세지도 받지도 않는다.
    첫 사람 말이 답이 아니면 이번 세션은 카드를 접는다(folded · 그 뒤 말은 안 받음). 두 번째로 보인 카드였으면 「나중에」로 본다."""
    now = now or time.time()
    root = registry.project_root(folder)
    conn = registry.get_connection(data_dir, root)
    if not conn or conn.get("how") != "pending" or (conn.get("pending") or {}).get("session") != session_id:
        return {"context": None, "created": []}
    p = conn["pending"]
    if not human or p.get("folded") or p.get("via") == VIA_TOOL:   # 앱에서 띄운 질문은 훅이 답을 받지 않는다(도구가 받는다)
        return {"context": None, "created": []}
    ans = _answer(data_dir, root, p, prompt, now, creator)
    if ans:
        return ans
    if isinstance(p.get("shown"), int) and p["shown"] >= 2:
        registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "unanswered", "at": now})
        return {"context": _fold_text(last=True), "created": [], "folded": True}
    registry.save_connection(data_dir, root, dict(conn, pending=dict(p, folded=True)))
    return {"context": _fold_text(last=False), "created": [], "folded": True}


def _answer(data_dir, root, p, prompt, now, creator):
    """카드 답이면 그 처리 결과 · 답이 아니면 None."""
    said_as, n = _reply(prompt) or (None, None)
    if p["mode"] == "ask":
        opts = p.get("options") or []
        pick = None
        if said_as == "num" and 1 <= n <= len(opts):
            pick = opts[n - 1]
        elif said_as == "yes" and opts:
            pick = opts[0]
        elif said_as == "later":
            pick = {"kind": "later", "cfg": {}, "label": "나중에"}
        if not pick:
            return None
        if pick["kind"] == "later":
            registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "declined", "at": now})
            return {"context": "[이슈 추적기] 사용자가 「나중에」를 골랐습니다. 이 폴더는 이슈 추적기 기록으로 씁니다. "
                               "사용자에게 한 줄로만 알리세요.", "created": []}
        kind = pick["kind"]
        registry.save_connection(data_dir, root, {"kind": kind, "cfg": pick["cfg"], "how": "asked", "at": now})
        label = LABELS.get(kind, kind) if kind != "plugin_store" else "이 컴퓨터의 이슈 추적기 기록"
        return {"context": "[이슈 추적기] 사용자가 고른 대로 이 폴더를 「%s」에 연결했습니다. 이 폴더의 이슈는 이제 그곳에서 읽습니다. "
                           "사용자에게 한 줄로만 알리세요." % label, "created": []}
    items = _cand_items(p)
    if said_as == "yes":
        made = creator(data_dir, registry.folder_name(root), items, now) if creator else []   # 만드는 일은 issues_core 하나(훅이 넘김)
        registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "proposed-yes", "at": now})
        return {"context": "[이슈 추적기] 사용자가 「예」라고 해서 카드에 보인 모양 그대로 이슈 %d개를 만들었습니다: %s. "
                           "사용자에게 한 줄로 알리세요." % (len(made), " · ".join(made)), "created": made}
    if said_as == "later":
        registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "declined", "at": now})
        return {"context": "[이슈 추적기] 사용자가 「나중에」라고 해서 아무것도 만들지 않았습니다. 다시 묻지 않습니다. "
                           "사용자에게 한 줄로만 알리세요.", "created": []}
    said = (prompt or "").strip()
    if said.startswith(EDIT_PREFIX) and re.sub(r"[\s.!?~,。]+", "", said[len(EDIT_PREFIX):]):
        # 「고쳐서 …」 꼴만 받는다(재검증 결함 1: 전에는 「고쳐」·「수정」으로 시작하는 평소 작업 요청까지 답으로 먹어 카드가 닫혔다)
        registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "edited", "at": now})
        return {"context": "[이슈 추적기] 사용자가 후보를 고쳐서 만들라고 했습니다. 제안한 후보: %s. 사용자 말대로 고친 목록을 "
                           "issue_new 도구로 한 건씩 만들고(「N번 밑」인 후보는 그 후보 밑에 parent · 나머지는 메인 · 이름(name)은 제목을 "
                           "보고 영어 낱말로), 만든 것을 한 줄로 알리세요."
                           % " / ".join("%d. %s%s" % (i, t, " (%d번 밑)" % (u + 1) if u is not None else "")
                                        for i, (t, _n, u) in enumerate(items, 1)), "created": []}
    return None


def _cand_items(p):
    """제안 카드 후보 → [(제목, 코드명, 부모 차례 또는 None)]. 제목은 한 번 더 가리고(옛 판 카드), 코드명은 저장해 둔 것(없으면 가린
    글에서 다시 짓는다). 부모 차례는 카드에 「N번 밑」으로 보인 그대로(옛 판 카드는 없음 = 메인 · 앞선 후보만 부모가 된다)."""
    out = []
    for c in p.get("candidates") or []:
        if not isinstance(c, dict):
            continue
        c2 = dict(c, title=hide_secrets(str(c.get("title") or "")), word=hide_secrets(str(c.get("word") or "")))
        try:
            nm = ic.normalize_name(c.get("name")) if c.get("name") else candidate_name(c2)
        except ic.TrackerError:
            nm = candidate_name(c2)
        u = _under(c)
        out.append((c2["title"], nm, u if u is not None and u < len(out) else None))
    return out


# ─── 연결 도구(issue_connect) · 명령 /issue-tracker:connect ──────────────────
_LATER_WORDS = ("later", "skip", "no", "n")
_YES_WORDS = ("yes", "y", "ok", "okay")
_EDIT_WORDS = ("edit",)
_HERE_WORDS = ("here", "local", "this", "this-computer", "이 컴퓨터", "이 컴퓨터에만", "이 컴퓨터에", "이 컴퓨터에만 적기")


def _choice(raw):
    """도구에 온 choice → ("num", n) · ("yes",) · ("later",) · ("edit",) · ("here",) · None(모름)."""
    c = re.sub(r"\s+", " ", str(raw or "")).strip()
    low = c.lower()
    if low in _LATER_WORDS:
        return ("later", None)
    if low in _YES_WORDS:
        return ("yes", None)
    if low in _EDIT_WORDS or c.startswith(EDIT_PREFIX):
        return ("edit", None)
    if low in _HERE_WORDS or re.sub(r"[\s.!~]+$", "", c) in _HERE_WORDS:
        return ("here", None)
    r = _reply(c)
    if r:
        return r
    return None


def _now_text(conn):
    if not conn:
        return "아직 정하지 않았습니다(이 컴퓨터의 이슈 추적기 기록에 적는 중)"
    if conn.get("how") == "pending":
        return "아직 정하지 않았습니다(답을 기다리는 중 · 그동안은 이 컴퓨터의 이슈 추적기 기록에 적음)"
    kind = conn.get("kind")
    if kind in (None, "plugin_store"):
        return "이 컴퓨터의 이슈 추적기 기록"
    return LABELS.get(kind, kind)


def _list_text(name, conn, mode, opts, cands, folder):
    head = ["이슈 추적기 · 이 폴더(%s)의 이슈를 어디와 이어서 볼지 고릅니다." % name,
            "지금: " + _now_text(conn) + ("(%s)" % _where(conn, folder) if conn and conn.get("kind") not in (None, "plugin_store")
                                          and conn.get("how") != "pending" else "")]
    if mode == "propose":
        head.append("이 폴더에는 일을 이슈로 나눠 적는 곳이 없습니다. 최근 작업에서 뽑은 이슈 후보입니다:")
        head += _cand_lines(cands)
        head.append("이 후보를 이 컴퓨터에 이슈로 적으려면 /issue-tracker:connect 예 · 적지 않으려면 /issue-tracker:connect 나중에 · "
                    "고쳐서 적으려면 Claude 에게 「고쳐서 2번 빼고」처럼 말합니다.")
        return "\n".join(head)
    if not [o for o in opts if o.get("kind") not in ("plugin_store", "later")]:
        head.append("이 폴더에서 일을 적어 둔 곳(이슈 폴더 · 할 일 파일 · GitHub 이슈)을 찾지 못했습니다.")
    head += ["  %d) %s" % (i, o.get("label") or o.get("short") or o.get("kind")) for i, o in enumerate(opts, 1)]
    head.append("고르려면 /issue-tracker:connect <번호> (예: /issue-tracker:connect 1)")
    return "\n".join(head)


def _where(conn, folder):
    try:
        import connected as CN
        return CN.where_text(conn, folder)
    except Exception:  # noqa: BLE001
        return ""


def _how(conn, folder):
    try:
        import connected as CN
        return CN.how_text(conn, folder)
    except Exception:  # noqa: BLE001
        return ""


def _written_here(data_dir, name):
    """이 추적기 기록에 이 폴더 이름으로 적힌 열린 이슈(다른 곳을 고르면 이 폴더에서는 못 바꾸게 되는 것)."""
    try:
        db = ic.Store(data_dir).load()
    except Exception:  # noqa: BLE001
        return []
    return sorted((it for it in db["issues"].values() if it.get("proj") == name and it["st"] not in ic.CLOSED),
                  key=lambda i: i["n"])


def connect(data_dir, folder, env, choice=None, now=None, make=None):
    """issue_connect 도구와 /issue-tracker:connect 명령의 본체 → (됐나, 사람에게 보일 글).
    choice 없음 = 고를 곳 목록만(아무것도 안 씀). 고를 곳은 답을 기다리는 카드가 있으면 그 카드 그대로, 없으면 지금 다시 찾는다
    (파일 이름과 git 기록만 · 네트워크 0 · 폴더 내용을 훑지 않는다). 연결한 폴더도 다시 고를 수 있다(연결을 바꾸는 길).
    PM 폴더·PM 이슈 파일·Mindshare 가 맡은 폴더는 바꾸지 않는다(그 체계의 약속 그대로). make([(제목, 코드명)]) = 제안 「예」로 만들기."""
    now = now or time.time()
    root = registry.project_root(folder)
    name = registry.folder_name(root)
    own = owned_of(folder) or owned_of(root)
    if own:
        ensure_owned(data_dir, root, now)
        return False, ("이슈 추적기: 이 폴더(%s)는 「%s」가 맡고 있어 연결을 바꾸지 않습니다. 이슈는 그곳 방식으로 적습니다. "
                       "보기는 /issue-tracker:issues 로 됩니다." % (name, own["label"]))
    conn = registry.get_connection(data_dir, root)
    pend = conn.get("pending") if isinstance(conn, dict) and conn.get("how") == "pending" else None
    # 이미 정한 폴더(답 없이 넘어간 것 빼고): 제안은 처음 연결할 때 한 번이라 다시 내지 않고, 「나중에」도 뜻이 없어 뺀다(자기 검토 2026-12-01)
    decided = isinstance(conn, dict) and conn.get("how") not in (None, "pending", "unanswered")
    if isinstance(pend, dict) and pend.get("mode") in ("ask", "propose"):
        mode, opts, cands = pend["mode"], list(pend.get("options") or []), list(pend.get("candidates") or [])
    else:
        r = discover(root, env)
        mode = "propose" if r.get("mode") == "propose" and not decided else "ask"
        opts = [o for o in options(dict(r, candidates=r.get("candidates") or [])) if not (decided and o["kind"] == "later")] \
            if mode == "ask" else []
        cands = ((r.get("proposal") or {}).get("candidates") or []) if mode == "propose" else []
    if mode == "ask" and not opts:
        opts = [{"kind": "plugin_store", "cfg": {}, "label": "이 컴퓨터에만 따로 적기 (이슈 추적기 기록)",
                 "short": "이 컴퓨터에만 따로 적기"}]
    if choice in (None, "") or not str(choice).strip():
        return True, _list_text(name, conn, mode, opts, cands, root)
    got = _choice(choice)
    listing = _list_text(name, conn, mode, opts, cands, root)
    if got is None:
        return False, "이슈 추적기: 고른 값 %r 을 알아듣지 못했습니다. 번호나 예 · 나중에로 주세요.\n%s" % (choice, listing)
    kind, n = got
    base = {"cfg": {}, "at": now, "via": VIA_TOOL}
    if mode == "propose":
        if kind == "yes":
            made = make(_cand_items({"candidates": cands})) if make else []
            registry.save_connection(data_dir, root, dict(base, kind="plugin_store", how="proposed-yes"))
            return True, ("이슈 추적기: 이 폴더(%s)의 이슈 %d개를 이 컴퓨터에 적었습니다: %s. 앞으로 이 폴더의 이슈는 이 컴퓨터의 "
                          "이슈 추적기 기록에 적습니다." % (name, len(made), " · ".join(made)))
        if kind == "later":
            registry.save_connection(data_dir, root, dict(base, kind="plugin_store", how="declined"))
            return True, ("이슈 추적기: 후보는 적지 않았습니다. 이 폴더는 이 컴퓨터의 이슈 추적기 기록에 적고 다시 묻지 않습니다"
                          "(나중에 바꾸려면 /issue-tracker:connect).")
        if kind == "edit":
            registry.save_connection(data_dir, root, dict(base, kind="plugin_store", how="edited"))
            return True, ("이슈 추적기: 고쳐서 적기로 했습니다. 제안한 후보: %s. 사용자 말대로 고친 목록을 issue_new 로 한 건씩 "
                          "만드세요(「N번 밑」인 후보는 그 후보 밑에 parent · 나머지는 메인 · 이름(name)은 제목을 보고 영어 낱말로). "
                          "다시 묻지 않습니다."
                          % " / ".join("%d. %s%s" % (i, c.get("title"), " (%d번 밑)" % (_under(c) + 1) if _under(c) is not None else "")
                                       for i, c in enumerate(cands, 1)))
        return False, "이슈 추적기: 이 질문은 예 · 고쳐서 · 나중에로 답합니다.\n" + listing
    pick = None
    if kind == "num" and 1 <= n <= len(opts):
        pick = opts[n - 1]
    elif kind == "yes":
        real = [o for o in opts if o.get("kind") not in ("plugin_store", "later")]
        if len(real) > 1:                 # 찾은 곳이 여럿이면 「예」는 어느 것도 고른 것이 아니다(반증 V2 · 첫 후보로 굳던 것)
            return False, ("이슈 추적기: 이어 볼 곳이 %d곳이라 「예」로는 고를 수 없습니다. 번호로 골라 주세요"
                           "(아무것도 바꾸지 않았습니다).\n%s" % (len(real), listing))
        pick = opts[0]                    # 찾은 곳이 하나(또는 없음)면 지금처럼 그것
    elif kind == "later":
        pick = {"kind": "later"}
    elif kind == "here":
        pick = next((o for o in opts if o.get("kind") == "plugin_store"), {"kind": "plugin_store", "cfg": {}})
    if pick is None:
        why = "그런 번호가 없습니다" if kind == "num" else "이 질문에는 그 답이 없습니다"
        return False, "이슈 추적기: %s(%s). 아래에서 고르세요.\n%s" % (why, choice, listing)
    if pick.get("kind") == "later":
        registry.save_connection(data_dir, root, dict(base, kind="plugin_store", how="declined"))
        return True, ("이슈 추적기: 알겠습니다. 이 폴더(%s)는 이 컴퓨터의 이슈 추적기 기록에 적고 다시 묻지 않습니다"
                      "(나중에 바꾸려면 /issue-tracker:connect)." % name)
    if pick.get("kind") == "plugin_store":
        registry.save_connection(data_dir, root, dict(base, kind="plugin_store", how="asked"))
        return True, ("이슈 추적기: 이 폴더(%s)의 이슈는 이 컴퓨터의 이슈 추적기 기록에 적습니다. 맡기신 일은 Claude 가 알아서 "
                      "이슈로 만들고 답 끝에 한 줄로 알립니다." % name)
    saved = registry.save_connection(data_dir, root, dict(base, kind=pick["kind"], cfg=pick.get("cfg") or {}, how="asked"))
    label = LABELS.get(pick["kind"], pick["kind"])
    text = ("이슈 추적기: 이 폴더(%s)를 「%s」(%s)와 이었습니다. 이제 이 폴더의 이슈는 그곳에서 읽습니다(읽기만). "
            "이 폴더에서 새 일은 이렇게 적습니다: %s." % (name, label, _where(saved, root), _how(saved, root)))
    mine = _written_here(data_dir, name)
    if mine:
        text += (" 이 폴더 이름으로 이 컴퓨터에 이미 적힌 이슈 %d개(%s)는 지우지 않고 목록과 잊힘 알림에 남지만, 이 폴더에서는 바꿀 수 "
                 "없습니다(끝내기 포함). 그 이슈를 이어 적으려면 /issue-tracker:connect 로 「이 컴퓨터에만 따로 적기」를 고릅니다."
                 % (len(mine), " · ".join(i["code"] for i in mine[:5]) + (" 외" if len(mine) > 5 else "")))
    if pick["kind"] == "github_issues":
        try:
            import connected as CN
            CN.maybe_refresh(data_dir)             # 그 저장소 이슈를 뒤에서 받아 둔다(읽기만 · 기다리지 않음)
        except Exception:  # noqa: BLE001
            pass
    return True, text
