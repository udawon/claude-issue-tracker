"""닫을 때 하위 가르기 시험(2026-12-02 원님 확정).

원님 원문: 「추천대로 하되, 원님께 묻습니다가 아니라 사용자에게 묻습니다. 라고 해야지」 · 「맨 위 메인으로 가되 어디서 파생되었는지
보여주는 장치가 필요해」 · 「만들고 나서 한 줄로 알리는걸로」.

부모를 닫을 때 열린 하위는 Claude 가 먼저 셋 중 하나로 가른다(같이 끝냄 · 떼어 냄 · 부모 안 닫음). 애매한 것만 사용자에게 닫기 한 번에
한 번 묻고, 답을 받은 뒤 닫는다. 가른 결과는 한 줄로 알린다.

지킬 것:
  Rule        규칙 함수(sort_one · parent_outcome): Claude 판단이 있으면 그것 · 없으면 기본값(Claude 가 만든 하위이면서 보류였거나 만든 지
              1일 이상 = 같이 끝냄 · 사용자가 「나중에」로 남긴 서브 = 떼어 냄 · 그 밖 = 물음) · 사용자 하위·만든 사람 모름은 나이로 가르지 않음
  GoldCases   정답 세트 닫기 흐름 C01~C12(이름 없는 표 close_cases.json · 하위 93개 · 닫기 19번)를 규칙 함수에 넣어 맞는 비율 ·
              「사용자 하위를 묻지 않고 같이 끝냄이 틀린 것」 0 · 닫기 한 번에 묻는 횟수 1 이하 · bulk1050 표시 하위는 따로 셈
  CloseFlow   update_issue: subs 없이 = 가르기 표(아무것도 안 바뀜) · 하위마다 다른 가름을 한 번에(close · detach · keep · ask) ·
              애매한 것이 있으면 물음 한 줄(닫기 한 번에 하나 · 아무것도 안 바뀜) · 하나라도 keep 이면 부모 안 닫음(아무것도 안 바뀜) ·
              다 갈리면 한꺼번에 처리하고 한 줄 알림 · 떼어 낸 하위는 맨 위로 「(부모에서 파생)」 · 아래 열린 일까지 기본값을 본다
  MadeBy      만든 까닭 칸(by): 사용자 요청 user · Claude 가 찾음 claude · 옛 이슈·모르는 값은 모름(R4 를 쓰지 않음)
  Texts       규칙의 핵심이 도구 설명(issue_update · issue_new)과 도구 결과 글에 실림(앱 일반 대화는 서버 안내문이 모델에 안 가고 도구 설명만
              읽힌다 — 12/1 실측 · 들었음) · 안내문 4번 · 설명서 · 처음 안내가 같은 규칙 · 「원님」이 아니라 「사용자」
  Entries     도구 서버(표 · JSON 글 · auto · 옛 close/detach)와 터미널 명령(--sub · --subs auto · --by)이 같은 길
"""
import datetime as dt
import json
import os
import random
import subprocess
import sys
import unittest

import support  # noqa: E402  임시 폴더는 여기서만(시험이 끝나면 지움)

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "lib", "connect"))

import issues_core as ic  # noqa: E402

SERVER = os.path.join(PLUGIN, "mcp", "server.py")
CLI = os.path.join(PLUGIN, "bin", "issue-tracker")
PY = sys.executable
AT = ic.parse_t("2026-12-02T03:00:00+00:00")


def days_ago(n):
    return AT - dt.timedelta(days=n)


class Rule(unittest.TestCase):
    def test_claude_made_and_held_or_a_day_old_closes_together(self):
        self.assertEqual(ic.sort_one("claude", True, 0.1), ("close", "r4"))
        self.assertEqual(ic.sort_one("claude", False, 1.0), ("close", "r4"))
        self.assertEqual(ic.sort_one("claude", False, 0.99), ("ask", "unsure"))     # 이어서 한 7건이 모두 이 칸(대기 · 1일 안 됨)

    def test_user_or_unknown_subs_are_never_closed_by_age(self):
        for by in ("user", None):
            for held in (True, False):
                for age in (0.0, 1.0, 30.0, 400.0):
                    self.assertEqual(ic.sort_one(by, held, age), ("ask", "unsure"), (by, held, age))

    def test_a_sub_left_for_later_by_the_user_is_detached(self):
        self.assertEqual(ic.sort_one("user", True, 5.0, later=True), ("detach", "later"))
        self.assertEqual(ic.sort_one(None, True, 5.0, later=True), ("detach", "later"))      # 옛 「나중에」 서브(사용자 답으로만 생김)
        self.assertEqual(ic.sort_one("claude", True, 0.1, later=True), ("close", "r4"))    # Claude 가 만든 보류는 R4

    def test_claudes_judgement_wins_over_the_default(self):
        self.assertEqual(ic.sort_one("claude", True, 9.0, given="keep"), ("keep", "given"))
        self.assertEqual(ic.sort_one("claude", True, 9.0, given="ask"), ("ask", "given"))
        self.assertEqual(ic.sort_one("user", False, 0.0, given="close"), ("close", "given"))
        self.assertEqual(ic.sort_one("user", False, 0.0, given="detach"), ("detach", "given"))
        self.assertEqual(ic.sort_one("user", False, 0.0, given="nonsense"), ("ask", "unsure"))

    def test_parent_keep_beats_ask_beats_close(self):
        self.assertEqual(ic.parent_outcome(["close", "detach", "keep", "ask"]), "keep")
        self.assertEqual(ic.parent_outcome(["close", "ask", "detach"]), "ask")
        self.assertEqual(ic.parent_outcome(["close", "detach"]), "close")


class GoldCases(unittest.TestCase):
    """정답 세트(ISS-2026-12-02-tracker-auto-structure 3단계)의 닫기 흐름을 이름 없이 옮긴 표로 규칙 함수를 잰다.
    두 번 잰다: ① 기계 칸만(만든 사람 · 보류 · 나이 — Claude 판단 없음) ② 닫는 순간 대화로 알 수 있던 Claude 판단(hint)을 넣고.
    ② 의 판단 칸은 정답을 보고 매긴 것이라 순환 위험이 있다 — ① 이 바닥값이다."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(HERE, "close_cases.json"), encoding="utf-8") as fh:
            cls.rows = json.load(fh)["rows"]

    def run_rule(self, with_hint):
        out = []
        for r in self.rows:
            v, why = ic.sort_one(r["by"], r["held"], r["age"], given=r["hint"] if with_hint else None)
            gold = {"keep_parent": "keep"}.get(r["gold"], r["gold"])
            acc = [{"keep_parent": "keep"}.get(a, a) for a in r["accept"]]
            out.append(dict(r, got=v, ok=(v == gold or v in acc)))
        return out

    def closes(self, got):
        by = {}
        for r in got:
            by.setdefault((r["flow"], r["close"]), []).append(r)
        return by

    def score(self, with_hint):
        got = self.run_rule(with_hint)
        main = [r for r in got if "bulk1050" not in r["flags"]]
        bulk = [r for r in got if "bulk1050" in r["flags"]]
        heavy = [r for r in got if r["made"] == "user" and r["got"] == "close" and r["hint"] is None]
        wrong_close = [r for r in got if r["got"] == "close" and not r["ok"] and r["made"] in ("user", "pm")]
        asks = {k: int(ic.parent_outcome(x["got"] for x in v) == "ask") for k, v in self.closes(got).items()}
        parent = {k: (ic.parent_outcome(x["got"] for x in v), v[0]["parent_gold"]) for k, v in self.closes(got).items()}
        return {"all": (sum(r["ok"] for r in got), len(got)), "main": (sum(r["ok"] for r in main), len(main)),
                "bulk": (sum(r["ok"] for r in bulk), len(bulk)), "heavy": len(heavy), "wrong_close": len(wrong_close),
                "max_asks": max(asks.values()), "parent": (sum(a == b for a, b in parent.values()), len(parent)),
                "miss": [(r["flow"], r["close"], r["sub"], r["got"], r["gold"]) for r in got if not r["ok"]]}

    def test_the_table_is_the_gold_set(self):
        self.assertEqual(len(self.rows), 93)
        self.assertEqual(len(self.closes(self.rows)), 19)
        self.assertEqual(sorted({r["flow"] for r in self.rows}), ["C%02d" % i for i in range(1, 13)])

    def test_machine_fields_only(self):
        s = self.score(False)
        self.assertGreaterEqual(s["all"][0], 80, s)                       # 80/93 (2026-12-02 · 판단 칸 없이)
        self.assertEqual(s["heavy"], 0, s)                                # 사용자 하위를 판단 없이 같이 끝냄 = 0
        self.assertEqual(s["wrong_close"], 0, s)                          # 사용자·PM 하위를 같이 끝냈는데 틀림 = 0
        self.assertLessEqual(s["max_asks"], 1, s)                         # 닫기 한 번에 묻는 횟수

    def test_with_claudes_judgement_at_close_time(self):
        s = self.score(True)
        self.assertGreaterEqual(s["all"][0], 90, s)                       # 90/93 (판단 칸 11개)
        self.assertEqual(s["wrong_close"], 0, s)
        self.assertLessEqual(s["max_asks"], 1, s)


def tree(spec):
    """spec = [(이름, 부모 이름|None, by, 보류?, 며칠 전)] → db. 맨 앞이 닫을 부모.
    부모가 엑스트라(3단)이거나 더 깊으면 이 판 전에 만든 깊은 나무로 만든다(지금 도구는 4단을 만들지 않는다 · 옛 기록 모양 그대로:
    부모 칸 · 「부모가 끝날 때까지」 보류 · 위 열린 이슈의 손댄 날). 닫기 규칙은 옛 깊은 나무에도 그대로 써야 한다."""
    db = ic.empty_db()
    for name, parent, by, held, ago in spec:
        p = ic.find(db, code(db, parent)) if parent else None
        if p is not None and ic.level_of(db, p) >= ic.MAX_LEVEL:
            it, _ = ic.new_issue(db, name.replace("-", " "), days_ago(ago), proj="p", later=held, name=name, by=by)
            support.legacy_attach(db, it, p)
            if held:
                it["hold"]["until"] = "parent"
            ic._touch_above(ic._open_ancestors(db, it), it["t0"])
        else:
            ic.new_issue(db, name.replace("-", " "), days_ago(ago), parent=parent, proj="p", later=held, name=name, by=by)
    return db


def code(db, name):
    return next(it["code"] for it in db["issues"].values() if it["code"].endswith("-" + name))


def states(db):
    return {it["code"].split("-", 2)[2]: (it["st"], it.get("pa") is None) for it in db["issues"].values()}


class CloseFlow(unittest.TestCase):
    def setUp(self):
        # 메인 + Claude 가 찾은 오래된 일(같이 끝냄) · 사용자가 시킨 일 둘(떼어 냄 / 애매)
        self.db = tree([("site-ui-fix", None, "user", False, 5),
                        ("contrast-check-old", "site-ui-fix", "claude", False, 3),
                        ("pay-error-fix", "site-ui-fix", "user", False, 2),
                        ("mypage-copy", "site-ui-fix", "user", False, 2)])
        self.p = code(self.db, "site-ui-fix")
        self.before = json.dumps(self.db, sort_keys=True)

    def unchanged(self):
        self.assertEqual(json.dumps(self.db, sort_keys=True), self.before)

    def test_closing_without_subs_returns_the_sorting_sheet_and_changes_nothing(self):
        with self.assertRaises(ic.NeedsDecision) as cm:
            ic.update_issue(self.db, self.p, AT, status=ic.ST_DONE)
        e = cm.exception
        self.assertEqual(e.kind, "sort")
        self.unchanged()
        text = str(e)
        for name in ("contrast-check-old", "pay-error-fix", "mypage-copy"):
            self.assertIn(code(self.db, name), text)
        self.assertIn("사용자에게 바로 묻지", text)
        self.assertIn("Claude 가 찾은 일", text)
        self.assertIn("사용자가 만든 일", text)
        for word in ("close", "detach", "keep", "subs", "기본값", "에서 파생"):
            self.assertIn(word, text)
        self.assertNotIn("원님", text)
        self.assertEqual(sorted(x[1] for x in e.plan), ["ask", "ask", "close"])

    def test_one_question_for_all_unclear_subs_and_nothing_changes(self):
        with self.assertRaises(ic.NeedsDecision) as cm:
            ic.update_issue(self.db, self.p, AT, status=ic.ST_DONE, subs={code(self.db, "pay-error-fix"): "detach"})
        e = cm.exception
        self.assertEqual(e.kind, "ask")
        self.unchanged()
        text = str(e)
        q = [ln for ln in text.splitlines() if "같이 끝낼까요, 따로 둘까요?" in ln]
        self.assertEqual(len(q), 1, text)                                 # 닫기 한 번에 물음 한 줄
        self.assertTrue(q[0].startswith("[이슈] "), q)
        self.assertIn("mypage-copy", q[0])
        self.assertNotIn("pay-error-fix 「", q[0])                       # 확실한 하위는 묻지 않는다
        self.assertNotIn("contrast-check-old 「", q[0])
        self.assertIn("사용자에게", text)
        self.assertNotIn("원님", text)
        self.assertIn(code(self.db, "pay-error-fix"), text)               # 다시 부를 때 넣을 값(이번에 준 판단)

    def test_several_unclear_subs_are_asked_together_in_one_line(self):
        with self.assertRaises(ic.NeedsDecision) as cm:
            ic.update_issue(self.db, self.p, AT, status=ic.ST_DONE, subs="auto")
        q = [ln for ln in str(cm.exception).splitlines() if "같이 끝낼까요, 따로 둘까요?" in ln]
        self.assertEqual(len(q), 1, str(cm.exception))
        self.assertIn("pay-error-fix 「", q[0])
        self.assertIn("mypage-copy 「", q[0])
        self.assertIn("(그 밖에 같이 끝냄 1: %s)" % code(self.db, "contrast-check-old"), q[0])   # 같이 끝낼 것도 이름으로
        self.unchanged()

    def test_after_the_answer_everything_is_applied_at_once_and_told_in_one_line(self):
        rep = {}
        it, ch = ic.update_issue(self.db, self.p, AT, status=ic.ST_DONE, report=rep,
                                 subs={code(self.db, "pay-error-fix"): "detach", code(self.db, "mypage-copy"): "close"})
        self.assertEqual(states(self.db), {"site-ui-fix": ("끝남", True), "contrast-check-old": ("끝남", False),
                                           "pay-error-fix": ("진행", True), "mypage-copy": ("끝남", False)})
        pay = ic.find(self.db, code(self.db, "pay-error-fix"))
        self.assertEqual(ic.detached_from(pay), self.p)
        self.assertIn("(%s에서 파생)" % self.p, ic.model_list(self.db, AT, proj="p"))
        line, c = rep["line"], lambda n: code(self.db, n)
        self.assertEqual(len(line.splitlines()), 1)
        self.assertTrue(line.startswith("[이슈] %s " % self.p), line)       # 목록과 같은 전체 번호(반증 ㉰)
        self.assertIn("끝남", line)
        self.assertIn("같이 끝냄 2(%s · %s)" % (c("contrast-check-old"), c("mypage-copy")), line)
        self.assertIn("떼어 냄 1(%s → 맨 위 이슈 「(%s에서 파생)」)" % (c("pay-error-fix"), self.p), line)
        self.assertIn("되돌리려면", line)
        self.assertEqual(sorted(rep["closed"]), sorted([code(self.db, "contrast-check-old"), code(self.db, "mypage-copy")]))
        self.assertEqual(rep["detached"], [code(self.db, "pay-error-fix")])

    def test_the_line_shows_the_new_title_when_the_same_call_renames(self):
        rep = {}
        ic.update_issue(self.db, self.p, AT, status=ic.ST_DONE, title="사이트 화면 고치기", subs="close", report=rep)
        self.assertIn("「사이트 화면 고치기」 끝남", rep["line"])

    def test_the_sorting_sheet_example_does_not_lean_to_one_choice(self):
        with self.assertRaises(ic.NeedsDecision) as cm:
            ic.update_issue(self.db, self.p, AT, status=ic.ST_DONE)
        ex = [ln for ln in str(cm.exception).splitlines() if ln.startswith("다시 부르기 예")][0]
        self.assertIn('"<close|detach|keep>"', ex)

    def test_keep_leaves_the_parent_open_and_changes_nothing(self):
        with self.assertRaises(ic.NeedsDecision) as cm:
            ic.update_issue(self.db, self.p, AT, status=ic.ST_DONE,
                            subs={code(self.db, "mypage-copy"): "keep", code(self.db, "pay-error-fix"): "ask"})
        self.assertEqual(cm.exception.kind, "keep")
        self.unchanged()
        line = [ln for ln in str(cm.exception).splitlines() if ln.startswith("[이슈] ")]
        self.assertEqual(len(line), 1)
        self.assertIn("안 닫았습니다", line[0])
        self.assertIn("mypage-copy", line[0])
        self.assertNotIn("같이 끝낼까요", str(cm.exception))             # 부모를 안 닫으니 묻지도 않는다

    def test_auto_closes_when_every_sub_is_a_stale_claude_find(self):
        db = tree([("main-work", None, "user", False, 9), ("found-one", "main-work", "claude", True, 0),
                   ("found-two", "main-work", "claude", False, 2)])
        rep = {}
        ic.update_issue(db, code(db, "main-work"), AT, status=ic.ST_DONE, subs="auto", report=rep)
        self.assertEqual({k: v[0] for k, v in states(db).items()}, {"main-work": "끝남", "found-one": "끝남", "found-two": "끝남"})
        self.assertIn("같이 끝냄 2", rep["line"])

    def test_a_claude_find_with_a_user_task_below_is_asked_not_closed(self):
        db = tree([("main-work", None, "user", False, 9), ("found-one", "main-work", "claude", False, 5),
                   ("user-step", "found-one", "user", False, 1)])
        with self.assertRaises(ic.NeedsDecision) as cm:
            ic.update_issue(db, code(db, "main-work"), AT, status=ic.ST_DONE, subs="auto")
        self.assertEqual(cm.exception.kind, "ask")
        self.assertEqual(states(db)["user-step"][0], "진행")

    def test_age_counts_from_creation_not_from_the_last_touch(self):
        """R4 의 「만든 지 1일」은 만든 날부터 센다(정답 세트를 그 기준으로 쟀다). 마지막 손댄 날로 바꾸면 묻는 쪽으로만 기울어
        위험하지 않지만, 잰 규칙과 달라지므로 시험이 붙든다(반증 v7 변이 f)."""
        db = tree([("main-work", None, "user", False, 9), ("found-one", "main-work", "claude", False, 3)])
        ic.update_issue(db, code(db, "found-one"), AT, title="찾은 일 오늘 손댐")       # 손댄 날 = 오늘
        ic.update_issue(db, code(db, "main-work"), AT, status=ic.ST_DONE, subs="auto")
        self.assertEqual(states(db)["found-one"][0], "끝남")

    def test_a_later_sub_by_the_user_is_detached_by_default(self):
        db = tree([("main-work", None, "user", False, 9), ("later-step", "main-work", "user", True, 4)])
        ic.update_issue(db, code(db, "main-work"), AT, status=ic.ST_DONE, subs="auto")
        self.assertEqual(states(db)["later-step"], ("보류", True))
        self.assertEqual(ic.find(db, code(db, "later-step"))["hold"]["sat"], ic.iso(AT))   # 기다리던 「메인 끝」이 채워짐

    def test_the_old_all_in_one_values_still_work_and_tell_one_line(self):
        rep = {}
        ic.update_issue(self.db, self.p, AT, status=ic.ST_CANCEL, subs="detach", report=rep)
        self.assertEqual([k for k, v in states(self.db).items() if v[1]], ["site-ui-fix", "contrast-check-old", "pay-error-fix",
                                                                           "mypage-copy"])
        self.assertIn("떼어 냄 3", rep["line"])
        self.assertIn("취소", rep["line"])

    def test_bad_keys_or_values_are_refused_and_change_nothing(self):
        """틀린 표는 물음(NeedsDecision)이 아니라 거절이다 — 모르는 번호를 조용히 넘기면 Claude 판단이 빠진 채 기본값으로 간다."""
        other, _ = ic.new_issue(self.db, "다른 메인", days_ago(1), proj="p", name="other-main", by="user")
        self.before = json.dumps(self.db, sort_keys=True)
        for subs in ({"no-such-issue": "close"}, {self.p: "close"}, {other["code"]: "close"},
                     {code(self.db, "mypage-copy"): "maybe"}, {code(self.db, "mypage-copy"): None}, "maybe", "{not json", "[1]"):
            with self.assertRaises(ic.TrackerError, msg=repr(subs)) as cm:
                ic.update_issue(self.db, self.p, AT, status=ic.ST_DONE, subs=subs)
            self.assertNotIsInstance(cm.exception, ic.NeedsDecision, repr(subs))
            self.unchanged()

    def test_a_json_text_table_is_read(self):
        ic.update_issue(self.db, self.p, AT, status=ic.ST_DONE, subs=json.dumps(
            {code(self.db, "pay-error-fix"): "detach", "mypage-copy": "close"}))
        self.assertEqual(states(self.db)["pay-error-fix"], ("진행", True))

    def test_random_trees_close_user_work_only_with_its_own_close_and_name_and_restore_everything(self):
        """가장 무거운 틀림 = 사용자 일이 말없이 닫힘. 깊은 나무 · 무작위 판단(아래 일 포함) · 「전부」 값까지:
        사용자·모름 일이 닫혔으면 그 번호에 close 가 있었거나 「전부 같이 끝내」의 바로 밑 일이다 · 닫힌 일은 모두 알림 줄에 번호가 있고
        개수가 맞다 · 떼어 낸 일의 출처 표시는 목록과 같다 · 부모를 다시 열면 닫힌 일이 모두 닫기 전 상태로 돌아온다."""
        rnd = random.Random(20261203)
        for case in range(400):
            spec = [("root-work", None, "user", False, 9)]
            for i in range(rnd.randint(1, 7)):
                parent = rnd.choice([x[0] for x in spec])
                spec.append(("node-x%d" % i, parent, rnd.choice(["user", "claude", None]), rnd.random() < 0.4,
                             rnd.choice([0, 0.5, 1, 3, 20])))
            db = tree(spec)
            root = code(db, "root-work")
            if rnd.random() < 0.3:
                subs = rnd.choice(["auto", "close", "detach"])
            else:
                subs = {code(db, x[0]): rnd.choice(["close", "detach", "close", "ask"]) for x in spec[1:] if rnd.random() < 0.7}
            before = {it["n"]: (it["st"], json.dumps(it.get("hold"), sort_keys=True)) for it in db["issues"].values()}
            tops = {it["n"] for it in ic._live_tops(db, ic.find(db, root)["n"])}
            rep = {}
            try:
                ic.update_issue(db, root, AT, status=ic.ST_DONE, subs=subs, report=rep)
            except ic.NeedsDecision:
                self.assertEqual({it["n"]: (it["st"], json.dumps(it.get("hold"), sort_keys=True)) for it in db["issues"].values()},
                                 before)
                continue
            closed = [it for it in db["issues"].values()
                      if before[it["n"]][0] not in ic.CLOSED and it["st"] in ic.CLOSED and it["code"] != root]
            for it in closed:
                if ic.made_by(it) != "claude":
                    ok = (isinstance(subs, dict) and subs.get(it["code"]) == "close") or (subs == "close" and it["n"] in tops)
                    self.assertTrue(ok, (case, spec, subs, it["code"]))
                self.assertIsNone(it.get("hold"))
                self.assertIn(it["code"], rep.get("line", ""), (case, spec, subs))
            if closed:
                self.assertRegex(rep["line"], r"같이 끝냄 %d\(" % len(closed))
            listing = ic.model_list(db, AT, proj="p", show_all=True)
            for c in rep.get("detached", []):
                mark = "(%s)" % ic.derived_text(ic.detached_from(ic.find(db, c)))
                self.assertIn(mark, listing)
                self.assertIn("「%s」" % mark, rep["line"])
            ic.update_issue(db, root, AT + dt.timedelta(hours=1), status=ic.ST_RUN)
            for it in closed:
                self.assertEqual((it["st"], json.dumps(it.get("hold"), sort_keys=True)), before[it["n"]], (case, spec, subs))

    def test_random_trees_never_close_a_user_or_unknown_sub_without_a_judgement(self):
        """가장 무거운 틀림 = 사용자 하위를 묻지 않고 닫음. 기본값(판단 없음)으로 닫힌 하위는 모두 Claude 가 만든 R4 여야 한다."""
        rnd = random.Random(20261202)
        for case in range(300):
            spec = [("root-work", None, "user", False, 9)]
            for i in range(rnd.randint(1, 6)):
                parent = rnd.choice([s[0] for s in spec])
                spec.append(("node-x%d" % i, parent, rnd.choice(["user", "claude", None]), rnd.random() < 0.4,
                             rnd.choice([0, 0.5, 1, 3, 20])))
            db = tree(spec)
            before = {it["n"]: it["st"] for it in db["issues"].values()}
            try:
                ic.update_issue(db, code(db, "root-work"), AT, status=ic.ST_DONE, subs="auto")
            except ic.NeedsDecision:
                self.assertEqual({it["n"]: it["st"] for it in db["issues"].values()}, before)
                continue
            for it in db["issues"].values():
                if before[it["n"]] not in ic.CLOSED and it["st"] in ic.CLOSED and it["code"] != code(db, "root-work"):
                    self.assertEqual(ic.made_by(it), "claude", (case, spec, it))
                    self.assertTrue(it.get("hold") is None)                 # 끝내며 보류 칸을 지움(그 전에 보류였어도)


def asked(testcase, db, parent, subs):
    """물음이 나오고 아무것도 안 바뀌었는지 보고 → (물음 줄, 도구 글 전체)."""
    before = json.dumps(db, sort_keys=True)
    with testcase.assertRaises(ic.NeedsDecision) as cm:
        ic.update_issue(db, parent, AT, status=ic.ST_DONE, subs=subs)
    testcase.assertEqual(cm.exception.kind, "ask", str(cm.exception))
    testcase.assertEqual(json.dumps(db, sort_keys=True), before)
    text = str(cm.exception)
    q = [ln for ln in text.splitlines() if "같이 끝낼까요, 따로 둘까요?" in ln]
    testcase.assertEqual(len(q), 1, text)
    return q[0], text


class BelowItems(unittest.TestCase):
    """반증 2026-12-02 ㉮ — 사용자 예시 꼴: 메인 → 팝업·마이페이지(사용자 서브) → 팝업 아래 레퍼런스·워크플로우(사용자 엑스트라).
    물음 줄과 알림 줄이 서브 아래 일을 말하지 않아 「같이 끝내」 한마디에 이름이 불리지 않은 일 2개까지 닫혔다.
    고른 방법: 아래 일도 일마다 가른다(판정 규칙 초안 §L 「서브·엑스트라마다」). 사용자 일은 그 번호에 close 가 있어야 닫히고,
    사람에게는 서브 묶음으로 묻는다(「팝업 디자인 개선(아래 2개 포함: …)」)."""

    def setUp(self):
        self.db = tree([("site-uiux-improve", None, "user", False, 3),
                        ("popup-design-improve", "site-uiux-improve", "user", False, 2),
                        ("mypage-design-improve", "site-uiux-improve", "user", False, 2),
                        ("popup-reference-collect", "popup-design-improve", "user", False, 2),
                        ("popup-workflow-map", "popup-design-improve", "user", False, 2)])
        self.p = code(self.db, "site-uiux-improve")
        self.c = lambda n: code(self.db, n)
        self.four = ("popup-design-improve", "mypage-design-improve", "popup-reference-collect", "popup-workflow-map")

    def test_the_question_names_every_item_below_the_subs_and_the_answer_template_has_them(self):
        q, text = asked(self, self.db, self.p, "auto")
        for n in self.four:
            self.assertIn(self.c(n), q)
        self.assertIn("%s 「popup design improve」(아래 2개 포함: " % self.c("popup-design-improve"), q)
        again = [ln for ln in text.splitlines() if ln.startswith("답을 받으면")][0]
        for n in self.four:
            self.assertIn(self.c(n), again)

    def test_closing_only_the_subs_asks_about_the_user_items_below_instead_of_closing_them(self):
        q, _ = asked(self, self.db, self.p, {self.c("popup-design-improve"): "close", self.c("mypage-design-improve"): "close"})
        self.assertIn(self.c("popup-reference-collect") + " 「", q)
        self.assertIn(self.c("popup-workflow-map") + " 「", q)
        self.assertIn("그 밖에 같이 끝냄 2: ", q)                       # 이미 가른 서브도 이름으로(닫힐 것 전부)

    def test_after_the_full_answer_the_line_names_and_counts_all_four(self):
        rep = {}
        ic.update_issue(self.db, self.p, AT, status=ic.ST_DONE, report=rep, subs={self.c(n): "close" for n in self.four})
        self.assertEqual({k: v[0] for k, v in states(self.db).items()}, {n: "끝남" for n in ("site-uiux-improve",) + self.four})
        line = rep["line"]
        self.assertIn("같이 끝냄 4(", line)
        for n in self.four:
            self.assertIn(self.c(n), line)
        self.assertIn("(아래 2개 포함: ", line)
        self.assertEqual(sorted(rep["closed"]), sorted(self.c(n) for n in self.four))

    def template(self, text):
        line = [ln for ln in text.splitlines() if ln.startswith("답을 받으면")][0]
        return json.loads(line.split("subs=", 1)[1].split(" (같이", 1)[0])

    def test_the_answer_template_carries_only_values_the_tool_takes(self):
        """반증 v8r ①: 아래 일에 먼저 판단을 주고 윗일을 물으면 다시 부르기 예에 follow·travel(도구가 안 받는 값)이 실렸다.
        예에는 받은 가름(close·detach·keep·ask)과 답 자리만 싣고, 그대로 채워 부르면 받아들여져야 한다."""
        ok = ("close", "detach", "keep", "ask")
        cases = [{self.c("popup-reference-collect"): "close"},                                   # 윗일(팝업)을 물음 → follow
                 {self.c("popup-design-improve"): "detach", self.c("popup-reference-collect"): "detach"}]   # 떼어 낸 윗일 밑 → travel
        for subs in cases:
            db = json.loads(json.dumps(self.db))
            _, text = asked(self, db, self.p, subs)
            tm = self.template(text)
            bad = [v for v in tm.values() if v not in ok and not v.startswith("<답")]
            self.assertEqual(bad, [], (subs, tm))
            filled = {k: ("close" if v.startswith("<답") else v) for k, v in tm.items()}
            ic.update_issue(db, self.p, AT, status=ic.ST_DONE, subs=filled)        # 거절 없이 받아들여진다
            self.assertEqual(ic.find(db, self.p)["st"], ic.ST_DONE)

    def test_detaching_a_sub_takes_its_items_below_along_and_says_so(self):
        rep = {}
        ic.update_issue(self.db, self.p, AT, status=ic.ST_DONE, report=rep,
                        subs={self.c("popup-design-improve"): "detach", self.c("popup-reference-collect"): "detach",
                              self.c("popup-workflow-map"): "detach", self.c("mypage-design-improve"): "close"})
        st = states(self.db)
        self.assertEqual(st["popup-design-improve"], ("진행", True))
        self.assertEqual(st["popup-reference-collect"], ("진행", False))      # 떼어 낸 서브 밑에 그대로
        self.assertEqual(ic.find(self.db, self.c("popup-reference-collect"))["pa"], ic.find(self.db, self.c("popup-design-improve"))["n"])
        self.assertIn("떼어 냄 1(%s(아래 2개 함께) → 맨 위 이슈 「(%s에서 파생)」)" % (self.c("popup-design-improve"), self.p), rep["line"])

    def test_claude_giving_close_to_its_own_find_still_asks_about_the_user_work_below(self):
        db = tree([("main-aa-work", None, "user", False, 5), ("cl-top-find", "main-aa-work", "claude", False, 4),
                   ("usr-mid-step", "cl-top-find", "user", False, 4), ("usr-leaf-step", "usr-mid-step", "user", False, 4)])
        q, _ = asked(self, db, code(db, "main-aa-work"), {code(db, "cl-top-find"): "close"})
        self.assertIn("%s 「usr mid step」(아래 1개 포함: %s" % (code(db, "usr-mid-step"), code(db, "usr-leaf-step")), q)
        self.assertIn("그 밖에 같이 끝냄 1: %s" % code(db, "cl-top-find"), q)

    def test_a_grandchild_can_be_sorted_by_its_own_number(self):
        db = tree([("main-aa-work", None, "user", False, 5), ("cl-top-find", "main-aa-work", "claude", False, 4),
                   ("usr-mid-step", "cl-top-find", "user", False, 4)])
        rep = {}
        ic.update_issue(db, code(db, "main-aa-work"), AT, status=ic.ST_DONE, report=rep,
                        subs={code(db, "cl-top-find"): "close", code(db, "usr-mid-step"): "detach"})
        self.assertEqual(states(db)["usr-mid-step"], ("진행", True))
        self.assertEqual(ic.detached_from(ic.find(db, code(db, "usr-mid-step"))), code(db, "cl-top-find"))
        self.assertIn("「(%s에서 파생)」" % code(db, "cl-top-find"), rep["line"])


class OldAllInOne(unittest.TestCase):
    """옛 subs="close"/"detach"(사용자가 「전부」라고 함)도 같은 기준: 닫을 것을 이름으로 알리고, 서브 아래 사용자 일은 말없이 닫지 않는다."""

    def test_close_all_asks_about_user_work_below_the_subs(self):
        db = tree([("main-aa-work", None, "user", False, 5), ("sub-one-work", "main-aa-work", "user", False, 4),
                   ("extra-one-work", "sub-one-work", None, False, 4)])
        q, text = asked(self, db, code(db, "main-aa-work"), "close")
        self.assertIn(code(db, "extra-one-work") + " 「", q)
        self.assertIn('"%s": "close"' % code(db, "sub-one-work"), text)        # 「전부」로 받은 서브는 다시 부를 때 그대로

    def test_close_all_with_only_claude_finds_below_closes_them_and_names_them(self):
        db = tree([("main-aa-work", None, "user", False, 5), ("sub-one-work", "main-aa-work", "user", False, 4),
                   ("found-below-work", "sub-one-work", "claude", False, 3)])
        rep = {}
        ic.update_issue(db, code(db, "main-aa-work"), AT, status=ic.ST_DONE, subs="close", report=rep)
        self.assertEqual(states(db)["found-below-work"][0], "끝남")
        self.assertIn("같이 끝냄 2(%s(아래 1개 포함: %s))" % (code(db, "sub-one-work"), code(db, "found-below-work")), rep["line"])

    def test_detach_all_names_every_lifted_sub_and_what_went_along(self):
        db = tree([("main-aa-work", None, "user", False, 5), ("sub-one-work", "main-aa-work", "user", False, 4),
                   ("extra-one-work", "sub-one-work", None, False, 4), ("sub-two-work", "main-aa-work", "claude", False, 4)])
        rep = {}
        ic.update_issue(db, code(db, "main-aa-work"), AT, status=ic.ST_DONE, subs="detach", report=rep)
        self.assertIn("떼어 냄 2(%s(아래 1개 함께) · %s → " % (code(db, "sub-one-work"), code(db, "sub-two-work")), rep["line"])
        self.assertEqual(states(db)["extra-one-work"], ("진행", False))


class Reopen(unittest.TestCase):
    """「다시 열어」는 그 닫기에서 같이 끝낸 것 전부를 닫기 전 상태로 되살린다(보류였으면 보류로 · 반증 ㉮)."""

    def setUp(self):
        self.db = tree([("main-aa-work", None, "user", False, 5), ("held-sub-work", "main-aa-work", "claude", True, 4),
                        ("run-sub-work", "main-aa-work", "user", False, 4), ("below-step-work", "run-sub-work", "user", False, 3),
                        ("keep-going-work", "main-aa-work", "user", False, 4)])
        self.c = lambda n: code(self.db, n)
        self.held_before = dict(ic.find(self.db, self.c("held-sub-work"))["hold"])
        ic.update_issue(self.db, self.c("main-aa-work"), AT, status=ic.ST_DONE,
                        subs={self.c("run-sub-work"): "close", self.c("below-step-work"): "close",
                              self.c("keep-going-work"): "detach"})

    def test_reopening_brings_back_everything_closed_together_in_its_old_state(self):
        later = AT + dt.timedelta(hours=2)
        it, ch = ic.update_issue(self.db, self.c("main-aa-work"), later, status=ic.ST_RUN)
        st = states(self.db)
        self.assertEqual(st["held-sub-work"], ("보류", False))
        self.assertEqual(ic.find(self.db, self.c("held-sub-work"))["hold"], self.held_before)
        self.assertEqual(st["run-sub-work"], ("진행", False))
        self.assertEqual(st["below-step-work"], ("진행", False))
        self.assertEqual(st["keep-going-work"], ("진행", True))                # 떼어 낸 것은 맨 위에 그대로
        for n in ("held-sub-work", "run-sub-work", "below-step-work"):
            self.assertNotIn("end", ic.find(self.db, self.c(n)))
            self.assertTrue(ic.usable_issue(str(ic.find(self.db, self.c(n))["n"]), ic.find(self.db, self.c(n))))
        self.assertTrue(any("되살림" in x for x in ch), ch)
        self.assertNotIn("cw", it)

    def test_an_item_changed_after_the_close_is_left_alone(self):
        later = AT + dt.timedelta(hours=1)
        ic.update_issue(self.db, self.c("run-sub-work"), later, status=ic.ST_RUN)
        ic.update_issue(self.db, self.c("run-sub-work"), later + dt.timedelta(minutes=5), status=ic.ST_CANCEL)
        ic.update_issue(self.db, self.c("main-aa-work"), later + dt.timedelta(hours=1), status=ic.ST_RUN)
        self.assertEqual(states(self.db)["run-sub-work"][0], "취소")         # 따로 다시 끝낸 것은 그대로
        self.assertEqual(states(self.db)["below-step-work"][0], "진행")

    def test_reopening_only_a_sub_says_its_items_below_stay_closed(self):
        """반증 v8r ④: 같이 끝낸 서브만 따로 다시 열면 그 아래 일은 끝남 그대로다. 도구 답이 그 말을 하고 부모를 가리킨다."""
        db = tree([("main-aa-work", None, "user", False, 5), ("sub-one-work", "main-aa-work", "user", False, 4),
                   ("below-a-work", "sub-one-work", "user", False, 3), ("below-b-work", "sub-one-work", "user", False, 3)])
        c = lambda n: code(db, n)
        ic.update_issue(db, c("main-aa-work"), AT, status=ic.ST_DONE,
                        subs={c("sub-one-work"): "close", c("below-a-work"): "close", c("below-b-work"): "close"})
        later = AT + dt.timedelta(hours=1)
        _, ch = ic.update_issue(db, c("sub-one-work"), later, status=ic.ST_RUN)
        note = [x for x in ch if "끝남 그대로" in x]
        self.assertEqual(len(note), 1, ch)
        self.assertIn("아래 2개는 끝남 그대로입니다", note[0])
        self.assertIn("부모(%s)를 다시 여세요" % c("main-aa-work"), note[0])
        self.assertEqual(states(db)["below-a-work"][0], "끝남")
        ic.update_issue(db, c("main-aa-work"), later + dt.timedelta(hours=1), status=ic.ST_RUN)   # 부모를 열면 아래 둘도 되살아난다
        self.assertEqual({states(db)[n][0] for n in ("below-a-work", "below-b-work", "sub-one-work")}, {"진행"})
        _, ch2 = ic.update_issue(db, c("below-a-work"), later + dt.timedelta(hours=2), status=ic.ST_DONE)
        _, ch3 = ic.update_issue(db, c("below-a-work"), later + dt.timedelta(hours=3), status=ic.ST_RUN)
        self.assertFalse([x for x in ch3 if "끝남 그대로" in x], ch3)      # 혼자 끝낸 일을 다시 열 때는 말하지 않는다
        ic.update_issue(db, c("main-aa-work"), later + dt.timedelta(hours=4), status=ic.ST_DONE,
                        subs={c("sub-one-work"): "close", c("below-a-work"): "close", c("below-b-work"): "close"})
        ic.find(db, c("main-aa-work")).pop("cw")                                  # 되살릴 기록이 없는 꼴(옛 판이 닫음)
        _, ch4 = ic.update_issue(db, c("main-aa-work"), later + dt.timedelta(hours=5), status=ic.ST_RUN)
        self.assertFalse([x for x in ch4 if "끝남 그대로" in x], ch4)      # 맨 위를 열 때 「부모를 다시 여세요」라 하지 않는다

    def test_a_question_leaves_an_old_record_on_the_parent_untouched(self):
        db = tree([("main-aa-work", None, "user", False, 5), ("sub-one-work", "main-aa-work", "user", False, 4)])
        ic.find(db, code(db, "main-aa-work"))["cw"] = {"t": "2026-11-01T00:00:00+00:00", "items": []}   # 남은 옛 기록
        asked(self, db, code(db, "main-aa-work"), "auto")                    # 물음은 아무것도 안 바꾼다(그 기록도)

    def test_a_broken_record_does_not_break_reopening(self):
        ic.find(self.db, self.c("main-aa-work"))["cw"] = {"t": 5, "items": [None, {"n": "x"}, {"n": 99999}]}
        ic.update_issue(self.db, self.c("main-aa-work"), AT + dt.timedelta(hours=1), status=ic.ST_RUN)
        self.assertEqual(states(self.db)["run-sub-work"][0], "끝남")


class NamesMatchTheList(unittest.TestCase):
    """반증 ㉯ ㉰ — 한 화면 보기에서 출처 표시가 잘리지 않고, 알림 줄과 목록이 같은 번호·같은 부모를 말한다."""

    def test_terminal_view_keeps_the_derived_mark_whole(self):
        db = tree([("site-uiux-improve", None, "user", False, 2), ("popup-design-improve", "site-uiux-improve", "user", False, 0)])
        ic.update_issue(db, code(db, "site-uiux-improve"), AT, status=ic.ST_DONE, subs={code(db, "popup-design-improve"): "detach"})
        ic.update_issue(db, code(db, "popup-design-improve"), AT, title="팝업 디자인 개선 아주 긴 제목이 붙어서 줄을 넘깁니다 정말 길어요")
        view = ic.text_view(db, AT, show_all=True)
        row = next(ln for ln in view.splitlines() if code(db, "popup-design-improve") in ln)
        self.assertIn("(%s에서 파생)  [" % code(db, "site-uiux-improve"), row)
        self.assertIn("팝업 디자인", row)

    def test_the_line_and_the_list_name_the_same_parent(self):
        db = tree([("main-aa-work", None, "user", False, 5), ("cl-top-find", "main-aa-work", "claude", False, 4),
                   ("usr-mid-step", "cl-top-find", "user", False, 4)])
        ic.find(db, code(db, "cl-top-find"))["st"] = ic.ST_DONE         # 옛 자료처럼 서브만 먼저 끝남
        ic.find(db, code(db, "cl-top-find"))["end"] = ic.iso(AT)
        rep = {}
        ic.update_issue(db, code(db, "main-aa-work"), AT, status=ic.ST_DONE, report=rep, subs={code(db, "usr-mid-step"): "detach"})
        mark = "(%s)" % ic.derived_text(ic.detached_from(ic.find(db, code(db, "usr-mid-step"))))
        self.assertIn(mark, ic.model_list(db, AT, proj="p", show_all=True))
        self.assertIn("「%s」" % mark, rep["line"])
        self.assertEqual(mark, "(%s에서 파생)" % code(db, "cl-top-find"))


class MadeBy(unittest.TestCase):
    def test_the_reason_is_stored_and_unknown_values_mean_unknown(self):
        db = ic.empty_db()
        a, _ = ic.new_issue(db, "메인", AT, name="main-work", by="user")
        b, _ = ic.new_issue(db, "찾은 일", AT, parent=a["code"], name="found-work", by="claude")
        c, _ = ic.new_issue(db, "사용자 일", AT, parent=a["code"], name="user-work", by="사용자")
        d, _ = ic.new_issue(db, "모름", AT, parent=a["code"], name="odd-work", by="robot")
        e, _ = ic.new_issue(db, "옛 꼴", AT, parent=a["code"], name="old-work")
        self.assertEqual([ic.made_by(x) for x in (a, b, c, d, e)], ["user", "claude", "user", None, None])
        self.assertNotIn("by", d)
        self.assertNotIn("by", e)
        for x in (a, b, c, d, e):
            self.assertTrue(ic.usable_issue(str(x["n"]), x))

    def test_mains_made_from_the_first_run_card_are_the_users(self):
        st = ic.Store(support.tmpdir("it-close-", self))
        ic.make_mains(st, [("분기 보고서 작성", "quarter-report")], AT, "p")
        with st.tx() as db:
            self.assertEqual([ic.made_by(x) for x in db["issues"].values()], ["user"])

    def test_an_old_record_with_a_strange_value_is_still_read_as_unknown(self):
        it = {"n": 1, "code": "A", "title": "옛", "st": ic.ST_HOLD, "pa": None, "t0": "2026-01-01T00:00:00+00:00",
              "t1": "2026-01-01T00:00:00+00:00", "by": 7}
        self.assertTrue(ic.usable_issue("1", it))
        self.assertIsNone(ic.made_by(it))


class Texts(unittest.TestCase):
    def tools(self):
        p = subprocess.run([PY, SERVER], input=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n",
                           capture_output=True, text=True, encoding="utf-8", timeout=30,
                           env=dict({k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))},
                                    ISSUE_TRACKER_DATA=support.tmpdir("it-close-", self)))
        return {t["name"]: t for t in json.loads(p.stdout.splitlines()[-1])["result"]["tools"]}

    def test_the_tool_descriptions_carry_the_rule_on_every_screen(self):
        t = self.tools()
        up = t["issue_update"]
        d = up["description"]
        for word in ("사용자에게 바로 묻지", "close", "detach", "keep", "기본값", "한 번", "한 줄", "에서 파생"):
            self.assertIn(word, d)
        self.assertNotIn("원님", d)
        self.assertIn(ic.NO_BASELESS_CLOSE, d)                          # 실제 claude 는 절반 넘게 가르기 표를 건너뛴다(반증 ㉮)
        self.assertEqual(ic.NO_BASELESS_CLOSE, "사용자가 시킨 하위를 근거 없이 close 로 주지 않는다")
        self.assertIn("모르면 비움", t["issue_new"]["inputSchema"]["properties"]["by"]["description"])
        self.assertIn("subs", up["inputSchema"]["properties"])
        self.assertIn("by", t["issue_new"]["inputSchema"]["properties"])
        self.assertEqual(t["issue_new"]["inputSchema"]["properties"]["by"]["enum"], ["user", "claude"])

    def test_the_guide_and_the_docs_say_the_same_rule(self):
        for tools in ("mcp", "cli"):
            g = ic.guide_text("tell", tools)
            self.assertNotIn("사용자에게 고르게 한다", g)
            self.assertIn("사용자에게 바로 묻지", g)
            self.assertIn("한 번", g)
            self.assertNotIn("원님", g)
            self.assertIn("by", g)
            self.assertIn(ic.NO_BASELESS_CLOSE, g)
        import onboard
        self.assertIn("애매한 것만", onboard.WAY)
        with open(os.path.join(PLUGIN, "README.md"), encoding="utf-8") as fh:
            readme = fh.read()
        row = next(ln for ln in readme.splitlines() if ln.startswith("| 메인을 끝내는데"))
        self.assertNotIn("셋 중 하나를 묻습니다", row)
        self.assertIn("애매한 것만", row)
        self.assertIn("사용자에게", row)

    def test_the_question_says_it_is_the_only_one_and_the_sheet_carries_the_rule(self):
        db = tree([("main-aa-work", None, "user", False, 5), ("sub-one-work", "main-aa-work", "user", False, 4)])
        _, text = asked(self, db, code(db, "main-aa-work"), "auto")
        self.assertIn("이번 닫기에서 묻는 것은 이것 하나뿐입니다", text)
        with self.assertRaises(ic.NeedsDecision) as cm:
            ic.update_issue(db, code(db, "main-aa-work"), AT, status=ic.ST_DONE)
        self.assertIn(ic.NO_BASELESS_CLOSE, str(cm.exception))

    def test_no_owner_title_in_public_text(self):
        """공개 저장소에서 사용자에게 보이는 글(설명서 · 설치 안내 · 도구 설명 · 도구 결과 글 · 창 글)에 「원님」이 없다. 코드 주석은 보지 않는다."""
        import ast
        root = os.path.dirname(os.path.dirname(PLUGIN))
        for f in (os.path.join(PLUGIN, "README.md"), os.path.join(root, "README.md"), os.path.join(root, "docs", "install.md")):
            if os.path.exists(f):
                with open(f, encoding="utf-8") as fh:
                    self.assertNotIn("원님", fh.read(), f)
        files = [os.path.join(PLUGIN, "bin", "issue-tracker"), os.path.join(PLUGIN, "hooks", "hook.py"), os.path.join(PLUGIN, "mcp", "server.py")]
        for r, dirs, names in os.walk(os.path.join(PLUGIN, "lib")):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            files += [os.path.join(r, n) for n in names if n.endswith(".py")]
        hits = []
        for f in files:
            tree_ = ast.parse(open(f, encoding="utf-8").read())
            docs = {id(n.body[0].value) for n in ast.walk(tree_)
                    if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body
                    and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant)}
            hits += ["%s:%d" % (f, n.lineno) for n in ast.walk(tree_)
                     if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs and "원님" in n.value]
        with open(os.path.join(PLUGIN, "window", "issue_window.html"), encoding="utf-8") as fh:
            html = fh.read()
        import re
        html_text = re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/|<!--.*?-->", "", html, flags=re.S))
        hits += ["issue_window.html"] if "원님" in html_text else []
        self.assertEqual(hits, [])


class Entries(unittest.TestCase):
    def setUp(self):
        self.tmp = support.tmpdir("it-close-", self)
        self.data = os.path.join(self.tmp, "data")
        self.cwd = os.path.join(self.tmp, "proj-x")
        os.makedirs(self.cwd)

    def env(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": "2026-12-02T03:00:00+00:00",
                    "ISSUE_TRACKER_WINDOW": "0", "ISSUE_TRACKER_UPDATE_CHECK": "0"})
        return env

    def cli(self, *args, now=None):
        env = self.env()
        if now:
            env["ISSUE_TRACKER_NOW"] = now
        return subprocess.run([PY, CLI] + list(args), capture_output=True, text=True, encoding="utf-8", env=env, cwd=self.cwd, timeout=30)

    def server(self, *calls):
        msgs = [{"jsonrpc": "2.0", "id": i + 1, "method": "tools/call", "params": {"name": n, "arguments": a}}
                for i, (n, a) in enumerate(calls)]
        p = subprocess.run([PY, SERVER], input="".join(json.dumps(m, ensure_ascii=False) + "\n" for m in msgs),
                           capture_output=True, text=True, encoding="utf-8", env=self.env(), cwd=self.cwd, timeout=30)
        return [json.loads(l)["result"] for l in p.stdout.splitlines() if l.strip()]

    def seed(self):
        self.cli("new", "메인", "--name", "main-work", "--by", "user", now="2026-11-25T03:00:00+00:00")
        self.cli("new", "찾은 일", "--name", "found-work", "--parent", "main-work", "--by", "claude", now="2026-11-28T03:00:00+00:00")
        self.cli("new", "사용자 일", "--name", "user-work", "--parent", "main-work", "--by", "user", now="2026-11-28T03:00:00+00:00")

    def load(self):
        with open(os.path.join(self.data, "issues.json"), encoding="utf-8") as fh:
            return {it["code"].split("-", 2)[2]: it for it in json.load(fh)["issues"].values()}

    def test_terminal_sub_and_by_options(self):
        self.seed()
        self.assertEqual(self.load()["found-work"].get("by"), "claude")
        p = self.cli("set", "main-work", "--status", "끝남")
        self.assertEqual(p.returncode, 3)                                 # 가르기 표
        self.assertIn("사용자에게 바로 묻지", p.stdout)
        p = self.cli("set", "main-work", "--status", "끝남", "--subs", "auto")
        self.assertEqual(p.returncode, 3)                                 # 사용자 일이 애매 → 물음 한 줄
        self.assertEqual(sum("같이 끝낼까요, 따로 둘까요?" in ln for ln in p.stdout.splitlines()), 1)
        before = json.dumps(self.load(), sort_keys=True)
        for mix in ("close", "detach"):                                   # 하위마다 가름과 「전부」 한 값은 같이 받지 않는다(반증 ㉱)
            p = self.cli("set", "main-work", "--status", "끝남", "--sub", "user-work=detach", "--subs", mix)
            self.assertEqual(p.returncode, 2, (mix, p.stdout, p.stderr))
            self.assertIn("같이 줄 수 없습니다", p.stderr)
            self.assertEqual(json.dumps(self.load(), sort_keys=True), before)
        p = self.cli("set", "main-work", "--status", "끝남", "--sub", "user-work=detach")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"^\[이슈\] ISS-\d{6}-main-work ")
        got = self.load()
        self.assertEqual((got["main-work"]["st"], got["found-work"]["st"], got["user-work"]["st"]), ("끝남", "끝남", "진행"))
        self.assertIsNone(got["user-work"]["pa"])

    def test_tool_server_takes_a_table_a_json_text_and_auto(self):
        self.seed()
        out = self.server(("issue_update", {"code": "main-work", "status": "끝남", "subs": "auto"}),
                          ("issue_update", {"code": "main-work", "status": "끝남", "subs": json.dumps({"user-work": "detach"})}))
        self.assertTrue(out[0]["isError"])
        self.assertEqual(sum("같이 끝낼까요, 따로 둘까요?" in ln for ln in out[0]["content"][0]["text"].splitlines()), 1)
        self.assertFalse(out[1]["isError"], out[1])
        text = out[1]["content"][0]["text"]
        self.assertRegex(text, r"^\[이슈\] ISS-\d{6}-main-work ")
        self.assertRegex(text, r"떼어 냄 1\(ISS-\d{6}-user-work → ")
        self.assertIn("그대로 알리", text)

    def test_tool_server_new_keeps_the_reason(self):
        out = self.server(("issue_new", {"title": "메인", "name": "main-work", "by": "user"}),
                          ("issue_new", {"title": "찾은 일", "name": "found-work", "parent": "main-work", "by": "claude"}),
                          ("issue_update", {"code": "main-work", "status": "끝남", "subs": {}}))
        self.assertFalse(out[0]["isError"])
        self.assertEqual(self.load()["found-work"]["by"], "claude")
        self.assertTrue(out[2]["isError"])                               # 빈 표 = 전부 기본값 · 오늘 만든 Claude 일 = 애매 → 물음
        self.assertIn("같이 끝낼까요", out[2]["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
