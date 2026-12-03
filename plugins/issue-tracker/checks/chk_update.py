"""새 판 알림 시험(2026-12-02 · 범용 이슈 추적기).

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
  Cadence     확인은 그 사람 달력으로 하루 한 번 · 대화를 연 뒤 확인이 끝나 새 판을 알게 되면 그 대화의 다음 말에 묻는다
              (하루 한 번만 여는 사람도 내보낸 다음 날 첫 대화에서 물음 · 반증 2026-12-02 ① 의 12/7 → 12/10 을 막는다)
  OffSwitch   ISSUE_TRACKER_UPDATE_CHECK=0 이면 세션 시작·/issue-tracker:update·도구 직접 호출 모두 새 판용 네트워크 0
  Consent     plugin_update 「예」(설치)는 카드에 「예」라고 답한 기록이 있는 그 대화에서만 승인 창 없이 · 없으면 평소 승인 창 ·
              카드가 뜬 뒤 끄는 값을 넣으면 답을 받지도 적지도 않음(터미널·앱)
  Limits      공개 주소·gh 읽기는 총 시간 상한 안에서 끝난다(1바이트씩 내보내는 서버 · 답 없는 gh) · 요청에 폴더 경로·사용자 자료 없음
"""
import datetime as dt
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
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

    def install(self, version=None, source=None, entry_source="./plugins/issue-tracker", scope="user", copy=True, mkt=MKT):
        version = version or self.own
        root = os.path.join(self.cfg, "plugins", "cache", mkt, NAME, version)
        if copy:
            shutil.copytree(PLUGIN, root, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            os.makedirs(root)
        loc = os.path.join(self.cfg, "plugins", "marketplaces", mkt)
        F.write(os.path.join(loc, ".claude-plugin", "marketplace.json"), json.dumps(
            {"name": mkt, "owner": {"name": "t"}, "metadata": {"pluginRoot": "./plugins"},
             "plugins": [{"name": NAME, "source": entry_source}]}))
        F.write(os.path.join(self.cfg, "plugins", "known_marketplaces.json"), json.dumps(
            {mkt: {"source": source or {"source": "git", "url": "https://github.com/udawon/claude-issue-tracker.git"},
                   "installLocation": loc, "lastUpdated": "2026-12-01T00:00:00Z"}}))
        rec = {"scope": scope, "installPath": root, "version": version}
        if scope != "user":
            rec["projectPath"] = self.work
        F.write(os.path.join(self.cfg, "plugins", "installed_plugins.json"), json.dumps(
            {"version": 2, "plugins": {"%s@%s" % (NAME, mkt): [rec]}}))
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

        def raw(url, *a):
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
        ver, notes = U.fetch(self.SPEC, {"PATH": os.environ.get("PATH", "")}, raw=lambda url, *a: None, run=self.gh_ok("0.5.0"))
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
            U.fetch(self.SPEC, {"PATH": os.environ.get("PATH", "")}, raw=lambda url, *a: None, run=gh_login)
        self.assertEqual(e.exception.why, "login")
        real = U.find_gh
        U.find_gh = lambda env: None
        try:
            with self.assertRaises(U.Unreachable) as e:
                U.fetch(self.SPEC, {"PATH": ""}, raw=lambda url, *a: None)
            self.assertEqual(e.exception.why, "private")
            def offline(url, *a):
                raise U.Unreachable("net")
            with self.assertRaises(U.Unreachable) as e:
                U.fetch(self.SPEC, {"PATH": ""}, raw=offline)
            self.assertEqual(e.exception.why, "net")
        finally:
            U.find_gh = real

    def test_a_manifest_without_a_version_is_not_a_release(self):
        need()
        with self.assertRaises(U.Unreachable) as e:
            U.fetch(self.SPEC, {}, raw=lambda url, *a: json.dumps({"name": NAME}) if url.endswith("plugin.json") else "",
                    run=self.gh_ok("9.9.9"))
        self.assertEqual(e.exception.why, "noversion")
        self.assertEqual(self.calls, [])                       # 공개 주소에서 받았으면 gh 로 넘어가지 않는다(시험 중 진짜 gh 가 불렸던 결함)

    def test_changes_that_fail_to_load_only_drop_their_lines(self):
        need()
        def raw(url, *a):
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
            st = U.check(self.data(), root, {"PATH": ""}, raw=lambda url, *a: None)
        finally:
            U.find_gh = real
        self.assertEqual((st["why"], st["remote"]["version"]), ("private", "0.5.0"))
        self.assertGreater(st["checked"], 1)


    def test_a_check_keeps_what_the_hook_wrote_while_it_was_reading(self):
        """뒤 확인이 받는 동안 훅이 적은 것(늦은 알림 자리)을 받은 뒤 덮지 않는다 — 처음 읽은 기록으로 저장하면 늦은 알림이 사라진다."""
        need()
        root = self.install(copy=False)
        self.seed(self.own)

        def raw(url, *a):
            st = U.load(self.data())
            st["watch"] = {"session": "s1", "via": "hook", "at": 1}
            U.save(self.data(), st)
            return json.dumps({"version": "0.9.0"}) if url.endswith("plugin.json") else ""
        st = U.check(self.data(), root, {"PATH": ""}, raw=raw)
        self.assertEqual((st["watch"]["session"], st["remote"]["version"]), ("s1", "0.9.0"))
        self.assertEqual(self.state()["watch"]["session"], "s1")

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
                    "CLAUDE_CODE_ENTRYPOINT": "cli", **F.home_env(self.home), U.FEED_ENV if U else "X": self.feed})
        env.update(kw)
        return {k: v for k, v in env.items() if v is not None}

    def hook(self, event, payload, cwd=None, **kw):
        p = {"hook_event_name": event, "cwd": cwd or self.work, "session_id": "s1"}
        p.update(payload)
        r = subprocess.run([PY, os.path.join(self.root, "hooks", "hook.py"), event], input=json.dumps(p, ensure_ascii=False),
                           capture_output=True, text=True, encoding="utf-8", env=self.env(**kw), cwd=cwd or self.work, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else {}

    def start(self, sid="s1", source="startup", cwd=None, **kw):
        o = self.hook("SessionStart", {"session_id": sid, "source": source}, cwd=cwd, **kw)
        return o.get("systemMessage") or "", ((o.get("hookSpecificOutput") or {}).get("additionalContext") or "")

    def say(self, prompt, sid="s1", cwd=None, **kw):
        """매 말 넣는 이 추적기 규칙 글(기본 자리 turn)은 빼고 돌려준다 — 이 파일은 새 판 카드·알림만 본다."""
        o = self.hook("UserPromptSubmit", {"session_id": sid, "prompt": prompt}, cwd=cwd, **kw)
        return F.drop_turn_rule((o.get("hookSpecificOutput") or {}).get("additionalContext") or "")

    def fresh_seed(self):
        self.seed(bump(self.own))

    def late_setup(self, **kw):
        """오늘 확인을 마쳤고 새 판 없음 → 새로 연 대화 s1(늦은 알림 자리) → 뒤에서 끝난 확인이 새 판을 적었다."""
        self.seed(self.own)
        self.start(**kw)
        st = self.state()
        st["remote"] = {"version": bump(self.own), "sections": U.parse_notes(NOTES)}
        U.save(self.data(), st)

    def pre(self, choice, sid="s1", **kw):
        """PreToolUse 에서 plugin_update 를 승인 창 없이 여나(allow) · None 이면 평소 승인 창."""
        inp = {} if choice is None else {"choice": choice}
        r = entry_hook("PreToolUse", {"session_id": sid, "tool_name": TOOL, "tool_input": inp, "cwd": self.work}, self.data(), **kw)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout) if r.stdout.strip() else {}
        return (o.get("hookSpecificOutput") or {}).get("permissionDecision")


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
        r = subprocess.run([PY, os.path.join(PLUGIN, "hooks", "hook.py"), "SessionStart"], capture_output=True, text=True, encoding="utf-8",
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
        o = self.hook("UserPromptSubmit", {"session_id": "s1", "prompt": "결제 화면부터 봐줘"})
        self.assertIn(CARD, o.get("systemMessage") or "")                                   # 그 대화의 다음 말에(반증 ①)
        self.assertNotIn(CARD, self.start(sid="s2")[0])                                    # 같은 날 다른 대화: 하루 한 번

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


    def test_a_release_found_after_the_session_opened_is_told_at_the_next_message(self):
        """반증 2026-12-02 ①: 확인은 뒤에서 돌아 세션 시작 카드에 못 맞춘다. 끝나면 그 대화의 다음 사람 말에 알린다.
        마지막 재검증 B-1: 묻는 카드였을 때는 그다음 말(Claude 의 다른 물음에 한 「네」)이 새 판 답으로 받혔다. 대화 한가운데에서는
        다음 말이 늘 Claude 의 답 뒤에 오므로 카드 답인지 가를 수 없다 → 묻지 않고 한 줄 알림(받는 길 = /issue-tracker:update)."""
        self.seed(self.own)                                                                 # 오늘 확인을 마쳤고 새 판 없음(확인 안 띄움)
        msg, _ = self.start()
        self.assertNotIn(CARD, msg)
        self.assertEqual(self.say("결제 화면부터 봐줘"), "")                                 # 아직 모름: 아무 말 없음
        st = self.state()
        st["remote"] = {"version": bump(self.own), "sections": U.parse_notes(NOTES)}          # 뒤에서 끝난 확인이 새 판을 적었다
        U.save(self.data(), st)
        o = self.hook("UserPromptSubmit", {"session_id": "s1", "prompt": "로그인 화면도 봐줘"})
        sm = o.get("systemMessage") or ""
        self.assertIn(CARD, sm)
        self.assertIn("지금 %s → 새 판 %s" % (self.own, bump(self.own)), sm)
        self.assertIn("/issue-tracker:update", sm)
        self.assertNotIn(ASK, sm)                                                           # 묻지 않는다
        ctx = o["hookSpecificOutput"]["additionalContext"]
        self.assertIn("시킨 일", ctx)
        self.assertIn("답을 받지 않", ctx)
        self.assertNotIn("그 밖의 일은 하지 마세요", ctx)
        self.assertNotIn("로그인 화면도 봐줘", F.read(os.path.join(self.data(), "update.json")))   # 프롬프트는 안 남김
        self.assertIsNone(self.state().get("pending"))                                     # 답 자리를 안 연다
        o3 = self.hook("UserPromptSubmit", {"session_id": "s1", "prompt": "안녕"})            # 한 번만(이 추적기 매 말 규칙 글뿐)
        self.assertNotIn("systemMessage", o3)
        self.assertEqual(F.drop_turn_rule((o3.get("hookSpecificOutput") or {}).get("additionalContext")), "")
        self.assertNotIn(CARD, self.start(sid="s2")[0])                                    # 같은 날 다른 대화: 하루 한 번
        self.assertIn(ASK, self.start(sid="s3", ISSUE_TRACKER_NOW=NEXT)[0])                 # 다음 날 첫 새 대화: 카드로 묻는다

    def test_short_answers_after_a_late_notice_stay_with_claude(self):
        """마지막 재검증 B-1 재현(b1.py 꼴): 알림 뒤 Claude 의 다른 물음에 한 짧은 말은 새 판 답이 아니다. 훅은 아무 글도 안 붙이고
        (그 턴의 원래 일이 그대로 진행) · 「예」 기록도 · 「아니오」 한 판도 · 답 자리도 안 생긴다."""
        for said in ("네", "응", "좋아", "진행해줘", "업데이트해줘", "아니", "괜찮아", "나중에"):
            shutil.rmtree(self.data(), ignore_errors=True)
            self.late_setup()
            o = self.hook("UserPromptSubmit", {"session_id": "s1", "prompt": "src 폴더 정리 계획 세워줘"})
            self.assertIn(CARD, o.get("systemMessage") or "", said)
            o2 = self.hook("UserPromptSubmit", {"session_id": "s1", "prompt": said})        # 이 추적기 매 말 규칙 글만(기본 자리 turn)
            self.assertNotIn("systemMessage", o2, said)
            self.assertEqual(F.drop_turn_rule((o2.get("hookSpecificOutput") or {}).get("additionalContext")), "", said)
            st = self.state()
            self.assertEqual((st.get("consent"), st.get("declined"), st.get("pending")), (None, None, None), said)
            self.assertIsNone(self.pre("yes"), said)                                        # 받으려면 평소 승인 창

    def test_a_late_release_is_told_through_claude_in_the_desktop_app(self):
        D = {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}
        self.late_setup(**D)
        o = self.hook("UserPromptSubmit", {"session_id": "s1", "prompt": "로그인 화면 봐줘"}, **D)
        self.assertIsNone(o.get("systemMessage"))                                           # 앱은 화면 글을 접으므로 Claude 가 전한다
        ctx = o["hookSpecificOutput"]["additionalContext"]
        self.assertIn("[붙일 알림]", ctx)
        self.assertIn(CARD, ctx)
        self.assertIn("/issue-tracker:update", ctx)
        self.assertNotIn(ASK, ctx)
        self.assertNotIn('choice="yes"', ctx)
        self.assertIsNone(self.state().get("pending"))
        self.assertEqual(self.say("네", **D), "")
        self.assertIsNone(self.pre("yes"))

    def test_a_late_notice_goes_only_to_the_conversation_opened_that_day(self):
        """마지막 재검증 B-5: 늦은 알림이 대화 번호를 안 봐도(아무 대화에나 떠도) 시험이 몰랐다."""
        self.late_setup()
        o = self.hook("UserPromptSubmit", {"session_id": "old", "prompt": "로그인 화면 봐줘"})     # 어제 열어 둔 다른 대화
        self.assertNotIn(CARD, json.dumps(o, ensure_ascii=False))
        o = self.hook("UserPromptSubmit", {"session_id": "s1", "prompt": "로그인 화면 봐줘"})
        self.assertIn(CARD, o.get("systemMessage") or "")                                   # 오늘 연 대화의 자리는 남아 있었다

    def test_a_late_notice_does_not_land_in_a_conversation_left_open_for_days(self):
        """마지막 재검증 B-1: 월요일에 연 대화를 두고 수요일에 다른 곳(PM 폴더 등)의 확인이 새 판을 찾으면 월요일 대화의 다음 말
        (49시간 뒤)에 떴다. 늦은 알림은 그 대화를 연 날에만."""
        self.late_setup()
        o = self.hook("UserPromptSubmit", {"session_id": "s1", "prompt": "아까 그 함수 이름 바꿔줘"}, ISSUE_TRACKER_NOW=NEXT)
        self.assertNotIn(CARD, json.dumps(o, ensure_ascii=False))
        self.assertIn(ASK, self.start(sid="s2", ISSUE_TRACKER_NOW=NEXT)[0])                 # 그날 첫 새 대화가 묻는다

    def test_no_late_notice_after_the_conversation_is_resumed_forked_cleared_or_compacted(self):
        """마지막 재검증 B-5(이어 열어도 자리를 남기면 시험이 몰랐다) · B-3(요약 뒤 같은 대화에 떴다): 늦은 알림은 그날 새로 연
        대화의 처음 몇 마디 몫이다. 이어 열기·갈래·/clear·요약으로 다시 시작한 세션에는 연결 카드·시작 카드처럼 안 띄운다."""
        for source in ("resume", "fork", "clear", "compact"):
            shutil.rmtree(self.data(), ignore_errors=True)
            self.seed(self.own)
            self.start()
            self.start(source=source)
            st = self.state()
            st["remote"] = {"version": bump(self.own), "sections": []}
            U.save(self.data(), st)
            o = self.hook("UserPromptSubmit", {"session_id": "s1", "prompt": "로그인 화면 봐줘"})
            self.assertNotIn(CARD, json.dumps(o, ensure_ascii=False), source)
            self.assertIsNone(self.state().get("watch"), source)

    def test_messages_people_did_not_type_do_not_get_the_late_notice(self):
        """마지막 재검증 B-5: 완료 알림 같은 기계 글에도 늦은 알림이 떠도 시험이 몰랐다."""
        self.late_setup()
        for prompt in ("<task-notification>\n<task-id>x</task-id></task-notification>",
                       "<local-command-stdout>ok</local-command-stdout>"):
            o = self.hook("UserPromptSubmit", {"session_id": "s1", "prompt": prompt})
            self.assertNotIn(CARD, json.dumps(o, ensure_ascii=False), prompt)
        o = self.hook("UserPromptSubmit", {"session_id": "s1", "prompt": "로그인 화면 봐줘"})
        self.assertIn(CARD, o.get("systemMessage") or "")                                   # 사람 말에는 뜬다(자리를 안 써 버렸다)

    def test_no_late_notice_where_the_start_card_would_not_show(self):
        self.seed(self.own)
        pm = F.pmcc_folder(os.path.join(self.tmp, "pm"))
        self.start(sid="p1", cwd=pm, CLAUDE_PROJECT_DIR=pm)                                 # PM 폴더
        self.start(sid="h1", CLAUDE_CODE_ENTRYPOINT="sdk-cli")                              # 헤드리스
        self.start(sid="r1", source="resume")                                               # 이어 열기
        self.start(sid="o1", ISSUE_TRACKER_UPDATE_CHECK="0")                                # 끄는 값
        st = self.state()
        st["remote"] = {"version": bump(self.own), "sections": []}
        U.save(self.data(), st)
        for sid, kw in (("p1", {"cwd": pm, "CLAUDE_PROJECT_DIR": pm}), ("h1", {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}),
                        ("r1", {}), ("o1", {"ISSUE_TRACKER_UPDATE_CHECK": "0"})):
            o = self.hook("UserPromptSubmit", {"session_id": sid, "prompt": "로그인 화면 봐줘"}, **kw)
            self.assertNotIn(CARD, json.dumps(o, ensure_ascii=False), sid)
        self.assertIsNone(self.state().get("pending"))

    def test_background_checks_start_only_for_fresh_human_sessions(self):
        """반증 ③ 살아남은 변이: 담당·헤드리스·끄는 값에서 확인을 띄워도 시험이 몰랐다. 기록 폴더를 갈라 실제로 떴는지 본다."""
        need()
        self.publish(bump(self.own))
        cases = (("agent", {"agent_type": "builder"}, {}), ("headless", {}, {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}),
                 ("off", {}, {"ISSUE_TRACKER_UPDATE_CHECK": "0"}), ("resume", {"source": "resume"}, {}),
                 ("human", {}, {}))
        dirs = {}
        for name, payload, kw in cases:
            dirs[name] = os.path.join(self.tmp, "d-" + name)
            self.hook("SessionStart", dict({"session_id": "s-" + name, "source": "startup"}, **payload),
                      CLAUDE_PLUGIN_DATA=dirs[name], **kw)

        def checked(d):
            try:
                with open(os.path.join(d, U.STATE), encoding="utf-8") as fh:
                    return "checked" in json.load(fh)
            except (OSError, ValueError):
                return False
        for _ in range(100):                                                                # 사람이 연 대화는 실제로 확인이 돈다(대조군)
            if checked(dirs["human"]) and not os.path.exists(os.path.join(dirs["human"], U.LOCK)):
                break
            time.sleep(0.1)
        self.assertTrue(checked(dirs["human"]))
        time.sleep(0.5)
        for name in ("agent", "headless", "off", "resume"):
            self.assertFalse(checked(dirs[name]) or os.path.exists(os.path.join(dirs[name], U.LOCK)), name)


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
        p = subprocess.run([PY, os.path.join(self.root, "mcp", "server.py")], capture_output=True, text=True, encoding="utf-8", env=env,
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
        p = subprocess.run([PY, os.path.join(self.root, "mcp", "server.py")], capture_output=True, text=True, encoding="utf-8", env=self.env(),
                           input=json.dumps(msgs[0]) + "\n", cwd=self.work, timeout=30)
        names = [t["name"] for t in json.loads(p.stdout.splitlines()[-1])["result"]["tools"]]
        self.assertIn("plugin_update", names)

    @F.posix_only("가짜 claude 가 #!/bin/sh 대본이다(윈도우는 확장자 없는 대본을 못 띄움)")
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

    @F.posix_only("가짜 claude 가 #!/bin/sh 대본이다(윈도우는 확장자 없는 대본을 못 띄움)")
    def test_the_desktop_app_is_told_to_open_a_new_conversation_only(self):
        self.fresh_seed()
        text, err = self.call({"choice": "yes"}, CLAUDE_CODE_ENTRYPOINT="claude-desktop")
        self.assertFalse(err, text)
        self.assertIn("새 대화", text)
        self.assertNotIn("/reload-plugins", text)

    @F.posix_only("가짜 claude 가 #!/bin/sh 대본이다(윈도우는 확장자 없는 대본을 못 띄움)")
    def test_a_failed_install_tells_the_manual_commands_and_asks_again_tomorrow(self):
        self.fresh_seed()
        text, err = self.call({"choice": "yes"}, mode="mkfail")
        self.assertTrue(err)
        self.assertIn("claude plugin marketplace update %s" % MKT, text)
        self.assertIn("claude plugin update %s@%s" % (NAME, MKT), text)
        self.assertEqual(len(self.runs()), 1)                                              # 장터가 안 되면 설치로 안 넘어감
        self.assertEqual(self.state()["later"], (local(NOW) + dt.timedelta(days=1)).isoformat())

    @F.posix_only("가짜 claude 가 #!/bin/sh 대본이다(윈도우는 확장자 없는 대본을 못 띄움)")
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
        self.assertEqual(self.state()["later"], (local(NOW) + dt.timedelta(days=1)).isoformat())   # 카드 없이 고른 「나중에」도 다음 날
        self.assertNotIn(CARD, self.start(sid="s2")[0])
        self.assertEqual(self.runs(), [])

    def test_an_unknown_choice_installs_nothing(self):
        self.fresh_seed()
        for bad in ("maybe", "yes; touch x", "install other@mkt", "YES please"):
            text, err = self.call({"choice": bad})
            self.assertTrue(err, bad)
            self.assertIn("choice", text)
        self.assertEqual(self.runs(), [])

    def test_the_marketplace_and_plugin_names_come_from_the_install(self):
        need()
        root = self.install(mkt="team-tools", copy=False)
        seen = []

        def run(argv, **kw):
            seen.append(argv[1:])
            out = {"command": "update", "outcome": "ok", "updateOutcome": "updated", "newVersion": "9.0.0"}
            return subprocess.CompletedProcess(argv, 0, json.dumps(out), "")
        res = U.install(U.install_info(root), {"CLAUDE_CODE_EXECPATH": self.claude, "PATH": ""}, run=run)
        self.assertEqual(res["kind"], "updated")
        self.assertEqual(seen, [["plugin", "marketplace", "update", "team-tools", "--json"],
                                ["plugin", "update", "%s@team-tools" % NAME, "--scope", "user", "--json"]])

    @F.posix_only("가짜 claude 가 #!/bin/sh 대본이다(윈도우는 확장자 없는 대본을 못 띄움)")
    def test_yes_uses_up_the_card_answer(self):
        self.fresh_seed()
        self.start()
        self.say("예")
        self.assertEqual(self.state()["consent"]["session"], "s1")
        self.assertFalse(self.call({"choice": "yes"})[1])
        self.assertIsNone(self.state().get("consent"))                                     # 한 번 「예」 = 한 번 받기

    def test_an_empty_choice_checks_now_and_returns_the_question(self):
        self.publish(bump(self.own))
        text, err = self.call({})
        self.assertFalse(err, text)
        self.assertIn(ASK, text)
        self.assertIn("새 판 알림 첫 줄" if bump(self.own) == "0.5.0" else CARD, text)
        self.assertEqual(self.runs(), [])                                                  # 확인만 · 설치 안 함

    @F.posix_only("자동 허용은 훅을 띄운 claude 의 명령줄을 읽어 가른다 · 윈도우는 늘 끔(chk_windows AllowNoticeOnce)")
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


class Cadence(Layout):
    KST = dt.timezone(dt.timedelta(hours=9))

    def manifest_root(self):
        root = self.install(copy=False)
        F.write(os.path.join(root, ".claude-plugin", "plugin.json"), json.dumps({"name": NAME, "version": self.own}))
        return root

    def test_a_once_a_day_user_is_asked_in_the_first_conversation_of_the_day_after_the_release(self):
        """반증 2026-12-02 ① (t5.py 꼴): 12/7 15:00 에 내보내고 매일 아침 한 번만 여는 사람. 예전에는 12/10 에야 물었다.
        마지막 재검증 B-1 뒤: 12/8 첫 대화에서 알리고(묻지 않음 · 받는 명령 안내) 12/9 첫 대화 카드에서 묻는다."""
        need()
        root = self.manifest_root()
        env = {"PATH": "", U.FEED_ENV: self.feed}
        released = dt.datetime(2026, 12, 7, 15, 0, tzinfo=self.KST)
        told, asked = {}, {}
        for day, h, m in ((7, 9, 5), (8, 9, 0), (9, 8, 58), (10, 8, 55)):
            now = dt.datetime(2026, 12, day, h, m, tzinfo=self.KST)
            self.publish(bump(self.own) if now >= released else self.own)
            sid = "d%d" % day
            due = U.due(U.load(self.data()), now.timestamp())        # 훅은 확인을 먼저 뒤로 띄우고 곧바로 카드를 본다
            card = U.session_start(self.data(), root, env, sid, source="startup", now=now)
            if due:
                U.check(self.data(), root, env, now=now.timestamp())  # 뒤에서 끝난 확인
            late = U.late_notice(self.data(), root, env, sid, now=now + dt.timedelta(minutes=1))
            told[day], asked[day] = bool(late), bool(card)
            U.user_prompt(self.data(), sid, "아니오", now=now + dt.timedelta(minutes=2))   # 알림 뒤의 「아니오」는 답이 아니다
        self.assertEqual(told, {7: False, 8: True, 9: False, 10: False})        # 내보낸 다음 날 첫 대화에서 알리고(받는 명령 안내)
        self.assertEqual(asked, {7: False, 8: False, 9: True, 10: False})       # 그다음 날 첫 새 대화 카드에서 묻는다 → 「아니오」

    def test_the_check_runs_once_per_calendar_day(self):
        need()
        at = lambda d, h: dt.datetime(2026, 12, d, h, 0, tzinfo=self.KST).timestamp()   # noqa: E731
        self.assertTrue(U.due({}, at(7, 9)))
        self.assertFalse(U.due({"checked": at(7, 9)}, at(7, 23)))                          # 같은 날: 다시 안 함
        self.assertTrue(U.due({"checked": at(7, 23)}, at(8, 7)))                           # 날이 바뀌면: 여덟 시간 뒤라도 함
        self.assertTrue(U.due({"checked": at(8, 9)}, at(7, 9)))                            # 시계가 뒤로 가면 다시

    def test_days_are_counted_on_the_users_own_calendar(self):
        """날짜는 그 사람 시간대로 센다(UTC 로 세면 한국에서 아침 9시 전 대화가 「어제」가 된다)."""
        code = ("import sys, datetime as dt; sys.path.insert(0, %r); import update_check as U; u = dt.timezone.utc; "
                "print(U._local_date(dt.datetime(2026, 12, 7, 16, 0, tzinfo=u)).isoformat()); "
                "print(U.due({'checked': dt.datetime(2026, 12, 7, 14, 0, tzinfo=u).timestamp()}, "
                "dt.datetime(2026, 12, 7, 16, 0, tzinfo=u).timestamp()))") % os.path.join(PLUGIN, "lib")
        r = subprocess.run([PY, "-I", "-c", code], env=dict(os.environ, TZ=F.tz_name("Asia/Seoul")), capture_output=True, text=True, encoding="utf-8",
                           timeout=30)
        self.assertEqual(r.stdout.split(), ["2026-12-08", "True"], r.stderr)


class OffSwitch(HookBase):
    """반증 ④: 끄는 값이 세션 시작만 막고 /issue-tracker:update·도구 직접 호출은 네트워크를 썼다."""

    def setUp(self):
        super().setUp()
        self.calls = []
        self.real = (U._raw_get, U._gh_get) if U else None
        if U:
            U._raw_get = lambda *a, **kw: self.calls.append(("raw", a)) or None
            U._gh_get = lambda *a, **kw: self.calls.append(("gh", a)) or (None, None)

    def tearDown(self):
        if self.real:
            U._raw_get, U._gh_get = self.real

    def test_off_means_no_update_network_on_any_path(self):
        need()
        env = {"PATH": "", "ISSUE_TRACKER_UPDATE_CHECK": "0", "CLAUDE_CODE_EXECPATH": "/bin/false"}
        runs = []

        def run(argv, **kw):
            runs.append(argv)
            return subprocess.CompletedProcess(argv, 0, "{}", "")
        for choice in ("", "check", "yes", "no", "later"):
            ok, text = U.tool(self.data(), self.root, env, choice=choice, run=run)
            self.assertIn("꺼져 있습니다", text, choice)
            self.assertIn(U.OFF_ENV, text, choice)
        self.assertFalse(U.spawn_check(self.data(), self.root, env))
        self.assertFalse(os.path.exists(os.path.join(self.data(), U.LOCK)))
        with self.assertRaises(U.Unreachable) as e:
            U.fetch({"repo": "a/b", "ref": "HEAD", "path": ""}, env)
        self.assertEqual(e.exception.why, "off")
        self.assertEqual(U.check(self.data(), self.root, env)["why"], "off")
        self.assertEqual(U.install(U.install_info(self.root), env, run=run)["kind"], "fail")
        self.assertEqual((self.calls, runs), ([], []))

    def test_off_through_the_tool_server_says_how_to_turn_it_on(self):
        self.publish(bump(self.own))
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "plugin_update", "arguments": {}}}]
        p = subprocess.run([PY, os.path.join(self.root, "mcp", "server.py")], capture_output=True, text=True, encoding="utf-8",
                           env=self.env(ISSUE_TRACKER_UPDATE_CHECK="0"), input=json.dumps(msgs[0]) + "\n", cwd=self.work, timeout=60)
        text = json.loads(p.stdout.splitlines()[-1])["result"]["content"][0]["text"]
        self.assertIn("꺼져 있습니다", text)
        self.assertNotIn(ASK, text)                                                       # 받지 않았으니 새 판도 모른다
        self.assertNotIn("remote", json.dumps(self.state() if os.path.exists(os.path.join(self.data(), U.STATE)) else {}))


@F.posix_only("「예」 뒤 설치 자동 허용은 훅을 띄운 claude 의 명령줄을 읽어 가른다 · 윈도우는 늘 끔(chk_windows AllowNoticeOnce)")
class Consent(HookBase):
    """반증 ⑤: 자동 허용이 「사용자가 예라고 했는지」를 안 봤다. 설치(choice=yes)는 그 대화에서 카드에 「예」라고 답한 기록이 있어야
    승인 창 없이 돈다 — 기록은 훅이 적고, 허용(PreToolUse)이 읽고, 도구가 받은 뒤 지운다."""

    def test_installing_without_a_prompt_needs_a_yes_to_the_card_in_that_conversation(self):
        self.fresh_seed()
        self.assertIsNone(self.pre("yes"))                                                  # 답 없이: 평소 승인 창
        self.assertIsNone(self.pre("예"))
        self.assertEqual(self.pre(None), "allow")                                            # 확인만 · 아니오 · 나중에는 설치가 아니다
        self.assertEqual(self.pre("no"), "allow")
        self.assertEqual(self.pre("later"), "allow")
        self.start()
        self.assertIsNone(self.pre("yes"))                                                  # 카드만 보였고 답은 아직
        self.say("예")
        self.assertEqual(self.pre("yes"), "allow")
        self.assertEqual(self.pre("Yes"), "allow")
        self.assertIsNone(self.pre("yes", sid="s2"))                                        # 다른 대화
        st = self.state()
        st["consent"]["at"] -= U.CONSENT_TTL + 1
        U.save(self.data(), st)
        self.assertIsNone(self.pre("yes"))                                                  # 오래된 답

    def test_no_or_later_or_a_work_request_is_not_a_yes(self):
        for said in ("아니오", "나중에", "결제 화면부터 봐줘"):
            shutil.rmtree(self.data(), ignore_errors=True)
            self.fresh_seed()
            self.start()
            self.say(said)
            self.assertIsNone(self.pre("yes"), said)

    def test_a_yes_opens_the_install_for_fifteen_minutes_only(self):
        """마지막 재검증 B-5: 15분을 열흘로 늘려도 시험이 몰랐다(위 시험이 U.CONSENT_TTL 을 읽어 한도와 같이 늘었다). 분을 글자로 박는다."""
        self.fresh_seed()
        self.start()
        self.say("예")
        st = self.state()
        at = st["consent"]["at"]
        st["consent"]["at"] = at - 14 * 60
        U.save(self.data(), st)
        self.assertEqual(self.pre("yes"), "allow")                                           # 14분 전 「예」
        st["consent"]["at"] = at - (15 * 60 + 30)
        U.save(self.data(), st)
        self.assertIsNone(self.pre("yes"))                                                  # 15분 30초 전 「예」

    def test_the_desktop_answer_counts_only_right_after_claude_asks(self):
        """마지막 재검증 B-2: 앱 길은 그 대화의 짧은 「예」가 몇 번째 말이든, 며칠 뒤든 15분 기록이 됐다. Claude 는 첫 답 끝에
        묻는다 → 답 자리는 둘째 사람 말 하나다(터미널은 카드 뒤 첫 말 하나 · 같은 기준)."""
        D = {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}
        self.fresh_seed()
        self.start(**D)
        self.say("네", **D)                                                                 # 첫 말: Claude 가 아직 안 물었다
        self.assertIsNone(self.pre("yes"))
        self.say("3번은 빼줘", **D)                                                         # 둘째 말이 답이 아니면 답 자리를 닫는다
        self.assertIsNone(self.state().get("pending"))
        for said in ("네", "응"):                                                           # 셋째 말부터의 「예」는 기록하지 않는다
            self.say(said, **D)
            self.assertIsNone(self.pre("yes"), said)
        self.assertIsNone(self.state().get("consent"))
        shutil.rmtree(self.data(), ignore_errors=True)                                      # 둘째 「사람」 말을 센다(기계 글은 안 셈)
        self.fresh_seed()
        self.start(**D)
        self.say("결제 화면부터 봐줘", **D)
        self.assertEqual(self.hook("UserPromptSubmit", {"session_id": "s1", "prompt": "<task-notification>\n<task-id>x</task-id>"
                                                        "</task-notification>"}, **D).get("systemMessage"), None)
        self.say("네", **D)
        self.assertEqual(self.pre("yes"), "allow")

    def test_turning_the_switch_off_after_the_card_takes_no_answer(self):
        """반증 2026-12-02 변이 m10: 카드 답을 받는 자리(user_prompt)에서 끄는 값 검사를 지워도 시험이 몰랐다.
        카드가 뜬 뒤 사용자가 끄는 값(ISSUE_TRACKER_UPDATE_CHECK=0)을 넣으면 그 대화의 「예」를 받지도(Claude 에게 넘길 글 없음) 적지도 않는다.
        터미널(카드 다음 말)과 앱(Claude 가 물은 뒤 둘째 사람 말) 두 길 모두."""
        OFF = {"ISSUE_TRACKER_UPDATE_CHECK": "0"}
        self.fresh_seed()
        self.start()
        self.assertIn("session", self.state().get("pending") or {})                          # 켠 채로 카드가 떴다
        self.assertEqual(self.say("예", **OFF), "")
        self.assertIsNone(self.state().get("consent"))
        shutil.rmtree(self.data(), ignore_errors=True)
        D = {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}
        self.fresh_seed()
        self.start(**D)
        self.say("결제 화면부터 봐줘", **dict(D, **OFF))
        self.say("네", **dict(D, **OFF))
        self.assertIsNone(self.state().get("consent"))

    def test_the_desktop_answer_is_recorded_by_the_hook_too(self):
        self.fresh_seed()
        self.start(CLAUDE_CODE_ENTRYPOINT="claude-desktop")
        self.say("결제 화면부터 봐줘", CLAUDE_CODE_ENTRYPOINT="claude-desktop")
        self.assertIsNone(self.pre("yes"))
        self.say("네", CLAUDE_CODE_ENTRYPOINT="claude-desktop")
        self.assertEqual(self.pre("yes"), "allow")
        self.assertIsNone(self.pre("yes", sid="s9"))


class _Serve:
    """127.0.0.1 의 빈 자리(운영체제가 고름)에 잠깐 띄우는 시험용 응답기 — hang: 답 없음 · trickle: 본문을 gap 초마다 1바이트 ·
    slowhead: 응답 머리부터 gap 초마다 1바이트(본문 읽기 전에 막힘) · ok: 바로."""

    def __init__(self, mode, body=b'{"version": "9.9.9"}', gap=0.3):
        self.mode, self.body, self.gap, self.seen = mode, body, gap, []
        self.stop = threading.Event()
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while not self.stop.is_set():
            try:
                c, _ = self.sock.accept()
            except OSError:
                continue
            threading.Thread(target=self.one, args=(c,), daemon=True).start()

    def one(self, c):
        try:
            c.settimeout(5)
            data = b""
            while b"\r\n\r\n" not in data:
                chunk = c.recv(4096)
                if not chunk:
                    return
                data += chunk
            self.seen.append(data.decode("latin-1"))
            if self.mode == "hang":
                self.stop.wait(10)
                return
            head = (b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: %d\r\nConnection: close\r\n\r\n"
                    % len(self.body))
            if self.mode == "slowhead":
                for i in range(len(head)):
                    if self.stop.is_set():
                        return
                    c.sendall(head[i:i + 1])
                    time.sleep(self.gap)
                c.sendall(self.body)
                return
            c.sendall(head)
            if self.mode == "trickle":
                for i in range(len(self.body)):
                    if self.stop.is_set():
                        return
                    c.sendall(self.body[i:i + 1])
                    time.sleep(self.gap)
            else:
                c.sendall(self.body)
        except OSError:
            pass
        finally:
            c.close()

    def url(self):
        return "http://127.0.0.1:%d/o/n/HEAD/plugins/issue-tracker/.claude-plugin/plugin.json" % self.port

    def close(self):
        self.stop.set()
        self.sock.close()


class Limits(unittest.TestCase):
    """반증 ⑧: 3초마다 1바이트 주는 서버에서 25초 넘게 돌았다(한 번 기다림 상한만 있고 총 시간 상한이 없음).
    반증 ③: 요청 머리에 폴더 경로를 실어도 · 두 시간 상한을 지워도 시험이 몰랐다."""

    def serve(self, mode, **kw):
        srv = _Serve(mode, **kw)
        self.addCleanup(srv.close)
        return srv

    def test_a_server_that_trickles_one_byte_at_a_time_is_cut_at_the_total_limit(self):
        need()
        srv = self.serve("trickle", body=b'{"version": "9.9.9", "pad": "xxxxxxxxxxxxxxxx"}')
        t = time.time()
        with self.assertRaises(U.Unreachable) as e:
            U._raw_get(srv.url(), 1.0)
        self.assertEqual(e.exception.why, "slow")
        self.assertLess(time.time() - t, 3)

    def test_a_server_that_trickles_its_headers_is_cut_too(self):
        """응답 머리를 1바이트씩 흘리면 본문 읽기 전에 막힌다 — 받기를 따로 돌리고 총 상한만 기다리는 것만이 자른다."""
        need()
        srv = self.serve("slowhead")
        t = time.time()
        with self.assertRaises(U.Unreachable) as e:
            U._raw_get(srv.url(), 1.0)
        self.assertEqual(e.exception.why, "slow")
        self.assertLess(time.time() - t, 3)

    def test_a_server_that_never_answers_is_cut_too(self):
        need()
        srv = self.serve("hang")
        t = time.time()
        with self.assertRaises(U.Unreachable) as e:
            U._raw_get(srv.url(), 1.0)
        self.assertEqual(e.exception.why, "slow")
        self.assertLess(time.time() - t, 3)

    def test_an_abandoned_read_ends_soon_after(self):
        """총 상한으로 돌아온 뒤 버린 받기 실도 곧 스스로 끝난다(도구 서버에 실이 쌓이지 않게) — 답 없는 서버는 한 번 기다림 상한(timeout)이,
        1바이트씩 흘리는 서버는 받기 안의 마감 확인이 끝낸다."""
        need()
        for mode in ("hang", "trickle"):
            srv = self.serve(mode, body=b'{"version": "9.9.9", "pad": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"}')
            before = {t.ident for t in threading.enumerate()}
            with self.assertRaises(U.Unreachable):
                U._raw_get(srv.url(), 0.5, 1.0)
            left = []
            for _ in range(40):
                left = [t for t in threading.enumerate() if t.ident not in before and t.name == "issue-tracker-update-check"]
                if not left:
                    break
                time.sleep(0.1)
            self.assertEqual(left, [], mode)

    def test_the_whole_fetch_has_one_total_limit(self):
        need()
        def slow(url, total=None):
            time.sleep(min(total or 0, 5))
            raise U.Unreachable("slow")
        real = U.find_gh
        U.find_gh = lambda env: None                                                        # 진짜 gh 는 부르지 않는다
        try:
            t = time.time()
            with self.assertRaises(U.Unreachable) as e:
                U.fetch({"repo": "a/b", "ref": "HEAD", "path": ""}, {"PATH": ""}, raw=slow, total=1.5)
            self.assertEqual(e.exception.why, "slow")
            self.assertLess(time.time() - t, 3)
        finally:
            U.find_gh = real

    @F.posix_only("가짜 gh 가 #! 줄로 도는 대본이다(윈도우는 확장자 없는 대본을 못 띄움)")
    def test_a_gh_that_hangs_is_cut(self):
        need()
        d = F.tmpdir("it-gh-", self)
        F.write(os.path.join(d, "gh"), "#!%s\nimport time\ntime.sleep(8)\n" % PY)
        os.chmod(os.path.join(d, "gh"), 0o755)
        real = U.find_gh
        U.find_gh = lambda env: os.path.join(d, "gh")
        try:
            t = time.time()
            with self.assertRaises(U.Unreachable) as e:
                U._gh_get({"repo": "a/b", "ref": "HEAD", "path": ""}, {"PATH": d}, total=1.0)
            self.assertEqual(e.exception.why, "slow")
            self.assertLess(time.time() - t, 4)
        finally:
            U.find_gh = real

    def test_the_request_carries_no_folder_or_user_data(self):
        need()
        srv = self.serve("ok")
        cwd = os.getcwd()
        self.assertEqual(U._raw_get(srv.url()), '{"version": "9.9.9"}')
        req = srv.seen[0]
        first, *heads = [l for l in req.split("\r\n") if l]
        self.assertEqual(first, "GET /o/n/HEAD/plugins/issue-tracker/.claude-plugin/plugin.json HTTP/1.1")
        names = sorted(h.split(":", 1)[0].lower() for h in heads)
        self.assertEqual(names, ["accept-encoding", "connection", "host", "user-agent"])
        self.assertIn("user-agent: " + U.UA.lower(), req.lower())
        for private in (cwd, os.path.expanduser("~"), os.environ.get("USER") or "\0"):
            self.assertNotIn(private, req)
        argv = []

        def run(a, **kw):
            argv.extend(a)
            return subprocess.CompletedProcess(a, 4, "", "gh auth login")
        real = U.find_gh
        U.find_gh = lambda env: "/x/gh"
        try:
            with self.assertRaises(U.Unreachable):
                U._gh_get({"repo": "a/b", "ref": "HEAD", "path": "plugins/issue-tracker"}, {"PATH": ""}, run=run)
        finally:
            U.find_gh = real
        self.assertEqual([a for a in argv if a.startswith(("o=", "n=", "a=", "b="))],
                         ["o=a", "n=b", "a=HEAD:plugins/issue-tracker/.claude-plugin/plugin.json",
                          "b=HEAD:plugins/issue-tracker/CHANGELOG.md"])
        self.assertFalse([a for a in argv if cwd in a])


if __name__ == "__main__":
    unittest.main()
