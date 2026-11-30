"""PM 이슈 파일(issues/*.md · PMCC 본판과 팀 pmcc-core 판) → 공통 기록.

실제 이슈 창의 읽기 규칙을 그대로 쓴다(vendor/issue_tree_snapshot.py = command-center/lib/issue_tree.py 사본 ·
읽기만). 기다림 판독(ask_after·blocked_by·결정 장부·멈춤 상태의 결정 번호)은 issue_tree.classify 결과를 옮긴다 —
PMCC 고유 규칙이 많아 다시 짜지 않는다. 번호(A-1)는 번호 장부를 **읽기만** 해서 계산한다(파일 안 씀).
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
    return {"records": out, "warnings": warnings, "native_codes": True}
