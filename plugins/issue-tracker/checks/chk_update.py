"""새 판 알림 시험(2026-12-02 · ISS-2026-11-30-issue-tracker-plugin).

원님 요구: 「클로드 대화창같은 곳에서 "이슈트래커 플러그인이 업데이트 되었습니다. 지금 업데이트 하시겠습니까?" 이런식으로 물어보고
사용자가 예, 아니오, 나중에 알림 이런식으로 대답해서 진행하는 것」 — 자동 업데이트가 아니다.

지킬 것:
  Versions    판은 plugin.json 의 version(숫자.숫자.숫자) · 커밋 번호 꼴은 판으로 안 봄 · 바뀐 점은 CHANGELOG.md 의 「## 판」 아래 「- 」 줄만
  Where       장터 설치본 자리에서만 묻는다(--plugin-dir · 내 맥 폴더는 안 물음) · 읽을 곳(저장소·가지·폴더)은 Claude Code 의 장터 기록에서
  Fetch       로그인 없는 공개 주소 먼저 · 안 되면 gh(로그인돼 있을 때만) · 실패는 까닭만 남기고 묻지 않음 · 옛 판 정보는 지우지 않음
  Offer       새 판만 · 「아니오」 한 판은 다시 안 물음(더 새 판은 물음) · 「나중에」·답 없음은 다음 날
  Reply       터미널 카드 답은 짧은 말만(예 · 업데이트해줘 · 아니오 · 안 해 · 나중에 · 내일) · 작업 요청은 답이 아님
  CardFlow    실제 훅(설치본 꼴): 새로 연 세션에서만 · 하루 한 번 · 연결 카드가 뜬 세션은 양보 · PM 폴더·담당·헤드리스·이어 열기 안 띄움 ·
              앱은 Claude 에게 질문으로 · IDE 안 터미널은 터미널과 같음 · 끄는 값 · 프롬프트 안 남김 · 뒤에서 확인(세션은 안 기다림)
  ToolFlow    plugin_update: 예 = claude plugin marketplace update → plugin update(둘 다 --json · 자동 업데이트 끔) · 실패는 손 명령 안내 ·
              아니오·나중에·지금 확인 · 앱이면 /reload-plugins 안내 없음
  Rules       네트워크 모듈은 이 파일 하나 · 윈도우를 막는 꼴 없음 · 판 번호를 올리면 바뀐 점도 적었는지 · 명령은 사용자 전용
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "lib", "connect"))

import support as F  # noqa: E402
import issues_core as ic  # noqa: E402
try:
    import update_check as U  # noqa: E402
except ImportError:              # 빨강 확인용: 모듈이 없을 때도 시험 모듈은 읽힌다(시험마다 실패)
    U = None
from chk_entry import hook as entry_hook  # noqa: E402

PY = sys.executable
MKT, NAME = "claude-issue-tracker", "issue-tracker"
NOW = "2026-12-02T03:00:00+00:00"
NEXT = "2026-12-03T03:00:00+00:00"
TOOL = "mcp__plugin_issue-tracker_tracker__plugin_update"
CARD = "새 판이 나왔습니다"
ASK = "지금 업데이트할까요? 예 / 아니오 / 나중에"
NOTES = "# 바뀐 점\n\n## 0.6.0\n- 여섯째 판 안내\n\n## 0.5.0 (2026-12-03)\n- 새 판 알림 첫 줄\n- 둘째 줄\n- 셋째 줄\n- 넷째 줄은 안 보임\n" \
        "커밋 제목 같은 줄은 안 보임\n\n## 0.4.0\n- 지금 판 안내\n"


def need():
    if U is None:
        raise AssertionError("lib/update_check.py 가 없습니다(새 판 알림 미구현)")


def own():
    with open(os.path.join(PLUGIN, ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
        return json.load(fh).get("version")


def bump(v, n=1):
    parts = [int(x) for x in str(v or "0.0.0").split(".")]
    parts[1] += n
    return "%d.%d.0" % (parts[0], parts[1])


def local(iso):
    return ic.parse_t(iso).astimezone().date()


class Versions(unittest.TestCase):
    def test_versions_are_numbers_and_a_commit_id_is_not_a_version(self):
        need()
        self.assertTrue(U.newer("0.4.1", "0.4.0"))
        self.assertTrue(U.newer("0.10.0", "0.9.9"))
        self.assertTrue(U.newer("v1.2", "1.1.9"))
        for bad in ("89283f908a0f", "", None, "abc", "1.2.3.4.5", "0.4.0-beta"):
            self.assertIsNone(U.parse_version(bad), bad)
            self.assertFalse(U.newer(bad, "0.1.0"), bad)
            self.assertFalse(U.newer("9.9.9", bad), bad)

    def test_changes_come_only_from_bullet_lines_people_wrote(self):
        need()
        secs = U.parse_notes(NOTES)
        self.assertEqual([s[0] for s in secs], ["0.6.0", "0.5.0", "0.4.0"])
        self.assertEqual(secs[1][1], ["새 판 알림 첫 줄", "둘째 줄", "셋째 줄"])         # 한 판에 3줄까지 · 「- 」 줄만
        self.assertEqual(U.notes_for(secs, "0.4.0", "0.5.0"), ["새 판 알림 첫 줄", "둘째 줄", "셋째 줄"])
        self.assertEqual(U.notes_for(secs, "0.4.0", "0.6.0"), ["여섯째 판 안내", "새 판 알림 첫 줄", "둘째 줄"])   # 새 판부터 모두 3줄
        self.assertEqual(U.notes_for(secs, "0.6.0", "0.6.0"), [])
        self.assertEqual(U.notes_for(U.parse_notes(""), "0.4.0", "0.5.0"), [])             # 안내 파일이 없으면 그 줄은 뺀다


class Layout(unittest.TestCase):
    """Claude Code 장터 설치본 꼴(<설정>/plugins/cache/<장터>/<플러그인>/<판>/)을 임시 폴더에 만든다."""

    def setUp(self):
        self.tmp = F.tmpdir("it-upd-", self)
        self.cfg = os.path.join(self.tmp, "cfg")
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.work = os.path.join(self.tmp, "분기보고서")
        os.makedirs(self.work)
        self.feed = os.path.join(self.tmp, "feed")
        self.own = own() or "0.4.0"

    def install(self, version=None, source=None, entry_source="./plugins/issue-tracker", scope="user", copy=True):
        version = version or self.own
        root = os.path.join(self.cfg, "plugins", "cache", MKT, NAME, version)
        if copy:
            shutil.copytree(PLUGIN, root, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            os.makedirs(root)
        loc = os.path.join(self.cfg, "plugins", "marketplaces", MKT)
        F.write(os.path.join(loc, ".claude-plugin", "marketplace.json"), json.dumps(
            {"name": MKT, "owner": {"name": "t"}, "metadata": {"pluginRoot": "./plugins"},
             "plugins": [{"name": NAME, "source": entry_source}]}))
        F.write(os.path.join(self.cfg, "plugins", "known_marketplaces.json"), json.dumps(
            {MKT: {"source": source or {"source": "git", "url": "https://github.com/udawon/claude-issue-tracker.git"},
                   "installLocation": loc, "lastUpdated": "2026-12-01T00:00:00Z"}}))
        rec = {"scope": scope, "installPath": root, "version": version}
        if scope != "user":
            rec["projectPath"] = self.work
        F.write(os.path.join(self.cfg, "plugins", "installed_plugins.json"), json.dumps(
            {"version": 2, "plugins": {"%s@%s" % (NAME, MKT): [rec]}}))
        return root

    def data(self):
        return os.path.join(self.cfg, "plugins", "data", "issue-tracker-claude-issue-tracker")

    def publish(self, version, notes=NOTES):
        F.write(os.path.join(self.feed, "plugin.json"), json.dumps({"name": NAME, "version": version}))
        F.write(os.path.join(self.feed, "CHANGELOG.md"), notes)

    def seed(self, version, notes=NOTES, **extra):
        """뒤에서 확인을 마친 상태를 만든다(세션 시작 훅은 기다리지 않으므로 카드는 이 기록으로 뜬다)."""
        need()
        st = {"v": 1, "checked": time.time(), "why": None, "remote": {"version": version, "sections": U.parse_notes(notes)}}
        st.update(extra)
        U.save(self.data(), st)

    def state(self):
        return json.loads(F.read(os.path.join(self.data(), "update.json")))


class Where(Layout):
    def test_only_a_marketplace_install_is_asked_and_the_place_comes_from_claude_code_records(self):
        need()
        self.assertIsNone(U.install_info(PLUGIN))                                        # 원본 폴더(--plugin-dir 꼴)
        root = self.install(copy=False)
        info = U.install_info(root)
        self.assertEqual((info["marketplace"], info["plugin"], info["scope"]), (MKT, NAME, "user"))
        self.assertEqual(os.path.realpath(info["cfg"]), os.path.realpath(self.cfg))
        self.assertEqual(U.remote_spec(info), {"repo": "udawon/claude-issue-tracker", "ref": "HEAD", "path": "plugins/issue-tracker"})

    def test_a_pinned_branch_a_github_source_and_a_subdir_entry_are_followed(self):
        need()
        root = self.install(copy=False, source={"source": "github", "repo": "team/tracker", "ref": "stable"})
        self.assertEqual(U.remote_spec(U.install_info(root)), {"repo": "team/tracker", "ref": "stable", "path": "plugins/issue-tracker"})
        shutil.rmtree(self.cfg)
        root = self.install(copy=False, entry_source={"source": "git-subdir", "url": "https://github.com/team/code.git",
                                                      "path": "pkg/issue-tracker", "ref": "release"})
        self.assertEqual(U.remote_spec(U.install_info(root)), {"repo": "team/code", "ref": "release", "path": "pkg/issue-tracker"})

    def test_a_host_other_than_github_is_not_checked(self):
        need()
        root = self.install(copy=False, source={"source": "git", "url": "https://gitlab.example/t/tracker.git"})
        self.assertIsNone(U.remote_spec(U.install_info(root)))

    def test_project_scope_is_kept(self):
        need()
        info = U.install_info(self.install(copy=False, scope="project"))
        self.assertEqual((info["scope"], info["project"]), ("project", self.work))


class Fetch(Layout):
    SPEC = {"repo": "udawon/claude-issue-tracker", "ref": "HEAD", "path": "plugins/issue-tracker"}

    def gh_ok(self, version):
        def run(argv, **kw):
            self.calls.append(argv)
            out = {"data": {"repository": {"m": {"text": json.dumps({"version": version})}, "c": {"text": NOTES}}}}
            return subprocess.CompletedProcess(argv, 0, json.dumps(out), "")
        return run

    def setUp(self):
        super().setUp()
        self.calls = []

    def test_the_public_address_comes_first_and_needs_no_login(self):
        need()
        urls = []

        def raw(url):
            urls.append(url)
            return json.dumps({"version": "0.5.0"}) if url.endswith("plugin.json") else NOTES
        ver, notes = U.fetch(self.SPEC, {"PATH": ""}, raw=raw, run=self.gh_ok("9.9.9"))
        self.assertEqual(ver, "0.5.0")
        self.assertEqual(self.calls, [])                                                  # gh 는 안 부름
        self.assertEqual(urls[0], "https://raw.githubusercontent.com/udawon/claude-issue-tracker/HEAD/"
                                  "plugins/issue-tracker/.claude-plugin/plugin.json")
        self.assertTrue(urls[1].endswith("/plugins/issue-tracker/CHANGELOG.md"))

    def test_a_private_repository_falls_back_to_gh(self):
        need()
        ver, notes = U.fetch(self.SPEC, {"PATH": os.environ.get("PATH", "")}, raw=lambda url: None, run=self.gh_ok("0.5.0"))
        self.assertEqual(ver, "0.5.0")
        self.assertIn("## 0.5.0", notes)
        argv = self.calls[0]
        self.assertEqual(argv[1:3], ["api", "graphql"])
        self.assertIn("a=HEAD:plugins/issue-tracker/.claude-plugin/plugin.json", argv)

    def test_no_login_no_gh_and_no_network_are_quiet_reasons(self):
        need()

        def gh_login(argv, **kw):
            return subprocess.CompletedProcess(argv, 4, "", "To get started with GitHub CLI, please run:  gh auth login")
        with self.assertRaises(U.Unreachable) as e:
            U.fetch(self.SPEC, {"PATH": os.environ.get("PATH", "")}, raw=lambda url: None, run=gh_login)
        self.assertEqual(e.exception.why, "login")
        real = U.find_gh
        U.find_gh = lambda env: None
        try:
            with self.assertRaises(U.Unreachable) as e:
                U.fetch(self.SPEC, {"PATH": ""}, raw=lambda url: None)
            self.assertEqual(e.exception.why, "private")
            def offline(url):
                raise U.Unreachable("net")
            with self.assertRaises(U.Unreachable) as e:
                U.fetch(self.SPEC, {"PATH": ""}, raw=offline)
            self.assertEqual(e.exception.why, "net")
        finally:
            U.find_gh = real

    def test_a_manifest_without_a_version_is_not_a_release(self):
        need()
        with self.assertRaises(U.Unreachable) as e:
            U.fetch(self.SPEC, {}, raw=lambda url: json.dumps({"name": NAME}) if url.endswith("plugin.json") else "",
                    run=self.gh_ok("9.9.9"))
        self.assertEqual(e.exception.why, "noversion")
        self.assertEqual(self.calls, [])                       # 공개 주소에서 받았으면 gh 로 넘어가지 않는다(시험 중 진짜 gh 가 불렸던 결함)

    def test_changes_that_fail_to_load_only_drop_their_lines(self):
        need()
        def raw(url):
            if url.endswith("plugin.json"):
                return json.dumps({"version": "0.5.0"})
            raise U.Unreachable("net")
        self.assertEqual(U.fetch(self.SPEC, {}, raw=raw, run=self.gh_ok("9.9.9")), ("0.5.0", ""))

    def test_no_background_check_when_the_place_to_read_is_unknown(self):
        need()
        root = self.install(copy=False, source={"source": "git", "url": "https://gitlab.example/t/tracker.git"})
        self.assertFalse(U.spawn_check(self.data(), root, {"PATH": ""}))
        self.assertFalse(os.path.exists(os.path.join(self.data(), U.LOCK)))

    def test_a_failed_check_keeps_what_was_known_and_records_why(self):
        need()
        root = self.install(copy=False)
        self.seed("0.5.0", checked=1)
        real = U.find_gh
        U.find_gh = lambda env: None
        try:
            st = U.check(self.data(), root, {"PATH": ""}, raw=lambda url: None)
        finally:
            U.find_gh = real
        self.assertEqual((st["why"], st["remote"]["version"]), ("private", "0.5.0"))
        self.assertGreater(st["checked"], 1)


class Offer(unittest.TestCase):
    TODAY = dt.date(2026, 12, 2)

    def st(self, **kw):
        need()
        d = {"v": 1, "remote": {"version": "0.5.0", "sections": U.parse_notes(NOTES)}}
        d.update(kw)
        return d

    def test_only_a_newer_release_is_offered(self):
        o = U.offer(self.st(), "0.4.0", self.TODAY)
        self.assertEqual((o["version"], o["own"]), ("0.5.0", "0.4.0"))
        self.assertEqual(o["notes"], ["새 판 알림 첫 줄", "둘째 줄", "셋째 줄"])
        self.assertIsNone(U.offer(self.st(), "0.5.0", self.TODAY))
        self.assertIsNone(U.offer(self.st(), "0.6.0", self.TODAY))
        self.assertIsNone(U.offer(self.st(), None, self.TODAY))
        self.assertIsNone(U.offer({"v": 1}, "0.4.0", self.TODAY))

    def test_no_holds_that_release_only_and_later_holds_until_the_next_day(self):
        self.assertIsNone(U.offer(self.st(declined="0.5.0"), "0.4.0", self.TODAY))
        self.assertIsNotNone(U.offer(self.st(declined="0.5.0", remote={"version": "0.6.0", "sections": []}), "0.4.0", self.TODAY))
        self.assertIsNone(U.offer(self.st(later="2026-12-03"), "0.4.0", self.TODAY))
        self.assertIsNotNone(U.offer(self.st(later="2026-12-03"), "0.4.0", dt.date(2026, 12, 3)))

    def test_the_question_is_the_wording_won_asked_for(self):
        q = U.question(U.offer(self.st(), "0.4.0", self.TODAY))
        self.assertIn("이슈 추적기 " + CARD, q)
        self.assertIn(ASK, q)
        self.assertIn("· 새 판 알림 첫 줄", q)
        self.assertNotIn("커밋", q)


class Reply(unittest.TestCase):
    def test_short_answers(self):
        need()
        for said in ("예", "네", "넵!", "응", "ㅇㅇ", "좋아요", "yes", "업데이트", "업데이트해줘", "업데이트 해 주세요", "응 업데이트해줘",
                     "네, 설치해 주세요", "지금 해줘", "받을게요", "진행해줘", "네 ㅎㅎ"):
            self.assertEqual(U.reply(said), "yes", said)
        for said in ("아니오", "아니요", "아뇨", "no", "안 해", "안 받을래", "업데이트 안 할게", "괜찮아요", "됐어"):
            self.assertEqual(U.reply(said), "no", said)
        for said in ("나중에", "나중에요", "나중에 할게요", "다음에", "내일", "아니 나중에", "이따가"):
            self.assertEqual(U.reply(said), "later", said)

    def test_work_requests_and_questions_are_not_answers(self):
        need()
        for said in ("결제 화면부터 봐줘", "응 커밋해줘", "네 그럼 로그인 화면부터 봐줘", "1", "네?", "업데이트가 뭐야?",
                     "이 일 이슈로 만들어 줘", "", "   "):
            self.assertIsNone(U.reply(said), said)


class HookBase(Layout):
    """설치본 꼴의 훅·도구 서버를 실제로 부르는 도우미(시험 없음)."""

    def setUp(self):
        super().setUp()
        self.root = self.install()

    def env(self, **kw):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER", "TERM_PROGRAM", "VSCODE"))}
        env.update({"CLAUDE_CONFIG_DIR": self.cfg, "CLAUDE_PLUGIN_ROOT": self.root, "CLAUDE_PLUGIN_DATA": self.data(),
                    "CLAUDE_PROJECT_DIR": self.work, "ISSUE_TRACKER_NOW": NOW, "ISSUE_TRACKER_WINDOW": "0",
                    "CLAUDE_CODE_ENTRYPOINT": "cli", "HOME": self.home, U.FEED_ENV if U else "X": self.feed})
        env.update(kw)
        return {k: v for k, v in env.items() if v is not None}

    def hook(self, event, payload, cwd=None, **kw):
        p = {"hook_event_name": event, "cwd": cwd or self.work, "session_id": "s1"}
        p.update(payload)
        r = subprocess.run([PY, os.path.join(self.root, "hooks", "hook.py"), event], input=json.dumps(p, ensure_ascii=False),
                           capture_output=True, text=True, env=self.env(**kw), cwd=cwd or self.work, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else {}

    def start(self, sid="s1", source="startup", cwd=None, **kw):
        o = self.hook("SessionStart", {"session_id": sid, "source": source}, cwd=cwd, **kw)
        return o.get("systemMessage") or "", ((o.get("hookSpecificOutput") or {}).get("additionalContext") or "")

    def say(self, prompt, sid="s1", cwd=None, **kw):
        o = self.hook("UserPromptSubmit", {"session_id": sid, "prompt": prompt}, cwd=cwd, **kw)
        return (o.get("hookSpecificOutput") or {}).get("additionalContext") or ""

    def fresh_seed(self):
        self.seed(bump(self.own))


class CardFlow(HookBase):
    def test_a_new_terminal_session_shows_the_card_once_a_day(self):
        self.fresh_seed()
        msg, ctx = self.start()
        self.assertIn(CARD, msg)
        self.assertIn(ASK, msg)
        self.assertIn("지금 %s → 새 판 %s" % (self.own, bump(self.own)), msg)
        self.assertIn("바로 다음 말", msg)
        self.assertIn("plugin_update", ctx)
        self.assertIn("대신 고르", ctx)
        self.assertEqual(self.state()["pending"]["session"], "s1")
        self.assertEqual(self.start(sid="s2")[0].count(CARD), 0)                          # 같은 날 다른 새 세션: 안 물음
        self.assertIn(CARD, self.start(sid="s3", ISSUE_TRACKER_NOW=NEXT)[0])               # 다음 날: 다시

    def test_yes_hands_the_install_to_the_tool_and_keeps_no_prompt(self):
        self.fresh_seed()
        self.start()
        ctx = self.say("네, 업데이트해 주세요")
        self.assertIn('plugin_update 도구를 choice="yes"', ctx)
        self.assertIsNone(self.state().get("pending"))
        self.assertNotIn("업데이트해 주세요", F.read(os.path.join(self.data(), "update.json")))
        self.assertEqual(self.say("예"), "")                                              # 답은 한 번만

    def test_no_holds_that_release_and_a_newer_one_is_asked_again(self):
        self.fresh_seed()
        self.start()
        ctx = self.say("아니오")
        self.assertIn("다시 묻지 않습니다", ctx)
        self.assertEqual(self.state()["declined"], bump(self.own))
        self.assertNotIn(CARD, self.start(sid="s2", ISSUE_TRACKER_NOW=NEXT)[0])
        self.seed(bump(self.own, 2), declined=bump(self.own))
        self.assertIn(CARD, self.start(sid="s3", ISSUE_TRACKER_NOW=NEXT)[0])

    def test_later_or_a_work_request_asks_again_the_next_day(self):
        self.fresh_seed()
        self.start()
        self.assertIn("내일", self.say("나중에"))
        self.assertNotIn(CARD, self.start(sid="s2")[0])
        self.assertIn(CARD, self.start(sid="s3", ISSUE_TRACKER_NOW=NEXT)[0])
        note = self.say("결제 화면부터 봐줘", sid="s3", ISSUE_TRACKER_NOW=NEXT)
        self.assertIn("답으로 받지 않았습니다", note)
        self.assertEqual(self.say("예", sid="s3", ISSUE_TRACKER_NOW=NEXT), "")             # 접힌 뒤의 「예」는 안 받음
        self.assertNotIn(CARD, self.start(sid="s4", ISSUE_TRACKER_NOW=NEXT)[0])

    def test_only_fresh_human_sessions_get_the_card(self):
        self.fresh_seed()
        for source in ("resume", "fork", "clear", "compact"):
            self.assertNotIn(CARD, self.start(source=source)[0], source)
        self.assertNotIn(CARD, self.start(CLAUDE_CODE_ENTRYPOINT="sdk-cli")[0])            # 헤드리스
        o = self.hook("SessionStart", {"source": "startup", "agent_type": "builder"})       # 담당 세션
        self.assertNotIn(CARD, json.dumps(o, ensure_ascii=False))
        self.assertNotIn(CARD, self.start(ISSUE_TRACKER_UPDATE_CHECK="0")[0])               # 끄는 값
        self.assertIsNone(self.state().get("pending"))
        self.assertIn(CARD, self.start()[0])

    def test_resuming_the_card_session_closes_its_answer(self):
        self.fresh_seed()
        self.start(sid="s1")
        self.start(sid="s1", source="resume")
        self.assertEqual(self.say("예", sid="s1"), "")

    def test_a_pm_folder_stays_quiet(self):
        self.fresh_seed()
        pm = F.pmcc_folder(os.path.join(self.tmp, "pm"))
        msg, ctx = self.start(cwd=pm, CLAUDE_PROJECT_DIR=pm)
        self.assertNotIn(CARD, msg + ctx)
        self.assertIsNone(self.state().get("pending"))

    def test_the_folder_card_wins_and_the_update_waits_for_the_next_session(self):
        self.fresh_seed()
        td = os.path.join(self.tmp, "todo-app")
        F.todo_file(td)
        msg, ctx = self.start(cwd=td, CLAUDE_PROJECT_DIR=td)
        self.assertIn("찾았습니다", msg)                                                    # 연결 카드
        self.assertNotIn(CARD, msg + ctx)
        self.assertIsNone(self.state().get("later"))                                       # 하루 한 번을 쓰지 않았다
        self.assertIn(CARD, self.start(sid="s2")[0])

    def test_the_desktop_app_asks_through_claude_and_the_hook_takes_no_answer(self):
        self.fresh_seed()
        msg, ctx = self.start(CLAUDE_CODE_ENTRYPOINT="claude-desktop")
        self.assertNotIn(CARD, msg)
        self.assertIn("[붙일 질문]", ctx)
        self.assertIn(CARD, ctx)
        self.assertIn('choice="yes"', ctx)
        self.assertIn('choice="no"', ctx)
        self.assertIn('choice="later"', ctx)
        self.assertEqual(self.say("예", CLAUDE_CODE_ENTRYPOINT="claude-desktop"), "")
        self.assertEqual(self.state()["pending"]["via"], "tool")

    def test_a_terminal_inside_an_ide_is_a_terminal(self):
        """2026-12-02 실측: Cursor 안 터미널의 claude 는 CLAUDE_CODE_ENTRYPOINT=cli · TERM_PROGRAM=vscode."""
        self.fresh_seed()
        msg, _ = self.start(TERM_PROGRAM="vscode", TERM_PROGRAM_VERSION="3.18.25", VSCODE_INJECTION="1")
        self.assertIn(CARD, msg)

    def test_a_copy_that_is_not_a_marketplace_install_is_never_asked(self):
        need()
        U.save(os.path.join(self.tmp, "d2"), {"v": 1, "checked": time.time(), "remote": {"version": "99.0.0", "sections": []}})
        env = self.env(CLAUDE_PLUGIN_ROOT=PLUGIN, CLAUDE_PLUGIN_DATA=os.path.join(self.tmp, "d2"))
        env.pop(U.FEED_ENV, None)
        r = subprocess.run([PY, os.path.join(PLUGIN, "hooks", "hook.py"), "SessionStart"], capture_output=True, text=True,
                           input=json.dumps({"session_id": "s1", "cwd": self.work, "source": "startup"}), env=env, timeout=30)
        self.assertNotIn(CARD, r.stdout)

    def test_a_stale_check_runs_in_the_background_without_making_the_session_wait(self):
        need()
        self.publish(bump(self.own))
        t = time.time()
        msg, _ = self.start()
        self.assertLess(time.time() - t, 8)
        self.assertNotIn(CARD, msg)                                                         # 이번 세션은 기다리지 않는다
        for _ in range(100):
            if os.path.exists(os.path.join(self.data(), "update.json")) and \
                    (self.state().get("remote") or {}).get("version") == bump(self.own) and \
                    not os.path.exists(os.path.join(self.data(), U.LOCK)):
                break
            time.sleep(0.1)
        self.assertEqual(self.state()["remote"]["version"], bump(self.own))
        self.assertFalse(os.path.exists(os.path.join(self.data(), U.LOCK)))
        self.assertIn(CARD, self.start(sid="s2")[0])                                       # 다음 새 세션에 카드

    def test_the_card_comes_after_the_forgotten_notice(self):
        self.fresh_seed()
        os.makedirs(self.data(), exist_ok=True)
        db = {"v": 1, "seq": 1, "roots": 1, "welcomed": "2026-10-01T00:00:00+00:00", "issues": {
            "1": {"n": 1, "code": "A", "title": "오래된 일", "st": "진행", "t0": "2026-10-01T01:00:00+00:00",
                  "t1": "2026-10-01T01:00:00+00:00", "pa": None, "proj": "분기보고서"}}}
        F.write(os.path.join(self.data(), "issues.json"), json.dumps(db, ensure_ascii=False))
        lines = self.start()[0].split("\n")
        self.assertTrue(lines[0].startswith("이슈 추적기: 잊혀진"), lines)
        self.assertTrue(any(CARD in l for l in lines[1:]))


FAKE_CLAUDE = r'''import json, os, sys
log = os.environ["FAKE_LOG"]
with open(log, "a", encoding="utf-8") as fh:
    fh.write(json.dumps({"argv": sys.argv[1:], "noauto": os.environ.get("DISABLE_AUTOUPDATER"),
                         "cwd": os.getcwd()}) + "\n")
mode = os.environ.get("FAKE_MODE", "updated")
if sys.argv[1:3] == ["plugin", "marketplace"]:
    if mode == "mkfail":
        print("x"); print(json.dumps({"command": "marketplace-update", "outcome": "failed", "message": "Failed to clone"}))
        sys.exit(1)
    print(json.dumps({"command": "marketplace-update", "outcome": "ok", "message": "ok"}))
    sys.exit(0)
if sys.argv[1:3] == ["plugin", "update"]:
    if mode == "same":
        print(json.dumps({"command": "update", "outcome": "ok", "updateOutcome": "up_to_date", "oldVersion": "0.4.0",
                          "newVersion": os.environ["FAKE_OLD"]}))
    else:
        print(json.dumps({"command": "update", "outcome": "ok", "updateOutcome": "updated", "oldVersion": os.environ["FAKE_OLD"],
                          "newVersion": os.environ["FAKE_NEW"]}))
    sys.exit(0)
sys.exit(2)
'''


class ToolFlow(HookBase):
    def setUp(self):
        super().setUp()
        self.log = os.path.join(self.tmp, "claude.log")
        py = os.path.join(self.tmp, "fake_claude.py")
        F.write(py, FAKE_CLAUDE)
        self.claude = os.path.join(self.tmp, "claude")
        F.write(self.claude, "#!/bin/sh\nexec %s %s \"$@\"\n" % (PY, py))
        os.chmod(self.claude, 0o755)

    def call(self, args, mode="updated", **kw):
        env = self.env(CLAUDE_CODE_EXECPATH=self.claude, FAKE_LOG=self.log, FAKE_MODE=mode, FAKE_OLD=self.own,
                       FAKE_NEW=bump(self.own), **kw)
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "plugin_update", "arguments": args}}]
        p = subprocess.run([PY, os.path.join(self.root, "mcp", "server.py")], capture_output=True, text=True, env=env,
                           input="\n".join(json.dumps(m) for m in msgs) + "\n", cwd=self.work, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        res = json.loads(p.stdout.splitlines()[-1])["result"]
        return res["content"][0]["text"], bool(res.get("isError"))

    def runs(self):
        try:
            return [json.loads(l) for l in F.read(self.log).splitlines() if l.strip()]
        except OSError:
            return []

    def test_the_tool_is_listed(self):
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}]
        p = subprocess.run([PY, os.path.join(self.root, "mcp", "server.py")], capture_output=True, text=True, env=self.env(),
                           input=json.dumps(msgs[0]) + "\n", cwd=self.work, timeout=30)
        names = [t["name"] for t in json.loads(p.stdout.splitlines()[-1])["result"]["tools"]]
        self.assertIn("plugin_update", names)

    def test_yes_refreshes_the_catalog_then_updates_with_the_running_claude(self):
        self.fresh_seed()
        self.start()
        text, err = self.call({"choice": "yes"})
        self.assertFalse(err, text)
        self.assertIn("새 판 %s 로 바꿨습니다" % bump(self.own), text)
        self.assertIn("/reload-plugins", text)
        runs = self.runs()
        self.assertEqual([r["argv"] for r in runs], [
            ["plugin", "marketplace", "update", MKT, "--json"],
            ["plugin", "update", "%s@%s" % (NAME, MKT), "--scope", "user", "--json"]])
        self.assertEqual({r["noauto"] for r in runs}, {"1"})                               # Claude Code 자체는 안 건드림
        self.assertIsNone(self.state().get("pending"))

    def test_the_desktop_app_is_told_to_open_a_new_conversation_only(self):
        self.fresh_seed()
        text, err = self.call({"choice": "yes"}, CLAUDE_CODE_ENTRYPOINT="claude-desktop")
        self.assertFalse(err, text)
        self.assertIn("새 대화", text)
        self.assertNotIn("/reload-plugins", text)

    def test_a_failed_install_tells_the_manual_commands_and_asks_again_tomorrow(self):
        self.fresh_seed()
        text, err = self.call({"choice": "yes"}, mode="mkfail")
        self.assertTrue(err)
        self.assertIn("claude plugin marketplace update %s" % MKT, text)
        self.assertIn("claude plugin update %s@%s" % (NAME, MKT), text)
        self.assertEqual(len(self.runs()), 1)                                              # 장터가 안 되면 설치로 안 넘어감
        self.assertEqual(self.state()["later"], (local(NOW) + dt.timedelta(days=1)).isoformat())

    def test_already_latest_is_said_plainly(self):
        self.fresh_seed()
        text, err = self.call({"choice": "yes"}, mode="same")
        self.assertFalse(err, text)
        self.assertIn("이미 가장 새 판", text)

    def test_no_and_later_through_the_tool(self):
        self.fresh_seed()
        self.assertIn("다시 묻지 않습니다", self.call({"choice": "no"})[0])
        self.assertEqual(self.state()["declined"], bump(self.own))
        self.fresh_seed()
        self.assertIn("내일", self.call({"choice": "later"})[0])
        self.assertEqual(self.runs(), [])

    def test_an_empty_choice_checks_now_and_returns_the_question(self):
        self.publish(bump(self.own))
        text, err = self.call({})
        self.assertFalse(err, text)
        self.assertIn(ASK, text)
        self.assertIn("새 판 알림 첫 줄" if bump(self.own) == "0.5.0" else CARD, text)
        self.assertEqual(self.runs(), [])                                                  # 확인만 · 설치 안 함

    def test_the_tool_is_allowed_without_a_prompt_but_not_in_a_pm_folder(self):
        data = os.path.join(self.tmp, "d3")
        p = entry_hook("PreToolUse", {"session_id": "s1", "tool_name": TOOL, "tool_input": {}}, data)
        d = json.loads(p.stdout)["hookSpecificOutput"]
        self.assertEqual(d["permissionDecision"], "allow")
        self.assertIn("새 판", d["permissionDecisionReason"])
        pm = F.pmcc_folder(os.path.join(self.tmp, "pm2"))
        p = entry_hook("PreToolUse", {"session_id": "s1", "tool_name": TOOL, "tool_input": {}, "cwd": pm}, data,
                       CLAUDE_PROJECT_DIR=pm)
        self.assertEqual(p.stdout.strip(), "")                                             # PM 폴더: 평소 승인 창


class Rules(unittest.TestCase):
    def src(self):
        need()
        return F.read(os.path.join(PLUGIN, "lib", "update_check.py"))

    def test_network_modules_live_only_in_the_update_check(self):
        hits = []
        for root, _, files in os.walk(PLUGIN):
            for f in files:
                if f.endswith(".py") and f != "update_check.py" and "checks" not in root:
                    s = F.read(os.path.join(root, f))
                    hits += [f for b in ("urllib", "http.client", "socket") if "import " + b in s]
        self.assertEqual(hits, [])

    def test_nothing_that_would_stop_windows(self):
        s = self.src()
        for bad in ("/bin/sh", "osascript", "launchctl", "\"python3\"", "'python3'", "\"ps\"", "shell=True", "os.setsid"):
            self.assertNotIn(bad, s, bad)
        self.assertIn("sys.executable", s)
        self.assertIn("DETACHED_PROCESS", s)

    def test_the_app_entries_match_the_core(self):
        need()
        self.assertEqual(tuple(U.ASK_VIA_CLAUDE), tuple(ic.DESKTOP_ENTRIES))
        import onboard
        self.assertEqual(set(U.HEADLESS), set(onboard.HEADLESS))

    def test_a_release_carries_a_version_and_people_written_changes(self):
        v = own()
        self.assertIsNotNone(U.parse_version(v) if U else None, "plugin.json 에 version 이 있어야 새 판을 가릅니다")
        secs = U.parse_notes(F.read(os.path.join(PLUGIN, "CHANGELOG.md")))
        self.assertEqual(secs[0][0], v, "plugin.json 의 판을 올리면 CHANGELOG.md 맨 위에 그 판 절을 적습니다")
        self.assertTrue(1 <= len(secs[0][1]) <= 3, secs[0])

    def test_the_update_command_is_user_only_and_uses_the_tool(self):
        s = F.read(os.path.join(PLUGIN, "commands", "update.md"))
        head = s.split("---", 2)[1]
        self.assertIn("disable-model-invocation: true", head)
        self.assertNotIn("allowed-tools", head)
        self.assertNotIn("Bash", s)
        self.assertIn(TOOL, s)


if __name__ == "__main__":
    unittest.main()
