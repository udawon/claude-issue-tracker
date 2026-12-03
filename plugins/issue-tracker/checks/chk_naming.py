"""이슈 이름 시험 — 이 추적기 기록의 새 이슈는 ISS-YYMMDD-코드명(2026-12-01 원님 「그냥 B C D 순으로 가는거 말고 ISS-YYMMDD-코드명」).

지킬 것:
  NewNames      메인·서브·엑스트라 모두 ISS-YYMMDD-코드명 · 날짜는 이 맥 현지 날짜 · 계층은 부모 칸(이름에 안 넣음)
                같은 이름이면 끝에 -2, -3(폴더·부모가 달라도 · 건너뛴 이슈의 이름도 셈)
  NameRules     코드명 = 영어 소문자 낱말 2~4개를 붙임표로(첫 낱말은 글자로 시작 · 32자까지). 대소문자·밑줄·빈칸은 고쳐 받고,
                ISS-YYMMDD- 를 붙여 주면 떼고 오늘 날짜를 붙인다. 그 밖에 틀린 꼴은 거절(무엇이 틀렸는지 · 예시)
                코드명을 안 주면 제목의 영어 낱말 2개 이상으로 짓고, 못 지으면 거절(아무것도 안 씀)
  OldCodes      옛 글자 번호(A · A-1) 이슈는 그대로 읽고 바꾼다 · 옛 메인 밑 새 서브도 새 이름 · 새 이름은 글자 번호를 안 씀
  FindByName    전체 이름(대소문자 무시) · 코드명만(같은 이름이 하나일 때) · 여럿이면 후보를 알려 거절
  Detached      떼어 낸 이슈는 옛 부모 이름을 따로 적어 둔다(새 이름에서는 부모를 읽을 수 없다)
  DerivedWording 떼어 낸 이슈의 출처 표시는 늘 「<옛 부모>에서 파생」(2026-12-02 원님 「'~~에서 파생' 이거면 충분할거 같아」) ·
                모르면 「파생」 · 받침으로 조사를 고르는 코드가 남지 않음 · 글 화면 세 곳(보기 · Claude 목록 · 열린 이슈 줄)이 같은 문구 ·
                「떼어 냄」 글이 안 남음
  Entries       이슈를 만드는 길 넷(도구 · 터미널 명령 · 카드 「예」 · 연결 도구 「예」)이 모두 새 이름을 쓴다
                (기본값 = 옛 꼴은 시험·옛 자료용 · 제품 코드는 name= 을 반드시 준다)
  WindowNames   창: 목록·방사형은 코드명만 보이고(340 폭) · 마우스를 올리면 뜨는 풍선에 전체 이름 · 누르면 전체 이름을 복사
  ReservedNames 반증 V1(2026-12-01): 코드명이 안쪽 번호(it-5)·옛 글자 번호(a-1)·새 번호 머리(iss-261201-…) 꼴이면 찾기에서 다른
                이슈를 가리켜 엉뚱한 이슈가 바뀌었다. ① 그런 꼴은 만들 때 거절(대소문자 무관 · 제목에서 지을 때도 안 지음)
                ② 그래도 기록에 그런 이름이 있으면(손으로 고친 파일 등) 찾기가 둘 다 가리키므로 고르지 않고 거절(아무것도 안 바뀜)
"""
import ast
import datetime as dt
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "lib", "connect"))

import support as F  # noqa: E402
import issues_core as ic  # noqa: E402
import onboard  # noqa: E402

SERVER = os.path.join(PLUGIN, "mcp", "server.py")
CLI = os.path.join(PLUGIN, "bin", "issue-tracker")
HOOK = os.path.join(PLUGIN, "hooks", "hook.py")
HTML_FILE = os.path.join(PLUGIN, "window", "issue_window.html")
PY = sys.executable
OSASCRIPT = "/usr/bin/osascript"
AT = ic.parse_t("2026-12-01T03:00:00+00:00")


def day(at=AT):
    return ic.local_date(at).strftime("%y%m%d")


def base_env(data, **kw):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
    env.update({"ISSUE_TRACKER_DATA": data, "ISSUE_TRACKER_NOW": "2026-12-01T03:00:00+00:00",
                "ISSUE_TRACKER_AUTOALLOW": "0", "ISSUE_TRACKER_WINDOW": "0"})
    env.update(kw)
    return env


class NewNames(unittest.TestCase):
    def test_main_sub_and_extra_all_get_the_iss_date_name_form(self):
        db = ic.empty_db()
        a, _ = ic.new_issue(db, "로그인 오류 고치기", AT, proj="app", name="login-error-fix")
        s, _ = ic.new_issue(db, "오류 문구 다듬기", AT, parent=a["code"], name="error-copy")
        x, _ = ic.new_issue(db, "번역 확인", AT, parent=s["code"], name="copy-translation-check")
        self.assertEqual((a["code"], s["code"], x["code"]),
                         ("ISS-%s-login-error-fix" % day(), "ISS-%s-error-copy" % day(), "ISS-%s-copy-translation-check" % day()))
        self.assertEqual((s["pa"], x["pa"]), (a["n"], s["n"]))                      # 계층은 부모 칸
        self.assertEqual((db["roots"], a["kids"]), (0, 0))                           # 글자 번호 셈은 안 씀
        for k, it in db["issues"].items():
            self.assertTrue(ic.usable_issue(k, it), it)

    def test_same_name_on_the_same_day_gets_2_then_3_across_folders_and_parents(self):
        db = ic.empty_db()
        a, _ = ic.new_issue(db, "결제 화면 정리", AT, proj="app", name="pay-screen")
        b, _ = ic.new_issue(db, "결제 화면 정리(웹)", AT, proj="web", name="pay-screen")
        c, _ = ic.new_issue(db, "결제 화면 하위", AT, parent=a["code"], name="pay-screen")
        self.assertEqual([a["code"], b["code"], c["code"]],
                         ["ISS-%s-pay-screen" % day(), "ISS-%s-pay-screen-2" % day(), "ISS-%s-pay-screen-3" % day()])
        other_day = ic.parse_t("2026-12-05T03:00:00+00:00")
        d, _ = ic.new_issue(db, "다른 날 같은 이름", other_day, proj="app", name="pay-screen")
        self.assertEqual(d["code"], "ISS-%s-pay-screen" % day(other_day))       # 날짜가 다르면 이름도 다르다

    def test_names_held_by_skipped_issues_are_not_reused(self):
        d = F.tmpdir("it-name-", self)
        bad = {"n": 7, "code": "ISS-%s-pay-screen" % day(), "title": "모양이 틀린 이슈", "st": "모름"}
        F.write(os.path.join(d, "issues.json"), json.dumps({"v": 1, "seq": 7, "roots": 0, "issues": {"7": bad}}))
        st = ic.Store(d)
        with st.tx() as db:
            it, _ = ic.new_issue(db, "새 일", AT, proj="app", name="pay-screen")
        self.assertEqual(it["code"], "ISS-%s-pay-screen-2" % day())
        self.assertEqual(it["n"], 8)

    def test_the_date_is_this_macs_local_date(self):
        """밤 1시 30분(서울) = 그 전날 16시 30분(세계 표준시). 이름의 날짜는 이 맥 현지 날짜다."""
        tmp = F.tmpdir("it-name-tz-", self)
        call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "issue_new", "arguments": {"title": "밤에 만든 일", "name": "late-night-task"}}}
        got = {}
        for tz in ("Asia/Seoul", "UTC"):
            data = os.path.join(tmp, tz.replace("/", "-"))
            cwd = os.path.join(tmp, "work")
            os.makedirs(cwd, exist_ok=True)
            p = subprocess.run([PY, SERVER], input=json.dumps(call) + "\n", capture_output=True, text=True, encoding="utf-8", cwd=cwd,
                               env=base_env(data, TZ=F.tz_name(tz), ISSUE_TRACKER_NOW="2026-11-30T16:30:00+00:00"), timeout=30)
            got[tz] = json.loads(p.stdout.splitlines()[0])["result"]["content"][0]["text"]
        self.assertIn("ISS-261201-late-night-task", got["Asia/Seoul"])
        self.assertIn("ISS-261130-late-night-task", got["UTC"])


class NameRules(unittest.TestCase):
    def test_case_underscores_and_spaces_are_fixed_up(self):
        for raw, want in (("Login Error Fix", "login-error-fix"), ("login_error_fix", "login-error-fix"),
                          ("  login--fix  ", "login-fix"), ("q4-report-2026", "q4-report-2026"),
                          ("ISS-261130-login-fix", "login-fix"), ("iss-261130-Login-Fix", "login-fix")):
            self.assertEqual(ic.normalize_name(raw), want, raw)

    def test_a_given_full_name_gets_todays_date(self):
        db = ic.empty_db()
        it, _ = ic.new_issue(db, "로그인", AT, proj="app", name="ISS-251130-login-fix")
        self.assertEqual(it["code"], "ISS-%s-login-fix" % day())

    def test_wrong_shapes_are_refused_with_what_was_wrong_and_an_example(self):
        for raw in ("login", "a-b-c-d-e", "로그인-수정", "2fa-setup", "x" * 30 + "-yy", "", "-", "login-fix!"):
            with self.assertRaises(ic.TrackerError, msg=raw) as cm:
                ic.normalize_name(raw)
            self.assertIn("영어 소문자 낱말 2~4개", str(cm.exception), raw)
            self.assertIn("login-error-fix", str(cm.exception), raw)

    def test_refused_name_writes_nothing(self):
        d = F.tmpdir("it-name-", self)
        st = ic.Store(d)
        with self.assertRaises(ic.TrackerError):
            with st.tx() as db:
                ic.new_issue(db, "로그인 오류", AT, proj="app", name="로그인")
        self.assertFalse(os.path.exists(os.path.join(d, "issues.json")))

    def test_missing_name_comes_from_english_words_in_the_title_or_is_refused(self):
        db = ic.empty_db()
        it, _ = ic.new_issue(db, "Fix login bug 급함", AT, proj="app", name=None)
        self.assertEqual(it["code"], "ISS-%s-fix-login-bug" % day())
        it2, _ = ic.new_issue(db, "Stripe webhook retry handling setup docs", AT, proj="app", name=None)
        self.assertEqual(it2["code"], "ISS-%s-stripe-webhook-retry-handling" % day())     # 앞 낱말 4개까지
        for title in ("결제 화면 정리", "API 문서 정리"):
            with self.assertRaises(ic.TrackerError, msg=title) as cm:
                ic.new_issue(db, title, AT, proj="app", name=None)
            self.assertIn("name", str(cm.exception))

    def test_taking_up_the_same_open_issue_again_needs_no_name(self):
        db = ic.empty_db()
        a, _ = ic.new_issue(db, "결제 화면 정리", AT, proj="app", name="pay-screen")
        again, made = ic.new_issue(db, "결제 화면  정리", ic.parse_t("2026-12-03T03:00:00+00:00"), proj="app", name=None)
        self.assertEqual((again["code"], made), (a["code"], False))


class OldCodes(unittest.TestCase):
    def setUp(self):
        self.d = F.plugin_store(F.tmpdir("it-name-old-", self))       # 옛 기록: A · A-1 · A-2 · B
        self.st = ic.Store(self.d)

    def test_old_letter_codes_are_still_read_and_changed(self):
        db = self.st.load()
        self.assertEqual(sorted(i["code"] for i in db["issues"].values()), ["A", "A-1", "A-2", "B"])
        with self.st.tx() as db:
            ic.update_issue(db, "a-1", AT, status=ic.ST_RUN)
            ic.update_issue(db, "B", AT, title="다른 폴더 일 고침")
        db = self.st.load()
        self.assertEqual((ic.find(db, "A-1")["st"], ic.find(db, "B")["title"]), (ic.ST_RUN, "다른 폴더 일 고침"))

    def test_a_new_sub_under_an_old_main_uses_the_new_form(self):
        with self.st.tx() as db:
            s, _ = ic.new_issue(db, "새 서브", AT, parent="A", name="new-sub-task")
            m, _ = ic.new_issue(db, "새 메인", AT, proj="app", name="new-main-task")
        db = self.st.load()
        self.assertEqual((s["code"], s["pa"]), ("ISS-%s-new-sub-task" % day(), 1))
        self.assertEqual(m["code"], "ISS-%s-new-main-task" % day())
        self.assertEqual(db["roots"], 2)                                  # 옛 글자 셈은 그대로(C 를 쓰지 않음)
        self.assertEqual(ic.find(db, "A")["kids"], 2)

    def test_the_default_without_a_name_keyword_is_the_old_form_for_old_callers(self):
        """기본값(name 을 아예 안 줌)은 옛 꼴이다 — 시험·옛 자료용. 제품 코드는 name= 을 반드시 준다(Entries 가 지킴)."""
        db = ic.empty_db()
        a, _ = ic.new_issue(db, "옛 꼴", AT, proj="app")
        self.assertEqual(a["code"], "A")


class FindByName(unittest.TestCase):
    def setUp(self):
        self.db = ic.empty_db()
        self.a, _ = ic.new_issue(self.db, "로그인 오류", AT, proj="app", name="login-error-fix")
        self.b, _ = ic.new_issue(self.db, "결제", AT, proj="app", name="pay-screen")
        self.b2, _ = ic.new_issue(self.db, "결제 다음 날", ic.parse_t("2026-12-04T03:00:00+00:00"), proj="app",
                                  name="pay-screen")

    def test_full_name_in_any_case_and_name_only_when_it_is_the_only_one(self):
        for ref in (self.a["code"], self.a["code"].lower(), self.a["code"].upper(), "login-error-fix", "IT-%d" % self.a["n"]):
            self.assertIs(ic.find(self.db, ref), self.a, ref)

    def test_a_name_held_by_several_issues_is_refused_with_the_candidates(self):
        self.assertIsNone(ic.find(self.db, "pay-screen"))
        with self.assertRaises(ic.TrackerError) as cm:
            ic.update_issue(self.db, "pay-screen", AT, status=ic.ST_DONE)
        self.assertIn(self.b["code"], str(cm.exception))
        self.assertIn(self.b2["code"], str(cm.exception))
        self.assertEqual(self.b["st"], ic.ST_RUN)

    def test_parent_by_name_only(self):
        s, _ = ic.new_issue(self.db, "서브", AT, parent="login-error-fix", name="sub-by-name")
        self.assertEqual(s["pa"], self.a["n"])


class Detached(unittest.TestCase):
    def test_the_old_parents_name_is_kept_when_detaching(self):
        db = ic.empty_db()
        a, _ = ic.new_issue(db, "메인", AT, proj="p", name="main-work")
        s, _ = ic.new_issue(db, "미룬 서브", AT, parent=a["code"], later=True, name="later-sub", proj="p")   # 도구 서버처럼 폴더를 준다
        x, _ = ic.new_issue(db, "떼어 낼 서브", AT, parent=a["code"], name="detach-me", proj="p")
        ic.update_issue(db, x["code"], AT, detach=True)
        ic.update_issue(db, a["code"], AT, status=ic.ST_DONE, subs="detach")
        for it in (s, x):
            self.assertEqual(ic.detached_from(it), a["code"], it)
            self.assertIn("(%s에서 파생)" % a["code"], ic.model_list(db, AT, proj="p"))
            self.assertTrue(ic.usable_issue(str(it["n"]), it))
        node = ic.tree_json(db, AT, proj="p")["trees"]
        self.assertTrue(any(n.get("detached_from") == a["code"] for t in node for n in t["nodes"]))

    def test_old_detached_codes_still_read_their_parent_from_the_code(self):
        db = ic.empty_db()
        ic.new_issue(db, "옛 메인", AT, proj="p")
        s, _ = ic.new_issue(db, "옛 서브", AT, parent="A")
        ic.update_issue(db, "A-1", AT, detach=True)
        s.pop("dfrom", None)                                                   # 이 판 전에 떼어 낸 이슈(옛 칸 없음)
        self.assertEqual(ic.detached_from(s), "A")


class DerivedWording(unittest.TestCase):
    """2026-12-02 원님: 「떼어 낸 이슈의 경우 "파생"단어를 사용해줘」 → 같은 날 「생각해보니 '~~에서 파생' 이거면 충분할거 같아!」.
    그래서 옛 부모 이름 뒤에 늘 「에서 파생」(받침과 상관없음) · 모르면 「파생」. 앞서(4fe1dcd) 넣은 「로부터/으로부터」 고르기는 뺐다.
    표는 support.DERIVED_CASES 하나(창 시험 chk_name_rows 가 같은 표로 창의 derivedText 를 본다)."""

    def test_every_case_in_the_shared_table(self):
        got = [(name, ic.derived_text(name)) for name, _ in F.DERIVED_CASES]
        self.assertEqual(got, [(name, want) for name, want in F.DERIVED_CASES])

    def test_the_three_text_screens_say_derived_from(self):
        db = ic.empty_db()
        a, _ = ic.new_issue(db, "메인", AT, proj="p", name="disk-cleanup")
        x, _ = ic.new_issue(db, "떼어 낼 서브", AT, parent=a["code"], name="detach-me", proj="p")
        ic.update_issue(db, a["code"], AT, status=ic.ST_DONE, subs="detach")
        want = "(%s에서 파생)" % a["code"]
        for text in (ic.text_view(db, AT, show_all=True), ic.model_list(db, AT, proj="p"),
                     ic.open_list_text(db, AT, proj="p")):
            self.assertIn(want, text)
            self.assertNotIn("로부터", text)
            self.assertNotIn("떼어 냄", text)

    def test_no_code_that_picks_the_particle_by_the_final_sound_is_left(self):
        """받침으로 로/으로를 고르던 코드(파이썬 ro_josa · _word_ro · _syllables · 창 roJosa · jWord · jSyl)가 남지 않는다."""
        for gone in ("ro_josa", "_word_ro", "_syllables", "_LETTER_EURO"):
            self.assertFalse(hasattr(ic, gone), gone)
        with open(os.path.join(PLUGIN, "lib", "issues_core.py"), encoding="utf-8") as fh:
            py = fh.read()
        with open(os.path.join(PLUGIN, "window", "issue_window.html"), encoding="utf-8") as fh:
            html = fh.read()
        for word in ("로부터", "으로부터", "ro_josa", "roJosa"):
            self.assertNotIn(word, py, word)
        for word in ("로부터", "으로부터", "roJosa", "jWord", "jSyl", "JDIG"):
            self.assertNotIn(word, html, word)

    def test_choosing_detach_says_the_result_shows_as_derived(self):
        """닫을 때 고르는 「떼어 냄」은 동작 이름이라 그대로 · 결과가 「파생」으로 보인다는 것을 설명에 적는다(PM 지시)."""
        db = ic.empty_db()
        a, _ = ic.new_issue(db, "메인", AT, proj="p", name="main-work")
        ic.new_issue(db, "서브", AT, parent=a["code"], name="sub-work", proj="p")
        with self.assertRaises(ic.NeedsDecision) as cm:
            ic.update_issue(db, a["code"], AT, status=ic.ST_DONE)
        self.assertIn("떼어 냄", str(cm.exception))
        self.assertIn("에서 파생", str(cm.exception))
        self.assertIn("에서 파생", onboard.WAY)
        for text in (str(cm.exception), onboard.WAY):
            self.assertNotIn("로부터", text)


class TextViews(unittest.TestCase):
    def test_long_names_are_never_cut_in_the_list_and_the_title_still_shows(self):
        db = ic.empty_db()
        a, _ = ic.new_issue(db, "아주 긴 제목을 가진 메인 이슈 하나를 만들어 봅니다", AT, proj="p",
                            name="quarterly-revenue-report-draft")
        s, _ = ic.new_issue(db, "서브의 제목도 꽤 길게 적어 봅니다 끝까지", AT, parent=a["code"],
                            name="appendix-chart-colors-check")
        x, _ = ic.new_issue(db, "엑스트라 제목", AT, parent=s["code"], name="legend-font-size-fix")
        view = ic.text_view(db, AT, proj="p")
        for it in (a, s, x):
            line = next(l for l in view.splitlines() if it["code"] in l)
            self.assertIn(it["title"][:6], line, line)


class Entries(unittest.TestCase):
    def test_product_code_always_passes_a_name_to_new_issue(self):
        """기본값(옛 꼴)이 제품 길로 새지 않게: 훅 · 도구 서버 · 터미널 명령 · lib 안의 new_issue 부르기는 모두 name= 을 준다."""
        files = [HOOK, SERVER, CLI]
        for root, dirs, names in os.walk(os.path.join(PLUGIN, "lib")):
            dirs[:] = [d for d in dirs if d not in ("vendor", "__pycache__")]
            files += [os.path.join(root, n) for n in names if n.endswith(".py")]
        bare = []
        for f in files:
            tree = ast.parse(F.read(f))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    fn = node.func
                    name = fn.attr if isinstance(fn, ast.Attribute) else fn.id if isinstance(fn, ast.Name) else ""
                    if name == "new_issue" and not any(k.arg == "name" for k in node.keywords):
                        bare.append("%s:%d" % (os.path.relpath(f, PLUGIN), node.lineno))
        self.assertEqual(bare, [])

    def test_tool_server_needs_a_name_or_english_title_and_says_how(self):
        tmp = F.tmpdir("it-name-mcp-", self)
        data, cwd = os.path.join(tmp, "data"), os.path.join(tmp, "app")
        os.makedirs(cwd)

        def call(i, name, args):
            return {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": args}}
        msgs = [{"jsonrpc": "2.0", "id": 0, "method": "tools/list"},
                call(1, "issue_new", {"title": "결제 화면 정리"}),
                call(2, "issue_new", {"title": "결제 화면 정리", "name": "Pay Screen Cleanup"}),
                call(3, "issue_new", {"title": "버튼 문구", "parent": "pay-screen-cleanup", "name": "button-copy"}),
                call(4, "issue_new", {"title": "로그인", "name": "로그인"}),
                call(5, "issue_update", {"code": "button-copy", "status": "끝남"})]
        p = subprocess.run([PY, SERVER], input="\n".join(json.dumps(m, ensure_ascii=False) for m in msgs) + "\n",
                           capture_output=True, text=True, encoding="utf-8", cwd=cwd, env=base_env(data), timeout=30)
        out = {o["id"]: o for o in (json.loads(l) for l in p.stdout.splitlines())}
        tool = next(t for t in out[0]["result"]["tools"] if t["name"] == "issue_new")
        self.assertIn("name", tool["inputSchema"]["required"])
        self.assertIn("login-error-fix", tool["inputSchema"]["properties"]["name"]["description"])
        self.assertNotIn("A-1", json.dumps(out[0]["result"]["tools"], ensure_ascii=False).replace("옛 번호", ""))
        text = lambda i: out[i]["result"]["content"][0]["text"]
        self.assertTrue(out[1]["result"]["isError"])
        self.assertIn("name", text(1))
        self.assertFalse(out[2]["result"]["isError"], text(2))
        self.assertTrue(text(2).startswith("[이슈] 새 메인 ISS-%s-pay-screen-cleanup 「" % day()), text(2))
        self.assertTrue(text(3).startswith("[이슈] 새 서브 ISS-%s-button-copy 「" % day()), text(3))
        self.assertTrue(out[4]["result"]["isError"])
        self.assertIn("끝남", text(5))

    def test_terminal_new_takes_name_and_refuses_a_korean_title_without_one(self):
        tmp = F.tmpdir("it-name-cli-", self)
        data, cwd = os.path.join(tmp, "data"), os.path.join(tmp, "app")
        os.makedirs(cwd)
        run = lambda *a: subprocess.run([PY, CLI] + list(a), capture_output=True, text=True, encoding="utf-8", cwd=cwd, env=base_env(data),
                                        timeout=30)
        p1 = run("new", "결제 화면 정리")
        self.assertEqual(p1.returncode, 2)
        self.assertIn("--name", p1.stderr)
        p2 = run("new", "결제 화면 정리", "--name", "pay-screen")
        self.assertEqual(p2.returncode, 0, p2.stderr)
        self.assertTrue(p2.stdout.startswith("[이슈] 새 메인 ISS-%s-pay-screen 「" % day()), p2.stdout)
        p3 = run("new", "Fix login bug")
        self.assertTrue(p3.stdout.startswith("[이슈] 새 메인 ISS-%s-fix-login-bug 「" % day()), p3.stdout)
        p4 = run("set", "pay-screen", "--status", "끝남")
        self.assertEqual(p4.returncode, 0, p4.stderr)

    def test_proposal_card_yes_makes_issues_with_names_from_where_they_came_from(self):
        tmp = F.tmpdir("it-name-card-", self)
        plain = os.path.join(tmp, "plain")
        F.git_project(plain)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_DATA": os.path.join(tmp, "data"), "ISSUE_TRACKER_NOW": "2026-12-01T03:00:00+00:00",
                    "CLAUDE_PROJECT_DIR": plain, "CLAUDE_CODE_ENTRYPOINT": "cli", "ISSUE_TRACKER_AUTOALLOW": "0",
                    "ISSUE_TRACKER_WINDOW": "0", **F.home_env(os.path.join(tmp, "home")),
                    "CLAUDE_CONFIG_DIR": os.path.join(tmp, "cfg")})
        for ev, extra in (("SessionStart", {"source": "startup"}), ("UserPromptSubmit", {"prompt": "예"})):
            pl = dict({"hook_event_name": ev, "cwd": plain, "session_id": "S1"}, **extra)
            r = subprocess.run([PY, HOOK, ev], input=json.dumps(pl, ensure_ascii=False), capture_output=True, text=True, encoding="utf-8",
                               env=env, timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)
        db = json.loads(F.read(os.path.join(tmp, "data", "issues.json")))
        codes = sorted(i["code"] for i in db["issues"].values())
        self.assertTrue(codes)
        for k, it in db["issues"].items():
            self.assertTrue(ic.usable_issue(k, it), it)
            self.assertRegex(it["code"], r"^ISS-%s-[a-z][a-z0-9]*(-[a-z0-9]+)+$" % day())
        self.assertEqual(len(codes), len(set(codes)))
        self.assertIn("ISS-%s-feat-coupon-branch" % day(), codes)                    # 브랜치 이름에서
        self.assertIn("ISS-%s-code-todo-cleanup" % day(), codes)                      # TODO·FIXME 정리

    def test_candidate_names_are_always_valid(self):
        for c in ({"title": "「feat/coupon」 브랜치 마무리", "src": "branch", "word": "feat/coupon"},
                  {"title": "「123-hotfix」 브랜치 마무리", "src": "branch", "word": "123-hotfix"},
                  {"title": "첫 화면 안내 문구", "src": "readme"}, {"title": "Write setup guide", "src": "readme"},
                  {"title": "pay 작업 이어서", "src": "group", "word": "pay"},
                  {"title": "코드에 남은 할 일 표시 정리 (TODO·FIXME 3곳)", "src": "todo"},
                  {"title": "옛 판이 저장해 둔 후보"}):
            n = onboard.candidate_name(c)
            self.assertEqual(ic.normalize_name(n), n, c)


@unittest.skipUnless(os.path.exists(OSASCRIPT), "맥 기본 JavaScript(osascript)가 없는 기계")
class WindowNames(unittest.TestCase):
    def html(self):
        return F.read(HTML_FILE)

    def js(self, expr):
        src = self.html()
        a = src.index("⟦배치 판단 시작⟧")
        a = src.rfind("\n", 0, a) + 1
        b = src.find("\n", src.index("⟦배치 판단 끝⟧"))
        prelude = ("var FORG={'잊혀져가는':1,'잊혀진':1};var ORDER=['끝남','진행','보류','잊혀져가는','잊혀진','파일 없음'];"
                   "function tw(t,s,w){return t.length*s*0.6;}\n")
        prog = os.path.join(F.tmpdir("it-name-js-", self), "p.js")
        with open(prog, "w", encoding="utf-8") as fh:
            fh.write(prelude + src[a:b] + "\nJSON.stringify(" + expr + ");\n")
        r = subprocess.run([OSASCRIPT, "-l", "JavaScript", prog], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_rows_and_radial_labels_show_the_name_part_only(self):
        self.assertEqual(self.js("[codeText('ISS-261201-login-error-fix'),codeText('ISS-261201-pay-screen-2'),"
                                 "codeText('A-1'),codeText('AB-3'),codeText('#12'),codeText('')]"),
                         ["login-error-fix", "pay-screen-2", "A-1", "AB-3", "#12", ""])
        got = self.js("lblVariants({kind:'node',depth:1,n:{code:'ISS-261201-login-error-fix',title:'로그인 오류',"
                      "state:'진행'}}).map(function(v){return v.l1[0].t;})")
        self.assertEqual(set(got), {"login-error-fix"})

    def test_copy_gives_the_full_name_for_this_trackers_inner_numbers(self):
        self.assertEqual(self.js("[copyRef({id:'IT-7',code:'ISS-261201-login-fix'},'IT-7'),"
                                 "copyRef({id:'ISS-2026-11-30-x',code:'A'},'ISS-2026-11-30-x'),copyRef(null,'IT-3'),"
                                 "copyRef({id:'#12',code:'#12'},'#12')]"),
                         ["ISS-261201-login-fix", "ISS-2026-11-30-x", "IT-3", "#12"])

    def test_long_names_fit_340_with_hover_and_copy(self):
        src = self.html()
        css = src[src.index(".cd{"):src.index("}", src.index(".cd{"))]
        for need in ("max-width", "text-overflow:ellipsis", "white-space:nowrap", "overflow:hidden"):
            self.assertIn(need, css)
        self.assertIn("codeText(n.code", src[src.index("Sticky.prototype.lRow"):src.index("/* ── 방사형 ── */")])
        pop = src[src.index("Sticky.prototype.showPop"):src.index("Sticky.prototype.showPop") + 400]
        self.assertIn("el('div','pid',copyRef(n,n.id))", pop)            # 마우스를 올리면 뜨는 풍선(지금 관례)에 전체 이름
        self.assertEqual(src.count("copyText(copyRef("), 2)
        self.assertNotIn("copyText(nd.dataset.id", src)
        self.assertNotIn("copyText(btn.dataset.id", src)


class ReservedNames(unittest.TestCase):
    OLD = ("A", "A-1", "A-1-1", "A-2", "B")                               # 반증 재현 기록: B 가 다섯 번째(안쪽 번호 5)

    def old_db(self):
        db = ic.empty_db()
        a, _ = ic.new_issue(db, "옛 메인", AT, proj="p")
        a1, _ = ic.new_issue(db, "옛 서브", AT, parent="A", proj="p")
        ic.new_issue(db, "옛 엑스트라", AT, parent="A-1", proj="p")
        ic.new_issue(db, "옛 서브 둘", AT, parent="A", proj="p")
        ic.new_issue(db, "옛 메인 둘", AT, proj="p")
        self.assertEqual([db["issues"][str(n)]["code"] for n in range(1, 6)], list(self.OLD))
        return db

    def test_names_shaped_like_inner_numbers_old_codes_or_a_new_code_head_are_refused(self):
        for bad in ("it-5", "IT-5", "It-12", "a-1", "A-1", "ab-3", "a-1-1", "phase-2", "release-2026",
                    "ISS-261201-iss-261201-a-b", "iss-261130-iss-261130-a-b"):   # 머리를 한 번 뗀 뒤에도 머리 꼴이면 거절
            with self.assertRaises(ic.TrackerError, msg=bad) as cm:
                ic.normalize_name(bad)
            self.assertIn("예:", str(cm.exception), bad)
        for ok in ("it-5-fix", "phase-2-plan", "login-fix-2", "a1-b2", "ab-cd", "pay-screen", "iss-fix-plan"):
            self.assertEqual(ic.normalize_name(ok), ok)

    def test_names_made_from_titles_or_candidates_never_take_those_shapes(self):
        for title in ("IT 5", "Phase 2", "A 1", "ISS 261201 a b"):
            self.assertIsNone(ic.name_from_text(title), title)
        got = onboard.candidate_name({"src": "readme", "title": "Phase 2"})
        self.assertEqual(ic.normalize_name(got), got)
        self.assertNotEqual(got, "phase-2")
        db = self.old_db()
        with self.assertRaises(ic.TrackerError):
            ic.new_issue(db, "Phase 2", AT, proj="p", name=None)            # 제목에서 지으면 그 꼴이라 거절(지어내지 않음)
        self.assertEqual(len(db["issues"]), 5)

    def test_the_reported_repro_changes_nothing_through_the_tool_server(self):
        tmp = F.tmpdir("it-name-v1-", self)
        data, cwd = os.path.join(tmp, "data"), os.path.join(tmp, "p")
        os.makedirs(cwd)
        store = ic.Store(data)
        with store.tx() as db:
            db.update(self.old_db())
        before = json.loads(F.read(os.path.join(data, "issues.json")))

        def call(i, name, args):
            return {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": args}}
        msgs = [call(1, "issue_new", {"title": "이름이 it-5", "name": "it-5"}),
                call(2, "issue_update", {"code": "it-5", "title": "누가 바뀌나"}),
                call(3, "issue_new", {"title": "이름이 a-1", "name": "a-1"}),
                call(4, "issue_new", {"title": "이름이 IT-5", "name": "IT-5"})]
        p = subprocess.run([PY, SERVER], input="\n".join(json.dumps(m, ensure_ascii=False) for m in msgs) + "\n",
                           capture_output=True, text=True, encoding="utf-8", cwd=cwd, env=base_env(data), timeout=30)
        out = {o["id"]: o["result"] for o in (json.loads(l) for l in p.stdout.splitlines())}
        for i in (1, 3, 4):
            self.assertTrue(out[i]["isError"], out[i])
        after = json.loads(F.read(os.path.join(data, "issues.json")))
        self.assertEqual({k: v["title"] for k, v in after["issues"].items() if k != "5"},
                         {k: v["title"] for k, v in before["issues"].items() if k != "5"})
        self.assertEqual(len(after["issues"]), 5)                              # 새 이름은 하나도 안 생김
        # 2번(code it-5)은 이름이 없으니 안쪽 번호 5(=B)를 가리키는 것이 맞다(옛 길 그대로) · 다른 이슈는 그대로

    def test_a_record_that_already_has_such_a_name_is_not_guessed(self):
        """만들 때 막아도 기록에 이미 그런 이름이 있을 수 있다(손으로 고친 파일 · 다른 판). 그때 찾기는 둘 다 가리키므로 고르지 않는다."""
        for ref, clash in (("it-5", "ISS-261201-it-5"), ("IT-5", "ISS-261201-it-5"), ("a-1", "ISS-261201-a-1"),
                           ("A-1", "ISS-261201-a-1")):
            db = self.old_db()
            db["seq"] += 1
            n = db["seq"]
            db["issues"][str(n)] = {"n": n, "code": clash, "title": "손으로 넣은 이름", "st": ic.ST_RUN, "pa": None, "proj": "p",
                                    "t0": ic.iso(AT), "t1": ic.iso(AT), "kids": 0}
            snap = json.dumps(db, sort_keys=True)
            self.assertIsNone(ic.find(db, ref), ref)
            with self.assertRaises(ic.TrackerError, msg=ref) as cm:
                ic.update_issue(db, ref, AT, title="누가 바뀌나")
            self.assertIn(clash, str(cm.exception), ref)
            self.assertEqual(json.dumps(db, sort_keys=True), snap, ref)       # 아무것도 안 바뀜
            self.assertEqual(ic.find(db, clash)["n"], n)                      # 전체 이름으로는 된다
            self.assertEqual(ic.find(db, "#5")["code"], "B")                  # 번호를 #로 주면 안쪽 번호


if __name__ == "__main__":
    unittest.main()
