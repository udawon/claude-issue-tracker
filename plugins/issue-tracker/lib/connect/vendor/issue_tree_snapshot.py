"""issue_tree — 이슈 파일 → 이슈 추적기 창이 그리는 나무 자료.

[이슈 추적기 플러그인 사본] PM 이슈 파일(연결 대상 pmcc_files)을 읽으려고 넣은 사본이다. 원본 = PMCC 저장소
command-center/lib/issue_tree.py(2026-11-30 판). 설명 글의 사람 호칭만 「사용자」로 바꿨고 코드는 원본과 같다
(설명 글을 뺀 구문 나무 대조로 확인). 원본이 바뀌면 다시 복사한다.

ISS-2026-11-27-issue-sticky-tracker 본 구현 A. 화면 정본 = 그 이슈의 「사용자 의도 확정」 표 1~14.
시제품 design-system/pmcc/mockups/issue-sticky/v3/data/tree_build.py 에서 1단계 실험이 고른 안만 옮겼다
(계보 parent 우선→discovered_in · 넓은 판독 · H2 보류 · 처음 본 날 고정 번호). 실험용 갈래(git 과거 재생 ·
다른 번호 방식 · 화면 줄 세우기)는 옮기지 않았다 — 줄 세우기는 창(issue_window.html)이 실제 글자 폭으로 한다.

★표준 라이브러리만 · 3.9 문법만(맥 기본 /usr/bin/python3 3.9 로 돈다 — 팀원 맥에 설치 없이).
★다른 PMCC 모듈을 import 하지 않는다 — 이 파일 하나만 팀 공유본에 옮겨도 서게 하려는 것이다.
★읽기 전용 — 이슈 파일·결정 장부는 읽기만 한다. 쓰는 곳은 번호 장부(issue_codes.json) 하나뿐이다.

명령줄(창이 10초마다 부른다):
  /usr/bin/python3 -I -B command-center/lib/issue_tree.py --root <PMCC 뿌리> [--if-changed <지문>]
    → 표준 출력에 JSON. --if-changed 의 지문이 지금 입력과 같으면 {"same": true, "sig": …} 만 낸다.

판정 규칙과 근거:
  · 계보: parent 가 가리키는 이슈가 있으면 그 밑, 없으면 discovered_in 밑. 둘 다 없거나 없는 ID 면 뿌리.
    (1단계 ㉮ — 열린 홑 이슈 48→15 · 알려진 집안 3종이 한 나무로 · parent 채움 28% 실측)
  · ★떼어 낸 서브: 머리말 `detached_from:` 칸에 값이 있으면 discovered_in 으로 다시 잇지 않는다
    (사용자 AA 예시 · 헌법 §4 ② 「parent 를 비우고 사유 한 줄」). 칸 이름은 11/27 관문 설계의 「끊기 사유 검사」
    (`detached_from: <옛 부모> — <사유>`)를 따랐다. 2026-11-30 실측: parent 를 비운 이력이 git·작업 트리
    모두 0건이라 다른 근거(진행 줄 문구 등)는 쓰지 않는다 — 자유 글 판독은 「따로 떼어 여쭘」 같은 말에 잘못 걸린다.
  · 마지막 활동일: 활동 줄 날짜 · 머리말 updated · created 중 오늘 이전의 가장 늦은 날. 셋 다 없으면 파일을
    마지막으로 고친 날. 활동 줄 = 날짜가 줄머리에 있거나 「라벨 (날짜」 괄호 안에 있는 목록 줄(절은 안 가림 ·
    「라벨: 날짜」·마감 낱말이 붙은 날짜는 빼냄 — 규칙과 실측은 _ACT_HEAD 위 주석). updated 를 함께 보는 것은
    명령줄로 상태만 바꾸고 진행 줄을 안 남긴 경우를 놓치지 않으려는 것.
  · 상태: 끝남(done·cancelled) / 진행(0~7일) / 보류(기다리는 이유가 있고 아직 안 채워짐) /
    잊혀져가는(8~14일) / 잊혀진(15일부터). 확정 4·8.
    - 7일 안에 손댄 이슈는 기다리는 이유가 있어도 진행(PM 기본값 11/29 — 오늘 손댄 이슈가 보류로 뜨던 것)
    - 보류의 근거: ask_after(조건 전부 AND) · blocked_by · 결정 장부의 대기 질문(kind=confirm 은 제외 — PM 판단
      11/29 · 단 멈춤 상태 이슈는 친다) · 멈춤 상태 이슈 본문의 대기 중 결정 번호 · 사용자 신호 기다림(signal_waits)
    - ★상태 낱말(blocked·in_review)만으로는 보류가 아니다 — 기다리는 것이 안 적혀 있으면 잊힘 규칙을 탄다
      (2026-11-30 verifier 깨짐 2 · 자세한 근거는 classify 설명)
    - 서로 기다리는 이슈 · 없는 날짜 조건은 깨진 조건(영원히 보류가 되지 않게)
    - 조건이 채워지면 채워진 날과 마지막 활동일 중 늦은 날부터 센다. 풀린 결정 질문의 풀린 날도 같다
  · 짧은 자리 번호: 처음 본 순간 붙이고 다시는 안 바꾼다(1단계 ㉱ — 네 재생 모두 바뀜 0).
    ★끝난 나무만 있는 뿌리에는 글자를 쓰지 않는다 — 다 끝난 나무 90여 개가 글자를 먹으면 앞으로 생길
    나무 번호가 처음부터 두 글자가 된다(1단계 「뿌리 글자 92개」 실측). 처음 켤 때 살아 있는 나무부터 A.
  · 아무것도 조용히 사라지지 않는다: 읽지 못한 파일 · 같은 번호 복사본 · 두 곳에 있는 파일은 창 아래 띠에
    쉬운 말로 알린다(snapshot_warnings). 번호 장부는 모양을 검사해 고쳐 쓰고, 저장마다 바로 전 사본(.bak)을 남긴다.
  · 나무 순서: 잊힌 이슈(잊혀져가는·잊혀진)가 든 나무가 맨 위, 그 안에서는 최근 손댄 순
    (확정 10 · DEC-20261130-221 ㉡). 나무의 「최근」 = 나무 안 이슈 마지막 활동일의 최댓값.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import re
import sys
import tempfile

SCHEMA_VERSION = 1

FINISHED = ("done", "cancelled")
OPEN = ("todo", "in_progress", "in_review", "blocked")
STATUS_WORDS = FINISHED + OPEN

ST_DONE, ST_RUN, ST_HOLD, ST_FADING, ST_GONE = "끝남", "진행", "보류", "잊혀져가는", "잊혀진"
FORGOTTEN = (ST_FADING, ST_GONE)
STATE_ORDER = (ST_DONE, ST_RUN, ST_HOLD, ST_FADING, ST_GONE)

RUN_MAX_DAYS = 7          # 진행 = 0~7일
FADING_MAX_DAYS = 14      # 잊혀져가는 = 8~14일 · 잊혀진 = 15일부터

DETACH_FIELDS = ("detached_from",)   # 떼어 낸 서브 표시 — 다른 담당이 칸 이름을 바꾸면 여기 한 줄
SIGNAL = "signal"

ID_RE = re.compile(r"(?:ISS|MISC)-[A-Za-z0-9._-]*[A-Za-z0-9]", re.I)   # 소문자로 적어도 읽고 앞머리만 대문자로 맞춘다
DEC_RE = re.compile(r"DEC-\d{8}-\d+")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
NULLISH = ("", "null", "~", "none", "없음", "-", "n/a", "na", "nil")   # 닫기 관문(issue_links)과 같은 목록

# 활동 줄 = 목록 줄에서 날짜가 ⓐ 줄머리에 있거나(글머리표 뒤 대괄호·굵게·(bg) 만 지나서)
#   `- [2026-09-04 08:2x]` · `- 2026-09-05 15:35` · `- (bg) 2026-08-27 23:06` · `- **[2026-09-02]`
# ⓑ 짧은 라벨 뒤 괄호 안에 있을 때 `- 사용자 확인·종결 (2026-08-26 · …):` · `- **발송 완료 (2026-08-21)**`.
# ★「라벨: 날짜」(`- 중단 기준: 2026-09-30 까지` · `- 마감: …`)는 활동이 아니다 — 마감일이 지나는 날 잊힘 시계가
#   0 으로 돌아갔다(verifier 2026-11-30 깨짐 3 · 실물 ISS-2026-08-19-openwiki-benchmark). 대괄호 줄머리가 아닌 꼴은
#   날짜 둘레에 마감 낱말(까지·마감·기한·기준·예정·목표)이 있어도 뺀다.
# 진행 로그 절만 읽지 않는 이유(실측 2026-11-30): 11/29 열린 이슈 66건 중 14건은 사용자·PM 의 마지막 줄이 결과 절에
#   `- [날짜] 사용자→: …` 꼴로 적혀 있고 9건은 진행 로그 절이 아예 없다 — 절로 자르면 그 14건이 1~35일 더 늙어 보인다.
#   이 규칙으로 바꿨을 때 바뀐 마지막 활동일은 234장·211장 모두 위 마감 줄 1건뿐이고, 옛 규칙이 놓치던 괄호 꼴 4건을
#   더 읽는다.
_ACT_HEAD = re.compile(r"^\s*[-*]\s+(?:\*\*|\[|\(bg\)\s*|\s)*(\d{4}-\d{2}-\d{2})")
_ACT_PAREN = re.compile(r"^\s*[-*]\s+[^\d\n:：]{0,12}?\((\d{4}-\d{2}-\d{2})")
_ACT_BRACKET = re.compile(r"^\s*[-*]\s+(?:\*\*)?\[\d{4}-\d{2}-\d{2}")
_DEADLINE_WORDS = re.compile(r"까지|마감|기한|기준|예정|목표|due|deadline|until", re.I)
_ISSUE_FILE = re.compile(r"^(?:ISS|MISC)-.+\.md$", re.I)   # 맥은 대소문자를 안 가린다 — 닫기 관문(issue_links)과 같게

LEDGER_REL = os.path.join("command-center", "state", "decisions_pending.json")
TEAM_LEDGER_REL = os.path.join(".pmcc", "state", "decisions_pending.json")
CODES_NAME = "issue_codes.json"


# ─── 머리말 ────────────────────────────────────────────────────
def _strip_quotes(s: str) -> str:
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"'):
        return s[1:-1]
    return s


def _strip_comment(raw: str) -> str:
    """` # 설명` 꼴 꼬리 주석을 뗀다(따옴표 안의 # 은 남긴다)."""
    out, q = [], None
    for i, ch in enumerate(raw):
        if q:
            if ch == q:
                q = None
        elif ch in ("'", '"'):
            q = ch
        elif ch == "#" and (i == 0 or raw[i - 1] in (" ", "\t")):
            break
        out.append(ch)
    return "".join(out).strip()


def _parse_value(raw: str):
    raw = _strip_comment(raw)
    if raw in ("", "null", "~", "None"):
        return None
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        return [_strip_quotes(x) for x in inner.split(",") if x.strip()] if inner else []
    return _strip_quotes(raw)


def parse_frontmatter(text: str):
    """(meta, body). 인라인 목록 `[a, b]` 과 블록 목록(`키:` 다음 줄들의 `  - 값`)을 둘 다 읽는다.
    ★닫기 관문(issue_links.parse_meta)·화면(lib/frontmatter.py)과 같게: 줄바꿈 CRLF · 맨 앞 BOM 을 걷고,
    앞에 공백이 있는 `  status: done` 도 칸으로 읽는다(갈리면 관문은 끝남인데 창은 열림으로 보인다 · 2026-11-30)."""
    text = (text or "").replace("\r\n", "\n").lstrip("\ufeff")
    if not text.startswith("---"):
        return {}, text
    lines = text.split("\n")
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return {}, text
    meta, last_key = {}, None
    for ln in lines[1:end]:
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        if ln[:1] in (" ", "\t") and ln.strip().startswith("- "):
            if last_key:
                val = _parse_value(ln.strip()[2:])
                cur = meta.get(last_key)
                if not isinstance(cur, list):
                    cur = []
                if val is not None:
                    cur.append(val)
                meta[last_key] = cur
            continue
        if ":" not in ln:
            continue
        k, _, v = ln.partition(":")
        k = k.strip()
        if not k:
            continue
        meta[k] = _parse_value(v)
        last_key = k
    return meta, "\n".join(lines[end + 1:])


def norm_status(raw) -> str:
    if raw is None or isinstance(raw, list):
        return "unknown"
    s = _strip_quotes(str(raw).strip()).strip().strip("`").strip().lower()
    m = re.match(r"[a-z_]+", s)
    token = m.group(0) if m else ""
    return token if token in STATUS_WORDS else "unknown"


def _norm_id(s: str) -> str:
    return re.sub(r"^(iss|misc)-", lambda m: m.group(1).upper() + "-", s, flags=re.I)


def first_id(raw):
    """칸 값 → 이슈 ID · None(빈 값) · 'TEXT:…'(ID 가 아닌 자유 글)."""
    if raw is None:
        return None
    if isinstance(raw, list):
        if not raw:
            return None
        raw = raw[0]
    s = _strip_quotes(str(raw).strip().strip("[]()").strip())
    if s.lower() in NULLISH:
        return None
    m = ID_RE.match(s)
    return _norm_id(m.group(0)) if m else "TEXT:" + s


def _id_list(raw) -> list:
    items = raw if isinstance(raw, list) else ([] if raw is None else [raw])
    out = []
    for x in items:
        v = first_id(x)
        if v:
            out.append(v)
    return out


def _date(v):
    if v is None:
        return None
    m = DATE_RE.search(str(v))
    if not m:
        return None
    try:
        dt.date.fromisoformat(m.group(0))
    except ValueError:
        return None
    return m.group(0)


def _has_value(raw) -> bool:
    if raw is None:
        return False
    if isinstance(raw, list):
        return any(_has_value(x) for x in raw)
    return str(raw).strip().lower() not in NULLISH


# ─── 마지막 활동일 ─────────────────────────────────────────────
def _activity_date(line: str):
    """목록 줄 하나 → 활동 날짜 또는 None(규칙은 _ACT_HEAD 위 주석)."""
    m = _ACT_HEAD.match(line) or _ACT_PAREN.match(line)
    if not m:
        return None
    if not _ACT_BRACKET.match(line):
        around = line[max(0, m.start(1) - 12):m.end(1) + 8]
        if _DEADLINE_WORDS.search(around):
            return None
    return _date(m.group(1))


def _log_date(body: str, today: str):
    best = None
    for raw in (body or "").split("\n"):
        d = _activity_date(raw)
        if d and d <= today and (best is None or d > best):
            best = d
    return best


def last_activity(meta: dict, body: str, today: str, file_date: str = None):
    """(날짜, 근거). 진행 줄 · 머리말 updated · created 중 오늘 이전의 가장 늦은 날.
    셋 다 없으면 파일을 마지막으로 고친 날(file_date) — 날짜 없는 파일이 날마다 「진행 0일」로 숨던 것
    (verifier 2026-11-30). 그것도 없을 때만 오늘."""
    cands = []
    for basis, d in (("진행 줄", _log_date(body, today)), ("머리말 updated", _date(meta.get("updated"))),
                     ("만든 날", _date(meta.get("created")))):
        if d and d <= today:
            cands.append((d, basis))
    if not cands:
        if file_date and file_date <= today:
            return file_date, "파일 고친 날"
        return today, "날짜 없음"
    best = max(c[0] for c in cands)
    for d, basis in cands:          # 같은 날이면 앞(진행 줄)이 근거
        if d == best:
            return d, basis
    return best, "날짜 없음"        # pragma: no cover


# ─── 자료 읽기 ─────────────────────────────────────────────────
def ledger_path_for(root: str) -> str:
    """PMCC 는 command-center/state/, 팀 공유본(.pmcc/config.json 이 있으면)은 .pmcc/state/."""
    if os.path.exists(os.path.join(root, ".pmcc", "config.json")):
        return os.path.join(root, TEAM_LEDGER_REL)
    return os.path.join(root, LEDGER_REL)


def default_codes_path(root: str) -> str:
    return os.path.join(os.path.dirname(ledger_path_for(root)), CODES_NAME)


def issue_paths(root: str) -> list:
    pats = [os.path.join(root, "issues", "*.md"), os.path.join(root, "issues", "archive", "*", "*.md")]
    out = []
    for pat in pats:
        for p in glob.glob(pat):
            if _ISSUE_FILE.match(os.path.basename(p)):
                out.append(p)
    return sorted(out)


def load_ledger(path: str):
    """(장부, 경고 또는 None). 없으면 빈 장부, 깨졌으면 빈 장부 + 경고."""
    if not os.path.exists(path):
        return {"items": [], "resolved": []}, None
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("dict 아님")
        return data, None
    except (OSError, ValueError):
        return {"items": [], "resolved": []}, "결정 장부를 읽지 못해 보류 판정에서 뺐습니다."


def signal_waits(ledger: dict) -> dict:
    """결정 장부의 「사용자 신호 기다림」 → {이슈 ID: [항목…]}.

    ★지금은 빈 자리다. 그 상태 칸은 다른 담당(ISS-2026-11-27-issue-sticky-tracker 본 구현 B ·
    DEC-20261127-219 ①)이 지금 만드는 중이라 칸 이름·값이 정해지지 않았다. 정해지면 이 함수만 채운다 —
    classify 는 이미 이 함수의 결과를 「보류」 근거(src=signal_wait)로 읽는다(시험이 배선을 확인한다).
    """
    return {}


def _names(items, limit=3) -> str:
    """앞 몇 개 이름 + 「외 N개」 — 숨긴 개수를 늘 밝힌다(저장소 규칙: 조용히 자르지 않는다 · test_number_desk).
    목록 자르기 표기(`[:N]`)를 안 쓰는 것은 이 파일이 팀 공유본에 혼자 들어가 PMCC 시험의 예외 등록에 기대지
    않으려는 것이다 — 밝히는 것은 같다(시험 test_names_always_tell_the_hidden_count)."""
    items = list(items)
    shown = [x for i, x in enumerate(items) if i < limit]
    rest = len(items) - len(shown)
    return ", ".join(shown) + (" 외 %d개" % rest if rest > 0 else "")


def snapshot(paths: list, ledger: dict, today: str) -> dict:
    """이슈 파일들 → {issues, dups, unreadable, renamed}.

    ★아무것도 조용히 사라지지 않게 한다(verifier 2026-11-30 깨짐 1·4):
      · 읽지 못한 파일은 `unreadable` 에 남긴다 → 창 아래 띠에 알린다
      · 머리말 id 가 이미 쓰인 번호인데 파일 이름이 다른 번호면(다른 이슈를 복사해 만들고 id 를 안 고친 꼴)
        그 파일은 파일 이름 번호로 따로 보인다 → `renamed`. 파일 이름과 id 가 맞는 쪽이 먼저 번호를 갖는다
      · 같은 번호·같은 파일 이름이 두 곳(진행 중 폴더·보관함)에 있으면 진행 중 폴더 쪽을 보이고 `dups` 에 남긴다
    """
    issues, dups, unreadable, renamed = {}, [], [], []
    order = sorted(paths, key=lambda p: ("%sarchive%s" % (os.sep, os.sep) in p, p))
    recs = []
    for k, p in enumerate(order):
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            mtime = os.stat(p).st_mtime
        except OSError:
            unreadable.append(os.path.basename(p))
            continue
        meta, body = parse_frontmatter(text)
        fid = _norm_id(os.path.splitext(os.path.basename(p))[0])
        mid = first_id(meta.get("id"))
        claim = mid if mid and not mid.startswith("TEXT:") else fid
        recs.append((claim != fid, k, p, meta, body, fid, claim, mtime))
    for _, _, p, meta, body, fid, claim, mtime in sorted(recs, key=lambda r: (r[0], r[1])):
        iid = claim
        status = norm_status(meta.get("status"))
        if iid in issues and fid != iid and fid not in issues:
            renamed.append((fid, claim))
            iid = fid
        elif iid in issues:
            dups.append(iid)
            if not (issues[iid]["status"] == "unknown" and status != "unknown"):
                continue                     # 활성 폴더 사본이 정본(읽을 수 없는 조각이면 성한 사본)
        file_date = dt.date.fromtimestamp(mtime).isoformat()
        last, basis = last_activity(meta, body, today, file_date)
        title = meta.get("title").strip() if isinstance(meta.get("title"), str) else None
        if not title:                        # 머리말에 title 이 없으면 본문 첫 「# 」 큰 제목(실물 10건이 이 꼴)
            hm = re.search(r"^# +(.+?)\s*$", body, re.M)
            title = hm.group(1) if hm else None
        issues[iid] = {
            "id": iid, "title": title or iid, "status": status,
            "archived": ("%sarchive%s" % (os.sep, os.sep)) in p,
            "created": _date(meta.get("created")) or last,
            "last": last, "last_basis": basis,
            "parent": first_id(meta.get("parent")),
            "discovered_in": first_id(meta.get("discovered_in")),
            "detached": any(_has_value(meta.get(f)) for f in DETACH_FIELDS),
            "blocked_by": _id_list(meta.get("blocked_by")),
            "ask_after": meta.get("ask_after"),
            "dec_mentions": sorted(set(DEC_RE.findall(body))),
        }
    return {"today": today, "issues": issues, "ledger": ledger, "dups": sorted(set(dups)),
            "unreadable": unreadable, "renamed": renamed}


def snapshot_warnings(snap: dict) -> list:
    """창 아래 띠에 올릴 쉬운 말 경고 [(긴 문장, 띠에 들어갈 짧은 말)] — 가장 먼저 볼 것부터.
    340 폭 창의 아래 띠에는 열 몇 글자만 들어가 긴 문장이 「…」로 잘렸다(2026-11-30 캡처) — 띠에는 짧은 말,
    마우스를 올리면 긴 문장."""
    out = []
    if snap["unreadable"]:
        n = len(snap["unreadable"])
        out.append(("읽지 못한 이슈 파일이 %d개 있어 창에 안 보입니다: %s" % (n, _names(snap["unreadable"])),
                    "읽지 못한 이슈 파일 %d개" % n))
    if snap["renamed"]:
        out.append(("같은 번호(id)가 적힌 이슈 파일이 있어 파일 이름으로 나눠 보여 드립니다: %s"
                    % _names("%s(적힌 번호 %s)" % (f, c) for f, c in snap["renamed"]),
                    "번호가 겹친 파일 %d개" % len(snap["renamed"])))
    if snap["dups"]:
        out.append(("같은 이슈 파일이 두 곳에 있어 진행 중 폴더 쪽만 보여 드립니다(%d건): %s"
                    % (len(snap["dups"]), _names(snap["dups"])), "두 곳에 있는 이슈 %d건" % len(snap["dups"])))
    return out


_SHORT = (("결정 장부를 읽지 못해", "결정 장부를 못 읽음"), ("바로 전 사본으로 되살렸습니다", "번호 장부를 사본으로 되살림"),
          ("번호를 새로 붙였습니다", "번호 장부를 새로 만듦"), ("고쳐 썼습니다", "번호 장부를 고쳐 씀"))


def _short_of(text: str) -> str:
    for key, short in _SHORT:
        if key in text:
            return short
    return text


def _finished(item) -> bool:
    return item["status"] in FINISHED


# ─── 계보 ──────────────────────────────────────────────────────
def build_forest(issues: dict) -> dict:
    known = set(issues)
    links, stats = {}, {"broken_links": 0}
    for iid in sorted(issues):
        item = issues[iid]
        fields = [("parent", "plan")]
        if not item["detached"]:
            fields.append(("discovered_in", "found"))
        chosen = None
        for fld, kind in fields:
            tgt = item[fld]
            if not tgt or tgt.startswith("TEXT:") or tgt == iid:
                continue
            if tgt not in known:
                stats["broken_links"] += 1
                continue
            chosen = {"to": tgt, "kind": kind}
            break
        links[iid] = chosen

    def kids_and_roots():
        ch = {}
        for n, ln in links.items():
            if ln:
                ch.setdefault(ln["to"], []).append(n)
        for k in ch:
            ch[k].sort(key=lambda n: (issues[n]["created"], n))
        return ch, sorted(n for n in known if not links[n])

    children, roots = kids_and_roots()
    cycles = []
    while True:                                   # 고리는 가장 앞 ID 의 선을 끊어 뿌리로 올린다
        reach, stack = set(), list(roots)
        while stack:
            cur = stack.pop()
            if cur in reach:
                continue
            reach.add(cur)
            stack.extend(children.get(cur, []))
        unreach = sorted(known - reach)
        if not unreach:
            break
        links[unreach[0]] = None
        cycles.append(unreach[0])
        children, roots = kids_and_roots()
    root_of, depth_of = {}, {}
    for r in roots:
        stack = [(r, 0)]
        while stack:
            n, d = stack.pop()
            root_of[n], depth_of[n] = r, d
            for c in children.get(n, []):
                stack.append((c, d + 1))
    return {"links": links, "children": children, "roots": roots, "root_of": root_of,
            "depth_of": depth_of, "cycles": cycles, "stats": stats}


def subtree(forest: dict, root: str) -> list:
    out, stack = [], [root]
    while stack:
        n = stack.pop()
        out.append(n)
        stack.extend(reversed(forest["children"].get(n, [])))
    return out


# ─── 상태 판정 ─────────────────────────────────────────────────
def _days(a: str, b: str) -> int:
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days


def _ask_terms(raw) -> list:
    items = raw if isinstance(raw, list) else ([] if raw is None else [raw])
    out = []
    for x in items:
        s = _strip_comment(str(x)).strip()
        if not s or s.lower() in NULLISH:
            continue
        if s.split()[0].lower() == SIGNAL:
            out.append(SIGNAL)
            continue
        m = ID_RE.match(s)
        if m:
            out.append(_norm_id(m.group(0)))
            continue
        m = DEC_RE.match(s)
        if m:
            out.append(m.group(0))
            continue
        m = DATE_RE.match(s)
        # 없는 날짜(2026-13-45)는 깨진 조건이다 — 글자 비교로는 늘 「아직」이라 영원히 보류였다(verifier 2026-11-30)
        out.append(m.group(0) if m and _date(m.group(0)) else "TEXT:" + s)
    return out


STALLED = ("blocked", "in_review")


def classify(snap: dict, forest: dict) -> dict:
    """상태 판정. 보류 = 기다리는 것이 적혀 있고 아직 안 채워짐(확정 4).

    ★상태 낱말(blocked·in_review)만으로는 보류가 아니다(verifier 2026-11-30 깨짐 2 · PM 크리티컬 판정).
      11/29 실물 보류 12건 중 8건이 상태만 근거로 33~93일 조용히 숨어 있었다. 「조용히 둬도 되는」 보류는
      다른 곳이 그 일을 지키고 있을 때뿐이다 — 날짜 조건은 그날 깨우고, 열린 선행 이슈는 자기 줄에서 늙고,
      장부 항목은 사용자 차례 숫자에 잡힌다. 상태 낱말은 아무도 안 지킨다. 그래서 상태만 있으면 마지막 활동일부터
      날을 세어 잊힘 규칙을 탄다(상태가 바뀐 그 저장이 곧 마지막 활동이라 「그 상태가 된 날부터」와 같다).
      멈춤 상태였다는 것은 rec["stalled"] 로 남겨 말풍선에 보인다.
    ★멈춤 상태(blocked·in_review)일 때 기다리는 것을 찾는 곳:
      ① 결정 장부의 그 이슈 대기 항목 — 확인 요청(confirm)도 친다(멈춤 상태라고 스스로 밝혔고, 장부에 있으면
         사용자 차례에 잡혀 있다). 멈춤 상태가 아닌 이슈의 확인 요청은 여전히 안 친다(PM 판단 11/29 · 비멈춤형)
      ② 본문에 적힌 결정 번호(DEC-…) — 장부에 대기 중이면 기다림, 풀렸으면 풀린 날이 「조건 채워진 날」
      자유 글(「사용자 선택 대기」 등)은 읽지 않는다 — 떼어 내기 판독과 같은 이유로 잘못 걸린다.
    ★서로 기다리는 이슈(A 가 B 를, B 가 A 를 · 세 개 이상 고리 포함)는 영원히 보류가 되므로 깨진 조건으로 본다.
    """
    today = snap["today"]
    issues, ledger = snap["issues"], snap["ledger"]
    pend, res = {}, {}
    for q in ledger.get("items") or []:
        if isinstance(q, dict) and isinstance(q.get("issue"), str):
            pend.setdefault(q["issue"], []).append(q)
    for q in ledger.get("resolved") or []:
        if isinstance(q, dict) and isinstance(q.get("issue"), str):
            res.setdefault(q["issue"], []).append(q)
    dec_pending = {q.get("id") for q in ledger.get("items") or [] if isinstance(q, dict)}
    dec_resolved = {q.get("id"): _date(q.get("resolved_at")) for q in ledger.get("resolved") or []
                    if isinstance(q, dict)}
    waits = signal_waits(ledger) or {}

    def issue_terms(item):
        ts = [t for t in item["blocked_by"] if not t.startswith("TEXT:")]
        ts += [t for t in _ask_terms(item["ask_after"]) if t.startswith(("ISS-", "MISC-"))]
        return ts

    deps = {}                                      # 열린 이슈 → 그 이슈가 기다리는 열린 이슈들
    for iid, item in issues.items():
        if not _finished(item):
            deps[iid] = [t for t in issue_terms(item) if t != iid and t in issues and not _finished(issues[t])]

    def waits_back(src, dst):                      # src 에서 기다림을 따라가면 dst 로 돌아오나
        seen, stack = set(), [src]
        while stack:
            n = stack.pop()
            if n == dst:
                return True
            if n in seen:
                continue
            seen.add(n)
            stack.extend(deps.get(n, []))
        return False

    out = {}
    for iid, item in issues.items():
        rec = {"last": item["last"], "since": item["last"], "since_basis": "마지막 활동",
               "hold_reasons": [], "broken_conditions": []}
        if _finished(item):
            rec.update(state=ST_DONE, days=max(0, _days(item["last"], today)))
            out[iid] = rec
            continue
        stalled = item["status"] if item["status"] in STALLED else None
        if stalled:
            rec["stalled"] = stalled
        holds, met = rec["hold_reasons"], []

        def issue_term(t, src):
            if t == iid or t not in issues:
                rec["broken_conditions"].append(t)
            elif _finished(issues[t]):
                met.append(issues[t]["last"])
            elif waits_back(t, iid):
                rec["broken_conditions"].append("LOOP:" + t)
            else:
                holds.append({"src": src, "what": t})

        for t in item["blocked_by"]:
            if t.startswith("TEXT:"):
                rec["broken_conditions"].append(t)
            else:
                issue_term(t, "blocked_by")
        for t in _ask_terms(item["ask_after"]):
            if t == SIGNAL:
                holds.append({"src": "signal", "what": SIGNAL})
            elif t.startswith("TEXT:"):
                rec["broken_conditions"].append(t)
            elif t.startswith(("ISS-", "MISC-")):
                issue_term(t, "ask_after")
            elif t.startswith("DEC-"):
                if t in dec_pending:
                    holds.append({"src": "ask_after", "what": t})
                elif t in dec_resolved and dec_resolved[t]:
                    met.append(dec_resolved[t])
                else:
                    rec["broken_conditions"].append(t)
            elif t > today:
                holds.append({"src": "ask_after", "what": t})
            else:
                met.append(t)
        for q in pend.get(iid, []):
            if q.get("kind") == "confirm" and not stalled:
                continue
            holds.append({"src": "ledger", "what": q.get("id")})
        for q in res.get(iid, []):
            d = _date(q.get("resolved_at"))
            if d:
                met.append(d)
        if stalled:
            for t in item.get("dec_mentions") or []:
                if t in dec_pending:
                    if not any(h["what"] == t for h in holds):
                        holds.append({"src": "log_dec", "what": t})
                elif dec_resolved.get(t):
                    met.append(dec_resolved[t])
        for w in waits.get(iid, []):
            holds.append({"src": "signal_wait", "what": (w or {}).get("id") if isinstance(w, dict) else w})
        met = [d for d in met if d and d <= today]
        if met and max(met) > rec["since"]:
            rec["since"], rec["since_basis"] = max(met), "조건 채워진 날"
        days = max(0, _days(rec["since"], today))
        rec["days"] = days
        if days <= RUN_MAX_DAYS:
            rec["state"] = ST_RUN
        elif holds:
            rec["state"] = ST_HOLD
        elif days <= FADING_MAX_DAYS:
            rec["state"] = ST_FADING
        else:
            rec["state"] = ST_GONE
        out[iid] = rec
    return out


# ─── 짧은 자리 번호 ────────────────────────────────────────────
def letters(i: int) -> str:
    """0→A · 25→Z · 26→AA (빈칸 없는 26진법)."""
    s, i = "", i + 1
    while i > 0:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _code_key(code):
    if not code:
        return (1, ())
    return (0, tuple((0, int(x), "") if x.isdigit() else (1, 0, x) for x in code.split("-")))


def assign_codes(snap: dict, forest: dict, ledger: dict) -> dict:
    """처음 본 순간 붙이고 다시는 안 바꾼다. 살아 있는(안 끝난 이슈가 든) 나무만 새 번호를 받는다."""
    issues = snap["issues"]
    ledger.setdefault("next_root", 0)
    ledger.setdefault("codes", {})
    ledger.setdefault("child_next", {})
    codes = ledger["codes"]
    live = [r for r in forest["roots"] if any(not _finished(issues[n]) for n in subtree(forest, r))]
    for r in sorted(live, key=lambda n: (issues[n]["created"], n)):
        for n in subtree(forest, r):
            if n in codes:
                continue
            link = forest["links"].get(n)
            if link is None or link["to"] not in codes:
                codes[n] = letters(ledger["next_root"])
                ledger["next_root"] += 1
            else:
                pc = codes[link["to"]]
                k = ledger["child_next"].get(pc, 0) + 1
                ledger["child_next"][pc] = k
                codes[n] = "%s-%d" % (pc, k)
    return {n: codes.get(n) for n in issues}


def _stale_codes(codes: dict, forest: dict) -> set:
    """번호 앞부분이 지금 부모 번호와 안 맞는 마디(부모를 옮긴 뒤 · 떼어 낸 뒤)."""
    bad = set()
    for n, code in codes.items():
        if not code:
            continue
        link = forest["links"].get(n)
        if link is None:
            if "-" in code:
                bad.add(n)
        elif codes.get(link["to"]) is None or code.rsplit("-", 1)[0] != codes.get(link["to"]):
            bad.add(n)
    return bad


_CODE_RE = re.compile(r"^[A-Z]+(?:-[1-9]\d*)*$")


def _root_index(code: str) -> int:
    """'A'→0 · 'Z'→25 · 'AA'→26 (letters 의 거꾸로)."""
    n = 0
    for ch in code.split("-")[0]:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def _is_count(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def repair_code_ledger(data: dict):
    """(고친 장부, 고친 곳 목록). 모양이 틀린 값은 버리고, 남은 번호에서 다음 번호를 다시 센다.

    verifier 2026-11-30 깨짐 5: `child_next: []` · `next_root: "x"` · 번호 값이 숫자 → 죽고 그동안 새 이슈가 안 보였다.
    `next_root` 가 되감기면 경고 없이 같은 글자가 두 번 붙었다. 남은 번호는 지킨다(확정 6 「한 번 붙으면 안 바뀜」).
    """
    problems = []
    codes_in = data.get("codes", {})
    if not isinstance(codes_in, dict):
        problems.append("codes")
        codes_in = {}
    codes, used = {}, set()
    for k in sorted(codes_in, key=str):
        v = codes_in[k]
        if isinstance(k, str) and isinstance(v, str) and _CODE_RE.match(v) and v not in used:
            codes[k] = v
            used.add(v)
        else:
            problems.append("codes:%s" % k)
    nr = data.get("next_root", 0)
    if not _is_count(nr):
        problems.append("next_root")
        nr = 0
    floor = max([_root_index(v) + 1 for v in codes.values()] or [0])
    if nr < floor:
        problems.append("next_root<%d" % floor)
        nr = floor
    cn_in = data.get("child_next", {})
    if not isinstance(cn_in, dict):
        problems.append("child_next")
        cn_in = {}
    child_next = {}
    for k, v in cn_in.items():
        if isinstance(k, str) and _is_count(v):
            child_next[k] = v
        else:
            problems.append("child_next:%s" % k)
    for v in codes.values():
        if "-" in v:
            pc, idx = v.rsplit("-", 1)
            if child_next.get(pc, 0) < int(idx):
                problems.append("child_next<%s" % v)
                child_next[pc] = int(idx)
    out = dict(data)
    out.update(codes=codes, next_root=nr, child_next=child_next)
    return out, problems


def _keep_aside(path: str, move: bool) -> str:
    """깨진·고친 장부의 옛 모습을 옆에 남긴다. 같은 초에 두 번이어도 덮지 않게 마이크로초까지 붙인다."""
    stamp = dt.datetime.now().strftime("%Y%m%d%H%M%S-%f")
    kept = "%s.broken-%s" % (path, stamp)
    k = 1
    while os.path.exists(kept):
        k += 1
        kept = "%s.broken-%s-%d" % (path, stamp, k)
    try:
        if move:
            os.replace(path, kept)
        else:
            with open(path, "rb") as src, open(kept, "wb") as dst:
                dst.write(src.read())
    except OSError:
        return ""
    return os.path.basename(kept)


def _read_json_dict(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def load_code_ledger(path: str):
    """(장부, 경고 또는 None, 다시 써야 하나).

    · 없으면 빈 장부
    · JSON 이 깨졌으면 옛 파일을 옆에 옮겨 두고, 바로 전 사본(issue_codes.json.bak — 저장할 때마다 남김)이 성하면
      그것으로 되살린다. 사본도 없으면 새로 시작한다(그때만 번호가 바뀐다)
    · JSON 은 맞는데 모양이 틀리면 고쳐 쓴다(옛 모습은 옆에 복사) — 남은 번호는 그대로
    경고는 창 아래 띠에 그대로 나가므로 쉬운 말로만 쓴다(개발 용어·오류 이름 금지).
    """
    if not os.path.exists(path):
        return {}, None, False
    data = _read_json_dict(path)
    if data is None:
        kept = _keep_aside(path, move=True)
        bak = _read_json_dict(path + ".bak")
        where = (" 옛 파일은 %s 로 남겨 두었습니다." % kept) if kept else ""
        if bak is not None:
            fixed, _ = repair_code_ledger(bak)
            return fixed, "번호 장부가 깨져 있어 바로 전 사본으로 되살렸습니다." + where, True
        return {}, "번호 장부가 깨져 있어 번호를 새로 붙였습니다." + where, True
    fixed, problems = repair_code_ledger(data)
    if problems:
        kept = _keep_aside(path, move=False)
        where = (" 고치기 전 파일은 %s 로 남겨 두었습니다." % kept) if kept else ""
        return fixed, "번호 장부 일부가 이상해 고쳐 썼습니다(붙어 있던 번호는 그대로)." + where, True
    return fixed, None, False


def save_code_ledger(path: str, ledger: dict) -> None:
    """원자적으로 쓴다. 쓰기 전 지금 파일을 .bak 으로 남긴다 — 장부가 깨져도 번호를 되살릴 수 있게."""
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".issue_codes.", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(ledger, fh, ensure_ascii=False, indent=1, sort_keys=True)
            fh.write("\n")
        if _read_json_dict(path) is not None:
            os.replace(path, path + ".bak")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


# ─── 지문 ──────────────────────────────────────────────────────
def input_signature(root: str, today: str = None, ledger_path: str = None) -> str:
    """입력이 바뀌었나 — 이슈 파일들(경로·크기·고친 시각) · 결정 장부 · 오늘 날짜 · 판 번호."""
    today = today or dt.date.today().isoformat()
    h = hashlib.sha1()
    h.update(("v%d|%s|" % (SCHEMA_VERSION, today)).encode())
    for p in issue_paths(root) + [ledger_path or ledger_path_for(root)]:
        try:
            st = os.stat(p)
            h.update(("%s|%d|%d\n" % (os.path.relpath(p, root), st.st_size, st.st_mtime_ns)).encode("utf-8"))
        except OSError:
            h.update(("%s|-\n" % os.path.relpath(p, root)).encode("utf-8"))
    return h.hexdigest()[:16]


# ─── 창이 받는 자료 ────────────────────────────────────────────
def _counts(states: dict, ids) -> dict:
    c = {}
    for n in ids:
        s = states[n]["state"]
        c[s] = c.get(s, 0) + 1
    return {k: c[k] for k in STATE_ORDER if k in c}


def build_payload(root: str, today: str = None, codes_path: str = None, write_codes: bool = True,
                  ledger_path: str = None) -> dict:
    today = today or dt.date.today().isoformat()
    ledger_path = ledger_path or ledger_path_for(root)
    codes_path = codes_path or default_codes_path(root)
    warnings, shorts = [], []
    sig = input_signature(root, today, ledger_path)
    ledger, ledger_warning = load_ledger(ledger_path)
    snap = snapshot(issue_paths(root), ledger, today)
    for full, short in snapshot_warnings(snap):
        warnings.append(full)
        shorts.append(short)
    if ledger_warning:
        warnings.append(ledger_warning)
        shorts.append(_short_of(ledger_warning))
    issues = snap["issues"]
    forest = build_forest(issues)
    states = classify(snap, forest)
    if write_codes:
        code_ledger, w, dirty = load_code_ledger(codes_path)
    else:
        code_ledger, w, dirty = load_code_ledger_readonly(codes_path), None, False
    if w:
        warnings.append(w)
        shorts.append(_short_of(w))
    before = json.dumps(code_ledger, sort_keys=True)
    codes = assign_codes(snap, forest, code_ledger)
    if write_codes and (dirty or json.dumps(code_ledger, sort_keys=True) != before):
        save_code_ledger(codes_path, code_ledger)
    stale = _stale_codes(codes, forest)

    def ordered(root_id):
        out, stack = [], [root_id]
        while stack:
            n = stack.pop()
            out.append(n)
            kids = forest["children"].get(n, [])
            kids = sorted(kids, key=lambda c: (_code_key(codes.get(c)), issues[c]["created"], c))
            stack.extend(reversed(kids))
        return out

    def node(n):
        item, st, link = issues[n], states[n], forest["links"].get(n)
        rec = {"id": n, "code": codes.get(n), "depth": forest["depth_of"][n],
               "parent": link["to"] if link else None, "link_kind": link["kind"] if link else None,
               "title": item["title"], "status": item["status"], "state": st["state"], "days": st["days"],
               "last_activity": st["last"], "last_basis": item["last_basis"], "since": st["since"],
               "since_basis": st["since_basis"]}
        if n in stale:
            rec["code_stale"] = True
        if item["detached"]:
            rec["detached"] = True
        if st.get("stalled"):
            rec["stalled"] = st["stalled"]
        bad = [v for v in (item["parent"], item["discovered_in"]) if v and v != n and v not in issues]
        if bad:
            rec["broken_link"] = sorted(set(bad), key=bad.index)
        if st["hold_reasons"]:
            rec["hold_reasons"] = st["hold_reasons"]
        if st["broken_conditions"]:
            rec["broken_conditions"] = st["broken_conditions"]
        return rec

    trees, finished = [], []
    for r in forest["roots"]:
        nodes = ordered(r)
        if all(_finished(issues[n]) for n in nodes):
            finished.append({"root": r, "code": codes.get(r), "title": issues[r]["title"], "size": len(nodes),
                             "last_activity": max(states[n]["last"] for n in nodes)})
            continue
        forg = [n for n in nodes if states[n]["state"] in FORGOTTEN]
        trees.append({"root": r, "code": codes.get(r), "recency": max(states[n]["last"] for n in nodes),
                      "has_forgotten": bool(forg), "forgotten": len(forg), "size": len(nodes),
                      "open": sum(1 for n in nodes if not _finished(issues[n])),
                      "counts": _counts(states, nodes), "nodes": [node(n) for n in nodes]})
    trees.sort(key=lambda t: (t["recency"], t["root"]), reverse=True)          # 최근 손댄 순
    trees.sort(key=lambda t: not t["has_forgotten"])                            # 잊힌 나무 먼저(안정 정렬)
    finished.sort(key=lambda f: (f["last_activity"], f["root"]), reverse=True)
    open_ids = [n for n in issues if not _finished(issues[n])]
    return {
        "meta": {
            "schema": SCHEMA_VERSION, "as_of": today, "sig": sig,
            "generator": "command-center/lib/issue_tree.py",
            "thresholds": {ST_RUN: "0~%d일" % RUN_MAX_DAYS,
                           ST_FADING: "%d~%d일" % (RUN_MAX_DAYS + 1, FADING_MAX_DAYS),
                           ST_GONE: "%d일부터" % (FADING_MAX_DAYS + 1)},
            "counts": {"issues": len(issues), "open": len(open_ids),
                       "forgotten": sum(1 for n in open_ids if states[n]["state"] in FORGOTTEN),
                       "states": _counts(states, list(issues)), "trees": len(trees),
                       "finished_trees": len(finished), "broken_links": forest["stats"]["broken_links"],
                       "cycles_broken": forest["cycles"], "duplicate_ids": snap["dups"],
                       "status_unknown": sorted(n for n in issues if issues[n]["status"] == "unknown")},
            "warnings": warnings,
            "warnings_short": shorts,
        },
        "trees": trees,
        "finished_trees": finished,
    }


def load_code_ledger_readonly(path: str) -> dict:
    """읽기만(시험·점검용). 깨졌으면 빈 장부 · 모양이 틀리면 고친 사본 — 파일은 건드리지 않는다."""
    data = _read_json_dict(path)
    return repair_code_ledger(data)[0] if data is not None else {}


# ─── 명령줄 ────────────────────────────────────────────────────
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="이슈 파일 → 이슈 추적기 창 자료(JSON)")
    ap.add_argument("--root", required=True, help="PMCC 뿌리(issues/ 가 있는 폴더)")
    ap.add_argument("--today", help="기준일 YYYY-MM-DD (기본 오늘)")
    ap.add_argument("--codes", help="번호 장부 경로(기본 <상태 폴더>/issue_codes.json)")
    ap.add_argument("--no-write-codes", action="store_true", help="번호 장부를 쓰지 않는다(점검용)")
    ap.add_argument("--if-changed", metavar="SIG", help="지문이 같으면 짧은 답만 낸다")
    ap.add_argument("--out", help="표준 출력 대신 이 파일에 통째로 쓴다(창이 쓴다 · 관이 막히지 않게)")
    a = ap.parse_args(argv)
    root = os.path.abspath(a.root)
    if not os.path.isdir(os.path.join(root, "issues")):
        sys.stderr.write("issues 폴더가 없습니다: %s\n" % root)
        return 2
    today = a.today or dt.date.today().isoformat()
    if a.if_changed:
        sig = input_signature(root, today)
        if sig == a.if_changed:
            _emit(json.dumps({"same": True, "sig": sig}), a.out)
            return 0
    data = build_payload(root, today=today, codes_path=a.codes, write_codes=not a.no_write_codes)
    _emit(json.dumps(data, ensure_ascii=False, sort_keys=True), a.out)
    return 0


def _emit(text: str, out_path) -> None:
    if not out_path:
        sys.stdout.write(text + "\n")
        return
    folder = os.path.dirname(os.path.abspath(out_path))
    fd, tmp = tempfile.mkstemp(prefix=".issue_tree.", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        os.replace(tmp, out_path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


if __name__ == "__main__":
    sys.exit(main())
