"""첫 연결(처음 켠 폴더) 시험 — 찾고, 고를 것이 있을 때만 한 번 묻고, 폴더별로 기억한다.

원칙(2026-11-30 확정): 팀원은 PMCC 를 안 쓴다고 가정한다. 이슈를 이미 어딘가에 적고 있으면 그곳에 연결하고,
이슈로 나눠 적지 않던 프로젝트면 이슈로 나눠 적는 방식과 그 프로젝트에서 뽑은 첫 이슈 후보를 한 장으로 제안한다.
동의 없이 아무것도 만들지 않는다. 「예」로 만든 이슈는 이 컴퓨터 기록에만 적는다(저장소에 파일을 만들지 않는다).
빈 폴더·PM 폴더는 묻지 않는다 · 짧은 답(번호·예·나중에)은 훅이 받는다 · 헤드리스는 묻지 않는다.
다른 곳에 연결된 폴더에서는 이 추적기 기록에 만들거나 바꾸지 않는다(훅 · 도구 서버 · 터미널 명령 모두).
"""
import json
import re
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "lib", "connect"))

import support as F  # noqa: E402
import issues_core as ic  # noqa: E402
import onboard  # noqa: E402
import registry  # noqa: E402
import follow  # noqa: E402

HOOK = os.path.join(PLUGIN, "hooks", "hook.py")
SERVER = os.path.join(PLUGIN, "mcp", "server.py")
CLI = os.path.join(PLUGIN, "bin", "issue-tracker")
PY = sys.executable
NOW = "2026-11-30T03:00:00+00:00"

# PMCC 를 모르는 팀원이 읽는 글에 그대로 나오면 안 되는 PMCC 낱말(처음 나올 때 풀거나 바꾼다)
JARGON = ("엑스트라", "깨울 조건", "PMCC", "ask_after", "discovered_in", "CAND", "정산", "원장", "outbox", "갈래",
          "일감", "장치", "반증", "detached_from", "in_review", "」 가지", "합치지 않은 가지", "이슈 창")


def fake_gh_path(d):
    b = os.path.join(d, "bin")
    F.fake_command(b, "gh", "exit 0\n")
    return b


class Discover(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.env = {"PATH": F.tool_path(fake_gh_path(self.d)), **F.home_env(os.path.join(self.d, "home")),
                    "CLAUDE_CONFIG_DIR": os.path.join(self.d, "cfg")}

    def tearDown(self):
        self.tmp.cleanup()

    def test_empty_is_silent(self):
        f = os.path.join(self.d, "empty")
        os.makedirs(f)
        self.assertEqual(onboard.discover(f, self.env)["mode"], "silent")

    def test_md_folder_asks(self):
        f = os.path.join(self.d, "md")
        F.md_folder(f)
        r = onboard.discover(f, self.env)
        self.assertEqual(r["mode"], "ask")
        self.assertEqual(r["candidates"][0]["kind"], "md_folder")
        self.assertIn("4", r["candidates"][0]["evidence"])          # 이슈 파일 4개(README 제외)

    def test_github_remote_with_issue_refs_asks(self):
        f = os.path.join(self.d, "gh")
        F.git_project(f, remote="https://github.com/demo/app.git", issue_refs=True)
        r = onboard.discover(f, self.env)
        self.assertEqual(r["mode"], "ask")
        gh = [c for c in r["candidates"] if c["kind"] == "github_issues"][0]
        self.assertEqual(gh["cfg"], {"repo": "demo/app"})
        self.assertIn("#", gh["evidence"])

    def test_pr_numbers_alone_do_not_offer_github(self):
        f = os.path.join(self.d, "pronly")
        os.makedirs(f)
        F.git(f, "init", "-q", "-b", "main")
        for i, msg in enumerate(["Merge pull request #41 from team/feat", "feat: 쿠폰 칸 (PR #42)", "fix: 반올림 (#43)"]):
            F.write(os.path.join(f, "a%d.txt" % i), msg)
            F.git(f, "add", "-A")
            F.git(f, "commit", "-q", "-m", msg, env_date="2026-11-2%dT10:00:00+09:00" % i)
        F.git(f, "remote", "add", "origin", "https://github.com/demo/app.git")
        r = onboard.discover(f, self.env)
        gh = [c for c in r["candidates"] if c["kind"] == "github_issues"]
        self.assertTrue(gh and not gh[0]["available"], gh)
        self.assertNotEqual(r["mode"], "ask")

    def test_github_without_gh_is_not_offered(self):
        f = os.path.join(self.d, "gh2")
        F.git_project(f, remote="git" "@github.com:demo/app.git", issue_refs=True)
        r = onboard.discover(f, dict(self.env, PATH=F.tool_path()))
        self.assertFalse([c for c in r["candidates"] if c["kind"] == "github_issues" and c["available"]])

    def test_pm_marks_are_owned_no_question(self):
        team = os.path.join(self.d, "team")
        F.pmcc_folder(team, team=True)
        solo = os.path.join(self.d, "solo")
        F.pmcc_folder(solo, team=False)
        for f in (team, os.path.join(team, "issues"), solo):
            r = onboard.discover(f, self.env)
            self.assertEqual((r["mode"], r["owned"]["kind"]), ("owned", "pmcc_files"), f)
        self.assertEqual(onboard.discover(os.path.join(team, "issues"), self.env)["owned"]["cfg"]["root"],
                         os.path.realpath(team))

    def test_mindshare_hook_is_owned(self):
        f = os.path.join(self.d, "ms")
        db = F.mindshare_db(os.path.join(self.d, "home", ".mindshare", "book.sqlite"))
        F.write(os.path.join(f, ".claude", "settings.json"), json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [
            {"type": "command", "command": "/x/.venv/bin/python -m mindshare.cli --project %s --ledger %s hook user-prompt" % (f, db)}]}]}}))
        r = onboard.discover(f, self.env)
        self.assertEqual((r["mode"], r["owned"]["kind"], r["owned"]["cfg"]["db"]), ("owned", "mindshare_ledger", db))

    def test_notion_is_not_offered_even_when_set_up(self):
        """노션은 연결하지 않는다(2026-11-30 결정) — 노션 연결이 설정돼 있어도 후보에도 카드에도 안 나온다."""
        f = os.path.join(self.d, "nt")
        F.md_folder(f)
        F.write(os.path.join(self.env["CLAUDE_CONFIG_DIR"], ".claude.json"),
                json.dumps({"mcpServers": {"notion": {"command": "npx", "env": {"NOTION_TOKEN": "fake-not-a-token"}}}}))
        F.write(os.path.join(f, ".mcp.json"), json.dumps({"mcpServers": {"notion": {"command": "npx"}}}))
        r = onboard.discover(f, self.env)
        self.assertEqual([c["kind"] for c in r["candidates"]], ["md_folder"])
        card = onboard.card_text(r)
        self.assertNotIn("노션", card)
        self.assertNotIn("fake-not-a-token", json.dumps(r, ensure_ascii=False))

    def test_commits_only_proposes_with_real_candidates(self):
        f = os.path.join(self.d, "plain")
        F.git_project(f)
        r = onboard.discover(f, self.env)
        self.assertEqual(r["mode"], "propose")
        titles = [c["title"] for c in r["proposal"]["candidates"]]
        self.assertTrue(1 <= len(titles) <= onboard.PROPOSE_MAX, titles)
        joined = " / ".join(titles)
        self.assertIn("feat/coupon", joined)                    # 안 합친 브랜치
        self.assertIn("첫 화면 안내 문구", joined)               # README 의 안 끝난 할 일
        self.assertIn("2곳", joined)                            # TODO·FIXME 2곳
        self.assertNotIn("설치 안내", joined)                    # 끝난 체크는 후보 아님

    def test_finding_does_not_touch_the_project(self):
        """찾기는 읽기만 — 저장소 상태(git status)와 파일 목록이 그대로다."""
        f = os.path.join(self.d, "plain2")
        F.git_project(f)
        before = (F.git(f, "status", "--porcelain"), sorted(os.listdir(f)))
        onboard.discover(f, self.env)
        self.assertEqual((F.git(f, "status", "--porcelain"), sorted(os.listdir(f))), before)


class Texts(unittest.TestCase):
    def test_user_facing_texts_have_no_pmcc_jargon(self):
        with tempfile.TemporaryDirectory() as d:
            env = {"PATH": F.tool_path(fake_gh_path(d)), **F.home_env(d), "CLAUDE_CONFIG_DIR": os.path.join(d, "cfg")}
            md = os.path.join(d, "md")
            F.md_folder(md)
            plain = os.path.join(d, "plain")
            F.git_project(plain)
            for f in (md, plain):
                r = onboard.discover(f, env)
                for text in (onboard.card_text(r), onboard.context_text(r, "카드")):
                    for w in JARGON:
                        self.assertNotIn(w, text, (f, w))
                    self.assertNotIn("—", text, f)
            self.assertIn("나중에", onboard.card_text(onboard.discover(plain, env)))


class Flow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.data = os.path.join(d, "data")
        self.env = {"PATH": F.tool_path(fake_gh_path(d)), **F.home_env(d), "CLAUDE_CONFIG_DIR": os.path.join(d, "cfg"),
                    "CLAUDE_CODE_ENTRYPOINT": "cli"}
        self.md = os.path.join(d, "md")
        F.md_folder(self.md)
        self.plain = os.path.join(d, "plain")
        F.git_project(self.plain)

    def tearDown(self):
        self.tmp.cleanup()

    def test_ask_once_number_answer_saves(self):
        s = onboard.session_start(self.data, self.md, self.env, "S1", now=1.0)
        self.assertIn("1)", s["system"])
        self.assertTrue(s["context"])
        a = onboard.user_prompt(self.data, self.md, self.env, "S1", "1", now=2.0)
        self.assertIn("연결", a["context"])
        conn = registry.get_connection(self.data, self.md)
        self.assertEqual((conn["kind"], conn["how"]), ("md_folder", "asked"))
        self.assertIsNone(onboard.session_start(self.data, self.md, self.env, "S2", now=3.0)["system"])
        F.assert_mode(self, os.path.join(self.data, registry.CONN_NAME), 0o600)

    def test_unanswered_is_asked_once_more_then_not_again(self):
        onboard.session_start(self.data, self.md, self.env, "S1", now=1.0)
        onboard.user_prompt(self.data, self.md, self.env, "S1", "결제 화면부터 보자", now=2.0)
        s2 = onboard.session_start(self.data, self.md, self.env, "S2", now=3.0)
        self.assertIn("1)", s2["system"] or "")                                  # 다음 세션에 한 번 더
        onboard.user_prompt(self.data, self.md, self.env, "S2", "결제 화면부터 보자", now=4.0)
        s3 = onboard.session_start(self.data, self.md, self.env, "S3", now=5.0)
        self.assertNotIn("1)", s3["system"] or "")
        self.assertEqual((registry.get_connection(self.data, self.md)["kind"], registry.get_connection(self.data, self.md)["how"]),
                         ("plugin_store", "unanswered"))

    def test_answer_in_other_session_is_ignored(self):
        onboard.session_start(self.data, self.md, self.env, "S1", now=1.0)
        self.assertIsNone(onboard.user_prompt(self.data, self.md, self.env, "OTHER", "1", now=2.0)["context"])
        self.assertEqual(registry.get_connection(self.data, self.md)["how"], "pending")

    def test_headless_does_not_ask_or_consume(self):
        env = dict(self.env, CLAUDE_CODE_ENTRYPOINT="sdk-cli")
        self.assertIsNone(onboard.session_start(self.data, self.md, env, "H1", now=1.0)["system"])
        self.assertIsNone(registry.get_connection(self.data, self.md))
        self.assertIn("1)", onboard.session_start(self.data, self.md, self.env, "S1", now=2.0)["system"])

    def test_propose_later_creates_nothing(self):
        onboard.session_start(self.data, self.plain, self.env, "S1", now=1.0)
        a = onboard.user_prompt(self.data, self.plain, self.env, "S1", "나중에", now=2.0)
        self.assertFalse(os.path.exists(os.path.join(self.data, "issues.json")))
        self.assertEqual(registry.get_connection(self.data, self.plain)["how"], "declined")
        self.assertTrue(a["context"])

    def test_propose_edit_hands_to_claude(self):
        onboard.session_start(self.data, self.plain, self.env, "S1", now=1.0)
        a = onboard.user_prompt(self.data, self.plain, self.env, "S1", "고쳐서 2번은 빼고 만들어", now=2.0)
        self.assertIn("issue_new", a["context"])
        self.assertFalse(os.path.exists(os.path.join(self.data, "issues.json")))

    def test_propose_yes_without_a_creator_makes_nothing(self):
        """만드는 일은 issues_core 하나가 한다 — 만드는 함수를 안 주면 아무것도 쓰지 않는다(따로 짠 파일 쓰기 없음)."""
        onboard.session_start(self.data, self.plain, self.env, "S1", now=1.0)
        onboard.user_prompt(self.data, self.plain, self.env, "S1", "예", now=2.0)
        self.assertFalse(os.path.exists(os.path.join(self.data, "issues.json")))

    def test_ensure_owned_fills_pm_folder_without_session_start(self):
        pm = os.path.join(self.tmp.name, "pm2")
        F.pmcc_folder(pm, team=True)
        onboard.ensure_owned(self.data, os.path.join(pm, "issues"))
        self.assertEqual(registry.get_connection(self.data, pm)["kind"], "pmcc_files")
        self.assertIsNone(onboard.ensure_owned(self.data, self.md))
        self.assertIsNone(registry.get_connection(self.data, self.md))

    def test_owned_connects_silently(self):
        pm = os.path.join(self.tmp.name, "pm")
        F.pmcc_folder(pm, team=True)
        self.assertIsNone(onboard.session_start(self.data, pm, self.env, "S1", now=1.0)["system"])
        self.assertEqual(registry.get_connection(self.data, pm)["how"], "auto")


class HookBase(unittest.TestCase):
    """훅을 실제 꼴(표준 입력 JSON · 환경 변수)로 부르는 도우미(이 클래스에는 시험이 없다)."""

    def setUp(self):
        self.tmp = F.tmpdir("it-onb-", self)
        self.data = os.path.join(self.tmp, "data")
        self.bin = fake_gh_path(self.tmp)

    def env(self, folder, **kw):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": NOW, "CLAUDE_PROJECT_DIR": folder,
                    "CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "cfg"),
                    **F.home_env(os.path.join(self.tmp, "home")), "ISSUE_TRACKER_AUTOALLOW": "0",
                    "PATH": F.tool_path(self.bin) if F.ON_WINDOWS else self.bin + ":" + os.environ.get("PATH", "/usr/bin:/bin")})
        env.update(kw)
        return env

    def hook(self, event, folder, payload=None, **kw):
        p = {"hook_event_name": event, "cwd": folder, "session_id": "S1"}
        p.update(payload or {})
        r = subprocess.run([PY, HOOK, event], input=json.dumps(p, ensure_ascii=False), capture_output=True, text=True, encoding="utf-8",
                           env=self.env(folder, **kw), timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else {}

    def start(self, folder, **kw):
        o = self.hook("SessionStart", folder, {"source": "startup"}, **kw)
        return o.get("systemMessage") or "", ((o.get("hookSpecificOutput") or {}).get("additionalContext") or "")

    def say(self, folder, prompt, **kw):
        o = self.hook("UserPromptSubmit", folder, {"prompt": prompt}, **kw)
        return (o.get("hookSpecificOutput") or {}).get("additionalContext") or ""


class HookFlow(HookBase):
    """훅을 실제 꼴로 불러 첫 연결 흐름을 끝까지 본다."""

    def test_md_folder_card_then_number_answer_connects(self):
        md = os.path.join(self.tmp, "md")
        F.md_folder(md)
        msg, ctx = self.start(md)
        self.assertIn("일을 적어 둔 곳을 찾았습니다", msg)
        self.assertIn("1)", msg)
        self.assertIn("바로 다음 말 하나만 답으로", ctx)
        self.assertNotIn("맨 앞에", ctx)                    # 답을 받는 때가 지난 뒤에 카드를 다시 보이면 그 답은 안 받힌다
        out = self.say(md, "1")
        self.assertIn("연결했습니다", out)
        self.assertEqual(registry.get_connection(self.data, md)["kind"], "md_folder")
        msg2, _ = self.start(md)
        self.assertNotIn("찾았습니다", msg2)                                  # 한 번만

    def test_commits_only_yes_writes_only_this_computer_record(self):
        plain = os.path.join(self.tmp, "plain")
        F.git_project(plain)
        files_before = sorted(os.listdir(plain))
        status_before = F.git(plain, "status", "--porcelain")
        msg, _ = self.start(plain)
        self.assertIn("저장소에 파일을 만들지 않습니다", msg)
        out = self.say(plain, "예")
        self.assertIn("만들었습니다", out)
        db = json.loads(F.read(os.path.join(self.data, "issues.json")))
        self.assertTrue(db["issues"])
        for k, it in db["issues"].items():
            self.assertTrue(ic.usable_issue(k, it), it)                       # issues_core 가 만든 온전한 이슈
            self.assertEqual((it["proj"], it["pa"], it["st"]), ("plain", None, ic.ST_RUN))
        for it in db["issues"].values():                                     # 새 이름 ISS-YYMMDD-코드명(2026-12-01)
            self.assertRegex(it["code"], r"^ISS-\d{6}-[a-z][a-z0-9]*(-[a-z0-9]+)+$")
        self.assertEqual((sorted(os.listdir(plain)), F.git(plain, "status", "--porcelain")), (files_before, status_before))
        F.assert_mode(self, os.path.join(self.data, "issues.json"), 0o600)

    def test_empty_folder_and_pm_folder_are_not_asked(self):
        empty = os.path.join(self.tmp, "empty")
        os.makedirs(empty)
        msg, _ = self.start(empty)
        self.assertNotIn("찾았습니다", msg)
        self.assertNotIn("만들까요", msg)
        pm = os.path.join(self.tmp, "pm")
        F.pmcc_folder(pm, team=True)
        msg, ctx = self.start(pm)
        self.assertEqual((msg, ctx), ("", ""))
        self.assertEqual((registry.get_connection(self.data, pm) or {}).get("kind"), "pmcc_files")

    def test_first_install_in_a_folder_with_a_card_still_says_it_is_on(self):
        """설치 뒤 처음 연 폴더에 카드가 떠도 「켜졌습니다」 한 줄은 보인다(안내서 확인 단계가 이 줄을 본다). 카드는 그다음."""
        md = os.path.join(self.tmp, "md")
        F.md_folder(md)
        msg, _ = self.start(md)
        lines = msg.split("\n")
        self.assertTrue(lines[0].startswith("이슈 추적기가 켜졌습니다"), lines[0])
        self.assertIn("찾았습니다", lines[1])

    def test_folder_already_tracked_here_is_not_asked(self):
        """앞 판부터 이 추적기로 이슈를 적어 온 폴더는 처음 켠 폴더가 아니다. 묻지 않고 이 추적기 기록으로 둔다."""
        md = os.path.join(self.tmp, "md")
        F.md_folder(md)
        st = ic.Store(self.data)
        with st.tx() as db:
            ic.new_issue(db, "이미 적어 둔 일", ic.parse_t("2026-11-28T03:00:00+00:00"), proj="md")
            db["welcomed"] = "2026-11-01T03:00:00+00:00"
        msg, ctx = self.start(md)
        self.assertNotIn("찾았습니다", msg)
        self.assertIn("이미 적어 둔 일", ctx)
        conn = registry.get_connection(self.data, md)
        self.assertEqual((conn["kind"], conn["how"]), ("plugin_store", "tracked"))
        self.assertIsNone(registry.write_refusal(self.data, md))              # 이 추적기로 계속 적는다

    def test_headless_session_is_not_asked(self):
        md = os.path.join(self.tmp, "md")
        F.md_folder(md)
        msg, ctx = self.start(md, CLAUDE_CODE_ENTRYPOINT="sdk-cli")
        self.assertNotIn("찾았습니다", msg)
        self.assertIsNone(registry.get_connection(self.data, md))

    def test_forgotten_notice_comes_before_the_card(self):
        st = ic.Store(self.data)
        with st.tx() as db:
            ic.new_issue(db, "다른 폴더의 옛 일", ic.parse_t("2026-11-01T03:00:00+00:00"), proj="elsewhere")
            db["welcomed"] = "2026-11-01T03:00:00+00:00"
        md = os.path.join(self.tmp, "md")
        F.md_folder(md)
        msg, _ = self.start(md)
        lines = msg.split("\n")
        self.assertTrue(lines[0].startswith("이슈 추적기: 잊혀진 1"), lines[0])
        self.assertIn("찾았습니다", msg)

    def test_prompt_hook_leaves_the_follow_signal_even_in_a_pm_folder(self):
        pm = os.path.join(self.tmp, "pm")
        F.pmcc_folder(pm, team=True)
        self.say(pm, "오늘 할 일 정리하자")
        self.assertEqual(follow.load(self.data)["current"]["name"], "pm")
        other = os.path.join(self.tmp, "app")
        os.makedirs(other)
        self.say(other, "<task-notification>\n<task-id>x</task-id>")              # 기계 글은 거른다
        self.assertEqual(follow.load(self.data)["current"]["name"], "pm")
        raw = F.read(os.path.join(self.data, "follow.json"))
        self.assertNotIn(self.tmp, raw)


class ConnectedElsewhere(unittest.TestCase):
    """다른 곳(md 이슈 폴더 등)에 연결된 폴더에서는 이 추적기 기록에 만들거나 바꾸지 않는다 — 훅 · 도구 서버 · 터미널 명령 모두.
    시제품은 훅만 막아 터미널 명령 new·set 이 뚫려 있었다(시제품 신고). 보기는 된다."""

    def setUp(self):
        self.tmp = F.tmpdir("it-else-", self)
        self.data = os.path.join(self.tmp, "data")
        self.work = os.path.join(self.tmp, "md")
        F.md_folder(self.work)
        registry.save_connection(self.data, self.work, {"kind": "md_folder", "cfg": {"dir": os.path.join(self.work, "issues")},
                                                        "how": "asked"})
        st = ic.Store(self.data)
        with st.tx() as db:
            ic.new_issue(db, "다른 폴더 일", ic.parse_t(NOW), proj="other")

    def env(self, **kw):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": NOW, "CLAUDE_PROJECT_DIR": self.work})
        env.update(kw)
        return env

    def server(self, msgs):
        p = subprocess.run([PY, SERVER], input="\n".join(json.dumps(m, ensure_ascii=False) for m in msgs) + "\n",
                           capture_output=True, text=True, encoding="utf-8", env=self.env(), cwd=self.work, timeout=30)
        return [json.loads(l) for l in p.stdout.splitlines() if l.strip()]

    def test_terminal_new_and_set_refuse(self):
        before = F.read(os.path.join(self.data, "issues.json"), "rb")
        for args in (["new", "여기서 만들 일"], ["set", "A", "--status", "끝남"]):
            p = subprocess.run([PY, CLI] + args, capture_output=True, text=True, encoding="utf-8", env=self.env(), cwd=self.work, timeout=30)
            self.assertEqual(p.returncode, 2, (args, p.stdout, p.stderr))
            self.assertIn("이슈 폴더(md 파일)", p.stderr)
        self.assertEqual(F.read(os.path.join(self.data, "issues.json"), "rb"), before)
        p = subprocess.run([PY, CLI, "view"], capture_output=True, text=True, encoding="utf-8", env=self.env(), cwd=self.work, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_terminal_refuses_when_started_inside_the_connected_folder(self):
        sub = os.path.join(self.work, "issues")
        env = self.env()
        env.pop("CLAUDE_PROJECT_DIR")
        p = subprocess.run([PY, CLI, "new", "아래 폴더에서"], capture_output=True, text=True, encoding="utf-8", env=env, cwd=sub, timeout=30)
        self.assertEqual(p.returncode, 2, p.stdout)

    def test_tool_server_refuses_writes_shows_list_and_gives_no_guide(self):
        init = {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}
        call = lambda i, name, args: {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": args}}
        out = self.server([init, call(1, "issue_new", {"title": "여기서"}), call(2, "issue_update", {"code": "A", "status": "끝남"}),
                           call(3, "issue_list", {"all": True})])
        self.assertNotIn("instructions", out[0]["result"])
        for o in out[1:3]:
            self.assertTrue(o["result"]["isError"], o)
            self.assertIn("이슈 폴더(md 파일)", o["result"]["content"][0]["text"])
        self.assertFalse(out[3]["result"]["isError"])
        self.assertIn("다른 폴더 일", out[3]["result"]["content"][0]["text"])

    def test_hook_denies_write_tools(self):
        for name, decision in (("issue_new", "deny"), ("issue_update", "deny")):
            r = subprocess.run([PY, HOOK, "PreToolUse"], capture_output=True, text=True, encoding="utf-8", env=self.env(), timeout=30,
                               input=json.dumps({"hook_event_name": "PreToolUse", "cwd": self.work,
                                                 "tool_name": ic.TOOL_PREFIX + name, "tool_input": {}}))
            self.assertEqual(r.returncode, 0, r.stderr)
            o = json.loads(r.stdout) if r.stdout.strip() else {}                # 아무 말도 없으면 = 거절 안 함(평소 승인 창)
            self.assertEqual((o.get("hookSpecificOutput") or {}).get("permissionDecision"), decision, name)
            self.assertIn("이슈 폴더(md 파일)", o["hookSpecificOutput"]["permissionDecisionReason"])

    def test_sessions_here_tell_forgetting_but_never_offer_this_tracker_to_write(self):
        """크리티컬 수리 뒤: 연결된 폴더도 첫 줄 잊힘 알림은 띄운다(그 폴더 이슈 포함). 이 추적기로 만들라는 안내는 하지 않는다.
        (전에는 아무 말도 안 해서 맥 이슈 창이 없는 팀원에게는 그 폴더의 잊힘이 안 보였다.)"""
        r = subprocess.run([PY, HOOK, "SessionStart"], capture_output=True, text=True, encoding="utf-8", timeout=30,
                           env=self.env(ISSUE_TRACKER_NOW="2026-12-30T03:00:00+00:00", CLAUDE_CODE_ENTRYPOINT="cli"),
                           input=json.dumps({"hook_event_name": "SessionStart", "cwd": self.work, "source": "startup"}))
        o = json.loads(r.stdout)
        first = o["systemMessage"].split("\n")[0]
        self.assertTrue(first.startswith("이슈 추적기: 잊혀진"), first)
        self.assertIn("md: 로그인 오류 고치기", first)
        ctx = o["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn("issue_new", ctx)
        self.assertIn("이슈 폴더(md 파일)", ctx)


class CardAnswerScope(unittest.TestCase):
    """팀원 초대 전 재검증(2026-11-30) 결함 1·2·7. 카드 답으로 받는 말은 짧은 답(번호 · 예 · 나중에 · 15자 이하)과
    「고쳐서 …」 꼴뿐이다. 「수정해줘 로그인 화면…」 같은 평소 작업 요청은 카드 답이 아니고 카드도 닫지 않는다
    (전에는 「고쳐」·「수정」으로 시작하면 길이와 상관없이 답으로 먹어 카드가 닫히고, 그 뒤의 「예」가 버려졌다).
    헤드리스 세션은 떠 있는 카드를 건드리지 않는다(전에는 「답 없음」으로 바꿔 원래 세션의 답이 버려졌다)."""

    def setUp(self):
        self.tmp = F.tmpdir("it-ans-", self)
        self.data = os.path.join(self.tmp, "data")
        self.env = {"PATH": F.tool_path(fake_gh_path(self.tmp)), **F.home_env(self.tmp),
                    "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "cfg"), "CLAUDE_CODE_ENTRYPOINT": "cli"}
        self.plain = os.path.join(self.tmp, "plain")
        F.git_project(self.plain)
        self.md = os.path.join(self.tmp, "md")
        F.md_folder(self.md)
        self.made = []

    def creator(self, _data, _pj, items, _now):
        titles = [t for t, *_ in items]                   # 훅이 넘기는 꼴: [(제목, 코드명, 부모 차례)] (이름 규칙 2026-12-01 · 부모 2026-12-09)
        for _, nm, *_ in items:
            ic.normalize_name(nm)                         # 코드명은 언제나 맞는 꼴
        self.made.append(titles)
        return ["ISS-261201-x 「%s」" % titles[0]]

    def how(self, folder):
        return registry.get_connection(self.data, folder)["how"]

    def test_work_requests_starting_with_fix_words_are_not_card_answers(self):
        for i, prompt in enumerate(("수정해줘 로그인 화면에서 비밀번호 틀리면 앱이 죽는 버그가 있어", "고쳐줘 결제 버튼이 안 눌려",
                                    "수정", "고쳐", "고쳐서", "고쳐서   ", "고쳐서.", "고쳐서 !")):
            data = os.path.join(self.tmp, "w%d" % i)
            onboard.session_start(data, self.plain, self.env, "S1", now=1.0)
            a = onboard.user_prompt(data, self.plain, self.env, "S1", prompt, now=2.0, creator=self.creator)
            self.assertTrue(a.get("folded"), prompt)                                 # 답이 아니다: 이번 세션은 접는다
            self.assertNotIn("만들었습니다", a["context"], prompt)
            conn = registry.get_connection(data, self.plain)
            self.assertEqual((conn["how"], conn["pending"].get("folded")), ("pending", True), prompt)   # 다음 세션에 한 번 더
        self.assertEqual(self.made, [])

    def test_edit_form_is_taken_even_when_long(self):
        onboard.session_start(self.data, self.plain, self.env, "S1", now=1.0)
        a = onboard.user_prompt(self.data, self.plain, self.env, "S1",
                                "고쳐서 2번은 빼고 4번은 쿠폰 입력 칸 마무리로 이름을 바꿔서 만들어줘", now=2.0)
        self.assertIn("issue_new", a["context"])
        self.assertEqual(self.how(self.plain), "edited")

    def test_answers_longer_than_15_letters_are_not_taken(self):
        """상한은 받는 꼴 가운데 가장 긴 「네, 좋아요! 만들어 주세요」(15자)가 들어갈 만큼만(전에는 12자)."""
        self.assertEqual(onboard._token("가" * 15), "가" * 15)
        self.assertIsNone(onboard._token("가" * 16))
        self.assertEqual(onboard._token("나중에" + "." * 20), "나중에")               # 끝 문장부호는 세기 전에 뗀다
        onboard.session_start(self.data, self.md, self.env, "S1", now=1.0)
        a = onboard.user_prompt(self.data, self.md, self.env, "S1", "0" * 12 + "1", now=2.0)
        self.assertTrue(a.get("folded"))                                         # 답으로 안 받는다(이번 세션은 접힘)
        self.assertEqual(self.how(self.md), "pending")
        longest, over = "네, 좋아요! 만들어 주세요", "네, 좋아요!! 만들어 주세요"
        self.assertEqual((len(longest), len(over)), (15, 16))
        for i, (said, taken) in enumerate(((longest, True), (over, False))):
            data = os.path.join(self.tmp, "b%d" % i)
            onboard.session_start(data, self.plain, self.env, "S1", now=1.0)
            a = onboard.user_prompt(data, self.plain, self.env, "S1", said, now=2.0, creator=self.creator)
            self.assertEqual("만들었습니다" in (a["context"] or ""), taken, said)
            self.assertEqual(bool(a.get("folded")), not taken, said)

    def test_headless_session_leaves_a_waiting_card_alone(self):
        onboard.session_start(self.data, self.md, self.env, "S1", now=1.0)
        h = onboard.session_start(self.data, self.md, dict(self.env, CLAUDE_CODE_ENTRYPOINT="sdk-cli"), "H1", now=2.0)
        self.assertIsNone(h["system"])
        self.assertEqual(self.how(self.md), "pending")
        a = onboard.user_prompt(self.data, self.md, self.env, "S1", "1", now=3.0)
        self.assertIn("연결", a["context"])
        self.assertEqual(registry.get_connection(self.data, self.md)["kind"], "md_folder")


YES_FORMS = ("예", "네", "넵", "넹", "응", "어", "ㅇㅇ", "그래", "좋아", "좋아요", "오케이", "ok", "OK", "yes", "Yes", "y",
             "네!", "넵.", "응~", "좋아요!", "그래요", "오케이요", "웅", "ㅇ", "ㅇㅋ", "okay", "네네", "넵넵",
             "만들어", "만들어줘", "만들어 줘", "만들어 주세요", "부탁해", "부탁해요", "해 줘", "해주세요",
             "예 만들어줘", "응 만들어", "네 좋아요", "예, 부탁해", "넵 해 주세요", "그래 만들어 줘", "좋아요 만들어 주세요",
             "ok 부탁해요", "응 해줘", "네, 좋아요! 만들어 주세요")
LATER_FORMS = ("나중에", "나중에요", "다음에", "다음에요", "이따", "이따가", "됐어", "됐어요", "괜찮아", "괜찮아요", "아니", "아니요",
               "아뇨", "안 해", "안해요", "no", "No", "n", "아니오", "ㄴㄴ", "괜찮습니다", "나중에!", "나중에 할게요", "다음에 볼게요",
               "아니요, 괜찮아요", "아뇨 됐어요", "이따 할게", "아니요, 다음에 할게요")
NUMBER_FORMS = (("1", 1), ("1번", 1), ("1번이요", 1), ("1)", 1), ("1번으로", 1), ("1번으로요", 1), ("1번이에요", 1), ("１번", 1),
                ("첫 번째", 1), ("첫번째", 1), ("첫 번째요", 1), ("첫째", 1), ("두 번째로", 2), ("둘째요", 2), ("2번 할게요", 2),
                ("1번으로 해 주세요", 1), ("세 번째", 3), ("3번이요", 3))
WORK_REQUESTS = ("네 그럼 로그인 화면부터 봐줘", "응 근데 README 먼저 읽어줘", "좋아 그럼 배포 스크립트 만들어줘", "예외 처리 추가해줘",
                 "네이버 로그인 붙여줘", "그래프 축 라벨 고쳐줘", "ok 버튼 색 바꿔줘", "나중에 쓸 함수 이름 바꿔줘",
                 "아니 그게 아니라 결제 먼저", "1번 파일 열어줘", "어디서 에러 나는지 찾아줘", "좋아요 버튼 만들어줘")
STILL_OUT_OF_LIST = ("네?", "싫어", "잠깐만", "뭐가 있는데", "아니 만들어줘", "네 나중에")
# 이어 열기 수리 묶음(2026-12-01) ㉡: 카드는 새로 연 세션에서만 답을 받으므로(카드가 그 세션의 유일한 물음) 승낙·알겠다는 말은
# 꾸밈(요 · 문장부호 · ㅋㅎ)까지 받는다. 전에는 「괜찮습니다」는 받고 「좋습니다」·「알겠어」는 접었다(반증 B-다)
YES_FORMS_MORE = ("좋습니다", "알겠어", "알겠어요", "알겠습니다", "알았어", "알았어요", "오키", "콜", "네 그렇게 해주세요",
                  "응 그렇게 해줘", "그렇게 해", "그렇게 해 주세요", "넵 ㅎㅎ", "네 ㅋㅋ", "좋아요ㅎㅎ", "응 진행하자", "진행해줘",
                  "해줘", "하자", "네 진행", "좋습니다!")
NUMBER_FORMS_MORE = (("1로 가자", 1), ("2번으로 가자", 2), ("1번 갈게요", 1), ("3번이요 ㅎㅎ", 3))
# 「아니」·「괜찮아」·「됐어」 뒤에 「해」·「하자」가 붙은 말은 거절인지 「그냥 해」인지 갈린다 → 답이 아니다(반증 B-나).
# 승낙 낱말 뒤에 다른 동사(커밋해줘 · 보내)가 붙거나 동사만 다른 것도 답이 아니다(실제 대화 표본 S1 의 꼴)
NOT_ANSWERS_MORE = ("아니 해", "괜찮아 해", "괜찮아 하자", "됐어 해", "ㅋㅋ", "확인", "응 커밋해줘", "커밋해줘", "보내",
                    "응 추천대로 진행해줘", "알겠어 근데 로그인부터", "좋습니다 그럼 배포해줘")


class CardReplyWords(unittest.TestCase):
    """반증 2회차 뒤 추가 수리(2026-12-01). 카드에 흔히 하는 대답을 목록 밖이라고 접지 않는다(전에는 「넵」·「그래」·「예 만들어줘」·
    「나중에요」·「됐어」가 조용히 카드를 접었다). 「예」 쪽 낱말 뒤의 요·문장부호·짧은 동사(만들어 줘 · 부탁해요 · 해 주세요),
    「나중에」 쪽 낱말 뒤의 할게요·볼게요, 「첫 번째」·「1번으로 해 주세요」까지 받는다. 그 낱말로 시작하는 작업 요청은 답이 아니다."""

    def setUp(self):
        self.tmp = F.tmpdir("it-words-", self)
        self.data = os.path.join(self.tmp, "data")
        self.env = {"PATH": F.tool_path(fake_gh_path(self.tmp)), **F.home_env(self.tmp),
                    "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "cfg"), "CLAUDE_CODE_ENTRYPOINT": "cli"}
        self.plain = os.path.join(self.tmp, "plain")
        F.git_project(self.plain)
        self.md = os.path.join(self.tmp, "md")
        F.md_folder(self.md)
        self.made = []
        onboard.session_start(self.data, self.plain, self.env, "S1", now=1.0)
        onboard.session_start(self.data, self.md, self.env, "S1", now=1.0)
        self.waiting = {f: registry.get_connection(self.data, f) for f in (self.plain, self.md)}
        self.assertEqual([c["how"] for c in self.waiting.values()], ["pending", "pending"])

    def creator(self, _data, _pj, items, _now):
        titles = [t for t, *_ in items]                   # 훅이 넘기는 꼴: [(제목, 코드명, 부모 차례)] (이름 규칙 2026-12-01 · 부모 2026-12-09)
        for _, nm, *_ in items:
            ic.normalize_name(nm)                         # 코드명은 언제나 맞는 꼴
        self.made.append(titles)
        return ["ISS-261201-x 「%s」" % titles[0]]

    def say(self, folder, text):
        """카드를 막 띄운 상태로 되돌린 뒤 첫 말 하나를 넣는다(표본마다 같은 출발점)."""
        registry.save_connection(self.data, folder, self.waiting[folder])
        a = onboard.user_prompt(self.data, folder, self.env, "S1", text, now=2.0, creator=self.creator)
        return a, registry.get_connection(self.data, folder)

    def test_yes_forms_make_the_proposed_issues(self):
        for said in YES_FORMS:
            a, conn = self.say(self.plain, said)
            self.assertIn("만들었습니다", a["context"] or "", said)
            self.assertEqual(conn["how"], "proposed-yes", said)
        self.assertEqual(len(self.made), len(YES_FORMS))

    def test_yes_forms_on_the_choice_card_pick_the_first_choice(self):
        for said in YES_FORMS:
            a, conn = self.say(self.md, said)
            self.assertEqual((conn["kind"], conn["how"]), ("md_folder", "asked"), said)

    def test_later_forms_decline_both_cards(self):
        for folder in (self.plain, self.md):
            for said in LATER_FORMS:
                a, conn = self.say(folder, said)
                self.assertIn("나중에", a["context"] or "", said)
                self.assertEqual((conn["kind"], conn["how"]), ("plugin_store", "declined"), said)
        self.assertEqual(self.made, [])

    def test_number_forms_pick_that_choice(self):
        want = {1: ("md_folder", "asked"), 2: ("plugin_store", "asked"), 3: ("plugin_store", "declined")}
        for said, n in NUMBER_FORMS:
            a, conn = self.say(self.md, said)
            self.assertEqual((conn["kind"], conn["how"]), want[n], said)

    def test_work_requests_starting_with_answer_words_are_not_answers(self):
        self.assertGreaterEqual(len(WORK_REQUESTS), 10)
        for folder in (self.plain, self.md):
            for said in WORK_REQUESTS + STILL_OUT_OF_LIST:
                a, conn = self.say(folder, said)
                self.assertTrue(a.get("folded"), said)                              # 답이 아니다: 이번 세션은 접는다
                self.assertEqual((conn["kind"], conn["how"], conn["pending"].get("folded")),
                                 ("plugin_store", "pending", True), said)
        self.assertEqual(self.made, [])

    def test_numbers_are_not_answers_on_the_proposal_card(self):
        for said in ("1", "1번", "첫 번째"):                                          # 제안 카드는 예 / 고쳐서 / 나중에
            a, conn = self.say(self.plain, said)
            self.assertTrue(a.get("folded"), said)
        self.assertEqual(self.made, [])

    def test_polite_and_acknowledging_yes_forms_are_answers(self):
        """「괜찮습니다」(나중에)는 받고 「좋습니다」(예)는 접던 어긋남(반증 B-다)을 없앤다. 꾸밈 ㅋㅎ 도 뗀다."""
        for said in YES_FORMS_MORE:
            a, conn = self.say(self.plain, said)
            self.assertIn("만들었습니다", a["context"] or "", said)
            self.assertEqual(conn["how"], "proposed-yes", said)
        for said, n in NUMBER_FORMS_MORE:
            a, conn = self.say(self.md, said)
            want = {1: ("md_folder", "asked"), 2: ("plugin_store", "asked"), 3: ("plugin_store", "declined")}[n]
            self.assertEqual((conn["kind"], conn["how"]), want, said)

    def test_mixed_or_other_verb_replies_are_not_answers(self):
        for folder in (self.plain, self.md):
            for said in NOT_ANSWERS_MORE:
                a, conn = self.say(folder, said)
                self.assertTrue(a.get("folded"), said)
                self.assertEqual((conn["kind"], conn["how"]), ("plugin_store", "pending"), said)
        self.assertEqual(self.made, [])


class CardWindow(unittest.TestCase):
    """반증 2회차(2026-11-30) B-1·B-2. 카드 답은 카드가 뜬 뒤 첫 사람 말에서만 받는다. 그 말이 답이 아니면(작업 요청 등)
    이번 세션은 조용히 접고 다시 안 받는다. 다음 세션에 카드를 한 번 더 보이고, 그때도 답이 없으면 「나중에」로 본다
    (전에는 카드를 지나친 뒤 한참 뒤의 「응」이 후보 이슈를 전부 만들었다). 「1번」·「1번이요」·「1)」도 번호 답이다."""

    def setUp(self):
        self.tmp = F.tmpdir("it-win-", self)
        self.data = os.path.join(self.tmp, "data")
        self.env = {"PATH": F.tool_path(fake_gh_path(self.tmp)), **F.home_env(self.tmp),
                    "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "cfg"), "CLAUDE_CODE_ENTRYPOINT": "cli"}
        self.plain = os.path.join(self.tmp, "plain")
        F.git_project(self.plain)
        self.md = os.path.join(self.tmp, "md")
        F.md_folder(self.md)
        self.made = []

    def creator(self, _data, _pj, items, _now):
        titles = [t for t, *_ in items]                   # 훅이 넘기는 꼴: [(제목, 코드명, 부모 차례)] (이름 규칙 2026-12-01 · 부모 2026-12-09)
        for _, nm, *_ in items:
            ic.normalize_name(nm)                         # 코드명은 언제나 맞는 꼴
        self.made.append(titles)
        return ["ISS-261201-x 「%s」" % titles[0]]

    def start(self, folder, sid, data=None, **kw):
        return onboard.session_start(data or self.data, folder, self.env, sid, now=1.0, **kw)

    def say(self, folder, sid, text, data=None, **kw):
        return onboard.user_prompt(data or self.data, folder, self.env, sid, text, now=2.0, creator=self.creator, **kw)

    def conn(self, folder, data=None):
        return registry.get_connection(data or self.data, folder)

    def test_a_later_short_yes_after_a_work_request_makes_nothing(self):
        self.start(self.plain, "S1")
        a = self.say(self.plain, "S1", "수정해줘 로그인 화면에서 비밀번호 틀리면 앱이 죽는 버그가 있어")
        self.assertTrue(a.get("folded"))
        self.assertIn("답으로 받지 않았습니다", a["context"])
        for later in ("테스트도 돌려줘", "응", "예", "고쳐서 2번 빼고", "나중에"):
            self.assertIsNone(self.say(self.plain, "S1", later)["context"], later)
        self.assertEqual(self.made, [])
        self.assertEqual(self.conn(self.plain)["how"], "pending")

    def test_a_later_number_after_a_work_request_does_not_connect(self):
        self.start(self.md, "S1")
        self.say(self.md, "S1", "결제 화면부터 보자")
        self.assertIsNone(self.say(self.md, "S1", "1")["context"])
        self.assertEqual((self.conn(self.md)["kind"], self.conn(self.md)["how"]), ("plugin_store", "pending"))

    def test_machine_messages_do_not_use_up_the_answer(self):
        self.start(self.md, "S1")
        a = self.say(self.md, "S1", "<task-notification>\n<task-id>x</task-id>", human=False)
        self.assertIsNone(a["context"])
        self.assertFalse(self.conn(self.md)["pending"].get("folded"))
        self.assertIn("연결", self.say(self.md, "S1", "1")["context"])
        self.assertEqual(self.conn(self.md)["kind"], "md_folder")

    def test_the_folded_card_is_shown_once_more_next_session(self):
        self.start(self.md, "S1")
        self.say(self.md, "S1", "결제 화면부터 보자")
        s2 = self.start(self.md, "S2")
        self.assertIn("1)", s2["system"])
        self.assertIn("한 번 더", s2["system"])
        self.assertTrue(s2["context"])
        self.assertIn("연결", self.say(self.md, "S2", "1")["context"])
        self.assertEqual((self.conn(self.md)["kind"], self.conn(self.md)["how"]), ("md_folder", "asked"))
        self.start(self.plain, "P1")                                            # 제안 카드도 같다
        self.say(self.plain, "P1", "테스트부터 돌려줘")
        self.assertIn("만들까요", self.start(self.plain, "P2")["system"])
        self.assertIn("만들었습니다", self.say(self.plain, "P2", "예")["context"])
        self.assertEqual(len(self.made), 1)

    def test_no_answer_after_the_second_showing_counts_as_later(self):
        self.start(self.md, "S1")
        self.say(self.md, "S1", "결제 화면부터 보자")
        self.start(self.md, "S2")
        a = self.say(self.md, "S2", "로그인 화면도 보자")
        self.assertIn("다시 묻지 않습니다", a["context"])
        self.assertEqual((self.conn(self.md)["kind"], self.conn(self.md)["how"]), ("plugin_store", "unanswered"))
        self.assertIsNone(self.say(self.md, "S2", "1")["context"])
        self.assertIsNone(self.start(self.md, "S3")["system"])
        self.assertIsNone(self.say(self.md, "S3", "1")["context"])

    def test_not_shown_again_once_issues_are_written_here(self):
        """카드를 지나친 사이 이 추적기로 이 폴더 이슈를 적기 시작했으면 다시 묻지 않는다(다른 곳을 고르면 그 이슈를 이 폴더에서 못 바꿈).
        적었는지는 도구 서버·터미널 명령이 남기는 표시(registry.note_written)로 본다 — 폴더 이름만으로는 이어 연 세션에서 만든 이슈와
        가를 수 없다(반증 2026-12-01 ②)."""
        self.start(self.md, "S1")
        self.say(self.md, "S1", "결제 화면 버그 이슈로 적어 줘")
        self.assertTrue(registry.note_written(self.data, self.md))           # 도구 서버가 이슈를 만들며 남기는 표시
        s2 = self.start(self.md, "S2", tracked=True)
        self.assertIsNone(s2["system"])
        self.assertEqual((self.conn(self.md)["kind"], self.conn(self.md)["how"]), ("plugin_store", "tracked"))

    def test_folder_that_became_owned_is_connected_instead_of_asked_again(self):
        """카드를 지나친 사이 그 폴더를 맡은 체계(PM 표시)가 생겼으면 다시 묻지 않고 그쪽에 연결한다."""
        self.start(self.md, "S1")
        self.say(self.md, "S1", "결제 화면부터 보자")
        F.write(os.path.join(self.md, ".pmcc", "config.json"), "{}")
        self.assertIsNone(self.start(self.md, "S2")["system"])
        self.assertEqual((self.conn(self.md)["kind"], self.conn(self.md)["how"]), ("pmcc_files", "auto"))

    def test_a_session_without_words_also_counts_as_one_showing(self):
        self.start(self.md, "S1")                                               # 아무 말 없이 끝난 세션
        self.assertIn("1)", self.start(self.md, "S2")["system"])
        self.assertIsNone(self.start(self.md, "S3")["system"])
        self.assertEqual(self.conn(self.md)["how"], "unanswered")

    def test_compact_neither_shows_again_nor_counts(self):
        self.start(self.md, "S1")
        self.assertIsNone(self.start(self.md, "S1", source="compact")["system"])
        self.say(self.md, "S1", "결제 화면부터 보자")
        self.assertIsNone(self.start(self.md, "S1", source="compact")["system"])
        self.assertIsNone(self.start(self.md, "OTHER", source="compact")["system"])    # 요약은 새 세션이 아니다
        self.assertEqual(self.conn(self.md)["pending"]["session"], "S1")
        self.assertIn("1)", self.start(self.md, "S2", source="startup")["system"])

    def test_number_answers_with_beon_or_paren(self):
        for i, said in enumerate(("1번", "1번이요", "1)", "１번", "1번요", "1 번", "1번.", "1번으로")):
            data = os.path.join(self.tmp, "n%d" % i)
            self.start(self.md, "S1", data=data)
            a = self.say(self.md, "S1", said, data=data)
            self.assertIn("연결", a["context"] or "", said)
            self.assertEqual(self.conn(self.md, data)["kind"], "md_folder", said)
        data = os.path.join(self.tmp, "n-two")
        self.start(self.md, "S1", data=data)
        self.say(self.md, "S1", "2번", data=data)                               # 2번 = 이 컴퓨터에만 따로 적기
        self.assertEqual((self.conn(self.md, data)["kind"], self.conn(self.md, data)["how"]), ("plugin_store", "asked"))
        data = os.path.join(self.tmp, "n-out")
        self.start(self.md, "S1", data=data)
        self.assertTrue(self.say(self.md, "S1", "9번", data=data).get("folded"))     # 없는 번호는 답이 아니다


class FindingEdges(unittest.TestCase):
    """재검증 결함 3·5·6·8: 같은 파일은 선택지에 한 번 · git 이 느려 못 뽑은 것은 다음 세션에 다시 · command-center 만 있는
    폴더에서도 찾기가 안 죽음 · 제안 카드에 비밀값처럼 보이는 글은 가림."""

    def setUp(self):
        self.tmp = F.tmpdir("it-edge-", self)
        self.data = os.path.join(self.tmp, "data")
        self.env = {"PATH": F.tool_path(fake_gh_path(self.tmp)), **F.home_env(self.tmp),
                    "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "cfg"), "CLAUDE_CODE_ENTRYPOINT": "cli"}

    def folder(self, name):
        f = os.path.join(self.tmp, name)
        os.makedirs(f, exist_ok=True)
        return f

    def todo_labels(self, f):
        return [c["label"] for c in onboard.discover(f, self.env)["candidates"] if c["kind"] == "todo_file"]

    # 결함 3 ─ 맥은 대소문자를 안 가려 TODO.md 하나가 「TODO.md」·「todo.md」 두 번 나왔다
    @F.posix_only("바로가기(symlink) 만들기에 윈도우는 관리자·개발자 모드가 필요하다")
    def test_one_todo_file_is_offered_once_under_its_real_name(self):
        f = self.folder("td")
        F.todo_file(f)
        os.symlink("TODO.md", os.path.join(f, "tasks.md"))        # 같은 파일을 다른 이름으로(대소문자를 가리는 곳에서도 같은 꼴)
        self.assertEqual(self.todo_labels(f), ["할 일 파일 TODO.md"])
        r = onboard.discover(f, self.env)
        self.assertEqual(onboard.card_text(r).count("할 일 파일"), 1)

    def test_a_mixed_case_name_is_found_once(self):
        f = self.folder("td2")
        F.write(os.path.join(f, "Todo.md"), "- [ ] 하나\n- [ ] 둘\n")
        self.assertEqual(self.todo_labels(f), ["할 일 파일 Todo.md"])

    def test_two_different_files_are_both_offered(self):
        f = self.folder("td3")
        F.todo_file(f)
        F.write(os.path.join(f, "BACKLOG.md"), "- [ ] 나중 일\n")
        self.assertEqual(sorted(self.todo_labels(f)), ["할 일 파일 BACKLOG.md", "할 일 파일 TODO.md"])

    # 결함 6 ─ command-center/ 만 있고 issues/ 가 없으면 찾기가 FileNotFoundError 로 죽어 카드도 연결 기억도 안 생겼다
    def test_command_center_without_issues_does_not_break_finding(self):
        f = self.folder("cc")
        os.makedirs(os.path.join(f, "command-center"))
        F.md_folder(os.path.join(f, "docs"))                      # docs/issues/ 에 md 이슈
        r = onboard.discover(f, self.env)
        self.assertEqual(r["mode"], "ask")
        s = onboard.session_start(self.data, f, self.env, "S1", now=1.0)
        self.assertIn("1)", s["system"])
        g = self.folder("cc2")
        os.makedirs(os.path.join(g, "command-center"))
        F.write(os.path.join(g, "issues"), "폴더가 아니라 파일")
        self.assertIsNone(onboard.owned_of(g))
        self.assertIsNone(onboard.ensure_owned(self.data, g))

    @F.posix_only("chmod 로 폴더 읽기를 막을 수 없다(윈도우의 chmod 는 읽기 전용 표시만 바꾼다)")
    def test_command_center_with_unreadable_issues_does_not_break_finding(self):
        h = self.folder("cc3")                                    # issues/ 를 못 읽어도(권한) 죽지 않는다
        os.makedirs(os.path.join(h, "command-center"))
        os.makedirs(os.path.join(h, "issues"))
        os.chmod(os.path.join(h, "issues"), 0)
        self.addCleanup(os.chmod, os.path.join(h, "issues"), 0o700)
        self.assertIsNone(onboard.owned_of(h))

    # 결함 5 ─ git 이 2초를 넘기면 「물을 것 없음」으로 굳어 다시 묻지 않았다
    def slow_git(self):
        old = onboard.GIT_TIMEOUT
        onboard.GIT_TIMEOUT = 0.0005
        self.addCleanup(setattr, onboard, "GIT_TIMEOUT", old)

    def test_git_too_slow_is_tried_again_next_session(self):
        f = os.path.join(self.tmp, "plain")
        F.git_project(f)
        self.slow_git()
        s1 = onboard.session_start(self.data, f, self.env, "S1", now=1.0)
        self.assertIsNone(s1["system"])
        conn = registry.get_connection(self.data, f)
        self.assertEqual((conn["kind"], conn["how"]), ("plugin_store", "retry"))
        self.assertIsNone(registry.write_refusal(self.data, f))   # 다시 해 보는 동안에도 이 추적기로 적을 수 있다
        onboard.GIT_TIMEOUT = 2.0
        s2 = onboard.session_start(self.data, f, self.env, "S2", now=2.0)
        self.assertIn("만들까요", s2["system"])

    def test_slow_tries_stop_after_a_few_sessions(self):
        f = os.path.join(self.tmp, "plain")
        F.git_project(f)
        self.slow_git()
        for i in range(onboard.RETRY_MAX):
            onboard.session_start(self.data, f, self.env, "S%d" % i, now=float(i + 1))
            self.assertEqual(registry.get_connection(self.data, f)["how"], "retry", i)
        onboard.session_start(self.data, f, self.env, "SL", now=10.0)            # 마지막은 뽑힌 만큼으로 정한다
        self.assertNotEqual(registry.get_connection(self.data, f)["how"], "retry")
        onboard.GIT_TIMEOUT = 2.0
        self.assertIsNone(onboard.session_start(self.data, f, self.env, "SN", now=11.0)["system"])

    def test_folder_already_tracked_is_not_retried_for_slow_git(self):
        f = os.path.join(self.tmp, "plain")
        F.git_project(f)
        self.slow_git()
        onboard.session_start(self.data, f, self.env, "S1", now=1.0, tracked=True)
        self.assertEqual(registry.get_connection(self.data, f)["how"], "tracked")

    def test_one_slow_git_call_stops_the_rest_of_that_finding(self):
        from unittest import mock
        f = os.path.join(self.tmp, "plain")
        F.git_project(f)
        calls = []

        def slow(argv, **kw):
            calls.append(argv)
            raise subprocess.TimeoutExpired(argv, kw.get("timeout"))
        with mock.patch.object(onboard.subprocess, "run", side_effect=slow):
            r = onboard.discover(f, self.env)
        self.assertEqual(len(calls), 1, calls)                   # 세션 시작은 git 을 한 번만 기다린다
        self.assertTrue(r.get("slow"))

    # 반증 2회차 D-1 ─ 대화 요약(compact)이 다시 찾기 횟수를 써서 한 세션 안에서 굳고, 카드가 세션 한가운데 떴다
    def test_compact_does_not_use_a_try_or_show_a_card(self):
        f = os.path.join(self.tmp, "plain")
        F.git_project(f)
        self.slow_git()
        onboard.session_start(self.data, f, self.env, "S1", now=1.0, source="startup")
        self.assertEqual(registry.get_connection(self.data, f).get("tries"), 1)
        for _ in range(3):
            onboard.session_start(self.data, f, self.env, "S1", now=2.0, source="compact")
        conn = registry.get_connection(self.data, f)
        self.assertEqual((conn["how"], conn.get("tries")), ("retry", 1))
        onboard.GIT_TIMEOUT = 2.0
        self.assertIsNone(onboard.session_start(self.data, f, self.env, "S1", now=3.0, source="compact")["system"])
        self.assertEqual(registry.get_connection(self.data, f)["how"], "retry")
        # 이어 열기 수리 묶음(2026-12-01): 이어 연 세션은 카드를 띄우지도 횟수를 쓰지도 않는다(전에는 여기서 카드가 떴다)
        self.assertIsNone(onboard.session_start(self.data, f, self.env, "S1", now=4.0, source="resume")["system"])
        self.assertEqual(registry.get_connection(self.data, f).get("tries"), 1)
        self.assertIn("만들까요", onboard.session_start(self.data, f, self.env, "S2", now=5.0, source="startup")["system"])

    # 반증 2회차 D-2 ─ 마지막 세션이 찾은 만큼으로 정할 때, 합쳤는지 못 본 브랜치를 「아직 합치지 않은 브랜치」로 적었다
    def merged_project(self):
        f = os.path.join(self.tmp, "mg")
        F.git_project(f)
        F.git(f, "checkout", "-q", "-b", "done/merged-1")
        F.write(os.path.join(f, "m.txt"), "m")
        F.git(f, "add", "m.txt")
        F.git(f, "commit", "-q", "-m", "feat(a): 끝난 일", env_date="2026-11-29T09:00:00+09:00")
        F.git(f, "checkout", "-q", "main")
        F.git(f, "merge", "-q", "--no-ff", "-m", "merge", "done/merged-1")
        return f

    def test_branches_whose_merge_could_not_be_checked_are_left_out(self):
        from unittest import mock
        f = self.merged_project()
        real = subprocess.run
        r0 = onboard.discover(f, self.env, today="2026-11-30")
        titles0 = [c["title"] for c in r0["proposal"]["candidates"]]
        self.assertIn("「feat/coupon」 브랜치 마무리", titles0)                 # 빠를 때는 안 합친 브랜치만
        self.assertFalse([t for t in titles0 if "done/merged-1" in t])

        def merged_slow(argv, **kw):
            if "--merged" in argv:
                raise subprocess.TimeoutExpired(argv, kw.get("timeout"))
            return real(argv, **kw)

        def merged_fails(argv, **kw):
            if "--merged" in argv:
                return subprocess.CompletedProcess(argv, 128, "", "fatal")
            return real(argv, **kw)
        for fake in (merged_slow, merged_fails):
            registry.save_connection(self.data, f, {"kind": "plugin_store", "cfg": {}, "how": "retry",
                                                    "tries": onboard.RETRY_MAX, "at": 1.0})
            with mock.patch.object(onboard.subprocess, "run", side_effect=fake):
                s = onboard.session_start(self.data, f, self.env, "S9", now=2.0)
            card = s["system"] or ""
            self.assertNotIn("done/merged-1", card, fake.__name__)
            self.assertNotIn("아직 합치지 않은", card, fake.__name__)
            registry.save_connection(self.data, f, {"kind": "plugin_store", "cfg": {}, "how": "default", "at": 3.0})

    # 반증 2회차 D-3 ─ 할 일 파일만으로 정해지는 묻는 카드가 git 이 느리다고 두 세션 늦게 떴다
    def test_ask_card_from_a_todo_file_does_not_wait_for_slow_git(self):
        f = os.path.join(self.tmp, "plain")
        F.git_project(f)
        F.todo_file(f)
        self.slow_git()
        s = onboard.session_start(self.data, f, self.env, "S1", now=1.0)
        self.assertIn("할 일 파일 TODO.md", s["system"] or "")
        self.assertEqual(registry.get_connection(self.data, f)["how"], "pending")

    # 반증 2회차 V2·V3 ─ 「한 번 2초 · 모두 4초」 상한을 지키는 시험이 없어 상한을 지워도 초록이었다
    def test_finding_waits_at_most_two_seconds_a_call_and_four_in_all(self):
        from unittest import mock
        f = self.folder("budget")
        os.makedirs(os.path.join(f, ".git"))
        clock, waits = [0.0], []
        answers = {"rev-list": "12\n", "symbolic-ref": "main\n", "rev-parse": "abc\n", "branch": "main\n",
                   "for-each-ref": "feat/x\t2026-11-29\tfeat: x\n", "log": "2026-11-29\tfeat(a): b\n"}

        def run(argv, **kw):                     # git 한 번에 1.5초(한 번 상한 2초보다 짧음) · 시계는 가짜
            waits.append(kw["timeout"])
            if kw["timeout"] < 1.5:
                clock[0] += kw["timeout"]
                raise subprocess.TimeoutExpired(argv, kw["timeout"])
            clock[0] += 1.5
            return subprocess.CompletedProcess(argv, 0, answers.get(argv[3], ""), "")
        with mock.patch.object(onboard.subprocess, "run", side_effect=run), \
                mock.patch.object(onboard.time, "monotonic", side_effect=lambda: clock[0]):
            r = onboard.discover(f, self.env, today="2026-11-30")
        self.assertLessEqual(clock[0], 4.0 + 1e-9, waits)                       # 모두 4초(상수를 바꿔도 이 약속은 4초)
        self.assertLessEqual(max(waits), 2.0, waits)                           # 한 번 2초
        self.assertTrue(r["slow"])
        self.assertGreaterEqual(len(waits), 3, waits)

    def test_a_broken_try_count_is_not_tried_forever(self):
        f = os.path.join(self.tmp, "plain")
        F.git_project(f)
        registry.save_connection(self.data, f, {"kind": "plugin_store", "cfg": {}, "how": "retry", "tries": "x", "at": 1.0})
        self.slow_git()
        onboard.session_start(self.data, f, self.env, "S1", now=2.0)
        self.assertNotEqual(registry.get_connection(self.data, f)["how"], "retry")

    # 결함 8 ─ 커밋 제목 · README 줄이 그대로 실려 비밀값이 카드와 이슈 제목에 남을 수 있었다
    def secrets(self):
        return {"gh": "ghp_" + "Ab12" * 9, "aws": "AKIA" + "ABCD1234EFGH5678", "pw": "Hunter2" + "xyz9Q"}

    def secret_project(self):
        s = self.secrets()
        f = os.path.join(self.tmp, "sec")
        F.git_project(f)
        with open(os.path.join(f, "README.md"), "a", encoding="utf-8") as fh:
            fh.write("- [ ] 배포 password=%s 바꾸기\n" % s["pw"])
        F.git(f, "checkout", "-q", "-b", "fix/keys")
        F.write(os.path.join(f, "k.txt"), "k")
        F.git(f, "add", "k.txt")
        F.git(f, "commit", "-q", "-m", "chore: 키 교체 %s" % s["gh"], env_date="2026-11-29T10:00:00+09:00")
        F.git(f, "checkout", "-q", "main")
        F.write(os.path.join(f, "d.txt"), "d")
        F.git(f, "add", "d.txt")
        F.git(f, "commit", "-q", "-m", "feat(deploy): 배포 키 %s 넣음" % s["aws"], env_date="2026-11-29T11:00:00+09:00")
        return f

    def test_secret_looking_text_is_hidden_in_the_proposal(self):
        f = self.secret_project()
        r = onboard.discover(f, self.env, today="2026-11-30")
        card, raw = onboard.card_text(r), json.dumps(r, ensure_ascii=False)
        for name, s in self.secrets().items():
            self.assertNotIn(s, card, name)
            self.assertNotIn(s, raw, name)
        self.assertGreaterEqual(card.count("[가림]"), 3, card)
        self.assertIn("feat/coupon", card)                        # 보통 글은 그대로
        self.assertIn("deploy 작업 이어서", card)

    def test_secrets_never_reach_the_connection_memory(self):
        f = self.secret_project()
        onboard.session_start(self.data, f, self.env, "S1", now=1.0)
        raw = F.read(os.path.join(self.data, registry.CONN_NAME))
        for name, s in self.secrets().items():
            self.assertNotIn(s, raw, name)

    def test_hiding_keeps_ordinary_words(self):
        for text in ("feat/coupon", "fix(pay): 금액 반올림", "feature/add-user-authentication-flow-v2",
                     "코드에 남은 할 일 표시 정리 (TODO·FIXME 3곳)", "예: src/pay.py:2", "token 갱신 화면 손보기",
                     "task-runner-upgrade-2026-11", "「feature/JIRA-1234-AddUserProfilePage」 브랜치 마무리",
                     "fix: packages/web/src/components/LoginForm2Container.tsx 레이아웃",
                     "dependabot/npm_and_yarn/lodash-4.17.21", "chore: supercalifragilisticexpialidociousnamefix 정리",
                     "chore: migrationscriptforlegacyuserdata2026 정리", "ssh://git@github.com/team/repo.git",
                     "https://deploy-bot@ci.example.com/x",
                     "docs: Bearer authentication 설명", "fix: key=value 파서"):
            self.assertEqual(onboard.hide_secrets(text), text)
        self.assertEqual(onboard.hide_secrets("cfg password=token=abc123"), "cfg password=[가림]")   # 값 안의 열쇠는 한 번에
        self.assertEqual(onboard.hide_secrets('password="a token=b c" 끝'), 'password="[가림]" 끝')   # 따옴표 값 안의 열쇠도
        s = self.secrets()
        for text, gone in (("키 %s 교체" % s["gh"], s["gh"]), ("AWS %s" % s["aws"], s["aws"]),
                           ("password=%s" % s["pw"], s["pw"]), ("api_key: %s" % s["pw"], s["pw"]),
                           ("비밀번호: %s" % s["pw"], s["pw"]), ("https://bob:%s@example.com/x.git" % s["pw"], s["pw"]),
                           ("sk-" + "Zx9" * 8, "Zx9" * 8), ("glpat-" + "Ab1_" * 5, "Ab1_" * 5),
                           ("xoxb-" + "1234-" * 3 + "abcd", "1234-1234"), ("-----BEGIN RSA " "PRIVATE KEY-----", "PRIVATE KEY"),
                           ("Q9" + "wErTyUiOp" * 4, "wErTyUiOp" * 4), ("k " + "a1B2c3D4e5/" * 3 + "==", "a1B2c3D4e5/a1B2"),
                           ("hash " + "0f" * 20, "0f" * 20)):
            out = onboard.hide_secrets(text)
            self.assertNotIn(gone, out, text)
            self.assertIn("[가림]", out, text)


_A = "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8s9T0"   # 40자 섞임(지어낸 값)
# 반증 2회차(2026-11-30 c.py)의 표본 48개: (이름, 글, 남으면 안 되는 조각). 값은 모두 지어낸 것이다
# 진짜 비밀값 꼴은 통짜로 두지 않고 이웃 글자 둘로 쪼개 적는다("AK" "IA…" · 파이썬이 이어 붙여 값은 같다).
# 공개 저장소에서 비밀값 검사기가 진짜로 잘못 알고 경보를 내지 않게(공개 전 점검 2026-12-02 C-2).
LEAK = [
    ("ghp_ 36자", "fix: token ghp_" + _A[:36] + " 임시", _A[:36]),
    ("github_pat_", "chore: github_" "pat_11ABCDEFG0abcdefghijkl_mnopqrstuvwxyz0123456789 넣음", "11ABCDEFG0abc"),
    ("sk- 옛꼴", "wip sk-" + _A[:40], _A[:40]),
    ("sk-proj-", "wip sk-proj-" + _A[:30] + "_x-y", _A[:30]),
    ("sk-ant-api03", "wip sk-ant-api03-" + _A[:30], _A[:30]),
    ("AKIA", "aws AK" "IAIOSFODNN7EXAMPLE 키", "AK" "IAIOSFODNN7EXAMPLE"),
    ("ASIA", "aws AS" "IAIOSFODNN7EXAMPLE 키", "AS" "IAIOSFODNN7EXAMPLE"),
    ("aws 비밀 키 40자", "aws wJalrXUtn" "FEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", "wJalrXUtn" "FEMI/K7MDENG"),
    ("xoxb-", "slack xo" "xb-1234567890-abcdefghij", "1234567890-abcdefghij"),
    ("xapp-", "slack xa" "pp-1-A0123456789-1234567890123-abcdef0123", "A0123456789"),
    ("glpat-", "gitlab glpat-" + _A[:20], _A[:20]),
    ("sk_live_", "stripe sk_live_" + _A[:24], _A[:24]),
    ("rk_live_", "stripe rk_live_" + _A[:24], _A[:24]),
    ("npm_", "npm npm_" + _A[:36], _A[:36]),
    ("주소 ?token=", "curl https://api.x.io/v1?token=abc123def&x=1", "abc123def"),
    ("주소 ?access_token=", "GET /cb?access_token=zz9988yy", "zz9988yy"),
    ("주소 ?key=", "https://maps.x/api?key=abcd1234efgh", "abcd1234efgh"),
    ("주소 ?X-Amz-Signature=", "https://s3.x/a?X-Amz-Signature=abcdef012345", "abcdef012345"),
    ("주소 속 비밀번호", "git remote https://won:" "hunter2@github.com/x/y", "hunter2"),
    ("주소 속 토큰(쌍점 없음)", "git remote https://tok3n" "Value99@github.com/x/y", "tok3nValue99"),
    ("password=", "set password=hunter2 for db", "hunter2"),
    ("PASSWORD:", "PASSWORD: Hunter2!", "Hunter2!"),
    ("JSON 따옴표 열쇠", 'fix {"password": "hunter2"} 제거', "hunter2"),
    ("JSON api_key", "cfg {'api_key': 'abc123xyz'}", "abc123xyz"),
    ("따옴표 값에 공백", 'password="correct horse battery"', "horse"),
    ("DB_PASSWORD_PROD=", "env DB_PASSWORD_PROD=hunter2", "hunter2"),
    ("MYSQL_ROOT_PASSWORD=", "MYSQL_ROOT_PASSWORD=hunter2", "hunter2"),
    ("pw=", "login pw=hunter2", "hunter2"),
    ("pass:", "admin pass: hunter2", "hunter2"),
    ("passphrase=", "passphrase=hunter2", "hunter2"),
    ("credentials:", "credentials: admin/hunter2", "hunter2"),
    ("Bearer", "Authorization: Bearer abc.def.ghi-123", "abc.def.ghi-123"),
    ("Basic", "Authorization: Basic d29u" "Omh1bnRlcjI=", "d29u" "Omh1bnRlcjI="),
    ("비밀번호는 …", "배포 비밀번호는 hunter2 입니다", "hunter2"),
    ("비밀번호 …", "배포 비밀번호 hunter2 바꾸기", "hunter2"),
    ("비번:", "관리자 비번: hunter2", "hunter2"),
    ("패스워드:", "관리자 패스워드: hunter2", "hunter2"),
    ("키:", "API 키: abc123xyz", "abc123xyz"),
    ("token 전각 쌍점", "token：abc123xyz", "abc123xyz"),
    ("token ->", "token -> abc123xyz", "abc123xyz"),
    ("소문자+숫자 40자", "key 9z8y7x6w5v4u3t2s1r0q9p8o7n6m5l4k3j2i1h0g", "9z8y7x6w5v4u"),
    ("hex 40", "sha da39a3ee5e6b4b0d3255bfef95601890afd80709", "da39a3ee5e6b"),
    ("JWT", "jwt eyJhbGciOiJIUzI1NiJ9." "eyJzdWIiOiIxMjM0In0." "SflKxwRJSMeKKF2QT4fw", "eyJzdWIiOiIx"),
    ("PEM", "-----BEGIN RSA " "PRIVATE KEY----- MIIEowIBAAKCAQEA1234", "MIIEowIBAAKCAQEA1234"),
    ("슬랙 웹훅", "hook https://hooks.slack" ".com/services/T00000000/B00000000/XXXXXXXXXXXXXXXXXXXXXXXX", "XXXXXXXXXXXXXXXXXXXXXXXX"),
    ("AIza", "AI" "zaSyA-1234567890abcdefghijklmnopqrstu", "1234567890abcdefghij"),
    ("줄바꿈 뒤 값", "password:\nhunter2", "hunter2"),
    ("secret =>", "secret => hunter2", "hunter2"),
]
# 같은 대본의 보통 글 28개와, 고치기 전(f5116dc)에 가려지던 8개. 가려지는 보통 글은 이 8개 밖으로 늘지 않는다
PLAIN = ["feat(login): 로그인 화면 고침", "fix: 비밀번호 재설정 메일 문구", "feature/JIRA-1234-AddUserProfilePage",
         "「feature/pay」 브랜치 마무리", "src/components/UserProfile/SettingsPanel.tsx:120", "chore: bump react 18.2.0 → 18.3.1",
         "Merge pull request #123 from team/feature-x", "docs: token 만료 처리 설명", "fix: token: 만료 처리", "feat: 토큰: 갱신 로직",
         "fix(auth): password=빈 값일 때 오류", "비밀번호: 8자 이상 검사 추가", "refactor: secret_key 이름 바꿈",
         "Revert \"feat: x\" (da39a3ee5e6b4b0d3255bfef95601890afd80709)",
         "build: sha256 e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
         "test: AddUserProfilePageWithLongComponentName2Test", "release/2026.11.30-hotfix", "fix: http://localhost:3000/login 리다이렉트",
         "feat: 암호화 모듈 추가", "docs: 암호: 화 방식 설명", "chore: 토큰 버킷 제한", "fix: key=value 파서", "feat: secret santa 추첨",
         "fix: 이메일 won@example.com 형식", "https://github.com/team/repo/issues/12", "user@host:path/to/repo.git",
         "코드에 남은 할 일 표시 정리 (TODO·FIXME 3곳)", "예: a.py:1"]
PLAIN_HIDDEN_BEFORE = {"fix: token: 만료 처리", "feat: 토큰: 갱신 로직", "fix(auth): password=빈 값일 때 오류",
                       "비밀번호: 8자 이상 검사 추가", "Revert \"feat: x\" (da39a3ee5e6b4b0d3255bfef95601890afd80709)",
                       "build: sha256 e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                       "test: AddUserProfilePageWithLongComponentName2Test", "docs: 암호: 화 방식 설명"}


class SecretSamples(HookBase):
    """반증 2회차 C. 열쇠말이나 알려진 접두가 있는데도 새던 비밀값 꼴 48개를 모두 가리고, 보통 글은 전보다 더 가리지 않는다.
    가린 뒤에는 원래 글이 기록 폴더 어디에도(연결 기억 · 이슈 제목) 훅 출력에도 남지 않는다."""

    def test_every_sample_secret_is_hidden(self):
        self.assertEqual(len(LEAK), 48)
        left = [(name, onboard.hide_secrets(text)) for name, text, frag in LEAK if frag in onboard.hide_secrets(text)]
        self.assertEqual(left, [])
        for name, text, _ in LEAK:
            self.assertIn("[가림]", onboard.hide_secrets(text), name)

    def test_ordinary_text_is_not_hidden_more_than_before(self):
        self.assertEqual(len(PLAIN), 28)
        changed = {t for t in PLAIN if onboard.hide_secrets(t) != t}
        self.assertLessEqual(changed, PLAIN_HIDDEN_BEFORE, changed - PLAIN_HIDDEN_BEFORE)

    def test_no_sample_secret_reaches_the_record_folder(self):
        """표본을 브랜치 커밋 제목(카드 근거 글)과 README 할 일(이슈 제목)에 넣고, 카드 → 「예」까지 간 뒤 기록 폴더 전체와 훅 출력을 뒤진다."""
        for n in range(0, len(LEAK), 5):
            chunk = LEAK[n:n + 5]
            repo = os.path.join(self.tmp, "r%02d" % n)
            os.makedirs(repo)
            F.git(repo, "init", "-q", "-b", "main")
            branch_part, readme_part = chunk[:3], chunk[3:]
            F.write(os.path.join(repo, "README.md"), "# 앱\n" + "".join("- [ ] %s\n" % t for _, t, _ in readme_part))
            F.git(repo, "add", "-A")
            F.git(repo, "commit", "-q", "-m", "chore: 처음", env_date="2026-11-20T10:00:00+09:00")
            F.git(repo, "commit", "-q", "--allow-empty", "-m", "chore: 둘", env_date="2026-11-21T10:00:00+09:00")
            for i, (_, text, _) in enumerate(branch_part):
                F.git(repo, "checkout", "-q", "-b", "b%d" % i, "main")
                F.git(repo, "commit", "-q", "--allow-empty", "-m", text, env_date="2026-11-2%dT10:00:00+09:00" % (2 + i))
            F.git(repo, "checkout", "-q", "main")
            blobs = []
            o = self.hook("SessionStart", repo, {"source": "startup", "session_id": "C%d" % n})
            self.assertIn("만들까요", o.get("systemMessage") or "", n)
            blobs.append(json.dumps(o, ensure_ascii=False))
            blobs.append(self.record_text())
            o = self.hook("UserPromptSubmit", repo, {"prompt": "예", "session_id": "C%d" % n})
            self.assertIn("만들었습니다", json.dumps(o, ensure_ascii=False), n)
            blobs.append(json.dumps(o, ensure_ascii=False))
            blobs.append(self.record_text())
            for name, _, frag in chunk:
                for b in blobs:
                    self.assertNotIn(frag, b, name)
                    self.assertNotIn(json.dumps(frag, ensure_ascii=False)[1:-1], b, name)   # JSON 안에서 줄바꿈 등이 바뀐 꼴도
        titles = [i["title"] for i in json.loads(F.read(os.path.join(self.data, "issues.json")))["issues"].values()]
        self.assertGreaterEqual(sum("[가림]" in t for t in titles), 10, titles)          # README 표본이 가린 채 이슈가 됐다(가린 뒤 같아진 제목은 하나로)

    def record_text(self):
        out = []
        for root, _, files in os.walk(self.data):
            for name in files:
                with open(os.path.join(root, name), encoding="utf-8", errors="replace") as fh:
                    out.append(fh.read())
        return "\n".join(out)


class HookEdges(HookBase):
    """같은 결함들을 훅을 실제 꼴로 불러 본다."""

    def test_headless_session_through_the_hook_leaves_the_card(self):
        md = os.path.join(self.tmp, "md")
        F.md_folder(md)
        self.start(md)
        self.hook("SessionStart", md, {"source": "startup", "session_id": "H1"}, CLAUDE_CODE_ENTRYPOINT="sdk-cli")
        self.assertEqual(registry.get_connection(self.data, md)["how"], "pending")
        self.assertIn("연결했습니다", self.say(md, "1"))

    def test_long_fix_request_through_the_hook_is_left_to_claude(self):
        plain = os.path.join(self.tmp, "plain")
        F.git_project(plain)
        self.start(plain)
        out = self.say(plain, "수정해줘 로그인 화면에서 비밀번호 틀리면 앱이 죽는 버그가 있어")
        self.assertIn("답으로 받지 않았습니다", out)                         # Claude 에게만 가는 안내(사용자 화면 글은 없음)
        self.assertNotIn("만들었습니다", out)
        self.assertNotIn("만들었습니다", self.say(plain, "예"))              # 접은 뒤의 「예」는 카드 답이 아니다(반증 B-1)
        self.assertFalse(os.path.exists(os.path.join(self.data, "issues.json")) and
                         json.loads(F.read(os.path.join(self.data, "issues.json")))["issues"])

    @F.posix_only("느린 git 은 #!/bin/sh 가짜 git 이다(윈도우는 확장자 없는 대본을 못 띄움 · 느린 git 판단은 GIT_TIMEOUT 시험이 윈도우에서도 본다)")
    def test_slow_git_through_the_hook_is_tried_again(self):
        slow = os.path.join(self.tmp, "slowbin")
        os.makedirs(slow)
        F.write(os.path.join(slow, "git"), "#!/bin/sh\nexec sleep 3\n")
        os.chmod(os.path.join(slow, "git"), 0o755)
        plain = os.path.join(self.tmp, "plain")
        F.git_project(plain)
        msg, _ = self.start(plain, PATH=slow + ":" + F.tool_path(self.bin))
        self.assertNotIn("만들까요", msg)
        self.assertEqual(registry.get_connection(self.data, plain)["how"], "retry")
        msg, _ = self.start(plain)
        self.assertIn("만들까요", msg)

    def test_a_later_yes_through_the_hook_makes_nothing(self):
        """반증 B-1 재현(late.py)을 훅으로: 일을 시키고 → 또 일을 시키고 → 「응」. 이슈가 생기면 안 된다."""
        plain = os.path.join(self.tmp, "plain")
        F.git_project(plain)
        self.start(plain)
        self.assertIn("답으로 받지 않았습니다", self.say(plain, "수정해줘 로그인 화면에서 비밀번호 틀리면 앱이 죽는 버그가 있어"))
        self.assertNotIn("받지 않았습니다", self.say(plain, "테스트도 돌려줘"))        # 접었다는 안내는 한 번만
        self.assertNotIn("만들었습니다", self.say(plain, "응"))
        self.assertFalse(os.path.exists(os.path.join(self.data, "issues.json")) and
                         json.loads(F.read(os.path.join(self.data, "issues.json")))["issues"])
        msg, _ = self.hook_start(plain, "S2")
        self.assertIn("만들까요", msg)                                               # 다음 세션에 한 번 더

    def test_natural_yes_through_the_hook_makes_the_issues(self):
        """「넵」은 훅을 거쳐도 카드 답이다(전에는 목록 밖이라 조용히 접혔다)."""
        plain = os.path.join(self.tmp, "plain")
        F.git_project(plain)
        self.start(plain)
        self.assertIn("만들었습니다", self.say(plain, "넵!"))
        self.assertTrue(json.loads(F.read(os.path.join(self.data, "issues.json")))["issues"])
        self.assertEqual(registry.get_connection(self.data, plain)["how"], "proposed-yes")

    def test_work_request_starting_with_yes_through_the_hook_is_not_an_answer(self):
        plain = os.path.join(self.tmp, "plain")
        F.git_project(plain)
        self.start(plain)
        self.assertIn("답으로 받지 않았습니다", self.say(plain, "네 그럼 로그인 화면부터 봐줘"))
        self.assertFalse(os.path.exists(os.path.join(self.data, "issues.json")) and
                         json.loads(F.read(os.path.join(self.data, "issues.json")))["issues"])

    def test_folded_card_is_not_shown_again_after_issues_are_written_here(self):
        md = os.path.join(self.tmp, "md")
        F.md_folder(md)
        self.start(md)
        self.say(md, "결제 화면 버그 이슈로 적어 줘")
        with ic.Store(self.data).tx() as db:                      # 그 세션에 이 추적기로 이 폴더 이슈를 하나 적음
            ic.new_issue(db, "결제 화면 버그", ic.parse_t(NOW), proj="md")
        registry.note_written(self.data, md)                      # 도구 서버·터미널 명령은 만들며 표시를 남긴다(반증 ② 뒤로는 이것으로 본다)
        msg, _ = self.hook_start(md, "S2")
        self.assertNotIn("찾았습니다", msg)
        self.assertEqual(registry.get_connection(self.data, md)["how"], "tracked")

    def test_fold_note_keeps_the_every_turn_reminder(self):
        """매 턴 알림을 켠 설정(ISSUE_TRACKER_GUIDE=turn)에서 카드를 접어도 그 턴의 알림은 그대로 함께 간다.
        카드를 접은 폴더는 아직 이 추적기 기록에 적는 폴더(연결 안 함)라 자동 정리 규칙이 그대로 간다(기본 자리 start,turn 도)."""
        md = os.path.join(self.tmp, "md")
        F.md_folder(md)
        head = ic.guide_text().splitlines()[0]
        self.start(md, ISSUE_TRACKER_GUIDE="turn")
        out = self.say(md, "결제 화면부터 보자", ISSUE_TRACKER_GUIDE="turn")
        self.assertIn("답으로 받지 않았습니다", out)
        self.assertIn(head, out)                                     # 세션 시작에 안 실으면 매 말에 전문
        self.assertIn(head, self.say(md, "그다음은 로그인", ISSUE_TRACKER_GUIDE="turn"))
        self.assertIn(ic.short_text(), self.say(md, "그다음은 결제", ISSUE_TRACKER_GUIDE="start,turn"))

    def test_machine_message_through_the_hook_does_not_use_up_the_answer(self):
        md = os.path.join(self.tmp, "md")
        F.md_folder(md)
        self.start(md)
        self.say(md, "<task-notification>\n<task-id>x</task-id>\n</task-notification>")
        self.assertIn("연결했습니다", self.say(md, "1번"))

    @F.posix_only("느린 git 은 #!/bin/sh 가짜 git 이다(윈도우는 확장자 없는 대본을 못 띄움 · 느린 git 판단은 GIT_TIMEOUT 시험이 윈도우에서도 본다)")
    def test_compact_through_the_hook_does_not_use_a_try(self):
        slow = os.path.join(self.tmp, "slowbin")
        os.makedirs(slow)
        F.write(os.path.join(slow, "git"), "#!/bin/sh\nexec sleep 3\n")
        os.chmod(os.path.join(slow, "git"), 0o755)
        plain = os.path.join(self.tmp, "plain")
        F.git_project(plain)
        path = slow + ":" + F.tool_path(self.bin)
        self.start(plain, PATH=path)
        self.hook("SessionStart", plain, {"source": "compact"}, PATH=path)
        conn = registry.get_connection(self.data, plain)
        self.assertEqual((conn["how"], conn.get("tries")), ("retry", 1))
        o = self.hook("SessionStart", plain, {"source": "compact"})
        self.assertNotIn("만들까요", o.get("systemMessage") or "")                    # 세션 한가운데 카드가 안 뜬다
        msg, _ = self.hook_start(plain, "S2")
        self.assertIn("만들까요", msg)

    def hook_start(self, folder, sid, **kw):
        o = self.hook("SessionStart", folder, {"source": "startup", "session_id": sid}, **kw)
        return o.get("systemMessage") or "", ((o.get("hookSpecificOutput") or {}).get("additionalContext") or "")

    def test_yes_with_secrets_in_the_project_leaves_no_secret_in_the_record(self):
        plain = os.path.join(self.tmp, "plain")
        F.git_project(plain)
        pw = "Hunter2" + "xyz9Q"
        with open(os.path.join(plain, "README.md"), "a", encoding="utf-8") as fh:
            fh.write("- [ ] 배포 password=%s 바꾸기\n" % pw)
        msg, ctx = self.start(plain)
        self.assertNotIn(pw, msg + ctx)
        self.assertIn("만들었습니다", self.say(plain, "예"))
        for name in ("issues.json", registry.CONN_NAME):
            self.assertNotIn(pw, F.read(os.path.join(self.data, name)), name)


class FreshSessionsOnly(HookBase):
    """이어 열기 수리 묶음(2026-12-01) 1·2. 카드는 새로 연 세션(source=startup)에서만 띄우고 답을 받는다.
    하던 대화를 이어 열면(resume · fork) 첫 말은 Claude 가 앞에서 물은 것에 대한 답이기 쉽다 — 그 말이 카드 답으로 먹혀 후보 이슈가
    생기거나 할 일 파일에 연결되거나 「나중에」로 굳었다(재검증 발견 1 · 실제 설치 2.1.332 에서도 재현: 이어 열기는 세션 번호가 같고
    source=resume). /clear 는 같은 자리의 세션이라 「다음 세션에 한 번 더」를 쓰지 않는다(발견 2). 이어 열기 · /clear · 요약은 다시 찾기
    횟수도 안 쓴다."""

    def setUp(self):
        super().setUp()
        self.env_ = {"PATH": F.tool_path(self.bin), **F.home_env(self.tmp), "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "cfg"),
                     "CLAUDE_CODE_ENTRYPOINT": "cli"}
        self.made = []

    def creator(self, _data, _pj, items, _now):
        titles = [t for t, *_ in items]                   # 훅이 넘기는 꼴: [(제목, 코드명, 부모 차례)] (이름 규칙 2026-12-01 · 부모 2026-12-09)
        for _, nm, *_ in items:
            ic.normalize_name(nm)                         # 코드명은 언제나 맞는 꼴
        self.made.append(titles)
        return ["ISS-261201-x 「%s」" % titles[0]]

    def ob_start(self, folder, sid, source="startup", data=None):
        return onboard.session_start(data or self.data, folder, self.env_, sid, now=1.0, source=source)

    def ob_say(self, folder, sid, text, data=None):
        return onboard.user_prompt(data or self.data, folder, self.env_, sid, text, now=2.0, creator=self.creator)

    def repo(self, name, ask=False):
        r = os.path.join(self.tmp, name)
        F.git_project(r)
        if ask:
            F.todo_file(r)
        return r

    def test_a_resumed_session_in_a_new_folder_shows_no_card_and_takes_no_answer(self):
        r = self.repo("plain")
        for source in ("resume", "fork", "clear"):
            s = self.ob_start(r, "OLD", source=source)
            self.assertIsNone(s["system"], source)
            conn = registry.get_connection(self.data, r)             # 아무것도 안 정했다(다음 새 세션에 찾는다)
            self.assertEqual((conn["kind"], conn["how"], conn["tracked"]), ("plugin_store", "deferred", False), source)
            self.assertIsNone(self.ob_say(r, "OLD", "응 진행해줘")["context"], source)
        self.assertEqual(self.made, [])
        self.assertIn("만들까요", self.ob_start(r, "NEW")["system"])                # 새로 연 세션에서 처음 묻는다
        self.assertIn("만들었습니다", self.ob_say(r, "NEW", "응 진행해줘")["context"])

    def test_resuming_the_session_that_showed_the_card_closes_its_answer(self):
        """카드를 띄운 세션을 말 없이 닫았다가 이어 열면(세션 번호 같음) 그 세션에서는 답을 안 받고, 다음 새 세션에 한 번 더 보인다."""
        r = self.repo("md-like", ask=True)
        self.assertIn("1)", self.ob_start(r, "S1")["system"])
        self.assertIsNone(self.ob_start(r, "S1", source="resume")["system"])
        self.assertIsNone(self.ob_say(r, "S1", "2번으로 해줘")["context"])
        conn = registry.get_connection(self.data, r)
        self.assertEqual((conn["kind"], conn["how"]), ("plugin_store", "pending"))
        s2 = self.ob_start(r, "S2")
        self.assertIn("한 번 더", s2["system"])
        self.assertIn("연결", self.ob_say(r, "S2", "1")["context"])
        self.assertEqual(registry.get_connection(self.data, r)["kind"], "todo_file")

    def test_resume_or_clear_does_not_show_a_folded_card_again_or_count_it(self):
        r = self.repo("plain")
        self.ob_start(r, "S1")
        self.assertTrue(self.ob_say(r, "S1", "버그 봐줘").get("folded"))
        for sid, source in (("S1", "resume"), ("S1b", "clear"), ("F1", "fork")):
            self.assertIsNone(self.ob_start(r, sid, source=source)["system"], source)
            self.assertIsNone(self.ob_say(r, sid, "이제 테스트 돌려줘")["context"], source)
        conn = registry.get_connection(self.data, r)
        self.assertEqual((conn["how"], conn["pending"].get("shown"), conn["pending"].get("folded")), ("pending", 1, True))
        s2 = self.ob_start(r, "S2")                                                 # 정말 다음 세션에 한 번 더
        self.assertIn("한 번 더", s2["system"])
        self.assertIn("만들었습니다", self.ob_say(r, "S2", "넵")["context"])

    def test_resume_does_not_spend_a_slow_git_try(self):
        r = self.repo("plain")
        registry.save_connection(self.data, r, {"kind": "plugin_store", "cfg": {}, "how": "retry", "tries": 1, "at": 0})
        for source in ("resume", "clear", "fork", "compact"):
            self.ob_start(r, "X", source=source)
            self.assertEqual(registry.get_connection(self.data, r).get("tries"), 1, source)

    def test_through_the_hook_answers_in_a_resumed_session_do_nothing(self):
        """재검증 대본 bc.py b1 그대로: 이어 연 세션의 첫 말이 카드 답으로 먹히던 다섯 꼴과 /clear 뒤 「해줘」."""
        cases = ((False, "응 진행해줘"), (False, "진행해줘"), (True, "응 진행해줘"), (True, "2번으로 해줘"), (True, "3번 진행해줘"))
        for i, (ask, said) in enumerate(cases):
            data = os.path.join(self.tmp, "d%d" % i)
            r = self.repo("b1-%d" % i, ask)
            o = self.hook("SessionStart", r, {"source": "resume", "session_id": "old-sid"}, ISSUE_TRACKER_DATA=data)
            self.assertNotIn("이 폴더", o.get("systemMessage") or "", said)          # 카드 없음(처음 안내는 뜬다)
            out = json.dumps(self.hook("UserPromptSubmit", r, {"prompt": said, "session_id": "old-sid"},
                                       ISSUE_TRACKER_DATA=data), ensure_ascii=False)
            for word in ("만들었습니다", "연결했습니다", "나중에"):
                self.assertNotIn(word, out, said)
            self.assertEqual(registry.get_connection(data, r)["how"], "deferred", said)   # 처음 만난 것이 이어 연 세션이라는 것만
            issues = os.path.join(data, "issues.json")
            self.assertFalse(os.path.exists(issues) and json.loads(F.read(issues))["issues"], said)
        data = os.path.join(self.tmp, "dc")
        r = self.repo("b1c")
        o = self.hook("SessionStart", r, {"source": "clear", "session_id": "c1"}, ISSUE_TRACKER_DATA=data)
        self.assertNotIn("만들까요", o.get("systemMessage") or "")
        self.assertNotIn("만들었습니다", json.dumps(self.hook("UserPromptSubmit", r, {"prompt": "해줘", "session_id": "c1"},
                                                          ISSUE_TRACKER_DATA=data), ensure_ascii=False))
        o = self.hook("SessionStart", r, {"source": "startup", "session_id": "s2"}, ISSUE_TRACKER_DATA=data)
        self.assertIn("만들까요", o.get("systemMessage") or "")


class SameNameFolders(HookBase):
    """이어 열기 수리 묶음(2026-12-01) 2. 접힌 카드를 다시 보일지 정할 때 「이 폴더에 이 추적기로 이슈를 적었나」를 폴더 이름으로만
    보면, 같은 이름의 다른 폴더(one/app · two/app)에 이슈가 생겼을 때 접힌 카드가 안 돌아왔다(재검증 발견 6). 이 폴더에서 만든
    이슈(도구 서버 · 터미널 명령)는 그 폴더 카드에 표시를 남기고, 같은 이름의 다른 폴더가 연결 기억에 있으면 이름으로는 판단하지 않는다."""

    def init_call(self):
        return {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}

    def tool_new(self, folder, title):
        call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "issue_new", "arguments": {"title": title, "name": "made-here"}}}
        p = subprocess.run([PY, SERVER], input="\n".join(json.dumps(m, ensure_ascii=False) for m in (self.init_call(), call)) + "\n",
                           capture_output=True, text=True, encoding="utf-8", env=self.env(folder), cwd=folder, timeout=30)
        out = [json.loads(l) for l in p.stdout.splitlines() if l.strip()]
        self.assertIn("만들었습니다", out[1]["result"]["content"][0]["text"], out)

    def two_apps(self):
        one, two = os.path.join(self.tmp, "one", "app"), os.path.join(self.tmp, "two", "app")
        F.git_project(one)
        F.git_project(two)
        return one, two

    def test_folded_card_comes_back_when_a_same_named_folder_gets_issues(self):
        one, two = self.two_apps()
        self.hook_start(one, "s1")
        self.say(one, "버그 봐줘", session_id="s1")
        self.hook_start(two, "t1")
        self.assertIn("만들었습니다", self.say(two, "예", session_id="t1"))
        msg = self.hook_start(one, "s2")
        self.assertIn("한 번 더", msg)
        self.assertIn("만들었습니다", self.say(one, "예", session_id="s2"))

    def test_issue_made_here_through_the_tool_server_while_the_card_waits_is_remembered(self):
        one, two = self.two_apps()
        self.assertIn("만들까요", self.hook_start(one, "s1"))
        self.say(one, "결제 버그 이슈로 적어 줘", session_id="s1")
        self.hook_start(two, "t1")
        self.say(two, "예", session_id="t1")                                         # 같은 이름 폴더가 연결 기억에 있다
        self.tool_new(one, "결제 버그")
        self.assertTrue(registry.get_connection(self.data, one)["pending"].get("wrote"))
        self.assertNotIn("만들까요", self.hook_start(one, "s2"))
        self.assertEqual(registry.get_connection(self.data, one)["how"], "tracked")

    def test_issue_made_here_through_the_terminal_while_the_card_waits_is_remembered(self):
        one, _ = self.two_apps()
        self.hook_start(one, "s1")
        p = subprocess.run([PY, CLI, "new", "터미널에서 적은 일", "--name", "terminal-work"], capture_output=True, text=True, encoding="utf-8", env=self.env(one), cwd=one,
                           timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(registry.get_connection(self.data, one)["pending"].get("wrote"))

    def hook_start(self, folder, sid):
        return self.hook("SessionStart", folder, {"source": "startup", "session_id": sid}).get("systemMessage") or ""

    def say(self, folder, prompt, session_id="S1"):
        o = self.hook("UserPromptSubmit", folder, {"prompt": prompt, "session_id": session_id})
        return (o.get("hookSpecificOutput") or {}).get("additionalContext") or ""


class ResumedIssues(HookBase):
    """반증(2026-12-01 run-…101731) ②·F2: 이어 연 세션에서 그 폴더 이슈를 한 건 만들면, 할 일 파일·GitHub 가 있는 폴더라도 다음 새
    세션에서 「이 추적기 기록에 이슈를 적어 온 폴더」로 보고 카드를 영영 띄우지 않았다. 이어 연 세션은 카드를 못 본 세션이므로 거기서
    만든 이슈로 폴더를 굳히지 않는다. 처음 만났을 때 이미 이슈가 있던 폴더(앞 판부터 써 온 폴더)는 전처럼 묻지 않는다."""

    def server(self, folder, *calls):
        msgs = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}]
        msgs += [{"jsonrpc": "2.0", "id": i + 1, "method": "tools/call", "params": {"name": n, "arguments": a}}
                 for i, (n, a) in enumerate(calls)]
        p = subprocess.run([PY, SERVER], input="\n".join(json.dumps(m, ensure_ascii=False) for m in msgs) + "\n",
                           capture_output=True, text=True, encoding="utf-8", env=self.env(folder), cwd=folder, timeout=30)
        out = [json.loads(l) for l in p.stdout.splitlines() if l.strip()]
        return [(o["result"]["content"][0]["text"], o["result"]["isError"]) for o in out[1:]]

    def tool_new(self, folder, title):
        text, err = self.server(folder, ("issue_new", {"title": title, "name": "made-here"}))[0]
        self.assertIn("만들었습니다", text)
        return text

    def begin(self, folder, sid, source="startup", **kw):
        return self.hook("SessionStart", folder, {"source": source, "session_id": sid}, **kw).get("systemMessage") or ""

    def talk(self, folder, sid, prompt):
        o = self.hook("UserPromptSubmit", folder, {"prompt": prompt, "session_id": sid})
        return (o.get("hookSpecificOutput") or {}).get("additionalContext") or ""

    def ask_repo(self, name="app"):
        r = os.path.join(self.tmp, name)
        F.git_project(r)
        F.todo_file(r)
        return r

    def test_an_issue_made_only_in_resumed_sessions_does_not_stop_the_card(self):
        """반증 F2 그대로: 할 일 파일이 있는 폴더를 늘 이어 열어 쓰다가 그 세션에서 이슈를 만들고, 그다음 새로 연 세션."""
        r = self.ask_repo()
        for _ in range(3):
            self.assertNotIn("1)", self.begin(r, "old", "resume"))
            self.talk(r, "old", "계속해줘")
        self.tool_new(r, "이어 연 세션에서 만든 일")
        msg = self.begin(r, "new")
        self.assertIn("1)", msg)                                                    # 카드가 뜬다
        self.assertIn("이미 적힌 이슈", msg)                                          # 이미 만든 이슈가 어떻게 되는지 알린다
        self.assertEqual(registry.get_connection(self.data, r)["how"], "pending")

    def test_an_issue_made_after_resuming_the_card_session_does_not_lock_the_folder(self):
        r = self.ask_repo()
        self.assertIn("1)", self.begin(r, "S1"))
        self.talk(r, "S1", "로그인 버그 봐줘")                                          # 카드 접힘
        self.begin(r, "S1", "resume")                                                # 그 세션을 이어 엶(--continue)
        self.tool_new(r, "로그인 버그")
        self.assertFalse(registry.get_connection(self.data, r)["pending"].get("wrote"))
        msg = self.begin(r, "S2")
        self.assertIn("한 번 더", msg)
        self.assertIn("이미 적힌 이슈", msg)

    def test_an_issue_made_in_another_resumed_session_does_not_lock_the_folder(self):
        r = self.ask_repo()
        self.begin(r, "S1")
        self.talk(r, "S1", "로그인 버그 봐줘")
        self.begin(r, "R0", "resume")                                                # 예전 다른 세션을 이어 엶(--resume)
        self.tool_new(r, "옛 세션에서 이어 만든 일")
        self.assertIn("한 번 더", self.begin(r, "S2"))

    def test_an_issue_made_in_the_new_session_that_showed_the_card_still_counts(self):
        """전과 같음: 카드를 본 그 새 세션에서 카드를 지나치고 이슈를 적었으면 다시 묻지 않는다(다른 곳을 고르면 그 이슈가 안 보임)."""
        r = self.ask_repo()
        self.begin(r, "S1")
        self.talk(r, "S1", "로그인 버그 이슈로 적어 줘")
        self.tool_new(r, "로그인 버그")
        self.assertNotIn("1)", self.begin(r, "S2"))
        self.assertEqual(registry.get_connection(self.data, r)["how"], "tracked")

    def test_a_folder_that_had_issues_before_its_first_resumed_session_is_still_not_asked(self):
        """앞 판부터 써 온 폴더: 처음 만난 세션이 이어 열기여도 그때 이미 이슈가 있었으면 묻지 않는다."""
        r = self.ask_repo()
        store = ic.Store(self.data)
        with store.tx() as db:
            ic.new_issue(db, "앞 판에서 적은 일", ic.parse_t(NOW), proj="app")
        self.begin(r, "old", "resume")
        self.assertNotIn("1)", self.begin(r, "new"))
        self.assertEqual(registry.get_connection(self.data, r)["how"], "tracked")

    def test_a_card_waiting_from_an_older_version_keeps_the_folder_name_rule(self):
        """옛 판(이 수리 전)이 띄운 카드는 그 사이 적은 표시가 없을 수 있어 전처럼 폴더 이름으로 본다."""
        r = self.ask_repo()
        old = {"session": "s1", "mode": "ask", "at": 1.0, "shown": 1,
               "options": [{"kind": "plugin_store", "cfg": {}, "label": "이 컴퓨터에만 따로 적기 (이슈 추적기 기록)"}]}
        registry.save_connection(self.data, r, {"kind": "plugin_store", "cfg": {}, "how": "pending", "pending": old, "at": 1.0})
        store = ic.Store(self.data)
        with store.tx() as db:
            ic.new_issue(db, "옛 판 카드 뒤에 적은 일", ic.parse_t(NOW), proj="app")
        self.assertNotIn("한 번 더", self.begin(r, "s2"))
        self.assertEqual(registry.get_connection(self.data, r)["how"], "tracked")

    def test_slow_git_after_resumed_sessions_does_not_lock_the_folder_either(self):
        r = os.path.join(self.tmp, "plain")
        F.git_project(r)
        self.begin(r, "old", "resume")
        store = ic.Store(self.data)
        with store.tx() as db:
            ic.new_issue(db, "이어 연 세션에서 만든 일", ic.parse_t(NOW), proj="plain")
        env = {"PATH": F.tool_path(self.bin), **F.home_env(self.tmp), "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "cfg"),
               "CLAUDE_CODE_ENTRYPOINT": "cli"}
        old = onboard.GIT_TIMEOUT
        onboard.GIT_TIMEOUT = 0.0005
        self.addCleanup(setattr, onboard, "GIT_TIMEOUT", old)
        onboard.session_start(self.data, r, env, "S1", now=1.0, tracked=True, source="startup")
        self.assertEqual(registry.get_connection(self.data, r)["how"], "retry")
        onboard.GIT_TIMEOUT = 2.0
        s2 = onboard.session_start(self.data, r, env, "S2", now=2.0, tracked=True, source="startup")
        self.assertIn("만들까요", s2["system"] or "")

    def test_after_connecting_elsewhere_the_issues_made_before_stay_visible_but_read_only_there(self):
        """카드에서 할 일 파일을 고르면, 그 전에 이 추적기로 만든 이슈는 이 추적기 기록에 남는다: 그 폴더 목록·잊힘 알림에 보이고,
        그 폴더에서는 바꾸거나 끝낼 수 없고, 다른 폴더의 터미널 명령으로는 끝낼 수 있다(README·카드 글이 이대로 말한다)."""
        r = self.ask_repo()
        self.begin(r, "old", "resume")
        made = self.tool_new(r, "이어 연 세션에서 만든 일")
        code = re.search(r"ISS-\d{6}-[a-z0-9-]+", made.splitlines()[0]).group(0)     # 알림 한 줄의 번호
        self.begin(r, "new")
        self.assertIn("연결", self.talk(r, "new", "1"))
        self.assertEqual(registry.get_connection(self.data, r)["kind"], "todo_file")
        (lst, err1), (upd, err2) = self.server(r, ("issue_list", {}), ("issue_update", {"code": code, "status": "done"}))
        self.assertIn("이어 연 세션에서 만든 일", lst)
        self.assertFalse(err1)
        self.assertTrue(err2)
        self.assertIn("할 일 파일", upd)
        later = self.hook("SessionStart", r, {"source": "startup", "session_id": "later"},
                          ISSUE_TRACKER_NOW="2026-12-30T03:00:00+00:00").get("systemMessage") or ""
        self.assertIn("잊혀진 4", later)                  # 잊힘 알림에 센다(할 일 파일의 열린 항목 3 + 이 추적기 이슈 1)
        view = subprocess.run([PY, CLI, "view"], capture_output=True, text=True, encoding="utf-8", env=self.env(r), cwd=r, timeout=30).stdout
        self.assertIn("이어 연 세션에서 만든 일", view)                                  # 보기에도 남는다
        home = os.path.join(self.tmp, "home")
        os.makedirs(home, exist_ok=True)
        env = self.env(home)
        env.pop("CLAUDE_PROJECT_DIR")
        p = subprocess.run([PY, CLI, "set", code, "--status", "done"], capture_output=True, text=True, encoding="utf-8", env=env, cwd=home, timeout=30)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn(ic.find(ic.Store(self.data).load(), code)["st"], ic.CLOSED)


class MachineWords(HookBase):
    """이어 열기 수리 묶음(2026-12-01) 4. 다른 세션이 건 오래 가는 예약(.claude/scheduled_tasks.json · Claude Code 2.1.332 모양
    {"tasks": [{"prompt": …}]})이 깨운 글은 사람 말이 아니다 — 이 세션 기록에 CronCreate 가 없어 전에는 사람 말로 세어 카드를
    접었다(재검증 발견 8). 실측: PMCC 입력 훅 기록 5,481건에서 예약 깨우기 53건이 모두 입력 훅까지 왔고, <system-reminder> ·
    「This session is being continued」 · [Request interrupted …] 로 시작하는 글은 0건이었다(입력 훅에 안 옴 → 거르지 않음).
    Claude Code 가 입력 훅에 누가 넣은 글인지(source) 주면 그것도 쓴다(2.1.332 정의에는 있고 실제 칸은 아직 안 옴).
    기계 글 머리표는 issues_core 한 곳에만 둔다(전에는 follow 에 따로 있었다)."""

    def tasks_file(self, root, prompt):
        F.write(os.path.join(root, ".claude", "scheduled_tasks.json"),
                json.dumps({"tasks": [{"id": "ab12", "cron": "*/15 * * * *", "prompt": prompt, "createdAt": 1764500000000,
                                       "recurring": True, "createdBySessionId": "other-session"}]}, ensure_ascii=False))

    def test_a_scheduled_task_from_another_session_does_not_use_up_the_answer(self):
        md = os.path.join(self.tmp, "md")
        F.md_folder(md)
        self.tasks_file(md, "15분 점검: 발주 상태 확인")
        self.start(md)
        self.say(md, "15분 점검: 발주 상태 확인")
        self.assertFalse(registry.get_connection(self.data, md)["pending"].get("folded"))
        self.assertIn("연결했습니다", self.say(md, "1번"))

    def test_why_machine_reads_the_project_task_file_and_the_prompt_source(self):
        md = os.path.join(self.tmp, "md2")
        F.md_folder(md)
        self.tasks_file(md, "매일 9시 보고 정리")
        base = {"hook_event_name": "UserPromptSubmit", "cwd": md, "session_id": "s1"}
        env = {"CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_PROJECT_DIR": md}
        self.assertEqual(follow.why_machine(dict(base, prompt="매일 9시 보고 정리"), env), "wakeup")
        self.assertEqual(follow.why_machine(dict(base, prompt="매일 9시 보고 정리 해 줘"), env), "")   # 글이 다르면 사람 말
        sub = os.path.join(md, "issues")
        F.git(md, "init", "-q", "-b", "main")                                        # 아래 폴더에서 불러도 git 뿌리의 프로젝트 파일
        self.assertEqual(follow.why_machine(dict(base, cwd=sub, prompt="매일 9시 보고 정리"), {"CLAUDE_CODE_ENTRYPOINT": "cli"}),
                         "wakeup")
        for src in ("schedule_wakeup", "loop_wakeup", "system", "poll_event"):
            self.assertTrue(follow.why_machine(dict(base, prompt="예", source=src), env), src)
        self.assertEqual(follow.why_machine(dict(base, prompt="예", source="user"), env), "")
        self.assertEqual(follow.why_machine(dict(base, prompt="예", source="sdk"), dict(env, ISSUE_TRACKER_TEST_AS_HUMAN="1")), "")
        F.write(os.path.join(md, ".claude", "scheduled_tasks.json"), "{깨짐")
        self.assertEqual(follow.why_machine(dict(base, prompt="매일 9시 보고 정리"), env), "")      # 못 읽으면 사람 말로(접힐 뿐)

    def test_machine_heads_live_in_one_place(self):
        src = F.read(os.path.join(PLUGIN, "lib", "connect", "follow.py"))
        self.assertNotIn("NOT_HUMAN_PREFIX = (", src)
        saved = ic.NOT_HUMAN_PREFIX
        try:
            ic.NOT_HUMAN_PREFIX = saved + ("<zz-only-in-core",)
            p = {"hook_event_name": "UserPromptSubmit", "cwd": self.tmp, "session_id": "s1", "prompt": "<zz-only-in-core>x"}
            self.assertEqual(follow.why_machine(p, {"CLAUDE_CODE_ENTRYPOINT": "cli"}), "notice")
        finally:
            ic.NOT_HUMAN_PREFIX = saved


SECRET_TAILS = [("password: p@ss,w0rd!x", "w0rd!x"), ("password=abc,DEF1;x)y", "DEF1;x)y"), ("pwd='it''s'", "s'"),
                ('password="a\\"b c" 끝', 'b c'), ("secret=(abc)def", "def"), ("token: x9y;z8w", "z8w"),
                ("DB_PASSWORD=ab,cd ef", "cd"), ("비밀번호 hunt,er2", "er2"), ("api_key: 'k1''k2'", "k2")]
BASIC_WORDS = ["feat(auth): Basic Authentication 지원 추가", "docs: Basic Components 사용법 정리", "fix: Basic Information 폼 검증 오류",
               "feat: Bearer Authorization 헤더 파싱", "BASIC Authentication 설명", "docs: Bearer authentication 흐름",
               "Basic Tutorial.md 고침", "Basic configuration/setup 가이드", "Basic Examples.", "Basic JavaScript 강의"]
# 반증(2026-12-01 run-…101731) ①: 낱말 꼴이면 모두 살리던 판(b09dd1c)은 아래를 안 가렸다(5093e49 는 대문자 든 것을 가렸다).
# 반증 대본 e.py 의 Bearer·Basic 비밀값 다섯과, 흔한 비밀번호 낱말 · 사전에 없는 낱말 꼴을 새로 만들었다.
AUTH_WORD_SECRETS = ["Bearer SuperSecretPassword", "Basic HunterTwoPassword", "Bearer MySecretToken", "Bearer abcdefghijkl",
                     "Bearer Correcthorsebattery.staple", "Bearer Football", "Bearer sunshine", "Basic Hunterpassword",
                     "Bearer Abcdefgh", "Bearer LetMeInPlease", "Basic Pa-ss-word", "BEARER SUPERSECRET", "Bearer TokenAuth"]
BASIC_SECRETS = [("Authorization: Basic dXNl" "cjpwYXNz", "dXNl" "cjpwYXNz"), ("Basic d29u" "Omh1bnRlcjI=", "d29u" "Omh1bnRlcjI="),
                 ("Bearer abc.def.ghi-123", "abc.def.ghi-123"), ("Bearer AbCdEfGhIjKl", "AbCdEfGhIjKl"),
                 ("Bearer " + _A[:30], _A[:30])]


class SecretEdges(HookBase):
    """이어 열기 수리 묶음(2026-12-01) 5. 재검증 발견 3·4·5: 비밀번호 값에 쉼표·쌍반점·괄호·따옴표가 들면 뒷부분이 남았다 ·
    「Basic Authentication」 같은 보통 제목이 「Basic [가림]」이 됐다 · 옛 판(9add7ea)이 저장해 둔 후보는 다시 보일 때 안 가렸다."""

    def test_secret_values_with_commas_semicolons_parens_or_quotes_are_hidden_whole(self):
        for text, tail in SECRET_TAILS:
            out = onboard.hide_secrets(text)
            self.assertIn("[가림]", out, text)
            self.assertNotIn(tail, out, (text, out))

    def test_basic_or_bearer_before_an_ordinary_word_is_kept(self):
        for text in BASIC_WORDS:
            self.assertEqual(onboard.hide_secrets(text), text)
        for text, frag in BASIC_SECRETS:
            self.assertNotIn(frag, onboard.hide_secrets(text), text)

    def test_basic_or_bearer_before_a_word_outside_the_title_words_is_hidden(self):
        """반증 ①: 「Bearer SuperSecretPassword」처럼 대문자로 시작하는 낱말 꼴 비밀값이 안 가려졌다. 사전에 든 제목 낱말만 살린다."""
        for text in AUTH_WORD_SECRETS:
            out = onboard.hide_secrets(text)
            self.assertEqual(out, text.split(" ")[0] + " " + onboard.HIDDEN, (text, out))

    def test_a_card_saved_by_an_old_version_is_hidden_again_before_it_shows(self):
        """mig.py 꼴: 옛 판이 안 가린 후보를 연결 기억에 두고 답 없이 지나감 → 새 판 다음 세션에 다시 보일 때 가린다(카드 · 연결 기억 ·
        Claude 에게 가는 글 · 「넵」 뒤 이슈 제목 어디에도 원래 값 없음)."""
        r = os.path.join(self.tmp, "old")
        F.git_project(r)
        sec = "sk_live_" + _A[:24]
        old = {"session": "s1", "mode": "propose", "at": 1.0, "shown": 1,
               "candidates": [{"title": "결제 키 %s 바꾸기" % sec, "why": "README 에 체크 안 된 할 일", "when": None},
                              {"title": "login 작업 이어서", "why": "최근 커밋 「token=%s」" % sec, "when": "2026-11-28"}]}
        registry.save_connection(self.data, r, {"kind": "plugin_store", "cfg": {}, "how": "pending", "pending": old, "at": 1.0})
        o = self.hook("SessionStart", r, {"source": "startup", "session_id": "s2"})
        self.assertIn("한 번 더", o.get("systemMessage") or "")
        self.assertNotIn(sec, json.dumps(o, ensure_ascii=False))
        self.assertNotIn(sec, F.read(os.path.join(self.data, registry.CONN_NAME)))
        out = self.hook("UserPromptSubmit", r, {"prompt": "넵", "session_id": "s2"})
        self.assertIn("만들었습니다", json.dumps(out, ensure_ascii=False))
        self.assertNotIn(sec, json.dumps(out, ensure_ascii=False))
        self.assertNotIn(sec, F.read(os.path.join(self.data, "issues.json")))

    def test_an_old_card_answered_in_its_own_session_still_makes_hidden_titles(self):
        """옛 판이 띄운 카드에 같은 세션에서 답해도(다시 보이기를 안 거침) 이슈 제목·Claude 에게 가는 글에 원래 값이 없다."""
        r = os.path.join(self.tmp, "old2")
        F.git_project(r)
        sec = "ghp_" + _A[:36]
        old = {"session": "s1", "mode": "propose", "at": 1.0, "shown": 1,
               "candidates": [{"title": "토큰 %s 교체" % sec, "why": "README 에 체크 안 된 할 일", "when": None}]}
        registry.save_connection(self.data, r, {"kind": "plugin_store", "cfg": {}, "how": "pending", "pending": old, "at": 1.0})
        out = json.dumps(self.hook("UserPromptSubmit", r, {"prompt": "예", "session_id": "s1"}), ensure_ascii=False)
        self.assertIn("만들었습니다", out)
        self.assertNotIn(sec, out)
        self.assertNotIn(sec, F.read(os.path.join(self.data, "issues.json")))
        registry.save_connection(self.data, r, {"kind": "plugin_store", "cfg": {}, "how": "pending", "pending": old, "at": 1.0})
        out = json.dumps(self.hook("UserPromptSubmit", r, {"prompt": "고쳐서 1번만", "session_id": "s1"}), ensure_ascii=False)
        self.assertIn("issue_new", out)
        self.assertNotIn(sec, out)


class DepthWords(unittest.TestCase):
    """글을 실제 동작대로 둔다. 이어 열기 수리 묶음(2026-12-01) 6 에서는 이 추적기 기록에 단 수 제한이 없었다. 2026-12-02 결정
    「3단(메인·서브·엑스트라)」 뒤로 이 추적기 기록은 엑스트라 밑을 새로 만들지 않는다. 연결한 곳(Mindshare)의 4단·5단 이슈는
    그대로 실리고(Mindshare 맞대기 실측 4단 116 · 5단 1), 이 판 전에 만든 깊은 나무도 그대로 읽힌다."""

    def test_the_card_says_three_levels_for_this_record_and_any_depth_for_connected_places(self):
        self.assertIn("이 추적기 기록은 이 3단까지", onboard.WAY)
        self.assertIn("연결한 곳의 이슈는 그곳 단 수 그대로", onboard.WAY)
        self.assertNotIn("몇 단이든 둘 수 있습니다", onboard.WAY)
        readme = F.read(os.path.join(PLUGIN, "README.md"))
        self.assertNotIn("단 수 제한 없음", readme)
        self.assertIn("3단까지", readme)

    def test_this_record_stops_at_three_levels_but_old_deep_chains_stay(self):
        db = {"v": 1, "seq": 0, "roots": 0, "issues": {}}
        at = ic.parse_t(NOW)
        it, _ = ic.new_issue(db, "메인", at, proj="app")
        for i in range(2):
            it, _ = ic.new_issue(db, "아래 %d" % i, at, parent=it["code"], proj="app")
        self.assertEqual(it["code"], "A-1-1")
        with self.assertRaises(ic.TrackerError):
            ic.new_issue(db, "더 아래", at, parent=it["code"], proj="app")
        for i in range(2):                                                    # 이 판 전에 만든 5단 사슬(부모 칸만 있음)
            low, _ = ic.new_issue(db, "옛 아래 %d" % i, at, proj="app")
            it = F.legacy_attach(db, low, it)
        self.assertEqual(ic.level_of(db, it), 5)
        self.assertIn("옛 아래 1", ic.text_view(db, at))


if __name__ == "__main__":
    unittest.main()
