"""ms_turn — Mindshare 폴더에서도 새 결과물을 하위 이슈로 세우게 한다(0.8.0 · ISS-2026-12-04-mindshare-subissue-miss).

왜(2026-12-04): Mindshare 폴더에서 사용자가 새 결과물을 맡겼는데 Claude 가 하위 이슈를 만들지 않고
메인에 바로 붙였다. 이 추적기 창은 Mindshare 장부의 이슈를 읽어 그리므로 그 일이 줄로 안 보였다. 그때까지 이 플러그인은 그 폴더에서
일부러 아무 말도 안 했고(2026-11-30 「이슈 체계가 둘이 되지 않게」 · 사용자 결정이 아니라 만든 쪽 판단) 턴 끝 확인은 어디에도 없었다.
사용자 요지: 「스스로 정하고 한 줄로 알리면 그 이슈를 알아서 추적기에 쌓는 것」 · 「이 플러그인을 설치한 다른 맥에서 Mindshare 를 쓴다면?」
→ 고칠 곳은 이 플러그인이다(다른 맥의 Mindshare 폴더도 훅 줄로 저절로 연결된다 · onboard.owned_of).

경계: 장부(Mindshare SQLite)에는 쓰지 않는다 — 읽기만(사용자 허락 2026-11-30). 만드는 손은 Claude 가 그 폴더 Mindshare 명령
(`<앞부분> add "<제목>" --parent <메인> --slug <영문-이름>`)을 Bash 로 부르는 것이다. 이 추적기의 만들기 도구(issue_new)는 그 폴더에서
여전히 거절한다(Mindshare 검사도 이름에 읽기 낱말이 없는 연결 도구를 막는다). Mindshare 의 규칙·코드·설정은 바꾸지 않는다.
이 일은 Mindshare 종류(mindshare_ledger)에만 한다 — PM 이슈 파일(pmcc_files)·PM 폴더는 그 체계가 자기 관문을 갖고 있어(PMCC issue_slot)
지금처럼 조용하고, md 폴더·할 일 파일·GitHub 은 그대로다.

두 자리:
  ① 규칙 싣기(훅): 세션 시작에 짧은 규칙(session_text) · 매 사람 말에 한 줄(TURN_TEXT) · 새 일로 보이는 말엔 콕 집은 한 줄(flag_text).
     이 추적기 기록용 규칙(issues_core.guide_text)은 싣지 않는다 — 그 규칙의 「네가 찾은 결함은 답에 한 줄」·「애매하면 선택 창」은
     Mindshare 습관(--derived · --ask)과 부딪혀 그쪽 방식을 따르라고만 적는다. 글은 짧게(Mindshare 는 자동 지침을 4KB 로 묶는다).
  ② 턴 끝 확인(Stop): 새 일로 보이는 사람 말(lib/new_work) 뒤 장부 issues 표에 새 이슈가 없으면 **한 번** 막고 안내한다.
     두 번째 끝내기는 지나간다(PMCC issue_slot.stop_output 과 같은 꼴). 장부를 못 읽으면 막지 않는다.
     Mindshare 자체 턴 끝 검사(말을 이슈에 연결했나)와 같은 턴에 같이 막힐 수 있어, 안내에 「메인에 link 만 해서는 이 확인이 안 채워진다 ·
     add 로 만들면 Mindshare 가 그 말을 새 이슈에 이어 준다」를 넣는다(Mindshare ledger.auto_link_message · 코드 읽기).
  ③ 이미 있는 이슈 정리(2026-12-09 · lib/organize): 「이슈 정리해 줘」류 말이면 같은 안 꼴(메인별로 옮길 이슈만 한 줄씩)을 보이고
     「좋아」 뒤에 그 폴더 명령 move <번호> --under <새 부모>(맨 위로는 파생 하위만 split)로 옮기라는 한 줄(organize_text) · 장부의
     부모 없는 열린 메인이 쌓이면 세션 시작에 한 번(nudge_text · 언제인지는 organize.ms_take). 세션 시작 규칙(session_text)에는 줄을
     더하지 않았다(그 글의 크기 상한 · 시험 1400바이트). move 는 번호를 바꾸므로(Mindshare ledger.move_issue · _rename_subtree) 한 명령씩.
남기는 것: <기록 자리>/ms-turn/<세션 번호의 sha256 앞 16자>.json(600) — 말을 받은 시각 · 알아본 까닭 · 상태 · 장부 경로 · 명령 앞부분.
말 원문과 세션 번호는 남기지 않는다. 이틀 넘은 것은 다음 말 때 지운다(이 폴더의 그 꼴 파일만).
표준 라이브러리만 · 3.9.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import re
import time
# registry · connectors 는 쓰는 자리에서 늦게 불러온다 — Stop 은 모든 폴더 · 모든 턴에 돌고, 기다리는 말이 없으면 파일 하나만 본다

DIR = "ms-turn"
EXPIRE_SEC = 2 * 86400
# 「그 뒤」는 말을 받은 시각 이후만이다(여유를 두지 않는다). 두 시각은 같은 맥 시계에서 나온다 — 이 훅이 받은 시각(UTC)과
# Mindshare 가 이슈를 만들 때 적는 created_at(datetime.now(UTC) · 마이크로초 · mindshare/domain.timestamp). 이 훅은 Claude 가
# 이 턴에 무엇을 하기 전에 돌므로, 이 턴에 만든 이슈는 늘 더 늦다. 앞 판은 2초 여유를 둬 말 바로 전에 생긴 이슈도 셌다(반증 2026-12-04).
_NAME = re.compile(r"^[0-9a-f]{16}\.json$")
HEAD = "[이슈 추적기 · Mindshare]"

TURN_TEXT = (HEAD + " 사용자가 따로 남는 결과물을 맡기면 묻지 말고 이 턴에 add --parent <메인> 으로 하위 이슈를 만들고 "
             "한 줄로 알린다(link 만으로는 창에 안 보인다).")


def front(folder):
    """그 폴더에서 Mindshare 명령을 부르는 앞부분(그 폴더 .claude/settings(.local).json 의 Mindshare 훅 줄) 또는 None."""
    try:
        import registry
        from connectors import mindshare_ledger as ML
        return ML.command_prefix(registry.project_root(folder)) or ML.command_prefix(folder)
    except Exception:  # noqa: BLE001 — 못 뽑으면 명령 이름만 적는다
        return None


def cmd_text(pre):
    if pre:
        return '%s add "<제목>" --parent <메인> --slug <영문-이름>' % pre
    return "그 폴더 Mindshare 의 add --parent <메인> 명령(제목 · --slug <영문-이름> 함께)"


def session_text(pre):
    return "\n".join([
        HEAD + " 이 폴더의 이슈 추적기 창은 Mindshare 장부의 이슈를 읽어 그린다.",
        "· 사용자가 따로 남는 결과물(문서·HTML·시안·기능·보고서 · 「개선해줘」처럼 결과물을 새로 바꿔 달라는 말 포함)을 맡기면, "
        "묻지 말고 그 턴에 지금 메인 아래 하위 이슈를 만들고 답 끝에 한 줄로 알린다(「만들까요?」라고 묻지 않는다):",
        "  " + cmd_text(pre) + "  (Bash · 대상이 지금 메인과 다르면 --parent 대신 --main)",
        "· 메인에 link 로 붙이기만 하면 안 된다(창에 줄이 안 생긴다). 일꾼 실행(run)도 먼저 만든 하위 이슈에 건다.",
        "· 만들지 않는다: 질문·설명 요청 · 짧은 답·승인·고르기 · 지금 결과물의 지적·고침 · 이미 있는 이슈의 일 · 결과물이 안 남는 작은 조작.",
        "· 네가 찾은 일과 자리가 애매한 일은 이 폴더 Mindshare 방식(--derived · --ask)을 따른다. 이 추적기 도구(issue_new 등)는 여기서 쓰지 않는다.",
    ])


def flag_text(pre, why):
    return (HEAD + " 이번 말은 새 결과물을 맡기는 말로 보인다(알아본 까닭: %s). 맞으면 묻지 말고 이 턴에 하위 이슈를 만들고 답 끝에 "
            "한 줄로 알린다: %s (Bash). 메인에 link 만 하면 창에 안 보이고 턴 끝 확인도 채워지지 않는다. "
            "질문·고침·이미 있는 이슈의 일이면 만들지 않는다." % (why or "-", cmd_text(pre)))


def block_text(pre, why):
    return ("[이슈 추적기 · 턴 끝 확인] 이 세션에서 받은 사용자 말(알아본 까닭: %s)이 새 결과물을 맡기는 말로 보였는데, 그 말 뒤 "
            "Mindshare 장부에 새 이슈가 없습니다(그 뒤에 덧붙인 말이 있어도 그 말을 봅니다). 새 결과물이 맞으면 지금 %s 로 하위 이슈를 만들고 답 끝에 한 줄로 알린 뒤 끝내십시오. "
            "add 로 만들면 Mindshare 가 이 말을 새 이슈에 이어 주어 Mindshare 의 연결 확인도 함께 풀립니다(안 이어졌으면 link <새 번호>). "
            "Mindshare 안내대로 메인에 link 만 하면 이 확인은 채워지지 않습니다. 질문·고침·이미 있는 이슈의 일이면 만들지 말고 "
            "그대로 끝내면 됩니다. 이 말로는 이번 한 번만 막습니다." % (why or "-", cmd_text(pre)))


def move_text(pre):
    """그 폴더에서 이미 있는 이슈를 옮기는 명령(Mindshare move · 맨 위로는 split · 플러그인은 장부에 쓰지 않는다)."""
    if pre:
        return "%s move <번호> --under <새 부모>" % pre, "같은 앞부분에 split <번호>"
    return "그 폴더 Mindshare 의 move <번호> --under <새 부모>", "그 폴더 Mindshare 의 split <번호>"


def _organize_how(pre):
    move, split = move_text(pre)
    return ("정리 안: 메인별로 묶어 옮길 이슈만 한 줄씩(번호 · 짧은 제목 · 지금 자리 → 새 자리) · 그대로인 것은 수만 · 메시지 하나로 "
            "한 번. 사용자에게 이슈를 하나씩 묻거나 메인 · 서브를 되묻지 않는다. 「좋아」(또는 고칠 곳만 말함) 뒤에만 한 명령씩 옮긴다: "
            "%s (Bash · 맨 위로는 파생 하위만 %s) · 옮기면 번호가 바뀌니 명령이 돌려준 새 번호로 다음 명령을 고친다. 그 전에는 옮기지 "
            "않는다. 이 추적기 도구(issue_organize)는 여기서 쓰지 않는다." % (move, split))


def organize_text(pre):
    """「이슈 정리해 줘」류 말에 콕 집는 한 줄(이 폴더 장부가 정본 · 정리는 Mindshare 명령으로 · 2026-12-09)."""
    return (HEAD + " 이번 말은 이미 있는 이슈의 정리를 청하는 말로 보인다. 맞으면 issue_list 로 열린 일 전체를 보고 "
            + _organize_how(pre))


def nudge_text(pre, n):
    """부모 없는 열린 메인이 쌓였을 때 한 번(organize.ms_take 가 언제인지 정한다)."""
    return (HEAD.rstrip("]") + " · 정리 제안] 이 폴더 Mindshare 장부에 부모 없는 열린 메인이 %d개입니다. 이번 답에서 사용자 말에 먼저 "
            "답한 뒤, 답 끝에 issue_list 로 열린 일 전체를 보고 묶을 것이 있으면 정리 안을 한 번 보여 준다(묶을 것이 없으면 아무 말도 "
            "하지 않는다). " % n + _organize_how(pre))


def open_mains(conn):
    """그 폴더 Mindshare 장부의 부모 없는 열린 이슈 번호(읽기만) · 못 읽으면 None(제안하지 않음)."""
    try:
        import datetime as _dt
        from connectors import mindshare_ledger as ML
        res = ML.read(conn.get("cfg") or {}, _dt.date.today().isoformat())
    except Exception:  # noqa: BLE001
        return None
    if res.get("warnings"):
        return None
    return sorted(r["key"] for r in res.get("records") or [] if not r.get("closed") and r.get("parent") is None)


def how_text(folder):
    """이 추적기 도구를 거절할 때·연결 안내에 쓰는 「그 폴더에서는 이렇게 만든다」(connected.how_text 가 부름)."""
    return ("그 폴더의 Mindshare 명령으로 만듭니다(Bash): %s(새 메인이면 --parent 대신 --main). 메인에 link 로 붙이기만 하면 "
            "창에 줄이 안 생깁니다" % cmd_text(front(folder)))


# ─── 기다리는 말(세션마다 한 파일) ─────────────────────────────
def _path(data_dir, session_id):
    return os.path.join(data_dir, DIR, hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:16] + ".json")


def _drop(path):
    try:
        os.unlink(path)
    except OSError:
        pass


def _sweep(data_dir, now):
    d = os.path.join(data_dir, DIR)
    try:
        names = os.listdir(d)
    except OSError:
        return
    for n in names:
        if not _NAME.match(n):
            continue
        p = os.path.join(d, n)
        try:
            if now - os.path.getmtime(p) > EXPIRE_SEC:
                os.unlink(p)
        except OSError:
            pass


def _since(at):
    return at.astimezone(dt.timezone.utc).isoformat(timespec="microseconds")


def on_prompt(data_dir, folder, conn, prompt, session_id, at):
    """사람 말 하나(Mindshare 폴더) → (새 일로 보이나, 까닭, 명령 앞부분). 새 일이면 기다리는 말로 적는다(앞 것이 있으면 이 말로 바꿈).
    새 일이 아닌 말은 앞 기다림을 지우지 않는다 — 사용자가 턴 도중 「잠깐만」 같은 말을 덧붙이면 앞 판은 앞 말의 기다림을 지워
    그 턴 확인이 통째로 빠졌다(반증 2026-12-04 · PMCC issue_slot 은 새 말마다 지우지만 여기는 목적이 「놓치지 않기」라서 다르게 둔다).
    기다림이 풀리는 것은 턴 끝뿐이다(새 이슈가 생김 · 한 번 막은 뒤 다시 끝냄 · 장부를 못 읽음)와 이틀 지남."""
    import new_work as NW
    import registry
    flagged, why = NW.looks_like_new_work(prompt)
    pre = front(folder)
    if not isinstance(session_id, str) or not session_id:
        return flagged, why, pre
    path = _path(data_dir, session_id)
    if flagged:
        registry.write_json(path, {"v": 1, "since": _since(at), "why": why, "status": "open",
                                   "db": (conn.get("cfg") or {}).get("db"), "front": pre})
    _sweep(data_dir, time.time())
    return flagged, why, pre


def on_stop(data_dir, payload):
    """Stop → 막는 출력({"decision": "block", "reason": …}) 또는 None. 기다리는 말이 없으면 파일 하나 있나만 보고 돌아간다."""
    sid = payload.get("session_id")
    if not isinstance(sid, str) or not sid:
        return None
    path = _path(data_dir, sid)
    if not os.path.exists(path):
        return None
    import registry
    from connectors import mindshare_ledger as ML
    p = registry.read_json(path, {})
    if not isinstance(p.get("since"), str) or not isinstance(p.get("db"), str):
        _drop(path)                                # 깨진 기다림: 막지 않고 지운다
        return None
    made = ML.made_since(p.get("db"), p["since"])
    if made is None or made:                       # 못 읽음(막지 않음) · 말 뒤에 새 이슈가 생김
        _drop(path)
        return None
    if p.get("status") == "blocked" or payload.get("stop_hook_active") is True:
        _drop(path)                                # 두 번째 끝내기는 지나간다
        return None
    p["status"] = "blocked"
    registry.write_json(path, p)
    return {"decision": "block", "reason": block_text(p.get("front"), p.get("why"))}
