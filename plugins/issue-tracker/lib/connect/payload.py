"""payload — 공통 기록 + 판정 → 이슈 창이 받는 나무 자료(command-center/lib/issue_tree.build_payload 와 같은 열쇠).

열쇠 대조는 시험 test_feed_contract 가 실제 issue_tree 출력(out/real_keys.json)과 맞춘다.
번호: 대상이 자기 번호를 가지면(플러그인 A-1 · Mindshare AB-3 · GitHub #12 · PMCC 번호 장부) 그대로,
없으면(md 폴더 · 할 일 파일 · 노션) 처음 본 순간 붙이고 안 바꾸는 장부(codes-<대상>.json)로 붙인다.
"""
from __future__ import annotations

import hashlib
import json
import os
import re

import bigtree
import judge as J
import registry


def letters(i: int) -> str:
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _code_key(code):
    if not code:
        return (1, "")
    parts = re.split(r"(\d+)", str(code))
    return (0, tuple((0, int(p)) if p.isdigit() else (1, p) for p in parts))


def forest(records: list) -> dict:
    recs = {}
    dups = []
    for r in records:
        if r["key"] in recs:
            dups.append(r["key"])
            continue
        recs[r["key"]] = r
    kids, roots, broken = {}, [], 0
    for k, r in recs.items():
        p = r.get("parent")
        if p and p != k and p in recs:
            kids.setdefault(p, []).append(k)
        else:
            if p and p != k:
                broken += 1
            roots.append(k)
    depth, root_of = {}, {}

    def walk(r):
        stack = [(r, 0)]
        while stack:
            n, d = stack.pop()
            if n in depth:
                continue
            depth[n], root_of[n] = d, r
            stack.extend((c, d + 1) for c in kids.get(n, []))
    for r in roots:
        walk(r)
    cycles = []
    for k in sorted(recs):                     # 부모 고리 — 아무 뿌리에서도 안 닿는 마디: 가장 작은 key 를 뿌리로
        if k not in depth:
            cycles.append(k)
            p = recs[k].get("parent")
            if p in kids and k in kids[p]:
                kids[p].remove(k)
            roots.append(k)
            walk(k)
    return {"recs": recs, "kids": kids, "roots": roots, "depth": depth, "root_of": root_of, "broken": broken,
            "cycles": cycles, "dups": sorted(set(dups))}


def assign_codes(fo: dict, judged: dict, ledger: dict) -> dict:
    """처음 본 순간 붙이고 안 바꾼다 · 다 끝난 나무의 뿌리에는 글자를 안 쓴다(issue_tree 와 같은 까닭)."""
    codes = ledger.setdefault("codes", {})
    ledger.setdefault("next_root", 0)
    nxt = ledger.setdefault("child_next", {})
    recs = fo["recs"]

    def created(k):
        return (recs[k].get("created") or recs[k].get("last") or "", k)
    for r in sorted(fo["roots"], key=created):
        nodes, stack = [], [r]
        while stack:
            n = stack.pop()
            nodes.append(n)
            stack.extend(sorted(fo["kids"].get(n, []), key=created, reverse=True))
        live = any(not recs[n].get("closed") for n in nodes)
        if r not in codes:
            if not live:
                continue
            codes[r] = letters(ledger["next_root"])
            ledger["next_root"] += 1
        for n in nodes[1:]:
            if n in codes:
                continue
            p = recs[n]["parent"]
            if p not in codes:
                continue
            nxt[codes[p]] = nxt.get(codes[p], 0) + 1
            codes[n] = "%s-%d" % (codes[p], nxt[codes[p]])
    return {k: codes.get(k) for k in recs}


def build(records: list, today: str, source: dict, sig: str, warnings=None, codes_ledger=None) -> dict:
    judged = J.judge(records, today)
    fo = forest(records)
    recs = fo["recs"]
    if codes_ledger is not None:
        codes = assign_codes(fo, judged, codes_ledger)
    else:
        codes = {k: recs[k].get("code") for k in recs}
    fin = lambda n: judged[n]["state"] == J.ST_DONE

    def ordered(root):
        out, stack = [], [root]
        while stack:
            n = stack.pop()
            out.append(n)
            kids = sorted(fo["kids"].get(n, []), key=lambda c: (_code_key(codes.get(c)), recs[c].get("created") or "", c))
            stack.extend(reversed(kids))
        return out

    def node(n):
        r, s = recs[n], judged[n]
        par = r.get("parent") if r.get("parent") in recs and n not in fo["cycles"] else None
        rec = {"id": n, "code": codes.get(n), "depth": fo["depth"][n], "parent": par,
               "link_kind": (r.get("link_kind") or "parent") if par else None, "title": r.get("title") or "",
               "status": r.get("status") or "", "state": s["state"], "days": s["days"], "last_activity": s["last"],
               "last_basis": s["last_basis"], "since": s["since"], "since_basis": s["since_basis"]}
        for k in ("hold_reasons", "broken_conditions"):
            if s.get(k):
                rec[k] = s[k]
        if s.get("stalled"):
            rec["stalled"] = s["stalled"]
        if r.get("detached"):
            rec["detached"] = True
            if par is None and isinstance(r.get("detached_from"), str):
                rec["detached_from"] = r["detached_from"]    # 맨 위로 떼어 낸 일의 옛 부모(모르면 빈 글) · 다시 이어진 일은 표시 없음
        if s.get("no_date"):
            rec["no_date"] = True
        return rec

    def counts(ids):
        c = {}
        for n in ids:
            c[judged[n]["state"]] = c.get(judged[n]["state"], 0) + 1
        return {k: c[k] for k in J.STATE_ORDER if k in c}

    trees, finished = [], []
    for r in fo["roots"]:
        nodes = ordered(r)
        if all(fin(n) for n in nodes):
            finished.append({"root": r, "code": codes.get(r), "title": recs[r].get("title") or "", "size": len(nodes),
                             "last_activity": max(judged[n]["last"] for n in nodes)})
            continue
        forg = [n for n in nodes if judged[n]["state"] in J.FORGOTTEN]
        trees.append({"root": r, "code": codes.get(r), "recency": max(judged[n]["last"] for n in nodes),
                      "has_forgotten": bool(forg), "forgotten": len(forg), "size": len(nodes),
                      "open": sum(1 for n in nodes if not fin(n)), "counts": counts(nodes),
                      "nodes": [node(n) for n in nodes]})
    trees.sort(key=lambda t: (t["recency"], t["root"]), reverse=True)
    trees.sort(key=lambda t: not t["has_forgotten"])
    finished.sort(key=lambda f: (f["last_activity"], f["root"]), reverse=True)
    open_ids = [n for n in recs if not fin(n)]
    warnings = list(warnings or [])
    nd = sum(1 for n in recs if judged[n].get("no_date"))
    if nd:
        warnings.append("날짜를 알 수 없는 이슈 %d건은 오늘 손댄 것으로 보였습니다." % nd)
    if fo["dups"]:
        warnings.append("번호가 겹친 이슈 %d건은 첫 장만 보였습니다." % len(fo["dups"]))
    return {
        "meta": {
            "schema": 1, "as_of": today, "sig": sig, "generator": "issue-tracker/lib/connect/feed.py",
            "source": source,
            "big_tree": bigtree.BIG_TREE,     # 큰 나무 기준(정본 bigtree.BIG_TREE 한 곳 · 창은 이 값만 읽는다)
            "thresholds": {J.ST_RUN: "0~%d일" % J.RUN_MAX_DAYS,
                           J.ST_FADING: "%d~%d일" % (J.RUN_MAX_DAYS + 1, J.FADING_MAX_DAYS),
                           J.ST_GONE: "%d일부터" % (J.FADING_MAX_DAYS + 1)},
            "counts": {"issues": len(recs), "open": len(open_ids),
                       "forgotten": sum(1 for n in open_ids if judged[n]["state"] in J.FORGOTTEN),
                       "states": counts(list(recs)), "trees": len(trees), "finished_trees": len(finished),
                       "broken_links": fo["broken"], "cycles_broken": fo["cycles"], "duplicate_ids": fo["dups"],
                       "status_unknown": []},
            "warnings": warnings,
            "warnings_short": [w if len(w) <= 24 else w[:23] + "…" for w in warnings],
        },
        "trees": trees,
        "finished_trees": finished,
    }


def codes_path(codes_dir: str, source: dict) -> str:
    sid = hashlib.sha256((source["kind"] + "|" + json.dumps(source.get("cfg", {}), sort_keys=True)).encode()).hexdigest()[:12]
    return os.path.join(codes_dir, "codes-%s-%s.json" % (source["kind"], sid))
