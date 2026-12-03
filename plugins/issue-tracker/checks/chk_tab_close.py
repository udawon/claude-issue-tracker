"""이슈 창 프로젝트 탭 끄기 — 탭만 닫고 이슈 기록은 지우지 않는다 · 그 프로젝트에서 다시 말을 걸거나 창을 열면 돌아온다.

원님 요청 2026-12-03(ISS-2026-12-03-tracker-tab-hide): 「한번 탭에 등록된 프로젝트는 삭제나 가리기 처리가 안되는데」 →
「탭은 가리기 말고 끄기로 처리하는게 어때? 어짜피 해당 프로젝트에서 다시 윈도우를 열면 탭에 다시 나타날수있는거 아니야?」
PM 결정: 탭마다 끄는 단추 · 따로 「꺼진 탭 꺼내기」 자리 없음 · 열린 이슈가 남은 탭만 한 줄 확인 · 「자동」은 못 끔 ·
지금 보는 탭을 끄면 「자동」으로.

어디에 무엇을 남기나: 끈 표시는 창 상태 폴더의 issue_window_closed.json({"closed": {열쇠: 끈 시각}}) 하나다. 입력 훅이 쓰는
follow.json 은 창이 건드리지 않는다(쓰는 쪽이 하나). 그 폴더에서 사람이 다시 말을 걸면 follow.json 의 그 폴더 시각이 끈 시각보다
늦어져 탭이 돌아온다. /issue-tracker:window 는 그 폴더의 끈 표시를 지운다(슬래시 명령 글은 입력 훅에서 기계 글로 걸러질 수 있어서).

지킬 것:
  FeedCloseTab           feed.py --close-tab: 열린 이슈 0이면 바로 끔 · 있으면 끄지 않고 수를 돌려줌(--force 면 끔) · 이슈 기록·따라가기
                         신호는 그대로 · 끈 탭은 탭 목록에서 빠지고 지문이 바뀜 · 고정한 탭을 끄면 자동으로 · 지금 따라가던 탭을 끄면
                         다음 탭을 따라감 · 이상한 열쇠는 종료 2 · 끈 표시는 64개까지 · 끈 시각 == 말 시각이면 꺼진 채
  CountingFailureAsks    열린 이슈를 세다 읽기가 실패하면(깨진 기록 · md 폴더 없음·권한 · PM 이슈 폴더 없음·못 읽는 파일 · gh 실패·
                         없음·이상한 답·시간 초과 · 어느 폴더인지 모름) 0 이 아니라 모름(open=null)으로 묻는다 · 빠진 이슈가 없는
                         알림(두 곳에 있는 이슈)은 수를 그대로 준다(반증 2026-12-03 T3)
  HookBringsTabBack      입력 훅(실제 hooks/hook.py)으로 그 폴더에서 사람이 다시 말을 걸면 탭이 돌아오고 자동이 그 폴더를 따라감 ·
                         기계 글(완료 알림)로는 안 돌아옴
  WindowCommandBringsTabBack  /issue-tracker:window(도구 issue_window → window_launch.launch)는 그 폴더의 끈 표시를 지운다 ·
                         세션 시작(저절로 띄우기)과 PMCC 켜는 대본 길은 건드리지 않음
"""
import io
import json
import os
import subprocess
import sys
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "lib", "connect"))

import support  # noqa: E402  임시 폴더는 여기서만(시험이 끝나면 지움)
import feed  # noqa: E402
import follow  # noqa: E402
import registry  # noqa: E402

HOOK = os.path.join(PLUGIN, "hooks", "hook.py")
SERVER = os.path.join(PLUGIN, "mcp", "server.py")
FEED = os.path.join(PLUGIN, "lib", "connect", "feed.py")
PY = sys.executable
T = "2026-11-30"


def human(folder, prompt="이거 좀 봐 줘"):
    return {"hook_event_name": "UserPromptSubmit", "cwd": folder, "session_id": "s1", "prompt": prompt}


class _Base(unittest.TestCase):
    """기록 자리 하나 + 폴더 넷. 이 컴퓨터 기록(support.plugin_store)에 app 은 열린 이슈 2(진행·보류) + 끝남 1 ·
    other 는 열린 이슈 1 · quiet 는 이슈 없음 · projmd 는 md 폴더 연결(열린 수는 창이 그 폴더에서 세는 값과 맞대 본다)."""

    def setUp(self):
        self.tmp = support.tmpdir("it-tab-", self)
        self.data = os.path.join(self.tmp, "data")
        self.state = os.path.join(self.tmp, "window")
        os.makedirs(self.data)
        support.plugin_store(self.data)
        self.dirs = {}
        for n in ("app", "other", "quiet"):
            self.dirs[n] = os.path.join(self.tmp, n)
            os.makedirs(self.dirs[n])
        self.dirs["projmd"] = os.path.join(self.tmp, "projmd")
        support.md_folder(self.dirs["projmd"])
        registry.save_connection(self.data, self.dirs["projmd"],
                                 {"kind": "md_folder", "cfg": {"dir": os.path.join(self.dirs["projmd"], "issues")}, "how": "asked"})

    def key(self, n):
        return registry.folder_key(self.dirs[n])

    def say(self, n):
        self.assertTrue(follow.record(self.data, human(self.dirs[n]), {}))

    def view(self, *extra):
        out = os.path.join(self.tmp, "out.json")
        self.assertEqual(feed.main(["--data", self.data, "--state", self.state, "--today", T, "--out", out] + list(extra)), 0)
        with open(out, encoding="utf-8") as fh:
            return json.load(fh)

    def tab_names(self, p=None):
        return [t["name"] for t in (p or self.view())["meta"]["tabs"]]

    def close(self, n, force=False, key=None, env=None):
        args = [PY, "-I", "-B", FEED, "--close-tab", self.key(n) if key is None else key, "--state", self.state, "--data", self.data,
                "--today", T] + (["--force"] if force else [])
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", timeout=30, env=env)
        return r.returncode, (json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else None), r.stderr

    def read(self, path):
        with open(path, "rb") as fh:
            return fh.read()


class FeedCloseTab(_Base):
    def test_a_tab_without_open_issues_closes_at_once_and_records_stay(self):
        self.say("app"), self.say("other"), self.say("quiet")
        self.assertEqual(self.tab_names(), ["quiet", "other", "app"])
        issues0 = self.read(os.path.join(self.data, "issues.json"))
        follow0 = self.read(os.path.join(self.data, follow.FOLLOW_NAME))
        rc, out, err = self.close("quiet")
        self.assertEqual(rc, 0, err)
        self.assertEqual((out["closed"], out["open"]), (True, 0))
        p = self.view()
        self.assertEqual(self.tab_names(p), ["other", "app"])
        # 지금 따라가던 탭(quiet)을 껐다 → 자동은 그대로 · 다음으로 최근 탭(other)을 따라간다
        src = p["meta"]["source"]
        self.assertEqual((src["folder_name"], src["following"], src["pinned"]), ("other", True, False))
        self.assertEqual(self.read(os.path.join(self.data, "issues.json")), issues0)              # 이슈 기록은 그대로
        self.assertEqual(self.read(os.path.join(self.data, follow.FOLLOW_NAME)), follow0)         # 훅이 쓰는 신호도 그대로
        with open(os.path.join(self.state, feed.CLOSED_NAME), encoding="utf-8") as fh:
            self.assertEqual(list(json.load(fh)["closed"]), [self.key("quiet")])
        support.assert_mode(self, os.path.join(self.state, feed.CLOSED_NAME), 0o600)

    def test_a_tab_with_open_issues_is_not_closed_until_confirmed(self):
        self.say("app"), self.say("other")
        rc, out, err = self.close("app")
        self.assertEqual(rc, 0, err)
        self.assertEqual((out["closed"], out["open"]), (False, 2))      # 진행·보류 2 · 끝남은 안 셈
        self.assertEqual(self.tab_names(), ["other", "app"])
        self.assertFalse(os.path.exists(os.path.join(self.state, feed.CLOSED_NAME)))
        rc, out, err = self.close("app", force=True)
        self.assertEqual((rc, out["closed"]), (0, True), err)
        self.assertEqual(self.tab_names(), ["other"])

    def test_the_count_is_what_the_window_shows_for_that_tab(self):
        self.say("projmd"), self.say("other")
        feed.set_pin(self.state, self.key("projmd"))
        shown = self.view()["meta"]["counts"]["open"]
        feed.set_pin(self.state, None)
        self.assertGreater(shown, 0)
        rc, out, err = self.close("projmd")
        self.assertEqual((rc, out["closed"], out["open"]), (0, False, shown), err)

    def test_closing_the_pinned_tab_goes_back_to_auto(self):
        self.say("app"), self.say("other")
        feed.set_pin(self.state, self.key("app"))
        self.assertTrue(self.view()["meta"]["source"]["pinned"])
        rc, out, err = self.close("app", force=True)
        self.assertEqual((rc, out["closed"], out["unpinned"]), (0, True, True), err)
        self.assertIsNone(feed.get_pin(self.state))
        src = self.view()["meta"]["source"]
        self.assertEqual((src["folder_name"], src["pinned"], src["following"]), ("other", False, True))

    def test_closing_another_tab_keeps_the_pin(self):
        self.say("app"), self.say("other"), self.say("quiet")
        feed.set_pin(self.state, self.key("app"))
        rc, out, err = self.close("quiet")
        self.assertEqual((rc, out["closed"], out["unpinned"]), (0, True, False), err)
        self.assertEqual(feed.get_pin(self.state), self.key("app"))
        p = self.view()
        self.assertEqual(self.tab_names(p), ["other", "app"])
        self.assertEqual(p["meta"]["source"]["folder_name"], "app")

    def test_closing_changes_the_window_sig(self):
        self.say("app"), self.say("quiet")
        sig = self.view()["meta"]["sig"]
        self.close("quiet")
        p = self.view("--if-changed", sig)
        self.assertNotIn("same", p)
        self.assertEqual(self.tab_names(p), ["app"])

    def test_speaking_there_again_brings_the_tab_back_and_auto_follows_it(self):
        self.say("app"), self.say("other"), self.say("quiet")
        self.close("quiet")
        self.assertEqual(self.tab_names(), ["other", "app"])
        time.sleep(0.01)
        self.say("quiet")
        p = self.view()
        self.assertEqual(self.tab_names(p), ["quiet", "other", "app"])
        self.assertEqual((p["meta"]["source"]["folder_name"], p["meta"]["source"]["following"]), ("quiet", True))

    def test_when_every_tab_is_closed_it_falls_back_like_no_signal(self):
        self.say("quiet")
        self.close("quiet")
        p = self.view("--root", self.dirs["projmd"])
        self.assertEqual(p["meta"]["tabs"], [])
        self.assertEqual(p["meta"]["source"]["kind"], "md_folder")

    def test_bad_input_is_refused_and_writes_nothing(self):
        for bad in ("../x", "abc def", ""):
            rc, _out, _err = self.close("app", key=bad)
            self.assertEqual(rc, 2, bad)
        r = subprocess.run([PY, "-I", "-B", FEED, "--close-tab", self.key("app")], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 2)                                 # --state 없음
        self.assertFalse(os.path.exists(self.state))

    def test_closed_marks_are_capped_newest_kept(self):
        for i in range(feed.CLOSED_MAX + 10):
            feed.close_tab(self.state, "k%04d" % i, now=1000.0 + i)
        marks = feed.closed_marks(self.state)
        self.assertEqual(len(marks), feed.CLOSED_MAX)
        self.assertIn("k%04d" % (feed.CLOSED_MAX + 9), marks)
        self.assertNotIn("k0000", marks)

    def test_a_broken_marks_file_is_read_as_nothing_closed(self):
        self.say("app"), self.say("other")
        os.makedirs(self.state)
        for body in ("{", "[]", json.dumps({"closed": []}), json.dumps({"closed": {self.key("app"): "어제", "../x": 9e18}})):
            with open(os.path.join(self.state, feed.CLOSED_NAME), "w", encoding="utf-8") as fh:
                fh.write(body)
            self.assertEqual(self.tab_names(), ["other", "app"], body)

    def test_when_counting_fails_it_still_asks(self):
        self.say("app"), self.say("other")
        buf = io.StringIO()
        with mock.patch.object(feed, "open_count", side_effect=RuntimeError("지어낸 실패")), redirect_stdout(buf):
            rc = feed.main(["--close-tab", self.key("other"), "--state", self.state, "--data", self.data, "--today", T])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(buf.getvalue()), {"closed": False, "open": None})
        self.assertEqual(self.tab_names(), ["other", "app"])

    def test_closed_at_the_same_moment_as_the_last_word_stays_closed(self):
        """끈 시각 == 그 폴더에서 마지막으로 말을 건 시각이면 꺼진 채다 — 돌아오려면 끈 **뒤에** 말을 걸어야 한다(is_closed 의 `>`).
        반증 2026-12-03 T5: `>=` 로 바꿔도 잡는 시험이 없었다."""
        self.say("app"), self.say("other")
        at = [r["at"] for r in follow.load(self.data)["recent"] if r["key"] == self.key("other")][0]
        feed.close_tab(self.state, self.key("other"), now=at)
        self.assertEqual(feed.closed_marks(self.state)[self.key("other")], at)        # 같은 값이 그대로 적혔는가(경계를 정말 밟는가)
        self.assertEqual(self.tab_names(), ["app"])
        self.assertTrue(feed.is_closed({"k": 5.0}, {"key": "k", "at": 5.0}))
        self.assertTrue(feed.is_closed({"k": 5.0}, {"key": "k", "at": 4.999999}))
        self.assertFalse(feed.is_closed({"k": 5.0}, {"key": "k", "at": 5.000001}))


class CountingFailureAsks(_Base):
    """반증 2026-12-03 T3(크리티컬 후보): 열린 이슈를 세다가 읽기가 실패하면 0 으로 세지 않고 「모름」(open=null)으로 답한다 →
    끄지 않고 창이 「열린 이슈 수를 확인하지 못했습니다」로 묻는다. 옛 판은 연결 대상 읽기가 실패를 빈 목록 + 경고로 돌려주는데
    경고를 안 봐서 0 으로 세고 묻지 않고 껐다(깨진 기록 · md 폴더 없음 · 권한 없음 · gh 실패·없음·시간 초과 — 여섯 경우 모두).
    시험이 본 것은 예외가 나는 길뿐이었다(test_when_counting_fails_it_still_asks)."""

    def asks_unknown(self, n, **kw):
        rc, out, err = self.close(n, **kw)
        self.assertEqual(rc, 0, err)
        self.assertEqual(out, {"closed": False, "open": None})
        self.assertFalse(os.path.exists(os.path.join(self.state, feed.CLOSED_NAME)), "수를 모르면 끄지 않는다")

    def fake_gh(self, body):
        """PATH 맨 앞에 둘 가짜 gh(셸 대본) → 그 PATH 를 넣은 환경."""
        bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(bin_dir, exist_ok=True)
        p = os.path.join(bin_dir, "gh")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("#!/bin/sh\n" + body + "\n")
        os.chmod(p, 0o755)
        return dict(os.environ, PATH=bin_dir + os.pathsep + "/usr/bin:/bin")

    def github_folder(self):
        self.dirs["ghp"] = os.path.join(self.tmp, "ghp")
        os.makedirs(self.dirs["ghp"])
        registry.save_connection(self.data, self.dirs["ghp"],
                                 {"kind": "github_issues", "cfg": {"repo": "acme/widgets"}, "how": "asked"})
        self.say("ghp"), self.say("other")

    def test_a_broken_record_file_asks(self):
        self.say("app"), self.say("other")
        for body in ("{깨짐", "[]", json.dumps({"issues": ["모양이 다름"]})):
            with self.subTest(body=body):
                with open(os.path.join(self.data, "issues.json"), "w", encoding="utf-8") as fh:
                    fh.write(body)
                self.asks_unknown("app")

    def test_a_missing_md_folder_asks(self):
        self.say("projmd"), self.say("other")
        os.rename(os.path.join(self.dirs["projmd"], "issues"), os.path.join(self.dirs["projmd"], "issues.gone"))
        self.asks_unknown("projmd")

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "관리자 권한이면 권한 0 파일도 읽힌다")
    @support.posix_only("chmod 로 파일·폴더 읽기를 막을 수 없다(윈도우의 chmod 는 읽기 전용 표시만 바꾼다)")
    def test_an_unreadable_md_file_or_folder_asks(self):
        self.say("projmd"), self.say("other")
        d = os.path.join(self.dirs["projmd"], "issues")
        f = os.path.join(d, "login-fix.md")
        self.addCleanup(os.chmod, f, 0o644)            # 정리는 거꾸로 돈다 — 폴더를 먼저 되살려야 파일 권한을 고칠 수 있다
        self.addCleanup(os.chmod, d, 0o755)
        os.chmod(f, 0)
        self.asks_unknown("projmd")
        os.chmod(f, 0o644)
        os.chmod(d, 0)
        self.asks_unknown("projmd")

    @support.posix_only("가짜 gh 는 #!/bin/sh 대본이다(윈도우는 확장자 없는 대본을 못 띄움 · 러너의 진짜 gh 가 불리면 안 됨)")
    def test_github_failures_ask(self):
        self.github_folder()
        cases = {"gh 실패(로그인 풀림 흉내)": "echo 'HTTP 401: Bad credentials' >&2; exit 1",
                 "저장소 칸이 빔": "echo '{\"data\":{\"repository\":null}}'",
                 "오류가 든 답(빈 목록과 함께)": "echo '{\"data\":{\"repository\":{\"issues\":{\"nodes\":[]}}},\"errors\":[{\"message\":\"x\"}]}'",
                 "JSON 아님": "echo '<html>점검 중</html>'"}
        for name, body in cases.items():
            with self.subTest(case=name):
                self.asks_unknown("ghp", env=self.fake_gh(body))
        empty = os.path.join(self.tmp, "empty-bin")
        os.makedirs(empty)
        with self.subTest(case="gh 없음"):
            self.asks_unknown("ghp", env=dict(os.environ, PATH=empty))

    @support.posix_only("가짜 gh 는 #!/bin/sh 대본이다(윈도우는 확장자 없는 대본을 못 띄움 · 러너의 진짜 gh 가 불리면 안 됨)")
    def test_a_slow_github_is_cut_and_asks(self):
        from connectors import github_issues as GH
        self.github_folder()
        env = self.fake_gh("exec /bin/sleep 30")          # exec — 끊으면 gh 자리 프로그램이 곧 그 프로그램(손자 sleep 이 안 남게)
        buf = io.StringIO()
        t0 = time.monotonic()
        with mock.patch.object(GH, "GH_TIMEOUT", 1), mock.patch.dict(os.environ, {"PATH": env["PATH"]}), redirect_stdout(buf):
            rc = feed.main(["--close-tab", self.key("ghp"), "--state", self.state, "--data", self.data, "--today", T])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(buf.getvalue()), {"closed": False, "open": None})
        self.assertLess(time.monotonic() - t0, 10)
        self.assertFalse(os.path.exists(os.path.join(self.state, feed.CLOSED_NAME)))

    def test_a_folder_it_cannot_identify_asks(self):
        """최근 목록에도 연결 기억에도 없는 열쇠 — 어느 폴더 이슈를 셀지 모른다(옛 판은 빈 목록 = 0 으로 곧바로 껐다)."""
        self.say("app")
        rc, out, err = self.close("app", key="deadbeefdeadbeef")
        self.assertEqual((rc, out), (0, {"closed": False, "open": None}), err)

    def test_a_pm_folder_without_its_issue_folder_asks(self):
        pm = os.path.join(self.tmp, "PMCC")
        support.pmcc_folder(pm)
        registry.save_connection(self.data, pm, {"kind": "pmcc_files", "cfg": {"root": pm}, "how": "auto"})
        self.dirs["pm"] = pm
        self.say("pm"), self.say("other")
        os.rename(os.path.join(pm, "issues"), os.path.join(pm, "issues.gone"))
        self.asks_unknown("pm")

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "관리자 권한이면 권한 0 파일도 읽힌다")
    @support.posix_only("chmod 로 파일·폴더 읽기를 막을 수 없다(윈도우의 chmod 는 읽기 전용 표시만 바꾼다)")
    def test_an_unreadable_pm_issue_file_asks(self):
        """PM 이슈 파일 하나를 못 읽으면 그 이슈가 빠진다 — 「두 곳에 있는 이슈」 같은 알림과 달리 수를 모른다."""
        pm = os.path.join(self.tmp, "PMCC")
        support.pmcc_folder(pm)
        registry.save_connection(self.data, pm, {"kind": "pmcc_files", "cfg": {"root": pm}, "how": "auto"})
        self.dirs["pm"] = pm
        self.say("pm"), self.say("other")
        f = os.path.join(pm, "issues", "ISS-2026-11-02-sub.md")
        self.addCleanup(os.chmod, f, 0o644)
        os.chmod(f, 0)
        self.asks_unknown("pm")

    def test_notes_that_drop_nothing_still_give_the_count(self):
        """PM 이슈 파일의 「두 곳에 있는 이슈」 알림은 빠진 이슈가 없다(진행 중 폴더 쪽을 셈) — 수는 그대로 준다.
        모든 경고를 「모름」으로 보면 이런 알림 하나로 늘 「확인하지 못했습니다」가 뜬다."""
        pm = os.path.join(self.tmp, "PMCC")
        support.pmcc_folder(pm)
        arch = os.path.join(pm, "issues", "archive", "2026-11")
        os.makedirs(arch)
        with open(os.path.join(pm, "issues", "ISS-2026-11-01-main.md"), encoding="utf-8") as fh:
            support.write(os.path.join(arch, "ISS-2026-11-01-main.md"), fh.read())
        registry.save_connection(self.data, pm, {"kind": "pmcc_files", "cfg": {"root": pm}, "how": "auto"})
        self.dirs["pm"] = pm
        self.say("pm"), self.say("other")
        feed.set_pin(self.state, self.key("pm"))
        p = self.view()
        feed.set_pin(self.state, None)
        self.assertTrue(p["meta"]["warnings"], "이 시험은 경고가 있는 채로 세는 길을 본다")
        self.assertGreater(p["meta"]["counts"]["open"], 0)
        rc, out, err = self.close("pm")
        self.assertEqual((rc, out), (0, {"closed": False, "open": p["meta"]["counts"]["open"]}), err)


class HookBringsTabBack(_Base):
    """실제 입력 훅(hooks/hook.py)을 따로 띄운 파이썬으로 돌린다 — 다시 생기는 길이 훅까지 이어졌는지."""

    def hook(self, n, prompt="이 프로젝트 이어서 하자"):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": "2026-11-30T03:00:00+00:00"})
        r = subprocess.run([PY, HOOK, "UserPromptSubmit"], input=json.dumps(human(self.dirs[n], prompt)),
                           capture_output=True, text=True, encoding="utf-8", env=env, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_closed_tab_comes_back_when_a_person_talks_there_again(self):
        self.hook("app"), self.hook("other")
        self.assertEqual(self.tab_names(), ["other", "app"])
        rc, out, err = self.close("other", force=True)
        self.assertEqual((rc, out["closed"]), (0, True), err)
        p = self.view()
        self.assertEqual((self.tab_names(p), p["meta"]["source"]["folder_name"]), (["app"], "app"))
        self.hook("other")
        p = self.view()
        self.assertEqual(self.tab_names(p), ["other", "app"])
        self.assertEqual((p["meta"]["source"]["folder_name"], p["meta"]["source"]["following"]), ("other", True))

    def test_a_machine_message_there_does_not_bring_it_back(self):
        self.hook("app"), self.hook("other")
        self.close("other", force=True)
        self.hook("other", prompt="<task-notification><task-id>x1</task-id></task-notification>")
        self.assertEqual(self.tab_names(), ["app"])


class _Proc:
    pid = 4242

    def poll(self):
        return None


class WindowCommandBringsTabBack(_Base):
    def launch(self, n, **kw):
        import window_launch as WL
        kw.setdefault("_list", lambda: [777])         # 이미 떠 있음 → 앞으로 꺼내기만
        kw.setdefault("_show", lambda: None)
        kw.setdefault("_spawn", lambda cmd, log: _Proc())
        kw.setdefault("_lock", os.path.join(self.tmp, "w.lock"))
        return WL.launch(self.data, self.dirs[n], platform="darwin", env={}, **kw)

    def closed_here(self):
        """플러그인 창이 쓰는 상태 폴더(<기록 자리>/window)의 끈 표시."""
        import window_launch as WL
        return feed.closed_marks(WL.state_dir(self.data))

    def setUp(self):
        super().setUp()
        import window_launch as WL
        self.state = WL.state_dir(self.data)          # 플러그인이 띄운 창과 같은 상태 폴더
        self.say("app"), self.say("other")
        feed.close_tab(self.state, self.key("app"))
        self.assertEqual(self.tab_names(), ["other"])

    @support.posix_only("맥 창 띄우기의 잠금(fcntl)·osascript 까지 간다 · 윈도우 창은 아직 없다(2단계)")
    def test_opening_the_window_from_that_project_brings_its_tab_back(self):
        code, text = self.launch("app", auto=False)
        self.assertEqual(code, 0, text)
        self.assertNotIn(self.key("app"), self.closed_here())
        self.assertEqual(self.tab_names(), ["other", "app"])

    def test_the_tool_path_brings_it_back_too(self):
        dry = os.path.join(self.tmp, "dry.jsonl")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": "2026-11-30T03:00:00+00:00",
                    "ISSUE_TRACKER_WINDOW_DRY": dry, "ISSUE_TRACKER_TEST_PLATFORM": "darwin"})
        msg = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "issue_window", "arguments": {}}})
        r = subprocess.run([PY, SERVER], input=msg + "\n", capture_output=True, text=True, encoding="utf-8", env=env, cwd=self.dirs["app"],
                           timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(self.key("app"), self.closed_here())
        self.assertEqual(self.tab_names(), ["other", "app"])

    @support.posix_only("맥 창 띄우기의 잠금(fcntl)·osascript 까지 간다 · 윈도우 창은 아직 없다(2단계)")
    def test_session_start_and_another_folder_do_not_touch_it(self):
        self.launch("app", auto=True)
        self.launch("other", auto=False)
        self.assertIn(self.key("app"), self.closed_here())
        self.assertEqual(self.tab_names(), ["other"])

    @support.posix_only("맥 창 띄우기의 잠금(fcntl)·osascript 까지 간다 · 윈도우 창은 아직 없다(2단계)")
    def test_the_pmcc_launcher_path_leaves_the_plugin_state_alone(self):
        pm_state = os.path.join(self.tmp, "pmcc-state")
        code, text = self.launch("app", auto=False, tree=FEED, state=pm_state)
        self.assertEqual(code, 0, text)
        self.assertIn(self.key("app"), self.closed_here())


if __name__ == "__main__":
    unittest.main()
