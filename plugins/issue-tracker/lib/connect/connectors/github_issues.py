"""GitHub Issues(gh CLI) → 공통 기록. ★사용자가 이 연결을 고른 뒤에만 부른다(첫 연결 찾기는 네트워크 0).

읽기: `gh api graphql` 한 번(이슈 100개 · 부모 parent · 막힘 blockedBy — 2026-11-30 스키마 실측 rc 0).
러너가 목록(`gh issue list --json …` 꼴)을 돌려줘도 읽는다(시험·옛 gh).
본문 대체 규칙: `Parent: #10`·`part of #10` = 부모 · `blocked by #11`·`depends on #11` = 기다림.
마지막 활동일 = 닫혔으면 closedAt · 열렸으면 updatedAt(★봇 댓글·라벨에도 바뀐다 — 실제보다 덜 잊혀 보임).
못 읽으면(gh 없음·실패·시간 초과 · JSON 아님 · 답에 errors · 저장소 칸이 비었음) 빈 목록 + 경고 — 「이슈 0개」와 갈라 둔다
(탭 끄기가 경고를 보고 열린 이슈 수를 「모름」으로 묻는다 · 반증 2026-12-03 T3: 오류만 든 답을 이슈 0개로 읽었다).
"""
from __future__ import annotations

import json
import re
import subprocess

from ._util import local_date, rec

GH_TIMEOUT = 20      # 초 · gh 한 번. 창은 탭 끄기를 25초에 끊는다 — 그 안에 「모름」 답이 나오게
PARENT_RE = re.compile(r"(?im)^\s*(?:parent|part of|상위)\s*[:：]?\s*#(\d+)")
BLOCK_RE = re.compile(r"(?i)\b(?:blocked by|depends on)\s+#(\d+)")
QUERY = ("query($o:String!,$n:String!){repository(owner:$o,name:$n){issues(first:100,states:[OPEN,CLOSED],"
         "orderBy:{field:UPDATED_AT,direction:DESC}){nodes{number title state createdAt updatedAt closedAt body "
         "parent{number} blockedBy(first:10){nodes{number}}}}}}")


def default_runner(argv):
    r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=GH_TIMEOUT)
    if r.returncode != 0:
        raise OSError((r.stderr or "gh 실패").strip()[:200])
    return r.stdout


def _argv(repo):
    o, n = repo.split("/", 1)
    return ["gh", "api", "graphql", "-f", "query=" + QUERY, "-f", "o=" + o, "-f", "n=" + n]


def sig(cfg, today, runner=None):
    # 원격이라 파일 지문이 없다 — 창은 이 대상만 5분 간격으로 읽게 한다(feed 가 시각 칸을 넣음)
    return "gh|%s|%s" % (cfg["repo"], today)


def _fail(why):
    return {"records": [], "warnings": ["GitHub 이슈를 읽지 못했습니다(%s)." % why], "native_codes": True}


def _nodes(data):
    """gh 답 → 이슈 칸 목록, 또는 None(못 읽음). 목록 꼴(옛 gh · 시험 러너)은 그대로 · graphql 꼴은 data.repository.issues.nodes."""
    if isinstance(data, list):
        return data
    if not isinstance(data, dict) or data.get("errors"):
        return None
    cur = data
    for k in ("data", "repository", "issues"):
        cur = cur.get(k) if isinstance(cur, dict) else None
    if not isinstance(cur, dict):
        return None
    nodes = cur.get("nodes")
    return nodes if isinstance(nodes, list) else ([] if nodes is None else None)


def read(cfg, today, runner=None):
    runner = runner or default_runner
    try:
        data = json.loads(runner(_argv(cfg["repo"])))
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return _fail(type(e).__name__)
    nodes = _nodes(data)
    if nodes is None:
        return _fail("답 모양이 다름")
    nums = {n["number"] for n in nodes if isinstance(n, dict) and isinstance(n.get("number"), int)}
    out = []
    for n in nodes:
        if not isinstance(n, dict) or n.get("number") not in nums:
            continue
        body = n.get("body") or ""
        par = (n.get("parent") or {}).get("number") if isinstance(n.get("parent"), dict) else None
        if par is None:
            m = PARENT_RE.search(body)
            par = int(m.group(1)) if m else None
        blocked = [b["number"] for b in ((n.get("blockedBy") or {}).get("nodes") or []) if isinstance(b, dict)]
        blocked += [int(x) for x in BLOCK_RE.findall(body)]
        closed = str(n.get("state")).upper() == "CLOSED"
        r = rec("#%d" % n["number"], n.get("title") or "", code="#%d" % n["number"], closed=closed,
                parent="#%d" % par if par in nums and par != n["number"] else None,
                last=local_date(n.get("closedAt") if closed else n.get("updatedAt")),
                last_basis="닫은 날" if closed else "GitHub 고친 시각", status=str(n.get("state") or "").lower(),
                created=local_date(n.get("createdAt")))
        for b in dict.fromkeys(blocked):
            r["waits"].append({"kind": "issue", "what": "#%d" % b})
        out.append(r)
    return {"records": out, "warnings": [], "native_codes": True}
