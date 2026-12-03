"""윈도우 시험(2026-12-03) — 이 맥에서 윈도우 꼴을 흉내 내 기록 쪽(훅 · 도구 서버 · 터미널 명령 · 예약 칸)이 막히지 않는지 본다.

이 맥에는 윈도우가 없다. 여기서 보는 것은 「흉내로 확인」이고, 실제 윈도우에서 도는지는 .github/workflows/windows.yml 이나
팀원 실기로만 안다. 흉내 내는 길:
  LaunchCommands      hooks.json 명령이 bash 만 아는 문법(|| · 2>/dev/null · && · $( ))을 쓰지 않고 「; exit 0」 으로 끝난다
                      (윈도우에 Git Bash 가 없으면 Claude Code 가 PowerShell 로 돌린다 · 공식 문서 hooks 「Exec form and shell form」).
                      PreToolUse 는 실패해도 막지 않는다(onFailure continue) · PowerShell 도구도 예약 칸 훅에 닿는다
  KoreanCodePage      LC_ALL=ko_KR.CP949 로 띄운 파이썬은 한국어 윈도우처럼 관(pipe)·파일·하위 프로그램 글을 cp949 로 읽고 쓴다.
                      훅 · 도구 서버 · 터미널 명령 · git 읽기가 그 아래서도 UTF-8 로 주고받는다 · 글 모드 open · text=True 에는 encoding
  LockWithoutFcntl    fcntl 이 없는(윈도우) 파이썬에서 기록 잠금이 msvcrt 로 걸린다(가짜 msvcrt 가 부른 것을 적음)
  ReplaceOnWindows    윈도우는 읽는 쪽이 파일을 열어 둔 사이 바꿔 쓰기(os.replace)가 PermissionError 로 막힌다 → 잠깐 뒤 다시
  ProcessesOnWindows  os.kill(번호, 0) 은 윈도우에서 묻기가 아니다(끄거나 Ctrl+C 를 보낸다) → 쓰지 않는다 · os.getuid · ps 없음 ·
                      프로세스 시작 시각 · 훅을 띄운 claude.exe 찾기(가짜 kernel32)
  PowerShellTimers    PowerShell 도구로 건 Start-Sleep 타이머도 예약 칸에 적힌다
  DesktopAppOnWindows 데스크톱 앱 예약 파일을 윈도우 앱 자료 폴더에서도 찾는다(짐작 · ISSUE_TRACKER_DESKTOP_DIR 로 바꿀 수 있음)
  WindowOnWindows     창은 맥에서만 · 윈도우는 안내 한 줄(한글이 cp949 에서도 깨지지 않게)
  WindowsWorkflow     GitHub 의 윈도우 자동 시험 파일이 있다(올리기 전에는 돌지 않는다)
"""
import ast
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import textwrap
import unittest
from unittest import mock

import support  # noqa: E402  임시 폴더는 여기서만(시험이 끝나면 지움)

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(PLUGIN))
LIB = os.path.join(PLUGIN, "lib")
for _p in (LIB, os.path.join(LIB, "connect")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
HOOK = os.path.join(PLUGIN, "hooks", "hook.py")
SERVER = os.path.join(PLUGIN, "mcp", "server.py")
CLI = os.path.join(PLUGIN, "bin", "issue-tracker")
PY = sys.executable
NOW = "2026-11-20T03:00:00+00:00"
UTC = dt.timezone.utc
CP949 = "ko_KR.CP949"


def has_cp949_locale():
    try:
        out = subprocess.run([PY, "-c", "import locale; print(locale.getpreferredencoding(False))"], capture_output=True,
                             env=cp949_env({}), timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return out.strip().upper() in (b"CP949", b"EUC-KR", b"EUCKR")


def cp949_env(base, **kw):
    """한국어 윈도우 흉내: 파이썬의 지역 문자 코드가 cp949(관 · 파일 · 하위 프로그램 글 모두)."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("CLAUDE", "ISSUE_TRACKER", "LC_", "PYTHONUTF8", "PYTHONIOENCODING", "LANG"))}
    env.update({"ISSUE_TRACKER_UPDATE_CHECK": "0", "ISSUE_TRACKER_WINDOW": "0"})     # 시험이 준 값(base · kw)이 이긴다
    env.update(base)
    env.update({"LC_ALL": CP949, "LANG": CP949})
    env.update(kw)
    return env


def hooks_spec():
    with open(os.path.join(PLUGIN, "hooks", "hooks.json"), encoding="utf-8") as fh:
        return json.load(fh)["hooks"]


def all_hooks():
    return [(ev, g, h) for ev, groups in hooks_spec().items() for g in groups for h in g["hooks"]]


def plugin_sources():
    files = [os.path.join(PLUGIN, "bin", "issue-tracker"), HOOK, SERVER]
    for root, dirs, names in os.walk(LIB):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        files += [os.path.join(root, n) for n in names if n.endswith(".py")]
    return files


# ─── 훅 · 도구 서버를 띄우는 명령 ───────────────────────────────────
class LaunchCommands(unittest.TestCase):
    def test_hook_commands_use_no_syntax_only_bash_knows_and_always_end_with_exit_0(self):
        """윈도우에 Git Bash 가 없으면 훅 명령 글을 PowerShell 이 돌린다. Windows PowerShell 5.1 은 「||」를 모르고, 「true」 명령도,
        /dev/null 도 없다. 그래서 명령은 python3 하나와 「; exit 0」(sh · bash · PowerShell 이 모두 아는 꼴)만 쓴다.
        「; exit 0」 은 옛 「|| true」 와 같은 일을 한다: 스크립트를 못 열어 python 이 종료 2 를 내도 훅은 0 으로 끝난다(3단계 결함)."""
        hooks = all_hooks()
        self.assertTrue(hooks)
        for ev, _, h in hooks:
            c = h["command"]
            for bad in ("||", "&&", "2>", "/dev/null", "$(", "`", "|"):
                self.assertNotIn(bad, c, (ev, c))
            self.assertTrue(c.startswith('python3 "${CLAUDE_PLUGIN_ROOT}/hooks/hook.py" '), (ev, c))
            self.assertTrue(c.endswith("; exit 0"), (ev, c))
            self.assertNotIn("args", h, (ev, "exec 꼴(args)은 「; exit 0」 이 없어 스크립트가 없을 때 종료 2 가 그대로 나간다"))
            self.assertNotIn("shell", h, ev)                     # 셸은 Claude Code 가 고르게 둔다(맥 sh · 윈도우 Git Bash · 없으면 PowerShell)

    def test_pretooluse_never_blocks_the_tool_when_the_hook_fails(self):
        """공식 문서: Git Bash 가 없는 윈도우에서 셸 꼴 PreToolUse 훅이 실패하면(onFailure 비움) 도구 호출을 막을 수 있다.
        이 훅은 이 플러그인 도구에만 걸리지만, 막히면 이슈를 못 만든다 → onFailure continue."""
        pre = [h for ev, _, h in all_hooks() if ev == "PreToolUse"]
        self.assertTrue(pre)
        for h in pre:
            self.assertEqual(h.get("onFailure"), "continue", h)

    def test_powershell_tool_reaches_the_schedule_hook(self):
        """공식 문서: 윈도우에서 PowerShell 도구가 켜져 있으면 Claude 는 PowerShell 을 주 셸로 쓴다. 예약 칸 훅(PostToolUse)의
        이름 목록에 PowerShell 이 있어야 PowerShell 로 건 타이머가 보인다."""
        names = []
        for g in hooks_spec()["PostToolUse"]:
            m = g.get("matcher", "")
            if all(ch.isalnum() or ch in "_|" for ch in m):
                names += m.split("|")
        self.assertIn("PowerShell", names)
        self.assertIn("Bash", names)

    def test_tool_server_starts_python3_with_the_server_file_only(self):
        """.mcp.json 은 셸 없이 바로 띄운다(명령 하나 + 인자). 셸 문법이 끼면 윈도우에서 안 뜬다."""
        with open(os.path.join(PLUGIN, ".mcp.json"), encoding="utf-8") as fh:
            spec = json.load(fh)["mcpServers"]["tracker"]
        self.assertEqual(spec["command"], "python3")
        self.assertEqual(spec["args"], ["${CLAUDE_PLUGIN_ROOT}/mcp/server.py"])

    def shells(self):
        """이 컴퓨터에 있는 셸(맥 = /bin/sh · 윈도우 자동 시험 = Git Bash · Windows PowerShell 5.1 · PowerShell 7)."""
        out = []
        for argv in (["/bin/sh", "-c"], ["bash", "-c"], ["powershell.exe", "-NoProfile", "-Command"], ["pwsh", "-NoProfile", "-Command"]):
            exe = argv[0] if os.path.isabs(argv[0]) and os.path.exists(argv[0]) else shutil.which(argv[0])
            if exe and not (os.name == "nt" and argv[0] == "bash" and "system32" in exe.lower()):   # WSL 의 bash 는 아님
                out.append([exe] + argv[1:])
        return out

    def run_hook_command(self, shell, command, root, data, raw):
        """Claude Code 처럼 자리표(${CLAUDE_PLUGIN_ROOT})를 글자로 바꿔 넣고(공식 문서 plugins 「path variables」) 셸에 넘긴다."""
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"CLAUDE_PLUGIN_ROOT": root, "ISSUE_TRACKER_DATA": data, "ISSUE_TRACKER_NOW": NOW,
                    "ISSUE_TRACKER_WINDOW": "0", "ISSUE_TRACKER_UPDATE_CHECK": "0"})
        return subprocess.run(shell + [command.replace("${CLAUDE_PLUGIN_ROOT}", root)], input=raw, capture_output=True,
                              env=env, timeout=60)

    def test_the_command_exits_0_in_every_shell_even_when_the_script_is_gone(self):
        tmp = support.tmpdir("it-win-", self)
        empty = os.path.join(tmp, "no-plugin-here")
        os.makedirs(empty)
        shells = self.shells()
        self.assertTrue(shells)
        for sh in shells:
            for c in {h["command"] for _, _, h in all_hooks()}:
                p = self.run_hook_command(sh, c, empty, os.path.join(tmp, "d"), b"{}")
                self.assertEqual(p.returncode, 0, (sh, c, p.stderr))

    def test_the_command_runs_the_hook_in_every_shell(self):
        """python3 이름이 이 컴퓨터에 있을 때만(윈도우 자동 시험에서는 없을 수 있다 · 그때는 건너뜀이 곧 「python3 가 없다」는 결과)."""
        if not shutil.which("python3"):
            self.skipTest("python3 이름이 없음(윈도우에서 python.org 옛 설치판 · setup-python 등)")
        tmp = support.tmpdir("it-win-", self)
        (c,) = [h["command"] for ev, _, h in all_hooks() if ev == "SessionStart"]
        raw = json.dumps({"session_id": "s1", "cwd": tmp, "source": "startup", "hook_event_name": "SessionStart"},
                         ensure_ascii=False).encode("utf-8")
        for i, sh in enumerate(self.shells()):
            p = self.run_hook_command(sh, c, PLUGIN, os.path.join(tmp, "d%d" % i), raw)
            self.assertEqual(p.returncode, 0, (sh, p.stderr))
            self.assertIn("알아서 이슈로 만들어", json.loads(p.stdout.decode("utf-8"))["systemMessage"], sh)


# ─── 한국어 윈도우의 문자 코드(cp949) ───────────────────────────────
# 윈도우에서는 LC_ALL 이 듣지 않지만 그 컴퓨터의 코드 페이지(GitHub 윈도우 = cp1252 · 한국어 윈도우 = cp949)가 곧 시험 대상이다.
@unittest.skipUnless(os.name == "nt" or has_cp949_locale(), "이 컴퓨터에 ko_KR.CP949 지역 설정이 없음")
class KoreanCodePage(unittest.TestCase):
    def setUp(self):
        self.tmp = support.tmpdir("it-win-", self)
        self.data = os.path.join(self.tmp, "data")
        self.work = os.path.join(self.tmp, "분기보고서")
        os.makedirs(self.work)

    def run_py(self, argv, raw, **kw):
        env = cp949_env({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": NOW}, **kw)
        return subprocess.run([PY] + argv, input=raw, capture_output=True, env=env, cwd=self.work, timeout=30)

    def test_hook_reads_and_writes_utf8_under_cp949(self):
        payload = {"session_id": "s1", "cwd": self.work, "source": "startup", "hook_event_name": "SessionStart"}
        p = self.run_py([HOOK, "SessionStart"], json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                        ISSUE_TRACKER_GUIDE="start")
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout.decode("utf-8"))              # cp949 로 내보냈으면 여기서 UnicodeDecodeError
        self.assertIn("알아서 이슈로 만들어", out["systemMessage"])
        self.assertIn("[이슈 추적기 · 이슈 자동 정리]", out["hookSpecificOutput"]["additionalContext"])

    def test_hook_takes_a_korean_prompt_under_cp949(self):
        self.run_py([CLI, "new", "회의록 정리", "--name", "meeting-notes-tidy"], b"")
        payload = {"session_id": "s1", "cwd": self.work, "prompt": "회의록 정리 이어서 해 줘", "hook_event_name": "UserPromptSubmit"}
        p = self.run_py([HOOK, "UserPromptSubmit"], json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                        ISSUE_TRACKER_GUIDE="turn")
        self.assertEqual(p.returncode, 0, p.stderr)
        ctx = json.loads(p.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"]
        self.assertIn("회의록 정리", ctx)                       # 이 폴더(한글 이름)의 열린 이슈가 깨지지 않고 실림

    def test_tool_server_round_trips_a_korean_title_under_cp949(self):
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                 "params": {"name": "issue_new", "arguments": {"title": "결제 페이지 오류 수정", "name": "pay-page-error-fix"}}}]
        raw = "".join(json.dumps(m, ensure_ascii=False) + "\n" for m in msgs).encode("utf-8")
        p = self.run_py([SERVER], raw, CLAUDE_PROJECT_DIR=self.work)
        lines = p.stdout.decode("utf-8").splitlines()           # cp949 로 내보냈으면 여기서 깨짐
        self.assertEqual(len(lines), 2, p.stdout)
        self.assertFalse(lines[1].endswith("\r"))                # 줄 끝은 \n 하나(윈도우 글 모드의 \r\n 이 아님)
        reply = json.loads(lines[1])
        self.assertFalse(reply["result"]["isError"], reply)
        self.assertIn("결제 페이지 오류 수정", reply["result"]["content"][0]["text"])
        with open(os.path.join(self.data, "issues.json"), encoding="utf-8") as fh:
            titles = [it["title"] for it in json.load(fh)["issues"].values()]
        self.assertEqual(titles, ["결제 페이지 오류 수정"])     # cp949 로 읽었으면 다른 글자로 저장됨

    def test_terminal_command_prints_utf8_under_cp949(self):
        p = self.run_py([CLI, "new", "회의록 정리", "--name", "meeting-notes-tidy"], b"")
        self.assertEqual(p.returncode, 0, p.stderr)
        p = self.run_py([CLI, "list"], b"")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("회의록 정리", p.stdout.decode("utf-8"))

    @unittest.skipUnless(subprocess.run(["git", "--version"], capture_output=True).returncode == 0, "git 없음")
    def test_git_output_with_korean_is_read_as_utf8_under_cp949(self):
        """앞선 조사(2026-12-03)가 짚은 것: onboard 가 git 출력을 지역 문자 코드로 풀면 한글 커밋 제목에서 UnicodeDecodeError → 연결 카드가 조용히 빠진다."""
        repo = os.path.join(self.tmp, "repo")
        os.makedirs(repo)
        support.git(repo, "init", "-q", "-b", "main")
        support.write(os.path.join(repo, "a.txt"), "x")
        support.git(repo, "add", "a.txt")
        support.git(repo, "commit", "-q", "-m", "결제 오류 수정 시작")
        code = ("import sys; sys.path[:0] = [sys.argv[1], sys.argv[2]]; import onboard; "
                "out = onboard._git(sys.argv[3], 'log', '-1', '--format=%s'); "
                "sys.stdout.buffer.write((out or 'NONE').encode('utf-8'))")
        p = subprocess.run([PY, "-c", code, LIB, os.path.join(LIB, "connect"), repo], capture_output=True,
                           env=cp949_env({}), timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.decode("utf-8").strip(), "결제 오류 수정 시작")

    def test_every_text_mode_read_and_program_output_names_its_encoding(self):
        """윈도우 파이썬은 encoding 을 안 주면 지역 문자 코드(한국어 cp949 · GitHub 윈도우 cp1252)로 읽고 쓴다.
        글 모드 open · os.fdopen · text=True(universal_newlines) 하위 프로그램은 모두 encoding 을 준다(플러그인 코드 전부)."""
        hits = []
        for f in plugin_sources():
            tree = ast.parse(support.read(f))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                kws = {k.arg: k.value for k in node.keywords if k.arg}
                name = node.func.id if isinstance(node.func, ast.Name) else (
                    node.func.attr if isinstance(node.func, ast.Attribute) else "")
                textish = any(isinstance(kws.get(k), ast.Constant) and kws[k].value is True for k in ("text", "universal_newlines"))
                if textish and "encoding" not in kws:
                    hits.append("%s:%d text=True" % (os.path.relpath(f, PLUGIN), node.lineno))
                if name in ("open", "fdopen") and not (isinstance(node.func, ast.Attribute) and name == "open"
                                                       and getattr(node.func.value, "id", "") == "os"):
                    mode = node.args[1] if len(node.args) > 1 else kws.get("mode")
                    binary = isinstance(mode, ast.Constant) and isinstance(mode.value, str) and "b" in mode.value
                    if not binary and "encoding" not in kws:
                        hits.append("%s:%d %s" % (os.path.relpath(f, PLUGIN), node.lineno, name))
        self.assertEqual(hits, [])


# ─── 잠금 · 바꿔 쓰기 ───────────────────────────────────────────────
FAKE_MSVCRT = textwrap.dedent("""
    import json, os, sys, types
    import subprocess, tempfile, shlex, glob   # 표준 모듈은 가짜를 넣기 전에(파이썬 3.11 subprocess 는 msvcrt 가 읽히면 윈도우로 본다)
    log = sys.argv[1]
    m = types.ModuleType("msvcrt")
    m.LK_UNLCK, m.LK_LOCK, m.LK_NBLCK, m.LK_RLCK, m.LK_NBRLCK = 0, 1, 2, 3, 4
    def locking(fd, mode, nbytes):
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps([mode, nbytes, os.lseek(fd, 0, os.SEEK_CUR)]) + "\\n")
    m.locking = locking
    sys.modules["msvcrt"] = m
    sys.modules["fcntl"] = None          # import fcntl -> ImportError (윈도우)
    sys.path[:0] = [sys.argv[2], sys.argv[3]]
""")


class LockWithoutFcntl(unittest.TestCase):
    def setUp(self):
        self.tmp = support.tmpdir("it-win-", self)
        self.log = os.path.join(self.tmp, "locks.jsonl")
        self.data = os.path.join(self.tmp, "data")

    def run_child(self, body):
        code = FAKE_MSVCRT + textwrap.dedent(body)
        p = subprocess.run([PY, "-c", code, self.log, LIB, os.path.join(LIB, "connect"), self.data], capture_output=True,
                           text=True, encoding="utf-8", timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        try:
            with open(self.log, encoding="utf-8") as fh:
                return [json.loads(l) for l in fh if l.strip()]
        except OSError:
            return []

    def test_issue_records_lock_with_msvcrt_when_there_is_no_fcntl(self):
        calls = self.run_child("""
            import issues_core as ic
            assert ic.oscompat.fcntl is None
            with ic.Store(sys.argv[4]).tx() as db:
                db["welcomed"] = "2026-12-03T00:00:00+00:00"
        """)
        self.assertEqual([c[0] for c in calls], [2, 0])        # 걸기(LK_NBLCK) → 풀기(LK_UNLCK)
        self.assertTrue(all(c[1] == 1 and c[2] == 0 for c in calls), calls)   # 첫 바이트 하나(같은 자리를 걸고 푼다)

    def test_schedule_records_lock_with_msvcrt_when_there_is_no_fcntl(self):
        calls = self.run_child("""
            import schedules as sc
            with sc.tx(sys.argv[4]) as d:
                d["items"]["x"] = {"kind": "outside"}
        """)
        self.assertEqual([c[0] for c in calls], [2, 0])


class ReplaceOnWindows(unittest.TestCase):
    def test_replace_waits_and_tries_again_while_a_reader_holds_the_file(self):
        import oscompat
        tries = []

        def flaky(src, dst):
            tries.append(dst)
            if len(tries) < 3:
                raise PermissionError(13, "The process cannot access the file because it is being used by another process")
        with mock.patch.object(oscompat, "windows", return_value=True), mock.patch.object(oscompat.os, "replace", flaky), \
                mock.patch.object(oscompat.time, "sleep"):
            oscompat.replace("a.tmp", "a.json")
        self.assertEqual(tries, ["a.json"] * 3)

    def test_on_a_mac_a_refused_replace_is_not_retried(self):
        import oscompat
        tries = []

        def refuse(src, dst):
            tries.append(dst)
            raise PermissionError(13, "denied")
        with mock.patch.object(oscompat, "windows", return_value=False), mock.patch.object(oscompat.os, "replace", refuse):
            with self.assertRaises(PermissionError):
                oscompat.replace("a.tmp", "a.json")
        self.assertEqual(len(tries), 1)

    def test_the_issue_store_survives_a_reader_holding_the_file_on_windows(self):
        import issues_core as ic
        import oscompat
        tmp = support.tmpdir("it-win-", self)
        store = ic.Store(os.path.join(tmp, "d"))
        real, n = os.replace, []

        def busy_once(src, dst):
            n.append(dst)
            if len(n) == 1:
                raise PermissionError(13, "being used by another process")
            return real(src, dst)
        with mock.patch.object(oscompat, "windows", return_value=True), mock.patch.object(oscompat.os, "replace", busy_once), \
                mock.patch.object(oscompat.time, "sleep"):
            with store.tx() as db:
                db["welcomed"] = "2026-12-03T00:00:00+00:00"
        self.assertEqual(store.load().get("welcomed"), "2026-12-03T00:00:00+00:00")


# ─── 프로세스 ───────────────────────────────────────────────────────
class FakeKernel32:
    """GetProcessTimes · GetExitCodeProcess · OpenProcess · CloseHandle · 스냅숏을 흉내 낸다(ctypes byref 로 받은 칸에 값을 넣음)."""
    def __init__(self, procs=None, start=None, alive=(), opened=None):
        self.procs = procs or {}                # pid -> (ppid, exe 이름)
        self.start = start or {}                # pid -> FILETIME(100ns · 1601-01-01 부터)
        self.alive = set(alive)
        self.closed = []
        self.opened = opened if opened is not None else []
        self._it = None

    def OpenProcess(self, access, inherit, pid):
        self.opened.append((access, pid))
        return 1000 + pid if pid in self.start else 0

    def GetExitCodeProcess(self, h, code):
        code._obj.value = 259 if h - 1000 in self.alive else 0
        return 1

    def GetProcessTimes(self, h, c, e, k, u):
        c._obj.value = self.start[h - 1000]
        return 1

    def CloseHandle(self, h):
        self.closed.append(h)
        return 1

    def CreateToolhelp32Snapshot(self, flags, pid):
        self._it = iter(sorted(self.procs.items()))
        return 77

    def _fill(self, entry):
        try:
            pid, (ppid, name) = next(self._it)
        except StopIteration:
            return 0
        e = entry._obj
        e.th32ProcessID, e.th32ParentProcessID, e.szExeFile = pid, ppid, name
        return 1

    def Process32FirstW(self, h, entry):
        return self._fill(entry)

    def Process32NextW(self, h, entry):
        return self._fill(entry)


def filetime(when):
    return int((when - dt.datetime(1601, 1, 1, tzinfo=UTC)).total_seconds() * 10_000_000)


class ProcessesOnWindows(unittest.TestCase):
    def test_window_alive_check_never_calls_os_kill_on_windows(self):
        """os.kill(번호, 0) 은 맥에서는 「살아 있나」 묻기지만, 윈도우에서 0 은 CTRL_C_EVENT 라 그 번호(프로세스 무리)에 Ctrl+C 를
        보낸다(그 밖의 번호는 TerminateProcess 로 끈다 · 파이썬 문서 os.kill). 윈도우에서는 부르지 않는다."""
        import oscompat
        import window_launch as wl
        killed = []
        with mock.patch.object(oscompat, "windows", return_value=True), \
                mock.patch.object(wl.os, "kill", lambda *a: killed.append(a)), \
                mock.patch.object(oscompat, "proc_start", return_value=1764720000):
            self.assertTrue(wl.pid_alive(4242))
        with mock.patch.object(oscompat, "windows", return_value=True), \
                mock.patch.object(wl.os, "kill", lambda *a: killed.append(a)), \
                mock.patch.object(oscompat, "proc_start", return_value=None):
            self.assertFalse(wl.pid_alive(4242))
        self.assertEqual(killed, [])

    def test_mac_job_status_without_getuid_is_unknown_not_a_crash(self):
        import schedules as sc
        had = hasattr(os, "getuid")
        saved = getattr(os, "getuid", None)
        if had:
            del os.getuid
        try:
            self.assertIsNone(sc.mac_status("kr.example.job", runner=lambda argv: ("", 0)))
        finally:
            if had:
                os.getuid = saved

    def test_process_start_time_from_kernel32(self):
        import oscompat
        t = dt.datetime(2026, 12, 3, 9, 30, 5, tzinfo=UTC)
        k = FakeKernel32(start={4242: filetime(t), 77: filetime(t)}, alive={4242})
        self.assertEqual(oscompat.proc_start_windows(4242, k32=k), int(t.timestamp()))
        self.assertIsNone(oscompat.proc_start_windows(77, k32=k))         # 끝났는데 남은 손잡이(종료 코드가 259 가 아님) = 없음
        self.assertIsNone(oscompat.proc_start_windows(5, k32=k))          # 못 엶 = 없음
        self.assertEqual(sorted(k.closed), [1077, 5242])                  # 연 것은 모두 닫음
        self.assertTrue(all(a == 0x1000 for a, _ in k.opened))           # 읽기만 하는 권한(PROCESS_QUERY_LIMITED_INFORMATION)

    def test_the_claude_that_started_the_hook_is_found_up_the_chain(self):
        """훅 사슬(짐작 · 실기 필요): python.exe ← py.exe ← Git Bash(usr\\bin\\bash.exe ← bin\\bash.exe) ← claude.exe ← 앱 Claude.exe.
        처음 만난 claude 실행 파일(소문자 claude*.exe)을 고른다 · 데스크톱 앱 본체(Claude.exe)는 아니다 · 고리가 돌면 멈춘다."""
        import oscompat
        chain = {10: (11, "python.exe"), 11: (12, "py.exe"), 12: (13, "bash.exe"), 13: (14, "bash.exe"),
                 14: (15, "claude.exe"), 15: (4, "Claude.exe"), 4: (0, "System")}
        self.assertEqual(oscompat.walk_to_claude(chain, 11), 14)
        self.assertEqual(oscompat.walk_to_claude({1: (2, "python.exe"), 2: (3, "Claude.exe"), 3: (0, "explorer.exe")}, 2), None)
        self.assertEqual(oscompat.walk_to_claude({1: (2, "python.exe"), 2: (1, "bash.exe")}, 2), None)     # 고리
        self.assertEqual(oscompat.walk_to_claude({1: (2, "python.exe"), 2: (3, "pwsh.exe"), 3: (9, "claude-code.exe")}, 2), 3)
        self.assertEqual(oscompat.walk_to_claude({1: (2, "python.exe"), 2: (3, "node.exe")}, 2), None)     # npm 판(node)은 모름

    def test_snapshot_reader_builds_the_process_table(self):
        import oscompat
        k = FakeKernel32(procs={10: (11, "python.exe"), 11: (14, "bash.exe"), 14: (2, "claude.exe")})
        self.assertEqual(oscompat.process_table_windows(k32=k), {10: (11, "python.exe"), 11: (14, "bash.exe"),
                                                                 14: (2, "claude.exe")})
        self.assertEqual(k.closed, [77])

    def test_schedules_use_the_windows_claude_and_start_time(self):
        import oscompat
        import schedules as sc
        with mock.patch.object(oscompat, "windows", return_value=True), \
                mock.patch.object(oscompat, "claude_pid_windows", return_value=4242), \
                mock.patch.object(oscompat, "proc_start_windows", return_value=1764720000):
            self.assertEqual(sc.claude_pid(), 4242)
            self.assertEqual(sc.proc_start(4242), 1764720000)


# ─── 예약 칸: PowerShell 타이머 · 앱 예약 자리 ─────────────────────────
T0 = dt.datetime(2026, 12, 1, 0, 0, tzinfo=UTC)


def ps_payload(cmd, task="bps00001", bg=True, desc="3분 타이머", **kw):
    p = {"session_id": "e84acaf1-0000-4000-8000-0000000000ff", "cwd": "C:\\Users\\tester\\work\\app",
         "hook_event_name": "PostToolUse", "tool_name": "PowerShell",
         "tool_input": {"command": cmd, "description": desc, "run_in_background": bg},
         "tool_response": {"stdout": "", "stderr": "", "interrupted": False, "backgroundTaskId": task},
         "tool_use_id": "toolu_0000000000000000000000ps", "duration_ms": 500}
    p.update(kw)
    return p


class PowerShellTimers(unittest.TestCase):
    def test_powershell_sleep_and_tell_commands_are_timers(self):
        import schedules as sc
        timers = {
            "Start-Sleep -Seconds 180; Write-Host '3분 지났습니다'": 180,
            'Start-Sleep 180; Write-Output "회의 자료 챙기기"': 180,
            "sleep 120; echo 끝": 120,                                              # PowerShell 별칭(sleep = Start-Sleep · echo = Write-Output)
            "Start-Sleep -s 90\nWrite-Host '점검 시간' -ForegroundColor Green": 90,
            "Start-Sleep -Milliseconds 120000; [console]::beep(800, 500); Write-Host '보고 시간'": 120,
            "Start-Sleep -Seconds 60; Start-Sleep -Seconds 60; Get-Date": 120,
            "Set-Location C:\\work; Start-Sleep -Seconds 300; Write-Host '5분 끝'": 300,
        }
        for cmd, secs in timers.items():
            self.assertEqual(sc.timer_secs_ps(cmd), secs, cmd)
        not_timers = ("Start-Sleep 30; Write-Host '끝'",                          # 1분 아래
                      "while ($true) { Start-Sleep 600; Write-Host '보고' }",       # 반복문
                      "Start-Sleep 300; npm run build",                              # 기다렸다 진짜 일
                      "Start-Sleep $delay; Write-Host '끝'",                         # 길이 모름
                      "Start-Sleep 300 | Out-Null",                                  # 관(pipe)
                      "Write-Host \"$(Invoke-WebRequest http://localhost:9001)\"; Start-Sleep 120",
                      "Start-Sleep -Duration (New-TimeSpan -Minutes 3)",              # 길이를 식으로 줌(모름)
                      "Write-Host 'Start-Sleep 300'", "", None)
        for cmd in not_timers:
            self.assertIsNone(sc.timer_secs_ps(cmd), cmd)
        self.assertEqual(sc.tell_text_ps("Start-Sleep 180; Write-Host '회의 자료 챙기기' -ForegroundColor Yellow"), "회의 자료 챙기기")
        self.assertEqual(sc.tell_text_ps("Start-Sleep 180; Write-Host 'done'"), "")

    def test_a_background_powershell_timer_is_written_like_a_bash_timer(self):
        import schedules as sc
        data = os.path.join(support.tmpdir("it-win-", self), "d")
        self.assertTrue(sc.wants(ps_payload("Start-Sleep -Seconds 180; Write-Host '3분 지났습니다'")))
        self.assertFalse(sc.wants(ps_payload("Start-Sleep -Seconds 180; Write-Host '3분 지났습니다'", bg=False)))
        self.assertFalse(sc.wants(ps_payload("Start-Sleep -Seconds 180", agent_id="a1")))
        self.assertFalse(sc.wants(ps_payload("Get-ChildItem -Recurse")))
        self.assertIsNone(sc.post_tool(data, ps_payload("Start-Sleep -Seconds 180; Write-Host '3분 지났습니다'"),
                                       env={}, at=T0, pid=0))
        db = sc.load(data)
        (it,) = db["items"].values()
        self.assertEqual((it["kind"], it["tool"], it["title"], it["secs"]), ("timer", "PowerShell", "3분 지났습니다", 180.0))
        self.assertEqual(it["proj"], "app")                                       # 윈도우 경로(역슬래시)에서도 폴더 이름만


class DesktopAppOnWindows(unittest.TestCase):
    def test_app_schedules_are_looked_for_in_the_windows_app_folders(self):
        """짐작(실기 확인 전): 공식 문서 desktop 「Windows virtual desktops」는 앱 자료로 %LOCALAPPDATA% 의 Claude-Data · Claude-3p ·
        Packages\\Claude_pzs8sxrjxfjjc 를 지키라고 적는다(Claude-3p 는 다른 판 · 맥도 안 봄). 옛 판은 %APPDATA%\\Claude 로 알려져 있다.
        있는 폴더만 · ISSUE_TRACKER_DESKTOP_DIR 로 바꿀 수 있다 · 맥은 그대로."""
        import oscompat
        import schedules as sc
        tmp = support.tmpdir("it-win-", self)
        roaming, local = os.path.join(tmp, "Roaming"), os.path.join(tmp, "Local")
        data = os.path.join(local, "Claude-Data")
        old = os.path.join(roaming, "Claude")
        msix = os.path.join(local, "Packages", "Claude_pzs8sxrjxfjjc", "LocalCache", "Local", "Claude-Data")
        for d in (data, old, msix):
            os.makedirs(d)
        with mock.patch.object(oscompat, "windows", return_value=True):
            self.assertEqual(sc.desktop_dirs({"APPDATA": roaming, "LOCALAPPDATA": local}), [data, old, msix])
            self.assertEqual(sc.desktop_dirs({"APPDATA": roaming, "ISSUE_TRACKER_DESKTOP_DIR": "/x"}), ["/x"])
            self.assertEqual(sc.desktop_dirs({}), [])                             # 자리를 모르면 안 찾는다(맥 자리를 보지 않음)
            self.assertEqual(sc.desktop_dirs({"APPDATA": os.path.join(tmp, "none")}), [])   # 없는 폴더는 안 넣음
            support.write(os.path.join(data, "claude-code-sessions", "a", "b", "scheduled-tasks.json"), json.dumps(
                {"scheduledTasks": [{"id": "t1", "displayName": "아침 점검", "cronExpression": "0 9 * * *", "enabled": True}]}))
            got = sc.desktop_tasks({"APPDATA": roaming, "LOCALAPPDATA": local})
            self.assertEqual([(t["id"], t["name"]) for t in got], [("t1", "아침 점검")])
        with mock.patch.object(oscompat, "windows", return_value=False):
            self.assertEqual(sc.desktop_dirs({"APPDATA": roaming}),
                             [os.path.join(os.path.expanduser("~"), "Library", "Application Support", "Claude")])


# ─── 창 ─────────────────────────────────────────────────────────────
@unittest.skipUnless(os.name == "nt" or has_cp949_locale(), "이 컴퓨터에 ko_KR.CP949 지역 설정이 없음")
class WindowOnWindows(unittest.TestCase):
    def test_session_start_on_windows_says_the_window_is_mac_only_once_in_utf8(self):
        tmp = support.tmpdir("it-win-", self)
        data = os.path.join(tmp, "data")
        env = cp949_env({"ISSUE_TRACKER_DATA": data, "ISSUE_TRACKER_NOW": NOW, "ISSUE_TRACKER_TEST_PLATFORM": "win32",
                         "ISSUE_TRACKER_WINDOW": "1", "ISSUE_TRACKER_WINDOW_DRY": os.path.join(tmp, "dry.jsonl")})
        import window_launch as wl
        seen = []
        for sid in ("s1", "s2"):
            raw = json.dumps({"session_id": sid, "cwd": tmp, "source": "startup"}).encode("utf-8")
            p = subprocess.run([PY, HOOK, "SessionStart"], input=raw, capture_output=True, env=env, timeout=30)
            self.assertEqual(p.returncode, 0, p.stderr)
            seen.append(json.loads(p.stdout.decode("utf-8") or "{}").get("systemMessage", ""))
        self.assertIn(wl.TEXT_NOT_MAC, seen[0])
        self.assertNotIn(wl.TEXT_NOT_MAC, seen[1])                                # 한 번만
        self.assertFalse(os.path.exists(os.path.join(tmp, "dry.jsonl")))         # 창을 띄우려 하지도 않음

    def test_the_window_tool_and_command_answer_with_one_line(self):
        tmp = support.tmpdir("it-win-", self)
        env = cp949_env({"ISSUE_TRACKER_DATA": os.path.join(tmp, "d"), "ISSUE_TRACKER_TEST_PLATFORM": "win32"})
        import window_launch as wl
        p = subprocess.run([PY, CLI, "window"], capture_output=True, env=env, timeout=30)
        self.assertEqual((p.returncode, p.stdout.decode("utf-8").strip()), (0, wl.TEXT_NOT_MAC))


# ─── 진짜 윈도우에서만(GitHub 윈도우 자동 시험 · 팀원 실기) ─────────────────
@unittest.skipUnless(os.name == "nt", "윈도우에서만 돈다(이 맥에서는 건너뜀)")
class RealWindows(unittest.TestCase):
    def test_this_process_start_time_and_table(self):
        import oscompat
        st = oscompat.proc_start(os.getpid())
        self.assertIsInstance(st, int)
        self.assertLess(abs(st - int(dt.datetime.now(UTC).timestamp())), 24 * 3600)
        self.assertEqual(oscompat.proc_start(os.getpid()), st)            # 같은 프로세스 = 같은 값
        table = oscompat.process_table_windows()
        self.assertIn(os.getpid(), table)
        self.assertEqual(table[os.getpid()][0], os.getppid())
        self.assertTrue(table[os.getpid()][1].lower().startswith("python"), table[os.getpid()])
        self.assertIsNone(oscompat.claude_pid_windows())                  # 자동 시험은 claude 밑에서 돌지 않는다

    def test_a_finished_process_has_no_start_time(self):
        import oscompat
        p = subprocess.Popen([sys.executable, "-c", "pass"])
        p.wait()
        self.assertIsNone(oscompat.proc_start(p.pid))

    def test_the_lock_keeps_a_second_process_out(self):
        import oscompat
        tmp = support.tmpdir("it-win-", self)
        path = os.path.join(tmp, ".lock")
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            oscompat.lock(fd)
            code = textwrap.dedent("""
                import os, sys
                sys.path.insert(0, sys.argv[1])
                import oscompat
                oscompat.LOCK_WAIT = 0.3
                fd = os.open(sys.argv[2], os.O_RDWR)
                try:
                    oscompat.lock(fd)
                    print("got")
                except OSError:
                    print("busy")
            """)
            busy = subprocess.run([sys.executable, "-c", code, LIB, path], capture_output=True, text=True, encoding="utf-8",
                                  timeout=30).stdout.strip()
            oscompat.unlock(fd)
            free = subprocess.run([sys.executable, "-c", code, LIB, path], capture_output=True, text=True, encoding="utf-8",
                                  timeout=30).stdout.strip()
        finally:
            os.close(fd)
        self.assertEqual((busy, free), ("busy", "got"))


# ─── GitHub 윈도우 자동 시험 ───────────────────────────────────────
class WindowsWorkflow(unittest.TestCase):
    PATH = os.path.join(REPO, ".github", "workflows", "windows.yml")

    def test_the_windows_workflow_runs_every_check_on_windows_with_python_39_and_up(self):
        if not os.path.isdir(os.path.join(REPO, ".claude-plugin")):
            self.skipTest("플러그인 폴더만 받은 경우(저장소 .github 없음)")
        text = support.read(self.PATH)
        self.assertIn("windows-latest", text)
        self.assertIn('"3.9"', text)
        self.assertIn('-m unittest discover -s plugins/issue-tracker/checks -p "chk_*.py"', text)
        self.assertIn('-p "chk_windows.py"', text)
        body = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
        for env_name in ("PYTHONUTF8", "PYTHONIOENCODING"):                       # 윈도우 기본 문자 코드 그대로 돌려야 흉내가 아니게 된다
            self.assertNotIn(env_name, body)
        self.assertNotIn("\t", text)


if __name__ == "__main__":
    unittest.main()
