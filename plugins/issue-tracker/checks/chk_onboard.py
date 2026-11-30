"""첫 연결(처음 켠 폴더) 시험 — 찾고, 고를 것이 있을 때만 한 번 묻고, 폴더별로 기억한다.

원칙(2026-11-30 확정): 팀원은 PMCC 를 안 쓴다고 가정한다. 이슈를 이미 어딘가에 적고 있으면 그곳에 연결하고,
이슈로 나눠 적지 않던 프로젝트면 이슈로 나눠 적는 방식과 그 프로젝트에서 뽑은 첫 이슈 후보를 한 장으로 제안한다.
동의 없이 아무것도 만들지 않는다. 「예」로 만든 이슈는 이 컴퓨터 기록에만 적는다(저장소에 파일을 만들지 않는다).
빈 폴더·PM 폴더는 묻지 않는다 · 짧은 답(번호·예·나중에)은 훅이 받는다 · 헤드리스는 묻지 않는다.
다른 곳에 연결된 폴더에서는 이 추적기 기록에 만들거나 바꾸지 않는다(훅 · 도구 서버 · 터미널 명령 모두).
"""
import json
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
    os.makedirs(b, exist_ok=True)
    p = os.path.join(b, "gh")
    F.write(p, "#!/bin/sh\nexit 0\n")
    os.chmod(p, 0o755)
    return b


class Discover(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.env = {"PATH": fake_gh_path(self.d) + ":/usr/bin:/bin", "HOME": os.path.join(self.d, "home"),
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
        r = onboard.discover(f, dict(self.env, PATH="/usr/bin:/bin"))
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
            env = {"PATH": fake_gh_path(d) + ":/usr/bin:/bin", "HOME": d, "CLAUDE_CONFIG_DIR": os.path.join(d, "cfg")}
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
        self.env = {"PATH": fake_gh_path(d) + ":/usr/bin:/bin", "HOME": d, "CLAUDE_CONFIG_DIR": os.path.join(d, "cfg"),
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
        self.assertEqual(oct(os.stat(os.path.join(self.data, registry.CONN_NAME)).st_mode & 0o777), "0o600")

    def test_unanswered_is_not_asked_again(self):
        onboard.session_start(self.data, self.md, self.env, "S1", now=1.0)
        onboard.user_prompt(self.data, self.md, self.env, "S1", "결제 화면부터 보자", now=2.0)
        s2 = onboard.session_start(self.data, self.md, self.env, "S2", now=3.0)
        self.assertNotIn("1)", s2["system"] or "")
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
                    "HOME": os.path.join(self.tmp, "home"), "ISSUE_TRACKER_AUTOALLOW": "0",
                    "PATH": self.bin + ":" + os.environ.get("PATH", "/usr/bin:/bin")})
        env.update(kw)
        return env

    def hook(self, event, folder, payload=None, **kw):
        p = {"hook_event_name": event, "cwd": folder, "session_id": "S1"}
        p.update(payload or {})
        r = subprocess.run([PY, HOOK, event], input=json.dumps(p, ensure_ascii=False), capture_output=True, text=True,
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
        self.assertIn("그대로 한 번 보여", ctx)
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
        self.assertEqual(sorted(i["code"] for i in db["issues"].values())[0], "A")
        self.assertEqual((sorted(os.listdir(plain)), F.git(plain, "status", "--porcelain")), (files_before, status_before))
        self.assertEqual(oct(os.stat(os.path.join(self.data, "issues.json")).st_mode & 0o777), "0o600")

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
                           capture_output=True, text=True, env=self.env(), cwd=self.work, timeout=30)
        return [json.loads(l) for l in p.stdout.splitlines() if l.strip()]

    def test_terminal_new_and_set_refuse(self):
        before = F.read(os.path.join(self.data, "issues.json"), "rb")
        for args in (["new", "여기서 만들 일"], ["set", "A", "--status", "끝남"]):
            p = subprocess.run([PY, CLI] + args, capture_output=True, text=True, env=self.env(), cwd=self.work, timeout=30)
            self.assertEqual(p.returncode, 2, (args, p.stdout, p.stderr))
            self.assertIn("이슈 폴더(md 파일)", p.stderr)
        self.assertEqual(F.read(os.path.join(self.data, "issues.json"), "rb"), before)
        p = subprocess.run([PY, CLI, "view"], capture_output=True, text=True, env=self.env(), cwd=self.work, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_terminal_refuses_when_started_inside_the_connected_folder(self):
        sub = os.path.join(self.work, "issues")
        env = self.env()
        env.pop("CLAUDE_PROJECT_DIR")
        p = subprocess.run([PY, CLI, "new", "아래 폴더에서"], capture_output=True, text=True, env=env, cwd=sub, timeout=30)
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
            r = subprocess.run([PY, HOOK, "PreToolUse"], capture_output=True, text=True, env=self.env(), timeout=30,
                               input=json.dumps({"hook_event_name": "PreToolUse", "cwd": self.work,
                                                 "tool_name": ic.TOOL_PREFIX + name, "tool_input": {}}))
            self.assertEqual(r.returncode, 0, r.stderr)
            o = json.loads(r.stdout) if r.stdout.strip() else {}                # 아무 말도 없으면 = 거절 안 함(평소 승인 창)
            self.assertEqual((o.get("hookSpecificOutput") or {}).get("permissionDecision"), decision, name)
            self.assertIn("이슈 폴더(md 파일)", o["hookSpecificOutput"]["permissionDecisionReason"])

    def test_sessions_here_tell_forgetting_but_never_offer_this_tracker_to_write(self):
        """크리티컬 수리 뒤: 연결된 폴더도 첫 줄 잊힘 알림은 띄운다(그 폴더 이슈 포함). 이 추적기로 만들라는 안내는 하지 않는다.
        (전에는 아무 말도 안 해서 맥 이슈 창이 없는 팀원에게는 그 폴더의 잊힘이 안 보였다.)"""
        r = subprocess.run([PY, HOOK, "SessionStart"], capture_output=True, text=True, timeout=30,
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
    """팀원 초대 전 재검증(2026-11-30) 결함 1·2·7. 카드 답으로 받는 말은 짧은 답(번호 · 예 · 나중에 · 12자 이하)과
    「고쳐서 …」 꼴뿐이다. 「수정해줘 로그인 화면…」 같은 평소 작업 요청은 카드 답이 아니고 카드도 닫지 않는다
    (전에는 「고쳐」·「수정」으로 시작하면 길이와 상관없이 답으로 먹어 카드가 닫히고, 그 뒤의 「예」가 버려졌다).
    헤드리스 세션은 떠 있는 카드를 건드리지 않는다(전에는 「답 없음」으로 바꿔 원래 세션의 답이 버려졌다)."""

    def setUp(self):
        self.tmp = F.tmpdir("it-ans-", self)
        self.data = os.path.join(self.tmp, "data")
        self.env = {"PATH": fake_gh_path(self.tmp) + ":/usr/bin:/bin", "HOME": self.tmp,
                    "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "cfg"), "CLAUDE_CODE_ENTRYPOINT": "cli"}
        self.plain = os.path.join(self.tmp, "plain")
        F.git_project(self.plain)
        self.md = os.path.join(self.tmp, "md")
        F.md_folder(self.md)
        self.made = []

    def creator(self, _data, _pj, titles, _now):
        self.made.append(list(titles))
        return ["A 「%s」" % titles[0]]

    def how(self, folder):
        return registry.get_connection(self.data, folder)["how"]

    def test_work_requests_starting_with_fix_words_are_not_card_answers(self):
        onboard.session_start(self.data, self.plain, self.env, "S1", now=1.0)
        for prompt in ("수정해줘 로그인 화면에서 비밀번호 틀리면 앱이 죽는 버그가 있어", "고쳐줘 결제 버튼이 안 눌려",
                       "수정", "고쳐", "고쳐서", "고쳐서   ", "고쳐서.", "고쳐서 !"):
            a = onboard.user_prompt(self.data, self.plain, self.env, "S1", prompt, now=2.0, creator=self.creator)
            self.assertIsNone(a["context"], prompt)
            self.assertEqual(self.how(self.plain), "pending", prompt)                # 카드를 닫지 않는다
        a = onboard.user_prompt(self.data, self.plain, self.env, "S1", "예", now=3.0, creator=self.creator)
        self.assertIn("만들었습니다", a["context"])                                   # 그 뒤의 「예」가 그대로 먹힌다
        self.assertEqual(len(self.made), 1)
        self.assertEqual(self.how(self.plain), "proposed-yes")

    def test_edit_form_is_taken_even_when_long(self):
        onboard.session_start(self.data, self.plain, self.env, "S1", now=1.0)
        a = onboard.user_prompt(self.data, self.plain, self.env, "S1",
                                "고쳐서 2번은 빼고 4번은 쿠폰 입력 칸 마무리로 이름을 바꿔서 만들어줘", now=2.0)
        self.assertIn("issue_new", a["context"])
        self.assertEqual(self.how(self.plain), "edited")

    def test_answers_longer_than_12_letters_are_not_taken(self):
        self.assertEqual(onboard._token("가" * 12), "가" * 12)
        self.assertIsNone(onboard._token("가" * 13))
        self.assertEqual(onboard._token("나중에" + "." * 20), "나중에")               # 끝 문장부호는 세기 전에 뗀다
        onboard.session_start(self.data, self.md, self.env, "S1", now=1.0)
        self.assertIsNone(onboard.user_prompt(self.data, self.md, self.env, "S1", "0" * 12 + "1", now=2.0)["context"])
        self.assertEqual(self.how(self.md), "pending")

    def test_headless_session_leaves_a_waiting_card_alone(self):
        onboard.session_start(self.data, self.md, self.env, "S1", now=1.0)
        h = onboard.session_start(self.data, self.md, dict(self.env, CLAUDE_CODE_ENTRYPOINT="sdk-cli"), "H1", now=2.0)
        self.assertIsNone(h["system"])
        self.assertEqual(self.how(self.md), "pending")
        a = onboard.user_prompt(self.data, self.md, self.env, "S1", "1", now=3.0)
        self.assertIn("연결", a["context"])
        self.assertEqual(registry.get_connection(self.data, self.md)["kind"], "md_folder")


class FindingEdges(unittest.TestCase):
    """재검증 결함 3·5·6·8: 같은 파일은 선택지에 한 번 · git 이 느려 못 뽑은 것은 다음 세션에 다시 · command-center 만 있는
    폴더에서도 찾기가 안 죽음 · 제안 카드에 비밀값처럼 보이는 글은 가림."""

    def setUp(self):
        self.tmp = F.tmpdir("it-edge-", self)
        self.data = os.path.join(self.tmp, "data")
        self.env = {"PATH": fake_gh_path(self.tmp) + ":/usr/bin:/bin", "HOME": self.tmp,
                    "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "cfg"), "CLAUDE_CODE_ENTRYPOINT": "cli"}

    def folder(self, name):
        f = os.path.join(self.tmp, name)
        os.makedirs(f, exist_ok=True)
        return f

    def todo_labels(self, f):
        return [c["label"] for c in onboard.discover(f, self.env)["candidates"] if c["kind"] == "todo_file"]

    # 결함 3 ─ 맥은 대소문자를 안 가려 TODO.md 하나가 「TODO.md」·「todo.md」 두 번 나왔다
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
                     "dependabot/npm_and_yarn/lodash-4.17.21", "chore: supercalifragilisticexpialidociousnamefix 정리"):
            self.assertEqual(onboard.hide_secrets(text), text)
        s = self.secrets()
        for text, gone in (("키 %s 교체" % s["gh"], s["gh"]), ("AWS %s" % s["aws"], s["aws"]),
                           ("password=%s" % s["pw"], s["pw"]), ("api_key: %s" % s["pw"], s["pw"]),
                           ("비밀번호: %s" % s["pw"], s["pw"]), ("https://bob:%s@example.com/x.git" % s["pw"], s["pw"]),
                           ("sk-" + "Zx9" * 8, "Zx9" * 8), ("glpat-" + "Ab1_" * 5, "Ab1_" * 5),
                           ("xoxb-" + "1234-" * 3 + "abcd", "1234-1234"), ("-----BEGIN RSA PRIVATE KEY-----", "PRIVATE KEY"),
                           ("Q9" + "wErTyUiOp" * 4, "wErTyUiOp" * 4), ("k " + "a1B2c3D4e5/" * 3 + "==", "a1B2c3D4e5/a1B2"),
                           ("hash " + "0f" * 20, "0f" * 20)):
            out = onboard.hide_secrets(text)
            self.assertNotIn(gone, out, text)
            self.assertIn("[가림]", out, text)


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
        self.assertEqual(self.say(plain, "수정해줘 로그인 화면에서 비밀번호 틀리면 앱이 죽는 버그가 있어"), "")
        self.assertIn("만들었습니다", self.say(plain, "예"))

    def test_slow_git_through_the_hook_is_tried_again(self):
        slow = os.path.join(self.tmp, "slowbin")
        os.makedirs(slow)
        F.write(os.path.join(slow, "git"), "#!/bin/sh\nexec sleep 3\n")
        os.chmod(os.path.join(slow, "git"), 0o755)
        plain = os.path.join(self.tmp, "plain")
        F.git_project(plain)
        msg, _ = self.start(plain, PATH=slow + ":" + self.bin + ":/usr/bin:/bin")
        self.assertNotIn("만들까요", msg)
        self.assertEqual(registry.get_connection(self.data, plain)["how"], "retry")
        msg, _ = self.start(plain)
        self.assertIn("만들까요", msg)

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


if __name__ == "__main__":
    unittest.main()
