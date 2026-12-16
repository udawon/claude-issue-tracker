"""맥 이슈 창 시험 — 창 본체가 플러그인 안에 있고, 세션을 열 때 저절로 뜨고, 이미 떠 있으면 하나 더 띄우지 않는다.

범용 이슈 추적기 「이슈 창 넣기」(2026-12-01 · 원님 「스티키 대시보드가 떠야하지 않아? 그게 중요한건데」).
지킬 것:
  AutoOpenRules     맥 · 사람이 연 세션(새로 열기 · 이어 열기)에서만 저절로 띄운다. 헤드리스 · 담당 세션 · 대화 요약 · /clear ·
                    끄는 스위치(ISSUE_TRACKER_WINDOW) · 시험용 기록 자리(ISSUE_TRACKER_DATA)에서는 안 띄운다
  FindingTheWindow  「떠 있나」는 이 사용자의 osascript 가운데 issue_window.js 를 돌리는 것으로 본다(PMCC 켜는 대본으로 뜬 창 포함)
  Launching         띄울 때 플러그인 창 본체 · 플러그인 창 입구(feed.py) · 그 설치본 기록 자리를 준다 · 떠 있으면 안 띄운다 ·
                    명령으로 부르면 앞으로 꺼낸다 · 두 개를 거의 동시에 불러도 하나만 띄운다 · 맥이 아니면 한 줄 안내
  HookStartsTheWindow  훅은 띄우는 일을 따로 떼어 맡기고 곧바로 돌아온다(세션 시작을 늦추지 않는다)
  WindowCommand     /issue-tracker:window · 도구 issue_window · 터미널 window
  FeedPin           창의 탭 고정·풀기(feed.py --set-pin)
  WindowFilesAndDocs  창 파일이 플러그인 안에 있음 · 설명서에 「이슈 창」 절
  MoveCount         창을 치운·다시 부른 횟수 기록을 날마다 센다(issue-tracker window --count · 2026-12-10 가장자리 띠 · 이 이슈가 끝났는지 재는 숫자)
  WindowFilesAndDocs 에 덧붙임: 최소화 칸 그림(아이콘 시안 C) · 띠·초점 고침의 배선
시험은 진짜 창을 띄우지 않는다: 띄우는 함수를 바꿔 끼우거나, ISSUE_TRACKER_WINDOW_DRY 로 띄울 명령만 적게 한다.
"""
import json
import os
import subprocess
import sys
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "lib", "connect"))

import support  # noqa: E402  임시 폴더는 여기서만(시험이 끝나면 지움)

HOOK = os.path.join(PLUGIN, "hooks", "hook.py")
SERVER = os.path.join(PLUGIN, "mcp", "server.py")
CLI = os.path.join(PLUGIN, "bin", "issue-tracker")
FEED = os.path.join(PLUGIN, "lib", "connect", "feed.py")
JS = os.path.join(PLUGIN, "window", "issue_window.js")
HTML = os.path.join(PLUGIN, "window", "issue_window.html")
PY = sys.executable
NOW = "2026-11-20T03:00:00+00:00"


def wl():
    import window_launch
    return window_launch


def base_env(data, **kw):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
    env.update({"ISSUE_TRACKER_DATA": data, "ISSUE_TRACKER_NOW": NOW})
    env.update(kw)
    return env


def read_lines(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [json.loads(l) for l in fh if l.strip()]


class AutoOpenRules(unittest.TestCase):
    def skip(self, payload, env=None, platform="darwin"):
        return wl().auto_skip(payload, env or {}, platform=platform)

    def test_a_human_session_on_a_mac_opens_it(self):
        for src in ("startup", "resume", None):
            p = {"session_id": "s1"} if src is None else {"session_id": "s1", "source": src}
            self.assertEqual(self.skip(p), "", src)

    def test_machine_sessions_never_open_it(self):
        for ep in ("sdk-cli", "sdk-py", "sdk-ts", "mcp", "local-agent", "claude-code-github-action"):
            self.assertEqual(self.skip({"source": "startup"}, {"CLAUDE_CODE_ENTRYPOINT": ep}), "headless", ep)
        self.assertEqual(self.skip({"source": "startup", "agent_type": "builder"}), "agent")
        self.assertEqual(self.skip({"source": "startup", "agent_id": "a1"}), "agent")
        for src in ("compact", "clear"):              # 같은 세션이 이어지는 것 — 사람이 닫은 창을 다시 띄우지 않는다
            self.assertEqual(self.skip({"source": src}), "same-session", src)

    def test_the_switch_turns_it_off(self):
        for off in ("0", "false", "off", "no", " OFF ", "No"):
            self.assertEqual(self.skip({"source": "startup"}, {"ISSUE_TRACKER_WINDOW": off}), "off", repr(off))
        for on in ("1", "true", "", "yes"):
            self.assertEqual(self.skip({"source": "startup"}, {"ISSUE_TRACKER_WINDOW": on}), "", repr(on))

    def test_a_test_record_folder_does_not_open_it_unless_asked(self):
        """시험은 모두 ISSUE_TRACKER_DATA 로 기록 자리를 따로 준다 — 시험이 개발자 맥에 진짜 창을 띄우지 않게."""
        self.assertEqual(self.skip({"source": "startup"}, {"ISSUE_TRACKER_DATA": "/x"}), "test-data")
        self.assertEqual(self.skip({"source": "startup"}, {"ISSUE_TRACKER_DATA": "/x", "ISSUE_TRACKER_WINDOW": "1"}), "")

    def test_not_a_mac_is_the_last_reason(self):
        self.assertEqual(self.skip({"source": "startup"}, platform="linux"), "not-mac")
        self.assertEqual(self.skip({"source": "startup"}, platform="win32"), "not-mac")
        self.assertEqual(self.skip({"source": "startup"}, {"ISSUE_TRACKER_WINDOW": "0"}, platform="linux"), "off")
        self.assertEqual(self.skip({"source": "compact"}, platform="linux"), "same-session")


class FindingTheWindow(unittest.TestCase):
    PS = "  101 osascript\n  102 osascript\n  103 python3\n  104 vim\n  105 osascript\n  106 osascript\n"
    WORDS = {
        101: ["/usr/bin/osascript", "-l", "JavaScript", "/Users/x/PMCC/command-center/sticky/issue_window.js",
              "--root", "/Users/x/PMCC", "--state", "/Users/x/PMCC/command-center/state"],        # PMCC 켜는 대본으로 뜬 창
        102: ["/usr/bin/osascript", "-l", "JavaScript", "/tmp/iw-js-test/driver.js", "same_content"],   # 창 시험
        103: ["python3", "/x/issue_window.js"],
        104: ["vim", "issue_window.js"],
        105: ["osascript", "-l", "JavaScript", "/a b/plugins/cache/m/issue-tracker/1/window/issue_window.js", "--root",
              "/w"],                                                                                  # 플러그인 창(공백 든 경로)
        106: ["/usr/bin/osascript", "-e", "display notification \"issue_window.js\""],
    }

    def test_pmcc_and_plugin_windows_both_count_and_nothing_else(self):
        got = wl().list_windows(_ps=lambda: self.PS, _words=self.WORDS.get, _me=999)
        self.assertEqual(got, [101, 105])

    def test_own_process_is_not_a_window(self):
        self.assertEqual(wl().list_windows(_ps=lambda: self.PS, _words=self.WORDS.get, _me=101), [105])

    def test_unreadable_words_fall_back_to_the_command_line(self):
        cmd = {101: "/usr/bin/osascript -l JavaScript /p/issue_window.js --root /p", 102: "osascript /tmp/driver.js"}
        got = wl().list_windows(_ps=lambda: "101 osascript\n102 osascript\n", _words=lambda pid: None,
                                _command=cmd.get, _me=999)
        self.assertEqual(got, [101])

    def test_when_ps_fails_the_pid_file_is_used(self):
        state = support.tmpdir("it-win-", self)
        with open(os.path.join(state, "issue_window.pid"), "w", encoding="utf-8") as fh:
            json.dump({"pid": 101}, fh)
        alive = lambda pid: pid == 101
        self.assertEqual(wl().running(state, _list=lambda: None, _alive=alive, _words=self.WORDS.get), [101])
        self.assertEqual(wl().running(state, _list=lambda: None, _alive=lambda pid: False, _words=self.WORDS.get), [])
        self.assertEqual(wl().running(state, _list=lambda: None, _alive=alive, _words=lambda pid: ["vim", "x"]), [])

    def test_real_ps_answers_on_this_machine(self):
        """진짜 ps 로 한 번 — 목록이 돌아오고(None 아님) 이 시험 프로세스는 창이 아니다."""
        got = wl().list_windows()
        if sys.platform == "darwin":
            self.assertIsInstance(got, list)
            self.assertNotIn(os.getpid(), got)


class _Proc:
    def __init__(self, pid, rc=None):
        self.pid, self._rc = pid, rc

    def poll(self):
        return self._rc


class Launching(unittest.TestCase):
    def setUp(self):
        self.tmp = support.tmpdir("it-win-", self)
        self.data = os.path.join(self.tmp, "data")
        self.root = os.path.join(self.tmp, "my app")
        os.makedirs(self.root)
        self.lock = os.path.join(self.tmp, "w.lock")
        self.spawned, self.shown = [], []

    def spawn_ok(self, cmd, log_path):
        self.spawned.append(cmd)
        state = cmd[cmd.index("--state") + 1]
        pid = 40000 + len(self.spawned)
        with open(os.path.join(state, "issue_window.pid"), "w", encoding="utf-8") as fh:
            json.dump({"pid": pid}, fh)
        return _Proc(pid)

    def launch(self, **kw):
        kw.setdefault("_list", lambda: [])
        kw.setdefault("_spawn", self.spawn_ok)
        kw.setdefault("_show_to", lambda target=None: self.shown.append(target))
        kw.setdefault("_lock", self.lock)
        kw.setdefault("platform", "darwin")
        kw.setdefault("env", {})
        return wl().launch(self.data, self.root, **kw)

    @support.posix_only("맥 창 띄우기의 잠금(fcntl)·osascript 까지 간다 · 윈도우 창은 아직 없다(2단계)")
    def test_spawns_the_plugin_window_with_its_own_feed_and_record(self):
        code, text = self.launch(auto=True)
        self.assertEqual(code, 0, text)
        self.assertEqual(len(self.spawned), 1)
        cmd = self.spawned[0]
        self.assertEqual(cmd[:4], ["/usr/bin/osascript", "-l", "JavaScript", JS])
        opt = dict(zip(cmd[4::2], cmd[5::2]))
        self.assertEqual(opt["--root"], self.root)
        self.assertEqual(opt["--html"], HTML)
        self.assertEqual(opt["--tree"], FEED)
        self.assertEqual(opt["--data"], self.data)                       # 창 입구가 이 설치본 기록을 읽게
        self.assertEqual(opt["--state"], os.path.join(self.data, "window"))
        self.assertEqual(opt["--python"], sys.executable)
        self.assertEqual(os.stat(os.path.join(self.data, "window")).st_mode & 0o777, 0o700)
        self.assertIn("띄웠", text)

    @support.posix_only("맥 창 띄우기의 잠금(fcntl)·osascript 까지 간다 · 윈도우 창은 아직 없다(2단계)")
    def test_already_up_at_session_start_does_nothing(self):
        code, text = self.launch(auto=True, _list=lambda: [777])
        self.assertEqual((code, self.spawned, self.shown), (0, [], []))
        self.assertIn("이미 떠 있", text)

    @support.posix_only("맥 창 띄우기의 잠금(fcntl)·osascript 까지 간다 · 윈도우 창은 아직 없다(2단계)")
    def test_already_up_from_the_command_brings_it_forward(self):
        code, text = self.launch(auto=False, _list=lambda: [777], _words=lambda pid: None)
        self.assertEqual((code, self.spawned, self.shown), (0, [], [None]), "폴더를 못 읽는 창이면 대상 없이(옛 동작)")
        self.assertIn("앞으로 꺼냈", text)

    @support.posix_only("맥 창 띄우기의 잠금(fcntl)·osascript 까지 간다 · 윈도우 창은 아직 없다(2단계)")
    def test_bring_to_front_reaches_only_the_window_of_this_folder(self):
        """반증 2026-12-10: 「앞으로 꺼내기」가 대상 폴더 없이 나가 떠 있는 모든 창(PMCC 창 포함)의 접힌 띠가 함께 펴졌다.
        이 폴더의 창이 떠 있으면 그 창만(창은 알림 글이 자기 폴더와 같을 때만 반응한다 · 옛 판 창도 같은 규칙)."""
        other = os.path.join(self.tmp, "pmcc")
        words = {801: self.words_of(JS, FEED, root=self.root), 802: self.words_of(JS, FEED, root=other)}
        code, text = self.launch(auto=False, _list=lambda: [801, 802], _words=words.get)
        self.assertEqual((code, self.spawned), (0, []))
        self.assertEqual(self.shown, [self.root])
        import unicodedata
        self.shown[:] = []
        nfd = {801: self.words_of(JS, FEED, root=unicodedata.normalize("NFD", self.root + "/")), 802: words[802]}
        self.launch(auto=False, _list=lambda: [801, 802], _words=nfd.get)
        self.assertEqual(self.shown, [unicodedata.normalize("NFD", self.root)], "분해형·끝 빗금이어도 같은 폴더 · 알림 글은 그 창의 글자 그대로")

    @support.posix_only("맥 창 띄우기의 잠금(fcntl)·osascript 까지 간다 · 윈도우 창은 아직 없다(2단계)")
    def test_old_style_show_hook_without_arguments_still_works(self):
        """시험 고리 _show 는 인자 없이 부르는 옛 꼴 그대로(PMCC 저장소 시험 · chk_tab_close 가 쓴다) — 대상마다 한 번."""
        calls = []
        words = {801: self.words_of(JS, FEED, root=self.root)}
        code, text = wl().launch(self.data, self.root, _list=lambda: [801], _words=words.get, _show=lambda: calls.append(1),
                                 _lock=self.lock, platform="darwin", env={})
        self.assertEqual((code, calls), (0, [1]))

    @support.posix_only("맥 창 띄우기의 잠금(fcntl)·osascript 까지 간다 · 윈도우 창은 아직 없다(2단계)")
    def test_bring_to_front_from_another_folder_still_reaches_the_open_windows(self):
        """창은 사용자마다 하나라서, 이 폴더의 창이 없으면 떠 있는 창을 꺼낸다(옛 동작) — 창마다 제 폴더 글로 보내 그 창만 반응한다."""
        a, b = os.path.join(self.tmp, "a"), os.path.join(self.tmp, "b")
        words = {801: self.words_of(JS, FEED, root=a), 802: self.words_of(JS, FEED, root=b)}
        self.launch(auto=False, _list=lambda: [801, 802], _words=words.get)
        self.assertEqual(sorted(self.shown), sorted([a, b]))
        self.shown[:] = []
        self.launch(auto=False, _list=lambda: [801, 803], _words={801: words[801], 803: None}.get)
        self.assertEqual(self.shown, [None], "폴더를 못 읽는 창이 섞이면 대상 없이(옛 동작)")

    def test_not_a_mac_says_one_line_and_does_not_fail(self):
        code, text = self.launch(platform="linux")
        self.assertEqual((code, self.spawned), (0, []))
        self.assertIn("맥에서만", text)
        self.assertEqual(len(text.splitlines()), 1)

    @support.posix_only("맥 창 띄우기의 잠금(fcntl)·osascript 까지 간다 · 윈도우 창은 아직 없다(2단계)")
    def test_a_window_that_dies_at_start_is_reported_with_the_log(self):
        code, text = self.launch(_spawn=lambda cmd, log: self.spawned.append(cmd) or _Proc(1, rc=1), wait=2)
        self.assertEqual(code, 1)
        self.assertIn("issue_window.log", text)

    @support.posix_only("맥 창 띄우기의 잠금(fcntl)·osascript 까지 간다 · 윈도우 창은 아직 없다(2단계)")
    def test_two_launchers_at_once_open_one_window(self):
        """두 세션을 거의 같이 열어도 하나만 — 잠금 안에서 「떠 있나」와 띄우기를 한다."""
        up = []

        def slow_spawn(cmd, log):
            time.sleep(0.3)
            up.append(1)
            return self.spawn_ok(cmd, log)
        ths = [threading.Thread(target=self.launch, kwargs={"auto": True, "_list": lambda: list(up), "_spawn": slow_spawn})
               for _ in range(2)]
        for t in ths:
            t.start()
        for t in ths:
            t.join(30)
        self.assertEqual(len(self.spawned), 1)

    def test_dry_run_writes_the_command_instead(self):
        dry = os.path.join(self.tmp, "dry.jsonl")
        code, _ = self.launch(env={"ISSUE_TRACKER_WINDOW_DRY": dry}, _spawn=None)
        self.assertEqual(code, 0)
        lines = read_lines(dry)
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["kind"], "window")
        self.assertIn(JS, lines[0]["argv"])

    def words_of(self, js, tree, state="/s", root="/w"):
        return ["/usr/bin/osascript", "-l", "JavaScript", js, "--root", root, "--state", state, "--html",
                os.path.join(os.path.dirname(js), "issue_window.html"), "--tree", tree, "--python", "/usr/bin/python3"]

    @support.posix_only("맥 창 띄우기의 잠금(fcntl)·osascript 까지 간다 · 윈도우 창은 아직 없다(2단계)")
    def test_a_window_whose_install_folder_is_gone_is_replaced(self):
        """반증 1차 크리티컬 2: 옛 판 설치 폴더가 지워진 창이 떠 있으면 「이미 떠 있습니다」로 끝나 못 되살렸다.
        이제 그 창은 떠 있는 것으로 세지 않고 새 창을 띄우며, 옛 창에는 「입구가 있나 스스로 보라」는 알림만 보낸다(끄지 않는다)."""
        gone = os.path.join(self.tmp, "cache", "issue-tracker", "old")              # 만들지 않음 = 지워진 판
        words = {501: self.words_of(os.path.join(gone, "window", "issue_window.js"),
                                    os.path.join(gone, "lib", "connect", "feed.py"))}
        checked = []
        for auto in (True, False):
            self.spawned[:] = []
            code, text = self.launch(auto=auto, _list=lambda: [501], _words=words.get, _check=lambda: checked.append(1))
            self.assertEqual((code, len(self.spawned)), (0, 1), (auto, text))
            self.assertIn("띄웠", text)
        self.assertEqual(len(checked), 2)

    @support.posix_only("맥 창 띄우기의 잠금(fcntl)·osascript 까지 간다 · 윈도우 창은 아직 없다(2단계)")
    def test_windows_whose_files_are_alive_are_left_alone(self):
        """파일이 살아 있는 창(PMCC 대본 창 · 다른 설치본 창)은 건드리지 않고 떠 있는 것으로 센다.
        창 파일만 지워졌고 입구가 살아 있는 창(PMCC 가 창 본체를 옮긴 뒤의 PMCC 창)도 살아 있는 것으로 본다."""
        pm = os.path.join(self.tmp, "pmcc", "command-center")
        js, tree = os.path.join(pm, "sticky", "issue_window.js"), os.path.join(pm, "lib", "issue_window_feed.py")
        for f in (js, tree):
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, "w", encoding="utf-8") as fh:
                fh.write("//\n")
        cases = {601: self.words_of(js, tree), 602: self.words_of(JS, FEED),
                 603: self.words_of(os.path.join(self.tmp, "moved", "issue_window.js"), tree)}
        checked = []
        for pid in cases:
            code, text = self.launch(auto=True, _list=lambda pid=pid: [pid], _words=cases.get,
                                     _check=lambda: checked.append(1))
            self.assertEqual((code, self.spawned), (0, []), pid)
            self.assertIn("이미 떠 있", text)
        self.assertEqual(checked, [])

    @support.posix_only("맥 창 띄우기의 잠금(fcntl)·osascript 까지 간다 · 윈도우 창은 아직 없다(2단계)")
    def test_unreadable_window_words_count_as_alive(self):
        code, text = self.launch(auto=True, _list=lambda: [777], _words=lambda pid: None, _check=lambda: 1 / 0)
        self.assertEqual((code, self.spawned), (0, []))

    @support.posix_only("맥 창 띄우기의 잠금(fcntl)·osascript 까지 간다 · 윈도우 창은 아직 없다(2단계)")
    def test_another_feed_and_state_for_the_pmcc_launcher(self):
        """PMCC 켜는 대본이 이 플러그인 창 본체를 쓰는 길(창 본체 한 벌): 자료 입구와 상태 폴더만 PMCC 것으로 바꾼다.
        기록 자리(--data)는 넘기지 않고(PMCC 입구가 플러그인을 스스로 찾는다), 남의 상태 폴더 권한은 건드리지 않는다."""
        tree = os.path.join(self.tmp, "pmcc", "command-center", "lib", "issue_window_feed.py")
        state = os.path.join(self.tmp, "pmcc", "command-center", "state")
        os.makedirs(os.path.dirname(tree))
        os.makedirs(state, mode=0o755)
        os.chmod(state, 0o755)
        with open(tree, "w", encoding="utf-8") as fh:
            fh.write("# 지어낸 입구\n")
        code, text = wl().launch(None, self.root, tree=tree, state=state, _list=lambda: [], _spawn=self.spawn_ok,
                                 _show=lambda: None, _lock=self.lock, platform="darwin", env={})
        self.assertEqual(code, 0, text)
        cmd = self.spawned[0]
        opt = dict(zip(cmd[4::2], cmd[5::2]))
        self.assertEqual((opt["--tree"], opt["--state"]), (tree, state))
        self.assertNotIn("--data", opt)
        self.assertEqual(cmd[3], JS)
        self.assertEqual(os.stat(state).st_mode & 0o777, 0o755)

    def test_pmcc_launch_line_through_the_command_line(self):
        dry = os.path.join(self.tmp, "dry.jsonl")
        tree = os.path.join(self.tmp, "feed.py")
        with open(tree, "w", encoding="utf-8") as fh:
            fh.write("# 지어낸 입구\n")
        state = os.path.join(self.tmp, "st")
        lib = os.path.join(PLUGIN, "lib", "window_launch.py")
        env = base_env(os.path.join(self.tmp, "data"), ISSUE_TRACKER_WINDOW_DRY=dry, ISSUE_TRACKER_TEST_PLATFORM="darwin")
        p = subprocess.run([PY, "-I", "-B", lib, "--root", self.root, "--tree", tree, "--state", state], capture_output=True,
                           text=True, encoding="utf-8", env=env, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        argv = read_lines(dry)[0]["argv"]
        self.assertEqual(argv[argv.index("--tree") + 1], tree)
        self.assertNotIn("--data", argv)
        bad = subprocess.run([PY, "-I", "-B", lib, "--root", self.root, "--tree", tree], capture_output=True, text=True, encoding="utf-8",
                             env=env, timeout=30)
        self.assertEqual(bad.returncode, 2)                          # --tree 에는 --state 가 같이 와야 한다

    def test_missing_window_files_are_told(self):
        code, text = self.launch(_js=os.path.join(self.tmp, "none.js"))
        self.assertEqual(code, 1)
        self.assertIn("창 파일", text)


class HookStartsTheWindow(unittest.TestCase):
    def setUp(self):
        self.tmp = support.tmpdir("it-win-", self)
        self.data = os.path.join(self.tmp, "data")
        self.work = os.path.join(self.tmp, "app")
        os.makedirs(self.work)
        self.dry = os.path.join(self.tmp, "dry.jsonl")

    def hook(self, payload, **kw):
        env = base_env(self.data, ISSUE_TRACKER_WINDOW_DRY=self.dry, ISSUE_TRACKER_TEST_PLATFORM="darwin", **kw)
        payload = dict({"session_id": "s1", "cwd": self.work, "hook_event_name": "SessionStart"}, **payload)
        return subprocess.run([PY, HOOK, "SessionStart"], input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8",
                              env=env, timeout=30)

    def test_session_start_hands_the_window_to_a_separate_launcher(self):
        p = self.hook({"source": "startup"}, ISSUE_TRACKER_WINDOW="1")
        self.assertEqual(p.returncode, 0, p.stderr)
        lines = read_lines(self.dry)
        self.assertEqual(len(lines), 1, lines)
        self.assertEqual(lines[0]["kind"], "auto")
        argv = lines[0]["argv"]
        self.assertIn("--auto", argv)
        self.assertEqual(argv[argv.index("--data") + 1], self.data)
        self.assertEqual(argv[argv.index("--root") + 1], self.work)
        self.assertTrue(argv[0])
        self.assertIn("-I", argv)

    def test_project_dir_is_the_root_when_given(self):
        proj = os.path.join(self.tmp, "proj")
        os.makedirs(proj)
        self.hook({"source": "resume"}, ISSUE_TRACKER_WINDOW="1", CLAUDE_PROJECT_DIR=proj)
        argv = read_lines(self.dry)[0]["argv"]
        self.assertEqual(argv[argv.index("--root") + 1], proj)

    def test_machine_sessions_and_the_switch_hand_nothing(self):
        cases = [({"source": "startup"}, {"ISSUE_TRACKER_WINDOW": "1", "CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}),
                 ({"source": "startup", "agent_type": "builder"}, {"ISSUE_TRACKER_WINDOW": "1"}),
                 ({"source": "compact"}, {"ISSUE_TRACKER_WINDOW": "1"}),
                 ({"source": "clear"}, {"ISSUE_TRACKER_WINDOW": "1"}),
                 ({"source": "startup"}, {"ISSUE_TRACKER_WINDOW": "0"}),
                 ({"source": "startup"}, {})]                         # 시험용 기록 자리(ISSUE_TRACKER_DATA)만 있음
        for payload, kw in cases:
            p = self.hook(payload, **kw)
            self.assertEqual(p.returncode, 0)
            self.assertEqual(read_lines(self.dry), [], (payload, kw))

    def test_pm_folder_still_gets_the_window_but_no_message(self):
        """PM 폴더에서도 창은 띄운다(창은 그 폴더의 PM 이슈 파일을 보여 주는 보기) — 첫 화면 글은 여전히 없다."""
        support.pmcc_folder(self.work, team=True)
        p = self.hook({"source": "startup"}, ISSUE_TRACKER_WINDOW="1")
        self.assertEqual(p.stdout.strip(), "")
        self.assertEqual(len(read_lines(self.dry)), 1)

    def test_not_a_mac_tells_once_and_hands_nothing(self):
        env = {"ISSUE_TRACKER_WINDOW": "1", "ISSUE_TRACKER_TEST_PLATFORM": "linux"}
        p1 = subprocess.run([PY, HOOK, "SessionStart"], capture_output=True, text=True, encoding="utf-8", timeout=30,
                            input=json.dumps({"session_id": "s1", "cwd": self.work, "source": "startup"}),
                            env=base_env(self.data, ISSUE_TRACKER_WINDOW_DRY=self.dry, **env))
        p2 = subprocess.run([PY, HOOK, "SessionStart"], capture_output=True, text=True, encoding="utf-8", timeout=30,
                            input=json.dumps({"session_id": "s2", "cwd": self.work, "source": "startup"}),
                            env=base_env(self.data, ISSUE_TRACKER_WINDOW_DRY=self.dry, **env))
        m1 = json.loads(p1.stdout).get("systemMessage", "")
        self.assertIn("맥에서만", m1)
        self.assertNotIn("맥에서만", json.loads(p2.stdout or "{}").get("systemMessage", ""))
        self.assertEqual(read_lines(self.dry), [])
        with open(os.path.join(self.data, "issues.json"), encoding="utf-8") as fh:
            self.assertTrue(json.load(fh).get("window_told"))

    def test_the_hand_off_does_not_wait_for_the_launcher(self):
        """세션 시작을 늦추지 않는다: 맡긴 프로그램이 3초 돌아도 훅 쪽은 바로 끝나고, 출력 관을 물려주지 않는다
        (물려주면 Claude Code 가 그 프로그램이 끝날 때까지 기다린다)."""
        mark = os.path.join(self.tmp, "child-done")
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import window_launch as w; "
                "w.spawn_detached([sys.executable, '-c', 'import time,sys; time.sleep(3); open(sys.argv[1], \"w\").write(\"x\")', "
                "sys.argv[2]])")
        t0 = time.time()
        p = subprocess.run([PY, "-c", code, os.path.join(PLUGIN, "lib"), mark], capture_output=True, text=True, encoding="utf-8", timeout=30)
        took = time.time() - t0
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertLess(took, 2.0)
        self.assertFalse(os.path.exists(mark))
        for _ in range(60):                                   # 맡긴 프로그램은 훅이 끝난 뒤에도 끝까지 돈다
            if os.path.exists(mark):
                break
            time.sleep(0.1)
        self.assertTrue(os.path.exists(mark))


class WindowCommand(unittest.TestCase):
    def setUp(self):
        self.tmp = support.tmpdir("it-win-", self)
        self.data = os.path.join(self.tmp, "data")
        self.cwd = os.path.join(self.tmp, "my-project")
        os.makedirs(self.cwd)
        self.dry = os.path.join(self.tmp, "dry.jsonl")

    def talk(self, msgs, **kw):
        raw = "\n".join(json.dumps(m, ensure_ascii=False) for m in msgs) + "\n"
        p = subprocess.run([PY, SERVER], input=raw, capture_output=True, text=True, encoding="utf-8", env=base_env(self.data, **kw),
                           cwd=self.cwd, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return {o["id"]: o for o in (json.loads(l) for l in p.stdout.splitlines() if l.strip())}

    def test_command_file_goes_through_the_tool_and_is_user_only(self):
        with open(os.path.join(PLUGIN, "commands", "window.md"), encoding="utf-8") as fh:
            src = fh.read()
        head = src.split("---", 2)[1]
        self.assertIn("disable-model-invocation: true", head)
        self.assertNotIn("allowed-tools", head)
        self.assertNotIn("Bash", src)
        self.assertIn("mcp__plugin_issue-tracker_tracker__issue_window", src)

    def test_tool_is_listed_and_on_a_mac_starts_the_window(self):
        out = self.talk([{"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                         {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                          "params": {"name": "issue_window", "arguments": {}}}],
                        ISSUE_TRACKER_WINDOW_DRY=self.dry, ISSUE_TRACKER_TEST_PLATFORM="darwin")
        self.assertIn("issue_window", [t["name"] for t in out[1]["result"]["tools"]])
        self.assertFalse(out[2]["result"].get("isError"), out[2])
        lines = read_lines(self.dry)
        self.assertEqual([l["kind"] for l in lines], ["window"])
        argv = lines[0]["argv"]
        self.assertEqual(os.path.realpath(argv[argv.index("--root") + 1]), os.path.realpath(self.cwd))
        self.assertEqual(argv[argv.index("--data") + 1], self.data)

    def test_tool_on_another_computer_says_one_line(self):
        out = self.talk([{"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                          "params": {"name": "issue_window", "arguments": {}}}],
                        ISSUE_TRACKER_WINDOW_DRY=self.dry, ISSUE_TRACKER_TEST_PLATFORM="linux")
        self.assertFalse(out[2]["result"].get("isError"))
        self.assertIn("맥에서만", out[2]["result"]["content"][0]["text"])
        self.assertEqual(read_lines(self.dry), [])

    @support.posix_only("/bin/sh 로 훅을 띄운다(윈도우 셸 셋은 chk_windows LaunchCommands)")
    def test_the_window_tool_is_allowed_without_a_prompt_and_never_denied(self):
        import issues_core as ic
        self.assertIn("issue_window", ic.TOOL_NAMES)
        self.assertNotIn("issue_window", ic.WRITE_TOOLS)              # PM 폴더에서도 거절하지 않는다(보기와 같은 승인 창)
        env = base_env(self.data)
        p = subprocess.run(["/bin/sh", "-c", '"$0" "$1" PreToolUse', PY, HOOK], capture_output=True, text=True, encoding="utf-8",
                           input=json.dumps({"session_id": "s1", "cwd": self.cwd,
                                             "tool_name": "mcp__plugin_issue-tracker_tracker__issue_window"}),
                           env=env, timeout=30)
        self.assertNotIn("deny", p.stdout)

    def test_terminal_window_command(self):
        p = subprocess.run([PY, CLI, "window"], capture_output=True, text=True, encoding="utf-8", cwd=self.cwd, timeout=30,
                           env=base_env(self.data, ISSUE_TRACKER_WINDOW_DRY=self.dry, ISSUE_TRACKER_TEST_PLATFORM="darwin"))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([l["kind"] for l in read_lines(self.dry)], ["window"])
        p2 = subprocess.run([PY, CLI, "window"], capture_output=True, text=True, encoding="utf-8", cwd=self.cwd, timeout=30,
                            env=base_env(self.data, ISSUE_TRACKER_TEST_PLATFORM="linux"))
        self.assertEqual(p2.returncode, 0)
        self.assertIn("맥에서만", p2.stdout)


class FeedPin(unittest.TestCase):
    def run_feed(self, *args):
        return subprocess.run([PY, "-I", "-B", FEED] + list(args), capture_output=True, text=True, encoding="utf-8", timeout=30)

    def test_pin_and_unpin_from_the_window(self):
        state = os.path.join(support.tmpdir("it-win-", self), "window")
        self.assertEqual(self.run_feed("--set-pin", "abcdef0123456789", "--state", state).returncode, 0)
        with open(os.path.join(state, "issue_window_pin.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"pinned": "abcdef0123456789"})
        self.assertEqual(self.run_feed("--set-pin", "auto", "--state", state).returncode, 0)
        with open(os.path.join(state, "issue_window_pin.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"pinned": None})

    def test_bad_pin_is_refused(self):
        state = support.tmpdir("it-win-", self)
        self.assertEqual(self.run_feed("--set-pin", "../x", "--state", state).returncode, 2)
        self.assertEqual(self.run_feed("--set-pin", "abc").returncode, 2)
        self.assertFalse(os.path.exists(os.path.join(state, "issue_window_pin.json")))


class KoreanFolderRoot(unittest.TestCase):
    def test_root_handed_over_decomposed_still_finds_the_folder(self):
        """실측(2026-12-01 격리 설치): 창(osascript)이 자료 입구에 넘기는 인자는 맥 NSTask 가 분해형(NFD)으로 바꾼다.
        한글 폴더 「분기보고서」의 열쇠·이름이 훅(Claude Code 가 준 모양)과 갈려 이슈 3건이 있는데 창에 0건이 보였다."""
        import unicodedata
        tmp = support.tmpdir("it-win-", self)
        data = os.path.join(tmp, "data")
        name = unicodedata.normalize("NFC", "분기보고서")
        work = os.path.join(tmp, name)
        os.makedirs(work)
        os.makedirs(data)
        db = {"v": 1, "seq": 1, "roots": 1, "welcomed": "2026-11-01T00:00:00+00:00", "issues": {
            "1": {"n": 1, "code": "A", "title": "지어낸 일", "st": "진행", "t0": "2026-11-28T01:00:00+00:00",
                  "t1": "2026-11-28T01:00:00+00:00", "pa": None, "proj": name}}}
        with open(os.path.join(data, "issues.json"), "w", encoding="utf-8") as fh:
            json.dump(db, fh, ensure_ascii=False)
        nfd = unicodedata.normalize("NFD", os.path.realpath(work))
        self.assertNotEqual(nfd, os.path.realpath(work))
        p = subprocess.run([PY, "-I", "-B", FEED, "--root", nfd, "--data", data, "--state", os.path.join(tmp, "st"),
                            "--today", "2026-11-30"], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        meta = json.loads(p.stdout)["meta"]
        import registry
        self.assertEqual(meta["counts"]["issues"], 1)
        self.assertEqual(meta["source"]["key"], registry.folder_key(work))
        self.assertEqual(meta["source"]["folder_name"], name)


class NoRealWindowsInTests(unittest.TestCase):
    """반증 1차 크리티컬 1(2026-12-01): 전체 시험이 진짜 창을 띄웠다. 덫(checks/support.py)이 구조로 막는지 본다."""

    def test_every_check_file_loads_the_helper_that_sets_the_trap(self):
        for f in sorted(os.listdir(HERE)):
            if f.startswith("chk_") and f.endswith(".py"):
                with open(os.path.join(HERE, f), encoding="utf-8") as fh:
                    src = fh.read()
                self.assertTrue("\nimport support" in src, f)

    def test_trap_name_is_the_same_on_both_sides(self):
        self.assertEqual(support.TRAP_ENV, wl().TRAP_ENV)
        self.assertEqual(os.environ.get(support.TRAP_ENV), support.TRAP)

    def test_children_get_the_trap_even_with_an_env_made_from_scratch(self):
        p = subprocess.run([PY, "-c", "import os,sys; sys.stdout.write(os.environ.get(%r, ''))" % support.TRAP_ENV],
                           env=dict({"PATH": "/usr/bin:/bin"}, **({"SYSTEMROOT": os.environ.get("SYSTEMROOT", "")} if support.ON_WINDOWS
                                                                    else {})),  # 윈도우 파이썬은 SYSTEMROOT 없이 못 뜬다
                           capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(p.stdout, support.TRAP)

    def test_a_window_start_is_blocked_and_written_down(self):
        """덫이 있으면 창(osascript)·창 켜기(--auto)를 띄우지 않고 적는다. 이 시험은 자기 덫 파일을 따로 줘 전체 덫은 안 건드린다."""
        own = os.path.join(support.tmpdir("it-win-", self), "own-trap.jsonl")
        code = ("import sys, json; sys.path.insert(0, sys.argv[1]); import window_launch as w; "
                "a = w.spawn_window(w.window_cmd(sys.argv[2], '/tmp'), sys.argv[3]); "
                "b = w.spawn_detached([sys.executable, w.__file__, '--auto', '--data', sys.argv[2]]); "
                "c = w.spawn_detached([sys.executable, '-c', 'pass']); "
                "print(json.dumps([a.pid, b.pid, c.pid > 0]))")
        p = subprocess.run([PY, "-c", code, os.path.join(PLUGIN, "lib"), os.path.dirname(own),
                            os.path.join(os.path.dirname(own), "log.txt")], capture_output=True, text=True, encoding="utf-8", timeout=30,
                           env=dict(os.environ, **{support.TRAP_ENV: own}))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), [-1, -1, True])          # 창과 창 켜기만 막고, 다른 프로그램은 띄운다
        lines = support.trap_lines(own)
        self.assertEqual(len(lines), 2)
        self.assertIn(JS, json.loads(lines[0])["argv"])

    def test_a_test_that_tries_to_start_a_window_turns_red(self):
        class Fake(unittest.TestCase):
            def test_starts_a_window(self):
                with open(support.TRAP, "a", encoding="utf-8") as fh:      # 띄우기가 덫에 걸린 것과 같은 자국
                    fh.write(json.dumps({"argv": ["osascript", "issue_window.js"]}) + "\n")

            def test_quiet(self):
                pass
        res = unittest.TestResult()
        real = support.TRAP                     # 속 시험은 따로 둔 덫을 쓴다(이 시험 자신이 덫 자국으로 빨개지지 않게)
        support.TRAP = os.path.join(support.tmpdir("it-win-", self), "inner-trap.jsonl")
        try:
            unittest.defaultTestLoader.loadTestsFromTestCase(Fake).run(res)
        finally:
            support.TRAP = real
        self.assertEqual([str(t).split()[0] for t, _ in res.failures], ["test_starts_a_window"])
        self.assertIn("진짜 이슈 창", res.failures[0][1])


class WindowFilesAndDocs(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(*parts), encoding="utf-8") as fh:
            return fh.read()

    def test_window_body_is_inside_the_plugin(self):
        js = self.read(JS)
        self.assertEqual(js.count("⟦창 판단 시작⟧"), 1)
        self.assertIn("A.data", js)                 # 창 입구에 이 설치본 기록 자리를 넘긴다
        self.assertIn("A.python", js)
        self.assertIn("var CHECK_NOTE = %r;" % wl().CHECK_NOTE, js)     # 켜는 길과 창이 같은 알림 이름(죽은 창 스스로 닫기)
        self.assertIn("feedExists: feedExists, closeGone: closeGone", js)
        self.assertIn("window.PMCC", self.read(HTML))

    def test_readme_and_install_guide_have_a_window_section(self):
        readme = self.read(PLUGIN, "README.md")
        guide = self.read(os.path.dirname(os.path.dirname(PLUGIN)), "docs", "install.md")
        top = self.read(os.path.dirname(os.path.dirname(PLUGIN)), "README.md")
        for doc in (readme, guide):
            self.assertIn("## 이슈 창", doc)
            for word in ("/issue-tracker:window", "ISSUE_TRACKER_WINDOW", "맥", "Code"):
                self.assertIn(word, doc, word)
        self.assertIn("이슈 창", top)

    def test_new_version_reopen_order_needs_a_new_conversation(self):
        """새 판을 받은 뒤 창 다시 열기(재검증 2026-12-15 R4): /issue-tracker:window 는 그 대화의 도구 서버가 자기 판 폴더의 창 파일을 띄운다
        (window_launch.PLUGIN_ROOT) — 새 판을 받기 전부터 열려 있던 대화에서 부르면 옛 판 창이 다시 뜬다. 순서 = 창 닫기 → 새 대화 → (안 뜨면) 그 새 대화에서."""
        self.assertEqual(wl().PLUGIN_ROOT, os.path.dirname(os.path.dirname(os.path.abspath(wl().__file__))), "창 파일은 그 판 폴더의 것")
        readme = self.read(PLUGIN, "README.md")
        guide = self.read(os.path.dirname(os.path.dirname(PLUGIN)), "docs", "install.md")
        for name, doc in (("README", readme), ("install", guide)):
            lines = [l for l in doc.splitlines() if "새 판을 받은 뒤" in l and "창" in l and "닫" in l]
            self.assertEqual(len(lines), 1, name)
            line = lines[0]
            self.assertIn("새 대화", line, name)
            self.assertLess(line.index("닫"), line.index("새 대화"), "%s: 창을 먼저 닫고 새 대화를 연다" % name)
            self.assertIn("옛 판 창", line, "%s: 새 판 전부터 열린 대화에서 부르면 옛 판 창이 뜬다는 경고" % name)



class MoveCount(unittest.TestCase):
    """창 쪽(window/issue_window.js)이 <상태 폴더>/issue_window_moves.jsonl 에 남긴 줄을 날마다 센다.
    「Dock 으로 최소화」와 「띠로 접기」는 같은 「치우기」로 센다(적용 전·후를 같은 잣대로 비교하려고)."""

    def setUp(self):
        self.tmp = support.tmpdir("it-moves-", self)
        self.data = os.path.join(self.tmp, "data")
        self.state = os.path.join(self.data, "window")
        os.makedirs(self.state)
        self.path = os.path.join(self.state, wl().MOVES_NAME)

    def write(self, rows):
        with open(self.path, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write((r if isinstance(r, str) else json.dumps(r)) + "\n")

    def test_counts_by_day_with_the_way(self):
        self.write([{"at": "2026-12-08 09:00:00", "kind": "hide", "how": "dock"},
                    {"at": "2026-12-09 10:00:00", "kind": "hide", "how": "strip"},
                    {"at": "2026-12-09 10:01:00", "kind": "show", "how": "hover"},
                    {"at": "2026-12-09 11:00:00", "kind": "hide", "how": "dock"},
                    {"at": "2026-12-09 11:05:00", "kind": "show", "how": "dock"},
                    "{깨진 줄", {"at": "2026-12-09 12:00:00", "kind": "close", "how": "x"}, {"kind": "hide", "how": "strip"},
                    {"at": "2026-12-10 08:00:00", "kind": "hide", "how": "strip"},
                    {"at": "2026-12-10 08:00:09", "kind": "show", "how": "click"}])
        days = wl().moves_by_day(self.state, days=2, today="2026-12-10")
        self.assertEqual([d["date"] for d in days], ["2026-12-09", "2026-12-10"])
        self.assertEqual((days[0]["hide"], days[0]["show"]), (2, 2), "Dock 최소화와 띠로 접기를 함께 센다")
        self.assertEqual(days[0]["hide_how"], {"strip": 1, "dock": 1})
        self.assertEqual(days[0]["show_how"], {"hover": 1, "dock": 1})
        self.assertEqual((days[1]["hide"], days[1]["show"]), (1, 1))

    def test_days_without_records_are_zero(self):
        self.write([{"at": "2026-12-10 08:00:00", "kind": "hide", "how": "strip"}])
        days = wl().moves_by_day(self.state, days=3, today="2026-12-10")
        self.assertEqual([(d["date"], d["hide"], d["show"]) for d in days],
                         [("2026-12-08", 0, 0), ("2026-12-09", 0, 0), ("2026-12-10", 1, 0)])

    def test_missing_file_is_all_zero(self):
        days = wl().moves_by_day(self.state, days=1, today="2026-12-10")
        self.assertEqual([(d["date"], d["hide"], d["show"]) for d in days], [("2026-12-10", 0, 0)])

    def test_terminal_count_prints_days_and_opens_no_window(self):
        self.write([{"at": "2026-12-09 10:00:00", "kind": "hide", "how": "strip"},
                    {"at": "2026-12-09 10:01:00", "kind": "show", "how": "hover"}])
        dry = os.path.join(self.tmp, "dry.jsonl")
        cwd = os.path.join(self.tmp, "proj")
        os.makedirs(cwd)
        p = subprocess.run([PY, CLI, "window", "--count", "--days", "400"], capture_output=True, text=True, encoding="utf-8",
                           cwd=cwd, timeout=30, env=base_env(self.data, ISSUE_TRACKER_WINDOW_DRY=dry, ISSUE_TRACKER_TEST_PLATFORM="darwin"))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("2026-12-09", p.stdout)
        self.assertIn("치우기 1번", p.stdout)
        self.assertIn("다시 부르기 1번", p.stdout)
        self.assertEqual(read_lines(dry), [], "횟수만 본다 — 창을 띄우지 않는다")

    def test_terminal_count_reads_another_state_folder(self):
        """PMCC 켜는 대본으로 뜬 창은 PMCC 상태 폴더에 적는다 — --state 로 그 폴더를 센다."""
        other = os.path.join(self.tmp, "pmcc-state")
        os.makedirs(other)
        with open(os.path.join(other, wl().MOVES_NAME), "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": "2026-12-09 10:00:00", "kind": "hide", "how": "dock"}) + "\n")
        p = subprocess.run([PY, CLI, "window", "--count", "--days", "400", "--state", other], capture_output=True, text=True,
                           encoding="utf-8", cwd=self.tmp, timeout=30, env=base_env(self.data, ISSUE_TRACKER_TEST_PLATFORM="darwin"))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("치우기 1번 (Dock 1)", p.stdout)

    def test_huge_day_count_is_capped(self):
        self.assertEqual(len(wl().moves_by_day(self.state, days=5000, today="2026-12-10")), 731)
        self.assertEqual(len(wl().moves_by_day(self.state, days=-5, today="2026-12-10")), 1)

    def test_days_or_state_without_count_says_so_and_opens_nothing(self):
        """반증 2026-12-10: `window --days 3` 처럼 --count 없이 쓰면 말없이 창 띄우기로 갔다."""
        dry = os.path.join(self.tmp, "dry2.jsonl")
        for extra in (["--days", "3"], ["--state", self.state]):
            p = subprocess.run([PY, CLI, "window"] + extra, capture_output=True, text=True, encoding="utf-8", cwd=self.tmp, timeout=30,
                               env=base_env(self.data, ISSUE_TRACKER_WINDOW_DRY=dry, ISSUE_TRACKER_TEST_PLATFORM="darwin"))
            self.assertEqual(p.returncode, 2, (extra, p.stdout, p.stderr))
            self.assertIn("--count", p.stdout + p.stderr)
        self.assertEqual(read_lines(dry), [], "창을 띄우지 않는다")

    def test_window_and_counter_know_the_same_ways(self):
        """창(issue_window.js MOVE_HOW)이 적는 방식과 세는 쪽(window_launch MOVE_HOW)이 다르면, 창이 적은 줄을 세는 쪽이 「모르는 방식」
        으로 버린다(조사 담당 발견 2026-12-14: 메뉴 막대 방식을 한 곳만 더하면 셈이 어긋남). 두 곳을 맞대 본다 · 사람 말 이름표도 다 있다."""
        import re
        with open(JS, encoding="utf-8") as fh:
            js = fh.read()
        m = re.search(r"^var MOVE_HOW = (\{.*\});", js, re.M)
        self.assertIsNotNone(m, "창 쪽 MOVE_HOW 줄을 못 찾음")
        js_how = json.loads(re.sub(r"(\w+):", r'"\1":', m.group(1)).replace("'", '"'))
        self.assertEqual({k: sorted(v) for k, v in js_how.items()}, {k: sorted(v) for k, v in wl().MOVE_HOW.items()})
        for kind in ("hide", "show"):
            self.assertIn("menubar", wl().MOVE_HOW[kind])
        for how in set(wl().MOVE_HOW["hide"]) | set(wl().MOVE_HOW["show"]):
            self.assertIn(how, wl().HOW_TEXT, how)

    def test_menubar_moves_are_counted(self):
        self.write([{"at": "2026-12-14 10:00:00", "kind": "hide", "how": "menubar"},
                    {"at": "2026-12-14 10:00:05", "kind": "show", "how": "menubar"}])
        days = wl().moves_by_day(self.state, days=1, today="2026-12-14")
        self.assertEqual((days[0]["hide_how"], days[0]["show_how"]), ({"menubar": 1}, {"menubar": 1}))
        self.assertIn("메뉴 막대 1", wl().moves_text(self.state, days=1, today="2026-12-14"))

    def test_terminal_count_without_records_says_so(self):
        p = subprocess.run([PY, CLI, "window", "--count"], capture_output=True, text=True, encoding="utf-8",
                           cwd=self.tmp, timeout=30, env=base_env(self.data, ISSUE_TRACKER_TEST_PLATFORM="darwin"))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("치우기 0번", p.stdout)


class WindowStripAndTile(unittest.TestCase):
    """배선 확인(글 대조) — 실제 동작은 창을 띄워 재는 손 점검으로 본다(보고서 · 시험 창만 찍음)."""

    def read(self, path, mode="r"):
        if "b" in mode:
            with open(path, "rb") as fh:
                return fh.read()
        with open(path, encoding="utf-8") as fh:
            return fh.read()

    def test_minimized_tile_drawing_is_icon_c_without_shadow(self):
        import re
        import struct
        png = self.read(os.path.join(PLUGIN, "window", "issue_window_icon.png"), "rb")
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", png[16:24]), (512, 512))
        svg = self.read(os.path.join(PLUGIN, "window", "issue_window_icon.svg"))
        self.assertNotIn("filter", svg, "맥 기본 SVG 그리기는 그림자 필터를 못 그린다(빼고 쓴다)")
        for body in re.findall(r"<!--(.*?)-->", svg, re.S):
            self.assertNotIn("--", body, "주석 안 붙임표 두 개는 파일을 통째로 못 읽게 한다")

    def test_window_wiring(self):
        """맥 창 다리(판단 덩어리 밖)는 화면 없이 못 돌린다 — 꼭 있어야 할 줄이 살아 있는지(주석으로 꺼지지 않았는지)만 본다.
        변이 시험(2026-12-10)에서 「// panel.becomesKeyOnlyIfNeeded …」로 끈 것을 글자 포함 검사가 못 잡아 줄 머리 검사로 바꿨다."""
        import re
        js = self.read(JS)
        live = [
            r"^\s*panel\.becomesKeyOnlyIfNeeded = true;",                      # 처음 뜰 때 글자 입력을 안 가져감
            r"^\s*panel\.miniwindowTitle = '이슈 추적기';",                      # 최소화 칸 이름
            r"^\s*if \(tileImage\) panel\.miniwindowImage = tileImage;",         # 최소화 칸 그림
            r"^\s*if \(miniBtn && !miniBtn\.isNil\(\)\) \{ miniBtn\.target = ctl; miniBtn\.action = 'collapse:';",   # 노란 단추 = 띠
            r"^\s*var edge = makeEdge\(\{",                                       # 띠 판단(makeEdge)에 진짜 창 다리를 꽂는다
            r"^\s*try \{ if \(edge && edge\.show\(\)\)",                          # 앞으로 꺼내기가 띠를 폄
            r"^\s*'collapse:': \{ types: \['void', \['id'\]\], implementation: function \(s\) \{ try \{ edge\.collapse\(",
            # Dock 에서 명령으로 꺼낸 창이 입력을 안 가져감(판단 makeKeyGuard · 진짜 창 다리는 EdgeStripLive 4번이 잰다)
            r"^\s*var keyGuard = makeKeyGuard\(\{",
            r"^\s*try \{ keyGuard\.commandShow\(\); \} catch",
            r"^\s*if \(byCommand\) keyGuard\.deminiaturized\(\);",
            r"^\s*'windowDidBecomeKey:': \{ types: \['void', \['id'\]\], implementation: function \(n\) \{ try \{ keyGuard\.becameKey\(",
            r"^\s*'keyCheck:': \{ types: \['void', \['id'\]\], implementation: function \(t\) \{ try \{ keyGuard\.check\(",
            r"^\s*\[0\.2, 1\.0\]\.forEach\(function \(s\) \{ rl\.addTimerForMode\(.*'giveBack:'",   # 앞 앱 돌려주기
            # 띠 자리(2026-12-14): Dock 방향 설정만이 아니라 화면 전체 틀을 함께 넘겨 Dock 이 실제로 붙은 화면·맞닿은 끝을 가린다
            r"^\s*main: function \(\) \{ return visArr\(\$\.NSScreen\.mainScreen\); \}, dock: dockInfo,",
            r"^\s*return \{ side: dockSide\(\), full: full \};",
            # 띠 테두리: 띠 보기가 테두리 그림을 보인다(가운데는 비어 창 바탕색 = 채움색)
            r"^\s*name: 'PMCCIssueStripView',\s*\n\s*superclass: 'NSImageView',\s*$",
            r"^\s*stripView\.image = stripRingImage\(STRIP_W, STRIP_H\);",
            # 접는 움직임: 띠 판단(makeEdge)이 부르는 다리 · 그림자 창은 마우스를 받지 않는다
            r"^\s*fly: fly, stopFly: stopFly,",
            r"^\s*ghost\.ignoresMouseEvents = true;",
            r"^\s*'flyStep:': \{ types: \['void', \['id'\]\], implementation: function \(t\) \{ try \{ flyStep\(\);",
            # 메뉴 막대 「이슈」(2026-12-14): 끄는 값 · 한 맥에 하나(주인 정하기 알림) · 누르기 · 수는 자료 입구가 센 값 · 닫을 때 「떠남」
            r"^\s*var MENU_ON = !/\^\\s\*\(0\|false\|off\|no\)\\s\*\$/i\.test\(env\('ISSUE_TRACKER_MENUBAR'\)\);",
            r"^\s*menuItem = \$\.NSStatusBar\.systemStatusBar\.statusItemWithLength\(\$\.NSVariableStatusItemLength\);",
            r"^\s*menuItem\.button\.target = ctl; menuItem\.button\.action = 'menuClick:';",
            r"^\s*'menuClick:': \{ types: \['void', \['id'\]\], implementation: function \(s\) \{ try \{ menuClick\(\);",
            r"^\s*'menuNote:': \{ types: \['void', \['id'\]\], implementation: function \(n\) \{ try \{ menuNote\(",
            r"^\s*if \(MENU_ON\) \{ \$\.NSDistributedNotificationCenter\.defaultCenter\.addObserverSelectorNameObject\(ctl, 'menuNote:', \$\(MENU_NOTE\), \$\.nil\);",
            r"^\s*var g = glowOf\(text\);",
            r"^\s*menuN = g\.n; menuWaiting = g\.waiting;",
            r"^\s*try \{ menuBye\(\); \} catch",
            # 메뉴 막대 아이콘(0.11.2): 템플릿 그림 · 숫자는 그림 옆 글 · 읽어 주기 이름과 풍선 글
            r"^\s*menuItem\.button\.imagePosition = \$\.NSImageLeft;",
            r"^\s*menuItem\.button\.image = menuImage\(L\.dot, L\.blue\);",                       # 가안: 답 기다림이면 파란 색 그림
            r"^\s*img\.template = !blue;",
            r"^\s*menuItem\.button\.title = L\.title;",
            r"^\s*menuItem\.button\.toolTip = L\.label;",
            r"^\s*menuItem\.button\.setAccessibilityLabel\(L\.label\);",
            # 띠 풍선 글은 띠 보기에(창 NSPanel 은 풍선 글을 받지 않는다 · 2026-12-14 확인)
            r"^\s*stripView\.toolTip = waiting \?",
        ]
        for pat in live:
            self.assertRegex(js, re.compile(pat, re.M))
        self.assertNotRegex(js, re.compile(r"^\s*strip\.toolTip\s*=", re.M), "창(NSPanel)에는 풍선 글이 안 붙는다")
        self.assertIn("'.test'", js, "시험 창은 실제 창과 다른 알림 이름으로 메뉴 막대 주인을 정한다")
        self.assertNotIn("function menuTitle(", js, "0.11.2 부터 메뉴 막대는 글자 「이슈」가 아니라 아이콘")
        self.assertIn("'issue_window_icon.png'", js)
        self.assertIn("'%s'" % wl().MOVES_NAME, js, "창과 세는 쪽이 같은 파일 이름")


if __name__ == "__main__":
    unittest.main()
