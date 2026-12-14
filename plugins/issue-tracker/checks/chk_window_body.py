"""이슈 창 맥 JS·화면의 판단 시험 — 다시 그리기 억제 · 그리기 실패 뒤 다시 시도 · 고정 뒤 새로 읽기 · 프로젝트가 바뀌면 접기 새로.

창 본체(window/issue_window.js · window/issue_window.html)의 정본이 이 플러그인으로 옮겨 오며(2026-12-01 · 범용 이슈 추적기
「이슈 창 넣기」) PMCC 저장소의 command-center/tests/test_issue_window_js.py(f6d7422)를 그대로 옮겨 왔다. 바꾼 것은 파일 자리와
임시 폴더(support.tmpdir)뿐이고, 시나리오·기대값은 한 글자도 안 바꿨다.
덧붙인 것: FeedGone*(반증 1차 크리티컬 2 · 자료 입구 파일이 사라진 창은 두 차례 연달아 확인한 뒤 스스로 닫는다 · 알림을 받으면 한 번 보고 닫는다).

이슈 창 본 구현 · 원님 결정 2026-11-30. verifier 2026-11-30: 이 판단들은 손으로 돌리는 점검 도구에만 있고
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

예약 칸(원님 결정 2026-12-01): ScheduleFolderLabel* 줄마다 건 폴더 이름 · 모르면 「폴더 모름」 · 분해형 한글은 합친 꼴 · 풍선은 「폴더 이름」 한 번
예약 칸 끝난 줄 접기(원님 요청 2026-12-03 · ISS-2026-12-01-tracker-schedules): ScheduleEndedFold* ⟦예약 칸⟧ 덩어리를 작은 가짜 화면 요소로
  그대로 돌린다 — 정상적으로 끝난 줄만 칸 맨 아래 「끝난 예약 N개」 한 줄로 · 0개면 줄 없음 · 처음 닫힘 · 다시 그려도 연 채로 · 새 창은 닫힘 ·
  도는 중·예정·꺼짐·살펴볼 것은 늘 펼침 · 접기는 단추(초점 유지). 진짜 창의 마우스·그림은 손 점검(창을 따로 띄워 찍음)으로 본다
가장자리 띠·최소화 칸·첫 실행 초점·치우기 기록(2026-12-10 ISS-2026-12-10-tracker-window-float-dock-icon · 원님 DEC-20261210-287
  「1 창 동작 : 가장자리 띠 / 2 띠 색만 파랑색으로 (dock 아이콘 색상) / 3 Dock 표시 : 추천대로 / 4 아이콘시안 C 떠 있는 창」):
  EdgeStripPlacement*  띠는 창이 있던 화면의 가까운 옆 끝 · 창 위쪽에 맞춤 · 띠 높이에서 다른 모니터와 맞닿은 끝과 Dock 이 실제로 보이게
                       붙은 끝은 피함(반대쪽도 그렇면 가까운 끝) · Dock 방향 설정만으로 모든 화면에서 뒤집지 않음 · 자동 숨김이면 주 화면(원점 0,0)
                       에서만 피함(2026-12-14 실측 결함 · PM 결정 · 그날 이 맥 배치 사례) ·
                       모니터를 빼면 남은 화면 안으로 · 어떤 경우에도 띠 전체가 한 화면 안
  EdgeStripRings*      띠 둘레 바깥 어두운 줄 · 안쪽 흰 줄 — 어떤 바탕이든 둘 중 하나는 3:1 이상(흰·검은·그날 남색 바탕 + 바탕 전부 훑기) ·
                       가운데는 비워 채움색이 보임 · StripRingDrawing 은 그 그림을 실제 맥 그리기로 그려 픽셀을 읽는다(창은 안 만듦)
  EdgeStripFly*        접을 때 창 자리 → 띠 자리로 줄어드는 움직임의 자리들(끝은 띠 자리 · 줄어들기만 · 0.15~0.4초)
  MenuBarItem*         메뉴 막대 아이콘 모양(0.11.2 · 아이콘 옆 수는 자료 입구의 meta.glow.waits · 수 없는 옛 자료면 점 · 읽어 주기 이름) ·
                       누르면 펴기·접기 · 한 맥에 하나(가장 작은 창 번호) · 알림 글 읽기
  MenuIconDrawing      메뉴 막대 아이콘을 실제 맥 그리기로 그려 픽셀을 읽는다(템플릿 · 1배·2배 화소 · 아이콘 C 모양 · 창·메뉴 막대 항목 안 만듦) ·
                       답 기다림 그림은 같은 모양의 파란 색 그림(템플릿 아님 · 가안 · 사용자 결정 「가 안으로 가자」)
                       · 그 둘레 흰 테두리 1pt(0.11.3 · 사용자 결정 「4번으로 할게」 · 평소 그림에는 없음)
  EdgeStripOpening*    누르면 늘 펼침 · 올려 두기는 마우스 단추를 누른 채(끌고 온 것)면 안 펼침 · 접은 직후 잠깐은 안 펼침
  EdgeStripWaitColor*  답 기다림(meta.glow 의 w)이 하나라도 있으면 파랑(아이콘 C 바탕색 그대로) · 없거나 깨지면 회색
  MoveLog*             치우기·다시 부르기 한 줄에는 시각·종류·방식만 · Dock 최소화와 띠로 접기는 같은 「치우기」 · 64KB 넘으면 새 쪽 절반
  FocusGiveBack*       처음 뜰 때 앞 앱을 가져갔으면 3초 안에만 돌려준다(그 뒤 원님이 창을 누른 것은 그대로)
  EdgeStripFlow*       띠 상태 기계(makeEdge)를 가짜 시계·가짜 창 다리로 그대로 돌린다 — 접기 → 누르기·올려 두기·앞으로 꺼내기 →
                       펴짐(창 보임) · 접은 직후 올려 둔 채면 1초가 지나는 순간 펴짐(반증 2026-12-10 크리티컬 K1 · 거절 뒤 다시
                       안 걸려 영영 안 펴지던 것) · 끌고 온 채면 단추를 놓은 뒤 펴짐 · 떠나면 안 펴짐 · 모니터를 빼면 띠·창을 남은 화면으로
  EdgeStripLive        진짜 창(osascript + 웹 보기)을 띄워 점검 신호로 접고 펴 본다 — 화면에 창이 잠깐 뜨므로 ISSUE_TRACKER_LIVE_WINDOW=1
                       일 때만 돈다(평소 전체 시험은 진짜 창을 띄우지 않는다 · chk_window NoRealWindowsInTests 와 같은 원칙).
                       맥 창 다리(덩어리 밖)의 결함은 이것으로만 잡힌다(반증 K2: expand 를 막아도 평소 시험 1213 이 통과했다)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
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
function harness(script, pinOk, closeAns) {
  var h = {calls: [], logs: [], tlogs: [], pages: [], pushes: []};
  var queue = script.slice(), answers = (closeAns || []).slice();
  var io = {
    runFeed: function (sig) { h.calls.push('runFeed:' + sig); var r = queue.shift(); if (typeof r === 'function') r = r(h.core); return r || {code: 0, out: ''}; },
    setPin: function (key) { h.calls.push('setPin:' + key); return pinOk !== false; },
    closeTab: function (key, force) { h.calls.push('closeTab:' + key + ':' + force); var a = answers.shift();
      if (a === 'throw') throw new Error('지어낸 실패'); return a === undefined ? {ok: true, closed: true, open: 0} : a; },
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
// 탭 끄기(ISS-2026-12-03-tracker-tab-hide) — 맥 창 다리가 자료 입구에 묻고(io.closeTab) 결과를 화면에 돌려준다(PMCC.afterClose)
function afterClose(h) { return h.pages.filter(function (p) { return p.indexOf('PMCC.afterClose(') === 0; })
  .map(function (p) { return JSON.parse(p.slice('PMCC.afterClose('.length, -1)); }); }
SC.close_then_read = function () {
  var h = harness([ok(DOCS.a1)], true, [{ok: true, closed: true, open: 0}]);
  h.core.ready(); h.core.requestClose('k1', false);
  return done(h, {after: afterClose(h)});
};
SC.close_asks_first = function () {
  var h = harness([ok(DOCS.a1)], true, [{ok: true, closed: false, open: 3}, {ok: true, closed: true, open: null}]);
  h.core.ready(); h.core.requestClose('k1', false); var asked = h.calls.slice();
  h.core.requestClose('k1', true);
  return done(h, {asked: asked, after: afterClose(h)});
};
SC.close_fails = function () {
  var h = harness([ok(DOCS.a1)], true, [null, 'throw', {ok: false}]);
  h.core.ready(); h.core.requestClose('k1', false); h.core.requestClose('k1', true); h.core.requestClose('k1', false);
  return done(h, {after: afterClose(h)});
};
SC.close_during_read = function () {
  var h = harness([function (core) { core.requestClose('k2', true); return ok(DOCS.a1); }, ok(DOCS.b)], true, [{ok: true, closed: true, open: null}]);
  h.core.ready(); h.core.refresh();
  return done(h, {after: afterClose(h)});
};
SC.close_ignored = function () {
  var h = harness([ok(DOCS.a1)]);
  h.core.requestClose('k1', false);                                   // 화면이 아직 준비 전
  h.core.ready(); h.core.requestClose('', false); h.core.requestClose(null, true); h.core.requestClose(7, false);
  return done(h);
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

# ── 가장자리 띠·치우기 기록·첫 실행 초점(맥 창 판단 덩어리) ──
STRIP_DRIVER = r"""
SC.strip_many = function (cases) {
  return JSON.stringify(cases.map(function (c) { return stripFrame(c.panel, c.screens, c.main, c.dock !== undefined ? c.dock : (c.avoid || '')); }));
};
SC.strip_rings = function (a) { return JSON.stringify({rings: STRIP_RINGS, rects: stripRings(a[0], a[1])}); };
// 메뉴 막대 「이슈」: 글 · 누르면 할 일 · 주인(한 맥에 하나) · 알림 글 읽기 · 자료 글의 답 기다림(참/거짓 · 수)
SC.menu = function (a) {
  return JSON.stringify({
    looks: (a.looks || []).map(function (c) { return menuLook(c[0], c[1]); }),
    icon: {pt: MENU_ICON_PT, plain: menuIconOps(false), dot: menuIconOps(true)},
    window: menuIconWindow(),
    actions: (a.actions || []).map(function (s) { return menuAction(s); }),
    owners: (a.owners || []).map(function (c) { return menuOwner(c[0], c[1], c[2]); }),
    notes: (a.notes || []).map(function (s) { return parseMenuNote(s); }),
    glows: (a.glows || []).map(function (t) { var g = glowOf(t); return [g.waiting, g.n, waitingIn(t)]; }),
    consts: {here: MENU_HERE_S, ttl: MENU_TTL_S, settle: MENU_SETTLE_S, how: MOVE_HOW}
  });
};
SC.fly = function (a) { return JSON.stringify({frames: flyFrames(a.from, a.to, a.steps), s: FLY_S, steps: FLY_STEPS}); };
SC.strip_consts = function () {
  return JSON.stringify({w: STRIP_W, h: STRIP_H, hover: HOVER_OPEN_S, quiet: COLLAPSE_QUIET_S, blue: STRIP_BLUE, max: MOVES_MAX, give: GIVE_BACK_S});
};
SC.may_open = function (cases) {
  return JSON.stringify(cases.map(function (c) { return stripMayOpen(c[0], c[1], c[2], c[3]); }));
};
SC.waiting = function (texts) { return JSON.stringify(texts.map(function (x) { return waitingIn(x); })); };
SC.move_lines = function (cases) { return JSON.stringify(cases.map(function (c) { return moveLine(c[0], c[1], c[2]); })); };
SC.trim = function (a) { return JSON.stringify(trimMoves(a.text, a.max)); };
SC.give_back = function (cases) { return JSON.stringify(cases.map(function (c) { return giveBackOk(c[0], c[1], c[2]); })); };
SC.hover_wait = function (cases) { return JSON.stringify(cases.map(function (c) { return Math.round(stripHoverWait(c[0], c[1], c[2]) * 1000) / 1000; })); };
// 띠 상태 기계를 가짜 시계·가짜 창 다리로 돌린다. 단계: [동작, 값] — 동작 = makeEdge 의 함수 이름 · wait(초 · 그 사이 걸린 시계를 부름) ·
//   buttons · mini · closing · panel · screensSet · snap(지금 상태를 적음)
SC.edge = function (a) {
  var t = 0, timerAt = null, calls = [], buttons = 0, mini = false, closing = false;
  var panel = (a.panel || [1100, 300, 340, 500]).slice(), screens = a.screens || [[0, 0, 1512, 944]], main = [0, 0, 1512, 944];
  var io = {
    now: function () { return t; }, buttons: function () { return buttons; }, panelFrame: function () { return panel.slice(); },
    screens: function () { return screens; }, main: function () { return main; }, dock: function () { return a.dock || ''; },
    placeStrip: function (f) { calls.push('placeStrip:' + f.join(',')); }, showStrip: function () { calls.push('showStrip'); },
    hideStrip: function () { calls.push('hideStrip'); }, hidePanel: function () { calls.push('hidePanel'); },
    showPanel: function (f) { calls.push('showPanel:' + (f ? f.join(',') : '')); if (f) panel = f.slice(); },
    paint: function (w) { calls.push('paint:' + w); }, note: function (k, h) { calls.push('note:' + k + ':' + h); },
    saveFrame: function () { calls.push('saveFrame:' + panel.join(',')); },
    timer: function (s) { timerAt = t + s; calls.push('timer:' + (Math.round(s * 100) / 100)); },
    cancelTimer: function () { timerAt = null; calls.push('cancel'); },
    tlog: function () {}, closing: function () { return closing; }, minimized: function () { return mini; },
    fly: function (from, to, w) { calls.push('fly:' + from.join(',') + '>' + to.join(',') + ':' + w); if (a.flyThrows) throw new Error('지어낸 움직임 실패'); },
    stopFly: function () { calls.push('stopFly'); }
  };
  var e = makeEdge(io, {minWH: [340, 260], defWH: [340, 500]});
  var snaps = [];
  a.steps.forEach(function (s) {
    var op = s[0], v = s[1];
    if (op === 'wait') { var end = t + v; while (timerAt !== null && timerAt <= end + 1e-9) { t = timerAt; timerAt = null; calls.push('fire@' + (Math.round(t * 100) / 100)); e.hoverFire(); } t = end; }
    else if (op === 'buttons') buttons = v; else if (op === 'mini') mini = v; else if (op === 'closing') closing = v;
    else if (op === 'panel') panel = v.slice(); else if (op === 'screensSet') screens = v;
    else if (op === 'snap') snaps.push({t: Math.round(t * 100) / 100, collapsed: e.E.collapsed, n: calls.length});
    else calls.push('ret:' + op + ':' + e[op](v));
  });
  return JSON.stringify({calls: calls, snaps: snaps, collapsed: e.E.collapsed, panel: panel});
};
// 명령으로 Dock 에서 꺼낸 창의 입력 자리 지키기(makeKeyGuard)를 가짜 시계·가짜 창으로 돌린다. 단계: [동작, 값]
//   show(명령으로 꺼냄) · deminiaturized(Dock 에서 펴졌다는 알림) · key(맥이 입력 자리를 붙이고 알림) · keySilent(알림 없이 붙음) ·
//   click(사람이 창을 눌러 입력 자리를 가짐) · pressing(마우스 단추) · mini(아직 Dock 에 있음) · sticky(내려놓아도 안 내려감) ·
//   wait(초 · 그 사이 걸린 시계를 차례로 부름) · snap(지금 상태를 적음)
SC.key_guard = function (a) {
  var t = 0, timers = [], key = false, pressing = false, mini = false, sticky = false, drops = 0, logs = [];
  var io = {
    now: function () { return t; }, isKey: function () { return key; }, pressing: function () { return pressing; },
    minimized: function () { return mini; },
    drop: function () { drops++; if (!sticky) key = false; return key; },
    later: function (s) { timers.push(t + s); timers.sort(function (x, y) { return x - y; }); },
    tlog: function (m) { logs.push(m); }
  };
  var g = makeKeyGuard(io), snaps = [];
  a.steps.forEach(function (s) {
    var op = s[0], v = s[1];
    if (op === 'wait') { var end = t + v; while (timers.length && timers[0] <= end + 1e-9) { t = timers.shift(); g.check('timer'); } t = end; }
    else if (op === 'show') g.commandShow();
    else if (op === 'deminiaturized') g.deminiaturized();
    else if (op === 'key') { key = true; g.becameKey(false); }
    else if (op === 'keySilent') key = true;
    else if (op === 'click') { key = true; g.becameKey(true); }
    else if (op === 'pressing') pressing = v; else if (op === 'mini') mini = v; else if (op === 'sticky') sticky = v;
    else if (op === 'snap') snaps.push({t: Math.round(t * 100) / 100, key: key, drops: drops});
  });
  return JSON.stringify({key: key, drops: drops, snaps: snaps, logs: logs});
};
SC.key_consts = function () { return JSON.stringify({guard: KEY_GUARD_S, again: KEY_RECHECK_S, retry: KEY_RETRY_S, max: KEY_DROP_MAX}); };
"""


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

# ── 예약 칸 줄의 폴더 이름(⟦화면 판단⟧ 덩어리의 schedFolder · 원님 결정 2026-12-01) ──
SCHED_DRIVER = r'''
SC.sched_folder = function (rows) { return JSON.stringify(rows.map(function (r) { return schedFolder(r); })); };
SC.sched_folder_tip = function (rows) { return JSON.stringify(rows.map(function (r) { return schedFolderTip(r); })); };
SC.sched_ended = function (rows) { return JSON.stringify(rows.map(function (r) { return schedEnded(r); })); };
SC.sched_end_label = function (ns) { return JSON.stringify(ns.map(function (n) { return schedEndText(n); })); };
'''

# ── 예약 칸 그리기(⟦예약 칸⟧ 덩어리)를 작은 가짜 화면 요소로 그대로 돌린다(ISS-2026-12-01-tracker-schedules · 끝난 예약 접기) ──
# 가짜 요소는 그 덩어리가 쓰는 것만 흉내 낸다: 만들기 · 붙이기 · 글 · 속성 · hidden · 클래스로 찾기 · closest · contains · 누르기(위로 번짐) ·
# 초점(document.activeElement). 진짜 창의 누르기·키보드·그림은 손 점검(실제 창을 따로 띄워 찍음)으로 본다.
SCHED_DOM_PRELUDE = r'''
var FAKE = {active: null, ids: 0};
function FNode(tag) { this.tagName = String(tag).toUpperCase(); this.children = []; this.parentNode = null; this.attrs = {};
  this.className = ''; this._text = ''; this.hidden = false; this.open = false; this.title = ''; this.scrollTop = 0; this.on = {}; }
FNode.prototype.appendChild = function (c) { if (c.parentNode) c.parentNode.removeChild(c); c.parentNode = this; this.children.push(c); return c; };
FNode.prototype.removeChild = function (c) { var i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); c.parentNode = null; return c; };
Object.defineProperty(FNode.prototype, 'textContent', {
  get: function () { return this._text + this.children.map(function (c) { return c.textContent; }).join(''); },
  set: function (v) { this.children.forEach(function (c) { c.parentNode = null; }); this.children = []; this._text = String(v); }});
FNode.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); if (k === 'class') this.className = String(v); if (k === 'id') this.id = String(v); };
FNode.prototype.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
FNode.prototype.hasClass = function (c) { return (' ' + this.className + ' ').indexOf(' ' + c + ' ') >= 0; };
function fmatch(n, sel) { return sel.split(',').some(function (one) { var m = /^([a-z]*)(?:\.([\w-]+))?$/.exec(one.trim());
  if (!m || n.tagName === '#TEXT') return false; return (!m[1] || n.tagName === m[1].toUpperCase()) && (!m[2] || n.hasClass(m[2])); }); }
FNode.prototype.querySelectorAll = function (sel) { var out = []; (function walk(n) { n.children.forEach(function (c) { if (fmatch(c, sel)) out.push(c); walk(c); }); })(this); return out; };
FNode.prototype.querySelector = function (sel) { return this.querySelectorAll(sel)[0] || null; };
FNode.prototype.closest = function (sel) { var n = this; while (n) { if (fmatch(n, sel)) return n; n = n.parentNode; } return null; };
FNode.prototype.contains = function (x) { while (x) { if (x === this) return true; x = x.parentNode; } return false; };
FNode.prototype.addEventListener = function (t, f) { (this.on[t] = this.on[t] || []).push(f); };
FNode.prototype.focus = function () { FAKE.active = this; };
FNode.prototype.click = function () { var ev = {type: 'click', target: this, preventDefault: function () {}, stopPropagation: function () {}}, n = this;
  while (n) { (n.on.click || []).forEach(function (f) { f.call(n, ev); }); n = n.parentNode; } };
var document = {createElement: function (t) { return new FNode(t); }, createElementNS: function (ns, t) { return new FNode(t); },
  createTextNode: function (s) { var n = new FNode('#text'); n._text = String(s); return n; }};
Object.defineProperty(document, 'activeElement', {get: function () { return FAKE.active; }});
function el(tag, cls, txt) { var e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; }
function chev(dir) { var s = document.createElementNS('svg', 'svg'); s.setAttribute('class', 'chev'); s.setAttribute('aria-hidden', 'true'); return s; }
function Sticky() {}
'''

SCHED_DOM_DRIVER = r'''
// 화면에 보이는가 = 자기와 윗요소 어디에도 hidden 이 없다(접힌 칸 안 · 숨긴 목록 안이면 안 보임)
function fshown(n, top) { while (n && n !== top) { if (n.hidden) return false; n = n.parentNode; } return true; }
function fsnap(s) {
  var d = s.sched, ul = d.querySelector('ul.skl'), b = d.querySelector('.skb'), all = d.querySelectorAll('li').filter(function (li) { return li.hasClass('skr'); });
  var last = ul ? ul.children[ul.children.length - 1] : null;
  return {hidden: d.hidden, head: d.querySelector('summary') ? d.querySelector('summary').textContent : null,
    shown: all.filter(function (li) { return fshown(li, d); }).map(function (li) { return li.querySelector('.skt').textContent; }),
    folded: all.filter(function (li) { return !fshown(li, d); }).map(function (li) { return li.querySelector('.skt').textContent; }),
    fold: b ? {tag: b.tagName, type: b.getAttribute('type'), text: b.textContent, expanded: b.getAttribute('aria-expanded'),
               controls: b.getAttribute('aria-controls'), is_last_line: !!(last && last.contains(b) && last.children[0] === b)} : null,
    controlled: b && b.getAttribute('aria-controls') ? (function () { var t = d.querySelectorAll('ul').filter(function (u) { return u.id === b.getAttribute('aria-controls'); })[0];
      return t ? {found: true, hidden: !!t.hidden, rows: t.children.length} : {found: false}; })() : null,
    buttons: d.querySelectorAll('button').length,
    ended_shape: all.filter(function (li) { return !!b && li.parentNode && li.parentNode.id === b.getAttribute('aria-controls') && fshown(li, d); }).map(function (li) {
      return {end: li.hasClass('end'), dot: !!li.querySelector('.skd'), title: !!li.querySelector('.skt'), right: !!li.querySelector('.skn'), second: !!li.querySelector('.sk2t'),
              folder: li.querySelector('.skf') ? li.querySelector('.skf').textContent : null, issue: li.querySelector('.sk3') ? li.querySelector('.sk3').textContent : null,
              tip: !!li.title}; })};
}
function fsticky(rows) { var s = new Sticky(); s.T = {meta: {schedules: {rows: rows, alerts: rows.filter(function (r) { return r.alert; }).length}}};
  s.mountSched(new FNode('div')); return s; }
SC.sched_fold = function (a) {
  var o = {}, s = fsticky(a.rows1);
  s.drawSched(); o.first = fsnap(s);
  var b = s.sched.querySelector('.skb');
  if (b) { b.focus(); b.click(); }
  o.opened = fsnap(s); o.focus_after_click = !!b && document.activeElement === s.sched.querySelector('.skb');
  s.T = {meta: {schedules: {rows: a.rows2, alerts: 0}}}; s.drawSched();         // 자동 갱신(새 자료로 다시 그리기)
  o.refreshed = fsnap(s); o.focus_after_refresh = document.activeElement === s.sched.querySelector('.skb') && !!s.sched.querySelector('.skb');
  s.drawSched(); o.refreshed_again = fsnap(s);
  b = s.sched.querySelector('.skb'); if (b) b.click();
  o.closed = fsnap(s); s.drawSched(); o.closed_refreshed = fsnap(s);
  var s2 = fsticky(a.rows2); s2.drawSched(); o.new_window = fsnap(s2);          // 창을 새로 켬 = 새 화면 · 새 Sticky
  return JSON.stringify(o);
};
SC.sched_fold_once = function (rows) { var s = fsticky(rows); s.drawSched(); return JSON.stringify(fsnap(s)); };
SC.sched_fold_zero = function (a) {        // 연 뒤 → 끝난 줄 0개로 다시 그림 → 끝난 줄이 다시 생김(반증 V5)
  var o = {}, s = fsticky(a.rows1);
  s.drawSched(); var b = s.sched.querySelector('.skb'); if (b) b.click(); o.opened = fsnap(s);
  s.T = {meta: {schedules: {rows: a.rows2, alerts: 0}}}; s.drawSched(); o.zero = fsnap(s);
  s.T = {meta: {schedules: {rows: a.rows3, alerts: 0}}}; s.drawSched(); o.back = fsnap(s);
  return JSON.stringify(o);
};
'''


# ── 프로젝트 탭 끄기(ISS-2026-12-03-tracker-tab-hide · ⟦탭 칸⟧ 덩어리) — 예약 칸과 같은 작은 가짜 화면 요소로 그대로 돌린다 ──
# 화면 판단 덩어리의 tabClosable · closeAskText · closeStep 도 여기서 부른다. 가짜에 dataset · classList 만 더한다(예약 칸 가짜는 그대로).
TAB_DOM_PRELUDE = r"""
var NATIVE = true, POSTS = [], FLASHES = [];
function post(o) { POSTS.push(JSON.parse(JSON.stringify(o))); }
function sv(tag, a) { var e = document.createElementNS('svg', tag); if (a) for (var k in a) if (a[k] != null) e.setAttribute(k, a[k]); return e; }
Object.defineProperty(FNode.prototype, 'dataset', {get: function () { return this._ds || (this._ds = {}); }});
Object.defineProperty(FNode.prototype, 'classList', {get: function () { var n = this; return {
  add: function (c) { if (!n.hasClass(c)) n.className = (n.className ? n.className + ' ' : '') + c; },
  remove: function (c) { n.className = (' ' + n.className + ' ').split(' ' + c + ' ').join(' ').replace(/^ +| +$/g, ''); },
  contains: function (c) { return n.hasClass(c); }}; }});
Sticky.prototype.flash = function (m) { FLASHES.push(m); };
"""

TAB_DOM_DRIVER = r"""
function fkey(n, key) { var ev = {type: 'keydown', key: key, target: n, preventDefault: function () {}, stopPropagation: function () {}}, x = n;
  while (x) { (x.on.keydown || []).forEach(function (f) { f.call(x, ev); }); x = x.parentNode; } }
function tmeta(items, cur, extra) { var src = {kind: 'plugin_store', key: cur, folder_name: '', pinned: false, following: true};
  for (var k in (extra || {})) src[k] = extra[k];
  items.forEach(function (t) { if (t.key === cur && !src.folder_name) src.folder_name = t.name; });
  return {meta: {source: src, tabs: items.map(function (t) { return {key: t.key, name: t.name, current: t.key === cur}; })}}; }
function tsticky(T) { var s = new Sticky(); s.T = T; s.mountTabs(new FNode('div')); s.drawTabs(); POSTS.length = 0; FLASHES.length = 0; return s; }
function xOf(s, key) { return s.tabs.querySelectorAll('.px').filter(function (x) { return x.dataset.close === key; })[0] || null; }
function tsnap(s) {
  var row = s.tabs, pa = row.querySelector('.pa');
  return {hidden: row.hidden, wait: row.hasClass('wait'),
    auto: pa ? {text: pa.textContent, close: pa.querySelectorAll('.px').length + (pa.dataset.close ? 1 : 0)} : null,
    tabs: row.querySelectorAll('.ptw').map(function (w) { var x = w.querySelector('.px'), b = w.querySelector('.pt');
      return {key: w.dataset.key, name: b.querySelector('.nm').textContent, on: w.hasClass('on'), asking: w.hasClass('asking'), tag: b.tagName,
              x: x ? {tag: x.tagName, type: x.getAttribute('type'), label: x.getAttribute('aria-label'), tip: !!x.title, key: x.dataset.close} : null}; }),
    ask: {hidden: !!s.ask.hidden, text: s.askText.textContent, label: s.ask.getAttribute('aria-label'), role: s.ask.getAttribute('role'),
          buttons: s.ask.querySelectorAll('button').map(function (b) { return [b.tagName, b.getAttribute('type'), b.textContent]; }),
          focus: document.activeElement === s.askNo ? 'cancel' : document.activeElement === s.askGo ? 'go' :
                 (document.activeElement && document.activeElement.dataset && document.activeElement.dataset.close) ? 'x:' + document.activeElement.dataset.close : null},
    posts: POSTS.slice(), flashes: FLASHES.slice()};
}
var TWO = [{key: 'k1', name: '앱'}, {key: 'k2', name: '다른 곳'}];
SC.tab_rules = function () {
  return JSON.stringify({closable: [tabClosable({fixed: false, items: TWO}), tabClosable({fixed: false, items: TWO.slice(0, 1)}),
                                    tabClosable({fixed: true, items: TWO}), tabClosable(null)],
    ask: [closeAskText(3), closeAskText(1), closeAskText(null), closeAskText(undefined)],
    step: [closeStep({ok: true, closed: true}), closeStep({ok: true, closed: false, open: 2}), closeStep({ok: false}), closeStep(null)]});
};
SC.tab_row = function () {
  var o = {};
  o.two = tsnap(tsticky(tmeta(TWO, 'k1')));
  o.one = tsnap(tsticky(tmeta(TWO.slice(0, 1), 'k1')));
  o.fixed = tsnap(tsticky({meta: {source: {kind: 'pmcc_files', folder_name: 'PMCC', fallback: 'error'}, tabs: TWO}}));
  o.pinned = tsnap(tsticky(tmeta(TWO, 'k2', {pinned: true, following: false})));
  return JSON.stringify(o);
};
SC.tab_close_flow = function () {
  var o = {}, s = tsticky(tmeta(TWO, 'k1'));
  xOf(s, 'k2').click(); o.pressed = tsnap(s);
  s.afterClose({ok: true, key: 'k2', closed: false, open: 3}); o.asked = tsnap(s);
  s.T = tmeta(TWO, 'k1'); s.drawTabs(); o.redrawn = tsnap(s);                    // 묻는 동안 자동 갱신이 와도 물음은 그대로
  s.askGo.click(); o.confirmed = tsnap(s);
  s.afterClose({ok: true, key: 'k2', closed: true, open: null}); o.closed = tsnap(s);
  s.T = tmeta(TWO.slice(0, 1), 'k1'); s.drawTabs();                              // 끈 탭이 빠진 새 자료
  o.focus_after = document.activeElement && document.activeElement.hasClass ? (document.activeElement.hasClass('pa') ? 'auto' : document.activeElement.className) : null;
  return JSON.stringify(o);
};
SC.tab_close_blur = function () {     // 진짜 웹 보기: 묻는 줄을 숨기면 그 안 초점은 몸으로 떨어진다(실측 2026-12-03) — 그래도 끈 뒤 「자동」에
  var o = {}, s = tsticky(tmeta(TWO, 'k1'));
  xOf(s, 'k2').click(); s.afterClose({ok: true, key: 'k2', closed: false, open: 3});
  s.askGo.click(); FAKE.active = null;
  s.afterClose({ok: true, key: 'k2', closed: true, open: null});
  s.T = tmeta(TWO.slice(0, 1), 'k1'); s.drawTabs();
  o.focus = document.activeElement === s.tabs.querySelector('.pa') ? 'auto' : String(document.activeElement && document.activeElement.className);
  var s2 = tsticky(tmeta(TWO, 'k1')); FAKE.active = null;
  xOf(s2, 'k2').click(); s2.afterClose({ok: false, key: 'k2'}); s2.drawTabs();
  o.focus_after_fail = document.activeElement === s2.tabs.querySelector('.pa');   // 못 껐으면 초점을 옮기지 않는다
  return JSON.stringify(o);
};
SC.tab_close_quick = function () {
  var o = {}, s = tsticky(tmeta(TWO, 'k1'));
  xOf(s, 'k1').click(); s.afterClose({ok: true, key: 'k1', closed: true, open: 0}); o.done = tsnap(s);
  return JSON.stringify(o);
};
SC.tab_cancel = function () {
  var o = {}, s = tsticky(tmeta(TWO, 'k1'));
  xOf(s, 'k2').click(); s.afterClose({ok: true, key: 'k2', closed: false, open: 2});
  s.askNo.click(); o.cancel = tsnap(s);
  xOf(s, 'k2').click(); s.afterClose({ok: true, key: 'k2', closed: false, open: null}); o.unknown = tsnap(s);
  fkey(s.askNo, 'Escape'); o.escape = tsnap(s);
  xOf(s, 'k2').click(); s.afterClose({ok: true, key: 'k2', closed: false, open: 2});
  s.T = tmeta(TWO.slice(0, 1), 'k1'); s.drawTabs(); o.gone = tsnap(s);           // 묻던 탭이 다른 길로 사라짐 → 물음도 닫힘
  return JSON.stringify(o);
};
SC.tab_fail = function () {
  var o = {}, s = tsticky(tmeta(TWO, 'k1'));
  xOf(s, 'k2').click(); s.afterClose({ok: false, key: 'k2'}); o.fail = tsnap(s);
  NATIVE = null; xOf(s, 'k2').click(); o.no_native = tsnap(s); NATIVE = true;
  return JSON.stringify(o);
};
/* 늦게 온 답(반증 2026-12-03 T4) — 맥 창은 누른 차례마다 답을 하나씩 돌려준다(⟦창 판단⟧ · 둘째 누름은 다음 차례에 실행).
   화면은 지금 기다리는 탭의 답만 받고, 앞서 누른 탭의 답 · 취소한 뒤 온 답 · 「끄기」를 누른 뒤 온 묻는 답은 버린다 */
var THREE = [{key: 'k1', name: '앱'}, {key: 'k2', name: '주간보고'}, {key: 'k3', name: '랜딩'}];
SC.tab_late_other = function () {            // 주간보고 × → 답을 기다리는 사이 랜딩 × → 주간보고 답(5개)이 먼저 옴
  var o = {}, s = tsticky(tmeta(THREE, 'k1'));
  xOf(s, 'k2').click(); xOf(s, 'k3').click();
  s.afterClose({ok: true, key: 'k2', closed: false, open: 5}); o.stale = tsnap(s);
  s.afterClose({ok: true, key: 'k3', closed: false, open: 1}); o.asked = tsnap(s);
  s.askGo.click(); o.go = tsnap(s);
  return JSON.stringify(o);
};
SC.tab_late_after_cancel = function () {     // 같은 × 두 번 → 첫 답으로 묻고 취소 → 둘째 답이 늦게 옴
  var o = {}, s = tsticky(tmeta(THREE, 'k1'));
  xOf(s, 'k2').click(); xOf(s, 'k2').click();
  s.afterClose({ok: true, key: 'k2', closed: false, open: 5}); s.askNo.click(); o.cancel = tsnap(s);
  s.afterClose({ok: true, key: 'k2', closed: false, open: 5}); o.late = tsnap(s);
  return JSON.stringify(o);
};
SC.tab_late_after_go = function () {         // 같은 × 두 번 → 첫 답으로 묻고 「끄기」 → 둘째(묻는) 답이 끄기 답보다 먼저 옴
  var o = {}, s = tsticky(tmeta(THREE, 'k1'));
  xOf(s, 'k2').click(); xOf(s, 'k2').click();
  s.afterClose({ok: true, key: 'k2', closed: false, open: 5}); s.askGo.click();
  s.afterClose({ok: true, key: 'k2', closed: false, open: 5}); o.late = tsnap(s);
  s.afterClose({ok: true, key: 'k2', closed: true, open: null}); o.done = tsnap(s);
  return JSON.stringify(o);
};
"""


@unittest.skipUnless(os.path.exists(OSASCRIPT), "맥 기본 JavaScript(osascript)가 없는 기계")
class _JS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = support.tmpdir("iw-js-test-")
        core = cut(JS_FILE, "⟦창 판단 시작⟧", "⟦창 판단 끝⟧")
        page = cut(HTML_FILE, "⟦화면 판단 시작⟧", "⟦화면 판단 끝⟧")
        lay = cut(HTML_FILE, "⟦배치 판단 시작⟧", "⟦배치 판단 끝⟧")
        sched = cut(HTML_FILE, "⟦예약 칸 시작⟧", "⟦예약 칸 끝⟧")
        tabs = cut(HTML_FILE, "⟦탭 칸 시작⟧", "⟦탭 칸 끝⟧")
        glow = cut(HTML_FILE, "⟦빛 판단 시작⟧", "⟦빛 판단 끝⟧")   # 탭 칸이 다른 탭의 점 + 수를 셀 때 쓴다(2026-12-10 · chk_glow 가 따로 시험)
        cls.core_src, cls.page_src, cls.layout_src, cls.sched_src, cls.tabs_src = core, page, lay, sched, tabs
        cls.glow_src = glow
        cls.prog = os.path.join(cls.tmp, "driver.js")
        with open(cls.prog, "w", encoding="utf-8") as fh:
            fh.write(core + "\n" + page + "\n" + LAYOUT_PRELUDE + "\n" + lay + "\n" + glow + "\n" +
                     DRIVER.replace("__DOCS__", json.dumps(DOCS, ensure_ascii=False)) + "\n" + FRAME_DRIVER + "\n" +
                     LAYOUT_DRIVER + "\n" + SCHED_DRIVER + "\n" + SCHED_DOM_PRELUDE + "\n" + sched + "\n" + SCHED_DOM_DRIVER +
                     "\n" + TAB_DOM_PRELUDE + "\n" + tabs + "\n" + TAB_DOM_DRIVER + "\n" + STRIP_DRIVER)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def js(self, scenario, arg=None):
        cmd = [OSASCRIPT, "-l", "JavaScript", self.prog, scenario]
        if arg is not None:
            cmd.append(json.dumps(arg, ensure_ascii=False))
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=90)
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
        # 빛 판단 덩어리(2026-12-10 「지금 일하는 중」): 판단만 — 화면 요소를 만들면 시험(chk_glow)이 실제 창과 다른 것을 잰다
        for pat in (r"document", r"window\.", r"\bel\(", r"\bsv\(", r"this\.", r"\bpost\(", r"getComputedStyle"):
            self.assertIsNone(re.search(pat, self.glow_src), "빛 판단 덩어리에 「%s」" % pat)


# 맥 화면 좌표(아래가 0) — 13인치 노트북 보이는 영역 · 왼쪽 큰 모니터(음수 x·아래로 내려감) · 오른쪽 넓은 모니터
MAIN = [0, 0, 1512, 944]
LEFT = [-1920, -200, 1920, 1055]
RIGHT = [1512, 0, 2560, 1415]
MAIN_FULL = [0, 0, 1512, 982]          # MAIN 의 전체 틀(메뉴 막대 포함 · 보이는 영역은 MAIN)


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
    """원님 손 시험(2026-12-01 22:36 · 원님 결정 「추천대로」): 예약 칸 줄마다 건 폴더 이름을 보인다.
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


def srow(title, state, alert=False, proj="PMCC", issue="", nxt="", last="", why="", kind_label="세션 예약", when="한 번", fold=False):
    """lib/schedules.view 가 내는 줄 모양 그대로(지어낸 제목 · 개인정보 없음). fold = 접어도 되는 끝남인가(lib 가 정함 · 창은 따르기만)."""
    return {"id": "x:" + title, "kind": "session", "kind_label": kind_label, "title": title, "state": state, "alert": alert,
            "why": why, "next": nxt, "last": last, "issue": issue, "proj": proj, "when": when, "forg": "", "days": 0, "fold": fold}


# view 의 정렬(살펴볼 것 → 지금 폴더 → 종류별 순서)대로라 끝남 줄이 살아 있는 줄 사이에 끼어 있다(2026-12-03 실측 그대로의 꼴)
FOLD_ROWS = [srow("멈춘 반복 점검", "멈춤", True, why="세션이 닫혀 멈춤 · 다시 열면 이어짐", issue="ISS-2026-12-01-sample-build"),
             srow("나갔는지 모를 발송", "확인 필요", True, proj="예약시험", kind_label="바깥 예약", why="걸 시각이 지남"),
             srow("도는 회의 알림", "도는 중", nxt="오늘 11:10", when="매일 09:00"),
             srow("꺼 둔 클라우드 점검", "꺼짐", kind_label="클라우드 예약", why="꺼 둠"),
             srow("지운 한 번 예약", "끝남", why="지움", last="오늘 09:00", issue="ISS-2026-12-02-sample-deploy", fold=True),
             srow("울린 타이머", "끝남", why="울림", kind_label="타이머", when="30분 뒤 한 번", fold=True),
             srow("곧 나갈 메일", "예정", proj="", nxt="내일 10:30", kind_label="바깥 예약"),
             srow("빠진 맥 작업", "끝남", proj="예약시험", kind_label="맥 정기 작업", when="", why="맥에 등록돼 있지 않음"),   # 까닭 모름 = 안 접음
             srow("나간 안내 메일", "끝남", proj="예약시험", kind_label="바깥 예약", why="나감", fold=True),
             srow("다른 폴더 나간 메일", "끝남", proj="예약시험", kind_label="바깥 예약", why="나감", fold=True)]
LIVE = ["멈춘 반복 점검", "나갔는지 모를 발송", "도는 회의 알림", "꺼 둔 클라우드 점검", "곧 나갈 메일", "빠진 맥 작업"]
ENDED = ["지운 한 번 예약", "울린 타이머", "나간 안내 메일", "다른 폴더 나간 메일"]


class ScheduleEndedFold(_JS):
    """원님 요청(2026-12-03): 「예약작업이 끝나면 끝난건은 토글 방식으로 기본은 닫힘으로 설정해주고 사용자가 원할때만 그 내용을
    열어서 보여줬으면 좋겠어 지금은 예약 영역 자체에 다 보여져버리니깐 지저분해」 (ISS-2026-12-01-tracker-schedules).
    PM 결정: 칸 맨 아래 한 줄 「끝난 예약 N개」 · 0개면 줄 없음 · 기본 닫힘 · 자동 갱신 뒤에도 연 채로 · 창을 새로 켜면 닫힘 · 키보드로 여닫는 단추.
    무엇을 접나(반증 뒤 PM 크리티컬 판정 2026-12-03): 끝난 까닭이 기록으로 확실한 끝남만 — 판정은 lib/schedules 가 줄마다 fold 로 내고
    창은 그 값만 따른다(맥에서 사라진 작업 · 만료 · 소식 없이 시각이 지난 타이머 · 목록에서 빠짐 같은 까닭 모를 끝남은 칸에 그대로)."""

    def test_rule_follows_only_the_fold_value_from_the_module(self):
        rows = [srow("a", s) for s in ("끝남", "꺼짐", "도는 중", "예정", "멈춤", "실패", "확인 필요", "모름")]
        rows.append(srow("b", "끝남", True))                      # 끝났어도 살펴볼 것이면 접지 않는다(이 칸의 목적)
        rows.append(srow("c", "끝남", fold=True))                 # lib 가 접어도 된다고 한 끝남만 접는다
        rows.append(dict(srow("d", "끝남"), fold="true"))         # 참 값은 true 하나뿐(글자 "true" 는 아님)
        got = self.js("sched_ended", rows + [{}, {"state": None}, None, {"state": "끝남", "alert": False}])
        self.assertEqual(got, [False] * 9 + [True, False, False, False, False, False])

    def test_fold_line_says_how_many_and_is_empty_for_none(self):
        self.assertEqual(self.js("sched_end_label", [0, 1, 4, 12]), ["", "끝난 예약 1개", "끝난 예약 4개", "끝난 예약 12개"])

    def test_ended_rows_start_folded_under_one_line_at_the_bottom(self):
        o = self.js("sched_fold", {"rows1": FOLD_ROWS, "rows2": FOLD_ROWS})["first"]
        self.assertEqual(o["shown"], LIVE)                         # 살아 있는 줄은 원래 차례 그대로 · 끝남은 안 보임
        self.assertEqual(o["folded"], ENDED)
        self.assertEqual(o["fold"]["text"], "끝난 예약 4개")
        self.assertEqual(o["fold"]["expanded"], "false")
        self.assertTrue(o["fold"]["is_last_line"])                 # 칸 맨 아래 한 줄
        self.assertEqual(o["controlled"], {"found": True, "hidden": True, "rows": 4})
        self.assertEqual(o["buttons"], 1)                          # 누를 수 있는 것은 이 접기 단추 하나(끄기·지우기 없음)
        self.assertEqual(o["head"], "예약 6건 · 끝남 4살펴볼 것 2")    # 머리 줄 「끝남 M」 = 접은 수(까닭 모를 끝남은 N 쪽에 · 칸에 보임)

    def test_running_and_warning_rows_are_never_folded(self):
        rows = [srow("끝났지만 살펴볼 것", "끝남", True, why="지어낸 경고")] + FOLD_ROWS
        o = self.js("sched_fold_once", rows)
        self.assertEqual(o["shown"], ["끝났지만 살펴볼 것"] + LIVE)
        self.assertEqual(o["fold"]["text"], "끝난 예약 4개")
        self.assertTrue(o["head"].startswith("예약 7건 · 끝남 4"))

    def test_no_fold_line_when_nothing_ended(self):
        o = self.js("sched_fold_once", [r for r in FOLD_ROWS if not r["fold"]])
        self.assertIsNone(o["fold"])
        self.assertEqual(o["buttons"], 0)
        self.assertEqual(o["shown"], LIVE)
        self.assertEqual(o["head"], "예약 6건살펴볼 것 2")

    def test_only_ended_rows_still_show_the_section_with_the_fold_line(self):
        o = self.js("sched_fold_once", [r for r in FOLD_ROWS if r["fold"]])
        self.assertFalse(o["hidden"])
        self.assertEqual(o["shown"], [])
        self.assertEqual(o["fold"]["text"], "끝난 예약 4개")

    def test_opening_shows_ended_rows_below_the_line_in_the_same_shape(self):
        o = self.js("sched_fold", {"rows1": FOLD_ROWS, "rows2": FOLD_ROWS})["opened"]
        self.assertEqual(o["fold"]["expanded"], "true")
        self.assertEqual(o["shown"], LIVE + ENDED)                 # 그 아래에 끝난 줄(차례 그대로)
        self.assertEqual(o["controlled"], {"found": True, "hidden": False, "rows": 4})
        self.assertEqual([s["folder"] for s in o["ended_shape"]], ["PMCC", "PMCC", "예약시험", "예약시험"])
        self.assertTrue(o["shown"].index("빠진 맥 작업") < len(LIVE))   # 까닭 모를 끝남은 접힌 묶음이 아니라 위 칸에
        self.assertEqual(o["ended_shape"][0]["issue"], "이슈 ISS-2026-12-02-sample-deploy")
        for s in o["ended_shape"]:
            self.assertTrue(s["end"] and s["dot"] and s["title"] and s["right"] and s["second"] and s["tip"], s)

    def test_open_survives_auto_refresh_and_a_new_window_starts_closed(self):
        more = FOLD_ROWS + [srow("새로 끝난 알림", "끝남", why="울림", fold=True)]
        o = self.js("sched_fold", {"rows1": FOLD_ROWS, "rows2": more})
        self.assertEqual(o["refreshed"]["fold"]["expanded"], "true")         # 자동 갱신 때 툭 닫히지 않는다
        self.assertEqual(o["refreshed"]["fold"]["text"], "끝난 예약 5개")
        self.assertEqual(o["refreshed"]["shown"], LIVE + ENDED + ["새로 끝난 알림"])
        self.assertEqual(o["refreshed_again"]["fold"]["expanded"], "true")
        self.assertEqual(o["closed"]["fold"]["expanded"], "false")            # 다시 누르면 접힘
        self.assertEqual(o["closed"]["shown"], LIVE)
        self.assertEqual(o["closed_refreshed"]["fold"]["expanded"], "false")
        self.assertEqual(o["new_window"]["fold"]["expanded"], "false")        # 새로 켠 창은 닫힘
        self.assertEqual(o["new_window"]["shown"], LIVE)

    def test_fold_is_a_keyboard_button_that_keeps_focus(self):
        o = self.js("sched_fold", {"rows1": FOLD_ROWS, "rows2": FOLD_ROWS})
        f = o["first"]["fold"]
        self.assertEqual((f["tag"], f["type"]), ("BUTTON", "button"))         # Enter·Space 로 눌리는 단추(맥 웹 보기 기본 동작)
        self.assertTrue(f["controls"])
        self.assertTrue(o["focus_after_click"])                               # 누른 뒤 초점이 그 단추에 남는다
        self.assertTrue(o["focus_after_refresh"])                             # 자동 갱신으로 새로 그려도 초점을 잃지 않는다

    def test_open_state_survives_the_ended_rows_going_to_zero_and_coming_back(self):
        """반증 V5(살아남은 변이: 끝난 줄이 0개가 되면 닫힘으로 되돌림): 지금 동작 = 연 상태는 창에 붙어 있어 끝난 줄이 0개가 됐다가
        다시 생겨도 연 채로 돌아온다(0개일 때는 단추가 없을 뿐 · 2026-12-03 PM 이 시험으로 못 박음)."""
        none = [r for r in FOLD_ROWS if not r["fold"]]
        o = self.js("sched_fold_zero", {"rows1": FOLD_ROWS, "rows2": none, "rows3": FOLD_ROWS})
        self.assertEqual(o["opened"]["fold"]["expanded"], "true")
        self.assertIsNone(o["zero"]["fold"])                                   # 0개: 단추 없음
        self.assertEqual(o["zero"]["shown"], LIVE)
        self.assertEqual(o["back"]["fold"]["expanded"], "true")                # 다시 생김: 연 채로
        self.assertEqual(o["back"]["shown"], LIVE + ENDED)
        self.assertEqual(o["back"]["controlled"], {"found": True, "hidden": False, "rows": 4})

    def test_open_state_lives_only_in_the_schedule_block(self):
        """연 상태는 창(Sticky) 하나에 붙는다 — 프로젝트가 바뀌어 접기 자리를 새로 시작해도(freshFold · carryPlace) 안 닫힌다.
        예약 칸은 폴더와 상관없이 모든 예약을 한 칸에 모으기 때문이다. 다른 자리에서 그 값을 건드리면 「툭 닫힘」이 생긴다."""
        with open(HTML_FILE, encoding="utf-8") as fh:
            src = fh.read()
        self.assertGreater(self.sched_src.count("skEnd"), 0)
        self.assertEqual(src.count("skEnd"), self.sched_src.count("skEnd"))
        self.assertIn("this.mountSched(w);", src)                             # 창을 만들 때 한 번(새로 켜면 닫힘에서 시작)



class TabCloseBridge(_JS):
    """맥 창 다리(⟦창 판단⟧ makeCore): 화면이 {type:'close', key, force} 를 보내면 자료 입구(feed.py --close-tab)에 묻고 결과를
    PMCC.afterClose 로 돌려준다. 껐으면 곧바로 새로 읽고, 물어야 하면(열린 이슈가 남음) 읽지 않는다. 읽는 중에 누르면 끝난 뒤 이어서."""

    def test_closed_then_reads_right_away(self):
        o = self.js("close_then_read")
        self.assertEqual(o["calls"], ["closeTab:k1:false", "runFeed:", "push"])
        self.assertEqual(o["after"], [{"ok": True, "key": "k1", "closed": True, "open": 0}])
        self.assertIn("close done k1", o["tlogs"])

    def test_open_issues_ask_first_and_force_closes(self):
        o = self.js("close_asks_first")
        self.assertEqual(o["asked"], ["closeTab:k1:false"])                     # 물을 때는 새로 읽지 않는다
        self.assertEqual(o["calls"][1:], ["closeTab:k1:true", "runFeed:", "push"])
        self.assertEqual(o["after"], [{"ok": True, "key": "k1", "closed": False, "open": 3},
                                      {"ok": True, "key": "k1", "closed": True, "open": None}])

    def test_failures_say_so_and_do_not_read(self):
        o = self.js("close_fails")
        self.assertEqual(o["calls"], ["closeTab:k1:false", "closeTab:k1:true", "closeTab:k1:false"])
        self.assertEqual([a["ok"] for a in o["after"]], [False, False, False])
        self.assertTrue(any("탭 끄기 오류" in m for m in o["logs"]), o["logs"])

    def test_close_pressed_during_a_read_runs_after_it(self):
        o = self.js("close_during_read")
        self.assertEqual(o["calls"], ["runFeed:", "push", "closeTab:k2:true", "runFeed:", "push"])

    def test_bad_keys_and_a_page_not_ready_do_nothing(self):
        self.assertEqual(self.js("close_ignored")["calls"], [])

    def test_the_mac_bridge_hands_the_close_to_the_feed(self):
        with open(JS_FILE, encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn("o.type === 'close'", js)
        self.assertIn("core.requestClose(o.key, !!o.force)", js)
        self.assertIn("'--close-tab', key", js)
        self.assertIn("'--force'", js)
        self.assertIn("closeTab: closeTabTask", js)
        with open(HTML_FILE, encoding="utf-8") as fh:
            self.assertIn("afterClose:function(r){W.afterClose(r);}", fh.read())


class TabCloseRow(_JS):
    """⟦탭 칸⟧: 프로젝트 탭마다 끄는 단추(×) · 「자동」은 없음 · 탭이 하나뿐이거나 PMCC 만 보일 때는 없음 ·
    열린 이슈가 남은 탭은 그 자리 한 줄로 묻고(「열린 이슈 N개가 창에서 안 보이게 됩니다」 · 끄기 · 취소) · 취소·Esc 는 아무것도 안 함."""

    def test_rules(self):
        o = self.js("tab_rules")
        self.assertEqual(o["closable"], [True, False, False, False])
        # 수를 모르면(open=null · 반증 2026-12-03 T3 뒤 PM 문구) 「열린 이슈 수를 확인하지 못했습니다 · 끄기 · 취소」
        self.assertEqual(o["ask"], ["열린 이슈 3개가 창에서 안 보이게 됩니다", "열린 이슈 1개가 창에서 안 보이게 됩니다",
                                    "열린 이슈 수를 확인하지 못했습니다", "열린 이슈 수를 확인하지 못했습니다"])
        self.assertEqual(o["step"], ["done", "ask", "fail", "fail"])

    def test_every_project_tab_has_a_close_button_but_auto_does_not(self):
        o = self.js("tab_row")
        two = o["two"]
        self.assertEqual(two["auto"], {"text": "자동", "close": 0})
        self.assertEqual([(t["key"], t["name"], t["on"]) for t in two["tabs"]], [("k1", "앱", True), ("k2", "다른 곳", False)])
        for t in two["tabs"]:
            self.assertEqual((t["x"]["tag"], t["x"]["type"], t["x"]["key"]), ("BUTTON", "button", t["key"]))   # 키보드로 누르는 단추
            self.assertEqual(t["x"]["label"], t["name"] + " 탭 끄기")
            self.assertTrue(t["x"]["tip"])
        self.assertTrue(o["pinned"]["tabs"][1]["x"])                         # 고정한 탭도 끌 수 있다(끄면 자동으로)
        self.assertEqual([t["x"] for t in o["one"]["tabs"]], [None])         # 하나뿐이면 끌 것이 없다(끄면 같은 곳이 다시 보임)
        self.assertEqual([t["x"] for t in o["fixed"]["tabs"]], [None])
        self.assertIsNone(o["fixed"]["auto"])
        self.assertTrue(two["ask"]["hidden"])

    def test_a_tab_with_open_issues_asks_in_one_line_then_closes(self):
        o = self.js("tab_close_flow")
        self.assertEqual(o["pressed"]["posts"], [{"type": "close", "key": "k2", "force": False}])
        self.assertTrue(o["pressed"]["wait"])
        a = o["asked"]
        self.assertFalse(a["ask"]["hidden"])
        self.assertFalse(a["wait"])
        self.assertEqual(a["ask"]["text"], "열린 이슈 3개가 창에서 안 보이게 됩니다")
        self.assertEqual(a["ask"]["buttons"], [["BUTTON", "button", "끄기"], ["BUTTON", "button", "취소"]])
        self.assertEqual(a["ask"]["focus"], "cancel")                         # 안전한 쪽에 초점
        self.assertIn("다른 곳", a["ask"]["label"])
        self.assertEqual([t["asking"] for t in a["tabs"]], [False, True])        # 어느 탭을 묻는지 그 탭에 표시(글은 PM 문구 그대로)
        self.assertFalse(o["redrawn"]["ask"]["hidden"])
        self.assertEqual([t["asking"] for t in o["redrawn"]["tabs"]], [False, True])
        self.assertEqual(o["confirmed"]["posts"][-1], {"type": "close", "key": "k2", "force": True})
        self.assertTrue(o["confirmed"]["ask"]["hidden"])
        self.assertEqual([t["asking"] for t in o["confirmed"]["tabs"]], [False, False])
        self.assertEqual(o["closed"]["flashes"], ["다른 곳 탭을 껐습니다"])
        self.assertEqual(o["focus_after"], "auto")      # 키보드로 끈 뒤 초점이 창 몸으로 사라지지 않게 「자동」에

    def test_focus_lands_on_auto_after_closing_even_when_the_line_dropped_it(self):
        o = self.js("tab_close_blur")
        self.assertEqual(o["focus"], "auto")
        self.assertFalse(o["focus_after_fail"])

    def test_no_open_issues_closes_without_asking(self):
        o = self.js("tab_close_quick")["done"]
        self.assertEqual(o["posts"], [{"type": "close", "key": "k1", "force": False}])
        self.assertTrue(o["ask"]["hidden"])
        self.assertEqual(o["flashes"], ["앱 탭을 껐습니다"])

    def test_cancel_and_escape_do_nothing_and_give_focus_back(self):
        o = self.js("tab_cancel")
        self.assertTrue(o["cancel"]["ask"]["hidden"])
        self.assertEqual(len(o["cancel"]["posts"]), 1)                        # 처음 물은 것 하나뿐 · 끄라고 보내지 않음
        self.assertEqual(o["cancel"]["ask"]["focus"], "x:k2")
        self.assertEqual([t["asking"] for t in o["cancel"]["tabs"]], [False, False])
        self.assertEqual(o["unknown"]["ask"]["text"], "열린 이슈 수를 확인하지 못했습니다")
        self.assertEqual(o["unknown"]["ask"]["buttons"], [["BUTTON", "button", "끄기"], ["BUTTON", "button", "취소"]])
        self.assertTrue(o["escape"]["ask"]["hidden"])
        self.assertEqual(len(o["escape"]["posts"]), 2)
        self.assertTrue(o["gone"]["ask"]["hidden"])

    def test_a_late_answer_for_another_tab_is_dropped(self):
        """반증 2026-12-03 T4: 기다리는 사이 다른 탭 × 를 누르면 먼저 누른 탭의 답(5개)이 나중 탭(랜딩)의 물음으로 떴고 「끄기」가
        랜딩을 껐다. 물음은 답에 실린 탭(r.key)으로만 띄우고, 지금 기다리는 탭이 아닌 답은 버린다."""
        o = self.js("tab_late_other")
        st = o["stale"]
        self.assertTrue(st["ask"]["hidden"], "앞서 누른 탭의 늦은 답으로 묻지 않는다")
        self.assertTrue(st["wait"], "지금 기다리는 탭(랜딩)의 답은 아직 안 왔다")
        self.assertEqual(st["flashes"], [])
        self.assertEqual([t["asking"] for t in st["tabs"]], [False, False, False])
        a = o["asked"]
        self.assertFalse(a["ask"]["hidden"])
        self.assertEqual(a["ask"]["text"], "열린 이슈 1개가 창에서 안 보이게 됩니다")
        self.assertIn("랜딩", a["ask"]["label"])
        self.assertEqual([t["asking"] for t in a["tabs"]], [False, False, True])
        self.assertEqual(o["go"]["posts"], [{"type": "close", "key": "k2", "force": False},
                                            {"type": "close", "key": "k3", "force": False},
                                            {"type": "close", "key": "k3", "force": True}])

    def test_a_late_answer_after_cancel_is_dropped(self):
        o = self.js("tab_late_after_cancel")
        self.assertTrue(o["cancel"]["ask"]["hidden"])
        self.assertTrue(o["late"]["ask"]["hidden"], "취소한 뒤 늦게 온 답으로 다시 묻지 않는다")
        self.assertEqual(o["late"]["posts"], [{"type": "close", "key": "k2", "force": False}] * 2)
        self.assertEqual([t["asking"] for t in o["late"]["tabs"]], [False, False, False])
        self.assertEqual(o["late"]["flashes"], [])

    def test_a_late_ask_after_pressing_close_is_dropped(self):
        o = self.js("tab_late_after_go")
        self.assertTrue(o["late"]["ask"]["hidden"], "「끄기」를 누른 뒤 온 묻는 답으로 다시 묻지 않는다(끄라는 요청은 묻지 않는다)")
        self.assertTrue(o["late"]["wait"])
        self.assertEqual(o["done"]["flashes"], ["주간보고 탭을 껐습니다"])
        self.assertFalse(o["done"]["wait"])

    def test_failure_says_so(self):
        o = self.js("tab_fail")
        self.assertEqual(o["fail"]["flashes"], ["끄지 못했습니다"])
        self.assertTrue(o["fail"]["ask"]["hidden"])
        self.assertFalse(o["fail"]["wait"])
        self.assertEqual(o["no_native"]["posts"], [{"type": "close", "key": "k2", "force": False}])   # 앞서 보낸 것뿐
        self.assertEqual(o["no_native"]["flashes"][-1], "끄지 못했습니다")



def _inside(f, s):
    return f[0] >= s[0] and f[1] >= s[1] and f[0] + f[2] <= s[0] + s[2] and f[1] + f[3] <= s[1] + s[3]


class EdgeStripPlacement(_JS):
    """노란 단추를 누르면 창이 화면 옆 끝의 얇은 띠로 접힌다(원님 DEC-20261210-287 「가장자리 띠」)."""

    def strips(self, cases):
        return self.js("strip_many", cases)

    def test_right_half_window_folds_to_the_right_edge_at_its_top(self):
        c = self.js("strip_consts")
        r = self.strips([{"panel": [1100, 300, 340, 500], "screens": [MAIN], "main": MAIN}])[0]
        self.assertEqual(r["side"], "right")
        self.assertEqual(r["frame"], [1512 - c["w"], 300 + 500 - c["h"], c["w"], c["h"]], "창 위쪽에 맞춘 오른쪽 끝")

    def test_left_half_window_folds_to_the_left_edge(self):
        c = self.js("strip_consts")
        r = self.strips([{"panel": [40, 100, 340, 500], "screens": [MAIN], "main": MAIN}])[0]
        self.assertEqual(r["side"], "left")
        self.assertEqual(r["frame"][0], 0)
        self.assertEqual(r["frame"][2:], [c["w"], c["h"]])

    def test_the_dock_side_is_avoided_when_the_dock_is_really_on_that_screen_side(self):
        """Dock 이 보이게 붙어 있으면 그 화면의 보이는 영역이 그 옆에서 줄어든다 — 그때만 반대쪽 끝으로 간다."""
        c = self.js("strip_consts")
        docked_left, docked_right = [70, 0, 1442, 944], [0, 0, 1442, 944]
        r = self.strips([{"panel": [140, 100, 340, 500], "screens": [docked_left], "main": docked_left,
                          "dock": {"side": "left", "full": [MAIN_FULL]}},
                         {"panel": [1000, 100, 340, 500], "screens": [docked_right], "main": docked_right,
                          "dock": {"side": "right", "full": [MAIN_FULL]}}])
        self.assertEqual((r[0]["side"], r[0]["frame"][0], r[0]["why"]), ("right", 1512 - c["w"], "dock"), r[0])
        self.assertEqual((r[1]["side"], r[1]["frame"][0], r[1]["why"]), ("left", 0, "dock"), r[1])

    def test_the_dock_setting_alone_flips_only_on_the_primary_screen(self):
        """2026-12-14 실측 결함: Dock 방향 설정(left)만 보고 Dock 이 없는 모니터에서도 띠를 반대쪽 끝으로 뒤집었다.
        자동 숨김이면 어느 화면도 보이는 영역이 안 줄어 Dock 이 어느 화면에 있는지 모른다 — 그때는 주 화면(메뉴 막대 화면 · 전체 틀 원점 0,0)
        에서만 방향 설정 쪽 끝을 문제로 센다(Dock 이 처음 놓이는 화면 · 내장 화면 왼쪽 끝 띠가 Dock 을 꺼내려다 펼쳐지던 것을 막던 옛 규칙의 몫).
        주 화면은 맥이 지금 글자 입력을 받는 화면(main 인자 · NSScreen.mainScreen)이 아니다."""
        r = self.strips([
            {"panel": [40, 100, 340, 500], "screens": [MAIN], "main": MAIN, "dock": {"side": "left", "full": [MAIN_FULL]}},
            {"panel": [40, 100, 340, 500], "screens": [MAIN], "main": MAIN, "dock": "left"},
            {"panel": [40, 100, 340, 500], "screens": [MAIN], "main": MAIN, "dock": {"side": "left"}},
            {"panel": [1100, 100, 340, 500], "screens": [MAIN], "main": MAIN, "dock": {"side": "right", "full": [MAIN_FULL]}},
            # 주 화면이 아닌 왼쪽 모니터(원점 아님) · 자동 숨김 · 방향 왼쪽 → 뒤집지 않음
            {"panel": [-1700, 100, 340, 500], "screens": [MAIN, LEFT], "main": MAIN, "dock": {"side": "left", "full": [MAIN_FULL, LEFT]}},
            # 글자 입력 화면(main 인자)이 왼쪽 모니터여도 주 화면은 원점 화면이다
            {"panel": [-1700, 100, 340, 500], "screens": [MAIN, LEFT], "main": LEFT, "dock": {"side": "left", "full": [MAIN_FULL, LEFT]}}])
        self.assertEqual([(o["side"], o["why"]) for o in r],
                         [("right", "dock"), ("right", "dock"), ("right", "dock"), ("left", "dock"), ("left", "near"), ("left", "near")], r)

    def test_a_visible_dock_elsewhere_means_the_primary_screen_is_free(self):
        """Dock 이 다른 화면에 보이게 붙어 있으면(그 화면 보이는 영역이 줄었음) 어디 있는지 아는 것 — 주 화면이라고 짐작하지 않는다."""
        far_left, far_left_docked = [-1920, 1200, 1920, 1055], [-1850, 1200, 1850, 1055]   # 띠 높이에서 MAIN 과 안 맞닿는 왼쪽 위 모니터
        r = self.strips([{"panel": [40, 100, 340, 500], "screens": [MAIN, far_left_docked], "main": MAIN,
                          "dock": {"side": "left", "full": [MAIN_FULL, far_left]}}])[0]
        self.assertEqual((r["side"], r["why"]), ("left", "near"), r)

    def test_autohidden_dock_on_this_mac(self):
        """그날 배치 · Dock 왼쪽 자동 숨김: 내장(주 화면) 왼쪽 절반 창 → 오른쪽 끝(Dock 쪽 피함) · 큰 모니터 창은 Dock 과 무관."""
        built_in_vis, built_in = [0, 0, 1512, 949], [0, 0, 1512, 982]
        upper, upper_left = [768, 982, 3200, 1800], [-2240, 982, 3008, 1692]
        dock = {"side": "left", "full": [built_in, upper, upper_left]}
        scr = [built_in_vis, upper, upper_left]
        r = self.strips([{"panel": [100, 300, 340, 500], "screens": scr, "main": built_in_vis, "dock": dock},
                         {"panel": [1100, 300, 340, 500], "screens": scr, "main": built_in_vis, "dock": dock},
                         {"panel": [2054, 1848, 340, 904], "screens": scr, "main": built_in_vis, "dock": dock},
                         {"panel": [2054, 1848, 340, 904], "screens": [built_in_vis, upper], "main": built_in_vis,
                          "dock": {"side": "left", "full": [built_in, upper]}}])
        self.assertEqual((r[0]["side"], r[0]["frame"][0], r[0]["why"]), ("right", 1500, "dock"), r[0])
        self.assertEqual((r[1]["side"], r[1]["why"]), ("right", "near"), r[1])
        self.assertEqual((r[2]["side"], r[2]["why"]), ("right", "edge"), r[2])
        self.assertEqual((r[3]["side"], r[3]["frame"][0], r[3]["why"]), ("left", 768, "near"), r[3])

    def test_a_dock_on_another_screen_does_not_flip_this_one(self):
        docked_left = [70, 0, 1442, 944]
        r = self.strips([{"panel": [-1700, 100, 340, 500], "screens": [docked_left, LEFT], "main": docked_left,
                          "dock": {"side": "left", "full": [MAIN_FULL, LEFT]}}])[0]
        self.assertEqual((r["side"], r["frame"][0], r["why"]), ("left", -1920, "near"), r)

    def test_a_bottom_dock_never_matters(self):
        bottom = [0, 70, 1512, 874]
        r = self.strips([{"panel": [40, 100, 340, 500], "screens": [bottom], "main": bottom, "dock": {"side": "bottom", "full": [MAIN_FULL]}},
                         {"panel": [1100, 100, 340, 500], "screens": [bottom], "main": bottom, "dock": {"side": "bottom", "full": [MAIN_FULL]}}])
        self.assertEqual([o["side"] for o in r], ["left", "right"])

    def test_an_edge_shared_with_another_monitor_at_the_strip_height_is_skipped(self):
        """그 끝이 띠 높이 안에서 다른 모니터와 맞닿아 있으면 마우스가 옆 화면으로 넘어가 띠에 멈추지 않는다 — 반대쪽 끝으로."""
        c = self.js("strip_consts")
        right_of_main = [1512, 0, 2560, 1415]
        r = self.strips([
            # 오른쪽 모니터의 왼쪽 절반 · 창 위쪽 600 → 띠 480~600 이 MAIN(0~944) 과 맞닿음 → 오른쪽 끝
            {"panel": [1600, 100, 340, 500], "screens": [MAIN, right_of_main], "main": MAIN, "dock": {"side": "", "full": [MAIN_FULL, right_of_main]}},
            # 같은 모니터 · 창 위쪽 1400 → 띠 1280~1400 은 MAIN(0~982) 위라 안 맞닿음 → 가까운 왼쪽 끝 그대로
            {"panel": [1600, 900, 340, 500], "screens": [MAIN, right_of_main], "main": MAIN, "dock": {"side": "", "full": [MAIN_FULL, right_of_main]}},
            # 전체 틀이 없으면(옛 다리) 보이는 영역으로 맞닿음을 잰다
            {"panel": [1600, 100, 340, 500], "screens": [MAIN, right_of_main], "main": MAIN, "dock": ""}])
        self.assertEqual((r[0]["side"], r[0]["frame"][0] + r[0]["frame"][2], r[0]["why"]), ("right", 1512 + 2560, "edge"), r[0])
        self.assertEqual((r[1]["side"], r[1]["frame"][0], r[1]["why"]), ("left", 1512, "near"), r[1])
        self.assertEqual((r[2]["side"], r[2]["why"]), ("right", "edge"), r[2])
        self.assertEqual(r[0]["frame"][1:], [600 - c["h"], c["w"], c["h"]], "띠 높이는 창 위쪽 그대로")

    def test_when_both_edges_have_a_problem_the_near_side_stays(self):
        """양쪽 끝이 다 맞닿은 가운데 모니터 · Dock 이 붙은 쪽 대 맞닿은 쪽처럼 둘 다 문제면 가까운 쪽(한쪽만 문제면 문제없는 쪽)."""
        mid, l, rt = [0, 0, 1000, 800], [-1000, 0, 1000, 800], [1000, 0, 1000, 800]
        docked = [60, 0, 940, 800]
        r = self.strips([{"panel": [100, 100, 340, 500], "screens": [mid, l, rt], "main": mid, "dock": {"side": "", "full": [mid, l, rt]}},
                         {"panel": [600, 100, 340, 500], "screens": [mid, l, rt], "main": mid, "dock": {"side": "", "full": [mid, l, rt]}},
                         {"panel": [100, 100, 340, 500], "screens": [docked, rt], "main": docked, "dock": {"side": "left", "full": [mid, rt]}}])
        self.assertEqual([(o["side"], o["why"]) for o in r], [("left", "near"), ("right", "near"), ("left", "near")], r)

    def test_this_mac_on_2026_12_14(self):
        """결함이 난 그날 맥의 화면 배치(내장 화면 = 주 화면 · 큰 모니터는 그 위 · 다른 모니터는 왼쪽 위 · Dock 왼쪽 자동 숨김)와
        접을 때 저장된 창 자리(큰 모니터 왼쪽 절반). 큰 모니터 왼쪽 끝(x 768)은 왼쪽 위 모니터 오른쪽 끝(-2240 + 3008 = 768)과 맞닿는다.
        띠 높이 2632~2752 가운데 2632~2674 가 왼쪽 위 모니터(982~2674)와 겹친다 → 가까운 왼쪽 끝을 버리고 오른쪽 끝.
        이유는 Dock 설정이 아니라 맞닿음이다(why = edge · Dock 설정을 빼도 같은 자리)."""
        built_in_vis, built_in = [0, 0, 1512, 949], [0, 0, 1512, 982]
        upper, upper_left = [768, 982, 3200, 1800], [-2240, 982, 3008, 1692]
        panel = [2054, 1848, 340, 904]
        cases = [{"panel": panel, "screens": [built_in_vis, upper, upper_left], "main": built_in_vis,
                  "dock": {"side": side, "full": [built_in, upper, upper_left]}} for side in ("left", "")]
        r = self.strips(cases)
        for o in r:
            self.assertEqual((o["side"], o["frame"], o["why"]), ("right", [3956, 2632, 12, 120], "edge"), o)
        # 왼쪽 위 모니터가 없으면(맞닿지 않으면) 가까운 왼쪽 끝 — 자동 숨김 Dock 설정이 왼쪽이어도 뒤집지 않는다
        alone = self.strips([{"panel": panel, "screens": [built_in_vis, upper], "main": built_in_vis,
                              "dock": {"side": "left", "full": [built_in, upper]}}])[0]
        self.assertEqual((alone["side"], alone["frame"], alone["why"]), ("left", [768, 2632, 12, 120], "near"), alone)

    def test_window_on_the_right_monitor_folds_on_that_monitor(self):
        r = self.strips([{"panel": [2600, 400, 400, 600], "screens": [MAIN, LEFT, RIGHT], "main": MAIN},
                         {"panel": [-1500, 0, 400, 600], "screens": [MAIN, LEFT, RIGHT], "main": MAIN}])
        self.assertTrue(_inside(r[0]["frame"], RIGHT), r[0])
        self.assertEqual(r[0]["frame"][0] + r[0]["frame"][2], RIGHT[0] + RIGHT[2])
        self.assertTrue(_inside(r[1]["frame"], LEFT), r[1])

    def test_a_removed_monitor_brings_the_strip_back_onto_a_screen(self):
        """모니터를 빼면 띠가 화면 밖에 남으면 안 된다 — 남은 화면 안으로 옮긴다."""
        r = self.strips([{"panel": [2600, 400, 400, 600], "screens": [MAIN], "main": MAIN},
                         {"panel": [-1500, 0, 400, 600], "screens": [MAIN], "main": MAIN}])
        for o in r:
            self.assertTrue(_inside(o["frame"], MAIN), o)

    def test_top_and_bottom_are_kept_inside_the_screen(self):
        r = self.strips([{"panel": [1100, 700, 340, 500], "screens": [MAIN], "main": MAIN},
                         {"panel": [1100, -400, 340, 450], "screens": [MAIN], "main": MAIN}])
        for o in r:
            self.assertTrue(_inside(o["frame"], MAIN), o)

    def test_every_strip_is_inside_one_screen(self):
        import random
        rnd = random.Random(20261210)
        screens = [MAIN, LEFT, RIGHT]
        cases = []
        for _ in range(300):
            k = rnd.randint(1, 3)
            cases.append({"panel": [rnd.uniform(-4000, 5000), rnd.uniform(-1500, 2500), rnd.uniform(340, 2600), rnd.uniform(260, 1600)],
                          "screens": screens[:k], "main": MAIN, "avoid": rnd.choice(["", "left", "right", "bottom"])})
        cases += [{"panel": b, "screens": [MAIN], "main": MAIN} for b in (None, [], [1, 2], ["a", 1, 2, 3], [1, 2, None, 4])]
        for c, o in zip(cases, self.strips(cases)):
            self.assertTrue(any(_inside(o["frame"], s) for s in c["screens"]), (c, o))


class EdgeStripOpening(_JS):
    """실수로 펼쳐지지 않게: 누르기는 늘 · 올려 두기는 조건이 맞을 때만(올려 둔 시간은 창 쪽 시계 HOVER_OPEN_S)."""

    def test_click_always_opens(self):
        self.assertEqual(self.js("may_open", [["click", 0.1, 0, 0], ["click", 5, 0, 1]]), [True, True])

    def test_hover_opens_only_when_nothing_is_being_dragged(self):
        self.assertEqual(self.js("may_open", [["hover", 10, 0, 0], ["hover", 10, 0, 1], ["hover", 10, 0, 2]]), [True, False, False])

    def test_hover_right_after_folding_does_not_reopen(self):
        c = self.js("strip_consts")
        self.assertGreaterEqual(c["quiet"], 0.5)
        r = self.js("may_open", [["hover", 100.2, 100, 0], ["hover", 100 + c["quiet"], 100, 0]])
        self.assertEqual(r, [False, True])

    def test_hover_must_rest_a_moment(self):
        """지나가다 스친 것은 안 펼친다 — 올려 둔 시간이 0.3초는 넘어야 한다."""
        c = self.js("strip_consts")
        self.assertGreaterEqual(c["hover"], 0.3)
        self.assertLessEqual(c["hover"], 1.0, "너무 길면 다시 부르기가 느려진다")

    def test_unknown_ways_do_not_open(self):
        self.assertEqual(self.js("may_open", [["", 10, 0, 0], ["key", 10, 0, 0], [None, 10, 0, 0]]), [False, False, False])


def _glow_doc(glow):
    return json.dumps({"meta": {"sig": "aaaa000000000009", "glow": glow}, "trees": []}, ensure_ascii=False, sort_keys=True)


class EdgeStripWaitColor(_JS):
    """접힌 띠는 평소 회색, 답 기다림이 하나라도 있으면 파랑(원님 「띠 색만 파랑색으로 (dock 아이콘 색상)」)."""

    def test_answer_waiting_anywhere_turns_it_blue(self):
        r = self.js("waiting", [_glow_doc({"rows": {"IT-3": "w"}, "tabs": {}}),
                                _glow_doc({"rows": {"IT-1": "a"}, "tabs": {"k2": {"w": 1}}}),
                                _glow_doc({"rows": {"IT-1": "a", "IT-2": "b"}, "tabs": {"k2": {"a": 2, "w": 0}}}),
                                _glow_doc(None), _glow_doc({}), json.dumps({"meta": {}}), "{깨진", ""])
        self.assertEqual(r, [True, True, False, False, False, False, False, False])

    def test_blue_is_the_icon_background(self):
        import re
        c = self.js("strip_consts")
        with open(os.path.join(PLUGIN, "window", "issue_window_icon.svg"), encoding="utf-8") as fh:
            svg = fh.read()
        first_fill = re.search(r'<path[^>]*fill="(#[0-9A-Fa-f]{6})"', svg).group(1)
        self.assertEqual(c["blue"].upper(), first_fill.upper())
        self.assertEqual(c["blue"].upper(), "#0071E3")


# ── 띠 테두리 대비(2026-12-14 실측: 파랑 띠와 짙은 남색 바탕화면 대비 1.9~2.2:1 · 회색이어도 2.1:1 → 띠를 못 찾음) ──
def _lum(rgb):
    """WCAG 상대 밝기(sRGB 0~255)."""
    def ch(v):
        v = v / 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _rgb(hexcolor):
    return tuple(int(hexcolor[i:i + 2], 16) for i in (1, 3, 5))


# 바탕 셋: 흰 바탕 · 검은 바탕 · 2026-12-14 이 맥 바탕화면의 띠 둘레 실측(짙은 남색 · 진단 보고의 픽셀 값)
BACKGROUNDS = {"white": (255, 255, 255), "black": (0, 0, 0), "navy": (57, 85, 124)}


class EdgeStripRings(_JS):
    """띠 둘레에 바깥 어두운 줄 + 안쪽 흰 줄을 두른다. 어떤 바탕이든 둘 중 하나는 바탕과 3:1 이상 — 채움색(파랑·회색)은 그대로."""

    def rings(self, w=12, h=120):
        return self.js("strip_rings", [w, h])

    def test_a_dark_outer_line_and_a_light_inner_line(self):
        r = self.rings()["rings"]
        self.assertEqual(len(r), 2, r)
        (w_out, c_out), (w_in, c_in) = r
        self.assertLess(_lum(_rgb(c_out)), 0.05, "바깥 줄은 어두운 색(밝은 바탕용)")
        self.assertGreater(_lum(_rgb(c_in)), 0.9, "안쪽 줄은 밝은 색(어두운·파란 바탕용)")
        for width in (w_out, w_in):
            self.assertEqual(width, int(width), "점 경계에 맞춰야 흐려지지 않는다")
            self.assertGreaterEqual(width, 1)
        self.assertLessEqual(w_out + w_in, 3, "12pt 띠에서 채움색 자리가 6pt 는 남아야 한다")

    def test_lines_cover_the_border_once_and_leave_the_middle_to_the_fill(self):
        for w, h in ((12, 120), (12, 60), (8, 40)):
            got = self.rings(w, h)
            grid = [[[] for _ in range(w)] for _ in range(h)]
            for x, y, rw, rh, col in got["rects"]:
                for yy in range(int(y), int(y + rh)):
                    for xx in range(int(x), int(x + rw)):
                        grid[yy][xx].append(col)
            band = 0
            for width, col in got["rings"]:
                for yy in range(h):
                    for xx in range(w):
                        d = min(xx, yy, w - 1 - xx, h - 1 - yy)
                        if band <= d < band + width:
                            self.assertEqual(grid[yy][xx], [col], (w, h, xx, yy))
                band += width
            for yy in range(h):
                for xx in range(w):
                    if min(xx, yy, w - 1 - xx, h - 1 - yy) >= band:
                        self.assertEqual(grid[yy][xx], [], "가운데는 비워 채움색(창 바탕색)이 보인다 %r" % ((w, h, xx, yy),))

    def test_every_background_meets_3_to_1_with_one_of_the_lines(self):
        cols = [_rgb(c) for _, c in self.rings()["rings"]]
        for name, bg in BACKGROUNDS.items():
            self.assertGreaterEqual(max(contrast(c, bg) for c in cols), 3.0, name)
        steps = range(0, 256, 17)
        for bg in [(v, v, v) for v in range(256)] + [(r, g, b) for r in steps for g in steps for b in steps]:
            self.assertGreaterEqual(max(contrast(c, bg) for c in cols), 3.0, bg)

    def test_the_old_strip_failed_the_navy_desktop(self):
        """고치기 전 모습(채움색만)이 실측 바탕에서 3:1 에 못 미쳤다는 것을 숫자로 남긴다 — 테두리가 없어지면 다시 이 값이 된다."""
        self.assertLess(contrast(_rgb("#0071E3"), BACKGROUNDS["navy"]), 3.0)
        grey = tuple(round(v * 255) for v in (0.55, 0.57, 0.60))
        self.assertLess(contrast(grey, BACKGROUNDS["navy"]), 3.0)


@unittest.skipUnless(os.path.exists(OSASCRIPT), "맥 기본 JavaScript(osascript)가 없는 기계")
class StripRingDrawing(unittest.TestCase):
    """띠 테두리 그림을 실제 맥 그리기(NSImage)로 그려 픽셀을 읽는다 — 창은 만들지 않는다(화면에 아무것도 안 뜬다).
    판단 덩어리의 stripRings 만 맞고 그리는 쪽이 색·자리를 틀리면(예: 색 이름 오타 · 위아래 뒤집힘) 여기서 잡힌다."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = support.tmpdir("iw-ring-")
        core = cut(JS_FILE, "⟦창 판단 시작⟧", "⟦창 판단 끝⟧")
        draw = cut(JS_FILE, "⟦띠 그림 시작⟧", "⟦띠 그림 끝⟧")
        cls.draw_src = draw
        cls.prog = os.path.join(cls.tmp, "ring.js")
        with open(cls.prog, "w", encoding="utf-8") as fh:
            fh.write("ObjC.import('Cocoa');\n" + core + "\n" + draw + "\n" + RING_DRIVER)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def sample(self, points):
        r = subprocess.run([OSASCRIPT, "-l", "JavaScript", self.prog, json.dumps(points)], capture_output=True, text=True,
                           encoding="utf-8", timeout=90)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_drawing_block_makes_no_window(self):
        for word in ("NSPanel", "NSWindow", "orderFront", "setFrame"):
            self.assertNotIn(word, self.draw_src)

    def test_pixels_have_the_lines_and_a_clear_middle(self):
        # 점(pt · 아래가 0): 바깥 줄 · 안쪽 줄 · 가운데 · 위 바깥 줄 · 위 안쪽 줄 · 오른쪽 바깥 줄
        got = self.sample([[0.5, 60], [2, 60], [6, 60], [6, 119.5], [6, 118], [11.5, 60]])
        outer, inner, mid, top_outer, top_inner, right_outer = got["px"]
        self.assertEqual(got["size"], [12, 120])
        for px in (outer, inner, top_outer, top_inner, right_outer):
            self.assertEqual(px[3], 255, got)
        self.assertEqual(mid[3], 0, "가운데는 투명 — 창 바탕색(파랑·회색 채움)이 그대로 보인다")
        self.assertLess(_lum(outer), 0.05, outer)
        self.assertLess(_lum(top_outer), 0.05, top_outer)
        self.assertLess(_lum(right_outer), 0.05, right_outer)
        self.assertGreater(_lum(inner), 0.9, inner)
        self.assertGreater(_lum(top_inner), 0.9, top_inner)
        for name, bg in BACKGROUNDS.items():
            self.assertGreaterEqual(max(contrast(outer, bg), contrast(inner, bg)), 3.0, (name, outer, inner))


@unittest.skipUnless(os.path.exists(OSASCRIPT), "맥 기본 JavaScript(osascript)가 없는 기계")
class MenuIconDrawing(unittest.TestCase):
    """메뉴 막대 아이콘을 실제 맥 그리기로 그려 픽셀을 읽는다(창도 메뉴 막대 항목도 만들지 않는다).
    템플릿 그림(맥이 밝은·어두운 메뉴 막대와 눌림 색에 맞춰 칠함) · 1배·2배 화소 두 벌 · 아이콘 C 모양(창 머리 띠 · 창 안 빈칸 · 밀린 판 · 틈)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = support.tmpdir("iw-menuicon-")
        core = cut(JS_FILE, "⟦창 판단 시작⟧", "⟦창 판단 끝⟧")
        draw = cut(JS_FILE, "⟦메뉴 막대 그림 시작⟧", "⟦메뉴 막대 그림 끝⟧")
        cls.draw_src = draw
        cls.prog = os.path.join(cls.tmp, "menuicon.js")
        with open(cls.prog, "w", encoding="utf-8") as fh:
            fh.write("ObjC.import('Cocoa');\n" + core + "\n" + draw + "\n" + MENU_ICON_DRIVER)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def sample(self, dot, points, blue=False):
        r = subprocess.run([OSASCRIPT, "-l", "JavaScript", self.prog, json.dumps({"dot": dot, "points": points, "blue": blue})], capture_output=True,
                           text=True, encoding="utf-8", timeout=90)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_drawing_block_makes_no_window_or_menu_item(self):
        for word in ("NSPanel", "NSWindow", "orderFront", "NSStatusBar", "statusItem"):
            self.assertNotIn(word, self.draw_src)

    def test_template_image_in_two_pixel_densities(self):
        g = self.sample(False, [])
        self.assertTrue(g["template"], "템플릿이라야 밝은·어두운 메뉴 막대에서 맥이 색을 맞춘다")
        self.assertEqual(g["size"], [18, 18])
        self.assertEqual(sorted(g["pixels"]), [18, 36])

    def test_waiting_icon_is_a_blue_colour_picture_not_a_template(self):
        """가안: 답 기다림 그림은 템플릿이 아니다(맥이 칠하지 않고 색 그대로) · 같은 모양을 #0071E3 로 칠함 · 1배·2배 두 벌 · 평소 그림은 템플릿 흑백."""
        pts = [[8, 2.5], [16, 10], [15, 3]]
        for d in (False, True):
            g = self.sample(d, pts, blue=True)
            self.assertFalse(g["template"], "파란 그림이 템플릿이면 맥이 흑백으로 칠해 버린다")
            self.assertEqual(sorted(g["pixels"]), [18, 36])
            for scale in g["alpha"]:
                head_a, plate_a = g["alpha"][scale][:2]
                self.assertGreater(head_a, 0.9)
                self.assertGreater(plate_a, 0.9)
                for px in g["rgb"][scale][:2]:
                    self.assertTrue(all(abs(a - b) <= 3 for a, b in zip(px, (0x00, 0x71, 0xE3))), (d, scale, px))
            if d:
                self.assertGreater(g["alpha"]["2"][2], 0.9, "점 아이콘도 파랑")
                self.assertTrue(all(abs(a - b) <= 3 for a, b in zip(g["rgb"]["2"][2], (0x00, 0x71, 0xE3))), g["rgb"]["2"][2])
            self.assertTrue(self.sample(d, pts, blue=False)["template"])

    def test_waiting_icon_window_inside_has_no_hole(self):
        """창 안쪽 빈칸은 흰 테두리 1pt 로 다 덮이지 않아, 둘째·셋째 줄 점 사이 왼쪽에 막대 바탕이 비쳤다(0.11.3 첫 판 · 어두운 막대에서 검은 쐐기).
        답 기다림 그림은 창 안쪽을 흰색으로 채운다(Dock 그림 C 처럼 흰 창 안에 파란 나무) · 평소 흑백 그림은 그대로 비어 있다 · 점 아이콘도 같다."""
        pts = [[4.2, 10.6], [3.5, 11.5]]       # 그 빈틈 · 창 안 왼쪽 아래(1배·2배 화소가 모양 경계에 안 걸리는 자리)
        for d in (False, True):
            g = self.sample(d, pts, blue=True)
            plain = self.sample(d, pts, blue=False)
            for scale in g["alpha"]:
                for i, (a, px) in enumerate(zip(g["alpha"][scale], g["rgb"][scale])):
                    self.assertGreater(a, 0.9, ("창 안에 빈틈", d, scale, pts[i], a))
                    white = all(v >= 245 for v in px)
                    blue = all(abs(v - w) <= 3 for v, w in zip(px, (0x00, 0x71, 0xE3)))
                    self.assertTrue(white or blue, ("창 안이 흰색·파랑이 아님", d, scale, pts[i], px))
                self.assertLess(plain["alpha"][scale][0], 0.1, ("평소 그림 창 안은 비어 있어야", d, scale))

    def test_waiting_icon_has_a_white_border(self):
        """0.11.3(사용자 결정 「4번으로 할게」): 파란 그림 둘레에 흰 테두리 1pt — 반투명 메뉴 막대가 남색·파란 바탕화면을 비치면 파랑만으로는
        막대와 대비 1.18:1 로 묻혔다(2026-12-14 사용자 화면 실측). 그림 바로 바깥 화소가 흰색 · 평소(흑백) 그림에는 테두리가 없다 · 점 아이콘도 같다.
        흰색을 파랑 위에 덮으면(순서 뒤집힘) 그림 안쪽이 하얘진다 — 위 시험이 안쪽 파랑을 지킨다."""
        # 점(pt · 위에서 잼): 창 왼쪽 바로 바깥 · 창 위 바로 바깥 · 창과 판 사이 틈 · 판 아래 바로 바깥(판 끝 17)
        pts = [[0.5, 8], [8, 0.5], [14.5, 10], [10, 17.5]]
        for d in (False, True):
            g = self.sample(d, pts, blue=True)
            plain = self.sample(d, pts, blue=False)
            for scale in g["alpha"]:
                for i, (a, px) in enumerate(zip(g["alpha"][scale], g["rgb"][scale])):
                    self.assertGreater(a, 0.9, ("테두리 화소가 비었음", d, scale, pts[i], a))
                    self.assertTrue(all(v >= 245 for v in px), ("테두리 화소가 흰색이 아님", d, scale, pts[i], px))
                for i, a in enumerate(plain["alpha"][scale]):
                    self.assertLess(a, 0.1, ("평소 그림에 테두리가 생김", d, scale, pts[i], a))

    def test_pixels_look_like_the_floating_window(self):
        # 점(pt · 위에서 잼): 창 머리 띠 · 창 안 빈칸(줄 사이) · 밀린 판(오른쪽 아래 L) · 창과 판 사이 틈 · 점 자리
        pts = [[8, 2.5], [3.5, 10.8], [16, 10], [14.5, 10], [15, 3]]
        for d in (False, True):
            g = self.sample(d, pts)
            for scale, alphas in g["alpha"].items():
                head, inside, plate, gap, badge = alphas
                self.assertGreater(head, 0.9, (d, scale, alphas))
                self.assertLess(inside, 0.1, (d, scale, alphas))
                self.assertGreater(plate, 0.9, (d, scale, alphas))
                self.assertLess(gap, 0.1, (d, scale, alphas))
                if d:
                    self.assertGreater(badge, 0.9, ("점", scale, alphas))
                else:
                    self.assertLess(badge, 0.1, ("점 없음", scale, alphas))


MENU_ICON_DRIVER = r"""
function run(argv) {
  var a = JSON.parse(argv[0]), img = menuIconImage(a.dot, !!a.blue), reps = img.representations, out = {alpha: {}, pixels: [], rgb: {}};
  for (var i = 0; i < reps.count; i++) {
    var r = reps.objectAtIndex(i), k = r.pixelsWide / img.size.width;
    out.pixels.push(Number(r.pixelsWide));
    out.alpha[String(k)] = a.points.map(function (p) { return r.colorAtXY(Math.floor(p[0] * k), Math.floor(p[1] * k)).alphaComponent; });
    out.rgb[String(k)] = a.points.map(function (p) {
      var c = r.colorAtXY(Math.floor(p[0] * k), Math.floor(p[1] * k)).colorUsingColorSpace($.NSColorSpace.sRGBColorSpace);
      return (c && !c.isNil()) ? [c.redComponent, c.greenComponent, c.blueComponent].map(function (v) { return Math.round(v * 255); }) : null;
    });
  }
  out.template = !!img.isTemplate;
  out.size = [img.size.width, img.size.height];
  return JSON.stringify(out);
}
"""


RING_DRIVER = r"""
function run(argv) {
  var img = stripRingImage(STRIP_W, STRIP_H), pts = JSON.parse(argv[0]);
  var rep = $.NSBitmapImageRep.imageRepWithData(img.TIFFRepresentation), k = rep.pixelsWide / img.size.width;
  var px = pts.map(function (p) {
    var c = rep.colorAtXY(Math.floor(p[0] * k), rep.pixelsHigh - 1 - Math.floor(p[1] * k));
    var s = c.colorUsingColorSpace($.NSColorSpace.sRGBColorSpace);
    if (!s || s.isNil()) return [0, 0, 0, Math.round(c.alphaComponent * 255)];
    return [s.redComponent, s.greenComponent, s.blueComponent, s.alphaComponent].map(function (v) { return Math.round(v * 255); });
  });
  return JSON.stringify({size: [img.size.width, img.size.height], px: px});
}
"""


class EdgeStripFly(_JS):
    """노란 단추로 접을 때 창 자리에서 띠 자리로 줄어드는 짧은 움직임(2026-12-14: 띠가 창에서 약 1,560pt 떨어진 끝에 생겨 창이 사라진 줄 앎)."""

    def test_frames_go_from_the_window_to_the_strip_and_shrink(self):
        frm, to = [2054, 1848, 340, 904], [3956, 2632, 12, 120]
        c = self.js("fly", {"from": frm, "to": to, "steps": 12})
        f = c["frames"]
        self.assertEqual(len(f), 12)
        self.assertEqual(f[-1], to, "마지막은 띠 자리 그대로")
        for a, b in zip([frm] + f, f):
            self.assertLessEqual(b[2], a[2] + 1e-9)
            self.assertLessEqual(b[3], a[3] + 1e-9)
            self.assertGreaterEqual(b[0], a[0] - 1e-9, "띠 쪽으로만 간다")
        self.assertGreater(f[0][2], to[2], "첫 차례는 아직 창 크기 쪽")

    def test_short_enough_not_to_wait_for(self):
        c = self.js("fly", {"from": [0, 0, 340, 500], "to": [1500, 0, 12, 120], "steps": 1})
        self.assertTrue(0.15 <= c["s"] <= 0.4, c["s"])
        self.assertGreaterEqual(c["steps"], 6)
        self.assertGreaterEqual(c["s"] / c["steps"], 1 / 61.0, "화면 갱신보다 잘게 쪼개지 않는다")
        self.assertEqual(c["frames"], [[1500, 0, 12, 120]])

    def test_bad_frames_make_no_motion(self):
        for frm in (None, [1, 2], ["a", 1, 2, 3], [1, 2, None, 4]):
            self.assertEqual(self.js("fly", {"from": frm, "to": [0, 0, 12, 120], "steps": 12})["frames"], [], frm)
        self.assertEqual(self.js("fly", {"from": [0, 0, 340, 500], "to": [0, 0, 12, 120], "steps": 0})["frames"], [])


class MenuBarItem(_JS):
    """메뉴 막대 「이슈」(2026-12-14 사용자 결정 「나」 — 노란 단추는 띠로 접고 메뉴 막대에도 「이슈」를 늘 둔다).
    누르면 접혀 있거나 숨어 있으면 펴고 · 펴져 있으면 띠로 접는다 · 답 기다림이면 「이슈 ●N」(N = 자료 입구가 센 meta.glow.waits) ·
    창이 여럿이어도 한 맥에 「이슈」 하나(가장 작은 창 번호가 주인 · 서로 「여기 있음」을 알린다)."""

    def menu(self, **kw):
        return self.js("menu", kw)

    def test_icon_with_the_number_beside_it_and_a_spoken_name(self):
        """0.11.2(사용자 요청 「메뉴 막대에도 이슈 말고 아이콘 형태로」): 평소 아이콘만 · 답 기다림이면 아이콘 옆 숫자(자료 입구의 수) ·
        수가 없는 옛 자료면 점 달린 아이콘 · 읽어 주기 이름·풍선 글 「이슈 추적기」(답 기다림이면 「이슈 추적기 · 답 기다림 N건」)."""
        r = self.menu(looks=[[0, False], [2, True], [None, True], [None, False], [1.7, True], ["3", True], [-1, False], [0, True]])["looks"]
        plain = {"dot": False, "title": "", "label": "이슈 추적기"}
        dot = {"dot": True, "title": "", "label": "이슈 추적기 · 답 기다림"}
        got = [{k: o[k] for k in ("dot", "title", "label")} for o in r]
        self.assertEqual(got, [plain, {"dot": False, "title": "2", "label": "이슈 추적기 · 답 기다림 2건"}, dot, plain,
                               {"dot": False, "title": "1", "label": "이슈 추적기 · 답 기다림 1건"}, dot, plain, dot])
        self.assertEqual(len({o["key"] for o in r}), 4, "모양이 같으면 같은 열쇠(다시 그리지 않음)")

    def test_waiting_turns_the_icon_blue_and_back(self):
        """가안(사용자 결정 「가 안으로 가자」): 평소 흑백(템플릿) · 답 기다림일 때만 아이콘이 파랑(띠 파랑과 같은 뜻 · 수 없는 옛 자료의 점 아이콘도) ·
        옆 숫자 글자색은 맥 기본 그대로. 답 기다림 → 평소로 바뀌면 열쇠가 달라져 그림을 다시 단다(파랑이 남지 않음)."""
        r = self.menu(looks=[[0, False], [2, True], [None, True], [0, False], [None, False], [3, False]])["looks"]
        self.assertEqual([o["blue"] for o in r], [False, True, True, False, False, True])
        self.assertNotEqual(r[1]["key"], r[3]["key"], "파랑 → 평소로 돌아오면 다른 모양")
        self.assertEqual(r[0]["key"], r[3]["key"])

    def test_icon_shape_fits_the_menu_bar_and_the_dot_only_adds(self):
        c = self.menu()["icon"]
        self.assertTrue(16 <= c["pt"] <= 18, "메뉴 막대 그림 높이 16~18pt")
        for ops in (c["plain"], c["dot"]):
            for op in ops:
                x, y, w, h = op[2]
                self.assertTrue(0 <= x and 0 <= y and x + w <= c["pt"] and y + h <= c["pt"] or op[0] == "clear", op)
                self.assertIn(op[0], ("fill", "clear"))
                self.assertIn(op[1], ("rrect", "oval"))
        self.assertEqual(c["dot"][:len(c["plain"])], c["plain"], "점 달린 그림 = 평소 그림 + 점")
        self.assertGreater(len(c["dot"]), len(c["plain"]))
        self.assertEqual(sum(1 for op in c["plain"] if op[:2] == ["fill", "oval"]), 3, "창 안 3단 나무의 점 셋(아이콘 C)")

    def test_white_border_fits_the_picture(self):
        """답 기다림 그림의 흰 테두리(칠한 모양 둘레 1pt)가 18pt 틀 안에 다 들어간다 — 점 아이콘의 점이 오른쪽 위로 0.5pt 삐져 테두리가 잘렸다(0.11.3 첫 판)."""
        c = self.menu()["icon"]
        for ops in (c["plain"], c["dot"]):
            for op in ops:
                if op[0] != "fill":
                    continue
                x, y, w, h = op[2]
                self.assertTrue(x - 1 >= 0 and y - 1 >= 0 and x + w + 1 <= c["pt"] and y + h + 1 <= c["pt"], ("테두리가 틀 밖", op))
        win = self.menu()["window"]
        self.assertIn(["fill", "rrect", win[:4], win[4]], c["plain"], "창 자리는 한 곳(menuIconWindow)에서 정한다")

    def test_click_opens_a_hidden_window_and_folds_a_shown_one(self):
        r = self.menu(actions=[{"collapsed": True, "mini": False, "visible": False}, {"collapsed": False, "mini": True, "visible": False},
                               {"collapsed": False, "mini": False, "visible": False}, {"collapsed": False, "mini": False, "visible": True},
                               None])["actions"]
        self.assertEqual(r, ["show", "show", "show", "fold", "show"])

    def test_one_item_per_mac_smallest_live_window_number_owns_it(self):
        c = self.menu()["consts"]
        now = 1000
        r = self.menu(owners=[[100, {}, now], [100, {"90": now - 1}, now], [100, {"90": now - c["ttl"] - 1}, now],
                              [100, {"110": now - 1}, now], [100, {"0": now, "-5": now, "abc": now, "100": now}, now],
                              [100, {"90": now - c["here"]}, now], [100, None, now]])["owners"]
        self.assertEqual(r, [True, False, True, True, True, False, True])

    def test_timing_numbers(self):
        c = self.menu()["consts"]
        self.assertTrue(1 <= c["here"] <= 10, c)
        self.assertGreaterEqual(c["ttl"], 2 * c["here"] + 1, "알림 두 번을 놓쳐도 주인이 바뀌지 않는다")
        self.assertTrue(0 < c["settle"] <= 2, "처음 뜬 창은 잠깐 다른 창의 답을 듣고 나서 「이슈」를 둘지 정한다")

    def test_notes_are_read_strictly(self):
        r = self.menu(notes=["here:123", "who:5", "bye:7", "show:9", "fold:9", "x:1", "here:abc", "", None, "here:0", "here:12:3",
                             "here:-4"])["notes"]
        self.assertEqual(r[:5], [{"op": "here", "pid": 123}, {"op": "who", "pid": 5}, {"op": "bye", "pid": 7},
                                 {"op": "show", "pid": 9}, {"op": "fold", "pid": 9}])
        self.assertEqual(r[5:], [None] * 7)

    def test_number_comes_from_the_feed_and_agrees_with_waiting(self):
        r = self.menu(glows=[_glow_doc({"rows": {"IT-3": "w"}, "tabs": {}, "waits": 1}),
                             _glow_doc({"rows": {}, "tabs": {"k": {"w": 2}}, "waits": 2}),
                             _glow_doc({"rows": {"IT-1": "a"}, "tabs": {}, "waits": 0}),
                             _glow_doc({"rows": {"IT-3": "w"}, "tabs": {}}),
                             _glow_doc({"rows": {}, "tabs": {}, "waits": "3"}),
                             _glow_doc({"rows": {}, "tabs": {}, "waits": -2}),
                             "{깨진", ""])["glows"]
        self.assertEqual(r, [[True, 1, True], [True, 2, True], [False, 0, False], [True, None, True],
                             [False, None, False], [False, None, False], [False, None, False], [False, None, False]])

    def test_menubar_is_a_way_in_the_move_log(self):
        how = self.menu()["consts"]["how"]
        self.assertIn("menubar", how["hide"])
        self.assertIn("menubar", how["show"])


class MoveLog(_JS):
    """치우기 횟수 기록(이 이슈가 끝났는지 재는 숫자) — 시각·종류·방식만 남긴다."""

    def test_menubar_lines_are_written(self):
        r = self.js("move_lines", [["2026-12-14 10:00:01", "hide", "menubar"], ["2026-12-14 10:00:02", "show", "menubar"]])
        self.assertEqual([json.loads(l)["how"] for l in r], ["menubar", "menubar"])

    def test_a_line_has_only_time_kind_and_way(self):
        r = self.js("move_lines", [["2026-12-10 21:00:01", "hide", "strip"], ["2026-12-10 21:00:02", "hide", "dock"],
                                   ["2026-12-10 21:00:03", "show", "hover"], ["2026-12-10 21:00:04", "show", "click"],
                                   ["2026-12-10 21:00:05", "show", "dock"], ["2026-12-10 21:00:06", "show", "command"]])
        for line in r:
            self.assertEqual(sorted(json.loads(line)), ["at", "how", "kind"])
        self.assertEqual([json.loads(l)["kind"] for l in r[:2]], ["hide", "hide"], "Dock 최소화와 띠로 접기는 같은 「치우기」")

    def test_unknown_kind_or_way_is_not_written(self):
        r = self.js("move_lines", [["2026-12-10 21:00:01", "close", "strip"], ["2026-12-10 21:00:01", "hide", "hover"],
                                   ["2026-12-10 21:00:01", "show", "strip"], [None, "hide", "strip"]])
        self.assertEqual(r, [None, None, None, None])

    def test_small_file_is_left_alone(self):
        text = "".join('{"at":"2026-12-10 21:00:%02d","kind":"hide","how":"strip"}\n' % i for i in range(10))
        self.assertEqual(self.js("trim", {"text": text, "max": 65536}), text)

    def test_big_file_keeps_the_newest_half_on_line_boundaries(self):
        lines = ['{"at":"2026-12-%02d %02d:%02d:00","kind":"%s","how":"%s"}' % (1 + i // 1440, (i // 60) % 24, i % 60,
                 "hide" if i % 2 else "show", "strip" if i % 2 else "hover") for i in range(2000)]
        text = "\n".join(lines) + "\n"
        self.assertGreater(len(text), 65536 // 2)
        out = self.js("trim", {"text": text, "max": 65536 // 2})
        self.assertLessEqual(len(out), 65536 // 4)
        self.assertTrue(out.endswith(lines[-1] + "\n"), "가장 새 줄이 남는다")
        for l in out.splitlines():
            json.loads(l)                                   # 줄 중간에서 자르지 않는다
        self.assertEqual(out.splitlines(), lines[len(lines) - len(out.splitlines()):])


class FocusGiveBack(_JS):
    """처음 뜰 때 원님이 쓰던 앱의 앞자리·글자 입력을 가져가던 결함(2026-12-10 실측)의 판단 — 돌려주는 것은 뜬 직후만."""

    def test_only_right_after_start_and_only_to_another_app(self):
        c = self.js("strip_consts")
        r = self.js("give_back", [[0.1, 500, 900], [c["give"], 500, 900], [c["give"] + 0.5, 500, 900], [0.1, 900, 900],
                                  [0.1, 0, 900], [0.1, -1, 900], [-1, 500, 900]])
        self.assertEqual(r, [True, True, False, False, False, False, False])


class CommandShowKeyGuard(_JS):
    """명령(앞으로 꺼내기)으로 Dock 에서 꺼낸 창이 글자 입력을 가져가던 결함(반증 2026-12-10 ③).
    6aa2e34 는 Dock 에서 펴졌다는 알림 때 한 번만 보고, 그때 입력 자리가 없으면 그냥 지나갔다.
    화면이 열린 상태의 진짜 창 시험(2026-12-11)에서 꺼낸 창이 입력 자리를 가진 채 남았다 — 맥이 그 알림 뒤에 입력 자리를 붙일 수 있다.
    판단(makeKeyGuard)은 꺼낸 뒤 KEY_GUARD_S 동안 입력 자리가 붙을 때마다·정해 둔 차례마다 다시 보고 내려놓는다.
    진짜 창 다리(창을 내렸다 다시 올림)는 EdgeStripLive 4번만 잰다."""

    def run_guard(self, steps):
        return self.js("key_guard", {"steps": steps})

    def test_key_given_after_the_deminiaturize_note_is_dropped(self):
        """6aa2e34 가 놓친 차례: 펴졌다는 알림 때는 입력 자리가 없고, 그 뒤에 맥이 붙인다."""
        r = self.run_guard([["show"], ["mini", True], ["wait", 0.4], ["mini", False], ["deminiaturized"], ["wait", 0.1],
                            ["key"], ["wait", 0.05], ["snap"], ["wait", 3]])
        self.assertEqual(r["snaps"][0]["key"], False, r)
        self.assertEqual((r["key"], r["drops"]), (False, 1), r)

    def test_key_given_without_a_note_is_dropped_by_the_next_look(self):
        c = self.js("key_consts")
        r = self.run_guard([["show"], ["deminiaturized"], ["wait", 0.05], ["keySilent"], ["wait", max(c["again"])], ["snap"], ["wait", 3]])
        self.assertEqual(r["snaps"][0]["key"], False, r)
        self.assertEqual((r["key"], r["drops"]), (False, 1), r)

    def test_key_already_there_at_the_note_is_dropped_at_once(self):
        r = self.run_guard([["show"], ["keySilent"], ["wait", 0.05], ["deminiaturized"], ["snap"], ["wait", 3]])
        self.assertEqual(r["snaps"][0], {"t": 0.05, "key": False, "drops": 1}, r)
        self.assertTrue(any(l.startswith("dropped key after command deminiaturized ok") for l in r["logs"]), r["logs"])

    def test_not_while_still_in_the_dock(self):
        """Dock 에서 펴지는 중(아직 최소화)에는 창을 내렸다 올리지 않고 다음에 다시 본다."""
        r = self.run_guard([["show"], ["mini", True], ["key"], ["wait", 0.5], ["snap"], ["mini", False], ["wait", 3]])
        self.assertEqual(r["snaps"][0]["drops"], 0, r)
        self.assertEqual((r["key"], r["drops"]), (False, 1), r)

    def test_a_click_by_the_person_keeps_typing(self):
        """사람이 창을 눌러 입력 자리를 가지면 지키기를 끝낸다(창 안 Esc · Enter 가 그때부터 창으로 간다)."""
        r = self.run_guard([["show"], ["wait", 0.5], ["deminiaturized"], ["wait", 0.3], ["click"], ["wait", 3]])
        self.assertEqual((r["key"], r["drops"]), (True, 0), r)

    def test_after_the_guard_time_the_window_may_take_typing(self):
        c = self.js("key_consts")
        r = self.run_guard([["show"], ["deminiaturized"], ["wait", c["guard"] + 0.5], ["key"], ["wait", 3]])
        self.assertEqual((r["key"], r["drops"]), (True, 0), r)

    def test_no_command_no_guard(self):
        """Dock 칸을 사람이 눌러 꺼낸 것 · 노란 단추로 접고 편 것 · 창을 누른 것은 지키지 않는다(명령으로 꺼낸 것만)."""
        r = self.run_guard([["deminiaturized"], ["key"], ["wait", 3], ["keySilent"], ["wait", 3]])
        self.assertEqual((r["key"], r["drops"]), (True, 0), r)

    def test_not_while_a_mouse_button_is_held_then_after(self):
        r = self.run_guard([["show"], ["deminiaturized"], ["pressing", True], ["keySilent"], ["wait", 0.7], ["snap"],
                            ["pressing", False], ["wait", 3]])
        self.assertEqual(r["snaps"][0]["drops"], 0, r)
        self.assertEqual((r["key"], r["drops"]), (False, 1), r)

    def test_a_key_that_will_not_go_is_tried_a_few_times_only(self):
        c = self.js("key_consts")
        r = self.run_guard([["show"], ["sticky", True], ["keySilent"], ["deminiaturized"], ["wait", 3]])
        self.assertEqual(r["drops"], c["max"], r)
        self.assertTrue(any("still-key" in l for l in r["logs"]), r["logs"])

    def test_numbers_fit_the_live_check(self):
        """진짜 창 시험 4번은 꺼내라는 알림 뒤 1.8초에 잰다 — 다시 보는 차례가 그 안에 다 들어가야 한다."""
        c = self.js("key_consts")
        self.assertTrue(0 < c["guard"] <= 2.5, c)
        self.assertTrue(all(0 < s < c["guard"] for s in c["again"]), c)
        self.assertLess(max(c["again"]), 1.8, c)
        self.assertTrue(0 < c["retry"] < 1, c)
        self.assertGreaterEqual(c["max"], 2, c)



class EdgeStripFlow(_JS):
    """띠를 실제로 접고 펴는 흐름(반증 2026-12-10 K2 — 전에는 「줄이 글자 그대로 있나」만 봐서 펴기를 막아도 시험이 통과했다).
    창 쪽의 판단은 makeEdge 한곳에 있고, 진짜 창은 그 판단이 부르는 다리(창 숨기기·보이기·띠 놓기)만 갖는다."""

    def run_edge(self, steps, **kw):
        a = {"steps": steps}
        a.update(kw)
        return self.js("edge", a)

    def test_fold_hides_the_window_shows_the_strip_and_counts_once(self):
        r = self.run_edge([["collapse", "yellow"], ["collapse", "yellow"]])
        c = r["calls"]
        self.assertTrue(r["collapsed"])
        for want in ("hidePanel", "showStrip", "saveFrame:1100,300,340,500", "ret:collapse:true", "ret:collapse:false"):
            self.assertIn(want, c)
        self.assertEqual(c.count("note:hide:strip"), 1, "두 번 눌러도 치우기는 한 번")
        self.assertLess(c.index("saveFrame:1100,300,340,500"), c.index("hidePanel"), "창 크기를 숨기기 전에 적는다(띠 크기 아님)")

    def test_click_opens_and_the_window_is_shown(self):
        r = self.run_edge([["collapse", "y"], ["wait", 0.05], ["click", None]])
        self.assertFalse(r["collapsed"])
        c = r["calls"]
        for want in ("hideStrip", "showPanel:", "note:show:click", "ret:click:true"):
            self.assertIn(want, c)

    def test_resting_on_the_strip_opens_after_the_hover_time(self):
        c = self.js("strip_consts")
        r = self.run_edge([["collapse", "y"], ["wait", 2], ["hoverIn", None], ["wait", c["hover"] - 0.1], ["snap"],
                           ["wait", 0.2], ["snap"]])
        self.assertEqual([s["collapsed"] for s in r["snaps"]], [True, False])
        self.assertIn("note:show:hover", r["calls"])
        self.assertIn("showPanel:", r["calls"])

    def test_resting_right_after_folding_opens_when_the_quiet_time_ends(self):
        """반증 K1: 접고 0.5초 만에 올려 둔 채 기다리면 영영 안 펴졌다 — 이제 접은 지 1초가 지나는 순간 펴진다(떠났다 올 필요 없음)."""
        c = self.js("strip_consts")
        r = self.run_edge([["collapse", "y"], ["wait", 0.5], ["hoverIn", None], ["wait", c["quiet"] - 0.5 - 0.02], ["snap"],
                           ["wait", 0.3], ["snap"]])
        self.assertEqual([s["collapsed"] for s in r["snaps"]], [True, False], r["calls"])
        self.assertIn("note:show:hover", r["calls"])
        fires = [float(x[5:]) for x in r["calls"] if x.startswith("fire@")]
        self.assertLessEqual(fires[-1], c["quiet"] + 0.1, "1초가 지나고 곧바로")

    def test_leaving_before_the_hover_time_never_opens(self):
        r = self.run_edge([["collapse", "y"], ["wait", 2], ["hoverIn", None], ["wait", 0.1], ["hoverOut", None], ["wait", 3]])
        self.assertTrue(r["collapsed"])
        self.assertNotIn("note:show:hover", r["calls"])

    def test_dragging_something_to_the_edge_waits_until_the_button_is_released(self):
        r = self.run_edge([["collapse", "y"], ["wait", 2], ["buttons", 1], ["hoverIn", None], ["wait", 2], ["snap"],
                           ["buttons", 0], ["wait", 1], ["snap"]])
        self.assertEqual([s["collapsed"] for s in r["snaps"]], [True, False])

    def test_bring_to_front_opens_a_folded_strip_and_is_quiet_when_open(self):
        r = self.run_edge([["collapse", "y"], ["show", None], ["show", None]])
        self.assertFalse(r["collapsed"])
        self.assertEqual(r["calls"].count("note:show:command"), 1)
        self.assertIn("ret:show:true", r["calls"])
        self.assertIn("ret:show:false", r["calls"])

    def test_minimized_or_closing_window_does_not_fold(self):
        r = self.run_edge([["mini", True], ["collapse", "y"], ["mini", False], ["closing", True], ["collapse", "y"]])
        self.assertFalse(r["collapsed"])
        self.assertNotIn("hidePanel", r["calls"])

    def test_hovering_an_open_window_does_nothing(self):
        r = self.run_edge([["hoverIn", None], ["wait", 3]])
        self.assertFalse(any(x.startswith("timer:") for x in r["calls"]))
        self.assertFalse(r["collapsed"])

    def test_removing_a_monitor_moves_the_strip_and_then_the_window_back_on_screen(self):
        r = self.run_edge([["collapse", "y"], ["screensSet", [MAIN]], ["screens", None], ["click", None]],
                          panel=[2600, 400, 400, 600], screens=[MAIN, RIGHT])
        places = [list(map(float, x.split(":")[1].split(","))) for x in r["calls"] if x.startswith("placeStrip:")]
        self.assertEqual(len(places), 2)
        self.assertTrue(_inside(places[0], RIGHT), places[0])
        self.assertTrue(_inside(places[1], MAIN), places[1])
        shown = [x for x in r["calls"] if x.startswith("showPanel:")]
        self.assertEqual(len(shown), 1)
        self.assertNotEqual(shown[0], "showPanel:", "보이지 않는 화면의 창은 옮겨서 보인다")
        self.assertTrue(_inside(r["panel"], MAIN), r["panel"])

    def test_window_already_on_screen_is_not_moved_when_opened(self):
        r = self.run_edge([["collapse", "y"], ["click", None]])
        self.assertIn("showPanel:", r["calls"])
        self.assertEqual(r["panel"], [1100, 300, 340, 500])

    def test_folding_shows_the_way_to_the_strip(self):
        """접은 뒤(띠는 이미 보임) 창 자리 → 띠 자리 움직임을 한 번 — 상태(접힘·기록)는 움직임을 기다리지 않는다."""
        r = self.run_edge([["collapse", "y"]])
        c = r["calls"]
        fly = [x for x in c if x.startswith("fly:")]
        self.assertEqual(fly, ["fly:1100,300,340,500>1500,680,12,120:false"], c)
        self.assertLess(c.index("showStrip"), c.index(fly[0]))
        self.assertLess(c.index("note:hide:strip"), c.index(fly[0]))

    def test_waiting_colour_goes_with_the_motion(self):
        r = self.run_edge([["setWaiting", True], ["collapse", "y"]])
        self.assertTrue(any(x.startswith("fly:") and x.endswith(":true") for x in r["calls"]), r["calls"])

    def test_a_failed_motion_still_folds(self):
        r = self.run_edge([["collapse", "y"], ["click", None]], flyThrows=True)
        c = r["calls"]
        self.assertIn("ret:collapse:true", c)
        self.assertIn("ret:click:true", c)
        self.assertEqual(c.count("note:hide:strip"), 1)

    def test_opening_stops_the_motion_before_the_window_comes_back(self):
        r = self.run_edge([["collapse", "y"], ["wait", 0.1], ["click", None]])
        c = r["calls"]
        self.assertIn("stopFly", c)
        self.assertLess(c.index("stopFly"), c.index("showPanel:"))

    def test_a_refused_fold_has_no_motion(self):
        r = self.run_edge([["mini", True], ["collapse", "y"], ["mini", False], ["closing", True], ["collapse", "y"]])
        self.assertFalse(any(x.startswith("fly:") for x in r["calls"]))

    def test_menubar_fold_and_open_are_logged_as_menubar(self):
        """메뉴 막대로 접기·펴기는 치우기 기록에 방식 menubar 로(띠로 접기 strip · 띠 누르기 click 과 갈린다)."""
        r = self.run_edge([["collapse", "menubar"], ["wait", 2], ["expand", "menubar"], ["collapse", "yellow"]])
        c = r["calls"]
        self.assertEqual([x for x in c if x.startswith("note:")], ["note:hide:menubar", "note:show:menubar", "note:hide:strip"], c)
        self.assertTrue(r["collapsed"])

    def test_waiting_colour_is_painted_only_when_it_changes(self):
        r = self.run_edge([["setWaiting", True], ["setWaiting", True], ["setWaiting", False], ["setWaiting", False]])
        self.assertEqual([x for x in r["calls"] if x.startswith("paint:")], ["paint:true", "paint:false"])

    def test_hover_wait_times(self):
        c = self.js("strip_consts")
        r = self.js("hover_wait", [[0.5, 0, 0], [c["quiet"] + 0.01, 0, 0], [5, 0, 1], [5, 0, 0]])
        self.assertGreater(r[0], 0)
        self.assertLessEqual(r[0], c["quiet"] - 0.5 + 0.1)
        self.assertEqual(r[1], 0)
        self.assertGreater(r[2], 0, "끌고 있는 동안은 기다렸다 다시 본다")
        self.assertEqual(r[3], 0)


@unittest.skipUnless(os.environ.get("ISSUE_TRACKER_LIVE_WINDOW") == "1" and os.path.exists(OSASCRIPT),
                     "진짜 창을 화면에 잠깐 띄우는 시험 — ISSUE_TRACKER_LIVE_WINDOW=1 일 때만(평소 전체 시험은 진짜 창을 안 띄운다)")
class EdgeStripLive(unittest.TestCase):
    """진짜 창(osascript + 웹 보기)을 화면 오른쪽 아래에 띄워 점검 신호(kr.pmcc.issue-window.test)로 잰다. 마우스·키는 흉내 내지 않는다.
    맥 창 다리(창 숨기기·보이기 · Dock 에서 꺼내기)의 결함은 이 시험만 잡는다."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = support.tmpdir("iw-live-")
        cls.root = os.path.join(cls.tmp, "live-proj")
        os.makedirs(cls.root)
        cls.state_dir = os.path.join(cls.tmp, "state")
        os.makedirs(cls.state_dir)
        with open(os.path.join(cls.state_dir, "issue_window.json"), "w", encoding="utf-8") as fh:
            json.dump({"view": "list", "frame": [1540, 40, 360, 320]}, fh)
        cls.fixture = os.path.join(cls.tmp, "doc.json")
        with open(cls.fixture, "w", encoding="utf-8") as fh:
            fh.write(DOCS["a1"])
        cls.out = os.path.join(cls.tmp, "test.log")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER", "PMCC_IW"))}
        env.update({"PMCC_IW_TEST_OUT": cls.out, "PMCC_IW_INTERVAL": "1", "PMCC_IW_DATA_FILE": cls.fixture,
                    "ISSUE_TRACKER_DATA": os.path.join(cls.tmp, "data")})
        cls.p = subprocess.Popen([OSASCRIPT, "-l", "JavaScript", JS_FILE, "--root", cls.root, "--state", cls.state_dir, "--html", HTML_FILE,
                                  "--tree", os.path.join(PLUGIN, "lib", "connect", "feed.py"), "--python", "/usr/bin/python3"],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, start_new_session=True)
        cls.wait_for("ready", 20)

    failed = False

    def run(self, result=None):
        """이 시험이 실패했는지 적어 둔다 — 실패하면 tearDownClass 가 기록을 지우지 않고 남긴다(2026-12-11: 기록이 지워져 실패 원인을 못 가렸다)."""
        bad = len(result.failures) + len(result.errors) if result is not None else 0
        out = super().run(result)
        if result is not None and len(result.failures) + len(result.errors) > bad:
            type(self).failed = True
        return out

    @classmethod
    def tearDownClass(cls):
        if cls.p.poll() is None:
            cls.p.terminate()
            try:
                cls.p.wait(5)
            except subprocess.TimeoutExpired:
                cls.p.kill()
        if cls.failed or os.environ.get("ISSUE_TRACKER_KEEP_TMP") == "1":
            cls.keep_log()
        else:
            shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def keep_log(cls):
        """시험 기록(test.log · state/issue_window.log)을 남기고 자리를 알린다. 상태 줄의 앞 앱 이름은 「시험 창」·「다른 앱」으로만 바꿔 둔다
        (사용자가 쓰던 앱 이름을 기록에 남기지 않는다 · 다른 창의 내용은 처음부터 안 적힌다)."""
        lines = []
        for line in cls.text().splitlines():
            if line.startswith("state "):
                try:
                    s = json.loads(line[6:])
                    s["front"] = "시험 창" if s.get("frontPid") == cls.p.pid else "다른 앱"
                    line = "state " + json.dumps(s, ensure_ascii=False)
                except ValueError:
                    line = "state (읽지 못함)"
            lines.append(line)
        with open(cls.out, "w", encoding="utf-8") as fh:
            fh.write("".join(l + "\n" for l in lines))
        support.keep(cls.tmp)
        sys.stderr.write("\n[EdgeStripLive] 시험 기록을 남김: %s (test.log · state/issue_window.log)\n" % cls.tmp)

    @classmethod
    def text(cls):
        try:
            with open(cls.out, encoding="utf-8") as fh:
                return fh.read()
        except OSError:
            return ""

    @classmethod
    def wait_for(cls, needle, timeout=10, after=0):
        end = time.time() + timeout
        while time.time() < end:
            if needle in cls.text()[after:]:
                return True
            time.sleep(0.05)
        return False

    @classmethod
    def post(cls, name, obj):
        subprocess.run([OSASCRIPT, "-l", "JavaScript", "-e",
                        "ObjC.import('Foundation');$.NSDistributedNotificationCenter.defaultCenter."
                        "postNotificationNameObjectUserInfoDeliverImmediately(%s,$(%s),$.nil,true);" % (json.dumps(name), json.dumps(obj))],
                       capture_output=True, timeout=20)

    def cmd(self, c, wait=0.4):
        self.post("kr.pmcc.issue-window.test", "%d:%s" % (self.p.pid, c))
        time.sleep(wait)

    def state(self):
        n = len(self.text())
        self.cmd("state", 0)
        self.assertTrue(self.wait_for("\nstate ", 5, after=n - 1), "창이 상태를 답하지 않음")
        line = [l for l in self.text()[n - 1:].splitlines() if l.startswith("state ")][-1]
        return json.loads(line[6:])

    def fold(self):
        self.cmd("yellow", 0.6)
        s = self.state()
        self.assertEqual((s["collapsed"], s["panelVisible"], s["stripVisible"]), (True, False, True))

    def opened(self):
        s = self.state()
        self.assertEqual((s["collapsed"], s["panelVisible"], s["stripVisible"]), (False, True, False), s)
        return s

    def test_1_click_opens(self):
        self.fold()
        self.cmd("strip-click", 0.6)
        self.opened()

    def test_2_resting_right_after_folding_opens(self):
        """반증 K1: 접고 0.5초 만에(접은 지 1초 전) 올려 둔 채면 영영 안 펴졌다. 상태를 묻느라 시간을 쓰지 않고 곧바로 올린다."""
        n = len(self.text())
        self.cmd("yellow", 0.5)
        self.assertIn("collapsed side=", self.text()[n:])
        self.cmd("strip-hover", 1.6)
        self.opened()

    def test_3_bring_to_front_opens(self):
        self.fold()
        self.post("kr.pmcc.issue-window.show", self.root)
        time.sleep(0.8)
        self.opened()

    def test_4_out_of_dock_by_command_does_not_take_typing(self):
        """반증 2026-12-10 ③: Dock 에 내린 창을 명령으로 꺼내면 창이 글자 입력을 받는 상태가 됐다."""
        self.cmd("minimize", 1.5)
        self.assertTrue(self.state()["mini"])
        self.post("kr.pmcc.issue-window.show", self.root)
        time.sleep(1.8)
        s = self.opened()
        self.assertFalse(s["mini"])
        keylog = [l for l in self.text().splitlines() if "key" in l and not l.startswith("state ")]
        self.assertFalse(s["panelKey"], "명령으로 꺼낸 창이 글자 입력을 가져감 · 입력 자리 기록: %s" % keylog[-8:])

    def test_5_menubar_item_folds_and_opens(self):
        """메뉴 막대 「이슈」(시험 창은 시험 전용 알림 이름으로 주인을 정해 실제 창과 안 섞인다). 누르기는 흉내 내지 않고 같은 함수를 부른다."""
        self.assertTrue(self.wait_for("menubar own", 5), "시험 창이 메뉴 막대 「이슈」를 두지 않음")
        s = self.state()
        self.assertTrue(s["menu"]["own"], s)
        # 0.11.2: 글자 대신 아이콘(템플릿 그림) · 평소에는 옆 숫자 없음 · 읽어 주기 이름·풍선 글 「이슈 추적기」(시험 자료에는 답 기다림 없음)
        self.assertEqual((s["menu"]["image"], s["menu"]["template"], s["menu"]["title"], s["menu"]["label"], s["menu"]["tip"]),
                         (True, True, "", "이슈 추적기", "이슈 추적기"), s)
        self.assertEqual(s["menu"]["look"], "plain", s)
        self.cmd("menubar", 0.8)
        s = self.state()
        self.assertEqual((s["collapsed"], s["panelVisible"], s["stripVisible"]), (True, False, True), s)
        self.cmd("menubar", 0.8)
        s = self.opened()
        self.assertFalse(s["panelKey"], "메뉴 막대로 편 창이 글자 입력을 가져감")
        with open(os.path.join(self.state_dir, "issue_window_moves.jsonl"), encoding="utf-8") as fh:
            self.assertIn('"how":"menubar"', fh.read())

    def test_6_menubar_icon_turns_blue_while_waiting_and_back(self):
        """가안: 자료에 답 기다림이 생기면 파란 색 그림(템플릿 아님) + 옆 수 · 없어지면 흑백 템플릿으로 돌아온다(시험 자료 파일을 바꿔 넣는다)."""
        self.assertTrue(self.wait_for("menubar own", 5))
        waiting = json.dumps({"finished_trees": [], "meta": {"as_of": "2026-11-30", "sig": "cccc000000000006",
                                                             "counts": {"open": 1, "issues": 1},
                                                             "glow": {"rows": {}, "tabs": {"k": {"w": 2}}, "waits": 2}},
                              "trees": [{"root": "A-1", "nodes": [{"id": "A-1", "title": "지어낸 메인", "state": "진행"}]}]},
                             ensure_ascii=False, sort_keys=True)
        try:
            self.put_fixture(waiting)
            self.assertTrue(self.wait_for("menubar look n2", 6), "답 기다림 자료를 넣었는데 아이콘이 안 바뀜")
            s = self.state()
            self.assertEqual((s["menu"]["template"], s["menu"]["title"], s["menu"]["label"]), (False, "2", "이슈 추적기 · 답 기다림 2건"), s)
        finally:
            n = len(self.text())
            self.put_fixture(DOCS["a1"])
        self.assertTrue(self.wait_for("menubar look plain", 6, after=n), "답 기다림이 없어졌는데 파랑이 남음")
        s = self.state()
        self.assertEqual((s["menu"]["template"], s["menu"]["title"]), (True, ""), s)

    def put_fixture(self, text):
        """시험 자료 파일을 바꿔 넣는다 — 창은 파일 시각이 바뀌면 다시 읽는다(1초 간격 · 같은 초 안이면 못 알아채므로 1.1초 쉬고 쓴다)."""
        time.sleep(1.1)
        with open(self.fixture, "w", encoding="utf-8") as fh:
            fh.write(text)


if __name__ == "__main__":
    unittest.main()
