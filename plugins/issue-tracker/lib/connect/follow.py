"""follow — 「사람이 방금 말을 건 폴더」를 플러그인 자료 폴더의 follow.json 에 남긴다(입력 훅이 부른다).

지난 실험(follow-project/proto/follow_hook.py) 추천 ⓐ 를 플러그인 안으로 옮긴 판. 거르는 기계 글:
  하위 담당(agent_id) · 헤드리스(CLAUDE_CODE_ENTRYPOINT=sdk-*) · 완료 알림 등 맨 앞 꼴(<task-notification … ·
  플러그인 NOT_HUMAN_PREFIX 와 같음) · 사용 한도 재개 고정 문장 · 예약 깨우기(이 세션 기록 끝 4MB 의 CronCreate·
  ScheduleWakeup 입력과 전문이 같음 — 모양으로는 못 가름).
★경로를 남기지 않는다 — 폴더 열쇠(sha256 앞 16자)와 폴더 이름만. 권한 600.
★PM 폴더(플러그인이 조용히 있는 곳)에서도 남긴다 — 신호는 「이슈를 만들기」가 아니라 「창이 어디를 볼지」다.
"""
from __future__ import annotations

import json
import os
import time

import registry

FOLLOW_NAME = "follow.json"
RECENT_MAX = 8
MACHINE_ENTRYPOINTS = {"sdk-cli", "sdk-ts", "sdk-py", "mcp", "claude-code-github-action", "local-agent",
                       "local_agent", "bench"}
NOT_HUMAN_PREFIX = ("<task-notification", "<scheduled-task", "<cron", "<peer-message", "<teammate-message",
                    "<agent-message", "<local-command", "<command-")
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


def why_machine(payload: dict, env) -> str:
    if payload.get("agent_id") or payload.get("agentId"):
        return "subagent"
    if (env.get("CLAUDE_CODE_ENTRYPOINT") or "") in MACHINE_ENTRYPOINTS and env.get("ISSUE_TRACKER_TEST_AS_HUMAN") != "1":
        return "headless"                 # 시험용 예외: 격리 claude -p 로 「사람 첫 세션」을 재현할 때만
    origin = payload.get("origin")
    if isinstance(origin, dict) and origin.get("kind") not in (None, "user", "human"):
        return "origin:%s" % origin.get("kind")
    prompt = payload.get("prompt")
    if not isinstance(prompt, str):
        return "no-prompt"
    if prompt.lstrip().startswith(NOT_HUMAN_PREFIX):
        return "notice"
    if prompt.strip() in MACHINE_PROMPTS:
        return "usage_reset"
    tp = payload.get("transcript_path")
    if isinstance(tp, str) and tp and prompt.strip() in wakeup_prompts(tp):
        return "wakeup"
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
