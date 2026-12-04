"""Mindshare 폴더에서도 새 결과물을 하위 이슈로 세우게 한다(0.8.0 · ISS-2026-12-04-mindshare-subissue-miss).

무슨 일이 있었나(2026-12-04): Mindshare 폴더에서 사용자가 새 결과물(보유 쿠폰 목록 개선 시안)을 맡겼는데, Claude 가 하위 이슈를
만들지 않고 메인에 바로 붙였다(`ms link <메인>`). 이 추적기 창은 Mindshare 장부의 이슈를 읽어 그리므로 그 일이 줄로 안 보였다.
플러그인은 그 폴더에서 일부러 아무 말도 안 했고(11-30 판단 · 사용자 결정 아님), 턴 끝 확인은 어느 폴더에도 없었다.
사용자 말(요지): 「스스로 정하고 한 줄로 알리면 그 알린 이슈를 알아서 이슈 추적기에 쌓는 것」 · 「플러그인을 설치한 다른 맥에서 똑같이
Mindshare 를 쓰고 있다면?」 → 고칠 곳 = 플러그인. 경계: 플러그인은 Mindshare 장부에 쓰지 않는다(읽기만 · 11-30 허락).
만드는 손은 Claude 가 그 폴더 Mindshare 명령(add --parent)을 Bash 로 부르는 것이다.

지킬 것:
  Judge       놓친 실제 말(경로는 지어낸 것으로 바꿈)은 새 일 · 잡담·질문·고침·결정 답·조사 부탁은 아님 · 기준 예시
  Rule        Mindshare 폴더: 세션 시작에 짧은 규칙(그 폴더 명령 앞부분이 실린 add --parent) · 매 말 한 줄 · 새 일로 보이는 말엔 콕 집은 한 줄 ·
              사람 화면 글 없음 · 이 추적기 도구 규칙(issue_new)은 안 실음 · 명령을 못 뽑으면 「그 폴더 Mindshare 의 add --parent」 ·
              규칙 끄기(ISSUE_TRACKER_GUIDE=off) · 헤드리스 · 하위 담당은 아무것도 안 함 · 글 크기 상한
  StopCheck   새 일로 보이는 말 뒤 장부에 새 이슈가 없으면 한 번 막음(안내에 add --parent · link 만으론 안 채워짐) · 두 번째 끝내기 통과 ·
              말 뒤에 새 이슈가 생겼으면 통과 · 말 전에 생긴 이슈는 안 셈 · 잡담·질문은 안 막음 · 새 말이 앞 말을 대신함 ·
              장부를 못 읽으면 안 막음 · 기계 글은 안 적음 · 말 원문·세션 번호는 안 남김 · 5초 안
  Unchanged   PM 이슈 파일·PM 폴더·md 폴더는 지금 그대로(규칙 없음 · 막음 없음)
  LedgerPath  Mindshare 설치기가 shlex 로 따옴표를 붙인 장부 경로(빈칸 · 한글)도 찾아 연결한다 · 명령 앞부분이 그대로 다시 풀린다
지어낸 폴더·제목만 쓴다(놓친 실제 말은 사용자가 쓴 문장이되 경로는 지어낸 것).
"""
from __future__ import annotations

import json
import os
import shlex
import sqlite3
import subprocess
import sys
import time
import unittest

import support as F  # noqa: E402  임시 폴더 · 창 덫

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "lib", "connect"))
import issues_core as ic  # noqa: E402
import registry  # noqa: E402
import onboard  # noqa: E402

HOOK = os.path.join(PLUGIN, "hooks", "hook.py")
PY = sys.executable
NOW = "2026-12-04T00:00:00+00:00"
FAKE_PY = "/opt/fake/.venv/bin/python"
PLUGIN_RULE_HEAD = "[이슈 추적기 · 이슈 자동 정리]"
MS_HEAD = "[이슈 추적기 · Mindshare]"

# 놓친 실제 말(2026-12-04 08:45 KST · Mindshare 대화). 화면 캡처 두 장을 끌어다 붙인 꼴 그대로이되 경로는 지어낸 것으로 바꿨다.
MISSED = ("그리고 '내 쿠폰 보기'를 눌렀을때 '/Users/someone/Desktop/스크린샷 2026-12-04 오전 8.45.02.png', 목록이 나오는 형태도 "
          "너무 촌스럽거든? '/var/folders/zz/abc123/T/TemporaryItems/NSIRD_screencaptureui_Xyz/스크린샷 2026-12-04 오전 8.45.29.png' "
          "이 부분도 목록 보여주는 방식 개선해줘")
MISSED_SHORT = "그리고 '내 쿠폰 보기'를 눌렀을때 … 목록이 나오는 형태도 너무 촌스럽거든? … 이 부분도 목록 보여주는 방식 개선해줘"
# 새 일이 아닌 말(같은 대화의 꼴을 지어낸 낱말로 옮김)
NOT_NEW = [
    "브리핑",
    "웅 올려",
    "진행해줘",
    "회사 기억 다시 연결했어 아카이빙 할 게 있으면 지금 해줘",
    "큰 그림에서 영어 글자를 빼고 앞 문구를 그만큼 여유 있게 배치하는게 좋을 것 같아.",
    "결정하기 전에 궁금한게 있어 위 번호들은 어떻게 메인에서 파생된거야? 그리고 왜 추적기에 안 잡히는거야?",
    "그렇다면 한가지 더 질문 앞 질문은 메인 이슈에 대한 선택을 묻는거야?",
    "D1176 확정 \nD1177 B로 가자",
    "보내기 작업 제대로 넘어간거야?",
    "근데 방금 텔레그램으로 온 메시지는 좀 이상했거든? 확인해줘",
    "비즈사이트 작업은 어떻게 되어가?",
    "이 문장 표현 좀 개선해줘 너무 길어",
    # 실제 대화에 되돌려 본 헛걸림 꼴(지어낸 낱말로 옮김 · new_work 머리 ③)
    "이건 이슈로 만들지 말고 그냥 확인 후 답변해줘",
    "그 일은 우선 완료처리해줘. 수정요청사항이 생기면 다시 얘기할게",
    "수정사항 전달할게 1. 맨 아래 작은 설명글은 지워줘 2. 그 영역만큼 여유 있게 써줘",
    "그 설명 자료는 html 형태로 만들어져 있는거야?",
]


def make_ms_folder(root, ledger, python=FAKE_PY, name="settings.json", raw_command=None):
    """Mindshare 설치기(mindshare/install.py install_hooks)와 같은 꼴: [파이썬, -P, -m, mindshare.cli, --project, 뿌리, --ledger, 장부, hook, 이름]
    을 shlex.join 으로 한 줄로 · 이벤트마다 한 줄."""
    base = [python, "-P", "-m", "mindshare.cli", "--project", root, "--ledger", ledger, "hook"]
    hooks = {}
    for event, hname in (("PreToolUse", "pretool"), ("Stop", "stop"), ("SessionStart", "session-start"),
                         ("UserPromptSubmit", "user-prompt")):
        cmd = raw_command or shlex.join(base + [hname])
        hooks.setdefault(event, []).append({"hooks": [{"type": "command", "command": cmd, "timeout": 5}]})
    F.write(os.path.join(root, ".claude", name), json.dumps({"hooks": hooks}, ensure_ascii=False))
    return root


def add_issue(db, iid, parent, title, created):
    c = sqlite3.connect(db)
    c.execute("INSERT INTO issues VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (iid, parent, title, "파생", "대기", created, created, None, None, None, None, None, "u-" + iid))
    c.commit()
    c.close()


class Judge(unittest.TestCase):
    def setUp(self):
        import new_work
        self.nw = new_work

    def test_the_missed_real_words_are_new_work(self):
        for text in (MISSED, MISSED_SHORT):
            self.assertEqual(self.nw.looks_like_new_work(text), (True, "개선 요청"), text)

    def test_without_the_improve_rule_the_missed_words_slip(self):
        """정본(PMCC issue_slot) 낱말 묶음만으로는 놓친 말이 안 걸린다 — 「개선 요청」 줄이 이 사본에 더한 까닭."""
        plain = dict(self.nw.CRITERION, rules=tuple(r for r in self.nw.CRITERION["rules"] if r[0] != "개선 요청"))
        self.assertEqual(self.nw.looks_like_new_work(MISSED, criterion=plain), (False, "-"))

    def test_chat_questions_fixes_answers_and_checks_are_not_new_work(self):
        for text in NOT_NEW:
            got, why = self.nw.looks_like_new_work(text)
            self.assertFalse(got, (text, why))

    def test_the_criterion_examples_hold(self):
        for text, want in self.nw.CRITERION["examples"]:
            self.assertEqual(self.nw.looks_like_new_work(text)[0], want, text)

    def test_quoted_paths_with_spaces_are_cut_whole(self):
        core = self.nw._core(MISSED)
        self.assertNotIn("스크린샷", core)
        self.assertNotIn(".png", core)
        self.assertIn("목록 보여주는 방식 개선해줘", core)

    def test_a_broken_criterion_is_refused_whole(self):
        bad = dict(self.nw.CRITERION, rules=(("없는 묶음", True, ("nope",), ()),))
        with self.assertRaises(ValueError):
            self.nw.compile_criterion(bad)


class _Hooked(unittest.TestCase):
    def setUp(self):
        self.tmp = F.tmpdir("it-ms-turn-", self)
        self.data = os.path.join(self.tmp, "data")
        self.ms = os.path.join(self.tmp, "office")
        self.db = F.mindshare_db(os.path.join(self.tmp, "home", ".mindshare", "book.sqlite"))
        make_ms_folder(self.ms, self.db)
        st = ic.Store(self.data)
        with st.tx() as db:
            db["welcomed"] = "2026-11-01T00:00:00+00:00"

    def env(self, folder, **kw):
        e = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        e.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": NOW, "CLAUDE_PROJECT_DIR": folder,
                  "CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "cfg"),
                  "ISSUE_TRACKER_AUTOALLOW": "0", "ISSUE_TRACKER_WINDOW": "0", "ISSUE_TRACKER_UPDATE_CHECK": "0"})
        e.update(F.home_env(os.path.join(self.tmp, "home")))
        e.update(kw)
        return e

    def hook(self, event, folder, payload=None, sid="S1", **kw):
        p = {"hook_event_name": event, "cwd": folder, "session_id": sid}
        p.update(payload or {})
        t = time.monotonic()
        r = subprocess.run([PY, HOOK, event], input=json.dumps(p, ensure_ascii=False), capture_output=True, text=True,
                           encoding="utf-8", env=self.env(folder, **kw), timeout=30)
        self.took = time.monotonic() - t
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout) if r.stdout.strip() else {}

    def ctx(self, out):
        return (out.get("hookSpecificOutput") or {}).get("additionalContext") or ""

    def start(self, folder=None, **kw):
        return self.hook("SessionStart", folder or self.ms, {"source": "startup"}, **kw)

    def say(self, text, folder=None, sid="S1", **kw):
        return self.hook("UserPromptSubmit", folder or self.ms, {"prompt": text}, sid=sid, **kw)

    def stop(self, folder=None, active=False, sid="S1", **kw):
        return self.hook("Stop", folder or self.ms, {"stop_hook_active": active}, sid=sid, **kw)

    def prefix(self):
        return shlex.join([FAKE_PY, "-P", "-m", "mindshare.cli", "--project", self.ms, "--ledger", self.db])


class Rule(_Hooked):
    def test_session_start_gives_the_mindshare_rule_with_the_folder_command(self):
        out = self.start()
        self.assertEqual(registry.get_connection(self.data, self.ms)["kind"], "mindshare_ledger")   # 저절로 연결(사람 손 없음)
        ctx = self.ctx(out)
        self.assertIn(MS_HEAD, ctx)
        self.assertIn(self.prefix() + ' add "<제목>" --parent <메인>', ctx)
        self.assertIn("link", ctx)                                   # 메인에 link 만 하면 안 된다
        self.assertNotIn(PLUGIN_RULE_HEAD, ctx)                      # 이 추적기 기록용 규칙(issue_new 로 만들기)은 안 실음
        self.assertNotIn("묻지 않고 이슈로 만들고(메인·서브", ctx)
        self.assertEqual(out.get("systemMessage"), None)               # 사람 화면 글은 그대로 없음
        self.assertLessEqual(len(ctx.encode("utf-8")), 1400, len(ctx.encode("utf-8")))

    def test_every_word_gets_one_short_line_and_new_work_gets_the_pointed_line(self):
        self.start()
        plain = self.ctx(self.say("비즈사이트 작업은 어떻게 되어가?"))
        self.assertTrue(plain.startswith(MS_HEAD), plain)
        self.assertIn("add --parent", plain)
        self.assertLessEqual(len(plain.encode("utf-8")), 400, len(plain.encode("utf-8")))
        pointed = self.ctx(self.say(MISSED))
        self.assertIn("새 결과물", pointed)
        self.assertIn(self.prefix() + ' add "<제목>" --parent <메인>', pointed)
        self.assertIn("개선 요청", pointed)                            # 알아본 까닭
        self.assertNotIn(PLUGIN_RULE_HEAD, pointed)
        self.assertLessEqual(len(pointed.encode("utf-8")), 800, len(pointed.encode("utf-8")))

    def test_without_a_readable_command_it_names_the_mindshare_add_parent(self):
        os.remove(os.path.join(self.ms, ".claude", "settings.json"))
        registry.save_connection(self.data, self.ms, {"kind": "mindshare_ledger", "cfg": {"db": self.db}, "how": "auto"})
        ctx = self.ctx(self.start())
        self.assertIn("그 폴더 Mindshare 의 add --parent", ctx)
        self.assertNotIn(FAKE_PY, ctx)

    def test_guide_off_headless_and_subagents_get_nothing(self):
        for kw, extra in (({"ISSUE_TRACKER_GUIDE": "off"}, {}), ({"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}, {}),
                          ({}, {"agent_id": "a1", "agent_type": "helper"})):
            self.assertEqual(self.ctx(self.hook("SessionStart", self.ms, dict({"source": "startup"}, **extra), **kw)), "", kw)
            self.assertEqual(self.ctx(self.hook("UserPromptSubmit", self.ms, dict({"prompt": MISSED}, **extra), **kw)), "", kw)
            self.assertEqual(self.hook("Stop", self.ms, dict({"stop_hook_active": False}, **extra), **kw), {}, kw)

    def test_the_refusal_for_this_tracker_tools_names_the_mindshare_command(self):
        self.start()
        out = self.hook("PreToolUse", self.ms, {"tool_name": ic.TOOL_PREFIX + "issue_new", "tool_input": {"title": "x"}})
        why = out["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn(self.prefix() + ' add "<제목>" --parent <메인>', why)


class StopCheck(_Hooked):
    def setUp(self):
        super().setUp()
        self.start()

    def test_the_missed_real_words_block_once_and_say_how(self):
        self.say(MISSED)
        out = self.stop()
        self.assertEqual(out.get("decision"), "block", out)
        why = out["reason"]
        self.assertIn(self.prefix() + ' add "<제목>" --parent <메인>', why)
        self.assertIn("link", why)                                   # 메인에 link 만 해서는 안 채워진다
        self.assertIn("한 번만", why)
        self.assertLess(self.took, 5.0)

    def test_the_second_stop_passes(self):
        self.say(MISSED)
        self.assertEqual(self.stop().get("decision"), "block")
        self.assertEqual(self.stop(active=True), {})
        self.assertEqual(self.stop(), {})                            # 기다리던 말은 정리됐다

    def test_ending_again_without_the_flag_also_passes(self):
        self.say(MISSED)
        self.assertEqual(self.stop().get("decision"), "block")
        self.assertEqual(self.stop(active=False), {})

    def test_a_new_issue_after_the_words_passes(self):
        self.say(MISSED)
        add_issue(self.db, "AB-2", "AB", "보유 쿠폰 목록 개선", "2026-12-04T00:00:30.000000+00:00")
        self.assertEqual(self.stop(), {})

    def test_an_issue_made_before_the_words_does_not_count(self):
        add_issue(self.db, "AB-2", "AB", "앞서 만든 일", "2026-12-03T23:59:00.000000+00:00")
        self.say(MISSED)
        self.assertEqual(self.stop().get("decision"), "block")

    def test_chat_and_questions_do_not_block(self):
        for i, text in enumerate(NOT_NEW):
            self.say(text, sid="Q%d" % i)
            self.assertEqual(self.stop(sid="Q%d" % i), {}, text)

    def test_a_new_word_replaces_the_waiting_one(self):
        self.say(MISSED)
        self.say("비즈사이트 작업은 어떻게 되어가?")
        self.assertEqual(self.stop(), {})

    def test_sessions_are_kept_apart(self):
        self.say(MISSED, sid="A")
        self.assertEqual(self.stop(sid="B"), {})
        self.assertEqual(self.stop(sid="A").get("decision"), "block")

    def test_an_unreadable_ledger_does_not_block(self):
        self.say(MISSED)
        os.remove(self.db)
        self.assertEqual(self.stop(), {})

    def test_machine_words_are_not_recorded(self):
        self.say("<task-notification>일이 끝났습니다 " + MISSED)
        self.assertEqual(self.stop(), {})

    def test_nothing_of_the_words_or_session_number_is_kept(self):
        self.say(MISSED, sid="session-number-0001")
        kept = []
        for d, _, files in os.walk(self.data):
            for f in files:
                kept.append(F.read(os.path.join(d, f)))
        blob = "\n".join(kept)
        self.assertNotIn("촌스럽", blob)
        self.assertNotIn("session-number-0001", blob)

    def test_the_ledger_is_never_written(self):
        before = F.read(self.db, "rb")
        self.say(MISSED)
        self.stop()
        self.stop(active=True)
        self.assertEqual(F.read(self.db, "rb"), before)


class Unchanged(_Hooked):
    def test_pmcc_issue_files_folder_stays_quiet_and_never_blocks(self):
        pm = os.path.join(self.tmp, "pm")
        F.pmcc_folder(pm, team=False)
        out = self.start(pm)
        self.assertEqual((out.get("systemMessage"), self.ctx(out)), (None, ""))
        self.assertEqual(registry.get_connection(self.data, pm)["kind"], "pmcc_files")
        self.assertEqual(self.ctx(self.say(MISSED, folder=pm)), "")
        self.assertEqual(self.stop(folder=pm), {})

    def test_pm_folder_never_blocks(self):
        pm = os.path.join(self.tmp, "pm2")
        F.pmcc_folder(pm, team=True)
        self.start(pm)
        self.say(MISSED, folder=pm)
        self.assertEqual(self.stop(folder=pm), {})

    def test_md_folder_never_blocks(self):
        md = os.path.join(self.tmp, "md")
        F.md_folder(md)
        registry.save_connection(self.data, md, {"kind": "md_folder", "cfg": {"dir": os.path.join(md, "issues")}, "how": "asked"})
        self.say(MISSED, folder=md)
        self.assertEqual(self.stop(folder=md), {})

    def test_a_plain_folder_never_blocks(self):
        w = os.path.join(self.tmp, "plain")
        os.makedirs(w)
        self.say(MISSED, folder=w)
        self.assertEqual(self.stop(folder=w), {})


class LedgerPath(unittest.TestCase):
    """Mindshare 설치기는 훅 명령을 shlex.join 으로 만든다(mindshare/install.py) — 빈칸이나 ASCII 밖 글자(한글 폴더)가 든 경로는
    따옴표로 감싼다. 찾는 쪽이 --ledger 뒤 낱말을 빈칸까지 그대로 잘라 따옴표째 파일을 찾으면 연결이 안 된다."""

    def check(self, sub):
        d = F.tmpdir("it-ms-path-", self)
        root = os.path.join(d, "office")
        db = F.mindshare_db(os.path.join(d, sub, "book.sqlite"))
        make_ms_folder(root, db)
        own = onboard.owned_of(root)
        self.assertIsNotNone(own, sub)
        self.assertEqual((own["kind"], own["cfg"]["db"]), ("mindshare_ledger", db))
        return root, db

    def test_a_ledger_path_with_a_space_is_found(self):
        self.check("My Ledger")

    def test_a_ledger_path_with_korean_letters_is_found(self):
        self.check("장부")

    def test_the_plain_path_still_works(self):
        self.check("plain")

    def test_the_settings_local_file_is_read_too(self):
        d = F.tmpdir("it-ms-path-", self)
        root = os.path.join(d, "office")
        db = F.mindshare_db(os.path.join(d, "Two Words", "book.sqlite"))
        make_ms_folder(root, db, name="settings.local.json")
        self.assertEqual(onboard.owned_of(root)["cfg"]["db"], db)

    def test_the_command_front_comes_back_whole(self):
        from connectors import mindshare_ledger as ML
        root, db = self.check("Two Words")
        pre = ML.command_prefix(root)
        self.assertEqual(shlex.split(pre), [FAKE_PY, "-P", "-m", "mindshare.cli", "--project", root, "--ledger", db])

    def test_a_missing_ledger_is_not_connected(self):
        d = F.tmpdir("it-ms-path-", self)
        root = os.path.join(d, "office")
        make_ms_folder(root, os.path.join(d, "nowhere", "book.sqlite"))
        self.assertIsNone(onboard.owned_of(root))


if __name__ == "__main__":
    unittest.main()
