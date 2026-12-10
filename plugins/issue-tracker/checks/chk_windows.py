"""윈도우 시험(2026-12-03) — 이 맥에서 윈도우 꼴을 흉내 내 기록 쪽(훅 · 도구 서버 · 터미널 명령 · 예약 칸)이 막히지 않는지 본다.

이 맥에는 윈도우가 없다. 여기서 보는 것은 「흉내로 확인」이고, 실제 윈도우에서 도는지는 .github/workflows/windows.yml 이나
팀원 실기로만 안다. 흉내 내는 길:
  LaunchCommands      hooks.json 명령이 bash 만 아는 문법(|| · 2>/dev/null · && · $( ))을 쓰지 않고 「; exit 0」 으로 끝난다
                      (윈도우에 Git Bash 가 없으면 Claude Code 가 PowerShell 로 돌린다 · 공식 문서 hooks 「Exec form and shell form」).
                      PreToolUse 는 실패해도 막지 않는다(onFailure continue) · PowerShell 도구도 예약 칸 훅에 닿는다
  KoreanCodePage      LC_ALL=ko_KR.CP949 로 띄운 파이썬은 한국어 윈도우처럼 관(pipe)·파일·하위 프로그램 글을 cp949 로 읽고 쓴다.
                      훅 · 도구 서버 · 터미널 명령 · git 읽기가 그 아래서도 UTF-8 로 주고받는다 · 글 모드 open · text=True 에는 encoding
                      · 글을 내는 대본은 모두 표준 출력을 UTF-8 로 바꾼다
  ChecksOnWindows     시험 파일도 글 모드 open · text=True 에 encoding 을 적는다(윈도우 자동 시험이 cp1252 로 읽다 깨지지 않게)
  LockWithoutFcntl    fcntl 이 없는(윈도우) 파이썬에서 기록 잠금이 msvcrt 로 걸린다(가짜 msvcrt 가 부른 것을 적음) · 남이 잡고 있으면
                      기다렸다 잡고, 끝내 못 잡으면 쓰지 않는다
  LockLimits          잠금 기다림에 상한(LOCK_WAIT)이 있고, 넘으면 잡은 척하지 않고 OSError 를 낸다(가짜 시계)
  ReplaceOnWindows    윈도우는 읽는 쪽이 파일을 열어 둔 사이 바꿔 쓰기(os.replace)가 PermissionError 로 막힌다 → 잠깐 뒤 다시 ·
                      마지막까지 막히면 그 오류를 삼키지 않고 옛 파일을 그대로 둔다
  ProcessesOnWindows  os.kill(번호, 0) 은 윈도우에서 묻기가 아니다(끄거나 Ctrl+C 를 보낸다) → 쓰지 않는다 · os.getuid · ps 없음 ·
                      프로세스 시작 시각 · 훅을 띄운 claude.exe 찾기(가짜 kernel32) · 부모 번호를 다른 프로그램이 다시 쓴 경우
                      (부모가 자식보다 늦게 시작함)는 따라가지 않는다
  PowerShellTimers    PowerShell 도구로 건 Start-Sleep 타이머도 예약 칸에 적힌다 · 위험 글자(| & < > ` { } ( ) @ $ [ ])는 하나만
                      있어도 타이머가 아니다 · 제목의 \n \t 와 낱말 안 # 은 지우지 않는다 · 너무 긴 기다림은 타이머가 아니다
  DesktopAppOnWindows 데스크톱 앱 예약 파일을 윈도우 앱 자료 폴더에서도 찾는다(짐작 · ISSUE_TRACKER_DESKTOP_DIR 로 바꿀 수 있음)
                      · 앱이 켜져 있는지는 「모름」(ps 를 돌리지 않는다)
  AllowNoticeOnce     윈도우는 띄운 claude 의 명령줄을 읽지 않아 이슈 도구를 자동 허용하지 않는다 · 그 안내는 이 컴퓨터에서 한 번만
                      (기록 allow_told) · 맥은 예전 그대로 매번
  WindowOnWindows     창은 맥에서만 · 윈도우는 안내 한 줄(한글이 cp949 에서도 깨지지 않게)
  RealWindows         진짜 윈도우에서만 돈다(맥에서는 건너뜀): kernel32 · msvcrt 를 실제로 부른다
  WindowsWorkflow     GitHub 의 윈도우 자동 시험 파일이 있다(올리기 전에는 돌지 않는다) · 바뀐 것 하나에 한 번만 돈다
다른 시험 파일의 맥 전용 시험(가짜 #!/bin/sh · /bin/sh · 권한 비트 · chmod · 맥 정기 작업 · 맥 창 잠금)은 support.posix_only 로
까닭을 달고 윈도우에서 건너뛴다.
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


def encoding_misses(files, base):
    """글 모드 open · os.fdopen · text=True(universal_newlines) 하위 프로그램 · Path.read_text·write_text 중 encoding 을 안 준 자리."""
    hits = []
    for f in files:
        tree = ast.parse(support.read(f))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            kws = {k.arg: k.value for k in node.keywords if k.arg}
            name = node.func.id if isinstance(node.func, ast.Name) else (
                node.func.attr if isinstance(node.func, ast.Attribute) else "")
            where = "%s:%d" % (os.path.relpath(f, base), node.lineno)
            textish = any(isinstance(kws.get(k), ast.Constant) and kws[k].value is True for k in ("text", "universal_newlines"))
            if textish and "encoding" not in kws:
                hits.append(where + " text=True")
            if name in ("open", "fdopen") and not (isinstance(node.func, ast.Attribute) and name == "open"
                                                   and getattr(node.func.value, "id", "") == "os"):
                mode = node.args[1] if len(node.args) > 1 else kws.get("mode")
                binary = isinstance(mode, ast.Constant) and isinstance(mode.value, str) and "b" in mode.value
                if not binary and "encoding" not in kws:
                    hits.append(where + " " + name)
            if name in ("read_text", "write_text") and "encoding" not in kws:
                hits.append(where + " " + name)
    return hits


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
        # 2026-12-10 부터 PostToolUse 는 matcher 없는 한 묶음(모든 도구 · 「지금 일하는 중」 표시)이다 — PowerShell 도 훅에 온다.
        # 예약 칸에 가는지는 훅 안 schedules.wants 가 가른다(PowerShell 은 타이머 꼴일 때만 · 옛 matcher 목록과 같은 뜻)
        def reaches(tool):
            for g in hooks_spec()["PostToolUse"]:
                m = g.get("matcher", "")
                if not m or m == "*" or (all(ch.isalnum() or ch in "_|" for ch in m) and tool in m.split("|")):
                    return True
            return False
        self.assertTrue(reaches("PowerShell"))
        self.assertTrue(reaches("Bash"))
        import schedules
        self.assertTrue(schedules.wants({"tool_name": "PowerShell", "tool_input": {"command": "Start-Sleep -Seconds 300; echo 알림", "run_in_background": True}}))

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
        self.assertEqual(encoding_misses(plugin_sources(), PLUGIN), [])

    def test_every_script_that_prints_switches_its_output_to_utf8(self):
        """스크립트로 도는 플러그인 파일(__main__)은 표준 출력을 UTF-8 로 바꾼다. 2026-12-03 맥 흉내(LC_ALL=en_US.ISO8859-1 · GitHub
        윈도우 cp1252 와 같이 한글을 못 쓰는 문자 코드)에서 창 자료 입구(feed.py)와 창 켜기(window_launch.py)가 한글 출력에서
        UnicodeEncodeError 로 죽었다(훅 · 도구 서버 · 터미널 명령만 바꿨었다). 출력이 없는 뒤 작업과 PMCC 사본은 뺀다(까닭을 적음)."""
        quiet = {os.path.join("lib", "update_check.py"): "뒤에서 도는 새 판 확인 · 표준 출력을 버린다(DEVNULL)",
                 os.path.join("lib", "connect", "connected.py"): "뒤에서 도는 GitHub 사본 받기 · 표준 출력을 버린다(DEVNULL)",
                 os.path.join("lib", "connect", "vendor", "issue_tree_snapshot.py"): "PMCC 이슈 파일 읽기 규칙의 사본(창 자료 입구가 모듈로만 읽음)"}
        missing = []
        for f in plugin_sources():
            src = support.read(f)
            rel = os.path.relpath(f, PLUGIN)
            if "__main__" in src and "utf8_stdio(" not in src and rel not in quiet:
                missing.append(rel)
        self.assertEqual(missing, [])


class ChecksOnWindows(unittest.TestCase):
    """윈도우 자동 시험은 그 컴퓨터 문자 코드(GitHub 윈도우 = cp1252) 그대로 돈다(PYTHONUTF8 없이 · WindowsWorkflow).
    시험이 한글을 encoding 없이 하위 프로그램에 넘기거나 파일에 쓰고 읽으면, 플러그인이 맞아도 시험이 깨진다
    (2026-12-03 맥 흉내 LC_ALL=en_US.ISO8859-1 실측: 전체 951 중 235 실패 · 대부분 하위 프로그램 입력을 지역 문자 코드로 씀)."""
    def test_every_check_file_names_its_encoding_too(self):
        files = sorted(os.path.join(HERE, n) for n in os.listdir(HERE) if n.endswith(".py"))
        self.assertEqual(encoding_misses(files, HERE), [])

    def test_mac_only_checks_are_skipped_only_on_windows(self):
        """맥 전용 시험의 건너뛰기 스위치(support.posix_only)는 진짜 윈도우에서만 켜진다. 맥에서 켜지면 그 시험들이 조용히 안 돈다."""
        self.assertEqual(support.ON_WINDOWS, os.name == "nt")
        skipped = []

        class Probe(unittest.TestCase):
            @support.posix_only("시험용")
            def test_probe(self):
                skipped.append("ran")
        r = unittest.TestResult()
        Probe("test_probe").run(r)
        self.assertEqual((skipped, len(r.skipped)), ([], 1) if os.name == "nt" else (["ran"], 0))


# ─── 잠금 · 바꿔 쓰기 ───────────────────────────────────────────────
FAKE_MSVCRT = textwrap.dedent("""
    import json, os, sys, types
    import subprocess, tempfile, shlex, glob   # 표준 모듈은 가짜를 넣기 전에(파이썬 3.11 subprocess 는 msvcrt 가 읽히면 윈도우로 본다)
    log = sys.argv[1]
    fails = int(os.environ.get("FAKE_LOCK_FAILS") or 0)   # 남이 쥔 잠금 흉내: 처음 N 번 걸기는 실패(-1 = 늘 실패 · 윈도우 LK_NBLCK 는 OSError)
    tried = []
    m = types.ModuleType("msvcrt")
    m.LK_UNLCK, m.LK_LOCK, m.LK_NBLCK, m.LK_RLCK, m.LK_NBRLCK = 0, 1, 2, 3, 4
    def locking(fd, mode, nbytes):
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps([mode, nbytes, os.lseek(fd, 0, os.SEEK_CUR)]) + "\\n")
        if mode == m.LK_NBLCK:
            tried.append(1)
            if fails < 0 or len(tried) <= fails:
                raise OSError(36, "Resource deadlock avoided")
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

    def run_child(self, body, fails=0, out=None):
        code = FAKE_MSVCRT + textwrap.dedent(body)
        env = dict(os.environ, FAKE_LOCK_FAILS=str(fails))
        p = subprocess.run([PY, "-c", code, self.log, LIB, os.path.join(LIB, "connect"), self.data], capture_output=True,
                           text=True, encoding="utf-8", timeout=30, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        if out is not None:
            out.append(p.stdout.strip())
        try:
            with open(self.log, encoding="utf-8") as fh:
                return [json.loads(l) for l in fh if l.strip()]
        except OSError:
            return []

    def test_a_busy_lock_is_waited_for_and_the_write_still_happens(self):
        """가짜가 실패하는 길(반증 1회차 R3-1): 남이 쥔 잠금은 놓을 때까지 다시 걸어 본다 · 같은 자리(첫 바이트)를 · 그 뒤 쓴다."""
        calls = self.run_child("""
            import issues_core as ic
            with ic.Store(sys.argv[4]).tx() as db:
                db["welcomed"] = "2026-12-03T00:00:00+00:00"
        """, fails=2)
        self.assertEqual([c[0] for c in calls], [2, 2, 2, 0])
        self.assertTrue(all(c[1] == 1 and c[2] == 0 for c in calls), calls)
        with open(os.path.join(self.data, "issues.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["welcomed"], "2026-12-03T00:00:00+00:00")

    def test_a_lock_that_never_frees_gives_up_and_skips_the_write(self):
        """LOCK_WAIT 를 넘기면 OSError(그 쓰기는 하지 않는다 · 훅은 그 사건 하나를 놓친다 · 1단계 「새로 만들 수 있는 오류」 1)."""
        said = []
        calls = self.run_child("""
            import issues_core as ic
            import schedules as sc
            ic.oscompat.LOCK_WAIT = 0.3
            ic.oscompat.LOCK_PAUSE = 0.01
            for name, opener in (("issues", lambda: ic.Store(sys.argv[4]).tx()), ("schedules", lambda: sc.tx(sys.argv[4]))):
                try:
                    with opener() as db:
                        db["x"] = 1
                    print(name, "written")
                except OSError:
                    print(name, "skipped")
        """, fails=-1, out=said)
        self.assertEqual(said, ["issues skipped\nschedules skipped"])
        self.assertGreater(len(calls), 2)                                    # 한 번에 포기하지 않고 다시 걸어 봤다
        self.assertEqual({c[0] for c in calls}, {2, 0})                      # 풀기는 그래도 부른다(못 건 잠금 · 닫으면 풀림)
        self.assertFalse(os.path.exists(os.path.join(self.data, "issues.json")))
        self.assertFalse(os.path.exists(os.path.join(self.data, "schedules.json")))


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


class LockLimits(unittest.TestCase):
    """잠금의 시간 상한(반증 1회차 변이 M03 · M04 생존): 이 프로세스 안에서 가짜 msvcrt · 가짜 시계로 본다."""
    def setUp(self):
        import oscompat
        self.oc = oscompat
        tmp = support.tmpdir("it-win-", self)
        self.fd = os.open(os.path.join(tmp, ".lock"), os.O_RDWR | os.O_CREAT, 0o600)
        self.addCleanup(os.close, self.fd)
        self.calls = []

    def fake(self, fails):
        calls = self.calls

        def locking(fd, mode, nbytes):
            calls.append((mode, nbytes, os.lseek(fd, 0, os.SEEK_CUR)))
            if len(calls) > 5000:
                raise RuntimeError("시간 상한 없이 끝없이 다시 걸었다")
            if mode == 2 and (fails < 0 or sum(1 for c in calls if c[0] == 2) <= fails):
                raise OSError(36, "Resource deadlock avoided")
        import types
        m = types.SimpleNamespace(LK_UNLCK=0, LK_LOCK=1, LK_NBLCK=2, locking=locking)
        return m

    def patched(self, fails, clock=None):
        stack = [mock.patch.object(self.oc, "fcntl", None), mock.patch.object(self.oc, "msvcrt", self.fake(fails)),
                 mock.patch.object(self.oc.time, "sleep")]
        if clock:
            stack.append(mock.patch.object(self.oc.time, "monotonic", clock))
        import contextlib
        es = contextlib.ExitStack()
        for s in stack:
            es.enter_context(s)
        return es

    def test_the_lock_tries_again_while_another_holds_it(self):
        with self.patched(3):
            self.oc.lock(self.fd)
            self.oc.unlock(self.fd)
        self.assertEqual([c[0] for c in self.calls], [2, 2, 2, 2, 0])
        self.assertTrue(all(c[1:] == (1, 0) for c in self.calls), self.calls)

    def test_past_the_wait_limit_the_lock_raises_instead_of_pretending(self):
        t = [0.0]

        def clock():                     # 부를 때마다 1초씩 간다
            t[0] += 1.0
            return t[0]
        with self.patched(-1, clock):
            with self.assertRaises(OSError):
                self.oc.lock(self.fd)
        n = sum(1 for c in self.calls if c[0] == 2)
        self.assertGreater(n, 1)
        self.assertLessEqual(n, int(self.oc.LOCK_WAIT) + 2)                 # 상한(30초) 안에서 멈춘다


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

    def test_after_the_last_try_the_refusal_is_raised_not_swallowed(self):
        """반증 1회차 변이 M05 생존: 20번 다 막혀도 조용히 넘어가면 「썼다」고 믿은 채 기록이 빠진다 → 마지막 거절은 그대로 올린다."""
        import oscompat
        tries = []

        def refuse(src, dst):
            tries.append(dst)
            raise PermissionError(13, "being used by another process")
        with mock.patch.object(oscompat, "windows", return_value=True), mock.patch.object(oscompat.os, "replace", refuse), \
                mock.patch.object(oscompat.time, "sleep"):
            with self.assertRaises(PermissionError):
                oscompat.replace("a.tmp", "a.json")
        self.assertEqual(len(tries), oscompat.REPLACE_TRIES)

    def test_a_store_write_that_is_refused_every_time_leaves_the_old_file_and_no_scraps(self):
        import issues_core as ic
        import oscompat
        tmp = support.tmpdir("it-win-", self)
        store = ic.Store(os.path.join(tmp, "d"))
        with store.tx() as db:
            db["welcomed"] = "2026-12-01T00:00:00+00:00"

        def refuse(src, dst):
            raise PermissionError(13, "being used by another process")
        with mock.patch.object(oscompat, "windows", return_value=True), mock.patch.object(oscompat.os, "replace", refuse), \
                mock.patch.object(oscompat.time, "sleep"):
            with self.assertRaises(PermissionError):
                with store.tx() as db:
                    db["welcomed"] = "2026-12-03T00:00:00+00:00"
        self.assertEqual(store.load()["welcomed"], "2026-12-01T00:00:00+00:00")
        self.assertEqual([n for n in os.listdir(store.dir) if n.startswith(".issues-")], [])   # 임시 파일을 남기지 않음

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

    def test_a_reused_parent_number_is_not_followed(self):
        """윈도우는 부모가 끝나도 자식의 부모 번호(th32ParentProcessID)가 그대로 남는다. 그 번호를 나중에 뜬 다른 claude.exe 가
        다시 쓰면 타이머가 엉뚱한 세션에 묶인다(반증 1회차 R3-3). 부모가 자식보다 늦게 떴으면 사슬이 끊긴 것으로 본다
        (시작 시각 비교 · 같은 초는 이어진 것으로 · 시각을 모르면 예전처럼 따라간다)."""
        import oscompat
        chain = {10: (11, "python.exe"), 11: (14, "bash.exe"), 14: (2, "claude.exe")}
        ok = {10: 100, 11: 99, 14: 98}
        self.assertEqual(oscompat.walk_to_claude(chain, 11, start_of=ok.get, child=10), 14)
        self.assertIsNone(oscompat.walk_to_claude(chain, 11, start_of={10: 100, 11: 99, 14: 150}.get, child=10))   # 14 번 = 11 보다 늦게 뜬 다른 프로그램
        self.assertIsNone(oscompat.walk_to_claude(chain, 11, start_of={10: 100, 11: 120, 14: 98}.get, child=10))   # 훅의 부모 자리부터
        self.assertIsNone(oscompat.walk_to_claude(chain, 11, start_of={10: 100, 11: 90, 14: 95}.get, child=10))    # 위 고리는 바로 아래
        # 고리와 견준다: 14 번(95)은 훅(100)보다 먼저지만 11 번(90)보다 늦게 떴다 = 번호를 다시 쓴 것(재검증 2회차 X02)
        self.assertIsNone(oscompat.walk_to_claude(chain, 11, start_of={10: 100, 14: 150}.get, child=10))    # 모르는 고리는 건너 그 아래와
        self.assertEqual(oscompat.walk_to_claude(chain, 11, start_of={10: 100, 11: 100, 14: 100}.get, child=10), 14)   # 같은 초
        self.assertEqual(oscompat.walk_to_claude(chain, 11, start_of={10: 100, 14: 98}.get, child=10), 14)   # 11 번 시각 모름
        self.assertEqual(oscompat.walk_to_claude(chain, 11), 14)                   # 시각을 안 주면 예전 그대로

    def test_the_windows_claude_finder_compares_start_times(self):
        import oscompat
        t = dt.datetime(2026, 12, 3, 9, 30, 0, tzinfo=UTC)
        procs = {10: (11, "python.exe"), 11: (14, "bash.exe"), 14: (2, "claude.exe")}
        k = FakeKernel32(procs=procs, start={10: filetime(t + dt.timedelta(seconds=2)), 11: filetime(t + dt.timedelta(seconds=1)),
                                             14: filetime(t + dt.timedelta(seconds=60))}, alive={10, 11, 14})
        with mock.patch.object(oscompat.os, "getppid", return_value=11), mock.patch.object(oscompat.os, "getpid", return_value=10):
            self.assertIsNone(oscompat.claude_pid_windows(k32=k))                  # 14 번은 사슬보다 늦게 뜬 claude
            k.start[14] = filetime(t)
            self.assertEqual(oscompat.claude_pid_windows(k32=k), 14)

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

    def test_each_risky_character_alone_stops_a_powershell_timer(self):
        """반증 1회차 변이 M11 · M13 생존: 관(|) · & · 넘겨주기(< >)를 거르는지 시험이 안 봤다. 글자 하나만 다른 명령으로 하나씩 본다
        (그 글자를 거르지 않으면 echo 머리라 타이머로 잡히는 꼴)."""
        import schedules as sc
        self.assertEqual(sc.timer_secs_ps("Start-Sleep 120; echo 회의자료"), 120)              # 대조: 위험 글자 없음
        for ch in "|&<>`{}()@$[]":
            cmd = "Start-Sleep 120; echo 회의" + ch + "자료"
            self.assertIsNone(sc.timer_secs_ps(cmd), cmd)

    def test_a_backtick_or_dollar_inside_double_quotes_stops_a_timer_but_single_quotes_are_plain(self):
        """반증 1회차 변이 M14 생존: 큰따옴표 안 백틱(PowerShell 이스케이프 · `n 등)과 $(값 넣기)는 울릴 글을 모르게 한다.
        작은따옴표 안은 PowerShell 에서 글자 그대로다."""
        import schedules as sc
        self.assertIsNone(sc.timer_secs_ps('Start-Sleep 120; Write-Host "회의`n자료"'))
        self.assertIsNone(sc.timer_secs_ps('Start-Sleep 120; Write-Host "회의 $env:USERNAME"'))
        self.assertEqual(sc.timer_secs_ps("Start-Sleep 120; Write-Host '회의 $5 `n 자료'"), 120)

    def test_powershell_titles_keep_backslashes_and_a_hash_inside_a_word(self):
        """반증 1회차 R4: PowerShell 은 역슬래시가 글자다(이스케이프는 백틱) → 윈도우 경로의 \\n · \\t 를 지우지 않는다.
        PowerShell 주석은 낱말 첫머리의 # 부터다 → 낱말 안 #(회의#3)은 글자로 둔다."""
        import schedules as sc
        self.assertEqual(sc.tell_text_ps("Start-Sleep 120; Write-Host '경로 C:\\new\\table 확인'"), "경로 C:\\new\\table 확인")
        self.assertEqual(sc.tell_text_ps("Start-Sleep 120; Write-Host 회의#3 시작"), "회의#3 시작")
        self.assertEqual(sc.tell_text_ps("Start-Sleep 120; Write-Host '#3 회의 시작'"), "#3 회의 시작")       # 따옴표 안 # 은 글자
        self.assertEqual(sc.tell_text_ps("Start-Sleep 120; Write-Host 회의 자료 #메모 남김"), "회의 자료")     # 낱말 첫머리 # 부터 주석
        self.assertEqual(sc.tell_text_ps("Start-Sleep 120 #기다림\nWrite-Host 점검 시간입니다"), "점검 시간입니다")
        self.assertEqual(sc.timer_secs_ps("Start-Sleep 120 #기다림\nWrite-Host 점검 시간입니다"), 120)
        self.assertEqual(sc.tell_text("sleep 120; echo 'a\\nb 회의 자료 확인'"), "a b 회의 자료 확인")    # Bash echo 는 그대로(\\n 은 줄바꿈 꼴)

    def test_a_wait_too_long_for_a_timer_is_not_one_and_does_not_break_the_hook(self):
        """반증 1회차 R4: 기다림 값이 아주 크면 울릴 시각 계산(timedelta)이 OverflowError 로 터져 그 기록이 빠졌다(Bash · PowerShell 둘 다).
        상한(TIMER_MAX_SECS) 위는 타이머로 보지 않는다 · 상한까지는 그대로 타이머."""
        import schedules as sc
        data = os.path.join(support.tmpdir("it-win-", self), "d")
        huge = ("99999999999999", "9" * 400, str(sc.TIMER_MAX_SECS + 1))
        for n in huge:
            for tool, cmd in (("Bash", "sleep %s; echo 회의 자료 알림" % n), ("PowerShell", "Start-Sleep %s; Write-Host '회의 자료 알림'" % n),
                              ("PowerShell", "Start-Sleep -Milliseconds %s000; Write-Host '회의 자료 알림'" % n)):
                self.assertIsNone(sc.timer_secs_ps(cmd) if tool == "PowerShell" else sc.timer_secs(cmd), cmd)
                self.assertIsNone(sc.post_tool(data, ps_payload(cmd, tool_name=tool), env={}, at=T0, pid=0), cmd)
        self.assertIsNone(sc.timer_secs("sleep %d; sleep %d; echo 회의 자료 알림" % (sc.TIMER_MAX_SECS, 60)))   # 합이 상한 위
        self.assertEqual(sc.timer_secs("sleep %d; echo 회의 자료 알림" % sc.TIMER_MAX_SECS), sc.TIMER_MAX_SECS)
        self.assertEqual(sc.timer_secs_ps("Start-Sleep %d; Write-Host '회의 자료 알림'" % sc.TIMER_MAX_SECS), sc.TIMER_MAX_SECS)
        self.assertIsNone(sc.post_tool(data, ps_payload("Start-Sleep %d; Write-Host '회의 자료 알림'" % sc.TIMER_MAX_SECS),
                                       env={}, at=T0, pid=0))
        self.assertEqual([it["secs"] for it in sc.load(data)["items"].values()], [float(sc.TIMER_MAX_SECS)])

    def test_a_powershell_command_that_is_not_a_timer_writes_nothing_even_where_bash_rules_would(self):
        """반증 1회차 변이 M17 생존: PowerShell 은 타이머만 본다(맥 정기 작업 · 바깥 예약 일깨움은 Bash 꼴 규칙). 같은 글을 Bash 로
        주면 맥 정기 작업 줄이 생기는 명령으로 본다(이 시험이 무는 것을 보이려고)."""
        import schedules as sc
        data = os.path.join(support.tmpdir("it-win-", self), "d")
        cmd = "launchctl load -w /Users/tester/Library/LaunchAgents/kr.example.nightly.plist"
        self.assertFalse(sc.wants(ps_payload(cmd, bg=False)))
        self.assertIsNone(sc.post_tool(data, ps_payload(cmd, bg=False), env={}, at=T0, pid=0))
        self.assertFalse(os.path.exists(os.path.join(data, "schedules.json")))
        sc.post_tool(data, ps_payload(cmd, bg=False, tool_name="Bash"), env={}, at=T0, pid=0)
        self.assertEqual([it["kind"] for it in sc.load(data)["items"].values()], ["mac"])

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

    def test_on_windows_whether_the_app_runs_is_unknown_and_ps_is_not_run(self):
        """반증 1회차 변이 M20 생존: 윈도우에는 ps 가 없고 앱 본체(Claude.exe)와 claude.exe 를 이름으로 못 가른다 → 모름(None).
        ps 를 부르지도 않는다(부르면 이 시험이 실패)."""
        import oscompat
        import schedules as sc

        def no_ps(*a, **k):
            raise AssertionError("윈도우에서 ps 를 불렀다: %r" % (a,))
        with mock.patch.object(oscompat, "windows", return_value=True), mock.patch.object(sc.subprocess, "run", no_ps):
            self.assertIsNone(sc.app_running())
        self.assertTrue(sc.app_running("/Applications/Claude.app/Contents/MacOS/Claude\n"))   # 글을 주면 운영체제와 상관없이 그 글로


# ─── 승인 창 안내는 한 번만(윈도우) ─────────────────────────────────
# 훅을 윈도우처럼 돌린다: oscompat.windows() 를 참으로 · 훅을 띄운 claude 명령줄은 못 읽음(launch_info 없음 · 윈도우는 늘 그렇다).
# 맥 쪽 대조(os_name=mac)도 명령줄은 못 읽게 한다(이 시험을 claude 밑에서 돌려도 같은 답이 나오게).
WIN_HOOK = textwrap.dedent("""
    import runpy, sys
    sys.path[:0] = [sys.argv[1], sys.argv[2]]
    import oscompat
    import issues_core as ic
    oscompat.windows = (lambda: True) if sys.argv[5] == "win" else (lambda: False)   # 맥 흉내는 진짜 윈도우에서도 맥 길로(재검증 2회차 크리티컬)
    ic.launch_info = lambda limit=3: None
    sys.argv = [sys.argv[3], sys.argv[4]]
    runpy.run_path(sys.argv[0], run_name="__main__")
""")


class AllowNoticeOnce(unittest.TestCase):
    """윈도우에서는 훅을 띄운 claude 명령줄을 읽지 못해(issues_core.launch_info 가 늘 None) 이슈 도구 자동 허용이 늘 꺼진다.
    그 까닭 한 줄이 세션마다 · 이슈 도구를 쓸 때마다 나왔다(1단계 발견 1 · PM 판정 크리티컬 ②) → 윈도우는 한 번만
    (기록 파일에 보인 때 allow_told 를 남김). 허용 판정은 그대로: 그 뒤로는 아무 말 없이 평소 승인 창(allow 를 내지 않는다).
    맥은 그대로(낯선 실행기에서 명령줄을 못 읽으면 매번 알린다 · 같은 이름 서버 경고도 매번)."""
    TOOL = "mcp__plugin_issue-tracker_tracker__issue_new"

    def setUp(self):
        self.tmp = support.tmpdir("it-win-", self)
        self.data = os.path.join(self.tmp, "data")
        self.work = os.path.join(self.tmp, "app")
        os.makedirs(self.work)

    def run_hook(self, event, payload, os_name, **kw):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": NOW, "ISSUE_TRACKER_WINDOW": "0",
                    "ISSUE_TRACKER_UPDATE_CHECK": "0", "CLAUDE_PROJECT_DIR": self.work})
        env.update(kw)
        p = subprocess.run([PY, "-c", WIN_HOOK, LIB, os.path.join(LIB, "connect"), HOOK, event, os_name],
                           input=json.dumps(payload, ensure_ascii=False).encode("utf-8"), capture_output=True, env=env,
                           cwd=self.work, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.decode("utf-8") or "{}")

    def start(self, sid, os_name="win", **kw):
        return self.start_out(sid, os_name, **kw).get("systemMessage", "")

    def start_out(self, sid, os_name="win", **kw):
        return self.run_hook("SessionStart", {"session_id": sid, "cwd": self.work, "source": "startup"}, os_name, **kw)

    def pre(self, os_name="win", **kw):
        return self.run_hook("PreToolUse", {"session_id": "s1", "cwd": self.work, "tool_name": self.TOOL, "tool_input": {}},
                             os_name, **kw)

    def told(self):
        try:
            with open(os.path.join(self.data, "issues.json"), encoding="utf-8") as fh:
                return json.load(fh).get("allow_told")
        except OSError:
            return None

    def test_windows_tells_it_once_then_stays_quiet_and_still_never_allows(self):
        first = self.start("s1")
        self.assertIn("명령줄을 읽지 못해", first)
        self.assertIn("한 번만", first)
        self.assertTrue(self.told())
        self.assertNotIn("명령줄", self.start("s2"))
        for _ in range(2):
            self.assertEqual(self.pre(), {})                 # 아무 말 없이 평소 승인 창 · allow 를 내지 않는다

    def test_on_windows_a_tool_call_before_any_session_start_tells_it_once(self):
        out = self.pre()
        self.assertIn("명령줄을 읽지 못해", out.get("systemMessage", ""))
        self.assertNotIn("hookSpecificOutput", out)          # 허용하지 않는다
        self.assertEqual(self.pre(), {})
        self.assertNotIn("명령줄", self.start("s1"))

    def test_on_a_mac_that_cannot_read_the_launch_it_still_tells_every_time(self):
        for sid in ("s1", "s2"):
            said = self.start(sid, "mac")
            self.assertIn("명령줄을 읽지 못해", said)
            self.assertIn("ISSUE_TRACKER_AUTOALLOW=0", said)                  # 맥은 끄는 법을 함께 적는다(윈도우 글과 다름)
        for _ in range(2):
            out = self.pre("mac")
            self.assertIn("명령줄을 읽지 못해", out.get("systemMessage", ""))
            self.assertNotIn("hookSpecificOutput", out)
        self.assertIsNone(self.told())

    def test_with_auto_allow_turned_off_nothing_is_said_or_marked(self):
        self.assertNotIn("명령줄", self.start("s1", ISSUE_TRACKER_AUTOALLOW="0"))
        self.assertEqual(self.pre(ISSUE_TRACKER_AUTOALLOW="0"), {})
        self.assertIsNone(self.told())
        self.assertIn("명령줄을 읽지 못해", self.start("s2"))                     # 다시 켜면 그때 한 번

    def test_a_headless_session_does_not_use_up_the_one_time_notice(self):
        """사람이 안 보는 세션(claude -p 등)이 그 한 번을 써 버리면 팀원은 승인 창이 왜 뜨는지 끝내 못 본다(자기 리뷰 2026-12-03).
        헤드리스는 글은 내되(맥과 같이) 보인 표시는 남기지 않는다 · 다음 사람 세션에서 한 번."""
        for _ in range(2):
            self.assertIn("명령줄을 읽지 못해", self.start("h1", CLAUDE_CODE_ENTRYPOINT="sdk-cli"))
            self.assertIn("명령줄을 읽지 못해", self.pre(CLAUDE_CODE_ENTRYPOINT="sdk-cli").get("systemMessage", ""))
        self.assertIsNone(self.told())
        self.assertIn("명령줄을 읽지 못해", self.start("s1", CLAUDE_CODE_ENTRYPOINT="cli"))
        self.assertTrue(self.told())
        self.assertNotIn("명령줄", self.start("s2", CLAUDE_CODE_ENTRYPOINT="cli"))

    def test_when_the_mark_cannot_be_written_the_notice_is_said_every_time(self):
        """표시를 못 남기면(기록 자리가 파일이라 못 씀) 말을 아끼지 않고 매번 낸다 — 못 알리는 쪽보다 되풀이하는 쪽(재검증 2회차 X07).
        맥은 「경로 중간이 파일」을 NotADirectoryError(깨진 기록 길)로, 윈도우는 FileNotFoundError(처음 세션 길)로 알린다
        (2026-12-03 진짜 윈도우 자동 시험 빨강) — 두 길 모두 말해야 한다."""
        with open(self.data, "w", encoding="utf-8") as fh:
            fh.write("폴더가 아니라 파일")
        self.says_every_time()

    def test_when_the_first_session_cannot_write_the_hook_still_speaks(self):
        """처음 세션에 기록 파일을 만들어 두는 쓰기가 실패해도(잠금 파일 자리에 폴더) 세션 시작 글이 통째로 사라지지 않는다.
        플랫폼과 상관없이 같은 길(기록 파일 없음 → 처음 세션 쓰기)을 탄다 — 윈도우 자동 시험 빨강의 원인을 맥에서도 본다."""
        os.makedirs(os.path.join(self.data, ".lock"))
        self.says_every_time()

    def says_every_time(self):
        for sid in ("s1", "s2"):
            self.assertIn("명령줄을 읽지 못해", self.start(sid))
        for _ in range(2):
            out = self.pre()
            self.assertIn("명령줄을 읽지 못해", out.get("systemMessage", ""))
            self.assertNotIn("hookSpecificOutput", out)

    def app_first_line(self, sid):
        out = self.start_out(sid, CLAUDE_CODE_ENTRYPOINT="claude-desktop")
        ctx = (out.get("hookSpecificOutput") or {}).get("additionalContext") or ""
        return ctx.split("\n\n")[0] if ctx.startswith("[이슈 추적기 · 첫 답 첫머리") else "", out.get("systemMessage", "")

    def test_in_the_app_the_one_time_notice_rides_on_claudes_first_answer(self):
        """앱 Code 화면은 사람 화면 글(systemMessage)을 「Claude Code 알림」으로 접는다(2026-12-01 맥 실측 · hook.py 머리글).
        그 한 번을 접힌 글로만 쓰면 윈도우 앱 사용자는 못 본 채 지나간다(재검증 2회차 발견 5) → 처음 안내·잊힘 알림과 같이
        Claude 첫 답 첫머리 한 줄로도 넘긴다. 그 한 번만이다."""
        first, said = self.app_first_line("a1")
        self.assertIn("명령줄을 읽지 못해", first)
        self.assertIn("명령줄을 읽지 못해", said)                          # 접힌 화면 글에도 그대로(터미널과 같은 글)
        self.assertTrue(self.told())
        first, said = self.app_first_line("a2")
        self.assertNotIn("명령줄", first + said)
        self.assertEqual(self.pre(CLAUDE_CODE_ENTRYPOINT="claude-desktop"), {})   # 알린 뒤에는 조용히 평소 승인 창

    def test_in_the_app_a_compacted_session_leaves_the_one_time_for_a_new_session(self):
        """대화 중 요약(compact) 때 다시 도는 세션 시작은 첫 답이 없어 첫머리로 못 넘긴다 → 앱에서는 그때 한 번을 쓰지 않는다."""
        out = self.run_hook("SessionStart", {"session_id": "c1", "cwd": self.work, "source": "compact"}, "win",
                            CLAUDE_CODE_ENTRYPOINT="claude-desktop")
        self.assertNotIn("첫 답 첫머리", (out.get("hookSpecificOutput") or {}).get("additionalContext") or "")
        self.assertIsNone(self.told())
        self.assertIn("명령줄을 읽지 못해", self.app_first_line("a1")[0])
        self.assertTrue(self.told())

    def test_in_the_app_a_tool_call_says_it_but_leaves_the_one_time_for_the_first_answer(self):
        """앱에서 도구 호출 때 낸 글(접혀 보일 수 있음)은 그 한 번을 쓰지 않는다 — 다음 세션 첫 답 첫머리에 한 번 실린다."""
        out = self.pre(CLAUDE_CODE_ENTRYPOINT="claude-desktop")
        self.assertIn("명령줄을 읽지 못해", out.get("systemMessage", ""))
        self.assertNotIn("hookSpecificOutput", out)
        self.assertIsNone(self.told())
        self.assertIn("명령줄을 읽지 못해", self.app_first_line("a1")[0])
        self.assertTrue(self.told())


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
        for line in (l.strip() for l in text.splitlines()):
            if line.startswith("run:") and "-m unittest" in line:              # 건너뛴 시험의 까닭이 자동 시험 기록에 남게(재검증 2회차 발견 6)
                self.assertTrue(line.endswith(" -v"), line)
        body = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
        for env_name in ("PYTHONUTF8", "PYTHONIOENCODING"):                       # 윈도우 기본 문자 코드 그대로 돌려야 흉내가 아니게 된다
            self.assertNotIn(env_name, body)
        self.assertNotIn("\t", text)
        self.assertNotIn("continue-on-error", body)                               # 실패를 숨기지 않는다(맥 전용 시험은 사유를 달아 건너뜀)

    def test_each_change_runs_once(self):
        """push 와 pull_request 를 둘 다 아무 가지에나 걸면 같은 저장소의 PR 은 두 번 돈다(반증 1회차 R5).
        main 에 올린 것 · PR · 손으로 돌리기 세 길만."""
        if not os.path.isdir(os.path.join(REPO, ".claude-plugin")):
            self.skipTest("플러그인 폴더만 받은 경우(저장소 .github 없음)")
        lines = [l.rstrip() for l in support.read(self.PATH).splitlines() if l.strip() and not l.lstrip().startswith("#")]
        start = lines.index("on:")
        block = []
        for l in lines[start + 1:]:
            if not l.startswith(" "):
                break
            block.append(l.strip())
        self.assertEqual(block, ["push:", "branches: [main]", "pull_request:", "workflow_dispatch:"])


if __name__ == "__main__":
    unittest.main()
