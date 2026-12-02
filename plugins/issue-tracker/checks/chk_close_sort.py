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
    """spec = [(이름, 부모 이름|None, by, 보류?, 며칠 전)] → db. 맨 앞이 닫을 부모."""
    db = ic.empty_db()
    for name, parent, by, held, ago in spec:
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
        self.assertEqual(sorted(v for _, v, _ in e.plan), ["ask", "ask", "close"])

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
        self.assertIn("(나머지: 같이 끝냄 1)", q[0])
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
        line = rep["line"]
        self.assertEqual(len(line.splitlines()), 1)
        self.assertTrue(line.startswith("[이슈] site-ui-fix "), line)
        self.assertIn("끝남", line)
        self.assertIn("같이 끝냄 2(contrast-check-old · mypage-copy)", line)
        self.assertIn("떼어 냄 1(pay-error-fix → 맨 위 이슈 「(site-ui-fix에서 파생)」)", line)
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
                           capture_output=True, text=True, timeout=30,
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
        import onboard
        self.assertIn("애매한 것만", onboard.WAY)
        with open(os.path.join(PLUGIN, "README.md"), encoding="utf-8") as fh:
            readme = fh.read()
        row = next(ln for ln in readme.splitlines() if ln.startswith("| 메인을 끝내는데"))
        self.assertNotIn("셋 중 하나를 묻습니다", row)
        self.assertIn("애매한 것만", row)
        self.assertIn("사용자에게", row)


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
        return subprocess.run([PY, CLI] + list(args), capture_output=True, text=True, env=env, cwd=self.cwd, timeout=30)

    def server(self, *calls):
        msgs = [{"jsonrpc": "2.0", "id": i + 1, "method": "tools/call", "params": {"name": n, "arguments": a}}
                for i, (n, a) in enumerate(calls)]
        p = subprocess.run([PY, SERVER], input="".join(json.dumps(m, ensure_ascii=False) + "\n" for m in msgs),
                           capture_output=True, text=True, env=self.env(), cwd=self.cwd, timeout=30)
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
        p = self.cli("set", "main-work", "--status", "끝남", "--sub", "user-work=detach")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("[이슈] main-work ", p.stdout)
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
        self.assertTrue(text.startswith("[이슈] main-work "), text)
        self.assertIn("떼어 냄 1(user-work", text)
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
