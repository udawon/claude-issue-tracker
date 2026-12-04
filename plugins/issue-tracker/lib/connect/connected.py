"""connected: 연결한 곳(PM 이슈 파일 · Mindshare · md 이슈 폴더 · 할 일 파일 · GitHub)의 이슈를 읽어 한 규칙(judge)으로
판정한다. 첫 줄 잊힘 알림 · /issue-tracker:issues 보기 · 연결된 폴더의 안내 글과 거절 글이 여기서 나온다.

크리티컬 수리(2026-11-30): 전에는 연결한 폴더의 이슈가 맥 이슈 창에서만 보였다. 팀원에게는 그 창이 없다.

GitHub 은 세션 시작에서 네트워크를 쓰지 않는다. 받아 둔 사본(<기록 자리>/remote/github-<번호>.json · 600)으로 알리고,
사본이 오래됐으면 뒤에서 새로 받는다(maybe_refresh → 이 파일을 따로 띄움 · gh 한 번에 FETCH_TIMEOUT 초 · 모두 TOTAL_LIMIT 초).
받기에 실패하면 옛 사본을 그대로 두고 시도한 시각과 까닭(로그인 안 됨 · 접근 못 함 · 네트워크 등 · gh 가 알려 준 만큼)만 남긴다
(TRY_COOLDOWN 동안 다시 안 함). 사본이 없으면 「아직 못 받음」, 마지막 받기가 안 됐으면 그 까닭을 한 마디 붙인다.
사본에는 그 저장소 이슈의 번호 · 제목 · 상태 · 날짜 · 부모 · 막힘만 들어간다(본문은 안 넣음).
표준 라이브러리만 · 3.9.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import bigtree as BT  # noqa: E402
import judge as J  # noqa: E402
import payload as PL  # noqa: E402
import registry  # noqa: E402
from connectors import KINDS, LABELS, github_issues  # noqa: E402

QUIET_KINDS = ("pmcc_files", "mindshare_ledger")   # 맡은 폴더: 그 세션은 사람 화면 글 없음 · 다른 폴더 첫 줄에도 안 섞음(읽지도 않음) · 보기(청할 때)에만
#   (Mindshare 폴더만 0.8.0 부터 Claude 에게 짧은 규칙과 턴 끝 확인 · ms_turn)
REMOTE_DIR = "remote"
REFRESH_AGE = 300            # 사본이 이보다 오래되면 뒤에서 새로 받는다(창 입구의 GitHub 간격과 같음)
TRY_COOLDOWN = 120           # 받기를 시도한 뒤 이 동안은 다시 띄우지 않는다(실패해도 세션마다 두드리지 않게)
LOCK_AGE = 120               # 이보다 오래된 받기 표시는 죽은 것으로 본다
FETCH_TIMEOUT = 20           # gh 한 번
TOTAL_LIMIT = 60             # 뒤에서 받는 일 전체
LIST_LIMIT = 15
WHY_TEXT = {"login": "gh 로그인 안 됨 · 터미널에서 gh auth login", "access": "저장소에 접근 못 함",
            "network": "네트워크 연결 안 됨", "limit": "GitHub 사용 한도 넘음", "slow": "시간 안에 답 없음",
            "nogh": "gh 명령 없음", "shape": "받은 내용 모양이 다름"}
NET_WORDS = ("dial tcp", "no such host", "error connecting to", "connection refused", "network is unreachable",
             "i/o timeout", "tls handshake timeout", "could not resolve host", "connection reset", "proxyconnect")


class GhFailed(OSError):
    """gh 가 0 이 아닌 값으로 끝났다(rc · 표준 오류 앞부분)."""

    def __init__(self, rc, err):
        super().__init__("gh rc=%s" % rc)
        self.rc, self.err = rc, err or ""


def gh_why(exc):
    """받기가 안 된 까닭 → (짧은 낱말, gh 종료 코드 또는 None). gh 가 알려 준 만큼만 가른다(모르면 other)."""
    if isinstance(exc, subprocess.TimeoutExpired):
        return "slow", None
    if isinstance(exc, FileNotFoundError):
        return "nogh", None
    if isinstance(exc, ValueError):
        return "shape", None
    if not isinstance(exc, GhFailed):
        return "other", None
    err = exc.err.lower()
    if exc.rc == 4 or "gh auth login" in err or "http 401" in err or "bad credentials" in err:
        return "login", exc.rc
    if "rate limit" in err:
        return "limit", exc.rc
    if "could not resolve to a repository" in err or "http 404" in err or "http 403" in err \
            or "resource not accessible" in err or "saml" in err:
        return "access", exc.rc
    if any(w in err for w in NET_WORDS):
        return "network", exc.rc
    return "other", exc.rc


def why_text(rec):
    """시도 기록(.try) → 사용자에게 보일 까닭 한 마디 또는 None(마지막 받기가 됐거나 아직 안 해 봄)."""
    code = rec.get("why") if isinstance(rec, dict) else None
    if not code:
        return None
    if code in WHY_TEXT:
        return WHY_TEXT[code]
    rc = rec.get("rc")
    return "까닭 모름(gh 종료 코드 %s)" % rc if isinstance(rc, int) else "까닭 모름"


# ─── 자리 ──────────────────────────────────────────────────────
def _sid(cfg):
    return hashlib.sha256(("github|%s" % cfg.get("repo")).encode("utf-8")).hexdigest()[:12]


def cache_path(data_dir, cfg):
    return os.path.join(data_dir, REMOTE_DIR, "github-%s.json" % _sid(cfg))


def try_path(data_dir, cfg):
    return os.path.join(data_dir, REMOTE_DIR, "github-%s.try" % _sid(cfg))


def lock_path(data_dir):
    return os.path.join(data_dir, REMOTE_DIR, ".refresh.lock")


def read_cache(data_dir, cfg):
    c = registry.read_json(cache_path(data_dir, cfg), {})
    if isinstance(c.get("records"), list) and isinstance(c.get("at"), (int, float)):
        return c
    return None


def _age(path, now):
    try:
        return now - os.path.getmtime(path)
    except OSError:
        return None


# ─── 읽기와 판정 ───────────────────────────────────────────────
def _connections(data_dir):
    for key, conn in registry.load(data_dir)["folders"].items():
        if isinstance(conn, dict) and conn.get("kind") in KINDS and conn.get("kind") != "plugin_store" \
                and conn.get("how") != "pending":
            yield key, conn


def groups(data_dir, today, only_key=None, skip_quiet=False):
    """연결한 폴더마다 {key, name, kind, label, quiet, cfg, items[열린 이슈 · 판정 포함], stamp, missing, why}.
    skip_quiet: 맡은 폴더(QUIET_KINDS)는 읽지도 내지도 않는다(첫 줄 알림용 · 그 폴더는 첫 줄에 안 섞으므로 읽는 시간만 든다).
    읽다가 무엇이 깨져도 그 폴더만 빈 목록으로 둔다(세션 시작을 막지 않는다)."""
    out = []
    for key, conn in sorted(_connections(data_dir), key=lambda kv: (str(kv[1].get("name")), kv[0])):
        if only_key and key != only_key:
            continue
        kind, cfg = conn["kind"], conn.get("cfg") or {}
        if skip_quiet and kind in QUIET_KINDS:
            continue
        g = {"key": key, "name": conn.get("name") or "?", "kind": kind, "label": LABELS.get(kind, kind),
             "quiet": kind in QUIET_KINDS, "cfg": cfg, "items": [], "stamp": None, "missing": False, "why": None}
        try:
            if kind == "github_issues":
                c = read_cache(data_dir, cfg)
                tried = registry.read_json(try_path(data_dir, cfg), {})
                if c is None or (isinstance(tried.get("at"), (int, float)) and tried["at"] >= c["at"]):
                    g["why"] = why_text(tried)      # 마지막 받기가 사본보다 뒤이고 안 됐을 때만
                if c is None:
                    g["missing"] = True
                    out.append(g)
                    continue
                g["stamp"], recs = c["at"], c["records"]
            else:
                recs = (KINDS[kind].read(cfg, today) or {}).get("records") or []
            p = PL.build(recs, today, {"kind": kind}, "", None, None)
        except Exception:  # noqa: BLE001 — 한 곳이 깨져도 나머지는 보인다
            out.append(g)
            continue
        fill_items(g, p)
        out.append(g)
    return out


def fill_items(g, p):
    """열린 이슈(g["items"] · 첫 줄 알림·머리 수가 읽음 · 그대로)와 큰 나무 보기 조각(g["big"] · 보기에서만 씀)을 채운다.
    잊힌 이슈가 든 큰 나무(메인 포함 이슈가 bigtree.BIG_TREE 보다 많음 · bigtree.folds_list)는 이슈 창과 같은 규칙 함수(bigtree)로: 같은 상태 더미는 보기에서 한 줄 ·
    잊힌 것이 있으면 「X 메인에 잊혀진 a · 잊혀져가는 b: X-3 포함 58 · …」 한 줄(2026-12-02 결정 「추천 조합」을 창이 못 뜨는 화면의 글 목록에도).
    큰 나무 조각이 깨져도 목록은 지금처럼 다 나온다."""
    g.setdefault("items", [])
    g["big"] = {"strips": [], "piles": [], "hidden": set()}
    for t in p["trees"]:
        for n in t["nodes"]:
            if n["state"] != J.ST_DONE:
                g["items"].append(n)
        if not BT.folds_list(len(t["nodes"]), sum(1 for n in t["nodes"] if n["state"] in BT.FORGOTTEN)):
            continue
        try:
            P = BT.prep(t["nodes"])
            sp = BT.strip(P, P["root"]["id"], BT.group_kids(P, P["root"]["id"], True), code_of=lambda c: c or "")
            if sp["total"]:
                g["big"]["strips"].append("%s 메인에 %s" % (t["nodes"][0].get("code") or "", BT.strip_text(sp)))
            piles, hidden = BT.hidden_by_piles(P)
            g["big"]["hidden"] |= hidden
            for parent, it in piles:
                if it["state"] == J.ST_DONE:
                    continue
                days = it["dmax"] if it["dmax"] is not None else 0
                g["big"]["piles"].append({"pile": True, "state": it["state"], "days": days, "depth": parent.get("depth", 0) + 1,
                                          "_text": "%s 아래 %s · 같은 상태라 한 줄로" % (parent.get("code") or parent["id"], BT.summary(it))})
        except Exception:  # noqa: BLE001
            continue


def _stamp_text(at):
    return time.strftime("%m-%d %H:%M", time.localtime(at))


def _repo(g):
    return str(g["cfg"].get("repo") or "?")


def _order(n):
    rank = {J.ST_GONE: 0, J.ST_FADING: 1, J.ST_HOLD: 2, J.ST_RUN: 3}.get(n["state"], 4)
    return (rank, -n["days"] if rank < 2 else 0)


def _title(n):
    return ("%s " % n["code"] if n.get("code") else "") + (n.get("title") or "")[:24]


def notice_items(gs):
    """첫 줄 알림에 섞을 잊혀진·잊혀져가는 이슈들 → [{text, state, days}].
    맡은 폴더(PM 이슈 파일·Mindshare)는 뺀다(PM 결정 2026-11-30): 그 체계가 자기 자리에서 알린다. 섞으면 같은 잊힘이
    두 군데서 울리고 이 추적기 자기 이슈가 「외 N」 뒤로 밀린다. 보기(청할 때)에는 남긴다."""
    out = []
    for g in gs:
        if g["quiet"]:
            continue
        for n in g["items"]:
            if n["state"] in J.FORGOTTEN:
                out.append({"text": "%s: %s" % (g["name"], _title(n)), "state": n["state"], "days": n["days"]})
    return out


def _copy_text(g):
    """GitHub 사본 상태 한 마디: 「사본 11-28 10:00 기준」 · 「아직 못 받음」 · 마지막 받기가 안 됐으면 그 까닭을 붙인다."""
    why = g.get("why")
    if g["missing"]:
        return "아직 못 받음(%s)" % why if why else "아직 못 받음"
    base = "사본 %s 기준" % _stamp_text(g["stamp"])
    return "%s(새로 받지 못함: %s)" % (base, why) if why else base


def notice_tail(gs):
    """GitHub 사본이 몇 시각 기준인지(없으면 아직 못 받음 · 받기가 안 됐으면 까닭) — 첫 줄 끝에 붙인다."""
    bits = []
    for g in gs:
        if g["kind"] == "github_issues":
            bits.append("GitHub %s %s" % (_repo(g), _copy_text(g)))
    return " · ".join(bits)


def notice_tail_alone(gs):
    """받아 둔 사본이 없는 GitHub 연결이 있으면 잊힌 이슈가 없어도 그 한 줄은 알린다(조용하면 「다 괜찮다」로 읽힌다)."""
    return any(g["kind"] == "github_issues" and g["missing"] for g in gs)


def _head(g):
    forg = [n for n in g["items"] if n["state"] in J.FORGOTTEN]
    gone = sum(1 for n in forg if n["state"] == J.ST_GONE)
    parts = ["진행 중인 이슈 %d" % len(g["items"])]
    if gone:
        parts.append("%s %d" % (J.ST_GONE, gone))
    if len(forg) - gone:
        parts.append("%s %d" % (J.ST_FADING, len(forg) - gone))
    where = "[%s · %s]" % (g["name"], g["label"] + (" " + _repo(g) if g["kind"] == "github_issues" else ""))
    if g["kind"] == "github_issues":
        if g["missing"]:
            return "%s %s" % (where, _copy_text(g) if g.get("why") else "아직 못 받음(다음 세션부터 보입니다)")
        parts.insert(0, _copy_text(g))
    return "%s %s" % (where, " · ".join(parts))


def _label(n):
    return "%s %d일" % (n["state"], n["days"]) if n["state"] in J.FORGOTTEN else n["state"]


def block(g, show_all=False):
    lines = [_head(g)]
    big = g.get("big") or {}
    lines.extend("  " + s for s in big.get("strips") or [])
    items = g["items"]
    if not show_all and big.get("piles"):          # 큰 나무 같은 상태 더미는 한 줄로(「모두」면 다 편다)
        items = [n for n in items if n.get("id") not in big["hidden"]] + big["piles"]
    items = sorted(items, key=_order)
    shown = items if show_all else items[:LIST_LIMIT]
    for n in shown:
        if n.get("pile"):
            lines.append("  %s%s" % ("  " * min(n.get("depth") or 0, 2), n["_text"]))
            continue
        lines.append("  %s%s  %s" % ("  " * min(n.get("depth") or 0, 2), _label(n), _title(n) if n.get("code") else n["title"]))
    if len(items) > len(shown):
        lines.append("  외 %d개 (/issue-tracker:issues all 로 전부)" % (len(items) - len(shown)))
    return lines


def view_lines(gs, here_key=None, show_all=False):
    """보기 끝에 붙일 「연결한 곳」. show_all 이면 모두, 아니면 이 폴더 것만 펴고 나머지는 수만(다른 폴더 제목은 청할 때만)."""
    if not gs:
        return []
    mine = [g for g in gs if show_all or g["key"] == here_key]
    rest = [g for g in gs if g not in mine]
    out = ["", "연결한 곳(처음 켤 때 고른 이슈 자리)"] if mine else [""]
    for g in mine:
        out.extend(block(g, show_all))
    if rest:
        forg = [n for g in rest for n in g["items"] if n["state"] in J.FORGOTTEN]
        gone = sum(1 for n in forg if n["state"] == J.ST_GONE)
        bits = (["%s %d" % (J.ST_GONE, gone)] if gone else []) + \
               (["%s %d" % (J.ST_FADING, len(forg) - gone)] if len(forg) - gone else [])
        out.append("연결된 다른 폴더 %d곳%s · 모두 보기: /issue-tracker:issues all"
                   % (len(rest), "".join(" · " + b for b in bits)))
    return out


# ─── 그 폴더에서 적는 법 ───────────────────────────────────────
def _rel(path, folder):
    try:
        r = os.path.relpath(path, folder)
    except ValueError:
        return path
    return path if r.startswith("..") else r


def where_text(conn, folder):
    kind, cfg = conn.get("kind"), conn.get("cfg") or {}
    if kind == "md_folder":
        return _rel(cfg.get("dir") or "", folder).rstrip("/") + "/"
    if kind == "todo_file":
        return _rel(cfg.get("file") or "", folder)
    if kind == "github_issues":
        return "GitHub %s" % (cfg.get("repo") or "?")
    if kind == "mindshare_ledger":
        return "Mindshare 장부"
    return "issues/"


def how_text(conn, folder):
    """이 폴더에서는 새 이슈를 어디에 어떻게 적는가(거절 글 · 세션 안내 · 연결 답에 같이 쓴다)."""
    kind, where = conn.get("kind"), where_text(conn, folder)
    if kind == "md_folder":
        return ("%s 에 md 파일 하나를 새로 만들어 맨 위 머리말(--- 두 줄 사이)에 title: 제목 · status: open 을 적습니다"
                "(서브면 parent: 부모 파일 이름). 끝나면 status: done 으로 바꿉니다" % where)
    if kind == "todo_file":
        return ("%s 에 「- [ ] 할 일」 한 줄을 더합니다. 그 일의 아래 일은 두 칸 들여 씁니다. 끝나면 [ ] 를 [x] 로 바꿉니다" % where)
    if kind == "github_issues":
        repo = (conn.get("cfg") or {}).get("repo") or "?"
        return ("GitHub 저장소 %s 의 이슈로 적습니다(gh issue create --repo %s 또는 GitHub 웹). 끝나면 그 이슈를 닫습니다"
                % (repo, repo))
    if kind == "mindshare_ledger":                 # 그 폴더 Mindshare 명령(훅 줄에서 뽑은 앞부분 + add --parent · 0.8.0 · ms_turn)
        try:
            import ms_turn
            return ms_turn.how_text(folder)
        except Exception:  # noqa: BLE001
            return "그 폴더의 Mindshare 방식으로 적습니다"
    return "그 폴더의 PM 방식(issues/ 의 PM 이슈 파일)으로 적습니다"


def folder_context(conn, folder, g):
    """연결된 폴더 세션에서 Claude 에게 넣는 글: 이슈가 어디 있는지 · 적는 법 · 이 폴더의 진행 중인 이슈."""
    label = LABELS.get(conn.get("kind"), conn.get("kind"))
    rows = sorted((g or {}).get("items") or [], key=_order)
    body = "; ".join("%s(%s)" % (_title(n) if n.get("code") else n["title"], _label(n)) for n in rows[:LIST_LIMIT])
    more = " 외 %d개" % (len(rows) - LIST_LIMIT) if len(rows) > LIST_LIMIT else ""
    if g and g.get("missing"):
        body = _copy_text(g)
    return ("[이슈 추적기] 이 폴더의 이슈는 「%s」(%s)에 있습니다(사용자가 처음 켤 때 연결함). 이 추적기 기록에는 만들거나 "
            "바꾸지 않습니다. 사용자가 이슈를 만들거나 끝내자고 하면: %s. 이 폴더의 진행 중인 이슈: %s%s"
            % (label, where_text(conn, folder), how_text(conn, folder), body or "없음", more))


# ─── GitHub 사본 새로 받기(뒤에서) ─────────────────────────────
def _github_conns(data_dir):
    seen = {}
    for _, conn in _connections(data_dir):
        if conn["kind"] == "github_issues" and (conn.get("cfg") or {}).get("repo"):
            seen[conn["cfg"]["repo"]] = conn["cfg"]
    return list(seen.values())


def _due(data_dir, cfg, now):
    c = read_cache(data_dir, cfg)
    if c is not None and now - c["at"] < REFRESH_AGE:
        return False
    t = _age(try_path(data_dir, cfg), now)
    return t is None or t >= TRY_COOLDOWN


def maybe_refresh(data_dir, now=None):
    """받을 때가 된 GitHub 사본이 있으면 뒤에서 받는 일을 띄우고 바로 돌아온다(기다리지 않는다) → 띄웠나."""
    now = time.time() if now is None else now
    due = [c for c in _github_conns(data_dir) if _due(data_dir, c, now)]
    if not due:
        return False
    la = _age(lock_path(data_dir), now)
    if la is not None and la < LOCK_AGE:
        return False
    subprocess.Popen([sys.executable, "-I", "-B", os.path.abspath(__file__), "--refresh", data_dir],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     close_fds=True, start_new_session=True)
    return True


def _run_gh(argv, timeout):
    r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                       stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise GhFailed(r.returncode, (r.stderr or "")[:400])
    return r.stdout


def refresh_all(data_dir, runner=None):
    """받을 때가 된 GitHub 사본을 차례로 받는다. 실패하면 옛 사본을 두고 시도한 시각과 까닭만 남긴다. → 받은 저장소 수."""
    import json
    runner = runner or _run_gh
    lock = lock_path(data_dir)
    os.makedirs(os.path.dirname(lock), mode=0o700, exist_ok=True)
    start = time.time()
    la = _age(lock, start)
    if la is not None and la >= LOCK_AGE:
        try:
            os.unlink(lock)
        except OSError:
            pass
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return 0
    os.close(fd)
    got = 0
    try:
        for cfg in _github_conns(data_dir):
            if time.time() - start > TOTAL_LIMIT:
                break
            if not _due(data_dir, cfg, time.time()):
                continue
            tried = {"at": time.time()}
            registry.write_json(try_path(data_dir, cfg), tried)
            try:
                text = runner(github_issues._argv(cfg["repo"]), FETCH_TIMEOUT)
                json.loads(text)
            except Exception as e:  # noqa: BLE001 — 네트워크·로그인·모양: 옛 사본 그대로 · 까닭만 남긴다(화면에 오류로 안 띄움)
                tried["why"], tried["rc"] = gh_why(e)
                registry.write_json(try_path(data_dir, cfg), tried)
                continue
            res = github_issues.read(cfg, time.strftime("%Y-%m-%d"), runner=lambda argv, t=text: t)
            registry.write_json(cache_path(data_dir, cfg), {"v": 1, "repo": cfg["repo"], "at": time.time(),
                                                            "records": res["records"], "warnings": res["warnings"]})
            got += 1
    finally:
        try:
            os.unlink(lock)
        except OSError:
            pass
    return got


if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "--refresh":
    try:
        refresh_all(sys.argv[2])
    except Exception:  # noqa: BLE001
        pass
