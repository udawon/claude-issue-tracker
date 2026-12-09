"""follow — 「사람이 방금 말을 건 폴더」를 플러그인 자료 폴더의 follow.json 에 남긴다(입력 훅이 부른다).

지난 실험(follow-project/proto/follow_hook.py) 추천 ⓐ 를 플러그인 안으로 옮긴 판. 거르는 기계 글:
  하위 담당(agent_id) · 헤드리스(CLAUDE_CODE_ENTRYPOINT=sdk-*) · Claude Code 가 입력 훅에 「누가 넣은 글인지」(source)를
  사람(user)이 아니라고 줄 때(2.1.332 정의에는 있고 실제 칸은 아직 안 옴 · 2026-12-01 실측) · 완료 알림 등 맨 앞 꼴
  (<task-notification … · 머리표는 issues_core.NOT_HUMAN_PREFIX 한 곳) · 사용 한도 재개 고정 문장 · 예약 깨우기(이 세션 기록
  끝 4MB 의 CronCreate·ScheduleWakeup 입력 · 그 프로젝트 .claude/scheduled_tasks.json 의 오래 가는 예약과 전문이 같음 —
  다른 세션이 건 예약은 이 세션 기록에 없다 · 모양으로는 못 가름).
  실측(2026-12-01 · PMCC 입력 훅 기록 5,481건): 예약 깨우기 53건은 모두 입력 훅까지 왔고, <system-reminder> ·
  「This session is being continued」 · [Request interrupted …] 로 시작하는 글은 0건이었다(입력 훅에 안 옴 → 거르지 않음).
★경로를 남기지 않는다 — 폴더 열쇠(sha256 앞 16자)와 폴더 이름만. 권한 600.
★PM 폴더(플러그인이 조용히 있는 곳)에서도 남긴다 — 신호는 「이슈를 만들기」가 아니라 「창이 어디를 볼지」다.
"""
from __future__ import annotations

import json
import os
import time

import registry
import issues_core as ic          # registry 가 lib 를 경로에 올린다. 기계 글 머리표는 ic.NOT_HUMAN_PREFIX 한 곳

FOLLOW_NAME = "follow.json"
RECENT_MAX = 8
MACHINE_ENTRYPOINTS = {"sdk-cli", "sdk-ts", "sdk-py", "mcp", "claude-code-github-action", "local-agent",
                       "local_agent", "bench"}
MACHINE_SOURCES = ("system", "loop_wakeup", "schedule_wakeup", "poll_event")   # 입력 훅 source 가운데 사람이 안 친 것
TASKS_FILE = os.path.join(".claude", "scheduled_tasks.json")
TASKS_MAX = 2_000_000
MACHINE_PROMPTS = frozenset((
    "Your claude.ai usage limit has reset. Continue the task you were working on when the limit"
    " was reached; do not repeat work that is already complete.",
    "Your claude.ai usage is available again before the usage-limit reset. Continue the task you"
    " were working on when the limit was reached; do not repeat work that is already complete.",
))
WAKEUP_TOOLS = ("CronCreate", "ScheduleWakeup")
TAIL = 4_000_000


def wakeup_prompts(transcript_path: str) -> set:
    out = set()
    try:
        size = os.path.getsize(transcript_path)
        with open(transcript_path, "rb") as fh:
            fh.seek(max(0, size - TAIL))
            data = fh.read()
    except OSError:
        return out
    for raw in data.split(b"\n"):
        if b"CronCreate" not in raw and b"ScheduleWakeup" not in raw:
            continue
        try:
            row = json.loads(raw)
        except ValueError:
            continue
        content = ((row.get("message") or {}).get("content")) or []
        for c in content if isinstance(content, list) else []:
            if isinstance(c, dict) and c.get("type") == "tool_use" and c.get("name") in WAKEUP_TOOLS:
                p = (c.get("input") or {}).get("prompt")
                if isinstance(p, str) and p.strip():
                    out.add(p.strip())
    return out


def task_prompts(folders) -> set:
    """그 프로젝트들의 .claude/scheduled_tasks.json 에 든 예약 글(Claude Code 2.1.332 모양 {"tasks": [{"prompt": …}]}).
    못 읽거나 모양이 다르면 빈 모음(그 글은 사람 말로 세어 카드를 접을 뿐이다)."""
    out = set()
    for d in folders:
        p = os.path.join(d, TASKS_FILE)
        try:
            if os.path.getsize(p) > TASKS_MAX:
                continue
            with open(p, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        tasks = data.get("tasks") if isinstance(data, dict) else None
        for t in tasks if isinstance(tasks, list) else []:
            if isinstance(t, dict) and isinstance(t.get("prompt"), str) and t["prompt"].strip():
                out.add(t["prompt"].strip())
    return out


def _project_folders(payload: dict, env) -> list:
    out = []
    for s in (env.get("CLAUDE_PROJECT_DIR"), payload.get("cwd")):
        if isinstance(s, str) and s:
            for d in (s, registry.project_root(s)):
                if d not in out:
                    out.append(d)
    return out


def why_machine(payload: dict, env) -> str:
    if payload.get("agent_id") or payload.get("agentId"):
        return "subagent"
    if ic.machine_session(env, MACHINE_ENTRYPOINTS):
        return "headless"                 # 자동 작업 판정과 한 함수(띄운 claude 가 -p 면 진입점이 무엇이든 · 검증 2026-12-09 결함 ②) ·
        #                                   시험용 예외: 격리 claude -p 로 「사람 첫 세션」을 재현할 때만(ISSUE_TRACKER_TEST_AS_HUMAN=1)
    if payload.get("source") in MACHINE_SOURCES:      # Claude Code 가 「사람이 안 친 글」이라고 알려 줌(sdk 는 위 헤드리스 규칙)
        return "source:%s" % payload.get("source")
    origin = payload.get("origin")
    if isinstance(origin, dict) and origin.get("kind") not in (None, "user", "human"):
        return "origin:%s" % origin.get("kind")
    prompt = payload.get("prompt")
    if not isinstance(prompt, str):
        return "no-prompt"
    if prompt.lstrip().startswith(ic.NOT_HUMAN_PREFIX):
        return "notice"
    said = prompt.strip()
    if said in MACHINE_PROMPTS:
        return "usage_reset"
    tp = payload.get("transcript_path")
    if isinstance(tp, str) and tp and said in wakeup_prompts(tp):
        return "wakeup"
    if said and said in task_prompts(_project_folders(payload, env)):
        return "wakeup"                   # 다른 세션이 건 오래 가는 예약(이 세션 기록에는 CronCreate 가 없다)
    return ""


def load(data_dir: str) -> dict:
    d = registry.read_json(os.path.join(data_dir, FOLLOW_NAME), {})
    if not isinstance(d.get("recent"), list):
        d = {"current": None, "recent": []}
    return d


def record(data_dir: str, payload: dict, env, now: float = None, why: str = None) -> bool:
    """why: 훅이 이미 구한 why_machine 값(같은 세션 기록 끝을 두 번 읽지 않게). None 이면 여기서 구한다."""
    if not isinstance(payload, dict) or payload.get("hook_event_name") not in (None, "UserPromptSubmit"):
        return False
    if why_machine(payload, env) if why is None else why:
        return False
    start = env.get("CLAUDE_PROJECT_DIR") or payload.get("cwd")
    if not isinstance(start, str) or not start:
        return False
    root = registry.project_root(start)
    cur = {"key": registry.folder_key(root), "name": registry.folder_name(root), "at": now or time.time()}
    d = load(data_dir)
    recent = [cur] + [r for r in d["recent"] if isinstance(r, dict) and r.get("key") != cur["key"]]
    del recent[RECENT_MAX:]
    registry.write_json(os.path.join(data_dir, FOLLOW_NAME), {"v": 1, "current": cur, "recent": recent})
    return True
