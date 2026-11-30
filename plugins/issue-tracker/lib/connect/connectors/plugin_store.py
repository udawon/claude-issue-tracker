"""플러그인 자기 기록(${CLAUDE_PLUGIN_DATA}/issues.json · v1) → 공통 기록. 연결이 없는 폴더의 기본값.

cfg: {"data_dir": 자료 폴더, "proj": 폴더 이름(없으면 모든 폴더)}
플러그인은 폴더 **이름**만 남긴다(경로 아님) — 이름이 같은 두 폴더는 한 목록으로 섞인다(알려진 한계).
"""
from __future__ import annotations

import json
import os

from ._util import local_date, rec, stat_sig

CLOSED = ("끝남", "취소")


def _path(cfg):
    return os.path.join(cfg["data_dir"], "issues.json")


def sig(cfg, today):
    return stat_sig("plugin|%s" % cfg.get("proj"), [_path(cfg)], today)


def read(cfg, today):
    try:
        with open(_path(cfg), encoding="utf-8") as fh:
            db = json.load(fh)
        issues = db.get("issues") if isinstance(db, dict) else None
        if not isinstance(issues, dict):
            raise ValueError
    except FileNotFoundError:
        return {"records": [], "warnings": [], "native_codes": True}
    except (OSError, ValueError):
        return {"records": [], "warnings": ["이슈 추적기 기록을 읽지 못했습니다."], "native_codes": True}
    good = {k: it for k, it in issues.items() if isinstance(it, dict) and isinstance(it.get("n"), int)}

    def root_of(it):
        seen = set()
        while it.get("pa") is not None and str(it["pa"]) in good and it["n"] not in seen:
            seen.add(it["n"])
            it = good[str(it["pa"])]
        return it

    out = []
    for k in sorted(good, key=lambda x: good[x]["n"]):
        it = good[k]
        if cfg.get("proj") and root_of(it).get("proj") != cfg["proj"]:
            continue
        st = it.get("st")
        closed = st in CLOSED
        pa = it.get("pa")
        parent = "IT-%d" % pa if pa is not None and str(pa) in good else None
        last = local_date(it.get("end")) if closed and it.get("end") else local_date(it.get("t1") or it.get("t0"))
        r = rec("IT-%d" % it["n"], it.get("title") or "", code=it.get("code"), closed=closed, parent=parent,
                detached=bool(it.get("det")), last=last, last_basis="끝낸 날" if closed else "플러그인 손댄 날",
                status=st or "", created=local_date(it.get("t0")))
        h = it.get("hold") if st == "보류" else None
        if isinstance(h, dict):
            until = h.get("until")
            if until == "parent" and parent:
                r["waits"].append({"kind": "issue", "what": parent})
            elif until == "parent" and h.get("sat"):
                r["waits"].append({"kind": "external", "src": "plugin", "what": "메인이 끝날 때",
                                   "open": False, "met_at": local_date(h["sat"])})
            elif isinstance(until, str) and len(until) == 10:
                r["waits"].append({"kind": "date", "what": until})
            else:
                r["stalled"] = "나중에(조건 없음)"
        out.append(r)
    return {"records": out, "warnings": [], "native_codes": True}
