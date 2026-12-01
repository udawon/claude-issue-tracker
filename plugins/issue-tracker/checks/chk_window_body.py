"""이슈 창 맥 JS·화면의 판단 시험 — 다시 그리기 억제 · 그리기 실패 뒤 다시 시도 · 고정 뒤 새로 읽기 · 프로젝트가 바뀌면 접기 새로.

창 본체(window/issue_window.js · window/issue_window.html)의 정본이 이 플러그인으로 옮겨 오며(2026-12-01 · ISS-2026-11-30-issue-tracker-plugin
「이슈 창 넣기」) PMCC 저장소의 command-center/tests/test_issue_window_js.py(f6d7422)를 그대로 옮겨 왔다. 바꾼 것은 파일 자리와
임시 폴더(support.tmpdir)뿐이고, 시나리오·기대값은 한 글자도 안 바꿨다.
덧붙인 것: FeedGone*(반증 1차 크리티컬 2 · 자료 입구 파일이 사라진 창은 두 차례 연달아 확인한 뒤 스스로 닫는다 · 알림을 받으면 한 번 보고 닫는다).

ISS-2026-11-27-issue-sticky-tracker · DEC-20261130-230. verifier 2026-11-30: 이 판단들은 손으로 돌리는 점검 도구에만 있고
전체 시험에는 한 건도 없었다(변이 M9~M12 가 안 잡힘). 실제 창(osascript + 웹 보기)은 화면이 있어야 떠서 전체 시험에 못 넣는다.
그래서 판단만 ObjC·DOM 없이 한 덩어리로 모아 두고, 이 시험이 그 덩어리를 잘라 맥 기본 JavaScript(osascript -l JavaScript ·
화면 없이 돈다 · 설치할 것 없음)로 그대로 부른다:
  window/issue_window.js   「⟦창 판단 시작⟧ … ⟦창 판단 끝⟧」   makeCore(io, opt)
  window/issue_window.html 「⟦화면 판단 시작⟧ … ⟦화면 판단 끝⟧」 srcKey · carryPlace

지킬 것:
  SameContent*   지문만 바뀌고 내용이 같으면 다시 그리지 않는다(Mindshare 장부가 2~4초마다 시각만 바뀐다)
  ContentChange* 내용이 바뀌면 반드시 그린다 — 놓치면 「잊힌 이슈가 저절로 보인다」가 깨진다(M10 · 가장 중요)
  DrawFailure*   화면이 그리다 실패하면 띠를 띄우고, 지난 지문을 그대로 둬 다음 차례에 같은 자료로 다시 그린다(깨짐 1)
  PinThenRead*   탭 고정·풀기 뒤 곧바로 새로 읽는다 · 읽는 중에 누르면 끝난 뒤 이어서(파이썬을 겹쳐 띄우지 않게)
  CarryPlace*    보이는 프로젝트가 바뀌면 접기·펼치기·보기 자리를 새로 시작한다(다른 프로젝트 자리를 끌고 가지 않게)

창 크기 조절(2026-12-01 원님 「대각선, 좌우로도 … 방사형 고리를 크게 볼 수 있게」 · 확정 14 「창 폭 340」 개정):
  FramePlacement*   저장된 크기·자리를 그대로 연다(폭도) · 최소 340×260 · 그 화면보다 크면 줄인다 · 어느 화면에도
                    제목 막대가 안 보이면 오른쪽 위로(크기는 지킨다) · 모니터 여럿(음수 좌표) · 망가진 값은 처음 크기
  RadialGrows*      창이 넓어진 만큼 고리를 크게 그린다 — 단 처음 크기(340)에서는 옛 그림과 똑같다(옛 계산을 그대로
                    옮겨 와 맞대 본다) · 작은 나무가 큰 창에서 끝없이 커지지 않는다 · 빨라진 겹침 검사가 옛 검사와 같은 답
  SizeGate*         창을 끄는 동안에는 다시 그리지 않고, 놓으면 한 번만 그린다(끄는 동안 버벅임 방지)

예약 칸(DEC-20261201-245): ScheduleFolderLabel* 줄마다 건 폴더 이름 · 모르면 「폴더 모름」 · 분해형 한글은 합친 꼴 · 풍선은 「폴더 이름」 한 번
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import unittest

import support  # noqa: E402  임시 폴더는 여기서만(시험이 끝나면 지움)

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
JS_FILE = os.path.join(PLUGIN, "window", "issue_window.js")
HTML_FILE = os.path.join(PLUGIN, "window", "issue_window.html")
OSASCRIPT = "/usr/bin/osascript"


def cut(path, start, end):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if text.count(start) != 1 or text.count(end) != 1:
        raise AssertionError("%s 에 「%s」·「%s」 표시가 하나씩 있어야 한다" % (os.path.basename(path), start, end))
    a = text.rfind("\n", 0, text.index(start)) + 1
    b = text.find("\n", text.index(end))
    return text[a:b if b >= 0 else len(text)]


def doc(sig, title="지어낸 메인"):
    """입구(issue_window_feed.py)가 내는 모양 그대로(열쇠 정렬 · 파이썬 json 의 「": "」 띄어쓰기)."""
    return json.dumps({"finished_trees": [], "meta": {"as_of": "2026-11-30", "sig": sig,
                                                      "counts": {"open": 1, "issues": 1}},
                       "trees": [{"root": "A-1", "nodes": [{"id": "A-1", "title": title, "state": "진행"}]}]},
                      ensure_ascii=False, sort_keys=True)


DOCS = {"a1": doc("aaaa000000000001"), "a1_resig": doc("aaaa000000000002"),
        "b": doc("bbbb000000000003", title="바뀐 제목"), "same": json.dumps({"same": True, "sig": "aaaa000000000002"})}

DRIVER = r'''
var DOCS = __DOCS__;
function harness(script, pinOk) {
  var h = {calls: [], logs: [], tlogs: [], pages: [], pushes: []};
  var queue = script.slice();
  var io = {
    runFeed: function (sig) { h.calls.push('runFeed:' + sig); var r = queue.shift(); if (typeof r === 'function') r = r(h.core); return r || {code: 0, out: ''}; },
    setPin: function (key) { h.calls.push('setPin:' + key); return pinOk !== false; },
    push: function (t) { h.calls.push('push'); h.pushes.push(t); },
    page: function (js) { h.pages.push(js); },
    log: function (m) { h.logs.push(m); },
    tlog: function (m) { h.tlogs.push(m); }
  };
  h.core = makeCore(io, {skipMax: 4});
  return h;
}
function ok(t) { return {code: 0, err: '', out: t}; }
function done(h, extra) { var o = {calls: h.calls, logs: h.logs, tlogs: h.tlogs, pages: h.pages, pushes: h.pushes.length};
  for (var k in (extra || {})) o[k] = extra[k]; return JSON.stringify(o); }
var SC = {
  same_content: function () {
    var h = harness([ok(DOCS.a1), ok(DOCS.a1_resig), ok(DOCS.same)]);
    h.core.ready(); h.core.refresh(); h.core.drawn('aaaa000000000001'); h.core.refresh(); h.core.refresh();
    return done(h);
  },
  content_change: function () {
    var h = harness([ok(DOCS.a1), ok(DOCS.b), ok(DOCS.same)]);
    h.core.ready(); h.core.refresh(); h.core.drawn('aaaa000000000001'); h.core.refresh();
    var second = h.pushes[1] || null;
    h.core.drawn('bbbb000000000003'); h.core.refresh();
    return done(h, {second: second});
  },
  first_draw: function () {
    var h = harness([ok(DOCS.a1)]);
    h.core.ready(); h.core.refresh();
    return done(h);
  },
  draw_fail_retry: function () {
    var h = harness([ok(DOCS.a1), ok(DOCS.b), ok(DOCS.b), ok(DOCS.b), ok(DOCS.same)]);
    h.core.ready(); h.core.refresh(); h.core.drawn('aaaa000000000001');
    h.core.refresh();                                   // b 를 넣음
    h.core.pageError('그리기 오류: 지어낸 실패', true); // 화면이 b 를 못 그림
    h.core.refresh();                                   // 지난 지문(a1)으로 다시 물음 → b 를 다시 넣음
    h.core.pageError('그리기 오류: 지어낸 실패', true); // 또 못 그림(같은 오류)
    h.core.refresh();                                   // 또 다시 넣음 → 이번에는 그림
    h.core.drawn('bbbb000000000003');
    h.core.refresh();
    return done(h);
  },
  page_error_not_draw: function () {
    var h = harness([ok(DOCS.a1), ok(DOCS.same)]);
    h.core.ready(); h.core.refresh(); h.core.drawn('aaaa000000000001');
    h.core.pageError('다른 오류 (1:1)', false); h.core.refresh();
    return done(h);
  },
  pin_then_read: function () {
    var h = harness([ok(DOCS.a1), ok(DOCS.b)]);
    h.core.ready(); h.core.requestPin('k1'); h.core.requestPin(null);
    return done(h);
  },
  pin_fail_still_reads: function () {
    var h = harness([ok(DOCS.a1)], false);
    h.core.ready(); h.core.requestPin('k1');
    return done(h);
  },
  pin_during_read: function () {
    var h = harness([function (core) { core.requestPin('k2'); return ok(DOCS.a1); }, ok(DOCS.b)]);
    h.core.ready(); h.core.refresh();
    return done(h);
  },
  not_ready: function () {
    var h = harness([ok(DOCS.a1)]);
    h.core.refresh(); h.core.requestPin('k1');
    return done(h);
  },
  read_fail_then_ok: function () {
    var h = harness([{code: 1, err: '지어낸 실패', out: ''}, ok(DOCS.a1)]);
    h.core.ready(); h.core.refresh();
    var skipped = 0; while (h.core.S.skip > 0) { h.core.refresh(); skipped++; }
    h.core.refresh();
    return done(h, {skipped: skipped});
  },
  carry_place: function () {
    function T(kind, key, name) { return {meta: {source: {kind: kind, key: key, folder_name: name}}}; }
    var st0 = {folded: {x: 1}, opened: {}, unfolded: {}, userFold: {}, finOpen: true, allOpen: false};
    var rs0 = {mode: 'tree', idx: 2, exp: {}};
    var a = carryPlace({key: '', st: st0, rs: rs0}, T('pmcc_files', 'K1', 'PMCC'), true);
    var b = carryPlace({key: a.key, st: a.st, rs: a.rs}, T('pmcc_files', 'K1', 'PMCC'), false);
    var c = carryPlace({key: b.key, st: b.st, rs: b.rs}, T('mindshare_ledger', 'K2', 'Mindshare'), false);
    var d = carryPlace({key: c.key, st: c.st, rs: c.rs}, T('pmcc_files', 'K1', 'PMCC'), false);
    return JSON.stringify({
      a: {moved: a.moved, kept: a.st === st0 && a.rs === rs0},
      b: {moved: b.moved, kept: b.st === st0 && b.rs === rs0},
      c: {moved: c.moved, folded: Object.keys(c.st.folded).length, finOpen: c.st.finOpen, mode: c.rs.mode, idx: c.rs.idx},
      d: {moved: d.moved},
      fallbackSameKey: srcKey({meta: {source: {kind: 'pmcc_files', key: 'K1', folder_name: 'PMCC', fallback: 'error'}}}) ===
                       srcKey(T('pmcc_files', 'K1', 'PMCC')),
      empty: srcKey(null)
    });
  }
};
// 자료 입구 파일이 사라지면(옛 판 설치 폴더가 지워짐) 창이 스스로 닫는다 — 한 번 없음은 참고, 두 차례 연달아면 닫는다
SC.feed_gone = function () {
  var exists = true, closed = 0, calls = 0, logs = [];
  var io = {runFeed: function () { calls++; return ok(DOCS.a1); }, setPin: function () { return true; },
            push: function () {}, page: function () {}, log: function (m) { logs.push(m); }, tlog: function () {},
            feedExists: function () { return exists; }, closeGone: function () { closed++; }};
  var c = makeCore(io, {skipMax: 4}), o = {};
  c.ready();
  c.refresh(); o.read_while_present = calls;
  exists = false; c.refresh(); o.closed_after_one_miss = closed; o.read_while_missing = calls;
  exists = true; c.refresh(); o.read_after_back = calls;
  exists = false; c.refresh(); o.closed_after_reset_and_one_miss = closed;
  c.refresh(); o.closed_after_two_misses = closed;
  c.refresh(); c.refresh(); o.closed_only_once = closed;
  o.logged = logs.filter(function (m) { return m.indexOf('자료 입구') >= 0; }).length;
  var c2 = makeCore(io, {skipMax: 4});
  c2.ready(); exists = true; closed = 0;
  o.check_present = c2.checkGone(); o.check_present_closed = closed;
  exists = false; o.check_gone = c2.checkGone(); o.check_gone_closed = closed;
  var plain = {runFeed: function () { calls++; return ok(DOCS.a1); }, setPin: function () { return true; },
               push: function () {}, page: function () {}, log: function () {}, tlog: function () {}};
  var c3 = makeCore(plain, {skipMax: 4});
  c3.ready(); var before = calls; c3.refresh(); c3.refresh();
  o.no_watch_reads = calls - before; o.no_watch_check = c3.checkGone();
  return JSON.stringify(o);
};
function run(argv) { return SC[argv[0]](argv.length > 1 ? JSON.parse(argv[1]) : null); }
'''

# ── 창 자리·크기(맥 창 판단 덩어리의 placeFrame) ──
FRAME_DRIVER = r'''
SC.place_many = function (cases) {
  return JSON.stringify(cases.map(function (c) { return placeFrame(c.saved, c.screens, c.main, [340, 260], [340, 500], 24); }));
};
'''

# ── 방사형 배치(⟦배치 판단⟧ 덩어리) — 글자 폭은 화면 밖에서 재는 것(캔버스)이라 여기서는 고정 셈으로 바꿔 끼운다 ──
LAYOUT_PRELUDE = r'''
var FORG = {'잊혀져가는': 1, '잊혀진': 1};
var ORDER = ['끝남', '진행', '보류', '잊혀져가는', '잊혀진', '파일 없음'];
function tw(t, size, wt) { var w = 0; for (var i = 0; i < t.length; i++) { var c = t.charCodeAt(i);
  w += (c >= 0xAC00 && c <= 0xD7A3) ? 0.92 : (c === 32 ? 0.28 : 0.56); } return w * size * ((wt || 400) >= 600 ? 1.04 : 1); }
'''

LAYOUT_DRIVER = r'''
// 지어낸 나무: 메인 하나 + 가지(폭 목록대로 단계마다) · 상태는 차례로 돌린다(잊힘 섞임)
var WORDS = ['화면', '문구', '검사', '고치기', '정리', '시험', '서버', '목록', '보고', '단추', '자료', '설정'];
function mkTree(widths, tag) {
  var nodes = [{id: tag + '-0', code: tag, title: tag + ' 지어낸 메인 이슈 — 설명', state: '진행', depth: 0, parent: null}];
  var level = [nodes[0]], n = 1, st = ['끝남', '진행', '끝남', '보류', '끝남', '잊혀진', '끝남', '잊혀져가는'];
  widths.forEach(function (w, d) { var next = [];
    level.forEach(function (p) { for (var k = 0; k < w; k++) {
      var x = {id: tag + '-' + n, code: tag + '-' + n, title: WORDS[n % 12] + ' ' + WORDS[(n * 7) % 12] + ' ' + n + '번 ' + WORDS[(n * 5) % 12],
               state: st[n % st.length], depth: d + 1, parent: p.id, days: 30};
      nodes.push(x); next.push(x); n++; } });
    level = next; });
  return model({meta: null, trees: [{root: nodes[0].id, nodes: nodes}], finished_trees: []}).trees[0];
}
var TREES = {small: [3], medium: [5, 3], deep: [4, 3, 2, 2], wide: [9, 2], big: [6, 4, 2, 2]};
function labs(vis) { return vis.all.map(function (v) { return v.lab ? [v.id, v.lab.vi, v.lab.rect.x0, v.lab.rect.y0, v.lab.rect.x1, v.lab.rect.y1] : [v.id]; }); }

// ── 옛 계산(2026-11-30 판 issue_window.html 그대로) — 처음 크기에서 새 계산이 같은 그림을 내는지 맞대 보는 잣대 ──
function oldPlaceLabels(vis, bounds) {
  var nodes = vis.all, placed = [];
  var nr = nodes.map(function (v) { var r = colR(v); return {v: v, x0: v.x - r, y0: v.y - r, x1: v.x + r, y1: v.y + r}; });
  function pr(v) { if (v.depth === 0) return 0; if (v.kind === 'node' && FORG[v.n.state]) return 1; if (v.kind === 'sum') return 2; return 3; }
  var order = nodes.slice().sort(function (a, b) { return pr(a) - pr(b) || a.depth - b.depth || a.i - b.i; });
  order.forEach(function (v) {
    v.lab = null; var vars = lblVariants(v);
    for (var i = 0; i < vars.length && !v.lab; i++) {
      var sz = lblSize(vars[i], v), cs = lblCands(v, sz);
      for (var j = 0; j < cs.length; j++) { var r = cs[j];
        if (bounds && !inside(r, bounds)) continue;
        var bad = false, k;
        for (k = 0; k < placed.length && !bad; k++) if (hit(r, placed[k])) bad = true;
        for (k = 0; k < nr.length && !bad; k++) if (nr[k].v !== v && hit(r, nr[k])) bad = true;
        if (bad) continue;
        v.lab = {vi: i, va: vars[i], rect: r}; placed.push(r); break;
      }
    }
  });
}
function oldFitBounded(vis, vw, vh) {
  var best = null;
  [84, 76, 68, 62, 56, 50, 45, 40, 36, 32, 28].forEach(function (g) {
    layout(vis, g); var bb = nodeBox(vis);
    if (bb.w > vw - 16 || bb.h > vh - 16) return;
    var ox = vw / 2 - (bb.x0 + bb.w / 2), oy = vh / 2 - (bb.y0 + bb.h / 2);
    oldPlaceLabels(vis, {x0: -ox + 3, y0: -oy + 3, x1: vw - ox - 3, y1: vh - oy - 3});
    var sc = labScore(vis);
    if (!best || sc.v > best.sc.v) best = {g: g, ox: ox, oy: oy, sc: sc};
  });
  if (!best) { layout(vis, 28); var bb = nodeBox(vis); var s = Math.min(1, (vw - 16) / Math.max(bb.w, 1), (vh - 16) / Math.max(bb.h, 1));
    oldPlaceLabels(vis, null); return {g: 28, s: s, ox: vw / 2 - s * (bb.x0 + bb.w / 2), oy: vh / 2 - s * (bb.y0 + bb.h / 2), over: true}; }
  layout(vis, best.g); oldPlaceLabels(vis, {x0: -best.ox + 3, y0: -best.oy + 3, x1: vw - best.ox - 3, y1: vh - best.oy - 3});
  return {g: best.g, s: 1, ox: best.ox, oy: best.oy};
}
function pick(L) { return {g: L.g, s: L.s, ox: L.ox, oy: L.oy, over: !!L.over}; }

SC.gaps = function (sizes) { return JSON.stringify(sizes.map(function (s) { return gapList(s[0], s[1], s[2]); })); };
// 처음 크기(340 폭 · 안쪽 높이 380~444)에서 옛 계산과 새 계산이 같은 고리·같은 이름표를 내는가
SC.same_at_start = function (sizes) {
  var out = [];
  Object.keys(TREES).forEach(function (name) { ['grow', 'fold', 'fold2'].forEach(function (mode) { sizes.forEach(function (s) {
    var tr = mkTree(TREES[name], name.toUpperCase());
    var a = buildVis(tr, mode, {}), b = buildVis(tr, mode, {});
    var La = oldFitBounded(a, s[0], s[1]), Lb = fitBounded(b, s[0], s[1]);
    out.push({tree: name, mode: mode, size: s, old: pick(La), now: pick(Lb), same: JSON.stringify(labs(a)) === JSON.stringify(labs(b))});
  }); }); });
  return JSON.stringify(out);
};
// 큰 창: 고리 크기(가지 간격 g)와 그린 너비·높이 · 창 안에 들어가는가
SC.grow = function (sizes) {
  var out = {};
  Object.keys(TREES).forEach(function (name) { out[name] = sizes.map(function (s) {
    var vis = buildVis(mkTree(TREES[name], name.toUpperCase()), 'grow', {}), L = fitBounded(vis, s[0], s[1]), bb = nodeBox(vis);
    return {size: s, g: L.g, s: L.s, over: !!L.over, w: Math.round(bb.w * L.s), h: Math.round(bb.h * L.s),
            fits: bb.w * L.s <= s[0] - 16 + 0.01 && bb.h * L.s <= s[1] - 16 + 0.01};
  }); });
  return JSON.stringify(out);
};
// 빨라진 겹침 검사(placeLabels)가 옛 검사와 같은 이름표 자리를 내는가 — 큰 고리·좁은 틀·틀 없음까지
SC.labels_match = function () {
  var out = [];
  Object.keys(TREES).forEach(function (name) { [28, 56, 110, 174].forEach(function (g) { [null, [0, 0, 900, 700], [0, 0, 340, 380]].forEach(function (box) {
    var tr = mkTree(TREES[name], name.toUpperCase()), a = buildVis(tr, 'grow', {}), b = buildVis(tr, 'grow', {});
    layout(a, g); layout(b, g);
    var bounds = null;
    if (box) { var bb = nodeBox(a), ox = box[2] / 2 - (bb.x0 + bb.w / 2), oy = box[3] / 2 - (bb.y0 + bb.h / 2);
      bounds = {x0: -ox + 3, y0: -oy + 3, x1: box[2] - ox - 3, y1: box[3] - oy - 3}; }
    oldPlaceLabels(a, bounds); placeLabels(b, bounds);
    out.push({tree: name, g: g, box: box, same: JSON.stringify(labs(a)) === JSON.stringify(labs(b)),
              placed: b.all.filter(function (v) { return v.lab; }).length});
  }); }); });
  return JSON.stringify(out);
};
// 방사형 접기 정도(전부 펼침·첫 가지만·잊힌 가지만)를 새로 고를지(⟦화면 판단⟧의 levelPick)
SC.levelPick = function () {
  var o = {};
  o.first = levelPick(null, 'DC', 340, 384, false);
  o.same = levelPick('DC@340x384', 'DC', 340, 384, false);
  o.resized = levelPick('DC@340x384', 'DC', 700, 604, false);
  o.dragging = levelPick('DC@340x384', 'DC', 520, 450, true);
  o.released = levelPick(o.dragging.key, 'DC', 700, 604, false);
  o.other_tree_while_dragging = levelPick('DC@340x384', 'BK', 520, 450, true);
  o.prefix_is_not_same_tree = levelPick('DC-1@340x384', 'DC', 520, 450, true);
  return JSON.stringify(o);
};
// 창 크기 바뀜 → 다시 그리기 때 맞추기(⟦화면 판단⟧의 makeSizeGate)
SC.size_gate = function () {
  var g = makeSizeGate(120, 1500), o = {};
  o.idle_resize = g.resized(); o.idle_due = g.due(); o.idle_due_again = g.due();
  o.start = g.live(true); o.live_resize1 = g.resized(); o.live_resize2 = g.resized(); o.live_flag = g.isLive();
  o.end = g.live(false); o.end_due = g.due(); o.end_due_again = g.due();
  o.start2 = g.live(true); o.end_without_resize = g.live(false); o.due_without_resize = g.due();
  // 끄다가 멈춰 1.5초 미룬 그리기가 돌고(그때는 고른 배치를 지킴) 그대로 놓으면 — 놓은 크기로 한 번 다시 그려 배치를 새로 고른다
  g.live(true); g.resized(); o.held_due = g.due(); o.held_release = g.live(false); o.held_release_due = g.due();
  return JSON.stringify(o);
};
'''

# ── 예약 칸 줄의 폴더 이름(⟦화면 판단⟧ 덩어리의 schedFolder · DEC-20261201-245) ──
SCHED_DRIVER = r'''
SC.sched_folder = function (rows) { return JSON.stringify(rows.map(function (r) { return schedFolder(r); })); };
SC.sched_folder_tip = function (rows) { return JSON.stringify(rows.map(function (r) { return schedFolderTip(r); })); };
'''


@unittest.skipUnless(os.path.exists(OSASCRIPT), "맥 기본 JavaScript(osascript)가 없는 기계")
class _JS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = support.tmpdir("iw-js-test-")
        core = cut(JS_FILE, "⟦창 판단 시작⟧", "⟦창 판단 끝⟧")
        page = cut(HTML_FILE, "⟦화면 판단 시작⟧", "⟦화면 판단 끝⟧")
        lay = cut(HTML_FILE, "⟦배치 판단 시작⟧", "⟦배치 판단 끝⟧")
        cls.core_src, cls.page_src, cls.layout_src = core, page, lay
        cls.prog = os.path.join(cls.tmp, "driver.js")
        with open(cls.prog, "w", encoding="utf-8") as fh:
            fh.write(core + "\n" + page + "\n" + LAYOUT_PRELUDE + "\n" + lay + "\n" +
                     DRIVER.replace("__DOCS__", json.dumps(DOCS, ensure_ascii=False)) + "\n" + FRAME_DRIVER + "\n" +
                     LAYOUT_DRIVER + "\n" + SCHED_DRIVER)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def js(self, scenario, arg=None):
        cmd = [OSASCRIPT, "-l", "JavaScript", self.prog, scenario]
        if arg is not None:
            cmd.append(json.dumps(arg, ensure_ascii=False))
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)


class PureBlocks(_JS):
    def test_blocks_do_not_touch_objc_or_the_page(self):
        """덩어리 안에 맥 창(ObjC)·화면(DOM)을 쓰는 코드가 들어오면 이 시험이 실제 창과 다른 것을 재게 된다."""
        import re
        for word in ("ObjC", "$.", "NSTask", "evaluateJavaScript"):
            self.assertNotIn(word, self.core_src)
        for word in ("document", "el(", "this.", "post("):
            self.assertNotIn(word, self.page_src)
        # 배치 덩어리: 글자 폭(캔버스)은 덩어리 밖 tw 로만 — 안에 캔버스·화면 요소가 들어오면 시험이 실제와 다른 폭을 잰다
        for pat in (r"document", r"window\.", r"getComputedStyle", r"\bCTX\b", r"\bpost\(", r"this\.", r"\bel\(", r"\bsv\(",
                    r"function tw\("):
            self.assertIsNone(re.search(pat, self.layout_src), "배치 덩어리에 「%s」" % pat)


# 맥 화면 좌표(아래가 0) — 13인치 노트북 보이는 영역 · 왼쪽 큰 모니터(음수 x·아래로 내려감) · 오른쪽 넓은 모니터
MAIN = [0, 0, 1512, 944]
LEFT = [-1920, -200, 1920, 1055]
RIGHT = [1512, 0, 2560, 1415]


class FramePlacement(_JS):
    def place(self, cases):
        return self.js("place_many", cases)

    def test_saved_size_and_place_are_kept_including_width(self):
        """원님이 넓힌 폭이 다음에 켤 때 340 으로 돌아가면 안 된다(옛 판은 폭을 늘 340 으로 덮어썼다)."""
        r = self.place([{"saved": [600, 200, 820, 640], "screens": [MAIN], "main": MAIN},
                        {"saved": [2000, 300, 1100, 900], "screens": [MAIN, LEFT, RIGHT], "main": MAIN},
                        {"saved": [-1500, 100, 600, 700], "screens": [MAIN, LEFT, RIGHT], "main": MAIN}])
        self.assertEqual(r[0], {"frame": [600, 200, 820, 640], "how": "saved"})
        self.assertEqual(r[1], {"frame": [2000, 300, 1100, 900], "how": "saved"}, "오른쪽 모니터 자리")
        self.assertEqual(r[2], {"frame": [-1500, 100, 600, 700], "how": "saved"}, "왼쪽 모니터(음수 좌표) 자리")

    def test_too_small_is_raised_to_the_minimum(self):
        r = self.place([{"saved": [600, 200, 200, 100], "screens": [MAIN], "main": MAIN}])
        self.assertEqual(r[0]["frame"], [600, 200, 340, 260])

    def test_off_every_screen_goes_top_right_keeping_the_size(self):
        """모니터를 뺐거나 자리가 화면 밖이면 지금처럼 오른쪽 위로 — 원님이 고른 크기는 지킨다."""
        r = self.place([{"saved": [-5000, 300, 700, 600], "screens": [MAIN], "main": MAIN},
                        {"saved": [2000, 300, 1100, 900], "screens": [MAIN], "main": MAIN}])
        self.assertEqual(r[0], {"frame": [1512 - 700 - 24, 944 - 600 - 24, 700, 600], "how": "moved"})
        # 오른쪽 모니터를 뺀 뒤: 폭은 지키고, 높이는 노트북 화면(위아래 24 여백)에 맞춰 줄인다
        self.assertEqual(r[1], {"frame": [1512 - 1100 - 24, 24, 1100, 944 - 48], "how": "moved"}, "오른쪽 모니터를 뺀 뒤")

    def test_bigger_than_its_screen_is_shrunk_into_it(self):
        r = self.place([{"saved": [100, 50, 1700, 800], "screens": [MAIN], "main": MAIN},
                        {"saved": [100, 50, 3000, 2000], "screens": [MAIN], "main": MAIN}])
        self.assertEqual(r[0], {"frame": [0, 50, 1512, 800], "how": "saved"}, "그 화면 폭으로 줄이고 안으로 당긴다")
        self.assertEqual(r[1]["how"], "moved", "제목 막대가 화면 위로 나가 있으면 오른쪽 위로")
        x, y, w, h = r[1]["frame"]
        self.assertLessEqual(w, 1512)
        self.assertLessEqual(h, 944)
        self.assertGreaterEqual(x, 0)
        self.assertGreaterEqual(y, 0)
        self.assertLessEqual(x + w, 1512)
        self.assertLessEqual(y + h, 944)

    def test_title_bar_poking_above_the_top_is_pulled_in(self):
        r = self.place([{"saved": [600, 390, 400, 560], "screens": [MAIN], "main": MAIN}])
        self.assertEqual(r[0], {"frame": [600, 384, 400, 560], "how": "saved"})

    def test_broken_values_open_at_the_first_size_top_right(self):
        bad = [None, [], [1, 2, 3], ["a", 1, 2, 3], [1, 2, None, 4], {"x": 1}, "600,200,340,500"]
        r = self.place([{"saved": b, "screens": [MAIN], "main": MAIN} for b in bad])
        for b, o in zip(bad, r):
            self.assertEqual(o, {"frame": [1512 - 340 - 24, 944 - 500 - 24, 340, 500], "how": "new"}, repr(b))


class RadialGrowsWithWindow(_JS):
    START = [[340, 380], [340, 413], [340, 444]]          # 처음 크기(340×500 창)의 방사형 안쪽 — 탭 줄 유무로 높이가 갈린다

    def test_gap_list_is_the_old_one_at_the_start_size_and_grows_with_the_window(self):
        old = [84, 76, 68, 62, 56, 50, 45, 40, 36, 32, 28]
        # [안쪽 폭, 안쪽 높이, 이 창에 꽉 차는 고리 간격 어림값]
        r = self.js("gaps", [s + [g] for s in self.START for g in (40, 93, 300)] +
                    [[340, 900, 300], [900, 720, 300], [1400, 940, 300], [4000, 3000, 300], [900, 720, 93]])
        for got in r[:10]:
            self.assertEqual(got, old, "340 폭에서는 옛 후보 그대로(높이만 늘려도 고리를 키우지 않는다 — 폭이 좁다)")
        self.assertGreater(r[10][0], 84, "넓힌 창에서는 더 큰 고리를 후보에 넣는다")
        self.assertLessEqual(r[10][0], 84 * min(900 / 340, 720 / 380) + 0.01)
        self.assertGreater(r[11][0], r[10][0], "더 넓히면 더 큰 고리까지")
        self.assertLessEqual(r[12][0], 220, "아주 큰 화면에서도 고리 간격에 끝이 있다")
        self.assertIn(93, r[13], "꽉 차는 어림값이 옛 상한(84)과 다음 후보 사이면 그 값도 후보로(빈 자리를 덜 남기게)")
        for got in r:
            self.assertEqual(got[-len(old):], old, "작은 쪽 후보는 그대로 남는다")
            self.assertEqual(got, sorted(got, reverse=True))
            self.assertEqual(len(got), len(set(got)))

    def test_start_size_draws_exactly_what_the_old_code_drew(self):
        """처음 크기에서 그림이 달라지면 원님이 고르신 5판 방사형이 몰래 바뀐다 — 옛 계산을 그대로 옮겨 와 맞댄다."""
        r = self.js("same_at_start", self.START)
        diff = [o for o in r if o["old"] != o["now"] or not o["same"]]
        self.assertEqual(diff, [], "고리·이름표가 옛 그림과 다름")
        self.assertEqual(len(r), 5 * 3 * 3)

    def test_a_wider_window_draws_a_bigger_ring_that_still_fits(self):
        r = self.js("grow", [[340, 413], [900, 720], [1400, 940]])
        for name in ("deep", "big", "wide"):
            small, mid, large = r[name]
            self.assertTrue(all(o["fits"] for o in r[name]), "%s: 창 밖으로 나감 %s" % (name, r[name]))
            self.assertGreater(large["g"], 84, "%s: 넓혀도 옛 상한(84)에 머묾 %s" % (name, large))
            self.assertGreater(large["h"], small["h"] * 1.4, "%s: 고리가 넓어진 만큼 안 커짐 %s" % (name, r[name]))
            self.assertGreaterEqual(mid["g"], small["g"])
        self.assertGreater(r["wide"][1]["g"], 84, "얕고 넓은 나무는 중간 창에서도 옛 상한을 넘는다 %s" % r["wide"])

    def test_a_small_tree_does_not_balloon_in_a_huge_window(self):
        r = self.js("grow", [[4000, 3000]])
        self.assertLessEqual(r["small"][0]["g"], 220)

    def test_faster_overlap_check_places_the_same_labels_as_the_old_one(self):
        r = self.js("labels_match")
        self.assertEqual([o for o in r if not o["same"]], [])
        self.assertTrue(any(o["placed"] > 20 for o in r), "이름표가 거의 안 놓이는 경우만 맞대면 시험이 아니다")


class RadialLevelDoesNotFlipWhileDragging(_JS):
    def test_level_is_kept_while_dragging_and_picked_again_once_on_release(self):
        """DC 나무는 340×500 에서 「전부 펼침」, 700×700 에서 「잊힌 가지만」이 골라진다(design-lead 재현 2026-12-01).
        끄는 동안 그림이 통째로 뒤집히면 안 된다 — 고르기 규칙은 그대로 두고, 다시 고르는 때만 「놓은 뒤 한 번」으로."""
        o = self.js("levelPick")
        self.assertEqual(o["first"], {"key": "DC@340x384", "pick": True})
        self.assertEqual(o["same"], {"key": "DC@340x384", "pick": False}, "같은 크기(펼치기 누름 등)면 지킨다")
        self.assertEqual(o["resized"], {"key": "DC@700x604", "pick": True}, "크기가 바뀌면 새로 고른다")
        self.assertEqual(o["dragging"], {"key": "DC@340x384", "pick": False}, "끄는 중 미룬 그리기에서는 고른 배치를 지킨다")
        self.assertEqual(o["released"], {"key": "DC@700x604", "pick": True}, "놓은 뒤 한 번 새로 고른다")
        self.assertTrue(o["other_tree_while_dragging"]["pick"], "다른 나무면 끄는 중이어도 고른다")
        self.assertTrue(o["prefix_is_not_same_tree"]["pick"], "DC-1 은 DC 가 아니다")


class SizeGate(_JS):
    def test_no_redraw_while_dragging_and_one_redraw_on_release(self):
        o = self.js("size_gate")
        self.assertEqual(o["idle_resize"], 120, "끄는 중이 아니면 잠깐 뒤 다시 그린다")
        self.assertEqual((o["idle_due"], o["idle_due_again"]), (True, False), "한 번만")
        self.assertEqual(o["start"], "hold")
        self.assertEqual((o["live_resize1"], o["live_resize2"]), (1500, 1500),
                         "끄는 동안에는 미룬다(놓았다는 알림이 안 와도 1.5초 뒤에는 그린다)")
        self.assertTrue(o["live_flag"])
        self.assertEqual(o["end"], "now", "놓으면 곧바로 한 번 그린다")
        self.assertEqual((o["end_due"], o["end_due_again"]), (True, False))
        self.assertEqual((o["start2"], o["end_without_resize"], o["due_without_resize"]), ("hold", "none", False),
                         "크기가 안 바뀌었으면 놓아도 다시 그리지 않는다")
        self.assertEqual((o["held_due"], o["held_release"], o["held_release_due"]), (True, "now", True),
                         "끄는 중 미룬 그리기 뒤 그대로 놓아도 한 번 다시 그린다(안 그러면 지킨 배치가 남아 엉뚱한 때 뒤집힌다)")


class SameContentIsNotRedrawn(_JS):
    def test_new_sig_with_same_content_is_not_drawn_and_next_ask_uses_new_sig(self):
        o = self.js("same_content")
        self.assertEqual(o["pushes"], 1)
        self.assertIn("data same-content sig=aaaa000000000002", o["tlogs"])
        self.assertEqual([c for c in o["calls"] if c.startswith("runFeed")],
                         ["runFeed:", "runFeed:aaaa000000000001", "runFeed:aaaa000000000002"])


class ContentChangeIsAlwaysDrawn(_JS):
    def test_first_data_is_drawn(self):
        self.assertEqual(self.js("first_draw")["pushes"], 1)

    def test_changed_content_is_drawn(self):
        o = self.js("content_change")
        self.assertEqual(o["pushes"], 2)
        self.assertIn("바뀐 제목", o["second"])
        self.assertEqual(o["calls"][-1], "runFeed:bbbb000000000003", "그린 뒤에는 새 지문으로 묻는다")


class DrawFailureShowsBandAndRetries(_JS):
    def test_failed_draw_keeps_old_sig_shows_band_and_redraws_next_turn(self):
        o = self.js("draw_fail_retry")
        feeds = [c for c in o["calls"] if c.startswith("runFeed")]
        self.assertEqual(feeds, ["runFeed:", "runFeed:aaaa000000000001", "runFeed:aaaa000000000001",
                                 "runFeed:aaaa000000000001", "runFeed:bbbb000000000003"],
                         "그리기에 실패한 자료의 지문을 「그렸다」로 적으면 같은 자료를 다시 안 받는다")
        self.assertEqual(o["pushes"], 4)
        bands = [p for p in o["pages"] if p.startswith("PMCC.setError(") and "그리기 실패" in p]
        self.assertTrue(bands, "그리기 실패를 띠로 알린다(기록 파일에만 적으면 옛 화면이 조용히 남는다)")
        self.assertEqual(len([m for m in o["logs"] if "지어낸 실패" in m]), 1, "같은 오류는 기록 파일에 한 번만")

    def test_other_page_errors_do_not_hold_back_the_sig(self):
        o = self.js("page_error_not_draw")
        self.assertEqual(o["calls"][-1], "runFeed:aaaa000000000001")
        self.assertFalse([p for p in o["pages"] if "그리기 실패" in p])


class PinThenRead(_JS):
    def test_pin_and_auto_each_read_right_after(self):
        o = self.js("pin_then_read")
        self.assertEqual(o["calls"][:3], ["setPin:k1", "runFeed:", "push"])
        self.assertEqual(o["calls"][3:5], ["setPin:null", "runFeed:"])
        self.assertIn('PMCC.afterPin(true,"k1")', o["pages"])
        self.assertIn("PMCC.afterPin(true,null)", o["pages"])
        self.assertIn("pin ok k1", o["tlogs"])
        self.assertIn("pin ok auto", o["tlogs"])

    def test_failed_pin_still_reads_and_says_so(self):
        o = self.js("pin_fail_still_reads")
        self.assertEqual(o["calls"][:2], ["setPin:k1", "runFeed:"])
        self.assertIn('PMCC.afterPin(false,"k1")', o["pages"])

    def test_pin_pressed_during_a_read_runs_after_it(self):
        o = self.js("pin_during_read")
        self.assertEqual(o["calls"], ["runFeed:", "push", "setPin:k2", "runFeed:", "push"])

    def test_nothing_runs_before_the_page_is_ready(self):
        self.assertEqual(self.js("not_ready")["calls"], [])

    def test_read_failure_band_clears_after_recovery(self):
        o = self.js("read_fail_then_ok")
        self.assertGreaterEqual(o["skipped"], 1, "연달아 실패하면 차례를 건너뛴다")
        self.assertIn("PMCC.setError(null)", o["pages"])
        self.assertEqual(o["pushes"], 1)


class CarryPlaceWhenProjectChanges(_JS):
    def test_moving_to_another_project_starts_folding_fresh(self):
        o = self.js("carry_place")
        self.assertEqual(o["a"], {"moved": False, "kept": True}, "처음 받는 자료는 「옮겨 감」이 아니다")
        self.assertEqual(o["b"], {"moved": False, "kept": True}, "같은 프로젝트면 접기 자리를 이어 간다")
        self.assertEqual(o["c"], {"moved": True, "folded": 0, "finOpen": False, "mode": "grid", "idx": 0})
        self.assertTrue(o["d"]["moved"])
        self.assertTrue(o["fallbackSameKey"], "플러그인이 잠깐 실패해 PMCC 만으로 바뀌어도 같은 프로젝트로 본다")
        self.assertEqual(o["empty"], "")


class FeedGoneClosesWindow(_JS):
    def test_window_closes_itself_once_its_feed_file_is_gone(self):
        """반증 1차 크리티컬 2: 옛 판 설치 폴더가 지워진 창은 「이슈를 못 읽음」 띠를 띄운 채 남아 새 창을 막았다.
        이제 창은 자료 입구 파일이 두 차례 연달아 없으면 스스로 닫는다(한 번은 참는다 · 그동안 읽지 않는다 · 닫기는 한 번만).
        「스스로 보라」 알림(checkGone)은 한 번 보고 없으면 닫는다. 입구를 볼 줄 모르는 창(feedExists 없음)은 닫지 않는다."""
        o = self.js("feed_gone")
        self.assertEqual(o["read_while_present"], 1)
        self.assertEqual((o["closed_after_one_miss"], o["read_while_missing"]), (0, 1))
        self.assertEqual(o["read_after_back"], 2)
        self.assertEqual(o["closed_after_reset_and_one_miss"], 0)
        self.assertEqual(o["closed_after_two_misses"], 1)
        self.assertEqual(o["closed_only_once"], 1)
        self.assertEqual(o["logged"], 1)
        self.assertEqual((o["check_present"], o["check_present_closed"]), (False, 0))
        self.assertEqual((o["check_gone"], o["check_gone_closed"]), (True, 1))
        self.assertEqual((o["no_watch_reads"], o["no_watch_check"]), (2, False))


class ScheduleFolderLabel(_JS):
    """원님 손 시험(2026-12-01 22:36 · DEC-20261201-245 「추천대로」): 예약 칸 줄마다 건 폴더 이름을 보인다.
    폴더를 모르면(빈칸·없음·빈칸뿐) 「폴더 모름」 — 비워 두면 지금 보는 폴더 것처럼 읽힌다(원님 헷갈림과 같은 꼴).
    맥이 분해형(NFD)으로 넘긴 한글은 합친 꼴(NFC)로 · 줄바꿈·탭은 빈칸 하나로(말줄임이 한 줄에서 돈다)."""

    def test_folder_label_is_the_name_or_says_it_is_unknown(self):
        import unicodedata
        name = unicodedata.normalize("NFC", "예약시험")
        got = self.js("sched_folder", [{"proj": "PMCC"}, {"proj": ""}, {"proj": None}, {}, {"proj": "  "},
                                       {"proj": unicodedata.normalize("NFD", name)}, {"proj": " 긴 이름\n둘째 줄 "}])
        self.assertEqual(got, ["PMCC", "폴더 모름", "폴더 모름", "폴더 모름", "폴더 모름", name, "긴 이름 둘째 줄"])
        self.assertEqual([unicodedata.is_normalized("NFC", g) for g in got], [True] * len(got))

    def test_balloon_says_folder_name_or_folder_unknown_once(self):
        """풍선(마우스 올림) 끝 줄: 「폴더 이름」 · 모르면 「폴더 모름」(실물 2026-12-01: 「폴더 폴더 모름」으로 겹쳐 보였다)."""
        got = self.js("sched_folder_tip", [{"proj": "PMCC"}, {"proj": ""}, {}, {"proj": " \t"}])
        self.assertEqual(got, ["폴더 PMCC", "폴더 모름", "폴더 모름", "폴더 모름"])


if __name__ == "__main__":
    unittest.main()
