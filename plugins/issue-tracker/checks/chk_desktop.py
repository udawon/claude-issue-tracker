"""데스크톱 앱(Code 화면) 시험 — 연결 질문은 Claude 가 첫 답 끝에 묻고, 답은 도구(issue_connect)로 저장한다.

2026-12-01 원님 맥 처음 설치 시험(데스크톱 앱 판 6.28899.6 · 안의 Claude Code 2.1.330):
  · 앱은 사람이 첫 말을 보내는 그 순간 세션을 시작한다 → 카드가 첫 말과 같은 초에 떠 첫 말이 카드 답으로 판정돼 접혔다
  · 훅이 사람 화면에 띄우는 글(systemMessage)은 앱이 「Claude Code 알림 N개」로 접는다 → 카드 · 켜졌습니다 · 잊힘 알림이 안 보였다
  · 앱에서 보이는 길은 Claude 의 답 글과 이슈 창뿐이다 · 훅의 additionalContext 와 도구 서버 instructions 는 Code 세션 Claude 에게 간다
원님 말씀: 「앱에서 처음 여는 폴더가 연결되면 이슈 트래커가 프로젝트 구조를 읽고 이슈를 연결할지 물어보는 건 어때?」 → 채택
PM 보완: 답은 「다음 말 하나」 규칙이 아니라 Claude 가 도구로 저장한다(다른 물음의 「예」가 카드 답으로 먹히는 부류가 구조로 없어짐).

가르는 값은 Claude Code 가 훅에 주는 진입점 CLAUDE_CODE_ENTRYPOINT(claude-desktop · claude-desktop-3p) 하나다. 그 밖(터미널 cli 등)은
지금 길 그대로다(카드는 사람 화면 · 다음 말 하나가 답).

지킬 것:
  DesktopAsk     연결 기억이 없는 폴더 · 앱 새 세션: 카드를 사람 화면에 안 띄우고 Claude 에게 질문과 후보를 넘긴다(폴더를 훑지 말라)
                 훅은 답을 받지 않는다(몇 번째 말이든 Claude 가 issue_connect 로) · 답이 없으면 다음 새 세션에 한 번 더 · 그 뒤로는
                 /issue-tracker:connect 로만 · 답 전 이슈는 이 컴퓨터 기록 · 빈 폴더는 안 물음 · PM·Mindshare 약속 그대로
  ConnectTool    issue_connect: 번호 · 예 · 나중에 · (제안) 예·고쳐서 · 인자 없으면 목록(아무것도 안 씀) · 연결한 폴더도 바꿀 수 있음
                 PM 폴더·맡은 폴더는 바꾸지 않음 · 자동 허용(PM 폴더 빼고) · 명령 /issue-tracker:connect
  DesktopMixed   터미널 카드 ↔ 앱 질문이 같은 폴더에서 섞여도 그 세션 길대로 · 터미널 길은 그대로
  FirstLine      앱에서는 「켜졌습니다」(처음 한 번)와 잊힘 알림을 Claude 첫 답 첫머리 한 줄로 · 없으면 아무 말도 안 함
                 사용자 지침이 첫머리를 정해 두었으면(인사말 등) 그 바로 다음 줄(2026-12-01 원님 손 시험 뒤 · 「맨 앞」과 인사말 지침이
                 서로 맨 앞을 다투지 않게)
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "lib", "connect"))

import support as F  # noqa: E402
import issues_core as ic  # noqa: E402
import registry  # noqa: E402
from chk_entry import hook as entry_hook  # noqa: E402  훅을 「claude → 셸 → 훅」 사슬로 부르는 도우미(자동 허용 시험)

HOOK = os.path.join(PLUGIN, "hooks", "hook.py")
SERVER = os.path.join(PLUGIN, "mcp", "server.py")
PY = sys.executable
NOW = "2026-12-01T03:00:00+00:00"
DAY = ic.local_date(ic.parse_t(NOW)).strftime("%y%m%d")
DESK = "claude-desktop"
TOOL = "mcp__plugin_issue-tracker_tracker__"
FIRST = "첫 답 첫머리"
AFTER_GREETING = "사용자 지침이 정한 첫머리(인사말 등)가 있으면 그 바로 다음 줄"
QMARK = "[붙일 질문]"
# 팀원이 읽는 질문에 그대로 나오면 안 되는 말(chk_onboard JARGON 과 같은 축 · 줄표 포함)
JARGON = ("엑스트라", "PMCC", "CAND", "정산", "원장", "outbox", "갈래", "일감", "장치", "반증", "in_review", "이슈 창", "—",
          "나무", "잊힌", "살아 있")


def fake_gh_path(d):
    b = os.path.join(d, "bin")
    F.fake_command(b, "gh", "exit 0\n")
    return b


class DeskBase(unittest.TestCase):
    """훅·도구 서버를 실제 꼴로 부르는 도우미(시험 없음). 진입점 기본 = 데스크톱 앱."""

    def setUp(self):
        self.tmp = F.tmpdir("it-desk-", self)
        self.data = os.path.join(self.tmp, "data")
        self.bin = fake_gh_path(self.tmp)

    def env(self, folder, **kw):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": NOW, "CLAUDE_PROJECT_DIR": folder,
                    "CLAUDE_CODE_ENTRYPOINT": DESK, "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "cfg"),
                    **F.home_env(os.path.join(self.tmp, "home")), "ISSUE_TRACKER_AUTOALLOW": "0", "ISSUE_TRACKER_WINDOW": "0",
                    "PATH": F.tool_path(self.bin) if F.ON_WINDOWS else self.bin + ":" + os.environ.get("PATH", "/usr/bin:/bin")})
        env.update(kw)
        return env

    def hook(self, event, folder, payload=None, sid="S1", **kw):
        p = {"hook_event_name": event, "cwd": folder, "session_id": sid}
        p.update(payload or {})
        r = subprocess.run([PY, HOOK, event], input=json.dumps(p, ensure_ascii=False), capture_output=True, text=True, encoding="utf-8",
                           env=self.env(folder, **kw), timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else {}

    def start(self, folder, sid="S1", source="startup", **kw):
        o = self.hook("SessionStart", folder, {"source": source}, sid=sid, **kw)
        return o.get("systemMessage") or "", ((o.get("hookSpecificOutput") or {}).get("additionalContext") or "")

    def say(self, folder, prompt, sid="S1", **kw):
        """매 말 넣는 이 추적기 규칙 글(기본 자리 turn)은 빼고 돌려준다 — 이 파일은 카드 답을 받았나만 본다."""
        o = self.hook("UserPromptSubmit", folder, {"prompt": prompt}, sid=sid, **kw)
        return F.drop_turn_rule((o.get("hookSpecificOutput") or {}).get("additionalContext") or "")

    def tools(self, folder, calls, **kw):
        """도구 서버에 (이름, 인자) 여럿 → [(글, 오류인가)]. 서버는 그 폴더에서 띄운다(Claude Code 와 같이)."""
        msgs = [{"jsonrpc": "2.0", "id": i + 1, "method": "tools/call", "params": {"name": n, "arguments": a}}
                for i, (n, a) in enumerate(calls)]
        p = subprocess.run([PY, SERVER], input="\n".join(json.dumps(m, ensure_ascii=False) for m in msgs) + "\n",
                           capture_output=True, text=True, encoding="utf-8", cwd=folder, env=self.env(folder, **kw), timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        out = [json.loads(l) for l in p.stdout.splitlines() if l.strip()]
        return [(o["result"]["content"][0]["text"], bool(o["result"].get("isError"))) for o in out]

    def tool(self, folder, name, args=None, **kw):
        return self.tools(folder, [(name, args or {})], **kw)[0]

    def conn(self, folder):
        return registry.get_connection(self.data, folder)

    def todo_folder(self, name="todo-app"):
        d = os.path.join(self.tmp, name)
        F.todo_file(d)
        return d

    def issues(self):
        try:
            return json.loads(F.read(os.path.join(self.data, "issues.json")))["issues"]
        except OSError:
            return {}


class DesktopAsk(DeskBase):
    def test_first_app_session_hands_the_question_to_claude_not_to_the_screen(self):
        td = self.todo_folder()
        msg, ctx = self.start(td)
        self.assertNotIn("찾았습니다", msg)                             # 접히는 사람 화면 글에는 카드가 없다
        self.assertNotIn("1)", msg)
        for need in ("issue_connect", "TODO.md", "훑지", "첫 답 맨 끝", "이 컴퓨터에만"):
            self.assertIn(need, ctx, need)
        self.assertNotIn("바로 다음 말", ctx)                            # 다음 말 하나 규칙은 앱에서 안 씀
        q = ctx[ctx.index(QMARK) + len(QMARK):]
        q = q.split("\n\n" + ic.guide_text().splitlines()[0])[0]           # 질문 글만(뒤에 붙는 자동 정리 규칙은 Claude 에게 주는 글)
        for w in JARGON:
            self.assertNotIn(w, q, w)
        self.assertNotIn("질문:", ctx)                                     # 실제 claude 실측(2026-12-01): 「질문:」 머리표를 그대로
        self.assertIn("옮기지 마", ctx)                                      # 옮겨 적었다 → 머리표는 옮기지 말라고 적는다
        c = self.conn(td)
        self.assertEqual((c["kind"], c["how"], c["pending"]["via"], c["pending"]["shown"]), ("plugin_store", "pending", "tool", 1))

    def test_an_issue_made_with_the_first_message_does_not_stop_the_question_coming_once_more(self):
        """실제 claude 실측(2026-12-01 5회차): 앱에서는 질문이 첫 답 끝에 붙어, 첫 말이 「이슈로 만들어」면 이슈가 질문보다 먼저 생긴다.
        터미널 규칙(카드를 본 세션에서 이슈를 적었으면 다시 안 묻는다)을 앱 질문에도 써서, 질문을 한 번밖에 못 보고 조용히 굳었다."""
        td = self.todo_folder()
        self.start(td, sid="a1")
        text, err = self.tool(td, "issue_new", {"title": "결제 오류", "name": "payment-error-fix"})
        self.assertFalse(err, text)
        self.assertTrue(self.conn(td)["pending"].get("wrote"))               # 표시는 남는다(터미널 길과 같은 자료)
        _, ctx = self.start(td, sid="a2")
        self.assertIn("한 번 더", ctx)
        self.assertIn("이미 적힌 이슈", ctx)                                  # 그 폴더 이름으로 이미 적힌 이슈를 알린다
        self.assertEqual((self.conn(td)["how"], self.conn(td)["pending"]["shown"]), ("pending", 2))
        self.start(td, sid="a3")
        self.assertEqual((self.conn(td)["kind"], self.conn(td)["how"]), ("plugin_store", "unanswered"))
        self.assertEqual(len(self.issues()), 1)

    def test_the_terminal_card_still_settles_when_an_issue_is_made_in_its_session(self):
        td = self.todo_folder()
        self.start(td, sid="t1", CLAUDE_CODE_ENTRYPOINT="cli")
        self.assertFalse(self.tool(td, "issue_new", {"title": "결제 오류", "name": "payment-error-fix"}, CLAUDE_CODE_ENTRYPOINT="cli")[1])
        self.start(td, sid="t2", CLAUDE_CODE_ENTRYPOINT="cli")
        self.assertEqual(self.conn(td)["how"], "tracked")                    # 터미널 길은 그대로

    def test_the_hook_takes_no_answer_in_the_app_whatever_is_said(self):
        td = self.todo_folder()
        self.start(td)
        for said in ("안녕", "1", "예", "나중에", "고쳐서 2번 빼고"):
            self.assertEqual(self.say(td, said), "", said)
        c = self.conn(td)
        self.assertEqual((c["how"], c["pending"].get("folded")), ("pending", None))

    def test_the_answer_is_saved_by_the_tool_at_any_later_message(self):
        td = self.todo_folder()
        self.start(td)
        self.say(td, "결제 화면부터 같이 보자")
        self.say(td, "고마워, 이제 아까 질문 답할게")
        text, err = self.tool(td, "issue_connect", {"choice": "1"})
        self.assertFalse(err, text)
        self.assertIn("TODO.md", text)
        self.assertIn("- [ ]", text)                                      # 이 폴더에서 새 일을 어디에 적는지
        c = self.conn(td)
        self.assertEqual((c["kind"], c["how"], c.get("via")), ("todo_file", "asked", "tool"))
        refused, err = self.tool(td, "issue_new", {"title": "새 일", "name": "new-task"})
        self.assertTrue(err)
        self.assertIn("TODO.md", refused)

    def test_single_place_question_takes_yes_this_computer_and_later(self):
        a, b, c = (self.todo_folder(n) for n in ("y-app", "here-app", "later-app"))
        for f in (a, b, c):
            self.start(f)
        self.assertFalse(self.tool(a, "issue_connect", {"choice": "예"})[1])
        self.assertEqual(self.conn(a)["kind"], "todo_file")
        self.assertFalse(self.tool(b, "issue_connect", {"choice": "2"})[1])
        self.assertEqual((self.conn(b)["kind"], self.conn(b)["how"]), ("plugin_store", "asked"))
        made, err = self.tool(b, "issue_new", {"title": "여기 적을 일", "name": "local-task"})
        self.assertFalse(err, made)
        self.assertFalse(self.tool(c, "issue_connect", {"choice": "later"})[1])
        self.assertEqual((self.conn(c)["kind"], self.conn(c)["how"]), ("plugin_store", "declined"))

    def test_no_choice_lists_the_places_and_writes_nothing(self):
        td = self.todo_folder()
        text, err = self.tool(td, "issue_connect", {})
        self.assertFalse(err, text)
        for need in ("1)", "TODO.md", "이 컴퓨터에만", "/issue-tracker:connect"):
            self.assertIn(need, text, need)
        self.assertIsNone(self.conn(td))

    def test_a_number_outside_the_list_is_refused_with_the_list(self):
        td = self.todo_folder()
        self.start(td)
        text, err = self.tool(td, "issue_connect", {"choice": "9"})
        self.assertTrue(err)
        self.assertIn("1)", text)
        self.assertEqual(self.conn(td)["how"], "pending")

    def test_unanswered_question_comes_once_more_then_only_by_the_command(self):
        td = self.todo_folder()
        self.start(td, sid="S1")
        _, ctx2 = self.start(td, sid="S2")
        self.assertIn("issue_connect", ctx2)
        self.assertIn("한 번 더", ctx2)
        self.assertEqual(self.conn(td)["pending"]["shown"], 2)
        _, ctx3 = self.start(td, sid="S3")
        self.assertNotIn("issue_connect", ctx3)
        self.assertEqual((self.conn(td)["kind"], self.conn(td)["how"]), ("plugin_store", "unanswered"))
        listed, _ = self.tool(td, "issue_connect", {})
        self.assertIn("TODO.md", listed)
        self.assertFalse(self.tool(td, "issue_connect", {"choice": "1"})[1])
        self.assertEqual(self.conn(td)["kind"], "todo_file")

    def test_issues_made_before_the_answer_stay_in_this_computer(self):
        td = self.todo_folder()
        self.start(td)
        made, err = self.tool(td, "issue_new", {"title": "답 전에 만든 일", "name": "before-answer"})
        self.assertFalse(err, made)
        text, _ = self.tool(td, "issue_connect", {"choice": "1"})
        self.assertIn("ISS-%s-before-answer" % DAY, text)                 # 지우지 않고 남는다고 알린다
        self.assertIn("바꿀 수 없", text)
        self.assertEqual([i["code"] for i in self.issues().values()], ["ISS-%s-before-answer" % DAY])

    def test_empty_folder_is_not_asked(self):
        e = os.path.join(self.tmp, "empty")
        os.makedirs(e)
        msg, ctx = self.start(e)
        self.assertNotIn("issue_connect", ctx)
        self.assertEqual(self.conn(e)["how"], "default")

    def test_resumed_app_session_does_not_ask_but_the_tool_still_saves(self):
        td = self.todo_folder()
        _, ctx = self.start(td, source="resume")
        self.assertNotIn("issue_connect", ctx)
        self.assertEqual(self.conn(td)["how"], "deferred")
        _, ctx2 = self.start(td, sid="S2")
        self.assertIn("issue_connect", ctx2)


class ConnectTool(DeskBase):
    def test_pm_folder_and_owned_folders_keep_their_promise_and_cannot_be_switched(self):
        pm = os.path.join(self.tmp, "pm")
        F.pmcc_folder(pm, team=True)
        self.assertEqual(self.start(pm), ("", ""))
        text, err = self.tool(pm, "issue_connect", {"choice": "1"})
        self.assertTrue(err)
        self.assertIn("PM", text)
        self.assertEqual(self.conn(pm)["kind"], "pmcc_files")
        ms = os.path.join(self.tmp, "ms")
        db = F.mindshare_db(os.path.join(self.tmp, "ms-data", "ledger.db"))
        F.write(os.path.join(ms, ".claude", "settings.json"), json.dumps({"hooks": {"SessionStart": [{"hooks": [
            {"type": "command", "command": "python3 -m mindshare.cli hook --ledger %s" % db}]}]}}))
        sysmsg, ctx = self.start(ms)                    # 0.8.0: 사람 화면 글 · 연결 질문은 그대로 없고, Claude 에게 그 폴더 명령 규칙만
        self.assertEqual(sysmsg, "")
        self.assertTrue(ctx.startswith("[이슈 추적기 · Mindshare]"), ctx)
        self.assertNotIn("issue_connect", ctx)
        self.assertNotIn("첫 답 첫머리", ctx)
        text, err = self.tool(ms, "issue_connect", {"choice": "1"})
        self.assertTrue(err)
        self.assertIn("Mindshare", text)
        self.assertEqual(self.conn(ms)["kind"], "mindshare_ledger")

    def test_a_connected_folder_can_be_switched_back_to_this_computer(self):
        md = os.path.join(self.tmp, "md")
        F.md_folder(md)
        self.start(md)
        self.assertFalse(self.tool(md, "issue_connect", {"choice": "1"})[1])
        self.assertEqual(self.conn(md)["kind"], "md_folder")
        listed, _ = self.tool(md, "issue_connect", {})
        self.assertIn("지금", listed)                                        # 지금 어디와 이어져 있는지
        no = next(l.split(")")[0].strip() for l in listed.splitlines() if "이 컴퓨터에만" in l)
        self.assertFalse(self.tool(md, "issue_connect", {"choice": no})[1])
        self.assertEqual(self.conn(md)["kind"], "plugin_store")
        made, err = self.tool(md, "issue_new", {"title": "이제 여기 적음", "name": "now-local"})
        self.assertFalse(err, made)

    def test_a_plain_yes_with_several_places_is_refused_and_writes_nothing(self):
        """반증 V2(2026-12-01): issues/ 와 TODO.md 가 둘 다 있는 폴더에서 「예」류가 오면 첫 후보로 굳었다(번호를 안 골랐는데).
        후보가 여럿이면 「예」류는 거절하고 번호로 고르라며 목록을 돌려주고 아무것도 쓰지 않는다. 후보가 하나면 지금처럼 받는다."""
        two = os.path.join(self.tmp, "two-places")
        F.md_folder(two)
        F.todo_file(two)
        _, ctx = self.start(two)
        self.assertIn("번호로", ctx)
        before = json.dumps(self.conn(two), sort_keys=True)
        for said in ("yes", "예", "네", "좋아요", "ok", "OK", "넵"):
            text, err = self.tool(two, "issue_connect", {"choice": said})
            self.assertTrue(err, (said, text))
            self.assertIn("번호", text, said)
            self.assertIn("1)", text, said)
            self.assertIn("2)", text, said)
            self.assertEqual(json.dumps(self.conn(two), sort_keys=True), before, said)   # 연결 기억 그대로(아무것도 안 씀)
        text, err = self.tool(two, "issue_connect", {"choice": "2"})
        self.assertFalse(err, text)
        self.assertEqual((self.conn(two)["kind"], self.conn(two)["how"]), ("todo_file", "asked"))
        one = self.todo_folder("one-place")                                   # 후보 하나: 「예」는 그대로 받는다
        self.start(one)
        self.assertFalse(self.tool(one, "issue_connect", {"choice": "네"})[1])
        self.assertEqual(self.conn(one)["kind"], "todo_file")

    def test_the_app_question_with_several_places_tells_claude_a_plain_yes_needs_a_number(self):
        two = os.path.join(self.tmp, "two-places")
        F.md_folder(two)
        F.todo_file(two)
        _, ctx = self.start(two)
        self.assertIn("번호를 다시", ctx)

    def test_proposal_question_takes_yes_later_and_edit(self):
        plain = os.path.join(self.tmp, "plain")
        F.git_project(plain)
        _, ctx = self.start(plain)
        self.assertIn("issue_connect", ctx)
        self.assertIn("feat/coupon", ctx)
        self.assertIn("고쳐서", ctx)
        text, err = self.tool(plain, "issue_connect", {"choice": "yes"})
        self.assertFalse(err, text)
        codes = sorted(i["code"] for i in self.issues().values())
        self.assertTrue(codes)
        self.assertTrue(all(c.startswith("ISS-%s-" % DAY) for c in codes), codes)
        self.assertEqual(self.conn(plain)["how"], "proposed-yes")
        p2 = os.path.join(self.tmp, "plain2")
        F.git_project(p2)
        self.start(p2)
        self.assertFalse(self.tool(p2, "issue_connect", {"choice": "나중에"})[1])
        self.assertEqual(self.conn(p2)["how"], "declined")
        self.assertEqual(len(self.issues()), len(codes))
        p3 = os.path.join(self.tmp, "plain3")
        F.git_project(p3)
        self.start(p3)
        text, err = self.tool(p3, "issue_connect", {"choice": "edit"})
        self.assertFalse(err, text)
        self.assertIn("issue_new", text)
        self.assertIn("feat/coupon", text)
        self.assertEqual(self.conn(p3)["how"], "edited")
        self.assertEqual(len(self.issues()), len(codes))

    def test_after_the_proposal_is_answered_the_command_lists_places_not_the_proposal_again(self):
        """자기 검토에서 찾음(2026-12-01): 제안에 답한 뒤 /issue-tracker:connect 를 치면 제안 목록이 또 나오고 「예」가 다시 먹혔다.
        제안은 처음 연결할 때 한 번이다(답이 없어 넘어간 경우는 명령으로 답할 수 있다). 정한 뒤에는 이어 볼 곳 목록만 보인다."""
        plain = os.path.join(self.tmp, "plain")
        F.git_project(plain)
        self.start(plain)
        self.assertFalse(self.tool(plain, "issue_connect", {"choice": "yes"})[1])
        before = self.issues()
        text, err = self.tool(plain, "issue_connect", {})
        self.assertFalse(err, text)
        self.assertNotIn("후보", text)
        self.assertNotIn("feat/coupon", text)
        self.assertIn("이 컴퓨터에만", text)
        self.assertNotIn("나중에", text)                                      # 정한 뒤에는 「나중에」가 뜻이 없다
        text, err = self.tool(plain, "issue_connect", {"choice": "yes"})
        self.assertEqual(self.issues(), before, text)                        # 다시 만들지 않는다
        self.assertEqual(self.conn(plain)["kind"], "plugin_store")

    def test_an_unanswered_proposal_can_still_be_answered_by_the_command(self):
        plain = os.path.join(self.tmp, "plain")
        F.git_project(plain)
        for k in range(3):                                                   # 새 세션 세 번 · 답 없음 → 「답 없음」
            self.start(plain, sid="u%d" % k)
        self.assertEqual(self.conn(plain)["how"], "unanswered")
        text, err = self.tool(plain, "issue_connect", {})
        self.assertIn("feat/coupon", text)
        self.assertFalse(self.tool(plain, "issue_connect", {"choice": "yes"})[1])
        self.assertTrue(self.issues())
        self.assertEqual(self.conn(plain)["how"], "proposed-yes")

    def test_tool_and_command_are_there_and_the_command_is_user_only(self):
        src = F.read(os.path.join(PLUGIN, "commands", "connect.md"))
        head = src.split("---", 2)[1]
        self.assertIn("disable-model-invocation: true", head)
        self.assertNotIn("allowed-tools", head)
        self.assertNotIn("Bash", src)
        self.assertIn(TOOL + "issue_connect", src)
        self.assertIn("$ARGUMENTS", src)
        self.assertIn("issue_connect", ic.TOOL_NAMES)
        self.assertNotIn("issue_connect", ic.WRITE_TOOLS)
        p = subprocess.run([PY, SERVER], input=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n",
                           capture_output=True, text=True, encoding="utf-8", cwd=self.tmp, env=self.env(self.tmp), timeout=30)
        tools = {t["name"]: t for t in json.loads(p.stdout.splitlines()[0])["result"]["tools"]}
        self.assertIn("choice", tools["issue_connect"]["inputSchema"]["properties"])
        self.assertIn("사용자", tools["issue_connect"]["description"])            # 사용자가 고른 것만

    @F.posix_only("자동 허용은 훅을 띄운 claude 의 명령줄을 읽어 가른다 · 윈도우는 늘 끔(chk_windows AllowNoticeOnce)")
    def test_issue_connect_is_allowed_without_a_prompt_except_in_a_pm_folder(self):
        md = os.path.join(self.tmp, "md")
        F.md_folder(md)
        registry.save_connection(self.data, md, {"kind": "md_folder", "cfg": {"dir": os.path.join(md, "issues")},
                                                 "how": "asked", "at": 1.0})
        pm = os.path.join(self.tmp, "pm")
        F.pmcc_folder(pm, team=True)
        plain = os.path.join(self.tmp, "plain-folder")
        os.makedirs(plain)
        for folder, want in ((plain, "allow"), (md, "allow"), (pm, None)):
            p = entry_hook("PreToolUse", {"session_id": "s1", "cwd": folder, "tool_name": TOOL + "issue_connect",
                                          "tool_input": {"choice": "1"}}, self.data, CLAUDE_PROJECT_DIR=folder)
            got = (json.loads(p.stdout).get("hookSpecificOutput") or {}).get("permissionDecision") if p.stdout.strip() else None
            self.assertEqual(got, want, folder)


class DesktopMixed(DeskBase):
    def test_terminal_card_then_app_session_asks_the_app_way(self):
        td = self.todo_folder()
        msg, _ = self.start(td, sid="T1", CLAUDE_CODE_ENTRYPOINT="cli")
        self.assertIn("찾았습니다", msg)
        self.assertEqual(self.conn(td)["pending"].get("via", "hook"), "hook")
        msg2, ctx2 = self.start(td, sid="D2")
        self.assertNotIn("찾았습니다", msg2)
        self.assertIn("issue_connect", ctx2)
        self.assertEqual((self.conn(td)["pending"]["via"], self.conn(td)["pending"]["shown"]), ("tool", 2))
        self.assertEqual(self.say(td, "1", sid="D2"), "")
        self.assertEqual(self.conn(td)["how"], "pending")

    def test_app_question_then_terminal_session_shows_the_card_and_takes_the_next_word(self):
        td = self.todo_folder()
        self.start(td, sid="D1")
        msg, _ = self.start(td, sid="T2", CLAUDE_CODE_ENTRYPOINT="cli")
        self.assertIn("찾았습니다", msg)
        self.assertEqual(self.conn(td)["pending"]["via"], "hook")
        out = self.say(td, "1", sid="T2", CLAUDE_CODE_ENTRYPOINT="cli")
        self.assertIn("연결했습니다", out)
        self.assertEqual(self.conn(td)["kind"], "todo_file")

    def test_terminal_path_is_unchanged(self):
        td = self.todo_folder()
        msg, ctx = self.start(td, CLAUDE_CODE_ENTRYPOINT="cli")
        self.assertIn("1)", msg)
        self.assertIn("바로 다음 말 하나만 답으로", ctx)
        self.assertNotIn("issue_connect", ctx)
        self.assertNotIn(FIRST, ctx)


class FirstLine(DeskBase):
    def old_issue(self, folder_name="elsewhere"):
        st = ic.Store(self.data)
        with st.tx() as db:
            ic.new_issue(db, "다른 폴더의 옛 일", ic.parse_t("2026-11-01T03:00:00+00:00"), proj=folder_name, name="old-work")
            db["welcomed"] = "2026-11-01T03:00:00+00:00"

    def test_first_install_line_goes_to_the_front_of_claudes_first_answer(self):
        e = os.path.join(self.tmp, "empty")
        os.makedirs(e)
        msg, ctx = self.start(e)
        self.assertIn(FIRST, ctx)
        self.assertIn(AFTER_GREETING, ctx)
        self.assertNotIn("맨 앞", ctx)                                       # 인사말 지침과 맨 앞 자리를 다투지 않는다
        self.assertIn(ic.WELCOME, ctx)
        self.assertIn(ic.WELCOME, msg)                                      # 사람 화면 글은 그대로(앱이 접는다)

    def test_forgotten_notice_goes_to_the_front_of_claudes_first_answer(self):
        self.old_issue()
        e = os.path.join(self.tmp, "app")
        os.makedirs(e)
        msg, ctx = self.start(e)
        self.assertIn(FIRST, ctx)
        self.assertIn(AFTER_GREETING, ctx)
        self.assertIn("이슈 추적기: 잊혀진 1", ctx)
        self.assertIn("ISS-", ctx)

    def test_nothing_to_tell_means_no_first_line(self):
        st = ic.Store(self.data)
        with st.tx() as db:
            db["welcomed"] = "2026-11-01T03:00:00+00:00"
            db["auto_told"] = "2026-11-01T03:00:00+00:00"      # 0.6.0 안내도 이미 본 사람(그 안내는 chk_auto_structure News)
        e = os.path.join(self.tmp, "app")
        os.makedirs(e)
        _, ctx = self.start(e)
        self.assertNotIn(FIRST, ctx)

    def test_terminal_gets_no_first_line_instruction(self):
        self.old_issue()
        e = os.path.join(self.tmp, "app")
        os.makedirs(e)
        msg, ctx = self.start(e, CLAUDE_CODE_ENTRYPOINT="cli")
        self.assertIn("잊혀진 1", msg)
        self.assertNotIn(FIRST, ctx)

    def test_quiet_folders_say_nothing_in_the_app_either(self):
        self.old_issue()
        pm = os.path.join(self.tmp, "pm")
        F.pmcc_folder(pm, team=True)
        self.assertEqual(self.start(pm), ("", ""))

    def test_compact_repeats_nothing(self):
        self.old_issue()
        e = os.path.join(self.tmp, "app")
        os.makedirs(e)
        _, ctx = self.start(e, source="compact")
        self.assertNotIn(FIRST, ctx)

    def test_first_line_comes_before_the_question(self):
        td = self.todo_folder()
        _, ctx = self.start(td)
        self.assertIn(FIRST, ctx)
        self.assertLess(ctx.index(FIRST), ctx.index("issue_connect"))

    def test_connected_folder_gets_the_first_line_and_where_its_issues_are(self):
        self.old_issue()
        md = os.path.join(self.tmp, "md")
        F.md_folder(md)
        registry.save_connection(self.data, md, {"kind": "md_folder", "cfg": {"dir": os.path.join(md, "issues")},
                                                 "how": "asked", "at": 1.0})
        _, ctx = self.start(md)
        self.assertIn(FIRST, ctx)
        self.assertIn("이 폴더의 이슈는", ctx)

    def test_claude_desktop_3p_is_the_app_too(self):
        td = self.todo_folder()
        msg, ctx = self.start(td, CLAUDE_CODE_ENTRYPOINT="claude-desktop-3p")
        self.assertNotIn("찾았습니다", msg)
        self.assertIn("issue_connect", ctx)


if __name__ == "__main__":
    unittest.main()
