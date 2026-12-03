"""PM 이슈 파일(issues/*.md · PMCC 본판과 팀 pmcc-core 판) → 공통 기록.

실제 이슈 창의 읽기 규칙을 그대로 쓴다(vendor/issue_tree_snapshot.py = command-center/lib/issue_tree.py 사본 ·
읽기만). 기다림 판독(ask_after·blocked_by·결정 장부·멈춤 상태의 결정 번호)은 issue_tree.classify 결과를 옮긴다 —
PMCC 고유 규칙이 많아 다시 짜지 않는다. 번호(A-1)는 번호 장부를 **읽기만** 해서 계산한다(파일 안 씀).
issues/ 폴더를 못 열면(없음·권한) 빈 목록 + 경고(glob 은 조용히 빈 목록이라 「이슈 0개」와 갈리지 않았다 · 반증 2026-12-03 T3).
complete = 경고가 있어도 빠진 이슈가 없다(못 읽은 파일이 없을 때 — 「두 곳에 있는 이슈」·「번호가 겹친 파일」·결정 장부 경고는
이슈를 빼지 않는다). 탭 끄기가 이것을 보고 경고가 있어도 열린 이슈 수를 센다.
"""
from __future__ import annotations

import copy
import os
import sys

from ._util import rec

_VENDOR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vendor")
if _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)
import issue_tree_snapshot as IT  # noqa: E402


def sig(cfg, today):
    return IT.input_signature(cfg["root"], today)


def read(cfg, today):
    root = cfg["root"]
    try:
        os.listdir(os.path.join(root, "issues"))
    except OSError:
        return {"records": [], "warnings": ["PM 이슈 폴더(issues)를 읽지 못했습니다."], "native_codes": True}
    ledger, lw = IT.load_ledger(IT.ledger_path_for(root))
    snap = IT.snapshot(IT.issue_paths(root), ledger, today)
    issues = snap["issues"]
    forest = IT.build_forest(issues)
    states = IT.classify(snap, forest)
    codes = IT.assign_codes(snap, forest, copy.deepcopy(IT.load_code_ledger_readonly(IT.default_codes_path(root))))
    warnings = [full for full, short in IT.snapshot_warnings(snap)] + ([lw] if lw else [])
    out = []
    for n, item in issues.items():
        st, link = states[n], forest["links"].get(n)
        r = rec(n, item["title"], code=codes.get(n), closed=item["status"] in IT.FINISHED,
                parent=link["to"] if link else None, link_kind=link["kind"] if link else None,
                detached=bool(item.get("detached")), last=item["last"], last_basis=item["last_basis"],
                status=item["status"], created=item.get("created"))
        for h in st.get("hold_reasons") or []:
            r["waits"].append({"kind": "external", "src": h.get("src"), "what": h.get("what"), "open": True})
        if st.get("since_basis") == "조건 채워진 날":
            r["waits"].append({"kind": "external", "src": "met", "what": "조건", "open": False, "met_at": st["since"]})
        for b in st.get("broken_conditions") or []:
            r["waits"].append({"kind": "broken", "what": b})
        if st.get("stalled"):
            r["stalled"] = st["stalled"]
        out.append(r)
    return {"records": out, "warnings": warnings, "native_codes": True, "complete": not snap["unreadable"]}
