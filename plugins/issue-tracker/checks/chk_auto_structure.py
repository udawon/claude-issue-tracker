"""이슈 자동 정리 시험 — Claude 가 맡은 일을 알아서 이슈로 만들고 메인 → 서브 → 엑스트라(3단)로 묶는다.

2026-12-02 결정: 「만들고 나서 한 줄로 알리는걸로」 · 크기는 Claude 가 판단 · 3단(메인·서브·엑스트라) · 출처 표시는
「(X에서 파생)」. 규칙을 어디에 싣나는 실험 1안(DH): issue_new 도구 설명 + 세션 시작 전문 + 매 말 짧은 규칙(실제 claude 로
골드 44개 흐름 실측 · 결과는 README 「이슈 자동 정리」).

지킬 것:
  Depth        엑스트라(3단) 밑은 만들지 않는다(도구 · 터미널 명령 · 같은 서브 밑 형제 엑스트라로 안내 · 아무것도 안 바뀜)
  OldDeepTrees 이 판 전에 만든 4단 이상 나무는 그대로 읽고 · 닫고 · 옮긴다(새로 만들기만 막음 · 더 깊게 옮기기만 막음)
  Move         「○○ 밑으로」 = issue_update(parent=) · 끝난 이슈 밑 · 자기 아래(고리) · 3단 넘김은 거절(아무것도 안 바뀜) ·
               닫기 기록(cw)에서 빠진다(옛 부모를 다시 열어도 안 되살림) · 「부모가 끝날 때까지 보류」는 새 부모를 기다린다
  From         새 메인 + from= → 「(X에서 파생)」이 글 목록 · 창 줄 · 큰 나무 창 줄에 보인다
  Notice       만든 뒤 알림 한 줄은 120자 안 · 서브 알림에 번호는 하나(부모는 제목) · 되돌리는 말
  RulePlaces   기본 = desc,start,turn · 거절하는 폴더(PM 폴더 · 다른 곳에 연결된 폴더)는 도구 설명 · 훅 글 어디에도 규칙 없음
  Words        규칙 · 알림 · 거절 글에 줄표 없음 · 처음 안내가 「이슈로 만들어」를 요구하지 않음 · 알려진 한계 문장
지어낸 제목·이름만 쓴다.
"""
import copy
import json
import os
import random
import subprocess
import sys
import unittest

import support as F  # noqa: E402  임시 폴더 · 창 덫

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "lib", "connect"))
import issues_core as ic  # noqa: E402
import registry  # noqa: E402
import payload as PL  # noqa: E402
from connectors import plugin_store  # noqa: E402

HOOK = os.path.join(PLUGIN, "hooks", "hook.py")
SERVER = os.path.join(PLUGIN, "mcp", "server.py")
CLI = os.path.join(PLUGIN, "bin", "issue-tracker")
PY = sys.executable
NOW = "2026-12-02T03:00:00+00:00"
AT = ic.parse_t(NOW)
RULE_HEAD = "[이슈 추적기 · 이슈 자동 정리]"


def env(data, **kw):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
    e.update(ISSUE_TRACKER_DATA=data, ISSUE_TRACKER_NOW=NOW, ISSUE_TRACKER_WINDOW="0", ISSUE_TRACKER_UPDATE_CHECK="0")
    e.update(kw)
    return e


def tree3(db=None):
    """메인 → 서브 둘 → 첫 서브 밑 엑스트라 둘(원님 예시 흐름 W01 모양 · 지어낸 제목)."""
    db = db or ic.empty_db()
    m, _ = ic.new_issue(db, "사이트 화면 개선", AT, proj="p", name="site-screen-improve", by="user")
    a, _ = ic.new_issue(db, "팝업 디자인 개선", AT, parent=m["code"], proj="p", name="popup-design-improve", by="user")
    b, _ = ic.new_issue(db, "마이페이지 디자인 개선", AT, parent=m["code"], proj="p", name="mypage-design-improve", by="user")
    x, _ = ic.new_issue(db, "팝업 레퍼런스 모으기", AT, parent=a["code"], proj="p", name="popup-refs-collect", by="user")
    y, _ = ic.new_issue(db, "팝업 흐름 그리기", AT, parent=a["code"], proj="p", name="popup-flow-draw", by="user")
    return db, m, a, b, x, y


def old_chain(db, depth, proj="p", stem="deep"):
    """이 판 전에 만든 깊은 나무(depth 단) — 저장 파일에는 부모 칸(pa)만 있다. 새 판 도구로는 4단을 못 만드니 부모 칸을 직접 잇는다."""
    out = []
    for k in range(depth):
        it, _ = ic.new_issue(db, "옛 %s %d단 일" % (stem, k + 1), AT, proj=proj, name="%s-level-%s" % (stem, "abcdefghij"[k]))
        if out:
            F.legacy_attach(db, it, out[-1])
        out.append(it)
    return out


def tool_calls(data, calls, **kw):
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}]
    msgs += [{"jsonrpc": "2.0", "id": i + 2, "method": "tools/call", "params": {"name": n, "arguments": a}}
             for i, (n, a) in enumerate(calls)]
    p = subprocess.run([PY, SERVER], input="\n".join(json.dumps(m, ensure_ascii=False) for m in msgs) + "\n",
                       capture_output=True, text=True, env=env(data, **kw), timeout=30)
    rs = [json.loads(x) for x in p.stdout.splitlines() if x.strip()]
    return [(r["result"]["content"][0]["text"], r["result"]["isError"]) for r in rs[1:]]


def tools_list(data, cwd, **kw):
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}]
    p = subprocess.run([PY, SERVER], input="\n".join(json.dumps(m) for m in msgs) + "\n", capture_output=True, text=True,
                       env=env(data, **kw), cwd=cwd, timeout=30)
    rs = [json.loads(x) for x in p.stdout.splitlines() if x.strip()]
    return rs[0]["result"], {t["name"]: t for t in rs[1]["result"]["tools"]}


def run_hook(event, payload, data, **kw):
    p = subprocess.run([PY, HOOK, event], input=json.dumps(payload), capture_output=True, text=True,
                       env=env(data, **kw), timeout=30)
    return json.loads(p.stdout) if p.stdout.strip() else {}


def cli(args, data, cwd, **kw):
    return subprocess.run([PY, CLI] + args, capture_output=True, text=True, env=env(data, **kw), cwd=cwd, timeout=30)


def save(data, db):
    F.write(os.path.join(data, "issues.json"), json.dumps(db, ensure_ascii=False))


def feed(db, case):
    """이 기록을 창이 읽는 자료로(플러그인 기록 읽기 → lib/connect/payload · 창은 이 자료만 읽는다)."""
    d = F.tmpdir("it-auto-feed-", case)
    save(d, db)
    res = plugin_store.read({"data_dir": d, "proj": "p"}, "2026-12-02")
    return PL.build(res["records"], "2026-12-02", {"kind": "plugin_store", "key": "p"}, "sig")


class Depth(unittest.TestCase):
    def test_three_levels_are_made_and_named(self):
        db, m, a, b, x, y = tree3()
        self.assertEqual([ic.level_of(db, i) for i in (m, a, b, x, y)], [1, 2, 2, 3, 3])
        self.assertEqual([ic.level_name(k) for k in (1, 2, 3, 4)], ["메인", "서브", "엑스트라", "4단"])

    def test_fourth_level_is_refused_and_points_to_the_sibling_extra(self):
        db, m, a, b, x, y = tree3()
        before = copy.deepcopy(db)
        with self.assertRaises(ic.TrackerError) as cm:
            ic.new_issue(db, "더 깊은 일", AT, parent=x["code"], proj="p", name="too-deep-work")
        self.assertEqual(db, before)                                   # 아무것도 안 바뀜(번호 셈도)
        t = str(cm.exception)
        for w in (x["code"], "엑스트라(3단)", "3단까지", "같은 서브 %s" % a["code"], "부모 = %s" % a["code"], "아무것도 만들지 않았습니다"):
            self.assertIn(w, t)
        it, made = ic.new_issue(db, "더 깊은 일", AT, parent=a["code"], proj="p", name="too-deep-work")   # 안내대로 형제 엑스트라
        self.assertTrue(made)
        self.assertEqual(ic.level_of(db, it), 3)

    def test_tool_and_terminal_refuse_the_fourth_level_without_writing(self):
        data, w = F.tmpdir("it-auto-d-", self), F.tmpdir("it-auto-w-", self)
        db, m, a, b, x, y = tree3()
        save(data, db)
        (text, err), = tool_calls(data, [("issue_new", {"title": "더 깊은 일", "name": "too-deep-work", "parent": x["code"]})],
                                  CLAUDE_PROJECT_DIR=w)
        self.assertTrue(err)
        self.assertIn("3단까지", text)
        p = cli(["new", "더 깊은 일", "--name", "too-deep-work", "--parent", x["code"]], data, w)
        self.assertEqual(p.returncode, 2)
        self.assertIn("3단까지", p.stderr)
        self.assertEqual(len(ic.Store(data).load()["issues"]), 5)


class OldDeepTrees(unittest.TestCase):
    """이 판 전 기록에는 4단 이상 나무가 있을 수 있다(이 추적기는 그때 단 수 제한이 없었다 · 연결한 Mindshare 장부에는 실측 5단)."""

    def test_old_five_level_chain_is_read_everywhere(self):
        db = ic.empty_db()
        ch = old_chain(db, 5)
        self.assertEqual(ic.level_of(db, ch[-1]), 5)
        lst = ic.open_list_text(db, AT, "p")
        self.assertIn("[4단] %s" % ch[3]["code"], lst)
        self.assertIn("[5단] %s" % ch[4]["code"], lst)
        self.assertIn(ch[4]["code"], ic.model_list(db, AT, proj="p"))
        self.assertIn(ch[4]["code"], ic.text_view(db, AT, proj="p"))
        self.assertEqual(len(ic.tree_json(db, AT)["trees"][0]["nodes"]), 5)

    def test_old_deep_tree_closes_and_reopens(self):
        db = ic.empty_db()
        ch = old_chain(db, 5)
        ic.update_issue(db, ch[4]["code"], AT, status=ic.ST_DONE)                    # 5단 잎 닫기
        ic.update_issue(db, ch[1]["code"], AT, status=ic.ST_DONE, subs={ch[2]["code"]: "close", ch[3]["code"]: "close"})
        self.assertTrue(all(ic.find(db, c["code"])["st"] == ic.ST_DONE for c in ch[1:]))
        ic.update_issue(db, ch[1]["code"], AT, status=ic.ST_RUN)                     # 다시 열면 같이 끝낸 일도 되살아남
        self.assertEqual([ic.find(db, c["code"])["st"] for c in ch[1:4]], [ic.ST_RUN] * 3)

    def test_old_deep_tree_moves_up_or_sideways_but_never_deeper(self):
        db = ic.empty_db()
        ch = old_chain(db, 5)
        other = old_chain(db, 2, stem="side")
        self.assertNotEqual(other[0]["n"], ch[0]["n"])                             # 다른 나무(제목이 같으면 같은 메인을 돌려준다)
        with self.assertRaises(ic.TrackerError):                                    # 4단 밑에 새로 만들기는 막음
            ic.new_issue(db, "새 일", AT, parent=ch[3]["code"], proj="p", name="new-under-old")
        ic.update_issue(db, ch[4]["code"], AT, move_to=ch[0]["code"])              # 5단 → 메인 밑 서브(얕게)
        self.assertEqual(ic.level_of(db, ic.find(db, ch[4]["code"])), 2)
        _, moved = ic.update_issue(db, ch[1]["code"], AT, move_to=other[0]["code"])   # 2~4단 가지(높이 3) → 다른 메인 밑(같은 깊이)
        self.assertIn("옮김: %s → %s 밑(서브)" % (ch[0]["code"], other[0]["code"]), moved)
        self.assertEqual(ic.level_of(db, ic.find(db, ch[3]["code"])), 4)
        before = copy.deepcopy(db)
        with self.assertRaises(ic.TrackerError) as cm:                             # 더 깊게(5단)는 막음
            ic.update_issue(db, ch[1]["code"], AT, move_to=other[1]["code"])
        self.assertIn("5단", str(cm.exception))
        self.assertEqual(db, before)

    def test_old_six_level_branch_under_a_main_can_go_to_another_main(self):
        db = ic.empty_db()
        ch = old_chain(db, 6)
        other = old_chain(db, 1, stem="side")
        self.assertNotEqual(other[0]["n"], ch[0]["n"])
        _, moved = ic.update_issue(db, ch[1]["code"], AT, move_to=other[0]["code"])   # 지금 6단 → 옮겨도 6단(더 깊지 않음)
        self.assertIn("옮김: %s → %s 밑(서브)" % (ch[0]["code"], other[0]["code"]), moved)
        self.assertEqual(ic.level_of(db, ic.find(db, ch[5]["code"])), 6)


class Move(unittest.TestCase):
    def test_move_a_sub_under_another_sub_makes_an_extra(self):
        db, m, a, b, x, y = tree3()
        _, ch = ic.update_issue(db, b["code"], AT, move_to=a["code"])
        self.assertEqual(ic.find(db, b["code"])["pa"], a["n"])
        self.assertIn("옮김: %s → %s 밑(엑스트라)" % (m["code"], a["code"]), ch)

    def test_move_an_extra_up_under_the_main(self):
        db, m, a, b, x, y = tree3()
        ic.update_issue(db, x["code"], AT, move_to=m["code"])
        self.assertEqual(ic.level_of(db, ic.find(db, x["code"])), 2)

    def test_move_a_main_under_another_main(self):
        db, m, a, b, x, y = tree3()
        k, _ = ic.new_issue(db, "따로 메인", AT, proj="p", name="other-main-work")
        ic.update_issue(db, k["code"], AT, move_to=m["code"])
        self.assertEqual(ic.level_of(db, ic.find(db, k["code"])), 2)

    def test_refusals_change_nothing(self):
        db, m, a, b, x, y = tree3()
        done, _ = ic.new_issue(db, "끝난 메인", AT, proj="p", name="done-main-work")
        ic.update_issue(db, done["code"], AT, status=ic.ST_DONE)
        cases = [(a["code"], x["code"], "자기 아래"),          # 고리
                 (a["code"], a["code"], "자기 자신"),
                 (b["code"], done["code"], "끝남 상태"),       # 끝난 이슈 밑
                 (a["code"], b["code"], "3단"),               # 서브(아래 2단) → 서브 밑 = 4단
                 (m["code"], x["code"], "자기 아래")]
        for it, to, word in cases:
            before = copy.deepcopy(db)
            with self.assertRaises(ic.TrackerError) as cm:
                ic.update_issue(db, it, AT, move_to=to)
            self.assertIn(word, str(cm.exception), (it, to))
            self.assertIn("아무것도 바꾸지 않았습니다", str(cm.exception))
            self.assertEqual(db, before, (it, to))

    def test_move_and_detach_together_are_refused(self):
        db, m, a, b, x, y = tree3()
        before = copy.deepcopy(db)
        with self.assertRaises(ic.TrackerError):
            ic.update_issue(db, x["code"], AT, move_to=b["code"], detach=True)
        self.assertEqual(db, before)

    def test_refused_move_with_a_status_change_changes_nothing(self):
        db, m, a, b, x, y = tree3()
        before = copy.deepcopy(db)
        with self.assertRaises(ic.TrackerError):
            ic.update_issue(db, b["code"], AT, status=ic.ST_HOLD, move_to=x["code"])
        self.assertEqual(db, before)

    def test_moving_to_the_same_parent_says_so(self):
        db, m, a, b, x, y = tree3()
        _, ch = ic.update_issue(db, x["code"], AT, move_to=a["code"])
        self.assertIn("이미 %s 밑" % a["code"], ch)
        self.assertEqual(ic.find(db, x["code"])["pa"], a["n"])

    def test_moved_item_leaves_the_old_parents_close_record(self):
        """닫기 기록(cw): 부모를 닫을 때 같이 끝낸 일 목록 · 부모를 다시 열면 되살린다. 옮긴 일은 옛 부모 일이 아니므로 안 되살린다."""
        db, m, a, b, x, y = tree3()
        k, _ = ic.new_issue(db, "다른 메인", AT, proj="p", name="other-main-work")
        ic.update_issue(db, a["code"], AT, status=ic.ST_DONE,
                        subs={x["code"]: "close", y["code"]: "close"})              # 서브 a 가 x · y 를 같이 끝냄
        self.assertEqual({r["n"] for r in ic.find(db, a["code"])["cw"]["items"]}, {x["n"], y["n"]})
        ic.update_issue(db, x["code"], AT, move_to=k["code"])                       # 끝난 x 를 다른 메인 밑으로
        self.assertEqual({r["n"] for r in ic.find(db, a["code"])["cw"]["items"]}, {y["n"]})
        ic.update_issue(db, a["code"], AT, status=ic.ST_RUN)
        self.assertEqual(ic.find(db, y["code"])["st"], ic.ST_RUN)                   # 남은 일은 되살아남
        self.assertEqual(ic.find(db, x["code"])["st"], ic.ST_DONE)                  # 옮긴 일은 끝남 그대로

    def test_close_record_goes_away_when_its_only_item_moves(self):
        db, m, a, b, x, y = tree3()
        k, _ = ic.new_issue(db, "다른 메인", AT, proj="p", name="other-main-work")
        ic.update_issue(db, y["code"], AT, status=ic.ST_DONE)
        ic.update_issue(db, a["code"], AT, status=ic.ST_DONE, subs={x["code"]: "close"})
        ic.update_issue(db, x["code"], AT, move_to=k["code"])
        self.assertNotIn("cw", ic.find(db, a["code"]))

    def test_close_record_inside_the_moved_branch_moves_with_it(self):
        db, m, a, b, x, y = tree3()
        k, _ = ic.new_issue(db, "다른 메인", AT, proj="p", name="other-main-work")
        ic.update_issue(db, a["code"], AT, status=ic.ST_DONE, subs={x["code"]: "close", y["code"]: "close"})
        ic.update_issue(db, a["code"], AT, move_to=k["code"])                       # 끝난 a 를 x · y 와 함께 옮김
        ic.update_issue(db, a["code"], AT, status=ic.ST_RUN)
        self.assertEqual([ic.find(db, c["code"])["st"] for c in (x, y)], [ic.ST_RUN, ic.ST_RUN])

    def test_held_until_parent_waits_for_the_new_parent(self):
        db, m, a, b, x, y = tree3()
        k, _ = ic.new_issue(db, "다른 메인", AT, proj="p", name="other-main-work")
        held, _ = ic.new_issue(db, "나중 일", AT, parent=b["code"], proj="p", later=True, name="later-work-item")
        ic.find(db, held["code"])["hold"]["sat"] = ic.iso(AT)     # 옛 부모 때 채워진 날(남아 있으면 새 부모를 안 기다림)
        ic.update_issue(db, held["code"], AT, move_to=k["code"])
        h = ic.find(db, held["code"])["hold"]
        self.assertEqual(h["until"], "parent")
        self.assertNotIn("sat", h)
        st = ic.classify(db, AT)[held["n"]]
        self.assertEqual(st["state"], ic.V_HOLD)
        self.assertIn(k["code"], st["hold_reason"])

    def test_moving_open_work_counts_as_handling_the_new_parents(self):
        """서브를 다루면 위 열린 메인도 다룬 것(README 약속) — 옮겨 들어간 자리의 윗일도 손댄 날이 오늘이 된다."""
        old = ic.parse_t("2026-11-01T03:00:00+00:00")
        db = ic.empty_db()
        k, _ = ic.new_issue(db, "오래된 메인", old, proj="p", name="old-main-work")
        m, _ = ic.new_issue(db, "다른 메인", old, proj="p", name="other-main-work")
        s, _ = ic.new_issue(db, "옮길 서브", old, parent=m["code"], proj="p", name="move-me-sub")
        self.assertEqual(ic.find(db, k["code"])["t1"], ic.iso(old))
        ic.update_issue(db, s["code"], AT, move_to=k["code"])
        self.assertEqual(ic.find(db, k["code"])["t1"], ic.iso(AT))

    def test_moving_a_from_main_under_another_drops_the_mark(self):
        db, m, a, b, x, y = tree3()
        f, _ = ic.new_issue(db, "후속 일", AT, proj="p", name="followup-work", src=m["code"])
        ic.update_issue(db, f["code"], AT, move_to=m["code"])
        it = ic.find(db, f["code"])
        self.assertIsNone(ic.detached_from(it))
        self.assertNotIn("det", it)

    def test_tool_and_terminal_move(self):
        data, w = F.tmpdir("it-auto-d-", self), F.tmpdir("it-auto-w-", self)
        db, m, a, b, x, y = tree3()
        save(data, db)
        (t1, e1), (t2, e2) = tool_calls(data, [("issue_update", {"code": b["code"], "parent": a["code"]}),
                                               ("issue_update", {"code": a["code"], "parent": x["code"]})],
                                        CLAUDE_PROJECT_DIR=w)
        self.assertFalse(e1, t1)
        self.assertIn("옮김", t1)
        self.assertTrue(e2)
        p = cli(["set", b["code"], "--parent", m["code"]], data, w)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("옮김", p.stdout)
        p = cli(["set", a["code"], "--parent", y["code"]], data, w)
        self.assertEqual(p.returncode, 2)
        self.assertEqual(ic.find(ic.Store(data).load(), b["code"])["pa"], m["n"])


class From(unittest.TestCase):
    def test_from_main_carries_the_mark_in_every_text(self):
        db, m, a, b, x, y = tree3()
        ic.update_issue(db, m["code"], AT, status=ic.ST_DONE, subs={c["code"]: "close" for c in (a, b, x, y)})
        self.assertEqual(ic.find(db, m["code"])["st"], ic.ST_DONE)
        f, _ = ic.new_issue(db, "후속 점검", AT, proj="p", name="followup-check", src=m["code"])
        mark = "(%s에서 파생)" % m["code"]
        self.assertEqual(ic.detached_from(f), m["code"])
        for text in (ic.model_list(db, AT, proj="p"), ic.text_view(db, AT, proj="p"), ic.open_list_text(db, AT, "p"),
                     ic.new_notice(db, f)):
            self.assertIn(mark, text)

    def test_from_is_only_for_a_new_main(self):
        db, m, a, b, x, y = tree3()
        s, _ = ic.new_issue(db, "서브로 만든 일", AT, parent=m["code"], proj="p", name="sub-with-from", src=b["code"])
        self.assertIsNone(ic.detached_from(s))
        self.assertNotIn("dfrom", s)

    def test_unknown_from_is_refused_before_anything_changes(self):
        db, m, a, b, x, y = tree3()
        before = copy.deepcopy(db)
        with self.assertRaises(ic.TrackerError):
            ic.new_issue(db, "후속", AT, proj="p", name="followup-work", src="ISS-990101-no-such-work")
        self.assertEqual(db, before)

    def test_tool_and_terminal_take_from(self):
        data, w = F.tmpdir("it-auto-d-", self), F.tmpdir("it-auto-w-", self)
        db, m, a, b, x, y = tree3()
        save(data, db)
        (text, err), = tool_calls(data, [("issue_new", {"title": "후속 점검", "name": "followup-check", "from": m["code"]})],
                                  CLAUDE_PROJECT_DIR=w)
        self.assertFalse(err, text)
        self.assertIn("(%s에서 파생)" % m["code"], text.splitlines()[0])
        p = cli(["new", "후속 정리", "--name", "followup-tidy", "--from", m["code"]], data, w)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("(%s에서 파생)" % m["code"], p.stdout)
        self.assertEqual(ic.detached_from(ic.find(ic.Store(data).load(), "followup-tidy")), m["code"])

    def test_feed_carries_the_from_mark_for_the_window(self):
        db, m, a, b, x, y = tree3()
        f, _ = ic.new_issue(db, "후속 점검", AT, proj="p", name="followup-check", src=m["code"])
        nodes = {n["code"]: n for t in feed(db, self)["trees"] for n in t["nodes"]}
        self.assertEqual(nodes[f["code"]].get("detached_from"), m["code"])


@unittest.skipUnless(os.path.exists("/usr/bin/osascript"), "맥 기본 JavaScript(osascript)가 없는 기계")
class FromInWindow(unittest.TestCase):
    """창 줄 그리기(window/issue_window.html lRow) — 작은 나무 줄과 큰 나무(bigListLines) 메인 줄 둘 다.
    창 글 자르는 자리와 화면 요소 흉내는 chk_name_rows 와 같은 것을 쓴다."""

    def js(self, expr):
        import chk_name_rows as NR
        src = F.read(NR.HTML_FILE)
        a = src.rfind("\n", 0, src.index("⟦배치 판단 시작⟧")) + 1
        b = src.find("\n", src.index("⟦배치 판단 끝⟧"))
        c, d = src.index("Sticky.prototype.lGutter"), src.index("/* ── 방사형 ── */")
        prelude = ("var FORG={'잊혀져가는':1,'잊혀진':1};var ORDER=['끝남','진행','보류','잊혀져가는','잊혀진','파일 없음'];"
                   "var SCLS={'끝남':'done','진행':'run','보류':'hold','잊혀져가는':'fade','잊혀진':'gone','파일 없음':'ghost'};"
                   "var CAP=3;function tw(t,s,w){return t.length*s*0.6;}\n")
        prog = os.path.join(F.tmpdir("it-auto-js-", self), "p.js")
        with open(prog, "w", encoding="utf-8") as fh:
            fh.write(prelude + NR.FAKE_DOM + src[a:b] + "\n" + src[c:d] + "\nJSON.stringify(" + expr + ");\n")
        r = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", prog], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def rows(self, feed, big=False):
        expr = ("(function(){var t=%s;var s=Object.create(Sticky.prototype);s.lv='da';s.st={finOpen:false};s.T=t;s.M=model(t);"
                "var tr=s.M.trees.filter(function(x){return x.root.code===%s;})[0];"
                "var L=%s;return {big:!!tr.big,rows:L.slice(0,%s).map(function(ln,i){return shape(s.lRow(ln,L,i,tr));})};})()"
                % (json.dumps(feed, ensure_ascii=False), json.dumps(self.root), "bigListLines(tr,{})" if big else "fullLines(tr)",
                   1 if big else "L.length"))
        return self.js(expr)

    def test_small_tree_row_shows_the_mark(self):
        db, m, a, b, x, y = tree3()
        f, _ = ic.new_issue(db, "후속 점검", AT, proj="p", name="followup-check", src=m["code"])
        ic.new_issue(db, "후속 서브", AT, parent=f["code"], proj="p", name="followup-sub-work")
        self.root = f["code"]
        got = self.rows(feed(db, self))
        self.assertFalse(got["big"])
        self.assertIn("(%s에서 파생)" % m["code"], got["rows"][0]["aria"])
        self.assertIn("에서 파생)", json.dumps(got["rows"][0]["lines"], ensure_ascii=False))

    def test_big_tree_main_row_shows_the_mark(self):
        db, m, a, b, x, y = tree3()
        f, _ = ic.new_issue(db, "아주 큰 후속", AT, proj="p", name="big-followup-work", src=m["code"])
        old = ic.parse_t("2026-11-01T03:00:00+00:00")                          # 잊힌 일이 있어야 목록이 묶인다(bigtree.folds_list)
        for k in range(60):
            s, _ = ic.new_issue(db, "큰 나무 서브 %d" % k, old if k % 3 == 0 else AT, parent=f["code"], proj="p",
                                name="big-sub-work-%d" % k)
        self.root = f["code"]
        got = self.rows(feed(db, self), big=True)
        self.assertTrue(got["big"])
        self.assertIn("(%s에서 파생)" % m["code"], got["rows"][0]["aria"])
        self.assertIn("에서 파생)", json.dumps(got["rows"][0]["lines"], ensure_ascii=False))


class Notice(unittest.TestCase):
    def test_sub_notice_names_the_parent_by_title_and_carries_one_code(self):
        db, m, a, b, x, y = tree3()
        line = ic.new_notice(db, ic.find(db, a["code"]))
        self.assertTrue(line.startswith("[이슈] 새 서브 %s 「팝업 디자인 개선」" % a["code"]), line)
        self.assertIn("← 「사이트 화면 개선」 밑", line)
        self.assertEqual(line.count("ISS-"), 1)
        self.assertIn("「메인으로」", line)
        main = ic.new_notice(db, ic.find(db, m["code"]))
        self.assertNotIn("「메인으로」", main)
        self.assertIn("「지워」", main)
        self.assertIn("[이슈] 새 엑스트라 %s" % x["code"], ic.new_notice(db, ic.find(db, x["code"])))

    def test_held_sub_says_so(self):
        db, m, a, b, x, y = tree3()
        h, _ = ic.new_issue(db, "나중 일", AT, parent=m["code"], proj="p", later=True, name="later-work-item")
        self.assertIn(" · 보류", ic.new_notice(db, h))

    def test_notice_fits_120_whatever_the_names(self):
        rnd = random.Random(7)
        words = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india", "juliet"]

        def name(n):
            s = "-".join(rnd.choice(words) for _ in range(n))
            return s[:32].rstrip("-") if len(s) > 32 else s

        for k in range(300):
            db = ic.empty_db()
            titles = ["%d%s" % (i, "가" * rnd.randint(1, 200)) for i in range(3)]       # 앞 글자로 갈라 같은 제목 겹침을 피함
            m, _ = ic.new_issue(db, titles[0], AT, proj="p", name=name(rnd.randint(2, 4)))
            ic.new_issue(db, titles[0] + "x", AT, proj="p", name=ic.find(db, m["code"])["code"][11:])   # 같은 이름 → -2
            src = m["code"] if rnd.random() < 0.5 else None
            f, _ = ic.new_issue(db, titles[1], AT, proj="p", name=name(4), src=src, later=rnd.random() < 0.5)
            s, _ = ic.new_issue(db, titles[1], AT, parent=m["code"], proj="p", name=name(4), later=rnd.random() < 0.5)
            e, _ = ic.new_issue(db, titles[2], AT, parent=s["code"], proj="p", name=name(4), later=True)
            for it in (m, f, s, e):
                line = ic.new_notice(db, ic.find(db, it["code"]))
                self.assertLessEqual(len(line), ic.NOTICE_MAX, line)
                self.assertIn(it["code"], line)
                self.assertTrue(line.startswith("[이슈] 새 "), line)
                self.assertIn("「지워」", line)

    def test_tool_returns_the_notice_first(self):
        data, w = F.tmpdir("it-auto-d-", self), F.tmpdir("it-auto-w-", self)
        (t1, e1), (t2, e2), (t3, e3) = tool_calls(data, [
            ("issue_new", {"title": "사이트 화면 개선", "name": "site-screen-improve", "by": "user"}),
            ("issue_new", {"title": "팝업 디자인 개선", "name": "popup-design-improve", "parent": "site-screen-improve"}),
            ("issue_new", {"title": "사이트 화면 개선", "name": "site-screen-improve"})], CLAUDE_PROJECT_DIR=w)
        db = ic.Store(data).load()
        self.assertEqual(t1.splitlines()[0], ic.new_notice(db, ic.find(db, "site-screen-improve")))
        self.assertEqual(t2.splitlines()[0], ic.new_notice(db, ic.find(db, "popup-design-improve")))
        self.assertIn("답 맨 끝에", t1)
        self.assertIn("이미 있는 이슈", t3)                       # 같은 일 다시 = 알림 줄 없음
        self.assertFalse(t3.startswith("[이슈] 새"))

    def test_terminal_prints_the_same_notice(self):
        data, w = F.tmpdir("it-auto-d-", self), F.tmpdir("it-auto-w-", self)
        p = cli(["new", "사이트 화면 개선", "--name", "site-screen-improve"], data, w)
        db = ic.Store(data).load()
        self.assertEqual(p.stdout.strip(), ic.new_notice(db, ic.find(db, "site-screen-improve")))


class TreeList(unittest.TestCase):
    def test_open_tree_shows_levels_and_parents(self):
        db, m, a, b, x, y = tree3()
        lines = ic.open_list_text(db, AT, "p").splitlines()
        self.assertEqual(lines[0], "이 폴더(p)의 열린 이슈(들여쓰기 = 아래 일):")
        self.assertTrue(lines[1].startswith("[메인] %s" % m["code"]))
        self.assertTrue(lines[2].startswith("  └ [서브] %s" % a["code"]))
        self.assertTrue(lines[3].startswith("    └ [엑스트라] %s" % x["code"]))
        self.assertTrue(lines[5].startswith("  └ [서브] %s" % b["code"]))

    def test_open_item_under_a_closed_parent_says_so(self):
        db, m, a, b, x, y = tree3()
        ic.update_issue(db, y["code"], AT, status=ic.ST_DONE)
        db["issues"][str(a["n"])]["st"] = ic.ST_DONE            # 서브만 끝나고 그 아래 하나가 열린 채(옛 기록 모양)
        lst = ic.open_list_text(db, AT, "p")
        self.assertIn("[엑스트라] %s 「팝업 레퍼런스 모으기」(진행) ← %s 밑(그 이슈는 끝남)" % (x["code"], a["code"]), lst)

    def test_limit_counts_the_rest(self):
        db = ic.empty_db()
        for k in range(20):
            ic.new_issue(db, "일 %d" % k, AT, proj="p", name="work-item-%s" % "abcdefghijklmnopqrst"[k])
        lst = ic.open_list_text(db, AT, "p", limit=15)
        self.assertTrue(lst.endswith("외 5개"), lst)

    def test_session_start_and_every_turn_carry_rule_and_tree(self):
        data, w = F.tmpdir("it-auto-d-", self), F.tmpdir("it-auto-w-", self)
        db, m, a, b, x, y = tree3()
        for it in db["issues"].values():
            it["proj"] = os.path.basename(w)
        save(data, db)
        out = run_hook("SessionStart", {"session_id": "s1", "cwd": w, "source": "startup"}, data, CLAUDE_PROJECT_DIR=w)
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn(RULE_HEAD, ctx)
        self.assertIn("    └ [엑스트라] %s" % x["code"], ctx)
        out = run_hook("UserPromptSubmit", {"session_id": "s1", "cwd": w, "prompt": "다음 일 해 줘"}, data, CLAUDE_PROJECT_DIR=w)
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertTrue(ctx.startswith(ic.short_text()), ctx[:80])
        self.assertNotIn(RULE_HEAD, ctx)
        self.assertIn("  └ [서브] %s" % a["code"], ctx)


class RulePlaces(unittest.TestCase):
    def test_default_places_are_desc_start_turn(self):
        self.assertEqual(ic.guide_places({}), {"desc", "start", "turn"})
        self.assertFalse(ic.rule_on(ic.guide_places({"ISSUE_TRACKER_GUIDE": "off"})))

    def test_tool_description_carries_the_rule_in_a_normal_folder(self):
        data, w = F.tmpdir("it-auto-d-", self), F.tmpdir("it-auto-w-", self)
        init, tools = tools_list(data, w, CLAUDE_PROJECT_DIR=w)
        self.assertIn(RULE_HEAD, tools["issue_new"]["description"])
        self.assertNotIn(RULE_HEAD, tools["issue_update"]["description"])
        self.assertNotIn("instructions", init)                      # mcp 자리는 기본이 아니다
        self.assertIn("parent", tools["issue_update"]["inputSchema"]["properties"])
        self.assertIn("from", tools["issue_new"]["inputSchema"]["properties"])
        init, tools = tools_list(data, w, CLAUDE_PROJECT_DIR=w, ISSUE_TRACKER_GUIDE="off")
        self.assertNotIn(RULE_HEAD, tools["issue_new"]["description"])
        init, tools = tools_list(data, w, CLAUDE_PROJECT_DIR=w, ISSUE_TRACKER_GUIDE="mcp")
        self.assertIn(RULE_HEAD, init["instructions"])
        self.assertNotIn(RULE_HEAD, tools["issue_new"]["description"])

    def _no_rule_anywhere(self, data, folder):
        init, tools = tools_list(data, folder, CLAUDE_PROJECT_DIR=folder, ISSUE_TRACKER_GUIDE="desc,start,turn,mcp")
        self.assertNotIn(RULE_HEAD, tools["issue_new"]["description"])
        self.assertNotIn("instructions", init)
        for ev, extra in (("SessionStart", {"source": "startup"}), ("UserPromptSubmit", {"prompt": "이 일 해 줘"})):
            out = run_hook(ev, dict({"session_id": "s1", "cwd": folder}, **extra), data, CLAUDE_PROJECT_DIR=folder,
                           ISSUE_TRACKER_GUIDE="desc,start,turn,mcp")
            ctx = (out.get("hookSpecificOutput") or {}).get("additionalContext", "")
            self.assertNotIn(RULE_HEAD, ctx, ev)
            self.assertNotIn(ic.short_text(), ctx, ev)

    def test_pm_folder_gets_no_rule(self):
        data, root = F.tmpdir("it-auto-d-", self), F.tmpdir("it-auto-pm-", self)
        F.pmcc_folder(root)
        self._no_rule_anywhere(data, root)

    def test_pm_folder_as_cwd_only_gets_no_rule(self):
        """작업 폴더만 PM 폴더 안이고 CLAUDE_PROJECT_DIR 은 바깥인 경우도 거절하는 자리다(쓰기 거절과 같은 판정)."""
        data, root, out = F.tmpdir("it-auto-d-", self), F.tmpdir("it-auto-pm-", self), F.tmpdir("it-auto-w-", self)
        F.pmcc_folder(root)
        for ev, extra in (("SessionStart", {"source": "startup"}), ("UserPromptSubmit", {"prompt": "이 일 해 줘"})):
            o = json.dumps(run_hook(ev, dict({"session_id": "s1", "cwd": root}, **extra), data, CLAUDE_PROJECT_DIR=out),
                           ensure_ascii=False)
            self.assertNotIn(RULE_HEAD, o, ev)
            self.assertNotIn(json.dumps(ic.short_text(), ensure_ascii=False)[1:-1], o, ev)   # 매 말 짧은 규칙도 없음
        o = json.dumps(run_hook("UserPromptSubmit", {"session_id": "s1", "cwd": out, "prompt": "이 일 해 줘"}, data,
                                CLAUDE_PROJECT_DIR=out), ensure_ascii=False)
        self.assertIn(json.dumps(ic.short_text(), ensure_ascii=False)[1:-1], o)          # 바깥 폴더에서는 짧은 규칙이 간다(맞대 봄)

    def test_mindshare_and_other_connected_folders_get_no_rule(self):
        data = F.tmpdir("it-auto-d-", self)
        ms, md = F.tmpdir("it-auto-ms-", self), F.tmpdir("it-auto-md-", self)
        F.mindshare_db(os.path.join(ms, "data", "mindshare.db"))
        registry.save_connection(data, ms, {"kind": "mindshare_ledger", "cfg": {"db": os.path.join(ms, "data", "mindshare.db")},
                                            "how": "auto"})
        F.md_folder(md)
        registry.save_connection(data, md, {"kind": "md_folder", "cfg": {"dir": os.path.join(md, "issues")}, "how": "asked"})
        self._no_rule_anywhere(data, ms)
        self._no_rule_anywhere(data, md)


class Words(unittest.TestCase):
    def test_no_long_dash_in_new_texts(self):
        db, m, a, b, x, y = tree3()
        texts = [ic.guide_text("tell", "mcp"), ic.guide_text("ask", "cli"), ic.short_text("mcp"), ic.short_text("cli"),
                 ic.WELCOME, ic.START_HINT, ic.new_notice(db, ic.find(db, a["code"])), ic.open_list_text(db, AT, "p")]
        for call in (lambda: ic.new_issue(db, "깊은 일", AT, parent=x["code"], proj="p", name="too-deep-work"),
                     lambda: ic.update_issue(db, a["code"], AT, move_to=x["code"]),
                     lambda: ic.update_issue(db, a["code"], AT, move_to=b["code"])):
            try:
                call()
            except ic.TrackerError as e:
                texts.append(str(e))
        self.assertEqual(len(texts), 11)
        for t in texts:
            self.assertNotIn("—", t)
            self.assertNotIn("원님", t)

    def test_welcome_and_rule_do_not_wait_for_the_magic_words(self):
        self.assertNotIn("「이슈로 만들어」라고 하면", ic.WELCOME)
        self.assertIn("알아서", ic.WELCOME)
        g = ic.guide_text()
        self.assertIn("「이슈 만들어」라고 하지 않아도", g)
        self.assertIn("만들기 전에 묻지 않는다", g)
        self.assertNotIn("서브 이슈로 남길까요", g)

    def test_cli_rule_names_the_terminal_flags(self):
        g = ic.guide_text("tell", "cli")
        for w in ('issue-tracker new "<제목>"', "--parent", "--from", "--later", "--detach", "issue-tracker list"):
            self.assertIn(w, g)
        self.assertNotIn("issue_new", g)

    def test_known_limit_sentence_is_in_the_readme(self):
        s = "앱 일반 대화에서 Sonnet·Haiku 는 자동으로 잘 만들지 않을 수 있음(흉내 대역 측정 · 실제 앱 미검증) · 그때는 『이슈로 만들어』라고 말하면 됨"
        readme = F.read(os.path.join(PLUGIN, "README.md"))
        self.assertIn(s, readme)


if __name__ == "__main__":
    unittest.main()
