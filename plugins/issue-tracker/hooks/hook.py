#!/usr/bin/env python3
"""issue-tracker 훅 — 어떤 경우에도 종료 0 이고, 훅이 깨져도 사용자 작업을 막지 않는다. python3.9 호환 · 표준 라이브러리만.
막는 것은 둘: PM 폴더 · 다른 곳에 연결된 폴더에서 이 추적기로 이슈를 만들거나 바꾸는 도구 호출(아래 PreToolUse) ·
Mindshare 폴더에서 새 결과물을 맡긴 말 뒤 장부에 새 이슈가 없는 턴 끝(아래 Stop · 말 하나에 한 번 · 0.8.0).

  데스크톱 앱(진입점 claude-desktop · 2026-12-01): 앱은 사람 화면 글을 접고 첫 말과 함께 세션을 연다. 그래서 연결 카드는 화면에 안
                      띄우고 Claude 에게 질문으로 넘기며(답은 Claude 가 issue_connect 로 · 훅은 답을 안 받음), 처음 안내·잊힘 알림
                      한 줄은 Claude 첫 답 첫머리에 싣게 넘긴다(사용자 지침이 정한 인사말 등이 있으면 그 다음 줄 · 사람 화면 글도
                      그대로). 그 밖의 진입점(터미널)은 아래 그대로.
  SessionStart      : 첫 줄 알림(systemMessage · 사용자 화면용). 첫 줄은 언제나 잊혀진·잊혀져가는 이슈 알림 자리다.
                      이미 쓰던 사용자는 0.6.0 첫 사람 세션에 「알아서 만듭니다 · 끄는 법」 한 줄을 한 번(auto_told · 규칙을 싣는
                      자리에서만 · 헤드리스 · 요약 때는 아껴 둠).
                      그다음 처음 안내(설치 뒤 한 번) · 처음 켠 폴더의 연결 카드(lib/connect/onboard · 고를 것이 있을 때 한 번 · 새로 연 세션만) ·
                      저장 파일이 깨졌으면 원본 자리 /
                      옮겨 둔 원본이 남아 있으면 그 자리 / 건너뛴 이슈 수 / 처음이면 안내 / 옮겨 온 기록 / 자동 허용 이야기
                      + 이 폴더의 열린 이슈(additionalContext · 모델용 · GUIDE 에 start 가 있으면 지시문도)
                      잊힘 알림에는 연결한 곳(md 폴더·할 일 파일·GitHub)의 이슈도 섞는다(맡은 폴더는 읽지도 않음 · lib/connect/connected ·
                      한 규칙 judge · 헤드리스는 안 읽음). GitHub 은 받아 둔 사본으로 알리고 새로 받기는 뒤에서 띄운다(기다리지 않음).
                      md 폴더·할 일 파일·GitHub 에 연결한 폴더에서는 additionalContext 가 「이슈가 어디 있고 어떻게 적는지」로 바뀐다
  UserPromptSubmit  : 따라가기 신호(follow.json · 사람 말일 때만 · PM 폴더에서도) · 연결 카드에 대한 짧은 답(번호·예·나중에)과
                      「고쳐서 …」를 훅이 받아 정함(그 밖의 말은 카드 답이 아님) · (GUIDE 에 turn 이 있을 때만) 짧은 알림 + 이 폴더의 열린 이슈
  PostToolUse·Stop  : 「예약」 칸(lib/schedules)만 — 세션 예약(CronCreate·CronDelete·CronList·
                      ScheduleWakeup)·클라우드 예약(RemoteTrigger)·앱 예약 도구·맥 정기 작업(Bash 의 launchctl·crontab)·타이머(백그라운드
                      Bash 의 기다리기·알리기만 1분 이상)를 적고, Stop 의 session_crons(그 세션의 진짜 목록)·background_tasks(진행 중 목록)와 맞춘다. 바깥 예약처럼 보이는 Bash·연결 도구 뒤에는 「schedule_note 로 적어
                      주세요」 한 줄(Mindshare 검사가 걸린 폴더는 그 검사가 도구를 막아 터미널 명령 issue-tracker schedule 로), 세션 예약(CronCreate·ScheduleWakeup)을 건 순간에는 「요약 제목을 지어 그 id 로 적어 주세요」 한 줄
                      (둘 다 additionalContext · Claude 에게만). 이슈 기록은 읽지도 않고, 예약과 상관없는 도구는 파일을 열지도 않는다.
                      모든 폴더에서 돈다(PM 폴더·Mindshare 포함 — 원님 「claude code 에서 걸어놓은 예약은 모두」). 예약 칸은 막는 출력을 안 낸다
  Stop 앞머리        : Mindshare 폴더 턴 끝 확인(lib/connect/ms_turn · 0.8.0) — 그 세션의 사람 말이 새 결과물을 맡기는 말로 보였고
                      (lib/new_work) 그 말 뒤 Mindshare 장부 issues 표에 새 이슈가 없으면 한 번 막고(decision block) 그 폴더 명령
                      add --parent 를 안내한다. 두 번째 끝내기는 지나간다. 장부는 읽기만. 기다리는 말이 없으면 파일 하나 있나만 본다
  UserPromptSubmit 끝: 세션 예약이 돌면 그 예약 글이 그대로 들어온다 — 지문이 같으면 「돌았음」으로 적는다(모든 폴더) ·
                      백그라운드 일이 끝났다는 알림(<task-notification>)이면 그 번호의 타이머를 끝낸다
  PreToolUse        : 이 플러그인의 도구(issue_new·issue_update·issue_list)만 승인 창 없이 허용
                      (예약 칸 적기 schedule_note 는 PM 폴더·맡은 폴더에서도 허용하되 그 두 곳에서는 까닭 글·알림을 안 낸다)
                      (ISSUE_TRACKER_AUTOALLOW 가 0·false·off·no 면 아무것도 안 함 → 평소처럼 승인 창)
                      같은 이름의 다른 서버가 보이거나, 훅을 띄운 claude 명령줄을 못 읽으면 허용하지 않는다(막는 쪽).
                      그 까닭 한 줄은 매번 알린다. 다만 윈도우(명령줄을 늘 못 읽음)는 이 컴퓨터에서 한 번만(allow_told · 2026-12-03)
                      PM 폴더 · 다른 곳에 연결된 폴더에서는 허용하지 않는다: issue_new·issue_update 는 거절(deny · 까닭을 모델에게),
                      issue_list 는 평소 승인 창. 자동 허용 끄기 설정과 상관없다(검증 r5 · 우회로가 되지 않게)
새 판 알림(lib/update_check · 2026-12-02): SessionStart 에서 사람이 새로 연 세션이면 그 사람 달력으로 하루 한 번 새 판 확인을 뒤에서
                      띄우고(기다리지 않음 · PM 폴더에서도), 확인해 둔 새 판이 있으면 카드 한 장(「지금 업데이트할까요? 예 / 아니오 / 나중에」).
                      그때 물을 것이 없었으면 뒤 확인이 새 판을 찾은 뒤 그날 그 대화의 다음 사람 말(UserPromptSubmit)에 한 줄로 알린다
                      (늦은 알림 · 묻지 않고 답도 안 받음 · 받는 길은 /issue-tracker:update · 다음 날 첫 새 대화 카드에서 묻는다).
                      연결 카드가 뜬 세션·PM 폴더·맡은 폴더는 안 띄운다. 터미널은 카드 뒤 다음 말 하나를 훅이 받고(예 → 「예」 기록 + Claude 가
                      plugin_update 도구로 설치), 앱은 Claude 가 첫 답 끝에 묻는다(그다음 사람 말 하나의 짧은 「예」만 훅이 기록).
                      PreToolUse: plugin_update 의 설치(choice=yes)는 그 대화의 「예」 기록이 있을 때만 승인 창 없이 · 없으면 평소 승인 창.
훅은 「마지막 손댐」을 옮기지 않는다. 옮기는 것은 도구 서버가 이슈를 실제로 다룰 때와, 연결 카드에 「예」로 답해 이슈를 만들 때뿐이다.
pmcc-core 의 PM 폴더(.pmcc/config.json)와 PM 이슈 파일·Mindshare 가 맡은 폴더에서는 세션 시작·매 턴에 사람 화면 글을 하나도 내지
않는다(「이슈」 체계가 둘이 되지 않게 · 그 폴더는 자기 체계가 알린다). md 폴더·할 일 파일·GitHub 에 연결한 폴더는 매 턴만 조용하다.
단 Mindshare 폴더는 0.8.0 부터 Claude 에게만 짧은 규칙을 넣는다(세션 시작 · 매 사람 말 한 줄 · 새 일로 보이는 말엔 그 폴더 명령까지 ·
lib/connect/ms_turn) — 추적기 창은 그 장부를 읽어 그리므로, 새 결과물은 그 폴더 Mindshare 명령(add --parent)으로 하위 이슈가 돼야
창에 보인다(2026-12-04 놓친 실제 사례 · ISS-2026-12-04-mindshare-subissue-miss). 이 추적기 도구로 만들기는 여전히 거절한다.
맥 이슈 창: SessionStart 에서 맥 · 사람이 연 세션(새로 열기 · 이어 열기)이면 창 켜기(lib/window_launch)를 따로 떼어 맡기고
                      기다리지 않는다(이미 떠 있으면 떼어 낸 쪽이 아무것도 안 함). PM 폴더·맡은 폴더에서도 맡긴다(창은 보기라서).
                      헤드리스 · 담당 세션 · 대화 요약 · /clear · ISSUE_TRACKER_WINDOW=0 이면 안 맡긴다. 맥이 아니면 안내 한 줄을 한 번만.
이슈 창 「지금 일하는 중」 표시(lib/glow · ISS-2026-12-03-tracker-active-glow): 사람 말 · 모든 도구 끝 · 차례 끝 · 세션 끝 · 질문 도구 앞 ·
                      입력 기다림 알림(idle_prompt) · 도구 멈춤(PostToolUseFailure is_interrupt) · 차례 오류 끝(StopFailure) ·
                      새 프로그램의 세션 시작을 glow.json 에 적기만 한다(출력 없음 · 모든 폴더).
                      켜고 끄는 규칙 표는 lib/glow 머리. 창 자료 입구(feed.py)가 그 기록으로 줄마다 표시를 붙인다.
남기는 것: 처음 안내 시각 · 깨진 파일 옮기기 · 다른 자리 기록 한 곳을 옮겨 오기(원본은 그대로) · 알린 다른 기록 자리 이름 ·
연결 기억(connections.json) · 따라가기 신호(follow.json · 폴더 열쇠와 이름만). 프롬프트·세션 번호는 남기지 않는다.
연결 부분(lib/connect)을 못 읽어도 원래 기능(알림·도구 허용·PM 폴더 거절)은 돈다.
이미 있는 이슈 정리(lib/organize · 2026-12-09 사용자 결정 「가」 · 정리 안을 한 번에 보이고 「좋아」 뒤에 옮김):
  SessionStart      : 이 폴더(이 추적기 기록)의 부모 없는 열린 메인이 5개 이상이면 한 번 정리 제안(Claude 에게만 · 새로 연 세션 ·
                      카드가 뜬 세션은 미룸 · 같은 폴더에 다시는 새 메인 3개 + 하루 뒤). Mindshare 폴더는 장부를 읽어 같은 규칙으로 한 번
                      (기록은 이 추적기 자리 · 옮기기는 그 폴더 Mindshare 명령 move · split · ms_turn.nudge_text). 먼저 읽기만으로 보고
                      제안할 때만 기록 파일을 쓴다(세션마다 새로 쓰지 않게).
  PostToolUse       : issue_organize · Bash · PowerShell 결과에 안 표지(itplan-…)가 있으면 그 안에 「보인 세션」을 붙인다(org_stamp).
  UserPromptSubmit  : 안을 보인 그 세션 · 그 폴더(전체 경로)의 사람 말이면 답을 기다리는 정리 안에 「들었음」을 적는다(다른 대화 ·
                      이름이 같은 다른 폴더 · 기계 글은 안 셈 · 사람 말 판정은 issues_core.machine_session = 자동 작업 판정과 한 함수) ·
                      「이슈 정리해 줘」류 말이면 콕 집는 한 줄(이 추적기 기록 = organize.point_text · Mindshare = ms_turn.organize_text).
  PreToolUse        : issue_organize 의 옮기기(apply)는 그 안을 보인 그 세션 · 그 폴더의 사람 말이 안 뒤에 와야 허락한다(아니면 deny ·
                      자동 허용 끄기와 상관없음 · 검증 2026-12-09 결함 ①② · PM 크리티컬).
                      PM 폴더 · 다른 곳에 연결한 폴더에서는 정리 도구를 거절하고 그곳 방식(Mindshare 면 move · split)을 까닭에 적는다.
끝난 것 같은 열린 이슈 묻기 · 오늘 볼 일(lib/close_ask · 0.12.0):
  SessionStart      : 이 폴더(이 추적기 기록)의 그날 첫 새 사람 세션에 물을 것(닫기 후보 · 날짜가 된 보류)이 있으면 Claude 에게 한 번 넘긴다
                      (첫 답 끝에 붙이게 · 연결 카드 · 새 판 카드 · 정리 제안이 뜬 세션은 미룸 · 맡은 폴더 · 연결한 폴더 · PM 폴더 · 자동 작업 ·
                      규칙 끔은 안 함). 먼저 읽기만으로 보고 물을 때만 기록 파일을 쓴다. 닫기는 하지 않는다(사용자가 답한 뒤 Claude 가 issue_update).
다른 프로그램이 띄운 자동 작업(issues_core.headless · 원님 기준 Q7 · 2026-12-09 Mindshare 자동 작업이 이슈 7건): 세션 시작 · 매 말에
규칙 글과 열린 목록을 싣지 않는다(places = issues_core.guide_places 가 빈다 · 아래 두 자리가 그 값만 본다). 가르는 것은 이 훅을 띄운
claude 의 명령줄(-p 면 자동 · 대화형이면 사람 · issues_core.launch_mode)이 먼저이고, SDK 통로이거나 못 읽으면 진입점이다.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(os.path.dirname(HERE), "lib")
sys.path.insert(0, LIB)
sys.path.insert(0, os.path.join(LIB, "connect"))


def out(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False))


# 자동 허용할 때 남기는 까닭(도구마다 실제로 하는 일 그대로 · 반증 2026-12-01: 창을 띄우는 도구에 「기록만 바꿈」이라 적혀 있었다)
ALLOW_WHY = {"": "이슈 추적기 자기 도구(이 컴퓨터 안 기록만 바꿈)",
             "issue_list": "이슈 추적기 자기 도구(이 컴퓨터 안 기록을 읽기만 함)",
             "issue_window": "이슈 추적기 자기 도구(맥 이슈 창만 띄움 · 기록은 안 바꿈)",
             "issue_connect": "이슈 추적기 자기 도구(이 폴더를 어디와 이어 볼지 이 컴퓨터 안 연결 기억만 바꿈)",
             "issue_organize": "이슈 추적기 자기 도구(이 폴더 이슈의 자리만 이 컴퓨터 안 기록에서 바꿈 · 옮기기는 사용자가 안을 본 뒤에만)",
             "schedule_note": "이슈 추적기 자기 도구(이 컴퓨터 안 예약 칸 기록만 바꿈 · 실제 예약은 안 건드림)",
             "plugin_update": "이슈 추적기 자기 도구(사용자가 고른 이슈 추적기 새 판만 이 맥의 claude plugin 명령으로 받음 · 이슈 기록은 안 바꿈)"}


def own_tool(name):
    import issues_core as ic
    return isinstance(name, str) and name.startswith(ic.TOOL_PREFIX) and \
        name[len(ic.TOOL_PREFIX):] in ic.TOOL_NAMES + (SCHEDULE_TOOL, UPDATE_TOOL)


SCHEDULE_TOOL = "schedule_note"          # 예약 칸에 바깥 예약을 적는 도구(mcp/server.py · lib/schedules.TOOL)
UPDATE_TOOL = "plugin_update"            # 새 판 확인·받기 도구(mcp/server.py · lib/update_check.TOOL_NAME)
ORGANIZE_TOOL = "issue_organize"         # 이미 있는 이슈 정리 도구(mcp/server.py · lib/organize.TOOL_NAME)


def schedule_hook(event, p):
    """PostToolUse·Stop: 예약 칸만. 예약과 상관없는 도구면 이슈 기록 쪽은 import 도 안 하고 돌아간다(Bash 마다 불리므로)."""
    import schedules as sc
    if event == "PostToolUse" and not sc.wants(p):
        return
    import issues_core as ic
    data_dir = ic.resolve_data_dir(os.environ)
    if event == "Stop":
        sc.on_stop(data_dir, p)           # 막는 출력(decision)은 내지 않는다
        return
    ctx = sc.post_tool(data_dir, p)
    if ctx:
        out({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": ctx}})


def _connect(name):
    try:
        return __import__(name)
    except Exception:  # noqa: BLE001 — 연결 부분이 깨져도 원래 기능은 돈다
        return None


def glow_hook(event, p, why=""):
    """이슈 창 「지금 일하는 중」 표시(lib/glow · ISS-2026-12-03-tracker-active-glow): 사건을 glow.json 에 적기만 한다(아무것도 출력하지
    않음 · 막지 않음). 적을 만한 사건이 아니면 기록 자리도 안 찾는다. 모든 폴더(PM 폴더 · 연결한 폴더 포함 — 창은 보기라서)."""
    try:
        import glow
        if not glow.enabled() or not glow.wants(event, p):
            return
        import issues_core as ic
        glow.record(ic.resolve_data_dir(os.environ), event, p, os.environ, why=why)
    except Exception:  # noqa: BLE001 — 표시를 못 적어도 작업은 그대로(빛이 늦거나 안 켜질 뿐)
        pass


def ms_stop(p):
    """Stop: Mindshare 폴더에서 새 일로 보이는 사람 말 뒤 장부에 새 이슈가 없으면 한 번 막는다(lib/connect/ms_turn · 0.8.0).
    막는 글은 곧바로 내보낸다(뒤의 예약 칸이 시간 상한에 걸려 끊겨도 막음은 닿게). 무엇이 깨져도 막지 않는다."""
    try:
        import issues_core as ic
        mt = _connect("ms_turn")
        res = mt.on_stop(ic.resolve_data_dir(os.environ), p) if mt else None
        if res:
            out(res)
            sys.stdout.flush()
    except Exception:  # noqa: BLE001
        pass


def org_stamp(p):
    """PostToolUse: 정리 도구(issue_organize)나 터미널 명령(Bash · PowerShell)의 결과에 안 표지(itplan-…)가 있으면 그 안에 「보인 세션」을
    붙인다(lib/organize.stamp · 처음 한 번 · 세션 번호는 sha256 앞 16자). 옮기기 관문은 그 세션의 사람 말만 받는다(검증 2026-12-09
    결함 ① · PM 크리티컬). 도구 서버는 /clear 뒤 세션 번호를 모르므로 훅이 붙인다. 표지가 없으면 기록을 열지도 않는다(Bash 마다 불림)."""
    try:
        if p.get("tool_name") not in ("mcp__plugin_issue-tracker_tracker__" + ORGANIZE_TOOL, "Bash", "PowerShell"):
            return
        resp = p.get("tool_response")
        if "itplan-" not in (resp if isinstance(resp, str) else str(resp)):
            return
        import issues_core as ic
        og = _connect("organize")
        tags = og.tags_in(resp) if og else []
        if not tags:
            return
        st = ic.Store(ic.resolve_data_dir(os.environ))
        db0 = st.load()
        if not any(isinstance(x, dict) and isinstance(x.get("plan"), dict) and x["plan"].get("id") in tags and not x["plan"].get("sid")
                   for x in (db0.get("org") or {}).values()):
            return
        with st.tx() as db:
            for t in tags:
                og.stamp(db, t, p.get("session_id"))
    except Exception:  # noqa: BLE001 — 못 붙이면 옮기기가 막힐 뿐(안을 다시 보이면 됨)
        pass


def main():
    import oscompat
    oscompat.utf8_stdio()                 # 윈도우: 관(pipe) 글을 cp949 등 시스템 코드 페이지로 읽고 쓰지 않게(Claude Code 는 UTF-8)
    event = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        p = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return
    if not isinstance(p, dict):
        return
    event = event or p.get("hook_event_name") or ""
    if event == "PostToolUse":            # 정리 안 표지 → 그 안에 「보인 세션」(옮기기 관문이 대조한다)
        org_stamp(p)
    if event == "Stop":                   # Mindshare 폴더 턴 끝 확인(0.8.0) — 기다리는 말이 없으면 파일 하나 있나만 본다
        ms_stop(p)
    if event != "UserPromptSubmit":       # 「지금 일하는 중」 표시(사람 말인지는 아래에서 가른 뒤 적는다)
        glow_hook(event, p)
    if event in ("PostToolUse", "Stop"):  # 예약 칸만(모든 폴더 · 이슈 알림·카드와 상관없음)
        schedule_hook(event, p)
        return
    if event in ("SessionEnd", "Notification", "SubagentStop", "PostToolUseFailure", "StopFailure") or \
            (event == "PreToolUse" and p.get("tool_name") == "AskUserQuestion"):
        return                            # 「지금 일하는 중」 표시만 받는 사건(질문 도구 앞: 허용·거절을 내지 않는다 · 평소대로 뜬다)
    import issues_core as ic
    env = os.environ
    places = ic.guide_places(env)
    status_mode = env.get("ISSUE_TRACKER_STATUS", "tell")
    tools = env.get("ISSUE_TRACKER_TOOLS", "mcp")
    at = ic.now(env)
    cwd = p.get("cwd") if isinstance(p.get("cwd"), str) else None
    project_dir = env.get("CLAUDE_PROJECT_DIR") or cwd
    user_config = os.path.join(env.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~"), ".claude.json")
    data_dir = ic.resolve_data_dir(env)
    reg, ob, fol, cn = _connect("registry"), _connect("onboard"), _connect("follow"), _connect("connected")

    def here_conn():
        """이 폴더가 이 추적기 기록이 아닌 다른 곳에 연결돼 있으면 (그 폴더, 열쇠, 연결) · 아니면 None."""
        try:
            return reg.connected_here(data_dir, project_dir) if reg and project_dir else None
        except Exception:  # noqa: BLE001
            return None

    def write_refusal():
        starts = (env.get("CLAUDE_PROJECT_DIR"), cwd)
        try:
            if reg:
                return reg.write_refusal(data_dir, *starts)
        except Exception:  # noqa: BLE001 — 연결 부분이 깨져도 PM 폴더 거절은 지킨다
            pass
        return ic.pm_refusal(*starts)

    def autoallow_block():
        """→ (자동 허용을 막을 까닭 = 사용자에게 보일 글, 그 글을 한 번만 보일까) · 막을 까닭이 없으면 (None, False).
        띄운 claude 를 못 읽으면 막는다(팀원 배포 준비 검증 ⓑ). 윈도우는 늘 못 읽어 그 글이 세션마다·도구마다 나왔다
        (2026-12-03 1단계 발견 1) → 윈도우의 그 글만 한 번(told_once). 맥의 못 읽음 · 같은 이름 서버 경고는 그대로 매번."""
        info = ic.launch_info()
        if info is None:
            win = oscompat.windows()
            return ic.launch_unknown_text(windows=win), win
        hits = ic.same_name_servers(info["argv"], project_dir, user_config, cwd=info.get("cwd"),
                                    own_root=os.path.dirname(HERE))
        return (ic.same_name_text(hits) if hits else None), False

    def told_once(text, spend=True):
        """한 번만 보일 글: 이 기록 자리에 보인 적이 없으면 보인 때(allow_told)를 남기고 글을 · 있으면 None.
        남기지 못하면(기록 자리를 못 씀) 글을 그대로 낸다(못 알리는 쪽보다 되풀이하는 쪽). 허용 판정과는 상관없다.
        사람이 안 보는 세션(헤드리스)은 글만 내고 표시는 남기지 않는다 — 그 한 번을 써 버리면 사람은 끝내 못 본다.
        spend=False: 아직 안 보였으면 글만 내고 표시는 안 남긴다(앱의 도구 호출 · 접혀 보일 수 있는 자리)."""
        if ob and ob._headless(env):
            return text
        try:
            st = ic.Store(data_dir)
            if st.load().get("allow_told"):
                return None
            if not spend:
                return text
            with st.tx() as db:
                if db.get("allow_told"):
                    return None
                db["allow_told"] = ic.iso(at)
        except Exception:  # noqa: BLE001
            pass
        return text

    og = _connect("organize")             # 이미 있는 이슈 정리(lib/organize · 2026-12-09)
    org_proj = ic.proj_name(project_dir) if project_dir else None   # 정리 기록 열쇠 = 도구 서버와 같은 폴더 이름(CLAUDE_PROJECT_DIR 먼저)
    machine = ""                          # 사람 말이 아니면 그 까닭(완료 알림 · 예약 깨우기 · 헤드리스 등). 카드 답 세기에도 쓴다
    if event == "UserPromptSubmit":
        try:
            machine = fol.why_machine(p, env) if fol else (
                "headless" if ic.machine_session(env) else
                "notice" if str(p.get("prompt") or "").lstrip().startswith(ic.NOT_HUMAN_PREFIX) else "")
        except Exception:  # noqa: BLE001
            machine = ""
    if event == "UserPromptSubmit":       # 「지금 일하는 중」 표시: 사람 말이면 답 기다림을 끈다(기계 글은 그대로 · 완료 알림은 그 담당을 끈다)
        glow_hook(event, p, why=machine)
    if event == "UserPromptSubmit" and not machine and og and org_proj:
        try:                              # 정리 안을 보인 그 세션 · 그 폴더의 사람 말 → 그 안은 답을 받을 수 있다(PreToolUse 관문 ·
            st0 = ic.Store(data_dir)      # 다른 대화 · 이름이 같은 다른 폴더 · 기계 글(claude -p 포함)은 안 셈 · 검증 2026-12-09 결함 ①②)
            sid0, where0 = p.get("session_id"), og.where_of(project_dir)
            if og.heard_pending(st0.load(), at, org_proj, sid0, where0):
                with st0.tx() as db0:
                    og.mark_heard(db0, at, org_proj, sid0, where0)
        except Exception:  # noqa: BLE001
            pass
    if event == "UserPromptSubmit" and fol:   # 창이 따라갈 신호: PM 폴더·연결된 폴더에서도 남긴다(사람 말일 때만)
        try:
            if fol.record(data_dir, p, env, why=machine) and project_dir and ob:
                ob.ensure_owned(data_dir, project_dir)
        except Exception:  # noqa: BLE001
            pass
    ms_said = None                        # Mindshare 폴더의 사람 말: (새 일로 보이나, 까닭, 명령 앞부분) · 0.8.0
    if event == "UserPromptSubmit" and not machine and ic.rule_on(places) and not (ob and ob._headless(env)):
        try:                              # 그 폴더 장부에는 쓰지 않는다 — 기록 자리(ms-turn/)에 받은 시각·까닭만(말 원문 안 남김)
            hc0 = here_conn()
            mt = _connect("ms_turn") if hc0 and hc0[2].get("kind") == "mindshare_ledger" else None
            if mt:
                ms_said = mt.on_prompt(data_dir, hc0[0], hc0[2], str(p.get("prompt") or ""), p.get("session_id"), at)
        except Exception:  # noqa: BLE001
            ms_said = None
    if event == "UserPromptSubmit":       # 예약 칸: 세션 예약이 돌았는지(예약 글과 지문이 같은 말) · 모든 폴더
        try:
            import schedules as sc
            sc.on_prompt(data_dir, p)
        except Exception:  # noqa: BLE001 — 예약 칸이 깨져도 이슈 쪽은 돈다
            pass
    if event == "SessionStart" and project_dir and not p.get("agent_type") and ob:
        try:                              # PM·Mindshare 표시 폴더는 아래에서 조용히 끝나므로 연결만 먼저 적어 둔다
            ob.ensure_owned(data_dir, project_dir)
        except Exception:  # noqa: BLE001
            pass

    if event == "PreToolUse":
        name = p.get("tool_name")
        quiet = False                     # 예약 칸 적기를 PM 폴더·맡은 폴더에서 허용할 때: 사람 화면 글(까닭·알림)을 하나도 안 낸다
        if own_tool(name):
            short = name[len(ic.TOOL_PREFIX):]
            if short == SCHEDULE_TOOL:    # 예약 칸 적기: 이슈 체계가 아니라 모든 폴더(PM 폴더·Mindshare 포함)에서 된다
                refusal = None
                hc = here_conn()
                quiet = bool(ic.pm_folder(project_dir) or (hc and cn and hc[2].get("kind") in cn.QUIET_KINDS))
            elif short in ("issue_connect", UPDATE_TOOL):  # 연결 고르기 · 새 판 받기: 이슈 기록과 상관없어 연결한 폴더에서도 된다 ·
                refusal = ic.pm_refusal(env.get("CLAUDE_PROJECT_DIR"), cwd)    # PM 폴더만 평소 승인 창
                if not refusal and short == UPDATE_TOOL:   # 새 판 받기(choice=yes)는 이 대화에서 카드에 「예」라고 답한 기록이 있을 때만
                    up = _connect("update_check")          # 승인 창 없이(반증 ⑤) · 없으면 평소 승인 창(/issue-tracker:update 포함)
                    try:
                        ok = bool(up) and up.auto_ok(data_dir, p.get("session_id"), p.get("tool_input"))
                    except Exception:  # noqa: BLE001 — 기록을 못 읽으면 평소 승인 창
                        ok = False
                    if not ok:
                        return
            else:
                refusal = write_refusal()
            if refusal:                   # PM 폴더·다른 곳에 연결된 폴더: 만들기·바꾸기는 거절(까닭이 모델에게 간다), 보기는 평소 승인 창
                if name[len(ic.TOOL_PREFIX):] in ic.WRITE_TOOLS:
                    if short == ORGANIZE_TOOL and og:   # 정리: 그 폴더 체계로 정리하는 법(Mindshare 면 move · split)을 붙인다
                        try:
                            hc = here_conn()
                            refusal = og.refusal_text(refusal, hc[2] if hc else None, hc[0] if hc else project_dir)
                        except Exception:  # noqa: BLE001
                            pass
                    out({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                "permissionDecisionReason": refusal}})
                return
            if short == ORGANIZE_TOOL and og and isinstance(p.get("tool_input"), dict) and p["tool_input"].get("apply"):
                try:                      # 정리 옮기기: 안을 보인 뒤 사람 말이 와야 한다(승인 전 안 옮김 · 자동 허용 끄기와 상관없음)
                    why = og.apply_blocked(ic.Store(data_dir).load(), at, org_proj, p.get("session_id"), og.where_of(project_dir))
                except Exception:  # noqa: BLE001 — 기록을 못 읽으면 도구가 따진다(안이 없으면 거절)
                    why = None
                if why:
                    out({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                "permissionDecisionReason": why}})
                    return
        if ic.autoallow_on(env) and own_tool(name):
            why, once = autoallow_block()
            if why:                       # 같은 이름의 다른 서버가 받을 수 있다: 허용하지 않고 평소 승인 창으로(5단계 실측)
                if not quiet:             # PM 폴더·맡은 폴더는 조용히(평소 승인 창만 · PM 판정 ① 「사람 화면 새 글 없음」)
                    msg = told_once(why, spend=not ic.desktop(env)) if once else why   # 앱: 한 번은 첫 답 첫머리에 아껴 둔다
                    if msg:               # 윈도우에서 이미 알렸으면 아무 말 없이 평소 승인 창(허용은 여전히 안 함)
                        out({"systemMessage": msg})
                return
            hso = {"hookEventName": "PreToolUse", "permissionDecision": "allow"}
            if not quiet:
                hso["permissionDecisionReason"] = ALLOW_WHY.get(name[len(ic.TOOL_PREFIX):], ALLOW_WHY[""])
            out({"hookSpecificOutput": hso})
        return

    win, why_no_window = _connect("window_launch"), None
    if event == "SessionStart" and win:      # 맥 이슈 창: 떼어 맡기고 바로 돌아온다(세션 시작을 늦추지 않음 · PM 폴더에서도)
        try:
            why_no_window = win.auto_skip(p, env)
            if not why_no_window:
                win.spawn_auto(data_dir, project_dir or os.path.expanduser("~"), env)
        except Exception:  # noqa: BLE001 — 창을 못 맡겨도 나머지는 돈다
            why_no_window = None
    up = _connect("update_check")
    if event == "SessionStart" and up and not p.get("agent_type"):   # 새 판 확인: 사람이 새로 연 세션만 · 하루 한 번 · 뒤에서(기다리지 않음)
        try:
            if p.get("source") in up.FRESH and not up.headless(env):
                up.spawn_check(data_dir, os.path.dirname(HERE), env)
        except Exception:  # noqa: BLE001 — 확인을 못 띄워도 나머지는 돈다
            pass

    if ic.pm_folder(project_dir):        # pmcc-core 의 PM 폴더: 「이슈」 체계가 둘이 되지 않게 아무 말도 안 한다
        return
    if event == "SessionStart" and p.get("agent_type"):          # 담당 세션에서는 조용히
        return

    store = ic.Store(data_dir)
    proj = ic.proj_name(cwd)

    def creator(_data_dir, pj, items, _now):
        """연결 카드에 「예」: 제안한 후보를 이 컴퓨터 기록에 메인 이슈로 만든다(issues_core 하나로 · 저장소에는 파일을 안 만든다).
        items = [(제목, 코드명)] → 이름은 ISS-YYMMDD-코드명(코드명은 후보가 어디서 왔는지로 지은 것 · onboard.candidate_name)."""
        return ic.make_mains(store, items, at, pj)

    if event == "SessionStart":
        card_system = card_context = None
        if ob and project_dir:
            try:
                names = {ic.proj_name(cwd), ic.proj_name(reg.project_root(project_dir)) if reg else None} - {None, ""}
                tracked = any(it.get("proj") in names for it in store.load()["issues"].values() if isinstance(it, dict))
                ob_res = ob.session_start(data_dir, project_dir, env, p.get("session_id"), tracked=tracked,
                                          source=p.get("source"))     # compact 는 횟수·카드 없음(반증 2회차 D-1)
                if ob_res and (ob_res.get("system") or ob_res.get("context")):   # 앱은 화면 카드 없이 Claude 에게 넘길 글만 있다
                    card_system, card_context = ob_res.get("system"), ob_res.get("context")
            except Exception:  # noqa: BLE001
                card_system = card_context = None
        hc = here_conn()
        if hc and cn and hc[2]["kind"] in cn.QUIET_KINDS:   # PM 이슈 파일·Mindshare 가 맡은 폴더: 자기 체계가 알린다(사람 화면 글 없음)
            if hc[2]["kind"] == "mindshare_ledger" and "start" in places and not (ob and ob._headless(env)):
                mt = _connect("ms_turn")  # Mindshare 폴더: 새 결과물은 그 폴더 명령(add --parent)으로 하위 이슈를 만들라는 짧은 규칙만(0.8.0)
                if mt:
                    try:
                        pre = mt.front(hc[0])
                        text = mt.session_text(pre)
                        if og and p.get("source") in ("startup", None):   # 메인이 쌓였으면 한 번 정리 제안(장부는 읽기만 · 기록은 이 추적기 자리)
                            try:
                                found = mt.open_mains(hc[2])
                                key = og.ms_key(hc[1])   # 먼저 읽기만으로 본다(세션마다 기록 파일을 새로 쓰지 않게)
                                if found is not None and og.nudge_due(store.load(), at, key, found):
                                    with store.tx() as db:
                                        due = og.ms_take(db, at, hc[1], found)
                                    if due:
                                        text += "\n\n" + mt.nudge_text(pre, len(found))
                            except Exception:  # noqa: BLE001
                                pass
                        out({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}})
                    except Exception:  # noqa: BLE001
                        pass
            return
        upd = None                        # 새 판 카드: 연결 카드가 뜬 세션은 양보(그 세션에 안 띄우고 「하루 한 번」도 안 씀)
        if up and not (card_system or card_context):
            try:
                upd = up.session_start(data_dir, os.path.dirname(HERE), env, p.get("session_id"), source=p.get("source"),
                                       human=not up.headless(env), now=at)
            except Exception:  # noqa: BLE001
                upd = None
        gs, today = [], ic.local_date(at).isoformat()
        human = not (ob and ob._headless(env))            # 헤드리스는 사람이 안 본다: 연결한 곳을 읽지도 받지도 않는다
        if cn and human:
            try:
                gs = cn.groups(data_dir, today, skip_quiet=True)   # 맡은 폴더는 첫 줄에 안 섞으므로 읽지도 않는다
                cn.maybe_refresh(data_dir)                # GitHub 사본: 뒤에서 받는다(기다리지 않음)
            except Exception:  # noqa: BLE001 — 연결한 곳이 깨져도 원래 알림은 돈다
                pass
        head, rest, welcomed = [], [], False
        once_said = None                  # 이 세션에서 한 번짜리(윈도우 자동 허용 꺼짐) 안내를 냈으면 그 글
        snap, broken = store.load_checked()
        moved_in = ""                     # 다른 자리에 갈려 쓰인 기록(옛 판 · 설치 방식 바뀜): 지금 자리가 비었을 때만
        if not broken and not snap["issues"] and not snap.get("skipped"):
            others = ic.other_stores(store.dir)
            if len(others) == 1:
                try:
                    with store.tx() as db:
                        if not db["issues"] and not db.get("skipped"):
                            moved_in = ic.adopted_text(ic.adopt_records(db, others[0][0], at), others[0][0])
                            db["welcomed"] = db.get("welcomed") or ic.iso(at)
                        snap = json.loads(json.dumps(db))
                except Exception:  # noqa: BLE001
                    moved_in = ""
            elif others and snap.get("stores_told") != ic.store_names(others):
                # 여러 곳이면 고르지 않는다(사람이 터미널 명령으로 고른다). 한 번 알린 목록은 다시 알리지 않는다(검증 결함 2)
                moved_in = ic.stores_choice_text(others, os.path.join(os.path.dirname(HERE), "bin", "issue-tracker"))
                try:
                    with store.tx() as db:
                        if not db["issues"] and not db.get("skipped"):
                            db["stores_told"] = ic.store_names(others)
                        snap = json.loads(json.dumps(db))
                except Exception:  # noqa: BLE001
                    pass
        if broken:                        # 깨진 파일: 옆에 옮겨 두고 빈 목록으로. 새 설치 안내로 덮지 않는다(5단계)
            where = store.path
            try:
                with store.tx() as db:
                    db["welcomed"] = db.get("welcomed") or ic.iso(at)
                    snap = json.loads(json.dumps(db))
                where = store.moved_aside or store.path
            except Exception:  # noqa: BLE001
                pass
            rest.append(ic.broken_text(where, moved=where != store.path))
        elif not os.path.exists(store.path) or (not snap["issues"] and not snap.get("skipped") and not snap.get("welcomed")):
            try:                          # 못 쓰면(기록 자리를 못 씀) 이 한 가지만 건너뛰고 나머지 알림은 낸다(다른 쓰기 자리와 같게)
                with store.tx() as db:    # 처음 세션에 파일을 만들어 둔다(터미널 명령이 같은 자리를 찾게). 그 뒤로는 읽기만
                    if not db["issues"] and not db.get("welcomed"):
                        db["welcomed"] = ic.iso(at)
                        db["auto_told"] = db.get("auto_told") or ic.iso(at)   # 처음 안내가 「알아서 만듭니다」를 이미 말한다
                        rest.append(ic.WELCOME)
                        welcomed = True
                    snap = json.loads(json.dumps(db))
            except Exception:  # noqa: BLE001 — 윈도우는 「경로 중간이 파일」을 파일 없음으로 알려 이 길로 온다(2026-12-03 윈도우 자동 시험)
                pass
        if p.get("source") != "compact":  # 대화 중 요약(compact) 때는 알림을 되풀이하지 않는다
            if not welcomed:
                try:
                    n = ic.notice(snap, at, extra=cn.notice_items(gs), tail=cn.notice_tail(gs),
                                  tail_alone=cn.notice_tail_alone(gs)) if cn else ic.notice(snap, at)
                except Exception:  # noqa: BLE001
                    n = ic.notice(snap, at)
                if n:                     # 첫 줄은 언제나 잊힘 알림(검증 발견: 건너뛴 이슈 알림이 첫 줄을 빼앗았다)
                    head.append(n)
            old = [b for b in store.backups() if b != store.moved_aside]
            if old:
                rest.append(ic.backups_text(old))
            if snap.get("skipped"):
                rest.append(ic.skipped_text(len(snap["skipped"]), store.path))
            if moved_in:
                rest.append(moved_in)
            why, once = autoallow_block() if ic.autoallow_on(env) else (None, False)
            if why and once:              # 윈도우: 이 컴퓨터에서 한 번만
                why = told_once(why)
                once_said = why           # 앱은 이 글을 접어 보인다 → 그 한 번은 Claude 첫 답 첫머리로도(아래 first)
            if why:                       # 자동 허용 이야기는 맨 끝
                rest.append(why)
        elif moved_in:
            rest.append(moved_in)
        news = None                       # 이미 쓰던 사용자: 0.6.0 첫 사람 세션에 「알아서 만듭니다 · 끄는 법」 한 줄을 한 번(반증 8)
        if (not welcomed and not broken and p.get("source") != "compact" and human and not snap.get("auto_told")
                and ic.rule_on(places) and not hc and not write_refusal()):
            try:                          # 규칙을 안 싣는 자리 · 헤드리스 · 요약 때는 띄우지 않고 아껴 둔다(맞지 않거나 못 보는 말)
                with store.tx() as db:
                    if not db.get("auto_told"):
                        db["auto_told"] = ic.iso(at)
                        news = ic.AUTO_NEWS
                    snap = json.loads(json.dumps(db))
            except Exception:  # noqa: BLE001
                news = None
        if news:
            rest.insert(0, news)
        if why_no_window == "not-mac" and not snap.get("window_told"):   # 맥이 아닌 컴퓨터: 창 대신 안내 한 줄(한 번만)
            try:
                with store.tx() as db:
                    if not db.get("window_told"):
                        db["window_told"] = ic.iso(at)
                        rest.append(win.TEXT_NOT_MAC)
            except Exception:  # noqa: BLE001
                pass
        if card_system:                   # 연결 카드: 잊힘 알림과 처음 안내 다음(카드 끝의 물음이 묻히지 않게 다른 줄보다 앞)
            rest.insert(rest.index(ic.WELCOME) + 1 if ic.WELCOME in rest else 0, card_system)
        elif upd and upd.get("system"):   # 새 판 카드: 연결 카드와 같은 자리(둘은 한 세션에 같이 안 뜬다)
            rest.insert(rest.index(ic.WELCOME) + 1 if ic.WELCOME in rest else 0, upd["system"])
        lines = head + rest
        res = {}
        if lines:
            res["systemMessage"] = "\n".join(lines)
        if hc and cn:                     # 연결된 폴더: 이슈가 어디 있는지 · 적는 법 · 이 폴더 이슈(이 추적기 도구 안내는 안 함)
            mine = next((g for g in gs if g["key"] == hc[1]), None)
            res["hookSpecificOutput"] = {"hookEventName": "SessionStart",
                                         "additionalContext": cn.folder_context(hc[2], hc[0], mine)}
        elif "start" in places and not write_refusal():   # 자동 정리 규칙 전문 + 열린 나무(부모 포함) · 만들 수 없는 폴더에는 안 실음
            ctx = ic.guide_text(status_mode, tools) + "\n" + ic.open_list_text(snap, at, proj)
            res["hookSpecificOutput"] = {"hookEventName": "SessionStart", "additionalContext": ctx}
        elif snap["issues"] and ic.rule_on(places):   # 규칙을 다른 자리에 싣더라도 세션 시작에는 열린 나무(부모 포함)를 준다
            res["hookSpecificOutput"] = {"hookEventName": "SessionStart",
                                         "additionalContext": ic.open_list_text(snap, at, proj)}
        nudge = None
        if card_context or (upd and upd.get("context")):
            hso = res.setdefault("hookSpecificOutput", {"hookEventName": "SessionStart", "additionalContext": ""})
            hso["additionalContext"] = ((card_context or upd["context"]) + "\n\n" + hso.get("additionalContext", "")).strip()
        elif (og and org_proj and human and p.get("source") in ("startup", None) and not card_system and not (upd and upd.get("system"))
              and not hc and ic.rule_on(places) and not write_refusal()):
            # 부모 없는 열린 메인이 쌓였으면 한 번 정리 제안(카드가 뜬 세션은 미룸 · 같은 폴더에 조르지 않음)
            try:                          # 먼저 읽기만으로 본다(세션마다 기록 파일을 새로 쓰지 않게 · chk_entry InstalledLayout)
                if og.nudge_due(snap, at, org_proj, og.mains(snap, org_proj)):
                    with store.tx() as db:
                        nudge = og.take_nudge(db, at, org_proj, tools)
            except Exception:  # noqa: BLE001
                nudge = None
            if nudge:
                hso = res.setdefault("hookSpecificOutput", {"hookEventName": "SessionStart", "additionalContext": ""})
                hso["additionalContext"] = (hso.get("additionalContext", "") + "\n\n" + nudge).strip()
        ca = _connect("close_ask") if org_proj else None   # 끝난 것 같은 열린 이슈 · 오늘 볼 일(lib/close_ask · 0.12.0)
        if (ca and human and p.get("source") in ("startup", None) and not card_system and not card_context
                and not (upd and (upd.get("system") or upd.get("context"))) and not nudge
                and not hc and ic.rule_on(places) and not write_refusal() and not ic.machine_session(env)):
            # 그 폴더의 그날 첫 새 대화에서 한 번(한 세션에 묻는 것은 하나: 연결 카드 · 새 판 카드 · 정리 제안이 뜬 세션은 미루고 그날
            # 몫을 쓰지 않음). 먼저 읽기만으로 본다(물을 것이 없으면 기록 파일을 쓰지 않는다 · chk_entry InstalledLayout)
            block = None
            try:
                if ca.daily_due(snap, at, org_proj, env):
                    with store.tx() as db:
                        block = ca.take_daily(db, at, org_proj, tools, env)
            except Exception:  # noqa: BLE001
                block = None
            if block:
                hso = res.setdefault("hookSpecificOutput", {"hookEventName": "SessionStart", "additionalContext": ""})
                hso["additionalContext"] = (hso.get("additionalContext", "") + "\n\n" + block).strip()
        first = ic.WELCOME if welcomed else (head[0] if head else None)
        if news:                          # 앱 Code 화면은 사람 화면 글을 접는다 → 새 판 안내도 첫 답 첫머리로(잊힘 알림 다음 줄)
            first = first + "\n" + news if first else news
        if once_said:                     # 윈도우 「명령줄을 읽지 못해」 한 번: 접힌 글로만 쓰면 앱 사용자는 못 본 채 지나간다(재검증 2회차)
            first = first + "\n" + once_said if first else once_said
        if first and ic.desktop(env) and p.get("source") != "compact":
            # 데스크톱 앱은 사람 화면 글(systemMessage)을 「Claude Code 알림」으로 접는다(2026-12-01 실측) → 처음 안내·잊힘 알림
            # 한 줄을 Claude 첫 답 첫머리에 싣게 넘긴다(인사말 지침이 있으면 그 다음 줄 · 사람 화면 글은 그대로 둔다). 둘 다 없으면
            # 아무 말도 안 한다
            hso = res.setdefault("hookSpecificOutput", {"hookEventName": "SessionStart", "additionalContext": ""})
            hso["additionalContext"] = (ic.desktop_first_line_text(first) + "\n\n" + hso.get("additionalContext", "")).strip()
        if res:
            out(res)
        return

    if event == "UserPromptSubmit":       # 손댄 날은 옮기지 않는다(말을 했다고 옮기지 않음 · 5단계 검증 축 6)
        prompt = p.get("prompt") if isinstance(p.get("prompt"), str) else ""
        note = None                       # 카드를 접었다는 안내(Claude 에게만 · 사용자 화면 글은 없음)
        if ob and project_dir:
            try:
                ans = ob.user_prompt(data_dir, project_dir, env, p.get("session_id"), prompt, creator=creator,
                                     human=not machine)
            except Exception:  # noqa: BLE001
                ans = None
            if ans and ans.get("context"):
                if not ans.get("folded"):
                    out({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ans["context"]}})
                    return
                note = ans["context"]
        if up and not note:               # 새 판 카드(터미널): 카드를 띄운 세션의 첫 사람 말 하나만
            try:
                ua = up.user_prompt(data_dir, p.get("session_id"), prompt, human=not machine, now=at, env=env)
            except Exception:  # noqa: BLE001
                ua = None
            if ua and ua.get("context"):
                if not ua.get("folded"):
                    out({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ua["context"]}})
                    return
                note = ua["context"]
        late = None                       # 늦은 알림: 그날 새로 연 이 대화에서 뒤 확인이 새 판을 찾았다(반증 ① · 묻지 않음 · 재검증 B-1)
        if up and not note:
            try:
                late = up.late_notice(data_dir, os.path.dirname(HERE), env, p.get("session_id"), human=not machine, now=at)
            except Exception:  # noqa: BLE001
                late = None
        ctx = None
        if (not here_conn() and "turn" in places and not prompt.lstrip().startswith(ic.NOT_HUMAN_PREFIX)
                and not write_refusal()):  # 매 말: 짧은 규칙 + 열린 나무(전문을 세션 시작·도구 서버 안내에 안 실으면 전문)
            ctx = ic.reminder_text(store.load(), at, proj, status_mode, tools,
                                   full="start" not in places and "mcp" not in places)
            if og and og.asked(prompt):   # 「이슈 정리해 줘」류: 하나씩 묻지 말고 정리 안을 한 번에(2026-12-09)
                ctx += "\n\n" + og.point_text(tools)
        elif ms_said is not None and "turn" in places:   # Mindshare 폴더: 매 말 한 줄 · 새 일로 보이면 그 폴더 명령까지 콕 집어(0.8.0)
            mt = _connect("ms_turn")
            if mt:
                ctx = mt.flag_text(ms_said[2], ms_said[1]) if ms_said[0] else mt.TURN_TEXT
                if og and og.asked(prompt):   # 정리 요청: 같은 안 꼴 · 옮기기는 그 폴더 Mindshare 명령(move · split)
                    ctx += "\n\n" + mt.organize_text(ms_said[2])
        ctx = "\n\n".join(x for x in (late and late.get("context"), note, ctx) if x)
        res = {"systemMessage": late["system"]} if late and late.get("system") else {}
        if ctx:
            res["hookSpecificOutput"] = {"hookEventName": "UserPromptSubmit", "additionalContext": ctx}
        if res:
            out(res)
        return


if __name__ == "__main__":
    try:
        main()
    except BaseException:          # 무엇이 깨져도 작업을 막지 않는다(사건 하나를 놓칠 뿐)
        pass
    sys.exit(0)
