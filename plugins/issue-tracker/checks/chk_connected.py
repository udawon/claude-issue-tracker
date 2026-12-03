"""연결한 곳의 이슈도 저절로 보인다 — 첫 줄 잊힘 알림 · /issue-tracker:issues 보기 · 그 폴더에서 적는 법.

크리티컬 수리(2026-11-30 PM 판정): 팀원이 처음 켤 때 카드에서 md 이슈 폴더·할 일 파일·GitHub 을 고르면, 그 폴더의 이슈는
맥 이슈 창에서만 보였다. 팀원에게는 그 창이 없다(배포의 기본 가정: 팀원은 PMCC 를 안 쓴다). 그래서 「잊혀진 이슈가 저절로
보인다」는 목적이 그 폴더에서 죽었다. 처방:
  · 연결 6종 모두 보기에 나오고, 첫 줄 알림에는 맡은 폴더(PM 이슈 파일·Mindshare)를 뺀 나머지가 나온다.
    판정은 한 규칙(lib/connect/judge.py)
  · PM 이슈 파일·Mindshare 로 저절로 연결된 폴더의 세션은 지금처럼 조용히(그 폴더는 자기 체계가 알린다)
  · GitHub 은 세션 시작에서 네트워크를 쓰지 않는다. 받아 둔 사본으로 알리고(몇 시각 기준인지 보임), 새로 받기는 뒤에서
    시간 상한을 두고 한다. 사본이 없으면 「아직 못 받음」. 실패가 세션을 막거나 오류로 보이지 않는다
  · 연결된 폴더에서 만들기를 거절할 때 그 폴더에서는 어디에 어떻게 적는지 알려 준다
"""
import json
import os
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
import registry  # noqa: E402
import connected as CN  # noqa: E402
from connectors import github_issues  # noqa: E402

HOOK = os.path.join(PLUGIN, "hooks", "hook.py")
SERVER = os.path.join(PLUGIN, "mcp", "server.py")
CLI = os.path.join(PLUGIN, "bin", "issue-tracker")
PY = sys.executable
NOW = "2026-11-30T03:00:00+00:00"           # md 묶음: 로그인 오류 고치기 = 11-20 손댐 → 잊혀져가는 10일
LATER = "2026-12-12T03:00:00+00:00"         # 같은 묶음을 날짜만 옮겨: 로그인 오류 고치기 → 잊혀진 22일
GH_ROWS = [{"number": 12, "title": "쿠폰 칸 고치기", "state": "OPEN", "createdAt": "2026-10-01T00:00:00Z",
            "updatedAt": "2026-11-01T00:00:00Z", "closedAt": None, "body": ""},
           {"number": 13, "title": "새 결제 화면", "state": "OPEN", "createdAt": "2026-11-28T00:00:00Z",
            "updatedAt": "2026-11-29T00:00:00Z", "closedAt": None, "body": ""}]
BAD_WORDS = ("실패", "오류", "Error", "error", "Traceback")


def gh_bin(d, script):
    b = os.path.join(d, "bin")
    F.fake_command(b, "gh", script)
    return b


def wait_for(cond, limit=20.0):
    end = time.time() + limit
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.1)
    return cond()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = F.tmpdir("it-seen-", self)
        self.data = os.path.join(self.tmp, "data")
        self.bin = gh_bin(self.tmp, "exit 1\n")               # 기본: gh 는 늘 실패(네트워크 없음 흉내)
        self.other = os.path.join(self.tmp, "app")
        os.makedirs(self.other)
        st = ic.Store(self.data)
        with st.tx() as db:
            db["welcomed"] = "2026-11-01T00:00:00+00:00"

    def env(self, folder, **kw):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": NOW, "CLAUDE_PROJECT_DIR": folder,
                    "CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "cfg"),
                    "ISSUE_TRACKER_AUTOALLOW": "0", "PATH": F.tool_path(self.bin)})
        env.update(F.home_env(os.path.join(self.tmp, "home")))
        env.update(kw)
        return env

    def hook(self, event, folder, payload=None, **kw):
        p = {"hook_event_name": event, "cwd": folder, "session_id": "S1"}
        p.update(payload or {})
        r = subprocess.run([PY, HOOK, event], input=json.dumps(p, ensure_ascii=False), capture_output=True, text=True, encoding="utf-8",
                           env=self.env(folder, **kw), timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout) if r.stdout.strip() else {}

    def start(self, folder, **kw):
        o = self.hook("SessionStart", folder, {"source": "startup"}, **kw)
        return o.get("systemMessage") or "", ((o.get("hookSpecificOutput") or {}).get("additionalContext") or "")

    def connect_md(self):
        md = os.path.join(self.tmp, "md")
        F.md_folder(md)
        registry.save_connection(self.data, md, {"kind": "md_folder", "cfg": {"dir": os.path.join(md, "issues")},
                                                 "how": "asked"})
        return md

    def connect_todo(self):
        td = os.path.join(self.tmp, "todo")
        F.todo_file(td)
        registry.save_connection(self.data, td, {"kind": "todo_file", "cfg": {"file": os.path.join(td, "TODO.md")},
                                                 "how": "asked"})
        return td

    def connect_gh(self, cache_at=None):
        gh = os.path.join(self.tmp, "ghapp")
        os.makedirs(gh)
        cfg = {"repo": "demo/app"}
        registry.save_connection(self.data, gh, {"kind": "github_issues", "cfg": cfg, "how": "asked"})
        if cache_at is not None:
            res = github_issues.read(cfg, "2026-11-30", runner=lambda argv: json.dumps(GH_ROWS))
            registry.write_json(CN.cache_path(self.data, cfg), {"v": 1, "repo": "demo/app", "at": cache_at,
                                                               "records": res["records"], "warnings": []})
        return gh, cfg

    def cli(self, args, folder, **kw):
        return subprocess.run([PY, CLI] + args, capture_output=True, text=True, encoding="utf-8", env=self.env(folder, **kw), cwd=folder,
                              timeout=30)

    def server(self, folder, msgs, **kw):
        p = subprocess.run([PY, SERVER], input="\n".join(json.dumps(m, ensure_ascii=False) for m in msgs) + "\n",
                           capture_output=True, text=True, encoding="utf-8", env=self.env(folder, **kw), cwd=folder, timeout=30)
        return [json.loads(l) for l in p.stdout.splitlines() if l.strip()]

    def view(self, folder, all_=False):
        out = self.server(folder, [{"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                    "params": {"name": "issue_list", "arguments": {"view": True, "all": all_}}}])
        return out[0]["result"]["content"][0]["text"]

    def stamp(self, at):
        return time.strftime("%m-%d %H:%M", time.localtime(at))


class FirstLine(Base):
    def test_md_folder_issues_show_in_the_first_line_of_any_folder(self):
        self.connect_md()
        msg, _ = self.start(self.other)
        first = msg.split("\n")[0]
        self.assertTrue(first.startswith("이슈 추적기: 잊혀져가는 1"), first)
        self.assertIn("md: 로그인 오류 고치기(잊혀져가는 10일)", first)

    def test_dates_moved_later_make_it_forgotten(self):
        """같은 묶음을 날짜만 옮기면 같은 한 규칙(judge)대로 잊혀진으로 넘어간다."""
        self.connect_md()
        first = self.start(self.other, ISSUE_TRACKER_NOW=LATER)[0].split("\n")[0]
        self.assertTrue(first.startswith("이슈 추적기: 잊혀진 2"), first)
        self.assertIn("로그인 오류 고치기(잊혀진 22일)", first)

    def test_todo_file_items_show_too(self):
        self.connect_todo()
        first = self.start(self.other)[0].split("\n")[0]
        self.assertIn("todo: 오래된 일(잊혀진", first)

    def test_plugin_and_connected_items_share_one_line_and_counts(self):
        st = ic.Store(self.data)
        with st.tx() as db:
            ic.new_issue(db, "추적기 옛 일", ic.parse_t("2026-11-01T03:00:00+00:00"), proj="app")
        self.connect_md()
        first = self.start(self.other)[0].split("\n")[0]
        self.assertTrue(first.startswith("이슈 추적기: 잊혀진 1 · 잊혀져가는 1."), first)
        self.assertIn("A 추적기 옛 일(잊혀진 29일)", first)
        self.assertIn("md: 로그인 오류 고치기", first)
        self.assertEqual(sum(1 for ln in self.start(self.other)[0].split("\n") if ln.startswith("이슈 추적기: 잊혀")), 1)

    def test_pm_files_and_mindshare_folders_stay_out_of_the_first_line_but_show_in_view(self):
        """PM 결정(2026-11-30): 맡은 폴더(PM 이슈 파일·Mindshare)는 자기 자리에서 알린다. 다른 폴더 첫 줄에 섞으면 같은 잊힘이
        두 군데서 울리고 이 추적기 자기 이슈가 「외 N」 뒤로 밀린다. 그 폴더 세션은 조용히 · 보기(청할 때)에는 남긴다."""
        pm = os.path.join(self.tmp, "pm")
        F.pmcc_folder(pm, team=False)                      # PM 이슈 파일 모양(.pmcc 표시 없음) → 저절로 연결
        self.assertEqual(self.start(pm, ISSUE_TRACKER_NOW=LATER), ("", ""))
        self.assertEqual((registry.get_connection(self.data, pm) or {}).get("how"), "auto")
        self.connect_md()
        first = self.start(self.other, ISSUE_TRACKER_NOW=LATER)[0].split("\n")[0]
        self.assertNotIn("pm: ", first)
        self.assertNotIn("메인 일", first)
        self.assertTrue(first.startswith("이슈 추적기: 잊혀진 2."), first)  # md 둘만 센다
        self.assertIn("md: 로그인 오류 고치기", first)
        self.assertIn("메인 일", self.view(self.other, all_=True))

    def test_headless_sessions_do_not_read_connected_places(self):
        self.connect_md()
        self.connect_gh()
        msg, _ = self.start(self.other, CLAUDE_CODE_ENTRYPOINT="sdk-cli")
        self.assertNotIn("로그인 오류", msg)
        time.sleep(0.5)
        self.assertFalse(os.path.exists(os.path.join(self.data, CN.REMOTE_DIR)))


class GitHubCopy(Base):
    @F.posix_only("가짜 gh 는 #!/bin/sh 대본이다(윈도우는 확장자 없는 대본을 못 띄움 · 러너의 진짜 gh 가 불리면 안 됨)")
    def test_cached_copy_is_used_with_its_time(self):
        at = time.mktime((2026, 11, 28, 10, 0, 0, 0, 0, -1))
        self.connect_gh(cache_at=at)
        first = self.start(self.other)[0].split("\n")[0]
        self.assertIn("ghapp: #12 쿠폰 칸 고치기(잊혀진 29일)", first)
        self.assertIn("GitHub demo/app 사본 %s 기준" % self.stamp(at), first)
        cfg = {"repo": "demo/app"}                           # 오래된 사본이라 뒤에서 받기가 돈다(gh 는 실패) · 끝날 때까지 본다
        self.assertTrue(wait_for(lambda: os.path.exists(CN.try_path(self.data, cfg))))
        self.assertTrue(wait_for(lambda: not os.path.exists(CN.lock_path(self.data))))

    @F.posix_only("가짜 gh 는 #!/bin/sh 대본이다(윈도우는 확장자 없는 대본을 못 띄움 · 러너의 진짜 gh 가 불리면 안 됨)")
    def test_no_copy_says_not_yet_and_never_looks_like_an_error(self):
        self.connect_gh()
        msg, _ = self.start(self.other)
        first = msg.split("\n")[0]
        self.assertIn("GitHub demo/app 아직 못 받음", first)
        for w in BAD_WORDS:
            self.assertNotIn(w, msg)
        self.assertTrue(wait_for(lambda: os.path.exists(CN.try_path(self.data, {"repo": "demo/app"}))))
        self.assertTrue(wait_for(lambda: not os.path.exists(CN.lock_path(self.data))))
        self.assertFalse(os.path.exists(CN.cache_path(self.data, {"repo": "demo/app"})))   # 실패는 사본을 만들지 않음
        tried = os.path.getmtime(CN.try_path(self.data, {"repo": "demo/app"}))
        msg2, _ = self.start(self.other)
        for w in BAD_WORDS:
            self.assertNotIn(w, msg2)
        time.sleep(1.0)                                       # 방금 실패했으면 세션마다 다시 두드리지 않는다(TRY_COOLDOWN)
        self.assertEqual(os.path.getmtime(CN.try_path(self.data, {"repo": "demo/app"})), tried)
        self.assertFalse(os.path.exists(CN.lock_path(self.data)))

    @F.posix_only("가짜 gh 는 #!/bin/sh 대본이다(윈도우는 확장자 없는 대본을 못 띄움 · 러너의 진짜 gh 가 불리면 안 됨)")
    def test_slow_network_does_not_hold_the_session_and_the_copy_arrives_later(self):
        self.bin = gh_bin(self.tmp, "sleep 3\ncat <<'EOF'\n%s\nEOF\n" % json.dumps(GH_ROWS, ensure_ascii=False))
        self.connect_gh()
        t = time.time()
        self.start(self.other)
        self.assertLess(time.time() - t, 2.5)                 # gh 는 3초 걸리지만 세션 시작은 기다리지 않는다
        cache = CN.cache_path(self.data, {"repo": "demo/app"})
        self.assertTrue(wait_for(lambda: os.path.exists(cache)))
        self.assertTrue(wait_for(lambda: not os.path.exists(CN.lock_path(self.data))))
        F.assert_mode(self, cache, 0o600)
        first = self.start(self.other)[0].split("\n")[0]
        self.assertIn("#12 쿠폰 칸 고치기", first)
        self.assertIn("GitHub demo/app 사본", first)

    @F.posix_only("가짜 gh 는 #!/bin/sh 대본이다(윈도우는 확장자 없는 대본을 못 띄움 · 러너의 진짜 gh 가 불리면 안 됨)")
    def test_failed_refresh_keeps_the_old_copy(self):
        at = time.time() - 3600                              # 한 시간 전 사본: 새로 받을 때가 됐다
        _, cfg = self.connect_gh(cache_at=at)
        before = F.read(CN.cache_path(self.data, cfg), "rb")
        self.start(self.other)
        self.assertTrue(wait_for(lambda: os.path.exists(CN.try_path(self.data, cfg))))
        self.assertTrue(wait_for(lambda: not os.path.exists(CN.lock_path(self.data))))
        self.assertEqual(F.read(CN.cache_path(self.data, cfg), "rb"), before)
        self.assertIn("사본 %s 기준" % self.stamp(at), self.start(self.other)[0])

    def test_refresh_gives_up_at_its_time_limit(self):
        """새로 받기에도 시간 상한이 있다 — 걸린 gh 가 뒤에서 끝없이 남지 않는다."""
        self.assertLessEqual(CN.FETCH_TIMEOUT, 30)
        calls = []

        def runner(argv, timeout):
            calls.append(timeout)
            raise subprocess.TimeoutExpired(argv, timeout)
        cfg = {"repo": "demo/app"}
        registry.save_connection(self.data, self.other, {"kind": "github_issues", "cfg": cfg, "how": "asked"})
        CN.refresh_all(self.data, runner=runner)
        self.assertEqual(calls, [CN.FETCH_TIMEOUT])
        self.assertFalse(os.path.exists(CN.cache_path(self.data, cfg)))
        self.assertTrue(os.path.exists(CN.try_path(self.data, cfg)))


class ThisFolder(Base):
    def test_session_in_a_connected_folder_shows_its_issues_and_how_to_write(self):
        md = self.connect_md()
        msg, ctx = self.start(md)
        self.assertTrue(msg.split("\n")[0].startswith("이슈 추적기: 잊혀져가는 1"), msg)
        self.assertIn("로그인 오류 고치기", ctx)
        self.assertIn("issues/", ctx)
        self.assertIn("status: open", ctx)
        self.assertNotIn("issue_new", ctx)

    def test_refusal_says_where_and_how_to_write_md(self):
        md = self.connect_md()
        p = self.cli(["new", "새 일"], md)
        self.assertEqual(p.returncode, 2)
        self.assertIn("issues/", p.stderr)
        self.assertIn("title:", p.stderr)
        self.assertIn("status: open", p.stderr)

    def test_refusal_says_where_and_how_to_write_todo_and_github(self):
        td = self.connect_todo()
        self.assertIn("- [ ]", self.cli(["new", "새 일"], td).stderr)
        self.assertIn("TODO.md", self.cli(["new", "새 일"], td).stderr)
        gh, _ = self.connect_gh()
        err = self.cli(["new", "새 일"], gh).stderr
        self.assertIn("demo/app", err)
        self.assertIn("gh issue create", err)

    def test_hook_refusal_reason_carries_the_how_to(self):
        md = self.connect_md()
        o = self.hook("PreToolUse", md, {"tool_name": ic.TOOL_PREFIX + "issue_new", "tool_input": {}})
        self.assertIn("status: open", o["hookSpecificOutput"]["permissionDecisionReason"])


class View(Base):
    def test_view_in_the_connected_folder_lists_its_issues(self):
        md = self.connect_md()
        v = self.view(md)
        self.assertIn("이슈 폴더(md 파일)", v)
        self.assertIn("로그인 오류 고치기", v)
        self.assertIn("잊혀져가는 10일", v)

    def test_view_elsewhere_counts_other_connected_folders_and_all_lists_them(self):
        self.connect_md()
        v = self.view(self.other)
        self.assertNotIn("로그인 오류 고치기", v)                # 다른 폴더 제목은 청할 때만(모델에 들어가는 글)
        self.assertIn("연결된 다른 폴더 1곳", v)
        self.assertIn("로그인 오류 고치기", self.view(self.other, all_=True))
        self.assertIn("로그인 오류 고치기", self.cli(["view"], self.other).stdout)

    def test_view_shows_the_github_copy_time_or_not_yet(self):
        at = time.mktime((2026, 11, 28, 10, 0, 0, 0, 0, -1))
        gh, _ = self.connect_gh(cache_at=at)
        v = self.view(gh)
        self.assertIn("#12 쿠폰 칸 고치기", v)
        self.assertIn("사본 %s 기준" % self.stamp(at), v)
        os.unlink(CN.cache_path(self.data, {"repo": "demo/app"}))
        self.assertIn("아직 못 받음", self.view(gh))

    def test_model_list_in_the_connected_folder_has_its_issues(self):
        md = self.connect_md()
        out = self.server(md, [{"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                "params": {"name": "issue_list", "arguments": {}}}])
        self.assertIn("로그인 오류 고치기", out[0]["result"]["content"][0]["text"])

    def test_terminal_notice_has_connected_items(self):
        self.connect_md()
        self.assertIn("md: 로그인 오류 고치기", self.cli(["notice"], self.other).stdout)


LOGIN_ERR = 'echo "To get started with GitHub CLI, please run:  gh auth login" >&2\nexit 4\n'   # gh 2.93 실측(빈 설정 폴더)
NET_ERR = 'echo \'Post "https://api.github.com/graphql": dial tcp 127.0.0.1:9: connect: connection refused\' >&2\nexit 1\n'


class GitHubWhy(Base):
    """팀원 초대 전 재검증(2026-11-30) 결함 4: gh 가 계속 실패하면 「아직 못 받음」만 매 세션 떠서 로그인이 안 된 것인지 아직 안
    받은 것인지 구별할 수 없었다. 받는 쪽이 아는 만큼 까닭을 한 마디 붙인다(오류처럼 보이는 낱말은 쓰지 않는다)."""

    def refreshed_once(self, cfg):
        self.assertTrue(wait_for(lambda: "why" in registry.read_json(CN.try_path(self.data, cfg), {})))
        self.assertTrue(wait_for(lambda: not os.path.exists(CN.lock_path(self.data))))

    @F.posix_only("가짜 gh 는 #!/bin/sh 대본이다(윈도우는 확장자 없는 대본을 못 띄움 · 러너의 진짜 gh 가 불리면 안 됨)")
    def test_not_logged_in_is_told_with_the_way_out(self):
        self.bin = gh_bin(self.tmp, LOGIN_ERR)
        gh, cfg = self.connect_gh()
        self.start(self.other)
        self.refreshed_once(cfg)
        msg, _ = self.start(self.other)
        first = msg.split("\n")[0]
        self.assertIn("GitHub demo/app 아직 못 받음(gh 로그인 안 됨", first)
        self.assertIn("gh auth login", first)
        for w in BAD_WORDS:
            self.assertNotIn(w, msg)
        self.assertIn("gh 로그인 안 됨", self.view(gh))
        self.assertNotIn("다음 세션부터 보입니다", self.view(gh))        # 로그인 전에는 다음 세션에도 안 보인다
        self.assertIn("gh 로그인 안 됨", self.start(gh)[1])               # 그 폴더의 Claude 도 까닭을 안다

    @F.posix_only("가짜 gh 는 #!/bin/sh 대본이다(윈도우는 확장자 없는 대본을 못 띄움 · 러너의 진짜 gh 가 불리면 안 됨)")
    def test_network_trouble_is_told(self):
        self.bin = gh_bin(self.tmp, NET_ERR)
        _, cfg = self.connect_gh()
        self.start(self.other)
        self.refreshed_once(cfg)
        self.assertIn("아직 못 받음(네트워크 연결 안 됨)", self.start(self.other)[0].split("\n")[0])

    @F.posix_only("가짜 gh 는 #!/bin/sh 대본이다(윈도우는 확장자 없는 대본을 못 띄움 · 러너의 진짜 gh 가 불리면 안 됨)")
    def test_old_copy_with_a_failed_refresh_says_why_it_is_old(self):
        at = time.time() - 3600
        self.bin = gh_bin(self.tmp, LOGIN_ERR)
        _, cfg = self.connect_gh(cache_at=at)
        self.start(self.other)
        self.refreshed_once(cfg)
        msg = self.start(self.other)[0]
        self.assertIn("사본 %s 기준" % self.stamp(at), msg)
        self.assertIn("gh 로그인 안 됨", msg)

    def test_reasons_by_kind_and_a_good_copy_clears_it(self):
        cfg = {"repo": "demo/app"}
        registry.save_connection(self.data, self.other, {"kind": "github_issues", "cfg": cfg, "how": "asked"})
        cases = ((CN.GhFailed(4, "To get started with GitHub CLI, please run:  gh auth login"), "로그인"),
                 (CN.GhFailed(1, "HTTP 401: Bad credentials (https://api.github.com/graphql)"), "로그인"),
                 (CN.GhFailed(1, "GraphQL: Could not resolve to a Repository with the name 'demo/app'. (repository)"), "접근"),
                 (CN.GhFailed(1, "HTTP 403: Resource not accessible by integration"), "접근"),
                 (CN.GhFailed(1, 'Post "https://api.github.com/graphql": dial tcp: lookup api.github.com: no such host'), "네트워크"),
                 (CN.GhFailed(1, "error connecting to api.github.com"), "네트워크"),
                 (CN.GhFailed(1, "GraphQL: API rate limit exceeded for user ID 1."), "한도"),
                 (subprocess.TimeoutExpired(["gh"], 20), "시간"),
                 (FileNotFoundError(2, "No such file or directory: 'gh'"), "gh 명령 없음"),
                 (CN.GhFailed(7, "무엇인지 모를 글"), "종료 코드 7"))
        for exc, word in cases:
            os.unlink(CN.try_path(self.data, cfg)) if os.path.exists(CN.try_path(self.data, cfg)) else None

            def runner(argv, timeout, e=exc):
                raise e
            CN.refresh_all(self.data, runner=runner)
            why = CN.groups(self.data, "2026-11-30")[0]["why"]
            self.assertIn(word, why or "", (exc, why))
            for w in BAD_WORDS:
                self.assertNotIn(w, why)
        os.unlink(CN.try_path(self.data, cfg))
        CN.refresh_all(self.data, runner=lambda argv, timeout: "not json")
        self.assertIn("모양", CN.groups(self.data, "2026-11-30")[0]["why"])
        os.unlink(CN.try_path(self.data, cfg))
        CN.refresh_all(self.data, runner=lambda argv, timeout: json.dumps(GH_ROWS))
        g = CN.groups(self.data, "2026-11-30")[0]
        self.assertIsNone(g["why"])
        self.assertFalse(g["missing"])


    def test_reason_only_when_the_failed_try_is_newer_than_the_copy(self):
        cfg = {"repo": "demo/app"}
        registry.save_connection(self.data, self.other, {"kind": "github_issues", "cfg": cfg, "how": "asked"})
        registry.write_json(CN.try_path(self.data, cfg), {"at": 100.0, "why": "login", "rc": 4})
        res = github_issues.read(cfg, "2026-11-30", runner=lambda argv: json.dumps(GH_ROWS))
        registry.write_json(CN.cache_path(self.data, cfg), {"v": 1, "repo": "demo/app", "at": 200.0,
                                                           "records": res["records"], "warnings": []})
        self.assertIsNone(CN.groups(self.data, "2026-11-30")[0]["why"])          # 사본이 더 새것: 옛 까닭은 안 붙인다
        registry.write_json(CN.try_path(self.data, cfg), {"at": 300.0, "why": "login", "rc": 4})
        self.assertIn("로그인", CN.groups(self.data, "2026-11-30")[0]["why"])


class QuietFoldersAreNotRead(Base):
    """재검증 앞 회차 발견: 맡은 폴더(PM 이슈 파일·Mindshare)의 파일을 다른 폴더 세션 시작마다 읽고 버렸다(첫 줄에는 안 섞으므로
    읽는 시간만 들었다). 훅이 첫 줄 묶음을 만들 때는 맡은 폴더를 아예 읽지 않는다. 보기(청할 때)는 그대로 읽는다."""

    def test_groups_for_the_first_line_skip_quiet_kinds_but_view_reads_them(self):
        from unittest import mock
        pm = os.path.join(self.tmp, "pm")
        F.pmcc_folder(pm, team=False)
        registry.save_connection(self.data, pm, {"kind": "pmcc_files", "cfg": {"root": pm}, "how": "auto"})
        md = self.connect_md()
        seen = []
        real = dict(CN.KINDS)
        stub = {k: mock.Mock(read=(lambda cfg, today, k=k: (seen.append(k), real[k].read(cfg, today))[1])) for k in real}
        with mock.patch.dict(CN.KINDS, stub):
            gs = CN.groups(self.data, "2026-11-30", skip_quiet=True)
            self.assertEqual(seen, ["md_folder"])
            self.assertEqual([g["kind"] for g in gs], ["md_folder"])
            del seen[:]
            CN.groups(self.data, "2026-11-30")
            self.assertEqual(sorted(seen), ["md_folder", "pmcc_files"])
        self.assertTrue(md)

    def test_terminal_notice_leaves_out_quiet_folders(self):
        pm = os.path.join(self.tmp, "pm")
        F.pmcc_folder(pm, team=False)
        registry.save_connection(self.data, pm, {"kind": "pmcc_files", "cfg": {"root": pm}, "how": "auto"})
        self.connect_md()
        out = self.cli(["notice"], self.other, ISSUE_TRACKER_NOW=LATER).stdout
        self.assertIn("md: 로그인 오류 고치기", out)
        self.assertNotIn("메인 일", out)

    @F.posix_only("os.mkfifo(이름 붙은 관)가 윈도우 파이썬에 없다")
    def test_session_start_elsewhere_never_opens_a_quiet_folder(self):
        """맡은 폴더 장부 자리에 FIFO 를 둔다 — 열면 그 자리에서 멈춘다. 훅이 제시간에 끝나면 안 연 것이다."""
        fifo = os.path.join(self.tmp, "ledger.sqlite")
        os.mkfifo(fifo)
        ms = os.path.join(self.tmp, "ms")
        os.makedirs(ms)
        registry.save_connection(self.data, ms, {"kind": "mindshare_ledger", "cfg": {"db": fifo}, "how": "auto"})
        self.connect_md()
        p = {"hook_event_name": "SessionStart", "cwd": self.other, "session_id": "S1", "source": "startup"}
        r = subprocess.run([PY, HOOK, "SessionStart"], input=json.dumps(p), capture_output=True, text=True, encoding="utf-8",
                           env=self.env(self.other), timeout=8)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("md: 로그인 오류 고치기", json.loads(r.stdout)["systemMessage"].split("\n")[0])


if __name__ == "__main__":
    unittest.main()
