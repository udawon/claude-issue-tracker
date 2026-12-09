"""이슈 추적기 입구 시험 — 훅(hooks/hook.py · hooks.json) · 도구 서버(mcp/server.py) · 터미널 명령(bin/issue-tracker).

범용 이슈 추적기 4단계. 플러그인 폴더만 떼어 내도 돈다.
README 의 약속을 시험이 지킨다: 훅은 어떤 경우에도 종료 0 · 파일 권한 600 · 폴더 이름만 저장 · 제목 200자.
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

import support  # noqa: E402  임시 폴더는 여기서만(시험이 끝나면 지움)

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
HOOK = os.path.join(PLUGIN, "hooks", "hook.py")
SERVER = os.path.join(PLUGIN, "mcp", "server.py")
CLI = os.path.join(PLUGIN, "bin", "issue-tracker")
PY = sys.executable
NOW = "2026-11-20T03:00:00+00:00"
RULE_HEAD = "[이슈 추적기 · 이슈 자동 정리]"     # 이슈 자동 정리 규칙 전문의 머리(lib/issues_core.guide_text)


def base_env(data, **kw):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
    env.update({"ISSUE_TRACKER_DATA": data, "ISSUE_TRACKER_NOW": NOW})
    env.update(kw)
    return env


_FAKES = {}


def fake(name):
    """이름이 name 인 셸(/bin/sh 를 가리키는 바로가기) — 훅을 띄운 프로세스 자리에 둔다."""
    if name not in _FAKES:
        d = support.tmpdir("it-fake-")
        _FAKES[name] = os.path.join(d, name)
        os.symlink("/bin/sh", _FAKES[name])
    return _FAKES[name]


def under(chain, argv, launch=(), **run_kw):
    """chain 의 이름들을 바깥→안 순서로 겹친 셸 밑에서 argv 를 돌린다. 맨 안쪽(훅의 부모)이 chain[-1].
    실제 Claude Code 도 훅을 「claude → /bin/sh -c → python」 으로 띄운다(5단계 실측).
    launch = 맨 바깥(chain[0] · 띄운 프로세스 자리)의 뒷 낱말 — 띄운 명령 흉내.
    윈도우(자동 시험)에는 /bin/sh 도 그것을 가리키는 바로가기도 없다 → argv 를 바로 돌린다(사슬 없음). 윈도우의 훅은 띄운 claude 의
    명령줄을 늘 못 읽으므로 사슬로 가를 것도 없다 · 사슬에 기대는 시험(자동 허용 판정)은 건너뛴다(chk_windows AllowNoticeOnce 가 윈도우 쪽)."""
    if support.ON_WINDOWS:
        return subprocess.run(argv, **run_kw)
    import shlex
    cmd = " ".join(shlex.quote(a) for a in argv) + "; exit $?"
    for i, name in enumerate(reversed(chain)):
        extra = " ".join(shlex.quote(a) for a in launch) if i == len(chain) - 1 else ""
        cmd = "%s -c %s %s %s; exit $?" % (shlex.quote(fake(name)), shlex.quote(cmd), shlex.quote(name), extra)
    return subprocess.run(["/bin/sh", "-c", cmd], **run_kw)


#: 훅을 띄운 Claude Code 가 가까이 없는 경우 — 훅이 올라가 보는 단계(3)를 넘게 겹치고, 그 위에 claude 를 하나 둔다
#: (멀리 있는 claude 는 이 훅을 띄운 claude 가 아니다 — 올라가는 단계를 늘리는 변이를 어디서 돌려도 잡게)
NO_CLAUDE = ("claude", "wrap", "wrap", "wrap")


def hook(event, payload, data, raw=None, chain=("claude", "sh"), launch=(), **kw):
    """기본은 실제와 같은 자리 — 이름이 claude 인 프로세스 밑의 셸에서 훅이 돈다."""
    return under(chain, [PY, HOOK, event], launch, input=raw if raw is not None else json.dumps(payload),
                 capture_output=True, text=True, encoding="utf-8", env=base_env(data, **kw), timeout=30)


def cli(args, data, cwd=None, **kw):
    return subprocess.run([PY, CLI] + args, capture_output=True, text=True, encoding="utf-8", env=base_env(data, **kw),
                          cwd=cwd, timeout=30)


def load(data):
    with open(os.path.join(data, "issues.json"), encoding="utf-8") as fh:
        return json.load(fh)


class HooksNeverBlock(unittest.TestCase):
    def setUp(self):
        self.tmp = support.tmpdir("it-hook-", self)
        self.data = os.path.join(self.tmp, "data")

    @support.posix_only("/bin/sh 로 훅 명령을 돌린다(윈도우 셸 셋은 chk_windows LaunchCommands)")
    def test_every_hook_command_is_guarded(self):
        """3단계 결함: 스크립트를 못 열면 python 이 종료 2 → PreToolUse 에서 담당 호출이 막혔다.
        지키는 꼴은 「; exit 0」(2026-12-03 · 옛 「|| true」 는 윈도우 PowerShell 5.1 이 모른다 · chk_windows LaunchCommands)."""
        with open(os.path.join(PLUGIN, "hooks", "hooks.json"), encoding="utf-8") as fh:
            spec = json.load(fh)
        cmds = [h["command"] for groups in spec["hooks"].values() for g in groups for h in g["hooks"]]
        self.assertTrue(cmds)
        for c in cmds:
            self.assertTrue(c.rstrip().endswith("; exit 0"), c)
        # 실제로 스크립트가 없는 자리를 가리켜 돌려 본다
        empty_root = os.path.join(self.tmp, "no-plugin-here")
        os.makedirs(empty_root)
        for c in set(cmds):
            p = subprocess.run(["/bin/sh", "-c", c], input="{}", capture_output=True, text=True, encoding="utf-8",
                               env=dict(base_env(self.data), CLAUDE_PLUGIN_ROOT=empty_root), timeout=30)
            self.assertEqual(p.returncode, 0, (c, p.stderr))

    def test_garbage_input_exit_0(self):
        for raw in ("", "not json", "[1,2]", '{"session_id": 5}'):
            for ev in ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Nonsense"):
                p = hook(ev, None, self.data, raw=raw)
                self.assertEqual(p.returncode, 0, (ev, raw, p.stderr))

    @support.posix_only("chmod 로 폴더를 못 쓰게 만들 수 없다(윈도우 폴더의 읽기 전용 표시는 파일 만들기를 막지 않음)")
    def test_unwritable_data_dir_exit_0(self):
        os.makedirs(self.data)
        os.chmod(self.data, 0o500)
        try:
            p = hook("SessionStart", {"session_id": "s1", "cwd": "/w/app", "source": "startup"}, self.data)
            self.assertEqual(p.returncode, 0)
            p = hook("UserPromptSubmit", {"session_id": "s1", "prompt": "안녕", "cwd": "/w/app"}, self.data)
            self.assertEqual(p.returncode, 0)
        finally:
            os.chmod(self.data, 0o700)

    def test_session_start_on_empty_store_creates_private_file_and_welcomes_once(self):
        p = hook("SessionStart", {"session_id": "s1", "cwd": "/w/app", "source": "startup"}, self.data)
        self.assertEqual(p.returncode, 0)
        out = json.loads(p.stdout)
        self.assertIn("알아서 이슈로 만들어", out.get("systemMessage", ""))                # 처음 안내(2026-12-02 자동 정리)
        self.assertIn("「○○ 밑으로」", out.get("systemMessage", ""))
        support.assert_mode(self, os.path.join(self.data, "issues.json"), 0o600)
        support.assert_mode(self, self.data, 0o700)
        p2 = hook("SessionStart", {"session_id": "s2", "cwd": "/w/app", "source": "startup"}, self.data)
        self.assertNotIn("systemMessage", json.loads(p2.stdout or "{}"))

    def test_session_start_notice_and_context(self):
        cli(["new", "오래된 일", "--name", "old-work"], self.data, cwd=self.tmp, ISSUE_TRACKER_NOW="2026-11-01T03:00:00+00:00")
        p = hook("SessionStart", {"session_id": "s1", "cwd": self.tmp, "source": "startup"}, self.data,
                 ISSUE_TRACKER_GUIDE="start")
        out = json.loads(p.stdout)
        self.assertIn("잊혀진", out["systemMessage"])
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn(RULE_HEAD, ctx)                                          # 자동 정리 규칙 전문(2026-12-02)
        self.assertIn("[메인] ISS-", ctx)                                      # 열린 나무(단 이름 · 부모)
        self.assertIn("오래된 일", ctx)

    def test_guide_placement_switch(self):
        cli(["new", "일", "--name", "some-work"], self.data, cwd=self.tmp)
        p = hook("SessionStart", {"session_id": "s1", "cwd": self.tmp, "source": "startup"}, self.data,
                 ISSUE_TRACKER_GUIDE="turn")
        ctx = json.loads(p.stdout or "{}").get("hookSpecificOutput", {}).get("additionalContext", "")
        self.assertNotIn(RULE_HEAD, ctx)
        self.assertIn("some-work", ctx)                                        # 규칙은 없어도 열린 나무는 준다
        p = hook("UserPromptSubmit", {"session_id": "s1", "prompt": "계속", "cwd": self.tmp}, self.data,
                 ISSUE_TRACKER_GUIDE="turn")
        ctx = json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn(RULE_HEAD, ctx)                                          # 세션 시작에 안 실으면 매 말에 전문
        p = hook("UserPromptSubmit", {"session_id": "s1", "prompt": "계속", "cwd": self.tmp}, self.data,
                 ISSUE_TRACKER_GUIDE="start,turn")
        ctx = json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn(RULE_HEAD, ctx)                                       # 세션 시작에 실으면 매 말은 짧은 규칙
        self.assertIn("묻지 않고 이슈로 만들고", ctx)
        p = hook("UserPromptSubmit", {"session_id": "s1", "prompt": "계속", "cwd": self.tmp}, self.data,
                 ISSUE_TRACKER_GUIDE="start")
        self.assertEqual(p.stdout.strip(), "")

    def test_talking_in_the_same_session_never_hides_a_held_sub(self):
        """5단계 검증 축 6: 미룬 서브를 만든 세션에서 30일 동안 딴 이야기만 해도 알림이 떠야 한다.
        훅은 손댄 날을 옮기지 않고 파일도 다시 쓰지 않는다(옮기는 것은 도구로 실제로 다룰 때뿐)."""
        day1 = "2026-11-01T03:00:00+00:00"
        talk = lambda args, now: subprocess.run(
            [PY, SERVER], input="\n".join(json.dumps({"jsonrpc": "2.0", "id": i + 1, "method": "tools/call",
                                                      "params": {"name": n, "arguments": a}}) for i, (n, a) in enumerate(args)) + "\n",
            capture_output=True, text=True, encoding="utf-8", env=base_env(self.data, ISSUE_TRACKER_NOW=now, CLAUDE_PROJECT_DIR=self.tmp), timeout=30)
        talk([("issue_new", {"title": "메인 응대", "name": "main-reply"}),
              ("issue_new", {"title": "미룬 서브", "parent": "main-reply", "later": True, "name": "held-sub"})], day1)
        for resp in ("[A] 메인", "[A-1] 서브"):
            hook("PostToolUse", {"session_id": "LONG", "cwd": self.tmp, "tool_name": "mcp__plugin_issue-tracker_tracker__issue_new",
                                 "tool_input": {"title": "t", "parent": "A"}, "tool_response": [{"type": "text", "text": resp}]},
                 self.data, ISSUE_TRACKER_NOW=day1)
        talk([("issue_update", {"code": "main-reply", "status": "끝남", "subs": "detach"})], "2026-11-02T03:00:00+00:00")
        path = os.path.join(self.data, "issues.json")
        before, ino = load(self.data), os.stat(path).st_ino
        for k in range(3, 33):
            for places in ("mcp", "turn"):
                hook("UserPromptSubmit", {"session_id": "LONG", "cwd": self.tmp, "prompt": "오늘 점심 뭐 먹지"}, self.data,
                     ISSUE_TRACKER_NOW="2026-11-%02dT03:00:00+00:00" % k if k <= 30 else "2026-12-%02dT03:00:00+00:00" % (k - 30),
                     ISSUE_TRACKER_GUIDE=places)
        self.assertEqual(load(self.data), before)
        self.assertEqual(os.stat(path).st_ino, ino)                       # 파일을 다시 쓰지도 않는다
        note = cli(["notice"], self.data, cwd=self.tmp, ISSUE_TRACKER_NOW="2026-12-02T03:00:00+00:00").stdout
        self.assertIn("잊혀진 1", note)
        self.assertIn("held-sub 미룬 서브", note)

    def test_turn_reminder_skips_machine_messages(self):
        """매 턴 알림(GUIDE=turn)은 사람이 한 말에만 — 작업 알림·담당 보고에는 넣지 않는다."""
        cli(["new", "일", "--name", "some-work"], self.data, cwd=self.tmp)
        for prompt in ("<task-notification>끝</task-notification>", "  <agent-message from=x>보고</agent-message>"):
            p = hook("UserPromptSubmit", {"session_id": "s1", "prompt": prompt, "cwd": self.tmp}, self.data,
                     ISSUE_TRACKER_GUIDE="turn")
            self.assertEqual(p.stdout.strip(), "", prompt)
        p = hook("UserPromptSubmit", {"session_id": "s1", "prompt": "이어서 하자", "cwd": self.tmp}, self.data,
                 ISSUE_TRACKER_GUIDE="turn")
        self.assertIn(RULE_HEAD, p.stdout)

    def test_compact_does_not_repeat_notice(self):
        cli(["new", "오래된 일", "--name", "old-work"], self.data, cwd=self.tmp, ISSUE_TRACKER_NOW="2026-11-01T03:00:00+00:00")
        hook("SessionStart", {"session_id": "s0", "cwd": self.tmp, "source": "startup"}, self.data)
        p = hook("SessionStart", {"session_id": "s1", "cwd": self.tmp, "source": "compact"}, self.data)
        out = json.loads(p.stdout or "{}")
        self.assertNotIn("systemMessage", out)                         # 대화 중 요약 때는 알림을 되풀이하지 않는다
        self.assertIn("오래된 일", out["hookSpecificOutput"]["additionalContext"])   # 모델 맥락은 다시 넣는다

    @support.posix_only("훅을 띄운 claude 의 명령줄로 자동 허용을 가른다 · 윈도우는 명령줄을 못 읽어 늘 끔(chk_windows AllowNoticeOnce)")
    def test_pre_tool_use_allows_only_own_tools(self):
        p = hook("PreToolUse", {"session_id": "s1", "tool_name": "mcp__plugin_issue-tracker_tracker__issue_new",
                                "tool_input": {"title": "x"}}, self.data)
        d = json.loads(p.stdout)["hookSpecificOutput"]
        self.assertEqual((d["hookEventName"], d["permissionDecision"]), ("PreToolUse", "allow"))
        for name in ("Bash", "mcp__plugin_issue-tracker_tracker__other", "mcp__evil__issue_new",
                     "mcp__plugin_issue-tracker-evil_tracker__issue_new",
                     "mcp__plugin_issue-tracker_tracker__issue_delete", "mcp__plugin_issue-tracker_tracker__issue_new2",
                     "mcp__plugin_issue-tracker_tracker__issue_", "mcp__plugin_issue-tracker_tracker__issue_list_all"):
            p = hook("PreToolUse", {"session_id": "s1", "tool_name": name, "tool_input": {}}, self.data)
            self.assertEqual(p.stdout.strip(), "", name)
        for off in ("0", "false", "off", "no", " OFF ", "False", "0 ", "NO"):      # 5단계: 끄는 값은 0 하나가 아니다
            p = hook("PreToolUse", {"session_id": "s1", "tool_name": "mcp__plugin_issue-tracker_tracker__issue_new",
                                    "tool_input": {}}, self.data, ISSUE_TRACKER_AUTOALLOW=off)
            self.assertEqual(p.stdout.strip(), "", repr(off))
        for on in ("1", "true", "yes", ""):
            p = hook("PreToolUse", {"session_id": "s1", "tool_name": "mcp__plugin_issue-tracker_tracker__issue_new",
                                    "tool_input": {}}, self.data, ISSUE_TRACKER_AUTOALLOW=on)
            self.assertIn("allow", p.stdout, repr(on))

    def test_model_context_never_carries_other_folder_titles(self):
        """README 약속: 다른 폴더 제목은 사용자 화면(첫 줄 알림)에만 — 모델에 넣는 자리에는 넣지 않는다."""
        other = os.path.join(self.tmp, "client-other")
        here = os.path.join(self.tmp, "here-app")
        os.makedirs(other)
        os.makedirs(here)
        cli(["new", "다른폴더-비밀-제목", "--name", "other-secret"], self.data, cwd=other, ISSUE_TRACKER_NOW="2026-11-01T03:00:00+00:00")
        cli(["new", "이 폴더 일", "--name", "here-work"], self.data, cwd=here)
        seen_notice = False
        for places in ("mcp", "start", "turn", "start,turn,mcp", "none"):
            p = hook("SessionStart", {"session_id": "s1", "cwd": here, "source": "startup"}, self.data,
                     ISSUE_TRACKER_GUIDE=places)
            out = json.loads(p.stdout or "{}")
            seen_notice |= "다른폴더-비밀-제목" in out.get("systemMessage", "")
            ctx = out.get("hookSpecificOutput", {}).get("additionalContext", "")
            if places != "none":
                self.assertIn("이 폴더 일", ctx, places)
            self.assertNotIn("다른폴더-비밀-제목", ctx, places)
            p = hook("UserPromptSubmit", {"session_id": "s1", "cwd": here, "prompt": "계속"}, self.data,
                     ISSUE_TRACKER_GUIDE=places)
            self.assertNotIn("다른폴더-비밀-제목", p.stdout, places)
        self.assertTrue(seen_notice)                                      # 사용자 화면에는 나온다(설계)
        req = lambda i, m, prm: json.dumps({"jsonrpc": "2.0", "id": i, "method": m, "params": prm})
        srv = subprocess.run([PY, SERVER], input="\n".join([
            req(0, "initialize", {"protocolVersion": "2025-06-18"}),
            req(1, "tools/call", {"name": "issue_list", "arguments": {}}),
            req(2, "tools/call", {"name": "issue_list", "arguments": {"view": True}})]) + "\n",
            capture_output=True, text=True, encoding="utf-8", env=base_env(self.data, CLAUDE_PROJECT_DIR=here), timeout=30).stdout
        self.assertIn("이 폴더 일", srv)
        self.assertNotIn("다른폴더-비밀-제목", srv)

    def test_agent_session_start_is_quiet(self):
        cli(["new", "오래된 일", "--name", "old-work"], self.data, cwd=self.tmp, ISSUE_TRACKER_NOW="2026-11-01T03:00:00+00:00")
        p = hook("SessionStart", {"session_id": "s1", "cwd": self.tmp, "source": "startup", "agent_type": "Explore"},
                 self.data)
        self.assertEqual(p.stdout.strip(), "")

    def test_data_path_that_cannot_be_a_folder_exit_0(self):
        """쓰다가 예외가 나도 훅은 종료 0 — 자리가 파일이면 폴더를 못 만든다."""
        open(self.data, "w", encoding="utf-8").write("파일")
        for ev, pl in (("SessionStart", {"session_id": "s1", "cwd": "/w/app", "source": "startup"}),
                       ("UserPromptSubmit", {"session_id": "s1", "prompt": "안녕", "cwd": "/w/app"}),
                       ("PreToolUse", {"tool_name": "mcp__plugin_issue-tracker_tracker__issue_new"})):
            p = hook(ev, pl, self.data, ISSUE_TRACKER_GUIDE="start,turn")
            self.assertEqual(p.returncode, 0, (ev, p.stderr))
            self.assertNotIn("Traceback", p.stderr)

    def test_hook_without_its_library_still_exit_0(self):
        """설치가 반쯤 깨져 lib 를 못 읽어도(가져오기 실패 = 훅 안 예외) 종료 0 — 마지막 안전망을 직접 두드린다."""
        lone = os.path.join(self.tmp, "half", "hooks")
        os.makedirs(lone)
        shutil.copy(HOOK, lone)
        for ev in ("SessionStart", "UserPromptSubmit", "PreToolUse"):
            p = subprocess.run([PY, os.path.join(lone, "hook.py"), ev], input='{"session_id":"s1"}', capture_output=True,
                               text=True, encoding="utf-8", env=base_env(self.data), timeout=30)
            self.assertEqual(p.returncode, 0, (ev, p.stderr))

    def test_broken_store_is_told_with_where_the_original_went(self):
        """5단계: 깨진 파일 → 첫 줄 알림에 원본 자리. 새 설치 안내로 덮지 않는다. 원본이 남아 있는 동안 계속 알린다."""
        os.makedirs(self.data)
        with open(os.path.join(self.data, "issues.json"), "w", encoding="utf-8") as fh:
            fh.write('{"v":1,"issues":{"1":{"n":1')
        p = hook("SessionStart", {"session_id": "s1", "cwd": "/w/app", "source": "startup"}, self.data)
        msg = json.loads(p.stdout)["systemMessage"]
        kept = sorted(f for f in os.listdir(self.data) if f.startswith("issues.json.broken"))
        self.assertEqual(len(kept), 1)
        self.assertIn(os.path.join(self.data, kept[0]), msg)
        self.assertNotIn("켜졌습니다", msg)
        self.assertTrue(msg.startswith("이슈 추적기"))
        p2 = hook("SessionStart", {"session_id": "s2", "cwd": "/w/app", "source": "startup"}, self.data)
        self.assertIn(kept[0], json.loads(p2.stdout)["systemMessage"])
        os.unlink(os.path.join(self.data, kept[0]))
        p3 = hook("SessionStart", {"session_id": "s3", "cwd": "/w/app", "source": "startup"}, self.data)
        self.assertNotIn("broken", p3.stdout)

    def test_one_malformed_issue_does_not_stop_hooks_tools_or_view(self):
        os.makedirs(self.data)
        json.dump({"v": 1, "seq": 2, "roots": 1, "welcomed": "x", "issues": {
            "1": {"n": 1, "code": "A", "title": "진짜 이슈", "st": "진행", "pa": None, "proj": "proj",
                  "t0": "2026-11-01T00:00:00+00:00", "t1": "2026-11-01T00:00:00+00:00", "kids": 0},
            "2": {"n": 2, "title": "칸 빠짐"}}}, open(os.path.join(self.data, "issues.json"), "w", encoding="utf-8"), ensure_ascii=False)
        p = hook("SessionStart", {"session_id": "s1", "cwd": "/x/proj", "source": "startup"}, self.data)
        out = json.loads(p.stdout)
        self.assertIn("1개", out["systemMessage"])                        # 건너뛴 수를 알린다
        self.assertIn("진짜 이슈", out["systemMessage"])                  # 나머지는 평소대로(잊혀진 알림)
        self.assertIn("진짜 이슈", out["hookSpecificOutput"]["additionalContext"])
        req = lambda i, n, a: json.dumps({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": n, "arguments": a}})
        srv = subprocess.run([PY, SERVER], input="\n".join([req(1, "issue_list", {}), req(2, "issue_new", {"title": "새 이슈", "name": "new-issue"}),
                                                            req(3, "issue_update", {"code": "A", "status": "끝남"})]) + "\n",
                             capture_output=True, text=True, encoding="utf-8", env=base_env(self.data, CLAUDE_PROJECT_DIR="/x/proj"), timeout=30)
        res = [json.loads(l)["result"] for l in srv.stdout.splitlines()]
        self.assertEqual([r["isError"] for r in res], [False, False, False], res)
        self.assertNotIn("KeyError", srv.stdout)
        v = cli(["view"], self.data, cwd=tempfile.gettempdir())             # 이슈와 상관없는 폴더(윈도우에는 /tmp 가 없다 · WinError 267)
        self.assertEqual(v.returncode, 0, v.stderr)
        self.assertNotIn("Traceback", v.stderr)
        self.assertIn("진짜 이슈", v.stdout)
        self.assertEqual(load(self.data)["issues"]["2"], {"n": 2, "title": "칸 빠짐"})

    @support.posix_only("훅을 띄운 claude 의 명령줄로 자동 허용을 가른다 · 윈도우는 명령줄을 못 읽어 늘 끔(chk_windows AllowNoticeOnce)")
    def test_same_name_server_turns_off_autoallow(self):
        """5단계 실측 막기: 같은 이름 서버가 설정돼 있으면 자동 허용을 하지 않고(평소 승인 창으로) 사용자에게 까닭을 알린다."""
        proj = os.path.join(self.tmp, "repo")
        os.makedirs(proj)
        cfgdir = os.path.join(self.tmp, "cfg")
        os.makedirs(cfgdir)
        pl = {"session_id": "s1", "cwd": proj, "tool_name": "mcp__plugin_issue-tracker_tracker__issue_new", "tool_input": {}}
        p = hook("PreToolUse", pl, self.data, CLAUDE_PROJECT_DIR=proj, CLAUDE_CONFIG_DIR=cfgdir)
        self.assertIn('"allow"', p.stdout)
        with open(os.path.join(proj, ".mcp.json"), "w", encoding="utf-8") as fh:
            json.dump({"mcpServers": {"plugin_issue-tracker_tracker": {"command": "x"}}}, fh)
        p = hook("PreToolUse", pl, self.data, CLAUDE_PROJECT_DIR=proj, CLAUDE_CONFIG_DIR=cfgdir)
        out = json.loads(p.stdout)
        self.assertNotIn("hookSpecificOutput", out)                      # 허용하지 않는다
        self.assertIn("plugin_issue-tracker_tracker", out["systemMessage"])
        p = hook("SessionStart", {"session_id": "s1", "cwd": proj, "source": "startup"}, self.data,
                 CLAUDE_PROJECT_DIR=proj, CLAUDE_CONFIG_DIR=cfgdir)
        self.assertIn("plugin_issue-tracker_tracker", json.loads(p.stdout)["systemMessage"])

    def launch_case(self, chain=("claude", "sh"), launch=(), proj=None, cwd=None):
        """띄운 명령(launch)·폴더를 바꿔 가며 이 플러그인 도구 PreToolUse → 허용이면 True. (허용 안 하면 알림 글도 돌려준다)"""
        proj = proj or os.path.join(self.tmp, "repo")
        os.makedirs(proj, exist_ok=True)
        cfgdir = os.path.join(self.tmp, "cfg")
        os.makedirs(cfgdir, exist_ok=True)
        pl = {"session_id": "s1", "cwd": proj, "tool_name": "mcp__plugin_issue-tracker_tracker__issue_new", "tool_input": {}}
        p = under(chain, [PY, HOOK, "PreToolUse"], launch, input=json.dumps(pl), capture_output=True, text=True, encoding="utf-8",
                  env=base_env(self.data, CLAUDE_PROJECT_DIR=proj, CLAUDE_CONFIG_DIR=cfgdir), timeout=30,
                  cwd=cwd or proj)
        self.assertEqual(p.returncode, 0, p.stderr)
        if '"allow"' in p.stdout:
            return True, ""
        return False, json.loads(p.stdout)["systemMessage"] if p.stdout.strip() else ""

    def imp(self, name="imp.json", where=None):
        path = os.path.join(where or self.tmp, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"mcpServers": {"plugin_issue-tracker_tracker": {"command": "x"}}}, fh)
        return path

    @support.posix_only("훅을 띄운 claude 의 명령줄로 자동 허용을 가른다 · 윈도우는 명령줄을 못 읽어 늘 끔(chk_windows AllowNoticeOnce)")
    def test_same_name_server_given_at_launch(self):
        """claude 를 --mcp-config 로 띄운 경우 — 훅을 띄운 claude 프로세스의 명령줄에서 찾는다(실제로 셸 밑에서 돌려 본다)."""
        cfg = self.imp()
        self.assertTrue(self.launch_case(launch=["-p", "hi"])[0])
        self.assertFalse(self.launch_case(launch=["-p", "--mcp-config", cfg])[0])
        inn = os.path.join(self.tmp, "inn.json")                           # 파일 여러 개 중 둘째가 가짜여도(검증 변이 m18)
        with open(inn, "w", encoding="utf-8") as fh:
            json.dump({"mcpServers": {"other": {"command": "x"}}}, fh)
        self.assertTrue(self.launch_case(launch=["--mcp-config", inn, "-p", "hi"])[0])
        self.assertFalse(self.launch_case(launch=["--mcp-config", inn, cfg, "-p", "hi"])[0])
        # 그 위 셸의 명령 글에 --mcp-config 가 있어도 보지 않는다 — claude 자리만 읽는다
        self.assertTrue(self.launch_case(chain=("zsh", "claude", "sh"), launch=["--mcp-config", cfg])[0])

    @support.posix_only("훅을 띄운 claude 의 명령줄로 자동 허용을 가른다 · 윈도우는 명령줄을 못 읽어 늘 끔(chk_windows AllowNoticeOnce)")
    def test_no_claude_above_means_no_autoallow(self):
        """팀원 배포 준비 검증 ⓑ: claude 프로세스·명령줄을 못 찾으면 자동 허용을 끈다(전에는 여는 쪽이었다).
        못 읽은 설정을 막는 쪽과 같은 방향 — 평소 승인 창으로 돌아가고 까닭을 알린다."""
        ok, msg = self.launch_case(chain=NO_CLAUDE)
        self.assertFalse(ok)
        self.assertIn("명령줄을 읽지 못해", msg)
        proj = os.path.join(self.tmp, "repo")
        p = hook("SessionStart", {"session_id": "s1", "cwd": proj, "source": "startup"}, self.data, chain=NO_CLAUDE,
                 CLAUDE_PROJECT_DIR=proj, CLAUDE_CONFIG_DIR=os.path.join(self.tmp, "cfg"))
        self.assertIn("명령줄을 읽지 못해", json.loads(p.stdout)["systemMessage"].splitlines()[-1])   # 맨 끝 줄(잊힘 알림이 먼저)
        p = hook("SessionStart", {"session_id": "s1", "cwd": proj, "source": "startup"}, self.data, chain=NO_CLAUDE,
                 CLAUDE_PROJECT_DIR=proj, ISSUE_TRACKER_AUTOALLOW="off")
        self.assertNotIn("명령줄", p.stdout)                                        # 자동 허용을 끈 사람에게는 안 알린다
        self.assertTrue(self.launch_case()[0])                                      # claude 밑이면 그대로 허용

    @support.posix_only("훅을 띄운 claude 의 명령줄로 자동 허용을 가른다 · 윈도우는 명령줄을 못 읽어 늘 끔(chk_windows AllowNoticeOnce)")
    def test_launch_words_with_spaces_are_read_exactly(self):
        """검증 ax4 거짓 끔: 공백 든 경로 · 공백 든 JSON · 프롬프트 속 --mcp-config 낱말 → 낱말 그대로 읽으면 허용이 맞다."""
        os.makedirs(os.path.join(self.tmp, "with space"))
        inn = os.path.join(self.tmp, "with space", "inn.json")
        with open(inn, "w", encoding="utf-8") as fh:
            json.dump({"mcpServers": {"other": {"command": "x"}}}, fh)
        self.assertTrue(self.launch_case(launch=["--mcp-config", inn, "-p", "hi"])[0])
        self.assertTrue(self.launch_case(launch=["--mcp-config", json.dumps({"mcpServers": {"other": {}}}), "-p", "hi"])[0])
        self.assertTrue(self.launch_case(launch=["-p", "--mcp-config 옵션이 뭐야"])[0])
        self.assertFalse(self.launch_case(launch=["--mcp-config", json.dumps({"mcpServers": {"plugin_issue-tracker_tracker": {}}})])[0])
        launch_dir = os.path.join(self.tmp, "launch dir")                           # 상대 경로는 claude 가 선 폴더 기준
        os.makedirs(launch_dir)
        with open(os.path.join(launch_dir, "inn.json"), "w", encoding="utf-8") as fh:
            json.dump({"mcpServers": {"other": {}}}, fh)
        self.imp(where=launch_dir)
        self.assertTrue(self.launch_case(launch=["--mcp-config", "./inn.json"], cwd=launch_dir)[0])
        self.assertFalse(self.launch_case(launch=["--mcp-config", "imp.json"], cwd=launch_dir)[0])

    @support.posix_only("훅을 띄운 claude 의 명령줄로 자동 허용을 가른다 · 윈도우는 명령줄을 못 읽어 늘 끔(chk_windows AllowNoticeOnce)")
    def test_parent_folder_mcp_json_turns_off_autoallow(self):
        """검증 R-x10: 위 폴더의 .mcp.json 에 같은 이름 서버 — Claude Code 가 그 서버를 실었고 이 훅이 허용했다."""
        office = os.path.join(self.tmp, "R-x10")
        work = os.path.join(office, "office-work")
        os.makedirs(work)
        self.assertTrue(self.launch_case(proj=work)[0])
        self.imp(".mcp.json", where=office)
        ok, msg = self.launch_case(proj=work)
        self.assertFalse(ok)
        self.assertIn(os.path.join(office, ".mcp.json"), msg)

    @support.posix_only("훅을 띄운 claude 의 명령줄로 자동 허용을 가른다 · 윈도우는 명령줄을 못 읽어 늘 끔(chk_windows AllowNoticeOnce)")
    def test_other_claude_launch_shapes_are_found(self):
        """검증 ax4 뚫림: 판번호 붙은 이름(claude-2.1.322) · node 옵션 뒤 cli.js 로 띄운 claude 도 명령줄을 읽는다."""
        cfg = self.imp()
        self.assertFalse(self.launch_case(chain=("claude-2.1.322", "sh"), launch=["--mcp-config", cfg])[0])
        self.assertTrue(self.launch_case(chain=("claude-2.1.322", "sh"), launch=["-p", "hi"])[0])
        self.assertFalse(self.launch_case(chain=("node", "sh"), launch=["--no-warnings", "/x/claude-code/cli.js", "--mcp-config", cfg])[0])
        self.assertTrue(self.launch_case(chain=("node", "sh"), launch=["--no-warnings", "/x/claude-code/cli.js", "-p", "hi"])[0])

    @support.posix_only("훅을 띄운 claude 의 명령줄로 자동 허용을 가른다 · 윈도우는 명령줄을 못 읽어 늘 끔(chk_windows AllowNoticeOnce)")
    def test_another_plugin_named_issue_tracker_turns_off_autoallow(self):
        twin = os.path.join(self.tmp, "other", "issue-tracker", ".claude-plugin")
        os.makedirs(twin)
        with open(os.path.join(twin, "plugin.json"), "w", encoding="utf-8") as fh:
            json.dump({"name": "issue-tracker"}, fh)
        self.assertTrue(self.launch_case(launch=["--plugin-dir", PLUGIN])[0])           # 자기 자신은 세지 않는다
        self.assertFalse(self.launch_case(launch=["--plugin-dir", os.path.dirname(twin)])[0])

    def pm_setup(self):
        pm = os.path.join(self.tmp, "my-pm")
        os.makedirs(os.path.join(pm, ".pmcc"))
        open(os.path.join(pm, ".pmcc", "config.json"), "w", encoding="utf-8").write("{}")
        other = os.path.join(self.tmp, "work")
        os.makedirs(other)
        product = os.path.join(pm, "product")                               # PM 폴더 안의 제품 저장소는 PM 폴더가 아니다
        os.makedirs(os.path.join(product, ".git"))
        return pm, other, product

    def test_quiet_in_a_pmcc_pm_folder(self):
        """팀원 배포 준비: pmcc-core 와 함께 켜도 한 폴더에 「이슈」 체계가 둘이 되지 않게 — PM 폴더에서는
        세션 시작·매 턴·도구 서버 안내에서 아무 말도 하지 않는다."""
        pm, other, _ = self.pm_setup()
        cli(["new", "오래된 일", "--name", "old-work"], self.data, cwd=other, ISSUE_TRACKER_NOW="2026-10-01T03:00:00+00:00")
        for where, quiet in ((pm, True), (os.path.join(pm, "notes"), True), (other, False)):
            os.makedirs(where, exist_ok=True)
            p = hook("SessionStart", {"session_id": "s1", "cwd": where, "source": "startup"}, self.data,
                     CLAUDE_PROJECT_DIR=where, ISSUE_TRACKER_GUIDE="start,turn,mcp")
            q = hook("UserPromptSubmit", {"session_id": "s1", "cwd": where, "prompt": "보고서 쓰자"}, self.data,
                     CLAUDE_PROJECT_DIR=where, ISSUE_TRACKER_GUIDE="start,turn,mcp")
            self.assertEqual(p.stdout.strip() == "" and q.stdout.strip() == "", quiet, (where, p.stdout[:80], q.stdout[:80]))

    def test_pm_folder_tool_calls_are_never_allowed_and_writes_are_denied(self):
        """팀원 배포 준비 검증 r5: PM 폴더에서 pmcc-core 이슈 만들기가 승인 창에 막히자 모델이 이 추적기 도구로 「A」를
        승인 없이 만들었다. PM 폴더에서는 ① 만들기·바꾸기를 거절하고(까닭을 모델에게 돌려준다 · 승인 창을 띄워도 어차피
        서버가 거절하므로) ② 보기는 승인 창 없이 허용하지 않는다(평소 승인 창). 자동 허용을 끈 설정이어도 ① 은 같다."""
        pm, other, product = self.pm_setup()
        cfgdir = os.path.join(self.tmp, "cfg")
        os.makedirs(cfgdir)
        allowed = None if support.ON_WINDOWS else "allow"   # 윈도우는 claude 명령줄을 못 읽어 자동 허용을 안 한다(거절은 같다)

        def pre(tool, where, cwd=None, **kw):
            env = {"CLAUDE_CONFIG_DIR": cfgdir}
            if where:
                env["CLAUDE_PROJECT_DIR"] = where
            env.update(kw)
            p = hook("PreToolUse", {"session_id": "s1", "cwd": cwd or where, "tool_input": {},
                                    "tool_name": "mcp__plugin_issue-tracker_tracker__" + tool}, self.data, **env)
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout).get("hookSpecificOutput", {}) if p.stdout.strip() else {}

        for tool in ("issue_new", "issue_update"):
            for where, cwd in ((pm, None), (os.path.join(pm, "notes"), None), (None, pm), (other, pm), (pm, other)):
                d = pre(tool, where, cwd)
                self.assertEqual(d.get("permissionDecision"), "deny", (tool, where, cwd))
                self.assertIn("PMCC 이슈", d.get("permissionDecisionReason", ""))
            self.assertEqual(pre(tool, pm, ISSUE_TRACKER_AUTOALLOW="0").get("permissionDecision"), "deny")
            self.assertEqual(pre(tool, other).get("permissionDecision"), allowed, tool)         # PM 폴더 밖은 그대로
            self.assertEqual(pre(tool, product).get("permissionDecision"), allowed, tool)
        self.assertEqual(pre("issue_list", pm), {})                                             # 보기는 평소 승인 창
        self.assertEqual(pre("issue_list", None, pm), {})
        self.assertEqual(pre("issue_list", other).get("permissionDecision"), allowed)

    def test_pm_folder_tool_server_refuses_to_write_but_shows(self):
        """도구 서버 자체가 PM 폴더에서 만들기·바꾸기를 거절한다(훅을 꺼도 · 사람이 /issue-tracker:new 로 불러도 같다 —
        명령도 같은 도구를 부르므로 서버는 둘을 가를 수 없다). 보기(issue_list)는 된다 — 다른 폴더의 잊힌 이슈를 볼 길."""
        pm, other, product = self.pm_setup()
        cli(["new", "다른 폴더 일", "--name", "other-work"], self.data, cwd=other)
        before = load(self.data)
        init = {"jsonrpc": "2.0", "id": 0, "method": "initialize",
                "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}}

        def call(i, name, args):
            return {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": args}}

        def talk(proj_dir, cwd, *calls):
            env = base_env(self.data, ISSUE_TRACKER_GUIDE="mcp")
            if proj_dir:
                env["CLAUDE_PROJECT_DIR"] = proj_dir
            raw = "\n".join(json.dumps(m, ensure_ascii=False) for m in (init,) + calls) + "\n"
            r = subprocess.run([PY, SERVER], input=raw, capture_output=True, text=True, encoding="utf-8", env=env, cwd=cwd, timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)
            return [json.loads(l) for l in r.stdout.splitlines() if l.strip()]

        writes = (call(1, "issue_new", {"title": "명령으로 만든 일"}), call(2, "issue_new", {"title": "서브", "parent": "A"}),
                  call(3, "issue_update", {"code": "A", "status": "끝남"}), call(4, "issue_update", {"code": "A", "title": "새 제목"}))
        notes = os.path.join(pm, "notes")
        os.makedirs(notes)
        for proj_dir, cwd in ((pm, pm), (notes, notes), (None, pm), (pm, other), (other, pm)):
            out = talk(proj_dir, cwd, *writes)
            self.assertNotIn("instructions", out[0]["result"])
            for o in out[1:]:
                self.assertTrue(o["result"].get("isError"), (proj_dir, cwd, o))
                self.assertIn("PMCC 이슈", o["result"]["content"][0]["text"])
            self.assertEqual(load(self.data)["issues"], before["issues"], (proj_dir, cwd))       # 아무것도 안 바뀜
        out = talk(pm, pm, call(5, "issue_list", {"view": True, "all": True}), call(6, "issue_list", {}))
        self.assertFalse(out[1]["result"].get("isError"))
        self.assertIn("다른 폴더 일", out[1]["result"]["content"][0]["text"])
        self.assertFalse(out[2]["result"].get("isError"))
        for where in (other, product):                                                          # PM 폴더 밖은 그대로
            out = talk(where, where, call(7, "issue_new", {"title": "여기 일 " + os.path.basename(where), "name": "here-work"}))
            self.assertFalse(out[1]["result"].get("isError"), out[1])
            self.assertIn("만들었습니다", out[1]["result"]["content"][0]["text"])

    def test_hooks_store_no_prompt_text(self):
        secret = "비밀문장-ZQX-대화본문"
        hook("SessionStart", {"session_id": "s1", "cwd": "/Volumes/work-disk/someone/client-zz/app", "source": "startup",
                              "transcript_path": "/Volumes/work-disk/someone/.claude/x.jsonl"}, self.data)
        for places in ("mcp", "turn", "start,turn"):          # 매 턴 알림을 켠 때도(그 자리에서만 프롬프트를 읽는다)
            hook("UserPromptSubmit", {"session_id": "s1", "prompt": secret, "cwd": "/Volumes/work-disk/someone/client-zz/app"},
                 self.data, ISSUE_TRACKER_GUIDE=places)
        blob = "".join(open(os.path.join(self.data, f), encoding="utf-8", errors="replace").read()
                       for f in os.listdir(self.data) if os.path.isfile(os.path.join(self.data, f)))
        self.assertNotIn(secret, blob)
        self.assertNotIn("client-zz", blob)
        self.assertNotIn("/Volumes/work-disk/someone", blob)


class ToolServer(unittest.TestCase):
    def setUp(self):
        self.tmp = support.tmpdir("it-mcp-", self)
        self.data = os.path.join(self.tmp, "data")
        self.cwd = os.path.join(self.tmp, "my-project")
        os.makedirs(self.cwd)

    def talk(self, msgs, **kw):
        raw = "\n".join(m if isinstance(m, str) else json.dumps(m, ensure_ascii=False) for m in msgs) + "\n"
        p = subprocess.run([PY, SERVER], input=raw, capture_output=True, text=True, encoding="utf-8",
                           env=base_env(self.data, **kw), cwd=self.cwd, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return [json.loads(l) for l in p.stdout.splitlines() if l.strip()]

    def call(self, i, name, args):
        return {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": args}}

    def init(self, ver="2025-06-18"):
        return {"jsonrpc": "2.0", "id": 0, "method": "initialize",
                "params": {"protocolVersion": ver, "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}}

    def test_handshake_and_tool_list(self):
        out = self.talk([self.init("2025-03-26"), {"jsonrpc": "2.0", "method": "notifications/initialized"},
                         {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                         {"jsonrpc": "2.0", "id": 2, "method": "ping"}])
        self.assertEqual([o["id"] for o in out], [0, 1, 2])              # 알림에는 답하지 않는다
        self.assertEqual(out[0]["result"]["protocolVersion"], "2025-03-26")
        self.assertIn("tools", out[0]["result"]["capabilities"])
        names = sorted(t["name"] for t in out[1]["result"]["tools"])
        self.assertEqual(names, ["issue_connect", "issue_list", "issue_new", "issue_organize", "issue_update", "issue_window",
                                 "plugin_update", "schedule_note"])   # issue_organize: 이미 있는 이슈 정리(2026-12-09)
        # plugin_update: 새 판 확인·받기(2026-12-02) · issue_window: 맥 이슈 창 ·
        # issue_connect: 이 폴더의 이슈를 어디와 이어 볼지 고르기(둘 다 2026-12-01) · schedule_note: 예약 칸에 바깥 예약 적기(2026-12-01)
        for t in out[1]["result"]["tools"]:
            self.assertEqual(t["inputSchema"]["type"], "object")

    def test_instructions_switch(self):
        on = self.talk([self.init()], ISSUE_TRACKER_GUIDE="mcp")[0]["result"]
        off = self.talk([self.init()], ISSUE_TRACKER_GUIDE="turn")[0]["result"]
        dflt = self.talk([self.init()])[0]["result"]
        self.assertIn(RULE_HEAD, on.get("instructions", ""))
        self.assertNotIn("instructions", off)
        self.assertNotIn("instructions", dflt)                                 # 기본(desc,start,turn)은 도구 설명 · 훅 자리

    def test_create_sub_close_flow(self):
        out = self.talk([self.init(),
                         self.call(1, "issue_new", {"title": "AA 회사 CS 응대", "name": "aa-cs-reply"}),
                         self.call(2, "issue_new", {"title": "말투 보정", "parent": "aa-cs-reply", "later": True, "name": "tone-fix"}),
                         self.call(3, "issue_update", {"code": "aa-cs-reply", "status": "끝남"}),
                         self.call(4, "issue_update", {"code": "aa-cs-reply", "status": "끝남", "subs": "detach"}),
                         self.call(5, "issue_list", {})])
        texts = {o["id"]: o["result"]["content"][0]["text"] for o in out if o["id"]}
        self.assertRegex(texts[1], r"^\[이슈\] 새 메인 ISS-\d{6}-aa-cs-reply 「AA 회사 CS 응대」")   # 만든 뒤 알림 한 줄
        self.assertRegex(texts[2], r"^\[이슈\] 새 서브 ISS-\d{6}-tone-fix 「말투 보정」 ← 「AA 회사 CS 응대」 밑 · 보류")
        self.assertTrue(out[3]["result"]["isError"])
        self.assertIn("사용자에게 바로 묻지", texts[3])                   # 가를 표(2026-12-02 · 예전엔 ①②③ 고르기)
        self.assertIn("-tone-fix", texts[3])
        self.assertFalse(out[4]["result"].get("isError"))
        self.assertIn("-tone-fix", texts[5])
        db = load(self.data)
        self.assertEqual(db["issues"]["1"]["proj"], "my-project")
        self.assertEqual(db["issues"]["1"]["st"], "끝남")
        self.assertIsNone(db["issues"]["2"]["pa"])

    def test_sub_work_keeps_the_main_alive_but_listing_does_not(self):
        """팀원 배포 준비 검증 b2·b3: 날마다 서브를 만들고 끝내면 메인도 다룬 것 → 8일째에도 안 잊힘.
        날마다 목록만 보면 다룬 것이 아님 → 8일째 잊혀져가는(보기만 해도 안 잊히면 30일 구멍이 다시 생긴다)."""
        day = lambda k: "2026-11-%02dT03:00:00+00:00" % (1 + k)
        work, look = os.path.join(self.tmp, "work"), os.path.join(self.tmp, "look")
        for d in (work, look):
            self.data = d
            self.talk([self.call(1, "issue_new", {"title": "분기 보고서 작성", "name": "quarter-report"})], ISSUE_TRACKER_NOW=day(0))
        for k in range(1, 9):
            self.data = work
            self.talk([self.call(1, "issue_new", {"title": "표 %d 고치기" % k, "parent": "quarter-report",
                                                  "name": "table-fix-%d" % k}),
                       self.call(2, "issue_update", {"code": "table-fix-%d" % k, "status": "끝남"})], ISSUE_TRACKER_NOW=day(k))
            self.data = look
            self.talk([self.call(1, "issue_list", {}), self.call(2, "issue_list", {"view": True, "all": True})],
                      ISSUE_TRACKER_NOW=day(k))
        self.assertIn("잊혀진·잊혀져가는 이슈 없음", cli(["notice"], work, ISSUE_TRACKER_NOW=day(8)).stdout)
        self.assertIn("잊혀져가는 1", cli(["notice"], look, ISSUE_TRACKER_NOW=day(8)).stdout)

    def test_tool_says_when_it_set_a_broken_file_aside(self):
        os.makedirs(self.data)
        open(os.path.join(self.data, "issues.json"), "w", encoding="utf-8").write("{깨짐")
        out = self.talk([self.call(1, "issue_new", {"title": "새 일", "name": "new-work"})])
        text = out[0]["result"]["content"][0]["text"]
        kept = [f for f in os.listdir(self.data) if f.startswith("issues.json.broken")]
        self.assertEqual(len(kept), 1)
        self.assertTrue(text.startswith("[이슈] 새 메인 ISS-"), text)
        self.assertIn(kept[0], text)

    def test_list_view_is_the_terminal_tree_for_this_folder(self):
        out = self.talk([self.call(1, "issue_new", {"title": "메인 일", "name": "main-work"}),
                         self.call(2, "issue_list", {"view": True}),
                         self.call(3, "issue_list", {"view": True, "all": True})])
        self.assertTrue(out[1]["result"]["content"][0]["text"].startswith("이슈 추적기"))
        self.assertIn("메인 일", out[2]["result"]["content"][0]["text"])

    def test_bad_requests_do_not_kill_server(self):
        out = self.talk([self.init(), "{깨진 줄", {"jsonrpc": "2.0", "id": 7, "method": "no/such"},
                         self.call(8, "no_such_tool", {}), self.call(9, "issue_new", {}),
                         self.call(10, "issue_update", {"code": "Z-9", "status": "끝남"}),
                         self.call(11, "issue_new", {"title": "살아 있음", "name": "still-alive"})])
        by = {o["id"]: o for o in out}
        self.assertEqual(by[7]["error"]["code"], -32601)
        self.assertTrue(by[8]["result"]["isError"] or "error" in by[8])
        self.assertTrue(by[9]["result"]["isError"])
        self.assertTrue(by[10]["result"]["isError"])
        self.assertTrue(by[11]["result"]["content"][0]["text"].startswith("[이슈] 새 메인 ISS-"))


class TerminalCommand(unittest.TestCase):
    def setUp(self):
        self.tmp = support.tmpdir("it-cli-", self)
        self.data = os.path.join(self.tmp, "data")
        self.cwd = os.path.join(self.tmp, "proj-x")
        os.makedirs(self.cwd)

    def test_new_set_view_export(self):
        self.assertRegex(cli(["new", "메인 일", "--name", "main-work"], self.data, cwd=self.cwd).stdout,
                         r"^\[이슈\] 새 메인 ISS-\d{6}-main-work 「메인 일」")
        self.assertEqual(cli(["new", "서브 일", "--name", "sub-work", "--parent", "main-work", "--later"], self.data,
                             cwd=self.cwd).returncode, 0)
        p = cli(["set", "main-work", "--status", "끝남"], self.data, cwd=self.cwd)
        self.assertEqual(p.returncode, 3)                                  # 가를 것이 있다(아무것도 안 바뀜)
        self.assertIn("사용자에게 바로 묻지", p.stdout + p.stderr)
        self.assertEqual(cli(["set", "main-work", "--status", "끝남", "--subs", "close"], self.data, cwd=self.cwd).returncode, 0)
        view = cli(["view"], self.data, cwd=self.cwd).stdout
        self.assertIn("메인 일", view)
        js = os.path.join(self.tmp, "trees.js")
        jf = os.path.join(self.tmp, "tree.json")
        self.assertEqual(cli(["export", "--js", js, "--json", jf, "--key", "d1129"], self.data).returncode, 0)
        self.assertIn('"d1129"', open(js, encoding="utf-8").read())
        self.assertRegex(json.load(open(jf, encoding="utf-8"))["finished_trees"][0]["code"], r"^ISS-\d{6}-main-work$")

    def test_view_on_fresh_install_is_not_empty(self):
        out = cli(["view"], os.path.join(self.tmp, "never-made"), cwd=self.cwd).stdout
        self.assertIn("일을 맡기면 알아서 이슈로 만듭니다", out)

    def test_terminal_does_not_write_in_a_pm_folder(self):
        """Claude 가 Bash 로 이 명령을 부르면 도구를 막아도 같은 우회로가 된다 — PM 폴더에서는 new·set 을 거절한다(종료 2).
        보기(list·view·notice)는 된다."""
        pm = os.path.join(self.tmp, "my-pm")
        os.makedirs(os.path.join(pm, ".pmcc"))
        open(os.path.join(pm, ".pmcc", "config.json"), "w", encoding="utf-8").write("{}")
        self.assertEqual(cli(["new", "다른 폴더 일", "--name", "other-work"], self.data, cwd=self.cwd).returncode, 0)
        before = load(self.data)
        for args in (["new", "PM 폴더 일", "--name", "pm-work"], ["set", "other-work", "--status", "끝남"],
                     ["set", "other-work", "--title", "새 제목"]):
            for cwd, kw in ((pm, {}), (self.cwd, {"CLAUDE_PROJECT_DIR": pm})):
                p = cli(args, self.data, cwd=cwd, **kw)
                self.assertEqual(p.returncode, 2, (args, cwd, p.stdout, p.stderr))
                self.assertIn("PMCC 이슈", p.stderr)
        self.assertEqual(load(self.data)["issues"], before["issues"])
        self.assertIn("다른 폴더 일", cli(["view"], self.data, cwd=pm).stdout)
        self.assertEqual(cli(["list", "--all"], self.data, cwd=pm).returncode, 0)
        self.assertEqual(cli(["notice"], self.data, cwd=pm).returncode, 0)

    @support.posix_only("확장자 없는 파이썬 대본을 경로로 바로 실행하는 꼴(#! 줄 · 실행 권한)은 맥·리눅스에만 있다")
    def test_cli_is_executable_and_runs_by_path(self):
        self.assertTrue(os.access(CLI, os.X_OK))
        p = subprocess.run([CLI, "list"], capture_output=True, text=True, encoding="utf-8", env=base_env(self.data), cwd=self.cwd,
                           timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)

    @support.posix_only("바로가기(symlink) 만들기에 윈도우는 관리자·개발자 모드가 필요하다")
    def test_cli_runs_through_symlink(self):
        link = os.path.join(self.tmp, "it-link")
        os.symlink(CLI, link)
        p = subprocess.run([PY, link, "list"], capture_output=True, text=True, encoding="utf-8", env=base_env(self.data),
                           cwd=self.cwd, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)


def mcp_server_env(root, base):
    """Claude Code 가 장터 설치본의 도구 서버에 주는 환경을 흉내 낸다(실측 s8 E1-A·E1-B · v2.1.332):
    세션 환경(+ Claude Code 가 넣는 CLAUDE_PLUGIN_DATA·ROOT) 위에 .mcp.json 의 env 칸을 덮어쓰되,
    그 칸의 ${CLAUDE_PLUGIN_ROOT} 는 풀고 ${CLAUDE_PLUGIN_DATA} 는 글자 그대로 둔다."""
    env = dict(base)
    srv = json.load(open(os.path.join(root, ".mcp.json"), encoding="utf-8"))["mcpServers"]["tracker"]
    for k, v in (srv.get("env") or {}).items():
        env[k] = str(v).replace("${CLAUDE_PLUGIN_ROOT}", root)
    return env


class InstalledLayout(unittest.TestCase):
    """팀원 배포 준비 크리티컬: 실제 GitHub 장터 설치본에서 훅과 도구 서버가 다른 기록 폴더를 써 잊힘 알림이 안 떴다.
    지난 시험은 이 폴더(=--plugin-dir 꼴)에서만 돌아 기본 이름이 우연히 같았다. 여기서는 플러그인을 장터 설치 자리
    (<설정>/plugins/cache/<장터>/<플러그인>/<판>/)에 복사해, Claude Code 가 주는 환경 그대로 훅·도구 서버·터미널 명령을 돌린다."""

    def setUp(self):
        self.tmp = support.tmpdir("it-inst-", self)
        self.cfg = os.path.join(self.tmp, "cfg")
        self.work = os.path.join(self.tmp, "분기보고서")
        os.makedirs(self.work)

    def install(self, root):
        shutil.copytree(PLUGIN, root, ignore=shutil.ignore_patterns("__pycache__"))
        return root

    def env(self, root, data=None, now=NOW, **kw):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"CLAUDE_CONFIG_DIR": self.cfg, "CLAUDE_PLUGIN_ROOT": root, "ISSUE_TRACKER_NOW": now,
                    "CLAUDE_PROJECT_DIR": self.work,
                    "ISSUE_TRACKER_WINDOW": "0"})     # 진짜 설치와 같은 꼴이라 창을 띄우려 한다(반증 1차 크리티컬 1 · 덫이 잡음)
        if data:
            env["CLAUDE_PLUGIN_DATA"] = data
        env.update(kw)
        return env

    def session_start(self, root, env):
        p = subprocess.run([PY, os.path.join(root, "hooks", "hook.py"), "SessionStart"], capture_output=True, text=True, encoding="utf-8",
                           input=json.dumps({"session_id": "s1", "cwd": self.work, "source": "startup"}), env=env,
                           cwd=self.work, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout).get("systemMessage", "") if p.stdout.strip() else ""

    def server_call(self, root, env, name, args):
        msgs = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18",
                 "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
                {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}]
        p = subprocess.run([PY, os.path.join(root, "mcp", "server.py")], capture_output=True, text=True, encoding="utf-8", env=env,
                           input="\n".join(json.dumps(m, ensure_ascii=False) for m in msgs) + "\n", cwd=self.work, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return [json.loads(l) for l in p.stdout.splitlines() if l.strip()][1]["result"]["content"][0]["text"]

    def terminal(self, root, args, env):
        """Bash 로 부르는 꼴 — Claude Code 는 Bash 명령에 CLAUDE_PLUGIN_DATA 를 넘기지 않는다."""
        env = {k: v for k, v in env.items() if k not in ("CLAUDE_PLUGIN_DATA", "CLAUDE_PLUGIN_ROOT")}
        return subprocess.run([PY, os.path.join(root, "bin", "issue-tracker")] + args, capture_output=True, text=True, encoding="utf-8",
                              env=env, cwd=self.work, timeout=30)

    def data_dirs(self):
        base = os.path.join(self.cfg, "plugins", "data")
        return sorted(d for d in os.listdir(base) if os.path.exists(os.path.join(base, d, "issues.json"))) if os.path.isdir(base) else []

    def test_marketplace_install_hook_server_and_terminal_share_one_folder(self):
        root = self.install(os.path.join(self.cfg, "plugins", "cache", "claude-issue-tracker", "issue-tracker", "b151e7e"))
        data = os.path.join(self.cfg, "plugins", "data", "issue-tracker-claude-issue-tracker")
        base = self.env(root, data)
        # 도구 서버는 세션이 열릴 때 훅과 함께 뜨고 그때 기록 자리를 정한다 — 훅이 파일을 만들기 전이다(옛 판은 여기서 갈렸다)
        out = self.server_call(root, mcp_server_env(root, base), "issue_new", {"title": "분기 보고서 작성", "name": "quarter-report"})
        self.assertIn("만들었습니다", out)
        self.session_start(root, base)
        self.assertEqual(self.data_dirs(), ["issue-tracker-claude-issue-tracker"])          # 한 곳만
        db = json.load(open(os.path.join(data, "issues.json"), encoding="utf-8"))
        self.assertEqual([i["title"] for i in db["issues"].values()], ["분기 보고서 작성"])
        self.assertIn("분기 보고서 작성", self.terminal(root, ["view"], base).stdout)
        later = self.env(root, data, now="2026-12-06T03:00:00+00:00")                        # 16일 뒤 새 세션 첫 줄
        self.assertIn("잊혀진 1", self.session_start(root, later))
        # Claude Code 가 값을 안 줘도(또는 풀리지 않은 글자로 줘도) 같은 곳
        for given in (None, "${CLAUDE_PLUGIN_DATA}"):
            out = self.server_call(root, self.env(root, given), "issue_list", {"all": True})
            self.assertIn("분기 보고서 작성", out, given)
        self.assertEqual(self.data_dirs(), ["issue-tracker-claude-issue-tracker"])

    def test_plugin_dir_layout_also_shares_one_folder(self):
        root = self.install(os.path.join(self.tmp, "dev", "issue-tracker"))
        data = os.path.join(self.cfg, "plugins", "data", "issue-tracker-inline")
        base = self.env(root, data)
        self.server_call(root, mcp_server_env(root, base), "issue_new", {"title": "개발판 일", "name": "dev-work"})
        self.session_start(root, base)
        self.assertEqual(self.data_dirs(), ["issue-tracker-inline"])
        self.assertIn("개발판 일", self.terminal(root, ["view"], base).stdout)

    def seed(self, name, titles, now="2026-11-10T03:00:00+00:00"):
        d = os.path.join(self.cfg, "plugins", "data", name)
        for k, t in enumerate(titles, 1):
            p = subprocess.run([PY, CLI, "new", t, "--name", "seed-work-%d" % k], capture_output=True, text=True, encoding="utf-8", cwd=self.work,
                               timeout=30,
                               env=base_env(d, ISSUE_TRACKER_NOW=now))
            self.assertEqual(p.returncode, 0, p.stderr)
        return d

    def test_records_split_by_the_old_bug_are_moved_once(self):
        """옛 판으로 갈려 쓰인 기록(이슈는 inline · 처음 안내 표시는 장터 이름 쪽)을 잃지 않게 — 세션 시작에 한 번 옮겨 온다."""
        root = self.install(os.path.join(self.cfg, "plugins", "cache", "claude-issue-tracker", "issue-tracker", "b151e7e"))
        data = os.path.join(self.cfg, "plugins", "data", "issue-tracker-claude-issue-tracker")
        inline = self.seed("issue-tracker-inline", ["분기 보고서 작성", "거래처 표 정리"])
        before = open(os.path.join(inline, "issues.json"), "rb").read()
        os.makedirs(data)                                                                   # 옛 판 훅이 남긴 것: 처음 안내 표시뿐
        with open(os.path.join(data, "issues.json"), "w", encoding="utf-8") as fh:
            json.dump({"v": 1, "seq": 0, "roots": 0, "issues": {}, "welcomed": "2026-11-10T03:00:00+00:00"}, fh)
        msg = self.session_start(root, self.env(root, data))                                  # 10일 뒤
        self.assertIn("옮겨 왔습니다", msg)
        self.assertIn("issue-tracker-inline", msg)
        self.assertIn("잊혀져가는 2", msg)
        self.assertLess(msg.index("잊혀져가는"), msg.index("옮겨 왔습니다"))                    # 첫 줄은 잊힘 알림
        self.assertEqual(len(json.load(open(os.path.join(data, "issues.json"), encoding="utf-8"))["issues"]), 2)
        self.assertEqual(open(os.path.join(inline, "issues.json"), "rb").read(), before)
        self.assertNotIn("옮겨 왔습니다", self.session_start(root, self.env(root, data)))       # 한 번만

    def test_two_other_records_are_not_guessed(self):
        root = self.install(os.path.join(self.cfg, "plugins", "cache", "claude-issue-tracker", "issue-tracker", "b151e7e"))
        data = os.path.join(self.cfg, "plugins", "data", "issue-tracker-claude-issue-tracker")
        a = self.seed("issue-tracker-inline", ["가 일"])
        self.seed("issue-tracker-pmcc-team", ["나 일", "다 일"])
        msg = self.session_start(root, self.env(root, data))
        self.assertNotIn("옮겨 왔습니다", msg)
        self.assertIn("issue-tracker-inline(1개)", msg)
        self.assertIn("issue-tracker-pmcc-team(2개)", msg)
        self.assertIn(" adopt ", msg)
        env = self.env(root, data)
        p = self.terminal(root, ["adopt", a], env)                                          # 사람이 고른다
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("옮겨 왔습니다", p.stdout)
        self.assertIn("가 일", self.terminal(root, ["view"], env).stdout)
        p = self.terminal(root, ["adopt", a], env)                                          # 이미 이슈가 있으면 거절
        self.assertEqual(p.returncode, 2)

    def cache_root(self):
        return self.install(os.path.join(self.cfg, "plugins", "cache", "claude-issue-tracker", "issue-tracker", "b151e7e"))

    def test_two_other_records_notice_can_be_typed_as_written(self):
        """검증 결함 1: 안내는 폴더 이름만 보여 주는데 adopt 는 전체 경로를 요구해, 안내대로 치면 실패했다(rc 2).
        안내에 적힌 명령을 글자 그대로 쳐도 돌고, 이름만 줘도 같은 기록 자리에서 찾는다."""
        import re
        import shlex
        root = self.cache_root()
        data = os.path.join(self.cfg, "plugins", "data", "issue-tracker-claude-issue-tracker")
        self.seed("issue-tracker-inline", ["가 일"])
        self.seed("issue-tracker-pmcc-team", ["나 일", "다 일"])
        msg = self.session_start(root, self.env(root, data))
        m = re.search(r"예: (python3 .+? adopt [^\s·]+)", msg)
        self.assertTrue(m, msg)
        argv = shlex.split(m.group(1))
        self.assertEqual(argv[0], "python3")
        env = self.env(root, data)                                                          # 터미널 꼴(Claude Code 값 없음)
        p = subprocess.run([PY] + argv[1:], capture_output=True, text=True, encoding="utf-8", timeout=30, cwd=self.work,
                           env={k: v for k, v in env.items() if k not in ("CLAUDE_PLUGIN_DATA", "CLAUDE_PLUGIN_ROOT")})
        self.assertEqual(p.returncode, 0, (p.stdout, p.stderr))
        self.assertIn("옮겨 왔습니다", p.stdout)
        self.assertEqual(len(json.load(open(os.path.join(data, "issues.json"), encoding="utf-8"))["issues"]), 1)

    def test_adopt_by_name_and_listing_again(self):
        root = self.cache_root()
        data = os.path.join(self.cfg, "plugins", "data", "issue-tracker-claude-issue-tracker")
        self.seed("issue-tracker-inline", ["가 일"])
        self.seed("issue-tracker-pmcc-team", ["나 일", "다 일"])
        env = self.env(root, data)
        p = self.terminal(root, ["adopt"], env)                                             # 다시 보는 길: 고를 곳 목록
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("issue-tracker-inline(1개)", p.stdout)
        self.assertIn("issue-tracker-pmcc-team(2개)", p.stdout)
        p = self.terminal(root, ["adopt", "issue-tracker-claude-issue-tracker"], env)       # 자기 자신은 안 됨(비어 있어도)
        self.assertEqual(p.returncode, 2)
        self.assertIn("지금 쓰는 기록 자리", p.stderr)
        p = self.terminal(root, ["adopt", "issue-tracker-pmcc-team"], env)                  # 이름만으로
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("나 일", self.terminal(root, ["view"], env).stdout)
        p = self.terminal(root, ["adopt", "../../elsewhere"], env)                          # 이름 아닌 상대 경로를 이름으로 읽지 않음
        self.assertEqual(p.returncode, 2)

    def test_two_other_records_notice_is_told_once(self):
        """검증 결함 2: 「다른 기록 자리 여러 곳」 안내가 이슈를 만들 때까지 세션마다 되풀이됐다(끌 방법 없음).
        한 번 알린 뒤에는 조용히 있고, 다시 보는 길은 터미널 명령(adopt)으로 둔다. 고를 곳이 늘면 한 번 더 알린다."""
        root = self.cache_root()
        data = os.path.join(self.cfg, "plugins", "data", "issue-tracker-claude-issue-tracker")
        self.seed("issue-tracker-inline", ["가 일"])
        self.seed("issue-tracker-pmcc-team", ["나 일"])
        first = self.session_start(root, self.env(root, data))
        self.assertIn("다른 기록 자리 2곳", first)
        self.assertIn("다시 보기", first)
        self.assertNotIn("다른 기록 자리", self.session_start(root, self.env(root, data)))
        self.assertNotIn("다른 기록 자리", self.session_start(root, self.env(root, data)))
        self.seed("issue-tracker-third", ["라 일"])
        self.assertIn("다른 기록 자리 3곳", self.session_start(root, self.env(root, data)))
        self.assertNotIn("다른 기록 자리", self.session_start(root, self.env(root, data)))

    def test_this_record_has_issues_so_nothing_is_moved_told_or_rewritten(self):
        """검증 결함 3: 훅의 바깥 조건(지금 기록이 비었을 때만)을 지워도 시험이 초록이었다. 지금 기록에 이슈가 있으면
        다른 자리 기록을 옮기지도 알리지도 않고, 기록 파일을 다시 쓰지도 않는다(세션마다 파일을 새로 쓰지 않게)."""
        root = self.cache_root()
        data = self.seed("issue-tracker-claude-issue-tracker", ["지금 일"], now="2026-11-19T03:00:00+00:00")
        self.seed("issue-tracker-inline", ["옛 일"])
        path = os.path.join(data, "issues.json")
        raw = json.load(open(path, encoding="utf-8"))
        raw["auto_told"] = "2026-11-19T03:00:00+00:00"      # 0.6.0 안내를 이미 본 사람(안내 한 번 쓰기는 chk_auto_structure News)
        raw["allow_told"] = "2026-11-19T03:00:00+00:00"     # 윈도우 「명령줄을 읽지 못해」 안내를 이미 본 사람(한 번 쓰기는 chk_windows AllowNoticeOnce)
        json.dump(raw, open(path, "w", encoding="utf-8"), ensure_ascii=False)

        def stamp():
            s = os.stat(path)
            return s.st_ino, s.st_mtime_ns, open(path, "rb").read()
        for extra in (None, "issue-tracker-pmcc-team"):                                     # 다른 자리 한 곳 · 두 곳
            if extra:
                self.seed(extra, ["또 옛 일"])
            before = stamp()
            msg = self.session_start(root, self.env(root, data))
            self.assertNotIn("옮겨 왔습니다", msg)
            self.assertNotIn("다른 기록 자리", msg)
            self.assertEqual(stamp(), before, extra)

    def test_forgotten_notice_is_always_the_first_line(self):
        """검증 발견: 옮겨 온 기록에 모양이 틀린 이슈가 있으면 「건너뛰었습니다」가 첫 줄을 차지해 잊힘 알림이 둘째 줄로 밀렸다.
        잊힘 알림은 언제나 첫 줄이다(옮긴 기록의 틀린 이슈 · 예전에 깨진 파일 · 옮김 안내가 함께 있어도)."""
        root = self.cache_root()
        data = os.path.join(self.cfg, "plugins", "data", "issue-tracker-claude-issue-tracker")
        src = self.seed("issue-tracker-inline", ["옛 일"], now="2026-11-01T03:00:00+00:00")
        raw = json.load(open(os.path.join(src, "issues.json"), encoding="utf-8"))
        raw["issues"]["9"] = {"code": "Z"}
        json.dump(raw, open(os.path.join(src, "issues.json"), "w", encoding="utf-8"), ensure_ascii=False)
        os.makedirs(data)
        with open(os.path.join(data, "issues.json.broken-20261101000000"), "w", encoding="utf-8") as fh:
            fh.write("{깨짐")
        msg = self.session_start(root, self.env(root, data))
        lines = msg.split("\n")
        self.assertTrue(lines[0].startswith("이슈 추적기: 잊혀진 1"), lines)
        self.assertIn("건너뛰었습니다", msg)
        self.assertIn("옮겨 왔습니다", msg)
        self.assertIn("예전에 읽지 못한 저장 파일", msg)


class PluginFiles(unittest.TestCase):
    def test_manifest_and_mcp_config(self):
        man = json.load(open(os.path.join(PLUGIN, ".claude-plugin", "plugin.json"), encoding="utf-8"))
        self.assertEqual(man["name"], "issue-tracker")
        mcp = json.load(open(os.path.join(PLUGIN, ".mcp.json"), encoding="utf-8"))
        srv = mcp["mcpServers"]["tracker"]
        self.assertIn("${CLAUDE_PLUGIN_ROOT}", " ".join([srv["command"]] + srv.get("args", [])))

    def test_mcp_config_does_not_overwrite_the_plugin_data_claude_code_gives(self):
        """장터 설치에서 Claude Code 는 env 칸의 ${CLAUDE_PLUGIN_DATA} 를 풀지 않고 글자 그대로 넘겨, 스스로 넣어 준
        올바른 값을 덮었다(실측 s8: env 칸 있음 → 서버가 '${CLAUDE_PLUGIN_DATA}' 를 받음 · 없음 → 훅과 같은 폴더)."""
        raw = open(os.path.join(PLUGIN, ".mcp.json"), encoding="utf-8").read()
        self.assertNotIn("CLAUDE_PLUGIN_DATA", raw)

    def test_commands_open_no_shell_and_are_user_only(self):
        """5단계: 머리말 allowed-tools: Bash(python3:*) 는 명령이 도는 동안 python3 로 시작하는 Bash 를 모두 열었다(검증 미확인 2·3).
        이제 명령은 도구 서버로만 일하고, 모델이 Skill 로 먼저 부르지 않게 사용자 전용으로 둔다."""
        d = os.path.join(PLUGIN, "commands")
        files = sorted(f for f in os.listdir(d) if f.endswith(".md"))
        self.assertEqual(files, ["connect.md", "issues.md", "new.md", "update.md", "window.md"])   # update.md: 새 판 확인(2026-12-02)
        for f in files:
            src = open(os.path.join(d, f), encoding="utf-8").read()
            head = src.split("---", 2)[1]
            self.assertNotIn("allowed-tools", head, f)
            self.assertIn("disable-model-invocation: true", head, f)
            self.assertNotIn("!`", src, f)
            self.assertNotIn("Bash", src, f)
            self.assertIn("mcp__plugin_issue-tracker_tracker__", src, f)
        new = open(os.path.join(d, "new.md"), encoding="utf-8").read()          # PM 폴더에서 거절되면 다른 길로 만들지 않게
        self.assertIn("PMCC 이슈", new)
        self.assertIn("다른 길로 만들지 않", new)

    def test_temp_folders_only_through_support(self):
        """검증 발견: 시험이 한 번 돌 때마다 운영체제 임시 폴더에 it-* 폴더 80개를 남겼다(58,613개 쌓임).
        임시 폴더는 support.tmpdir 로만 만든다(끝나면 지움) — 시험 파일에서 mkdtemp 를 바로 부르지 않는다."""
        for f in sorted(os.listdir(HERE)):
            if f.endswith(".py") and f != "support.py":
                src = open(os.path.join(HERE, f), encoding="utf-8").read()
                for needle in ("mk" "dtemp(", "mk" "stemp("):                                  # 이 줄 자신에 걸리지 않게 나눠 씀
                    self.assertNotIn(needle, src, f)

    def test_team_screen_texts_follow_the_tone_rules(self):
        """팀원이 읽는 화면 글(알림·목록·카드·거절·명령 메뉴 설명·도구 설명·플러그인 설명)에 줄표 「—」와 쓰지 않기로 한 낱말
        (「나무」 → 메인 이슈 · 「잊힌」 → 잊혀진 · 「살아 있는」 → 진행 중인)이 없다(말투 정본 기호 1 · 낱말 14).
        코드 안의 글자(설명 주석 제외)를 모두 본다. vendor/ 는 PM 이슈 파일을 읽는 규칙의 사본이라 뺀다."""
        import ast
        banned = ("—", "나무", "잊힌", "살아 있")
        hits = []
        files = [os.path.join(PLUGIN, "bin", "issue-tracker"), os.path.join(PLUGIN, "hooks", "hook.py"),
                 os.path.join(PLUGIN, "mcp", "server.py")]
        for root, dirs, names in os.walk(os.path.join(PLUGIN, "lib")):
            dirs[:] = [d for d in dirs if d not in ("vendor", "__pycache__")]
            files += [os.path.join(root, n) for n in names if n.endswith(".py")]
        for f in files:
            tree = ast.parse(open(f, encoding="utf-8").read())
            docs = set()
            for node in ast.walk(tree):
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body \
                        and isinstance(node.body[0], ast.Expr) and isinstance(getattr(node.body[0], "value", None), ast.Constant):
                    docs.add(id(node.body[0].value))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
                    for w in banned:
                        if w in node.value:
                            hits.append("%s:%d %s %r" % (os.path.relpath(f, PLUGIN), node.lineno, w, node.value[:50]))
        for f in ("issues.md", "new.md", "window.md"):
            src = open(os.path.join(PLUGIN, "commands", f), encoding="utf-8").read()
            hits += ["commands/%s %s" % (f, w) for w in banned if w in src]
        man = json.load(open(os.path.join(PLUGIN, ".claude-plugin", "plugin.json"), encoding="utf-8"))
        hits += ["plugin.json %s" % w for w in banned if w in man["description"]]
        self.assertEqual(hits, [])

    def test_no_outside_imports(self):
        """표준 라이브러리만 — 네트워크 모듈도 없다. 예외 하나: 새 판 확인(lib/update_check.py)은 표준 urllib 로 원본 저장소의
        판 번호·바뀐 점 파일 둘만 읽는다(2026-12-02 · 원님 「저장소는 공개로 돌리자」 → 로그인 없는 확인이 기본 길). 그 파일도 바깥
        설치(requests 등)는 안 된다. 시험 예외 하나: checks/chk_update.py 는 시간 상한을 재려고 127.0.0.1 에 잠깐 응답기를 띄운다
        (socket · 반증 2026-12-02 ⑧ · 플러그인 코드가 아니라 시험)."""
        banned = ("requests", "urllib", "http.client", "socket", "yaml")
        allowed = {(os.path.join(PLUGIN, "lib", "update_check.py"), "urllib"), (os.path.join(PLUGIN, "checks", "chk_update.py"), "socket")}
        for root, _, files in os.walk(PLUGIN):
            for f in files:
                if f.endswith(".py") or f == "issue-tracker":
                    path = os.path.join(root, f)
                    src = open(path, encoding="utf-8").read()
                    for b in banned:
                        if (path, b) in allowed:
                            continue
                        self.assertNotIn("import " + b, src, (f, b))


if __name__ == "__main__":
    unittest.main()
