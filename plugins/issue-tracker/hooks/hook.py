#!/usr/bin/env python3
"""issue-tracker 훅 — 어떤 경우에도 종료 0 이고, 훅이 깨져도 사용자 작업을 막지 않는다. python3.9 호환 · 표준 라이브러리만.
막는 것은 하나뿐: PM 폴더에서 이 추적기로 이슈를 만들거나 바꾸는 도구 호출(아래 PreToolUse).

  SessionStart      : 첫 줄 알림(systemMessage · 사용자 화면용) — 저장 파일이 깨졌으면 원본 자리 / 옮겨 둔 원본이
                      남아 있으면 그 자리 / 건너뛴 이슈 수 / 처음이면 안내 / 잊혀진·잊혀져가는 이슈
                      + 이 폴더의 열린 이슈(additionalContext · 모델용 · GUIDE 에 start 가 있으면 지시문도)
  UserPromptSubmit  : (GUIDE 에 turn 이 있을 때만) 짧은 알림 + 이 폴더의 열린 이슈. 파일은 읽기만 한다
  PreToolUse        : 이 플러그인의 도구(issue_new·issue_update·issue_list)만 승인 창 없이 허용
                      (ISSUE_TRACKER_AUTOALLOW 가 0·false·off·no 면 아무것도 안 함 → 평소처럼 승인 창)
                      같은 이름의 다른 서버가 보이거나, 훅을 띄운 claude 명령줄을 못 읽으면 허용하지 않는다(막는 쪽)
                      PM 폴더에서는 허용하지 않는다: issue_new·issue_update 는 거절(deny · 까닭을 모델에게), issue_list 는
                      평소 승인 창. 자동 허용 끄기 설정과 상관없다(검증 r5 · PMCC 이슈 만들기의 우회로가 되지 않게)
훅은 「마지막 손댐」을 옮기지 않는다 — 옮기는 것은 도구 서버가 이슈를 실제로 다룰 때뿐이다(5단계).
pmcc-core 의 PM 폴더(.pmcc/config.json)에서는 세션 시작·매 턴에 아무 말도 하지 않는다(팀원 배포 준비 — 「이슈」 체계가 둘이 되지 않게).
남기는 것 없음: 훅이 쓰는 것은 처음 안내 시각(welcomed) · 깨진 파일 옮기기 · 지금 기록이 비었을 때 다른 자리 기록 한 곳을 옮겨 오기(원본은 그대로)뿐. 프롬프트·세션 번호·경로는 남기지 않는다.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))


def out(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False))


def own_tool(name):
    import issues_core as ic
    return isinstance(name, str) and name.startswith(ic.TOOL_PREFIX) and name[len(ic.TOOL_PREFIX):] in ic.TOOL_NAMES


def main():
    import issues_core as ic
    event = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        p = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return
    if not isinstance(p, dict):
        return
    event = event or p.get("hook_event_name") or ""
    env = os.environ
    places = ic.guide_places(env)
    status_mode = env.get("ISSUE_TRACKER_STATUS", "tell")
    tools = env.get("ISSUE_TRACKER_TOOLS", "mcp")
    at = ic.now(env)

    project_dir = env.get("CLAUDE_PROJECT_DIR") or (p.get("cwd") if isinstance(p.get("cwd"), str) else None)
    user_config = os.path.join(env.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~"), ".claude.json")

    def autoallow_block():
        """자동 허용을 막을 까닭(사용자에게 보일 글) 또는 None. 띄운 claude 를 못 읽으면 막는다(팀원 배포 준비 검증 ⓑ)."""
        info = ic.launch_info()
        if info is None:
            return ic.launch_unknown_text()
        hits = ic.same_name_servers(info["argv"], project_dir, user_config, cwd=info.get("cwd"),
                                    own_root=os.path.dirname(HERE))
        return ic.same_name_text(hits) if hits else None

    if event == "PreToolUse":
        name = p.get("tool_name")
        if own_tool(name):
            refusal = ic.pm_refusal(env.get("CLAUDE_PROJECT_DIR"), p.get("cwd") if isinstance(p.get("cwd"), str) else None)
            if refusal:                   # PM 폴더 — 만들기·바꾸기는 거절(까닭이 모델에게 간다), 보기는 평소 승인 창(검증 r5)
                if name[len(ic.TOOL_PREFIX):] in ic.WRITE_TOOLS:
                    out({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                "permissionDecisionReason": refusal}})
                return
        if ic.autoallow_on(env) and own_tool(name):
            why = autoallow_block()
            if why:                       # 같은 이름의 다른 서버가 받을 수 있다 — 허용하지 않고 평소 승인 창으로(5단계 실측)
                out({"systemMessage": why})
                return
            out({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                        "permissionDecisionReason": "이슈 추적기 자기 도구(이 컴퓨터 안 기록만 바꿈)"}})
        return

    if ic.pm_folder(project_dir):        # pmcc-core 의 PM 폴더 — 「이슈」 체계가 둘이 되지 않게 아무 말도 안 한다(만들기·바꾸기는 도구 서버도 거절)
        return

    store = ic.Store(ic.resolve_data_dir(env))
    proj = ic.proj_name(p.get("cwd"))

    if event == "SessionStart":
        if p.get("agent_type"):          # 담당 세션에서는 조용히
            return
        lines, welcomed = [], False
        snap, broken = store.load_checked()
        moved_in = ""                     # 다른 자리에 갈려 쓰인 기록(옛 판 · 설치 방식 바뀜) — 지금 자리가 비었을 때만 한 번 옮겨 온다
        if not broken and not snap["issues"] and not snap.get("skipped"):
            others = ic.other_stores(store.dir)
            if len(others) == 1:
                try:
                    with store.tx() as db:
                        if not db["issues"] and not db.get("skipped"):
                            moved_in = ic.adopted_text(ic.adopt_records(db, others[0][0], at), others[0][0])
                            db["welcomed"] = db.get("welcomed") or ic.iso(at)
                        snap = json.loads(json.dumps(db))
                except Exception:
                    moved_in = ""
            elif others:                  # 여러 곳이면 고르지 않는다 — 사람이 터미널 명령으로 고른다
                moved_in = ic.stores_choice_text(others, os.path.join(os.path.dirname(HERE), "bin", "issue-tracker"))
        if broken:                        # 깨진 파일 — 옆에 옮겨 두고 빈 목록으로. 새 설치 안내로 덮지 않는다(5단계)
            where = store.path
            try:
                with store.tx() as db:
                    db["welcomed"] = db.get("welcomed") or ic.iso(at)
                    snap = json.loads(json.dumps(db))
                where = store.moved_aside or store.path
            except Exception:
                pass
            lines.append(ic.broken_text(where, moved=where != store.path))
        elif not os.path.exists(store.path) or (not snap["issues"] and not snap.get("skipped") and not snap.get("welcomed")):
            with store.tx() as db:        # 처음 세션에 파일을 만들어 둔다(터미널 명령이 같은 자리를 찾게) — 그 뒤로는 읽기만
                if not db["issues"] and not db.get("welcomed"):
                    db["welcomed"] = ic.iso(at)
                    lines.append(ic.WELCOME)
                    welcomed = True
                snap = json.loads(json.dumps(db))
        if p.get("source") != "compact":  # 대화 중 요약(compact) 때는 알림을 되풀이하지 않는다
            old = [b for b in store.backups() if b != store.moved_aside]
            if old:
                lines.append(ic.backups_text(old))
            if snap.get("skipped"):
                lines.append(ic.skipped_text(len(snap["skipped"]), store.path))
            if not welcomed:
                n = ic.notice(snap, at)
                if n:
                    lines.append(n)
            if moved_in:                  # 잊힘 알림 다음 — 첫 줄은 잊힌 이슈 알림 자리
                lines.append(moved_in)
            why = autoallow_block() if ic.autoallow_on(env) else None
            if why:                       # 자동 허용 이야기는 맨 끝 — 첫 줄은 잊힌 이슈 알림 자리
                lines.append(why)
        elif moved_in:
            lines.append(moved_in)
        res = {}
        if lines:
            res["systemMessage"] = "\n".join(lines)
        if "start" in places:
            ctx = ic.guide_text(status_mode, tools) + "\n" + ic.open_list_text(snap, at, proj)
            res["hookSpecificOutput"] = {"hookEventName": "SessionStart", "additionalContext": ctx}
        elif snap["issues"] and ("mcp" in places or "turn" in places):
            res["hookSpecificOutput"] = {"hookEventName": "SessionStart",
                                         "additionalContext": ic.open_list_text(snap, at, proj)}
        if res:
            out(res)
        return

    if event == "UserPromptSubmit":       # 읽기만 — 말을 했다고 손댄 날을 옮기지 않는다(5단계 검증 축 6)
        if "turn" not in places:
            return
        prompt = p.get("prompt") if isinstance(p.get("prompt"), str) else ""
        if prompt.lstrip().startswith(ic.NOT_HUMAN_PREFIX):
            return
        ctx = ic.reminder_text(store.load(), at, proj, status_mode, tools, full="start" not in places and "mcp" not in places)
        out({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ctx}})
        return


if __name__ == "__main__":
    try:
        main()
    except BaseException:          # 무엇이 깨져도 작업을 막지 않는다(사건 하나를 놓칠 뿐)
        pass
    sys.exit(0)
