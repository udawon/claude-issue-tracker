"""큰 나무 보기 시험 — 메인 하나 밑 이슈가 아주 많은 나무(실제 장부에서 223건 · 148건)를 작은 창에서 버겁지 않게.

2026-12-02 원님 결정: 「추천 조합 — ㉮ 한 단계씩 + ㉯ 묶기(잊힌 잎도 묶음) + 잊힘 띠 로 진행해보자」 · 기본 보기 「전부」 ·
11/30 결정 「잊힌 이슈는 접지 않는다」는 큰 나무에서만 바꾸고 작은 나무는 지금처럼 다 펼친다.
규칙 정본 lib/connect/bigtree.py(BIG_TREE · group_kids · strip · list_lines) · 창은 같은 규칙의 한 벌 더(window/issue_window.html
⟦배치 판단⟧ bigLimit · groupKids · stripOf · bigListLines · drillVis · stripFit).

지킬 것:
  RuleTable          규칙 정본이 공용 표(support.BIG_CASES)대로 묶고 띠를 만든다
  WindowTwin         창이 같은 표에 같은 답(묶기 · 잊힌 잎 안 묶기 · 띠 · 목록 처음 모습) — 두 벌이 갈라지면 빨강
  OnePlace           기준값은 bigtree.BIG_TREE 한 곳: 자료 입구가 meta.big_tree 로 싣고, 창은 그 값만 읽는다
                     (값을 못 받으면 큰 나무 보기 없음 = 옛 그림) · 창·글 목록 어디에도 다른 기준 숫자를 두지 않는다
  SmallTreeAsBefore  기준 이하 나무는 지금 그대로: 목록은 잊힌 줄 하나하나 · 방사형은 옛 단계 고르기(전부·첫 가지·잊힌 가지)
  BigListLines       목록: 메인 · 띠 · 묶음 줄(닫힘) · 잊힘이 든 가지는 열림 · 나머지는 「아래 N」 닫힘 ·
                     누른 묶음·가지만 열림 · 보이는 프로젝트가 바뀌면 연 자리가 새로 시작
  DrillLayout        방사형 한 단계: 둘레 = 묶은 바로 아래 · 아래가 있는 이슈에 「아래 N」과 작은 고리 ·
                     340×500 안쪽(가운데 그림 칸 340×337)에서 이름표 없는 점 0 · 묶음은 잊힌 것부터 이름표
  FoldRule           목록에서 묶는 나무 = 큰 나무이면서 잊힌 이슈가 든 것(창 bigList = bigtree.folds_list) ·
                     잊힘 없는 큰 나무는 목록에서 지금처럼 한 줄로 접힌다(방사형은 큰 나무면 늘 한 단계씩)
  StripFit           띠가 폭에 안 들어가면 뒤 조각을 「외 k」로(앞 조각 = 잊힌 수가 많은 자리)
  TextList           글 목록(창이 못 뜨는 화면 · 앱 일반 대화): 같은 규칙 함수로 큰 나무만 — 같은 상태 더미는 한 줄 ·
                     잊힘 한 줄 · 「모두」는 다 편다 · 작은 나무는 지금 그대로 · Claude 가 읽는 목록(model_list)은 빠짐없이
  ForgottenMainCounted · StripPresses · OnlyToggle · NewDataKeepsPlace · Fits340 · WordsOneForm · DerivedMarkFromNewMain
                     실제 창 화면(맥 웹 보기 · 창은 안 띄움)에 자료를 넣고 눌러 본다: 잊힌 메인이 띠·명단·바닥줄·목록에서 같은 수(검증 A) ·
                     띠 조각 · 「외 N」 펼치기 · 목록 띠 · 잊힌 것만 · 새 자료 때 명단·목록 스크롤 · 340 폭 잘림 없음(검증 C·D) ·
                     수는 「잊혀진 a · 잊혀져가는 b」 한 꼴 · 출처로 만든 메인의 「(X에서 파생)」
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import unittest

import support as F  # noqa: E402  창 띄우기 덫 · 임시 폴더 · 공용 표

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "lib", "connect"))
HTML_FILE = os.path.join(PLUGIN, "window", "issue_window.html")
OSASCRIPT = "/usr/bin/osascript"


def bt():
    import bigtree                       # 늦은 import — 없는 판(옛 코드)에서는 이 시험만 빨갛게
    return bigtree


def canon_groups(groups):
    out = []
    for it in groups:
        if it["kind"] == "node":
            out.append("n:" + it["n"]["id"])
        else:
            out.append("b:%s:%s:%d:%s:%s" % (it["state"], ",".join(m["id"] for m in it["members"]), it["size"],
                                             "-" if it["dmin"] is None else it["dmin"],
                                             "-" if it["dmax"] is None else it["dmax"]))
    return out


def canon_strip(sp):
    return {"total": sp["total"], "gone": sp["gone"], "gone_n": sp["gone_n"], "fade_n": sp["fade_n"],
            "parts": [[p["kind"], p.get("id") or p.get("key"), p["n"], p["text"]] for p in sp["parts"]]}


def canon_lines(lines):
    out = []
    for ln in lines:
        k = ln["kind"]
        if k == "main":
            out.append("main:%s@0" % ln["n"]["id"])
        elif k == "strip":
            out.append("strip@%d" % ln["depth"])
        elif k == "bundle":
            out.append("bundle:%s@%d%s" % (ln["it"]["key"], ln["depth"], "+open" if ln.get("open") else ""))
        else:
            out.append("node:%s@%d%s%s" % (ln["n"]["id"], ln["depth"], " more %d" % ln["more"] if ln.get("more") else "",
                                           "+open" if ln.get("open") else ""))
    return out


# ── 창 덩어리(⟦배치 판단⟧)를 맥 기본 JavaScript 로 부른다 — 글자 폭은 고정 셈(chk_window_body 와 같은 셈) ──
PRELUDE = r'''
var FORG = {'잊혀져가는': 1, '잊혀진': 1};
var ORDER = ['끝남', '진행', '보류', '잊혀져가는', '잊혀진', '파일 없음'];
function tw(t, size, wt) { var w = 0; for (var i = 0; i < t.length; i++) { var c = t.charCodeAt(i);
  w += (c >= 0xAC00 && c <= 0xD7A3) ? 0.92 : (c === 32 ? 0.28 : 0.56); } return w * size * ((wt || 400) >= 600 ? 1.04 : 1); }
'''

DRIVER = r'''
function mdl(nodes, lim) { return model({meta: (lim === null ? null : {big_tree: lim}), trees: [{root: nodes[0].id, nodes: nodes}], finished_trees: []}).trees[0]; }
function cg(gs) { return gs.map(function (it) { if (it.kind === 'node') return 'n:' + it.n.id;
  return 'b:' + it.state + ':' + it.members.map(function (m) { return m.id; }).join(',') + ':' + it.size + ':' +
    (it.dmin === null ? '-' : it.dmin) + ':' + (it.dmax === null ? '-' : it.dmax); }); }
function cs(sp) { return {total: sp.total, gone: sp.gone, gone_n: sp.gone_n, fade_n: sp.fade_n,
  parts: sp.parts.map(function (p) { return [p.kind, p.id || p.key, p.n, p.text]; })}; }
function cl(L) { return L.map(function (ln) { var k = ln.kind;
  if (k === 'main') return 'main:' + ln.n.id + '@0';
  if (k === 'strip') return 'strip@' + ln.depth;
  if (k === 'bundle') return 'bundle:' + ln.it.key + '@' + ln.depth + (ln.open ? '+open' : '');
  if (k === 'summary') return 'summary@' + ln.depth;
  return 'node:' + ln.n.id + '@' + ln.depth + (ln.more ? ' more ' + ln.more : '') + (ln.open ? '+open' : ''); }); }
var SC = {};
SC.twin = function (cases) { return JSON.stringify(cases.map(function (c) {
  var tr = mdl(c.nodes, 0), P = tr.P, o = {groups: {}, groups_no_leaf: {}, strip: {}};
  Object.keys(c.groups).forEach(function (pid) { o.groups[pid] = cg(groupKids(P, pid, true)); });
  Object.keys(c.groups_no_leaf).forEach(function (pid) { o.groups_no_leaf[pid] = cg(groupKids(P, pid, false)); });
  Object.keys(c.strip).forEach(function (pid) { o.strip[pid] = cs(stripOf(P, pid, groupKids(P, pid, true))); });
  o.lines = cl(bigListLines(tr, {}));
  return o; })); };
SC.limit = function () { return JSON.stringify([bigLimit({meta: {big_tree: 50}}), bigLimit({meta: {big_tree: 0}}), bigLimit({meta: {}}) === Infinity,
  bigLimit({meta: null}) === Infinity, bigLimit(null) === Infinity, bigLimit({meta: {big_tree: '50'}}) === Infinity,
  bigLimit({meta: {big_tree: -1}}) === Infinity]); };
SC.big_flag = function (a) { var n = a.n, lim = a.lim, nodes = [{id: 'M', code: 'M', title: 'm', parent: null, state: '진행', depth: 0}];
  for (var i = 1; i < n; i++) nodes.push({id: 'M-' + i, code: 'M-' + i, title: 't' + i, parent: 'M', state: i % 3 ? '잊혀진' : '끝남', depth: 1, days: 20});
  var tr = mdl(nodes, lim); return JSON.stringify({big: tr.big, hasP: !!tr.P}); };
SC.lines = function (a) { var tr = mdl(a.nodes, a.lim), st = {bOpen: a.bOpen || {}, nOpen: a.nOpen || {}};
  return JSON.stringify(cl(bigList(tr) ? bigListLines(tr, st) : defaultLines(tr))); };
SC.fold_rule = function () { function n(s) { var nodes = [{id: 'M', code: 'M', title: 'm', parent: null, state: '진행', depth: 0}];
    for (var i = 1; i < s.size; i++) nodes.push({id: 'M-' + i, code: 'M-' + i, title: 't' + i, parent: 'M', state: i <= s.forg ? '잊혀진' : '끝남', depth: 1, days: 20});
    return bigList(mdl(nodes, s.lim)); }
  return JSON.stringify([n({size: 51, forg: 0, lim: 50}), n({size: 51, forg: 1, lim: 50}), n({size: 50, forg: 9, lim: 50}), n({size: 400, forg: 9, lim: null})]); };
// 큰 나무 모양(지어낸 것): 메인 아래 = 끝남 더미 24(그중 몇은 아래까지 끝남) · 진행 가지(아래 72: 진행·끝남 섞임) ·
// 잊혀져가는 가지 셋(아래 잎 57 · 22 · 4) · 진행 잎 하나 — 실제 장부의 큰 나무 모양을 본뜸(제목·번호는 지어냄)
function bigTree() {
  var nodes = [{id: 'X', code: 'X', title: '지어낸 큰 메인 이슈 — 설명', parent: null, state: '진행', depth: 0}], k = 0;
  function add(id, p, st, d, days, title) { nodes.push({id: id, code: id, title: title || ('지어낸 서브 ' + id + ' 화면 문구 고치기'), parent: p, state: st, depth: d, days: days}); }
  for (var i = 1; i <= 24; i++) { add('X-' + i, 'X', '끝남', 1, 30); if (i % 6 === 0) { add('X-' + i + '-1', 'X-' + i, '끝남', 2, 30); add('X-' + i + '-2', 'X-' + i, '끝남', 2, 30); } }
  add('X-41', 'X', '진행', 1, 1, '로그인 뒤 화면 정리');
  for (i = 1; i <= 72; i++) add('X-41-' + i, 'X-41', i % 3 ? '끝남' : '진행', 2, i % 3 ? 30 : 2);
  [['X-45', 57], ['X-46', 22], ['X-47', 4]].forEach(function (b) { add(b[0], 'X', '잊혀져가는', 1, 8, '옛 화면 확인거리 모음 ' + b[0]);
    for (var j = 1; j <= b[1]; j++) add(b[0] + '-' + j, b[0], '잊혀져가는', 2, 8); });
  add('X-49', 'X', '진행', 1, 0, '배포 반영 확인');
  return nodes;
}
SC.drill = function (a) {
  var nodes = bigTree(), tr = mdl(nodes, 50), P = tr.P, focus = a.focus || 'X', items = groupKids(P, focus, true);
  var vis = drillVis(P, focus, items), L = fitBounded(vis, a.w, a.h, DRILL_GAPS), bounds = {x0: -L.ox + 3, y0: -L.oy + 3, x1: a.w - L.ox - 3, y1: a.h - L.oy - 3};
  var out = {size: tr.nodes.length, big: tr.big, items: cg(items), g: L.g, s: L.s, over: !!L.over, unlabeled: [], titled: 0, outside: 0, rings: 0, below: {}};
  vis.all.forEach(function (v) { if (v.depth === 0) return; if (!v.lab) out.unlabeled.push(v.id); else { if (v.lab.va.l2) out.titled++;
      var r = v.lab.rect; if (r.x0 < bounds.x0 - 0.01 || r.y0 < bounds.y0 - 0.01 || r.x1 > bounds.x1 + 0.01 || r.y1 > bounds.y1 + 0.01) out.outside++; }
    if (v.ring) out.rings++; if (v.below) out.below[v.id] = v.below; });
  out.order = vis.all.slice().sort(function (p, q) { function pr(v) { if (v.depth === 0) return 0; if (v.kind === 'bundle') return FORG[v.state] ? 1 : 2; if (v.kind === 'node' && FORG[v.n.state]) return 1; return 3; }
    return pr(p) - pr(q) || p.i - q.i; }).map(function (v) { return v.id; }).slice(0, 4);
  return JSON.stringify(out);
};
SC.stripfit = function (a) { return JSON.stringify(a.widths.map(function (w) { return stripFit(a.parts, w); })); };
'''


@unittest.skipUnless(os.path.exists(OSASCRIPT), "맥 기본 JavaScript(osascript)가 없는 기계")
class _JS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = F.read(HTML_FILE)
        start, end = "⟦배치 판단 시작⟧", "⟦배치 판단 끝⟧"
        if src.count(start) != 1 or src.count(end) != 1:
            raise AssertionError("배치 판단 표시가 하나씩 있어야 한다")
        a = src.rfind("\n", 0, src.index(start)) + 1
        b = src.find("\n", src.index(end))
        cls.block = src[a:b]
        cls.tmp = F.tmpdir("it-bigtree-js-")
        cls.prog = os.path.join(cls.tmp, "driver.js")
        with open(cls.prog, "w", encoding="utf-8") as fh:
            fh.write(PRELUDE + cls.block + "\n" + DRIVER + "\nfunction run(argv) { return SC[argv[0]](argv.length > 1 ? JSON.parse(argv[1]) : null); }\n")

    def js(self, scenario, arg=None):
        cmd = [OSASCRIPT, "-l", "JavaScript", self.prog, scenario]
        if arg is not None:
            cmd.append(json.dumps(arg, ensure_ascii=False))
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=90)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)


def py_view(case):
    B = bt()
    P = B.prep(case["nodes"])
    o = {"groups": {pid: canon_groups(B.group_kids(P, pid, True)) for pid in case["groups"]},
         "groups_no_leaf": {pid: canon_groups(B.group_kids(P, pid, False)) for pid in case["groups_no_leaf"]},
         "strip": {pid: canon_strip(B.strip(P, pid, B.group_kids(P, pid, True))) for pid in case["strip"]},
         "lines": canon_lines(B.list_lines(P))}
    return o


class RuleTable(unittest.TestCase):
    def test_every_case_in_the_shared_table(self):
        for case in F.BIG_CASES:
            got = py_view(case)
            self.assertEqual(got["groups"], case["groups"], case["name"])
            self.assertEqual(got["groups_no_leaf"], case["groups_no_leaf"], case["name"])
            self.assertEqual(got["strip"], case["strip"], case["name"])

    def test_list_lines_open_forgotten_branches_and_close_the_rest(self):
        got = py_view(F.BIG_CASES[0])["lines"]
        self.assertEqual(got, ["main:R@0", "strip@1", "bundle:b:R:진행@1", "bundle:b:R:끝남@1", "node:R-4@1 more 5+open",
                               "bundle:b:R-4:잊혀져가는@2", "node:R-4-5@2", "bundle:b:R:잊혀져가는@1", "node:R-7@1",
                               "node:R-8@1 more 1+open", "node:R-8-1@2"])

    def test_strip_text_and_bundle_summary(self):
        B = bt()
        P = B.prep(F.BIG_CASES[0]["nodes"])
        top = B.group_kids(P, "R", True)
        self.assertEqual(B.strip_text(B.strip(P, "R", top)), "잊혀진 2 · 잊혀져가는 7: R-4 포함 5 · 바로 밑 잊혀져가는 2 · R-7 · R-8 밑 1")
        pile = [it for it in B.group_kids(P, "R-4", True) if it["kind"] == "bundle"][0]
        self.assertEqual(B.summary(pile), "잊혀져가는 4건 · 8~12일")
        done = [it for it in top if it["kind"] == "bundle" and it["state"] == "끝남"][0]
        self.assertEqual(B.summary(done), "끝남 2건(그 아래까지 4)")


class WindowTwin(_JS):
    def test_window_gives_the_same_answers_as_the_rule(self):
        got = self.js("twin", F.BIG_CASES)
        for case, g in zip(F.BIG_CASES, got):
            want = py_view(case)
            self.assertEqual(g["groups"], case["groups"], case["name"])
            self.assertEqual(g["groups_no_leaf"], case["groups_no_leaf"], case["name"])
            self.assertEqual(g["strip"], case["strip"], case["name"])
            self.assertEqual(g["lines"], want["lines"], "창 목록 처음 모습 = 글 목록 줄(%s)" % case["name"])


class OnePlace(_JS):
    def test_feed_carries_the_one_threshold(self):
        import payload as PL
        B = bt()
        p = PL.build([{"key": "A", "title": "a", "closed": False, "parent": None, "detached": False, "last": "2026-12-01",
                       "last_basis": "시험", "waits": [], "status": "open"}], "2026-12-02", {"kind": "plugin_store"}, "x")
        self.assertEqual(p["meta"]["big_tree"], B.BIG_TREE)
        self.assertIsInstance(B.BIG_TREE, int)

    def test_window_reads_only_what_the_feed_sends(self):
        self.assertEqual(self.js("limit"), [50, 0, True, True, True, True, True])

    def test_no_second_threshold_number_anywhere(self):
        """창·글 목록·자료 입구 어디에도 기준 숫자를 따로 적지 않는다(정본은 bigtree.BIG_TREE 한 줄)."""
        import re
        html = F.read(HTML_FILE)
        self.assertIsNone(re.search(r"big_tree\s*[:=]\s*\d", html), "창에 기준 숫자")
        self.assertNotIn("BIG_TREE", html.replace("BIG_TREE 한 곳", "").replace("bigtree.py 의 BIG_TREE", ""))
        hits = []
        for root, _, files in os.walk(os.path.join(PLUGIN, "lib")):
            for f in files:
                if f.endswith(".py"):
                    for line in F.read(os.path.join(root, f)).splitlines():
                        if re.match(r"\s*BIG_TREE\s*=", line) or re.search(r"big_tree\"?\s*[:=]\s*\d", line):
                            hits.append((f, line.strip()))
        self.assertEqual([h[0] for h in hits], ["bigtree.py"], hits)

    def test_threshold_is_the_measured_value(self):
        """기준값 50 은 2026-12-02 실측으로 정했다(bigtree.py 머리 설명 · 41건 이하 실제 나무는 지금 규칙 그대로 ·
        잊힘이 든 60건부터 이름 없는 점이 25개 넘게 생김). 바꾸려면 다시 재고 이 줄과 설명을 함께 고친다."""
        self.assertEqual(bt().BIG_TREE, 50)

    def test_threshold_boundary_is_more_than(self):
        self.assertEqual(self.js("big_flag", {"n": 50, "lim": 50}), {"big": False, "hasP": False})
        self.assertEqual(self.js("big_flag", {"n": 51, "lim": 50}), {"big": True, "hasP": True})
        self.assertEqual(self.js("big_flag", {"n": 400, "lim": None}), {"big": False, "hasP": False})
        B = bt()
        self.assertFalse(B.is_big(B.BIG_TREE))
        self.assertTrue(B.is_big(B.BIG_TREE + 1))
        self.assertFalse(B.is_big(True))


class SmallTreeAsBefore(_JS):
    def test_small_tree_keeps_every_forgotten_row(self):
        """기준 이하: 목록은 지금 그대로(잊힌 줄 하나하나 · 묶음·띠 없음)."""
        nodes = F.BIG_CASES[0]["nodes"]
        got = self.js("lines", {"nodes": nodes, "lim": 50})
        self.assertNotIn("strip@1", got)
        self.assertFalse([x for x in got if x.startswith("bundle")])
        for i in ("R-4-1", "R-4-2", "R-4-3", "R-4-4", "R-5", "R-6", "R-7", "R-8-1"):
            self.assertIn(i, " ".join(got))

    def test_same_tree_over_the_line_is_bundled(self):
        got = self.js("lines", {"nodes": F.BIG_CASES[0]["nodes"], "lim": 10})
        self.assertIn("strip@1", got)
        self.assertIn("bundle:b:R-4:잊혀져가는@2", got)
        self.assertNotIn("R-4-1", " ".join(got))


class BigListLines(_JS):
    def test_pressed_bundle_and_branch_open_and_default_branch_can_be_closed(self):
        nodes = F.BIG_CASES[0]["nodes"]
        got = self.js("lines", {"nodes": nodes, "lim": 0, "bOpen": {"b:R-4:잊혀져가는": True, "b:R:끝남": True},
                                "nOpen": {"R-8": False, "R-2": True}})
        self.assertEqual(got, ["main:R@0", "strip@1", "bundle:b:R:진행@1", "bundle:b:R:끝남@1+open",
                               "node:R-2@2 more 2+open", "bundle:b:R-2:끝남@3", "node:R-3@2",
                               "node:R-4@1 more 5+open", "bundle:b:R-4:잊혀져가는@2+open",
                               "node:R-4-1@3", "node:R-4-2@3", "node:R-4-3@3", "node:R-4-4@3", "node:R-4-5@2",
                               "bundle:b:R:잊혀져가는@1", "node:R-7@1", "node:R-8@1 more 1"])

    def test_moving_to_another_project_forgets_what_was_opened(self):
        src = F.read(HTML_FILE)
        self.assertIn("bOpen:{},nOpen:{},sOpen:{}", src.split("function freshFold")[1].split("\n")[0])
        self.assertIn("focus:null,pile:null,only:false,sOpen:false", src.split("function freshRadial")[1].split("\n")[0])


class DrillLayout(_JS):
    def test_first_level_of_a_huge_tree_fits_with_every_mark_named(self):
        o = self.js("drill", {"w": 340, "h": 337})
        self.assertTrue(o["big"])
        self.assertEqual(o["size"], 193)
        self.assertEqual(o["items"], ["b:끝남:X-1,X-2,X-3,X-4,X-5,X-6,X-7,X-8,X-9,X-10,X-11,X-12,X-13,X-14,X-15,X-16,X-17,X-18,"
                                      "X-19,X-20,X-21,X-22,X-23,X-24:32:30:30", "n:X-41", "n:X-45", "n:X-46", "n:X-47", "n:X-49"])
        self.assertEqual(o["unlabeled"], [], "340 폭에서 이름표 없는 점이 없어야 한다")
        self.assertEqual(o["outside"], 0)
        self.assertFalse(o["over"])
        self.assertEqual(o["s"], 1)
        self.assertGreaterEqual(o["titled"], 4, "가지 이슈는 제목까지")
        self.assertEqual(o["below"], {"X-41": 72, "X-45": 57, "X-46": 22, "X-47": 4})
        self.assertEqual(o["rings"], 4)
        self.assertEqual(o["order"][0], "X", "가운데가 이름표를 먼저")
        self.assertEqual(set(o["order"][1:4]), {"X-45", "X-46", "X-47"}, "잊힌 것이 다음")

    def test_a_branch_of_forgotten_leaves_becomes_one_bundle(self):
        o = self.js("drill", {"w": 340, "h": 337, "focus": "X-46"})
        self.assertEqual(len(o["items"]), 1)
        self.assertTrue(o["items"][0].startswith("b:잊혀져가는:X-46-1,"))
        self.assertEqual(o["unlabeled"], [])

    def test_a_wider_window_still_fits(self):
        o = self.js("drill", {"w": 700, "h": 537})
        self.assertEqual(o["unlabeled"], [])
        self.assertEqual(o["outside"], 0)
        self.assertEqual(o["g"], 150, "넓은 창에서도 한 단계 보기 고리는 간격 표(DRILL_GAPS)의 가장 큰 값까지")
        small = self.js("drill", {"w": 340, "h": 337})
        self.assertIn(small["g"], [150, 130, 116, 104, 94], "340 폭은 간격 표 안에서 고른다")


class FoldRule(_JS):
    def test_list_folds_only_big_trees_with_forgotten(self):
        B = bt()
        self.assertEqual(self.js("fold_rule"), [False, True, False, False])
        self.assertEqual([B.folds_list(51, 0, 50), B.folds_list(51, 1, 50), B.folds_list(50, 9, 50)], [False, True, False])

    def test_big_tree_without_forgotten_keeps_the_old_list(self):
        nodes = [dict(n, state="끝남" if n["state"] in ("잊혀져가는", "잊혀진") else n["state"]) for n in F.BIG_CASES[0]["nodes"]]
        got = self.js("lines", {"nodes": nodes, "lim": 0})
        self.assertNotIn("strip@1", got)
        self.assertFalse([x for x in got if x.startswith("bundle")])

    def test_text_list_keeps_big_tree_without_forgotten(self):
        import issues_core as ic
        db = ic.empty_db()
        ic.new_issue(db, "지어낸 큰 메인", T(20))
        for i in range(55):
            ic.new_issue(db, "지어낸 새 잎 %d" % (i + 1), T(20), parent="A")
        out = ic.text_view(db, T(20))
        self.assertNotIn("한 줄로 묶었습니다", out)
        self.assertNotIn(": A-", out)


class Wiring(unittest.TestCase):
    """창 그리기·누르기 배선(글자 확인 — 실제로 눌러 보는 확인은 이 시험 밖 화면 없는 크롬 측정으로 했다).
    빠지면 규칙 함수는 맞아도 창에는 안 나온다."""
    @classmethod
    def setUpClass(cls):
        cls.src = F.read(HTML_FILE)

    def part(self, a, b):
        i = self.src.index(a)
        return self.src[i:self.src.index(b, i + 1)]

    def test_list_and_radial_use_the_big_tree_paths(self):
        self.assertIn("else if(bigList(tr))lines=bigListLines(tr,st);", self.part("Sticky.prototype.lDraw", "Sticky.prototype.adapt"))
        self.assertIn("if(tr.big)this.rDrill(tr,anim,fx);else this.rTree(tr,anim,fx);", self.src)
        self.assertIn("if(tr.big)tr.P=prepBig(tr);", self.src)

    def test_presses_reach_the_drill(self):
        act = self.part("function act(target)", "\n  }")
        for need in ("act==='focus'){self.drill({focus:", "act==='pile'){self.drill({pile:", "act==='up'){self.drillUp();",
                     "target.closest('.pr')||target.closest('.nd')"):
            self.assertIn(need, act)
        self.assertIn("if(self.isDrill())self.drillUp();", self.src)
        self.assertIn("this.strip.addEventListener('click'", self.src)

    def test_list_presses_open_bundles_branches_and_go_to_places(self):
        self.assertIn("a==='bopen')st.bOpen[btn.dataset.key]=!st.bOpen[btn.dataset.key]", self.src)
        self.assertIn("tg.dataset.act==='nopen'){self.hidePop();st.nOpen[tg.dataset.id]=", self.src)
        self.assertIn("self.lGoto(spx.dataset.root", self.src)

    def test_opening_another_tree_starts_at_its_main(self):
        self.assertIn("this.rs.focus=null;this.rs.pile=null;this.rs.sOpen=false;this.render(true,r?{from:r}:null);",
                      self.part("Sticky.prototype.openTree", "\n"))


class StripFit(_JS):
    def test_tail_pieces_turn_into_others_when_too_wide(self):
        parts = [{"text": "GX-45 포함 58"}, {"text": "GX-46 포함 23"}, {"text": "GX-47 포함 5"}]
        got = self.js("stripfit", {"parts": parts, "widths": [400, 200, 120, 60, 10]})
        self.assertEqual(got[0], 3)
        self.assertTrue(got[0] >= got[1] >= got[2] >= got[3] >= got[4])
        self.assertEqual(got[4], 0)
        self.assertLess(got[2], 3)


# ── 글 목록(창이 못 뜨는 화면) ──
def T(day, hour=3):
    return dt.datetime(2026, 11, day, hour, 0, tzinfo=dt.timezone.utc)


def big_store():
    """플러그인 기록: 메인 A · 잊힌 서브 A-1(잎 45개 · 11/1 만든 뒤 손 안 댐) · 진행 서브 A-2(잎 4개 · 11/20) = 52건."""
    import issues_core as ic
    db = ic.empty_db()
    ic.new_issue(db, "지어낸 큰 메인", T(1))
    ic.new_issue(db, "지어낸 오래된 서브", T(1), parent="A")
    for i in range(45):
        ic.new_issue(db, "지어낸 잎 %d" % (i + 1), T(1), parent="A-1")
    ic.new_issue(db, "지어낸 요즘 서브", T(20), parent="A")
    for i in range(4):
        ic.new_issue(db, "지어낸 요즘 잎 %d" % (i + 1), T(20), parent="A-2")
    return db


class TextList(unittest.TestCase):
    def test_plugin_list_folds_the_pile_and_adds_a_forgotten_line(self):
        import issues_core as ic
        db = big_store()
        out = ic.text_view(db, T(20))
        lines = out.splitlines()
        self.assertTrue(any("잊혀진 46: A-1 포함 46" in l for l in lines), out)
        self.assertTrue(any("잊혀진 45건 · 19일" in l for l in lines), out)
        self.assertFalse(any("지어낸 잎 1" in l for l in lines), "더미 잎은 한 줄로")
        self.assertTrue(any("A-2" in l and "아래 4" in l for l in lines), "잊힘 없는 가지는 「아래 N」 한 줄")
        self.assertLess(len(lines), 12)

    def test_plugin_list_all_still_shows_everything(self):
        import issues_core as ic
        out = ic.text_view(big_store(), T(20), show_all=True)
        for i in (1, 23, 45):
            self.assertIn("지어낸 잎 %d" % i, out)
        self.assertIn("지어낸 요즘 잎 4", out)

    def test_small_plugin_tree_is_listed_as_before(self):
        import issues_core as ic
        db = ic.empty_db()
        ic.new_issue(db, "작은 메인", T(1))
        for i in range(10):
            ic.new_issue(db, "작은 잎 %d" % (i + 1), T(1), parent="A")
        out = ic.text_view(db, T(20))
        for i in range(10):
            self.assertIn("작은 잎 %d" % (i + 1), out)
        self.assertNotIn("잊혀진 11:", out)

    def test_claude_list_keeps_every_issue(self):
        """Claude 가 읽는 목록(model_list)은 큰 메인도 묶지 않고 빠짐없이 한 줄씩(사람이 보는 글 목록만 묶는다 · 검증 2026-12-02)."""
        import issues_core as ic
        db = big_store()
        want = sorted(it["code"] for it in db["issues"].values())
        for show_all in (False, True):
            out = ic.model_list(db, T(20), show_all=show_all)
            lines = out.splitlines()
            self.assertEqual(len(lines), len(want), show_all)
            self.assertEqual(sorted(l.split()[0] for l in lines), want, show_all)
            self.assertNotIn("한 줄로", out)

    def test_connected_list_folds_piles_of_a_big_tree_only(self):
        import connected as CN
        import payload as PL
        recs = [{"key": "GX", "title": "지어낸 큰 메인", "closed": False, "parent": None, "detached": False, "last": "2026-12-01",
                 "last_basis": "시험", "waits": [], "status": "open", "code": "GX"}]
        for b, n, last in (("GX-45", 40, "2026-11-20"), ("GX-46", 12, "2026-11-20")):
            recs.append(dict(recs[0], key=b, code=b, title="지어낸 가지 " + b, parent="GX", last=last))
            for i in range(n):
                k = "%s-%d" % (b, i + 1)
                recs.append(dict(recs[0], key=k, code=k, title="지어낸 잎 " + k, parent=b, last=last))
        recs.append(dict(recs[0], key="SM", code="SM", title="지어낸 작은 메인", parent=None, last="2026-11-10"))
        for i in range(3):
            recs.append(dict(recs[0], key="SM-%d" % (i + 1), code="SM-%d" % (i + 1), title="지어낸 작은 잎 %d" % (i + 1),
                             parent="SM", last="2026-11-10"))
        p = PL.build(recs, "2026-12-02", {"kind": "mindshare_ledger"}, "x")
        g = {"key": "k", "name": "지어낸 폴더", "kind": "mindshare_ledger", "label": "Mindshare 장부", "quiet": True, "cfg": {},
             "items": [], "stamp": None, "missing": False, "why": None}
        CN.fill_items(g, p)
        out = "\n".join(CN.block(g))
        self.assertIn("GX 메인에 잊혀져가는 54: GX-45 포함 41 · GX-46 포함 13", out)
        self.assertIn("GX-45 아래 잊혀져가는 40건 · 12일 · 같은 상태라 한 줄로", out)   # 「아래」 = 전체 수 · 「밑」 = 잊힌 수(검증 5)
        self.assertIsNone(re.search(r"지어낸 잎 GX-4[56]-\d+(\n|$)", out), "더미 잎은 한 줄로")
        for i in range(3):
            self.assertIn("지어낸 작은 잎 %d" % (i + 1), out)       # 작은 나무는 그대로
        full = "\n".join(CN.block(g, show_all=True))
        self.assertIn("지어낸 잎 GX-45-40", full)
        self.assertEqual(len(g["items"]), 1 + 2 + 52 + 4, "첫 줄 알림·머리 수는 그대로(묶음은 보기에서만)")


if __name__ == "__main__":
    unittest.main()


# ── 실제 창 화면으로 눌러 보기(맥 기본 웹 보기 WKWebView · 창은 띄우지 않음) ─────────────────────────────
# 이슈 창과 같은 웹 엔진에 window/issue_window.html 을 불러, 자료를 넣고 실제로 누른 뒤 화면을 읽는다. 창(NSWindow)을 만들지 않아
# 화면에 아무것도 안 뜬다. 검증 2026-12-02: 누르는 동작(띠 조각 · 목록 띠 · 잊힌 것만 · 새 자료 때 명단 스크롤)을 글자로만 지켜
# 변이 4건이 살아남았다 → 이제 실제로 눌러 본다. 웹 보기를 못 여는 곳(화면 없는 세션 등)이면 건너뛴다(그 까닭을 적음).
WK_RUNNER = r'''
ObjC.import('Cocoa');
ObjC.import('WebKit');
function run(argv) {
  var html = argv[0], jsf = argv[1], w = +argv[2], h = +argv[3];
  var js = ObjC.unwrap($.NSString.stringWithContentsOfFileEncodingError($(jsf), $.NSUTF8StringEncoding, null));
  var web = $.WKWebView.alloc.initWithFrameConfiguration($.NSMakeRect(0, 0, w, h), $.WKWebViewConfiguration.alloc.init);
  var url = $.NSURL.fileURLWithPath($(html));
  web.loadFileURLAllowingReadAccessToURL(url, url.URLByDeletingLastPathComponent);
  function spin() { $.NSRunLoop.currentRunLoop.runModeBeforeDate($.NSDefaultRunLoopMode, $.NSDate.dateWithTimeIntervalSinceNow(0.02)); }
  var t0 = Date.now();
  while (web.loading && Date.now() - t0 < 15000) spin();
  var out = null, done = false;
  web.evaluateJavaScriptCompletionHandler($(js), function (r, e) {
    out = (e && !e.isNil()) ? JSON.stringify({wkerror: ObjC.unwrap(e.localizedDescription)}) : ObjC.unwrap(r); done = true; });
  t0 = Date.now();
  while (!done && Date.now() - t0 < 30000) spin();
  return done ? String(out) : JSON.stringify({wkerror: 'timeout'});
}
'''

WK_PRELUDE = r'''
(function () { try {
var W = PMCC._t.W, R = {};
function q(s) { return W.root.querySelector(s); }
function qa(s) { return [].slice.call(W.root.querySelectorAll(s)); }
function txt(e) { return (e && e.textContent || '').replace(/\s+/g, ' ').trim(); }
function click(s) { var e = typeof s === 'string' ? q(s) : s; if (!e) throw new Error('없음 ' + s);
  if (e.namespaceURI === 'http://www.w3.org/2000/svg') e.dispatchEvent(new MouseEvent('click', {bubbles: true})); else e.click(); }
function inside(e, box) { var r = e.getBoundingClientRect(), b = box.getBoundingClientRect();
  return r.width > 0 && r.left >= b.left - 0.5 && r.right <= b.right + 0.5 && r.top >= b.top - 0.5 && r.bottom <= b.bottom + 0.5; }
function clipped(e) { return e.scrollWidth - e.clientWidth > 1; }
function refresh() { var T = JSON.parse(JSON.stringify(W.T)); T.meta.sig = (T.meta.sig || '') + '+'; W.setData(T); }
PMCC.setOptions({rm: true});
W.setData(DATA);
%s
return JSON.stringify(R);
} catch (x) { return JSON.stringify({jserror: String(x && x.stack || x)}); } })()
'''


def _wn(i, parent, depth, state, days=None, title=None, **kw):
    d = {"id": i, "code": i, "title": title or ("지어낸 이슈 " + i + " 화면 문구 정리"), "state": state, "depth": depth,
         "parent": parent, "days": days if days is not None else {"잊혀져가는": 8, "잊혀진": 20}.get(state, 1),
         "status": "open", "since": "2026-11-20", "since_basis": "마지막 활동", "last_activity": "2026-11-20", "link_kind": None}
    d.update(kw)
    return d


def wk_payload(*trees):
    ns = [n for t in trees for n in t]
    meta = {"schema": 1, "as_of": "2026-12-02", "sig": "s", "generator": "시험", "big_tree": bt().BIG_TREE,
            "source": {"kind": "mindshare_ledger", "label": "시험 장부", "key": "k", "folder_name": "시험"},
            "counts": {"open": sum(1 for n in ns if n["state"] != "끝남")}, "warnings": [], "warnings_short": [], "thresholds": {}}
    return {"meta": meta, "trees": [{"nodes": t, "root": t[0]["id"], "code": t[0]["code"], "size": len(t)} for t in trees],
            "finished_trees": []}


def wk_big():
    """지어낸 큰 메인 X(193건): 끝남 24(몇은 아래까지 끝남) · 진행 가지 X-41(아래 72) · 잊혀져가는 가지 X-45·46·47(잎 57·22·4) · 진행 X-49."""
    t = [_wn("X", None, 0, "진행", 1, "지어낸 아주 긴 큰 메인 이슈 제목 화면별 개선과 문구 정리와 배포 확인 모음")]   # 긴 제목 = 실제 메인처럼(검증 D 는 긴 제목에서 남)
    for i in range(1, 25):
        t.append(_wn("X-%d" % i, "X", 1, "끝남"))
        if i % 6 == 0:
            t += [_wn("X-%d-%d" % (i, j), "X-%d" % i, 2, "끝남") for j in (1, 2)]
    t.append(_wn("X-41", "X", 1, "진행", 1, "로그인 뒤 화면 정리"))
    t += [_wn("X-41-%d" % i, "X-41", 2, "끝남" if i % 3 else "진행") for i in range(1, 73)]
    for b, n in (("X-45", 57), ("X-46", 22), ("X-47", 4)):
        t.append(_wn(b, "X", 1, "잊혀져가는", 8, "옛 확인거리 모음 " + b))
        t += [_wn("%s-%d" % (b, i), b, 2, "잊혀져가는", 8) for i in range(1, n + 1)]
    t.append(_wn("X-49", "X", 1, "진행", 0, "배포 반영 확인"))
    return t


def wk_many():
    """지어낸 가지 많은 메인 R(61건): 진행 가지 12개 · 가지마다 잊혀져가는 잎 2 · 끝난 잎 2 → 띠 조각 12개(340 폭에 다 안 들어감)."""
    t = [_wn("R", None, 0, "진행", 1, "지어낸 가지 많은 메인")]
    for i in range(1, 13):
        b = "BR-%02d" % i
        t.append(_wn(b, "R", 1, "진행", 1, "지어낸 가지 " + b))
        t += [_wn("%s-f%d" % (b, j), b, 2, "잊혀져가는", 9) for j in (1, 2)] + [_wn("%s-d%d" % (b, j), b, 2, "끝남") for j in (1, 2)]
    return t


def wk_pile():
    """지어낸 큰 메인 P(59건): 바로 아래 잊혀진 잎 25(한 묶음) · 진행 가지 P-B(끝남 30 · 잊혀져가는 잎 2)."""
    t = [_wn("P", None, 0, "진행", 1, "지어낸 묶음 있는 메인")] + [_wn("P-%d" % i, "P", 1, "잊혀진", 20) for i in range(1, 26)]
    t.append(_wn("P-B", "P", 1, "진행", 1, "지어낸 진행 가지"))
    t += [_wn("P-B-%d" % i, "P-B", 2, "끝남") for i in range(1, 31)] + [_wn("P-B-f%d" % i, "P-B", 2, "잊혀져가는", 9) for i in (1, 2)]
    return t


def wk_small():
    return [_wn("S", None, 0, "진행", 1, "지어낸 작은 메인"), _wn("S-1", "S", 1, "진행"), _wn("S-2", "S", 1, "잊혀진", 16)]


@unittest.skipUnless(os.path.exists(OSASCRIPT), "맥 기본 JavaScript(osascript)가 없는 기계")
class _WK(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = F.tmpdir("it-bigtree-wk-")
        cls.runner = os.path.join(cls.tmp, "wk.js")
        with open(cls.runner, "w", encoding="utf-8") as fh:
            fh.write(WK_RUNNER)
        probe = cls.wk_raw(wk_payload(wk_small()), "R.ok = typeof W.setData === 'function';")
        if probe.get("wkerror") or not probe.get("ok"):
            raise unittest.SkipTest("웹 보기(WKWebView)를 열 수 없는 곳: %s" % probe)

    @classmethod
    def wk_raw(cls, data, body, view="list", size=(340, 472)):
        js = os.path.join(cls.tmp, "case.js")
        with open(js, "w", encoding="utf-8") as fh:
            fh.write("var DATA = %s;\n" % json.dumps(data, ensure_ascii=False))
            fh.write(WK_PRELUDE % ("W.setView(%s, false);\n" % json.dumps(view) + body))
        r = subprocess.run([OSASCRIPT, "-l", "JavaScript", cls.runner, HTML_FILE, js, str(size[0]), str(size[1])],
                           capture_output=True, text=True, encoding="utf-8", timeout=120)
        if r.returncode != 0:
            return {"wkerror": r.stderr.strip()[:300]}
        return json.loads(r.stdout.strip() or "{}")

    def wk(self, data, body, view="list", size=(340, 472)):
        o = self.wk_raw(data, body, view, size)
        self.assertNotIn("jserror", o, o.get("jserror"))
        self.assertNotIn("wkerror", o, o.get("wkerror"))
        return o


class ForgottenMainCounted(_WK):
    """검증 A(크리티컬): 잊힌 메인의 아래가 모두 끝났으면 띠가 「잊힌 이슈가 없습니다」라 했고, 모두 잊혔으면 메인 1건이 띠에서 빠졌다.
    띠 · 명단 · 바닥줄 · 목록이 같은 수를 말해야 한다."""
    COUNT = r'''
function look() {
  var rows = qa('.pr'), forgRows = rows.filter(function (li) { return /s-(fade|gone)/.test(li.className); }).length;
  return {strip: W.strip.hidden ? null : txt(W.strip), foot: txt(W.fl), pile: W.body.classList.contains('pile'),
          self: (q('.pr.pself') || {dataset: {}}).dataset.id || null, selfGone: !!q('.pr.pself.s-gone'), forgRows: forgRows};
}
R.radial = look();
W.setView('list', false);
R.list = {strip: txt(q('li.k-strip')), main: txt(q('li.k-main'))};
'''

    def main_with(self, kid_state):
        t = [_wn("M", None, 0, "잊혀진", 20, "지어낸 잊힌 메인")] + [_wn("M-%d" % i, "M", 1, kid_state) for i in range(1, 56)]
        return wk_payload(t)

    def test_forgotten_main_over_finished_kids_is_not_reported_as_none(self):
        o = self.wk(self.main_with("끝남"), self.COUNT, view="radial")
        r = o["radial"]
        self.assertNotIn("없습니다", r["strip"])
        self.assertIn("잊혀진 1", r["strip"])
        self.assertTrue(r["strip"].endswith("M"), r["strip"])           # 자기 조각 = 메인 번호
        self.assertEqual((r["self"], r["selfGone"], r["forgRows"]), ("M", True, 1))
        self.assertIn("잊혀진 1", r["foot"])
        self.assertIn("잊혀진 1", o["list"]["strip"])

    def test_forgotten_main_over_forgotten_kids_counts_the_main_too(self):
        o = self.wk(self.main_with("잊혀진"), self.COUNT, view="radial")
        r = o["radial"]
        self.assertIn("잊혀진 56", r["strip"])
        self.assertEqual(r["forgRows"], 56)
        self.assertIn("잊혀진 56", r["foot"])
        self.assertIn("바로 밑 잊혀진 55", r["strip"])
        self.assertIn("잊혀진 56", o["list"]["strip"])


class StripPresses(_WK):
    def test_radial_piece_goes_to_that_branch(self):
        o = self.wk(wk_payload(wk_big()), r'''
click(".wstrip .sp[data-id='X-46']");
R.focus = W.rs.focus; R.pile = W.body.classList.contains('pile'); R.self = q('.pr.pself').dataset.id; R.rows = qa('.pr').length;
R.strip = txt(W.strip);
click(".wtool button[data-t='back']"); R.back = W.rs.focus;
click(".wstrip .sp[data-act='goto']"); R.first = W.rs.focus;
''', view="radial")
        self.assertEqual((o["focus"], o["pile"], o["self"], o["rows"]), ("X-46", True, "X-46", 23))
        self.assertIn("잊혀져가는 23", o["strip"])
        self.assertIn("바로 밑 잊혀져가는 22", o["strip"])
        self.assertEqual(o["back"], "X")
        self.assertEqual(o["first"], "X-45")                             # 가장 많은 자리가 맨 앞

    def test_others_open_the_rest_and_close_again(self):
        o = self.wk(wk_payload(wk_many()), r'''
var mo = q('.wstrip .smore'); R.more = txt(mo); R.moreIn = inside(mo, W.strip); R.shown0 = qa('.wstrip .sp[data-act]').length;
click(mo); R.open = W.strip.classList.contains('open'); R.shown1 = qa('.wstrip .sp[data-act]').length; R.fold = txt(q('.wstrip .smore'));
R.allIn = qa('.wstrip .sp, .wstrip .stk, .wstrip .smore').every(function (e) { return inside(e, W.strip); });
click('.wstrip .smore'); R.closed = !W.strip.classList.contains('open'); R.shown2 = qa('.wstrip .sp[data-act]').length;
click('.wstrip .smore'); click(qa('.wstrip .sp[data-act]').pop()); R.afterGo = W.strip.classList.contains('open'); R.goFocus = W.rs.focus;
click(".wtool button[data-t='back']"); click('.wstrip .smore'); R.reopened = W.strip.classList.contains('open');
W.openTree(0, null); R.afterTree = W.strip.classList.contains('open');
''', view="radial")
        self.assertRegex(o["more"], r"^외 \d+$")
        self.assertTrue(o["moreIn"])
        self.assertEqual(o["shown1"], 12)
        self.assertLess(o["shown0"], 12)
        self.assertEqual(int(o["more"].split()[1]), 12 - o["shown0"])
        self.assertTrue(o["open"] and o["allIn"] and o["closed"])
        self.assertEqual(o["fold"], "접기")
        self.assertEqual(o["shown2"], o["shown0"])
        self.assertEqual((o["goFocus"], o["afterGo"], o["reopened"], o["afterTree"]), ("BR-12", False, True, False))   # 다른 자리·다른 메인으로 가면 띠는 다시 접힘

    def test_list_piece_opens_the_way_and_lights_the_row(self):
        o = self.wk(wk_payload(wk_big()), r'''
click(".tgn[data-id='X-46']");                                      // 사용자가 가지를 닫아 둠
R.closed = !q("li[data-id='X-46-1']") && !q("li.k-bundle[data-key='b:X-46:잊혀져가는']");
W.body.scrollTop = 0;
click("li.k-strip .sp[data-id='X-46']");
var row = q("li.hl"); R.hl = row ? row.dataset.id : null; R.inView = row ? inside(row, W.body) : false;
R.reopened = q(".tgn[data-id='X-46']").getAttribute('aria-expanded');
''')
        self.assertTrue(o["closed"])
        self.assertEqual((o["hl"], o["inView"], o["reopened"]), ("X-46", True, "true"))

    def test_bundle_piece_opens_that_list(self):
        o = self.wk(wk_payload(wk_pile()), r'''
R.strip0 = txt(W.strip);
click(".wstrip .sp[data-act='gopile']");
R.pile = W.rs.pile; R.focus = W.rs.focus; R.isPile = W.body.classList.contains('pile'); R.rows = qa('.pr').length;
R.head = txt(q('.ph')); R.strip1 = txt(W.strip);
''', view="radial")
        self.assertEqual(o["strip0"], "잊혀진 25잊혀져가는 2바로 밑 잊혀진 25·P-B 밑 2")
        self.assertEqual((o["pile"], o["focus"], o["isPile"], o["rows"]), ("b:P:잊혀진", "P", True, 25))
        self.assertEqual(o["strip1"], o["strip0"])                     # 명단을 열어도 띠는 지금 이슈(P)와 그 아래 전체
        self.assertIn("P 바로 아래 같은 상태 묶음", o["head"])

    def test_goto_rule_opens_every_ancestor(self):
        """목록 띠 조각은 지금 메인 바로 아래만 가리키지만, 여는 규칙(gotoOpen)은 더 깊은 이슈도 윗가지를 다 연다(규칙을 바로 부름)."""
        o = self.wk(wk_payload(wk_big()), r'''
var G = PMCC._t, tr = W.M.trees[0], st = G.freshFold(); st.nOpen['X-41'] = false;
G.gotoOpen(st, tr, 'X-41-3', null); R.deep = [st.nOpen['X-41'], !!st.nOpen['X-41-3'], st.userFold.X, st.unfolded.X];
var st2 = G.freshFold(); G.gotoOpen(st2, tr, null, 'b:X-46:잊혀져가는'); R.key = !!st2.bOpen['b:X-46:잊혀져가는'];
''')
        self.assertEqual(o["deep"], [True, False, 0, 1])
        self.assertTrue(o["key"])

    def test_list_others_open_the_rest(self):
        o = self.wk(wk_payload(wk_many()), r'''
var mo = q('li.k-strip .smore'); R.more = txt(mo); R.moreIn = inside(mo, q('li.k-strip'));
W.body.scrollTop = 0; click(mo); R.shown = qa('li.k-strip .sp[data-act]').length; R.open = q('li.k-strip').classList.contains('open');
''')
        self.assertRegex(o["more"], r"^외 \d+$")
        self.assertTrue(o["moreIn"])
        self.assertEqual((o["shown"], o["open"]), (12, True))


class OnlyToggle(_WK):
    def test_only_hides_the_rest_and_all_brings_it_back(self):
        o = self.wk(wk_payload(wk_big()), r'''
R.before = qa('.nd[data-id]').map(function (g) { return g.dataset.id; }).sort();
click(".seg2 button[data-t='only']");
R.only = qa('.nd[data-id]').map(function (g) { return g.dataset.id; }).sort(); R.hid = txt(q('.wstrip .sth'));
R.pressed = q(".seg2 button[data-t='only']").getAttribute('aria-pressed');
click(".seg2 button[data-t='all']");
R.after = qa('.nd[data-id]').map(function (g) { return g.dataset.id; }).sort();
''', view="radial")
        self.assertIn("X-49", o["before"])
        self.assertEqual(o["only"], ["X", "X-45", "X-46", "X-47"])
        self.assertEqual((o["hid"], o["pressed"]), ("나머지 3 숨김", "true"))
        self.assertEqual(o["after"], o["before"])


class NewDataKeepsPlace(_WK):
    def test_pile_scroll_survives_new_data(self):
        o = self.wk(wk_payload(wk_big()), r'''
click(".wstrip .sp[data-id='X-45']"); W.body.scrollTop = 300; R.before = W.body.scrollTop;
refresh(); R.after = W.body.scrollTop; R.pile = W.body.classList.contains('pile'); R.focus = W.rs.focus;
''', view="radial")
        self.assertGreater(o["before"], 250)
        self.assertEqual((o["after"], o["pile"], o["focus"]), (o["before"], True, "X-45"))

    def test_list_presses_keep_the_scroll(self):
        o = self.wk(wk_payload(wk_big()), r'''
W.body.scrollTop = 120; var top = W.body.scrollTop;
click("li.k-bundle[data-key='b:X-46:잊혀져가는'] .rb"); R.afterOpen = W.body.scrollTop - top;
R.opened = !!q("li[data-id='X-46-1']");
refresh(); R.afterData = W.body.scrollTop - top; R.still = !!q("li[data-id='X-46-1']");
''')
        self.assertEqual((o["afterOpen"], o["opened"], o["afterData"], o["still"]), (0, True, 0, True))


class Fits340(_WK):
    """검증 D: 340 폭 큰 메인 맨 위에서 「모아 보기」 단추 글자가 잘렸다 · 검증 C: 좁으면 「외 N」 숫자가 「외 …」로 잘렸다."""
    def test_back_button_and_strip_are_not_clipped(self):
        t2 = wk_many()
        body = r'''
function look(name) { var bk = q('.wtool .tbk');
  R[name] = {back: bk ? txt(bk) : null, backClipped: bk ? clipped(bk) : null, backIn: bk ? inside(bk, W.tool) : null,
    parts: qa('.wstrip .stk, .wstrip .smore, .wstrip .sth').map(function (e) { return [txt(e), inside(e, W.strip), clipped(e)]; }),
    stpClipped: q('.wstrip .stp') ? clipped(q('.wstrip .stp')) : false, more: txt(q('.wstrip .smore'))}; }
click(qa('.cl').filter(function (c) { return /X/.test(c.textContent); })[0]); look('x');
click(".wtool button[data-t='back']");
click(qa('.cl').filter(function (c) { return /BR|가지 많은/.test(c.textContent); })[0]); look('many');
'''
        o = self.wk(wk_payload(wk_big(), t2, wk_small()), body, view="radial")
        for k in ("x", "many"):
            r = o[k]
            self.assertEqual(r["back"], "모아 보기", k)
            self.assertFalse(r["backClipped"], k)
            self.assertTrue(r["backIn"], k)
            self.assertFalse(r["stpClipped"], k)
            for text, inn, clip in r["parts"]:
                self.assertTrue(inn and not clip, (k, text))
        self.assertRegex(o["many"]["more"], r"^외 \d+$")

    def test_footer_counts_are_not_clipped(self):
        """바닥줄이 「잊혀진 a · 잊혀져가는 b」 두 수를 적어 길어졌다 — 수가 커지거나 알림이 붙어도 잘리지 않고 줄을 바꾼다."""
        o = self.wk(wk_payload(wk_big(), wk_many(), wk_small()), r'''
var T = JSON.parse(JSON.stringify(W.T)); T.meta.counts.open = 14730; T.meta.sig += 'x';
T.meta.warnings = ['지어낸 알림 하나'];T.meta.warnings_short = ['지어낸 알림'];
for (var i = 0; i < 1200; i++) T.trees[2].nodes.push({id: 'S-x' + i, code: 'S-x' + i, title: 't', state: i % 2 ? '잊혀진' : '잊혀져가는',
  depth: 1, parent: 'S', days: 20, status: 'open'});
W.setData(T); R.fl = [txt(W.fl), W.fl.scrollWidth - W.fl.clientWidth, W.fl.scrollHeight - W.fl.clientHeight, inside(W.fl, W.foot)];
''', view="radial")
        text, wover, hover, inn = o["fl"]
        self.assertIn("잊혀진 601 · 잊혀져가는 710", text)
        self.assertEqual((wover <= 1, hover <= 1, inn), (True, True, True), o["fl"])


class WordsOneForm(_WK):
    """낱말 한 꼴(검증 6): 띠 · 바닥줄 · 모아 보기 칸 · 위 줄이 「잊혀진 a · 잊혀져가는 b」로 같다 · 「잊힌 N」 「잊힘 N」이 화면에 없다."""
    def test_counts_use_state_words(self):
        o = self.wk(wk_payload(wk_big(), wk_small()), r'''
R.grid = txt(W.body); R.tool = txt(W.tool); R.foot = txt(W.fl);
click(qa('.cl').filter(function (c) { return /X/.test(c.textContent); })[0]); R.strip = txt(W.strip);
W.setView('list', false); R.list = txt(q('li.k-strip'));
''', view="radial")
        import re as _re
        for k in ("grid", "tool", "foot", "strip", "list"):
            self.assertIsNone(_re.search(r"잊힌 \d|잊힘 \d|잊힌 이슈", o[k]), (k, o[k]))
        self.assertIn("잊혀진 1 · 잊혀져가는 86", o["foot"])
        self.assertIn("잊혀진 1", o["grid"])
        self.assertIn("잊혀져가는 86", o["grid"])
        self.assertIn("잊혀진·잊혀져가는 이슈가 든 메인 2개가 앞", o["tool"])
        self.assertTrue(o["strip"].startswith("잊혀져가는 86"), o["strip"])
        self.assertIn("X-45 포함 58", o["strip"])
        self.assertTrue(o["list"].startswith("잊혀져가는 86"), o["list"])


class DerivedMarkFromNewMain(_WK):
    """출처(from)로 만든 새 메인의 「(X에서 파생)」이 창에 보인다 — 큰 메인 목록 · 작은 메인 목록 둘 다."""
    def test_mark_shows_in_window(self):
        import feed
        import issues_core as ic
        d = F.tmpdir("it-bigtree-from-", self)
        db = ic.empty_db()
        old, _ = ic.new_issue(db, "지어낸 끝난 일", T(1))
        ic.update_issue(db, old["code"], T(1), status=ic.ST_DONE)
        big, _ = ic.new_issue(db, "지어낸 후속 큰 일", T(20), src=old["code"])
        for i in range(52):
            ic.new_issue(db, "지어낸 잎 %d" % (i + 1), T(1 if i < 30 else 20), parent=big["code"])
        small, _ = ic.new_issue(db, "지어낸 후속 작은 일", T(20), src=old["code"])
        with open(os.path.join(d, "issues.json"), "w", encoding="utf-8") as fh:
            json.dump(db, fh, ensure_ascii=False)
        p = feed.payload_for({"kind": "plugin_store", "cfg": {"data_dir": d}}, "2026-11-20", d)
        mark = "(%s에서 파생)" % old["code"]
        o = self.wk(p, r'''
R.rows = qa('li.k-main').map(function (li) { return txt(li); });
''')
        self.assertEqual(sum(1 for r in o["rows"] if mark in r), 2, o["rows"])
