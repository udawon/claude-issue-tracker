"""feed — 이슈 창이 10초마다 부르는 입구(issue_tree.py 자리를 그대로 대신한다 · 명령줄 약속 같음).

  python3 -I -B feed.py [--data <플러그인 자료 폴더>] [--state <창 상태 폴더>] [--root <폴더>]
                        [--codes <무시 · 창 호환>] [--out <파일>] [--if-changed <지문>] [--today YYYY-MM-DD]
  python3 -I -B feed.py --set-pin <폴더 열쇠>|auto --state <창 상태 폴더>     # 창의 탭 고정·풀기(창이 직접 부른다)
  python3 -I -B feed.py --close-tab <폴더 열쇠> --state <창 상태 폴더> [--data …] [--today …] [--force]   # 창의 탭 끄기

무엇을 보일지 고르는 차례:
  ① 창에서 탭으로 고정한 폴더(<창 상태 폴더>/issue_window_pin.json)
  ② 사람이 마지막으로 말을 건 폴더(<자료 폴더>/follow.json · 플러그인 입력 훅이 남김)
  ③ --root(신호가 아직 없을 때 · 지금 PMCC 창이 주는 값)
폴더 → 연결 기억(connections.json) → 연결 대상 읽기 → 한 규칙 판정 → 나무 자료.
탭 끄기(2026-12-03 원님 「탭은 가리기 말고 끄기로」 · ISS-2026-12-03-tracker-tab-hide):
  끈 표시 = <창 상태 폴더>/issue_window_closed.json {"closed": {열쇠: 끈 시각}} — 창만 쓴다(입력 훅이 쓰는 follow.json 은 안 건드림 ·
  쓰는 쪽이 하나). follow.json 의 그 폴더 시각(at)이 끈 시각보다 늦으면(그 폴더에서 사람이 다시 말을 검) 다시 보인다.
  끈 탭은 탭 목록·자동 따라가기에서 빠진다(자동은 다음으로 최근에 말을 건 안 끈 폴더 · 다 껐으면 ③). 고정한 탭을 끄면 고정을 푼다.
  --close-tab 은 그 탭의 열린 이슈 수를 세어 0 이면 끄고, 남았으면 끄지 않고 수만 돌려준다(창이 한 줄로 묻고 --force 로 다시 부름 ·
  수를 모르면 open=null 로 묻는다 — 세다 터짐 · 연결 대상 읽기가 경고를 냄(GitHub 실패·시간 초과 · 깨진 기록 · 없는/못 읽는
  폴더·파일) · 어느 폴더인지 모름. 반증 2026-12-03 T3: 읽기 실패가 빈 목록으로 와서 0 으로 세고 묻지 않고 껐다).
  이슈 기록·연결 기억은 지우지 않는다. 답은 표준 출력 한 줄 {"closed", "open"[, "unpinned"]}.
  끈 시각 == 그 폴더에서 마지막으로 말을 건 시각이면 꺼진 채다(돌아오려면 끈 뒤에 말을 건다 · is_closed 의 `>` · 시험이 지킴).
연결 기억이 없는 폴더: 경로를 알면(③) 주인 표시(PM·Mindshare)만 찾아보고, 아니면 플러그인 기록(그 폴더 이름).
meta 에 덧붙는 칸: source{kind,label,folder_name,key,pinned,following} · tabs[{key,name,current,pinned}] ·
  schedules{rows,alerts,counts} — 「예약」 칸(lib/schedules · 보이는 폴더와 상관없이 모든 예약 · 지금 폴더 것이 앞). 예약 칸 계산 결과
  (살아 있나·다음 시각 글)가 바뀌면 지문도 바뀐다. 칸 안에 "sig" 열쇠를 두지 않는다 — 창이 JSON 의 첫 "sig" 를 지문으로 읽는다.
  예약 칸이 깨지면 schedules 만 null(이슈 나무는 그대로).
  glow{rows{마디 번호: a|b|w}, tabs{폴더 열쇠: {a, b, w 수}}, waits 답 기다림 이슈 수(메뉴 막대 「이슈 ●N」 · lib/glow.attach)} — 「지금 일하는 중」 표시(lib/glow · 2026-12-10 ISS-2026-12-03-tracker-active-glow ·
  a 작업 중 · b 뒤에서 작업 중 · w 답 기다림). 훅이 적은 기록 + PMCC 연결 폴더의 결정 장부 + Mindshare 장부의 열린 결정 · 도는 일꾼(2026-12-15 ·
  그 탭에서만)으로 셈하고, 셈 결과가 바뀌면 지문도 바뀐다
  (claude 프로그램이 사라지거나 10분 조용하면 기록 파일이 그대로여도 꺼져야 하므로 파일 시각이 아니라 셈 결과로 지문을 만든다).
  깨지면 glow 만 null(이슈 나무는 그대로). 칸 안에 "sig" 열쇠를 두지 않는다(위와 같은 까닭).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import unicodedata

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import follow  # noqa: E402
import payload as PL  # noqa: E402
import registry  # noqa: E402
from connectors import KINDS, LABELS  # noqa: E402

PIN_NAME = "issue_window_pin.json"
CLOSED_NAME = "issue_window_closed.json"
CLOSED_MAX = 64              # 끈 표시는 최근 64개까지(그보다 오래된 표시는 그 폴더가 이미 최근 목록 8개 밖이라 쓸모가 없다)
KEY_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")      # 폴더 열쇠 꼴(PMCC issue_window_feed.py 와 같은 검사)
REMOTE_TICK = 300            # 원격(GitHub) 대상은 5분마다만 다시 읽는다
UNKNOWN_PROJ = "\u0000이름 모름"    # 이름을 모르는 폴더의 플러그인 기록 칸 — 어느 이슈와도 안 맞는다(빈 목록 · 탭 끄기는 「모름」)


def set_pin(state_dir: str, key) -> None:
    registry.write_json(os.path.join(state_dir, PIN_NAME), {"pinned": key})


def get_pin(state_dir: str):
    v = registry.read_json(os.path.join(state_dir, PIN_NAME), {}).get("pinned")
    return v if isinstance(v, str) and v else None


def closed_marks(state_dir) -> dict:
    """→ {열쇠: 끈 시각}. 못 읽거나 모양이 틀린 칸은 버린다(깨진 파일 = 끈 탭 없음 · 탭이 다시 보이는 쪽으로 틀린다)."""
    if not state_dir:
        return {}
    d = registry.read_json(os.path.join(state_dir, CLOSED_NAME), {}).get("closed")
    if not isinstance(d, dict):
        return {}
    return {k: float(v) for k, v in d.items() if isinstance(k, str) and KEY_RE.fullmatch(k)
            and isinstance(v, (int, float)) and not isinstance(v, bool)}


def is_closed(marks: dict, r) -> bool:
    """r = follow.json 의 한 칸({key, name, at}). 끈 뒤에 그 폴더에서 말을 걸었으면(at > 끈 시각) 끈 것이 아니다."""
    t = marks.get(r.get("key")) if isinstance(r, dict) else None
    if t is None:
        return False
    at = r.get("at")
    return not (isinstance(at, (int, float)) and not isinstance(at, bool) and at > t)


def close_tab(state_dir: str, key: str, now: float = None) -> bool:
    """탭 끄기 표시를 남긴다 → 고정을 풀었으면 True(지금 보던 고정 탭을 끄면 「자동」으로)."""
    marks = closed_marks(state_dir)
    marks[key] = time.time() if now is None else float(now)
    keep = dict(sorted(marks.items(), key=lambda kv: kv[1], reverse=True)[:CLOSED_MAX])
    registry.write_json(os.path.join(state_dir, CLOSED_NAME), {"closed": keep})
    if get_pin(state_dir) == key:
        set_pin(state_dir, None)
        return True
    return False


def reopen_tab(state_dir: str, key: str) -> bool:
    """그 폴더의 끈 표시를 지운다(/issue-tracker:window 를 그 폴더에서 열 때) → 지웠으면 True."""
    marks = closed_marks(state_dir)
    if key not in marks:
        return False
    del marks[key]
    registry.write_json(os.path.join(state_dir, CLOSED_NAME), {"closed": marks})
    return True


def source_sig(src: dict, today: str) -> str:
    mod = KINDS[src["kind"]]
    s = mod.sig(src["cfg"], today)
    if src["kind"] == "github_issues":
        s += "|%d" % (int(dt.datetime.now().timestamp()) // REMOTE_TICK)
    return s


def payload_for(src: dict, today: str, codes_dir: str, sig: str = None, extra_meta=None) -> dict:
    mod = KINDS[src["kind"]]
    res = mod.read(src["cfg"], today)
    ledger, cpath = None, None
    if not res.get("native_codes"):
        cpath = PL.codes_path(codes_dir, src)
        ledger = registry.read_json(cpath, {})
    meta_src = {"kind": src["kind"], "label": LABELS.get(src["kind"], src["kind"])}
    meta_src.update(extra_meta or {})
    p = PL.build(res["records"], today, meta_src, sig or source_sig(src, today), res.get("warnings"), ledger)
    if cpath:
        registry.write_json(cpath, ledger)
    return p


def _owned_for_path(path: str, env):
    import onboard                      # 늦은 import — 주인 표시 찾기만 쓴다
    r = onboard.discover(path, env, owned_only=True)
    return {"kind": r["owned"]["kind"], "cfg": r["owned"]["cfg"]} if r.get("owned") else None


def stored_path(path: str) -> str:
    """창이 넘긴 폴더 경로를 디스크에 적힌 글자 모양으로 되돌린다. 맥 창(osascript)은 자료 입구를 NSTask 로 부르는데 NSTask 는
    인자를 분해형(NFD)으로 바꿔 넘긴다 — 한글 폴더의 열쇠(경로 sha256)·이름이 훅(Claude Code 가 준 모양)과 갈려 이슈가 있는데
    0건이 보였다(2026-12-01 격리 설치 실측 「분기보고서」). 영문·숫자만인 칸은 그대로, 못 읽는 자리부터는 받은 그대로 둔다."""
    try:
        real = os.path.realpath(path)
    except (TypeError, ValueError, OSError):
        return path
    comps = [c for c in real.split(os.sep) if c]
    out = os.sep
    for i, comp in enumerate(comps):
        if all(ord(ch) < 128 for ch in comp):
            out = os.path.join(out, comp)
            continue
        try:
            names = os.listdir(out)
        except OSError:
            return os.path.join(out, *comps[i:])
        if comp not in names:
            want = unicodedata.normalize("NFC", comp)
            hit = sorted(n for n in names if unicodedata.normalize("NFC", n) == want)
            comp = hit[0] if hit else comp
        out = os.path.join(out, comp)
    return out


def source_for(data_dir: str, key, name, path, env):
    """폴더 열쇠(·경로) → (읽을 대상, 이름). 창이 보일 곳과 탭 끄기의 열린 이슈 세기가 같은 길로 고른다."""
    conn = registry.get_by_key(data_dir, key) if key else None
    if conn and conn.get("kind") in KINDS and conn.get("kind") != "plugin_store":
        return {"kind": conn["kind"], "cfg": conn["cfg"]}, name or conn.get("name")
    src = _owned_for_path(path, env) if path else None
    if src is None:
        name = name or (conn or {}).get("name")
        # 이름을 모르면 빈 목록 — proj 가 비면 플러그인 기록 전체(모든 폴더)가 섞여 보인다(자기 리뷰 2026-11-30)
        src = {"kind": "plugin_store", "cfg": {"data_dir": data_dir, "proj": name or UNKNOWN_PROJ}}
    return src, name


def resolve(data_dir: str, state_dir: str, root, env) -> dict:
    """→ {src, key, name, pinned, following, recent(끈 탭을 뺀 최근 목록)}"""
    pin = get_pin(state_dir) if state_dir else None
    fol = follow.load(data_dir)
    marks = closed_marks(state_dir)
    recent = [r for r in fol["recent"] if isinstance(r, dict) and r.get("key") and not is_closed(marks, r)]
    cur = fol.get("current") if isinstance(fol.get("current"), dict) else None
    if cur and is_closed(marks, cur):     # 따라가던 폴더의 탭을 껐다 → 자동은 다음으로 최근에 말을 건(안 끈) 폴더
        cur = recent[0] if recent else None
    key, name, path, pinned, following = None, None, None, False, False
    if pin:
        key, pinned = pin, True
        hit = [r for r in fol["recent"] if isinstance(r, dict) and r.get("key") == pin]
        name = hit[0]["name"] if hit else None
    elif cur:
        key, name, following = cur["key"], cur["name"], True
    elif root:
        path = registry.project_root(stored_path(root))
        key, name = registry.folder_key(path), registry.folder_name(path)
    src, name = source_for(data_dir, key, name, path, env)
    return {"src": src, "key": key, "name": name, "pinned": pinned, "following": following, "recent": recent}


def open_count(data_dir: str, key: str, today: str, env=None):
    """그 탭(폴더 열쇠)의 열린 이슈 수 — 창이 그 탭을 볼 때 바닥줄에 세는 값(나무 자료 meta.counts.open)과 같은 계산.
    번호 장부(codes)는 쓰지 않는다(읽기만).
    → 수, 또는 None(모름 · 창이 「열린 이슈 수를 확인하지 못했습니다」로 묻는다):
      · 어느 폴더인지 모름(최근 목록에도 연결 기억에도 없음 — 셀 목록이 없다)
      · 연결 대상 읽기가 경고를 냄 = 못 읽은 것이 있을 수 있음(GitHub 실패·없음·시간 초과 · 깨진 기록 · 없는/못 읽는 폴더·파일).
        대상이 「경고가 있어도 빠진 이슈는 없다」(complete)고 하면 센다 — PM 이슈 파일의 「두 곳에 있는 이슈」 알림처럼
    반증 2026-12-03 T3: 대상들은 실패를 빈 목록 + 경고로 돌려주는데 경고를 안 봐서 0 으로 세고, 묻지 않고 껐다."""
    fol = follow.load(data_dir)
    hit = [r for r in fol["recent"] if isinstance(r, dict) and r.get("key") == key]
    src, _name = source_for(data_dir, key, hit[0].get("name") if hit else None, None, env)
    if src["kind"] == "plugin_store" and src["cfg"].get("proj") == UNKNOWN_PROJ:
        return None
    res = KINDS[src["kind"]].read(src["cfg"], today)
    if res.get("warnings") and res.get("complete") is not True:
        return None
    return PL.build(res["records"], today, {}, "", None, None)["meta"]["counts"]["open"]


def tabs(sel: dict) -> list:
    out = []
    for r in sel["recent"]:
        if isinstance(r, dict) and r.get("key"):
            out.append({"key": r["key"], "name": r.get("name"), "current": r["key"] == sel["key"],
                        "pinned": sel["pinned"] and r["key"] == sel["key"]})
    return out


def schedules_view(data: str, name, env):
    """→ 예약 칸(sig 를 뺀 것)과 그 지문. 깨지면 (None, "x")."""
    try:
        lib = os.path.dirname(_HERE)
        if lib not in sys.path:
            sys.path.insert(0, lib)
        import schedules                  # 늦은 import — 예약 칸이 깨져도 이슈 나무는 그린다
        v = schedules.view(data, env=env, proj=name)
        return {"rows": v["rows"], "alerts": v["alerts"], "counts": v["counts"]}, v["sig"]
    except Exception:  # noqa: BLE001
        return None, "x"


def _ledger_path(src):
    """PM 이슈 파일(PMCC)이면 그 결정 장부 자리 · 아니면 None(「답 기다림」 ③ · lib/glow.ledger_waits)."""
    if not isinstance(src, dict) or src.get("kind") != "pmcc_files" or not isinstance((src.get("cfg") or {}).get("root"), str):
        return None
    from connectors import pmcc_files     # 늦은 import — PMCC 를 안 쓰면 vendor 사본을 읽지도 않는다
    return pmcc_files.IT.ledger_path_for(src["cfg"]["root"])


class _OpenRefs:
    """탭 점 수에 셀 이슈 번호 거르기(검증 A1 끝 줄: 끝난 이슈가 줄에는 안 켜지는데 다른 탭 점 숫자에는 세어졌다). 그 탭 자료를 통째로 읽지 않고
    번호 하나씩만 본다: 이 추적기 기록 = issues.json 의 이름 · IT-<번호>(2026-12-15) · 끝남/취소가 아니면 열림 / PM 이슈 파일 = issues/<번호>.md 가
    살아 있는 폴더에 있고 status 가 끝남이 아니면 열림 / Mindshare 장부 = 완료·취소가 아닌 번호(2026-12-15 · 장부를 한 번만 읽음) /
    그 밖(GitHub · md · 할 일 파일)은 글 속 번호와 맞출 길이 없어 세지 않는다(줄에도 안 켜지므로)."""

    def __init__(self, data):
        self.data, self._store, self._ms = data, None, {}

    def store(self):
        if self._store is None:
            st = {}
            try:
                db = registry.read_json(os.path.join(self.data, "issues.json"), {})
                for it in (db.get("issues") or {}).values():
                    if isinstance(it, dict) and isinstance(it.get("code"), str):
                        st[it["code"]] = it.get("st")
                    if isinstance(it, dict) and isinstance(it.get("n"), int):
                        st["IT-%d" % it["n"]] = it.get("st")      # 연결 탭 번호(창 줄 번호 IT-n)
            except Exception:  # noqa: BLE001 — 못 읽으면 아무것도 안 셈(켜지 않는 쪽)
                st = {}
            self._store = st
        return self._store

    def is_open(self, src, ref):
        kind = (src or {}).get("kind") or "plugin_store"
        if kind == "plugin_store":
            st = self.store().get(ref)
            return st is not None and st not in ("끝남", "취소")
        if kind == "pmcc_files":
            root = ((src or {}).get("cfg") or {}).get("root")
            if not isinstance(root, str) or not isinstance(ref, str) or "/" in ref or "\\" in ref:
                return False
            try:
                from connectors import pmcc_files
                with open(os.path.join(root, "issues", ref + ".md"), encoding="utf-8", errors="replace") as fh:
                    head = fh.read(8192)
                meta = pmcc_files.IT.parse_frontmatter(head)[0]
                return pmcc_files.IT.norm_status((meta or {}).get("status")) not in pmcc_files.IT.FINISHED
            except Exception:  # noqa: BLE001 — 없음(보관 폴더로 옮김 = 끝남) · 못 읽음 = 세지 않음
                return False
        if kind == "mindshare_ledger":
            db = ((src or {}).get("cfg") or {}).get("db")
            if not isinstance(db, str):
                return False
            if db not in self._ms:
                try:
                    from connectors import mindshare_ledger as ML
                    self._ms[db] = ML.open_ids((src or {}).get("cfg")) or set()
                except Exception:  # noqa: BLE001 — 못 읽으면 세지 않음
                    self._ms[db] = set()
            return ref in self._ms[db]
        return False


def glow_view(data: str, sel: dict, env):
    """→ (「지금 일하는 중」 표시 셈 · 그 지문). 훅이 적은 기록(lib/glow.view) + PMCC 연결 폴더의 결정 장부 + Mindshare 장부의 열린 결정 · 도는 일꾼(보이는 폴더 · 탭).
    깨지면 (None, "x") — 표시만 빠지고 나무는 그대로(예약 칸과 같은 원칙)."""
    try:
        lib = os.path.dirname(_HERE)
        if lib not in sys.path:
            sys.path.insert(0, lib)
        import glow                       # 늦은 import — 표시가 깨져도 이슈 나무는 그린다
        v = glow.view(data, env=env)
        seen, folders, srcs = set(), None, {}
        for key, src in [(sel["key"], sel["src"])] + [(r["key"], None) for r in sel["recent"] if isinstance(r, dict)]:
            if not key or key in seen:
                continue
            seen.add(key)
            if src is None:
                folders = registry.load(data)["folders"] if folders is None else folders   # 연결 기억은 한 번만 읽는다(탭마다 다시 안 읽게)
                conn = folders.get(key)
                src = {"kind": conn.get("kind"), "cfg": conn.get("cfg")} if isinstance(conn, dict) else None
            path = _ledger_path(src)
            if path:
                glow.merge(v, key, glow.ledger_waits(path, env=env))
            if isinstance(src, dict) and src.get("kind") == "mindshare_ledger" and glow.enabled(env):
                from connectors import mindshare_ledger as ML      # 장부의 열린 결정(답 기다림) · 도는 일꾼(뒤에서 작업 중) — 그 탭에서만
                glow.merge(v, key, ML.live(src.get("cfg"), glow._now(env), glow.WAIT_MAX, glow.RUN_QUIET, glow.AGENT_MAX,
                                            said_grace=glow.SAID_GRACE), local=True)
            srcs[key] = src
        refs = _OpenRefs(data)            # 탭 점 수 = 그 탭에서 줄로 켜질 이슈만(끝난 이슈 · 그 탭과 안 맞는 번호는 안 셈)
        for key in list(v["keys"]):
            v["keys"][key] = {r: k for r, k in v["keys"][key].items() if refs.is_open(srcs.get(key), r)}
        return v, glow.sig(v)
    except Exception:  # noqa: BLE001
        return None, "x"


def glow_meta(v, payload: dict, sel: dict):
    """나무 자료 meta.glow(줄마다 표시 · 탭마다 수) · 셈이 깨졌으면 None."""
    if v is None:
        return None
    try:
        import glow
        keys = [sel["key"]] + [r["key"] for r in sel["recent"] if isinstance(r, dict) and r.get("key")]
        return glow.attach(v, payload, [k for k in keys if k], cur=sel["key"] or "")
    except Exception:  # noqa: BLE001
        return None


def full_sig(sel: dict, today: str, extra: str = "") -> str:
    h = hashlib.sha1()
    h.update(extra.encode("utf-8"))
    h.update(json.dumps([sel["key"], sel["pinned"], [t.get("key") for t in sel["recent"] if isinstance(t, dict)]],
                        ensure_ascii=False).encode("utf-8"))
    h.update(source_sig(sel["src"], today).encode("utf-8"))
    return h.hexdigest()[:16]


def _emit(text: str, out_path) -> None:
    if not out_path:
        sys.stdout.write(text + "\n")
        return
    folder = os.path.dirname(os.path.abspath(out_path))
    fd, tmp = tempfile.mkstemp(prefix=".feed.", suffix=".tmp", dir=folder)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    os.replace(tmp, out_path)


def main(argv=None, env=None) -> int:
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(description="이슈 창 자료(따라가기·고정)")
    ap.add_argument("--data")
    ap.add_argument("--state")
    ap.add_argument("--root")
    ap.add_argument("--codes")
    ap.add_argument("--out")
    ap.add_argument("--if-changed")
    ap.add_argument("--today")
    ap.add_argument("--set-pin", metavar="KEY|auto", help="탭 고정(폴더 열쇠) 또는 풀기(auto) · --state 필요")
    ap.add_argument("--close-tab", metavar="KEY", help="탭 끄기(폴더 열쇠) · --state 필요 · 열린 이슈가 남았으면 끄지 않고 수만 알림")
    ap.add_argument("--force", action="store_true", help="--close-tab: 열린 이슈가 남아도 끈다(창에서 「끄기」를 누른 뒤)")
    a = ap.parse_args(argv)
    if a.close_tab is not None:           # 플러그인이 띄운 창이 직접 부른다 · 답은 표준 출력 한 줄
        if not a.state:
            sys.stderr.write("--state 가 없습니다\n")
            return 2
        if not KEY_RE.fullmatch(a.close_tab):
            sys.stderr.write("끌 탭의 열쇠 모양이 이상합니다: %r\n" % (a.close_tab,))
            return 2
        n = None
        if not a.force:
            try:
                n = open_count(a.data or registry.resolve_data_dir(env), a.close_tab,
                               a.today or dt.date.today().isoformat(), env)
            except Exception:  # noqa: BLE001 — 못 세면 끄지 않고 묻는다(수 모름 · 잊힌 일을 조용히 숨기지 않게)
                n = None
            if n != 0:                    # 남았거나(수) 모르면(None) 끄지 않고 묻는다 — 0 일 때만 바로 끈다
                sys.stdout.write(json.dumps({"closed": False, "open": n}) + "\n")
                return 0
        unpinned = close_tab(a.state, a.close_tab)
        sys.stdout.write(json.dumps({"closed": True, "open": n, "unpinned": unpinned}) + "\n")
        return 0
    if a.set_pin is not None:             # 플러그인이 띄운 창은 이 파일을 직접 부른다(PMCC 창은 issue_window_feed.py 가 set_pin 을 부름)
        if not a.state:
            sys.stderr.write("--state 가 없습니다\n")
            return 2
        if a.set_pin != "auto" and not KEY_RE.fullmatch(a.set_pin):
            sys.stderr.write("고정할 곳의 열쇠 모양이 이상합니다: %r\n" % (a.set_pin,))
            return 2
        set_pin(a.state, None if a.set_pin == "auto" else a.set_pin)
        return 0
    data = a.data or registry.resolve_data_dir(env)
    today = a.today or dt.date.today().isoformat()
    sel = resolve(data, a.state, a.root, env)
    sched, sched_sig = schedules_view(data, sel["name"], env)
    gv, glow_sig = glow_view(data, sel, env)
    sig = full_sig(sel, today, sched_sig + "|" + glow_sig)
    if a.if_changed and a.if_changed == sig:
        _emit(json.dumps({"same": True, "sig": sig}), a.out)
        return 0
    extra = {"folder_name": sel["name"], "key": sel["key"], "pinned": sel["pinned"], "following": sel["following"]}
    p = payload_for(sel["src"], today, os.path.join(data, "codes"), sig=sig, extra_meta=extra)
    p["meta"]["tabs"] = tabs(sel)
    p["meta"]["schedules"] = sched
    p["meta"]["glow"] = glow_meta(gv, p, sel)
    _emit(json.dumps(p, ensure_ascii=False, sort_keys=True), a.out)
    return 0


if __name__ == "__main__":
    if os.path.dirname(_HERE) not in sys.path:
        sys.path.insert(0, os.path.dirname(_HERE))
    import oscompat  # noqa: E402
    oscompat.utf8_stdio()                 # 한 줄 JSON 을 UTF-8 로(윈도우 시스템 코드 페이지에서 한글 제목이 깨지거나 죽지 않게 · 2026-12-03)
    sys.exit(main())
