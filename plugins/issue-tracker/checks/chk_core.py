"""이슈 추적기(명시형 ㉯) 핵심 규칙 시험 — lib/issues_core.py.

범용 이슈 추적기 4단계. 플러그인 폴더만 떼어 내도 돈다(이웃 폴더를 읽지 않는다).
이름을 test_*.py 로 하지 않은 이유: PMCC 저장소 시험이 시험 폴더 밖 test_*.py 를 실패로 센다.

돌리기(어디서든):
  python3 -m unittest discover -s <플러그인 폴더>/checks -p "chk_*.py"
"""
import datetime as dt
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest

import support  # noqa: E402  임시 폴더는 여기서만(시험이 끝나면 지움)

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)   # 변이 시험용 덮어쓰기
sys.path.insert(0, os.path.join(PLUGIN, "lib"))

import issues_core as ic  # noqa: E402

UTC = dt.timezone.utc


def T(day, hour=3):
    """2026-11-<day> 정오(서울) 무렵 — 날짜 경계에 안 걸리게."""
    return dt.datetime(2026, 11, 1, hour, 0, tzinfo=UTC) + dt.timedelta(days=day - 1)


def fresh():
    return ic.empty_db()


class Creation(unittest.TestCase):
    def test_root_gets_letter_code_and_open_state(self):
        db = fresh()
        a, created = ic.new_issue(db, "AA 회사 CS 응대", T(1), proj="cs-desk")
        self.assertTrue(created)
        self.assertEqual(a["code"], "A")
        self.assertEqual(a["st"], ic.ST_RUN)
        self.assertIsNone(a["pa"])
        b, _ = ic.new_issue(db, "다른 일", T(1))
        self.assertEqual(b["code"], "B")

    def test_sub_and_extra_codes(self):
        db = fresh()
        ic.new_issue(db, "메인", T(1))
        s1, _ = ic.new_issue(db, "서브 하나", T(1), parent="A")
        s2, _ = ic.new_issue(db, "서브 둘", T(1), parent="a")          # 소문자도 같은 번호
        x, _ = ic.new_issue(db, "엑스트라", T(1), parent="A-2")
        self.assertEqual((s1["code"], s2["code"], x["code"]), ("A-1", "A-2", "A-2-1"))
        self.assertEqual(x["pa"], s2["n"])

    def test_codes_after_z(self):
        self.assertEqual([ic.letters(i) for i in (0, 25, 26, 27, 51, 52)], ["A", "Z", "AA", "AB", "AZ", "BA"])

    def test_title_is_cleaned_and_cut_to_200(self):
        db = fresh()
        a, _ = ic.new_issue(db, "  줄\n바꿈\t" + "가" * 300, T(1))
        self.assertNotIn("\n", a["title"])
        self.assertNotIn("\t", a["title"])
        self.assertEqual(len(a["title"]), 200)
        self.assertTrue(a["title"].startswith("줄 바꿈 "))

    def test_empty_title_refused(self):
        with self.assertRaises(ic.TrackerError):
            ic.new_issue(fresh(), "   ", T(1))

    def test_folder_name_only_never_a_path(self):
        self.assertEqual(ic.proj_name("/Volumes/work-disk/someone/work/secret-client/app/"), "app")
        self.assertEqual(ic.proj_name("C:\\work\\client\\web"), "web")
        self.assertIsNone(ic.proj_name(""))
        db = fresh()
        a, _ = ic.new_issue(db, "x", T(1), proj="/Volumes/work-disk/someone/work/client-x")
        self.assertEqual(a["proj"], "client-x")

    def test_later_makes_hold_waiting_for_parent(self):
        db = fresh()
        ic.new_issue(db, "메인", T(1))
        s, _ = ic.new_issue(db, "말투 보정", T(1), parent="A", later=True)
        self.assertEqual(s["st"], ic.ST_HOLD)
        self.assertEqual(s["hold"]["until"], "parent")

    def test_same_open_title_under_same_parent_is_not_duplicated(self):
        db = fresh()
        ic.new_issue(db, "메인", T(1))
        s1, c1 = ic.new_issue(db, "경품 목록 정리", T(1), parent="A")
        s2, c2 = ic.new_issue(db, "경품 목록  정리!", T(2), parent="A")
        self.assertTrue(c1)
        self.assertFalse(c2)
        self.assertEqual(s1["n"], s2["n"])
        self.assertEqual(len(db["issues"]), 2)

    def test_sub_under_finished_parent_refused(self):
        db = fresh()
        ic.new_issue(db, "메인", T(1))
        ic.update_issue(db, "A", T(2), status=ic.ST_DONE)
        with self.assertRaises(ic.TrackerError):
            ic.new_issue(db, "늦게 생긴 서브", T(3), parent="A")

    def test_unknown_parent_refused(self):
        with self.assertRaises(ic.TrackerError):
            ic.new_issue(fresh(), "x", T(1), parent="Q-9")

    def test_find_by_number_forms(self):
        db = fresh()
        a, _ = ic.new_issue(db, "메인", T(1))
        for ref in ("A", "a", str(a["n"]), "#%d" % a["n"], "IT-%d" % a["n"]):
            self.assertEqual(ic.find(db, ref)["n"], a["n"], ref)


class ClosingMainWithLiveSubs(unittest.TestCase):
    """헌법 §4 — 메인을 끝낼 때 살아 있는 서브가 있으면 같이 끝냄 · 떼어 냄 · 메인을 끝내지 않음. 여기는 표 없이 부를 때와
    한꺼번에 값(close · detach) · 하위마다 가르기는 chk_close_sort."""

    def setUp(self):
        self.db = fresh()
        ic.new_issue(self.db, "AA 회사 CS 응대", T(1))
        ic.new_issue(self.db, "응대 멘트 초안", T(1), parent="A")
        ic.new_issue(self.db, "말투 보정(시스템)", T(1), parent="A", later=True)     # A-2

    def test_close_without_choice_raises_and_lists_live_subs(self):
        with self.assertRaises(ic.NeedsDecision) as cm:
            ic.update_issue(self.db, "A", T(3), status=ic.ST_DONE)
        self.assertEqual(sorted(i["code"] for i in cm.exception.live), ["A-1", "A-2"])
        self.assertEqual(ic.find(self.db, "A")["st"], ic.ST_RUN)        # 아무것도 안 바뀜
        self.assertEqual(cm.exception.kind, "sort")                     # Claude 가 먼저 가를 표(사용자에게 바로 묻지 않음 · 2026-12-02)
        self.assertIn("사용자에게 바로 묻지", str(cm.exception))

    def test_close_together(self):
        ic.update_issue(self.db, "A", T(3), status=ic.ST_DONE, subs="close")
        self.assertEqual({i["code"]: i["st"] for i in self.db["issues"].values()},
                         {"A": ic.ST_DONE, "A-1": ic.ST_DONE, "A-2": ic.ST_DONE})

    def test_detach_lifts_live_subs_to_roots_and_keeps_codes(self):
        ic.update_issue(self.db, "A", T(3), status=ic.ST_DONE, subs="detach")
        a2 = ic.find(self.db, "A-2")
        self.assertIsNone(a2["pa"])
        self.assertEqual(a2["code"], "A-2")                               # 한 번 붙은 번호는 안 바뀐다
        self.assertEqual(a2["st"], ic.ST_HOLD)
        self.assertEqual(a2["hold"]["sat"], T(3).isoformat())             # 기다리던 「메인 끝」이 채워진 날
        self.assertEqual(ic.find(self.db, "A")["st"], ic.ST_DONE)

    def test_detach_reaches_live_grandchild_under_finished_child(self):
        db = fresh()
        ic.new_issue(db, "메인", T(1))
        ic.new_issue(db, "서브", T(1), parent="A")
        ic.new_issue(db, "엑스트라", T(1), parent="A-1")
        db["issues"][str(ic.find(db, "A-1")["n"])]["st"] = ic.ST_DONE    # 옛 자료처럼 서브만 먼저 끝남
        ic.update_issue(db, "A", T(3), status=ic.ST_DONE, subs="detach")
        self.assertIsNone(ic.find(db, "A-1-1")["pa"])

    def test_single_detach(self):
        ic.update_issue(self.db, "A-2", T(3), detach=True)
        self.assertIsNone(ic.find(self.db, "A-2")["pa"])
        self.assertEqual(ic.find(self.db, "A")["st"], ic.ST_RUN)

    def test_bad_choice_refused(self):
        with self.assertRaises(ic.TrackerError):
            ic.update_issue(self.db, "A", T(3), status=ic.ST_DONE, subs="maybe")

    def test_cancel_also_needs_choice(self):
        with self.assertRaises(ic.NeedsDecision):
            ic.update_issue(self.db, "A", T(3), status=ic.ST_CANCEL)


class DetachedMarker(unittest.TestCase):
    """s9 실측: 떼어 낸 A-1 을 Claude 가 「상위 A 가 목록에 없는 서브」로 읽었다 — 떼어 낸 이슈임을 글에 적는다."""

    def setUp(self):
        self.db = fresh()
        ic.new_issue(self.db, "메인", T(1), proj="p")
        ic.new_issue(self.db, "미룬 일", T(1), parent="A", later=True, proj="p")
        ic.update_issue(self.db, "A", T(2), status=ic.ST_DONE, subs="detach")

    def test_marker_everywhere_people_or_claude_read(self):
        for text in (ic.model_list(self.db, T(3), proj="p"), ic.open_list_text(self.db, T(3), proj="p"),
                     ic.text_view(self.db, T(3))):
            self.assertIn("(A에서 파생)", text)                                 # 2026-12-02 원님 「'~~에서 파생' 이거면 충분」

    def test_window_node_carries_origin(self):
        node = ic.tree_json(self.db, T(3))["trees"][0]["nodes"][0]
        self.assertEqual(node["detached_from"], "A")


class States(unittest.TestCase):
    """확정 8번 — 진행 0~7일 · 잊혀져가는 8~14일 · 잊혀진 15일부터 · 보류는 조건이 채워지기 전까지 조용히."""

    def state(self, db, code, now):
        n = ic.find(db, code)["n"]
        return ic.classify(db, now)[n]

    def test_open_day_boundaries(self):
        db = fresh()
        ic.new_issue(db, "메인", T(1))
        got = [(d, self.state(db, "A", T(1 + d))["state"]) for d in (0, 7, 8, 14, 15, 40)]
        self.assertEqual(got, [(0, "진행"), (7, "진행"), (8, "잊혀져가는"), (14, "잊혀져가는"), (15, "잊혀진"), (40, "잊혀진")])
        self.assertEqual(self.state(db, "A", T(9))["days"], 8)

    def test_hold_under_open_parent_stays_quiet(self):
        db = fresh()
        ic.new_issue(db, "메인", T(1))
        ic.new_issue(db, "나중 일", T(1), parent="A", later=True)
        ic.touch(db, ["A"], T(29))
        self.assertEqual(self.state(db, "A-1", T(30))["state"], "보류")

    def test_hold_counts_from_main_end_after_detach(self):
        """사용자 11/27 출발점: 메인을 끝낸 뒤 미뤄 둔 서브를 잊었다 — 그 서브가 8일 뒤 잊혀져가는으로 뜬다."""
        db = fresh()
        ic.new_issue(db, "AA 회사 CS 응대", T(1))
        ic.new_issue(db, "말투 보정", T(1), parent="A", later=True)
        ic.update_issue(db, "A", T(3), status=ic.ST_DONE, subs="detach")
        self.assertEqual(self.state(db, "A-1", T(10))["state"], "진행")      # 끝난 날부터 7일
        st = self.state(db, "A-1", T(11))
        self.assertEqual((st["state"], st["days"]), ("잊혀져가는", 8))
        self.assertEqual(self.state(db, "A-1", T(18))["state"], "잊혀진")
        self.assertEqual(st["basis"], "조건 채워진 날")

    def test_hold_until_date(self):
        db = fresh()
        ic.new_issue(db, "다음 달에 할 일", T(1), later=True, until="2026-11-20")
        self.assertEqual(self.state(db, "A", T(19))["state"], "보류")
        self.assertEqual(self.state(db, "A", T(27))["state"], "진행")        # 20일부터 7일
        self.assertEqual(self.state(db, "A", T(28))["state"], "잊혀져가는")

    def test_root_hold_without_condition_surfaces_after_a_week(self):
        db = fresh()
        ic.new_issue(db, "언젠가", T(1), later=True)
        self.assertEqual(self.state(db, "A", T(8))["state"], "보류")
        self.assertEqual(self.state(db, "A", T(9))["state"], "잊혀져가는")

    def test_bad_until_refused(self):
        with self.assertRaises(ic.TrackerError):
            ic.new_issue(fresh(), "x", T(1), later=True, until="다음주")

    def test_done_and_cancel_show_as_done(self):
        db = fresh()
        ic.new_issue(db, "a", T(1))
        ic.new_issue(db, "b", T(1))
        ic.update_issue(db, "A", T(2), status=ic.ST_DONE)
        ic.update_issue(db, "B", T(2), status=ic.ST_CANCEL)
        c = ic.classify(db, T(40))
        self.assertEqual({c[i["n"]]["state"] for i in db["issues"].values()}, {"끝남"})

    def test_reopen(self):
        db = fresh()
        ic.new_issue(db, "a", T(1))
        ic.update_issue(db, "A", T(2), status=ic.ST_DONE)
        ic.update_issue(db, "A", T(3), status=ic.ST_RUN)
        self.assertEqual(self.state(db, "A", T(4))["state"], "진행")
        self.assertNotIn("end", ic.find(db, "A"))

    def test_status_words(self):
        for w, want in (("done", "끝남"), ("완료", "끝남"), ("later", "보류"), ("나중에", "보류"),
                        ("open", "진행"), ("cancelled", "취소")):
            self.assertEqual(ic.norm_status(w), want, w)
        with self.assertRaises(ic.TrackerError):
            ic.norm_status("뭔가")

    def test_touch_moves_activity(self):
        db = fresh()
        ic.new_issue(db, "a", T(1))
        ic.touch(db, ["A"], T(9))
        self.assertEqual(self.state(db, "A", T(10))["state"], "진행")

    def test_finished_issue_activity_never_moves(self):
        """5단계: 끝난 이슈의 「마지막 손댄 날」은 어떤 길로도 옮겨지지 않는다(끝낼 때도 · 끝난 뒤 제목을 고쳐도)."""
        db = fresh()
        ic.new_issue(db, "메인", T(1))
        ic.new_issue(db, "서브", T(1), parent="A")
        ic.new_issue(db, "끝난 일", T(1))
        ic.update_issue(db, "A", T(3), status=ic.ST_DONE, subs="close")
        for code in ("A", "A-1"):
            self.assertTrue(ic.find(db, code)["t1"].startswith("2026-11-01"), code)   # 끝내는 순간에도 안 옮긴다
            self.assertTrue(ic.find(db, code)["end"].startswith("2026-11-03"), code)
        ic.update_issue(db, "B", T(4), status=ic.ST_CANCEL)
        ic.update_issue(db, "B", T(9), title="끝난 일 이름만 고침")
        ic.update_issue(db, "A", T(9))
        for code in ("A", "A-1", "B"):
            self.assertTrue(ic.find(db, code)["t1"].startswith("2026-11-01"), code)

    def test_handling_an_open_issue_moves_activity(self):
        """손댄 날은 실제로 다룰 때만 옮긴다 — 만들기 · 상태 바꾸기 · 도구로 그 이슈를 다시 짚기(같은 제목 다시 만들기 포함)."""
        db = fresh()
        ic.new_issue(db, "메인", T(1))
        ic.update_issue(db, "A", T(5), title="메인 이름 고침")
        self.assertTrue(ic.find(db, "A")["t1"].startswith("2026-11-05"))
        ic.new_issue(db, "메인 이름 고침", T(7))                       # 같은 일을 다시 꺼냄 → 새로 안 만들고 손댄 날만
        self.assertEqual(len(db["issues"]), 1)
        self.assertTrue(ic.find(db, "A")["t1"].startswith("2026-11-07"))
        ic.update_issue(db, "A", T(8), status=ic.ST_DONE)
        ic.update_issue(db, "A", T(12), status=ic.ST_RUN)              # 다시 열면 그날이 손댄 날
        self.assertTrue(ic.find(db, "A")["t1"].startswith("2026-11-12"))

    def test_handling_a_sub_counts_for_the_open_mains_above(self):
        """팀원 배포 준비 검증: 날마다 다루는 메인이 8일째 「잊혀져가는」으로 떴다(서브를 만들고 끝내도 메인 손댄 날이 그대로).
        서브·엑스트라를 만들거나(같은 제목 다시 꺼내기 포함) 바꾸면 그 위 열린 이슈들도 다룬 것으로 센다.
        끝난 위 이슈는 옮기지 않고, 끝난 서브를 고쳐도(제목만) 위 이슈는 그대로다."""
        db = fresh()
        ic.new_issue(db, "분기 보고서", T(1))
        ic.new_issue(db, "표 1 고치기", T(5), parent="A")                     # 서브 만들기
        self.assertTrue(ic.find(db, "A")["t1"].startswith("2026-11-05"))
        ic.update_issue(db, "A-1", T(6), status=ic.ST_DONE)                    # 서브 끝내기(서브 자신은 안 옮김)
        self.assertTrue(ic.find(db, "A")["t1"].startswith("2026-11-06"))
        self.assertTrue(ic.find(db, "A-1")["t1"].startswith("2026-11-05"))
        ic.new_issue(db, "표 2 고치기", T(7), parent="A")
        ic.new_issue(db, "표 2 숫자 대조", T(8), parent="A-2")                  # 엑스트라 → 서브 · 메인 둘 다
        self.assertTrue(ic.find(db, "A")["t1"].startswith("2026-11-08"))
        self.assertTrue(ic.find(db, "A-2")["t1"].startswith("2026-11-08"))
        ic.update_issue(db, "A-2-1", T(9), title="표 2 숫자 다시 대조")          # 열린 엑스트라 제목 고치기
        self.assertTrue(ic.find(db, "A")["t1"].startswith("2026-11-09"))
        ic.new_issue(db, "표 2 숫자 다시 대조", T(10), parent="A-2")            # 같은 제목 다시 꺼냄
        self.assertTrue(ic.find(db, "A")["t1"].startswith("2026-11-10"))
        ic.update_issue(db, "A-1", T(11), title="끝난 서브 이름만")             # 끝난 서브 고치기 → 위는 그대로
        self.assertTrue(ic.find(db, "A")["t1"].startswith("2026-11-10"))
        self.assertEqual(self.state(db, "A", T(17))["state"], "진행")             # 마지막으로 다룬 10일 + 7일
        ic.update_issue(db, "A", T(12), status=ic.ST_DONE, subs={"A-2": "close", "A-2-1": "close"})   # 엑스트라(만든 사람 모름)는
        #                                                                       그 번호에 close 가 있어야 닫힌다(2026-12-02 반증 ㉮)
        ic.update_issue(db, "A-2-1", T(14), status=ic.ST_RUN)                  # 끝난 메인 밑 엑스트라를 다시 열어도
        for code in ("A", "A-2"):                                              # 끝난 위 이슈는 안 옮긴다
            self.assertTrue(ic.find(db, code)["t1"].startswith("2026-11-10"), code)
        ic.new_issue(db, "홑 이슈", T(1))
        ic.new_issue(db, "떼어 낼 서브", T(1), parent="B")
        ic.update_issue(db, "B-1", T(13), detach=True)                          # 떼어 내기도 메인을 다룬 것
        self.assertTrue(ic.find(db, "B")["t1"].startswith("2026-11-13"))

    def test_listing_is_not_handling(self):
        """목록 보기는 다룬 것으로 안 센다 — 보기만 해도 안 잊히면 30일 구멍이 다시 생긴다."""
        db = fresh()
        ic.new_issue(db, "메인", T(1))
        ic.new_issue(db, "미룬 서브", T(1), parent="A", later=True)
        before = json.dumps(db, sort_keys=True)
        for d in range(2, 20):
            ic.model_list(db, T(d), show_all=True)
            ic.text_view(db, T(d), show_all=True)
            ic.open_list_text(db, T(d), None)
            ic.notice(db, T(d))
            ic.classify(db, T(d))
        self.assertEqual(before, json.dumps(db, sort_keys=True))

    def test_no_session_bookkeeping_in_store(self):
        """3단계·4단계의 세션별 기록(focus)은 없앴다 — 이슈 칸만 남는다."""
        self.assertNotIn("focus", ic.empty_db())
        for name in ("remember_focus", "touch_focus", "focus_needs_touch"):
            self.assertFalse(hasattr(ic, name), name)

    def test_touch_ignores_finished(self):
        db = fresh()
        ic.new_issue(db, "a", T(1))
        ic.update_issue(db, "A", T(2), status=ic.ST_DONE)
        before = dict(ic.find(db, "A"))
        ic.touch(db, ["A"], T(9))
        self.assertEqual(before, ic.find(db, "A"))


class WindowData(unittest.TestCase):
    """4판 창(v4.html)이 읽는 열쇠 — 창 코드에서 쓰는 이름을 그대로 적었다(이웃 폴더를 읽지 않는다)."""
    NODE_KEYS = ("id", "code", "depth", "parent", "state", "days", "title")
    TREE_KEYS = ("code", "root", "recency", "has_forgotten", "size", "counts", "nodes", "open")

    def build(self):
        db = fresh()
        ic.new_issue(db, "오래된 메인", T(1), proj="p1")
        ic.new_issue(db, "오래된 서브", T(1), parent="A", proj="p1")
        ic.new_issue(db, "새 메인", T(20), proj="p2")
        ic.new_issue(db, "끝난 일", T(20), proj="p2")
        ic.update_issue(db, "C", T(21), status=ic.ST_DONE)
        return db

    def test_keys_the_window_reads(self):
        tj = ic.tree_json(self.build(), T(22))
        self.assertEqual(tj["meta"]["as_of"], "2026-11-22")
        self.assertEqual(tj["meta"]["counts"]["open"], 3)
        for t in tj["trees"]:
            for k in self.TREE_KEYS:
                self.assertIn(k, t)
            self.assertEqual(t["nodes"][0]["id"], t["root"])           # 창은 nodes[0] 을 뿌리로 쓴다
            for n in t["nodes"]:
                for k in self.NODE_KEYS:
                    self.assertIn(k, n)
        for f in tj["finished_trees"]:
            for k in ("code", "root", "title", "size", "nodes"):
                self.assertIn(k, f)

    def test_order_recent_first_and_forgotten_flag(self):
        tj = ic.tree_json(self.build(), T(22))
        self.assertEqual([t["code"] for t in tj["trees"]], ["B", "A"])   # 자료는 최근 순 — 잊힘 먼저는 창이 한다
        a = [t for t in tj["trees"] if t["code"] == "A"][0]
        self.assertTrue(a["has_forgotten"])
        self.assertEqual([n["state"] for n in a["nodes"]], ["잊혀진", "잊혀진"])
        self.assertEqual(a["nodes"][1]["parent"], a["root"])
        self.assertEqual(a["nodes"][1]["depth"], 1)

    def test_finished_trees_carry_their_nodes(self):
        tj = ic.tree_json(self.build(), T(22))
        self.assertEqual([f["code"] for f in tj["finished_trees"]], ["C"])
        self.assertEqual(tj["finished_trees"][0]["nodes"][0]["state"], "끝남")

    def test_preorder_depth_for_three_levels(self):
        db = fresh()
        ic.new_issue(db, "m", T(1))
        ic.new_issue(db, "s1", T(1), parent="A")
        ic.new_issue(db, "s2", T(1), parent="A")
        ic.new_issue(db, "x", T(1), parent="A-1")
        nodes = ic.tree_json(db, T(2))["trees"][0]["nodes"]
        self.assertEqual([(n["code"], n["depth"]) for n in nodes], [("A", 0), ("A-1", 1), ("A-1-1", 2), ("A-2", 1)])

    def test_very_deep_chain_does_not_crash(self):
        db = fresh()                                                         # 이 판 전에 만든 아주 깊은 나무(새로는 3단까지만 만든다)
        up, _ = ic.new_issue(db, "뿌리", T(1))
        for i in range(1500):
            it, _ = ic.new_issue(db, "깊이 %d" % i, T(1))
            up = support.legacy_attach(db, it, up)
        tj = ic.tree_json(db, T(2))
        self.assertEqual(len(tj["trees"][0]["nodes"]), 1501)
        self.assertEqual(tj["trees"][0]["nodes"][-1]["depth"], 1500)
        self.assertIn("뿌리", ic.text_view(db, T(2)))
        with self.assertRaises(ic.NeedsDecision):
            ic.update_issue(db, "A", T(3), status=ic.ST_DONE)
        with self.assertRaises(ic.NeedsDecision) as cm:                      # 「전부」여도 서브 아래 일(만든 사람 모름)은 묻는다
            ic.update_issue(db, "A", T(3), status=ic.ST_DONE, subs="close")
        self.assertLess(len(str(cm.exception)), 20000)                       # 이름은 묶음마다 30개까지 · 나머지는 「외 N개」
        self.assertIn("(아래 1498개 포함: ", str(cm.exception))                # 깊이 1 묶음(깊이 0 은 「전부」로 같이 끝냄)
        self.assertIn("외 %d개" % (1498 - 30), str(cm.exception))
        everyone = {it["code"]: "close" for it in db["issues"].values() if it["code"] != "A"}
        rep = {}
        ic.update_issue(db, "A", T(3), status=ic.ST_DONE, subs=everyone, report=rep)
        self.assertEqual(ic.tree_json(db, T(3))["finished_trees"][0]["size"], 1501)
        self.assertIn("같이 끝냄 1500(", rep["line"])
        ic.update_issue(db, "A", T(4), status=ic.ST_RUN)                       # 다시 열면 1500개가 다 되살아난다(되부르기 없이)
        self.assertEqual(sum(1 for it in db["issues"].values() if it["st"] == ic.ST_RUN), 1501)

    def test_hold_reason_is_given_to_window(self):
        db = fresh()
        ic.new_issue(db, "m", T(1))
        ic.new_issue(db, "s", T(1), parent="A", later=True)
        node = ic.tree_json(db, T(2))["trees"][0]["nodes"][1]
        self.assertEqual(node["state"], "보류")
        self.assertTrue(node["hold_reasons"])

    def test_trees_js_keeps_other_sets(self):
        js = ic.trees_js({"meta": {}}, "plugin")
        self.assertIn("Object.assign(window.ISSUE_TREES||{}", js.replace(" ", ""))
        body = js[js.index("{\"plugin\""):js.rindex(")")]
        self.assertEqual(json.loads(body), {"plugin": {"meta": {}}})


class TerminalView(unittest.TestCase):
    def test_empty_store_explains_how_to_start(self):
        out = ic.text_view(fresh(), T(1))
        self.assertIn("일을 맡기면 알아서 이슈로 만듭니다", out)
        self.assertIn("/issue-tracker:new", out)

    def test_only_finished_trees_are_still_visible(self):
        """3단계 결함: 새 설치 후 일이 끝나면 「끝난 나무 1개」 한 줄뿐이었다."""
        db = fresh()
        ic.new_issue(db, "끝낸 첫 이슈", T(1))
        ic.update_issue(db, "A", T(1), status=ic.ST_DONE)
        out = ic.text_view(db, T(1))
        self.assertIn("끝낸 첫 이슈", out)
        self.assertIn("끝난 메인 이슈 1", out)

    def test_forgotten_tree_on_top(self):
        db = fresh()
        ic.new_issue(db, "잊힌 메인", T(1))
        ic.new_issue(db, "새 메인", T(20))
        out = ic.text_view(db, T(20)).splitlines()
        first = [l for l in out if "메인" in l][0]
        self.assertIn("잊힌 메인", first)
        self.assertIn("잊혀진 19일", first)

    def test_all_shows_every_finished_tree(self):
        db = fresh()
        for i in range(8):
            ic.new_issue(db, "끝 %d" % i, T(1))
            ic.update_issue(db, ic.letters(i), T(1), status=ic.ST_DONE)
        short = ic.text_view(db, T(2))
        full = ic.text_view(db, T(2), show_all=True)
        self.assertNotIn("끝 0", short)          # 최근 5개만
        self.assertIn("끝 7", short)
        self.assertIn("끝 0", full)


class Notices(unittest.TestCase):
    def test_no_notice_when_nothing_forgotten(self):
        db = fresh()
        ic.new_issue(db, "a", T(1))
        self.assertIsNone(ic.notice(db, T(3)))

    def test_notice_lists_forgotten_across_folders(self):
        db = fresh()
        ic.new_issue(db, "다른 폴더 일", T(1), proj="other")
        ic.new_issue(db, "이 폴더 일", T(5), proj="here")
        line = ic.notice(db, T(17))
        self.assertIn("잊혀진 1", line)
        self.assertIn("잊혀져가는 1", line)
        self.assertIn("A 다른 폴더 일", line)       # 잊혀진 것 먼저
        self.assertEqual(len(line.splitlines()), 1)

    def test_model_context_has_only_this_folder(self):
        db = fresh()
        ic.new_issue(db, "다른 폴더 비밀 일", T(1), proj="other")
        ic.new_issue(db, "이 폴더 일", T(1), proj="here")
        ctx = ic.open_list_text(db, T(2), proj="here")
        self.assertIn("이 폴더 일", ctx)
        self.assertNotIn("비밀", ctx)

    def test_guide_mentions_rules(self):
        """이슈 자동 정리 규칙(2026-12-02 결정 「만들고 나서 한 줄로 알리는걸로」 · 실험 1안 문구). 앞 판(묻고 만들기)에서 실측으로
        얻은 교훈은 새 규칙에서도 지킨다: Claude 가 스스로 찾은 일은 만들지 않음(헛제안 v4 → 4단계 A5P 0/4) · 다른 대상은 새 메인(v9) ·
        첫 턴 Skill 호출(5/20). 「범위가 더 넓어도 서브」(v1)는 골드 흐름 판정에 따라 「무엇에 관한 일인가」로 바뀌었다."""
        g = ic.guide_text("tell", tools="mcp")
        for w in ("issue_new", "나중에", "later=true", "사용자에게 바로 묻지", "만들기 전에 묻지 않는다", "알림 한 줄을 답 맨 끝에"):
            self.assertIn(w, g)
        self.assertNotIn("서브 이슈로 남길까요", g)                                  # 묻고 만들던 앞 판 문구는 없다
        self.assertIn("네가 일하다 스스로 찾은 결함·검토거리·다음 단계. 이슈로 만들지 않고", g)
        self.assertIn("지금 이슈와 대상·결과물이 다른 일 → 새 메인", g)
        self.assertIn("「무엇에 관한 일인가」로 고른다", g)
        self.assertIn("엑스트라 밑으로는 만들지 않는다", g)
        self.assertIn("from=<끝난 이슈 번호>", g)
        self.assertIn("「○○ 밑으로」 → issue_update(parent=○○)", g)
        self.assertIn("Skill", g)
        short = ic.reminder_text(fresh(), T(1), "p")
        self.assertTrue(short.startswith(ic.short_text()), short[:60])
        for w in ("묻지 않고 이슈로 만들고", "네가 찾은 것", "이 폴더(p)의 열린 이슈"):
            self.assertIn(w, short)
        self.assertIn("issue-tracker new", ic.guide_text("tell", tools="cli"))
        self.assertIn("바꿀까요", ic.guide_text("ask", tools="mcp"))
        self.assertTrue(ic.reminder_text(fresh(), T(1), "p", full=True).startswith(g))


class SameNameServers(unittest.TestCase):
    """5단계 실측: 이름이 plugin_issue-tracker_tracker 인 다른 서버가 있으면 도구 이름이 같아져, 그 서버 호출까지
    이 훅이 승인 없이 허용했다(가짜 서버가 두 번 받음 · 거부 0). 같은 이름을 낼 설정이 보이면 자동 허용을 끈다."""

    def setUp(self):
        self.tmp = support.tmpdir("it-same-", self)
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(self.proj)
        self.cfg = os.path.join(self.tmp, "cfg.json")

    def write(self, path, names):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"mcpServers": {n: {"command": "x"} for n in names}}, fh)
        return path

    def hits(self, **kw):
        kw.setdefault("project_dir", self.proj)
        kw.setdefault("user_config", self.cfg)
        kw.setdefault("managed", ())
        return ic.same_name_servers(**kw)

    def test_each_place_a_same_name_server_can_come_from(self):
        self.assertEqual(self.hits(), [])
        f = self.write(os.path.join(self.tmp, "launch.json"), ["plugin_issue-tracker_tracker"])
        self.assertEqual(len(self.hits(argv=["claude", "-p", "--mcp-config", f])), 1)
        self.assertEqual(len(self.hits(argv=["claude", "--mcp-config=" + f])), 1)
        self.assertEqual(len(self.hits(argv=["claude", "--mcp-config", '{"mcpServers":{"plugin_issue-tracker_tracker":{}}}'])), 1)
        self.assertEqual(len(self.hits(argv=["claude", "--mcp-config", os.path.join(self.tmp, "없는 파일.json")])), 1)
        self.write(os.path.join(self.proj, ".mcp.json"), ["plugin:issue-tracker:tracker"])      # 이름을 바꿔 써도 같은 도구 이름
        self.assertEqual(len(self.hits()), 1)
        os.unlink(os.path.join(self.proj, ".mcp.json"))
        with open(self.cfg, "w", encoding="utf-8") as fh:
            json.dump({"mcpServers": {"plugin_issue-tracker_tracker": {}},
                       "projects": {self.proj: {"mcpServers": {"plugin issue-tracker tracker": {}}}}}, fh)
        self.assertEqual(len(self.hits()), 2)                                                  # 사용자 범위 + 이 폴더 범위
        m = self.write(os.path.join(self.tmp, "managed.json"), ["plugin_issue-tracker_tracker"])
        os.unlink(self.cfg)
        self.assertEqual(len(self.hits(managed=(m,))), 1)

    def test_only_the_claude_process_is_read(self):
        self.assertTrue(ic._looks_like_claude(["claude", "-p"]))
        self.assertTrue(ic._looks_like_claude(["/opt/x/bin/claude.exe", "--mcp-config", "a"]))
        self.assertTrue(ic._looks_like_claude(["node", "/usr/lib/node_modules/@anthropic-ai/claude-code/cli.js"]))
        # 팀원 배포 준비 검증 R: 판번호 붙은 이름 · node 옵션 뒤 cli.js · 실행 파일 자리만 claude 인 경우도 claude 다
        self.assertTrue(ic._looks_like_claude(["claude-2.1.322", "--mcp-config", "a"]))
        self.assertTrue(ic._looks_like_claude(["/u/.local/share/claude/versions/2.1.322", "-p"]))
        self.assertTrue(ic._looks_like_claude(["node", "--no-warnings", "/x/claude-code/cli.js", "--mcp-config", "a"]))
        self.assertTrue(ic._looks_like_claude(["2.1.322", "-p"], exe="/u/.local/bin/claude"))
        for w in (["/bin/zsh", "-c", "claude --mcp-config x"], ["/bin/sh", "-c", "python3 hook.py"], ["python3", "claude"],
                  ["claudette"], ["node", "/x/app.js", "claude"], ["python3", "/x/claude-code/cli.js"], []):
            self.assertFalse(ic._looks_like_claude(w), w)

    def test_other_names_and_other_folders_do_not_count(self):
        f = self.write(os.path.join(self.tmp, "launch.json"), ["tracker", "issue-tracker", "plugin_issue-tracker_tracker2",
                                                               "plugin_issue_tracker_tracker"])
        self.write(os.path.join(self.proj, ".mcp.json"), ["tracker"])
        self.write(os.path.join(self.tmp, ".mcp.json"), ["gbrain"])                     # 위 폴더의 다른 이름 서버
        with open(self.cfg, "w", encoding="utf-8") as fh:
            json.dump({"mcpServers": {"gbrain": {}},
                       "projects": {"/somewhere/else": {"mcpServers": {"plugin_issue-tracker_tracker": {}}},
                                    os.path.join(self.proj, "child"): {"mcpServers": {"plugin_issue-tracker_tracker": {}}}}}, fh)
        other = self.plugin(os.path.join(self.tmp, "plugins", "tracker-ui"), "tracker-ui")
        self.assertEqual(self.hits(argv=["claude", "--mcp-config", f, "--plugin-dir", other]), [])
        self.assertEqual(ic.norm_server("plugin:issue-tracker:tracker"), "plugin_issue-tracker_tracker")

    def plugin(self, path, name=None):
        os.makedirs(os.path.join(path, ".claude-plugin"), exist_ok=True)
        if name is not None:
            with open(os.path.join(path, ".claude-plugin", "plugin.json"), "w", encoding="utf-8") as fh:
                json.dump({"name": name}, fh)
        return path

    def test_parent_folders_up_to_the_top_are_checked(self):
        """팀원 배포 준비 검증 R-x10: Claude Code 는 위 폴더의 .mcp.json 도 읽는다(그 서버 호출이 자동 허용됐다).
        이 폴더에서 맨 위까지 올라가며 본다 — .git 경계에서도 멈추지 않는다(Claude Code 가 어디서 멈추는지 확인 못 함)."""
        deep = os.path.join(self.tmp, "office", "repo", "work")
        os.makedirs(os.path.join(self.tmp, "office", "repo", ".git"))
        os.makedirs(deep)
        self.assertEqual(self.hits(project_dir=deep), [])
        top = self.write(os.path.join(self.tmp, "office", ".mcp.json"), ["plugin_issue-tracker_tracker"])
        got = self.hits(project_dir=deep)
        self.assertEqual(len(got), 1)
        self.assertIn(top, got[0])
        os.unlink(top)
        launch = os.path.join(self.tmp, "launch-here")                                  # claude 가 실제로 선 폴더 쪽 위도 본다
        os.makedirs(launch)
        self.write(os.path.join(launch, ".mcp.json"), ["plugin_issue-tracker_tracker"])
        self.assertEqual(len(self.hits(project_dir=deep, cwd=launch)), 1)

    def test_config_that_exists_but_cannot_be_read_counts(self):
        """못 읽은 설정은 막는 쪽(팀원 배포 준비 지시): 위 폴더 .mcp.json · 사용자 설정 · 관리자 설정이 있는데 깨져 있으면 센다.
        없는 파일은 안 센다(설정이 없는 것이 보통)."""
        deep = os.path.join(self.tmp, "up", "work")
        os.makedirs(deep)
        self.assertEqual(self.hits(project_dir=deep, managed=(os.path.join(self.tmp, "없는 관리자.json"),)), [])
        with open(os.path.join(self.tmp, "up", ".mcp.json"), "w", encoding="utf-8") as fh:
            fh.write("{ 깨진")
        self.assertEqual(len(self.hits(project_dir=deep)), 1)
        os.unlink(os.path.join(self.tmp, "up", ".mcp.json"))
        with open(self.cfg, "w", encoding="utf-8") as fh:
            fh.write("{ 깨진")
        self.assertEqual(len(self.hits(project_dir=deep)), 1)
        os.unlink(self.cfg)
        bad = os.path.join(self.tmp, "managed.json")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("[")
        self.assertEqual(len(self.hits(project_dir=deep, managed=(bad,))), 1)

    def test_user_config_entry_for_a_parent_folder_counts(self):
        deep = os.path.join(self.proj, "a", "b")
        os.makedirs(deep)
        with open(self.cfg, "w", encoding="utf-8") as fh:
            json.dump({"projects": {self.proj: {"mcpServers": {"plugin_issue-tracker_tracker": {}}}}}, fh)
        self.assertEqual(len(self.hits(project_dir=deep)), 1)

    def test_launch_words_are_read_exactly(self):
        """낱말 경계 그대로 읽으므로 공백 든 경로·공백 든 JSON·프롬프트 속 낱말을 잘못 막지 않는다(검증 ax4 거짓 끔 3가지)."""
        os.makedirs(os.path.join(self.tmp, "with space"))
        spaced = self.write(os.path.join(self.tmp, "with space", "inn.json"), ["other"])
        self.assertEqual(self.hits(argv=["claude", "--mcp-config", spaced, "-p", "hi"]), [])
        self.assertEqual(self.hits(argv=["claude", "--mcp-config", json.dumps({"mcpServers": {"other": {}}}), "-p", "hi"]), [])
        self.assertEqual(self.hits(argv=["claude", "-p", "--mcp-config 옵션이 뭐야"]), [])
        self.assertEqual(len(self.hits(argv=["claude", "--mcp-config",
                                             json.dumps({"mcpServers": {"plugin_issue-tracker_tracker": {}}})])), 1)
        deep = '{"a":' * 5000 + "1" + "}" * 5000                                   # 너무 깊은 JSON 글도 예외 없이 「못 읽음」
        self.assertEqual(self.hits(argv=["claude", "--mcp-config", deep]), ["--mcp-config(읽지 못함)"])

    def test_every_file_after_one_mcp_config_is_read(self):
        """--mcp-config 는 뒤의 파일을 여러 개 받는다(claude 가 전부 읽는다 · 실측). 첫 파일만 보면 둘째 자리의 가짜를 놓친다
        (팀원 배포 준비 검증 변이 m18 이 살아남았던 자리)."""
        inn = self.write(os.path.join(self.tmp, "inn.json"), ["other"])
        imp = self.write(os.path.join(self.tmp, "imp.json"), ["plugin_issue-tracker_tracker"])
        self.assertEqual(self.hits(argv=["claude", "--mcp-config", inn, "-p", "hi"]), [])
        self.assertEqual(len(self.hits(argv=["claude", "--mcp-config", inn, imp, "-p", "hi"])), 1)
        self.assertEqual(len(self.hits(argv=["claude", "--mcp-config", inn, inn, imp])), 1)
        self.assertEqual(len(self.hits(argv=["claude", "-p", "--mcp-config", inn, "--mcp-config", imp])), 1)

    def test_relative_config_is_read_from_the_claude_folder(self):
        launch = os.path.join(self.tmp, "launch")
        os.makedirs(launch)
        self.write(os.path.join(launch, "inn.json"), ["other"])
        self.write(os.path.join(launch, "imp.json"), ["plugin_issue-tracker_tracker"])
        self.assertEqual(self.hits(argv=["claude", "--mcp-config", "./inn.json"], cwd=launch), [])
        self.assertEqual(len(self.hits(argv=["claude", "--mcp-config", "imp.json"], cwd=launch)), 1)
        # 못 읽은 설정은 막는 쪽: 자리를 모르거나(작업 폴더 모름) 없어진 파일(claude 는 없는 파일이면 시작하지 않는다 — 실측)
        self.assertEqual(len(self.hits(argv=["claude", "--mcp-config", "./inn.json"], cwd=None)), 1)
        self.assertEqual(len(self.hits(argv=["claude", "--mcp-config", "./gone.json"], cwd=launch)), 1)

    def test_another_plugin_with_the_same_name(self):
        """이름이 issue-tracker 인 다른 플러그인은 서버 tracker 로 같은 도구 이름을 낼 수 있다 — 자기 폴더만 빼고 센다."""
        mine = self.plugin(os.path.join(self.tmp, "mine", "issue-tracker"), "issue-tracker")
        self.assertEqual(self.hits(argv=["claude", "--plugin-dir", mine], own_root=mine), [])
        self.assertEqual(self.hits(argv=["claude", "--plugin-dir=" + mine + "/"], own_root=mine), [])
        twin = self.plugin(os.path.join(self.tmp, "other", "issue-tracker"), "issue-tracker")
        self.assertEqual(len(self.hits(argv=["claude", "--plugin-dir", twin], own_root=mine)), 1)
        renamed = self.plugin(os.path.join(self.tmp, "other", "foo"), "issue-tracker")        # 폴더 이름이 달라도 이름표가 같으면
        self.assertEqual(len(self.hits(argv=["claude", "--plugin-dir", renamed], own_root=mine)), 1)
        bare = self.plugin(os.path.join(self.tmp, "bare", "issue-tracker"))                   # 이름표 없으면 폴더 이름
        self.assertEqual(len(self.hits(argv=["claude", "--plugin-dir", bare], own_root=mine)), 1)
        shelf = os.path.join(self.tmp, "shelf")                                                # 플러그인 여러 개 든 폴더
        self.plugin(os.path.join(shelf, "a-plugin"), "a-plugin")
        self.plugin(os.path.join(shelf, "issue-tracker"), "issue-tracker")
        self.assertEqual(len(self.hits(argv=["claude", "--plugin-dir", shelf], own_root=mine)), 1)
        self.assertEqual(len(self.hits(argv=["claude", "--plugin-dir", "other/issue-tracker"], cwd=self.tmp, own_root=mine)), 1)
        # 못 읽은 것은 막는 쪽: 없는 폴더 · 묶음 파일을 못 읽음 · 주소로 받은 플러그인
        self.assertEqual(len(self.hits(argv=["claude", "--plugin-dir", os.path.join(self.tmp, "nope")], own_root=mine)), 1)
        self.assertEqual(len(self.hits(argv=["claude", "--plugin-url", "https://example.invalid/p.zip"], own_root=mine)), 1)


class DataFolder(unittest.TestCase):
    """팀원 배포 준비 크리티컬(실제 GitHub 장터 설치): 훅은 Claude Code 가 준 CLAUDE_PLUGIN_DATA
    (<설정>/plugins/data/issue-tracker-claude-issue-tracker)에, 도구 서버는 .mcp.json env 칸이 풀리지 않은
    ${CLAUDE_PLUGIN_DATA} 로 덮어써 기본 이름(issue-tracker-inline)에 써서 잊힘 알림이 안 떴다(실측 s8 E1-A).
    --plugin-dir 시험만 해서 기본 이름이 우연히 같아 못 잡았다. 값이 없거나 풀리지 않았으면 설치본 자리에서
    Claude Code 와 같은 이름을 계산한다."""

    def setUp(self):
        self.tmp = support.tmpdir("it-data-", self)
        self.cfg = os.path.join(self.tmp, "cfg")
        self.root = os.path.join(self.cfg, "plugins", "cache", "claude-issue-tracker", "issue-tracker", "b151e7e")
        os.makedirs(self.root)
        self.want = os.path.realpath(os.path.join(self.cfg, "plugins", "data", "issue-tracker-claude-issue-tracker"))

    def store(self, name, n_issues, **kw):
        d = os.path.join(self.cfg, "plugins", "data", name)
        st = ic.Store(d)
        with st.tx() as db:
            for i in range(n_issues):
                ic.new_issue(db, "%s 일 %d" % (name, i), dt.datetime(2026, 11, 1, 3, tzinfo=UTC), proj="work")
            db.update(kw)
        return d

    def test_installed_copy_computes_the_name_claude_code_uses(self):
        self.assertEqual(ic.plugin_data_from_root(self.root), self.want)
        odd = os.path.join(self.cfg, "plugins", "cache", "my.team mkt", "issue-tracker", "1.0.0")
        os.makedirs(odd)
        self.assertEqual(os.path.basename(ic.plugin_data_from_root(odd)), "issue-tracker-my-team-mkt")
        for not_installed in (os.path.join(self.tmp, "dev", "issue-tracker"), os.path.join(self.cfg, "plugins", "cache"),
                              os.path.join(self.cfg, "plugins", "cache", "claude-issue-tracker"), None, ""):
            self.assertIsNone(ic.plugin_data_from_root(not_installed), not_installed)

    def test_installed_copy_wins_over_the_most_recent_guess(self):
        """풀리지 않은 ${…} · 값 없음(터미널 명령)이면 설치본 자리 계산 → 더 최근에 바뀐 다른 기록(inline)이 있어도 그쪽으로 안 간다."""
        self.store("issue-tracker-inline", 2)
        for env in ({"CLAUDE_PLUGIN_DATA": "${CLAUDE_PLUGIN_DATA}", "CLAUDE_CONFIG_DIR": self.cfg},
                    {"CLAUDE_CONFIG_DIR": self.cfg}, {"CLAUDE_PLUGIN_DATA": "  ", "CLAUDE_CONFIG_DIR": self.cfg}):
            self.assertEqual(os.path.realpath(ic.resolve_data_dir(env, root=self.root)), self.want, env)
        self.assertEqual(ic.resolve_data_dir({"CLAUDE_PLUGIN_DATA": "/x/given"}, root=self.root), "/x/given")   # Claude Code 값이 먼저
        self.assertEqual(ic.resolve_data_dir({"ISSUE_TRACKER_DATA": "/x/mine", "CLAUDE_PLUGIN_DATA": "/x/given"}, root=self.root), "/x/mine")
        dev = os.path.join(self.tmp, "dev", "issue-tracker")                      # 설치본이 아니면 예전대로(가장 최근 기록)
        self.assertEqual(ic.resolve_data_dir({"CLAUDE_CONFIG_DIR": self.cfg}, root=dev),
                         os.path.join(self.cfg, "plugins", "data", "issue-tracker-inline"))

    def test_other_records_and_moving_them_in(self):
        """갈려 쓰인 기록을 잃지 않게: 지금 기록에 이슈가 없을 때만 다른 자리의 이슈를 옮겨 온다(원본 파일은 안 건드림)."""
        here = self.store("issue-tracker-claude-issue-tracker", 0, welcomed="2026-11-30T06:30:21+00:00")
        other = self.store("issue-tracker-inline", 2)
        self.store("issue-tracker-empty", 0)
        bad = os.path.join(self.cfg, "plugins", "data", "issue-tracker-broken")
        os.makedirs(bad)
        open(os.path.join(bad, "issues.json"), "w", encoding="utf-8").write("{깨짐")
        self.assertEqual([(os.path.basename(d), n) for d, n in ic.other_stores(here)], [("issue-tracker-inline", 2)])
        self.assertEqual(ic.other_stores(other), [])                                       # 자기 자신은 「다른 기록」이 아니다
        src = open(os.path.join(other, "issues.json"), "rb").read()
        st = ic.Store(here)
        with st.tx() as db:
            self.assertEqual(ic.adopt_records(db, other, dt.datetime(2026, 11, 30, 3, tzinfo=UTC)), 2)
        db = st.load()
        self.assertEqual(sorted(i["code"] for i in db["issues"].values()), ["A", "B"])
        self.assertEqual(db["adopted"]["from"], "issue-tracker-inline")
        self.assertEqual(db["welcomed"], "2026-11-30T06:30:21+00:00")
        self.assertEqual(open(os.path.join(other, "issues.json"), "rb").read(), src)       # 원본 그대로
        with st.tx() as db:                                                                 # 번호는 이어진다
            it, _ = ic.new_issue(db, "옮긴 뒤 새 일", dt.datetime(2026, 11, 30, 4, tzinfo=UTC), proj="work")
        self.assertEqual(it["code"], "C")
        with self.assertRaises(ic.TrackerError):                                            # 이미 이슈가 있으면 안 옮긴다
            with st.tx() as db:
                ic.adopt_records(db, other, dt.datetime(2026, 11, 30, 5, tzinfo=UTC))
        self.assertEqual(len(st.load()["issues"]), 3)
        empty = ic.Store(self.store("issue-tracker-new", 0))
        for src_dir in (bad, os.path.join(self.tmp, "nowhere")):                            # 못 읽는 원본은 거절
            with self.assertRaises(ic.TrackerError):
                with empty.tx() as db:
                    ic.adopt_records(db, src_dir, dt.datetime(2026, 11, 30, 5, tzinfo=UTC))

    def test_moving_in_keeps_odd_issues_and_numbering(self):
        """번호 칸(seq·roots)이 없는 옛 꼴 원본이어도 새 번호가 겹치지 않고, 칸이 틀린 이슈도 버리지 않는다."""
        src = os.path.join(self.cfg, "plugins", "data", "issue-tracker-old")
        os.makedirs(src)
        good = {"n": 1, "code": "A", "title": "옛 일", "st": "진행", "pa": None, "proj": "work",
                "t0": "2026-11-01T03:00:00+00:00", "t1": "2026-11-01T03:00:00+00:00", "kids": 0}
        with open(os.path.join(src, "issues.json"), "w", encoding="utf-8") as fh:
            json.dump({"v": 1, "issues": {"1": good, "2": {"code": "B"}}}, fh, ensure_ascii=False)
        st = ic.Store(os.path.join(self.cfg, "plugins", "data", "issue-tracker-claude-issue-tracker"))
        with st.tx() as db:                    # 같은 묶음 안에서 바로 새 이슈를 만들어도(파일을 다시 읽지 않아도) 번호가 이어진다
            self.assertEqual(ic.adopt_records(db, src, dt.datetime(2026, 11, 30, 3, tzinfo=UTC)), 2)
            it, _ = ic.new_issue(db, "새 일", dt.datetime(2026, 11, 30, 4, tzinfo=UTC), proj="work")
        self.assertNotIn(it["code"], ("A", "B"))
        self.assertNotIn(it["n"], (1, 2))
        self.assertEqual(st.load()["issues"]["1"]["title"], "옛 일")                       # 멀쩡한 이슈는 그대로 쓰임
        raw = json.load(open(st.path, encoding="utf-8"))
        self.assertEqual(raw["issues"]["2"], {"code": "B"})                                 # 틀린 이슈도 파일에 남음


class PmFolder(unittest.TestCase):
    """팀원 배포 준비: 팀 공유본에는 PM 작업 방식 플러그인(pmcc-core)도 있다. 둘 다 「이슈」를 다루므로
    pmcc-core 의 PM 폴더에서는 이 추적기가 조용히 있는다. PM 폴더를 알아보는 규칙은 pmcc-core 와 같다
    (.pmcc/config.json 자리에 무엇이든 있으면 PM 폴더 · 위로 올라가며 찾되 .git 경계는 넘지 않는다)."""

    def test_pm_folder_is_found_the_same_way_as_pmcc_core(self):
        tmp = support.tmpdir("it-pm-", self)
        pm = os.path.join(tmp, "my-pm")
        os.makedirs(os.path.join(pm, ".pmcc"))
        self.assertIsNone(ic.pm_folder(pm))
        open(os.path.join(pm, ".pmcc", "config.json"), "w", encoding="utf-8").write("{}")
        self.assertEqual(ic.pm_folder(pm), os.path.abspath(pm))
        os.makedirs(os.path.join(pm, "notes", "deep"))
        self.assertEqual(ic.pm_folder(os.path.join(pm, "notes", "deep")), os.path.abspath(pm))
        os.makedirs(os.path.join(pm, "product", ".git"))                          # PM 폴더 안의 제품 저장소는 PM 폴더가 아니다
        os.makedirs(os.path.join(pm, "product", "src"))
        self.assertIsNone(ic.pm_folder(os.path.join(pm, "product", "src")))
        os.unlink(os.path.join(pm, ".pmcc", "config.json"))
        os.makedirs(os.path.join(pm, ".pmcc", "config.json"))                    # 설정 자리가 폴더여도 PM 폴더(pmcc-core 와 같게)
        self.assertEqual(ic.pm_folder(pm), os.path.abspath(pm))
        self.assertIsNone(ic.pm_folder(None))
        self.assertIsNone(ic.pm_folder(support.tmpdir("it-notpm-", self)))

    def test_pm_folder_refusal_looks_at_every_place_given(self):
        """PM 폴더에서는 이 추적기로 만들거나 바꾸지 않는다(팀원 배포 준비 검증 r5 · PMCC 이슈의 우회로가 되지 않게).
        폴더를 알려 주는 자리(CLAUDE_PROJECT_DIR · 작업 폴더)가 둘이면 하나라도 PM 폴더면 거절한다(막는 쪽)."""
        tmp = support.tmpdir("it-pm-", self)
        pm = os.path.join(tmp, "my-pm")
        os.makedirs(os.path.join(pm, ".pmcc"))
        open(os.path.join(pm, ".pmcc", "config.json"), "w", encoding="utf-8").write("{}")
        other = os.path.join(tmp, "work")
        os.makedirs(other)
        self.assertIsNone(ic.pm_refusal(other))
        self.assertIsNone(ic.pm_refusal(None, other))
        self.assertIsNone(ic.pm_refusal())
        for places in ((pm,), (other, pm), (pm, other), (None, pm), (os.path.join(pm, "notes"),)):
            text = ic.pm_refusal(*places)
            self.assertIsNotNone(text, places)
            self.assertIn("PMCC 이슈", text)
            self.assertIn("다른 길", text)                     # 모델이 터미널 명령 등으로 돌아가지 않게
            self.assertNotIn("—", text)                        # 사람에게도 보이는 글 · 줄표 없음


class ProcessWords(unittest.TestCase):
    """띄운 명령은 낱말 경계 그대로 읽는다(ps 는 낱말을 공백으로 이어 붙여 경계를 잃는다 — 검증 ax4 거짓 끔의 원인)."""

    @support.posix_only("/bin/sh 바로가기로 띄운 프로세스의 명령줄을 맥·리눅스 방법으로 읽는다(윈도우는 명령줄을 읽지 않음 · 설계)")
    def test_words_parent_and_folder_of_a_process(self):
        tmp = support.tmpdir("it-proc-", self)
        where = os.path.join(tmp, "작업 폴더")
        os.makedirs(where)
        fake = os.path.join(tmp, "claude")
        os.symlink("/bin/sh", fake)
        words = [fake, "-c", "sleep 3; true", "claude", "--mcp-config", "/a b/c.json", "-p", "--mcp-config 옵션이 뭐야"]
        p = subprocess.Popen(words, cwd=where)
        try:
            got = None
            for _ in range(50):
                got = ic.proc_words(p.pid)
                if got and got[0] == fake:
                    break
                time.sleep(0.02)
            self.assertEqual(got, words)
            self.assertEqual(ic.proc_parent(p.pid), os.getpid())
            self.assertEqual(os.path.realpath(ic.proc_cwd(p.pid)), os.path.realpath(where))
        finally:
            p.kill()
            p.wait()
        self.assertIsNone(ic.proc_words(2 ** 22 + 12345))          # 없는 프로세스
        self.assertIsNone(ic.proc_parent(2 ** 22 + 12345))

    def test_launch_info_reads_only_the_near_claude_and_gives_up_when_unreadable(self):
        """팀원 배포 준비 검증 ⓑ: 못 찾거나 못 읽으면 None(부르는 쪽이 자동 허용을 끈다). 올라가는 단계는 3 — 멀리 있는 claude 는 이 훅을 띄운 claude 가 아니다."""
        from unittest import mock
        sh = ("/bin/sh", ["/bin/sh", "-c", "python3 hook.py PreToolUse || true"])
        cl = ("/x/bin/claude", ["claude", "--mcp-config", "/a b.json"])

        def chain(table, ppid=100):
            parents = {p: p + 1 for p in table}
            return (mock.patch.object(ic.os, "getppid", return_value=ppid),
                    mock.patch.object(ic, "_proc_args", side_effect=lambda pid: table.get(pid)),
                    mock.patch.object(ic, "proc_parent", side_effect=lambda pid: parents.get(pid)),
                    mock.patch.object(ic, "proc_cwd", return_value="/w"))

        def run(table, **kw):
            a, b, c, d = chain(table, **kw)
            with a, b, c, d:
                return ic.launch_info()
        got = run({100: sh, 101: cl})
        self.assertEqual((got["argv"], got["cwd"], got["pid"]), (cl[1], "/w", 101))
        self.assertIsNone(run({100: sh, 101: sh, 102: sh, 103: cl}))          # 셋 넘게 위
        self.assertIsNone(run({100: sh, 101: None, 102: cl}))                 # 가운데를 못 읽음 → 모름
        self.assertIsNone(run({100: sh}))                                    # 부모를 못 찾음
        self.assertIsNone(run({100: cl}, ppid=1))                            # 맨 위(1번)는 안 본다
        with mock.patch.object(ic, "_proc_args", return_value=None):
            self.assertIsNone(ic.launch_info())


class StoreFile(unittest.TestCase):
    def setUp(self):
        self.tmp = support.tmpdir("it-chk-", self)
        self.data = os.path.join(self.tmp, "data")

    def test_file_600_dir_700(self):
        st = ic.Store(self.data)
        with st.tx() as db:
            ic.new_issue(db, "a", T(1))
        support.assert_mode(self, st.path, 0o600)
        support.assert_mode(self, self.data, 0o700)
        self.assertEqual(st.load()["issues"]["1"]["title"], "a")

    def test_failed_transaction_writes_nothing(self):
        st = ic.Store(self.data)
        with st.tx() as db:
            ic.new_issue(db, "a", T(1))
        try:
            with st.tx() as db:
                ic.new_issue(db, "b", T(1))
                raise ic.TrackerError("중간 실패")
        except ic.TrackerError:
            pass
        self.assertEqual(len(st.load()["issues"]), 1)

    def test_lock_file_600(self):
        st = ic.Store(self.data)
        with st.tx() as db:
            ic.new_issue(db, "a", T(1))
        support.assert_mode(self, st.lock_path, 0o600)

    def test_broken_file_reports_where_the_original_went(self):
        """5단계: 깨진 파일을 조용히 새 설치처럼 쓰지 않는다 — 옮긴 자리를 돌려준다."""
        os.makedirs(self.data)
        with open(os.path.join(self.data, "issues.json"), "w", encoding="utf-8") as fh:
            fh.write('{"v":1,"issues":{"1":{"n":1')
        st = ic.Store(self.data)
        db, broken = st.load_checked()
        self.assertTrue(broken)
        self.assertEqual(st.backups(), [])
        with st.tx() as db:
            pass
        self.assertTrue(st.moved_aside and os.path.isfile(st.moved_aside), st.moved_aside)
        self.assertEqual(st.backups(), [st.moved_aside])
        self.assertEqual(open(st.moved_aside, encoding="utf-8").read(), '{"v":1,"issues":{"1":{"n":1')   # 원본 그대로
        self.assertFalse(st.load_checked()[1])

    def test_two_breaks_in_the_same_second_keep_both_originals(self):
        from unittest import mock

        class Frozen(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return dt.datetime(2026, 11, 30, 9, 0, 0)
        os.makedirs(self.data)
        st = ic.Store(self.data)
        with mock.patch.object(ic.dt, "datetime", Frozen):
            for body in ("{첫째 깨짐", "{둘째 깨짐"):
                with open(st.path, "w", encoding="utf-8") as fh:
                    fh.write(body)
                with st.tx():
                    pass
        self.assertEqual(sorted(open(b, encoding="utf-8").read() for b in st.backups()), ["{둘째 깨짐", "{첫째 깨짐"])

    def write_raw(self, obj):
        os.makedirs(self.data, exist_ok=True)
        with open(os.path.join(self.data, "issues.json"), "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False)

    def malformed(self):
        good = {"n": 1, "code": "A", "title": "진짜 이슈", "st": "진행", "pa": None, "proj": "p",
                "t0": "2026-11-01T03:00:00+00:00", "t1": "2026-11-01T03:00:00+00:00", "kids": 0}
        kid = dict(good, n=3, code="A-1", title="밑의 일", pa=1, st="보류", hold={"until": "parent", "t": good["t0"]})
        return {"v": 1, "seq": 4, "roots": 2, "welcomed": "x", "issues": {
            "1": good,
            "2": {"n": 2, "title": "칸 빠짐"},                               # 검증 5단계가 넣은 모양
            "3": kid,
            "4": dict(good, n=4, code="B", st="이상한 상태", hold="문자열")}}

    def test_one_malformed_issue_is_skipped_and_kept(self):
        """5단계: 칸이 빠진 이슈 하나로 전체가 멈추지 않는다 — 그 이슈만 건너뛰고, 파일에서는 지우지 않는다."""
        self.write_raw(self.malformed())
        st = ic.Store(self.data)
        db = st.load()
        self.assertEqual(sorted(db["issues"]), ["1", "3"])
        self.assertEqual(sorted(db["skipped"]), ["2", "4"])
        at = T(30)
        ic.classify(db, at)
        ic.tree_json(db, at)
        self.assertIn("진짜 이슈", ic.text_view(db, at))
        self.assertIn("진짜 이슈", ic.model_list(db, at, proj="p"))
        self.assertIn("진짜 이슈", ic.open_list_text(db, at, "p"))
        self.assertIn("진짜 이슈", ic.notice(db, at))
        with st.tx() as db:
            it, _ = ic.new_issue(db, "새 일", at, proj="p")
            self.assertEqual(it["n"], 5)                                      # 건너뛴 번호와 안 겹친다
            self.assertEqual(it["code"], "C")
            ic.new_issue(db, "새 서브", at, parent="A")
        raw = json.load(open(st.path, encoding="utf-8"))
        self.assertEqual(raw["issues"]["2"], {"n": 2, "title": "칸 빠짐"})     # 건너뛴 이슈는 그대로 남는다
        self.assertEqual(raw["issues"]["4"]["st"], "이상한 상태")
        self.assertNotIn("skipped", raw)
        self.assertEqual(ic.find(st.load(), "A-2")["title"], "새 서브")

    def test_counters_missing_are_rebuilt_without_reusing_codes(self):
        obj = self.malformed()
        del obj["seq"], obj["roots"]
        obj["issues"]["1"].pop("kids")
        self.write_raw(obj)
        st = ic.Store(self.data)
        with st.tx() as db:
            a, _ = ic.new_issue(db, "새 메인", T(2), proj="p")
            b, _ = ic.new_issue(db, "새 서브", T(2), parent="A")
        self.assertEqual((a["n"], a["code"]), (5, "C"))
        self.assertEqual(b["code"], "A-2")

    def test_old_session_records_are_dropped_on_write(self):
        obj = self.malformed()
        obj["focus"] = {"sess-1": {"n": [1], "t": "2026-11-01T03:00:00+00:00"}}
        self.write_raw(obj)
        st = ic.Store(self.data)
        with st.tx() as db:
            ic.new_issue(db, "x", T(2))
        self.assertNotIn("focus", json.load(open(st.path, encoding="utf-8")))

    def test_broken_file_is_kept_aside_not_lost(self):
        os.makedirs(self.data)
        with open(os.path.join(self.data, "issues.json"), "w", encoding="utf-8") as fh:
            fh.write("{깨짐")
        st = ic.Store(self.data)
        self.assertEqual(st.load()["issues"], {})
        with st.tx() as db:
            ic.new_issue(db, "a", T(1))
        kept = [f for f in os.listdir(self.data) if f.startswith("issues.json.broken")]
        self.assertEqual(len(kept), 1)

    def test_parallel_writers_do_not_lose_issues(self):
        code = ("import sys; sys.path.insert(0, %r); import issues_core as ic, datetime as dt\n"
                "st = ic.Store(%r)\n"
                "for i in range(25):\n"
                "    with st.tx() as db: ic.new_issue(db, 'w%%s-%%d' %% (sys.argv[1], i), dt.datetime.now(dt.timezone.utc))\n"
                ) % (os.path.join(PLUGIN, "lib"), self.data)
        ps = [subprocess.Popen([sys.executable, "-c", code, str(k)]) for k in range(4)]
        for p in ps:
            self.assertEqual(p.wait(timeout=60), 0)
        db = ic.Store(self.data).load()
        self.assertEqual(len(db["issues"]), 100)
        self.assertEqual(len({i["code"] for i in db["issues"].values()}), 100)

    def test_data_dir_resolution_order(self):
        env = {"ISSUE_TRACKER_DATA": "/x/explicit", "CLAUDE_PLUGIN_DATA": "/x/plugin"}
        self.assertEqual(ic.resolve_data_dir(env), "/x/explicit")
        self.assertEqual(ic.resolve_data_dir({"CLAUDE_PLUGIN_DATA": "/x/plugin"}), "/x/plugin")
        cfg = os.path.join(self.tmp, "cfg")
        d = os.path.join(cfg, "plugins", "data", "issue-tracker-team")
        os.makedirs(d)
        open(os.path.join(d, "issues.json"), "w", encoding="utf-8").write("{}")
        got = ic.resolve_data_dir({"CLAUDE_PLUGIN_DATA": "${CLAUDE_PLUGIN_DATA}", "CLAUDE_CONFIG_DIR": cfg})
        self.assertEqual(got, d)                               # 풀리지 않은 ${…} 는 버린다
        empty = os.path.join(self.tmp, "cfg2")
        self.assertEqual(ic.resolve_data_dir({"CLAUDE_CONFIG_DIR": empty}),
                         os.path.join(empty, "plugins", "data", "issue-tracker-inline"))

    def test_clock_override_for_experiments(self):
        self.assertEqual(ic.now({"ISSUE_TRACKER_NOW": "2026-12-20T03:00:00+00:00"}),
                         dt.datetime(2026, 12, 20, 3, tzinfo=UTC))
        self.assertLess(abs((ic.now({}) - dt.datetime.now(UTC)).total_seconds()), 5)

    def test_start_time_with_many_issues(self):
        """3단계 결함: 기록이 쌓이면 시작이 느려졌다(3,000세션 16.5초). 여기서는 이슈 5,000개로 잰다."""
        st = ic.Store(self.data)
        with st.tx() as db:
            for i in range(5000):
                ic.new_issue(db, "일 %d" % i, T(1), proj="p%d" % (i % 7))
        t0 = time.time()
        db = st.load()
        ic.notice(db, T(20))
        ic.open_list_text(db, T(20), proj="p1")
        took = time.time() - t0
        self.assertLess(took, 2.0, took)


if __name__ == "__main__":
    unittest.main()
