"""feed — 이슈 창이 10초마다 부르는 입구(issue_tree.py 자리를 그대로 대신한다 · 명령줄 약속 같음).

  python3 -I -B feed.py [--data <플러그인 자료 폴더>] [--state <창 상태 폴더>] [--root <폴더>]
                        [--codes <무시 · 창 호환>] [--out <파일>] [--if-changed <지문>] [--today YYYY-MM-DD]
  python3 -I -B feed.py --set-pin <폴더 열쇠>|auto --state <창 상태 폴더>     # 창의 탭 고정·풀기(창이 직접 부른다)

무엇을 보일지 고르는 차례:
  ① 창에서 탭으로 고정한 폴더(<창 상태 폴더>/issue_window_pin.json)
  ② 사람이 마지막으로 말을 건 폴더(<자료 폴더>/follow.json · 플러그인 입력 훅이 남김)
  ③ --root(신호가 아직 없을 때 · 지금 PMCC 창이 주는 값)
폴더 → 연결 기억(connections.json) → 연결 대상 읽기 → 한 규칙 판정 → 나무 자료.
연결 기억이 없는 폴더: 경로를 알면(③) 주인 표시(PM·Mindshare)만 찾아보고, 아니면 플러그인 기록(그 폴더 이름).
meta 에 덧붙는 칸: source{kind,label,folder_name,key,pinned,following} · tabs[{key,name,current,pinned}] ·
  schedules{rows,alerts,counts} — 「예약」 칸(lib/schedules · 보이는 폴더와 상관없이 모든 예약 · 지금 폴더 것이 앞). 예약 칸 계산 결과
  (살아 있나·다음 시각 글)가 바뀌면 지문도 바뀐다. 칸 안에 "sig" 열쇠를 두지 않는다 — 창이 JSON 의 첫 "sig" 를 지문으로 읽는다.
  예약 칸이 깨지면 schedules 만 null(이슈 나무는 그대로).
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
import unicodedata

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import follow  # noqa: E402
import payload as PL  # noqa: E402
import registry  # noqa: E402
from connectors import KINDS, LABELS  # noqa: E402

PIN_NAME = "issue_window_pin.json"
KEY_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")      # 폴더 열쇠 꼴(PMCC issue_window_feed.py 와 같은 검사)
REMOTE_TICK = 300            # 원격(GitHub) 대상은 5분마다만 다시 읽는다


def set_pin(state_dir: str, key) -> None:
    registry.write_json(os.path.join(state_dir, PIN_NAME), {"pinned": key})


def get_pin(state_dir: str):
    v = registry.read_json(os.path.join(state_dir, PIN_NAME), {}).get("pinned")
    return v if isinstance(v, str) and v else None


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


def resolve(data_dir: str, state_dir: str, root, env) -> dict:
    """→ {src, key, name, pinned, following}"""
    pin = get_pin(state_dir) if state_dir else None
    fol = follow.load(data_dir)
    cur = fol.get("current") if isinstance(fol.get("current"), dict) else None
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
    conn = registry.get_by_key(data_dir, key) if key else None
    if conn and conn.get("kind") in KINDS and conn.get("kind") != "plugin_store":
        src = {"kind": conn["kind"], "cfg": conn["cfg"]}
        name = name or conn.get("name")
    else:
        src = _owned_for_path(path, env) if path else None
        if src is None:
            name = name or (conn or {}).get("name")
            # 이름을 모르면 빈 목록 — proj 가 비면 플러그인 기록 전체(모든 폴더)가 섞여 보인다(자기 리뷰 2026-11-30)
            src = {"kind": "plugin_store", "cfg": {"data_dir": data_dir, "proj": name or "\u0000이름 모름"}}
    return {"src": src, "key": key, "name": name, "pinned": pinned, "following": following, "recent": fol["recent"]}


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
    a = ap.parse_args(argv)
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
    sig = full_sig(sel, today, sched_sig)
    if a.if_changed and a.if_changed == sig:
        _emit(json.dumps({"same": True, "sig": sig}), a.out)
        return 0
    extra = {"folder_name": sel["name"], "key": sel["key"], "pinned": sel["pinned"], "following": sel["following"]}
    p = payload_for(sel["src"], today, os.path.join(data, "codes"), sig=sig, extra_meta=extra)
    p["meta"]["tabs"] = tabs(sel)
    p["meta"]["schedules"] = sched
    _emit(json.dumps(p, ensure_ascii=False, sort_keys=True), a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
