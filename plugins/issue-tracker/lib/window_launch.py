#!/usr/bin/env python3
"""window_launch — 맥 이슈 창(늘 위에 뜨는 작은 창 · window/issue_window.js)을 켠다. python3.9 호환 · 표준 라이브러리만.

부르는 길 셋:
  ① 세션 시작 훅(hooks/hook.py): 맥 · 사람이 연 세션이면 spawn_auto() 로 이 파일을 따로 떼어 띄우고 곧바로 돌아온다
     (훅은 기다리지 않는다 — 창이 떴는지 보는 일은 떼어 낸 쪽이 한다 · 세션 시작을 늦추지 않음)
  ② 명령 /issue-tracker:window → 도구 issue_window(mcp/server.py) → launch()
  ③ 터미널 issue-tracker window(bin/issue-tracker) → launch()
  떼어 낸 쪽의 명령줄: python3 -I -B window_launch.py --auto --data <기록 자리> --root <폴더>
  ④ PMCC 켜는 대본(창 본체를 한 벌로 쓰는 길): python3 -I -B window_launch.py --root <PMCC 뿌리>
     --tree <PMCC command-center/lib/issue_window_feed.py> --state <PMCC 창 상태 폴더>
     (자료 입구·상태 폴더만 PMCC 것 · --data 는 안 넘김 · 그 상태 폴더 권한은 건드리지 않음)

「떠 있나」: 이 사용자의 프로세스 가운데 issue_window.js 를 돌리는 osascript 가 있으면 떠 있다(list_windows).
  ★다만 창 파일(issue_window.js)과 자료 입구(--tree) 파일이 둘 다 사라진 창은 떠 있는 것으로 세지 않는다(dead_window) —
  판이 올라 옛 설치 폴더가 지워지면 그 창은 「못 읽음」 띠만 띄우고 새 창을 막았다(반증 1차 크리티컬 2). 그런 창에는
  「입구가 있나 스스로 보라」 알림(CHECK_NOTE)만 보내고 새 창을 띄운다. 끄지는 않는다 — 창이 스스로 입구를 보고 닫는다
  (window/issue_window.js · 두 차례 연달아 없으면 닫음 · 알림을 받으면 한 번 보고 닫음). 파일이 하나라도 살아 있는 창은
  건드리지 않는다(PMCC 대본 창 · 다른 설치본 창 · 창 파일만 옮겨진 창).
  창 본체 자리·상태 폴더와 상관없이 보므로 PMCC 켜는 대본(PMCC-issue-window.command)으로 뜬 창도 떠 있는 것으로 본다.
  ps 를 못 돌리면 이 창의 번호 파일(<상태 폴더>/issue_window.pid)로만 본다.
  「떠 있나」와 띄우기는 사용자마다 하나인 잠금 파일(임시 폴더) 안에서 한다 — 두 세션을 거의 같이 열어도 하나만 뜬다.
떠 있으면: 세션 시작(①)은 아무것도 안 한다(초점을 빼앗지 않게) · 명령(②③)은 앞으로 꺼낸다(PMCC 창과 같은 알림 이름).
  ★앞으로 꺼내기 알림에는 대상 폴더를 싣는다(show_targets · 반증 2026-12-10: 대상 없이 나가 떠 있는 모든 창의 접힌 띠가 함께 펴졌다).
  이 폴더(--root)의 창이 떠 있으면 그 창만 · 없으면 떠 있는 창마다 제 폴더 글로(창은 사용자마다 하나라 옛 동작 그대로 꺼낸다) ·
  폴더를 못 읽는 창이 섞이면 대상 없이(옛 동작). 창은 알림 글이 자기 --root 와 같을 때만 반응한다(옛 판 창도 같은 규칙이라 판이 섞여도 됨).
명령(②③)은 그 폴더의 「탭 끔」 표시를 지운다(reopen_here · 2026-12-03 ISS-2026-12-03-tracker-tab-hide · 원님 「해당 프로젝트에서 다시
  윈도우를 열면 탭에 다시 나타날수있는거 아니야?」). 사람이 그 폴더에서 다시 말을 걸면 입력 훅 신호로도 돌아오지만, 명령 글
  (/issue-tracker:window)은 입력 훅에서 기계 글(<command- 머리)로 걸러질 수 있어 이 길을 따로 둔다. 세션 시작(①)과 PMCC 켜는 대본(④ ·
  상태 폴더가 PMCC 것)은 건드리지 않는다.
맥이 아니면 띄우지 않고 안내 한 줄만 돌려준다(오류로 끝내지 않는다).
끄는 스위치 ISSUE_TRACKER_WINDOW=0 · false · off · no 는 ①(저절로 띄우기)만 끈다. 명령(②③)은 사람이 청한 것이라 띄운다.
남기는 것: <기록 자리>/window/(권한 700) 안에 창 상태(번호 · 크기·자리 · 고른 보기 · 고정 탭 · 기록 파일 issue_window.log ·
  치우기 기록 issue_window_moves.jsonl — 창이 쓴다 · 아래 「치우기 횟수」).
치우기 횟수(2026-12-10 ISS-2026-12-10-tracker-window-float-dock-icon · 원님 DEC-20261210-287 가장자리 띠): 창이 치워지거나
  다시 불릴 때마다 시각·종류·방식만 한 줄(파일 600 · 64KB 넘으면 새 쪽 절반 · 창 제목·이슈 내용은 안 남김). moves_by_day 가
  날마다 센다 — 「Dock 으로 최소화」와 「띠로 접기」는 같은 「치우기」. 터미널 issue-tracker window --count [--days N].
최소화 칸 그림 window/issue_window_icon.png 는 issue_window_icon.svg(아이콘 시안 C · 그림자 필터 뺌)를 맥 기본 도구로 만든 것:
  sips -s format png -z 512 512 issue_window_icon.svg --out issue_window_icon.png (SVG 주석 안에는 붙임표 두 개를 쓰지 않는다)
프로그램을 끄지 않는다(남의 프로그램을 죽일 일이 없게) · 포트를 쓰지 않는다.

시험용 환경 변수(보통은 없음):
  TRACKER_WINDOW_TRAP=<파일>        창·창 켜기 프로그램을 띄우지 않고 이 파일에 한 줄 적는다(시험 도우미 checks/support.py 가
                                    모든 하위 프로세스에 넣는다 · 그 줄이 생긴 시험은 실패로 돌린다 · 반증 1차 크리티컬 1)
  ISSUE_TRACKER_WINDOW_DRY=<파일>   띄우는 대신 띄울 명령을 한 줄씩 적는다(kind = auto: 훅이 떼어 낼 명령 · window: 창 명령)
  ISSUE_TRACKER_TEST_PLATFORM=<이름>  맥인지 가를 때 이 이름을 쓴다(맥이 아닌 컴퓨터의 안내를 맥에서 시험하려고)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN_ROOT = os.path.dirname(HERE)
for _p in (HERE, os.path.join(HERE, "connect")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

JS = os.path.join(PLUGIN_ROOT, "window", "issue_window.js")
HTML = os.path.join(PLUGIN_ROOT, "window", "issue_window.html")
FEED = os.path.join(HERE, "connect", "feed.py")
OSASCRIPT = "/usr/bin/osascript"
PS = "/bin/ps"
STATE_NAME = "window"
PID_NAME = "issue_window.pid"
LOG_NAME = "issue_window.log"
LOG_MAX = 512 * 1024
SHOW_NOTE = "kr.pmcc.issue-window.show"      # PMCC 켜는 대본과 같은 이름 — 어느 쪽이 띄운 창이든 앞으로 꺼낸다
CHECK_NOTE = "kr.pmcc.issue-window.check-gone"   # 「자료 입구 파일이 있나 스스로 보고, 없으면 닫아라」(이 플러그인 창만 듣는다)
OFF = ("0", "false", "off", "no")
ON = ("1", "true", "on", "yes")
HEADLESS = {"sdk-cli", "sdk-ts", "sdk-py", "mcp", "claude-code-github-action", "local-agent", "local_agent", "bench"}
SAME_SESSION = ("compact", "clear")           # 같은 세션이 이어지는 것 — 사람이 닫은 창을 다시 띄우지 않는다
WINDOW_FILE = "issue_window.js"
TRAP_ENV = "TRACKER_WINDOW_TRAP"

TEXT_NOT_MAC = "이슈 창은 맥에서만 뜹니다. 이 컴퓨터에서는 /issue-tracker:issues 로 이슈를 봅니다."
TEXT_UP = "이슈 창이 이미 떠 있습니다."
TEXT_FRONT = "이슈 창이 이미 떠 있습니다. 앞으로 꺼냈습니다."
TEXT_OPENED = "이슈 창을 띄웠습니다. 끄려면 창의 빨간 닫기 단추를 누릅니다."


def platform_of(env=None):
    env = os.environ if env is None else env
    return (env.get("ISSUE_TRACKER_TEST_PLATFORM") or "").strip() or sys.platform


def _flag(env, name):
    return str(env.get(name, "")).strip().lower()


def auto_skip(payload, env=None, platform=None):
    """세션 시작 때 창을 저절로 띄우지 않을 까닭 · 빈 글이면 띄운다. 맥이 아닌 것은 맨 마지막에 본다
    (그래야 「not-mac」이 나왔을 때 사람이 연 세션이라 안내 한 줄을 보여도 된다는 뜻이 된다)."""
    env = os.environ if env is None else env
    payload = payload if isinstance(payload, dict) else {}
    sw = _flag(env, "ISSUE_TRACKER_WINDOW")
    if sw in OFF:
        return "off"
    if (env.get("ISSUE_TRACKER_DATA") or "").strip() and sw not in ON:
        return "test-data"                    # 시험이 기록 자리를 따로 줄 때 — 시험이 진짜 창을 띄우지 않게
    if (env.get("CLAUDE_CODE_ENTRYPOINT") or "") in HEADLESS:
        return "headless"
    if payload.get("agent_type") or payload.get("agent_id"):
        return "agent"
    if payload.get("source") in SAME_SESSION:
        return "same-session"
    if (platform or platform_of(env)) != "darwin":
        return "not-mac"
    return ""


def state_dir(data_dir):
    return os.path.join(data_dir, STATE_NAME)


def _dry(env, kind, argv):
    path = (env.get("ISSUE_TRACKER_WINDOW_DRY") or "").strip()
    if not path:
        return False
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"kind": kind, "argv": list(argv)}, ensure_ascii=False) + "\n")
    return True


class _Blocked:
    """덫에 걸려 띄우지 않은 프로그램 자리(번호 없음 · 곧바로 끝난 것으로 보임)."""
    pid = -1

    def poll(self):
        return 1


def _trapped(argv):
    """시험 중(TRACKER_WINDOW_TRAP)에 창(issue_window.js)이나 창 켜기(window_launch.py)를 띄우려 하면 띄우지 않고 덫 파일에 적는다."""
    path = (os.environ.get(TRAP_ENV) or "").strip()
    if not path or not any(os.path.basename(str(w)) in (WINDOW_FILE, "window_launch.py") for w in argv):
        return False
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"argv": [str(w) for w in argv], "pid": os.getpid()}, ensure_ascii=False) + "\n")
    except OSError:
        pass                                  # 덫 파일을 못 써도 띄우지는 않는다
    return True


# ─── 떼어 띄우기(훅) ─────────────────────────────────────────────
def spawn_detached(argv):
    """argv 를 이 프로세스와 떼어 띄우고 기다리지 않는다. 입출력은 모두 버린다 — 출력 관을 물려주면 이 프로세스를 띄운 쪽
    (Claude Code 의 훅 실행)이 그 프로그램이 끝날 때까지 기다린다. 새 세션으로 띄워 훅이 시간 초과로 끊겨도 같이 끊기지 않는다."""
    if _trapped(argv):
        return _Blocked()
    return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True, close_fds=True)


def spawn_auto(data_dir, root, env=None, py=None):
    """세션 시작 훅이 부른다: 창 켜기를 따로 떼어 맡기고 곧바로 돌아온다."""
    env = os.environ if env is None else env
    argv = [py or sys.executable, "-I", "-B", os.path.abspath(__file__), "--auto", "--data", str(data_dir),
            "--root", str(root)]
    if _dry(env, "auto", argv):
        return True
    spawn_detached(argv)
    return True


# ─── 떠 있나 ─────────────────────────────────────────────────────
def _ps_text():
    try:
        r = subprocess.run([PS, "-x", "-U", str(os.getuid()), "-o", "pid=", "-o", "ucomm="], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=5)
    except (OSError, subprocess.SubprocessError, AttributeError):
        return None
    return r.stdout if r.returncode == 0 else None


def proc_words_of(pid):
    try:
        import issues_core as ic
        return ic.proc_words(pid)
    except Exception:  # noqa: BLE001
        return None


def command_of(pid):
    try:
        r = subprocess.run([PS, "-ww", "-p", str(int(pid)), "-o", "command="], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=5)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return r.stdout.strip() or None


def pid_alive(pid):
    import oscompat
    if oscompat.windows():                  # 윈도우의 os.kill(번호, 0) 은 묻기가 아니다: 0 = CTRL_C_EVENT 를 그 번호(프로세스 무리)에 보낸다
        return oscompat.proc_start(pid) is not None    # (그 밖의 신호 값은 TerminateProcess 로 끈다 · 파이썬 문서 os.kill) → 시작 시각으로만 본다
    try:
        os.kill(int(pid), 0)                # 맥·리눅스: 신호 0 = 살아 있나 묻기만 한다(아무것도 끄지 않는다)
    except PermissionError:
        return True
    except (OSError, ValueError, TypeError):
        return False
    return True


_CMD_WINDOW = re.compile(r"(?:^|\s|/)" + re.escape(WINDOW_FILE) + r"(?:\s|$)")


def is_window(words=None, command=None):
    """그 프로세스가 이슈 창인가 — osascript 가 issue_window.js 를 돌리는 꼴(명령줄 낱말 그대로 · 못 읽으면 명령줄 글)."""
    if words:
        if os.path.basename(str(words[0])) != "osascript":
            return False
        return any(os.path.basename(str(w)) == WINDOW_FILE for w in words[1:])
    if command:
        first = command.split(None, 1)[0] if command.split() else ""
        return os.path.basename(first) == "osascript" and bool(_CMD_WINDOW.search(command))
    return False


def list_windows(_ps=None, _words=None, _command=None, _me=None):
    """이 사용자의 이슈 창 번호들(PMCC 창 · 이 플러그인 창 모두). ps 를 못 돌리면 None."""
    text = (_ps or _ps_text)()
    if text is None:
        return None
    words_of, cmd_of = _words or proc_words_of, _command or command_of
    me = os.getpid() if _me is None else _me
    out = []
    for line in text.splitlines():
        parts = line.split(None, 1)
        if len(parts) != 2 or not parts[0].isdigit() or parts[1].strip() != "osascript":
            continue
        pid = int(parts[0])
        if pid == me:
            continue
        w = words_of(pid)
        if is_window(words=w) if w else is_window(command=cmd_of(pid)):
            out.append(pid)
    return out


def window_files(words):
    """창 명령줄 낱말 → (창 파일 자리, 자료 입구 자리). 못 읽으면 (None, None)."""
    if not words or not is_window(words=words):
        return None, None
    js = next((str(w) for w in words[1:] if os.path.basename(str(w)) == WINDOW_FILE), None)
    tree = None
    for i, w in enumerate(words[:-1]):
        if w == "--tree":
            tree = str(words[i + 1])
    return js, tree


def dead_window(words):
    """창 파일과 자료 입구 파일이 둘 다 사라진 창인가(옛 판 설치 폴더가 지워진 창). 하나라도 있거나 못 읽으면 살아 있는 것으로 본다."""
    js, tree = window_files(words)
    if not js or not tree or not os.path.isabs(js) or not os.path.isabs(tree):
        return False
    return not os.path.exists(js) and not os.path.exists(tree)


def scan(state, _list=None, _alive=None, _words=None):
    """→ (살아 있는 창 번호들, 설치 폴더가 사라진 창 번호들)."""
    words_of = _words or proc_words_of
    pids = running_all(state, _list=_list, _alive=_alive, _words=_words)
    live, dead = [], []
    for pid in pids:
        (dead if dead_window(words_of(pid)) else live).append(pid)
    return live, dead


def read_pid(state):
    try:
        with open(os.path.join(state, PID_NAME), encoding="utf-8") as fh:
            pid = int(json.load(fh).get("pid"))
        return pid if pid > 0 else None
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def running(state, _list=None, _alive=None, _words=None):
    """떠 있는(설치 폴더가 살아 있는) 이슈 창 번호들."""
    return scan(state, _list=_list, _alive=_alive, _words=_words)[0]


def running_all(state, _list=None, _alive=None, _words=None):
    """이슈 창 번호들(죽은 창 포함). ps 로 보고, ps 를 못 돌리면 이 창의 번호 파일로만 본다."""
    pids = (_list or list_windows)()
    if pids is not None:
        return pids
    pid = read_pid(state)
    alive, words_of = _alive or pid_alive, _words or proc_words_of
    if pid and alive(pid) and is_window(words=words_of(pid)):
        return [pid]
    return []


# ─── 띄우기 ──────────────────────────────────────────────────────
def post_show(target=None):
    """떠 있는 창에 「앞으로 나와라」(맥의 분산 알림 · 같은 사용자 안에서만 오간다). target = 대상 창의 --root 글(그 창만 반응) ·
    None 이면 대상 없이(어느 창이든 · 폴더를 못 읽는 창이 섞였을 때의 옛 동작)."""
    obj = "$(%s)" % json.dumps(target, ensure_ascii=False) if target else "$.nil"
    js = ("ObjC.import('Foundation');$.NSDistributedNotificationCenter.defaultCenter"
          ".postNotificationNameObjectUserInfoDeliverImmediately(%s, %s, $.nil, true);" % (json.dumps(SHOW_NOTE), obj))
    subprocess.run([OSASCRIPT, "-l", "JavaScript", "-e", js], capture_output=True, timeout=10)


def root_of(words):
    """창 명령줄 낱말 → 그 창의 --root 글(창이 비교하는 글자 그대로 · 끝 빗금 뺌). 못 읽으면 None."""
    if not words or not is_window(words=words):
        return None
    for i, w in enumerate(words[:-1]):
        if w == "--root":
            r = str(words[i + 1]).rstrip("/")
            return r or "/"
    return None


def _same_folder(a, b):
    import unicodedata
    def norm(p):
        p = unicodedata.normalize("NFC", str(p)).rstrip("/") or "/"
        try:
            return os.path.realpath(p)
        except (OSError, ValueError):
            return p
    return norm(a) == norm(b)


def show_targets(live, root, _words=None):
    """→ 앞으로 꺼내기 알림에 실을 대상 글들(post_show 에 하나씩). 위 머리 설명 「앞으로 꺼내기」."""
    words_of = _words or proc_words_of
    roots = [root_of(words_of(pid)) for pid in live]
    mine = sorted({r for r in roots if r and _same_folder(r, root)})
    if mine:
        return mine
    if any(r is None for r in roots):
        return [None]
    return sorted(set(roots))


def post_check_gone():
    """설치 폴더가 사라진 창에 「입구가 있나 스스로 보라」(입구가 살아 있는 창은 무시한다 · 끄지 않는다)."""
    js = ("ObjC.import('Foundation');$.NSDistributedNotificationCenter.defaultCenter"
          ".postNotificationNameObjectUserInfoDeliverImmediately(%s, $.nil, $.nil, true);" % json.dumps(CHECK_NOTE))
    subprocess.run([OSASCRIPT, "-l", "JavaScript", "-e", js], capture_output=True, timeout=10)


def spawn_window(cmd, log_path):
    if _trapped(cmd):
        return _Blocked()
    log = open(log_path, "ab")
    try:
        return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
                                close_fds=True)
    finally:
        log.close()


def lock_path():
    uid = os.getuid() if hasattr(os, "getuid") else 0
    return os.path.join(tempfile.gettempdir(), "issue-tracker-window-%d.lock" % uid)


def _rotate(log_path):
    try:
        if os.path.getsize(log_path) > LOG_MAX:
            os.replace(log_path, log_path + ".1")
    except OSError:
        pass


def _tail(path, n=8):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return "".join(fh.readlines()[-n:]).strip()
    except OSError:
        return ""


def log_line(state, text):
    try:
        with open(os.path.join(state, LOG_NAME), "a", encoding="utf-8") as fh:
            fh.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
    except OSError:
        pass


def window_cmd(data_dir, root, py=None, js=None, tree=None, state=None):
    """창 명령. 보통은 이 플러그인 입구(feed.py) + 이 설치본 기록 자리. tree·state 를 주면 그 입구·상태 폴더를 쓴다
    (PMCC 켜는 대본이 이 창 본체를 쓰는 길 · 그때 기록 자리는 PMCC 입구가 스스로 찾으므로 --data 를 넘기지 않는다)."""
    cmd = [OSASCRIPT, "-l", "JavaScript", js or JS, "--root", str(root), "--state", state or state_dir(data_dir),
           "--html", HTML, "--tree", tree or FEED]
    if data_dir and not tree:
        cmd += ["--data", str(data_dir)]
    return cmd + ["--python", py or sys.executable]


def reopen_here(data_dir, root):
    """그 폴더(뿌리)의 「탭 끔」 표시를 지운다 → 지웠으면 True. 이 플러그인 창의 상태 폴더(<기록 자리>/window)만 본다.
    지우지 못해도 창 켜기는 그대로 한다(False)."""
    try:
        import feed
        import registry
        return feed.reopen_tab(state_dir(data_dir), registry.folder_key(registry.project_root(str(root))))
    except Exception:  # noqa: BLE001 — 탭 표시를 못 지워도 창은 띄운다
        return False


def launch(data_dir, root, auto=False, wait=10.0, env=None, platform=None, py=None, tree=None, state=None, _list=None,
           _spawn=None, _show=None, _lock=None, _js=None, _words=None, _check=None, _show_to=None):
    """→ (종료 코드, 사람에게 보일 한 줄). auto=True 는 세션 시작(떠 있으면 아무것도 안 함) · False 는 명령(떠 있으면 앞으로).
    tree·state: 다른 자료 입구·상태 폴더(PMCC 켜는 대본용 · 둘 다 줘야 함). 그 상태 폴더의 권한은 건드리지 않는다."""
    env = os.environ if env is None else env
    if (platform or platform_of(env)) != "darwin":
        return 0, TEXT_NOT_MAC
    js = _js or JS
    if bool(tree) != bool(state):
        return 2, "이슈 창을 띄우지 못했습니다. 자료 입구(--tree)와 상태 폴더(--state)는 함께 줘야 합니다."
    missing = [p for p in (js, HTML, tree or FEED) if not os.path.isfile(p)]
    if missing:
        return 1, "이슈 창을 띄우지 못했습니다. 창 파일이 없습니다: %s" % " · ".join(missing)
    root = str(root or os.path.expanduser("~"))
    if not auto and not tree and data_dir:    # 명령으로 열면 그 폴더의 끈 탭을 되살린다(세션 시작 · PMCC 켜는 대본은 아님)
        reopen_here(data_dir, root)
    cmd = window_cmd(data_dir, root, py=py, js=js, tree=tree, state=state)
    if _dry(env, "window", cmd):
        return 0, "이슈 창을 띄울 명령을 적었습니다(시험)."
    if state:
        os.makedirs(state, exist_ok=True)     # 남의 상태 폴더(PMCC) — 권한은 그대로 둔다
    else:
        state = state_dir(data_dir)
        os.makedirs(state, mode=0o700, exist_ok=True)
        try:
            os.chmod(state, 0o700)
        except OSError:
            pass
    log_path = os.path.join(state, LOG_NAME)
    import fcntl                              # 맥에서만 여기까지 온다
    with open(_lock or lock_path(), "a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        live, dead = scan(state, _list=_list, _words=_words)
        if dead:                              # 옛 판 설치 폴더가 지워진 창: 세지 않고, 스스로 닫으라고만 알린다
            try:
                (_check or post_check_gone)()
            except (OSError, subprocess.SubprocessError):
                pass
            log_line(state, "설치 폴더가 사라진 창 %s 은 세지 않고 새 창을 띄웁니다(그 창에는 스스로 닫으라고 알림)" % dead)
        if live:
            if auto:
                return 0, TEXT_UP
            try:
                for target in show_targets(live, root, _words=_words):
                    if _show_to is not None:      # 시험: 대상 글을 받는 길
                        _show_to(target)
                    elif _show is not None:       # 시험(옛 꼴 · 인자 없음 — PMCC 시험·chk_tab_close 가 쓴다 · 바꾸면 그쪽이 깨진다)
                        _show()
                    else:
                        post_show(target)
            except (OSError, subprocess.SubprocessError):
                return 0, TEXT_UP
            return 0, TEXT_FRONT
        _rotate(log_path)
        proc = (_spawn or spawn_window)(cmd, log_path)
    deadline = time.time() + wait             # 잠금 밖에서 기다린다 — 띄운 osascript 는 이미 떠 있어 다른 쪽이 그것을 본다
    while time.time() < deadline:
        if read_pid(state) == proc.pid:
            return 0, TEXT_OPENED
        if proc.poll() is not None:
            break
        time.sleep(0.1)
    tail = _tail(log_path)
    return 1, ("이슈 창을 띄우지 못했습니다. 기록 파일: %s%s" % (log_path, (" · 끝 줄: " + tail.splitlines()[-1]) if tail else ""))


# ─── 치우기 횟수(창이 남긴 issue_window_moves.jsonl 을 날마다 센다) ─────────────────────────
MOVES_NAME = "issue_window_moves.jsonl"      # 창(window/issue_window.js)과 같은 이름 — 시험이 맞대 본다
# 창(window/issue_window.js MOVE_HOW)과 같은 방식 목록이어야 한다 — 한 곳만 더하면 창이 적은 줄을 여기서 「모르는 방식」으로 버린다(시험이 맞대 본다)
MOVE_HOW = {"hide": ("strip", "dock", "menubar"), "show": ("hover", "click", "dock", "command", "menubar")}
HOW_TEXT = {"strip": "띠로 접기", "dock": "Dock", "hover": "띠에 올리기", "click": "띠 누르기", "command": "명령으로 꺼내기",
            "menubar": "메뉴 막대"}


def read_moves(state):
    """→ [(날짜 YYYY-MM-DD, 종류, 방식)]. 깨진 줄 · 모르는 종류·방식 · 시각 없는 줄은 뺀다. 파일이 없으면 []."""
    out = []
    try:
        with open(os.path.join(state, MOVES_NAME), encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if not isinstance(o, dict):
            continue
        at, kind, how = o.get("at"), o.get("kind"), o.get("how")
        if not isinstance(at, str) or not re.match(r"^\d{4}-\d{2}-\d{2}", at) or how not in MOVE_HOW.get(kind, ()):
            continue
        out.append((at[:10], kind, how))
    return out


def moves_by_day(state, days=7, today=None):
    """→ 오늘까지 days 날의 [{date, hide, show, hide_how{방식: 수}, show_how{방식: 수}}](오래된 날부터 · 기록 없는 날은 0)."""
    import datetime
    end = datetime.date.fromisoformat(today) if today else datetime.date.today()
    days = max(1, min(int(days), 731))             # 두 해까지(큰 수를 넣어도 줄이 끝없이 늘지 않게)
    rows = [{"date": (end - datetime.timedelta(days=days - 1 - i)).isoformat(), "hide": 0, "show": 0, "hide_how": {}, "show_how": {}}
            for i in range(days)]
    by = {r["date"]: r for r in rows}
    for date, kind, how in read_moves(state):
        r = by.get(date)
        if r is None:
            continue
        r[kind] += 1
        r[kind + "_how"][how] = r[kind + "_how"].get(how, 0) + 1
    return rows


def moves_text(state, days=7, today=None):
    """사람이 보는 몇 줄 — 날마다 「치우기 N번(방식별) · 다시 부르기 M번(방식별)」."""
    def ways(d):
        return " · ".join("%s %d" % (HOW_TEXT.get(k, k), v) for k, v in sorted(d.items()))
    lines = ["이슈 창을 치운 횟수(Dock 최소화와 띠로 접기를 함께 셈 · 기록: %s)" % os.path.join(state, MOVES_NAME)]
    for r in moves_by_day(state, days, today):
        lines.append("%s · 치우기 %d번%s · 다시 부르기 %d번%s" % (
            r["date"], r["hide"], " (%s)" % ways(r["hide_how"]) if r["hide"] else "",
            r["show"], " (%s)" % ways(r["show_how"]) if r["show"] else ""))
    return "\n".join(lines)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="맥 이슈 창 켜기")
    ap.add_argument("--auto", action="store_true", help="세션 시작 훅이 부름(떠 있으면 아무것도 안 함 · 결과는 기록 파일에)")
    ap.add_argument("--data", help="이 플러그인 기록 자리(없으면 스스로 찾음)")
    ap.add_argument("--root", help="창이 처음 보일 폴더(없으면 지금 폴더)")
    ap.add_argument("--tree", help="다른 자료 입구(PMCC 켜는 대본용 · --state 와 함께)")
    ap.add_argument("--state", help="다른 창 상태 폴더(--tree 와 함께)")
    ap.add_argument("--wait", type=float, default=10.0)
    a = ap.parse_args(argv)
    if bool(a.tree) != bool(a.state):
        print("자료 입구(--tree)와 상태 폴더(--state)는 함께 줘야 합니다.", file=sys.stderr)
        return 2
    if a.data or a.tree:
        data = a.data
    else:
        import issues_core as ic
        data = ic.resolve_data_dir()
    try:
        root = a.root or os.getcwd()
    except OSError:
        root = os.path.expanduser("~")
    try:
        code, text = launch(data, root, auto=a.auto, wait=a.wait, tree=a.tree, state=a.state)
    except Exception as exc:  # noqa: BLE001 — 떼어 낸 쪽은 조용히 끝나되 까닭은 남긴다
        code, text = 1, "이슈 창 켜기 오류: %s" % type(exc).__name__
    if a.auto:
        where = a.state or (state_dir(data) if data else None)
        if where and os.path.isdir(where):
            log_line(where, "세션 시작: " + text)
        return 0
    print(text)
    return code


if __name__ == "__main__":
    import oscompat  # noqa: E402  (HERE = lib 는 위에서 sys.path 에 넣었다)
    oscompat.utf8_stdio()                 # 안내 한 줄을 UTF-8 로(윈도우 시스템 코드 페이지에서 한글이 깨지거나 죽지 않게 · 2026-12-03)
    sys.exit(main())
