"""이슈 창 「지금 일하는 중」 표시 시험 — lib/glow.py · 훅(hooks/hook.py · hooks.json) · 창 자료 입구(feed.py meta.glow) · 창 판단(⟦빛 판단⟧).

ISS-2026-12-03-tracker-active-glow 3단계 구현(2026-12-10). 이름·문장은 모두 지어낸 것이다(개인정보 없음).
훅 입력 모양은 실측을 옮겼다: Agent 백그라운드 응답 {isAsync, status: async_launched, agentId, …}(PMCC 대화 기록) · 완료 알림 <task-notification>
<task-id>·<status>(같은 기록) · Stop 의 last_assistant_message · background_tasks [{id, type: subagent, status, description, agent_type}]
(PMCC _spike/dumps · 1단계 격리 실측) · Notification 의 notification_type(PMCC hook_dumps).

지킬 것(원님 결정 + PM 기술 결정 · 이슈 파일 진행 로그 2026-12-03 13:46~14:08):
  On*        켜는 사건: 사람 말 · 모든 도구 끝(입력 속 첫 이슈 번호) · 완료 알림(그 담당의 이슈) · 담당 띄움 · 질문 도구 · 묻는 꼴의 마지막 답 · 장부
  Off*       끄는 사건: 차례 끝 · 세션 끝 · 프로그램 사라짐 · 10분 조용 · 완료 알림(모든 status) · TaskStop · 진행 중 목록에서 빠짐 · 사람 새 말 ·
             24시간 · 입력 기다림 알림 · 새 프로그램이 세션을 엶. SubagentStop 은 끄지 않는다
  Sure*      확실하지 않으면 켜지 않는다: 번호가 없으면 아무 줄도 · 이웃 이슈로 짐작 안 함 · 「진행」 상태만으로 안 켬 · 끝난 이슈 안 켬 ·
             묻는 꼴은 답 끝 세 줄 · 고르기 말(「이의 있으시면」)·예고·기다려 달라는 말은 기다림 아님
  Rank*      한 이슈에 여럿이면 답 기다림 > 작업 중 > 뒤에서 작업 중
  Private*   세션 번호·담당 번호·말 원문을 남기지 않는다 · 파일 600 · 끄는 스위치
  Hook*      실제 훅: 아무것도 출력하지 않는다(질문 도구 앞에서 허용·거절을 내지 않음) · 종료 0 · 배선(hooks.json)
  Feed*      창 자료 meta.glow(줄 · 탭) · 셈이 바뀌면 지문이 바뀐다 · 그대로면 「같음」 · PMCC 결정 장부 · 자리 옮김 뒤에도 같은 줄
  Fail*      실패 상황(1단계 보고 표의 칸 그대로): 강제 종료 · 터미널 닫기(세션 끝) · 10분 조용 · 24시간 · 두 세션 한 이슈 · 빛나는 중 자리 옮김
  Window*    창 판단(⟦빛 판단⟧ · 맥 기본 JavaScript 로 그대로): 줄마다 표시 · 접힌 줄 「아래 작업 중 N」 · 방사형 마디 · 탭 점 · 이름표 낱말
"""
from __future__ import annotations

import json
import os
import signal
import stat
import subprocess
import sys
import time
import unittest

import support  # noqa: E402  임시 폴더는 여기서만(시험이 끝나면 지움)

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
LIB = os.path.join(PLUGIN, "lib")
for _p in (LIB, os.path.join(LIB, "connect")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
HOOK = os.path.join(PLUGIN, "hooks", "hook.py")
FEED = os.path.join(LIB, "connect", "feed.py")
CLI = os.path.join(PLUGIN, "bin", "issue-tracker")
HTML_FILE = os.path.join(PLUGIN, "window", "issue_window.html")
OSASCRIPT = "/usr/bin/osascript"
PY = sys.executable

import glow  # noqa: E402

T0 = 1796000000.0                       # 지어낸 시각(초) — 시험마다 이 위에 더한다
SID, SID2 = "0b5e7c1a-0000-4000-8000-0000000000a1", "0b5e7c1a-0000-4000-8000-0000000000b2"
A1, A2, A3 = "ISS-261210-popup-flow-map", "ISS-261210-mypage-tidy", "ISS-261209-signup-flow"
PM1 = "ISS-2026-12-03-tracker-active-glow"


def rec(data, event, p, at, why="", proc=(4242, 77), bg=False, folder=("k" * 16, "app"), session_id=SID):
    """훅이 부르는 기록 함수를 그대로 · 프로그램 번호·폴더·자동 작업 판정은 바꿔 끼운다(이 시험을 돌리는 claude 를 읽지 않게)."""
    p = dict(p)
    p.setdefault("session_id", session_id)
    return glow.record(data, event, p, env={}, at=T0 + at, why=why, proc=lambda: proc, folder=lambda: folder, bg=lambda: bg)


def lit(data, at, alive=lambda pid, pst: True):
    return glow.view(data, env={}, now=T0 + at, alive=alive)["refs"]


def say(data, at, text="이어서 해 주세요", **kw):
    return rec(data, "UserPromptSubmit", {"prompt": text}, at, **kw)


def tool(data, at, name="Read", inp=None, resp=None, **kw):
    p = {"tool_name": name, "tool_input": inp if inp is not None else {}, "tool_response": resp if resp is not None else {}}
    for k in ("agent_id", "session_id"):
        if k in kw:
            p[k] = kw.pop(k)
    return rec(data, "PostToolUse", p, at, **kw)


def stop(data, at, msg="정리했습니다.", tasks=None, **kw):
    p = {"last_assistant_message": msg}
    if tasks is not None:
        p["background_tasks"] = tasks
    if "session_id" in kw:
        p["session_id"] = kw.pop("session_id")
    return rec(data, "Stop", p, at, **kw)


def launch(data, at, agent="a1b2c3d4e5f60718", desc="%s 흐름 조사" % A1, **kw):
    return tool(data, at, "Agent", {"description": desc, "prompt": "지어낸 위임 글", "run_in_background": True},
                {"isAsync": True, "status": "async_launched", "agentId": agent, "description": desc}, **kw)


def notice(agent, status="completed"):
    return "<task-notification>\n<task-id>%s</task-id>\n<status>%s</status>\n<summary>지어낸 요약</summary>\n</task-notification>" % (agent, status)


class _Data(unittest.TestCase):
    def setUp(self):
        self.tmp = support.tmpdir("it-glow-", self)
        self.data = os.path.join(self.tmp, "data")


# ─── 켜기 ────────────────────────────────────────────────────────
class OnEvents(_Data):
    def test_a_tool_naming_an_issue_lights_it_and_the_turn_end_puts_it_out(self):
        say(self.data, 0)
        self.assertEqual(lit(self.data, 1), {}, "말만 하고 이슈 번호가 아직 없으면 아무 줄도 안 켠다")
        tool(self.data, 3, "Edit", {"file_path": "/x/issues/%s.md" % A1})
        self.assertEqual(lit(self.data, 4), {A1: "a"})
        tool(self.data, 20, "Bash", {"command": "ls -la"})            # 번호 없는 도구 = 그대로
        self.assertEqual(lit(self.data, 21), {A1: "a"})
        tool(self.data, 40, "Edit", {"file_path": "/x/issues/%s.md" % A2, "old_string": "가", "new_string": "나"})
        self.assertEqual(lit(self.data, 41), {A2: "a"}, "다른 이슈로 일을 옮기면 빛도 옮긴다(한 세션 = 지금 이슈 하나)")
        stop(self.data, 60)
        self.assertEqual(lit(self.data, 61), {})

    def test_a_person_naming_the_issue_lights_it_before_any_tool(self):
        say(self.data, 0, "%s 이어서 해 주세요" % A3)
        self.assertEqual(lit(self.data, 1), {A3: "a"})

    def test_a_new_issue_is_lit_by_the_name_in_the_answer(self):
        say(self.data, 0)
        tool(self.data, 2, "mcp__plugin_issue-tracker_tracker__issue_new", {"title": "흐름 그리기", "name": "popup-flow-map"},
             [{"type": "text", "text": "[이슈] 새 메인 %s 「흐름 그리기」 · 아니면 「지워」" % A1}])
        self.assertEqual(lit(self.data, 3), {A1: "a"})
        tool(self.data, 9, "Bash", {"command": 'python3 "/p/bin/issue-tracker" new "문구" --name mypage-tidy'},
             {"stdout": "[이슈] 새 메인 %s 「문구」" % A2, "stderr": ""})
        self.assertEqual(lit(self.data, 10), {A2: "a"}, "터미널 명령 new 로 만든 이슈도")

    def test_a_background_agent_lights_its_issue_dimmer_and_keeps_it_after_the_turn(self):
        say(self.data, 0, "맡겨 주세요")
        launch(self.data, 2, desc="%s 흐름 조사 · 담당" % A1)
        tool(self.data, 4, "Edit", {"file_path": "/x/%s.md" % A2})
        stop(self.data, 6, tasks=[{"id": "a1b2c3d4e5f60718", "type": "subagent", "status": "running", "description": "%s 흐름 조사" % A1}])
        self.assertEqual(lit(self.data, 7), {A1: "b"})
        tool(self.data, 300, "Grep", {"pattern": A3}, agent_id="a1b2c3d4e5f60718")   # 담당 안 도구: 담당만 살아 있음 · 본 대화 이슈는 안 바뀜
        self.assertEqual(lit(self.data, 301), {A1: "b"})
        self.assertEqual(lit(self.data, 880), {A1: "b"}, "담당 안 사건이 10분 안에 있었으면 계속")

    def test_a_completion_notice_puts_the_agent_out_and_lights_its_issue_in_the_main_talk(self):
        say(self.data, 0)
        launch(self.data, 2)
        stop(self.data, 4, tasks=[{"id": "a1b2c3d4e5f60718", "type": "subagent", "status": "running", "description": "%s 조사" % A1}])
        rec(self.data, "UserPromptSubmit", {"prompt": notice("a1b2c3d4e5f60718")}, 50, why="notice")
        self.assertEqual(lit(self.data, 51), {A1: "a"}, "결과를 받은 본 대화가 그 이슈로 일한다")
        stop(self.data, 60, tasks=[])
        self.assertEqual(lit(self.data, 61), {})

    def test_a_missed_launch_is_picked_up_from_the_running_list(self):
        say(self.data, 0)
        stop(self.data, 5, tasks=[{"id": "ffee0011", "type": "subagent", "status": "running", "description": "%s 문구 조사" % A2},
                                  {"id": "bash-77", "type": "local_bash", "status": "running", "description": "%s 빌드" % A3}])
        self.assertEqual(lit(self.data, 6), {A2: "b"}, "담당만 · 셸 일은 켜지 않는다")

    def test_asking_with_the_question_tool_lights_waiting_and_the_answer_puts_it_out(self):
        say(self.data, 0)
        tool(self.data, 2, "Edit", {"file_path": "/x/%s.md" % A1})
        rec(self.data, "PreToolUse", {"tool_name": "AskUserQuestion", "tool_input": {"questions": [{"question": "어느 쪽?"}]}}, 3)
        self.assertEqual(lit(self.data, 4), {A1: "w"}, "답 기다림이 작업 중보다 앞")
        tool(self.data, 30, "AskUserQuestion", {"questions": []}, {"answers": {"어느 쪽?": "가"}})
        self.assertEqual(lit(self.data, 31), {A1: "a"})

    def test_a_question_at_the_end_of_the_answer_lights_waiting_until_the_person_speaks(self):
        say(self.data, 0)
        tool(self.data, 2, "Edit", {"file_path": "/x/%s.md" % A1})
        stop(self.data, 9, "%s 문구를 두 안으로 만들었습니다.\n\n가 안과 나 안 가운데 어느 쪽으로 갈까요?" % A2)
        self.assertEqual(lit(self.data, 10), {A2: "w"}, "답 속 첫 이슈 번호(없으면 지금 이슈)")
        rec(self.data, "UserPromptSubmit", {"prompt": notice("zz")}, 200, why="notice")
        stop(self.data, 210)
        self.assertEqual(lit(self.data, 211), {A2: "w"}, "완료 알림 같은 기계 글로는 안 꺼진다")
        say(self.data, 300, "가 안으로 가요")
        self.assertEqual(lit(self.data, 301), {}, "사람 새 말 = 끔")

    def test_machine_prompts_other_than_notices_keep_waiting(self):
        """예약 깨우기 · 사용 한도 재개 같은 기계 글은 사람 답이 아니다 — 답 기다림을 끄지 않는다(검증 변이: 지켜지지 않던 방어)."""
        say(self.data, 0)
        tool(self.data, 2, "Edit", {"file_path": "/x/%s.md" % A1})
        stop(self.data, 9, "%s 가 안과 나 안 가운데 어느 쪽으로 갈까요?" % A2)
        for t, why in ((100, "wakeup"), (200, "usage_reset"), (300, "source:loop_wakeup"), (400, "headless")):
            rec(self.data, "UserPromptSubmit", {"prompt": "[점검] 지어낸 예약 글"}, t, why=why)
            stop(self.data, t + 5, "점검했습니다.")
            self.assertEqual(lit(self.data, t + 6), {A2: "w"}, why)
        say(self.data, 500, "가 안으로요")
        self.assertEqual(lit(self.data, 501), {})

    def test_waiting_falls_back_to_the_turn_issue(self):
        say(self.data, 0)
        tool(self.data, 2, "Edit", {"file_path": "/x/%s.md" % A3})
        stop(self.data, 9, "다음 단계로 가려면 시험 결과를 알려 주세요.")
        self.assertEqual(lit(self.data, 10), {A3: "w"})

    def test_a_headless_run_works_in_the_background_colour_and_never_waits(self):
        say(self.data, 0, bg=True, why="headless")
        tool(self.data, 2, "Edit", {"file_path": "/x/%s.md" % A1}, bg=True)
        self.assertEqual(lit(self.data, 3), {A1: "b"}, "사람이 안 보는 자동 작업(claude -p)의 본 대화는 「뒤에서 작업 중」")
        stop(self.data, 9, "어느 쪽으로 갈까요?", bg=True)
        self.assertEqual(lit(self.data, 10), {}, "자동 작업은 답을 기다리지 않는다(사람이 없다)")


class ReadOnlyTools(_Data):
    """읽기만 하는 도구는 지금 이슈를 옮기지 않는다(검증 A1: 「작업 중」 시간의 4~17% 가 그 차례에 다루지 않던 이슈 — 부모·이웃 이슈 파일을
    읽기만 해도 빛이 옮겨 갔다 · 세션 시작 점검처럼 읽기만 한 차례에도 켜졌다). 살아 있다는 표시와 차례 열기는 그대로."""

    def test_reading_never_lights_or_moves(self):
        say(self.data, 0)
        for t, (name, inp) in enumerate((("Read", {"file_path": "/x/%s.md" % A1}), ("Grep", {"pattern": A1, "path": "/x"}),
                                         ("Glob", {"pattern": "/x/%s*" % A1}), ("WebFetch", {"url": "https://x/%s" % A1}))):
            tool(self.data, 1 + t, name, inp)
        self.assertEqual(lit(self.data, 6), {}, "읽기만 한 차례는 아무 줄도 안 켠다")
        tool(self.data, 7, "Edit", {"file_path": "/x/%s.md" % A2, "old_string": "가", "new_string": "나"})
        tool(self.data, 8, "Read", {"file_path": "/x/%s.md" % A1})
        tool(self.data, 9, "Grep", {"pattern": A3})
        self.assertEqual(lit(self.data, 10), {A2: "a"}, "고치던 이슈에서 다른 이슈를 읽어도 빛은 그대로")
        tool(self.data, 11, "Bash", {"command": "git commit -m 'x' -- issues/%s.md" % A3})
        self.assertEqual(lit(self.data, 12), {A3: "a"}, "읽기 도구가 아니면 예전처럼 옮긴다")

    def test_reading_still_keeps_the_turn_alive(self):
        say(self.data, 0)
        tool(self.data, 1, "Edit", {"file_path": "/x/%s.md" % A1})
        for t in range(100, 1300, 100):
            tool(self.data, t, "Read", {"file_path": "/x/other.md"})
        self.assertEqual(lit(self.data, 1250), {A1: "a"}, "읽기만 계속해도 일하는 중(10분 조용 규칙은 안 걸림)")


# ─── 끄기 ────────────────────────────────────────────────────────
class OffEvents(_Data):
    def setUp(self):
        super().setUp()
        say(self.data, 0)
        launch(self.data, 2, agent="aa11", desc="%s 조사" % A2)      # 띄우는 도구 입력에도 번호가 있다 → 본 대화도 잠깐 그 이슈(1단계 정답 규칙)
        tool(self.data, 3, "Edit", {"file_path": "/x/%s.md" % A1})   # 본 대화는 다른 이슈로

    def test_launching_moves_the_main_talk_to_the_delegated_issue_for_that_moment(self):
        d = os.path.join(self.tmp, "d2")
        say(d, 0)
        launch(d, 2, agent="aa11", desc="%s 조사" % A2)
        self.assertEqual(lit(d, 3), {A2: "a"}, "맡기는 순간 본 대화는 그 이슈로 일한다(작업 중이 뒤에서 작업 중보다 앞)")
        stop(d, 4, tasks=[{"id": "aa11", "type": "subagent", "status": "running", "description": "%s 조사" % A2}])
        self.assertEqual(lit(d, 5), {A2: "b"})

    def test_session_end_puts_everything_out(self):
        stop(self.data, 5, "어느 쪽으로 갈까요?")
        self.assertEqual(lit(self.data, 6), {A1: "w", A2: "b"})
        rec(self.data, "SessionEnd", {"reason": "other"}, 7)
        self.assertEqual(lit(self.data, 8), {})

    def test_a_vanished_program_puts_everything_out(self):
        stop(self.data, 5, "어느 쪽으로 갈까요?")
        self.assertEqual(lit(self.data, 6, alive=lambda pid, pst: pid == 4242 and pst == 77), {A1: "w", A2: "b"})
        self.assertEqual(lit(self.data, 6, alive=lambda pid, pst: False), {}, "번호가 사라졌거나 다른 프로그램이 같은 번호를 씀")

    def test_ten_quiet_minutes_put_work_out_but_not_waiting(self):
        self.assertEqual(lit(self.data, 589), {A1: "a", A2: "b"})
        self.assertEqual(lit(self.data, 3 + 601), {}, "10분 사건이 없으면 작업 중 · 뒤에서 작업 중 끔")
        # 「살아 있음」 시각은 10초에 한 번만 적으므로 끄는 시각은 최대 10초 이를 수 있다(늦지는 않는다 · 꺼야 할 때 안 꺼지는 쪽이 아님)
        self.assertEqual(lit(self.data, 601), {A2: "b"}, "0초 말 · 2·3초 도구(10초 안이라 안 적음) → 본 대화는 600초에 꺼짐 · 담당은 띄운 2초부터 셈")

    def test_every_completion_status_ends_the_agent(self):
        for st in ("completed", "killed", "failed"):
            with self.subTest(status=st):
                launch(self.data, 10, agent="ag-" + st, desc="%s 조사" % A3)
                tool(self.data, 10.5, "Edit", {"file_path": "/x/%s.md" % A1})
                self.assertEqual(lit(self.data, 11).get(A3), "b")
                rec(self.data, "UserPromptSubmit", {"prompt": notice("ag-" + st, st)}, 12, why="notice")
                stop(self.data, 13)
                self.assertNotIn(A3, lit(self.data, 14))

    def test_task_stop_ends_the_agent(self):
        tool(self.data, 10, "TaskStop", {"task_id": "aa11"}, {"message": "stopped"})
        self.assertNotIn(A2, lit(self.data, 11))

    def test_an_agent_missing_from_the_running_list_is_out_but_a_broken_list_changes_nothing(self):
        stop(self.data, 10, tasks=[{"id": "zz", "type": "subagent"}, "깨진 칸"])
        self.assertEqual(lit(self.data, 11), {A2: "b"}, "모양이 다른 목록은 믿지 않는다(칸 없음 ≠ 빈 목록)")
        stop(self.data, 12)
        self.assertEqual(lit(self.data, 13), {A2: "b"}, "목록 칸이 없으면 맞추지 않는다")
        stop(self.data, 14, tasks=[])
        self.assertEqual(lit(self.data, 15), {})

    def test_subagent_stop_is_not_an_end(self):
        rec(self.data, "SubagentStop", {"agent_id": "aa11", "last_assistant_message": "끝"}, 10)
        self.assertEqual(lit(self.data, 11).get(A2), "b")

    def test_a_quiet_agent_goes_out_after_ten_minutes_and_any_agent_after_six_hours(self):
        self.assertNotIn(A2, lit(self.data, 3 + 601))
        launch(self.data, 1000, agent="bb22", desc="%s 조사" % A3)
        stop(self.data, 1001, tasks=[{"id": "bb22", "type": "subagent", "description": "x"}])
        for t in range(1000 + 500, 1000 + 6 * 3600, 500):
            tool(self.data, t, "Bash", {"command": "true"}, agent_id="bb22")
        self.assertEqual(lit(self.data, 1000 + 6 * 3600 - 10), {A3: "b"}, "담당 안 사건이 이어지면 켜짐 · 본 대화는 붙잡지 않는다(차례 끝)")
        self.assertNotIn(A3, lit(self.data, 1000 + 6 * 3600 + 1), "띄운 지 6시간이면 끔")

    def test_background_agent_work_does_not_keep_the_main_talk_lit(self):
        rec(self.data, "Notification", {"notification_type": "idle_prompt"}, 4)     # Esc 로 멈춤(Stop 없음)을 흉내 내지 않고 차례만 둔다
        d = os.path.join(self.tmp, "d3")
        say(d, 0)
        launch(d, 1, agent="cc33", desc="%s 조사" % A2)
        tool(d, 2, "Edit", {"file_path": "/x/%s.md" % A1})               # 차례 끝(Stop)이 안 옴(사용자가 Esc 로 멈춤 · 알림도 안 옴)
        for t in range(100, 1300, 100):
            tool(d, t, "Bash", {"command": "true"}, agent_id="cc33")
        self.assertEqual(lit(d, 1250), {A2: "b"}, "뒤에서 도는 담당이 일해도 본 대화 「작업 중」은 10분 조용하면 꺼진다")
        e = os.path.join(self.tmp, "d4")
        say(e, 0)
        tool(e, 1, "Edit", {"file_path": "/x/%s.md" % A1})
        for t in range(100, 1300, 100):                                     # 앞 담당(띄움 응답 전 · 모르는 담당): 본 대화가 기다리는 중
            tool(e, t, "Bash", {"command": "true"}, agent_id="fg-unknown")
        self.assertEqual(lit(e, 1250), {A1: "a"})

    def test_waiting_has_a_twenty_four_hour_cap(self):
        stop(self.data, 5, "확인 부탁드립니다.")
        self.assertEqual(lit(self.data, 5 + 24 * 3600 - 1).get(A1), "w")
        self.assertNotIn(A1, lit(self.data, 5 + 24 * 3600 + 1))

    def test_without_a_known_program_waiting_has_a_shorter_cap(self):
        """claude 프로그램 번호를 못 찾은 세션은 강제 종료를 알아챌 길이 없다 — 답 기다림을 24시간이 아니라 2시간(WAIT_MAX_NOPID)에 끈다
        (검증 U1 · 꺼지는 쪽)."""
        d = os.path.join(self.tmp, "nopid")
        say(d, 0, proc=(None, None))
        tool(d, 1, "Edit", {"file_path": "/x/%s.md" % A1}, proc=(None, None))
        stop(d, 5, "어느 쪽으로 갈까요?", proc=(None, None))
        never = lambda pid, pst: self.fail("번호가 없으면 살아 있나를 묻지 않는다")   # noqa: E731
        self.assertEqual(glow.view(d, env={}, now=T0 + 5 + glow.WAIT_MAX_NOPID - 1, alive=glow.alive_check(lambda p: None))["refs"], {A1: "w"})
        self.assertEqual(glow.view(d, env={}, now=T0 + 5 + glow.WAIT_MAX_NOPID + 1, alive=glow.alive_check(lambda p: None))["refs"], {})
        del never

    def test_idle_prompt_closes_the_turn_after_escape_but_keeps_waiting(self):
        rec(self.data, "Notification", {"notification_type": "idle_prompt", "message": "Claude is waiting for your input"}, 30)
        self.assertEqual(lit(self.data, 31), {A2: "b"}, "Esc 로 멈추면 Stop 이 안 온다 — 입력 기다림 알림이 작업 중을 끈다")
        rec(self.data, "Notification", {"notification_type": "permission_prompt", "message": "Claude needs your permission"}, 32)
        self.assertEqual(lit(self.data, 33), {A2: "b"})

    def test_a_new_program_opening_the_session_forgets_the_old_program(self):
        stop(self.data, 5, "어느 쪽으로 갈까요?")
        rec(self.data, "SessionStart", {"source": "compact"}, 6)
        self.assertEqual(lit(self.data, 7), {A1: "w", A2: "b"}, "요약(같은 프로그램)은 그대로")
        rec(self.data, "SessionStart", {"source": "resume"}, 8, proc=(5151, 88))
        self.assertEqual(lit(self.data, 9), {}, "다시 열면 옛 프로그램의 담당·물음은 끝난 것")


class EscapeGuard(_Data):
    """Esc 로 멈추면 claude 2.1.332 는 Stop · PostToolUseFailure · idle_prompt 를 하나도 안 보낸다(2026-12-10 격리 실측 · 도구 중 · 글쓰기 중).
    대화 기록 끝에 「[Request interrupted by user…」 사람 줄만 남는다 → 창 쪽이 그 줄을 보면 작업 중을 끈다(끄기만 하는 안전장치)."""

    def setUp(self):
        super().setUp()
        self.proj = os.path.join(self.tmp, "projects", "-w-app")
        os.makedirs(self.proj)
        self.tp = os.path.join(self.proj, SID + ".jsonl")
        support.write(os.path.join(self.proj, "other-session.jsonl"),
                      json.dumps({"type": "user", "timestamp": "2026-12-10T00:00:00Z",
                                  "message": {"content": [{"type": "text", "text": "[Request interrupted by user]"}]}}) + "\n")

    def line(self, kind, at, text=None, result=False):
        import datetime as dt
        c = [{"type": "tool_result", "content": "x"}] if result else [{"type": "text", "text": text or "지어낸 줄"}]
        row = {"type": kind, "timestamp": dt.datetime.fromtimestamp(T0 + at, dt.timezone.utc).isoformat().replace("+00:00", "Z"),
               "message": {"role": kind, "content": c}}
        with open(self.tp, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.write(json.dumps({"type": "last-prompt", "leafUuid": "x"}) + "\n")

    def real_view(self, at):
        return glow.view(self.data, env={}, now=T0 + at, alive=lambda pid, pst: True)["refs"]

    def test_escape_puts_work_out_but_keeps_agents_and_waiting(self):
        rec(self.data, "UserPromptSubmit", {"prompt": "%s 이어서" % A1, "transcript_path": self.tp}, 0)
        self.line("user", 0, "%s 이어서" % A1)
        launch(self.data, 2, agent="ee55", desc="%s 조사" % A2)
        tool(self.data, 3, "Edit", {"file_path": "/x/%s.md" % A1})
        self.line("assistant", 3)
        self.line("user", 4, result=True)
        self.assertEqual(self.real_view(5), {A1: "a", A2: "b"}, "도구 결과 뒤 = 일하는 중")
        self.line("user", 6, "[Request interrupted by user for tool use]")
        self.assertEqual(self.real_view(7), {A2: "b"}, "Esc → 작업 중만 끔(뒤에서 도는 담당은 그대로)")
        self.assertNotIn(SID, support.read(os.path.join(self.data, glow.FILE)), "기록 파일 이름(= 세션 번호)은 안 남긴다")

    def command_lines(self, at):
        """화면 명령(/model) 이 대화 기록에 남기는 세 줄(격리 실측 꼴 · 글은 지어냄)."""
        import datetime as dt
        stamp = dt.datetime.fromtimestamp(T0 + at, dt.timezone.utc).isoformat().replace("+00:00", "Z")
        with open(self.tp, "a", encoding="utf-8") as fh:
            for row in ({"type": "user", "isMeta": True, "timestamp": stamp, "message": {"role": "user", "content": "<local-command-caveat>지어낸 안내</local-command-caveat>"}},
                        {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": "<command-name>/model</command-name>\n<command-message>model</command-message>"}},
                        {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": "<local-command-stdout>지어낸 결과</local-command-stdout>"}}):
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    def test_a_screen_command_after_escape_does_not_light_it_again(self):
        """Esc 뒤 /model 같은 화면 명령은 대화가 아니다 — 그 줄을 건너뛰고 멈춤 줄을 본다(검증 A2 ①: 약 58초 다시 켜짐)."""
        rec(self.data, "UserPromptSubmit", {"prompt": "%s 이어서" % A1, "transcript_path": self.tp}, 0)
        self.line("user", 0, "%s 이어서" % A1)
        tool(self.data, 3, "Edit", {"file_path": "/x/%s.md" % A1})
        self.line("user", 4, "[Request interrupted by user for tool use]")
        self.command_lines(9)
        self.assertEqual(self.real_view(10), {}, "Esc 뒤 화면 명령 줄이 있어도 꺼진 채")
        self.line("assistant", 12, "지어낸 답")
        self.assertEqual(self.real_view(13), {A1: "a"}, "대화 줄(답)이 그 뒤에 오면 멈춤이 아니다")

    def test_a_new_turn_after_an_old_escape_is_lit_again(self):
        self.line("user", -100, "[Request interrupted by user]")
        rec(self.data, "UserPromptSubmit", {"prompt": "%s 이어서" % A1, "transcript_path": self.tp}, 0)
        self.assertEqual(self.real_view(1), {A1: "a"}, "새 말이 기록에 아직 안 적힌 찰나에도 옛 멈춤 줄로 끄지 않는다(시각 대조)")
        self.line("user", 0, "%s 이어서" % A1)
        self.line("assistant", 2, "답")
        self.assertEqual(self.real_view(3), {A1: "a"})

    def test_an_unreadable_or_missing_record_falls_back_to_the_ten_minute_rule(self):
        rec(self.data, "UserPromptSubmit", {"prompt": "%s 이어서" % A1, "transcript_path": os.path.join(self.proj, "없는.jsonl")}, 0)
        self.assertEqual(self.real_view(1), {A1: "a"})
        self.assertEqual(self.real_view(601), {})

    def test_failure_events_close_the_turn(self):
        for ev, extra in (("StopFailure", {"error": "rate_limit"}), ("PostToolUseFailure", {"is_interrupt": True, "tool_name": "Bash", "error": "x"})):
            with self.subTest(ev=ev):
                say(self.data, 0, "%s 이어서" % A1)
                self.assertEqual(lit(self.data, 1), {A1: "a"})
                rec(self.data, ev, extra, 2)
                self.assertEqual(lit(self.data, 3), {})
        say(self.data, 10, "%s 이어서" % A1)
        rec(self.data, "PostToolUseFailure", {"is_interrupt": False, "tool_name": "Bash", "error": "exit 1"}, 11)
        self.assertEqual(lit(self.data, 12), {A1: "a"}, "도구가 그냥 실패한 것은 차례 끝이 아니다")


# ─── 확실할 때만 ───────────────────────────────────────────────────
def _long_answer():
    """끝 6천 자가 「결정이 필요한 …」 줄에서 시작하는 긴 답 — 머리표는 답 맨 첫 줄에서만 본다(끝 6천 자의 첫 줄이 아니다)."""
    mid = "결정이 필요한 것은 위에서 이미 받았습니다.\n"
    rest = ("정리 줄입니다.\n" * 1000)[:6000 - len(mid) - len("끝났습니다.")] + "끝났습니다."
    return "정리했습니다.\n" + "가" * 100 + "\n" + mid + rest


LONG_ANSWER = _long_answer()
ASK_YES = [
    "가 안과 나 안 가운데 어느 쪽으로 갈까요?",
    "「올려」라고 하시면 진행하겠습니다.",
    "결정이 필요한 것이 3가지 있습니다.\n1. 문구\n2. 색\n3. 자리를 정해야 합니다.",
    "만들었습니다. 확인 부탁드립니다.",
    "창을 열어 보시고 결과를 알려 주세요.",
    "Which option should I use?",
    "Please confirm the release notes.",
    # 2026-12-10 검증 뒤 새 규칙 — 글은 지어냄
    "「넘겨」 주시면 바로 맡기겠습니다.",
    "시안을 띄워 두었습니다. 괜찮으면 「좋아」, 바꿀 곳이 있으면 번호로 말씀해 주세요.",
    "- 가. 지금 올리기\n- 나. 다음 주에 올리기\n제 추천은 가입니다.",
    "- 가. 파랑으로 바꾸기 (추천)\n- 나. 그대로 두기",
    "[ISS-261210-site-ux] 결정 필요\n색을 정해야 합니다.\n- 가: 파랑\n- 나: 초록\n- 다: 회색\n정리는 여기까지입니다.",
    "**질문.** 결과 화면이 괜찮으신가요?** 괜찮으면 다음 단계로 넘어가겠습니다.",
    "3번 질문의 답을 기다리고 있습니다.",
    "보낼 글은 위에 있습니다.\n예: 「D12 보내」",
    "작업 폴더를 지우려면 승인이 필요합니다.",
    "이 방식으로 갈지 정해 주시고, 고칠 곳이 있으면 번호로 알려 주세요.",
    "주소 검색 종료 건을 김 대리님께 알릴지 정해 주세요.",
    "Should I also update the README to match? I recommend yes.",
    "I'll wait for your go-ahead before deploying.",
    "Let me know which approach you prefer.",
]
ASK_NO = [
    "정리했습니다.",
    "바꾸었습니다. 이의 있으시면 말씀 주세요.",
    "끝나면 알려 드리겠습니다. 잠시만 기다려 주십시오.",
    "필요하시면 말씀해 주세요.",
    "답하지 않으셔도 됩니다. 그대로 진행합니다.",
    "내일 여쭙겠습니다.",
    "Done. No action needed.",
    "어느 쪽이 나을까요?\n\n아래는 정리입니다.\n- 가 안을 골랐습니다.\n- 색은 그대로 둡니다.\n- 시험은 통과했습니다.",
    "결과입니다.\n```\nprint('어느 쪽?')\n```",
    # 2026-12-10 검증이 찾은 헛켜짐 꼴(검증 A3) · 새 규칙을 만들며 찾은 꼴 — 글은 지어냄
    "작업이 끝날 때까지 그 탭은 만지지 말아 주십시오.",
    "고칠 곳이 있으면 말씀해 주세요.",
    "더 필요한 것이 있으면 말씀해 주세요.",
    "참고해 주세요.",
    "어색하면 말씀해 주세요.",
    "Let me know if you have any questions.",
    "Let me know if you'd like me to adjust anything.",
    "Is there anything else you'd like me to help with?",
    "Let me know how it goes.",
    "Does that make sense?",
    "Would you like any further changes?",
    "파일 이름이 test?.py 로 바뀌었습니다.",
    "링크: https://example.com/form?",
    "고친 파일: `run?`",
    "이슈 이름은 「무엇부터 할까요?」",
    "「정리해」라고 하시면 다시 꺼내 볼 수 있습니다.",
    "「그 창 닫았어」 말씀은 이슈에 연결했습니다.",
    "지금 답이 필요한 질문은 없습니다.",
    "다음 할 일은 김 대리님이 합쳐 주시면 화면을 확인하는 것입니다.",
    "검증이 끝나면 고를 것과 함께 여쭙겠습니다.",
    "그다음 휴대폰 확인을 부탁드리겠습니다.",
    "결정 필요 없음 · 보고만\n정리했습니다.",
    LONG_ANSWER,
    "이 터미널에서 「설명서」를 골라 d를 누릅니다.",
    "초안을 아래에 적었습니다.\n> 회의를 내일로 옮겨도 될까요?\n> 시간은 오후 3시입니다.",
]


class SureOnly(_Data):
    def test_question_shapes(self):
        for t in ASK_YES:
            self.assertTrue(glow.asks(t), t)
        for t in ASK_NO:
            self.assertFalse(glow.asks(t), t)
        for bad in (None, "", 3, "   \n  "):
            self.assertFalse(glow.asks(bad))

    def test_no_issue_number_means_no_light_at_all(self):
        say(self.data, 0, "그 일 이어서 해 주세요")
        tool(self.data, 2, "Bash", {"command": "git status"})
        stop(self.data, 5, "어느 쪽으로 갈까요?")
        self.assertEqual(lit(self.data, 6), {})
        launch(self.data, 7, agent="cc33", desc="문구 조사")
        self.assertEqual(lit(self.data, 8), {}, "번호 없는 담당은 지금 이슈로 짐작하지 않는다")
        say(self.data, 10)
        tool(self.data, 11, "Edit", {"file_path": "/x/%s.md" % A1})           # 지금 이슈가 있어도
        launch(self.data, 12, agent="dd44", desc="문구 다듬기 조사")
        stop(self.data, 13, tasks=[{"id": "dd44", "type": "subagent", "description": "문구 다듬기 조사"}])
        self.assertEqual(lit(self.data, 14), {}, "번호 없는 담당은 지금 이슈를 빌려 「뒤에서 작업 중」으로 켜지 않는다")

    def test_position_codes_are_not_issue_numbers(self):
        say(self.data, 0, "A-1-1-5 진행해 주세요")
        self.assertEqual(lit(self.data, 1), {}, "자리 번호는 옮기면 다른 줄을 가리킨다(이름으로만 켬)")

    def test_waiting_beats_work_beats_background_on_one_issue(self):
        say(self.data, 0, session_id=SID)
        launch(self.data, 1, agent="dd44", desc="%s 조사" % A1, session_id=SID)
        self.assertEqual(lit(self.data, 2), {A1: "a"})
        stop(self.data, 3, "%s 어느 쪽으로 갈까요?" % A1, tasks=[{"id": "dd44", "type": "subagent", "description": "x"}])
        self.assertEqual(lit(self.data, 4), {A1: "w"})
        say(self.data, 5, session_id=SID)
        self.assertEqual(lit(self.data, 6), {A1: "b"})

    def test_switch_turns_everything_off(self):
        env = {"ISSUE_TRACKER_GLOW": "off"}
        self.assertFalse(glow.record(self.data, "UserPromptSubmit", {"session_id": SID, "prompt": A1}, env=env, at=T0))
        self.assertFalse(os.path.exists(os.path.join(self.data, glow.FILE)))
        say(self.data, 0, A1)
        self.assertEqual(glow.view(self.data, env=env, now=T0 + 1, alive=lambda p, s: True)["refs"], {})


class Private(_Data):
    def test_only_numbers_times_and_folder_names_are_kept(self):
        say(self.data, 0, "%s 비밀 문장 하나" % A1)
        launch(self.data, 2, agent="secretagent99", desc="%s 아무 설명" % A2)
        stop(self.data, 5, "%s 속 문장을 담은 물음인가요?" % A1)
        path = os.path.join(self.data, glow.FILE)
        text = support.read(path)
        for word in (SID, "secretagent99", "비밀 문장", "아무 설명", "속 문장", "물음인가요"):
            self.assertNotIn(word, text)
        self.assertIn(A1, text)
        support.assert_mode(self, path, 0o600)

    def test_repeated_tools_within_ten_seconds_do_not_rewrite_the_file(self):
        say(self.data, 0)
        tool(self.data, 1, "Edit", {"file_path": "/x/%s.md" % A1})
        path = os.path.join(self.data, glow.FILE)
        before = support.read(path)
        for t in (2, 4, 6, 9):
            self.assertFalse(tool(self.data, t, "Edit", {"file_path": "/x/%s.md" % A1}), t)
        self.assertEqual(support.read(path), before)
        self.assertTrue(tool(self.data, 12, "Edit", {"file_path": "/x/%s.md" % A1}), "10초가 지나면 「살아 있음」만 새로")

    def test_a_broken_file_starts_over_and_lights_nothing(self):
        os.makedirs(self.data, exist_ok=True)
        support.write(os.path.join(self.data, glow.FILE), "{깨짐")
        self.assertEqual(lit(self.data, 0), {})
        say(self.data, 1, A1)
        self.assertEqual(lit(self.data, 2), {A1: "a"})


# ─── 실제 훅 ──────────────────────────────────────────────────────
def hook_env(data, **kw):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
    env.update({"ISSUE_TRACKER_DATA": data, "ISSUE_TRACKER_WINDOW": "0", "ISSUE_TRACKER_DESKTOP_DIR": "", "ISSUE_TRACKER_UPDATE_CHECK": "0"})
    env.update(kw)
    return env


def run_hook(event, payload, data, **kw):
    return subprocess.run([PY, HOOK, event], input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8",
                          env=hook_env(data, **kw), timeout=30)


class HookWiring(_Data):
    def test_hooks_json_carries_the_events(self):
        spec = json.loads(support.read(os.path.join(PLUGIN, "hooks", "hooks.json")))["hooks"]
        for ev in ("UserPromptSubmit", "PostToolUse", "Stop", "SessionEnd", "Notification", "SessionStart", "PostToolUseFailure", "StopFailure"):
            self.assertIn(ev, spec)
        self.assertEqual([g.get("matcher", "") for g in spec["PostToolUse"]], [""], "모든 도구 끝(한 묶음)")
        pre = [g for g in spec["PreToolUse"] if g.get("matcher") == "AskUserQuestion"]
        self.assertEqual(len(pre), 1, "질문 도구 앞")
        self.assertEqual(pre[0]["hooks"][0].get("onFailure"), "continue")

    def test_every_command_names_its_own_event(self):
        """사건마다 훅에 그 사건 이름을 넘긴다 — 이름을 틀리게 넘기면 그 사건을 다른 사건으로 적는다(검증 변이: SessionEnd 인자)."""
        spec = json.loads(support.read(os.path.join(PLUGIN, "hooks", "hooks.json")))["hooks"]
        for ev, groups in spec.items():
            for g in groups:
                for h in g["hooks"]:
                    self.assertEqual(h["command"], 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/hook.py" %s; exit 0' % ev, ev)

    def test_the_hook_keeps_waiting_through_a_machine_prompt(self):
        """훅이 사람 말이 아닌 글(예약 깨우기 · 사람이 안 친 출처)의 까닭을 기록에 넘긴다 — 안 넘기면 기계 글이 답 기다림을 끈다(검증 S4)."""
        base = {"session_id": SID, "cwd": self.tmp}
        steps = (("UserPromptSubmit", {"prompt": "%s 이어서 해 주세요" % A1}),
                 ("PostToolUse", {"tool_name": "Edit", "tool_input": {"file_path": "/x/%s.md" % A1}, "tool_response": {}}),
                 ("Stop", {"last_assistant_message": "가 안과 나 안 가운데 어느 쪽으로 갈까요?", "background_tasks": []}))
        for ev, extra in steps:
            r = run_hook(ev, dict(base, hook_event_name=ev, **extra), self.data)
            self.assertEqual(r.returncode, 0, r.stderr)
        seen = lambda: glow.view(self.data, env={}, alive=lambda a, b: True)["refs"]   # noqa: E731
        self.assertEqual(seen(), {A1: "w"})
        r = run_hook("UserPromptSubmit", dict(base, hook_event_name="UserPromptSubmit", prompt="[점검] 지어낸 예약 글",
                                              origin={"kind": "scheduled"}), self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(seen(), {A1: "w"}, "기계 글은 답이 아니다")
        r = run_hook("UserPromptSubmit", dict(base, hook_event_name="UserPromptSubmit", prompt="가 안으로요"), self.data)
        self.assertEqual(seen(), {}, "사람 말은 답")

    def test_a_broken_glow_record_never_stops_the_rest_of_the_hook(self):
        """「지금 일하는 중」 기록이 터져도(잠금 자리가 폴더라 열 수 없음) 훅의 나머지 일(사람 말의 규칙 한 줄)은 그대로 나간다(검증 변이:
        예외 삼키기를 좁혀도 초록이었다)."""
        os.makedirs(os.path.join(self.data, glow.LOCK))
        r = run_hook("UserPromptSubmit", {"session_id": SID, "cwd": self.tmp, "hook_event_name": "UserPromptSubmit",
                                          "prompt": "%s 이어서 해 주세요" % A1}, self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("additionalContext", r.stdout, "기록이 터져도 규칙 한 줄은 나간다")
        self.assertIn("[이슈 추적기]", r.stdout)

    @support.posix_only("잠금을 쥔 프로그램을 fcntl 로 띄운다(윈도우 잠금은 chk_windows 가짜 msvcrt 쪽)")
    def test_a_held_lock_is_skipped_quickly_and_noted(self):
        """남이 기록 잠금을 쥐고 있으면 기다림 상한(LOCK_WAIT) 뒤 이번 사건을 건너뛰고 끝난다 — 모든 도구 끝에 도는 훅이 시간 상한까지 멈추지
        않게(검증 A4 · 크리티컬 K2). 건너뛴 사실은 glow-skip.log 한 줄."""
        os.makedirs(self.data)
        holder = subprocess.Popen([PY, "-c", "import fcntl,os,sys,time;fd=os.open(sys.argv[1],os.O_RDWR|os.O_CREAT,0o600);"
                                   "fcntl.flock(fd,fcntl.LOCK_EX);print('held',flush=True);time.sleep(60)",
                                   os.path.join(self.data, glow.LOCK)], stdout=subprocess.PIPE, text=True, encoding="utf-8")
        self.addCleanup(holder.wait)
        self.addCleanup(holder.kill)
        self.assertEqual(holder.stdout.readline().strip(), "held")
        for ev, p in (("PostToolUse", {"tool_name": "Edit", "tool_input": {"file_path": "/x/%s.md" % A1}, "tool_response": {}}),
                      ("Stop", {"last_assistant_message": "어느 쪽으로 갈까요?", "background_tasks": []})):
            t = time.monotonic()
            r = run_hook(ev, dict(p, session_id=SID, cwd=self.tmp, hook_event_name=ev), self.data)
            took = time.monotonic() - t
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), "")
            self.assertLess(took, glow.LOCK_WAIT + 2.5, "%s 훅이 %.1f초 걸림" % (ev, took))
        log = support.read(os.path.join(self.data, glow.SKIP_LOG))
        self.assertEqual(len(log.splitlines()), 2, log)
        self.assertIn("PostToolUse", log)
        self.assertNotIn(SID, log)
        holder.kill()
        holder.wait()
        r = run_hook("PostToolUse", {"session_id": SID, "cwd": self.tmp, "hook_event_name": "PostToolUse", "tool_name": "Edit",
                                     "tool_input": {"file_path": "/x/%s.md" % A1}, "tool_response": {}}, self.data)
        self.assertEqual(glow.view(self.data, env={}, alive=lambda a, b: True)["refs"], {A1: "a"}, "잠금이 풀리면 다시 적는다")

    def test_the_hook_says_nothing_and_never_decides(self):
        os.makedirs(self.data)
        cwd = self.tmp
        steps = [("UserPromptSubmit", {"prompt": "%s 이어서" % A1}),
                 ("PreToolUse", {"tool_name": "AskUserQuestion", "tool_input": {"questions": [{"question": "어느 쪽?"}]}}),
                 ("PostToolUse", {"tool_name": "AskUserQuestion", "tool_input": {}, "tool_response": {}}),
                 ("PostToolUse", {"tool_name": "Read", "tool_input": {"file_path": "/x/%s.md" % A2}, "tool_response": {"file": {}}}),
                 ("Notification", {"notification_type": "idle_prompt", "message": "x"}),
                 ("Stop", {"last_assistant_message": "어느 쪽으로 갈까요?", "background_tasks": [], "session_crons": []}),
                 ("SessionEnd", {"reason": "other"})]
        for ev, p in steps:
            p = dict(p, session_id=SID, cwd=cwd, hook_event_name=ev)
            r = run_hook(ev, p, self.data)
            self.assertEqual(r.returncode, 0, (ev, r.stderr))
            if ev != "UserPromptSubmit":       # 사람 말에는 원래 규칙 한 줄이 나간다(이 기능과 상관없음)
                self.assertEqual(r.stdout.strip(), "", (ev, r.stdout))
        self.assertTrue(os.path.exists(os.path.join(self.data, glow.FILE)))

    def test_garbage_exits_zero(self):
        for ev in ("PostToolUse", "Stop", "SessionEnd", "Notification", "PreToolUse", "PostToolUseFailure", "StopFailure"):
            for raw in ("", "x", "[]", '{"session_id": 5}', '{"session_id": "s", "tool_input": "깨짐", "tool_name": 3}'):
                r = subprocess.run([PY, HOOK, ev], input=raw, capture_output=True, text=True, encoding="utf-8",
                                   env=hook_env(self.data), timeout=30)
                self.assertEqual(r.returncode, 0, (ev, raw, r.stderr))
                self.assertEqual(r.stdout.strip(), "", (ev, raw))

    def test_session_start_never_creates_the_file(self):
        r = run_hook("SessionStart", {"session_id": SID, "cwd": self.tmp, "source": "startup"}, self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.data, glow.FILE)))


# ─── 창 자료 입구 ───────────────────────────────────────────────────
def feed(data, root, *extra, **kw):
    r = subprocess.run([PY, "-I", "-B", FEED, "--data", data, "--root", root] + list(extra), capture_output=True, text=True,
                       encoding="utf-8", env=hook_env(data, **kw), timeout=60)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def make_issues(case, names):
    """그 폴더 이름의 이 추적기 기록에 이슈를 만든다(터미널 명령 new · 사람이 친 명령) → (기록 자리, 폴더, {이름: IT-n})."""
    data = os.path.join(case.tmp, "data")
    root = os.path.join(case.tmp, "app")
    os.makedirs(root, exist_ok=True)
    ids = {}
    for i, (name, parent) in enumerate(names):
        args = [PY, CLI, "new", "지어낸 일 %d" % i, "--name", name.split("-", 2)[2]]
        if parent:
            args += ["--parent", parent]
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", env=hook_env(data), cwd=root, timeout=30)
        case.assertEqual(r.returncode, 0, r.stderr + r.stdout)
    db = json.loads(support.read(os.path.join(data, "issues.json")))
    for it in db["issues"].values():
        ids[it["code"]] = "IT-%d" % it["n"]
    return data, root, ids


class FeedMeta(unittest.TestCase):
    def setUp(self):
        self.tmp = support.tmpdir("it-glowfeed-", self)

    def names(self):
        return [("ISS-261210-popup-flow-map", None), ("ISS-261210-mypage-tidy", None), ("ISS-261210-signup-flow", None)]

    def test_rows_and_signature_follow_the_glow(self):
        data, root, ids = make_issues(self, self.names())
        flow, tidy = [n for n in ids if "flow-map" in n][0], [n for n in ids if "tidy" in n][0]
        now = T0 + 100
        p0 = feed(data, root, ISSUE_TRACKER_NOW="2026-12-10T05:00:00+00:00")
        self.assertEqual(p0["meta"]["glow"]["rows"], {})
        sig0 = p0["meta"]["sig"]
        glow.record(data, "UserPromptSubmit", {"session_id": SID, "prompt": flow}, env={}, at=now, proc=lambda: (None, None),
                    folder=lambda: (None, None), bg=lambda: False)
        p1 = feed(data, root, ISSUE_TRACKER_NOW="2026-12-10T05:00:00+00:00")
        # 기록 시각(T0+100)은 2026-12-10 05:00 UTC 보다 앞이라 10분 넘게 조용 → 꺼짐 · 같은 시각으로 맞춘다
        t_rec = p1["meta"]["glow"]
        self.assertEqual(t_rec["rows"], {}, "10분 넘게 조용한 기록은 꺼진다(지금 시각 기준)")
        import datetime as dt
        at_iso = dt.datetime.fromtimestamp(now + 5, dt.timezone.utc).isoformat()
        p2 = feed(data, root, ISSUE_TRACKER_NOW=at_iso)
        self.assertEqual(p2["meta"]["glow"]["rows"], {ids[flow]: "a"})
        self.assertNotEqual(p2["meta"]["sig"], sig0)
        same = feed(data, root, "--if-changed", p2["meta"]["sig"], ISSUE_TRACKER_NOW=at_iso)
        self.assertEqual(same, {"same": True, "sig": p2["meta"]["sig"]})
        later = dt.datetime.fromtimestamp(now + 700, dt.timezone.utc).isoformat()
        gone = feed(data, root, "--if-changed", p2["meta"]["sig"], ISSUE_TRACKER_NOW=later)
        self.assertNotIn("same", gone, "기록 파일이 그대로여도 10분이 지나 꺼지면 지문이 바뀐다")
        self.assertEqual(gone["meta"]["glow"]["rows"], {})
        self.assertNotIn('"sig"', json.dumps(gone["meta"]["glow"]), "칸 안에 sig 열쇠가 없다(창이 첫 sig 를 지문으로 읽는다)")
        del tidy

    def test_finished_issues_never_glow(self):
        data, root, ids = make_issues(self, [("ISS-261210-popup-flow-map", None), ("ISS-261210-mypage-tidy", None)])
        main = [n for n in ids if "flow-map" in n][0]
        r = subprocess.run([PY, CLI, "new", "끝낼 서브", "--name", "done-sub", "--parent", main], capture_output=True, text=True,
                           encoding="utf-8", env=hook_env(data), cwd=root, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        sub = [l.split()[3] for l in r.stdout.splitlines() if "ISS-" in l][0]
        r = subprocess.run([PY, CLI, "set", sub, "--status", "끝남"], capture_output=True, text=True, encoding="utf-8",
                           env=hook_env(data), cwd=root, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        p = feed(data, root)
        node = [n for t in p["trees"] for n in t["nodes"] if n.get("code") == sub][0]
        self.assertEqual(node["state"], "끝남", "열린 메인 밑의 끝난 서브 = 나무 안에 끝남 줄로 있다")
        v = {"refs": {sub: "a", main: "w"}, "keys": {}}
        self.assertEqual(glow.attach(v, p)["rows"], {[n for t in p["trees"] for n in t["nodes"] if n.get("code") == main][0]["id"]: "w"})

    def test_a_moved_issue_keeps_its_light(self):
        data, root, ids = make_issues(self, self.names())
        flow, tidy = [n for n in ids if "flow-map" in n][0], [n for n in ids if "tidy" in n][0]
        v = {"refs": {flow: "a"}, "keys": {}}
        before = glow.attach(v, feed(data, root))["rows"]
        r = subprocess.run([PY, CLI, "set", flow, "--parent", tidy], capture_output=True, text=True, encoding="utf-8",
                           env=hook_env(data), cwd=root, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        p = feed(data, root)
        after = glow.attach(v, p)["rows"]
        self.assertEqual(before, after, "이름으로 붙이므로 「○○ 밑으로」 옮겨도 같은 줄")
        node = [n for t in p["trees"] for n in t["nodes"] if n["id"] == ids[flow]][0]
        self.assertEqual(node["parent"], ids[tidy])

    def test_finished_or_foreign_issues_are_not_counted_on_other_tabs(self):
        """다른 탭 점 수 = 그 탭에서 줄로 켜질 이슈만. 끝난 이슈 · 그 탭 기록에 없는 번호는 세지 않는다(검증 A1 끝 줄)."""
        data, root, ids = make_issues(self, self.names())
        flow, tidy, sign = sorted(ids)[1], sorted(ids)[0], sorted(ids)[2]
        r = subprocess.run([PY, CLI, "set", tidy, "--status", "끝남"], capture_output=True, text=True, encoding="utf-8",
                           env=hook_env(data), cwd=root, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        other = os.path.join(self.tmp, "other")
        os.makedirs(other)
        import registry
        okey = registry.folder_key(registry.project_root(other))
        for i, ref in enumerate((flow, tidy, PM1)):          # 다른 폴더(탭)에서 세 이슈로 일함: 열림 · 끝남 · 이 기록에 없는 번호
            glow.record(data, "UserPromptSubmit", {"session_id": "tab-%d" % i, "prompt": "%s 이어서" % ref}, env={}, at=T0,
                        proc=lambda: (None, None), folder=lambda: (okey, "other"), bg=lambda: False)
        follow_p = os.path.join(data, "follow.json")
        registry.write_json(follow_p, {"v": 1, "current": {"key": registry.folder_key(registry.project_root(root)), "name": "app", "at": T0 + 2},
                                       "recent": [{"key": registry.folder_key(registry.project_root(root)), "name": "app", "at": T0 + 2},
                                                  {"key": okey, "name": "other", "at": T0 + 1}]})
        import datetime as dt
        p = feed(data, root, ISSUE_TRACKER_NOW=dt.datetime.fromtimestamp(T0 + 5, dt.timezone.utc).isoformat())
        self.assertEqual(p["meta"]["glow"]["tabs"].get(okey), {"a": 1}, "열린 이슈 하나만 · 끝난 이슈와 다른 기록 번호는 안 셈")
        del sign

    def test_a_pm_tab_counts_only_issue_files_that_are_still_open(self):
        """PM 이슈 파일 탭: issues/<번호>.md 가 살아 있는 폴더에 있고 끝남이 아닐 때만 센다(끝남 · 보관 폴더로 옮겨 없는 번호는 안 셈)."""
        pm = support.pmcc_folder(os.path.join(self.tmp, "pm"), team=False)
        support.write(os.path.join(pm, "issues", "ISS-2026-11-03-closed.md"),
                      "---\nid: ISS-2026-11-03-closed\ntitle: 끝난 일\nstatus: done\ncreated: 2026-11-03\n---\n")
        data, root, _ids = make_issues(self, self.names())
        import registry
        registry.save_connection(data, pm, {"kind": "pmcc_files", "cfg": {"root": pm}, "how": "asked"})
        pkey = registry.folder_key(registry.project_root(pm))
        for i, ref in enumerate(("ISS-2026-11-01-main", "ISS-2026-11-03-closed", "ISS-2026-11-04-gone")):
            glow.record(data, "UserPromptSubmit", {"session_id": "pm-%d" % i, "prompt": "%s 이어서" % ref}, env={}, at=T0,
                        proc=lambda: (None, None), folder=lambda: (pkey, "pm"), bg=lambda: False)
        akey = registry.folder_key(registry.project_root(root))
        registry.write_json(os.path.join(data, "follow.json"), {"v": 1, "current": {"key": akey, "name": "app", "at": T0 + 2},
                                                                "recent": [{"key": akey, "name": "app", "at": T0 + 2},
                                                                           {"key": pkey, "name": "pm", "at": T0 + 1}]})
        import datetime as dt
        p = feed(data, root, ISSUE_TRACKER_NOW=dt.datetime.fromtimestamp(T0 + 5, dt.timezone.utc).isoformat())
        self.assertEqual(p["meta"]["glow"]["tabs"].get(pkey), {"a": 1}, "열린 파일 하나만")

    def test_tabs_count_by_the_folder_that_did_the_work(self):
        v = {"refs": {A1: "a", A2: "w", A3: "b"}, "keys": {"k1": {A1: "a", A2: "w"}, "k2": {A3: "b"}}}
        m = glow.attach(v, {"trees": []}, ["k1", "k2", "k3"])
        self.assertEqual(m["tabs"], {"k1": {"a": 1, "w": 1}, "k2": {"b": 1}})

    def test_waits_counts_answer_waiting_issues_across_all_tabs(self):
        """메뉴 막대 「이슈 ●N」(맥) · 앞으로 윈도우 알림 영역 아이콘이 함께 쓸 수 — 자료 입구 한 곳(attach)에서 센다(2026-12-14).
        N = 지금 보는 폴더(줄로 켜진 답 기다림 수와 그 탭 수 가운데 큰 값) + 다른 폴더 탭의 답 기다림 수 합.
        창이 보는 것(지금 탭의 줄 + 다른 탭의 주황 수)과 같고, 같은 이슈를 지금 탭 줄과 탭 수로 두 번 세지 않는다."""
        p = {"trees": [{"root": "A-1", "nodes": [{"id": "A-1", "code": A1, "state": "진행"}, {"id": "A-2", "code": A2, "state": "진행"},
                                                  {"id": "A-3", "code": A3, "state": "진행"}]}]}
        v = {"refs": {A1: "a", A2: "w", A3: "w"}, "keys": {"k1": {A2: "w", A3: "w"}, "k2": {"X-1": "w", "X-2": "w", "X-3": "a"},
                                                           "k3": {"Y-1": "b"}}}
        m = glow.attach(v, p, ["k1", "k2", "k3"], cur="k1")
        self.assertEqual(m["waits"], 2 + 2)
        self.assertEqual(glow.attach(v, p, ["k1", "k2", "k3"])["waits"], 4, "cur 를 안 주면 첫 탭이 지금 탭")
        # 지금 탭 줄에는 있는데 그 탭 수에는 없는 답 기다림(다른 폴더 세션이 같은 번호를 켬) — 줄 수가 크면 줄 수
        v2 = {"refs": {A2: "w", A3: "w"}, "keys": {"k1": {A2: "w"}, "": {A3: "w"}}}
        self.assertEqual(glow.attach(v2, p, ["k1"], cur="k1")["waits"], 2)
        # 지금 탭이 탭 목록에 없을 때(열쇠 모름) — 줄 수 + 탭 합
        self.assertEqual(glow.attach({"refs": {A2: "w"}, "keys": {"k2": {"X-1": "w"}}}, p, ["k2"], cur="")["waits"], 2)
        self.assertEqual(glow.attach({"refs": {}, "keys": {}}, p, ["k1"], cur="k1")["waits"], 0)
        self.assertNotIn("sig", json.dumps(m))

    def test_waits_is_positive_exactly_when_the_window_turns_blue(self):
        """창(waitingIn): 줄 하나라도 w 이거나 탭 하나라도 w>0 이면 파랑 — waits>0 과 늘 같아야 한다(어긋나면 띠는 파랑인데 메뉴 막대는 수가 없음)."""
        import random
        rnd = random.Random(20261214)
        refs_pool = [A1, A2, A3, "X-1", "X-2", "Y-1"]
        p = {"trees": [{"root": "A-1", "nodes": [{"id": "A-%d" % i, "code": r, "state": rnd.choice(["진행", "끝남"])}
                                                  for i, r in enumerate((A1, A2, A3), 1)]}]}
        for _ in range(400):
            keys = {}
            refs = {}
            for k in rnd.sample(["k1", "k2", "k3", ""], rnd.randint(0, 4)):
                keys[k] = {r: rnd.choice("abw") for r in rnd.sample(refs_pool, rnd.randint(0, 3))}
                for r, kind in keys[k].items():
                    glow._put(refs, r, kind)
            tab_keys = [k for k in rnd.sample(["k1", "k2", "k3"], rnd.randint(0, 3))]
            cur = rnd.choice(tab_keys + ["", None]) if tab_keys else rnd.choice(["", None])
            m = glow.attach({"refs": refs, "keys": keys}, p, tab_keys, cur=cur)
            blue = any(x == "w" for x in m["rows"].values()) or any((t or {}).get("w", 0) > 0 for t in m["tabs"].values())
            self.assertEqual(m["waits"] > 0, blue, (refs, keys, tab_keys, cur, m))
            self.assertIsInstance(m["waits"], int)

    def test_feed_carries_waits(self):
        data, root, ids = make_issues(self, self.names())
        p = feed(data, root)
        self.assertEqual(p["meta"]["glow"]["waits"], 0)

    def test_the_pmcc_ledger_waits_for_open_decisions_and_confirms_only(self):
        root = support.pmcc_folder(os.path.join(self.tmp, "pm"), team=False)
        ledger = os.path.join(root, "command-center", "state", "decisions_pending.json")
        import datetime as dt
        now = dt.datetime(2026, 12, 10, 14, 0).astimezone()
        fmt = lambda h: (now - dt.timedelta(hours=h)).strftime("%Y-%m-%d %H:%M")   # noqa: E731
        support.write(ledger, json.dumps({"items": [
            {"id": "DEC-1", "issue": "ISS-2026-11-01-main", "kind": "decision", "asked_at": fmt(1)},
            {"id": "DEC-2", "issue": "ISS-2026-11-02-sub", "kind": "confirm", "asked_at": fmt(3)},
            {"id": "DEC-3", "issue": "ISS-2026-11-09-old", "kind": "decision", "asked_at": fmt(25)},
            {"id": "DEC-4", "issue": "ISS-2026-11-10-later", "kind": "wait", "asked_at": fmt(1)},
            {"id": "DEC-5", "issue": "ISS-2026-11-11-nodate", "kind": "decision"}],
            "resolved": [{"id": "DEC-0", "issue": "ISS-2026-11-12-done", "kind": "decision", "asked_at": fmt(1)}],
            "waiting": [{"id": "DEC-9", "issue": "ISS-2026-11-13-sig"}]}, ensure_ascii=False))
        w = glow.ledger_waits(ledger, env={}, now=now.timestamp())
        self.assertEqual(w, {"ISS-2026-11-01-main": "w", "ISS-2026-11-02-sub": "w"})
        self.assertEqual(glow.ledger_waits(os.path.join(self.tmp, "없음.json"), env={}), {})
        data = os.path.join(self.tmp, "data")
        os.makedirs(data)
        p = feed(data, root, ISSUE_TRACKER_NOW=now.astimezone(dt.timezone.utc).isoformat())
        self.assertEqual(p["meta"]["source"]["kind"], "pmcc_files")
        self.assertEqual(p["meta"]["glow"]["rows"], {"ISS-2026-11-01-main": "w", "ISS-2026-11-02-sub": "w"})


# ─── 실패 상황(1단계 보고 표의 칸 · 실제 프로그램 · 실제 훅) ─────────────────────
@support.posix_only("가짜 claude 프로그램(/bin/sh 바로가기)을 띄워 죽인다")
class FailureCases(unittest.TestCase):
    """훅을 「claude 라는 이름의 셸」 밑에서 실제로 돌리고(훅이 그 프로그램 번호 + 시작 시각을 적음), 그 셸을 죽인 뒤 창 자료 입구가 끄는지 본다."""

    def setUp(self):
        self.tmp = support.tmpdir("it-glowfail-", self)
        self.data = os.path.join(self.tmp, "data")
        self.root = os.path.join(self.tmp, "app")
        os.makedirs(self.root)
        self.claude = os.path.join(support.tmpdir("it-fakeclaude-", self), "claude")
        os.symlink("/bin/sh", self.claude)
        self.procs = []

    def tearDown(self):
        for pr in self.procs:
            if pr.poll() is None:
                pr.kill()
            pr.wait(timeout=10)

    def live_claude(self, events, sid=SID):
        """claude 라는 이름의 셸이 훅을 차례로 돌린 뒤 살아 있는다(사람이 열어 둔 세션처럼) → 그 프로그램."""
        import shlex
        lines = []
        for i, (ev, p) in enumerate(events):
            f = os.path.join(self.tmp, "ev-%s-%d.json" % (sid[-2:], i))
            support.write(f, json.dumps(dict(p, session_id=sid, cwd=self.root, hook_event_name=ev), ensure_ascii=False))
            lines.append("%s %s %s < %s" % (shlex.quote(PY), shlex.quote(HOOK), ev, shlex.quote(f)))
        done = os.path.join(self.tmp, "done-" + sid[-2:])
        script = "; ".join(lines) + "; : > %s; exec sleep 300" % shlex.quote(done)
        pr = subprocess.Popen([self.claude, "-c", script], env=hook_env(self.data), stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, start_new_session=True)
        self.procs.append(pr)
        for _ in range(300):
            if os.path.exists(done):
                return pr
            time.sleep(0.05)
        self.fail("훅이 30초 안에 안 끝남")

    def lit_now(self):
        return glow.view(self.data, env={})["refs"]

    def test_a_force_killed_claude_is_out_at_the_next_read(self):
        pr = self.live_claude([("UserPromptSubmit", {"prompt": "이어서"}),
                               ("PostToolUse", {"tool_name": "Agent", "tool_input": {"description": "%s 조사" % A2},
                                                "tool_response": {"isAsync": True, "status": "async_launched", "agentId": "kk1"}}),
                               ("PostToolUse", {"tool_name": "Edit", "tool_input": {"file_path": "/x/%s.md" % A1}, "tool_response": {}})])
        self.assertEqual(self.lit_now(), {A1: "a", A2: "b"}, "프로그램이 살아 있는 동안 켜짐")
        pr.send_signal(signal.SIGKILL)
        pr.wait(timeout=10)
        t = time.time()
        self.assertEqual(self.lit_now(), {}, "kill -9 뒤 다음 읽기에서 꺼짐(창은 10초마다 읽는다)")
        self.assertLess(time.time() - t, 2.0)

    def test_closing_the_terminal_ends_the_session(self):
        pr = self.live_claude([("UserPromptSubmit", {"prompt": "%s 이어서" % A1}),
                               ("Stop", {"last_assistant_message": "어느 쪽으로 갈까요?", "background_tasks": []})])
        self.assertEqual(self.lit_now(), {A1: "w"})
        r = run_hook("SessionEnd", {"session_id": SID, "cwd": self.root, "reason": "other"}, self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.lit_now(), {}, "세션 끝(터미널 닫기 · 1단계 실측 SessionEnd other)")
        pr.send_signal(signal.SIGHUP)

    def test_two_sessions_on_one_issue_stay_lit_until_both_stop(self):
        self.live_claude([("UserPromptSubmit", {"prompt": "%s 이어서" % A1})], sid=SID)
        self.live_claude([("UserPromptSubmit", {"prompt": "%s 문구" % A1})], sid=SID2)
        self.assertEqual(self.lit_now(), {A1: "a"})
        run_hook("Stop", {"session_id": SID, "cwd": self.root, "last_assistant_message": "정리했습니다.", "background_tasks": []}, self.data)
        self.assertEqual(self.lit_now(), {A1: "a"}, "한 세션이 끝나도 다른 세션이 일하는 중이면 켜짐(1단계: 「이슈 하나에 빛 하나」는 24.8초 일찍 꺼졌다)")
        run_hook("Stop", {"session_id": SID2, "cwd": self.root, "last_assistant_message": "정리했습니다.", "background_tasks": []}, self.data)
        self.assertEqual(self.lit_now(), {})

    def test_ten_quiet_minutes_and_the_day_cap_on_a_live_program(self):
        self.live_claude([("UserPromptSubmit", {"prompt": "%s 이어서" % A1}),
                          ("Stop", {"last_assistant_message": "%s 확인 부탁드립니다." % A2, "background_tasks": []}),
                          ("UserPromptSubmit", {"prompt": "<task-notification>\n<task-id>q</task-id>\n<status>completed</status>\n</task-notification>"}),
                          ("PostToolUse", {"tool_name": "Edit", "tool_input": {"file_path": "/x/%s.md" % A1}, "tool_response": {}})])
        now = time.time()
        self.assertEqual(glow.view(self.data, env={}, now=now)["refs"], {A1: "a", A2: "w"})
        self.assertEqual(glow.view(self.data, env={}, now=now + 595)["refs"], {A1: "a", A2: "w"})
        self.assertEqual(glow.view(self.data, env={}, now=now + 611)["refs"], {A2: "w"}, "10분 조용 → 작업 중 끔(+10초 적기 간격)")
        self.assertEqual(glow.view(self.data, env={}, now=now + 24 * 3600 + 5)["refs"], {}, "답 기다림 24시간")


# ─── 창 판단(⟦빛 판단⟧ · ⟦배치 판단⟧) ──────────────────────────────────
def cut(path, start, end):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    a = text.rfind("\n", 0, text.index(start)) + 1
    b = text.find("\n", text.index(end))
    return text[a:b if b >= 0 else len(text)]


PRELUDE = r'''
var FORG = {'잊혀져가는': 1, '잊혀진': 1};
var ORDER = ['끝남', '진행', '보류', '잊혀져가는', '잊혀진', '파일 없음'];
function tw(t, size, wt) { return t.length * size * 0.8 * ((wt || 400) >= 600 ? 1.04 : 1); }
'''
DRIVER = r'''
function N(id, parent, state, depth) { return {id: id, code: 'ISS-261210-' + id, title: id + ' 지어낸 일', state: state || '진행', depth: depth, parent: parent || null, days: 1}; }
function tree(nodes) { return model({meta: {big_tree: 50}, trees: [{root: nodes[0].id, nodes: nodes}], finished_trees: []}).trees[0]; }
var SMALL = [N('m', null, '진행', 0), N('s1', 'm', '진행', 1), N('x1', 's1', '진행', 2), N('s2', 'm', '잊혀진', 1), N('s3', 'm', '끝남', 1)];
var CASE = {};
CASE.lines = function (rows) {
  var tr = tree(SMALL), out = {};
  out.full = gwLines(fullLines(tr), tr, rows);
  out.dflt = gwLines(defaultLines(tr), tr, rows); out.dflt_kinds = defaultLines(tr).map(function (l) { return l.kind; });
  out.fold = gwLines([foldedLine(tr)], tr, rows);
  return out;
};
CASE.big = function (rows) {
  var nodes = [N('m', null, '진행', 0)], i;
  for (i = 0; i < 30; i++) nodes.push(N('d' + i, 'm', '끝남', 1));
  nodes.push(N('g', 'm', '잊혀진', 1)); nodes.push(N('h', 'm', '진행', 1));
  for (i = 0; i < 25; i++) nodes.push(N('h' + i, 'h', '진행', 2));
  var tr = tree(nodes), st = freshFold(), lines = bigListLines(tr, st);
  return {big: tr.big, kinds: lines.map(function (l) { return l.kind + ':' + (l.n ? l.n.id : (l.it ? l.it.state : '')); }),
          g: gwLines(lines, tr, rows)};
};
CASE.radial = function (rows) {
  var tr = tree(SMALL), out = {};
  var v1 = gwVis(buildVis(tr, 'grow', {}), tr, rows);
  out.grow = v1.all.map(function (v) { return [v.id, v.gw, v.gwIn]; });
  var v2 = gwVis(buildVis(tr, 'fold', {}), tr, rows);
  out.fold = v2.all.map(function (v) { return [v.id, v.kind, v.gw, v.gwIn, v.kind === 'sum' ? v.ids : null]; });
  var labs = {};
  v1.all.forEach(function (v) { labs[v.id] = lblVariants(v)[0].l1.map(function (p) { return [p.t, p.g || null]; }); });
  out.labs = labs;
  out.colR = v1.all.map(function (v) { var plain = {}; for (var k in v) plain[k] = v[k]; plain.gw = null; return [v.id, colR(v), colR(plain)]; });
  return out;
};
CASE.drill = function (rows) {
  var nodes = [N('m', null, '진행', 0)], i;
  for (i = 0; i < 30; i++) nodes.push(N('d' + i, 'm', '끝남', 1));
  nodes.push(N('h', 'm', '진행', 1));
  for (i = 0; i < 25; i++) nodes.push(N('h' + i, 'h', '진행', 2));
  var tr = tree(nodes), items = groupKids(tr.P, 'm', true), vis = gwVis(drillVis(tr.P, 'm', items), tr, rows);
  return vis.all.map(function (v) { return [v.id, v.kind, v.gw, v.gwIn]; });
};
CASE.tabs = function (a) {
  return {t1: gwTab(a.T, 'k1'), t2: gwTab(a.T, 'k2'), dots1: gwDots(gwTab(a.T, 'k1')), dots2: gwDots(gwTab(a.T, 'k2')),
          text: gwCountText(gwTab(a.T, 'k1')), below: gwBelowText({a: 1, b: 2, w: 1}), top: [gwTop({b: 1}), gwTop({a: 1, b: 1}), gwTop({w: 1, a: 3})],
          rows: gwRows(a.T), bad: [gwRows({meta: {glow: {rows: [1]}}}), gwRows(null), gwTab({meta: {glow: {tabs: {k: {a: -1, w: 'x'}}}}}, 'k')]};
};
CASE.outside = function (rows) {
  var M = model({meta: {big_tree: 50}, trees: [{root: 'm', nodes: SMALL}, {root: 'q', nodes: [N('q', null, '진행', 0), N('q1', 'q', '진행', 1)]}], finished_trees: []});
  return [gwOutside(M, 0, rows), gwOutside(M, 1, rows)];
};
function run(argv) { return JSON.stringify(CASE[argv[0]](JSON.parse(argv[1] || 'null'))); }
'''


@unittest.skipUnless(os.path.exists(OSASCRIPT), "맥 기본 JavaScript(osascript)가 없는 기계")
class WindowGlowLines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = support.tmpdir("it-glowjs-")
        lay = cut(HTML_FILE, "⟦배치 판단 시작⟧", "⟦배치 판단 끝⟧")
        glo = cut(HTML_FILE, "⟦빛 판단 시작⟧", "⟦빛 판단 끝⟧")
        page = cut(HTML_FILE, "⟦화면 판단 시작⟧", "⟦화면 판단 끝⟧")
        cls.prog = os.path.join(cls.tmp, "glow.js")
        support.write(cls.prog, PRELUDE + lay + "\n" + glo + "\n" + page + "\n" + DRIVER)

    def js(self, case, arg=None):
        r = subprocess.run([OSASCRIPT, "-l", "JavaScript", self.prog, case, json.dumps(arg, ensure_ascii=False)],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_list_rows_get_their_own_light_or_carry_it_on_the_folded_line(self):
        rows = {"x1": "a", "s2": "w", "s3": "a", "m": "b"}
        o = self.js("lines", rows)
        self.assertEqual([g["own"] for g in o["full"]], ["b", None, "a", "w", None], "끝난 줄(s3)은 자료에 있어도 안 켠다")
        self.assertEqual(o["dflt_kinds"], ["main", "node", "summary"])
        self.assertEqual(o["dflt"][0]["own"], "b")
        self.assertEqual(o["dflt"][1]["own"], "w", "잊힌 서브 줄은 보인다")
        self.assertEqual(o["dflt"][2]["below"], {"a": 1}, "「접힌 이슈 펼치기」 줄이 아래 빛을 물려받는다")
        self.assertEqual(o["fold"], [{"own": "b", "below": {"a": 1, "w": 1}}], "한 줄로 접힌 나무")

    def test_big_tree_lines_carry_light_on_the_closed_line(self):
        o = self.js("big", {"h3": "a", "d4": "w", "h": "b"})
        self.assertTrue(o["big"])
        by = {k: g for k, g in zip(o["kinds"], o["g"])}
        self.assertEqual(by["node:h"], {"own": "b", "below": {"a": 1}}, "「아래 N」으로 닫힌 줄")
        self.assertIsNone(by["bundle:끝남"]["below"], "끝난 묶음 안은 켜지 않는다(끝난 이슈)")

    def test_radial_nodes_labels_and_collision_radius(self):
        o = self.js("radial", {"x1": "a", "s2": "w", "m": "b"})
        grow = {r[0]: r[1:] for r in o["grow"]}
        self.assertEqual(grow["x1"], ["a", None])
        self.assertEqual(grow["s1"], [None, None])
        self.assertEqual(o["labs"]["x1"][1], ["작업 중", "a"], "이름표 상태 낱말 = 빛 낱말(잊힘 빨간 고리와 색으로만 갈리지 않게)")
        self.assertEqual(o["labs"]["s2"][1], ["답 기다림", "w"])
        self.assertEqual(o["labs"]["s1"][1], ["진행", None])
        for vid, lit_r, plain_r in o["colR"]:
            if grow[vid][0]:
                self.assertGreater(lit_r, plain_r - 0.001, vid)
            else:
                self.assertEqual(lit_r, plain_r, "빛 없는 마디는 옛 값 그대로")
        fold = {r[0]: r[1:] for r in o["fold"]}
        sums = [r for r in o["fold"] if r[1] == "sum"]
        self.assertTrue(sums)
        hid = [r for r in sums if "x1" in (r[4] or [])]
        self.assertEqual(len(hid), 1)
        self.assertEqual(hid[0][3], {"a": 1}, "접힌 마디가 아래 빛 수를 든다")
        self.assertEqual(fold["s2"][1], "w")

    def test_drill_nodes_and_bundles_carry_the_count_below(self):
        o = {r[0]: r[1:] for r in self.js("drill", {"h4": "a", "h5": "w", "d1": "a"})}
        self.assertEqual(o["h"], ["node", None, {"a": 1, "w": 1}], "「아래 N」 마디")
        bund = [v for k, v in o.items() if v[0] == "bundle"]
        self.assertEqual(bund, [["bundle", None, None]], "끝난 묶음은 켜지 않는다")

    def test_tabs_dots_and_words(self):
        T = {"meta": {"glow": {"rows": {"x": "a"}, "tabs": {"k1": {"a": 1, "b": 2, "w": 1}, "k2": {"b": 3}}}}}
        o = self.js("tabs", {"T": T})
        self.assertEqual(o["t1"], {"a": 1, "b": 2, "w": 1})
        self.assertEqual(o["dots1"], [["a", 3], ["w", 1]], "파랑 = 작업 중 계열 합 · 주황 = 답 기다림")
        self.assertEqual(o["dots2"], [["b", 3]])
        self.assertEqual(o["text"], "작업 중 1 · 뒤에서 작업 중 2 · 답 기다림 1")
        self.assertEqual(o["below"], "아래 답 기다림 1 · 작업 중 3")
        self.assertEqual(o["top"], ["b", "a", "w"])
        self.assertEqual(o["rows"], {"x": "a"})
        self.assertEqual(o["bad"], [{}, {}, None], "모양이 틀린 자료는 아무것도 안 켠다")

    def test_outside_count_for_the_back_button(self):
        o = self.js("outside", {"x1": "a", "q1": "w"})
        self.assertEqual(o, [{"w": 1}, {"a": 1}])


# ─── 「켜져 있는 동안 계속 숨쉼」(2026-12-16 사용자 요청 「계속 반짝이는게 좋은데 배터리 효율도 한번 검토해줄래?」) ────────────
# 끝없는 CSS 애니메이션은 맥 화면 합성(WindowServer)이 줄 수와 상관없이 늘 +30%p 안팎(실측 2026-12-16 · 1·3·6줄 모두 50~52% 대 빛 없음 15~29%)이라
# 창이 초당 몇 번만 옅은 원 투명도(--bo)를 바꾼다. 모든 줄이 같은 시계로 숨쉬므로 기억이 없다.
BREATH_DRIVER = r"""
function T(rows,src){return {meta:{glow:{rows:rows||{},tabs:{}},source:src?{kind:'plugin_store',key:src}:undefined},trees:[{root:'IT-1',code:'ISS-261210-site-ux',nodes:[
  {id:'IT-1',code:'ISS-261210-site-ux',title:'메인 일',state:'진행',depth:0,parent:null,days:0},
  {id:'IT-2',code:'ISS-261210-popup-flow',title:'흐름 그리기',state:'진행',depth:1,parent:'IT-1',days:0},
  {id:'IT-3',code:'ISS-261210-mypage-tidy',title:'문구 다듬기',state:'진행',depth:1,parent:'IT-1',days:0}]}],finished_trees:[]};}
var NOW=0;Date.now=function(){return NOW;};
/* 창이 새 자료를 받을 때 하는 일(gwTake) → 줄을 그린다(lRow) → 줄마다 빛 칸 class */
function draw(s,t,now){NOW=now;s.T=t;s.M=model(t);s.gwTake(t,now);var tr=s.M.trees[0],L=fullLines(tr),G=gwLines(L,tr,s.G);
  return L.map(function(ln,i){var li=s.lRow(ln,L,i,tr,G[i]),c=find(li,'gwc');return c?c.className:null;});}
function steps(seq){var s=Object.create(Sticky.prototype);s.lv='da';s.st={finOpen:false};
  return seq.map(function(x){return draw(s,T(x[1],x[2]),x[0]);});}
/* 숨쉬기 시계(⟦작업 중 숨쉬기⟧ gwSync)를 가짜 시계 · 가짜 칸으로 돌린다 */
var TIMERS=[];function setInterval(f,ms){TIMERS.push({f:f,ms:ms,on:true});return TIMERS.length;}
function clearInterval(id){if(TIMERS[id-1])TIMERS[id-1].on=false;}
var RMV=false;function rmOn(){return RMV;}
function Gd(){var v={};this.v=v;this.style={setProperty:function(k,x){v[k]=String(x);},removeProperty:function(k){delete v[k];}};}
var GDS=[];document.querySelectorAll=function(sel){return sel==='.gwc.br .gd'?GDS:[];};document.hidden=false;
function live(){return TIMERS.filter(function(t){return t.on;}).map(function(t){return t.ms;});}
function vals(){return GDS.map(function(g){return g.v['--bo']===undefined?null:g.v['--bo'];});}
function fire(){TIMERS.filter(function(t){return t.on;}).forEach(function(t){t.f();});}   /* 시계가 한 번 돈다(도는 시계 함수 그대로) */
/* 실제 목록 그리기(lDraw) · 다시 그리기(render)가 만든 칸을 시계가 찾게: 가짜 화면 요소에 style 을 달고, 시계는 그 몸통 안의 숨쉬는 점을 찾는다 */
function Sty(){var v={};this.v=v;this.setProperty=function(k,x){v[k]=String(x);};this.removeProperty=function(k){delete v[k];};}
Object.defineProperty(Nd.prototype,'style',{get:function(){return this._st||(this._st=new Sty());}});
function brDots(n,out){out=out||[];if(has(n,'gwc')&&has(n,'br'))n.children.forEach(function(c){if(has(c,'gd'))out.push(c);});
  else n.children.forEach(function(c){brDots(c,out);});return out;}
function useBody(b){document.querySelectorAll=function(sel){return sel==='.gwc.br .gd'?brDots(b):[];};return b;}
function bo(b){return brDots(b).map(function(g){var x=g.style.v['--bo'];return x===undefined?null:x;});}
"""


@unittest.skipUnless(os.path.exists(OSASCRIPT), "맥 기본 JavaScript(osascript)가 없는 기계")
class BreatheWhileWorking(unittest.TestCase):
    """「작업 중」 자기 줄은 켜져 있는 동안 계속 숨쉰다(.br · 시간이 지나도 · 다시 그려도). 숨쉬기는 CSS 애니메이션이 아니라 초당 GW_HZ 번
    바꾸는 투명도이고, 숨쉬는 칸이 없거나 · 움직임 줄이기거나 · 창이 안 보이면 시계를 멈춘다(시계가 돌 때마다 스스로 다시 본다).
    목록 그리기(lDraw) · 다시 그리기(render)는 다 그린 뒤에 시계를 맞춘다. 실제 줄 그리기(lRow) · lDraw · render 와 시계(gwSync)를
    작은 가짜 화면 요소 · 가짜 시계로 그대로 돌린다."""

    @classmethod
    def setUpClass(cls):
        import chk_name_rows as NR        # 같은 가짜 화면 요소(목록 줄 함수가 쓰는 것만)
        cls.tmp = support.tmpdir("it-glowbreath-")
        src = support.read(HTML_FILE)
        a = src.rfind("\n", 0, src.index("⟦배치 판단 시작⟧")) + 1
        b = src.find("\n", src.index("⟦빛 판단 끝⟧"))
        c, d = src.index("Sticky.prototype.lGutter"), src.index("/* ── 방사형 ── */")
        e = src.index("Sticky.prototype.gwTake=")
        f = src.find("\n", e)
        g = src.rfind("\n", 0, src.index("⟦화면 판단 시작⟧")) + 1
        h = src.find("\n", src.index("⟦화면 판단 끝⟧"))
        rd = src[src.index("Sticky.prototype.render=function"):src.index("/* ── 목록 ── */")]          # 다시 그리기
        ld = src[src.index("Sticky.prototype.isFolded=function"):src.index("Sticky.prototype.adapt=function")]   # 접힘 판단 + 목록 그리기
        prelude = ("var FORG={'잊혀져가는':1,'잊혀진':1};var ORDER=['끝남','진행','보류','잊혀져가는','잊혀진','파일 없음'];"
                   "var SCLS={'끝남':'done','진행':'run','보류':'hold','잊혀져가는':'fade','잊혀진':'gone','파일 없음':'ghost'};"
                   "var CAP=3;function tw(t,s,w){return t.length*s*0.6;}\n")
        cls.prog_head = (prelude + NR.FAKE_DOM + src[a:b] + "\n" + src[g:h] + "\n" + src[c:d] + "\n" + src[e:f] + "\n" + rd + "\n" + ld + "\n"
                         + BREATH_DRIVER)
        cls.src = src

    def js(self, expr):
        prog = os.path.join(self.tmp, "b.js")
        support.write(prog, self.prog_head + "\nJSON.stringify(" + expr + ");\n")
        r = subprocess.run([OSASCRIPT, "-l", "JavaScript", prog], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_the_breath_follows_one_clock(self):
        o = self.js("(function(){var sweep=[],t;for(t=-3200;t<3200;t+=100)sweep.push(gwBreath(t));"
                    "return {at:[gwBreath(0),gwBreath(1600),gwBreath(3200),gwBreath(-1600),gwBreath(1796000000000+1600),gwBreath(4800)],"
                    "bad:[gwBreath(NaN),gwBreath(undefined),gwBreath('x'),gwBreath(Infinity)],sweep:sweep,hz:GW_HZ,period:GW_PERIOD};})()")
        self.assertEqual(o["at"], [1, 0.25, 1, 0.25, 0.25, 0.25], "가장 밝음에서 시작해 반 주기에 가장 어두움 · 시각이 커도 · 음수여도 같은 주기")
        self.assertEqual(o["bad"], [1, 1, 1, 1], "시각이 숫자가 아니면 가장 밝은 모양(멈춘 모양과 같다)")
        sw = o["sweep"]
        self.assertTrue(all(0.25 <= v <= 1 for v in sw), sw)
        self.assertEqual(sw[:32], sw[32:], "주기마다 같은 값(다시 그려도 · 창을 새로 켜도 시계만 본다)")
        self.assertLessEqual(max(abs(x - y) for x, y in zip(sw, sw[1:])), 0.1, "0.1초 사이에 크게 뛰지 않는 부드러운 곡선")
        self.assertEqual(o["period"], 3200, "숨 한 번 = 3.2초(세 번 숨쉬던 때와 같은 빠르기)")
        self.assertTrue(4 <= o["hz"] <= 10, "초당 바꾸는 횟수 — 많을수록 창 프로그램 CPU 가 늘고(실측 8번 약 3%) 너무 적으면 계단이 보인다")

    def test_the_tick_rule(self):
        o = self.js("[gwTickOn(0,false,false),gwTickOn(1,false,false),gwTickOn(6,true,false),gwTickOn(6,false,true),gwTickOn(6,true,true)]")
        self.assertEqual(o, [False, True, False, False, False], "숨쉬는 칸이 있고 · 움직임 줄이기가 아니고 · 창이 보일 때만 시계를 돌린다")

    def test_working_rows_keep_breathing_for_as_long_as_they_work(self):
        o = self.js("steps([[0,{'IT-2':'a'}],[4000,{'IT-2':'a','IT-3':'b'}],[20000,{'IT-2':'a','IT-3':'b'}],[3600000,{'IT-2':'a','IT-3':'w'}],"
                    "[3601000,{'IT-2':'w'}],[3602000,{'IT-2':'a'}]])")
        row = lambda step: o[step][1]        # noqa: E731  IT-2 줄
        self.assertEqual([row(i) for i in range(4)], ["gwc k-a br"] * 4, "켜진 직후 · 4초 · 20초(세 번이 끝났을 때) · 1시간 뒤에도 숨쉰다")
        self.assertEqual(o[2][2], "gwc k-b", "뒤에서 작업 중은 숨쉬지 않는다")
        self.assertEqual(o[3][2], "gwc k-w", "답 기다림은 숨쉬지 않는다")
        self.assertEqual(row(4), "gwc k-w")
        self.assertEqual(row(5), "gwc k-a br", "답 기다림에서 다시 「작업 중」이 되면 다시 숨쉰다")
        o2 = self.js("[gwChip('a',true,'아래 작업 중 1').className,gwChip('a',false,null).className,gwChip('b',false,null).className,gwChip('w',false,null).className]")
        self.assertEqual(o2, ["gwc k-a inh", "gwc k-a br", "gwc k-b", "gwc k-w"], "아래에 접힌 빛(속 빈 점)은 숨쉬지 않는다")

    def test_the_clock_paints_every_breathing_dot_and_stops_when_unseen(self):
        o = self.js("(function(){var r={};GDS=[new Gd(),new Gd()];NOW=1600;gwSync();r.start=[live(),vals()];"
                    "NOW=0;TIMERS.filter(function(t){return t.on;})[0].f();r.tick=[live(),vals()];"
                    "gwSync();r.again=live();"
                    "GDS.push(new Gd());NOW=1600;gwSync();r.newRow=vals();"
                    "document.hidden=true;NOW=800;gwSync();r.hidden=[live(),vals()];"
                    "document.hidden=false;NOW=1600;gwSync();r.back=[live(),vals()];"
                    "RMV=true;gwSync();r.rm=[live(),vals()];RMV=false;gwSync();"
                    "GDS=[];gwSync();r.none=live();return r;})()")
        ms = 1000 // self.js("GW_HZ")
        self.assertEqual(o["start"], [[ms], ["0.25", "0.25"]], "숨쉬는 칸이 생기면 시계 하나 · 지금 값을 바로 넣는다(다음 시계까지 번쩍이지 않게)")
        self.assertEqual(o["tick"], [[ms], ["1", "1"]], "시계가 돌 때마다 모든 칸에 같은 값")
        self.assertEqual(o["again"], [ms], "다시 그려도 시계를 겹쳐 만들지 않는다")
        self.assertEqual(o["newRow"], ["0.25", "0.25", "0.25"], "새로 그린 칸도 같은 시계")
        self.assertEqual(o["hidden"], [[], ["0.25", "0.25", "0.25"]], "창이 안 보이면(띠로 접음 · Dock) 시계를 멈춘다")
        self.assertEqual(o["back"], [[ms], ["0.25", "0.25", "0.25"]], "다시 보이면 지금 값으로 이어 간다")
        self.assertEqual(o["rm"], [[], [None, None, None]], "움직임 줄이기면 시계를 멈추고 값을 지운다(가장 밝은 모양)")
        self.assertEqual(o["none"], [], "숨쉬는 칸이 없으면 시계를 멈춘다")

    def test_the_clock_stops_itself_when_nothing_is_left_to_breathe(self):
        """시계가 돌 때마다 스스로 다시 본다 — gwSync 를 안 부르는 길로 칸이 사라지거나 · 보임 바뀜 알림 없이 안 보이게 되거나 ·
        움직임 줄이기가 켜져도 다음 시계에서 멈춘다(늘 떠 있는 창이라 하루 종일 혼자 도는 시계가 가장 나쁜 실패)."""
        o = self.js("(function(){var r={};GDS=[new Gd()];NOW=0;gwSync();"
                    "NOW=1600;fire();r.ok=[live(),vals()];"
                    "GDS=[];fire();r.gone=live();"
                    "GDS=[new Gd()];gwSync();document.hidden=true;fire();r.hidden=live();"
                    "document.hidden=false;gwSync();RMV=true;fire();r.rm=[live(),vals()];return r;})()")
        ms = 1000 // self.js("GW_HZ")
        self.assertEqual(o["ok"], [[ms], ["0.25"]], "칸이 있고 보이면 시계가 지금 값을 칠한다")
        self.assertEqual(o["gone"], [], "칸이 다른 길로 사라져도 다음 시계에서 멈춘다")
        self.assertEqual(o["hidden"], [], "창이 안 보이게 되면 다음 시계에서 멈춘다(보임 바뀜 알림을 놓쳐도)")
        self.assertEqual(o["rm"], [[], [None]], "움직임 줄이기가 켜지면 다음 시계에서 멈추고 값을 지운다")

    def test_the_list_sets_the_clock_after_drawing(self):
        """목록 그리기(lDraw)는 줄을 다 그린 뒤 시계를 맞춘다 — 그리기 앞에서 맞추면 새 칸이 다음 시계까지 비고, 시계가 멈춰 있었으면
        새로 드러난 「작업 중」 줄이 다음 자료 읽기(최대 10초)까지 숨쉬지 않는다."""
        o = self.js("(function(){var r={},s=Object.create(Sticky.prototype),b=useBody(el('div'));"
                    "s.lv='da';s.body=b;s.st={finOpen:false,allOpen:true,userFold:{},folded:{},unfolded:{},opened:{}};"
                    "var show=function(rows){var t=T(rows);s.T=t;s.M=model(t);s.gwTake(t);s.lDraw();};"
                    "NOW=1600;show({'IT-2':'a','IT-3':'b'});r.first=[live(),bo(b)];"
                    "NOW=0;show({'IT-2':'a','IT-3':'a'});r.again=[live(),bo(b)];"
                    "show({'IT-3':'b'});r.gone=[live(),bo(b)];return r;})()")
        ms = 1000 // self.js("GW_HZ")
        self.assertEqual(o["first"], [[ms], ["0.25"]], "다 그린 뒤 새 숨쉬는 칸에 지금 값 · 시계를 켠다")
        self.assertEqual(o["again"], [[ms], ["1", "1"]], "다시 그린 칸 모두 곧바로 지금 값 · 시계는 하나")
        self.assertEqual(o["gone"], [[], []], "다시 그린 목록에 숨쉬는 칸이 없으면 시계를 멈춘다")

    def test_switching_views_sets_the_clock_after_drawing(self):
        """다시 그리기(render)도 다 그린 뒤 시계를 맞춘다 — 방사형으로 바꾸면 멈추고, 목록으로 돌아오면 새 칸에 곧바로 지금 값.
        목록(lFit) · 방사형(rRender) 그리기와 그 밖의 칸 그리기는 작은 대역으로 바꾼다(render 자신의 순서만 본다)."""
        o = self.js("(function(){var r={},s=Object.create(Sticky.prototype),b=useBody(el('div')),lit=true;"
                    "s.lv='da';s.view='list';s.T={meta:null,trees:[],finished_trees:[]};s.body=b;s.tool=el('div');s.fl=el('span');s.strip=el('div');"
                    "['hidePop','drawLegend','drawWarn','drawTabs','drawSched'].forEach(function(k){s[k]=function(){};});"
                    "s.lFit=function(){b.textContent='';if(lit)b.appendChild(gwChip('a',false,null));};"
                    "s.rRender=function(){b.textContent='';};"
                    "NOW=1600;s.render(false,null);r.list=[live(),bo(b)];"
                    "s.view='radial';s.render(false,null);r.radial=live();"
                    "s.view='list';NOW=0;s.render(false,null);r.back=[live(),bo(b)];"
                    "lit=false;s.render(false,null);r.none=live();return r;})()")
        ms = 1000 // self.js("GW_HZ")
        self.assertEqual(o["list"], [[ms], ["0.25"]], "목록을 다 그린 뒤 시계를 켜고 지금 값")
        self.assertEqual(o["radial"], [], "방사형으로 바꾸면 숨쉬는 칸이 없어 시계가 멈춘다")
        self.assertEqual(o["back"], [[ms], ["1"]], "목록으로 돌아오면 새 칸에 곧바로 지금 값")
        self.assertEqual(o["none"], [], "다시 그린 목록에 숨쉬는 칸이 없으면 멈춘다")

    def test_no_endless_css_animation_and_the_still_shape_is_the_brightest(self):
        css = self.src[self.src.index("⟦작업 중 표시 CSS⟧"):self.src.index("</style>")]
        import re
        self.assertNotRegex(self.src, r"animation[^;{}]*infinite", "끝없는 CSS 애니메이션은 맥 화면 합성을 늘 120번/초로 돌린다(실측 +30%p 안팎)")
        self.assertIsNone(re.search(r"animation:gwb", css), "숨쉬기는 CSS 애니메이션이 아니다")
        self.assertIn(".gwc.k-a.br:not(.inh) .gd::after{opacity:var(--bo,1);will-change:opacity}", css,
                      "값이 없으면 가장 밝은 모양 · 옅은 원만 따로 합쳐 다시 칠하지 않는다(실측 창 프로그램 2.8~3.5% → 2.1~2.5%)")
        self.assertIn("html.rm .gwc .gd::after{opacity:1!important}", css, "움직임 줄이기면 가장 밝은 모양으로 고정")

    def test_the_window_wires_the_clock(self):
        src = self.src
        ld = src[src.index("Sticky.prototype.lDraw=function"):src.index("Sticky.prototype.adapt=function")]
        self.assertIn("gwSync();", ld, "목록을 다 그리면 새 칸에 지금 값")
        rd = src[src.index("Sticky.prototype.render=function"):src.index("/* ── 목록 ── */")]
        self.assertIn("gwSync();", rd, "방사형으로 바뀌면 시계를 멈춘다")
        self.assertIn("document.addEventListener('visibilitychange',gwSync)", src, "띠로 접거나 숨기면 멈추고 다시 보이면 잇는다")
        so = src[src.index("setOptions:function"):]
        self.assertIn("gwSync();", so[:so.index("\n")], "움직임 줄이기를 바꾸면 곧바로")
        mq = src[src.index("MQ_RM.addEventListener('change'"):]
        self.assertIn("gwSync();", mq[:mq.index("\n")], "맥 설정의 움직임 줄이기를 바꾸면 곧바로")
        self.assertNotIn("gwSince", src, "숨쉬기 시작 시각 기억은 없앴다(시계만 본다)")


if __name__ == "__main__":
    unittest.main()
