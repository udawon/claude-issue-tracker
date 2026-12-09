"""자동 작업(헤드리스) 시험 — 다른 프로그램이 띄운 Claude 세션에서는 이슈를 만들지 않는다(원님 기준 Q7 · 2026-12-03:
「다른 프로그램이 띄운 자동 작업(헤드리스)에서는 이슈를 만들지 않는다(띄운 쪽 장부가 기록)」).

왜(2026-12-09 조사 · ISS-2026-12-09-tracker-self-organize): 0.8.0 뒤 Mindshare 가 띄운 자동 작업(진입점 sdk-cli · claude -p)이
이 추적기 기록에 이슈 7건을 만들었다. 규칙 글을 싣는 네 자리(세션 시작 · 매 말 · issue_new 도구 설명 · 서버 안내)에 자동 작업을
거르는 조건이 없었고, 만드는 길(도구 · 터미널 명령 · 연결 「예」)도 막지 않았다. 규칙 글만으로는 못 막는다 — 모델은 자기가 자동 작업
안에 있는지 모른다(2026-12-03 실험 H1·H2: 규칙을 바꿔도 2/2 만듦).

가르는 값 = Claude Code 가 훅 · 도구 서버 · Bash 에 넘기는 진입점 CLAUDE_CODE_ENTRYPOINT(lib/issues_core.HEADLESS_ENTRIES · headless).
  자동 작업: sdk-cli(claude -p) · sdk-ts · sdk-py(SDK) · mcp(claude mcp serve) · claude-code-github-action · bench
  사람 화면: cli(터미널 · IDE 안 터미널) · claude-desktop · claude-desktop-3p(앱 Code 화면) · claude-vscode(IDE 확장) ·
             local-agent(Claude Code 가 데스크톱 앱 무리로 묶는 값) · 모르는 값 · 빈 값(놓침보다 헛거름이 더 나쁘다)
  원님 맥 대화 기록 621개 실측(2026-12-09): sdk-cli 532 · cli 77 · claude-desktop 12 · 그 밖 0.

  Entrypoints  값마다 가름 · 시험용 예외(ISSUE_TRACKER_TEST_AS_HUMAN=1) · 자동 작업이면 규칙 자리가 빈다 · 다른 목록과의 관계
  HookRules    세션 시작 · 매 말에 규칙 글과 열린 목록이 안 실림(사람 화면은 그대로 실림 · 헛거름 없음)
  ServerRules  서버 안내 · issue_new 도구 설명에 규칙이 안 실림 · issue_new 는 만들지 않고 한 줄 · issue_list 는 그대로 ·
               issue_connect 「예」도 만들지 않음(연결 기억도 안 바뀜)
  CliNew       터미널 명령 new 는 만들지 않고 한 줄(종료 2) · list 는 그대로
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)   # 변이 시험용 덮어쓰기
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "lib", "connect"))

import support as F  # noqa: E402
import issues_core as ic  # noqa: E402
from chk_desktop import DeskBase  # noqa: E402  훅 · 도구 서버를 실제 꼴로 부르는 도우미(시험 없음)

PY = sys.executable
SERVER = os.path.join(PLUGIN, "mcp", "server.py")
CLI = os.path.join(PLUGIN, "bin", "issue-tracker")
RULE_HEAD = "[이슈 추적기 · 이슈 자동 정리]"          # 규칙 전문의 머리(issues_core.guide_text)
SHORT_HEAD = "[이슈 추적기] 사용자가 맡긴 새 일이면"     # 매 말 짧은 규칙의 머리(issues_core.short_text)
LIST_HEAD = "(app)의 열린 이슈"                          # 이 폴더의 열린 목록(issues_core.open_list_text)
ALL_PLACES = "desc,start,turn,mcp"

MACHINE = ("sdk-cli", "sdk-ts", "sdk-py", "mcp", "claude-code-github-action", "bench")
PEOPLE = ("cli", "claude-desktop", "claude-desktop-3p", "claude-vscode", "local-agent", "")


class Entrypoints(unittest.TestCase):
    def test_machine_entrypoints_are_headless(self):
        for ep in MACHINE + (" sdk-cli ", "sdk-cli\n"):
            self.assertTrue(ic.headless({"CLAUDE_CODE_ENTRYPOINT": ep}), repr(ep))

    def test_people_and_unknown_entrypoints_are_not(self):
        """앱 Code 화면 · 터미널 · IDE 를 자동 작업으로 잘못 거르면 안 된다. 모르는 값도 사람으로 본다."""
        for ep in PEOPLE + ("local_agent", "remote", "claude-in-slack", "a-surface-not-yet-made", "SDK-CLI"):
            self.assertFalse(ic.headless({"CLAUDE_CODE_ENTRYPOINT": ep}), repr(ep))
        self.assertFalse(ic.headless({}))

    def test_the_test_escape_treats_a_machine_run_as_a_person(self):
        """격리 claude -p 로 「사람 세션」을 재현하는 실험(2026-12-03 재생 597회)이 쓰는 길 — 다른 모듈(onboard · follow)과 같은 값."""
        self.assertFalse(ic.headless({"CLAUDE_CODE_ENTRYPOINT": "sdk-cli", "ISSUE_TRACKER_TEST_AS_HUMAN": "1"}))
        self.assertTrue(ic.headless({"CLAUDE_CODE_ENTRYPOINT": "sdk-cli", "ISSUE_TRACKER_TEST_AS_HUMAN": "0"}))

    def test_a_machine_run_has_no_rule_places_whatever_the_setting(self):
        for guide in (None, ALL_PLACES, "mcp", "desc"):
            env = {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}
            if guide:
                env["ISSUE_TRACKER_GUIDE"] = guide
            self.assertEqual(ic.guide_places(env), set(), guide)
            self.assertFalse(ic.rule_on(ic.guide_places(env)), guide)
            person = dict(env, CLAUDE_CODE_ENTRYPOINT="cli")
            self.assertTrue(ic.rule_on(ic.guide_places(person)), guide)                 # 사람 세션은 설정 그대로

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

    def test_the_refusal_is_one_short_line(self):
        t = ic.HEADLESS_TEXT
        self.assertNotIn("\n", t)
        self.assertLessEqual(len(t), 120)
        self.assertIn("자동 작업", t)
        self.assertIn("만들지 않", t)
        self.assertNotIn("—", t)


class Base(DeskBase):
    """폴더 app(이슈 넷이 적힌 이 컴퓨터 기록 · support.plugin_store)에서 훅 · 도구 서버 · 터미널 명령을 진입점만 바꿔 부른다."""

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

    def test_connect_yes_makes_nothing_in_a_machine_run(self):
        """처음 켤 때 제안한 후보를 「예」로 만드는 길(issue_connect · issues_core.make_mains)도 새 이슈가 생기는 길이다."""
        plain = os.path.join(self.tmp, "plain")
        F.git_project(plain)
        text, err = self.tool(plain, "issue_connect", {"choice": "yes"}, CLAUDE_CODE_ENTRYPOINT="sdk-cli")
        self.assertTrue(err, text)
        self.assertEqual(text, ic.HEADLESS_TEXT)
        self.assertEqual(self.count(), 4)
        self.assertNotEqual((self.conn(plain) or {}).get("how"), "proposed-yes")
        other = os.path.join(self.tmp, "plain2")
        F.git_project(other)
        text, err = self.tool(other, "issue_connect", {"choice": "yes"}, CLAUDE_CODE_ENTRYPOINT="cli")   # 시험 준비 확인
        self.assertFalse(err, text)
        self.assertGreater(self.count(), 4)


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
