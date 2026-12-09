"""이미 있는 이슈 정리(ISS-2026-12-09-tracker-self-organize · 사용자 결정 DEC-20261209-278 「가」).

무슨 일이 있었나(2026-12-09 조사): 플러그인을 켜도 이미 있는 이슈를 스스로 다시 묶는 기능이 없었다. 처음 켤 때 제안 「예」는 후보를
전부 메인으로만 만들었고(make_mains · 부모 지정 없음), 이미 있는 이슈를 옮기는 길은 사용자가 「○○ 밑으로」라고 할 때 하나뿐이었다.
그래서 사용자가 이슈를 몇 개 지정하고 메인인지 서브인지 말해야 정리가 시작됐다.
결정 「가」: Claude 가 열린 이슈 전체를 보고 메인·서브 안을 한 번에 만들어 보이고, 사용자가 「좋아」 하거나 고칠 곳만 말하면 그때 옮긴다.
승인 전에는 하나도 옮기지 않는다.

지킬 것:
  Asked       「이슈 정리해 줘」류 말 알아보기(이슈를 지정하지 않아도) · 결과물 정리 · 이슈 만들기 말은 아님
  Plan        정리 안: 메인별로 묶어 바뀌는 것만 한 줄씩(번호 · 짧은 제목 · 지금 자리 → 새 단) · 그대로는 수만 · 안을 받아도 아무것도 안
              옮김 · 틀린 안(고리 · 3단 넘김 · 끝난 이슈 · 다른 폴더 · 모르는 번호)은 통째로 거절(안도 안 남김)
  Apply       「좋아」 뒤 한 번에 옮김 · 한 줄 알림 · 고칠 곳(drop · change) · 안을 보인 뒤 자리가 바뀌면 거절 · 안 없이 옮기기 거절
  Undo        한 명령으로 되돌림(부모 · 떼어 낸 표시 · 보류 · 닫기 기록 그대로) · 그 뒤 다시 옮긴 일은 건드리지 않음 · 두 번은 안 됨
  Nudge       부모 없는 열린 메인이 5개 이상이면 한 번 제안 · 같은 폴더에 다시는 새 메인 3개 이상 + 하루 지난 뒤 · 안이 떠 있으면 안 함
  HookFlow    세션 시작에 제안 한 줄(한 번) · 「이슈 정리해 줘」에 콕 집는 한 줄 · 사람 말이 오기 전에는 옮기기 거절(deny) · 기계 글은 안 셈 ·
              자동 작업 · 규칙 끔 · 이어 연 세션은 제안 없음
  Mindshare   같은 안 꼴을 보이되 옮기기는 그 폴더 Mindshare 명령(move --under · split) · 장부는 읽기만(파일 그대로) · 이 추적기 도구는
              거절(까닭에 Mindshare 방식) · 메인이 5개 넘으면 한 번 제안
  Server      도구 issue_organize(보기 · 안 · 옮기기 · 되돌리기 · 접기) · 자동 작업은 모두 거절 · PM 폴더 거절 · 도구 설명 4096자 안
              (Claude Code 2.1.332 의 도구 설명 상한 FNr=4096 · 설치본 글자 확인) · 이슈 만들기 · 보기 결과에 제안 한 줄(훅 없는 화면)
  Cli         터미널 organize · 자동 작업 종료 2 · Claude 가 Bash 로 부른 옮기기는 사람 말 뒤에만 · 사람이 친 명령은 바로
  ProposeTree 처음 켤 때 제안 후보: 커밋 묶음 이름이 든 브랜치는 그 묶음 밑 서브로 보이고 「예」면 그대로 만듦 · 만든 뒤 바로 제안하지 않음
지어낸 폴더 · 제목 · 문장만 쓴다.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import unittest

import support as F  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "lib", "connect"))
import issues_core as ic  # noqa: E402
import registry  # noqa: E402
import onboard  # noqa: E402
try:
    import organize as OG  # noqa: E402
except ImportError:          # 정리 부분이 없는 판에서도 시험이 하나씩 빨개지게(통째로 한 줄 오류가 아니라)
    OG = None
from chk_desktop import DeskBase  # noqa: E402  훅 · 도구 서버를 실제 꼴로 부르는 도우미(시험 없음)
from chk_ms_turn import FAKE_PY, make_ms_folder  # noqa: E402

PY = sys.executable
HOOK = os.path.join(PLUGIN, "hooks", "hook.py")
SERVER = os.path.join(PLUGIN, "mcp", "server.py")
CLI = os.path.join(PLUGIN, "bin", "issue-tracker")
AT = ic.parse_t("2026-12-09T01:00:00+00:00")
NOW = "2026-12-09T01:00:00+00:00"
TOOL = ic.TOOL_PREFIX + "issue_organize"
BANNED = ("—", "나무", "잊힌", "살아 있")


def T(hours=0):
    return AT + dt.timedelta(hours=hours)


def mk(db, title, name, parent=None, proj="app", at=None):
    it, _ = ic.new_issue(db, title, at or T(-48), parent=parent, proj=proj, name=name, by="user")
    return it


def site_db():
    """메인 여섯(그중 셋은 「사이트 UI/UX 개선」의 부분으로 보이는 일) · 서브 하나 · 다른 폴더 일 하나 · 끝난 메인 하나."""
    db = ic.empty_db()
    m = mk(db, "사이트 UI/UX 개선", "site-uiux")
    pop = mk(db, "팝업 디자인 개선", "popup-design")
    my = mk(db, "마이페이지 디자인 개선", "mypage-design")
    refs = mk(db, "팝업 레퍼런스 모으기", "popup-refs")
    pay = mk(db, "결제 오류 고치기", "pay-error-fix")
    note = mk(db, "알림 문구 다듬기", "notice-copy", parent=m["code"])
    mail = mk(db, "웰컴 메일 초안", "welcome-mail")
    other = mk(db, "다른 폴더 일", "other-work", proj="other")
    old = mk(db, "끝난 일", "old-work")
    ic.update_issue(db, old["code"], T(-24), status="끝남")
    return db, {"m": m, "pop": pop, "my": my, "refs": refs, "pay": pay, "note": note, "mail": mail, "old": old, "other": other}


def h(it):
    return "#%d" % it["n"]


def plan_of(db, proj="app"):
    return ((db.get("org") or {}).get(proj) or {}).get("plan")


def pa_of(db, it):
    return db["issues"][str(it["n"])].get("pa")


class Asked(unittest.TestCase):
    YES = ["이슈 정리해 줘", "이슈들 좀 정리해줘", "열린 이슈 메인 서브로 묶어줘", "이슈 목록 정리 좀 해줄래?",
           "나랑 같이 이슈 추적기에 등록된 이슈들 정리 작업 해보자", "이슈 구조 좀 잡아줘", "이슈들 재배치해줘",
           "organize my issues", "can you reorganize the issues", "이슈가 너무 흩어져 있어 정리해줘"]
    NO = ["회의록 정리해줘", "이 내용 이슈로 만들고 정리해줘", "이슈로 만들어줘", "버튼 문구 정리해줘", "결제 화면 개선해줘",
          "브리핑", "응 진행해", "이 문서 구조 좀 잡아줘"]

    def test_organize_requests_are_seen_without_naming_any_issue(self):
        self.assertEqual([t for t in self.YES if not OG.asked(t)], [])

    def test_other_words_are_not(self):
        self.assertEqual([t for t in self.NO if OG.asked(t)], [])


class Plan(unittest.TestCase):
    def setUp(self):
        self.db, self.i = site_db()
        self.before = json.dumps(self.db["issues"], sort_keys=True)

    def moves(self):
        i = self.i
        return {h(i["pop"]): h(i["m"]), h(i["my"]): h(i["m"]), h(i["refs"]): h(i["pop"]), h(i["note"]): "main"}

    def test_the_plan_is_grouped_by_main_shows_only_changes_and_moves_nothing(self):
        i = self.i
        text = OG.register(self.db, T(), "app", self.moves())
        self.assertEqual(json.dumps(self.db["issues"], sort_keys=True), self.before)      # 안을 받아도 아무것도 안 옮김
        self.assertTrue(text.startswith(OG.PLAN_HEAD), text)
        shown = text.split("\n[이슈 추적기]")[0]
        lines = shown.splitlines()
        self.assertIn("열린 이슈 7개", lines[0])          # 이 폴더 열린 이슈(다른 폴더 · 끝난 일은 안 셈)
        self.assertIn("옮김 4", lines[0])
        self.assertIn("그대로 3", lines[0])
        body = "\n".join(lines)
        self.assertIn("#%d 사이트 UI/UX 개선" % i["m"]["n"], body)                       # 메인이 묶음 머리
        pop = next(l for l in lines if l.lstrip("└ ").startswith(h(i["pop"]) + " "))
        self.assertIn("지금 메인 → 서브", pop)
        refs = next(l for l in lines if h(i["refs"]) + " " in l)
        self.assertIn("엑스트라", refs)
        self.assertGreater(len(refs) - len(refs.lstrip()), len(pop) - len(pop.lstrip()))   # 들여쓰기 = 새 자리
        note = next(l for l in lines if h(i["note"]) + " " in l)
        self.assertIn("지금 %s 밑 → 메인" % h(i["m"]), note)
        for it in (i["pay"], i["mail"]):                                                  # 그대로인 것은 줄에 없음(수만)
            self.assertNotIn(h(it) + " ", body)
        self.assertIn("「좋아」", body)
        for l in lines:
            self.assertLessEqual(len(l), ic.NOTICE_MAX, l)
        for w in BANNED:
            self.assertNotIn(w, text)
        self.assertEqual(sorted(plan_of(self.db)["moves"]), sorted(str(x["n"]) for x in (i["pop"], i["my"], i["refs"], i["note"])))

    def test_bad_plans_are_refused_whole_and_nothing_is_kept(self):
        i = self.i
        bad = ({h(i["m"]): h(i["pop"]), h(i["pop"]): h(i["m"])},                         # 고리
               {h(i["pop"]): h(i["old"])},                                               # 끝난 이슈 밑
               {h(i["pop"]): i["other"]["code"]},                                        # 다른 폴더 이슈 밑
               {h(i["other"]): h(i["m"])},                                               # 다른 폴더 이슈를 옮김
               {"#999": h(i["m"])},                                                      # 모르는 번호
               {h(i["old"]): h(i["m"])},                                                 # 끝난 이슈를 옮김
               {h(i["pop"]): h(i["m"]), h(i["my"]): "#999"})                             # 하나라도 틀리면 통째로
        for moves in bad:
            with self.assertRaises(ic.TrackerError, msg=moves):
                OG.register(self.db, T(), "app", moves)
            self.assertIsNone(plan_of(self.db), moves)
            self.assertEqual(json.dumps(self.db["issues"], sort_keys=True), self.before)
        deep = {h(i["refs"]): h(i["pop"]), h(i["pop"]): h(i["my"]), h(i["my"]): h(i["m"])}   # 4단이 됨
        with self.assertRaises(ic.TrackerError) as cm:
            OG.register(self.db, T(), "app", deep)
        self.assertIn("3단", str(cm.exception))
        self.assertIsNone(plan_of(self.db))

    def test_no_op_entries_drop_out_and_an_empty_plan_moves_nothing(self):
        i = self.i
        text = OG.register(self.db, T(), "app", {h(i["note"]): h(i["m"])})               # 이미 그 밑
        self.assertNotIn(OG.PLAN_HEAD, text)
        self.assertIsNone(plan_of(self.db))

    def test_the_view_lists_every_open_issue_of_this_folder_with_numbers(self):
        v = OG.view_text(self.db, T(), "app")
        for k in ("m", "pop", "my", "refs", "pay", "note", "mail"):
            self.assertIn("%s [" % h(self.i[k]), v)
        self.assertNotIn("다른 폴더 일", v)
        self.assertNotIn("끝난 일", v)
        self.assertIn("issue_organize(moves=", v)
        self.assertIn("하나씩 묻", v)                                                     # 하나씩 묻지 말라는 줄
        self.assertIn("issue-tracker organize --move", OG.view_text(self.db, T(), "app", tools="cli"))


class Apply(unittest.TestCase):
    def setUp(self):
        self.db, self.i = site_db()
        i = self.i
        self.moves = {h(i["pop"]): h(i["m"]), h(i["my"]): h(i["m"]), h(i["refs"]): h(i["pop"]), h(i["note"]): "main"}
        OG.register(self.db, T(), "app", self.moves)

    def test_after_the_answer_everything_moves_at_once_and_one_line_tells(self):
        i = self.i
        line = OG.apply(self.db, T(1), "app")
        self.assertEqual(pa_of(self.db, i["pop"]), i["m"]["n"])
        self.assertEqual(pa_of(self.db, i["my"]), i["m"]["n"])
        self.assertEqual(pa_of(self.db, i["refs"]), i["pop"]["n"])
        self.assertIsNone(pa_of(self.db, i["note"]))
        self.assertEqual(ic.level_of(self.db, self.db["issues"][str(i["refs"]["n"])]), 3)
        first = line.splitlines()[0]
        self.assertTrue(first.startswith("[이슈] 정리했습니다 · 옮김 4"), first)
        self.assertIn("「정리 되돌려」", first)
        self.assertLessEqual(len(first), 160)
        self.assertIsNone(plan_of(self.db))
        with self.assertRaises(ic.TrackerError):                                          # 안이 없으면 옮기지 않음
            OG.apply(self.db, T(2), "app")

    def test_corrections_drop_and_change_only_what_was_said(self):
        i = self.i
        OG.apply(self.db, T(1), "app", drop=[h(i["my"])], change={h(i["pay"]): h(i["m"])})
        self.assertIsNone(pa_of(self.db, i["my"]))                                        # 「#my 따로」 = 그대로
        self.assertEqual(pa_of(self.db, i["pay"]), i["m"]["n"])                           # 「#pay 는 #m 밑으로」
        self.assertEqual(pa_of(self.db, i["pop"]), i["m"]["n"])                           # 나머지는 보인 안 그대로

    def test_a_plan_is_refused_when_a_shown_place_changed_since(self):
        i = self.i
        ic.update_issue(self.db, i["pop"]["code"], T(0.5), move_to=i["mail"]["code"])
        snap = json.dumps(self.db["issues"], sort_keys=True)
        with self.assertRaises(ic.TrackerError) as cm:
            OG.apply(self.db, T(1), "app")
        self.assertIn(h(i["pop"]), str(cm.exception))
        self.assertEqual(json.dumps(self.db["issues"], sort_keys=True), snap)

    def test_an_old_plan_is_refused(self):
        with self.assertRaises(ic.TrackerError):
            OG.apply(self.db, T(24 * 8), "app")


class Undo(unittest.TestCase):
    def setUp(self):
        self.db, self.i = site_db()
        i = self.i
        held = mk(self.db, "업체 답 기다림", "vendor-wait", parent=i["pay"]["code"])
        ic.update_issue(self.db, held["code"], T(-30), status="보류")
        self.i["held"] = held
        self.keep = {k: json.dumps({kk: v.get(kk) for kk in ("pa", "dfrom", "det", "hold", "cw")}, sort_keys=True)
                     for k, v in self.db["issues"].items()}
        OG.register(self.db, T(), "app", {h(i["pop"]): h(i["m"]), h(i["held"]): "main", h(i["pay"]): h(i["mail"])})
        OG.apply(self.db, T(1), "app")

    def now_keys(self):
        return {k: json.dumps({kk: v.get(kk) for kk in ("pa", "dfrom", "det", "hold", "cw")}, sort_keys=True)
                for k, v in self.db["issues"].items()}

    def test_one_undo_puts_everything_back(self):
        self.assertNotEqual(self.now_keys(), self.keep)
        line = OG.undo(self.db, T(2), "app")
        self.assertTrue(line.splitlines()[0].startswith("[이슈] 정리를 되돌렸습니다"), line)
        self.assertEqual(self.now_keys(), self.keep)
        with self.assertRaises(ic.TrackerError):                                          # 두 번은 안 됨
            OG.undo(self.db, T(3), "app")

    def test_an_issue_moved_again_after_is_left_alone(self):
        i = self.i
        ic.update_issue(self.db, i["pop"]["code"], T(1.5), move_to=i["my"]["code"])
        line = OG.undo(self.db, T(2), "app")
        self.assertEqual(pa_of(self.db, i["pop"]), i["my"]["n"])                          # 그 뒤 옮긴 것은 그대로
        self.assertIsNone(pa_of(self.db, i["pay"]))                                       # 나머지는 제자리
        self.assertIn(h(i["pop"]), line)


class Nudge(unittest.TestCase):
    def db_with(self, mains):
        db = ic.empty_db()
        for k in range(mains):
            mk(db, "일 %d" % k, "work-item-%d" % k)
        return db

    def test_five_open_mains_ask_once_and_four_do_not(self):
        self.assertIsNone(OG.take_nudge(self.db_with(4), T(), "app"))
        db = self.db_with(5)
        text = OG.take_nudge(db, T(), "app")
        self.assertTrue(text and text.startswith(OG.NUDGE_HEAD), text)
        self.assertIn("issue_organize", text)
        self.assertIn("5개", text)
        self.assertIsNone(OG.take_nudge(db, T(1), "app"))                                 # 같은 폴더에 또 조르지 않음
        self.assertIsNone(OG.take_nudge(db, T(48), "app"))                                # 새 메인이 없으면 이틀 뒤에도

    def test_again_only_after_three_new_mains_and_a_day(self):
        db = self.db_with(5)
        OG.take_nudge(db, T(), "app")
        for k in range(3):
            mk(db, "새 일 %d" % k, "new-item-%d" % k, at=T(1))
        self.assertIsNone(OG.take_nudge(db, T(2), "app"))                                 # 하루 안
        self.assertTrue(OG.take_nudge(db, T(25), "app"))
        db2 = self.db_with(5)
        OG.take_nudge(db2, T(), "app")
        for k in range(2):
            mk(db2, "새 일 %d" % k, "new-item-%d" % k, at=T(1))
        self.assertIsNone(OG.take_nudge(db2, T(25), "app"))                               # 새 메인 둘은 안 됨

    def test_a_waiting_plan_or_a_dismissal_quiets_it(self):
        db = self.db_with(6)
        ms = sorted(db["issues"].values(), key=lambda x: x["n"])
        OG.register(db, T(), "app", {h(ms[1]): h(ms[0])})
        self.assertIsNone(OG.take_nudge(db, T(1), "app"))                                 # 안이 답을 기다리는 중
        OG.dismiss(db, T(2), "app")
        self.assertIsNone(plan_of(db))
        self.assertIsNone(OG.take_nudge(db, T(30), "app"))                                # 접은 뒤 새 메인 없음

    def test_sub_issues_and_other_folders_do_not_count(self):
        db = self.db_with(4)
        first = min(db["issues"].values(), key=lambda x: x["n"])
        mk(db, "서브 일", "sub-item", parent=first["code"])
        mk(db, "남의 일", "other-item", proj="other")
        self.assertIsNone(OG.take_nudge(db, T(), "app"))


class Sizes(unittest.TestCase):
    def test_rule_and_tool_texts_stay_under_the_claude_code_description_cap(self):
        """Claude Code 2.1.332 는 도구 설명 · 서버 안내를 4096자에서 자른다(설치본 글자: CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH ?? 4096)."""
        for tools in ("mcp", "cli"):
            for mode in ("tell", "ask"):
                self.assertLessEqual(len(ic.guide_text(mode, tools)), 4096)
        self.assertLessEqual(len(OG.TOOL["description"]), 4096)
        self.assertLessEqual(len(OG.point_text("mcp").encode("utf-8")), 800)
        for w in BANNED:
            for t in (OG.TOOL["description"], OG.point_text("mcp"), OG.point_text("cli"), ic.guide_text()):
                self.assertNotIn(w, t)

    def test_the_rule_tells_claude_to_build_the_whole_plan_without_asking_one_by_one(self):
        g = ic.guide_text()
        self.assertIn("issue_organize", g)
        self.assertIn("「좋아」 전에는 옮기지 않는다", g)
        self.assertIn("issue-tracker organize", ic.guide_text("tell", "cli"))


class _Store(DeskBase):
    """폴더 app 의 이 컴퓨터 기록에 메인 여섯을 둔다(훅 · 도구 서버 · 터미널 명령을 실제 꼴로 부른다)."""

    def setUp(self):
        super().setUp()
        self.app = os.path.join(self.tmp, "app")
        os.makedirs(self.app)
        st = ic.Store(self.data)
        with st.tx() as db:
            db["welcomed"] = db["auto_told"] = "2026-11-01T00:00:00+00:00"
            for k in range(6):
                mk(db, "앱 일 %d" % k, "app-work-%d" % k, at=T(-48))
            registry.save_connection(self.data, self.app, {"kind": "plugin_store", "cfg": {}, "how": "default", "at": 1.0})

    def env(self, folder, **kw):
        kw.setdefault("ISSUE_TRACKER_UPDATE_CHECK", "0")
        kw.setdefault("ISSUE_TRACKER_NOW", NOW)
        kw.setdefault("CLAUDE_CODE_ENTRYPOINT", "cli")
        return super().env(folder, **kw)

    def ctx(self, out):
        return (out.get("hookSpecificOutput") or {}).get("additionalContext") or ""

    def db(self):
        return json.loads(F.read(os.path.join(self.data, "issues.json")))

    def nums(self):
        return sorted(v["n"] for v in self.db()["issues"].values())

    def pre(self, args, **kw):
        out = self.hook("PreToolUse", self.app, {"tool_name": TOOL, "tool_input": args}, **kw)
        return (out.get("hookSpecificOutput") or {}).get("permissionDecision"), out


class HookFlow(_Store):
    def test_session_start_asks_once_for_a_plan(self):
        _, ctx = self.start(self.app, sid="S1")
        self.assertIn(OG.NUDGE_HEAD, ctx)
        self.assertIn("6개", ctx)
        _, ctx2 = self.start(self.app, sid="S2")
        self.assertNotIn(OG.NUDGE_HEAD, ctx2)                                             # 같은 폴더에 다시 조르지 않음

    def test_the_app_code_screen_gets_it_too_and_resumed_sessions_do_not(self):
        _, ctx = self.start(self.app, sid="R1", source="resume")
        self.assertNotIn(OG.NUDGE_HEAD, ctx)
        _, ctx = self.start(self.app, sid="D1", CLAUDE_CODE_ENTRYPOINT="claude-desktop")
        self.assertIn(OG.NUDGE_HEAD, ctx)

    def test_no_nudge_in_a_machine_run_or_with_the_rule_off(self):
        for kw in ({"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}, {"ISSUE_TRACKER_GUIDE": "off"}):
            _, ctx = self.start(self.app, sid="X", **kw)
            self.assertNotIn(OG.NUDGE_HEAD, ctx, kw)
        _, ctx = self.start(self.app, sid="S1")                                           # 아껴 둔 한 번은 사람 세션에
        self.assertIn(OG.NUDGE_HEAD, ctx)

    def test_an_organize_request_gets_the_pointed_line(self):
        o = self.hook("UserPromptSubmit", self.app, {"prompt": "이슈 정리해 줘"})
        self.assertIn(OG.POINT_HEAD, self.ctx(o))
        o = self.hook("UserPromptSubmit", self.app, {"prompt": "결제 화면 개선해줘"})
        self.assertNotIn(OG.POINT_HEAD, self.ctx(o))
        o = self.hook("UserPromptSubmit", self.app, {"prompt": "이슈 정리해 줘"}, CLAUDE_CODE_ENTRYPOINT="sdk-cli")
        self.assertNotIn(OG.POINT_HEAD, self.ctx(o))

    def test_moving_is_denied_until_a_person_speaks_after_the_plan(self):
        st = ic.Store(self.data)
        with st.tx() as db:
            OG.register(db, ic.parse_t(NOW), "app", {"#2": "#1"})
        dec, out = self.pre({"apply": True})
        self.assertEqual(dec, "deny", out)
        self.assertIn("답", out["hookSpecificOutput"]["permissionDecisionReason"])
        dec, _ = self.pre({})                                                            # 보기는 막지 않음
        self.assertNotEqual(dec, "deny")
        later = "2026-12-09T01:05:00+00:00"
        self.hook("UserPromptSubmit", self.app, {"prompt": "<task-notification>끝남</task-notification>"}, ISSUE_TRACKER_NOW=later)
        dec, _ = self.pre({"apply": True})
        self.assertEqual(dec, "deny")                                                     # 기계 글은 사람 답이 아님
        self.hook("UserPromptSubmit", self.app, {"prompt": "좋아"}, ISSUE_TRACKER_NOW=later)
        dec, out = self.pre({"apply": True}, ISSUE_TRACKER_AUTOALLOW="1")
        self.assertNotEqual(dec, "deny", out)


class Server(_Store):
    def test_the_tool_goes_view_plan_apply_undo(self):
        text, err = self.tool(self.app, "issue_organize", {})
        self.assertFalse(err, text)
        self.assertIn("#1 [메인]", text)
        text, err = self.tool(self.app, "issue_organize", {"moves": {"#2": "#1", "#3": "#1"}})
        self.assertFalse(err, text)
        self.assertTrue(text.startswith(OG.PLAN_HEAD), text)
        self.assertIsNone(self.db()["issues"]["2"].get("pa"))                            # 안만으로는 안 옮김
        text, err = self.tool(self.app, "issue_organize", {"apply": True})
        self.assertFalse(err, text)
        self.assertEqual((self.db()["issues"]["2"].get("pa"), self.db()["issues"]["3"].get("pa")), (1, 1))
        text, err = self.tool(self.app, "issue_organize", {"undo": True})
        self.assertFalse(err, text)
        self.assertEqual((self.db()["issues"]["2"].get("pa"), self.db()["issues"]["3"].get("pa")), (None, None))

    def test_a_machine_run_does_none_of_it(self):
        before = F.read(os.path.join(self.data, "issues.json"))
        for args in ({}, {"moves": {"#2": "#1"}}, {"apply": True}, {"undo": True}, {"dismiss": True}):
            text, err = self.tool(self.app, "issue_organize", args, CLAUDE_CODE_ENTRYPOINT="sdk-cli")
            self.assertTrue(err, args)
            self.assertEqual(text, OG.HEADLESS_TEXT, args)
        self.assertEqual(F.read(os.path.join(self.data, "issues.json")), before)

    def test_a_pm_folder_refuses(self):
        pm = os.path.join(self.tmp, "pm")
        F.pmcc_folder(pm, team=True)
        text, err = self.tool(pm, "issue_organize", {"moves": {"#2": "#1"}})
        self.assertTrue(err, text)
        self.assertIn("PMCC", text)

    def test_tool_list_has_it_and_every_description_fits_the_cap(self):
        p = subprocess.run([PY, SERVER], input=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n",
                           capture_output=True, text=True, encoding="utf-8", cwd=self.app, env=self.env(self.app), timeout=30)
        tools = json.loads(p.stdout.splitlines()[0])["result"]["tools"]
        self.assertIn("issue_organize", [t["name"] for t in tools])
        for t in tools:
            self.assertLessEqual(len(t["description"]), 4096, t["name"])
        self.assertIn("issue_organize", ic.TOOL_NAMES)
        self.assertIn("issue_organize", ic.WRITE_TOOLS)

    def test_listing_carries_the_nudge_once_for_screens_without_hooks(self):
        text, _ = self.tool(self.app, "issue_list", {})
        self.assertIn(OG.NUDGE_HEAD, text)
        text, _ = self.tool(self.app, "issue_list", {})
        self.assertNotIn(OG.NUDGE_HEAD, text)
        text, _ = self.tool(self.app, "issue_list", {}, CLAUDE_CODE_ENTRYPOINT="sdk-cli")
        self.assertNotIn(OG.NUDGE_HEAD, text)


class Cli(_Store):
    def cli(self, args, **kw):
        env = self.env(self.app, **kw)
        return subprocess.run([PY, CLI, "organize"] + args, capture_output=True, text=True, encoding="utf-8", env=env,
                              cwd=self.app, timeout=30)

    def test_terminal_organize_by_a_person(self):
        p = self.cli([], CLAUDE_CODE_ENTRYPOINT="")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("#1 [메인]", p.stdout)
        p = self.cli(["--move", "#2=#1"], CLAUDE_CODE_ENTRYPOINT="")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn(OG.PLAN_HEAD, p.stdout)
        p = self.cli(["--apply"], CLAUDE_CODE_ENTRYPOINT="")                             # 사람이 친 명령 = 그 자체가 답
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.db()["issues"]["2"].get("pa"), 1)
        p = self.cli(["--undo"], CLAUDE_CODE_ENTRYPOINT="")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIsNone(self.db()["issues"]["2"].get("pa"))

    def test_claude_through_bash_moves_only_after_a_person_speaks(self):
        self.assertEqual(self.cli(["--move", "#2=#1"]).returncode, 0)
        p = self.cli(["--apply"])
        self.assertEqual(p.returncode, 2, p.stdout)
        self.assertIsNone(self.db()["issues"]["2"].get("pa"))
        self.hook("UserPromptSubmit", self.app, {"prompt": "좋아"}, ISSUE_TRACKER_NOW="2026-12-09T01:05:00+00:00")
        p = self.cli(["--apply"], ISSUE_TRACKER_NOW="2026-12-09T01:06:00+00:00")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.db()["issues"]["2"].get("pa"), 1)

    def test_a_machine_run_exits_2(self):
        before = F.read(os.path.join(self.data, "issues.json"))
        for args in ([], ["--move", "#2=#1"], ["--apply"], ["--undo"]):
            p = self.cli(args, CLAUDE_CODE_ENTRYPOINT="sdk-cli")
            self.assertEqual((p.returncode, p.stderr.strip()), (2, OG.HEADLESS_TEXT), args)
        self.assertEqual(F.read(os.path.join(self.data, "issues.json")), before)


class Mindshare(DeskBase):
    def setUp(self):
        super().setUp()
        self.ms = os.path.join(self.tmp, "office")
        self.ledger = F.mindshare_db(os.path.join(self.tmp, "home", ".mindshare", "book.sqlite"))
        make_ms_folder(self.ms, self.ledger)
        st = ic.Store(self.data)
        with st.tx() as db:
            db["welcomed"] = "2026-11-01T00:00:00+00:00"

    def env(self, folder, **kw):
        kw.setdefault("ISSUE_TRACKER_UPDATE_CHECK", "0")
        kw.setdefault("ISSUE_TRACKER_NOW", NOW)
        kw.setdefault("CLAUDE_CODE_ENTRYPOINT", "cli")
        return super().env(folder, **kw)

    def ctx(self, out):
        return (out.get("hookSpecificOutput") or {}).get("additionalContext") or ""

    def more_mains(self, k=3):
        c = sqlite3.connect(self.ledger)
        for j in range(k):
            c.execute("INSERT INTO issues VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      ("Z%d" % j, None, "새 큰 일 %d" % j, "필수", "진행", "2026-12-01T00:00:00+00:00",
                       "2026-12-01T00:00:00+00:00", None, None, None, None, None, "uz%d" % j))
        c.commit()
        c.close()

    def digest(self):
        return hashlib.sha256(F.read(self.ledger, "rb")).hexdigest()

    def test_an_organize_request_gets_the_mindshare_way(self):
        self.start(self.ms)
        before = self.digest()
        o = self.hook("UserPromptSubmit", self.ms, {"prompt": "이슈들 좀 정리해줘"})
        ctx = self.ctx(o)
        self.assertIn("move <번호> --under", ctx)
        self.assertIn(FAKE_PY, ctx)                                                       # 그 폴더 명령 앞부분
        self.assertIn("split", ctx)
        self.assertIn("「좋아」", ctx)
        self.assertNotIn("issue_organize(", ctx)
        self.assertLessEqual(len(ctx.encode("utf-8")), 1400, len(ctx.encode("utf-8")))
        self.assertEqual(self.digest(), before)                                          # 장부는 그대로

    def test_this_tracker_tool_is_refused_with_the_mindshare_way(self):
        self.start(self.ms)
        out = self.hook("PreToolUse", self.ms, {"tool_name": TOOL, "tool_input": {"moves": {"AB": "AC"}}})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("move <번호> --under", out["hookSpecificOutput"]["permissionDecisionReason"])
        text, err = self.tool(self.ms, "issue_organize", {})
        self.assertTrue(err, text)
        self.assertIn("move <번호> --under", text)

    def test_many_open_mains_ask_once_and_the_ledger_stays(self):
        _, ctx = self.start(self.ms, sid="M0")
        self.assertNotIn("정리 제안", ctx)                                                 # 열린 메인 셋(AB · AC · AD)
        self.more_mains(3)
        before = self.digest()
        _, ctx = self.start(self.ms, sid="M1")
        self.assertIn("정리 제안", ctx)
        self.assertIn("6개", ctx)
        self.assertIn("move <번호> --under", ctx)
        _, ctx = self.start(self.ms, sid="M2")
        self.assertNotIn("정리 제안", ctx)
        self.assertEqual(self.digest(), before)


class ProposeTree(unittest.TestCase):
    def setUp(self):
        self.tmp = F.tmpdir("it-org-prop-", self)
        self.data = os.path.join(self.tmp, "data")
        self.root = os.path.join(self.tmp, "shop")
        self.env = {"PATH": os.environ.get("PATH", ""), **F.home_env(self.tmp), "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "cfg"),
                    "CLAUDE_CODE_ENTRYPOINT": "cli"}
        day = (dt.date.today() - dt.timedelta(days=2)).isoformat() + "T10:00:00+09:00"
        os.makedirs(self.root)
        F.git(self.root, "init", "-q", "-b", "main")
        F.write(os.path.join(self.root, "a.txt"), "1\n")
        F.git(self.root, "add", "-A")
        F.git(self.root, "commit", "-q", "-m", "feat(checkout): 주문 확인 첫 판", env_date=day)
        F.write(os.path.join(self.root, "a.txt"), "2\n")
        F.git(self.root, "commit", "-q", "-am", "fix(checkout): 금액 표시", env_date=day)
        F.git(self.root, "checkout", "-q", "-b", "feat/checkout-coupon")
        F.write(os.path.join(self.root, "b.txt"), "1\n")
        F.git(self.root, "add", "-A")
        F.git(self.root, "commit", "-q", "-m", "쿠폰 칸", env_date=day)
        F.git(self.root, "checkout", "-q", "main")

    def test_a_branch_named_after_a_commit_group_sits_under_it(self):
        r = onboard.discover(self.root, self.env)
        self.assertEqual(r["mode"], "propose")
        cands = r["proposal"]["candidates"]
        group = next(i for i, c in enumerate(cands) if c.get("src") == "group")
        branch = next(i for i, c in enumerate(cands) if c.get("src") == "branch")
        self.assertEqual(cands[branch].get("under"), group)
        self.assertLess(group, branch)                                                    # 부모가 먼저(번호 순서 = 만드는 순서)
        card = onboard.card_text(r)
        self.assertIn("%d번 밑" % (group + 1), card)
        q = onboard.desk_question("propose", cands)
        self.assertIn("%d번 밑" % (group + 1), q)

    def test_yes_makes_the_shown_shape_and_does_not_ask_right_after(self):
        s = onboard.session_start(self.data, self.root, self.env, "S1", now=1.0)
        self.assertTrue(s["system"])
        st = ic.Store(self.data)
        made = []

        def creator(_d, pj, items, _now):
            made.extend(ic.make_mains(st, items, AT, pj))
            return made
        onboard.user_prompt(self.data, self.root, self.env, "S1", "예", now=2.0, creator=creator)
        db = st.load()
        by_title = {it["title"]: it for it in db["issues"].values()}
        group = next(it for t, it in by_title.items() if t.startswith("checkout"))
        branch = next(it for t, it in by_title.items() if "feat/checkout-coupon" in t)
        self.assertEqual(branch["pa"], group["n"])
        self.assertIsNone(group["pa"])
        self.assertTrue((db.get("org") or {}).get("shop", {}).get("nudge"))              # 만든 그대로를 기준으로(바로 또 제안 안 함)


if __name__ == "__main__":
    unittest.main()
