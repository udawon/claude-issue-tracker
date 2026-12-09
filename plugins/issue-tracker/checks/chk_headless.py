"""자동 작업(헤드리스) 시험 — 다른 프로그램이 띄운 Claude 세션에서는 이슈를 만들지 않는다(원님 기준 Q7 · 2026-12-03:
「다른 프로그램이 띄운 자동 작업(헤드리스)에서는 이슈를 만들지 않는다(띄운 쪽 장부가 기록)」).

왜(2026-12-09 조사 · ISS-2026-12-09-tracker-self-organize): 0.8.0 뒤 Mindshare 가 띄운 자동 작업(진입점 sdk-cli · claude -p)이
이 추적기 기록에 이슈 7건을 만들었다. 규칙 글을 싣는 네 자리(세션 시작 · 매 말 · issue_new 도구 설명 · 서버 안내)에 자동 작업을
거르는 조건이 없었고, 만드는 길(도구 · 터미널 명령 · 연결 「예」)도 막지 않았다. 규칙 글만으로는 못 막는다 — 모델은 자기가 자동 작업
안에 있는지 모른다(2026-12-03 실험 H1·H2: 규칙을 바꿔도 2/2 만듦).

가르는 값 둘(lib/issues_core.headless):
  ① 이 훅 · 도구 서버 · 터미널 명령을 띄운 claude 의 명령줄(launch_mode · 셸만 건너 위로 올라가 처음 만난 claude):
     -p · --print · mcp serve = 「print」 → 자동 작업 / -p 도 SDK 통로도 없음 = 「tty」(대화형) → 사람 /
     --input-format stream-json · --sdk-url = 「stream」(앱 Code 화면과 SDK 프로그램이 같이 씀) → ② 로 가름 / 못 읽음(None) → ② 로 가름
  ② 진입점 CLAUDE_CODE_ENTRYPOINT(HEADLESS_ENTRIES): sdk-cli · sdk-ts · sdk-py · mcp · claude-code-github-action · bench 만 자동 작업.
     진입점이 비었으면 Claude Code 밖(사람이 터미널에서 친 명령 · 시험)이라 사람.
  ① 이 먼저인 까닭(검증 2026-12-09 · 커밋 a6c17d3 반증): 진입점은 물려받는 값이다. Claude Code 2.1.332 는 값이 이미 있으면 두고
  cli 일 때만 -p 에서 sdk-cli 로 바꾼다 — 앱 Code 화면 안에서 띄운 claude -p 는 claude-desktop 을 물려받아 사람으로 보였고(깨짐 A),
  자동 작업이 띄운 터미널에서 사람이 연 claude 는 sdk-cli 를 물려받아 걸러졌다(깨짐 B).

  Entrypoints   ② 만으로 가를 때(① 을 못 읽을 때)의 값마다 가름 · 시험용 예외 · 자동 작업이면 규칙 자리가 빈다 · 다른 목록과의 관계
  RunMode       ① 명령줄 낱말 → print · stream · tty(Claude Code 의 비대화형 판정 c() 와 같은 낱말 · -- 뒤는 말 · 앱이 띄우는 꼴)
  Decision      ① × ② 판정 표(검증 보고 주장 1의 8줄 · 앱 Code 화면 · SDK 프로그램 · 못 읽음 · 진입점 없음)
  LaunchChain   실제 꼴로: 이름이 claude 인 프로세스 밑 셸에서 훅 · 터미널 명령 · 도구 서버를 띄워 8줄을 끝까지(맥 · 리눅스)
  HookRules     세션 시작 · 매 말에 규칙 글과 열린 목록이 안 실림(사람 화면은 그대로 실림 · 헛거름 없음)
  ServerRules   서버 안내 · issue_new 도구 설명에 규칙이 안 실림 · issue_new 는 만들지 않고 한 줄 · issue_list 는 그대로
  ConnectAnswer 자동 작업에서 issue_connect 에 고른 값을 주면 고르지 않고 한 줄(「알아서 만든다」고 답하지 않음 · 연결 기억 그대로)
  CliNew        터미널 명령 new 는 만들지 않고 한 줄(종료 2) · list 는 그대로
"""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)   # 변이 시험용 덮어쓰기
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "lib", "connect"))

import support as F  # noqa: E402
import issues_core as ic  # noqa: E402
import registry  # noqa: E402
from chk_desktop import DeskBase  # noqa: E402  훅 · 도구 서버를 실제 꼴로 부르는 도우미(시험 없음)
from chk_entry import under  # noqa: E402  이름 붙인 셸을 겹쳐 「claude → 셸 → 훅」 사슬을 만드는 도우미

PY = sys.executable
HOOK = os.path.join(PLUGIN, "hooks", "hook.py")
SERVER = os.path.join(PLUGIN, "mcp", "server.py")
CLI = os.path.join(PLUGIN, "bin", "issue-tracker")
RULE_HEAD = "[이슈 추적기 · 이슈 자동 정리]"          # 규칙 전문의 머리(issues_core.guide_text)
SHORT_HEAD = "[이슈 추적기] 사용자가 맡긴 새 일이면"     # 매 말 짧은 규칙의 머리(issues_core.short_text)
LIST_HEAD = "(app)의 열린 이슈"                          # 이 폴더의 열린 목록(issues_core.open_list_text)
ALL_PLACES = "desc,start,turn,mcp"

MACHINE = ("sdk-cli", "sdk-ts", "sdk-py", "mcp", "claude-code-github-action", "bench")
PEOPLE = ("cli", "claude-desktop", "claude-desktop-3p", "claude-vscode", "local-agent", "")

DESKTOP_ARGS = ("--output-format", "stream-json", "--verbose", "--input-format", "stream-json")   # 앱(내장 SDK)이 Claude Code 를 띄우는 꼴
# 검증 보고 주장 1의 8줄: (띄운 방식, 미리 든 값, 훅이 받은 진입점, 판정) — 띄운 방식 print = claude -p · tty = 대화형 claude
ROWS = (
    ("print", None, "sdk-cli", True),
    ("print", "cli", "sdk-cli", True),
    ("print", "claude-desktop", "claude-desktop", True),         # 깨짐 A: 앱 Code 화면 안에서 띄운 claude -p
    ("print", "claude-vscode", "claude-vscode", True),
    ("print", "local-agent", "local-agent", True),
    ("tty", None, "cli", False),
    ("tty", "sdk-cli", "sdk-cli", False),                        # 깨짐 B: 자동 작업이 띄운 터미널에서 사람이 연 claude
    ("tty", "sdk-ts", "sdk-ts", False),
)


def no_launcher():
    """① 을 못 읽은 것처럼(윈도우 등) — ② 만으로 가르는 시험이 시험을 돌리는 claude 의 명령줄을 읽지 않게."""
    return mock.patch.object(ic, "launch_mode", lambda: None)


class Entrypoints(unittest.TestCase):
    """① 을 못 읽을 때(mode=None) ② 진입점만으로 가른다 — a6c17d3 의 판정 그대로(윈도우 · 셸 아닌 것이 끼었을 때)."""

    def test_machine_entrypoints_are_headless(self):
        for ep in MACHINE + (" sdk-cli ", "sdk-cli\n"):
            self.assertTrue(ic.headless({"CLAUDE_CODE_ENTRYPOINT": ep}, mode=None), repr(ep))

    def test_people_and_unknown_entrypoints_are_not(self):
        """앱 Code 화면 · 터미널 · IDE 를 자동 작업으로 잘못 거르면 안 된다. 모르는 값도 사람으로 본다."""
        for ep in PEOPLE + ("local_agent", "remote", "claude-in-slack", "a-surface-not-yet-made", "SDK-CLI"):
            self.assertFalse(ic.headless({"CLAUDE_CODE_ENTRYPOINT": ep}, mode=None), repr(ep))
        self.assertFalse(ic.headless({}, mode=None))

    def test_the_test_escape_treats_a_machine_run_as_a_person(self):
        """격리 claude -p 로 「사람 세션」을 재현하는 실험(2026-12-03 재생 597회)이 쓰는 길 — 다른 모듈(onboard · follow)과 같은 값."""
        for mode in (None, "print", "stream"):
            self.assertFalse(ic.headless({"CLAUDE_CODE_ENTRYPOINT": "sdk-cli", "ISSUE_TRACKER_TEST_AS_HUMAN": "1"}, mode=mode))
        self.assertTrue(ic.headless({"CLAUDE_CODE_ENTRYPOINT": "sdk-cli", "ISSUE_TRACKER_TEST_AS_HUMAN": "0"}, mode=None))

    def test_a_machine_run_has_no_rule_places_whatever_the_setting(self):
        with no_launcher():
            for guide in (None, ALL_PLACES, "mcp", "desc"):
                env = {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}
                if guide:
                    env["ISSUE_TRACKER_GUIDE"] = guide
                self.assertEqual(ic.guide_places(env), set(), guide)
                self.assertFalse(ic.rule_on(ic.guide_places(env)), guide)
                person = dict(env, CLAUDE_CODE_ENTRYPOINT="cli")
                self.assertTrue(ic.rule_on(ic.guide_places(person)), guide)            # 사람 세션은 설정 그대로

    def test_the_list_is_the_other_machine_lists_minus_the_desktop_family(self):
        """창 · 연결 카드 · 새 판 · 따라가기가 쓰는 기계 목록(넷 다 같은 값)에서 local-agent 만 뺀 것이다.
        Claude Code 2.1.332 는 local-agent 를 claude-desktop · claude-desktop-3p 와 한 무리(데스크톱 앱)로 묶는다(설치본 글자 실측).
        그 목록에 값이 더해지면 여기서 「이슈를 안 만들 자동 작업인가」를 따로 정하게 이 시험이 빨개진다."""
        import follow
        import onboard
        import update_check
        import window_launch
        for name, other in (("onboard", onboard.HEADLESS), ("follow", follow.MACHINE_ENTRYPOINTS),
                            ("update_check", update_check.HEADLESS), ("window_launch", window_launch.HEADLESS)):
            self.assertEqual(set(ic.HEADLESS_ENTRIES), set(other) - {"local-agent", "local_agent"}, name)
        self.assertFalse(set(ic.HEADLESS_ENTRIES) & set(ic.DESKTOP_ENTRIES))

    def test_the_refusals_are_one_short_line(self):
        for t in (ic.HEADLESS_TEXT, ic.HEADLESS_CONNECT_TEXT):
            self.assertNotIn("\n", t)
            self.assertLessEqual(len(t), 120)
            self.assertIn("자동 작업", t)
            self.assertIn("만들지 않", t)
            self.assertNotIn("—", t)
            self.assertNotIn("알아서", t)


class RunMode(unittest.TestCase):
    """① 띄운 claude 의 명령줄 낱말 → print · stream · tty. 낱말은 Claude Code 2.1.332 의 비대화형 판정(c(): -p · --print ·
    --init-only · --sdk-url · 「--」 앞까지)과 데스크톱 앱이 띄우는 꼴(내장 SDK: --input-format stream-json · --print 없음)에서 왔다."""

    def test_print_runs(self):
        for argv in (["claude", "-p", "요약해 줘"], ["claude", "--print"], ["/opt/homebrew/bin/claude", "--model", "opus", "-p"],
                     ["claude", "-p", "--model", "opus", "--effort", "xhigh", "--output-format", "stream-json"],   # Mindshare 꼴
                     ["claude", "-cp", "이어서"], ["claude", "mcp", "serve"], ["claude", "--init-only"],
                     ["/Users/u/Library/Application Support/Claude/claude-code/2.1.334/claude", "-p", "제목 지어 줘",
                      "--model", "haiku", "--tools", ""],                                         # 앱이 한 번 돌리는 도우미
                     ["node", "/usr/lib/node_modules/@anthropic-ai/claude-code/cli.js", "--print", "x"]):
            self.assertEqual(ic.claude_run_mode(argv), "print", argv)

    def test_sdk_transport_runs(self):
        for argv in (["/Users/u/Library/Application Support/Claude/claude-code/2.1.334/claude"] + list(DESKTOP_ARGS),
                     ["claude", "--input-format=stream-json", "--output-format=stream-json"],
                     ["claude", "--sdk-url", "ws://127.0.0.1:1/x"]):
            self.assertEqual(ic.claude_run_mode(argv), "stream", argv)

    def test_interactive_runs(self):
        for argv in (["claude"], ["claude", "--dangerously-skip-permissions", "브리핑"], ["claude", "--resume", "abc"],
                     ["claude", "--", "-p"], ["claude", "이 -p 는 말 속 글자"], ["claude", "-c"], ["claude", "--model", "opus"],
                     ["claude", "--input-format", "text"], ["node", "-p", "/x/claude-code/cli.js"]):
            self.assertEqual(ic.claude_run_mode(argv), "tty", argv)


class Decision(unittest.TestCase):
    def test_the_eight_rows(self):
        """검증 보고 주장 1의 8줄 — 띄운 방식(①)이 물려받은 진입점(②)보다 먼저다."""
        for mode, _preset, ep, auto in ROWS:
            self.assertEqual(ic.headless({"CLAUDE_CODE_ENTRYPOINT": ep}, mode=mode), auto, (mode, ep))

    def test_the_app_bash_passes_the_value_or_not(self):
        """앱 Code 화면 세션의 Bash 가 진입점을 자식에게 넘기는지 실물로 못 봤다 — 두 경우 모두 자동 작업이어야 한다."""
        self.assertTrue(ic.headless({"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}, mode="print"))   # 넘김: 앱 값을 물려받은 -p
        self.assertTrue(ic.headless({"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}, mode="print"))          # 안 넘김: -p 가 sdk-cli 로 정함

    def test_sdk_transport_goes_by_the_entrypoint(self):
        """앱 Code 화면(사람)과 SDK 로 짠 자동 작업이 같은 꼴(--input-format stream-json)로 뜬다 — 진입점이 가른다."""
        for ep in ("claude-desktop", "claude-desktop-3p", "claude-vscode", "local-agent", "cli"):
            self.assertFalse(ic.headless({"CLAUDE_CODE_ENTRYPOINT": ep}, mode="stream"), ep)
        for ep in ("sdk-ts", "sdk-py", "sdk-cli"):
            self.assertTrue(ic.headless({"CLAUDE_CODE_ENTRYPOINT": ep}, mode="stream"), ep)

    def test_no_entrypoint_is_a_person_even_under_a_print_run(self):
        """Claude Code 는 자기 진입점을 늘 넣는다 — 값이 없으면 Claude Code 밖(사람이 터미널에서 친 명령 · 값을 지운 시험)."""
        for mode in ("print", "stream", "tty", None):
            self.assertFalse(ic.headless({}, mode=mode), mode)
            self.assertFalse(ic.headless({"CLAUDE_CODE_ENTRYPOINT": "  "}, mode=mode), mode)


@F.posix_only("이름 붙인 셸 사슬(/bin/sh 바로가기)로 띄운 claude 를 흉내 낸다 · 윈도우는 명령줄을 못 읽어 ② 만으로 가른다(Entrypoints)")
class LaunchChain(DeskBase):
    """실제 꼴: Claude Code 는 훅을 「claude → 셸 → python」, Bash 명령을 「claude → zsh -c → python」, 도구 서버를 「claude → python」으로
    띄운다. 여기서는 /bin/sh 를 claude 라는 이름으로 겹쳐 그 사슬을 만들고, 맨 바깥 claude 의 뒷 낱말로 띄운 방식을 흉내 낸다."""

    def setUp(self):
        super().setUp()
        F.plugin_store(self.data)
        self.app = os.path.join(self.tmp, "app")
        os.makedirs(self.app)

    def env(self, folder, **kw):
        kw.setdefault("ISSUE_TRACKER_UPDATE_CHECK", "0")
        return super().env(folder, **kw)

    def launch(self, mode):
        return ("-p", "요약해 줘") if mode == "print" else DESKTOP_ARGS if mode == "stream" else ()

    def hook_ctx(self, event, payload, ep, mode, chain=("claude", "sh")):
        p = dict(payload, hook_event_name=event, cwd=self.app, session_id="c-%s-%s" % (mode, ep))
        r = under(chain, [PY, HOOK, event], self.launch(mode), input=json.dumps(p, ensure_ascii=False), capture_output=True,
                  text=True, encoding="utf-8", env=self.env(self.app, CLAUDE_CODE_ENTRYPOINT=ep), timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout) if r.stdout.strip() else {}
        return (out.get("hookSpecificOutput") or {}).get("additionalContext") or ""

    def count(self):
        return len(json.loads(F.read(os.path.join(self.data, "issues.json")))["issues"])

    def test_the_eight_rows_through_the_hook(self):
        for mode, _preset, ep, auto in ROWS:
            start = self.hook_ctx("SessionStart", {"source": "startup"}, ep, mode)
            said = self.hook_ctx("UserPromptSubmit", {"prompt": "결제 화면 개선안 문서로 만들어줘"}, ep, mode)
            if auto:
                self.assertNotIn(RULE_HEAD, start, (mode, ep))
                self.assertNotIn(SHORT_HEAD, said, (mode, ep))
            else:
                self.assertIn(RULE_HEAD, start, (mode, ep))
                self.assertIn(SHORT_HEAD, said, (mode, ep))

    def test_the_eight_rows_through_the_terminal_command(self):
        n = self.count()
        for i, (mode, _preset, ep, auto) in enumerate(ROWS):
            r = under(("claude", "zsh"), [PY, CLI, "new", "줄 %d 일" % i, "--name", "row-work-%d" % i], self.launch(mode),
                      capture_output=True, text=True, encoding="utf-8", cwd=self.app,
                      env={k: v for k, v in self.env(self.app, CLAUDE_CODE_ENTRYPOINT=ep).items() if k != "CLAUDE_PROJECT_DIR"},
                      timeout=30)
            if auto:
                self.assertEqual((r.returncode, r.stderr.strip()), (2, ic.HEADLESS_TEXT), (mode, ep, r.stdout))
            else:
                self.assertEqual(r.returncode, 0, (mode, ep, r.stderr))
                n += 1
            self.assertEqual(self.count(), n, (mode, ep))

    def test_the_tool_server_under_an_app_print_run_and_a_person_terminal(self):
        for i, (mode, ep, auto) in enumerate((("print", "claude-desktop", True), ("tty", "sdk-cli", False),
                                              ("stream", "claude-desktop", False), ("stream", "sdk-ts", True))):
            msgs = [{"jsonrpc": "2.0", "id": 0, "method": "initialize",
                     "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
                    {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                     "params": {"name": "issue_new", "arguments": {"title": "도구로 만든 일 %d" % i, "name": "tool-work-%d" % i}}}]
            before = self.count()
            r = under(("claude",), [PY, SERVER], self.launch(mode), capture_output=True, text=True, encoding="utf-8",
                      input="\n".join(json.dumps(m, ensure_ascii=False) for m in msgs) + "\n", cwd=self.app,
                      env=self.env(self.app, CLAUDE_CODE_ENTRYPOINT=ep, ISSUE_TRACKER_GUIDE=ALL_PLACES), timeout=30)
            out = [json.loads(l) for l in r.stdout.splitlines() if l.strip()]
            self.assertEqual("instructions" in out[0]["result"], not auto, (mode, ep))
            res = out[1]["result"]
            self.assertEqual(bool(res.get("isError")), auto, (mode, ep, res))
            self.assertEqual(self.count(), before + (0 if auto else 1), (mode, ep))
            if auto:
                self.assertEqual(res["content"][0]["text"], ic.HEADLESS_TEXT)

    def test_an_app_code_session_itself_keeps_the_rule(self):
        """앱 Code 화면 세션 자체(내장 SDK 꼴 · claude-desktop)는 사람이다 — SDK 로 짠 자동 작업(sdk-ts)은 같은 꼴이라도 자동."""
        self.assertIn(RULE_HEAD, self.hook_ctx("SessionStart", {"source": "startup"}, "claude-desktop", "stream"))
        self.assertNotIn(RULE_HEAD, self.hook_ctx("SessionStart", {"source": "startup"}, "sdk-ts", "stream"))

    def test_an_unreadable_launcher_falls_back_to_the_entrypoint(self):
        """셸이 아닌 것(여기서는 wrap)이 끼면 위로 올라가지 않는다(시험을 돌리는 claude 같은 남의 claude 를 읽지 않게) → ② 만으로."""
        chain = ("claude", "wrap", "sh")
        self.assertNotIn(RULE_HEAD, self.hook_ctx("SessionStart", {"source": "startup"}, "sdk-cli", "tty", chain=chain))
        self.assertIn(RULE_HEAD, self.hook_ctx("SessionStart", {"source": "startup"}, "claude-desktop", "print", chain=chain))


class Base(DeskBase):
    """폴더 app(이슈 넷이 적힌 이 컴퓨터 기록 · support.plugin_store)에서 훅 · 도구 서버 · 터미널 명령을 진입점만 바꿔 부른다.
    시험 프로세스가 바로 띄우므로 ① 은 못 읽는다(부모가 셸이 아님) → ② 만으로 가른다."""

    def setUp(self):
        super().setUp()
        F.plugin_store(self.data)
        self.app = os.path.join(self.tmp, "app")
        os.makedirs(self.app)

    def env(self, folder, **kw):
        kw.setdefault("ISSUE_TRACKER_UPDATE_CHECK", "0")       # 새 판 확인을 뒤에서 띄우지 않는다(네트워크 0)
        return super().env(folder, **kw)

    def count(self):
        return len(json.loads(F.read(os.path.join(self.data, "issues.json")))["issues"])

    def ctx(self, out):
        return (out.get("hookSpecificOutput") or {}).get("additionalContext") or ""


class HookRules(Base):
    def test_session_start_carries_no_rule_or_list_in_a_machine_run(self):
        for ep in MACHINE:
            _, ctx = self.start(self.app, sid="m-" + ep, CLAUDE_CODE_ENTRYPOINT=ep)
            self.assertNotIn(RULE_HEAD, ctx, ep)
            self.assertNotIn(LIST_HEAD, ctx, ep)

    def test_session_start_still_carries_the_rule_on_every_person_screen(self):
        for ep in PEOPLE:
            _, ctx = self.start(self.app, sid="p-" + ep, CLAUDE_CODE_ENTRYPOINT=ep)
            self.assertIn(RULE_HEAD, ctx, ep)
            self.assertIn(LIST_HEAD, ctx, ep)
        _, ctx = self.start(self.app, sid="t1", CLAUDE_CODE_ENTRYPOINT="sdk-cli", ISSUE_TRACKER_TEST_AS_HUMAN="1")
        self.assertIn(RULE_HEAD, ctx)

    def test_each_prompt_carries_no_rule_in_a_machine_run(self):
        for ep in MACHINE:
            ctx = self.ctx(self.hook("UserPromptSubmit", self.app, {"prompt": "결제 화면 개선안 문서로 만들어줘"},
                                     sid="m-" + ep, CLAUDE_CODE_ENTRYPOINT=ep, ISSUE_TRACKER_GUIDE=ALL_PLACES))
            for head in (SHORT_HEAD, RULE_HEAD, LIST_HEAD):
                self.assertNotIn(head, ctx, (ep, head))

    def test_each_prompt_still_carries_the_rule_on_every_person_screen(self):
        for ep in PEOPLE:
            ctx = self.ctx(self.hook("UserPromptSubmit", self.app, {"prompt": "결제 화면 개선안 문서로 만들어줘"},
                                     sid="p-" + ep, CLAUDE_CODE_ENTRYPOINT=ep))
            self.assertIn(SHORT_HEAD, ctx, ep)
            self.assertIn(LIST_HEAD, ctx, ep)


class ServerRules(Base):
    def talk(self, msgs, **kw):
        p = subprocess.run([PY, SERVER], input="\n".join(json.dumps(m, ensure_ascii=False) for m in msgs) + "\n",
                           capture_output=True, text=True, encoding="utf-8", cwd=self.app, env=self.env(self.app, **kw), timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return [json.loads(l) for l in p.stdout.splitlines() if l.strip()]

    def handshake(self, ep):
        out = self.talk([{"jsonrpc": "2.0", "id": 0, "method": "initialize",
                          "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
                         {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}],
                        CLAUDE_CODE_ENTRYPOINT=ep, ISSUE_TRACKER_GUIDE=ALL_PLACES)
        desc = next(t["description"] for t in out[1]["result"]["tools"] if t["name"] == "issue_new")
        return out[0]["result"].get("instructions") or "", desc

    def test_server_carries_no_rule_in_a_machine_run(self):
        for ep in MACHINE:
            ins, desc = self.handshake(ep)
            self.assertEqual(ins, "", ep)
            self.assertNotIn(RULE_HEAD, desc, ep)
            self.assertIn("이슈 하나를 만든다", desc, ep)                     # 도구 설명 자체는 그대로(규칙만 빠짐)

    def test_server_still_carries_the_rule_on_every_person_screen(self):
        for ep in PEOPLE:
            ins, desc = self.handshake(ep)
            self.assertIn(RULE_HEAD, ins, ep)
            self.assertIn(RULE_HEAD, desc, ep)

    def test_issue_new_makes_nothing_in_a_machine_run_and_says_one_line(self):
        for ep in MACHINE:
            text, err = self.tool(self.app, "issue_new", {"title": "결제 화면 개선", "name": "pay-screen-fix", "by": "user"},
                                  CLAUDE_CODE_ENTRYPOINT=ep)
            self.assertTrue(err, (ep, text))
            self.assertEqual(text, ic.HEADLESS_TEXT, ep)
            self.assertEqual(self.count(), 4, ep)
        text, err = self.tool(self.app, "issue_new", {"title": "결제 화면 개선", "name": "pay-screen-fix"},
                              CLAUDE_CODE_ENTRYPOINT="cli")                    # 같은 부름이 사람 세션에서는 만든다(시험 준비 확인)
        self.assertFalse(err, text)
        self.assertEqual(self.count(), 5)

    def test_reading_still_works_in_a_machine_run(self):
        text, err = self.tool(self.app, "issue_list", {}, CLAUDE_CODE_ENTRYPOINT="sdk-cli")
        self.assertFalse(err, text)
        self.assertIn("메일 템플릿 정리", text)

    def test_make_mains_makes_nothing_in_a_machine_run(self):
        """처음 켤 때 제안한 후보를 「예」로 만드는 하나뿐인 길(issues_core.make_mains)도 막는다(훅의 카드 답 · 연결 도구 둘 다 여기로)."""
        st = ic.Store(F.tmpdir("it-hl-mains-", self))
        with self.assertRaises(ic.TrackerError) as cm:
            ic.make_mains(st, [("분기 보고서", "quarter-report")], ic.now(), "p", env={"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"},
                          mode=None)
        self.assertEqual(str(cm.exception), ic.HEADLESS_TEXT)
        self.assertEqual(st.load()["issues"], {})


class ConnectAnswer(Base):
    """검증 발견(2026-12-09): 자동 작업에서 issue_connect 「yes」가 오류 없이 「맡기신 일은 Claude 가 알아서 이슈로 만들고…」를 돌려줬다
    — 사실과 반대이고, 사람 몫의 연결 물음을 자동 작업이 대신 답했다. 고른 값을 주면 고르지 않고 한 줄 · 목록 보기는 그대로."""

    def test_a_choice_is_refused_and_nothing_is_saved(self):
        plain = os.path.join(self.tmp, "plain")                # git 없음 = 물음(ask) 꼴 · 고를 곳은 「이 컴퓨터에만」 하나
        os.makedirs(plain)
        project = os.path.join(self.tmp, "proj")                # git 기록 = 제안(propose) 꼴 · 「예」면 후보를 만든다
        F.git_project(project)
        for folder in (plain, project):
            for choice in ("yes", "1", "later", "here", "edit"):
                text, err = self.tool(folder, "issue_connect", {"choice": choice}, CLAUDE_CODE_ENTRYPOINT="sdk-cli")
                self.assertTrue(err, (folder, choice, text))
                self.assertEqual(text, ic.HEADLESS_CONNECT_TEXT, (folder, choice))
                self.assertIsNone(registry.get_connection(self.data, folder), (folder, choice))
        self.assertEqual(self.count(), 4)

    def test_listing_still_works_and_a_person_still_chooses(self):
        plain = os.path.join(self.tmp, "plain")
        os.makedirs(plain)
        text, err = self.tool(plain, "issue_connect", {}, CLAUDE_CODE_ENTRYPOINT="sdk-cli")
        self.assertFalse(err, text)
        self.assertIsNone(registry.get_connection(self.data, plain))
        text, err = self.tool(plain, "issue_connect", {"choice": "yes"}, CLAUDE_CODE_ENTRYPOINT="cli")   # 시험 준비 확인
        self.assertFalse(err, text)
        self.assertEqual(registry.get_connection(self.data, plain)["kind"], "plugin_store")


class CliNew(Base):
    def run_cli(self, args, **kw):
        env = self.env(self.app, **kw)
        env.pop("CLAUDE_PROJECT_DIR", None)                    # Bash 로 부르는 꼴(폴더는 작업 폴더로)
        return subprocess.run([PY, CLI] + args, capture_output=True, text=True, encoding="utf-8", env=env, cwd=self.app,
                              timeout=30)

    def test_new_makes_nothing_in_a_machine_run_and_says_one_line(self):
        for ep in MACHINE:
            p = self.run_cli(["new", "결제 화면 개선", "--name", "pay-screen-fix", "--by", "user"], CLAUDE_CODE_ENTRYPOINT=ep)
            self.assertEqual(p.returncode, 2, (ep, p.stdout, p.stderr))
            self.assertEqual(p.stderr.strip(), ic.HEADLESS_TEXT, ep)
            self.assertEqual(p.stdout, "", ep)
            self.assertEqual(self.count(), 4, ep)
        p = self.run_cli(["new", "결제 화면 개선", "--name", "pay-screen-fix"], CLAUDE_CODE_ENTRYPOINT="cli")   # 시험 준비 확인
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.count(), 5)

    def test_list_still_works_in_a_machine_run(self):
        p = self.run_cli(["list"], CLAUDE_CODE_ENTRYPOINT="sdk-cli")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("메일 템플릿 정리", p.stdout)


if __name__ == "__main__":
    unittest.main()
