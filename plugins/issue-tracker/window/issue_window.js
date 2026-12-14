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
//   · 가장자리 띠(2026-12-10 ISS-2026-12-10-tracker-window-float-dock-icon · 원님 DEC-20261210-287 「1 창 동작 : 가장자리 띠 /
//     2 띠 색만 파랑색으로 (dock 아이콘 색상) / 3 Dock 표시 : 추천대로 / 4 아이콘시안 C 떠 있는 창」):
//     노란 단추 = Dock 으로 내리지 않고 화면 옆 끝의 얇은 띠(12×120)로 접는다. 띠에 마우스를 0.4초 올려 두거나 누르면 펼친다.
//     띠는 평소 회색 · 답 기다림(자료 meta.glow 의 w)이 하나라도 있으면 아이콘 C 바탕 파랑. 창 안 빛 표시 색은 그대로.
//     띠 자리 = 창이 있던 화면의 가까운 옆 끝 · 창 위쪽에 맞춤 · 모니터가 바뀌면 다시 놓음. 그 끝이 띠 높이에서 다른 모니터와 맞닿았거나
//     Dock 이 그 화면 그 옆에 있으면 반대쪽 끝(반대쪽도 그렇면 가까운 끝 · 판단 stripFrame). Dock 방향 설정만으로 모든 화면에서 뒤집지 않는다
//     (2026-12-14 실측 결함: Dock 이 없는 모니터에서도 뒤집어 띠가 창에서 약 1,560pt 떨어졌다 · 자동 숨김 Dock 은 어느 화면인지 몰라 주 화면에서만 피함).
//     띠 둘레에 바깥 어두운 줄 · 안쪽 흰 줄(어떤 바탕에서도 3:1 이상 · 같은 날 남색 바탕화면에서 대비 1.9:1 로 묻힘).
//     접을 때 창 자리에서 띠 자리로 줄어드는 0.25초 움직임(빈 그림자 창 · 마우스·입력 안 받음 · 움직임 줄이기면 안 보임).
//     실수로 펼쳐지지 않게: 마우스 단추를 누른 채(무엇을 끌고) 온 것 · 접은 직후 1초는 올려 두기로 안 펼침.
//     접는 동안 창 크기·자리는 창 것 그대로 둔다(띠는 따로 띄운 창 · 띠 크기를 창 크기로 저장하지 않음).
//     /issue-tracker:window 의 「앞으로 꺼내기」(알림 kr.pmcc.issue-window.show)는 접힌 띠도 편다.
//     Dock 에 내려간 창을 이 명령으로 꺼내면 맥이 창에 글자 입력 자리를 붙이는데, 꺼낸 뒤 2초 동안 다시 보며 내려놓는다
//     (판단 makeKeyGuard · 사람이 창을 눌러 가진 입력 자리는 그대로 · 2026-12-11 진짜 창 시험 화면 열린 상태에서 결함 확인)
//   · 메뉴 막대 「이슈」(2026-12-14 사용자 결정 「나」 — 노란 단추는 띠로 접고 메뉴 막대에도 「이슈」를 늘 둔다): 누르면 접혀 있거나 숨어 있으면
//     펴서 앞으로(앞으로 꺼내기와 같은 길 · 입력 자리 안 가져감) · 펴져 있으면 띠로 접기. 0.11.2 부터 글자 대신 아이콘 C 「떠 있는 창」을 흑백
//     템플릿으로 다시 그린 그림(⟦메뉴 막대 그림⟧ · 코드로 그림) · 답 기다림이면 아이콘이 파랑(가안 · 띠 파랑 · 색 그림 · 0.11.3 부터 흰 테두리 1pt)이 되고 옆에 수 N(자료 입구가 센
//     meta.glow.waits · 창은 세지 않는다 · 수 없는 옛 자료면 파란 점 달린 아이콘) · 읽어 주기 이름·풍선 글 「이슈 추적기」(답 기다림이면 「이슈 추적기 · 답 기다림 N건」). 창이 여럿이어도 한 맥에 하나(창끼리 분산 알림으로 「여기 있음」 · 가장 작은 창 번호가 둠 · 누르면 모든
//     창이 함께 펴지고 접힘). 끄기 ISSUE_TRACKER_MENUBAR=0. 치우기 기록 방식 menubar
//   · 최소화 칸: 노란 단추가 아닌 길(제목 막대 두 번 누르기 등)로 Dock 에 내려가도 어두운 창 그림 대신 아이콘 C 그림
//     (window/issue_window_icon.png)과 이름 「이슈 추적기」로 보인다(NSWindow 의 최소화 칸 그림·이름 · Dock 앱 아이콘은 그대로 없음)
//   · 처음 뜰 때 초점: 원님이 쓰던 앱의 앞자리·글자 입력을 가져가지 않는다(2026-12-10 실측 결함 — 띄운 터미널이 앞이면 앞 앱이,
//     다른 앱이 앞이면 글자 입력이 이 창으로 왔다). 창은 눌러야 입력을 받고(becomesKeyOnlyIfNeeded) · 뜬 뒤 3초 안에
//     앞 앱이 이 창이 됐으면 뜨기 전 앞 앱에 돌려준다
//   · 치우기 기록: 띠로 접기·Dock 최소화(=치우기)와 다시 부르기마다 <상태 폴더>/issue_window_moves.jsonl 에 시각·종류·방식만
//     한 줄(파일 600 · 64KB 넘으면 새 쪽 절반 · 창 제목·이슈 내용 없음). 세는 쪽 = lib/window_launch.moves_by_day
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
//   (PMCC_IW_TEST_OUT 가 있을 때만) 분산 알림 kr.pmcc.issue-window.test 의 글 「<이 창 번호>:<명령>」 — 마우스·키를 흉내 내지 않고
//                      창 코드의 같은 함수를 부른다: yellow(노란 단추 누르기 그대로) · strip-click · strip-hover · strip-leave ·
//                      minimize · perform-minimize · deminiaturize · screens · state · menubar(메뉴 막대 「이슈」 누르기 그대로)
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

// ── 가장자리 띠·치우기 기록·첫 실행 초점(2026-12-10 · 위 머리 설명) — 숫자·글만 다룬다(맥 좌표 · 아래가 0) ──
var STRIP_W = 12, STRIP_H = 120;          // 띠 크기(pt)
var HOVER_OPEN_S = 0.4;                   // 띠에 이만큼 올려 두면 펼친다(지나가다 스친 것은 안 펼침 · 시제품 0.35초)
var COLLAPSE_QUIET_S = 1.0;               // 접은 직후 이만큼은 올려 두기로 안 펼친다(띠가 마우스 밑에 생긴 경우)
var STRIP_BLUE = '#0071E3';               // 답 기다림 띠 = 아이콘 C 바탕색(window/issue_window_icon.svg 첫 바탕과 같아야 함 · 시험이 맞대 봄)
var MOVES_MAX = 65536;                    // 치우기 기록이 이보다 커지면 새 쪽 절반만 남긴다
var GIVE_BACK_S = 3;                      // 처음 뜬 뒤 이 안에 앞 앱을 가져갔으면 돌려준다(그 뒤는 원님이 창을 누른 것)
var KEY_GUARD_S = 2.0;                    // 명령으로 Dock 에서 꺼낸(또는 펴진) 뒤 이 안에 창이 입력 자리를 가지면 내려놓는다(사람이 눌러 가진 것은 빼고)
var KEY_RECHECK_S = [0.1, 0.3, 0.6, 1.0, 1.4];   // 그 사이 입력 자리를 다시 보는 차례(맥이 알림 없이 붙이는 경우의 받침)
var KEY_RETRY_S = 0.3;                    // 마우스 단추를 누르는 중이거나 아직 Dock 에 있으면 이만큼 뒤에 다시 본다
var KEY_DROP_MAX = 3;                     // 내려놓아도 다시 붙으면 이만큼만 해 본다(창이 깜빡이며 끝없이 돌지 않게)
// 치우기 기록의 방식 — lib/window_launch.py 의 MOVE_HOW 와 같아야 한다(한 곳만 더하면 세는 쪽이 「모르는 방식」으로 버린다 · 시험이 맞대 본다)
var MOVE_HOW = { hide: ['strip', 'dock', 'menubar'], show: ['hover', 'click', 'dock', 'command', 'menubar'] };
// 메뉴 막대 「이슈」(2026-12-14 사용자 결정 「나」): 창마다 MENU_HERE_S 초마다 「여기 있음」을 알리고, MENU_TTL_S 안에 들은 창 번호와 제 번호
// 가운데 가장 작은 번호의 창만 「이슈」를 둔다(한 맥에 하나) · 처음 뜬 창은 MENU_SETTLE_S 초 다른 창의 답을 듣고 정한다
var MENU_HERE_S = 5, MENU_TTL_S = 16, MENU_SETTLE_S = 1.0;
var MENU_ICON_PT = 18;
var MENU_HALO = [[-1, 0], [1, 0], [0, -1], [0, 1], [-0.7, -0.7], [0.7, -0.7], [-0.7, 0.7], [0.7, 0.7]];   // 답 기다림 파란 그림의 흰 테두리 1pt(흰 모양을 밀어 까는 여덟 방향)                     // 메뉴 막대 아이콘 크기(pt · 메뉴 막대 높이 22~24pt 안 · 1배·2배 화소 두 벌로 그림)
// 띠 둘레 줄(바깥부터 [두께 pt, 색]) — 바깥 어두운 줄은 밝은 바탕에서, 안쪽 흰 줄은 어둡거나 파란 바탕에서 띠 테두리를 보이게 한다.
// 어떤 바탕이든 둘 중 하나는 바탕과 3:1 이상(시험 EdgeStripRings 가 바탕 전부를 훑는다). 가운데는 비워 채움색(파랑·회색)이 그대로 보인다
var STRIP_RINGS = [[1, '#1D1D1F'], [2, '#FFFFFF']];
var FLY_S = 0.25, FLY_STEPS = 12;          // 노란 단추로 접을 때 창 자리 → 띠 자리로 줄어드는 움직임(초 · 차례 수)

function isFrame4(a) { return Array.isArray(a) && a.length === 4 && a.every(function (v) { return typeof v === 'number' && isFinite(v); }); }
//   panel [x,y,w,h] 창 바깥 틀 · screens [[x,y,w,h]…] 보이는 영역들(메뉴 막대·Dock 뺀 것) · main 처음 화면(보이는 영역)
//   dock {side:'left'|'right'|그 밖, full:[[x,y,w,h]…]} — side = Dock 방향 설정 · full = screens 와 같은 차례의 화면 전체 틀
//     (글자 하나만 오면 방향 설정으로 본다 · full 이 없거나 차례 수가 다르면 보이는 영역을 전체 틀로 본다)
//   → {frame:[x,y,w,h], side:'left'|'right', why:'near'|'dock'|'edge'} — 창 제목 막대(없으면 가운데)가 있는 화면 · 없으면 main
//   자리 고르기: 창과 가까운 옆 끝이 기본. 끝마다 문제를 센다 — ① Dock 이 그 화면 그 옆에 있음: 방향 설정이 그 옆이고, 어느 화면이든
//   보이는 영역이 그 옆에서 줄었으면(Dock 이 보임) 줄어든 그 화면만 · 어느 화면도 안 줄었으면(자동 숨김 = 어느 화면인지 모름) 주 화면(메뉴 막대
//   화면 · 전체 틀 원점 0,0 · 없으면 첫 화면)에서만 센다(2026-12-14 PM 결정 · Dock 이 처음 놓이는 화면). 주 화면은 글자 입력 화면(main 인자)이
//   아니다 ② 띠 높이 안에서 다른 모니터와 맞닿음(마우스가 옆 화면으로 넘어가 띠에 멈추지 않음). 먼 끝의 문제가 더 적을 때만 먼 끝으로 간다
//   (같으면 가까운 끝).
//   ★2026-12-14 실측 결함: 방향 설정(left)만 보고 Dock 이 없는 모니터에서도 띠를 반대쪽 끝으로 뒤집어 창에서 약 1,560pt 떨어졌다
//   ★띠 전체가 그 화면 안에 들어간다(위아래도 안으로) · 띠 높이는 창 위쪽에 맞춘다
function stripFrame(panel, screens, main, dock) {
  function inside(px, py, f) { return px >= f[0] && px <= f[0] + f[2] && py >= f[1] && py <= f[1] + f[3]; }
  var ok = isFrame4(panel);
  var d = (dock && typeof dock === 'object') ? dock : { side: dock };
  var dside = (d.side === 'left' || d.side === 'right') ? d.side : '';
  var full = (Array.isArray(d.full) && d.full.length === screens.length && d.full.every(isFrame4)) ? d.full : screens;
  var k = -1, i;
  for (i = 0; ok && i < screens.length && k < 0; i++) if (inside(panel[0] + 40, panel[1] + panel[3] - 12, screens[i])) k = i;
  for (i = 0; ok && i < screens.length && k < 0; i++) if (inside(panel[0] + panel[2] / 2, panel[1] + panel[3] / 2, screens[i])) k = i;
  var s = k >= 0 ? screens[k] : main;
  if (k < 0) for (i = 0; i < screens.length && k < 0; i++) if (isFrame4(screens[i]) && screens[i].join(',') === s.join(',')) k = i;
  var F = (k >= 0 && isFrame4(full[k])) ? full[k] : s;
  var w = Math.min(STRIP_W, s[2]), h = Math.min(STRIP_H, s[3]);
  var top = ok ? panel[1] + panel[3] : s[1] + s[3];
  var y = Math.max(s[1], Math.min(top - h, s[1] + s[3] - h));
  function inset(v, f, side) { return (isFrame4(v) && isFrame4(f)) ? (side === 'left' ? v[0] - f[0] : (f[0] + f[2]) - (v[0] + v[2])) : 0; }
  var dockSeen = false, prim = 0;
  for (i = 0; dside && i < screens.length; i++) if (inset(screens[i], full[i], dside) >= 1) dockSeen = true;
  for (i = screens.length - 1; i >= 0; i--) if (isFrame4(full[i]) && full[i][0] === 0 && full[i][1] === 0) prim = i;
  function dockOn(side) {
    if (side !== dside) return false;
    if (dockSeen) return inset(s, F, side) >= 1;      // Dock 이 보이는 화면을 안다 — 그 화면 그 옆만
    return k >= 0 && k === prim;                      // 자동 숨김(모름) — 주 화면에서만
  }
  function touches(side) {
    var ex = side === 'left' ? F[0] : F[0] + F[2];
    for (var j = 0; j < full.length; j++) {
      var G = full[j];
      if (j === k || !isFrame4(G)) continue;
      if (Math.abs((side === 'left' ? G[0] + G[2] : G[0]) - ex) < 1 && Math.min(y + h, G[1] + G[3]) - Math.max(y, G[1]) > 0) return true;
    }
    return false;
  }
  function trouble(side) { return (dockOn(side) ? 1 : 0) + (touches(side) ? 1 : 0); }
  var near = ok ? ((panel[0] + panel[2] / 2) >= (s[0] + s[2] / 2) ? 'right' : 'left') : 'right';
  var far = near === 'right' ? 'left' : 'right';
  var side = trouble(far) < trouble(near) ? far : near;
  var why = side === near ? 'near' : (dockOn(near) ? 'dock' : 'edge');
  return { frame: [side === 'right' ? s[0] + s[2] - w : s[0], y, w, h], side: side, why: why };
}
//   띠 둘레 줄 칸 → [[x, y, 폭, 높이, 색]…](점 · 아래가 0 · 줄마다 네 변 · 겹치지 않음). 가운데(줄 두께 합만큼 안)는 비운다
function stripRings(w, h) {
  var out = [], o = 0;
  STRIP_RINGS.forEach(function (r) {
    var t = r[0], c = r[1], iw = w - 2 * o, ih = h - 2 * o;
    if (iw <= 0 || ih <= 0) { o += t; return; }
    var tt = Math.min(t, iw / 2, ih / 2);
    out.push([o, o, iw, tt, c], [o, h - o - tt, iw, tt, c]);                     // 아래 · 위
    if (ih - 2 * tt > 0) out.push([o, o + tt, tt, ih - 2 * tt, c], [w - o - tt, o + tt, tt, ih - 2 * tt, c]);   // 왼 · 오른
    o += t;
  });
  return out;
}
//   창 자리 from → 띠 자리 to 를 steps 차례로(처음엔 빠르고 끝에서 느려져 눈이 띠 자리에 머문다) · 마지막은 to 그대로 · 값이 망가지면 []
function flyFrames(from, to, steps) {
  steps = Math.floor(steps);
  if (!isFrame4(from) || !isFrame4(to) || !(steps >= 1)) return [];
  var out = [];
  for (var i = 1; i <= steps; i++) {
    var e = 1 - Math.pow(1 - i / steps, 3);
    out.push(from.map(function (v, n) { return v + (to[n] - v) * e; }));
  }
  out[steps - 1] = to.slice();
  return out;
}
//   올려 둔 채 시계가 울렸을 때 → 지금 펴도 되면 0 · 아니면 몇 초 뒤 다시 볼지
//   ★반증 2026-12-10 K1: 「접은 지 1초 전」이라 거절한 뒤 다시 걸지 않아, 접자마자 올려 둔 채 기다리면 영영 안 펴졌다 — 남은 만큼 다시 본다
function stripHoverWait(nowS, collapsedAtS, buttons) {
  if (buttons) return HOVER_OPEN_S;                   // 무언가를 끌고 화면 끝으로 온 것 — 단추를 놓을 때까지 기다렸다 다시 본다
  var left = collapsedAtS + COLLAPSE_QUIET_S - nowS;
  return left > 0 ? left + 0.05 : 0;
}
//   how 'click'|'hover' · nowS·collapsedAtS 초 · buttons 지금 눌린 마우스 단추(0 = 없음) → 지금 펼쳐도 되나
function stripMayOpen(how, nowS, collapsedAtS, buttons) {
  if (how === 'click') return true;                   // 누른 것은 늘 뜻이 있다
  if (how !== 'hover') return false;
  return stripHoverWait(nowS, collapsedAtS, buttons) === 0;
}
//   띠 상태 기계 — 접기·펴기·올려 두기·누르기·앞으로 꺼내기·화면 바뀜·답 기다림 색. 맥 창은 io 다리로만 만진다:
//   io.now() 초 · buttons() 눌린 마우스 단추 · panelFrame() [x,y,w,h] · screens() · main() · dock() Dock 이 붙은 옆
//   io.placeStrip(frame) · showStrip() · hideStrip() · hidePanel() · showPanel(frame|null 옮길 자리) · paint(답 기다림인가)
//   io.note(종류, 방식) 치우기 기록 · saveFrame() 창 크기·자리 저장 · timer(초) 올려 두기 시계(앞 시계는 지움) · cancelTimer()
//   io.tlog(글) · closing() 닫는 중인가 · minimized() Dock 에 내려가 있나 · opt {minWH, defWH} 창 최소·처음 크기
//   dock() → stripFrame 의 dock(방향 설정 + 화면 전체 틀) · fly(창 자리, 띠 자리, 답 기다림인가) 접는 움직임(보이기만 · 없어도 됨) · stopFly()
function makeEdge(io, opt) {
  var E = { collapsed: false, collapsedAt: 0, waiting: false, hovering: false };
  function place(pf) { return stripFrame(pf || io.panelFrame(), io.screens(), io.main(), io.dock()); }
  function collapse(why) {
    if (E.collapsed || io.closing() || io.minimized()) return false;
    var pf = io.panelFrame(), r = place(pf);
    io.paint(E.waiting);
    io.placeStrip(r.frame);
    io.saveFrame();                                    // 숨기기 전 창 크기·자리를 적는다(띠 크기가 아니라)
    io.hidePanel();
    io.showStrip();
    E.collapsed = true; E.collapsedAt = io.now(); E.hovering = false;
    io.note('hide', why === 'menubar' ? 'menubar' : 'strip');   // 메뉴 막대로 접은 것은 방식 menubar(접힌 모양은 같은 띠)
    io.tlog('collapsed side=' + r.side + ' by=' + r.why + ' strip=' + r.frame.join(',') + ' why=' + why);
    // 창이 어디로 갔는지 보이게 창 자리 → 띠 자리로 줄어드는 움직임(보이기만 — 접힘 상태는 이미 끝났다 · 실패해도 접힌 채 그대로)
    try { if (io.fly) io.fly(pf, r.frame, E.waiting); } catch (e) { io.tlog('fly error ' + e); }
    return true;
  }
  function expand(how) {
    if (!E.collapsed) return false;
    io.cancelTimer();
    try { if (io.stopFly) io.stopFly(); } catch (e) { io.tlog('stop-fly error ' + e); }
    io.hideStrip();
    E.collapsed = false; E.hovering = false;
    // 접어 둔 사이 모니터가 바뀌었으면 처음 켤 때와 같은 판단(placeFrame)으로 창을 보이는 화면에 놓는다
    var cur = io.panelFrame(), p2 = placeFrame(cur, io.screens(), io.main(), opt.minWH, opt.defWH, 24);
    io.showPanel(p2.frame.join(',') !== cur.join(',') ? p2.frame : null);
    io.note('show', how);
    io.tlog('expanded how=' + how);
    return true;
  }
  function hoverIn() {
    if (!E.collapsed) return false;
    E.hovering = true;
    io.timer(HOVER_OPEN_S);
    io.tlog('strip hover-in');
    return true;
  }
  function hoverOut() { E.hovering = false; io.cancelTimer(); io.tlog('strip hover-out'); return true; }
  function hoverFire() {
    if (!E.collapsed || !E.hovering) return false;
    var wait = stripHoverWait(io.now(), E.collapsedAt, io.buttons());
    if (wait <= 0) return expand('hover');
    io.timer(wait);                                    // 거절하지 않고 남은 만큼 다시 건다(K1)
    io.tlog('strip hover-wait ' + (Math.round(wait * 100) / 100));
    return false;
  }
  function screens() {
    if (!E.collapsed) return false;
    var r = place();
    io.placeStrip(r.frame);
    io.tlog('strip re-placed ' + r.frame.join(','));
    return true;
  }
  function setWaiting(w) { w = !!w; if (w === E.waiting) return false; E.waiting = w; io.paint(w); return true; }
  return { E: E, collapse: collapse, expand: expand, hoverIn: hoverIn, hoverOut: hoverOut, hoverFire: hoverFire,
           click: function () { return expand('click'); }, show: function () { return expand('command'); },
           screens: screens, setWaiting: setWaiting };
}
//   자료 글(입구가 낸 JSON) → {waiting: 답 기다림이 하나라도 있나(meta.glow 줄의 w · 다른 탭 수의 w) · n: 답 기다림 이슈 수(meta.glow.waits ·
//   자료 입구 lib/glow.attach 가 센 값 그대로 · 창은 세지 않는다 · 없거나 0 이상 정수가 아니면 null)} · 없거나 깨지면 {false, null}
function glowOf(text) {
  var j, out = { waiting: false, n: null };
  try { j = JSON.parse(text); } catch (e) { return out; }
  var g = j && j.meta && j.meta.glow, k;
  if (!g || typeof g !== 'object') return out;
  var rows = g.rows || {}, tabs = g.tabs || {};
  for (k in rows) if (rows[k] === 'w') out.waiting = true;
  for (k in tabs) if (tabs[k] && tabs[k].w > 0) out.waiting = true;
  if (typeof g.waits === 'number' && isFinite(g.waits) && g.waits >= 0 && Math.floor(g.waits) === g.waits) out.n = g.waits;
  return out;
}
function waitingIn(text) { return glowOf(text).waiting; }
//   메뉴 막대 아이콘 모양(0.11.2 · 사용자 요청 「메뉴 막대에도 이슈 말고 아이콘 형태로」) → {dot 점 달린 그림인가, blue 파란 그림인가,
//   title 그림 옆 글, label 읽어 주기 이름·풍선 글, key 모양 열쇠}. n(자료 입구가 센 답 기다림 수)이 1 이상이면 아이콘 옆에 숫자 · n 을 모르면(옛 입구)
//   답 기다림이면 점 달린 아이콘 · 평소에는 아이콘만. 답 기다림일 때만 아이콘이 파랑(가안 · 사용자 결정 「가 안으로 가자」 · 띠 파랑과 같은 뜻) ·
//   옆 숫자 글자색은 맥 기본 그대로
function menuLook(n, waiting) {
  if (typeof n === 'number' && isFinite(n) && n >= 1) {
    var k = Math.floor(n);
    return { dot: false, blue: true, title: String(k), label: '이슈 추적기 · 답 기다림 ' + k + '건', key: 'n' + k };
  }
  if (waiting) return { dot: true, blue: true, title: '', label: '이슈 추적기 · 답 기다림', key: 'dot' };
  return { dot: false, blue: false, title: '', label: '이슈 추적기', key: 'plain' };
}
//   메뉴 막대 아이콘 그리기 차례 → [[fill|clear, rrect|oval, [x, y, 폭, 높이](pt · 맥 좌표 아래가 0), 모서리 반지름]…] — 아이콘 C 「떠 있는 창」
//   (window/issue_window_icon.svg)을 흑백 템플릿으로 다시 그린 것: 한 칸 밀린 판(떠 있음) · 창과 판 사이 틈 · 머리 띠가 두꺼운 창 · 창 안 3단 나무(점 + 막대).
//   파랑 바탕은 뺀다(메뉴 막대 그림에는 바탕이 없다 · 색은 맥이 메뉴 막대에 맞춰 칠한다). 점 달린 그림은 같은 차례 뒤에 오른쪽 위 점(둘레 틈 + 점)만 더한다.
//   경계는 정수 pt(1배 화면에서도 틈·판이 번지지 않게) · 창 테두리 1.5pt(2배 화면 3화소)
//   메뉴 막대 아이콘의 창(머리 띠 있는 네모) 자리 [x, y, 폭, 높이, 모서리 반지름](pt · 맥 좌표) — menuIconOps 와 답 기다림 그림의 흰 창 안쪽이
//   함께 쓴다(자리를 한 곳에서만 정한다)
function menuIconWindow() { return [1, MENU_ICON_PT - 1 - 13, 13, 13, 3]; }
function menuIconOps(dot) {
  var P = MENU_ICON_PT, W = menuIconWindow();
  function R(x, yd, w, h) { return [x, P - yd - h, w, h]; }     // 위에서 잰 y(yd)로 적고 맥 좌표로 바꾼다
  var o = [
    ['fill', 'rrect', R(3, 4, 14, 13), 2.5],                     // 한 칸 밀린 판 = 떠 있음
    ['clear', 'rrect', R(0, 0, 15, 15), 3.5],                    // 창 둘레 1pt 틈
    ['fill', 'rrect', W.slice(0, 4), W[4]],                      // 창(menuIconWindow · 위에서 잰 1~14)
    ['clear', 'rrect', R(2.5, 4, 10, 8.5), 1.5],                 // 창 안(머리 띠 1~4 아래)
    ['fill', 'oval', R(3.1, 5, 1.8, 1.8), 0], ['fill', 'rrect', R(5.5, 5.25, 5.8, 1.3), 0.65],
    ['fill', 'oval', R(4.7, 7.35, 1.8, 1.8), 0], ['fill', 'rrect', R(7.1, 7.6, 4.2, 1.3), 0.65],
    ['fill', 'oval', R(6.3, 9.7, 1.8, 1.8), 0], ['fill', 'rrect', R(8.7, 9.95, 2.6, 1.3), 0.65]
  ];
  // 점: 둘레 틈 + 점 · 답 기다림 그림의 흰 테두리 1pt 까지 18pt 틀 안에 들게 오른쪽 위에서 1pt 띄운다(0.11.3 첫 판은 0.5pt 잘림)
  if (dot) o.push(['clear', 'oval', R(10.5, -0.5, 8, 8), 0], ['fill', 'oval', R(12, 1, 5, 5), 0]);
  return o;
}
//   메뉴 막대 「이슈」를 눌렀을 때 — 창이 띠로 접혀 있거나 · Dock 에 있거나 · 숨어 있으면 'show'(펴서 앞으로) · 펴져 보이면 'fold'(띠로 접기)
function menuAction(st) { return (!st || st.collapsed || st.mini || !st.visible) ? 'show' : 'fold'; }
//   이 창이 메뉴 막대 「이슈」의 주인인가 — heard {창 번호: 마지막으로 들은 시각(초)} 가운데 MENU_TTL_S 안에 들은 더 작은 번호가 없으면 주인
function menuOwner(myPid, heard, nowS) {
  for (var k in (heard || {})) {
    var pid = Number(k), at = heard[k];
    if (pid > 0 && Math.floor(pid) === pid && pid < myPid && typeof at === 'number' && nowS - at <= MENU_TTL_S) return false;
  }
  return true;
}
//   창끼리 주고받는 알림 글 「종류:창 번호」 → {op, pid} · 모르는 꼴이면 null(here 여기 있음 · who 누구 있나 · bye 떠남 · show 펴기 · fold 접기)
function parseMenuNote(t) {
  var m = /^(here|who|bye|show|fold):([1-9][0-9]{0,9})$/.exec(typeof t === 'string' ? t : '');
  return m ? { op: m[1], pid: Number(m[2]) } : null;
}
//   치우기 기록 한 줄(시각·종류·방식만) · 모르는 종류·방식이면 null(적지 않음)
function moveLine(at, kind, how) {
  if (typeof at !== 'string' || !MOVE_HOW[kind] || MOVE_HOW[kind].indexOf(how) < 0) return null;
  return JSON.stringify({ at: at, kind: kind, how: how });
}
//   기록 글이 max 를 넘으면 새 쪽부터 max/2 안에 드는 줄만(줄 가운데서 자르지 않음) · 아니면 그대로
function trimMoves(text, max) {
  if (text.length <= max) return text;
  var lines = text.split('\n').filter(function (l) { return l; }), out = [], size = 0;
  for (var i = lines.length - 1; i >= 0; i--) {
    if (size + lines[i].length + 1 > max / 2) break;
    out.unshift(lines[i]); size += lines[i].length + 1;
  }
  return out.length ? out.join('\n') + '\n' : '';
}
//   처음 뜬 뒤 elapsedS 초 · 뜨기 전 앞 앱 번호 prevPid · 이 창 번호 myPid → 앞 앱을 돌려줘도 되나
function giveBackOk(elapsedS, prevPid, myPid) {
  return elapsedS >= 0 && elapsedS <= GIVE_BACK_S && prevPid > 0 && prevPid !== myPid;
}
// 명령(앞으로 꺼내기)으로 Dock 에서 꺼낸 창의 입력 자리(반증 2026-12-10 ③ · 진짜 창 시험 2026-12-11 화면 열린 상태 실패).
//   예전에는 Dock 에서 펴졌다는 알림 때 한 번만 보고, 그때 입력 자리가 없으면 그냥 지나갔다 — 맥이 그 알림 뒤에 입력 자리를 붙이면 못 막았다.
//   그래서 꺼낸 뒤 KEY_GUARD_S 동안 ① 입력 자리가 붙었다는 알림마다(다음 차례에) ② KEY_RECHECK_S 차례마다 다시 보고 내려놓는다.
//   사람이 창을 눌러 입력 자리를 가진 것이면 지키기를 끝낸다(창 안 Esc · Enter 가 그때부터 창으로 간다).
//   io: now() · isKey() · pressing()(마우스 단추를 누르는 중) · minimized()(아직 Dock) · drop()(내려놓기 → 그 뒤에도 가졌나) ·
//       later(s)(s 초 뒤 check('timer') 를 부를 시계) · tlog
function makeKeyGuard(io) {
  var G = { since: -1, dropped: 0 };
  function on() { return G.since >= 0 && io.now() - G.since <= KEY_GUARD_S; }
  function arm() { G.since = io.now(); KEY_RECHECK_S.forEach(function (s) { io.later(s); }); }
  function commandShow() { G.dropped = 0; arm(); }
  function deminiaturized() {              // 다 펴진 뒤부터 다시 잰다(펴지는 데 걸리는 시간은 맥 설정마다 다르다)
    if (G.since < 0) return false;
    arm();
    return check('deminiaturized');
  }
  function check(why) {
    if (!on() || !io.isKey()) return false;
    if (io.pressing() || io.minimized()) { io.later(KEY_RETRY_S); return false; }
    if (G.dropped >= KEY_DROP_MAX) return false;
    G.dropped++;
    var still = io.drop();
    io.tlog('dropped key after command ' + why + ' ' + (still ? 'still-key' : 'ok'));
    if (still && G.dropped >= KEY_DROP_MAX) io.tlog('key guard gave up');
    return true;
  }
  function becameKey(byClick) {
    if (!on()) return false;
    if (byClick) { G.since = -1; io.tlog('key by click'); return false; }
    io.tlog('became key after command');
    io.later(0);                           // 입력 자리 알림 안에서 창을 내리지 않고 다음 차례에
    return true;
  }
  return { G: G, on: on, commandShow: commandShow, deminiaturized: deminiaturized, check: check, becameKey: becameKey };
}
// ⟦창 판단 끝⟧

// ⟦띠 그림 시작⟧ ── 띠 둘레 줄 그림(맥 그림 NSImage 만 · 창은 만들지 않는다). 시험(chk_window_body StripRingDrawing)이 이 덩어리를 잘라
// 화면 없이 그려 픽셀을 읽는다. 줄 자리·색은 ⟦창 판단⟧ 의 stripRings · 가운데는 투명이라 띠 창의 바탕색(채움색)이 보인다
function stripRingImage(w, h) {
  var img = $.NSImage.alloc.initWithSize($.NSMakeSize(w, h));
  img.lockFocus;
  stripRings(w, h).forEach(function (r) {
    var c = r[4];
    $.NSColor.colorWithSRGBRedGreenBlueAlpha(parseInt(c.slice(1, 3), 16) / 255, parseInt(c.slice(3, 5), 16) / 255, parseInt(c.slice(5, 7), 16) / 255, 1).set;
    $.NSBezierPath.fillRect($.NSMakeRect(r[0], r[1], r[2], r[3]));
  });
  img.unlockFocus;
  return img;
}
// ⟦띠 그림 끝⟧

// ⟦메뉴 막대 그림 시작⟧ ── 메뉴 막대 아이콘(맥 그림 NSImage 만 · 창도 메뉴 막대 항목도 만들지 않는다). 시험(chk_window_body MenuIconDrawing)이
// 이 덩어리를 잘라 화면 없이 그려 픽셀을 읽는다. 그리기 차례는 ⟦창 판단⟧ 의 menuIconOps. 파일이 아니라 코드로 그린다 — 판이 오르면 설치 폴더가
// 바뀌고 옛 폴더가 지워져도(떠 있는 창은 옛 판 그대로 남음) 그림을 잃지 않게. 1배·2배 화소 두 벌을 직접 그려 어느 화면에서도 번지지 않게 한다.
// 평소(blue 아님)는 템플릿 그림 — 밝은·어두운 메뉴 막대와 눌림 색은 맥이 맞춘다(그림의 투명도만 쓴다). 답 기다림(blue)은 같은 모양을 띠 파랑
// (STRIP_BLUE #0071E3)으로 칠한 색 그림(템플릿 아님 · 맥이 칠하지 않고 그대로 그림 · 눌린 모양은 맥이 안 맞춤)이고, 그 둘레에 흰 테두리 1pt 를 두른다
// (0.11.3 · 사용자 결정 「4번으로 할게」): 반투명 메뉴 막대가 남색·파란 바탕화면을 비치면 파랑만으로는 막대와 대비 1.18:1 로 묻혔다(2026-12-14 실측).
// 흰 모양을 MENU_HALO 여덟 방향으로 1pt 밀어 깔고 그 위에 파란 모양을 얹는다 — 모양마다 따로 그린 한 벌(빈칸은 그 벌 안에서만 뚫림)을 겹친다.
// 그 사이에 창(menuIconWindow) 안쪽을 흰색으로 채운다 — 창 안 빈칸은 테두리 1pt 로 다 덮이지 않아 둘째·셋째 줄 점 사이로 막대가 비쳤다
// (어두운 막대에서 검은 쐐기 · 0.11.3 첫 판). Dock 그림 C 처럼 흰 창 안에 파란 나무가 된다
function menuIconImage(dot, blue) {
  var P = MENU_ICON_PT, img = $.NSImage.alloc.initWithSize($.NSMakeSize(P, P));
  function newRep(scale) {
    var r = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
      null, P * scale, P * scale, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
    r.size = $.NSMakeSize(P, P);                                   // 그리는 좌표는 pt · 화소는 배율만큼
    return r;
  }
  function layer(scale, ink) {                                     // 모양 한 벌을 한 색으로
    var r = newRep(scale);
    $.NSGraphicsContext.saveGraphicsState;
    var ctx = $.NSGraphicsContext.graphicsContextWithBitmapImageRep(r);
    $.NSGraphicsContext.setCurrentContext(ctx);
    menuIconOps(dot).forEach(function (op) {
      var rc = $.NSMakeRect(op[2][0], op[2][1], op[2][2], op[2][3]);
      var path = op[1] === 'oval' ? $.NSBezierPath.bezierPathWithOvalInRect(rc) : $.NSBezierPath.bezierPathWithRoundedRectXRadiusYRadius(rc, op[3], op[3]);
      ctx.compositingOperation = op[0] === 'clear' ? $.NSCompositingOperationClear : $.NSCompositingOperationSourceOver;
      ink.set;
      path.fill;
    });
    ctx.compositingOperation = $.NSCompositingOperationSourceOver;
    $.NSGraphicsContext.restoreGraphicsState;
    return r;
  }
  function put(src, x, y) {                                        // 겹쳐 그리기(NSImageRep.drawInRect: 는 덮어쓰기라 쓰지 않는다)
    src.drawInRectFromRectOperationFractionRespectFlippedHints($.NSMakeRect(x, y, P, P), $.NSZeroRect, $.NSCompositingOperationSourceOver, 1, true, $.nil);
  }
  var blueInk = $.NSColor.colorWithSRGBRedGreenBlueAlpha(parseInt(STRIP_BLUE.slice(1, 3), 16) / 255, parseInt(STRIP_BLUE.slice(3, 5), 16) / 255,
                                                         parseInt(STRIP_BLUE.slice(5, 7), 16) / 255, 1);
  [1, 2].forEach(function (scale) {
    var rep;
    if (!blue) rep = layer(scale, $.NSColor.blackColor);
    else {
      var halo = layer(scale, $.NSColor.whiteColor), glyph = layer(scale, blueInk);
      rep = newRep(scale);
      $.NSGraphicsContext.saveGraphicsState;
      $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));
      MENU_HALO.forEach(function (o) { put(halo, o[0], o[1]); });   // 흰 테두리 먼저
      var W = menuIconWindow();                                     // 창 안쪽을 흰색으로(빈틈 없이)
      $.NSColor.whiteColor.set;
      $.NSBezierPath.bezierPathWithRoundedRectXRadiusYRadius($.NSMakeRect(W[0], W[1], W[2], W[3]), W[4], W[4]).fill;
      put(glyph, 0, 0);                                             // 그 위에 파란 모양
      $.NSGraphicsContext.restoreGraphicsState;
    }
    img.addRepresentation(rep);
  });
  img.template = !blue;
  return img;
}
// ⟦메뉴 막대 그림 끝⟧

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

  // 처음 뜰 때 앞 앱을 돌려주려고 뜨기 전 앞 앱과 시각을 적어 둔다(아래 giveBackFront)
  var PREV_FRONT = $.NSWorkspace.sharedWorkspace.frontmostApplication;
  var STARTED_AT = $.NSDate.date.timeIntervalSince1970;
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
  panel.becomesKeyOnlyIfNeeded = true;                   // 뜨거나 앞으로 나와도 글자 입력을 가져가지 않는다 — 원님이 창을 누르면 그때 받는다
  // 최소화 칸(Dock) = 아이콘 C 그림 + 「이슈 추적기」(어두운 창 그림이 다른 앱과 헷갈리던 것 · 원님 DEC-20261210-287 3·4)
  var ICON_FILE = HTML.replace(/[^\/]*$/, '') + 'issue_window_icon.png';
  var tileImage = null;
  function applyTile() {
    try {
      if (!tileImage && fileExists(ICON_FILE)) { var im = $.NSImage.alloc.initWithContentsOfFile($(ICON_FILE)); if (!im.isNil()) tileImage = im; }
      if (tileImage) panel.miniwindowImage = tileImage;
      panel.miniwindowTitle = '이슈 추적기';
    } catch (e) { log('최소화 칸 그림을 못 씀: ' + e); }
  }
  applyTile();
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
  var strip = null, stripView = null, hoverTimer = null, miniBtn = null, edge = null;
  var ghost = null, ghostBox = null, flyTimer = null, flyQueue = [];   // 접는 움직임(창 자리 → 띠 자리)을 보이는 빈 창 · 차례 시계 · 남은 자리
  // 메뉴 막대 「이슈」 — 끄는 값 ISSUE_TRACKER_MENUBAR=0·false·off·no(앞뒤 공백·대소문자 무시) · 시험 창은 시험 전용 알림 이름(실제 창과 주인 다툼 안 함)
  var MENU_ON = !/^\s*(0|false|off|no)\s*$/i.test(env('ISSUE_TRACKER_MENUBAR'));
  var MENU_NOTE = 'kr.pmcc.issue-window.menubar' + (TESTING ? '.test' : '');
  var menuItem = null, menuHeard = {}, menuN = null, menuWaiting = false, menuReadyAt = 0, menuTimer = null;
  var menuImgs = {}, menuShown = '';                  // 아이콘(평소·점) 한 번만 그려 둔다 · 지금 보인 모양 열쇠
  var FOCUS = { pendingShow: '', gaveBack: false };       // Dock 에서 누가 꺼냈나(명령이면 'command') · 처음 앞 앱을 돌려줬나
  var liveResizing = false, saveTimer = null;   // 원님이 창 가장자리를 끄는 중인가 · 크기·자리 저장을 미뤄 둔 시계
  var decoy = null;                 // 점검 전용(다른 창이 앞일 때 누르기)
  // 연달아 실패하면 차례를 건너뛴다(2·4… ) — 같은 실패를 10초마다 되풀이하지 않게. ★다만 고친 뒤 1분 안에는 반영돼야 하므로
  // (쉬는 차례 + 다음 한 차례) × 간격 ≤ 50초가 되게 상한을 둔다(verifier 2026-11-30: 옛 상한 30차례 = 최대 5분).
  var SKIP_MAX = Math.max(0, Math.floor(50 / INTERVAL) - 1);

  function evalJS(js) { if (web) web.evaluateJavaScriptCompletionHandler($(js), function (r, e) {}); }
  function pushData(text) {
    evalJS('PMCC.setData(' + jsLiteral(text) + ')');
    try {
      var g = glowOf(text);
      if (edge) edge.setWaiting(g.waiting);
      menuN = g.n; menuWaiting = g.waiting;
      menuSync();
    } catch (e) { log('답 기다림 셈 오류: ' + e); }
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
  function closeWindow() {
    stopFly();
    if (edge && edge.E.collapsed) { if (strip) strip.orderOut($.nil); edge.E.collapsed = false; panel.close; return; }
    panel.performClose($.nil);
  }
  function closeGone() { tlog('close gone'); closeWindow(); }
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
      else if (o.type === 'test-close') closeWindow();
    }
  }

  // ── 가장자리 띠 ── 판단(접기·펴기·올려 두기·꺼내기·화면 바뀜)은 ⟦창 판단⟧ 의 makeEdge 한곳 — 여기서는 맥 창 손발(io)만 꽂는다
  function nowS() { return $.NSDate.date.timeIntervalSince1970; }
  function screensArr() { var a = [], all = $.NSScreen.screens; for (var i = 0; i < all.count; i++) a.push(visArr(all.objectAtIndex(i))); return a; }
  function dockSide() {                                  // Dock 이 붙은 옆(left|right · 아래면 '') — 맥 설정을 읽기만 한다
    try {
      var d = $.NSUserDefaults.standardUserDefaults.persistentDomainForName($('com.apple.dock'));
      if (!d || d.isNil()) return '';
      var o = d.objectForKey('orientation');
      o = (!o || o.isNil()) ? '' : ObjC.unwrap(o);
      return (o === 'left' || o === 'right') ? o : '';
    } catch (e) { return ''; }
  }
  // 띠 자리 판단(stripFrame)에 넘길 Dock 정보 — 방향 설정 + 화면 전체 틀(screensArr 와 같은 차례). 보이는 영역과 전체 틀을 맞대 보면
  // Dock 이 보이게 붙은 화면·옆을 알 수 있다(자동 숨김이면 안 줄어 「모름」) · 전체 틀로 다른 모니터와 맞닿은 끝을 잰다. 읽기만 한다
  function dockInfo() {
    var full = [], all = $.NSScreen.screens;
    for (var i = 0; i < all.count; i++) { var f = all.objectAtIndex(i).frame; full.push([f.origin.x, f.origin.y, f.size.width, f.size.height]); }
    return { side: dockSide(), full: full };
  }
  function hexColor(hex, a) { return $.NSColor.colorWithSRGBRedGreenBlueAlpha(parseInt(hex.slice(1, 3), 16) / 255, parseInt(hex.slice(3, 5), 16) / 255, parseInt(hex.slice(5, 7), 16) / 255, a); }
  function paintStrip(waiting) {
    makeStrip();
    strip.backgroundColor = waiting ? hexColor(STRIP_BLUE, 1) : $.NSColor.colorWithSRGBRedGreenBlueAlpha(0.55, 0.57, 0.60, 0.85);
    // 풍선 글은 띠 보기에 단다 — 창(NSPanel)은 풍선 글을 받지 않는다(setToolTip: 없음 · 맥 JavaScript 다리는 창에 넣어도 오류 없이 버림 · 2026-12-14 확인)
    stripView.toolTip = waiting ? '답을 기다리는 이슈가 있습니다 · 올려 두거나 누르면 펼칩니다' : '이슈 창 · 올려 두거나 누르면 펼칩니다';
    tlog('strip color=' + (waiting ? 'blue' : 'grey'));
  }
  function makeStrip() {
    if (strip) return;
    strip = $.NSPanel.alloc.initWithContentRectStyleMaskBackingDefer($.NSMakeRect(0, 0, STRIP_W, STRIP_H),
            $.NSWindowStyleMaskBorderless | $.NSWindowStyleMaskNonactivatingPanel, $.NSBackingStoreBuffered, false);
    strip.level = $.NSFloatingWindowLevel;
    strip.hidesOnDeactivate = false;
    strip.floatingPanel = true;
    strip.releasedWhenClosed = false;
    strip.becomesKeyOnlyIfNeeded = true;
    strip.hasShadow = true;
    strip.collectionBehavior = $.NSWindowCollectionBehaviorCanJoinAllSpaces | $.NSWindowCollectionBehaviorFullScreenAuxiliary;
    stripView = $.PMCCIssueStripView.alloc.initWithFrame($.NSMakeRect(0, 0, STRIP_W, STRIP_H));
    stripView.autoresizingMask = $.NSViewWidthSizable | $.NSViewHeightSizable;
    // 둘레 줄(바깥 어두운 1pt · 안쪽 흰 2pt) — 어떤 바탕화면에서도 띠 테두리가 보이게. 가운데는 투명이라 채움색(창 바탕색)은 그대로
    try {
      stripView.imageFrameStyle = $.NSImageFrameNone;
      stripView.imageScaling = $.NSImageScaleAxesIndependently;
      stripView.editable = false;
      stripView.image = stripRingImage(STRIP_W, STRIP_H);
    } catch (e) { log('띠 테두리를 못 그림(채움색만 보임): ' + e); }
    // 들어옴·나감 | 앱이 앞이 아니어도 | 보이는 칸 그대로 — 띠는 창 위임자(ctl)를 두지 않는다(띠 크기가 창 크기로 저장되지 않게)
    stripView.addTrackingArea($.NSTrackingArea.alloc.initWithRectOptionsOwnerUserInfo(stripView.bounds, 0x01 | 0x80 | 0x200, stripView, $.nil));
    strip.contentView = stripView;
  }
  function stopHoverTimer() { if (hoverTimer) { hoverTimer.invalidate; hoverTimer = null; } }

  // ── 접는 움직임 ── 노란 단추로 접을 때 창 자리에서 띠 자리로 줄어드는 빈 창(그림자 창)을 FLY_S 초 동안 보인다(자리는 ⟦창 판단⟧ flyFrames).
  // 진짜 창은 이미 숨겼고 크기·자리를 건드리지 않는다(저장된 창 크기가 그대로 · 웹 보기가 다시 그려지지 않음).
  // 그림자 창은 마우스를 받지 않고(띠 올려 두기·누르기가 그대로 띠로 감) 입력 자리·앞자리를 가져가지 않는다. 움직임 줄이기를 켜면 보이지 않는다
  function reduceMotion() {
    if (env('PMCC_IW_RM') === '1') return true;
    try { return !!$.NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion; } catch (e) { return false; }
  }
  function makeGhost() {
    if (ghost) return;
    ghost = $.NSPanel.alloc.initWithContentRectStyleMaskBackingDefer($.NSMakeRect(0, 0, STRIP_W, STRIP_H),
            $.NSWindowStyleMaskBorderless | $.NSWindowStyleMaskNonactivatingPanel, $.NSBackingStoreBuffered, false);
    ghost.level = $.NSFloatingWindowLevel;
    ghost.hidesOnDeactivate = false;
    ghost.floatingPanel = true;
    ghost.releasedWhenClosed = false;
    ghost.becomesKeyOnlyIfNeeded = true;
    ghost.ignoresMouseEvents = true;
    ghost.hasShadow = false;
    ghost.opaque = false;
    ghost.backgroundColor = $.NSColor.clearColor;
    ghost.collectionBehavior = $.NSWindowCollectionBehaviorCanJoinAllSpaces | $.NSWindowCollectionBehaviorFullScreenAuxiliary;
    try {
      ghostBox = $.NSBox.alloc.initWithFrame($.NSMakeRect(0, 0, STRIP_W, STRIP_H));
      ghostBox.boxType = $.NSBoxCustom;
      ghostBox.titlePosition = $.NSNoTitle;
      ghostBox.borderWidth = 2;
      ghostBox.cornerRadius = 8;
      ghostBox.borderColor = $.NSColor.colorWithSRGBRedGreenBlueAlpha(1, 1, 1, 0.9);
      ghostBox.autoresizingMask = $.NSViewWidthSizable | $.NSViewHeightSizable;
      ghost.contentView = ghostBox;
    } catch (e) { ghostBox = null; log('움직임 테두리를 못 그림: ' + e); }
  }
  function stopFly() {
    if (flyTimer) { flyTimer.invalidate; flyTimer = null; }
    flyQueue = [];
    if (ghost) ghost.orderOut($.nil);
  }
  function fly(from, to, waiting) {
    stopFly();
    if (reduceMotion()) { tlog('fly skipped reduce-motion'); return; }
    var frames = flyFrames(from, to, FLY_STEPS);
    if (!frames.length) return;
    try {
      makeGhost();
      var fill = waiting ? hexColor(STRIP_BLUE, 0.35) : $.NSColor.colorWithSRGBRedGreenBlueAlpha(0.55, 0.57, 0.60, 0.35);
      if (ghostBox) ghostBox.fillColor = fill; else ghost.backgroundColor = fill;
      ghost.setFrameDisplay($.NSMakeRect(from[0], from[1], from[2], from[3]), false);
      ghost.orderFrontRegardless;
      flyQueue = frames;
      flyTimer = $.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(FLY_S / FLY_STEPS, ctl, 'flyStep:', $.nil, true);
      $.NSRunLoop.currentRunLoop.addTimerForMode(flyTimer, $.NSRunLoopCommonModes);
      tlog('fly ' + from.join(',') + ' > ' + to.join(','));
    } catch (e) { stopFly(); log('접는 움직임 오류: ' + e); }
  }
  function flyStep() {
    var f = flyQueue.shift();
    if (!f || !ghost) { stopFly(); tlog('fly done'); return; }
    ghost.setFrameDisplay($.NSMakeRect(f[0], f[1], f[2], f[3]), true);
  }

  // ── 메뉴 막대 「이슈」 ── 판단(아이콘 모양 · 누르면 할 일 · 주인 · 알림 글)은 ⟦창 판단⟧ 의 menuLook·menuAction·menuOwner·parseMenuNote · 그림은 ⟦메뉴 막대 그림⟧.
  // 한 맥에 「이슈」 하나: 창끼리 분산 알림(MENU_NOTE · 같은 사용자 안에서만 오감)으로 「여기 있음」을 MENU_HERE_S 초마다 알리고 가장 작은 창 번호가
  // 둔다. 누르면 주인 창이 제 상태로 펴기·접기를 정해 그대로 하고, 다른 창에도 같은 것을 알린다(창이 여럿이면 함께 펴지고 접힌다).
  // 누르기는 앱을 앞으로 올리지 않는다(메뉴 막대 단추) · 펴기는 앞으로 꺼내기와 같은 길(입력 자리를 안 가져감 · Dock 에서 꺼내면 입력 자리 지키기).
  function menuPost(op) {
    $.NSDistributedNotificationCenter.defaultCenter.postNotificationNameObjectUserInfoDeliverImmediately($(MENU_NOTE), $(op + ':' + MY_PID), $.nil, true);
  }
  function menuDrop() {
    if (!menuItem) return;
    try { $.NSStatusBar.systemStatusBar.removeStatusItem(menuItem); } catch (e) { log('메뉴 막대 「이슈」를 못 치움: ' + e); }
    menuItem = null;
    tlog('menubar drop');
  }
  function menuSync() {
    if (!MENU_ON) return;
    if (core.S.closing) { menuDrop(); return; }
    if (nowS() < menuReadyAt) return;                   // 처음 뜬 뒤 잠깐은 다른 창의 답을 듣는다
    if (!menuOwner(MY_PID, menuHeard, nowS())) { menuDrop(); return; }
    if (!menuItem) {
      menuItem = $.NSStatusBar.systemStatusBar.statusItemWithLength($.NSVariableStatusItemLength);
      menuItem.button.target = ctl; menuItem.button.action = 'menuClick:';
      menuItem.button.imagePosition = $.NSImageLeft;     // 아이콘 왼쪽 · 답 기다림 수는 그 오른쪽 글
      menuShown = '';
      tlog('menubar own');
    }
    var L = menuLook(menuN, menuWaiting);
    if (L.key === menuShown) return;
    try {
      menuItem.button.image = menuImage(L.dot, L.blue);
      menuItem.button.title = L.title;
    } catch (e) {                                        // 그림을 못 그리면 글자로(0.11.1 모양) — 항목이 비어 안 보이지 않게
      log('메뉴 막대 아이콘을 못 그림(글자로 보임): ' + e);
      menuItem.button.image = $.nil;
      menuItem.button.title = L.title ? '이슈 ●' + L.title : (L.dot ? '이슈 ●' : '이슈');
    }
    menuItem.button.toolTip = L.label;
    menuItem.button.setAccessibilityLabel(L.label);
    menuShown = L.key;
    tlog('menubar look ' + L.key);
  }
  function menuImage(dot, blue) {                        // 네 벌(평소·점 × 흑백·파랑) 한 번씩만 그려 둔다
    var k = (dot ? 'dot' : 'plain') + (blue ? '-blue' : '');
    if (!menuImgs[k]) menuImgs[k] = menuIconImage(dot, blue);
    return menuImgs[k];
  }
  function menuState() { return { collapsed: !!(edge && edge.E.collapsed), mini: !!panel.miniaturized, visible: !!panel.visible }; }
  function menuDo(op) {                                  // 이 창에서 펴기·접기(메뉴 막대 방식으로 기록)
    if (core.S.closing) return;
    if (op === 'fold') { if (menuAction(menuState()) === 'fold') edge.collapse('menubar'); return; }
    if (edge.E.collapsed) { edge.expand('menubar'); return; }
    if (panel.miniaturized) {
      FOCUS.pendingShow = 'menubar';
      try { keyGuard.commandShow(); } catch (e) { log('입력 자리 지키기 오류: ' + e); }
      panel.deminiaturize($.nil);
    }
    panel.orderFrontRegardless;
  }
  function menuClick() {
    var op = menuAction(menuState());
    menuDo(op);
    menuPost(op);                                        // 다른 창도 같은 쪽으로
    tlog('menubar click ' + op);
  }
  function menuNote(text) {
    var m = parseMenuNote(text);
    if (!m || m.pid === MY_PID) return;
    if (m.op === 'bye') delete menuHeard[m.pid]; else menuHeard[m.pid] = nowS();
    if (m.op === 'who') menuPost('here');                // 새로 뜬 창이 묻는다 — 곧바로 답한다
    if (m.op === 'show' || m.op === 'fold') menuDo(m.op);
    menuSync();
  }
  function menuTick() {
    var t = nowS();
    for (var k in menuHeard) if (t - menuHeard[k] > 2 * MENU_TTL_S) delete menuHeard[k];
    menuPost('here');
    menuSync();
  }
  function menuStart() {
    menuReadyAt = nowS() + MENU_SETTLE_S;
    menuPost('who');
    $.NSRunLoop.currentRunLoop.addTimerForMode($.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(MENU_SETTLE_S + 0.05, ctl, 'menuTick:', $.nil, false), $.NSRunLoopCommonModes);
    menuTimer = $.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(MENU_HERE_S, ctl, 'menuTick:', $.nil, true);
    $.NSRunLoop.currentRunLoop.addTimerForMode(menuTimer, $.NSRunLoopCommonModes);
  }
  function menuBye() {                                   // 닫힐 때 — 「이슈」를 치우고 다른 창이 곧바로 이어받게 「떠남」을 알린다
    if (!MENU_ON) return;
    if (menuTimer) { menuTimer.invalidate; menuTimer = null; }
    menuDrop();
    menuPost('bye');
  }
  function screensChanged() {
    try { fitMax(); } catch (e) {}
    if (edge) edge.screens();
  }
  // Dock 에서 명령(앞으로 꺼내기)으로 꺼낸 창은 글자 입력을 받는 상태가 된다(반증 2026-12-10 ③) — 판단은 ⟦창 판단⟧ 의 makeKeyGuard,
  // 여기서는 맥 창 다리만(아래 keyGuard). 지금 처리 중인 사건이 이 창을 누른 것인가 — 원님이 눌러 입력 자리를 가진 경우는 지키기를 끝낸다
  function clickedPanel() {
    var ev = app.currentEvent;
    if (!ev || ev.isNil()) return false;
    var t = Number(ev.type);
    if (t !== 1 && t !== 3 && t !== 25) return false;      // 왼쪽 · 오른쪽 · 그 밖 단추 누름
    return Number(ev.windowNumber) === Number(panel.windowNumber) && $.NSProcessInfo.processInfo.systemUptime - Number(ev.timestamp) < 1;
  }

  // ── 치우기 기록 ── 시각·종류·방식 한 줄 · 파일 600 · 64KB 넘으면 새 쪽 절반(판단은 moveLine · trimMoves)
  var MOVES_FILE = STATE + '/' + 'issue_window_moves.jsonl';
  function private600(path) {
    $.NSFileManager.defaultManager.setAttributesOfItemAtPathError($.NSDictionary.dictionaryWithObjectForKey($(384), $.NSFilePosixPermissions), $(path), null);
  }
  function noteMove(kind, how) {
    var line = moveLine(nowIso(), kind, how);
    if (!line) return;
    try {
      var fm = $.NSFileManager.defaultManager;
      if (!fm.fileExistsAtPath($(MOVES_FILE))) {
        fm.createFileAtPathContentsAttributes($(MOVES_FILE), $('').dataUsingEncoding($.NSUTF8StringEncoding),
                                              $.NSDictionary.dictionaryWithObjectForKey($(384), $.NSFilePosixPermissions));
      }
      appendLine(MOVES_FILE, line);
      var a = fm.attributesOfItemAtPathError($(MOVES_FILE), null);
      if (!a.isNil() && Number(a.fileSize) > MOVES_MAX) {
        var all = readText(MOVES_FILE);
        if (all !== null) writeText(MOVES_FILE, trimMoves(all, MOVES_MAX));
      }
      private600(MOVES_FILE);
      tlog('move ' + kind + ' ' + how);
    } catch (e) { log('치우기 기록을 못 씀: ' + e); }
  }

  // ── 처음 뜰 때 가져간 앞 앱 돌려주기(판단은 giveBackOk) ──
  function giveBackFront(why) {
    if (FOCUS.gaveBack || !PREV_FRONT || PREV_FRONT.isNil()) return;
    var front = $.NSWorkspace.sharedWorkspace.frontmostApplication;
    if (!front || front.isNil() || front.processIdentifier !== MY_PID) return;     // 앞 앱을 안 가져갔으면 할 일 없음
    if (!giveBackOk(nowS() - STARTED_AT, PREV_FRONT.processIdentifier, MY_PID) || PREV_FRONT.terminated) return;
    FOCUS.gaveBack = true;
    PREV_FRONT.activateWithOptions(0);
    log('처음 뜰 때 가져간 앞 앱을 돌려줌(' + why + ')');
    tlog('gave-back ' + why);
  }

  // ── 점검 신호(PMCC_IW_TEST_OUT 가 있을 때만 · 마우스·키 흉내 대신 같은 함수를 부른다) ──
  function testCmd(c) {
    tlog('test-cmd ' + c);
    if (c === 'yellow') miniBtn.performClick($.nil);
    else if (c === 'strip-click') {
      if (!strip) return;
      var ev = $.NSEvent.mouseEventWithTypeLocationModifierFlagsTimestampWindowNumberContextEventNumberClickCountPressure($.NSEventTypeLeftMouseDown,
               $.NSMakePoint(STRIP_W / 2, STRIP_H / 2), 0, $.NSProcessInfo.processInfo.systemUptime, strip.windowNumber, $.nil, 0, 1, 1.0);
      strip.sendEvent(ev);
    }
    else if (c === 'strip-hover') edge.hoverIn();
    else if (c === 'strip-leave') edge.hoverOut();
    else if (c === 'minimize') panel.miniaturize($.nil);
    else if (c === 'perform-minimize') panel.performMiniaturize($.nil);
    else if (c === 'deminiaturize') panel.deminiaturize($.nil);
    else if (c === 'screens') screensChanged();
    else if (c === 'menubar') menuClick();
    else if (c === 'state') {
      var f = $.NSWorkspace.sharedWorkspace.frontmostApplication, sf = strip ? strip.frame : null;
      tlog('state ' + JSON.stringify({ collapsed: edge.E.collapsed, panelVisible: !!panel.visible, mini: !!panel.miniaturized,
        stripVisible: strip ? !!strip.visible : false, strip: sf ? [Math.round(sf.origin.x), Math.round(sf.origin.y), Math.round(sf.size.width), Math.round(sf.size.height)] : null,
        waiting: edge.E.waiting, panelKey: !!panel.isKeyWindow, front: (f && !f.isNil()) ? ObjC.unwrap(f.localizedName) : '-', frontPid: (f && !f.isNil()) ? f.processIdentifier : -1,
        tileTitle: ObjC.unwrap(panel.miniwindowTitle), tileImage: !!tileImage, frame: frameNow(), saved: prefs.frame || null,
        menu: menuItem ? { on: MENU_ON, own: true, title: ObjC.unwrap(menuItem.button.title), image: !menuItem.button.image.isNil(),
                           template: !menuItem.button.image.isNil() && !!menuItem.button.image.isTemplate, label: ObjC.unwrap(menuItem.button.accessibilityLabel),
                           tip: ObjC.unwrap(menuItem.button.toolTip), look: menuShown } : { on: MENU_ON, own: false } }));
    }
  }

  function finish() {
    if (core.S.closing) return;
    core.close();
    try { menuBye(); } catch (e) { log('메뉴 막대 「이슈」 치우기 오류: ' + e); }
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
        try { if (edge && edge.show()) { tlog('show'); return; } } catch (e) { log('띠 펴기 오류: ' + e); }   // 접혀 있으면 펴는 것이 곧 앞으로 꺼내기
        if (panel.miniaturized) {
          FOCUS.pendingShow = 'command';
          try { keyGuard.commandShow(); } catch (e) { log('입력 자리 지키기 오류: ' + e); }
          panel.deminiaturize($.nil);
        }
        panel.orderFrontRegardless; tlog('show'); } },
      'quit:': { types: ['void', ['id']], implementation: function (t) { closeWindow(); } },
      // ── 가장자리 띠 · 최소화 칸 · 첫 실행 초점 ──
      'collapse:': { types: ['void', ['id']], implementation: function (s) { try { edge.collapse('yellow'); } catch (e) { log('띠로 접기 오류: ' + e); } } },
      'stripHover:': { types: ['void', ['id']], implementation: function (t) { hoverTimer = null; try { edge.hoverFire(); } catch (e) { log('띠 펴기 오류: ' + e); } } },
      'flyStep:': { types: ['void', ['id']], implementation: function (t) { try { flyStep(); } catch (e) { stopFly(); log('접는 움직임 오류: ' + e); } } },
      'menuClick:': { types: ['void', ['id']], implementation: function (s) { try { menuClick(); } catch (e) { log('메뉴 막대 「이슈」 누르기 오류: ' + e); } } },
      'menuNote:': { types: ['void', ['id']], implementation: function (n) { try { menuNote(n.object.isNil() ? '' : ObjC.unwrap(n.object)); } catch (e) { log('메뉴 막대 알림 오류: ' + e); } } },
      'menuTick:': { types: ['void', ['id']], implementation: function (t) { try { menuTick(); } catch (e) { log('메뉴 막대 「이슈」 오류: ' + e); } } },
      'screensChanged:': { types: ['void', ['id']], implementation: function (n) { try { screensChanged(); } catch (e) { log('화면 바뀜 처리 오류: ' + e); } } },
      'windowWillMiniaturize:': { types: ['void', ['id']], implementation: function (n) { applyTile(); } },
      'windowDidMiniaturize:': { types: ['void', ['id']], implementation: function (n) { noteMove('hide', 'dock'); tlog('miniaturized'); } },
      'windowDidDeminiaturize:': { types: ['void', ['id']], implementation: function (n) {
        noteMove('show', FOCUS.pendingShow || 'dock');
        var byCommand = FOCUS.pendingShow === 'command' || FOCUS.pendingShow === 'menubar';
        FOCUS.pendingShow = ''; tlog('deminiaturized key=' + !!panel.isKeyWindow);
        try {
          if (byCommand) keyGuard.deminiaturized();
        } catch (e) { log('입력 자리 내려놓기 오류: ' + e); } } },
      'windowDidBecomeKey:': { types: ['void', ['id']], implementation: function (n) { try { keyGuard.becameKey(clickedPanel()); } catch (e) { log('입력 자리 확인 오류: ' + e); } } },
      'keyCheck:': { types: ['void', ['id']], implementation: function (t) { try { keyGuard.check('timer'); } catch (e) { log('입력 자리 내려놓기 오류: ' + e); } } },
      'becameActive:': { types: ['void', ['id']], implementation: function (n) {
        $.NSRunLoop.currentRunLoop.addTimerForMode($.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(0.05, ctl, 'giveBack:', $.nil, false), $.NSRunLoopCommonModes); } },
      'giveBack:': { types: ['void', ['id']], implementation: function (t) { try { giveBackFront('start'); } catch (e) { log('앞 앱 돌려주기 오류: ' + e); } } },
      'testCmd:': { types: ['void', ['id']], implementation: function (n) {
        var o = n.object.isNil() ? '' : ObjC.unwrap(n.object), m = /^(\d+):(.+)$/.exec(o);
        if (!m || Number(m[1]) !== MY_PID) return;
        try { testCmd(m[2]); } catch (e) { tlog('test-cmd error ' + e); } } },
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
  // 띠 보기 = 그림 보기(NSImageView)의 하위 — 둘레 줄 그림을 자기가 보인다. 줄 그림을 따로 붙인 아래 보기로 두면 누르기가 그 보기로 가
  // 아래 mouseDown 이 안 불린다(그래서 하위 보기를 두지 않는다). 누르기·올려 두기·첫 누르기는 아래 메서드가 그대로 받는다
  ObjC.registerSubclass({
    name: 'PMCCIssueStripView',
    superclass: 'NSImageView',
    methods: {
      'acceptsFirstMouse:': { types: ['bool', ['id']], implementation: function (ev) { return true; } },
      'mouseDown:': { types: ['void', ['id']], implementation: function (ev) { try { edge.click(); } catch (e) { log('띠 누르기 오류: ' + e); } } },
      'mouseEntered:': { types: ['void', ['id']], implementation: function (ev) { try { edge.hoverIn(); } catch (e) { log('띠 올리기 오류: ' + e); } } },
      'mouseExited:': { types: ['void', ['id']], implementation: function (ev) { try { edge.hoverOut(); } catch (e) {} } }
    }
  });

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
  var edge = makeEdge({
    now: nowS, buttons: function () { return Number($.NSEvent.pressedMouseButtons) || 0; }, panelFrame: frameNow, screens: screensArr,
    main: function () { return visArr($.NSScreen.mainScreen); }, dock: dockInfo,
    placeStrip: function (f) { makeStrip(); strip.setFrameDisplay($.NSMakeRect(f[0], f[1], f[2], f[3]), true); },
    showStrip: function () { makeStrip(); strip.orderFrontRegardless; },
    hideStrip: function () { if (strip) strip.orderOut($.nil); },
    hidePanel: function () { panel.orderOut($.nil); },
    showPanel: function (f) {
      if (f) { panel.setFrameDisplay($.NSMakeRect(f[0], f[1], f[2], f[3]), false); log('펼칠 때 창 자리를 다시 맞춤 ' + f.join(',')); }
      panel.level = $.NSFloatingWindowLevel;
      panel.orderFrontRegardless;
      fitMax();
    },
    paint: paintStrip, note: noteMove,
    fly: fly, stopFly: stopFly,
    saveFrame: function () { if (saveTimer) { saveTimer.invalidate; saveTimer = null; } prefs.frame = frameNow(); savePrefs(); },
    timer: function (s) {
      stopHoverTimer();
      hoverTimer = $.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(s, ctl, 'stripHover:', $.nil, false);
      $.NSRunLoop.currentRunLoop.addTimerForMode(hoverTimer, $.NSRunLoopCommonModes);
    },
    cancelTimer: stopHoverTimer, tlog: tlog,
    closing: function () { return core.S.closing; }, minimized: function () { return !!panel.miniaturized; }
  }, { minWH: [W0, H_MIN], defWH: [W0, H0] });
  // 명령으로 Dock 에서 꺼낸 창의 입력 자리 — 판단은 ⟦창 판단⟧ 의 makeKeyGuard. 창을 한 번 내렸다 다시 올리면 입력 자리를 내놓는다
  // (becomesKeyOnlyIfNeeded 라 다시 올려도 안 가져감 · 원님이 창을 누르면 그때 받는다)
  var keyGuard = makeKeyGuard({
    now: nowS, isKey: function () { return !!panel.isKeyWindow; },
    pressing: function () { return (Number($.NSEvent.pressedMouseButtons) || 0) !== 0; },
    minimized: function () { return !!panel.miniaturized; },
    drop: function () { panel.orderOut($.nil); panel.orderFrontRegardless; return !!panel.isKeyWindow; },
    later: function (s) {
      $.NSRunLoop.currentRunLoop.addTimerForMode($.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(s, ctl, 'keyCheck:', $.nil, false), $.NSRunLoopCommonModes);
    },
    tlog: tlog
  });
  // 노란 단추 = 화면 옆 끝 띠로 접기(Dock 으로 내리지 않음 · 원님 DEC-20261210-287 1). 제목 막대 두 번 누르기 등 다른 길의 Dock 최소화는 그대로
  try {
    miniBtn = panel.standardWindowButton($.NSWindowMiniaturizeButton);
    if (miniBtn && !miniBtn.isNil()) { miniBtn.target = ctl; miniBtn.action = 'collapse:'; miniBtn.toolTip = '화면 옆 끝의 띠로 접기(띠에 올려 두거나 누르면 펼침)'; }
  } catch (e) { log('노란 단추를 띠 접기로 못 바꿈: ' + e); }
  $.NSNotificationCenter.defaultCenter.addObserverSelectorNameObject(ctl, 'screensChanged:', $.NSApplicationDidChangeScreenParametersNotification, $.nil);
  $.NSNotificationCenter.defaultCenter.addObserverSelectorNameObject(ctl, 'becameActive:', $.NSApplicationDidBecomeActiveNotification, $.nil);
  if (TESTING) $.NSDistributedNotificationCenter.defaultCenter.addObserverSelectorNameObject(ctl, 'testCmd:', $('kr.pmcc.issue-window.test'), $.nil);
  $.NSDistributedNotificationCenter.defaultCenter.addObserverSelectorNameObject(ctl, 'showMe:', $(SHOW_NOTE), $.nil);
  $.NSDistributedNotificationCenter.defaultCenter.addObserverSelectorNameObject(ctl, 'checkGone:', $(CHECK_NOTE), $.nil);
  if (MENU_ON) { $.NSDistributedNotificationCenter.defaultCenter.addObserverSelectorNameObject(ctl, 'menuNote:', $(MENU_NOTE), $.nil); try { menuStart(); } catch (e) { log('메뉴 막대 「이슈」를 못 둠: ' + e); } }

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
  [0.2, 1.0].forEach(function (s) { rl.addTimerForMode($.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(s, ctl, 'giveBack:', $.nil, false), $.NSRunLoopCommonModes); });
  app.run;
}
