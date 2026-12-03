"""registry: 폴더별 연결 기억(connections.json) · 폴더 열쇠 · 기록 폴더 · 다른 곳에 연결된 폴더의 쓰기 거절.

폴더 열쇠는 실제 경로의 sha256 앞 16자다. 신호 파일(follow.json)에는 경로를 안 남기고(이름·열쇠만),
연결 기억에는 그 대상을 다시 읽어야 하므로 대상 경로(cfg)가 들어간다. 권한 600 · 폴더 700 · 이 컴퓨터 안(README 「무엇을 남기나」).
기록 폴더는 lib/issues_core.resolve_data_dir 하나로 정한다. 훅·도구 서버·터미널 명령·창 입구가 같은 폴더를 쓰게
(시제품은 따로 짠 계산이 「가장 최근에 바뀐 기록」으로 가서 장터 설치본에서 다른 폴더를 볼 수 있었다).
표준 라이브러리만 · 3.9.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
_LIB = os.path.dirname(_HERE)
for _p in (_LIB, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import issues_core as ic  # noqa: E402
import oscompat  # noqa: E402  윈도우 바꿔 쓰기 다시 하기(2026-12-03)

CONN_NAME = "connections.json"


def folder_key(path: str) -> str:
    return hashlib.sha256(os.path.realpath(path).encode("utf-8")).hexdigest()[:16]


def folder_name(path: str) -> str:
    return os.path.basename(os.path.realpath(path).rstrip("/")) or "/"


def project_root(start: str) -> str:
    """위로 올라가며 이슈 체계의 뿌리를 찾는다: PM 표시(.pmcc/config.json) · PMCC 모양(command-center/ + issues/) ·
    .git 이 있는 폴더(거기서 멈춤). 아무것도 없으면 start 그대로."""
    d = os.path.realpath(start)
    for _ in range(64):
        if os.path.lexists(os.path.join(d, ".pmcc", "config.json")):
            return d
        if os.path.isdir(os.path.join(d, "command-center")) and os.path.isdir(os.path.join(d, "issues")):
            return d
        if os.path.exists(os.path.join(d, ".git")):
            return d
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    return os.path.realpath(start)


def resolve_data_dir(env=None) -> str:
    """기록 폴더 = lib/issues_core.resolve_data_dir 그대로(ISSUE_TRACKER_DATA → Claude Code 값 → 장터 설치본 자리에서 계산 → …)."""
    return ic.resolve_data_dir(env)


def read_json(path: str, default):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def write_json(path: str, data) -> None:
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, mode=0o700, exist_ok=True)
    try:
        os.chmod(folder, 0o700)
    except OSError:
        pass
    fd, tmp = tempfile.mkstemp(prefix=".ca.", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, sort_keys=True)
        os.chmod(tmp, 0o600)
        oscompat.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def load(data_dir: str) -> dict:
    db = read_json(os.path.join(data_dir, CONN_NAME), {})
    if not isinstance(db.get("folders"), dict):
        db = {"v": 1, "folders": {}}
    return db


def get_connection(data_dir: str, folder: str):
    return load(data_dir)["folders"].get(folder_key(folder))


def get_by_key(data_dir: str, key: str):
    return load(data_dir)["folders"].get(key)


def save_connection(data_dir: str, folder: str, conn: dict) -> dict:
    db = load(data_dir)
    rec = dict(conn)
    rec.setdefault("name", folder_name(folder))
    db["folders"][folder_key(folder)] = rec
    write_json(os.path.join(data_dir, CONN_NAME), db)
    return rec


def note_written(data_dir: str, *starts) -> bool:
    """이 추적기 기록에 이 폴더 이슈를 막 만들었다(도구 서버 · 터미널 명령). 그 폴더 카드가 답을 기다리는 중이면 표시(wrote)를 남겨
    다음 세션이 다시 묻지 않게 한다. 폴더 이름만 보던 판단은 같은 이름의 다른 폴더 이슈에도 걸렸다(재검증 발견 6).
    카드의 세션 번호가 비었으면(그 뒤 이 폴더에서 세션을 이어 엶) 표시를 남기지 않는다: 이어 연 세션은 카드를 못 본 세션이라 거기서
    만든 이슈로 폴더를 굳히면 카드가 영영 안 뜬다(반증 2026-12-01 ②)."""
    for s in starts:
        if not s:
            continue
        root = project_root(str(s))
        conn = get_connection(data_dir, root)
        if isinstance(conn, dict) and conn.get("how") == "pending" and isinstance(conn.get("pending"), dict):
            if conn["pending"].get("session") and not conn["pending"].get("wrote"):
                save_connection(data_dir, root, dict(conn, pending=dict(conn["pending"], wrote=True)))
            return True
    return False


def find(data_dir: str, start):
    """start 와 그 위 폴더 가운데 연결 기억이 있는 가장 가까운 폴더 → (그 폴더 경로, 열쇠, 연결) 또는 None.
    아래 폴더에서 불러도 같은 답이 나오게 위로 올라간다."""
    if not start:
        return None
    try:
        folders = load(data_dir)["folders"]
        d = os.path.realpath(str(start))
        for _ in range(64):
            c = folders.get(folder_key(d))
            if isinstance(c, dict):
                return d, folder_key(d), c
            up = os.path.dirname(d)
            if up == d:
                break
            d = up
    except (OSError, ValueError, TypeError):
        return None
    return None


def connected_here(data_dir: str, start):
    """start 가 이 추적기 기록이 아닌 다른 곳에 연결돼 있으면 (그 폴더 경로, 열쇠, 연결), 아니면 None."""
    f = find(data_dir, start)
    if f and f[2].get("kind") not in (None, "plugin_store") and f[2].get("how") != "pending":
        return f
    return None


def connected_label(data_dir: str, start):
    """start(또는 그 위 폴더)가 이 추적기 기록이 아닌 다른 곳에 연결돼 있으면 그곳 이름, 아니면 None."""
    f = connected_here(data_dir, start)
    if f:
        from connectors import LABELS
        return LABELS.get(f[2]["kind"], str(f[2]["kind"]))
    return None


def elsewhere_text(label: str, where: str = "", how: str = "") -> str:
    return ("이슈 추적기: 이 폴더의 이슈는 「%s」%s에 있습니다(처음 켤 때 연결함). 그래서 이 추적기 기록에는 만들거나 바꾸지 "
            "않습니다. 이 폴더에서는 이렇게 적습니다: %s. 이 추적기의 다른 길(터미널 명령 등)로 돌아가지 마십시오. "
            "보기는 됩니다(/issue-tracker:issues)."
            % (label, "(%s)" % where if where else "", how or "그곳의 방식으로 적습니다"))


def write_refusal(data_dir: str, *starts):
    """이 추적기 기록에 만들거나 바꾸면 안 되는 자리면 그 까닭 글, 아니면 None.
    ① PM 폴더(pmcc-core · issues_core.pm_refusal) ② 다른 곳(PM 이슈 파일 · Mindshare · md 폴더 · 할 일 파일 · GitHub)에 연결된 폴더.
    자리가 여럿(CLAUDE_PROJECT_DIR · 작업 폴더)이면 하나라도 걸리면 거절한다(막는 쪽). 훅 · 도구 서버 · 터미널 명령이 같이 쓴다."""
    r = ic.pm_refusal(*starts)
    if r:
        return r
    for s in starts:
        f = connected_here(data_dir, s)
        if f:
            import connected as CN
            from connectors import LABELS
            folder, _, conn = f
            return elsewhere_text(LABELS.get(conn["kind"], str(conn["kind"])), CN.where_text(conn, folder),
                                  CN.how_text(conn, folder))
    return None
