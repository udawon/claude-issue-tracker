"""끝난 것 같은 열린 이슈를 묶어 한 번에 묻기 · 날짜를 적은 보류는 그날 알리기(0.12.0 · 2026-12-14 사용자 결정 「가」).

무슨 일이 있었나(2026-12-14 조사): 이 추적기에는 일이 끝났음을 스스로 알아채는 기능이 없었다. 이슈를 닫는 길은 issue_update 하나이고,
규칙 3번이 「사용자가 끝났다고 분명히 말한 이슈만 상태를 바꾼다」라서 Claude 가 일을 마쳐도 닫지 않는다. 사용자가 다음 일로 넘어가면
아무도 닫지 않아, 끝난 일이 열린 채 쌓였다. 「12/11 에 볼 것」처럼 날짜를 정한 일도 그날 알려 주는 길이 없었다.
결정 「가」: 이슈 정리 때와 하루 첫 대화 때 Claude 가 끝난 것 같은 열린 이슈를 골라 「이 N건 닫을까요?」를 한 번에 묻고, 사용자 한 번
답으로 닫는다. 날짜를 정한 일은 그날 알린다. 자동으로 닫지는 않는다(사용자가 답한 것만 닫음).

지킬 것:
  Signals     닫기 후보 세 가지: 아래 일이 모두 끝남(하나는 끝남) · Claude 가 「일을 마치고 확인을 기다림」 표시(그 뒤 손대면 풀림) ·
              15일 넘게 손대지 않은 진행 이슈. 열린 아래 일 · 기다리는 보류(앞 날짜 · 열린 부모) · 다른 폴더 · 끝난 이슈는 아님
  Keep        「아직 안 끝났어」로 적은 이슈는 다시 손대기 전에는 안 물음 · 틀린 번호는 통째로 거절(아무것도 안 적음)
  Due         날짜를 적은 보류는 그날부터 이레까지, 그 날 뒤로 손대지 않았으면 「오늘 볼 일」 · 앞 날짜 · 그날 뒤 손댄 일은 아님
  Daily       한 폴더에 하루 한 번(같은 날 두 번째 대화에는 안 물음 · 다음 날 다시) · 물을 것이 없으면 기록을 쓰지 않음 ·
              끄는 값이면 닫기 물음만 빠지고 오늘 볼 일은 그대로
  AskText     사람에게 보일 글: 번호 · 제목 · 까닭 한 줄 · 답 고르기 · 일곱 건까지(넘으면 「외 N건」) · 줄표 · 내부 낱말 없음 ·
              Claude 에게 주는 글에 번호와 이슈 이름의 짝 · 답하기 전에는 닫지 않는다는 말
  Ready       issue_update(ready=true): 닫지 않고 표시만 · 끝난 이슈에는 안 붙음 · 닫으면 지워짐 · 터미널 --ready
  HookFlow    실제 훅: 새로 연 사람 세션에서 하루 한 번 · 이어 연 세션 · 자동 작업 · 규칙 끔 · 담당 세션 · 정리 제안이 뜬 세션 · 연결 카드가
              뜬 세션은 안 물음(정리 제안 · 카드에 양보하면 그날 몫을 쓰지 않음) · 앱 Code 화면도 같음
  Folders     Mindshare 폴더 · 다른 곳에 연결한 폴더 · PM 폴더에서는 안 물음
  Server      도구: issue_organize(closing=true) 로 지금 후보를 묻는 글 · keep · issue_update(ready) · 정리가 끝나면 후보 물음을 이어 붙임 ·
              자동 작업은 거절 · 도구 설명 4096자 안
  Cli         터미널: organize --closing · organize --keep · set --ready
  Docs        판 0.12.0 이상 · 0.12.0 절의 바뀐 점 세 줄(120자 안 · 줄표 없음) · README 에 끄는 값과 절
지어낸 폴더 · 제목 · 문장만 쓴다.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import unittest

import support as F  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "lib", "connect"))
import issues_core as ic  # noqa: E402
import registry  # noqa: E402
try:
    import close_ask as CA  # noqa: E402
except ImportError:          # 이 부분이 없는 판에서도 시험이 하나씩 빨개지게(통째로 한 줄 오류가 아니라)
    CA = None
try:
    import organize as OG  # noqa: E402
except ImportError:
    OG = None
from chk_desktop import DeskBase  # noqa: E402  훅 · 도구 서버를 실제 꼴로 부르는 도우미(시험 없음)
from chk_ms_turn import make_ms_folder  # noqa: E402

PY = sys.executable
CLI = os.path.join(PLUGIN, "bin", "issue-tracker")
NOW = "2026-12-14T03:00:00+00:00"
AT = ic.parse_t(NOW)
NEXT_DAY = "2026-12-15T03:00:00+00:00"
LATER_TODAY = "2026-12-14T05:00:00+00:00"
BANNED = ("—", "엑스트라", "나무", "잊힌", "살아 있", "원" "님", "PM" "CC", "CAND", "정산", "장치", "갈래", "일감")   # 호칭 · 체계 이름은
#   나눠 적는다(이 줄 자신이 그 낱말을 담지 않게 · chk_entry 의 mkdtemp 와 같은 꼴)


def T(days=0, hours=0):
    return AT + dt.timedelta(days=days, hours=hours)


def need():
    if CA is None:
        raise AssertionError("lib/close_ask.py 가 없습니다(닫기 후보 묻기)")


def mk(db, title, name, parent=None, proj="app", at=None, **kw):
    it, _ = ic.new_issue(db, title, at or T(-2), parent=parent, proj=proj, name=name, by="user", **kw)
    return it


def whys(db, at=None, proj="app"):
    need()
    return {c["it"]["n"]: c["why"] for c in CA.candidates(db, at or AT, proj)}


def user_part(text):
    """Claude 에게 주는 글 가운데 사람에게 그대로 붙일 부분([붙일 글] 다음)."""
    mark = "\n" + CA.PASTE + "\n"
    return text.rsplit(mark, 1)[1] if mark in text else ""


class Signals(unittest.TestCase):
    def test_a_parent_whose_children_are_all_finished_is_a_candidate(self):
        db = ic.empty_db()
        m = mk(db, "사이트 개선", "site-polish")
        a = mk(db, "팝업 고치기", "popup-fix", parent=m["code"])
        b = mk(db, "버튼 문구", "button-copy", parent=m["code"])
        ic.update_issue(db, a["code"], T(-1), status="끝남")
        self.assertNotIn(m["n"], whys(db))                                                # 아직 열린 아래 일이 있음
        ic.update_issue(db, b["code"], T(-1), status="취소")
        self.assertEqual(whys(db).get(m["n"]), CA.WHY_KIDS)

    def test_all_children_cancelled_is_not_finished(self):
        db = ic.empty_db()
        m = mk(db, "사이트 개선", "site-polish")
        a = mk(db, "팝업 고치기", "popup-fix", parent=m["code"])
        ic.update_issue(db, a["code"], T(-1), status="취소")
        self.assertNotIn(m["n"], whys(db))

    def test_an_open_grandchild_keeps_the_parent_off_the_list(self):
        db = ic.empty_db()
        m = mk(db, "사이트 개선", "site-polish")
        s = mk(db, "팝업 고치기", "popup-fix", parent=m["code"])
        mk(db, "레퍼런스 모으기", "popup-refs", parent=s["code"])
        db["issues"][str(s["n"])]["st"] = ic.ST_DONE                                    # 서브만 끝나고 그 아래 일은 열린 꼴(따로 다시 연 경우)
        db["issues"][str(s["n"])]["end"] = ic.iso(T(-1))
        self.assertNotIn(m["n"], whys(db))
        self.assertNotIn(s["n"], whys(db))                                                # 끝난 이슈는 후보가 아님

    def test_claude_marks_its_finished_work_and_further_work_clears_it(self):
        db = ic.empty_db()
        it = mk(db, "배포 확인", "deploy-check")
        ic.update_issue(db, it["code"], T(-1), ready=True)
        self.assertEqual(whys(db).get(it["n"]), CA.WHY_READY)
        self.assertEqual(db["issues"][str(it["n"])]["st"], ic.ST_RUN)                     # 표시만 · 닫지 않음
        ic.update_issue(db, it["code"], T(-1, 2), title="배포 확인하기")                    # 그 뒤 다시 다룸
        self.assertNotIn(it["n"], whys(db))

    def test_fifteen_untouched_days_and_not_fourteen(self):
        db = ic.empty_db()
        old = mk(db, "문서 다듬기", "doc-polish", at=T(-16))
        mid = mk(db, "표 정리", "table-tidy", at=T(-14))
        got = whys(db)
        self.assertEqual(got.get(old["n"]), CA.WHY_STALE)
        self.assertNotIn(mid["n"], got)

    def test_waiting_holds_other_folders_and_finished_issues_are_not_candidates(self):
        db = ic.empty_db()
        w = mk(db, "업체 답 기다림", "vendor-reply", at=T(-30), until="2026-12-20")       # 앞 날짜까지 보류
        p = mk(db, "큰 일", "big-work", at=T(-1))
        later = mk(db, "나중 일", "later-work", parent=p["code"], at=T(-30), later=True)   # 열린 부모를 기다림
        other = mk(db, "남의 일", "other-work", proj="other", at=T(-30))
        done = mk(db, "끝난 일", "done-work", at=T(-30))
        ic.update_issue(db, done["code"], T(-20), status="끝남")
        got = whys(db)
        for it in (w, later, other, done):
            self.assertNotIn(it["n"], got, it["title"])
        self.assertNotIn(p["n"], got)                                                     # 열린 아래 일이 있는 부모

    def test_a_plain_later_hold_is_not_a_stale_candidate(self):
        db = ic.empty_db()
        it = mk(db, "언젠가 할 일", "someday-work", at=T(-30), later=True)
        self.assertNotIn(it["n"], whys(db))

    def test_order_marked_then_children_then_oldest(self):
        db = ic.empty_db()
        old = mk(db, "문서 다듬기", "doc-polish", at=T(-40))
        older = mk(db, "표 정리", "table-tidy", at=T(-50))
        m = mk(db, "사이트 개선", "site-polish")
        a = mk(db, "팝업 고치기", "popup-fix", parent=m["code"])
        ic.update_issue(db, a["code"], T(-1), status="끝남")
        r = mk(db, "배포 확인", "deploy-check")
        ic.update_issue(db, r["code"], T(-1), ready=True)
        need()
        self.assertEqual([c["it"]["n"] for c in CA.candidates(db, AT, "app")], [r["n"], m["n"], older["n"], old["n"]])


class Keep(unittest.TestCase):
    def setUp(self):
        need()
        self.db = ic.empty_db()
        self.it = mk(self.db, "문서 다듬기", "doc-polish", at=T(-20))

    def test_kept_is_quiet_for_a_week_then_asked_again(self):
        text = CA.keep(self.db, AT, "app", ["#%d" % self.it["n"]])
        self.assertIn("#%d" % self.it["n"], text)
        self.assertNotIn(self.it["n"], whys(self.db))
        self.assertNotIn(self.it["n"], whys(self.db, T(CA.KEEP_DAYS - 1)))                # 일주일 안은 안 물음
        self.assertEqual(whys(self.db, T(CA.KEEP_DAYS)).get(self.it["n"]), CA.WHY_STALE)  # 일주일이 지나면 다시 물음

    def test_changing_the_issue_itself_releases_it_early(self):
        CA.keep(self.db, AT, "app", ["#%d" % self.it["n"]])
        ic.update_issue(self.db, self.it["code"], T(1), title="문서 다듬기 2")             # 그 이슈 자신을 다룸 → 풀림
        self.assertNotIn(self.it["n"], whys(self.db, T(2)))                               # 방금 다뤄 오래되지도 않음
        self.assertEqual(whys(self.db, T(20)).get(self.it["n"]), CA.WHY_STALE)            # 다시 오래되면 다시 물음

    def test_a_bad_number_refuses_the_whole_list(self):
        other = mk(self.db, "남의 일", "other-work", proj="other", at=T(-20))
        before = json.dumps(self.db, sort_keys=True)
        for refs in (["#%d" % self.it["n"], "#99"], ["#%d" % other["n"]], []):
            with self.assertRaises(ic.TrackerError):
                CA.keep(self.db, AT, "app", refs)
        self.assertEqual(json.dumps(self.db, sort_keys=True), before)


class Due(unittest.TestCase):
    def setUp(self):
        need()

    def test_a_hold_date_reached_and_untouched_is_due_for_a_week(self):
        db = ic.empty_db()
        today = mk(db, "후보 수 확인", "count-check", at=T(-5), until="2026-12-14")
        late = mk(db, "결과 보고", "result-report", at=T(-5), until="2026-12-12")
        gone = mk(db, "오래된 확인", "old-check", at=T(-20), until="2026-12-05")
        ahead = mk(db, "다음 주 확인", "next-check", at=T(-1), until="2026-12-20")
        got = {d["it"]["n"]: d["late"] for d in CA.due_items(db, AT, "app")}
        self.assertEqual(got, {today["n"]: 0, late["n"]: 2})
        self.assertNotIn(gone["n"], got)                                                  # 이레가 지나면 잊힘 알림 몫
        self.assertNotIn(ahead["n"], got)

    def test_touched_on_or_after_the_date_is_not_due(self):
        db = ic.empty_db()
        it = mk(db, "후보 수 확인", "count-check", at=T(-5), until="2026-12-12")
        ic.update_issue(db, it["code"], T(-1), title="후보 수 확인하기")                    # 12/13 에 다룸
        self.assertEqual(CA.due_items(db, AT, "app"), [])

    def test_a_due_issue_that_is_also_finished_is_asked_as_a_candidate_only(self):
        db = ic.empty_db()
        m = mk(db, "후보 수 확인", "count-check", at=T(-5), until="2026-12-14")
        k = mk(db, "수 세기", "count-step", parent=m["code"], at=T(-5))
        db["issues"][str(k["n"])].update(st=ic.ST_DONE, end=ic.iso(T(-4)))
        self.assertEqual(whys(db).get(m["n"]), CA.WHY_KIDS)
        self.assertEqual(CA.due_items(db, AT, "app"), [])


class Daily(unittest.TestCase):
    def setUp(self):
        need()
        self.db = ic.empty_db()
        self.a = mk(self.db, "문서 다듬기", "doc-polish", at=T(-20))

    def test_once_a_day_per_folder(self):
        text = CA.take_daily(self.db, AT, "app", env={})
        self.assertTrue(text and text.startswith(CA.HEAD), text)
        self.assertIsNone(CA.take_daily(self.db, T(0, 2), "app", env={}))                 # 같은 날 두 번째
        self.assertTrue(CA.take_daily(self.db, T(1), "app", env={}))                      # 다음 날 다시(답이 없었으면)
        mk(self.db, "다른 폴더 오래된 일", "far-work", proj="other", at=T(-20))
        self.assertTrue(CA.take_daily(self.db, T(1), "other", env={}))                    # 다른 폴더는 따로

    def test_the_day_slot_holds_even_for_things_not_asked_yet(self):
        """결함 넣기 M3(하루 한 번 뺌)이 살아남았던 자리: 그날 물은 이슈 목록만으로는 「하루 한 번」이 안 지켜진다 — 오늘 볼 일은 물은 목록에
        안 들고, 낮에 새로 생긴 후보도 목록에 없다. 둘 다 그날 두 번째 대화에서는 안 뜨고 다음 날 뜬다."""
        db = ic.empty_db()
        due = mk(db, "후보 수 확인", "count-check", at=T(-5), until="2026-12-14")
        self.assertTrue(CA.take_daily(db, AT, "app", env={}))
        self.assertIsNone(CA.take_daily(db, T(0, 2), "app", env={}))                      # 오늘 볼 일을 같은 날 또 알리지 않음
        ic.update_issue(db, due["code"], T(0, 3), status="끝남")
        mk(db, "낮에 오래된 일", "noon-work", at=T(-20))                                   # 그날 낮에 새로 후보가 됨
        self.assertFalse(CA.daily_due(db, T(0, 4), "app", env={}))
        self.assertIsNone(CA.take_daily(db, T(0, 4), "app", env={}))
        self.assertTrue(CA.take_daily(db, T(1), "app", env={}))

    def test_nothing_to_ask_writes_nothing(self):
        db = ic.empty_db()
        mk(db, "새 일", "fresh-work", at=T(-1))
        before = json.dumps(db, sort_keys=True)
        self.assertFalse(CA.daily_due(db, AT, "app", env={}))
        self.assertIsNone(CA.take_daily(db, AT, "app", env={}))
        self.assertEqual(json.dumps(db, sort_keys=True), before)

    def test_the_read_only_check_agrees_with_take(self):
        self.assertTrue(CA.daily_due(self.db, AT, "app", env={}))
        CA.take_daily(self.db, AT, "app", env={})
        self.assertFalse(CA.daily_due(self.db, T(0, 2), "app", env={}))

    def test_the_off_switch_drops_the_question_but_keeps_today_items(self):
        off = {CA.OFF_ENV: "0"}
        self.assertFalse(CA.daily_due(self.db, AT, "app", env=off))
        self.assertIsNone(CA.take_daily(self.db, AT, "app", env=off))
        mk(self.db, "후보 수 확인", "count-check", at=T(-5), until="2026-12-14")
        text = CA.take_daily(self.db, AT, "app", env=off)
        self.assertTrue(text, text)
        self.assertIn("후보 수 확인", user_part(text))
        self.assertNotIn("닫을까요", text)
        self.assertNotIn("문서 다듬기", user_part(text))

    def test_kept_issues_do_not_trigger_the_daily_question(self):
        CA.keep(self.db, AT, "app", [self.a["code"]])
        self.assertIsNone(CA.take_daily(self.db, AT, "app", env={}))


class AskText(unittest.TestCase):
    def setUp(self):
        need()

    def build(self, k):
        db = ic.empty_db()
        its = [mk(db, "오래된 일 %d" % j, "old-work-%d" % j, at=T(-20 - j)) for j in range(k)]
        return db, its, CA.take_daily(db, AT, "app", env={})

    def test_numbered_titles_reasons_and_choices(self):
        db, its, text = self.build(3)
        shown = user_part(text)
        self.assertIn("닫을까요", shown)
        self.assertIn("3건", shown)
        for k in (1, 2, 3):
            self.assertRegex(shown, r"(?m)^%d\. " % k)
        self.assertIn("일째 손대지 않음", shown)
        for w in ("「전부 닫아」", "「아직 안 끝났어」", "「나중에」"):
            self.assertIn(w, shown)
        head = text.rsplit("\n" + CA.PASTE + "\n", 1)[0]
        self.assertEqual(text.count(CA.PASTE), 1)                                       # 머리표는 한 번만(그 줄을 기준으로 가른다)
        for it in its:
            self.assertIn(it["code"], head)                                               # 번호 → 이슈 이름의 짝은 Claude 에게만
            self.assertNotIn(it["code"], shown)
        self.assertIn("답한 뒤에만", head)
        self.assertIn("issue_update", head)
        self.assertIn("keep", head)

    def test_no_dash_or_inside_words(self):
        db, _, text = self.build(2)
        for w in BANNED:
            self.assertNotIn(w, text, w)

    def test_at_most_seven_and_the_rest_wait(self):
        db, its, text = self.build(9)
        shown = user_part(text)
        self.assertRegex(shown, r"(?m)^7\. ")
        self.assertNotRegex(shown, r"(?m)^8\. ")
        self.assertIn("외 2건", shown)
        self.assertLessEqual(len(text), 2600, len(text))

    def test_one_candidate_does_not_offer_all_or_numbers(self):
        _, _, text = self.build(1)
        shown = user_part(text)
        self.assertNotIn("전부", shown)
        self.assertIn("「닫아」", shown)

    def test_cli_words(self):
        db = ic.empty_db()
        mk(db, "오래된 일", "old-work", at=T(-20))
        text = CA.take_daily(db, AT, "app", tools="cli", env={})
        self.assertIn("issue-tracker set", text)
        self.assertIn("issue-tracker organize --keep", text)
        self.assertNotIn("issue_update(", text)


class Ready(unittest.TestCase):
    def test_ready_marks_without_closing_and_closing_clears_it(self):
        db = ic.empty_db()
        it = mk(db, "배포 확인", "deploy-check")
        _, ch = ic.update_issue(db, it["code"], T(-1), ready=True)
        rec = db["issues"][str(it["n"])]
        self.assertTrue(rec.get("rdy"))
        self.assertEqual(rec["st"], ic.ST_RUN)
        self.assertTrue(any("확인" in c for c in ch), ch)
        ic.update_issue(db, it["code"], T(), status="끝남")
        self.assertNotIn("rdy", db["issues"][str(it["n"])])

    def test_a_finished_issue_is_not_marked(self):
        db = ic.empty_db()
        it = mk(db, "배포 확인", "deploy-check")
        ic.update_issue(db, it["code"], T(-1), status="끝남")
        ic.update_issue(db, it["code"], T(), ready=True)
        self.assertNotIn("rdy", db["issues"][str(it["n"])])

    def test_the_rule_and_the_tool_tell_claude_about_ready_and_dates(self):
        for mode in ("tell", "ask"):
            g = ic.guide_text(mode, "mcp")
            self.assertIn("ready=true", g)
            self.assertIn("until", g)
            self.assertLessEqual(len(g), 4096)
        self.assertIn("--ready", ic.guide_text("tell", "cli"))


class _Folder(DeskBase):
    """폴더 app 의 이 컴퓨터 기록에 15일 넘은 이슈 하나 · 다른 일 둘(정리 제안 문턱 5개 아래)."""

    def setUp(self):
        super().setUp()
        self.app = os.path.join(self.tmp, "app")
        os.makedirs(self.app)
        st = ic.Store(self.data)
        with st.tx() as db:
            db["welcomed"] = db["auto_told"] = "2026-11-01T00:00:00+00:00"
            self.old = mk(db, "문서 다듬기", "doc-polish", at=T(-20))
            mk(db, "새 일 하나", "fresh-one", at=T(-1))
            mk(db, "새 일 둘", "fresh-two", at=T(-1))
            registry.save_connection(self.data, self.app, {"kind": "plugin_store", "cfg": {}, "how": "default", "at": 1.0})

    def env(self, folder, **kw):
        kw.setdefault("ISSUE_TRACKER_UPDATE_CHECK", "0")
        kw.setdefault("ISSUE_TRACKER_NOW", NOW)
        kw.setdefault("CLAUDE_CODE_ENTRYPOINT", "cli")
        return super().env(folder, **kw)

    def db(self):
        return json.loads(F.read(os.path.join(self.data, "issues.json")))

    def raw(self):
        return F.read(os.path.join(self.data, "issues.json"))


class HookFlow(_Folder):
    def setUp(self):
        need()
        super().setUp()

    def test_a_fresh_person_session_asks_once_a_day(self):
        _, ctx = self.start(self.app, sid="S1")
        self.assertIn(CA.HEAD, ctx)
        self.assertIn("문서 다듬기", ctx)
        _, ctx = self.start(self.app, sid="S2", ISSUE_TRACKER_NOW=LATER_TODAY)
        self.assertNotIn(CA.HEAD, ctx)
        _, ctx = self.start(self.app, sid="S3", ISSUE_TRACKER_NOW=NEXT_DAY)
        self.assertIn(CA.HEAD, ctx)

    def test_the_app_code_screen_asks_too(self):
        _, ctx = self.start(self.app, sid="D1", CLAUDE_CODE_ENTRYPOINT="claude-desktop")
        self.assertIn(CA.HEAD, ctx)

    def test_sessions_that_do_not_ask_and_do_not_spend_the_day(self):
        before = self.raw()
        for kw in ({"source": "resume"}, {"source": "compact"}, {"source": "clear"}):
            _, ctx = self.start(self.app, sid="R", **kw)
            self.assertNotIn(CA.HEAD, ctx, kw)
        for env in ({"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}, {"CLAUDE_CODE_ENTRYPOINT": "local-agent"},
                    {"ISSUE_TRACKER_GUIDE": "off"}, {CA.OFF_ENV: "0"}):
            _, ctx = self.start(self.app, sid="X", **env)
            self.assertNotIn(CA.HEAD, ctx, env)
        o = self.hook("SessionStart", self.app, {"source": "startup", "agent_type": "helper"}, sid="A")
        self.assertNotIn(CA.HEAD, json.dumps(o, ensure_ascii=False))
        self.assertEqual(self.raw(), before)                                              # 그날 몫을 쓰지 않음
        _, ctx = self.start(self.app, sid="S1")
        self.assertIn(CA.HEAD, ctx)

    def test_an_organize_nudge_session_yields_and_keeps_the_day(self):
        with ic.Store(self.data).tx() as db:
            for k in range(3):
                mk(db, "더 큰 일 %d" % k, "more-work-%d" % k, at=T(-1))
        _, ctx = self.start(self.app, sid="S1")
        self.assertIn(OG.NUDGE_HEAD, ctx)
        self.assertNotIn(CA.HEAD, ctx)                                                    # 한 세션에 묻는 것은 하나
        _, ctx = self.start(self.app, sid="S2", ISSUE_TRACKER_NOW=LATER_TODAY)
        self.assertIn(CA.HEAD, ctx)

    def test_nothing_to_ask_leaves_the_file_alone(self):
        with ic.Store(self.data).tx() as db:
            ic.update_issue(db, self.old["code"], AT, status="끝남")
        before = self.raw()
        _, ctx = self.start(self.app, sid="S1")
        self.assertNotIn(CA.HEAD, ctx)
        self.assertEqual(self.raw(), before)

    def test_a_due_hold_is_told_on_its_day(self):
        with ic.Store(self.data).tx() as db:
            ic.update_issue(db, self.old["code"], AT, status="끝남")
            mk(db, "후보 수 확인", "count-check", at=T(-5), until="2026-12-14")
        _, ctx = self.start(self.app, sid="S1")
        self.assertIn("오늘 볼 일", ctx)
        self.assertIn("후보 수 확인", ctx)
        self.assertNotIn("닫을까요", ctx)


class Folders(DeskBase):
    def setUp(self):
        need()
        super().setUp()
        with ic.Store(self.data).tx() as db:
            db["welcomed"] = db["auto_told"] = "2026-11-01T00:00:00+00:00"
            for proj in ("office", "todo-app", "pm"):
                mk(db, "오래된 일", "old-work", proj=proj, at=T(-20))

    def env(self, folder, **kw):
        kw.setdefault("ISSUE_TRACKER_UPDATE_CHECK", "0")
        kw.setdefault("ISSUE_TRACKER_NOW", NOW)
        kw.setdefault("CLAUDE_CODE_ENTRYPOINT", "cli")
        return super().env(folder, **kw)

    def test_mindshare_connected_and_pm_folders_are_not_asked(self):
        ms = os.path.join(self.tmp, "office")
        make_ms_folder(ms, F.mindshare_db(os.path.join(self.tmp, "home", ".mindshare", "book.sqlite")))
        td = self.todo_folder()
        registry.save_connection(self.data, td, {"kind": "todo_file", "cfg": {"path": os.path.join(td, "TODO.md")},
                                                 "how": "picked", "at": 1.0})
        pm = os.path.join(self.tmp, "pm")
        F.pmcc_folder(pm, team=True)
        for folder in (ms, td, pm):
            _, ctx = self.start(folder, sid="S-" + os.path.basename(folder))
            self.assertNotIn(CA.HEAD, ctx, folder)
            self.assertNotIn("닫을까요", ctx, folder)


class Server(_Folder):
    def setUp(self):
        need()
        super().setUp()

    def test_closing_keep_and_ready_through_the_tools(self):
        text, err = self.tool(self.app, "issue_organize", {"closing": True})
        self.assertFalse(err, text)
        self.assertIn(CA.HEAD, text)
        self.assertIn("문서 다듬기", text)
        text, err = self.tool(self.app, "issue_organize", {"keep": [self.old["code"]]})
        self.assertFalse(err, text)
        text, err = self.tool(self.app, "issue_organize", {"closing": True})
        self.assertFalse(err, text)
        self.assertNotIn(CA.HEAD, text)                                                   # 이제 물을 것 없음
        n = min(v["n"] for v in self.db()["issues"].values() if v["title"] == "새 일 하나")
        text, err = self.tool(self.app, "issue_update", {"code": "#%d" % n, "ready": True})
        self.assertFalse(err, text)
        self.assertEqual(self.db()["issues"][str(n)]["st"], ic.ST_RUN)
        text, err = self.tool(self.app, "issue_organize", {"closing": True})
        self.assertIn("새 일 하나", text)
        self.assertIn("확인을 기다림", text)

    def test_the_end_of_organizing_carries_the_question_once_a_day(self):
        text, err = self.tool(self.app, "issue_organize", {"dismiss": True})
        self.assertFalse(err, text)
        self.assertIn(CA.HEAD, text)
        text, err = self.tool(self.app, "issue_organize", {"dismiss": True})
        self.assertNotIn(CA.HEAD, text)                                                   # 오늘 이미 물은 후보
        _, ctx = self.start(self.app, sid="S1")
        self.assertNotIn(CA.HEAD, ctx)                                                    # 하루 한 번 몫도 썼음

    def test_the_end_of_organizing_respects_the_off_switch(self):
        text, _ = self.tool(self.app, "issue_organize", {"dismiss": True}, **{CA.OFF_ENV: "0"})
        self.assertNotIn(CA.HEAD, text)

    def test_a_machine_run_is_refused(self):
        before = self.raw()
        for args in ({"closing": True}, {"keep": [self.old["code"]]}):
            text, err = self.tool(self.app, "issue_organize", args, CLAUDE_CODE_ENTRYPOINT="sdk-cli")
            self.assertTrue(err, args)
        self.assertEqual(self.raw(), before)

    def test_descriptions_mention_it_and_fit_the_cap(self):
        p = subprocess.run([PY, os.path.join(PLUGIN, "mcp", "server.py")],
                           input=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n",
                           capture_output=True, text=True, encoding="utf-8", cwd=self.app, env=self.env(self.app), timeout=30)
        tools = {t["name"]: t for t in json.loads(p.stdout.splitlines()[0])["result"]["tools"]}
        self.assertIn("ready", tools["issue_update"]["inputSchema"]["properties"])
        self.assertIn("ready", tools["issue_update"]["description"])
        for k in ("closing", "keep"):
            self.assertIn(k, tools["issue_organize"]["inputSchema"]["properties"])
        for t in tools.values():
            self.assertLessEqual(len(t["description"]), 4096, t["name"])


class Cli(_Folder):
    def setUp(self):
        need()
        super().setUp()

    def cli(self, args, **kw):
        return subprocess.run([PY, CLI] + args, capture_output=True, text=True, encoding="utf-8",
                              env=self.env(self.app, **kw), cwd=self.app, timeout=30)

    def test_closing_keep_and_ready_in_the_terminal(self):
        p = self.cli(["organize", "--closing"])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn(CA.HEAD, p.stdout)
        self.assertIn("issue-tracker set", p.stdout)
        p = self.cli(["organize", "--keep", self.old["code"]])
        self.assertEqual(p.returncode, 0, p.stderr)
        p = self.cli(["organize", "--keep", "#99"])
        self.assertEqual(p.returncode, 2, p.stdout)
        n = min(v["n"] for v in self.db()["issues"].values() if v["title"] == "새 일 둘")
        p = self.cli(["set", "#%d" % n, "--ready"])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(self.db()["issues"][str(n)].get("rdy"))
        p = self.cli(["organize", "--closing"])
        self.assertIn("새 일 둘", p.stdout)
        self.assertNotIn("문서 다듬기", p.stdout)


class KeepHolds(unittest.TestCase):
    """검증 2026-12-14 A: 「아직 안 끝났어」가 그 이슈의 손댄 시각(t1)으로만 묶여 있어, 서브를 만들거나 끝낼 때 메인의 손댄 시각이
    옮겨지면(_touch_above) 풀렸다. 서브를 차례로 끝내는 긴 메인은 날마다 다시 물렸다(재현 [F,T,T,T,T,T]).
    이제 「아직」은 그 이슈 자신이 바뀔 때(제목 · 상태 · 자리 · 보류 · 표시 · 파생 표시) 또는 일주일(KEEP_DAYS)이 지날 때만 풀린다."""

    def setUp(self):
        need()
        self.db = ic.empty_db()
        self.m = mk(self.db, "긴 메인 일", "long-main", at=T(-3))
        s = mk(self.db, "첫 서브", "first-sub", parent=self.m["code"], at=T(-3))
        ic.update_issue(self.db, s["code"], T(-1), status="끝남")

    def day(self, d):
        """그날 서브 하나를 만들고 끝낸 뒤(메인 손댄 시각이 옮겨짐) 하루 첫 대화를 연다 → 물었나. 물었으면 「아직 안 끝났어」."""
        s = mk(self.db, "서브 %d" % d, "sub-day-%d" % d, parent=self.m["code"], at=T(d, -2))
        ic.update_issue(self.db, s["code"], T(d, -1), status="끝남")
        text = CA.take_daily(self.db, T(d), "app", env={})
        asked = bool(text and "긴 메인 일" in text)
        if asked:
            CA.keep(self.db, T(d), "app", [self.m["code"]])
        return asked

    def test_a_long_main_with_daily_subs_is_not_asked_every_day(self):
        self.assertIn("긴 메인 일", CA.take_daily(self.db, AT, "app", env={}) or "")
        CA.keep(self.db, AT, "app", [self.m["code"]])
        self.assertEqual([self.day(d) for d in range(1, 7)], [False] * 6)
        self.assertTrue(self.day(CA.KEEP_DAYS))                                           # 일주일 뒤 한 번
        self.assertEqual([self.day(d) for d in range(CA.KEEP_DAYS + 1, CA.KEEP_DAYS + 7)], [False] * 6)

    def test_a_new_finished_mark_on_the_issue_itself_asks_again(self):
        CA.keep(self.db, AT, "app", [self.m["code"]])
        ic.update_issue(self.db, self.m["code"], T(1, -1), ready=True)                     # 그 이슈 자신에 새 신호
        self.assertEqual(whys(self.db, T(1)).get(self.m["n"]), CA.WHY_READY)

    def test_old_keep_records_without_a_shape_are_not_trusted(self):
        st = self.db.setdefault(CA.KEY, {}).setdefault("app", {})
        st["keep"] = {str(self.m["n"]): self.db["issues"][str(self.m["n"])]["t1"]}        # 앞 커밋의 꼴(손댄 시각 글)
        self.assertEqual(whys(self.db).get(self.m["n"]), CA.WHY_KIDS)


class NudgeQuiet(unittest.TestCase):
    """검증 2026-12-14 B: 정리 제안은 「묶을 것이 없으면 dismiss 만 하고 아무 말도 하지 마세요」라고 하는데, 그 dismiss 결과 끝에 닫기
    물음이 붙고 그 이슈가 그날 물은 것으로 적혔다. Claude 가 「아무 말도」를 따르면 그날 물음이 조용히 사라졌다.
    이제 제안을 낸 날, 안을 보이지 않고 접거나 옮길 것이 없다고 하면 물음을 붙이지 않고 그날 물은 것으로도 적지 않는다(다음 대화 자리에 맡김)."""

    def setUp(self):
        need()
        self.db = ic.empty_db()
        self.old = mk(self.db, "오래된 일", "old-work", at=T(-20))
        for k in range(4):
            mk(self.db, "일 %d" % k, "work-item-%d" % k)

    def asked(self):
        return ((self.db.get(CA.KEY) or {}).get("app") or {}).get("asked")

    def test_a_silent_dismiss_after_a_nudge_carries_no_question_and_spends_nothing(self):
        self.assertTrue(OG.take_nudge(self.db, T(), "app"))
        text = OG.dismiss(self.db, T(0, 1), "app")
        self.assertNotIn(CA.PASTE, text)
        self.assertIsNone(self.asked())
        self.assertTrue(CA.daily_due(self.db, T(0, 2), "app", env={}))                    # 다음 대화 자리가 묻는다

    def test_nothing_to_move_after_a_nudge_is_silent_too(self):
        OG.take_nudge(self.db, T(), "app")
        text = OG.register(self.db, T(0, 1), "app", {})
        self.assertNotIn(CA.PASTE, text)
        self.assertIsNone(self.asked())

    def test_once_used_a_later_requested_tidy_asks(self):
        OG.take_nudge(self.db, T(), "app")
        OG.dismiss(self.db, T(0, 1), "app")
        text = OG.dismiss(self.db, T(0, 2), "app")                                         # 그 뒤 사용자가 청한 정리
        self.assertIn(CA.PASTE, text)

    def test_a_plan_shown_after_the_nudge_is_a_conversation(self):
        OG.take_nudge(self.db, T(), "app")
        ms = sorted(self.db["issues"].values(), key=lambda x: x["n"])
        OG.register(self.db, T(0, 1), "app", {"#%d" % ms[2]["n"]: "#%d" % ms[1]["n"]})
        text = OG.dismiss(self.db, T(0, 2), "app")                                         # 안을 본 사용자가 「그대로 둬」
        self.assertIn(CA.PASTE, text)

    def test_a_nudge_from_another_day_does_not_silence(self):
        OG.take_nudge(self.db, T(-1), "app")
        self.assertIn(CA.PASTE, OG.dismiss(self.db, T(), "app"))


class NudgeQuietFlow(_Folder):
    """B 를 실제 꼴로: 세션 시작 정리 제안 → Claude 가 도구로 접음(묶을 것 없음) → 결과에 닫기 물음 없음 · 그날 몫 안 씀 → 같은 날 다음 대화가 묻는다."""

    def setUp(self):
        need()
        super().setUp()
        with ic.Store(self.data).tx() as db:
            for k in range(3):
                mk(db, "더 큰 일 %d" % k, "more-work-%d" % k, at=T(-1))

    def test_the_nudge_session_dismiss_is_silent_and_the_next_session_asks(self):
        _, ctx = self.start(self.app, sid="S1")
        self.assertIn(OG.NUDGE_HEAD, ctx)
        text, err = self.tool(self.app, "issue_organize", {"dismiss": True})
        self.assertFalse(err, text)
        self.assertNotIn(CA.PASTE, text)
        self.assertFalse(((self.db().get(CA.KEY) or {}).get("app") or {}).get("asked"))
        _, ctx = self.start(self.app, sid="S2", ISSUE_TRACKER_NOW=LATER_TODAY)
        self.assertIn(CA.HEAD, ctx)
        self.assertIn("문서 다듬기", ctx)


class _CardSeed(_Folder):
    def seed_update(self, **st):
        self.feed = os.path.join(self.tmp, "feed")
        os.makedirs(self.feed, exist_ok=True)
        rec = {"v": 1, "checked": time.time(), "why": None, "remote": {"version": "9.9.9", "sections": []}}
        rec.update(st)
        F.write(os.path.join(self.data, "update.json"), json.dumps(rec))
        return {"ISSUE_TRACKER_UPDATE_CHECK": "1", "ISSUE_TRACKER_UPDATE_FEED": self.feed}

    def closing(self):
        return (self.db().get(CA.KEY) or {}).get("app")


class Gaps(_CardSeed):
    """검증 2026-12-14 C: 지워도 시험이 초록이던 방어 셋 — 정리 끝 0건 침묵 · 카드 양보 · 연결 폴더 제외."""

    def setUp(self):
        need()
        super().setUp()

    def test_a_tidy_end_with_nothing_to_ask_adds_nothing_and_writes_nothing(self):
        db = ic.empty_db()
        mk(db, "새 일", "fresh-work", at=T(-1))
        before = json.dumps(db, sort_keys=True)
        self.assertEqual(CA.flow_tail(db, AT, "app", env={}), "")
        self.assertEqual(json.dumps(db, sort_keys=True), before)
        old = mk(db, "오래된 일", "old-work", at=T(-20))
        self.assertTrue(CA.flow_tail(db, AT, "app", env={}))
        after = json.dumps(db, sort_keys=True)
        self.assertEqual(CA.flow_tail(db, T(0, 1), "app", env={}), "")                    # 그날 다 물었으면 0건과 같음
        self.assertEqual(json.dumps(db, sort_keys=True), after)
        self.assertIn(old["n"], db[CA.KEY]["app"]["asked"])

    def test_an_update_card_session_yields_in_the_terminal_and_the_app(self):
        for entry in ("cli", "claude-desktop"):
            with self.subTest(entry=entry):
                kw = self.seed_update()
                kw["CLAUDE_CODE_ENTRYPOINT"] = entry
                if os.path.exists(os.path.join(self.data, "issues.json")):
                    with ic.Store(self.data).tx() as db:
                        db.pop(CA.KEY, None)
                msg, ctx = self.start(self.app, sid="U1-" + entry, **kw)
                self.assertIn("9.9.9", msg + ctx)                                         # 새 판 카드가 떴다
                self.assertNotIn(CA.HEAD, ctx)
                self.assertIsNone(self.closing())                                         # 그날 몫을 안 씀
                _, ctx = self.start(self.app, sid="U2-" + entry, ISSUE_TRACKER_NOW=LATER_TODAY, **kw)
                self.assertIn(CA.HEAD, ctx)                                               # 카드 없는 다음 대화가 묻는다

    def test_a_connect_card_session_yields_in_the_terminal_and_the_app(self):
        for entry in ("cli", "claude-desktop"):
            with self.subTest(entry=entry):
                r = os.path.join(self.tmp, "repo-" + entry.replace("-", ""))
                F.git_project(r)
                F.todo_file(r)
                self.start(r, sid="old", source="resume", CLAUDE_CODE_ENTRYPOINT=entry)   # 처음 만난 것은 이어 연 세션
                with ic.Store(self.data).tx() as db:
                    mk(db, "오래된 일", "old-work", proj=os.path.basename(r), at=T(-20))
                msg, ctx = self.start(r, sid="C1", CLAUDE_CODE_ENTRYPOINT=entry)
                self.assertIn("TODO.md", msg + ctx)                                       # 연결 카드가 떴다
                self.assertNotIn(CA.HEAD, ctx)
                self.assertIsNone((self.db().get(CA.KEY) or {}).get(os.path.basename(r)))

    def test_a_connected_folder_is_not_asked_even_when_its_connector_code_breaks(self):
        """연결한 폴더 제외(not hc)는 평소엔 「만들기 거절」 검사와 겹친다. 그 검사는 연결 대상 코드(lib/connect/connectors)를 읽다가 깨지면
        PM 폴더만 보는 쪽으로 물러나므로, 그때 연결한 폴더를 지키는 것은 이 조건뿐이다(훅은 연결 부분이 깨져도 원래 기능을 돌린다)."""
        import shutil
        copy = os.path.join(self.tmp, "plugin-copy")
        for part in ("hooks", "lib", ".claude-plugin"):
            shutil.copytree(os.path.join(PLUGIN, part), os.path.join(copy, part),
                            ignore=shutil.ignore_patterns("__pycache__"))
        F.write(os.path.join(copy, "lib", "connect", "connectors", "__init__.py"), "raise ImportError('시험: 깨진 연결 부분')\n")
        td = self.todo_folder("todo-app")
        registry.save_connection(self.data, td, {"kind": "todo_file", "cfg": {"path": os.path.join(td, "TODO.md")},
                                                 "how": "picked", "at": 1.0})
        with ic.Store(self.data).tx() as db:
            mk(db, "오래된 일", "old-work", proj="todo-app", at=T(-20))

        def start(folder):
            p = {"hook_event_name": "SessionStart", "cwd": folder, "session_id": "B1", "source": "startup"}
            r = subprocess.run([PY, os.path.join(copy, "hooks", "hook.py"), "SessionStart"], input=json.dumps(p),
                               capture_output=True, text=True, encoding="utf-8", env=self.env(folder), timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)
            return ((json.loads(r.stdout) if r.stdout.strip() else {}).get("hookSpecificOutput") or {}).get("additionalContext") or ""
        self.assertIn(CA.HEAD, start(self.app))                                           # 사본이 묻는 길은 살아 있다(빈 시험이 아님)
        self.assertNotIn(CA.HEAD, start(td))


class TextMatches(unittest.TestCase):
    """덤: 주장 글을 실제와 맞춤 — 15일째부터 · 그날 포함 8일 · 끄는 값이면 규칙 3번이 「다음 날 묻는다」고 말하지 않음."""

    def test_the_rule_does_not_promise_a_question_when_asking_is_off(self):
        need()
        on = ic.guide_text("tell", "mcp", env={})
        off = ic.guide_text("tell", "mcp", env={CA.OFF_ENV: "0"})
        self.assertIn("닫을지 묻는다", on)
        self.assertNotIn("닫을지 묻는다", off)
        self.assertIn("ready=true", off)
        self.assertNotIn("닫을지 묻는다", ic.guide_text("ask", "cli", env={CA.OFF_ENV: "off"}))

    def test_docs_say_fifteenth_day_and_eight_days(self):
        readme = F.read(os.path.join(PLUGIN, "README.md"))
        man = F.read(os.path.join(PLUGIN, ".claude-plugin", "plugin.json"))
        for text in (readme, man, OG.TOOL["description"]):
            self.assertNotIn("15일 넘게", text)
        self.assertNotIn("이레 동안", readme)
        self.assertIn("15일째부터", readme)
        self.assertIn("그날을 포함해 8일", readme)


class Docs(unittest.TestCase):
    def test_version_changes_and_readme(self):
        import update_check as U
        man = json.loads(F.read(os.path.join(PLUGIN, ".claude-plugin", "plugin.json")))
        self.assertGreaterEqual(U.parse_version(man["version"]), U.parse_version("0.12.0"))   # 다음 판이 올라도 0.12.0 절은 그대로 본다
        log = F.read(os.path.join(PLUGIN, "CHANGELOG.md"))
        sec = log.split("## 0.12.0", 1)[1].split("\n## ", 1)[0]
        lines = [l[2:] for l in sec.splitlines() if l.startswith("- ")]
        self.assertEqual(len(lines), 3, lines)
        for l in lines:
            self.assertLessEqual(len(l), 120, l)
            self.assertNotIn("—", l)
            self.assertNotIn(" - ", l)
        readme = F.read(os.path.join(PLUGIN, "README.md"))
        self.assertIn("ISSUE_TRACKER_CLOSE_ASK", readme)
        self.assertIn("닫기 후보", readme)
        self.assertIn("오늘 볼 일", readme)
        self.assertTrue(re.search(r"(?m)^\| `ISSUE_TRACKER_CLOSE_ASK` \|", readme))


if __name__ == "__main__":
    unittest.main()
