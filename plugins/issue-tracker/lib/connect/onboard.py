"""onboard: 처음 켠 폴더에서 이슈가 있을 만한 곳을 찾고, 진짜 고를 것이 있을 때만 **한 번** 묻고, 폴더별로 기억한다.

네 종류(discover 의 mode):
  owned   : 그 폴더를 맡은 체계가 분명함(PM 표시 .pmcc/config.json · PMCC 모양 · Mindshare 훅) → 묻지 않고 연결
  ask     : 이슈를 적어 둔 곳을 찾음(md 이슈 폴더 · 할 일 파일 · GitHub 이슈 흔적) → 카드 한 장으로 한 번 묻기
  propose : 이슈로 나눠 적는 곳은 없고 커밋 이력이 있음 → 이슈로 나눠 적는 방식 + 그 프로젝트에서 뽑은 첫 이슈 후보를
            한 장으로 제안(예 / 고쳐서 / 나중에). 동의 없이 아무것도 안 만든다. 「예」로 만든 이슈는 이 컴퓨터 기록에만 적는다
  silent  : 아무것도 없음 → 묻지 않고 이 컴퓨터 기록으로 시작
찾기는 네트워크 0: 파일·.git/config·git log 만 본다(GitHub 이슈는 연결을 고른 뒤에 처음 읽는다). 노션은 찾지도 권하지도 않는다.
답 받기: 같은 세션의 다음 사람 말이 번호·예·나중에 같은 짧은 답(12자 이하)이거나 「고쳐서 …」 꼴이면 이 훅이 받는다
  (Claude 가 대신 고르지 않게). 그 밖의 말(「수정해줘 로그인 화면…」 같은 평소 작업 요청)은 답이 아니고 카드도 닫지 않는다.
  그 세션에 답이 없으면 다음 세션에서 다시 묻지 않고 이 컴퓨터 기록으로 둔다(how=unanswered).
헤드리스(claude -p · SDK)에서는 묻지도 기억하지도 않고, 다른 세션에 떠 있는 카드도 건드리지 않는다.
  다른 도구가 저장소에 띄우는 헤드리스 세션이 질문을 먹지 않게. (시험용 예외: ISSUE_TRACKER_TEST_AS_HUMAN=1)
git 이 느려 찾기를 다 못 끝내면(한 번 GIT_TIMEOUT · 모두 FIND_BUDGET) 그 찾기의 나머지 git 은 부르지 않고, 「물을 것 없음」으로
  굳히지 않고 다음 세션에 다시 해 본다(how=retry · RETRY_MAX 번까지 · 그다음 세션은 뽑힌 만큼으로 정한다).
제안 카드의 후보 글(커밋 제목 · README 줄 · 브랜치 이름)은 비밀값처럼 보이는 것을 가리고 싣는다(hide_secrets).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import stat
import subprocess
import time

import registry
from connectors import LABELS, md_folder, todo_file

MD_DIRS = ("issues", "docs/issues", ".issues", "tasks", "docs/tasks", "backlog", ".github/issues")
TODO_FILES = ("TODO.md", "todo.md", "TASKS.md", "tasks.md", "BACKLOG.md", "backlog.md")
HEADLESS = {"sdk-cli", "sdk-ts", "sdk-py", "mcp", "claude-code-github-action", "local-agent", "local_agent", "bench"}
PROPOSE_MAX = 5
ASK_MAX = 3
GIT_TIMEOUT = 2.0          # git 한 번
FIND_BUDGET = 4.0          # 찾기 한 번에 git 을 기다리는 시간 모두(세션 시작 훅의 시간 상한은 10초)
RETRY_MAX = 2              # git 이 느려 못 뽑은 찾기를 다음 세션에 다시 해 보는 횟수
EDIT_PREFIX = "고쳐서"      # 카드 답으로 받는 긴 말은 이 꼴 하나(카드에 적힌 꼴)
HIDDEN = "[가림]"
YES = {"예", "네", "응", "ㅇㅇ", "좋아", "좋아요", "yes", "y", "ok", "만들어", "만들어줘", "만들어 줘"}
LATER = {"나중에", "아니", "아니요", "아뇨", "no", "n", "다음에", "괜찮아"}
ISSUE_REF = re.compile(r"(?i)\b(?:fix(?:e[sd])?|close[sd]?|resolve[sd]?|refs?)\s*:?\s+#\d+")
GH_URL = re.compile(r"github\.com[:/]+([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


# ─── 찾기 ──────────────────────────────────────────────────────
def _git(root, *args, probe=None):
    """git 한 번(읽기만). probe(찾기 한 번의 기록 · dict)를 주면 그 찾기 전체에 시간 상한을 둔다: 한 번이라도 시간이 넘으면
    probe["slow"] 를 남기고 그 찾기의 나머지 git 은 부르지 않는다(세션 시작이 git 을 여러 번 기다리지 않게)."""
    timeout = GIT_TIMEOUT
    if probe is not None:
        if probe.get("slow"):
            return None
        left = probe.setdefault("deadline", time.monotonic() + FIND_BUDGET) - time.monotonic()
        if left <= 0:
            probe["slow"] = True
            return None
        timeout = min(timeout, left)
    try:
        r = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        if probe is not None:
            probe["slow"] = True
        return None
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


# ─── 비밀값 가리기 ─────────────────────────────────────────────
# 제안 카드의 후보 글은 커밋 제목 · README 줄 · 브랜치 이름에서 그대로 온다. 그 글은 카드(화면 · 모델)와 연결 기억, 「예」면
# 이슈 제목에 남는다. 그래서 비밀값처럼 보이는 것은 싣기 전에 가린다(재검증 2026-11-30 결함 8). 가리는 쪽으로 기운다:
# 보통 글이 가끔 가려지는 것보다 비밀값이 남는 것이 비싸다.
_SECRET_RES = (
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"(?<![A-Za-z0-9])(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_\-]{16,}"
               r"|xox[abposr]-[A-Za-z0-9\-]{10,}|sk-[A-Za-z0-9]{20,}|sk-(?:ant|proj)-[A-Za-z0-9_\-]{16,}"
               r"|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_\-]{30,}|eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,})"),
    re.compile(r"(?<=://)[^/\s:@]+:[^/\s@]+(?=@)"),                 # https://사람:비밀번호@곳
)
_SECRET_KV = re.compile(r"(?i)((?<![A-Za-z0-9])(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|secret[_-]?key"
                        r"|private[_-]?key|client[_-]?secret|auth[_-]?token)(?![A-Za-z0-9])|비밀번호|비번|암호|토큰)"
                        r"(\s*[:=]\s*[\"']?)([^\s,;)」\"']+)")
_SECRET_LONG = re.compile(r"(?<![A-Za-z0-9])[A-Za-z0-9]{32,}(?![A-Za-z0-9])")      # 붙임표·빗금에서 끊는다(브랜치 이름·경로)
_SECRET_B64 = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{30,}={1,2}")              # 끝이 = 인 base64 덩어리


def _random_looking(core):
    if re.fullmatch(r"[0-9a-fA-F]{32,}", core):
        return True
    return bool(re.search(r"[a-z]", core) and re.search(r"[A-Z]", core) and re.search(r"[0-9]", core))


def hide_secrets(text):
    """비밀값처럼 보이는 것(알려진 토큰 꼴 · 주소 속 비밀번호 · 「password=…」 꼴의 값 · 대문자·소문자·숫자가 섞인 32자 넘는 덩어리)을
    HIDDEN 으로 바꾼다(끝이 = 인 30자 넘는 base64 덩어리도). 붙임표·밑줄·빗금은 덩어리를 끊는다(브랜치 이름 · 경로가 안 가려지게).
    그 밖의 글은 그대로."""
    if not text:
        return text
    for rx in _SECRET_RES:
        text = rx.sub(HIDDEN, text)
    text = _SECRET_KV.sub(lambda m: m.group(1) + m.group(2) + HIDDEN, text)
    text = _SECRET_B64.sub(HIDDEN, text)
    return _SECRET_LONG.sub(lambda m: HIDDEN if _random_looking(m.group(0)) else m.group(0), text)


def _pm_root(start):
    d = os.path.realpath(start)
    for _ in range(64):
        if os.path.lexists(os.path.join(d, ".pmcc", "config.json")):
            return d
        if os.path.exists(os.path.join(d, ".git")):
            return None
        up = os.path.dirname(d)
        if up == d:
            return None
        d = up
    return None


def _mindshare_ledger(root):
    for name in ("settings.json", "settings.local.json"):
        data = registry.read_json(os.path.join(root, ".claude", name), {})
        for groups in (data.get("hooks") or {}).values():
            for g in groups if isinstance(groups, list) else []:
                for h in (g.get("hooks") or []) if isinstance(g, dict) else []:
                    cmd = h.get("command") if isinstance(h, dict) else None
                    if isinstance(cmd, str) and "mindshare.cli" in cmd:
                        m = re.search(r"--ledger\s+(\S+)", cmd)
                        if m and os.path.exists(m.group(1)):
                            return m.group(1)
    return None


def owned_of(folder):
    pm = _pm_root(folder)
    if pm:
        return {"kind": "pmcc_files", "cfg": {"root": pm}, "label": "PM 이슈 파일", "evidence": ".pmcc/config.json"}
    root = registry.project_root(folder)
    issues = os.path.join(root, "issues")
    if os.path.isdir(os.path.join(root, "command-center")) and os.path.isdir(issues):
        try:                              # issues/ 가 없거나 못 읽으면 PM 이슈 파일 모양이 아니다(재검증 결함 6: 전에는 여기서 죽었다)
            names = os.listdir(issues)
        except OSError:
            names = []
        if any(n.startswith(("ISS-", "MISC-")) for n in names):
            return {"kind": "pmcc_files", "cfg": {"root": root}, "label": "PM 이슈 파일", "evidence": "command-center + issues"}
    db = _mindshare_ledger(root)
    if db:
        return {"kind": "mindshare_ledger", "cfg": {"db": db}, "label": "Mindshare 장부", "evidence": "Mindshare 훅"}
    return None


def _todo_files(root):
    """폴더 안의 할 일 파일 → [(실제 이름, 경로)]. 이름은 대소문자를 가리지 않고 맞추고, 같은 파일(맥은 대소문자를 안 가려
    TODO.md 와 todo.md 가 같은 파일 · 다른 이름의 링크)은 한 번만 낸다(재검증 결함 3: 같은 파일이 선택지에 두 번 나왔다)."""
    order = {}
    for i, n in enumerate(TODO_FILES):
        order.setdefault(n.lower(), i)
    try:
        names = os.listdir(root)
    except OSError:
        return []
    out, seen = [], set()
    for name in sorted((n for n in names if n.lower() in order), key=lambda n: (order[n.lower()], n)):
        p = os.path.join(root, name)
        try:
            st = os.stat(p)
        except OSError:
            continue
        if not stat.S_ISREG(st.st_mode) or (st.st_dev, st.st_ino) in seen:
            continue
        seen.add((st.st_dev, st.st_ino))
        out.append((name, p))
    return out


def candidates(root, env, probe=None):
    out = []
    for rel in MD_DIRS:
        d = os.path.join(root, rel)
        if os.path.isdir(d):
            n = len(md_folder.files(d))
            if n:
                out.append({"kind": "md_folder", "cfg": {"dir": d}, "label": "이슈 폴더 %s/" % rel,
                            "evidence": "md 파일 %d개" % n, "available": True, "score": 100 + n})
    for name, p in _todo_files(root):
        try:
            with open(p, encoding="utf-8") as fh:
                n = sum(1 for ln in fh.read().split("\n") if todo_file.LINE.match(ln))
        except (OSError, UnicodeDecodeError):
            n = 0
        if n:
            out.append({"kind": "todo_file", "cfg": {"file": p}, "label": "할 일 파일 %s" % name,
                        "evidence": "체크 항목 %d개" % n, "available": True, "score": 50 + n})
    url = (_git(root, "config", "--get", "remote.origin.url", probe=probe) or "").strip() \
        if os.path.exists(os.path.join(root, ".git")) else ""
    m = GH_URL.search(url)
    if m:
        repo = "%s/%s" % (m.group(1), m.group(2))
        log = _git(root, "log", "-200", "--format=%s", probe=probe) or ""
        # ★PR 번호는 세지 않는다 — 팀 저장소 커밋 제목의 #번호는 「Merge pull request #N」·「(PR #N)」·끝의 「(#N)」(PR 합치기)
        #   뿐이었다(2026-11-30 실측: 팀 프론트엔드 저장소 200개 중 이슈 낱말 연결 0). 이슈를 닫는 낱말이 붙은 것만 센다.
        refs = len(ISSUE_REF.findall(log))
        tmpl = os.path.isdir(os.path.join(root, ".github", "ISSUE_TEMPLATE"))
        has_gh = bool(shutil.which("gh", path=env.get("PATH")))
        ev = "커밋 제목에 이슈 연결(fixes #N 꼴) %d개" % refs + (" · 이슈 서식 있음" if tmpl else "")
        out.append({"kind": "github_issues", "cfg": {"repo": repo}, "label": "GitHub 이슈 %s" % repo, "evidence": ev,
                    "available": has_gh and (refs > 0 or tmpl), "score": 30 + refs,
                    "why_not": None if has_gh else "gh 가 없음" if (refs or tmpl) else "이슈를 쓴 흔적 없음"})
    out.sort(key=lambda c: -c["score"])
    return out


def proposal(root, today, probe=None):
    """이슈로 나눠 적지 않던 프로젝트 → 지금 진행 중으로 보이는 일 후보(최대 5 · 비밀값처럼 보이는 글은 가림)."""
    if not os.path.exists(os.path.join(root, ".git")):
        return None
    count = (_git(root, "rev-list", "--count", "--all", probe=probe) or "0").strip()
    if not count.isdigit() or int(count) < 2:
        return None
    cur = (_git(root, "symbolic-ref", "--short", "HEAD", probe=probe) or "").strip()
    default = cur or "main"
    for cand in ("main", "master", "dev", "develop"):
        if _git(root, "rev-parse", "--verify", "-q", cand, probe=probe) is not None:
            default = cand
            break
    items = []
    branches = (_git(root, "for-each-ref", "--sort=-committerdate", "--format=%(refname:short)\t%(committerdate:short)\t%(subject)",
                     "refs/heads", probe=probe) or "").splitlines()
    merged = set((_git(root, "branch", "--format=%(refname:short)", "--merged", default, probe=probe) or "").split())
    for ln in branches:
        name, when, subj = (ln.split("\t") + ["", ""])[:3]
        if name and name != default and name not in merged:
            items.append({"title": "「%s」 브랜치 마무리" % name, "why": "아직 합치지 않은 브랜치 · 마지막 커밋 %s 「%s」" % (when, subj),
                          "when": when})
    readme = os.path.join(root, "README.md")
    if os.path.isfile(readme):
        try:
            with open(readme, encoding="utf-8") as fh:
                readme_lines = fh.read().split("\n")
            for ln in readme_lines:
                mm = re.match(r"^\s*[-*]\s+\[ \]\s+(.+?)\s*$", ln)
                if mm and sum(1 for i in items if i["why"].startswith("README")) < 2:
                    items.append({"title": mm.group(1), "why": "README 에 체크 안 된 할 일", "when": None})
        except (OSError, UnicodeDecodeError):
            pass
    since = (dt.date.fromisoformat(today) - dt.timedelta(days=14)).isoformat()
    log = _git(root, "log", default, "--since=" + since, "--format=%ad\t%s", "--date=short", probe=probe) or ""
    groups = {}
    for ln in log.splitlines():
        when, _, subj = ln.partition("\t")
        mm = re.match(r"^\w+\(([^)]+)\)", subj)
        g = mm.group(1) if mm else None
        if g:
            groups.setdefault(g, []).append((when, subj))
    for g, rows in sorted(groups.items(), key=lambda kv: max(r[0] for r in kv[1]), reverse=True)[:2]:
        items.append({"title": "%s 작업 이어서" % g, "why": "최근 2주 커밋 %d개 · 마지막 %s 「%s」" % (len(rows), rows[0][0], rows[0][1]),
                      "when": rows[0][0]})
    # ★맥 git grep -E 는 \b 를 모른다(2026-11-30 실측 rc 1 · 0건) → -w 로 낱말 경계
    todo = _git(root, "grep", "-n", "-I", "-w", "-E", "TODO|FIXME", probe=probe) or ""
    spots = [ln for ln in todo.splitlines() if ln.strip()]
    if spots:
        first = spots[0].split(":", 2)
        ex = "%s:%s" % (first[0], first[1]) if len(first) >= 2 else spots[0][:40]
        items.append({"title": "코드에 남은 할 일 표시 정리 (TODO·FIXME %d곳)" % len(spots), "why": "예: %s" % ex, "when": None})
    seen, out = set(), []
    for i in items:
        i["title"], i["why"] = hide_secrets(i["title"]), hide_secrets(i["why"])
        if i["title"] not in seen:
            seen.add(i["title"])
            out.append(i)
    del out[PROPOSE_MAX:]
    return {"candidates": out, "default_branch": default} if out else None


def discover(folder, env, owned_only=False, today=None):
    today = today or dt.date.today().isoformat()
    root = registry.project_root(folder)
    res = {"folder": root, "name": registry.folder_name(root), "owned": None, "candidates": [], "proposal": None}
    own = owned_of(folder)
    if own:
        res.update(mode="owned", owned=own)
        return res
    if owned_only:
        res["mode"] = "silent"
        return res
    probe = {}
    res["candidates"] = candidates(root, env, probe)
    if any(c["available"] for c in res["candidates"]):
        res["mode"] = "ask"
    else:
        res["proposal"] = proposal(root, today, probe)
        res["mode"] = "propose" if res["proposal"] else "silent"
    res["slow"] = bool(probe.get("slow"))          # git 이 시간 안에 못 끝나 다 못 봄(session_start 가 다음 세션에 다시)
    return res


# ─── 글 ────────────────────────────────────────────────────────
WAY = ("· 이슈 하나 = 한 가지 일입니다. 큰 일(메인 이슈) 아래에 그 일을 하다 생긴 일(서브 이슈)을, 서브에서 또 생긴 일을 "
       "한 단 더 아래에 둡니다(3단까지).\n"
       "· 상태는 진행 · 보류 · 끝남 셋입니다. 보류에는 무엇을 기다리는지(날짜나 다른 이슈)를 함께 적습니다. "
       "그날이 오거나 그 일이 끝나면 다시 날을 셉니다.\n"
       "· 손대지 않은 지 8~14일이면 「잊혀져가는」, 15일부터 「잊혀진」으로 저절로 표시합니다. 이슈를 만들거나, 상태를 "
       "바꾸거나, 그 아래 이슈를 다룬 날이 손댄 날입니다.\n"
       "· 큰 일을 끝낼 때 아래 일이 남아 있으면 ① 같이 끝냄 ② 따로 떼어 냄 ③ 큰 일을 끝내지 않음 중에서 고릅니다.")


def options(r):
    avail = [c for c in r["candidates"] if c["available"]][:ASK_MAX]
    opts = [{"kind": c["kind"], "cfg": c["cfg"],
             "label": "%s (%s). %s" % (c["label"], c["evidence"],
                                         "고르시면 그때 GitHub 에서 읽어 옵니다(읽기만)" if c["kind"] == "github_issues"
                                         else "읽기만 합니다")} for c in avail]
    opts.append({"kind": "plugin_store", "cfg": {}, "label": "이 컴퓨터에만 따로 적기 (이슈 추적기 기록)"})
    opts.append({"kind": "later", "cfg": {}, "label": "나중에 (그동안은 %d번처럼 이 컴퓨터에 적습니다)" % (len(opts))})
    return opts


def card_text(r):
    if r["mode"] == "ask":
        lines = ["이슈 추적기: 이 폴더에서 일을 적어 둔 곳을 찾았습니다. 어느 것을 이슈 추적기에 보여 드릴까요? 번호로 답해 주세요."]
        for i, o in enumerate(options(r), 1):
            lines.append("  %d) %s" % (i, o["label"]))
        lines.append("한 번만 여쭙니다.")
        return "\n".join(lines)
    if r["mode"] == "propose":
        cands = r["proposal"]["candidates"]
        lines = ["이슈 추적기: 이 폴더에는 일을 이슈로 나눠 적는 곳이 아직 없습니다. 최근 작업을 보니 지금 하고 계신 일이 "
                 "%d가지로 보입니다." % len(cands)]
        for i, c in enumerate(cands, 1):
            lines.append("  %d. %s: %s" % (i, c["title"], c["why"]))
        lines.append("이렇게 적어 두면 잊혀진 일이 저절로 보입니다:")
        lines.append(WAY)
        lines.append("기록은 이 컴퓨터 안에만 둡니다(저장소에 파일을 만들지 않습니다).")
        lines.append("위 %d가지를 이슈로 만들까요? 예 / 고쳐서 (예: 「고쳐서 2번 빼고」) / 나중에" % len(cands))
        return "\n".join(lines)
    return ""


def context_text(r, card):
    head = ("[이슈 추적기 · 처음 켠 폴더] 사용자에게 아래 카드를 이번 첫 답의 맨 앞에 그대로 한 번 보여 주세요"
            "(줄이거나 고치지 마세요). 당신이 대신 고르지 마세요. 사용자가 다른 일을 먼저 시키면 카드를 먼저 보이고 그 일도 하세요.")
    if r["mode"] == "ask":
        tail = "사용자가 번호로 답하면 이슈 추적기가 알아서 연결합니다."
    else:
        tail = ("사용자가 「예」라고 하면 이슈 추적기가 알아서 만듭니다. 「고쳐서 …」라고 하면 고친 목록대로 issue_new 도구로 "
                "한 건씩 만드세요(메인 이슈로 · 사용자가 말한 대로만).")
    return "%s %s\n\n%s" % (head, tail, card)


# ─── 흐름 ──────────────────────────────────────────────────────
def _headless(env):
    return (env.get("CLAUDE_CODE_ENTRYPOINT") or "") in HEADLESS and env.get("ISSUE_TRACKER_TEST_AS_HUMAN") != "1"


def session_start(data_dir, folder, env, session_id, now=None, tracked=False):
    """tracked: 이 추적기 기록에 이 폴더 이름의 이슈가 이미 있음(앞 판부터 써 온 폴더). 그런 폴더는 처음 켠 폴더가 아니므로
    묻거나 제안하지 않고 이 추적기 기록으로 둔다(묻고 다른 곳을 고르면 그동안 적어 온 이슈가 안 보이게 된다)."""
    now = now or time.time()
    root = registry.project_root(folder)
    conn = registry.get_connection(data_dir, root)
    if _headless(env):                    # 묻지도 기억하지도 않고, 다른 세션에 떠 있는 카드도 건드리지 않는다(재검증 결함 2)
        return {"system": None, "context": None, "conn": conn}
    if conn and conn.get("how") == "pending":
        p = conn.get("pending") or {}
        if p.get("session") == session_id:
            return {"system": None, "context": None, "conn": conn}
        conn = registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "unanswered",
                                                         "at": now})
        return {"system": None, "context": None, "conn": conn}
    tries = None
    if conn and conn.get("how") == "retry":
        tries = conn["tries"] if isinstance(conn.get("tries"), int) else RETRY_MAX
    if conn and tries is None:
        return {"system": None, "context": None, "conn": conn}
    r = discover(root, env)
    if r["mode"] == "owned":
        conn = registry.save_connection(data_dir, root, {"kind": r["owned"]["kind"], "cfg": r["owned"]["cfg"],
                                                         "how": "auto", "at": now})
        return {"system": None, "context": None, "conn": conn, "mode": "owned"}
    if r.get("slow") and not tracked and (tries or 0) < RETRY_MAX:
        # git 이 느려 다 못 봤다: 「물을 것 없음」으로 굳히지 않고 다음 세션에 다시(재검증 결함 5). 그동안은 이 컴퓨터 기록으로 적는다
        conn = registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "retry",
                                                         "tries": (tries or 0) + 1, "at": now})
        return {"system": None, "context": None, "conn": conn, "mode": "retry"}
    if r["mode"] == "silent" or tracked:
        how = "tracked" if tracked else "default"
        conn = registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": how, "at": now})
        return {"system": None, "context": None, "conn": conn, "mode": "tracked" if tracked else "silent"}
    card = card_text(r)
    pend = {"session": session_id, "mode": r["mode"], "at": now}
    if r["mode"] == "ask":
        pend["options"] = [{"kind": o["kind"], "cfg": o["cfg"], "label": o["label"]} for o in options(r)]
    else:
        pend["candidates"] = r["proposal"]["candidates"]
    conn = registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "pending",
                                                     "pending": pend, "at": now})
    return {"system": card, "context": context_text(r, card), "conn": conn, "mode": r["mode"]}


def ensure_owned(data_dir, folder, now=None):
    """연결 기억이 없는 폴더가 PM·Mindshare 표시를 갖고 있으면 묻지 않고 연결해 둔다(PM 폴더는 플러그인이 조용히
    돌아서 세션 시작 연결이 안 불릴 수 있다. 2026-11-30 훅 직접 시험에서 f4-pm 연결이 비었던 것)."""
    root = registry.project_root(folder)
    if registry.get_connection(data_dir, root):
        return None
    own = owned_of(root)
    if not own:
        return None
    return registry.save_connection(data_dir, root, {"kind": own["kind"], "cfg": own["cfg"], "how": "auto",
                                                     "at": now or time.time()})


def _token(prompt):
    s = re.sub(r"[\s.!~,。]+$", "", (prompt or "").strip()).strip().lower()
    return s if len(s) <= 12 else None



def user_prompt(data_dir, folder, env, session_id, prompt, now=None, creator=None):
    now = now or time.time()
    root = registry.project_root(folder)
    conn = registry.get_connection(data_dir, root)
    if not conn or conn.get("how") != "pending" or (conn.get("pending") or {}).get("session") != session_id:
        return {"context": None, "created": []}
    p = conn["pending"]
    tok = _token(prompt)
    if p["mode"] == "ask":
        opts = p.get("options") or []
        pick = None
        if tok and tok.isdigit() and 1 <= int(tok) <= len(opts):
            pick = opts[int(tok) - 1]
        elif tok in YES and opts:
            pick = opts[0]
        elif tok in LATER:
            pick = {"kind": "later", "cfg": {}, "label": "나중에"}
        if not pick:
            return {"context": None, "created": []}
        if pick["kind"] == "later":
            registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "declined", "at": now})
            return {"context": "[이슈 추적기] 사용자가 「나중에」를 골랐습니다. 이 폴더는 이슈 추적기 기록으로 씁니다. "
                               "사용자에게 한 줄로만 알리세요.", "created": []}
        kind = pick["kind"]
        registry.save_connection(data_dir, root, {"kind": kind, "cfg": pick["cfg"], "how": "asked", "at": now})
        label = LABELS.get(kind, kind) if kind != "plugin_store" else "이 컴퓨터의 이슈 추적기 기록"
        return {"context": "[이슈 추적기] 사용자가 고른 대로 이 폴더를 「%s」에 연결했습니다. 이 폴더의 이슈는 이제 그곳에서 읽습니다. "
                           "사용자에게 한 줄로만 알리세요." % label, "created": []}
    titles = [c["title"] for c in p.get("candidates") or []]
    if tok in YES:
        made = creator(data_dir, registry.folder_name(root), titles, now) if creator else []   # 만드는 일은 issues_core 하나(훅이 넘김)
        registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "proposed-yes", "at": now})
        return {"context": "[이슈 추적기] 사용자가 「예」라고 해서 메인 이슈 %d개를 만들었습니다: %s. 사용자에게 한 줄로 알리세요."
                           % (len(made), " · ".join(made)), "created": made}
    if tok in LATER:
        registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "declined", "at": now})
        return {"context": "[이슈 추적기] 사용자가 「나중에」라고 해서 아무것도 만들지 않았습니다. 다시 묻지 않습니다. "
                           "사용자에게 한 줄로만 알리세요.", "created": []}
    said = (prompt or "").strip()
    if said.startswith(EDIT_PREFIX) and re.sub(r"[\s.!?~,。]+", "", said[len(EDIT_PREFIX):]):
        # 「고쳐서 …」 꼴만 받는다(재검증 결함 1: 전에는 「고쳐」·「수정」으로 시작하는 평소 작업 요청까지 답으로 먹어 카드가 닫혔다)
        registry.save_connection(data_dir, root, {"kind": "plugin_store", "cfg": {}, "how": "edited", "at": now})
        return {"context": "[이슈 추적기] 사용자가 후보를 고쳐서 만들라고 했습니다. 제안한 후보: %s. 사용자 말대로 고친 목록을 "
                           "issue_new 도구로 한 건씩 메인 이슈로 만들고, 만든 것을 한 줄로 알리세요."
                           % " / ".join("%d. %s" % (i, t) for i, t in enumerate(titles, 1)), "created": []}
    return {"context": None, "created": []}
