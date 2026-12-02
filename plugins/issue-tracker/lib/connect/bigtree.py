"""bigtree — 큰 나무(메인 하나 밑 이슈가 아주 많은 나무)를 작은 화면에 보이는 규칙. 표준 라이브러리만 · 3.9 문법.

한 부모 밑에 같은 상태 형제가 수십 건씩 쌓이면 작은 창에서 이름 없는 점·같은 줄 수십 개가 된다. 그래서 큰 나무만:
  ① 묶기(group_kids): 같은 부모 밑 형제 가운데
       - 끝남·진행·보류·파일 없음은 그 아래까지 모두 같은 상태인 것끼리 상태별로 한 묶음(「끝남 24」)
       - 잊혀져가는·잊혀진은 아래가 없는 잎만 상태별로 한 묶음(「잊혀져가는 57」) — 잊힌 가지는 이름을 남긴다
       - 묶음 자리는 첫 형제 자리 · 한 건뿐이면 묶지 않는다
  ② 잊힘 띠(strip): 「잊혀져가는 86: A-3 포함 58 · A-4 포함 23 · A-5 포함 5」 — 개수와 자리를 글자로(많은 순 · 조각 합 = 앞 수)
작은 나무는 지금처럼 다 펼친다(잊힌 이슈는 접지 않는다 · 큰 나무에서만 잊힌 잎을 묶는다).
목록은 큰 나무 가운데 잊힌 이슈가 든 것만 묶는다(folds_list) — 잊힘 없는 큰 나무는 지금처럼 한 줄로 접힌다.

BIG_TREE 가 기준값의 정본이다(한 곳). 자료 입구(payload.build)가 meta.big_tree 로 이슈 창에 실어 보내고, 창(window/issue_window.html
⟦배치 판단⟧의 groupKids·stripOf)은 같은 규칙의 한 벌 더 — 같은 표(checks/support.BIG_CASES)로 두 쪽을 맞대 본다.
글 목록(issue_list 보기)도 이 파일의 함수로 묶는다(lib/connect/connected.block · lib/issues_core.text_view).

기준값 50 의 근거(2026-12-02 실측 · 340×500 · 이슈 창 그대로):
  열린 나무 크기는 6벌(Mindshare 12/1·12/2 · PMCC 9/3·9/23·11/27·12/2) 모두 41 이하 아니면 148 이상이다(가운데가 비었다).
  지금 창은 41 이하 실제 나무에서 이름 없는 점이 0~4개였고, 큰 나무 앞부분을 잘라 잰 것은 잊힌 이슈가 든 60건부터
  이름 없는 점이 25~30개로 뛰었다(35~50건은 0~10개). 그래서 실제 중간 나무(PMCC 41건 · 잊힘 8건)는 지금 규칙 그대로 두고
  60건 아래에서 끊는 가장 큰 둥근 수 = 50(「50개 넘음」).
"""
from __future__ import annotations

import re

BIG_TREE = 50          # 메인 포함 이슈가 이보다 많은 나무 = 큰 나무(「50개 넘음」)

FORGOTTEN = ("잊혀져가는", "잊혀진")
GONE = "잊혀진"


_NEW_NAME = re.compile(r"^ISS-\d{6}-(.+)$")


def code_text(code) -> str:
    """창이 줄에 쓰는 짧은 번호(창 codeText 와 같다): 새 이름 ISS-YYMMDD-코드명은 코드명만 · 나머지는 그대로."""
    m = _NEW_NAME.match(code or "")
    return m.group(1) if m else (code or "")


def is_big(size, limit=None) -> bool:
    lim = BIG_TREE if limit is None else limit
    return isinstance(size, int) and not isinstance(size, bool) and size > lim


def folds_list(size, forgotten, limit=None) -> bool:
    """목록(창 목록 · 글 목록)에서 묶어 보이는 나무 = 큰 나무이면서 잊힌 이슈가 든 것. 잊힘 없는 큰 나무는 지금처럼 접힌다
    (창 bigList 와 같은 규칙 · 방사형은 큰 나무면 늘 한 단계씩)."""
    return is_big(size, limit) and bool(forgotten)


def prep(nodes: list) -> dict:
    """nodes = 창 자료의 한 나무 nodes(첫 줄이 메인 · parent 로 잇는다) → {root, by_id, kids, info}.
    info[id] = {size(자기 포함), forg(자기 포함 잊힌 수), homog(아래까지 모두 같은 상태면 그 상태), comp(아래 상태별 수)}."""
    by_id = {}
    for n in nodes:
        by_id.setdefault(n["id"], n)
    root = nodes[0]
    kids = {}
    for n in nodes:
        p = n.get("parent")
        if n is not root and p and p in by_id and p != n["id"]:
            kids.setdefault(p, []).append(n)
    info = {}
    # 아래에서 위로(고리 방어: 이미 본 마디는 다시 안 감)
    order, seen, stack = [], set(), [root["id"]]
    while stack:
        i = stack.pop()
        if i in seen:
            continue
        seen.add(i)
        order.append(i)
        stack.extend(k["id"] for k in kids.get(i, []))
    for i in reversed(order):
        n = by_id[i]
        states = {n.get("state"): 1}
        size, forg, comp = 1, 1 if n.get("state") in FORGOTTEN else 0, {}
        for k in kids.get(i, []):
            ki = info.get(k["id"])
            if ki is None:
                continue
            size += ki["size"]
            forg += ki["forg"]
            for s, c in ki["all"].items():
                comp[s] = comp.get(s, 0) + c
                states[s] = states.get(s, 0) + c
        info[i] = {"size": size, "forg": forg, "comp": comp, "all": states,
                   "homog": next(iter(states)) if len(states) == 1 else None}
    return {"root": root, "by_id": by_id, "kids": kids, "info": info}


def group_kids(P: dict, pid: str, forg_leaf: bool = True) -> list:
    """pid 바로 아래를 묶는다 → [{"kind":"node","n":마디} | {"kind":"bundle","state","key","members":[마디…],"size","dmin","dmax"}]."""
    slots, at = [], {}
    for k in P["kids"].get(pid, []):
        I = P["info"][k["id"]]
        h, key = I["homog"], None
        if h and h not in FORGOTTEN:
            key = h
        elif forg_leaf and k.get("state") in FORGOTTEN and I["size"] == 1:
            key = k["state"]
        if key is not None:
            if key not in at:
                at[key] = len(slots)
                slots.append({"kind": "bundle", "state": key, "members": []})
            slots[at[key]]["members"].append(k)
        else:
            slots.append({"kind": "node", "n": k})
    out = []
    for s in slots:
        if s["kind"] == "bundle" and len(s["members"]) == 1:
            out.append({"kind": "node", "n": s["members"][0]})
            continue
        if s["kind"] == "bundle":
            s["key"] = "b:%s:%s" % (pid, s["state"])
            s["size"] = sum(P["info"][m["id"]]["size"] for m in s["members"])
            ds = [m["days"] for m in s["members"] if isinstance(m.get("days"), int) and not isinstance(m.get("days"), bool)]
            s["dmin"] = min(ds) if ds else None
            s["dmax"] = max(ds) if ds else None
        out.append(s)
    return out


def item_forg(P: dict, it: dict) -> int:
    if it["kind"] == "bundle":
        return len(it["members"]) if it["state"] in FORGOTTEN else 0
    return P["info"][it["n"]["id"]]["forg"]


def bundle_text(it: dict, long: bool = False) -> str:
    """「잊혀져가는 57」 · long 이면 잊힌 묶음에 날수(「 · 8일」 · 「 · 8~12일」)."""
    s = "%s %d" % (it["state"], len(it["members"]))
    if long and it["state"] in FORGOTTEN and it.get("dmin") is not None:
        s += " · %s일" % (it["dmin"] if it["dmin"] == it["dmax"] else "%d~%d" % (it["dmin"], it["dmax"]))
    return s


def strip(P: dict, focus_id: str, items: list, code_of=code_text) -> dict:
    """잊힘 띠 → {"total": 그 이슈(자기 포함)와 그 아래의 잊혀진·잊혀져가는 수, "gone": 잊혀진이 있나, "gone_n", "fade_n",
    "parts": [{"kind":"self"|"node"|"bundle", "id"|"key", "n", "text"}]}.
    조각 수(n)를 다 더하면 total 이다(검증 2026-12-02: 「밑」만 세어 가지 자신만큼 합이 모자랐다 · 잊힌 메인이 띠에서 빠졌다).
      self   지금 이슈 자신이 잊힘 → 「번호」(n 1 · 맨 앞 · 누를 곳 아님)
      node   바로 아래 이슈 X: X 는 안 잊힘 → 「X 밑 N」 · X 도 잊힘 → 「X 포함 N」(X 와 그 밑 합) · X 혼자 잊힘 → 「X」
      bundle 바로 아래 같은 상태 형제 → 「바로 밑 잊혀진 25」
    self 다음은 n 이 큰 순(같으면 원래 차례). 낱말: 「밑 N」 = 잊혀진·잊혀져가는 수 · 「아래 N」 = 전체 이슈 수(이름표·목록)."""
    info = P["info"][focus_id]
    total = info["forg"]
    gone_n = info["all"].get(GONE, 0)
    me = P["by_id"][focus_id]
    parts = []
    if me.get("state") in FORGOTTEN:
        parts.append({"kind": "self", "id": focus_id, "n": 1, "text": code_of(me.get("code") or focus_id)})
    rows = [(i, it, item_forg(P, it)) for i, it in enumerate(items)]
    rows = sorted((r for r in rows if r[2] > 0), key=lambda r: (-r[2], r[0]))
    for _, it, k in rows:
        if it["kind"] == "bundle":
            parts.append({"kind": "bundle", "key": it["key"], "n": k, "text": "바로 밑 %s %d" % (it["state"], k)})
            continue
        n = it["n"]
        code = code_of(n.get("code") or n["id"])
        own = n.get("state") in FORGOTTEN
        text = code if own and k == 1 else "%s %s %d" % (code, "포함" if own else "밑", k)
        parts.append({"kind": "node", "id": n["id"], "n": k, "text": text})
    return {"total": total, "gone": gone_n > 0, "gone_n": gone_n, "fade_n": total - gone_n, "parts": parts}


def count_text(sp: dict) -> str:
    """잊힌 수 글: 「잊혀진 3 · 잊혀져가는 83」(0 인 쪽은 뺌 · 창 띠 머리 · 바닥줄 · 모아 보기와 같은 꼴)."""
    return " · ".join(([GONE + " %d" % sp["gone_n"]] if sp["gone_n"] else []) +
                      (["잊혀져가는 %d" % sp["fade_n"]] if sp["fade_n"] else []))


def strip_text(sp: dict) -> str:
    """띠 한 줄 글(글 목록용): 「잊혀진 3 · 잊혀져가는 83: A-3 포함 58 · A-4 밑 22 · 바로 밑 잊혀진 3」(창 띠와 같은 글)."""
    return count_text(sp) + ": " + " · ".join(p["text"] for p in sp["parts"])


def summary(it: dict) -> str:
    """묶음 한 줄 글(글 목록용): 「잊혀져가는 57건 · 8일」 · 그 아래까지 더 있으면 「끝남 24건(그 아래까지 62)」."""
    s = "%s %d건" % (it["state"], len(it["members"]))
    if it["state"] in FORGOTTEN and it.get("dmin") is not None:
        s += " · %s일" % (it["dmin"] if it["dmin"] == it["dmax"] else "%d~%d" % (it["dmin"], it["dmax"]))
    if it["size"] > len(it["members"]):
        s += "(그 아래까지 %d)" % it["size"]
    return s


def list_lines(P: dict) -> list:
    """목록 줄 — 이슈 창 목록(bigListLines)을 아무것도 안 누른 처음 모습과 같다:
    메인 · 잊힘 띠(잊힌 것이 있을 때) · 한 층씩 묶은 줄. 잊힘이 든 가지는 열고(확정 5), 나머지 가지는 「아래 N」 으로 닫는다.
    → [{"kind":"main"|"strip"|"node"|"bundle", "depth", "n"|"it"|"strip", "more", "open"}]"""
    root = P["root"]
    out = [{"kind": "main", "n": root, "depth": 0}]
    top = group_kids(P, root["id"], True)
    sp = strip(P, root["id"], top)
    if sp["total"]:
        out.append({"kind": "strip", "depth": 1, "strip": sp})

    def node(n, d):
        info = P["info"][n["id"]]
        more = info["size"] - 1
        opened = more > 0 and info["forg"] - (1 if n.get("state") in FORGOTTEN else 0) > 0
        out.append({"kind": "node", "n": n, "depth": d, "more": more, "open": opened})
        if opened:
            level(n["id"], d + 1)

    def level(pid, d):
        for it in group_kids(P, pid, True):
            if it["kind"] == "bundle":
                out.append({"kind": "bundle", "depth": d, "it": it, "open": False})
            else:
                node(it["n"], d)

    level(root["id"], 1)
    return out


def hidden_by_piles(P: dict) -> tuple:
    """글 목록(열린 이슈를 급한 순으로 늘어놓는 목록)용: 큰 나무의 같은 상태 더미를 한 줄로 → (더미 [(부모 마디, 묶음)], 가린 id 집합).
    모든 가지를 내려가며(누를 수 없는 글이라 가지는 닫지 않는다) 묶음마다 그 형제와 그 아래를 가린다."""
    piles, hidden = [], set()

    def under(n):
        stack = [n]
        while stack:
            x = stack.pop()
            hidden.add(x["id"])
            stack.extend(P["kids"].get(x["id"], []))

    def level(pid):
        for it in group_kids(P, pid, True):
            if it["kind"] == "bundle":
                piles.append((P["by_id"][pid], it))
                for m in it["members"]:
                    under(m)
            else:
                level(it["n"]["id"])

    level(P["root"]["id"])
    return piles, hidden
