"""연결 대상(connector) 모음 6종. 대상마다 같은 모양의 함수 둘:

  read(cfg, today) -> {"records": [공통 기록…], "warnings": [쉬운 말…], "native_codes": bool[, "complete": bool]}
  sig(cfg, today)  -> str   (입력이 바뀌었나 · 창이 10초마다 묻는다 · 싸야 한다)

warnings 는 「못 읽은 것이 있다」는 뜻으로 읽힌다 — 탭 끄기(feed.open_count)는 경고가 있으면 열린 이슈 수를 「모름」으로 묻는다
(반증 2026-12-03 T3: 읽기 실패가 빈 목록으로 와서 0 으로 세고 묻지 않고 껐다). 그래서 대상은 못 읽었으면 반드시 경고를 남기고,
경고가 있어도 빠진 이슈가 없으면(창 띠에 알릴 것뿐) "complete": True 를 붙인다. 안 붙이면 모름 쪽이다(새 대상이 잊어도 안전한 쪽).

공통 기록 모양은 judge.py 머리 주석. 판정(잊힘)은 여기서 하지 않는다. 대상은 「사실」만 옮긴다:
마지막으로 손댄 날 · 부모 · 끝났나 · 무엇을 기다리나(적혀 있는 것만).
노션은 연결하지 않는다(2026-11-30 결정 · README 「연결 대상」).
"""
from . import plugin_store, pmcc_files, mindshare_ledger, md_folder, todo_file, github_issues  # noqa: F401

KINDS = {
    "plugin_store": plugin_store, "pmcc_files": pmcc_files, "mindshare_ledger": mindshare_ledger,
    "md_folder": md_folder, "todo_file": todo_file, "github_issues": github_issues,
}
LABELS = {
    "plugin_store": "이슈 추적기 기록(이 컴퓨터)", "pmcc_files": "PM 이슈 파일", "mindshare_ledger": "Mindshare 장부",
    "md_folder": "이슈 폴더(md 파일)", "todo_file": "할 일 파일", "github_issues": "GitHub 이슈",
}
