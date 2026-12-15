"""이슈 창 「지금 일하는 중」 — 연결 탭 번호(Mindshare AB-3 · 이 추적기 IT-12) 시험. lib/glow · connectors/mindshare_ledger · feed.py.

ISS-2026-12-03-tracker-active-glow(2026-12-15): Mindshare 탭 줄 번호(AB-3 꼴)를 훅이 이슈 번호로 못 알아봐 그 탭에서는 줄이 한 줄도
켜지지 않았다. 이름·문장·번호는 모두 지어낸 것이다(개인정보 없음). 시각은 지어낸 값(T0) 위에 더한다.

지킬 것:
  Cands*    번호 후보: -숫자 꼴(AB-3)은 어디서나 · 맨 두세 글자(AB)는 Mindshare 호출(머리 낱말 ms · …/ms · python -m mindshare.cli)의 인자
            자리(하위 명령 바로 뒤 · --옵션 바로 뒤)에서만 · 따옴표 안 · 주석 뒤 · heredoc 본문 · 맨 한 글자는 안 봄(검증 2026-12-15 표본 그대로)
  Known*    그 세션 폴더 연결 대상에 실제로 있는 번호만(낱말과 겹치는 DB · BY · DM 을 안 켠다) · 없는 낱말은 앞 이슈를 지우지 않는다
  Scope*    연결 탭 번호는 그 세션 폴더 탭에서만 켠다(PMCC 세션 글의 AB-3 · Mindshare 세션의 A-1 이 남의 탭 줄을 안 켠다)
  Ledger*   Mindshare 장부: 열린 결정(대기 · 24시간) = 답 기다림 · 도는 일꾼(시작함 · 살아 있음 기록 5분 안 · 6시간 안) = 뒤에서 작업 중
  Feed*     창 자료(meta.glow.rows)에 Mindshare 탭 줄이 실린다 · 다른 탭 점 수 · 실제 훅(연결 기억 + 장부로 번호 확인)
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
import subprocess
import sys
import unittest

import support  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
LIB = os.path.join(PLUGIN, "lib")
for _p in (LIB, os.path.join(LIB, "connect")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
HOOK = os.path.join(PLUGIN, "hooks", "hook.py")
FEED = os.path.join(LIB, "connect", "feed.py")
PY = sys.executable

import glow  # noqa: E402
import registry  # noqa: E402

T0 = 1796000000.0
SID, SID2 = "0b5e7c1a-0000-4000-8000-0000000000c1", "0b5e7c1a-0000-4000-8000-0000000000c2"
MSKEY, PMKEY = "m" * 16, "p" * 16
MS_PRE = '.venv/bin/ms --ledger "$HOME/.mindshare/book.sqlite"'
MS_FOLDER = (MSKEY, "Mindshare")
PM_FOLDER = (PMKEY, "PMCC")


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat()


def rec(data, event, p, at, folder=MS_FOLDER, known=(), session_id=SID, why="", proc=(4242, 77)):
    """훅 기록 함수 그대로 · 프로그램 번호 · 폴더 · 번호 확인은 바꿔 끼운다. 창 자료 입구(다른 프로세스)로 읽는 시험은 proc=(None, None)
    (지어낸 프로그램 번호는 그 프로세스에서 「사라짐」으로 보여 세션 전부 꺼진다)."""
    p = dict(p)
    p.setdefault("session_id", session_id)
    have = set(known)
    return glow.record(data, event, p, env={}, at=T0 + at, why=why, proc=lambda: proc, folder=lambda: folder,
                       bg=lambda: False, known=lambda toks: {t for t in toks if t in have})


def bash(data, at, command, stdout="", **kw):
    kw.setdefault("proc", (4242, 77))
    return rec(data, "PostToolUse", {"tool_name": "Bash", "tool_input": {"command": command, "description": "지어낸 설명"},
                                     "tool_response": {"stdout": stdout, "stderr": ""}}, at, **kw)


def view(data, at):
    return glow.view(data, env={}, now=T0 + at, alive=lambda pid, pst: True, stopped=lambda *a: False)


def local(data, at, key=MSKEY):
    return view(data, at)["local"].get(key, {})


# ─── 번호 후보 ──────────────────────────────────────────────────────
class CandsShape(unittest.TestCase):
    def test_dash_numbers_anywhere(self):
        self.assertEqual(glow.conn_cands("docs/brief-AB-3-초안.md 를 보고 CD-12-1 도 확인"), ["AB-3", "CD-12-1"])
        self.assertEqual(glow.conn_cands("IT-12 이어서 해 주세요"), ["IT-12"])

    def test_bare_letters_only_in_mindshare_argument_slots(self):
        cmd = MS_PRE + " link AB --current 2>&1 | tail -1"
        self.assertEqual(glow.conn_cands(cmd, cmd=True), ["AB"])
        self.assertEqual(glow.conn_cands(cmd), [], "명령이 아닌 글(답 · 사람 말 · 설명)에서는 맨 두 글자를 안 본다")
        self.assertEqual(glow.conn_cands("ms() { .venv/bin/ms \"$@\"; }; ms status EF 진행", cmd=True), ["EF"])
        self.assertEqual(glow.conn_cands("/opt/x/python -m mindshare.cli --project /x --ledger /y run CD --kind 보고서", cmd=True), ["CD"])
        self.assertEqual(glow.conn_cands(MS_PRE + " add 'x' --parent AB --slug y", cmd=True), ["AB"])

    def test_quoted_text_and_other_commands_never_give_bare_letters(self):
        self.assertEqual(glow.conn_cands(MS_PRE + ' add "월간 보고 DM 보내기" --parent AB --slug dm-send', cmd=True), ["AB"],
                         "따옴표 안(제목 · 메모 글)의 DM 은 번호가 아니다")
        self.assertEqual(glow.conn_cands('sqlite3 -readonly book.sqlite "select id from runs order by started_at"; echo ORDER BY',
                                         cmd=True), [], "Mindshare 명령이 아닌 칸의 ORDER BY")
        self.assertEqual(glow.conn_cands("git -C $M add mindshare/policy.py && git -C $M commit -q -m 'PQ 고침'", cmd=True), [])
        self.assertEqual(glow.conn_cands(MS_PRE + " note EF --text \"we will send DM to the team\"", cmd=True), ["EF"],
                         "따옴표 안에서 낱말 뒤에 온 DM 도 인자 자리가 아니다")
        self.assertEqual(glow.conn_cands(MS_PRE + " note EF --text 'please ask AB first'", cmd=True), ["EF"])

    def test_single_letters_and_global_names(self):
        self.assertEqual(glow.conn_cands(MS_PRE + " link A --current; echo A B", cmd=True), [], "맨 한 글자는 낱말과 못 가른다")
        self.assertIsNone(glow.first_ref("AB-1 작업 이어서 해줘"), "ISS 꼴 판단(어느 폴더에서나 같은 이름)은 그대로")
        self.assertTrue(glow.is_global("ISS-2026-12-03-tracker-active-glow"))
        self.assertFalse(glow.is_global("AB-3"))

    def test_ms_word_that_is_not_a_mindshare_call(self):
        """검증(2026-12-15) 표본 그대로: 명령 칸에 「ms」 낱말(밀리초 · 주석 · 따옴표 없는 글)만 있으면 뒤의 두세 대문자를 번호로 잡았다."""
        self.assertEqual(glow.conn_cands("echo took 30 ms in JS engine", cmd=True), [])
        self.assertEqual(glow.conn_cands("ms status # see JD", cmd=True), [], "주석 뒤")
        self.assertEqual(glow.conn_cands("ms list --status open JS", cmd=True), [], "옵션 값 뒤의 낱말은 인자 자리가 아니다")
        self.assertEqual(glow.conn_cands("cat <<'EOF' > note.txt\ntook 5 ms KA 처리\nEOF", cmd=True), [], "heredoc 본문")
        self.assertEqual(glow.conn_cands('echo "ms status AB"', cmd=True), [], "따옴표 안의 ms 호출 꼴")
        self.assertEqual(glow.conn_cands("ms link AB --current  # 나중에 --under JD 로 옮김", cmd=True), ["AB"], "주석 속 옵션 꼴")
        self.assertEqual(glow.conn_cands("cat <<'EOF' > memo.md\nms link JD 는 다음에\nEOF", cmd=True), [], "heredoc 본문의 ms 줄")
        self.assertEqual(glow.conn_cands(MS_PRE + ' note AB --text "이건 --under CD 로 옮길 것"', cmd=True), ["AB"],
                         "따옴표 안의 옵션 꼴은 인자 자리가 아니다")

    def test_real_mindshare_call_shapes_still_count(self):
        self.assertEqual(glow.conn_cands("cat <<'EOF' | .venv/bin/ms note AB --save\ntook 5 ms KA 처리\nEOF", cmd=True), ["AB"],
                         "heredoc 을 받는 ms 호출의 인자는 보고 본문은 안 본다")
        self.assertEqual(glow.conn_cands('out=$(ms ask AB "고를까요 (DM)?" --options x)', cmd=True), ["AB"], "명령 치환 안의 호출")
        self.assertEqual(glow.conn_cands("ms archive page AB --file x.md", cmd=True), ["AB"], "하위 명령의 하위 명령 한 단계")
        self.assertEqual(glow.conn_cands('ms add "점검(초안) 정리; 끝" --parent AB --slug w', cmd=True), ["AB"],
                         "따옴표 안의 ( ; 로 조각을 자르지 않는다")
        self.assertEqual(glow.conn_cands("(cd x; ms link AB)", cmd=True), ["AB"])
        self.assertEqual(glow.conn_cands("ms link none --current", cmd=True), [])

    def test_mindshare_add_answer_gives_the_new_number(self):
        self.assertEqual(glow.ms_added(MS_PRE + ' add "초안" --parent AB --slug draft', "AB-3 일을 등록했습니다: 초안\n열린 큰 일: AD"), "AB-3")
        self.assertEqual(glow.ms_added(MS_PRE + ' add "새 일" --main --slug new-main', "AC 일을 등록했습니다: 새 일"), "AC")
        self.assertIsNone(glow.ms_added("git -C $M add a.py && git commit -m x", "AC 일을 등록했습니다"), "git add 는 Mindshare add 가 아니다")
        self.assertIsNone(glow.ms_added(MS_PRE + " link AB --current", "AC 일을 등록했습니다"))


# ─── 세션 기록 → 그 탭 줄 ─────────────────────────────────────────────
class _Data(unittest.TestCase):
    def setUp(self):
        self.tmp = support.tmpdir("it-glowconn-", self)
        self.data = os.path.join(self.tmp, "data")


class KnownOnly(_Data):
    def test_mindshare_command_lights_that_number_in_that_tab(self):
        rec(self.data, "UserPromptSubmit", {"prompt": "보고서 맡겨 줘"}, 0)
        self.assertEqual(local(self.data, 1), {}, "번호가 아직 없으면 아무 줄도 안 켠다")
        bash(self.data, 2, MS_PRE + " link AB-3 --current", known={"AB-3"})
        self.assertEqual(local(self.data, 3), {"AB-3": "a"})
        self.assertEqual(view(self.data, 3)["refs"], {}, "연결 탭 번호는 어느 폴더에서나 켜는 칸(refs)에 안 들어간다")

    def test_question_at_turn_end_waits_on_that_number(self):
        rec(self.data, "UserPromptSubmit", {"prompt": "보고서 보여 줘"}, 0)
        bash(self.data, 2, MS_PRE + " run AB-3 --kind 보고서", known={"AB-3"})
        rec(self.data, "Stop", {"last_assistant_message": "초안 세 개가 나왔습니다.\n\n보시고 고르실 안을 말씀해 주세요."}, 5)
        self.assertEqual(local(self.data, 6), {"AB-3": "w"})
        rec(self.data, "UserPromptSubmit", {"prompt": "나 로 할게"}, 30)
        self.assertNotIn("w", local(self.data, 31).values(), "사람 새 말에 답 기다림은 꺼진다")

    def test_words_that_happen_to_be_ledger_numbers_do_not_light(self):
        rec(self.data, "UserPromptSubmit", {"prompt": "이어서"}, 0)
        bash(self.data, 2, MS_PRE + " link EF --current", known={"EF", "BY", "DM", "DB"})
        bash(self.data, 4, 'sqlite3 book.sqlite "select id from runs order by started_at" # BY', known={"EF", "BY", "DM", "DB"})
        bash(self.data, 6, MS_PRE + ' note EF --text "DM 보냄 · DB 표 확인"', known={"EF", "BY", "DM", "DB"})
        rec(self.data, "PostToolUse", {"tool_name": "Write", "tool_input": {"file_path": "/x/a.md", "content": "DB 표 · DM 문안"}},
            8, known={"EF", "BY", "DM", "DB"})
        self.assertEqual(local(self.data, 9), {"EF": "a"})

    def test_unknown_tokens_keep_the_current_issue(self):
        rec(self.data, "UserPromptSubmit", {"prompt": "이어서"}, 0)
        bash(self.data, 2, MS_PRE + " link AB-3 --current", known={"AB-3"})
        bash(self.data, 4, "iconv -f UTF-8 -t UTF-16 a.txt; echo F-60 H-5", known={"AB-3"})
        self.assertEqual(local(self.data, 5), {"AB-3": "a"}, "장부에 없는 -숫자 꼴(UTF-8 · F-60)은 지금 이슈를 안 바꾼다")

    def test_first_existing_number_wins_even_if_it_is_closed(self):
        rec(self.data, "UserPromptSubmit", {"prompt": "끝내 줘"}, 0)
        bash(self.data, 2, MS_PRE + ' close AB-2 --summary "다음 일은 AB-1 에서"', known={"AB-2", "AB-1"})
        self.assertEqual(local(self.data, 3), {"AB-2": "a"}, "close 한 이슈(AB-2)로 잡힌다 — 끝난 줄이라 창에서 안 켜지고, 글 속 AB-1 을 켜지 않는다")

    def test_mindshare_add_lights_the_new_issue(self):
        rec(self.data, "UserPromptSubmit", {"prompt": "월간 보고서 맡겨 줘"}, 0)
        bash(self.data, 2, MS_PRE + ' add "월간 보고서" --parent AB --slug monthly-report', "AB-3 일을 등록했습니다: 월간 보고서",
             known={"AB", "AB-3"})
        self.assertEqual(local(self.data, 3), {"AB-3": "a"}, "새로 만들고 바로 진행하는 이슈 줄이 켜진다")
        bash(self.data, 4, MS_PRE + ' add "다른 일" --parent AB --slug other', "AB-4 일을 등록했습니다: 다른 일", known={"AB"})
        self.assertEqual(local(self.data, 5), {"AB": "a"}, "답의 번호가 장부에 없으면(확인 못 함) 명령 인자 자리 번호로")

    def test_prompt_and_answer_text_need_dash_numbers(self):
        rec(self.data, "UserPromptSubmit", {"prompt": "AB 이어서 해 줘"}, 0, known={"AB"})
        self.assertEqual(local(self.data, 1), {}, "사람 말 속 맨 두 글자는 낱말과 못 가른다(「DM 보내 줘」)")
        rec(self.data, "UserPromptSubmit", {"prompt": "AB-1 작업 이어서 해줘"}, 2, known={"AB-1"})
        self.assertEqual(local(self.data, 3), {"AB-1": "a"})

    def test_ms_word_samples_keep_the_current_issue(self):
        rec(self.data, "UserPromptSubmit", {"prompt": "이어서"}, 0)
        known = {"AB", "JS", "JD", "KA"}
        bash(self.data, 2, MS_PRE + " link AB --current", known=known)
        for i, c in enumerate(("echo took 30 ms in JS engine", "ms status # see JD", "ms list --status open JS",
                               "cat <<'EOF' > note.txt\ntook 5 ms KA 처리\nEOF")):
            bash(self.data, 4 + i, c, known=known)
        self.assertEqual(local(self.data, 9), {"AB": "a"}, "장부에 있는 JS · JD · KA 라도 Mindshare 호출 인자가 아니면 안 옮긴다")

    def test_turn_end_question_names_its_own_number(self):
        rec(self.data, "UserPromptSubmit", {"prompt": "초안 두 벌 만들어 줘"}, 0)
        bash(self.data, 2, MS_PRE + " run AB-3 --kind 보고서", known={"AB-3", "AB-4"})
        rec(self.data, "Stop", {"last_assistant_message": "초안 두 벌이 나왔습니다.\n\nAB-4 쪽을 골라 주세요."}, 5, known={"AB-3", "AB-4"})
        self.assertEqual(local(self.data, 6), {"AB-4": "w"}, "차례 끝 답 속 첫 번호(AB-4)가 지금 이슈(AB-3)보다 앞선다")

    def test_agent_description_with_number_glows_in_background(self):
        rec(self.data, "UserPromptSubmit", {"prompt": "조사 맡겨 줘"}, 0)
        rec(self.data, "PostToolUse", {"tool_name": "Agent", "tool_input": {"description": "AB-3 자료 조사", "prompt": "지어낸 글",
                                                                            "run_in_background": True},
                                       "tool_response": {"isAsync": True, "status": "async_launched", "agentId": "a0b1c2d3e4f5a6b7"}},
            2, known={"AB-3"})
        rec(self.data, "Stop", {"last_assistant_message": "조사를 맡겼습니다."}, 3)
        self.assertEqual(local(self.data, 4), {"AB-3": "b"})


class ScopeByFolder(_Data):
    def test_pmcc_session_text_never_lights_a_mindshare_row(self):
        rec(self.data, "UserPromptSubmit", {"prompt": "Mindshare AB-3 줄 확인"}, 0, folder=PM_FOLDER)
        bash(self.data, 2, "grep -n AB-3 notes.md", folder=PM_FOLDER)
        v = view(self.data, 3)
        self.assertEqual(v["local"], {}, "PM 이슈 파일 폴더는 번호 확인 함수가 빈 집합 — AB-3 을 지금 이슈로 안 잡는다")
        self.assertEqual(v["refs"], {})

    def test_mindshare_number_lights_only_its_own_tab(self):
        rec(self.data, "UserPromptSubmit", {"prompt": "이어서"}, 0)
        bash(self.data, 2, MS_PRE + " link A-1 --current", known={"A-1"})
        v = view(self.data, 3)
        pm_tree = {"trees": [{"nodes": [{"id": "ISS-2026-12-15-x", "code": "A-1", "state": "진행"}]}]}
        ms_tree = {"trees": [{"nodes": [{"id": "A-1", "code": "A-1", "state": "진행"}]}]}
        self.assertEqual(glow.attach(v, pm_tree, [PMKEY, MSKEY], cur=PMKEY)["rows"], {},
                         "PMCC 탭의 자리 번호 A-1 줄은 Mindshare 세션의 A-1 로 안 켜진다")
        self.assertEqual(glow.attach(v, ms_tree, [MSKEY, PMKEY], cur=MSKEY)["rows"], {"A-1": "a"})
        self.assertEqual(glow.attach(v, pm_tree, [PMKEY, MSKEY], cur=PMKEY)["tabs"], {MSKEY: {"a": 1}}, "다른 탭 점 수에는 센다")

    def test_folder_unknown_session_lights_nothing(self):
        rec(self.data, "UserPromptSubmit", {"prompt": "이어서"}, 0, folder=(None, None))
        bash(self.data, 2, MS_PRE + " link AB-3 --current", folder=(None, None), known={"AB-3"})
        v = view(self.data, 3)
        self.assertEqual((v["local"], v["refs"]), ({}, {}))


# ─── 번호 확인(실제 연결 기억 · 장부) ─────────────────────────────────────
def make_ledger(path, now, issues=(), decisions=(), runs=(), old=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE issues(id TEXT PRIMARY KEY, parent_id TEXT, title TEXT, status TEXT, created_at TEXT, last_activity_at TEXT,
      closed_at TEXT, split_at TEXT);
    CREATE TABLE decisions(id TEXT PRIMARY KEY, issue_id TEXT, status TEXT, created_at TEXT, answered_at TEXT);
    """ + ("CREATE TABLE runs(id TEXT PRIMARY KEY, issue_id TEXT, started_at TEXT, ended_at TEXT);" if old else
           "CREATE TABLE runs(id TEXT PRIMARY KEY, issue_id TEXT, started_at TEXT, worker_started_at TEXT, ended_at TEXT, heartbeat_at TEXT);"))
    for i, (iid, parent, status) in enumerate(issues):
        c.execute("INSERT INTO issues VALUES (?,?,?,?,?,?,?,?)", (iid, parent, "지어낸 일 %d" % i, status, iso(now - 86400),
                                                                 iso(now - 60), iso(now - 60) if status in ("완료", "취소") else None, None))
    for i, (iid, status, age) in enumerate(decisions):
        c.execute("INSERT INTO decisions VALUES (?,?,?,?,?)", ("D%d" % i, iid, status, iso(now - age), None))
    for i, r in enumerate(runs):
        if old:
            c.execute("INSERT INTO runs VALUES (?,?,?,?)", ("R%d" % i, r[0], iso(now - r[1]), None))
        else:
            iid, started_ago, worker_started, ended, beat_ago = r
            c.execute("INSERT INTO runs VALUES (?,?,?,?,?,?)", ("R%d" % i, iid, iso(now - started_ago),
                                                               iso(now - started_ago + 1) if worker_started else None,
                                                               iso(now - 5) if ended else None, iso(now - beat_ago)))
    c.commit()
    c.close()
    return path


class FolderKnown(_Data):
    def test_mindshare_connection_checks_the_ledger(self):
        db = make_ledger(os.path.join(self.tmp, "ms", "book.sqlite"), T0, issues=[("AB", None, "대기"), ("AB-3", "AB", "대기"),
                                                                                ("AB-2", "AB", "완료")])
        root = os.path.join(self.tmp, "Mindshare")
        os.makedirs(root)
        registry.save_connection(self.data, root, {"kind": "mindshare_ledger", "cfg": {"db": db}, "how": "auto"})
        key = registry.folder_key(root)
        self.assertEqual(glow.folder_known(self.data, key, ["UTF-8", "AB-3", "AB-2", "BY"]), {"AB-3", "AB-2"})
        os.unlink(db)
        self.assertEqual(glow.folder_known(self.data, key, ["AB-3"]), set(), "장부를 못 열면 빈 집합(켜지 않는 쪽)")

    def test_plugin_store_folder_checks_it_numbers(self):
        os.makedirs(self.data)
        support.write(os.path.join(self.data, "issues.json"), json.dumps(
            {"v": 1, "seq": 13, "issues": {"12": {"n": 12, "code": "ISS-261215-x", "title": "x", "st": "진행", "proj": "app"}}}))
        self.assertEqual(glow.folder_known(self.data, "k" * 16, ["IT-12", "IT-13", "AB-3"]), {"IT-12"})

    def test_pm_files_folder_knows_no_connected_numbers(self):
        root = os.path.join(self.tmp, "PMCC")
        os.makedirs(root)
        registry.save_connection(self.data, root, {"kind": "pmcc_files", "cfg": {"root": root}, "how": "auto"})
        self.assertEqual(glow.folder_known(self.data, registry.folder_key(root), ["A-1", "AB-3"]), set())


class LedgerLive(_Data):
    def setUp(self):
        super().setUp()
        self.db = os.path.join(self.tmp, "ms", "book.sqlite")

    def live(self, now=T0):
        from connectors import mindshare_ledger as ML
        return ML.live({"db": self.db}, now, glow.WAIT_MAX, glow.RUN_QUIET, glow.AGENT_MAX)

    def test_open_decisions_are_waits(self):
        make_ledger(self.db, T0, decisions=[("AB-1", "대기", 3600), ("AD", "대기", 25 * 3600), ("EF", "보류", 60), ("PQ", "답변", 60)])
        self.assertEqual(self.live(), {"AB-1": "w"}, "열린 결정 24시간 안만 · 보류(사용자가 미룸) · 답변은 아님")

    def test_running_workers_glow_behind(self):
        make_ledger(self.db, T0, runs=[("AB-3", 600, True, False, 60),       # 도는 중 · 살아 있음 1분 전
                                       ("CD-1", 600, True, False, 400),      # 살아 있음 기록이 5분 넘게 없음(죽은 일꾼)
                                       ("EF-5", 600, False, False, 30),      # 자리 기다림(일꾼이 아직 시작 안 함)
                                       ("XY-1", 600, True, True, 30),        # 끝남
                                       ("RT", 7 * 3600, True, False, 30)])   # 6시간 넘음
        self.assertEqual(self.live(), {"AB-3": "b"})

    def test_wait_beats_worker_on_the_same_issue(self):
        make_ledger(self.db, T0, decisions=[("AB-3", "대기", 60)], runs=[("AB-3", 600, True, False, 60)])
        self.assertEqual(self.live(), {"AB-3": "w"})

    def test_times_without_zone_are_not_trusted(self):
        make_ledger(self.db, T0, decisions=[("AB-1", "대기", 3600)], runs=[("CD", 600, True, False, 60)])
        c = sqlite3.connect(self.db)
        naive = dt.datetime.fromtimestamp(T0 - 3600, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")
        c.execute("UPDATE decisions SET created_at=?", (naive,))
        c.execute("UPDATE runs SET heartbeat_at=?", (dt.datetime.fromtimestamp(T0 - 60, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),))
        c.commit()
        c.close()
        self.assertEqual(self.live(), {}, "시간대 없는 시각(Mindshare 는 늘 UTC 로 적음)은 믿지 않는다 — 이 컴퓨터 시간대로 읽으면 몇 시간 어긋난다")

    def test_old_or_broken_ledger_gives_nothing(self):
        make_ledger(self.db, T0, runs=[("AB-3", 60)], old=True)
        self.assertEqual(self.live(), {}, "살아 있음 칸이 없는 옛 장부는 일꾼 빛을 안 켠다")
        support.write(self.db, "sqlite 가 아님")
        self.assertEqual(self.live(), {})
        self.assertEqual(glow.folder_known(self.data, None, ["AB-3"]), set())


# ─── 창 자료 입구 · 실제 훅 ─────────────────────────────────────────────
def hook_env(data, **kw):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
    env.update({"ISSUE_TRACKER_DATA": data, "ISSUE_TRACKER_WINDOW": "0", "ISSUE_TRACKER_DESKTOP_DIR": "", "ISSUE_TRACKER_UPDATE_CHECK": "0"})
    env.update(kw)
    return env


def feed(data, root, now, *extra):
    r = subprocess.run([PY, "-I", "-B", FEED, "--data", data, "--root", root] + list(extra), capture_output=True, text=True,
                       encoding="utf-8", env=hook_env(data, ISSUE_TRACKER_NOW=iso(now)), timeout=60)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


class FeedMindshareTab(_Data):
    def setUp(self):
        super().setUp()
        self.root = os.path.join(self.tmp, "Mindshare")
        os.makedirs(self.root)
        self.db = make_ledger(os.path.join(self.tmp, "ms", "book.sqlite"), T0,
                              issues=[("AB", None, "대기"), ("AB-1", "AB", "대기"), ("AB-2", "AB", "완료"), ("AB-3", "AB", "대기"),
                                      ("CD", None, "대기")],
                              decisions=[("AB-1", "대기", 1200)], runs=[("CD", 300, True, False, 30)])
        registry.save_connection(self.data, self.root, {"kind": "mindshare_ledger", "cfg": {"db": self.db}, "how": "auto"})
        self.key = registry.folder_key(self.root)

    def test_rows_on_the_mindshare_tab(self):
        p0 = feed(self.data, self.root, T0)
        self.assertEqual(p0["meta"]["source"]["kind"], "mindshare_ledger")
        self.assertEqual(p0["meta"]["glow"]["rows"], {"AB-1": "w", "CD": "b"}, "장부 기록만으로도: 열린 결정 · 도는 일꾼")
        ms, nop = (self.key, "Mindshare"), (None, None)
        rec(self.data, "UserPromptSubmit", {"prompt": "보고서 맡겨 줘"}, -10, folder=ms, proc=nop)
        bash(self.data, -5, MS_PRE + " run AB-3 --kind 보고서", folder=ms, known={"AB-3"}, proc=nop)
        bash(self.data, -4, MS_PRE + " link AB-2 --current", folder=ms, known={"AB-2"}, session_id=SID2, proc=nop)
        rec(self.data, "UserPromptSubmit", {"prompt": "AB-3 줄 확인"}, -3, folder=PM_FOLDER, proc=nop,
            session_id="0b5e7c1a-0000-4000-8000-0000000000c3")
        p1 = feed(self.data, self.root, T0)
        self.assertEqual(p1["meta"]["glow"]["rows"], {"AB-1": "w", "CD": "b", "AB-3": "a"},
                         "그 탭 세션의 지금 이슈 · 끝난 AB-2 는 안 켬 · PMCC 세션 말 속 AB-3 은 이 탭에 안 섞임")
        self.assertNotEqual(p1["meta"]["sig"], p0["meta"]["sig"])
        self.assertEqual(p1["meta"]["glow"]["waits"], 1)
        self.assertNotIn('"sig"', json.dumps(p1["meta"]["glow"]))

    def test_other_tab_dot_counts_mindshare(self):
        other = os.path.join(self.tmp, "app")
        os.makedirs(other)
        follow = {"v": 1, "current": {"key": registry.folder_key(other), "name": "app", "at": T0},
                  "recent": [{"key": registry.folder_key(other), "name": "app", "at": T0},
                             {"key": self.key, "name": "Mindshare", "at": T0 - 5}]}
        support.write(os.path.join(self.data, "follow.json"), json.dumps(follow))
        ms, nop = (self.key, "Mindshare"), (None, None)
        bash(self.data, -5, MS_PRE + " run AB-3 --kind 보고서", folder=ms, known={"AB-3"}, proc=nop)
        bash(self.data, -4, MS_PRE + " link AB-2 --current", folder=ms, known={"AB-2"}, session_id=SID2, proc=nop)
        p = feed(self.data, other, T0)
        self.assertEqual(p["meta"]["source"]["folder_name"], "app")
        self.assertEqual(p["meta"]["glow"]["rows"], {})
        self.assertEqual(p["meta"]["glow"]["tabs"].get(self.key), {"w": 1, "b": 1, "a": 1},
                         "다른 탭 점: 열린 결정 · 도는 일꾼 · 작업 중(끝난 AB-2 는 안 셈)")

    def test_ledger_signals_stay_in_their_own_tab(self):
        """장부의 열린 결정 · 도는 일꾼은 그 Mindshare 탭에서만 — 모든 탭 공통 칸(refs)으로 새면 다른 탭의 같은 글자 줄이 켜진다."""
        import feed
        env = {"ISSUE_TRACKER_NOW": iso(T0)}
        pm = os.path.join(self.tmp, "PMCC")
        os.makedirs(pm)
        sel = {"key": registry.folder_key(pm), "src": {"kind": "pmcc_files", "cfg": {"root": pm}}, "recent": [{"key": self.key}]}
        v, _sig = feed.glow_view(self.data, sel, env)
        self.assertEqual(v["refs"], {}, "장부 신호는 모든 탭 공통 칸에 없다")
        self.assertEqual(v["local"].get(self.key), {"AB-1": "w", "CD": "b"})
        other = {"trees": [{"nodes": [{"id": "ISS-2026-12-15-x", "code": "AB-1", "state": "진행"},
                                      {"id": "ISS-2026-12-15-y", "code": "CD", "state": "진행"}]}]}
        g = glow.attach(v, other, [sel["key"], self.key], cur=sel["key"])
        self.assertEqual(g["rows"], {}, "다른 탭의 같은 글자 줄(자리 번호 AB-1 · CD)은 안 켠다")
        self.assertEqual(g["tabs"].get(self.key), {"w": 1, "b": 1}, "Mindshare 탭 점 수에는 센다")

    def test_real_hook_checks_numbers_through_connection_and_ledger(self):
        env = dict(CLAUDE_PROJECT_DIR=self.root)
        for ev, payload in (("UserPromptSubmit", {"session_id": SID, "prompt": "이어서", "cwd": self.root}),
                            ("PostToolUse", {"session_id": SID, "cwd": self.root, "tool_name": "Bash",
                                             "tool_input": {"command": "echo ORDER BY CD; " + MS_PRE + " link AB --current"},
                                             "tool_response": {"stdout": "", "stderr": ""}})):
            r = subprocess.run([PY, HOOK, ev], input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8",
                               env=hook_env(self.data, **env), timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)     # Mindshare 폴더 사람 말에는 그 폴더 규칙 한 줄이 나간다(ms_turn) — 빛은 출력 없음
        g = glow.load(self.data)
        s = list(g["sess"].values())[0]
        self.assertEqual((s["key"], s["cur"]), (self.key, "AB"), "실제 훅: 연결 기억(Mindshare) → 장부로 AB 확인 · 앞 칸(echo)의 CD 는 장부에 있어도 안 봄")


if __name__ == "__main__":
    unittest.main()
