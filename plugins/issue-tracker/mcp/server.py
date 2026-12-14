#!/usr/bin/env python3
"""issue-tracker 도구 서버(MCP · stdio · 줄마다 JSON-RPC 2.0). 표준 라이브러리만 · python3.9 호환 · 네트워크는 plugin_update 만
(새 판 확인 = lib/update_check 의 공개 주소·gh 읽기 · 받기 = 이 맥의 claude plugin 명령 · ISSUE_TRACKER_UPDATE_CHECK=0 이면 둘 다 안 함).

도구 셋: issue_new · issue_update · issue_list · issue_window · issue_connect · issue_organize · schedule_note · plugin_update.
plugin_update 는 이슈 추적기 새 판을 확인하거나(choice 비움) 사용자가 고른 대로 받는다(yes = 이 맥의 claude plugin 명령 · lib/update_check). 기록은 lib/issues_core.Store(이 컴퓨터 안 한 파일)에만 쓴다.
schedule_note 는 이슈 창 「예약」 칸에 바깥 예약(aside·Slack·메일·맥 정기 작업 등 저절로 안 잡히는 것)을 적는다(lib/schedules · 따로 한 파일 ·
이슈 체계가 아니라서 PM 폴더·연결된 폴더에서도 된다). 도구 설명에 언제 쓰는지 적어 두지만, 연결 도구는
처음에 이름만 보이고 설명은 Claude 가 찾아볼 때 읽힌다(2026-12-01 격리 실측 · ToolSearch) — 그래서 훅이 예약 발송 꼴 명령 뒤에 도구 이름을 알려 준다.
예약 칸 부분(lib/schedules)을 못 읽어도 이슈 도구는 돈다(이 도구만 목록에서 빠짐).
issue_window 는 맥 이슈 창을 띄운다(lib/window_launch · 이미 떠 있으면 앞으로 · 맥이 아니면 안내 한 줄 · 기록은 안 바꿈).
pmcc-core 의 PM 폴더와 다른 곳(PM 이슈 파일·Mindshare·md 폴더·할 일 파일·GitHub)에 연결된 폴더에서는 issue_new·issue_update 를
거절한다(isError · 까닭 글 · lib/connect/registry.write_refusal). 사람이 /issue-tracker:new 로 불러도 같은 도구라 서버는 모델 호출과
가를 수 없으므로 똑같이 거절한다. issue_list(보기)는 된다.
이슈 자동 정리 규칙(issues_core.guide_text): ISSUE_TRACKER_GUIDE 에 desc 가 있으면(기본) issue_new 도구 설명 끝에, mcp 가 있으면
initialize 답의 instructions 에 싣는다. 거절하는 폴더(PM 폴더 · 다른 곳에 연결된 폴더)에서는 어디에도 싣지 않는다(만들 수 없는 곳에서
「알아서 만들라」고 하지 않게). issue_new 는 만든 뒤 사용자에게 알릴 한 줄(issues_core.new_notice · 120자 안)을 돌려준다.
다른 프로그램이 띄운 자동 작업(issues_core.headless · 원님 기준 Q7 · 이 서버를 띄운 claude 의 명령줄이 먼저 · 못 읽으면 진입점)에서는
규칙을 어디에도 싣지 않고(guide_places 가 빈다) issue_new 가 만들지 않고 한 줄(issues_core.HEADLESS_TEXT), issue_connect 에 고른 값을 주면
고르지 않고 한 줄(HEADLESS_CONNECT_TEXT · 사람이 고를 물음 · 목록 보기는 됨)을 돌려준다. 보기(issue_list) · 바꾸기는 그대로.
issue_organize 는 이미 있는 이슈 정리(lib/organize · 2026-12-09): 인자 없음 = 이 폴더 열린 이슈 전체 · moves = 안(사람에게 보일 글 ·
아직 안 옮김) · apply = 답을 기다리는 안을 한 번에 옮김(drop · change = 사용자가 고친 곳) · undo = 마지막 정리 되돌리기 · dismiss = 접기 ·
closing = 끝난 것 같은 열린 이슈를 묻는 글 · keep = 「아직 안 끝났어」 적기(lib/close_ask · 0.12.0 · 아무것도 안 닫음).
issue_update 의 ready=true 는 닫지 않고 「일을 마치고 확인을 기다림」만 적는다(다음 날 첫 대화의 닫기 후보).
자동 작업이면 모두 거절(organize.HEADLESS_TEXT) · PM 폴더 · 다른 곳에 연결한 폴더면 그곳 방식을 붙여 거절. 「사용자가 답한 뒤에만 옮긴다」는
훅(PreToolUse)이 지킨다 — 이 서버는 훅이 있는 화면인지 모르므로 도구 설명의 규약만 있다(앱 일반 대화). 이 서버가 지키는 것은
「이름이 같은 다른 폴더에서 보인 안은 옮기지 않는다」(안에 보인 폴더의 전체 경로 열쇠 · organize.where_of)뿐이다. 보인 세션은 이 서버가
적지 않는다 — /clear 뒤에도 이 서버는 옛 세션 번호를 들고 있다(설치본 2.1.332 글자) · 같은 세션의 PostToolUse 훅이 결과의 안 표지로 붙인다.
훅이 없는 화면에도 정리 제안이 닿게 issue_new · issue_list 결과 끝에 한 번 붙인다(nudge_tail · 같은 폴더에 조르지 않음).
ISSUE_TRACKER_DEBUG_DIR 가 있으면(시험 때만) 그 폴더에 쓰는 자리·플러그인 자리·폴더 이름·CLAUDE_PLUGIN_DATA 를 받았는지·환경 변수 이름(값 아님)을 한 줄 적는다.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib", "connect"))
import issues_core as ic  # noqa: E402
import registry  # noqa: E402
import connected as CN  # noqa: E402
try:
    import schedules as SC  # noqa: E402  예약 칸이 깨져도 이슈 도구는 돈다
except Exception:  # noqa: BLE001
    SC = None
try:
    import update_check as UC  # noqa: E402  새 판 알림이 깨져도 이슈 도구는 돈다
except Exception:  # noqa: BLE001
    UC = None
try:
    import organize as OG  # noqa: E402  이미 있는 이슈 정리가 깨져도 이슈 도구는 돈다(그 도구만 목록에서 빠짐)
except Exception:  # noqa: BLE001
    OG = None

PROTO_DEFAULT = "2025-06-18"

TOOLS = [
    {"name": "issue_new",
     "description": "이슈 하나를 만든다. 번호는 ISS-YYMMDD-<name> 으로 붙는다(이 컴퓨터 날짜 · 같은 날 같은 name 이면 끝에 -2). "
                    "parent 를 주면 그 이슈의 서브가 된다(서브의 서브 = 엑스트라 · 계층은 번호가 아니라 부모로 이어진다). "
                    "메인·서브·엑스트라 3단까지만 만든다(엑스트라 밑은 거절 · 같은 서브 밑 형제 엑스트라로). "
                    "later=true 면 보류(나중에)로 만든다. until=YYYY-MM-DD 면 그날까지 보류. "
                    "만들면 사용자에게 알릴 한 줄을 돌려준다.",
     "inputSchema": {"type": "object", "properties": {
         "title": {"type": "string", "description": "짧은 제목(20자 안팎)"},
         "name": {"type": "string", "description": "코드명: 제목을 보고 지은 영어 소문자 낱말 2~4개를 붙임표로(예: login-error-fix · "
                                                   "32자까지 · 첫 낱말은 글자로 시작). 사용자가 이름을 말하면 그것을 그 꼴로"},
         "parent": {"type": "string", "description": "부모 이슈 번호(예: ISS-261201-login-error-fix · 코드명만 써도 같은 이름이 하나면 됨)"},
         "later": {"type": "boolean", "description": "나중에 할 일이면 true(보류)"},
         "until": {"type": "string", "description": "보류를 풀 날짜 YYYY-MM-DD(선택)"},
         "from": {"type": "string", "description": "새 메인이 어느 이슈에서 이어졌나(끝난 이슈의 후속 등 · parent 없이 만들 때만 · "
                                                   "목록과 창에 「(X에서 파생)」으로 보인다)"},
         "by": {"type": "string", "enum": ["user", "claude"],
                "description": "만든 까닭: user = 사용자가 시키거나 「예」라고 한 일 · claude = 사용자가 말하지 않았는데 Claude 가 일하다 찾아 "
                               "만든 일. 부모를 닫을 때 하위를 가르는 데 쓴다(모르면 비움 = 사용자 일처럼 다룸)"}},
         "required": ["title", "name"]}},
    {"name": "issue_update",
     "description": "이슈의 상태(진행·보류·끝남·취소)나 제목을 바꾼다. 열린 하위가 있는 이슈를 끝낼 때는 사용자에게 바로 묻지 않고 "
                    "하위마다 먼저 가른다: close(같이 끝냄: 닫는 말이 그 하위까지 덮음 · 부모를 위한 일이라 부모 결과로 끝남 · 이미 해결) · "
                    "detach(떼어 냄: 사용자가 계속 원하는 별개 결과물이 남음 · 맨 위 이슈로 남고 「(부모에서 파생)」이 붙음) · "
                    "keep(부모 안 닫음: 지금 하는 부모 일의 남은 부분). " + ic.NO_BASELESS_CLOSE + ". "
                    "서브 아래 일(엑스트라)도 번호로 가를 수 있고, 사용자가 만든 일은 그 번호에 close 가 있어야 닫힌다(윗일에만 close 를 주면 "
                    "그 아래 사용자 일은 도구가 묻는다). 판단이 안 서는 일은 subs 에서 빼면 기본값이다"
                    "(Claude 가 만든 일이면서 보류였거나 하루 넘음 = 같이 끝냄 · 사용자가 「나중에」로 남긴 일 = 떼어 냄 · 그 밖 = 사용자에게 물음). "
                    "애매한 것이 남으면 아무것도 안 바꾸고 사용자에게 할 물음 한 줄을 돌려준다. 닫기 한 번에 한 번만 묻고, 답을 받은 뒤 다시 부른다. "
                    "subs 없이 끝내려 하면 아래 일 목록과 기본값을 돌려준다(아무것도 안 바꿈). 처리하면 사용자에게 알릴 한 줄을 돌려준다. "
                    "끝낸 부모를 진행으로 다시 열면 그 닫기에서 같이 끝낸 일도 닫기 전 상태로 되살아난다. "
                    "detach=true 면 이 이슈만 부모에서 떼어 맨 위로 올린다. parent=<번호> 면 이 이슈를 아래 일째 그 이슈 밑으로 옮긴다"
                    "(끝난 이슈 밑 · 자기 아래 · 3단을 넘기는 옮김은 거절). 번호(이름)는 바뀌지 않는다. "
                    "ready=true 면 닫지 않고 「일을 마치고 확인을 기다림」만 적는다(네 일이 다 끝났는데 사용자가 끝났다고 하지 않았을 때 · "
                    "다음 날 첫 대화에서 이슈 추적기가 닫을지 한 번에 묻는다).",
     "inputSchema": {"type": "object", "properties": {
         "code": {"type": "string", "description": "이슈 번호(예: ISS-261201-login-error-fix · 코드명만 써도 같은 이름이 하나면 됨)"},
         "status": {"type": "string", "enum": ["진행", "보류", "끝남", "취소"]},
         "title": {"type": "string"},
         "subs": {"description": "열린 하위가 있는 이슈를 끝낼 때 일마다 가름: {\"<번호>\": \"close\"|\"detach\"|\"keep\"|\"ask\"} "
                                 "(서브와 그 아래 일 · 뺀 일은 기본값) · \"auto\" = 모두 기본값 · \"close\"/\"detach\" = 사용자가 전부 그렇게 "
                                 "하라고 했을 때(바로 밑 일에만 · 그 아래 사용자 일은 도구가 묻는다)",
                  "anyOf": [{"type": "object", "additionalProperties": {"type": "string", "enum": ["close", "detach", "keep", "ask"]}},
                            {"type": "string", "enum": ["auto", "close", "detach"]}]},
         "detach": {"type": "boolean"},
         "parent": {"type": "string", "description": "이 이슈를 그 이슈 밑으로 옮긴다(아래 일째 · 3단까지 · 사용자가 「○○ 밑으로」라고 할 때 · "
                                                     "detach 와 같이 주지 않는다)"},
         "until": {"type": "string", "description": "보류를 풀 날짜 YYYY-MM-DD(선택 · 그날 첫 대화에 「오늘 볼 일」로 알린다)"},
         "ready": {"type": "boolean", "description": "닫지 않고 「일을 마치고 확인을 기다림」만 적는다(사용자가 끝났다고 하지 않았을 때)"}},
         "required": ["code"]}},
    {"name": "issue_list",
     "description": "이 폴더의 진행 중인 메인 이슈와 그 아래 이슈들을 보여 준다(all=true 면 모든 폴더의 이슈 · 끝난 것 포함). "
                    "view=true 면 사람이 읽는 한 화면(/issue-tracker:issues 명령용)으로 돌려준다.",
     "inputSchema": {"type": "object", "properties": {"all": {"type": "boolean"}, "view": {"type": "boolean"}}}},
    {"name": "issue_window",
     "description": "맥 이슈 창(늘 위에 뜨는 작은 창)을 띄운다. 이미 떠 있으면 앞으로 꺼낸다. 사용자가 /issue-tracker:window 로 "
                    "청할 때만 쓴다. 맥이 아니면 안내 한 줄만 돌려준다. 이슈 기록은 바꾸지 않는다.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "issue_connect",
     "description": "이 폴더의 이슈를 어디와 이어서 볼지 저장한다(이슈 폴더 · 할 일 파일 · GitHub 이슈 · 이 컴퓨터 기록). "
                    "이슈 추적기가 첫 답 끝에 물어 달라고 한 질문에 사용자가 답했을 때, 또는 사용자가 /issue-tracker:connect 로 "
                    "청할 때만 쓴다. 사용자가 고른 것만 그대로 주고 대신 고르지 않는다. choice 없이 부르면 고를 곳 목록만 돌려준다"
                    "(아무것도 안 바꿈). 고를 곳은 이슈 추적기가 찾은 것이라 폴더를 따로 훑을 필요가 없다.",
     "inputSchema": {"type": "object", "properties": {
         "choice": {"type": "string", "description": "사용자가 고른 것: 번호(\"1\") · \"yes\"(예) · \"later\"(나중에) · "
                                                     "\"here\"(이 컴퓨터에만) · \"edit\"(제안을 고쳐서 적음). 비우면 목록"}}}},
] + ([OG.TOOL] if OG else []) + ([SC.TOOL] if SC else []) + ([UC.TOOL] if UC else [])


def tool_list(store):
    """도구 목록. ISSUE_TRACKER_GUIDE 에 desc 가 있으면(기본) issue_new 설명 끝에 자동 정리 규칙 전문을 싣는다
    (앱 일반 대화처럼 훅이 없는 화면에서도 규칙이 닿는 자리 · 4단계 실험). 거절하는 폴더에서는 싣지 않는다."""
    out = [dict(t) for t in TOOLS]
    if "desc" in ic.guide_places() and not refusal_here(store):
        for t in out:
            if t["name"] == "issue_new":
                t["description"] = t["description"] + "\n\n" + ic.guide_text(os.environ.get("ISSUE_TRACKER_STATUS", "tell"), "mcp")
    return out


def proj():
    return ic.proj_name(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def debug_note(store):
    d = os.environ.get("ISSUE_TRACKER_DEBUG_DIR")
    if not d:
        return
    try:
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "mcp-server.jsonl"), "a", encoding="utf-8") as fh:
            given = (os.environ.get("CLAUDE_PLUGIN_DATA") or "").strip()
            fh.write(json.dumps({"data_dir": store.dir, "proj": proj(), "pid": os.getpid(), "root": ic.PLUGIN_ROOT,
                                 "plugin_data_given": bool(given) and "${" not in given,
                                 "env_names": sorted(k for k in os.environ if k.startswith(("CLAUDE", "ISSUE_TRACKER")))},
                                ensure_ascii=False) + "\n")
    except OSError:
        pass


def set_aside_note(store):
    """이번 호출에서 깨진 저장 파일을 옆에 옮겼으면 그 자리를 알린다(조용히 새 설치처럼 보이지 않게 · 5단계)."""
    if not store.moved_aside:
        return ""
    return "\n(저장 파일을 읽을 수 없어 빈 목록으로 다시 시작했습니다. 원본은 옮겨 두었습니다 → %s)" % store.moved_aside


def run_tool(store, name, args):
    at = ic.now()
    pj = proj()
    store.moved_aside = None
    return run_tool_inner(store, name, args, at, pj) + set_aside_note(store)


def here():
    """이 서버가 선 작업 폴더. 지워진 폴더 등으로 못 읽으면 None."""
    try:
        return os.getcwd()
    except OSError:
        return None


def refusal_here(store):
    """이 자리에서 만들기·바꾸기를 거절할 까닭(PM 폴더 · 다른 곳에 연결된 폴더) 또는 None.
    연결 기억을 못 읽는 등 예외가 나도 PM 폴더 거절은 지키고, 서버는 답을 멈추지 않는다."""
    starts = (os.environ.get("CLAUDE_PROJECT_DIR"), here())
    try:
        return registry.write_refusal(store.dir, *starts)
    except Exception:  # noqa: BLE001
        return ic.pm_refusal(*starts)


def connected_text(store, at, show_all):
    """연결한 곳(md 폴더·할 일 파일·GitHub·PM 이슈 파일·Mindshare)의 이슈. 이 폴더 것은 펴고, 다른 폴더는 청할 때만 편다.
    읽다가 무엇이 깨져도 보기는 원래 기록만으로 돈다."""
    try:
        gs = CN.groups(store.dir, ic.local_date(at).isoformat())
        f = registry.connected_here(store.dir, os.environ.get("CLAUDE_PROJECT_DIR") or here())
        lines = CN.view_lines(gs, f[1] if f else None, show_all)
    except Exception:  # noqa: BLE001
        return ""
    return ("\n" + "\n".join(lines)) if lines else ""


def nudge_tail(store, at, pj):
    """훅이 없는 화면(앱 일반 대화)에도 정리 제안이 닿게: 이슈 만들기 · 보기 결과 끝에 한 번(lib/organize · 같은 폴더에 조르지 않음).
    자동 작업 · 규칙을 끈 자리 · 만들 수 없는 폴더에서는 안 한다. 무엇이 깨져도 결과는 그대로."""
    if OG is None or ic.headless() or not ic.rule_on(ic.guide_places()):
        return ""
    try:
        if refusal_here(store) or not OG.nudge_due(store.load(), at, pj, OG.mains(store.load(), pj)):
            return ""
        with store.tx() as db:
            text = OG.take_nudge(db, at, pj, "mcp")
    except Exception:  # noqa: BLE001
        return ""
    return ("\n\n" + text) if text else ""


def run_tool_inner(store, name, args, at, pj):
    if name == "issue_new" and ic.headless():   # 다른 프로그램이 띄운 자동 작업: 만들지 않고 한 줄(원님 기준 Q7 · 2026-12-09 7건)
        raise ic.TrackerError(ic.HEADLESS_TEXT)
    if OG and name == OG.TOOL_NAME:      # 이미 있는 이슈 정리(보기 · 안 · 옮기기 · 되돌리기 · 접기 · lib/organize)
        if ic.headless():                 # 자동 작업에서는 아무것도 안 한다(사용자 기준 Q7 · 2026-12-09 요구 5)
            raise ic.TrackerError(OG.HEADLESS_TEXT)
        refusal = refusal_here(store)
        if refusal:                       # PM 폴더 · 다른 곳에 연결한 폴더: 그 체계로 정리하는 법을 붙여 거절(Mindshare 면 move · split)
            folder = os.environ.get("CLAUDE_PROJECT_DIR") or here()
            try:
                hc = registry.connected_here(store.dir, folder)
            except Exception:  # noqa: BLE001
                hc = None
            raise ic.TrackerError(OG.refusal_text(refusal, hc[2] if hc else None, hc[0] if hc else folder))
        return OG.run(store, at, pj, args, "mcp", where=OG.where_of(os.environ.get("CLAUDE_PROJECT_DIR") or here()))
    if name == "issue_connect" and str(args.get("choice") or "").strip() and ic.headless():
        # 연결 고르기는 사람 몫의 물음이다 — 자동 작업이 답하면 「알아서 만든다」는 반대 안내가 나갔다(검증 2026-12-09). 목록 보기는 된다
        raise ic.TrackerError(ic.HEADLESS_CONNECT_TEXT)
    if name in ic.WRITE_TOOLS:            # 만들기·바꾸기 거절: 훅을 꺼도, 명령으로 불러도 같다(검증 r5 · 시제품 신고)
        refusal = refusal_here(store)
        if refusal:
            raise ic.TrackerError(refusal)
    if name == "issue_new":
        with store.tx() as db:             # 이름: name(틀리면 거절 · 없으면 제목의 영어 낱말 2개 이상으로, 그것도 없으면 거절) → ISS-YYMMDD-코드명
            it, created = ic.new_issue(db, args.get("title"), at, parent=args.get("parent") or None, proj=pj,
                                       later=bool(args.get("later")), until=args.get("until") or None,
                                       name=args.get("name") or None, by=args.get("by"), src=args.get("from") or None)
            snap = dict(it)
            line = ic.new_notice(db, it)
        if created:
            try:                          # 이 폴더 카드가 답을 기다리는 중이면 「여기서 적었다」 표시(같은 이름 다른 폴더와 가름)
                registry.note_written(store.dir, os.environ.get("CLAUDE_PROJECT_DIR"), here())
            except Exception:  # noqa: BLE001 — 표시를 못 남겨도 이슈는 만들어졌다
                pass
        if not created:
            return "[%s] 이미 있는 이슈입니다: %s 「%s」(%s). 새로 만들지 않았습니다." % (snap["code"], snap["code"], snap["title"], snap["st"])
        return (line + "\n[이슈 추적기] 만들었습니다. 위 한 줄을 이번 답 맨 끝에 그대로 붙이세요(이번 답에서 여럿을 만들었으면 "
                "「 · 」로 이어 한 줄로). 사용자가 「지워」·「메인으로」·「○○ 밑으로」라고 하면 issue_update 의 status=취소 · "
                "detach=true · parent=○○ 로 되돌립니다." + nudge_tail(store, at, pj))
    if name == "issue_update":
        rep = {}
        with store.tx() as db:             # subs: 하위마다 가름 표(빈 표 포함) · "auto" · 옛 "close"/"detach" · JSON 글(ic.parse_subs)
            it, changes = ic.update_issue(db, args.get("code"), at, status=args.get("status") or None,
                                          title=args.get("title") or None, subs=args.get("subs"),
                                          detach=bool(args.get("detach")), until=args.get("until") or None, report=rep,
                                          move_to=args.get("parent") or None, ready=bool(args.get("ready")))
            snap = dict(it)
        if rep.get("line"):               # 하위를 가르고 닫았다 — 사용자에게 알릴 한 줄(원님 결정 「만들고 나서 한 줄로 알리는걸로」)
            return rep["line"] + ("\n[이슈 추적기] 위 한 줄을 사용자에게 그대로 알리세요. 사용자가 되돌리라고 하면 부모를 issue_update 로 "
                                  "진행으로 다시 여세요. 같이 끝낸 일이 닫기 전 상태로 함께 되살아납니다(떼어 낸 일은 맨 위에 그대로 남습니다. "
                                  "다시 붙이려면 그 일을 issue_update(parent=부모) 로 옮기세요).")
        same = "바뀐 것 없음" + ("(손댄 날만 오늘로)" if snap["st"] not in ic.CLOSED else "")
        return "[%s] %s 「%s」: %s (지금 %s)" % (snap["code"], snap["code"], snap["title"],
                                            ", ".join(changes) or same, snap["st"])
    if name == "issue_window":            # 창 켜기: 기록을 바꾸지 않으므로 PM 폴더에서도 거절하지 않는다(승인 창은 뜸)
        import window_launch as WL        # 늦은 import — 창 부분이 깨져도 나머지 도구는 돈다
        code, text = WL.launch(store.dir, os.environ.get("CLAUDE_PROJECT_DIR") or here() or os.path.expanduser("~"))
        if code:
            raise ic.TrackerError(text)
        return text
    if name == "issue_connect":           # 연결 고르기: 연결 기억(connections.json)만 바꾼다 · PM 폴더·맡은 폴더는 거절(onboard.connect)
        import onboard as OB              # 늦은 import — 연결 부분이 깨져도 나머지 도구는 돈다
        folder = os.environ.get("CLAUDE_PROJECT_DIR") or here()
        if not folder:
            raise ic.TrackerError("이슈 추적기: 이 세션의 폴더를 알 수 없어 연결을 고를 수 없습니다.")
        ok, text = OB.connect(store.dir, folder, os.environ, choice=args.get("choice"),
                              make=lambda items: ic.make_mains(store, items, at, registry.folder_name(registry.project_root(folder))))
        if not ok:
            raise ic.TrackerError(text)
        return text
    if SC and name == SC.TOOL_NAME:       # 예약 칸 적기: 이슈 기록과 따로(schedules.json) · 모든 폴더에서 된다
        try:
            return SC.note(store.dir, args, proj=pj, at=at)
        except ValueError as e:
            raise ic.TrackerError("이슈 추적기: " + str(e))
    if UC and name == UC.TOOL_NAME:       # 새 판 확인·받기: 이슈 기록과 따로(update.json) · 받기는 이 맥의 claude plugin 명령으로
        ok, text = UC.tool(store.dir, ic.PLUGIN_ROOT, os.environ, choice=args.get("choice"), now=at, launch=ic.launch_info)
        if not ok:
            raise ic.TrackerError(text)
        return text
    if name == "issue_list":
        show_all = bool(args.get("all"))
        if args.get("view"):
            text = ic.text_view(store.load(), at, show_all=show_all, proj=None if show_all else pj)
        else:
            text = ic.model_list(store.load(), at, proj=pj, show_all=show_all)
        return text + connected_text(store, at, show_all) + nudge_tail(store, at, pj)
    raise ic.TrackerError("모르는 도구입니다: %s" % name)


def handle(store, msg):
    if not isinstance(msg, dict) or "method" not in msg:
        return None
    mid = msg.get("id")
    method = msg["method"]
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
    if mid is None:                       # 알림 — 답하지 않는다
        return None

    def ok(result):
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    if method == "initialize":
        res = {"protocolVersion": params.get("protocolVersion") or PROTO_DEFAULT,
               "capabilities": {"tools": {"listChanged": False}},
               "serverInfo": {"name": "issue-tracker", "version": ic.VERSION}}
        if "mcp" in ic.guide_places() and not refusal_here(store):
            res["instructions"] = ic.guide_text(os.environ.get("ISSUE_TRACKER_STATUS", "tell"), "mcp")
        return ok(res)
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": tool_list(store)})
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            text, err = run_tool(store, name, args), False
        except ic.TrackerError as e:
            text, err = str(e), True
        except Exception as e:            # 서버는 죽지 않는다
            text, err = "이슈 추적기 내부 오류: %s" % type(e).__name__, True
        return ok({"content": [{"type": "text", "text": text}], "isError": err})
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method not found: %s" % method}}


def main():
    ic.oscompat.utf8_stdio()              # 윈도우: 한 줄 JSON 을 UTF-8 · 줄 끝 \n 으로(시스템 코드 페이지 · \r\n 이 아님)
    store = ic.Store(ic.resolve_data_dir())
    debug_note(store)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        try:
            reply = handle(store, msg)
        except Exception:
            reply = None
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
