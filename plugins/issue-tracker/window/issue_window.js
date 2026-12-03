// 이슈 창 — 늘 위에 뜨는 작은 창(340×500). 본 구현 A.
// ★정본은 이 플러그인의 window/ 다(2026-12-01 「이슈 창 넣기」 · PMCC 저장소
//   command-center/sticky/ 의 f6d7422 판을 옮겨 왔다). 바꾼 것: 머리 설명 · --data(창 입구에 줄 기록 자리) · --python ·
//   자료 입구 파일이 사라지면 스스로 닫기(반증 1차 크리티컬 2 · 아래 「입구가 사라지면」).
//
// 맥 기본 도구만 쓴다: osascript(JavaScript) + AppKit 창(NSPanel) + 웹 보기(WKWebView). 설치할 것 없음.
// 서버·포트를 쓰지 않는다 — 자료 입구 파이썬(--tree)을 10초마다 부르고, 바뀐 것만 화면에 넣는다.
// 자료 입구는 이슈 추적기 플러그인의 lib/connect/feed.py(「지금 쓰는 프로젝트」를 따라감)이고, PMCC 는 그것을 감싼
// command-center/lib/issue_window_feed.py 를 준다(플러그인이 없거나 실패하면 PMCC 만 · 원님 결정 2026-11-30).
//
// 띄우는 법(보통은 플러그인 lib/window_launch.py 가 띄운다 — 세션 시작 훅 · /issue-tracker:window · 터미널 window):
//   osascript -l JavaScript issue_window.js --root <폴더> [--state <상태 폴더>] [--html <화면>] [--tree <자료 입구>]
//                                          [--data <플러그인 기록 자리>] [--python <파이썬>]
//   (--tree 기본 = <root>/command-center/lib/issue_window_feed.py · 옛 issue_tree.py 를 주면 --state 없이 부른다
//    · --data 를 주면 자료 입구에 --data 로 넘긴다 · --python 기본 = PMCC_IW_PYTHON 또는 /usr/bin/python3)
//
// 하는 일
//   · 창: 늘 위(떠 있는 창 층) · 눌러도 다른 앱의 초점을 빼앗지 않음 · Dock 아이콘 없음 · 모든 데스크톱에 따라옴
//     좌우·위아래·대각선으로 크기를 바꿀 수 있음(최소 340×260 · 최대 = 그 화면의 보이는 영역 · 2026-12-01 원님 개정:
//     확정 14 「창 폭 340 그대로」 → 「대각선, 좌우로도 … 방사형 고리를 크게」) · 바꾼 크기·자리는 0.5초 뒤 저장해 다음에도
//     그대로 연다(창을 강제로 꺼도 남게 — 닫을 때만 적으면 프로그램을 끈 경우 잃는다) · 닫으면 프로그램이 끝난다
//   · 창을 끄는 동안(맥 「끌어서 크기 바꾸기」)에는 화면에 「끄는 중」을 알려 다시 그리기를 미루고, 놓으면 한 번만 그린다 —
//     그 사이 10초 새로 읽기도 쉰다(파이썬을 기다리는 동안 끌기가 멈칫하지 않게)
//   · 제목 막대 오른쪽 「목록 | 방사형」(확정 13) — 고른 보기는 <상태 폴더>/issue_window.json 에 남아 다음에도 그대로
//   · 자료: 10초마다 issue_window_feed.py --if-changed <지난 지문> — 같으면 짧은 답, 바뀌었으면 새 자료 → 화면에 넣는다
//     (「자료가 바뀌면 1분 안에 반영」 · 파이썬이 15초 넘게 안 끝나면 끊고 다음 차례에 다시)
//     ★지문만 바뀌고 내용이 같으면 다시 그리지 않는다 — Mindshare 장부는 이슈와 상관없는 기록으로 2~4초마다 파일 시각이
//       바뀌어(2026-11-30 실측 60초에 19번 · 내용은 24초 동안 같음) 그대로 두면 10초마다 다시 그리며 말풍선이 닫힌다
//     ★화면이 「그렸음」을 알려 온 뒤에야 그 지문을 적는다 — 그리다 실패하면 띠를 띄우고 지난 지문으로 다시 물어 같은 자료를
//       다시 그린다(verifier 2026-11-30: 옛 판은 실패해도 지문을 적어 옛 화면이 띠 없이 남았다)
//     판단은 「⟦창 판단⟧」 덩어리(makeCore) 한곳에 있고 전체 시험(tests/test_issue_window_js.py)이 그 덩어리를 그대로 부른다
//   · 프로젝트 탭: 화면이 {type:'pin', key} 를 보내면 issue_window_feed.py --set-pin 으로 고정·풀기(플러그인 feed.set_pin)
//     → 곧바로 새로 읽는다. 새로 읽는 중에 누르면 끝난 뒤 이어서 한다(파이썬을 겹쳐 띄우지 않게)
//   · 탭 끄기(2026-12-03 ISS-2026-12-03-tracker-tab-hide): 화면이 {type:'close', key, force} 를 보내면 자료 입구 --close-tab 에
//     묻는다(답 = 표준 출력 한 줄 {closed, open}) → PMCC.afterClose 로 돌려준다. 껐으면 곧바로 새로 읽고, 열린 이슈가 남아 끄지 않았으면
//     읽지 않는다(화면이 한 줄로 묻고 「끄기」면 force 로 다시 보낸다). 새로 읽는 중에 누르면 끝난 뒤 이어서 한다
//   · 누르면 복사: 화면이 보낸 이슈 번호를 맥 클립보드에 넣는다
//   · 두 번째로 띄우려 하면(issue_window_launch.py) 알림 'kr.pmcc.issue-window.show' 를 받아 이 창을 앞으로 꺼낸다
//   · <상태 폴더>/issue_window.pid 에 자기 번호를 적고, 닫힐 때 지운다(자기 번호일 때만)
//   · 입구가 사라지면: 자료 입구(--tree) 파일이 두 차례(10초 간격) 연달아 없으면 스스로 닫는다 — 판이 올라 옛 설치 폴더가
//     지워진 창이 「못 읽음」 띠만 띄우고 새 창을 막던 것(반증 1차 크리티컬 2). 알림 'kr.pmcc.issue-window.check-gone' 을
//     받으면 한 번 보고 없으면 닫는다(새 판 켜는 길이 보낸다 · 입구가 살아 있으면 무시). 아무도 이 창을 끄지 않는다 — 스스로 닫는다
//
// 점검용 환경 변수(점검 도구 command-center/tools/issue_window_check.py 만 쓴다 · 보통 실행에는 없음)
//   PMCC_IW_TEST_OUT   이 파일에 일어난 일을 한 줄씩 적는다 — 이것이 있을 때만 아래 시험 신호를 받는다
//   PMCC_IW_APPEARANCE light|dark   창 밝기를 맥 설정 대신 고정(맥 설정을 건드리지 않고 두 모습을 찍으려고)
//   PMCC_IW_PASTEBOARD 이름 붙은 클립보드에 복사(원님 클립보드를 덮지 않으려고)
//   PMCC_IW_EVAL       자료를 넣을 때마다 실행할 점검 JS 파일
//   PMCC_IW_WINID_FILE 창 번호를 적을 파일(그 창만 찍으려고) · PMCC_IW_QUIT_AFTER 몇 초 뒤 닫기(닫기 단추와 같은 길)
//   PMCC_IW_TODAY      기준일 · PMCC_IW_DATA_FILE 나무 자료 파일을 그대로 보인다(과거 자료로 재려고)
//   PMCC_IW_INTERVAL   새로 읽는 간격(초) · PMCC_IW_PYTHON 파이썬 경로(기본 /usr/bin/python3) · PMCC_IW_RM 1 = 움직임 줄이기로 보기
//   PMCC_IW_SNAPSHOT   그림을 다 그린 1.2초 뒤 웹 보기 안쪽만 이 PNG 로 찍는다(화면이 잠겨 창 찍기가 안 될 때의 대안 ·
//                      제목 막대는 안 찍힌다)
//
// ★JXA 함정 두 가지(2026-11-30 실측): ① WKScriptMessageHandler 를 protocols 로 선언하면 「protocol does not
//   exist」로 죽는다 — 선언 없이 메서드만 두면 된다 ② evaluateJavaScript 의 완료 처리기에 null 을 넘기면 WebKit 이
//   그것을 부를 때 프로그램이 죽는다 — 빈 함수를 넘긴다.
ObjC.import('Cocoa');
ObjC.import('WebKit');

var SHOW_NOTE = 'kr.pmcc.issue-window.show';
var CHECK_NOTE = 'kr.pmcc.issue-window.check-gone';     // 새 판 켜는 길이 「입구가 있나 스스로 보라」고 보낸다(lib/window_launch.CHECK_NOTE)
var W0 = 340, H0 = 500, H_MIN = 260;     // W0 = 처음 폭이자 최소 폭(목록 설계 폭) · H0 = 처음 높이 · H_MIN = 최소 높이

function env(k) { var v = $.NSProcessInfo.processInfo.environment.objectForKey(k); return v.isNil() ? '' : ObjC.unwrap(v); }
function nowIso() { var f = $.NSDateFormatter.alloc.init; f.dateFormat = 'yyyy-MM-dd HH:mm:ss'; return ObjC.unwrap(f.stringFromDate($.NSDate.date)); }
function readText(p) {
  var s = $.NSString.stringWithContentsOfFileEncodingError($(p), $.NSUTF8StringEncoding, null);
  return s.isNil() ? null : ObjC.unwrap(s);
}
function writeText(p, text) { return $(text).writeToFileAtomicallyEncodingError($(p), true, $.NSUTF8StringEncoding, null); }
function appendLine(p, line) {
  if (!p) return;
  var fm = $.NSFileManager.defaultManager;
  if (!fm.fileExistsAtPath($(p))) writeText(p, '');
  var h = $.NSFileHandle.fileHandleForWritingAtPath($(p));
  if (h.isNil()) return;
  h.seekToEndOfFile; h.writeData($(line + '\n').dataUsingEncoding($.NSUTF8StringEncoding)); h.closeFile;
}
function fileExists(p) { return $.NSFileManager.defaultManager.fileExistsAtPath($(p)); }
function mtime(p) {
  var a = $.NSFileManager.defaultManager.attributesOfItemAtPathError($(p), null);
  if (a.isNil()) return 0;
  return a.objectForKey($.NSFileModificationDate).timeIntervalSince1970;
}
function jsLiteral(text) { return text.split(String.fromCharCode(0x2028)).join('\\u2028').split(String.fromCharCode(0x2029)).join('\\u2029'); }

function parseArgs(argv) {
  var a = {};
  for (var i = 0; i < argv.length; i++) {
    if (argv[i].indexOf('--') === 0 && i + 1 < argv.length) { a[argv[i].slice(2)] = argv[i + 1]; i++; }
  }
  return a;
}

// ⟦창 판단 시작⟧ ── 맥 창 다리(Objective-C)·파일을 쓰지 않는 판단만 모았다: 언제 읽나 · 받은 자료를 그리나 · 그리기가 실패하면 · 고정 뒤 무엇을 하나.
// 전체 시험(command-center/tests/test_issue_window_js.py)이 이 줄부터 아래 끝 표시 줄까지 잘라 맥 기본 JavaScript
// (osascript · 화면 없이 돈다)로 그대로 불러 시험한다 — 표시를 지우거나 이 사이에 맥 창 다리를 넣지 마라.
//   io.runFeed(지난 지문) → {fixture: 글|null} | {launchError: 글} | {timedOut: true} | {code: 수, err: 글, out: 글}
//   io.setPin(열쇠|null) → 참/거짓 · io.push(자료 글) · io.page(화면에서 돌릴 JS 글) · io.log(글) · io.tlog(글)
//   io.closeTab(열쇠, 참/거짓) → {ok, closed, open(수|null)} | null(실패) — 없는 다리(PMCC 옛 판)면 탭 끄기는 늘 실패로 답한다
function makeCore(io, opt) {
  var S = { lastSig: '', lastBody: '', want: null, busy: false, ready: false, closing: false,
            fails: 0, skip: 0, pendingPin: undefined, pageErr: '', missing: 0, gone: false,     // pendingPin: undefined 없음 · null 풀기 · 글자 열쇠
            pendingClose: null };                                                           // pendingClose: null 없음 · {key, force}
  var READ_FAIL = '이슈를 읽지 못했습니다. 잠시 뒤 다시 읽습니다(자세한 내용은 기록 파일 issue_window.log).';
  var READ_FAIL_SHORT = '이슈를 못 읽음 · 다시 시도 중';
  var DRAW_FAIL = '새 이슈 자료를 화면에 그리지 못했습니다. 다음 차례에 같은 자료로 다시 그립니다(자세한 내용은 기록 파일 issue_window.log).';
  var DRAW_FAIL_SHORT = '새 자료 그리기 실패 · 다시 시도 중';
  function setError(full, short) { io.page('PMCC.setError(' + JSON.stringify(full) + ',' + JSON.stringify(short) + ')'); }
  // 연달아 실패하면 차례를 건너뛴다(2·4… ) — 같은 실패를 10초마다 되풀이하지 않게. 상한은 opt.skipMax(1분 안 반영)
  function backoff() { S.fails++; S.skip = Math.min(Math.pow(2, S.fails), opt.skipMax); }
  function read() {
    var r = io.runFeed(S.lastSig);
    if (r.fixture !== undefined) { if (r.fixture) { io.push(r.fixture); io.tlog('data fixture'); } return; }
    if (r.launchError) { io.log('파이썬을 못 띄움: ' + r.launchError); io.page('PMCC.setError(' + JSON.stringify('이슈를 읽는 프로그램을 띄우지 못했습니다') + ')'); return; }
    if (r.timedOut) { backoff(); io.log('파이썬이 15초 안에 안 끝나 끊음 (다음 ' + S.skip + '차례 쉼)'); setError(READ_FAIL, READ_FAIL_SHORT); return; }
    if (r.code !== 0) {
      backoff();
      io.log('파이썬 실패 rc=' + r.code + ' (연달아 ' + S.fails + '번 · 다음 ' + S.skip + '차례 쉼) ' + String(r.err || '').slice(-400));
      // 띠에는 쉬운 말만(옛 문구는 「AttributeEr…」 같은 오류 이름이 그대로 나갔다 · verifier 2026-11-30) — 자세한 것은 기록 파일에
      setError(READ_FAIL, READ_FAIL_SHORT);
      io.tlog('read-fail rc=' + r.code);
      return;
    }
    if (S.fails) io.page('PMCC.setError(null)');   // 다시 읽혔으면 오류 띠를 내린다(입력이 그대로라 새 그림이 없을 때도)
    S.fails = 0;
    var out = r.out;
    if (!out) { io.log('자료 파일이 비었음'); return; }
    if (out.slice(0, 200).indexOf('"same": true') >= 0) return;
    var mm = /"sig": "([0-9a-f]+)"/.exec(out);
    var sig = mm ? mm[1] : '';
    var body = mm ? out.replace(mm[0], '') : out;   // 첫 "sig" = meta.sig(열쇠 정렬 JSON · 이슈 칸에는 sig 가 없다)
    // ★지문만 바뀌고 내용이 「마지막으로 그린 것」과 같으면 다시 그리지 않는다(Mindshare 장부는 2~4초마다 시각만 바뀐다)
    if (body === S.lastBody) { S.lastSig = sig; io.tlog('data same-content sig=' + sig); return; }
    // ★그렸다고 적는 것은 화면이 「그렸음」(drawn)을 알려 온 뒤다 — 그리다 실패하면 지난 지문으로 다시 물어 같은 자료를 다시 받는다
    S.want = { sig: sig, body: body };
    io.push(out);
    io.tlog('data sig=' + sig);
  }
  // 자료 입구 파일이 사라졌나(옛 판 설치 폴더가 지워짐) — io.feedExists 가 없는 창(PMCC 옛 판 다리)은 보지 않는다
  function feedGone() { return !!io.feedExists && !io.feedExists(); }
  function closeGone() {
    if (S.gone) return;
    S.gone = true;
    io.log('자료 입구 파일이 없어 창을 닫습니다(설치 폴더가 지워진 것으로 봄 · 새 세션이나 /issue-tracker:window 가 새 창을 띄웁니다)');
    io.closeGone();
  }
  function refresh() {
    if (S.busy || !S.ready || S.closing || S.gone) return;
    if (feedGone()) {                                // 한 번 없음은 참는다(파일을 바꿔 끼우는 찰나) · 두 차례 연달아면 닫는다
      S.missing++;
      io.tlog('feed-missing ' + S.missing);
      if (S.missing >= 2) closeGone();
      return;
    }
    S.missing = 0;
    if (S.skip > 0) { S.skip--; return; }
    S.busy = true;
    try { read(); } catch (e) { io.log('새로 읽기 오류: ' + e); } finally { S.busy = false; }
    if (S.pendingPin !== undefined) applyPin();      // 읽는 중에 누른 고정은 끝난 뒤 이어서(파이썬을 겹쳐 띄우지 않게)
    if (S.pendingClose) applyClose();                // 탭 끄기도 같다
  }
  // 프로젝트 탭 끄기 — 자료 입구 --close-tab(io.closeTab) → 결과를 화면에(PMCC.afterClose) → 껐으면 곧바로 새로 읽는다
  function applyClose() {
    if (!S.pendingClose || S.busy || S.closing || !S.ready) return;
    var c = S.pendingClose, r = null;
    S.pendingClose = null;
    S.busy = true;
    try { r = io.closeTab ? io.closeTab(c.key, c.force) : null; } catch (e) { io.log('탭 끄기 오류: ' + e); r = null; } finally { S.busy = false; }
    var ok = !!(r && r.ok), closed = ok && !!r.closed;
    var open = ok && typeof r.open === 'number' && isFinite(r.open) ? r.open : null;
    io.page('PMCC.afterClose(' + JSON.stringify({ ok: ok, key: c.key, closed: closed, open: open }) + ')');
    io.tlog('close ' + (!ok ? 'fail' : closed ? 'done' : 'ask open=' + open) + ' ' + c.key);
    if (closed) { S.skip = 0; refresh(); }           // 끈 탭이 빠진 자료를 곧바로 읽는다
  }
  // 프로젝트 탭 고정·풀기 — 플러그인 feed.set_pin 그대로(io.setPin) → 곧바로 새로 읽는다
  function applyPin() {
    if (S.pendingPin === undefined || S.busy || S.closing || !S.ready) return;
    var key = S.pendingPin, ok = false;
    S.pendingPin = undefined;
    S.busy = true;
    try { ok = !!io.setPin(key); } catch (e) { io.log('고정 오류: ' + e); } finally { S.busy = false; }
    io.page('PMCC.afterPin(' + (ok ? 'true' : 'false') + ',' + JSON.stringify(key) + ')');
    io.tlog('pin ' + (ok ? 'ok' : 'fail') + ' ' + (key || 'auto'));
    S.skip = 0;
    refresh();                                       // 고른 프로젝트를 곧바로 읽는다(그 끝에 밀린 고정이 있으면 이어서)
  }
  return {
    S: S,
    refresh: refresh,
    ready: function () { S.ready = true; S.lastSig = ''; S.lastBody = ''; S.want = null; },
    close: function () { S.closing = true; },
    checkGone: function () { if (S.gone || !feedGone()) return false; closeGone(); return true; },
    requestPin: function (key) {
      S.pendingPin = (typeof key === 'string' && key) ? key : null;
      io.tlog('pin-request ' + (S.pendingPin || 'auto'));
      applyPin();                                    // 새로 읽는 중이면 그 끝(refresh)에서 이어서 한다
    },
    requestClose: function (key, force) {
      if (typeof key !== 'string' || !key) return;
      S.pendingClose = { key: key, force: !!force };
      io.tlog('close-request ' + key + (force ? ' force' : ''));
      applyClose();                                  // 새로 읽는 중이면 그 끝(refresh)에서 이어서 한다
    },
    drawn: function (sig) {
      io.tlog('drawn ' + sig);
      if (S.want && S.want.sig === (sig || '')) { S.lastSig = S.want.sig; S.lastBody = S.want.body; S.want = null; S.pageErr = ''; }
    },
    pageError: function (msg, draw) {
      msg = String(msg);
      if (msg !== S.pageErr) { io.log('화면 오류: ' + msg); S.pageErr = msg; }   // 같은 오류는 기록 파일에 한 번만
      io.tlog('page-error ' + msg);
      if (draw) { S.want = null; setError(DRAW_FAIL, DRAW_FAIL_SHORT); io.tlog('band draw-fail'); }
    }
  };
}

// 저장된 창 크기·자리를 다시 쓸지(2026-12-01 원님 「대각선, 좌우로도」 — 폭도 기억한다). 숫자만 다룬다(맥 좌표 · 아래가 0).
//   saved  [x,y,w,h] 바깥 틀(제목 막대 포함) · 아무 값이나 올 수 있다(손으로 고친 설정 파일)
//   screens [[x,y,w,h]…] 모든 화면의 보이는 영역(메뉴 막대·Dock 뺀 것) · main 처음 자리를 잡을 화면 · minWH · defWH · margin
//   → {frame:[x,y,w,h], how:'saved'(그 자리 그대로·필요하면 그 화면 안으로 줄임) | 'moved'(어느 화면에도 제목 막대가 안 보여
//      오른쪽 위로 옮김 · 크기는 지킴) | 'new'(값이 망가져 처음 크기)}
//   ★제목 막대 한 점(왼쪽 40 · 위 12)이 보이는 화면 안에 있어야 「그 자리」로 본다 — 옛 판 검사 그대로(모니터를 빼면 오른쪽 위로)
function placeFrame(saved, screens, main, minWH, defWH, margin) {
  function topRight(s, w, h) {
    w = Math.max(minWH[0], Math.min(w, s[2] - 2 * margin)); h = Math.max(minWH[1], Math.min(h, s[3] - 2 * margin));
    return [s[0] + s[2] - w - margin, s[1] + s[3] - h - margin, w, h];
  }
  var ok = Array.isArray(saved) && saved.length === 4 &&
           saved.every(function (v) { return typeof v === 'number' && isFinite(v); });
  if (!ok) return { frame: topRight(main, defWH[0], defWH[1]), how: 'new' };
  var x = saved[0], y = saved[1], w = Math.max(minWH[0], saved[2]), h = Math.max(minWH[1], saved[3]);
  var cx = x + 40, cy = y + h - 12, s = null;
  for (var i = 0; i < screens.length && !s; i++) {
    var f = screens[i];
    if (cx >= f[0] && cx <= f[0] + f[2] && cy >= f[1] && cy <= f[1] + f[3]) s = f;
  }
  if (!s) return { frame: topRight(main, w, h), how: 'moved' };
  var w2 = Math.max(minWH[0], Math.min(w, s[2])), h2 = Math.max(minWH[1], Math.min(h, s[3]));
  if (w2 !== w || h2 !== h) {                    // 그 화면보다 컸으면(더 작은 모니터로 바뀜) 줄이고 그 화면 안으로 당긴다
    w = w2; h = h2;
    x = Math.max(s[0], Math.min(x, s[0] + s[2] - w)); y = Math.max(s[1], Math.min(y, s[1] + s[3] - h));
  }
  if (y + h > s[1] + s[3]) y = s[1] + s[3] - h;   // 제목 막대가 화면 위로 삐져나가 있으면 안으로(일부러 아래·옆으로 걸친 자리는 둔다)
  return { frame: [x, y, w, h], how: 'saved' };
}
// ⟦창 판단 끝⟧

function run(argv) {
  var A = parseArgs(argv);
  if (!A.root) throw new Error('--root 가 없습니다');
  var ROOT = A.root.replace(/\/+$/, '');
  var STATE = A.state || (ROOT + '/command-center/state');
  var HTML = A.html || (ROOT + '/command-center/sticky/issue_window.html');
  var TREE = A.tree || (ROOT + '/command-center/lib/issue_window_feed.py');
  var OLD_TREE = /\/issue_tree\.py$/.test(TREE);          // 옛 입구는 --state·--set-pin 을 모른다
  var PY = A.python || env('PMCC_IW_PYTHON') || '/usr/bin/python3';
  var DATA = A.data || '';                                 // 플러그인 기록 자리 — 창 입구가 이 설치본 기록을 읽게(플러그인이 띄울 때)
  var INTERVAL = parseFloat(env('PMCC_IW_INTERVAL') || '10');
  var TEST_OUT = env('PMCC_IW_TEST_OUT');
  var TESTING = !!TEST_OUT;
  var PID_FILE = STATE + '/issue_window.pid';
  var PREF_FILE = STATE + '/issue_window.json';
  var LOG_FILE = STATE + '/issue_window.log';
  var CODES = STATE + '/issue_codes.json';
  var OUT_JSON = STATE + '/.issue_window_tree.json';
  var MY_PID = $.NSProcessInfo.processInfo.processIdentifier;

  function log(msg) { appendLine(LOG_FILE, nowIso() + ' ' + msg); }
  function tlog(msg) { if (TESTING) appendLine(TEST_OUT, msg); }

  $.NSFileManager.defaultManager.createDirectoryAtPathWithIntermediateDirectoriesAttributesError($(STATE), true, $.nil, null);

  // ── 고른 보기·창 자리 기억 ──
  var prefs = { view: 'list' };
  try { var pt = readText(PREF_FILE); if (pt) { var pj = JSON.parse(pt); if (pj && typeof pj === 'object') prefs = pj; } } catch (e) { log('설정 파일을 못 읽음: ' + e); }
  if (prefs.view !== 'list' && prefs.view !== 'radial') prefs.view = 'list';
  function savePrefs() { if (!writeText(PREF_FILE, JSON.stringify(prefs))) log('설정을 못 씀'); }

  var app = $.NSApplication.sharedApplication;
  app.setActivationPolicy($.NSApplicationActivationPolicyAccessory);

  // ── 창 ── 크기·자리는 원님이 바꾼 그대로 다시 연다 — 판단은 위 ⟦창 판단⟧의 placeFrame(시험이 그대로 부른다)
  function visArr(scr) { var f = scr.visibleFrame; return [f.origin.x, f.origin.y, f.size.width, f.size.height]; }
  var screenList = [], allScreens = $.NSScreen.screens;
  for (var si = 0; si < allScreens.count; si++) screenList.push(visArr(allScreens.objectAtIndex(si)));
  var placed = placeFrame(prefs.frame, screenList, visArr($.NSScreen.mainScreen), [W0, H_MIN], [W0, H0], 24);
  var rect = $.NSMakeRect(placed.frame[0], placed.frame[1], placed.frame[2], placed.frame[3]);
  if (placed.how === 'moved') log('저장된 창 자리가 어느 화면에도 안 보여 오른쪽 위로 옮김 ' + JSON.stringify(prefs.frame));
  var mask = $.NSWindowStyleMaskTitled | $.NSWindowStyleMaskClosable | $.NSWindowStyleMaskResizable |
             $.NSWindowStyleMaskMiniaturizable | $.NSWindowStyleMaskUtilityWindow | $.NSWindowStyleMaskNonactivatingPanel;
  var panel = $.NSPanel.alloc.initWithContentRectStyleMaskBackingDefer(rect, mask, $.NSBackingStoreBuffered, false);
  panel.setFrameDisplay(rect, false);                    // 바깥 틀(제목 막대 포함) — 처음이면 340×500
  panel.level = $.NSFloatingWindowLevel;
  panel.title = '이슈';
  panel.hidesOnDeactivate = false;
  panel.floatingPanel = true;
  panel.releasedWhenClosed = false;
  panel.collectionBehavior = $.NSWindowCollectionBehaviorCanJoinAllSpaces | $.NSWindowCollectionBehaviorFullScreenAuxiliary;
  panel.minSize = $.NSMakeSize(W0, H_MIN);
  // 최대 = 창이 있는 화면의 보이는 영역(메뉴 막대·Dock 뺀 것). 다른 모니터로 옮기면 그 화면 크기로 다시 맞춘다(windowDidChangeScreen)
  function fitMax() {
    var scr = panel.screen;
    if (!scr || scr.isNil()) scr = $.NSScreen.mainScreen;
    var f = scr.visibleFrame;
    panel.maxSize = $.NSMakeSize(Math.max(W0, f.size.width), Math.max(H_MIN, f.size.height));
  }
  fitMax();
  var APPEAR = env('PMCC_IW_APPEARANCE');
  if (APPEAR === 'dark') panel.appearance = $.NSAppearance.appearanceNamed($.NSAppearanceNameDarkAqua);
  if (APPEAR === 'light') panel.appearance = $.NSAppearance.appearanceNamed($.NSAppearanceNameAqua);

  var web = null, seg = null, lastDataMtime = 0, task = null;
  var liveResizing = false, saveTimer = null;   // 원님이 창 가장자리를 끄는 중인가 · 크기·자리 저장을 미뤄 둔 시계
  var decoy = null;                 // 점검 전용(다른 창이 앞일 때 누르기)
  // 연달아 실패하면 차례를 건너뛴다(2·4… ) — 같은 실패를 10초마다 되풀이하지 않게. ★다만 고친 뒤 1분 안에는 반영돼야 하므로
  // (쉬는 차례 + 다음 한 차례) × 간격 ≤ 50초가 되게 상한을 둔다(verifier 2026-11-30: 옛 상한 30차례 = 최대 5분).
  var SKIP_MAX = Math.max(0, Math.floor(50 / INTERVAL) - 1);

  function evalJS(js) { if (web) web.evaluateJavaScriptCompletionHandler($(js), function (r, e) {}); }
  function pushData(text) {
    evalJS('PMCC.setData(' + jsLiteral(text) + ')');
    var ev = env('PMCC_IW_EVAL');
    if (ev) { var code = readText(ev); if (code) evalJS(code); }
  }
  function setView(v, byUser) {
    if (v !== 'list' && v !== 'radial') return;
    prefs.view = v; savePrefs();
    if (seg) seg.selectedSegment = (v === 'radial') ? 1 : 0;
    evalJS('PMCC.setView(' + JSON.stringify(v) + ',' + (byUser ? 'true' : 'false') + ')');
    tlog('view ' + v + (byUser ? ' by-user' : ''));
  }

  // 파이썬을 부르되 창은 멈추지 않게 — 끝날 때까지 이벤트를 계속 돌리며 기다린다(최대 15초). 판단은 makeCore 가 한다.
  function runFeed(lastSig) {
    var fixture = env('PMCC_IW_DATA_FILE');
    if (fixture) {
      var m = mtime(fixture), t = null;
      if (m && m !== lastDataMtime) { t = readText(fixture); if (t) lastDataMtime = m; }
      return { fixture: t || null };
    }
    var args = ['-I', '-B', TREE, '--root', ROOT, '--codes', CODES, '--out', OUT_JSON];
    if (!OLD_TREE) args.push('--state', STATE);
    if (DATA) args.push('--data', DATA);
    var today = env('PMCC_IW_TODAY');
    if (today) args.push('--today', today);
    if (lastSig) args.push('--if-changed', lastSig);
    task = $.NSTask.alloc.init;
    task.launchPath = PY;
    task.arguments = $(args);
    var errPipe = $.NSPipe.pipe;
    task.standardError = errPipe;
    task.standardOutput = $.NSFileHandle.fileHandleWithNullDevice;
    try { task.launch; } catch (e) { task = null; return { launchError: String(e) }; }
    var deadline = $.NSDate.dateWithTimeIntervalSinceNow(15);
    var rl = $.NSRunLoop.currentRunLoop;
    while (task.running && Number($.NSDate.date.compare(deadline)) < 0) {
      rl.runModeBeforeDate($.NSDefaultRunLoopMode, $.NSDate.dateWithTimeIntervalSinceNow(0.05));
    }
    if (task.running) { task.terminate; task = null; return { timedOut: true }; }
    var code = task.terminationStatus;
    var etext = ObjC.unwrap($.NSString.alloc.initWithDataEncoding(errPipe.fileHandleForReading.readDataToEndOfFile, $.NSUTF8StringEncoding)) || '';
    task = null;
    return { code: code, err: etext, out: code === 0 ? readText(OUT_JSON) : '' };
  }

  // ── 프로젝트 탭 고정·풀기 ── 플러그인 feed.set_pin 그대로(issue_window_feed.py --set-pin · 따로 띄운 파이썬 -I -B)
  function setPinTask(key) {
    if (OLD_TREE) { log('옛 자료 입구라 고정할 수 없음'); return false; }
    var t = $.NSTask.alloc.init;
    t.launchPath = PY;
    t.arguments = $(['-I', '-B', TREE, '--set-pin', key || 'auto', '--state', STATE]);
    t.standardOutput = $.NSFileHandle.fileHandleWithNullDevice;
    var ep = $.NSPipe.pipe;
    t.standardError = ep;
    try { t.launch; } catch (e) { log('고정 프로그램을 못 띄움: ' + e); return false; }
    var deadline = $.NSDate.dateWithTimeIntervalSinceNow(8);
    var rl = $.NSRunLoop.currentRunLoop;
    while (t.running && Number($.NSDate.date.compare(deadline)) < 0) {
      rl.runModeBeforeDate($.NSDefaultRunLoopMode, $.NSDate.dateWithTimeIntervalSinceNow(0.05));
    }
    if (t.running) { t.terminate; log('고정이 8초 안에 안 끝나 끊음'); return false; }
    if (t.terminationStatus !== 0) {
      var et = ObjC.unwrap($.NSString.alloc.initWithDataEncoding(ep.fileHandleForReading.readDataToEndOfFile, $.NSUTF8StringEncoding)) || '';
      log('고정 실패 rc=' + t.terminationStatus + ' ' + et.slice(-300));
      return false;
    }
    return true;
  }

  // ── 프로젝트 탭 끄기 ── 자료 입구 --close-tab(플러그인 feed.close_tab · 따로 띄운 파이썬 -I -B) → 답 = 표준 출력 한 줄 JSON
  //   열린 이슈를 세느라 대상(GitHub 은 gh)을 한 번 읽으므로 고정보다 길게(25초) 기다린다
  function closeTabTask(key, force) {
    if (OLD_TREE) { log('옛 자료 입구라 탭을 끌 수 없음'); return null; }
    var args = ['-I', '-B', TREE, '--close-tab', key, '--state', STATE];
    if (DATA) args.push('--data', DATA);
    var today = env('PMCC_IW_TODAY');
    if (today) args.push('--today', today);
    if (force) args.push('--force');
    var t = $.NSTask.alloc.init;
    t.launchPath = PY;
    t.arguments = $(args);
    var op = $.NSPipe.pipe, ep = $.NSPipe.pipe;
    t.standardOutput = op;
    t.standardError = ep;
    try { t.launch; } catch (e) { log('탭 끄기 프로그램을 못 띄움: ' + e); return null; }
    var deadline = $.NSDate.dateWithTimeIntervalSinceNow(25);
    var rl = $.NSRunLoop.currentRunLoop;
    while (t.running && Number($.NSDate.date.compare(deadline)) < 0) {
      rl.runModeBeforeDate($.NSDefaultRunLoopMode, $.NSDate.dateWithTimeIntervalSinceNow(0.05));
    }
    if (t.running) { t.terminate; log('탭 끄기가 25초 안에 안 끝나 끊음'); return null; }
    var out = ObjC.unwrap($.NSString.alloc.initWithDataEncoding(op.fileHandleForReading.readDataToEndOfFile, $.NSUTF8StringEncoding)) || '';
    if (t.terminationStatus !== 0) {
      var et = ObjC.unwrap($.NSString.alloc.initWithDataEncoding(ep.fileHandleForReading.readDataToEndOfFile, $.NSUTF8StringEncoding)) || '';
      log('탭 끄기 실패 rc=' + t.terminationStatus + ' ' + et.slice(-300));
      return null;
    }
    try { var j = JSON.parse(out); return { ok: true, closed: !!j.closed, open: j.open }; }
    catch (e) { log('탭 끄기 답을 못 읽음: ' + out.slice(0, 200)); return null; }
  }

  // 판단(언제 읽나 · 그리나 · 실패하면 · 고정 뒤) — 위 「⟦창 판단⟧」 덩어리. 여기서는 맥 창 다리만 꽂는다
  var FIXTURE_MODE = !!env('PMCC_IW_DATA_FILE');        // 과거 자료를 보이는 점검 때는 입구를 보지 않는다
  function feedExists() { return FIXTURE_MODE || fileExists(TREE); }
  function closeGone() { tlog('close gone'); panel.performClose($.nil); }
  var core = makeCore({ runFeed: runFeed, setPin: setPinTask, closeTab: closeTabTask, push: pushData, page: evalJS, log: log, tlog: tlog,
                        feedExists: feedExists, closeGone: closeGone }, { skipMax: SKIP_MAX });
  // 끄는 동안에는 새로 읽기를 쉰다 — runFeed 는 파이썬이 끝날 때까지 기본 모드로 이벤트를 돌리며 기다리는데, 끄는 중(추적 모드)에
  // 그러면 그동안 끌기가 멈칫한다. 쉰 차례는 다음 차례(최대 10초 뒤)에 읽는다
  function refresh() { if (liveResizing) { tlog('refresh held live-resize'); return; } core.refresh(); }

  // ── 크기·자리 저장 ── 바뀔 때마다 0.5초 미뤘다 한 번 쓴다(끄는 동안 연달아 오는 알림을 한 번으로). 닫을 때도 쓴다(finish)
  function frameNow() { var f = panel.frame; return [Math.round(f.origin.x), Math.round(f.origin.y), Math.round(f.size.width), Math.round(f.size.height)]; }
  function scheduleSave() {
    if (saveTimer) { saveTimer.invalidate; saveTimer = null; }
    saveTimer = $.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(0.5, ctl, 'saveFrame:', $.nil, false);
    $.NSRunLoop.currentRunLoop.addTimerForMode(saveTimer, $.NSRunLoopCommonModes);
  }
  function saveFrame() {
    saveTimer = null;
    if (core.S.closing) return;
    var fr = frameNow();
    if (JSON.stringify(prefs.frame) === JSON.stringify(fr)) return;
    prefs.frame = fr; savePrefs();
    tlog('frame-saved ' + fr.join(','));
  }

  function synthClick(x, y) {                     // 점검용: 내용 영역 왼쪽 위 기준 좌표를 맥 창 사건으로 눌러 본다
    var ch = panel.contentView.bounds.size.height;
    var loc = $.NSMakePoint(x, ch - y);
    var t = $.NSProcessInfo.processInfo.systemUptime;
    var first = true;
    [$.NSEventTypeLeftMouseDown, $.NSEventTypeLeftMouseUp].forEach(function (ty) {
      var ev = $.NSEvent.mouseEventWithTypeLocationModifierFlagsTimestampWindowNumberContextEventNumberClickCountPressure(ty, loc, 0, t, panel.windowNumber, $.nil, 0, 1, 1.0);
      if (first) {                                 // 첫 누르기가 웹 보기에 바로 가는지(창이 앞에 있지 않을 때) 기록
        var hit = panel.contentView.hitTest(loc);
        tlog('click-probe key=' + panel.isKeyWindow + ' appActive=' + app.active + ' firstMouse=' +
             (hit && !hit.isNil() ? hit.acceptsFirstMouse(ev) : 'nohit') + ' hit=' + (hit && !hit.isNil() ? ObjC.unwrap(hit.className) : '-'));
        first = false;
      }
      panel.sendEvent(ev);
    });
  }
  function synthSeg(idx) {
    // 점검용: 제목 막대 토글의 한 칸을 고른 것처럼 동작 연결(target/action)을 그대로 태운다.
    // 맥 창 사건으로 누르면 토글이 누르는 동안 진짜 마우스 자리를 다시 읽어 칸을 정한다(2026-11-30 실측: 오른쪽 칸 자리로
    // 사건을 보내도 0번 칸이 골라짐) — 그래서 「누르기」 자체는 --physical 점검(실제 마우스)으로만 확인한다.
    if (!seg) return;
    seg.selectedSegment = idx;
    seg.sendActionTo(seg.action, seg.target);
    tlog('seg-action idx=' + idx);
  }
  function snapshot(path) {                       // 점검용: 웹 보기 안쪽만 PNG 로(제목 막대 없음)
    if (!web || !path) return;
    web.takeSnapshotWithConfigurationCompletionHandler($.WKSnapshotConfiguration.alloc.init, function (img, err) {
      if (!img || img.isNil()) { tlog('snapshot fail'); return; }
      var rep = $.NSBitmapImageRep.imageRepWithData(img.TIFFRepresentation);
      var png = rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $({}));
      tlog('snapshot ' + (png.writeToFileAtomically($(path), true) ? 'ok' : 'fail') + ' ' + path);
    });
  }

  function onMessage(text) {
    var o;
    try { o = JSON.parse(text); } catch (e) { return; }
    if (o.type === 'ready') {
      setView(prefs.view, false);
      if (env('PMCC_IW_RM') === '1') evalJS('PMCC.setOptions({rm:true})');
      lastDataMtime = 0;
      core.ready();
      $.NSRunLoop.currentRunLoop.addTimerForMode($.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(0.01, ctl, 'tick:', $.nil, false), $.NSRunLoopCommonModes);
      tlog('ready dark=' + o.dark + ' rm=' + o.rm);
    } else if (o.type === 'copy') {
      var name = env('PMCC_IW_PASTEBOARD');
      var pb = name ? $.NSPasteboard.pasteboardWithName($(name)) : $.NSPasteboard.generalPasteboard;
      pb.clearContents;
      var ok = pb.setStringForType($(String(o.text)), $.NSPasteboardTypeString);
      evalJS('PMCC.afterCopy(' + (ok ? 'true' : 'false') + ',' + JSON.stringify(String(o.text)) + ')');
      tlog('copy ' + (ok ? 'ok' : 'fail') + ' ' + o.text + (name ? ' pasteboard=' + name : ''));
    } else if (o.type === 'pin') {
      core.requestPin(o.key);                        // 새로 읽는 중이면 그 끝(refresh)에서 이어서 한다
    } else if (o.type === 'close') {
      core.requestClose(o.key, !!o.force);           // 탭 끄기 · 새로 읽는 중이면 그 끝(refresh)에서 이어서 한다
    } else if (o.type === 'error') {
      core.pageError(o.msg, !!o.draw);               // 그리기 실패면 띠 + 다음 차례에 같은 자료로 다시
    } else if (o.type === 'drawn') {
      core.drawn(o.sig);                             // 이때서야 「이 자료를 그렸다」로 적는다
      if (TESTING && env('PMCC_IW_SNAPSHOT')) $.NSRunLoop.currentRunLoop.addTimerForMode($.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(1.2, ctl, 'snap:', $.nil, false), $.NSRunLoopCommonModes);
    } else if (o.type === 'enter') {
      tlog('enter');
    } else if (TESTING) {
      if (o.type === 'test') tlog('test ' + JSON.stringify(o.data));
      else if (o.type === 'test-click') {
        if (env('PMCC_IW_TEST_NONKEY')) {          // 점검용: 다른 창이 앞(키)인 상태에서 누르기 — 원님이 다른 일을 하다 누르는 경우
          decoy = $.NSWindow.alloc.initWithContentRectStyleMaskBackingDefer($.NSMakeRect(-3000, -3000, 120, 80), 1, $.NSBackingStoreBuffered, false);
          decoy.releasedWhenClosed = false;
          decoy.makeKeyAndOrderFront($.nil);
        }
        synthClick(o.x, o.y);
        if (decoy) { decoy.orderOut($.nil); decoy = null; }
      }
      else if (o.type === 'test-seg') synthSeg(o.idx);
      else if (o.type === 'test-close') panel.performClose($.nil);
    }
  }

  function finish() {
    if (core.S.closing) return;
    core.close();
    if (task && task.running) task.terminate;
    if (saveTimer) { saveTimer.invalidate; saveTimer = null; }
    prefs.frame = frameNow();
    savePrefs();
    var pt = readText(PID_FILE);
    try { if (pt && JSON.parse(pt).pid === MY_PID) $.NSFileManager.defaultManager.removeItemAtPathError($(PID_FILE), null); } catch (e) {}
    tlog('closed');
    log('닫힘 pid=' + MY_PID);
  }

  ObjC.registerSubclass({
    name: 'PMCCIssueWindowCtl',
    superclass: 'NSObject',
    methods: {
      'userContentController:didReceiveScriptMessage:': { types: ['void', ['id', 'id']], implementation: function (u, m) {
        try { onMessage(ObjC.unwrap(m.body)); } catch (e) { log('메시지 처리 오류: ' + e); } } },
      'tick:': { types: ['void', ['id']], implementation: function (t) { refresh(); } },
      // ★JXA 는 selectedSegment 를 글자 "1" 로 돌려준다(2026-11-30 실측) — 숫자로 바꿔 비교한다
      'segChanged:': { types: ['void', ['id']], implementation: function (s) { setView(Number(s.selectedSegment) === 1 ? 'radial' : 'list', true); } },
      'showMe:': { types: ['void', ['id']], implementation: function (n) {
        var obj = n.object; if (!obj.isNil() && ObjC.unwrap(obj) !== ROOT) return;
        if (panel.miniaturized) panel.deminiaturize($.nil);
        panel.orderFrontRegardless; tlog('show'); } },
      'quit:': { types: ['void', ['id']], implementation: function (t) { panel.performClose($.nil); } },
      'checkGone:': { types: ['void', ['id']], implementation: function (n) { try { core.checkGone(); } catch (e) { log('입구 확인 오류: ' + e); } } },
      'snap:': { types: ['void', ['id']], implementation: function (t) { snapshot(env('PMCC_IW_SNAPSHOT')); } },
      // ── 크기 조절 ── 옮기거나 크기가 바뀌면 저장을 미뤄 두고, 끄는 동안은 화면에 알려 다시 그리기를 미룬다
      'windowDidMove:': { types: ['void', ['id']], implementation: function (n) { try { scheduleSave(); } catch (e) { log('자리 저장 예약 오류: ' + e); } } },
      'windowDidResize:': { types: ['void', ['id']], implementation: function (n) { try { scheduleSave(); } catch (e) { log('크기 저장 예약 오류: ' + e); } } },
      'windowWillStartLiveResize:': { types: ['void', ['id']], implementation: function (n) {
        liveResizing = true; evalJS('PMCC.live&&PMCC.live(true)'); tlog('live-resize start'); } },
      'windowDidEndLiveResize:': { types: ['void', ['id']], implementation: function (n) {
        liveResizing = false; evalJS('PMCC.live&&PMCC.live(false)');
        try { scheduleSave(); } catch (e) { log('크기 저장 예약 오류: ' + e); }
        tlog('live-resize end ' + frameNow().join(',')); } },
      'windowDidChangeScreen:': { types: ['void', ['id']], implementation: function (n) { try { fitMax(); } catch (e) { log('최대 크기 맞추기 오류: ' + e); } } },
      'saveFrame:': { types: ['void', ['id']], implementation: function (t) { try { saveFrame(); } catch (e) { log('크기·자리 저장 오류: ' + e); } } },
      'windowWillClose:': { types: ['void', ['id']], implementation: function (n) { finish(); app.terminate(null); } }
    }
  });
  var ctl = $.PMCCIssueWindowCtl.alloc.init;

  var cfg = $.WKWebViewConfiguration.alloc.init;
  cfg.userContentController.addScriptMessageHandlerName(ctl, 'pmcc');
  var cv = panel.contentView;
  // 웹 보기는 「첫 누르기」를 받게 한다 — 기본 WKWebView 는 창이 앞(키)이 아닐 때 첫 누르기를 창을 앞으로 올리는 데만
  // 쓰고 버린다(2026-11-30 실측: 다른 창이 앞이면 줄을 눌러도 복사 0 · 두 번 눌러야 됨). 원님은 다른 일을 하다 이 창을
  // 누르므로 첫 누르기가 바로 복사돼야 한다.
  var WebClass = $.WKWebView;
  try {
    ObjC.registerSubclass({ name: 'PMCCIssueWebView', superclass: 'WKWebView',
      methods: { 'acceptsFirstMouse:': { types: ['bool', ['id']], implementation: function (ev) { return true; } } } });
    WebClass = $.PMCCIssueWebView;
  } catch (e) { log('첫 누르기 받는 웹 보기를 못 만듦(두 번 눌러야 복사됨): ' + e); }
  web = WebClass.alloc.initWithFrameConfiguration(cv.bounds, cfg);
  web.autoresizingMask = $.NSViewWidthSizable | $.NSViewHeightSizable;
  cv.addSubview(web);

  // 제목 막대 오른쪽 「목록 | 방사형」 — 맥 기본 토글(누르기·끌기·닫기가 맥 창 그대로 돈다)
  try {
    seg = $.NSSegmentedControl.segmentedControlWithLabelsTrackingModeTargetAction($(['목록', '방사형']), $.NSSegmentSwitchTrackingSelectOne, ctl, 'segChanged:');
    seg.controlSize = $.NSControlSizeSmall;
    seg.font = $.NSFont.systemFontOfSize(11);
    seg.selectedSegment = prefs.view === 'radial' ? 1 : 0;
    seg.toolTip = '고른 보기는 다음에 창을 열 때도 그대로 열립니다';
    // 고른 칸을 파랑 대신 흰(어둡게면 짙은 회색) 바탕으로 — 시안의 「회색 줄 위 흰 칸」에 맞추고 창에서 파랑이 튀지 않게
    try { seg.selectedSegmentBezelColor = $.NSColor.controlBackgroundColor; } catch (e) {}
    seg.sizeToFit;
    var sfm = seg.frame;
    var box = $.NSView.alloc.initWithFrame($.NSMakeRect(0, 0, sfm.size.width + 6, sfm.size.height));
    seg.setFrameOrigin($.NSMakePoint(0, 0));
    box.addSubview(seg);
    var acc = $.NSTitlebarAccessoryViewController.alloc.init;
    acc.view = box;
    acc.layoutAttribute = $.NSLayoutAttributeRight;
    panel.addTitlebarAccessoryViewController(acc);
  } catch (e) { seg = null; log('제목 막대 토글을 못 붙임: ' + e); }

  panel.delegate = ctl;
  $.NSDistributedNotificationCenter.defaultCenter.addObserverSelectorNameObject(ctl, 'showMe:', $(SHOW_NOTE), $.nil);
  $.NSDistributedNotificationCenter.defaultCenter.addObserverSelectorNameObject(ctl, 'checkGone:', $(CHECK_NOTE), $.nil);

  if (!fileExists(HTML)) throw new Error('화면 파일이 없습니다: ' + HTML);
  var url = $.NSURL.fileURLWithPath($(HTML));
  web.loadFileURLAllowingReadAccessToURL(url, url.URLByDeletingLastPathComponent);
  panel.setFrameDisplay(rect, true);
  panel.orderFrontRegardless;
  fitMax();                                              // 화면에 놓인 뒤 그 화면 크기로 최대를 다시 맞춘다
  tlog('frame ' + placed.how + ' ' + frameNow().join(','));

  writeText(PID_FILE, JSON.stringify({ pid: MY_PID, root: ROOT, started: nowIso() }));
  var wf = env('PMCC_IW_WINID_FILE');
  if (wf) writeText(wf, String(panel.windowNumber));
  log('켜짐 pid=' + MY_PID + ' root=' + ROOT);
  tlog('started pid=' + MY_PID + ' win=' + panel.windowNumber);

  var rl = $.NSRunLoop.currentRunLoop;
  rl.addTimerForMode($.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(INTERVAL, ctl, 'tick:', $.nil, true), $.NSRunLoopCommonModes);
  var qa = parseFloat(env('PMCC_IW_QUIT_AFTER') || '0');
  if (qa > 0) rl.addTimerForMode($.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(qa, ctl, 'quit:', $.nil, false), $.NSRunLoopCommonModes);
  app.run;
}
