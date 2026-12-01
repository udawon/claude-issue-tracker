"""새 판 알림 — 원님이 내보낸 새 판을 아직 안 받은 사람에게, 새 대화를 열 때 「지금 업데이트할까요? 예 / 아니오 / 나중에」를 묻는다.

원님 요구(2026-12-02): 「클로드 대화창같은 곳에서 "이슈트래커 플러그인이 업데이트 되었습니다. 지금 업데이트 하시겠습니까?" 이런식으로
물어보고 사용자가 예, 아니오, 나중에 알림 이런식으로 대답해서 진행하는 것」. 자동 업데이트가 아니다.

판(내보낸 판): plugin.json 의 version 칸이 정한다. Claude Code 도 이 칸으로 판을 정해 「claude plugin update」·뒤에서 하는 자동 업데이트가
판 번호가 바뀐 때만 새 사본을 받는다(공식 문서 「How Claude Code computes the version」 · 2026-12-02 격리 실측: 판 번호를 안 올린 커밋은
「already at the latest version (0.4.0)」). 그래서 「내보낸다」 = 판 번호를 올려 main 에 올리는 것이고, 커밋마다 묻지 않는다.

이 파일은 훅에 묶지 않는다(훅·도구 서버 둘 다 부른다 · 앞으로 일반 대화용 서버도 부를 수 있게). 표준 라이브러리만 · 파이썬 3.9 호환 ·
맥 전용 명령·셸 문법을 쓰지 않는다(윈도우를 막지 않게 · 하위 프로세스는 목록 인자 · 파이썬은 sys.executable).

네트워크(이 플러그인에서 urllib 을 쓰는 곳은 여기 한 곳 · 시험이 지킴): 새 판 확인 때만, 원본 저장소의 파일 둘
(plugins/issue-tracker/.claude-plugin/plugin.json · CHANGELOG.md)을 읽는다. 하루 한 번 · 세션 시작을 기다리게 하지 않음(뒤에서 받음).
  ① 로그인 없이 공개 주소(raw.githubusercontent.com)로 받는다 — 저장소가 공개일 때의 기본 길
  ② 안 되면(비공개 저장소 404 등) gh 가 있고 로그인돼 있을 때만 gh api 로 한 번 더. 그것도 안 되면 묻지 않고 까닭만 적는다
  끄기: ISSUE_TRACKER_UPDATE_CHECK=0 (확인도 카드도 안 함)

카드(터미널 · IDE 안 터미널): 연결 카드와 같은 약속(README 「처음 켤 때」) — 새로 연 세션에서만 띄우고, 카드 뒤 첫 사람 말 하나만 답으로
받는다(이어 열기·갈래·/clear·대화 요약·헤드리스·담당 세션은 안 띄움). 「예」면 Claude 에게 plugin_update 도구를 부르라고 넘긴다(설치는 도구가).
앱(Code 화면): 사람 화면 글이 접히므로 Claude 가 첫 답 끝에 묻고, 답은 Claude 가 plugin_update 도구로 넘긴다(몇 번째 말이든).
같은 세션에 연결 카드가 뜨면 새 판 카드는 그 세션에 안 띄운다(다음 새 세션 · 기록도 안 남김).
답: 예 = 지금 설치 · 아니오 = 그 판은 다시 묻지 않음(더 새 판이 나오면 다시) · 나중에 = 다음 날 첫 새 대화에서 다시 ·
답이 없거나 다른 말 = 나중에와 같음(하루에 한 번만 묻는다 — 카드를 띄운 순간 「다음 날까지 안 묻기」를 먼저 적는다).

남기는 것(기록 폴더의 update.json · 600): 마지막 확인 시각과 까닭 · 새 판 번호와 바뀐 점 몇 줄 · 아니오 한 판 · 다시 물을 날 ·
답을 기다리는 세션 번호 · 마지막 설치 결과. 프롬프트는 남기지 않는다.
"""
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time

TOOL_NAME = "plugin_update"
STATE = "update.json"
LOCK = "update.lock"
NOTES_FILE = "CHANGELOG.md"
MANIFEST = os.path.join(".claude-plugin", "plugin.json")
CHECK_EVERY = 24 * 3600          # 하루 한 번(PM 원칙 2 · 바로 보려면 /issue-tracker:update)
LOCK_AGE = 120                   # 이보다 오래된 확인 자물쇠는 버린다(받는 쪽이 죽었을 때)
RAW_TIMEOUT = 8                  # 공개 주소 한 번
GH_TIMEOUT = 15                  # gh 한 번
INSTALL_TIMEOUT = 180            # claude plugin … 한 번(Claude Code 의 복제 상한 120초 + 여유)
NOTES_MAX = 3                    # 카드에 보이는 바뀐 점 줄 수
NOTE_LEN = 120
SECTIONS_MAX = 10
OFF_ENV = "ISSUE_TRACKER_UPDATE_CHECK"
OFF = ("0", "false", "off", "no")
FEED_ENV = "ISSUE_TRACKER_UPDATE_FEED"   # 시험·손 시험용: 원격 대신 이 폴더의 plugin.json · CHANGELOG.md 를 읽는다
ASK_VIA_CLAUDE = ("claude-desktop", "claude-desktop-3p")   # 사람 화면 글을 접는 진입점(issues_core.DESKTOP_ENTRIES 와 같음 · 시험이 지킴)
FRESH = ("startup", None)
HEADLESS = ("sdk-cli", "sdk-ts", "sdk-py", "mcp", "claude-code-github-action", "local-agent", "local_agent", "bench")   # onboard.HEADLESS 와 같음(시험)
VIA_TOOL, VIA_HOOK = "tool", "hook"
RAW_BASE = "https://raw.githubusercontent.com"
UA = "claude-issue-tracker-update-check"
GH_URL = re.compile(r"github\.com[:/]+([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
_VER = re.compile(r"^v?(\d+(?:\.\d+){0,3})$")
_SECTION = re.compile(r"^##\s+v?(\d+(?:\.\d+){0,3})\b")
GQL = ("query($o:String!,$n:String!,$a:String!,$b:String!){repository(owner:$o,name:$n){"
       "m:object(expression:$a){... on Blob{text}} c:object(expression:$b){... on Blob{text}}}}")


# ─── 판 번호 ─────────────────────────────────────────────────────
def parse_version(s):
    """「0.4.1」·「v1.2」 → (0, 4, 1) · 꼴이 다르면 None(그런 판은 묻지 않는다)."""
    m = _VER.match(str(s or "").strip())
    if not m:
        return None
    parts = [int(x) for x in m.group(1).split(".")]
    return tuple(parts + [0] * (4 - len(parts)))


def newer(a, b):
    """a 가 b 보다 새 판인가(둘 중 하나라도 꼴이 다르면 False)."""
    pa, pb = parse_version(a), parse_version(b)
    return bool(pa and pb and pa > pb)


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def own_version(root):
    """지금 도는 이 플러그인 사본의 판(plugin.json 의 version · 없거나 꼴이 다르면 None)."""
    m = _read_json(os.path.join(root, MANIFEST)) or {}
    v = m.get("version")
    return str(v) if isinstance(v, str) and parse_version(v) else None


def parse_notes(text):
    """CHANGELOG.md → [(판, [바뀐 점 줄…]), …](새 판부터). 「## 판」 절 아래 「- 」로 시작하는 줄만 읽는다(사람이 쓴 안내만 ·
    커밋 제목을 쓰지 않는다 · PM 원칙 4). 한 절에 NOTES_MAX 줄 · 한 줄 NOTE_LEN 자까지."""
    out, cur = [], None
    for raw in str(text or "").splitlines():
        line = raw.strip()
        m = _SECTION.match(line)
        if m:
            cur = (m.group(1), [])
            out.append(cur)
            continue
        if line.startswith("## "):
            cur = None
            continue
        if cur is not None and line.startswith(("- ", "* ")) and len(cur[1]) < NOTES_MAX:
            body = line[2:].strip()
            if body:
                cur[1].append(body if len(body) <= NOTE_LEN else body[:NOTE_LEN - 1] + "…")
    out = [s for s in out if parse_version(s[0])]
    out.sort(key=lambda s: parse_version(s[0]), reverse=True)
    return [[v, lines] for v, lines in out[:SECTIONS_MAX]]


def notes_for(sections, own, upto):
    """own 보다 새롭고 upto 이하인 판들의 바뀐 점(새 판부터) — 모두 NOTES_MAX 줄까지. 없으면 [](그 줄은 카드에서 뺀다)."""
    po, pu = parse_version(own), parse_version(upto)
    lines = []
    for v, ls in sections or []:
        pv = parse_version(v)
        if not pv or (po and pv <= po) or (pu and pv > pu):
            continue
        for l in ls:
            if len(lines) < NOTES_MAX and isinstance(l, str):
                lines.append(l)
    return lines


# ─── 어디서 설치했나(Claude Code 장터 설치본만) ───────────────────────
def install_info(root):
    """이 사본이 장터 설치본이면 {cfg, marketplace, plugin, scope, project, source, location} · 아니면 None.
    설치본 자리: <설정>/plugins/cache/<장터>/<플러그인>/<판>/ (공식 문서 「Find plugins on disk」). --plugin-dir · 내 맥 폴더 장터는
    원본 폴더에서 그대로 돌아(늘 최신) 묻지 않는다. 설정 폴더 파일은 읽기만 한다(Claude Code 가 관리하는 파일)."""
    try:
        real = os.path.realpath(str(root))
    except (TypeError, ValueError, OSError):
        return None
    plugin_dir = os.path.dirname(real)
    mkt_dir = os.path.dirname(plugin_dir)
    cache = os.path.dirname(mkt_dir)
    plugins = os.path.dirname(cache)
    if os.path.basename(cache) != "cache" or os.path.basename(plugins) != "plugins":
        return None
    mkt, plugin = os.path.basename(mkt_dir), os.path.basename(plugin_dir)
    if not mkt or not plugin:
        return None
    known = (_read_json(os.path.join(plugins, "known_marketplaces.json")) or {}).get(mkt)
    known = known if isinstance(known, dict) else {}
    scope, project = "user", None
    recs = ((_read_json(os.path.join(plugins, "installed_plugins.json")) or {}).get("plugins") or {}).get("%s@%s" % (plugin, mkt))
    for r in recs if isinstance(recs, list) else []:
        try:
            if isinstance(r, dict) and os.path.realpath(str(r.get("installPath"))) == real:
                scope = r.get("scope") if r.get("scope") in ("user", "project", "local") else "user"
                project = r.get("projectPath") if isinstance(r.get("projectPath"), str) else None
                break
        except (TypeError, ValueError, OSError):
            continue
    return {"cfg": os.path.dirname(plugins), "marketplace": mkt, "plugin": plugin, "scope": scope, "project": project,
            "source": known.get("source") if isinstance(known.get("source"), dict) else None,
            "location": known.get("installLocation") if isinstance(known.get("installLocation"), str) else None}


def _github(src):
    """장터·플러그인 출처 칸 → (owner/repo, ref 또는 None) · GitHub 이 아니면 None."""
    if not isinstance(src, dict):
        return None
    ref = src.get("ref") if isinstance(src.get("ref"), str) and src.get("ref") else None
    if src.get("source") == "github" and isinstance(src.get("repo"), str) and src["repo"].count("/") == 1:
        return src["repo"], ref
    url = src.get("url")
    m = GH_URL.search(url) if isinstance(url, str) else None
    return ("%s/%s" % m.groups(), ref) if m else None


def remote_spec(info):
    """새 판을 읽을 곳 {repo, ref, path} · 알 수 없으면 None(그때는 묻지 않는다)."""
    if not info:
        return None
    base = _github(info.get("source"))
    path = "plugins/" + info["plugin"]
    cat = _read_json(os.path.join(info["location"], ".claude-plugin", "marketplace.json")) if info.get("location") else None
    for e in (cat or {}).get("plugins") or []:
        if not isinstance(e, dict) or e.get("name") != info["plugin"]:
            continue
        s = e.get("source")
        if isinstance(s, str):
            root = ((cat.get("metadata") or {}).get("pluginRoot") or "") if not s.startswith("./") else ""
            p = os.path.normpath(os.path.join(root, s)).replace("\\", "/") if s else path
            path = "" if p == "." else p
        elif isinstance(s, dict) and _github(s):
            base = _github(s)
            path = (s.get("path") or "").strip("/") if s.get("source") == "git-subdir" else ""
        break
    if not base:
        return None
    return {"repo": base[0], "ref": base[1] or "HEAD", "path": path.strip("/")}


# ─── 기록 ───────────────────────────────────────────────────────
def state_path(data_dir):
    return os.path.join(data_dir, STATE)


def load(data_dir):
    d = _read_json(state_path(data_dir)) or {}
    return d if d.get("v") == 1 else {"v": 1}


def save(data_dir, st):
    os.makedirs(data_dir, mode=0o700, exist_ok=True)
    p = state_path(data_dir)
    tmp = "%s.%d.tmp" % (p, os.getpid())
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(st, fh, ensure_ascii=False)
    os.replace(tmp, p)


def headless(env):
    """화면 없이 도는 세션(claude -p · SDK 등)이면 True — 묻지도 확인하지도 않는다(연결 카드와 같은 규칙)."""
    return (env.get("CLAUDE_CODE_ENTRYPOINT") or "").strip() in HEADLESS and env.get("ISSUE_TRACKER_TEST_AS_HUMAN") != "1"


def is_off(env):
    return str(env.get(OFF_ENV, "1")).strip().lower() in OFF


def _local_date(now):
    return now.astimezone().date() if isinstance(now, dt.datetime) else dt.date.today()


# ─── 확인(네트워크) ───────────────────────────────────────────────
class Unreachable(Exception):
    """받지 못함 · why = 짧은 낱말(private · login · nogh · net · slow · shape · noversion · other)."""

    def __init__(self, why):
        super().__init__(why)
        self.why = why


def _raw_get(url, timeout=RAW_TIMEOUT):
    import urllib.request
    import urllib.error
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(200000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None                      # 파일 없음(또는 비공개 저장소 — 로그인 없이는 404 · 2026-12-02 실측)
        raise Unreachable("access" if e.code in (401, 403) else "other")
    except Exception as e:  # noqa: BLE001 — 네트워크·인증서·시간 초과: 묻지 않고 까닭만
        raise Unreachable("slow" if "timed out" in str(e).lower() else "net")


def _raw_url(spec, rel):
    from urllib.parse import quote
    path = "/".join(x for x in (spec["path"], rel) if x)
    return "%s/%s/%s/%s" % (RAW_BASE, spec["repo"], quote(spec["ref"], safe=""), quote(path, safe="/"))


def find_gh(env):
    """gh 실행 파일 자리 · 없으면 None. 앱이 띄운 세션은 PATH 가 짧을 수 있어 흔한 자리도 본다."""
    hit = shutil.which("gh", path=env.get("PATH"))
    if hit:
        return hit
    for d in ("/opt/homebrew/bin", "/usr/local/bin", os.path.join(os.path.expanduser("~"), ".local", "bin")):
        for n in ("gh", "gh.exe"):
            p = os.path.join(d, n)
            if os.path.isfile(p) and os.access(p, os.X_OK):
                return p
    return None


def _gh_get(spec, env, run=None):
    gh = find_gh(env)
    if not gh:
        raise Unreachable("nogh")
    o, n = spec["repo"].split("/", 1)
    rel = lambda name: "%s:%s" % (spec["ref"], "/".join(x for x in (spec["path"], name) if x))   # noqa: E731
    argv = [gh, "api", "graphql", "-f", "query=" + GQL, "-f", "o=" + o, "-f", "n=" + n,
            "-f", "a=" + rel(".claude-plugin/plugin.json"), "-f", "b=" + rel(NOTES_FILE)]
    genv = dict(env)
    genv["GH_PROMPT_DISABLED"] = "1"
    try:
        r = (run or subprocess.run)(argv, capture_output=True, text=True, timeout=GH_TIMEOUT, stdin=subprocess.DEVNULL,
                                    env=genv)
    except subprocess.TimeoutExpired:
        raise Unreachable("slow")
    except OSError:
        raise Unreachable("nogh")
    if r.returncode != 0:
        err = (r.stderr or "").lower()
        if r.returncode == 4 or "gh auth login" in err or "401" in err:
            raise Unreachable("login")
        if "could not resolve to a repository" in err or "404" in err or "403" in err:
            raise Unreachable("access")
        raise Unreachable("other")
    try:
        repo = (json.loads(r.stdout).get("data") or {}).get("repository") or {}
    except ValueError:
        raise Unreachable("shape")
    return ((repo.get("m") or {}).get("text"), (repo.get("c") or {}).get("text"))


def fetch(spec, env, raw=None, run=None):
    """→ (판, CHANGELOG 글) · 못 받으면 Unreachable. 공개 주소 먼저(로그인 없음) → 안 되면 gh(로그인돼 있을 때만)."""
    feed = env.get(FEED_ENV)
    if feed:                                     # 시험·손 시험: 이 폴더의 파일이 원격 대신
        man = _read_json(os.path.join(feed, "plugin.json"))
        if man is None:
            raise Unreachable("shape")
        try:
            with open(os.path.join(feed, NOTES_FILE), encoding="utf-8") as fh:
                notes = fh.read()
        except OSError:
            notes = ""
        return man.get("version"), notes
    raw = raw or _raw_get
    try:
        man_text = raw(_raw_url(spec, ".claude-plugin/plugin.json"))
    except Unreachable as e:              # 네트워크·인증서 등: gh 로 한 번 더(gh 는 프록시·열쇠고리를 따로 쓴다)
        first, man_text = e.why, None
    else:
        if man_text is not None:          # 받았으면 그 내용으로 정한다(판 번호가 없거나 모양이 틀려도 gh 로 넘어가지 않는다)
            try:
                notes = raw(_raw_url(spec, NOTES_FILE)) or ""
            except Unreachable:
                notes = ""                # 바뀐 점을 못 받으면 그 줄만 뺀다
            return _manifest_version(man_text), notes
        first = "private"                 # 로그인 없이 404 = 파일이 없거나 비공개 저장소
    try:
        man_text, notes = _gh_get(spec, env, run=run)
    except Unreachable as e:
        raise Unreachable(first if e.why == "nogh" else e.why)
    if man_text is None:
        raise Unreachable(first or "shape")
    return _manifest_version(man_text), notes or ""


def _manifest_version(text):
    try:
        d = json.loads(text)
    except ValueError:
        raise Unreachable("shape")
    v = d.get("version") if isinstance(d, dict) else None
    if not isinstance(v, str) or not parse_version(v):
        raise Unreachable("noversion")
    return v


def check(data_dir, root, env, now=None, raw=None, run=None):
    """지금 확인한다(기다림 · 도구 서버의 「지금 확인」과 뒤에서 받는 쪽이 부른다) → 기록(dict). 실패해도 예외 없이 까닭만 적는다."""
    now_ts = time.time() if now is None else now
    st = load(data_dir)
    spec = remote_spec(install_info(root))
    st["checked"] = now_ts
    if not spec and not env.get(FEED_ENV):
        st["why"] = "notinstalled"
    else:
        try:
            ver, notes = fetch(spec or {"repo": "", "ref": "HEAD", "path": ""}, env, raw=raw, run=run)
            st["remote"] = {"version": ver, "sections": parse_notes(notes)}
            st["why"] = None
        except Unreachable as e:
            st["why"] = e.why
    save(data_dir, st)
    return st


def due(st, now_ts):
    c = st.get("checked")
    return not isinstance(c, (int, float)) or now_ts - c >= CHECK_EVERY or now_ts < c


def spawn_check(data_dir, root, env, now_ts=None):
    """확인할 때가 됐으면 뒤에서 확인을 띄우고 바로 돌아온다(세션 시작을 기다리게 하지 않음 · PM 원칙 2) → 띄웠나."""
    now_ts = time.time() if now_ts is None else now_ts
    if is_off(env) or not due(load(data_dir), now_ts):
        return False
    if not remote_spec(install_info(root)) and not env.get(FEED_ENV):   # 읽을 곳을 모르면 띄우지 않는다(헛도는 프로세스 0)
        return False
    lock = os.path.join(data_dir, LOCK)
    try:
        if now_ts - os.path.getmtime(lock) < LOCK_AGE:
            return False
        os.unlink(lock)
    except OSError:
        pass
    try:
        os.makedirs(data_dir, mode=0o700, exist_ok=True)
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except OSError:
        return False
    kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "close_fds": True}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kw["start_new_session"] = True
    try:
        subprocess.Popen([sys.executable, "-I", "-B", os.path.abspath(__file__), "--check", data_dir, root], env=dict(env), **kw)
    except OSError:
        try:
            os.unlink(lock)
        except OSError:
            pass
        return False
    return True


# ─── 묻기 ───────────────────────────────────────────────────────
def offer(st, own, today):
    """지금 물을 새 판 {version, own, notes} · 물을 것이 없으면 None."""
    rem = st.get("remote") if isinstance(st.get("remote"), dict) else None
    ver = rem.get("version") if rem else None
    if not ver or not newer(ver, own):
        return None
    dec = st.get("declined")
    if dec and parse_version(dec) and not newer(ver, dec):
        return None
    later = st.get("later")
    if isinstance(later, str) and today.isoformat() < later:
        return None
    return {"version": ver, "own": own, "notes": notes_for(rem.get("sections"), own, ver)}


def question(o):
    """사람이 읽는 물음(쉬운 말 · 원님 문안 꼴)."""
    lines = ["이슈 추적기 새 판이 나왔습니다(지금 %s → 새 판 %s)." % (o["own"], o["version"])]
    lines += ["  · " + n for n in o["notes"]]
    lines.append("지금 업데이트할까요? 예 / 아니오 / 나중에")
    return "\n".join(lines)


CARD_NOTE = ("바로 다음 말로 답해 주세요. 「아니오」면 이 판은 다시 묻지 않고, 「나중에」나 다른 말이면 내일 첫 새 대화에서 "
             "다시 여쭙니다.")


def card_text(o):
    return question(o) + "\n" + CARD_NOTE


def card_context(o, card):
    return ("[이슈 추적기 · 새 판 카드] 아래 카드는 세션 시작 알림으로 사용자에게 이미 보였습니다. 카드는 사용자의 바로 다음 말 하나만 "
            "답으로 받고, 그 답은 이슈 추적기가 처리합니다. 당신이 대신 고르거나 %s 도구를 먼저 부르지 마세요. 그 말이 답이 아니면 "
            "카드는 접힙니다. 그때는 카드 이야기를 꺼내지 말고 사용자가 시킨 일을 하세요.\n\n%s" % (TOOL_NAME, card))


def desk_context(o):
    return "\n".join([
        "[이슈 추적기 · 새 판 · 데스크톱 앱] 이 사용자는 Claude 데스크톱 앱을 씁니다. 앱은 세션 시작 알림을 접어서 보여 주므로 "
        "아래 질문은 당신이 전합니다.",
        "· 지금 사용자가 한 말에 먼저 답하고, 첫 답 맨 끝에 맨 아래 [붙일 질문] 줄 다음의 글을 한 번만 붙이세요. 머리표 「[붙일 질문]」은 "
        "옮기지 마세요. 판 번호와 바뀐 점은 고치지 않습니다.",
        "· 사용자가 이 질문에 답하면(몇 번째 말이든) %s 도구를 한 번 부르고, 도구가 돌려준 글을 그대로 알리세요. "
        "「예」 → choice=\"yes\" · 「아니오」 → choice=\"no\" · 「나중에」 → choice=\"later\"." % TOOL_NAME,
        "· 사용자가 다른 이야기를 하면 다시 묻지 마세요(내일 첫 새 대화에서 다시 묻습니다). 사용자 대신 고르지 마세요.",
        "",
        "[붙일 질문]",
        question(o),
    ])


def session_start(data_dir, root, env, session_id, source=None, human=True, now=None, entry=None):
    """세션 시작 → {"system": 사람 화면 카드 또는 None, "context": Claude 에게 넘길 글 또는 None} · 할 것이 없으면 None.
    부르는 쪽(훅)이 PM 폴더·맡은 폴더·담당 세션·연결 카드가 뜬 세션을 먼저 걸러 낸다. 확인 띄우기는 spawn_check 가 따로 한다."""
    now = now or dt.datetime.now(dt.timezone.utc)
    st = load(data_dir)
    pend = st.get("pending") if isinstance(st.get("pending"), dict) else None
    if source not in FRESH:
        if source in ("resume", "fork") and pend and pend.get("session") == session_id:
            st["pending"] = None          # 카드를 띄운 세션을 이어 열면 그 세션의 답 받기를 닫는다(연결 카드와 같은 약속)
            save(data_dir, st)
        return None
    if not human or is_off(env):
        return None
    own = own_version(root)
    if not own or not install_info(root) and not env.get(FEED_ENV):
        return None
    today = _local_date(now)
    o = offer(st, own, today)
    if not o:
        return None
    via = VIA_TOOL if (entry if entry is not None else env.get("CLAUDE_CODE_ENTRYPOINT") or "").strip() in ASK_VIA_CLAUDE else VIA_HOOK
    st["later"] = (today + dt.timedelta(days=1)).isoformat()   # 답이 없어도 하루에 한 번만(먼저 적는다)
    st["pending"] = {"version": o["version"], "session": session_id, "via": via, "at": time.time()}
    save(data_dir, st)
    if via == VIA_TOOL:
        return {"system": None, "context": desk_context(o)}
    card = card_text(o)
    return {"system": card, "context": card_context(o, card)}


# ─── 답(터미널: 훅이 다음 말 하나를 받는다) ─────────────────────────────
_GAP = r"[\s,.!~]+"
_YES_WORD = (r"(?:(?:예|네네|네|넵넵|넵|넹|응응|응|웅|ㅇㅇ|ㅇㅋ|ㅇ|어|그래|좋아|오케이|오키|okay|ok|yes|y|콜|알겠어|알았어)요?"
             r"|좋습니다|알겠습니다|알았습니다)")
_UP = r"(?:업데이트|업뎃|설치|갱신)"
_YES_VERB = (r"(?:(?:지금\s*)?(?:바로\s*)?(?:%s\s*)?(?:해\s*(?:줘|주세요|요)?|할게요?|하자|합시다|해\s*주실래요?|부탁(?:해|해요|합니다|드려요|드립니다)?"
             r"|진행(?:해\s*(?:줘|주세요)?|하자|합시다)?)|받을게요?|깔아\s*(?:줘|주세요)|(?:지금\s*)?%s)" % (_UP, _UP))
_NO = (r"(?:(?:아니|아니요|아니오|아뇨|노|no|nope|n|ㄴㄴ|ㄴ|됐어|괜찮아|싫어)요?|괜찮습니다|됐습니다|안\s*(?:해|할게|할래|받을게|받을래)요?"
       r"|(?:%s\s*)?안\s*(?:해|할게|할래)요?)" % _UP)
_LATER = r"(?:(?:나중에|다음에|이따가|이따|내일)(?:\s*(?:할게|할께|할래|볼게|해|하자|해\s*줘))?요?)"
_YES_RE = re.compile(r"(?:{w}(?:{g}{w})?(?:{g}{v})?|{v})".format(w=_YES_WORD, v=_YES_VERB, g=_GAP))
_NO_RE = re.compile(r"(?:{n}(?:{g}{n})?)".format(n=_NO, g=_GAP))
_LATER_RE = re.compile(r"(?:(?:{n}{g})?{t}(?:{g}{t})?)".format(n=_NO, t=_LATER, g=_GAP))
TOKEN_MAX = 15


def _token(prompt):
    s = re.sub(r"[\s.!~,。]+$", "", (prompt or "").strip())
    s = re.sub(r"(?<=\S)\s*[ㅋㅎ]+$", "", s)
    s = re.sub(r"[\s.!~,。]+$", "", s).strip().lower()
    return s if len(s) <= TOKEN_MAX else None


def reply(prompt):
    """카드 답의 종류: "yes" · "no" · "later" · 답이 아니면 None. 짧은 대답(15자 이하)만 받는다(연결 카드와 같은 규칙)."""
    tok = _token(prompt)
    if not tok:
        return None
    if _LATER_RE.fullmatch(tok):         # 「아니 나중에」는 나중에
        return "later"
    if _NO_RE.fullmatch(tok):
        return "no"
    if _YES_RE.fullmatch(tok):
        return "yes"
    return None


def _decide(st, choice, version, now):
    today = _local_date(now)
    if choice == "no":
        st["declined"] = version
        st["later"] = None
    elif choice == "later":
        st["later"] = (today + dt.timedelta(days=1)).isoformat()
    st["pending"] = None


def answer_text(choice, version):
    if choice == "no":
        return ("이슈 추적기 새 판 %s 은 받지 않고 다시 묻지 않습니다. 더 새 판이 나오면 다시 여쭙니다(지금 받으려면 "
                "/issue-tracker:update)." % version)
    if choice == "later":
        return "이슈 추적기 새 판 %s 은 내일 첫 새 대화에서 다시 여쭙니다." % version
    return ""


def user_prompt(data_dir, session_id, prompt, human=True, now=None):
    """터미널 카드에 대한 답 → {"context": Claude 에게 넘길 글, "folded": bool} · 이 세션 카드가 없으면 None."""
    st = load(data_dir)
    p = st.get("pending") if isinstance(st.get("pending"), dict) else None
    if not p or p.get("session") != session_id or p.get("via") != VIA_HOOK or p.get("folded") or not human:
        return None
    now = now or dt.datetime.now(dt.timezone.utc)
    ver = p.get("version")
    choice = reply(prompt)
    if choice is None:
        p["folded"] = True
        st["pending"] = p
        save(data_dir, st)
        return {"folded": True, "context": (
            "[이슈 추적기] 이 말은 새 판 카드의 답으로 받지 않았습니다(카드는 바로 다음 말 하나만 답으로 받습니다). 카드는 접었고 "
            "내일 첫 새 대화에서 다시 여쭙니다. 사용자가 카드에 답하려던 것이면 아직 업데이트하지 않았다고 한 줄로 알리세요"
            "(지금 받으려면 /issue-tracker:update). 아니면 카드 이야기는 꺼내지 말고 시킨 일만 하세요.")}
    if choice == "yes":
        st["pending"] = None
        save(data_dir, st)
        return {"folded": False, "context": (
            "[이슈 추적기 · 새 판] 사용자가 새 판(%s) 카드에 「예」라고 답했습니다. 지금 %s 도구를 choice=\"yes\" 로 한 번 부르고, "
            "도구가 돌려준 글을 그대로 알리세요. 그 밖의 일은 하지 마세요." % (ver, TOOL_NAME))}
    _decide(st, choice, ver, now)
    save(data_dir, st)
    return {"folded": False, "context": "[이슈 추적기 · 새 판] 사용자가 카드에 「%s」라고 답했습니다. 아래 한 줄을 그대로 알리세요.\n%s"
            % ("아니오" if choice == "no" else "나중에", answer_text(choice, ver))}


# ─── 설치(도구 서버가 부른다 · 사용자가 「예」라고 했을 때만) ─────────────────────
def claude_argv(env, launch=None):
    """이 세션을 띄운 claude 실행 파일 → [프로그램, …] · 못 찾으면 None. 같은 판·같은 설정으로 돌리려고 지금 도는 것을 먼저 쓴다."""
    p = (env.get("CLAUDE_CODE_EXECPATH") or "").strip()
    if p and os.path.isfile(p) and os.access(p, os.X_OK):
        return [p]
    info = launch() if launch else None
    if info:
        exe, words = info.get("exe") or "", info.get("argv") or []
        base = os.path.basename(exe).lower()
        if base.startswith("node"):
            js = next((w for w in words[1:] if os.path.basename(w) in ("cli.js", "cli.mjs") and os.path.isfile(w)), None)
            if js:
                return [exe, js]
        elif exe and os.path.isfile(exe) and os.access(exe, os.X_OK):
            return [exe]
    hit = shutil.which("claude", path=env.get("PATH"))
    return [hit] if hit else None


def _last_json(text):
    for line in reversed(str(text or "").splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                d = json.loads(line)
                if isinstance(d, dict):
                    return d
            except ValueError:
                continue
    return None


def install(info, env, run=None, launch=None):
    """claude plugin marketplace update <장터> → claude plugin update <플러그인>@<장터> (둘 다 --json)
    → {"kind": updated · same · fail, "version": 새 판, "text": 실패 글}.
    장터를 먼저 새로 받아야 한다(2026-12-02 격리 실측: plugin update 만으로는 「already at the latest version」)."""
    argv0 = claude_argv(env, launch)
    manual = ("터미널에서 아래 두 줄을 차례로 입력하면 받을 수 있습니다:\n  claude plugin marketplace update %s\n"
              "  claude plugin update %s@%s" % (info["marketplace"], info["plugin"], info["marketplace"]))
    if not argv0:
        return {"kind": "fail", "version": None, "text": "이슈 추적기: claude 명령을 찾지 못해 새 판을 받지 못했습니다. " + manual}
    cenv = dict(env)
    cenv["DISABLE_AUTOUPDATER"] = "1"        # 플러그인만 받는다(Claude Code 자체는 건드리지 않음 · plugin update 는 이 값과 상관없이 돎 · 실측)
    home_cfg = os.path.join(os.path.expanduser("~"), ".claude")
    if not cenv.get("CLAUDE_CONFIG_DIR") and os.path.realpath(info["cfg"]) != os.path.realpath(home_cfg):
        cenv["CLAUDE_CONFIG_DIR"] = info["cfg"]
    cwd = info.get("project") if info.get("scope") in ("project", "local") and info.get("project") else None
    run = run or subprocess.run
    steps = [["plugin", "marketplace", "update", info["marketplace"], "--json"],
             ["plugin", "update", "%s@%s" % (info["plugin"], info["marketplace"]), "--scope", info.get("scope") or "user", "--json"]]
    last = None
    for args in steps:
        try:
            r = run(argv0 + args, capture_output=True, text=True, timeout=INSTALL_TIMEOUT, stdin=subprocess.DEVNULL, env=cenv,
                    cwd=cwd)
        except subprocess.TimeoutExpired:
            return {"kind": "fail", "version": None, "text": "이슈 추적기: 새 판 받기가 시간 안에 끝나지 않았습니다. " + manual}
        except OSError:
            return {"kind": "fail", "version": None, "text": "이슈 추적기: claude 명령을 실행하지 못했습니다. " + manual}
        last = _last_json(r.stdout) or {}
        if r.returncode != 0 or last.get("outcome") == "failed":
            msg = str(last.get("message") or (r.stderr or "").strip() or "까닭 모름").splitlines()[0][:200]
            where = "장터 목록을 새로 받지 못했습니다" if args[1] == "marketplace" else "새 판을 설치하지 못했습니다"
            return {"kind": "fail", "version": None, "text": "이슈 추적기: %s(%s). %s" % (where, msg, manual)}
    kind = "same" if last.get("updateOutcome") == "up_to_date" else "updated"
    return {"kind": kind, "version": last.get("newVersion") if isinstance(last.get("newVersion"), str) else None, "text": ""}


def done_text(new, env):
    tail = "새 대화를 열면 새 판으로 돕니다."
    if (env.get("CLAUDE_CODE_ENTRYPOINT") or "").strip() not in ASK_VIA_CLAUDE:
        tail += " 지금 대화에서 바로 쓰려면 /reload-plugins 를 입력하세요."
    return "이슈 추적기를 새 판 %s 로 바꿨습니다. %s" % (new, tail)


def status_text(st, own, today):
    o = offer(dict(st, later=None, declined=None), own, today) if own else None
    if o:
        return ("이슈 추적기 새 판 %s 이 있습니다(지금 %s).\n%s\n사용자에게 위 물음을 그대로 묻고, 답에 따라 이 도구를 choice=\"yes\" · "
                "\"no\" · \"later\" 로 한 번 더 부르세요." % (o["version"], own, question(o)))
    if st.get("why") and not (st.get("remote") or {}).get("version"):
        return "이슈 추적기: 새 판을 확인하지 못했습니다(%s). 지금 판은 %s 입니다." % (WHY.get(st["why"], st["why"]), own or "알 수 없음")
    return "이슈 추적기는 지금 판 %s 이 가장 새 판입니다." % (own or "알 수 없음")


WHY = {"private": "저장소를 로그인 없이 읽을 수 없음", "login": "gh 로그인 안 됨", "nogh": "gh 명령 없음", "net": "네트워크 연결 안 됨",
       "slow": "시간 안에 답 없음", "shape": "받은 내용 모양이 다름", "noversion": "원본에 판 번호가 없음", "access": "저장소에 접근 못 함",
       "notinstalled": "장터에서 설치한 사본이 아님(늘 원본 그대로 돎)", "other": "까닭 모름"}


def tool(data_dir, root, env, choice=None, now=None, run=None, launch=None, raw=None):
    """도구 plugin_update → (됐나, 글). choice: 비움 = 지금 확인 · yes = 설치 · no = 이 판 안 묻기 · later = 내일 다시."""
    now = now or dt.datetime.now(dt.timezone.utc)
    choice = str(choice or "").strip().lower()
    choice = {"예": "yes", "네": "yes", "y": "yes", "아니오": "no", "아니요": "no", "n": "no", "나중에": "later"}.get(choice, choice)
    own = own_version(root)
    info = install_info(root)
    if choice in ("", "check"):
        st = check(data_dir, root, env, raw=raw, run=run)
        return True, status_text(st, own, _local_date(now))
    st = load(data_dir)
    ver = ((st.get("remote") or {}).get("version")) or (st.get("pending") or {}).get("version")
    if choice in ("no", "later"):
        if not ver or not newer(ver, own):
            return True, "이슈 추적기: 지금 물어 둔 새 판이 없습니다. 바꾼 것이 없습니다."
        _decide(st, choice, ver, now)
        save(data_dir, st)
        return True, answer_text(choice, ver)
    if choice != "yes":
        return False, "이슈 추적기: choice 는 yes · no · later 가운데 하나이거나 비워 두어야 합니다."
    if not info:
        return False, "이슈 추적기: 이 사본은 장터에서 설치한 것이 아니라(내 맥 폴더에서 그대로 돎) 받을 새 판이 없습니다."
    res = install(info, env, run=run, launch=launch)
    st = load(data_dir)
    st["last_install"] = {"at": time.time(), "kind": res["kind"], "version": res["version"]}
    if res["kind"] == "fail":
        st["later"] = (_local_date(now) + dt.timedelta(days=1)).isoformat()   # 실패하면 내일 다시 묻는다
        save(data_dir, st)
        return False, res["text"]
    st["pending"] = None
    save(data_dir, st)
    if res["kind"] == "same":
        return True, "이슈 추적기는 이미 가장 새 판(%s)입니다. 받을 것이 없습니다." % (res["version"] or own or "")
    return True, done_text(res["version"] or "", env)


TOOL = {
    "name": TOOL_NAME,
    "description": ("이슈 추적기 플러그인의 새 판을 확인하거나 받는다. 사용자가 이슈 추적기의 「새 판이 나왔습니다 … 지금 업데이트할까요?」에 "
                    "답했을 때, 또는 /issue-tracker:update 로 청할 때만 쓴다. 사용자 대신 고르지 않는다. choice 비움 = 지금 확인만(아무것도 "
                    "안 바꿈) · yes = 이 맥의 claude plugin 명령으로 새 판 설치 · no = 그 판은 다시 묻지 않음 · later = 내일 다시 묻기."),
    "inputSchema": {"type": "object", "properties": {
        "choice": {"type": "string", "enum": ["", "yes", "no", "later"],
                   "description": "사용자의 답: yes(예) · no(아니오) · later(나중에) · 비우면 확인만"}}},
}


if __name__ == "__main__" and len(sys.argv) == 4 and sys.argv[1] == "--check":
    try:
        check(sys.argv[2], sys.argv[3], os.environ)
    except Exception:  # noqa: BLE001 — 뒤에서 도는 확인은 무엇이 깨져도 조용히(기록만)
        pass
    finally:
        try:
            os.unlink(os.path.join(sys.argv[2], LOCK))
        except OSError:
            pass
