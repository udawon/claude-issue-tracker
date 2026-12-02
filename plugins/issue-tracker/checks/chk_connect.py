"""연결 구조 시험 — 이슈가 어디 있든(연결 대상 6종) 같은 규칙으로 잊힘을 판정하고, 창이 읽는 자료 모양을 낸다.

lib/connect/ : connectors(대상별 읽기) · judge(잊힘 한 규칙) · payload(창 자료) · feed(창 입구) · follow(따라가기 신호) · registry(연결 기억).
연결 대상 6종 = 이 컴퓨터 기록(플러그인) · PM 이슈 파일 · Mindshare 장부 · md 이슈 폴더 · 할 일 파일 · GitHub 이슈.
노션은 연결하지 않는다(2026-11-30 결정) — 연결 대상에 없고 권하지도 않는다.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "lib", "connect"))

import support as F  # noqa: E402
import issues_core as ic  # noqa: E402
import judge as J  # noqa: E402
import feed  # noqa: E402
import follow  # noqa: E402
import payload as PL  # noqa: E402
import registry  # noqa: E402
from connectors import KINDS, LABELS, plugin_store, pmcc_files, mindshare_ledger, md_folder, todo_file, github_issues  # noqa: E402

T = "2026-11-30"
PY = sys.executable
#: 실제 이슈 창 자료(command-center/lib/issue_tree.py 출력)의 열쇠 — 2026-11-30 실제 출력에서 뽑음
REAL = {"top": ["finished_trees", "meta", "trees"],
        "meta": ["as_of", "counts", "generator", "schema", "sig", "thresholds", "warnings", "warnings_short"],
        "counts": ["broken_links", "cycles_broken", "duplicate_ids", "finished_trees", "forgotten", "issues", "open",
                   "states", "status_unknown", "trees"],
        "tree": ["code", "counts", "forgotten", "has_forgotten", "nodes", "open", "recency", "root", "size"],
        "node": ["code", "days", "depth", "hold_reasons", "id", "last_activity", "last_basis", "link_kind", "parent",
                 "since", "since_basis", "stalled", "state", "status", "title"],
        "finished": ["code", "last_activity", "root", "size", "title"]}
NODE_OPTIONAL = {"hold_reasons", "stalled", "detached", "detached_from", "code_stale", "broken_link", "broken_conditions"}


def by_key(res):
    return {r["key"]: r for r in res["records"]}


def R(key, last, **kw):
    r = {"key": key, "title": key, "closed": False, "parent": None, "detached": False, "last": last,
         "last_basis": "시험", "waits": [], "status": "open"}
    r.update(kw)
    return r


class Targets(unittest.TestCase):
    def test_six_targets_and_no_notion(self):
        self.assertEqual(sorted(KINDS), ["github_issues", "md_folder", "mindshare_ledger", "plugin_store", "pmcc_files",
                                         "todo_file"])
        self.assertEqual(sorted(LABELS), sorted(KINDS))
        self.assertFalse(os.path.exists(os.path.join(PLUGIN, "lib", "connect", "connectors", "notion_tasks.py")))
        for root, _, files in os.walk(os.path.join(PLUGIN, "lib")):
            for f in files:
                if f.endswith(".py"):
                    src = F.read(os.path.join(root, f)).lower()
                    self.assertNotIn("notion", src, f)


class PluginStore(unittest.TestCase):
    def test_reads_only_this_folder_and_maps_hold(self):
        with tempfile.TemporaryDirectory() as d:
            F.plugin_store(d)
            res = plugin_store.read({"data_dir": d, "proj": "app"}, T)
            rs = by_key(res)
            self.assertEqual(sorted(rs), ["IT-1", "IT-2", "IT-3"])
            self.assertEqual(rs["IT-2"]["parent"], "IT-1")
            self.assertEqual(rs["IT-2"]["waits"], [{"kind": "issue", "what": "IT-1"}])
            self.assertTrue(rs["IT-3"]["closed"])
            self.assertEqual(rs["IT-1"]["code"], "A")
            out = J.judge(res["records"], T)
            self.assertEqual(out["IT-1"]["state"], J.ST_RUN)       # 끝낸 서브(11/27)가 메인을 살림
            self.assertEqual(out["IT-2"]["state"], J.ST_HOLD)      # 메인이 열려 있어 기다림

    def test_missing_store_is_empty_not_error(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(plugin_store.read({"data_dir": d, "proj": "x"}, T)["records"], [])


class Mindshare(unittest.TestCase):
    def test_ledger_read_only_and_waits(self):
        with tempfile.TemporaryDirectory() as d:
            db = F.mindshare_db(os.path.join(d, "book.sqlite"))
            before = os.path.getmtime(db)
            res = mindshare_ledger.read({"db": db}, T)
            rs = by_key(res)
            self.assertEqual(rs["AB-1"]["parent"], "AB")
            self.assertEqual(rs["AC"]["waits"][0]["kind"], "external")
            self.assertEqual(rs["AD"]["waits"], [])
            self.assertEqual(rs["AD"].get("stalled"), "보류")
            self.assertTrue(rs["AE"]["closed"])
            out = J.judge(res["records"], T)
            self.assertEqual([out[k]["state"] for k in ("AB", "AC", "AD")], [J.ST_RUN, J.ST_HOLD, J.ST_GONE])
            self.assertEqual(os.path.getmtime(db), before)


class MindshareDetached(unittest.TestCase):
    """Mindshare 장부는 부모가 닫히면 아직 열린 파생 하위를 맨 위 메인으로 떼어 내고 새 번호를 붙인다(Mindshare storage.py _promote ·
    split_at · origin_parent_id). 창은 그 일을 진짜 메인과 갈라 「(옛 부모 에서 떼어 냄)」으로 보인다 · 장부는 읽기만 · 다시 잇지 않는다."""

    def ledger(self, d, extra):
        db = F.mindshare_db(os.path.join(d, "book.sqlite"))
        import sqlite3
        c = sqlite3.connect(db)
        c.executemany("INSERT INTO issues VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", extra)
        c.commit()
        c.close()
        return db

    def test_detached_mains_carry_their_old_parent_from_the_ledger(self):
        at = "2026-11-28T00:00:00+00:00"
        with tempfile.TemporaryDirectory() as d:
            db = self.ledger(d, [
                ("EQ", None, "떼어 낸 일", "파생", "대기", at, at, None, at, "AB", "AB-3", None, "u6"),
                ("ER", None, "옛 부모 모름", "파생", "진행", at, at, None, at, None, None, None, "u7"),
                ("AB-2", "AB", "다시 이은 일", "파생", "진행", at, at, None, at, "AC", None, None, "u8"),
                ("ES", None, "그냥 메인", "필수", "진행", at, at, None, None, None, None, None, "u9")])
            before = os.path.getmtime(db)
            res = mindshare_ledger.read({"db": db}, T)
            p = PL.build(res["records"], T, {"kind": "mindshare_ledger", "key": "ms"}, "sig")
            nodes = {n["id"]: n for t in p["trees"] for n in t["nodes"]}
            self.assertEqual(nodes["EQ"].get("detached_from"), "AB")              # 장부의 옛 부모 번호
            self.assertEqual(nodes["ER"].get("detached_from"), "")                # 모르면 빈 글(창은 「(떼어 냄)」만)
            self.assertNotIn("detached_from", nodes["AB-2"])                     # 다시 이어진 일은 표시 없음(플러그인 규칙과 같음)
            self.assertNotIn("detached_from", nodes["ES"])
            self.assertEqual(nodes["EQ"]["depth"], 0)                            # 다시 잇지 않는다(장부가 정본)
            self.assertEqual(os.path.getmtime(db), before)

    def test_an_old_ledger_without_the_old_parent_column_still_reads(self):
        with tempfile.TemporaryDirectory() as d:
            import sqlite3
            db = os.path.join(d, "book.sqlite")
            c = sqlite3.connect(db)
            c.executescript("CREATE TABLE issues(id TEXT PRIMARY KEY, parent_id TEXT, title TEXT, status TEXT, created_at TEXT, "
                            "last_activity_at TEXT, closed_at TEXT, split_at TEXT); CREATE TABLE decisions(id TEXT, issue_id TEXT, "
                            "status TEXT);")
            c.execute("INSERT INTO issues VALUES ('EQ',NULL,'떼어 낸 일','진행','2026-11-28','2026-11-28',NULL,'2026-11-28')")
            c.commit()
            c.close()
            res = mindshare_ledger.read({"db": db}, T)
            self.assertEqual(res["warnings"], [])
            self.assertEqual(by_key(res)["EQ"].get("detached_from"), "")

    def test_the_plugin_store_gives_the_same_mark(self):
        """플러그인 자체 이슈도 같은 꼴(README 「떼어 낸 이슈의 옛 부모」 · 목록 글과 같은 옛 부모 이름)."""
        at = ic.parse_t("2026-11-28T03:00:00+00:00")
        db = ic.empty_db()
        a, _ = ic.new_issue(db, "메인", at, proj="p", name="main-work")
        x, _ = ic.new_issue(db, "떼어 낼 서브", at, parent=a["code"], name="detach-me", proj="p")
        y, _ = ic.new_issue(db, "남은 서브", at, parent=a["code"], name="stay-sub", proj="p")
        ic.update_issue(db, x["code"], at, detach=True)
        with tempfile.TemporaryDirectory() as d:
            F.write(os.path.join(d, "issues.json"), json.dumps(db, ensure_ascii=False))
            res = plugin_store.read({"data_dir": d, "proj": "p"}, T)
            p = PL.build(res["records"], T, {"kind": "plugin_store", "key": "p"}, "sig")
            nodes = {n["code"]: n for t in p["trees"] for n in t["nodes"]}
            self.assertEqual(nodes[x["code"]].get("detached_from"), a["code"])
            self.assertEqual(nodes[x["code"]].get("detached_from"), ic.detached_from(x))
            self.assertNotIn("detached_from", nodes[y["code"]])
            self.assertNotIn("detached_from", nodes[a["code"]])


class MdFolder(unittest.TestCase):
    def test_frontmatter_heading_dates_and_readme_skip(self):
        with tempfile.TemporaryDirectory() as root:
            d = F.md_folder(root)
            res = md_folder.read({"dir": d}, T)
            rs = by_key(res)
            self.assertEqual(sorted(rs), ["login-copy", "login-fix", "slow-page", "wait-vendor"])
            self.assertEqual(rs["login-fix"]["title"], "로그인 오류 고치기")
            self.assertEqual(rs["login-copy"]["parent"], "login-fix")
            self.assertTrue(rs["login-copy"]["closed"])
            self.assertEqual(rs["slow-page"]["title"], "느린 화면 살피기")
            self.assertEqual(rs["slow-page"]["last"], "2026-11-27")          # 날짜 줄이 파일 고친 날보다 앞선다
            self.assertEqual(rs["wait-vendor"]["waits"], [{"kind": "date", "what": "2026-12-10"}])
            out = J.judge(res["records"], T)
            self.assertEqual(out["wait-vendor"]["state"], J.ST_HOLD)


class TodoFile(unittest.TestCase):
    def test_checkbox_indent_is_tree(self):
        with tempfile.TemporaryDirectory() as root:
            p = F.todo_file(root)
            res = todo_file.read({"file": p}, T)
            recs = res["records"]
            self.assertEqual([r["title"] for r in recs], ["결제 화면 정리", "버튼 문구", "색 바꾸기", "로그인 고침", "오래된 일"])
            self.assertEqual(recs[1]["parent"], recs[0]["key"])
            self.assertTrue(recs[2]["closed"])
            self.assertEqual(recs[0]["last"], "2026-11-20")
            self.assertEqual(recs[4]["last"], "2026-10-01")                # 날짜 없으면 파일 고친 날
            self.assertEqual(recs[4]["last_basis"], "파일 고친 날")


class GitHub(unittest.TestCase):
    def test_gh_json_maps_parent_and_blocked(self):
        rows = [{"number": 10, "title": "결제 개편", "state": "OPEN", "createdAt": "2026-10-01T00:00:00Z",
                 "updatedAt": "2026-10-02T00:00:00Z", "closedAt": None, "body": ""},
                {"number": 11, "title": "환불 막기", "state": "CLOSED", "createdAt": "2026-10-03T00:00:00Z",
                 "updatedAt": "2026-11-25T00:00:00Z", "closedAt": "2026-11-25T00:00:00Z", "body": "Parent: #10"},
                {"number": 12, "title": "쿠폰", "state": "OPEN", "createdAt": "2026-10-03T00:00:00Z",
                 "updatedAt": "2026-10-04T00:00:00Z", "closedAt": None, "body": "part of #10\nblocked by #99"}]
        res = github_issues.read({"repo": "demo/app"}, T, runner=lambda argv: json.dumps(rows))
        rs = by_key(res)
        self.assertEqual(rs["#11"]["parent"], "#10")
        self.assertEqual(rs["#12"]["parent"], "#10")
        self.assertEqual(rs["#12"]["waits"], [{"kind": "issue", "what": "#99"}])
        self.assertEqual(rs["#10"]["code"], "#10")
        out = J.judge(res["records"], T)
        self.assertEqual(out["#10"]["state"], J.ST_RUN)
        self.assertEqual(out["#12"]["broken_conditions"], ["#99"])     # 목록 밖 이슈 = 확인 못 함

    def test_gh_failure_is_warning_not_crash(self):
        def boom(argv):
            raise OSError("gh 없음")
        res = github_issues.read({"repo": "demo/app"}, T, runner=boom)
        self.assertEqual(res["records"], [])
        self.assertTrue(res["warnings"])

    def test_network_only_through_gh_in_the_github_connector(self):
        """네트워크를 쓰는 길은 GitHub 연결 하나(gh 명령)뿐 — 그 폴더가 GitHub 을 골랐을 때만 불린다(README 예외 한 줄)."""
        hits = []
        for root, _, files in os.walk(PLUGIN):
            for f in files:
                if f.endswith(".py") and "checks" not in root:
                    src = F.read(os.path.join(root, f))
                    if '["gh"' in src or "['gh'" in src:
                        hits.append(f)
        self.assertEqual(hits, ["github_issues.py"])


class Pmcc(unittest.TestCase):
    def test_team_pm_folder_issue_files(self):
        with tempfile.TemporaryDirectory() as root:
            F.pmcc_folder(root, team=True)
            res = pmcc_files.read({"root": root}, T)
            rs = by_key(res)
            self.assertEqual(rs["ISS-2026-11-02-sub"]["parent"], "ISS-2026-11-01-main")
            self.assertTrue(any(w.get("what") == "2026-12-10" for w in rs["ISS-2026-11-02-sub"]["waits"]))
            out = J.judge(res["records"], T)
            self.assertEqual(out["ISS-2026-11-02-sub"]["state"], J.ST_HOLD)
            self.assertEqual(out["ISS-2026-11-01-main"]["state"], J.ST_GONE)   # 서브도 11/03 뒤로 안 움직임

    def test_codes_not_written(self):
        with tempfile.TemporaryDirectory() as root:
            F.pmcc_folder(root, team=True)
            pmcc_files.read({"root": root}, T)
            self.assertFalse(os.path.exists(os.path.join(root, ".pmcc", "state", "issue_codes.json")))


class Thresholds(unittest.TestCase):
    def test_boundaries_7_8_14_15(self):
        out = J.judge([R("d7", "2026-11-23"), R("d8", "2026-11-22"), R("d14", "2026-11-16"), R("d15", "2026-11-15")], T)
        self.assertEqual([out[k]["state"] for k in ("d7", "d8", "d14", "d15")],
                         [J.ST_RUN, J.ST_FADING, J.ST_FADING, J.ST_GONE])
        self.assertEqual(out["d8"]["days"], 8)

    def test_closed_is_done_whatever_age(self):
        self.assertEqual(J.judge([R("c", "2026-01-01", closed=True)], T)["c"]["state"], J.ST_DONE)

    def test_future_last_is_capped_to_today(self):
        self.assertEqual(J.judge([R("f", "2026-12-25")], T)["f"]["days"], 0)

    def test_missing_date_is_flagged_not_silently_fresh(self):
        self.assertTrue(J.judge([R("n", None)], T)["n"].get("no_date"))

    def test_same_thresholds_as_the_plugin_record(self):
        self.assertEqual((J.RUN_MAX_DAYS, J.FADING_MAX_DAYS), (ic.RUN_MAX_DAYS, ic.FADING_MAX_DAYS))
        self.assertEqual((J.ST_FADING, J.ST_GONE), (ic.V_FADING, ic.V_GONE))


class Waits(unittest.TestCase):
    def test_wait_within_7_days_is_run_with_mark(self):
        out = J.judge([R("w", "2026-11-28", waits=[{"kind": "date", "what": "2026-12-10"}])], T)
        self.assertEqual(out["w"]["state"], J.ST_RUN)
        self.assertEqual(out["w"]["hold_reasons"], [{"src": "date", "what": "2026-12-10"}])

    def test_day_7_with_wait_is_still_run(self):
        out = J.judge([R("w7", "2026-11-23", waits=[{"kind": "date", "what": "2026-12-10"}])], T)
        self.assertEqual((out["w7"]["state"], out["w7"]["days"]), (J.ST_RUN, 7))
        out = J.judge([R("w8", "2026-11-22", waits=[{"kind": "date", "what": "2026-12-10"}])], T)
        self.assertEqual(out["w8"]["state"], J.ST_HOLD)

    def test_status_word_alone_is_not_a_wait(self):
        out = J.judge([R("b", "2026-10-01", status="blocked", stalled="blocked")], T)
        self.assertEqual(out["b"]["state"], J.ST_GONE)
        self.assertEqual(out["b"]["stalled"], "blocked")

    def test_met_date_restarts_clock(self):
        out = J.judge([R("m", "2026-10-01", waits=[{"kind": "date", "what": "2026-11-20"}])], T)
        self.assertEqual((out["m"]["since"], out["m"]["since_basis"], out["m"]["state"]),
                         ("2026-11-20", "조건 채워진 날", J.ST_FADING))

    def test_issue_wait_open_closed_missing_self_loop(self):
        recs = [R("a", "2026-10-01", waits=[{"kind": "issue", "what": "b"}]), R("b", "2026-10-01"),
                R("c", "2026-10-01", waits=[{"kind": "issue", "what": "done"}]), R("done", "2026-11-25", closed=True),
                R("x", "2026-10-01", waits=[{"kind": "issue", "what": "nope"}, {"kind": "issue", "what": "x"}]),
                R("l1", "2026-10-01", waits=[{"kind": "issue", "what": "l2"}]),
                R("l2", "2026-10-01", waits=[{"kind": "issue", "what": "l1"}])]
        out = J.judge(recs, T)
        self.assertEqual(out["a"]["state"], J.ST_HOLD)
        self.assertEqual(out["c"]["since"], "2026-11-25")
        self.assertEqual(out["x"]["state"], J.ST_GONE)
        self.assertEqual(out["x"]["broken_conditions"], ["nope", "x"])
        self.assertEqual(out["l1"]["state"], J.ST_GONE)
        self.assertIn("LOOP:l2", out["l1"]["broken_conditions"])

    def test_invalid_date_is_broken(self):
        out = J.judge([R("i", "2026-10-01", waits=[{"kind": "date", "what": "2026-13-45"}])], T)
        self.assertEqual((out["i"]["state"], out["i"]["broken_conditions"]), (J.ST_GONE, ["2026-13-45"]))

    def test_external_wait_open_and_met(self):
        out = J.judge([R("e1", "2026-10-01", waits=[{"kind": "external", "what": "D-1", "open": True}]),
                       R("e2", "2026-10-01", waits=[{"kind": "external", "what": "D-2", "open": False,
                                                     "met_at": "2026-11-27"}])], T)
        self.assertEqual(out["e1"]["state"], J.ST_HOLD)
        self.assertEqual((out["e2"]["state"], out["e2"]["since"]), (J.ST_RUN, "2026-11-27"))


class Propagation(unittest.TestCase):
    def test_sub_activity_keeps_main_alive(self):
        out = J.judge([R("M", "2026-10-01"), R("S", "2026-11-28", parent="M"), R("X", "2026-10-02", parent="S")], T)
        self.assertEqual((out["M"]["state"], out["M"]["last"], out["M"]["last_basis"]), (J.ST_RUN, "2026-11-28", "서브 활동"))
        self.assertEqual(out["X"]["state"], J.ST_GONE)                # 아래로는 안 내려간다

    def test_closed_sub_close_date_counts(self):
        self.assertEqual(J.judge([R("M", "2026-10-01"), R("S", "2026-11-26", parent="M", closed=True)], T)["M"]["state"],
                         J.ST_RUN)

    def test_detached_sub_does_not_lift(self):
        self.assertEqual(J.judge([R("M", "2026-10-01"), R("S", "2026-11-28", parent=None, detached=True)], T)["M"]["state"],
                         J.ST_GONE)

    def test_parent_cycle_terminates(self):
        out = J.judge([R("p", "2026-10-01", parent="q"), R("q", "2026-11-29", parent="p")], T)
        self.assertIn(out["p"]["state"], (J.ST_RUN, J.ST_GONE))


class Contract(unittest.TestCase):
    def check(self, p):
        self.assertTrue(set(REAL["top"]) <= set(p))
        self.assertTrue(set(REAL["meta"]) <= set(p["meta"]))
        self.assertTrue(set(REAL["counts"]) <= set(p["meta"]["counts"]))
        for t in p["trees"]:
            self.assertTrue(set(REAL["tree"]) <= set(t), set(REAL["tree"]) - set(t))
            for n in t["nodes"]:
                self.assertTrue(set(REAL["node"]) - NODE_OPTIONAL <= set(n), set(REAL["node"]) - NODE_OPTIONAL - set(n))
        for f in p["finished_trees"]:
            self.assertTrue(set(REAL["finished"]) <= set(f))

    def test_every_target_yields_window_keys(self):
        with tempfile.TemporaryDirectory() as d:
            F.plugin_store(os.path.join(d, "pd"))
            F.mindshare_db(os.path.join(d, "ms", "book.sqlite"))
            mdd = F.md_folder(os.path.join(d, "md"))
            todo = F.todo_file(os.path.join(d, "td"))
            F.pmcc_folder(os.path.join(d, "pm"), team=True)
            cfgs = [("plugin_store", {"data_dir": os.path.join(d, "pd"), "proj": "app"}),
                    ("mindshare_ledger", {"db": os.path.join(d, "ms", "book.sqlite")}),
                    ("md_folder", {"dir": mdd}), ("todo_file", {"file": todo}),
                    ("pmcc_files", {"root": os.path.join(d, "pm")})]
            for kind, cfg in cfgs:
                with self.subTest(kind=kind):
                    p = feed.payload_for({"kind": kind, "cfg": cfg}, T, codes_dir=os.path.join(d, "codes"))
                    self.check(p)
                    self.assertEqual(p["meta"]["source"]["kind"], kind)
                    self.assertTrue(p["trees"] or p["finished_trees"])
                    self.assertTrue(all(n["code"] for t in p["trees"] for n in t["nodes"]), kind)

    def test_first_seen_codes_are_stable(self):
        with tempfile.TemporaryDirectory() as d:
            mdd = F.md_folder(os.path.join(d, "md"))
            src = {"kind": "md_folder", "cfg": {"dir": mdd}}
            a = feed.payload_for(src, T, codes_dir=os.path.join(d, "codes"))
            F.write(os.path.join(mdd, "aaa-new.md"), "---\nstatus: open\ncreated: 2026-01-01\n---\n# 새 일\n")
            b = feed.payload_for(src, T, codes_dir=os.path.join(d, "codes"))
            cb = {n["id"]: n["code"] for t in b["trees"] for n in t["nodes"]}
            for t in a["trees"]:
                for n in t["nodes"]:
                    self.assertEqual(cb[n["id"]], n["code"])


def human(folder, session="s1", prompt="이거 좀 봐 줘"):
    return {"hook_event_name": "UserPromptSubmit", "cwd": folder, "session_id": session, "prompt": prompt}


class FollowAndPin(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.data, self.state = os.path.join(d, "data"), os.path.join(d, "state")
        os.makedirs(self.data)
        self.md_root = os.path.join(d, "projmd")
        F.md_folder(self.md_root)
        self.other = os.path.join(d, "app")
        os.makedirs(self.other)
        F.plugin_store(self.data)
        registry.save_connection(self.data, self.md_root, {"kind": "md_folder", "cfg": {"dir": os.path.join(self.md_root, "issues")}, "how": "asked"})

    def tearDown(self):
        self.tmp.cleanup()

    def run_feed(self, *extra):
        out = os.path.join(self.tmp.name, "out.json")
        self.assertEqual(feed.main(["--data", self.data, "--state", self.state, "--today", T, "--out", out] + list(extra)), 0)
        with open(out, encoding="utf-8") as fh:
            return json.load(fh)

    def test_follows_last_human_folder(self):
        follow.record(self.data, human(self.md_root), {}, now=1000.0)
        p = self.run_feed()
        self.assertEqual(p["meta"]["source"]["kind"], "md_folder")
        follow.record(self.data, human(self.other), {}, now=1001.0)
        p2 = self.run_feed()
        self.assertEqual(p2["meta"]["source"]["kind"], "plugin_store")      # 연결이 없는 폴더 = 이 컴퓨터 기록(그 폴더 이름)
        self.assertEqual(p2["meta"]["source"]["folder_name"], "app")
        self.assertNotEqual(p["meta"]["sig"], p2["meta"]["sig"])
        self.assertEqual([t["name"] for t in p2["meta"]["tabs"]], ["app", "projmd"])

    def test_pin_beats_follow_and_if_changed(self):
        follow.record(self.data, human(self.md_root), {}, now=1000.0)
        feed.set_pin(self.state, registry.folder_key(self.md_root))
        follow.record(self.data, human(self.other), {}, now=1001.0)
        p = self.run_feed()
        self.assertEqual(p["meta"]["source"]["kind"], "md_folder")
        self.assertTrue(p["meta"]["source"]["pinned"])
        self.assertEqual(self.run_feed("--if-changed", p["meta"]["sig"]), {"same": True, "sig": p["meta"]["sig"]})
        feed.set_pin(self.state, None)
        self.assertEqual(self.run_feed("--if-changed", p["meta"]["sig"])["meta"]["source"]["kind"], "plugin_store")

    def test_pin_unknown_folder_shows_nothing_not_everything(self):
        feed.set_pin(self.state, "0123456789abcdef")
        self.assertEqual(self.run_feed()["meta"]["counts"]["issues"], 0)

    def test_no_signal_yet_falls_back_to_root(self):
        self.assertEqual(self.run_feed("--root", self.md_root)["meta"]["source"]["kind"], "md_folder")


class WindowEntryInstalled(unittest.TestCase):
    """창 입구(feed.py)도 훅·도구 서버와 같은 기록 폴더를 쓴다 — 기록 폴더 계산은 lib/issues_core.resolve_data_dir 하나.
    창은 Claude Code 밖에서 돌아 CLAUDE_PLUGIN_DATA 를 못 받는다. 장터 설치본이면 설치 자리에서 계산해야 하고,
    더 최근에 바뀐 다른 issue-tracker* 기록(옛 판·개발판)으로 가면 안 된다(시제품의 따로 짠 계산이 그랬다)."""

    def test_feed_in_an_installed_copy_reads_the_install_record(self):
        tmp = F.tmpdir("it-feed-", self)
        cfg = os.path.join(tmp, "cfg")
        root = os.path.join(cfg, "plugins", "cache", "claude-issue-tracker", "issue-tracker", "1.0.0")
        shutil.copytree(PLUGIN, root, ignore=shutil.ignore_patterns("__pycache__"))
        work = os.path.join(tmp, "work")
        os.makedirs(work)
        mine = os.path.join(cfg, "plugins", "data", "issue-tracker-claude-issue-tracker")
        other = os.path.join(cfg, "plugins", "data", "issue-tracker-inline")
        for d, title in ((mine, "설치본 기록의 일"), (other, "다른 기록의 일")):
            st = ic.Store(d)
            with st.tx() as db:
                ic.new_issue(db, title, ic.parse_t("2026-11-28T03:00:00+00:00"), proj="work")
        os.utime(os.path.join(other, "issues.json"), None)                 # 다른 기록이 더 최근
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env["CLAUDE_CONFIG_DIR"] = cfg
        p = subprocess.run([PY, "-I", "-B", os.path.join(root, "lib", "connect", "feed.py"), "--root", work,
                            "--today", T], capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        titles = [n["title"] for t in json.loads(p.stdout)["trees"] for n in t["nodes"]]
        self.assertEqual(titles, ["설치본 기록의 일"])


class Filters(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = os.path.join(self.tmp.name, "data")
        self.a = os.path.join(self.tmp.name, "a")
        self.b = os.path.join(self.tmp.name, "b")
        os.makedirs(self.a)
        os.makedirs(self.b)

    def tearDown(self):
        self.tmp.cleanup()

    def cur(self):
        return follow.load(self.data)["current"]["name"]

    def test_human_moves_machine_does_not(self):
        follow.record(self.data, human(self.a), {}, now=1.0)
        cases = [human(self.b, prompt="<task-notification>\n<task-id>x</task-id>"),
                 dict(human(self.b), agent_id="abc"),
                 human(self.b, prompt="Your claude.ai usage limit has reset. Continue the task you were working on "
                                      "when the limit was reached; do not repeat work that is already complete."),
                 human(self.b, prompt="<scheduled-task name='x'>")]
        for c in cases:
            follow.record(self.data, c, {}, now=2.0)
            self.assertEqual(self.cur(), "a", c["prompt"][:30])
        follow.record(self.data, human(self.b), {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}, now=3.0)
        self.assertEqual(self.cur(), "a")
        follow.record(self.data, human(self.b), {"CLAUDE_CODE_ENTRYPOINT": "cli"}, now=4.0)
        self.assertEqual(self.cur(), "b")

    def test_wakeup_prompt_from_transcript_is_machine(self):
        tp = os.path.join(self.tmp.name, "t.jsonl")
        row = {"message": {"content": [{"type": "tool_use", "name": "CronCreate", "input": {"prompt": "[긴 작업 점검] 상태 봐"}}]}}
        F.write(tp, json.dumps(row, ensure_ascii=False) + "\n")
        follow.record(self.data, human(self.a), {}, now=1.0)
        follow.record(self.data, dict(human(self.b, prompt="[긴 작업 점검] 상태 봐"), transcript_path=tp), {}, now=2.0)
        self.assertEqual(self.cur(), "a")

    def test_pm_folder_still_signals(self):
        pm = os.path.join(self.tmp.name, "pm")
        F.pmcc_folder(pm, team=True)
        follow.record(self.data, human(os.path.join(pm, "issues")), {}, now=1.0)
        cur = follow.load(self.data)["current"]
        self.assertEqual((cur["name"], cur["key"]), ("pm", registry.folder_key(pm)))

    def test_recent_dedup_and_cap(self):
        for i in range(12):
            d = os.path.join(self.tmp.name, "p%02d" % i)
            os.makedirs(d)
            follow.record(self.data, human(d), {}, now=float(i))
        follow.record(self.data, human(os.path.join(self.tmp.name, "p05")), {}, now=99.0)
        rec = follow.load(self.data)["recent"]
        self.assertEqual(len(rec), follow.RECENT_MAX)
        self.assertEqual(rec[0]["name"], "p05")
        self.assertEqual(len({r["key"] for r in rec}), len(rec))

    def test_no_path_in_signal_file(self):
        follow.record(self.data, human(self.a), {}, now=1.0)
        with open(os.path.join(self.data, follow.FOLLOW_NAME), encoding="utf-8") as fh:
            raw = fh.read()
        self.assertNotIn(self.tmp.name, raw)
        self.assertEqual(oct(os.stat(os.path.join(self.data, follow.FOLLOW_NAME)).st_mode & 0o777), "0o600")


class Registry(unittest.TestCase):
    def test_connection_file_keeps_paths_private(self):
        """연결 기억에는 대상을 다시 읽으려고 경로가 남는다 — 권한 600 · 폴더 700(README 「무엇을 남기나」)."""
        with tempfile.TemporaryDirectory() as d:
            data = os.path.join(d, "data")
            work = os.path.join(d, "work")
            os.makedirs(work)
            registry.save_connection(data, work, {"kind": "md_folder", "cfg": {"dir": os.path.join(work, "issues")}, "how": "asked"})
            p = os.path.join(data, registry.CONN_NAME)
            self.assertEqual(oct(os.stat(p).st_mode & 0o777), "0o600")
            self.assertEqual(oct(os.stat(data).st_mode & 0o777), "0o700")
            self.assertEqual(registry.get_connection(data, work)["kind"], "md_folder")


if __name__ == "__main__":
    unittest.main()
