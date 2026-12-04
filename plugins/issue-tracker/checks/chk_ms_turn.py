"""Mindshare 폴더에서도 새 결과물을 하위 이슈로 세우게 한다(0.8.0 · ISS-2026-12-04-mindshare-subissue-miss).

무슨 일이 있었나(2026-12-04): Mindshare 폴더에서 사용자가 새 결과물(보유 쿠폰 목록 개선 시안)을 맡겼는데, Claude 가 하위 이슈를
만들지 않고 메인에 바로 붙였다(`ms link <메인>`). 이 추적기 창은 Mindshare 장부의 이슈를 읽어 그리므로 그 일이 줄로 안 보였다.
플러그인은 그 폴더에서 일부러 아무 말도 안 했고(11-30 판단 · 사용자 결정 아님), 턴 끝 확인은 어느 폴더에도 없었다.
사용자 말(요지): 「스스로 정하고 한 줄로 알리면 그 알린 이슈를 알아서 이슈 추적기에 쌓는 것」 · 「플러그인을 설치한 다른 맥에서 똑같이
Mindshare 를 쓰고 있다면?」 → 고칠 곳 = 플러그인. 경계: 플러그인은 Mindshare 장부에 쓰지 않는다(읽기만 · 11-30 허락).
만드는 손은 Claude 가 그 폴더 Mindshare 명령(add --parent)을 Bash 로 부르는 것이다.

지킬 것:
  Judge       놓친 실제 말(경로는 지어낸 것으로 바꿈)은 새 일 · 잡담·질문·고침·결정 답·조사 부탁은 아님 · 기준 예시
  Rule        Mindshare 폴더: 세션 시작에 짧은 규칙(그 폴더 명령 앞부분이 실린 add --parent) · 매 말 한 줄 · 새 일로 보이는 말엔 콕 집은 한 줄 ·
              사람 화면 글 없음 · 이 추적기 도구 규칙(issue_new)은 안 실음 · 명령을 못 뽑으면 「그 폴더 Mindshare 의 add --parent」 ·
              규칙 끄기(ISSUE_TRACKER_GUIDE=off) · 헤드리스 · 하위 담당은 아무것도 안 함 · 글 크기 상한
  StopCheck   새 일로 보이는 말 뒤 장부에 새 이슈가 없으면 한 번 막음(안내에 add --parent · link 만으론 안 채워짐) · 두 번째 끝내기 통과 ·
              말 뒤에 새 이슈가 생겼으면 통과 · 말 전에 생긴 이슈는 안 셈 · 잡담·질문은 안 막음 · 새 말이 앞 말을 대신함 ·
              장부를 못 읽으면 안 막음 · 기계 글은 안 적음 · 말 원문·세션 번호는 안 남김 · 5초 안
  Unchanged   PM 이슈 파일·PM 폴더·md 폴더는 지금 그대로(규칙 없음 · 막음 없음)
  LedgerPath  Mindshare 설치기가 shlex 로 따옴표를 붙인 장부 경로(빈칸 · 한글)도 찾아 연결한다 · 명령 앞부분이 그대로 다시 풀린다
지어낸 폴더·제목만 쓴다(놓친 실제 말은 사용자가 쓴 문장이되 경로는 지어낸 것).
"""
from __future__ import annotations

import json
import os
import shlex
import sqlite3
import stat
import subprocess
import sys
import time
import unittest
from unittest import mock

import support as F  # noqa: E402  임시 폴더 · 창 덫

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "lib", "connect"))
import issues_core as ic  # noqa: E402
import registry  # noqa: E402
import onboard  # noqa: E402

HOOK = os.path.join(PLUGIN, "hooks", "hook.py")
PY = sys.executable
NOW = "2026-12-04T00:00:00+00:00"
NOW_LATER = "2026-12-04T00:01:00+00:00"
FAKE_PY = "/opt/fake/.venv/bin/python"
PLUGIN_RULE_HEAD = "[이슈 추적기 · 이슈 자동 정리]"
MS_HEAD = "[이슈 추적기 · Mindshare]"

# 놓친 실제 말(2026-12-04 08:45 KST · Mindshare 대화). 화면 캡처 두 장을 끌어다 붙인 꼴 그대로이되 경로는 지어낸 것으로 바꿨다.
MISSED = ("그리고 '내 쿠폰 보기'를 눌렀을때 '/Users/someone/Desktop/스크린샷 2026-12-04 오전 8.45.02.png', 목록이 나오는 형태도 "
          "너무 촌스럽거든? '/var/folders/zz/abc123/T/TemporaryItems/NSIRD_screencaptureui_Xyz/스크린샷 2026-12-04 오전 8.45.29.png' "
          "이 부분도 목록 보여주는 방식 개선해줘")
MISSED_SHORT = "그리고 '내 쿠폰 보기'를 눌렀을때 … 목록이 나오는 형태도 너무 촌스럽거든? … 이 부분도 목록 보여주는 방식 개선해줘"
# 새 일이 아닌 말(같은 대화의 꼴을 지어낸 낱말로 옮김)
NOT_NEW = [
    "브리핑",
    "웅 올려",
    "진행해줘",
    "회사 기억 다시 연결했어 아카이빙 할 게 있으면 지금 해줘",
    "큰 그림에서 영어 글자를 빼고 앞 문구를 그만큼 여유 있게 배치하는게 좋을 것 같아.",
    "결정하기 전에 궁금한게 있어 위 번호들은 어떻게 메인에서 파생된거야? 그리고 왜 추적기에 안 잡히는거야?",
    "그렇다면 한가지 더 질문 앞 질문은 메인 이슈에 대한 선택을 묻는거야?",
    "D1176 확정 \nD1177 B로 가자",
    "보내기 작업 제대로 넘어간거야?",
    "근데 방금 텔레그램으로 온 메시지는 좀 이상했거든? 확인해줘",
    "비즈사이트 작업은 어떻게 되어가?",
    "이 문장 표현 좀 개선해줘 너무 길어",
    # 실제 대화에 되돌려 본 헛걸림 꼴(지어낸 낱말로 옮김 · new_work 머리 ③)
    "이건 이슈로 만들지 말고 그냥 확인 후 답변해줘",
    "그 일은 우선 완료처리해줘. 수정요청사항이 생기면 다시 얘기할게",
    "수정사항 전달할게 1. 맨 아래 작은 설명글은 지워줘 2. 그 영역만큼 여유 있게 써줘",
    "그 설명 자료는 html 형태로 만들어져 있는거야?",
]


# 반증 정답 세트(2026-12-04 · verifier 가 「따로 남는 새 결과물(문서·HTML·시안·기능·보고서·개선해줘류)」로 매긴 답 · 지어낸 말).
# 그대로 옮겼다 — 앞 판은 새 결과물 30개 중 19개를 놓쳤고(써줘 · 작성해줘 · 뽑아줘 · 짜줘 · 잡아줘 · 바꿔줘 · 손봐줘 · 만들자 ·
# 리뉴얼 · 목록 밖 결과물 + 만들어줘), 흔한 말 46개 중 1개를 헛걸었다(「상태 좀 보여줄래」).
GOLD_NEW = [
    MISSED,
    "새로운 팝업디자인 시안을 만들어줘", "팝업 디자인 시안 하나 새로 뽑아줘", "쿠폰 목록 화면 새로 디자인해줘",
    "이번 캠페인 결과 보고서 작성해줘", "매체소개서 초안 써줘 A4 두 장 분량으로", "약사 대상 설문 문항 초안 잡아줘",
    "경쟁사 가격 비교표 하나 뽑아줘 엑셀로", "랜딩 페이지 카피 3안 써줘", "지난주 회의 내용 정리해서 문서로 남겨줘",
    "온보딩 흐름을 플로우맵으로 그려줘", "알림 설정 기능 추가해줘", "회원가입 화면에 약관 동의 칸 넣어줘",
    "대시보드에 주간 매출 그래프 붙여줘", "이 내용으로 발표 자료 만들어줘", "메일 템플릿 하나 짜줘 웰컴 메일용으로",
    "쿠폰 상세 화면도 좀 손봐줘 지금 너무 밋밋해", "결제 화면 레이아웃 바꿔줘 버튼이 너무 아래에 있어",
    "배너 문구 다시 뽑아줘 좀 더 짧게 세 가지로", "FAQ 페이지 하나 만들자", "이 건은 별개 이슈로 세워서 따로 관리하자",
    "로그인 흐름 처음부터 다시 설계하자", "관리자용 통계 페이지가 있었으면 좋겠어", "약국 찾기 화면 UX 개선 좀 부탁해",
    "앱 푸시 문구 시안 몇 개 보여줘", "카카오 채널 소개 이미지 시안 잡아줘", "가격표 페이지 리뉴얼 해줘",
    "사용 설명서를 HTML 로 만들어줘", "이벤트 당첨자 안내 문자 문안 써줘", "주간 리포트 자동으로 뽑는 스크립트 짜줘",
]
# 실제 Mindshare 대화에서 앞 판이 놓친 새 결과물 말 다섯(반증 9절 · 업체·사람 이름만 지어낸 것으로 바꿈)
REAL_MISSED = [
    "그 업체 관련해서 내가 잘 알지못하는 내용을 대표님이 알고 있어 어떤 부분을 질의하면 좋을지 html로 질문 리스트 작성해줘.",
    "덱에 넣지마, 지금 형태로 충분해 그리고 이 도구의 장점이 뭔지 키워드 + 시각화로 작성해줘 /eli5 사용해서",
    "메일 초안 내용도 제안해줘.",
    "그리고 방금 설치한 도구 두 개 팀원에게도 공유할 수 있게 /eli5 로 설명자료 만들어줘",
    "그 시안을 3개 정도 제안해줘볼래?",
]
GOLD_OLD = [
    "응", "올려", "왜 이렇게 돼?", "이거 고쳐줘", "웅 올려", "승인", "진행해줘", "브리핑", "2번으로 가자", "ㅇㅇ 그렇게 해",
    "응 그렇게 진행해줘 고마워", "아니 그게 아니라 왼쪽 정렬로 해달라는 거였어", "방금 만든 시안에서 버튼 색만 파랑으로 바꿔줘",
    "여기 오타 있어 고쳐줘 '쿠폰함'이 아니라 '쿠폰 보관함'이야", "이 기능은 왜 이렇게 동작하는 거야?", "지금 진행 상황 어떻게 되어가?",
    "방금 그 화면 다시 보여줘", "목록 화면은 어디에 만들어져 있어?", "이 페이지 누가 만들었어?", "그 보고서 어디에 저장했어?",
    "D1176 확정 D1177 B로 가자", "오케이 다 되면 알려줘", "커밋하고 푸시해줘", "서버 다시 켜줘", "테스트 돌려봐",
    "이 문장 표현 좀 개선해줘 너무 길어", "제목 말고 본문을 고쳐줘 지금 너무 길어", "그 설명 자료는 html 형태로 만들어져 있는거야?",
    "방금 보낸 메일 제대로 간 거 맞아?", "텔레그램으로 온 메시지가 이상한데 확인해줘", "아까 만든 페이지에 기능 설명이 빠져있어",
    "수정사항 전달할게 1. 설명글 지워줘 2. 여백 넓혀줘", "이건 이슈로 만들지 말고 그냥 답해줘", "그 일은 완료처리해줘",
    "화면이 왜 이렇게 느려? 원인 알려줘", "어제 만든 시안 파일 열어줘", "이 화면 캡처해서 보여줘", "지금 열려 있는 이슈 목록 보여줘",
    "기능 설명 좀 해줘 이게 뭐하는 거야", "그 시안 A안으로 가자 추가 수정 없이", "페이지 로딩이 안돼 왜 그런지 봐줘", "방금 추가한 칸 다시 빼줘",
    "장부에 있는 이슈들 상태 좀 보여줄래", "이 디자인 어때? 괜찮아 보여?", "그 기능 지금 켜져 있어? 가능해?", "방식은 그대로 두고 문구만 살짝 다듬어줘",
]
# 「수정 요청사항」 꼴 — 앞 판은 「명시」가 「요청사항」을 먼저 잡아 새 일로 봤다(기존 시험은 같은 문장에 「완료처리」가 있어 통과했다)
FIX_LISTS = [
    "우선 PC판 기준으로 수정요청사항이야. 1. 카드 영역 크기를 같게 해줘",
    "너무 잘 만들어줬고 수정 요청사항이 있어. 1. 목업을 변경해줘",
    "한가지 개선 요청사항이 있어 배너 타이틀은 중앙 정렬인데 카드 영역은 좌측 정렬이라 어긋나 보여",
]


def make_ms_folder(root, ledger, python=FAKE_PY, name="settings.json", raw_command=None):
    """Mindshare 설치기(mindshare/install.py install_hooks)와 같은 꼴: [파이썬, -P, -m, mindshare.cli, --project, 뿌리, --ledger, 장부, hook, 이름]
    을 shlex.join 으로 한 줄로 · 이벤트마다 한 줄."""
    base = [python, "-P", "-m", "mindshare.cli", "--project", root, "--ledger", ledger, "hook"]
    hooks = {}
    for event, hname in (("PreToolUse", "pretool"), ("Stop", "stop"), ("SessionStart", "session-start"),
                         ("UserPromptSubmit", "user-prompt")):
        cmd = raw_command or shlex.join(base + [hname])
        hooks.setdefault(event, []).append({"hooks": [{"type": "command", "command": cmd, "timeout": 5}]})
    F.write(os.path.join(root, ".claude", name), json.dumps({"hooks": hooks}, ensure_ascii=False))
    return root


def add_issue(db, iid, parent, title, created):
    c = sqlite3.connect(db)
    c.execute("INSERT INTO issues VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (iid, parent, title, "파생", "대기", created, created, None, None, None, None, None, "u-" + iid))
    c.commit()
    c.close()


class Judge(unittest.TestCase):
    def setUp(self):
        import new_work
        self.nw = new_work

    def test_the_missed_real_words_are_new_work(self):
        for text in (MISSED, MISSED_SHORT):
            self.assertEqual(self.nw.looks_like_new_work(text), (True, "개선 요청"), text)

    def test_without_the_improve_rule_the_missed_words_slip(self):
        """정본(PMCC issue_slot) 낱말 묶음만으로는 놓친 말이 안 걸린다 — 「개선 요청」 줄이 이 사본에 더한 까닭."""
        plain = dict(self.nw.CRITERION, rules=tuple(r for r in self.nw.CRITERION["rules"] if r[0] != "개선 요청"))
        self.assertEqual(self.nw.looks_like_new_work(MISSED, criterion=plain), (False, "-"))

    def test_the_verifier_gold_set_new_work_is_all_caught(self):
        missed = [t for t in GOLD_NEW + REAL_MISSED if not self.nw.looks_like_new_work(t)[0]]
        self.assertEqual(missed, [])

    def test_the_verifier_gold_set_plain_words_are_not_caught(self):
        hit = [(t, self.nw.looks_like_new_work(t)[1]) for t in GOLD_OLD if self.nw.looks_like_new_work(t)[0]]
        self.assertEqual(hit, [])

    def test_a_fix_request_list_alone_is_not_new_work(self):
        for text in FIX_LISTS:
            self.assertEqual(self.nw.looks_like_new_work(text), (False, "고침 목록"), text)

    def test_change_words_need_a_whole_result_and_not_a_small_part(self):
        """「바꿔줘」류는 결과물 단위(화면·페이지·목록 …)를 바꿀 때만 새 일. 작은 부분 고침(색·글자·여백·「○○만」)·「○○ 형태로 바꿔줘」는 아님."""
        for text, want in (("결제 화면 레이아웃 바꿔줘 버튼이 너무 아래에 있어", True), ("쿠폰 상세 화면도 좀 손봐줘 지금 너무 밋밋해", True),
                           ("결제 화면 버튼 색 바꿔줘 좀 더 진하게", False), ("방금 만든 시안에서 버튼 색만 파랑으로 바꿔줘", False),
                           ("지급 기한 부분도 협의 가능하다는 형태로 바꿔줘", False), ("버튼 글자만 크게 바꿔줘 너무 작아", False)):
            self.assertEqual(self.nw.looks_like_new_work(text)[0], want, text)

    def test_a_result_word_far_from_the_verb_does_not_count(self):
        """결과물 낱말이 만드는 말 바로 앞(같은 문장 · 10자 안)에 있어야 한다 — 멀리 있는 「페이지」와 「번호를 붙여줄래」를 엮지 않게."""
        self.assertEqual(self.nw.looks_like_new_work("안내 페이지는 그대로 두고 아래 표 제목마다 번호를 붙여줄래?"), (False, "-"))
        self.assertEqual(self.nw.looks_like_new_work("안내 페이지 붙여줄래? 지금 없어서"), (True, "작성 요청"))
        self.assertTrue(self.nw.looks_like_new_work("대시보드에 주간 매출 그래프 붙여줘")[0])

    def test_chat_questions_fixes_answers_and_checks_are_not_new_work(self):
        for text in NOT_NEW:
            got, why = self.nw.looks_like_new_work(text)
            self.assertFalse(got, (text, why))

    def test_the_criterion_examples_hold(self):
        for text, want in self.nw.CRITERION["examples"]:
            self.assertEqual(self.nw.looks_like_new_work(text)[0], want, text)

    def test_quoted_paths_with_spaces_are_cut_whole(self):
        core = self.nw._core(MISSED)
        self.assertNotIn("스크린샷", core)
        self.assertNotIn(".png", core)
        self.assertIn("목록 보여주는 방식 개선해줘", core)

    def test_a_broken_criterion_is_refused_whole(self):
        bad = dict(self.nw.CRITERION, rules=(("없는 묶음", True, ("nope",), ()),))
        with self.assertRaises(ValueError):
            self.nw.compile_criterion(bad)


class _Hooked(unittest.TestCase):
    def setUp(self):
        self.tmp = F.tmpdir("it-ms-turn-", self)
        self.data = os.path.join(self.tmp, "data")
        self.ms = os.path.join(self.tmp, "office")
        self.db = F.mindshare_db(os.path.join(self.tmp, "home", ".mindshare", "book.sqlite"))
        make_ms_folder(self.ms, self.db)
        st = ic.Store(self.data)
        with st.tx() as db:
            db["welcomed"] = "2026-11-01T00:00:00+00:00"

    def env(self, folder, **kw):
        e = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        e.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": NOW, "CLAUDE_PROJECT_DIR": folder,
                  "CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "cfg"),
                  "ISSUE_TRACKER_AUTOALLOW": "0", "ISSUE_TRACKER_WINDOW": "0", "ISSUE_TRACKER_UPDATE_CHECK": "0"})
        e.update(F.home_env(os.path.join(self.tmp, "home")))
        e.update(kw)
        return e

    def hook(self, event, folder, payload=None, sid="S1", **kw):
        p = {"hook_event_name": event, "cwd": folder, "session_id": sid}
        p.update(payload or {})
        t = time.monotonic()
        r = subprocess.run([PY, HOOK, event], input=json.dumps(p, ensure_ascii=False), capture_output=True, text=True,
                           encoding="utf-8", env=self.env(folder, **kw), timeout=30)
        self.took = time.monotonic() - t
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout) if r.stdout.strip() else {}

    def ctx(self, out):
        return (out.get("hookSpecificOutput") or {}).get("additionalContext") or ""

    def start(self, folder=None, **kw):
        return self.hook("SessionStart", folder or self.ms, {"source": "startup"}, **kw)

    def say(self, text, now=None, folder=None, sid="S1", **kw):
        if now:
            kw["ISSUE_TRACKER_NOW"] = now
        return self.hook("UserPromptSubmit", folder or self.ms, {"prompt": text}, sid=sid, **kw)

    def stop(self, folder=None, active=False, sid="S1", **kw):
        return self.hook("Stop", folder or self.ms, {"stop_hook_active": active}, sid=sid, **kw)

    def prefix(self):
        return shlex.join([FAKE_PY, "-P", "-m", "mindshare.cli", "--project", self.ms, "--ledger", self.db])


class Rule(_Hooked):
    def test_session_start_gives_the_mindshare_rule_with_the_folder_command(self):
        out = self.start()
        self.assertEqual(registry.get_connection(self.data, self.ms)["kind"], "mindshare_ledger")   # 저절로 연결(사람 손 없음)
        ctx = self.ctx(out)
        self.assertIn(MS_HEAD, ctx)
        self.assertIn(self.prefix() + ' add "<제목>" --parent <메인>', ctx)
        self.assertIn("link", ctx)                                   # 메인에 link 만 하면 안 된다
        self.assertNotIn(PLUGIN_RULE_HEAD, ctx)                      # 이 추적기 기록용 규칙(issue_new 로 만들기)은 안 실음
        self.assertNotIn("묻지 않고 이슈로 만들고(메인·서브", ctx)
        self.assertEqual(out.get("systemMessage"), None)               # 사람 화면 글은 그대로 없음
        self.assertLessEqual(len(ctx.encode("utf-8")), 1400, len(ctx.encode("utf-8")))

    def test_every_word_gets_one_short_line_and_new_work_gets_the_pointed_line(self):
        self.start()
        plain = self.ctx(self.say("비즈사이트 작업은 어떻게 되어가?"))
        self.assertTrue(plain.startswith(MS_HEAD), plain)
        self.assertIn("add --parent", plain)
        self.assertLessEqual(len(plain.encode("utf-8")), 400, len(plain.encode("utf-8")))
        pointed = self.ctx(self.say(MISSED))
        self.assertIn("새 결과물", pointed)
        self.assertIn(self.prefix() + ' add "<제목>" --parent <메인>', pointed)
        self.assertIn("개선 요청", pointed)                            # 알아본 까닭
        self.assertNotIn(PLUGIN_RULE_HEAD, pointed)
        self.assertLessEqual(len(pointed.encode("utf-8")), 800, len(pointed.encode("utf-8")))

    def test_without_a_readable_command_it_names_the_mindshare_add_parent(self):
        os.remove(os.path.join(self.ms, ".claude", "settings.json"))
        registry.save_connection(self.data, self.ms, {"kind": "mindshare_ledger", "cfg": {"db": self.db}, "how": "auto"})
        ctx = self.ctx(self.start())
        self.assertIn("그 폴더 Mindshare 의 add --parent", ctx)
        self.assertNotIn(FAKE_PY, ctx)

    def test_guide_off_headless_and_subagents_get_nothing(self):
        for kw, extra in (({"ISSUE_TRACKER_GUIDE": "off"}, {}), ({"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}, {}),
                          ({}, {"agent_id": "a1", "agent_type": "helper"})):
            self.assertEqual(self.ctx(self.hook("SessionStart", self.ms, dict({"source": "startup"}, **extra), **kw)), "", kw)
            self.assertEqual(self.ctx(self.hook("UserPromptSubmit", self.ms, dict({"prompt": MISSED}, **extra), **kw)), "", kw)
            self.assertEqual(self.hook("Stop", self.ms, dict({"stop_hook_active": False}, **extra), **kw), {}, kw)

    def test_the_refusal_for_this_tracker_tools_names_the_mindshare_command(self):
        self.start()
        out = self.hook("PreToolUse", self.ms, {"tool_name": ic.TOOL_PREFIX + "issue_new", "tool_input": {"title": "x"}})
        why = out["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn(self.prefix() + ' add "<제목>" --parent <메인>', why)


class StopCheck(_Hooked):
    def setUp(self):
        super().setUp()
        self.start()

    def test_the_missed_real_words_block_once_and_say_how(self):
        self.say(MISSED)
        out = self.stop()
        self.assertEqual(out.get("decision"), "block", out)
        why = out["reason"]
        self.assertIn(self.prefix() + ' add "<제목>" --parent <메인>', why)
        self.assertIn("link", why)                                   # 메인에 link 만 해서는 안 채워진다
        self.assertIn("한 번만", why)
        self.assertLess(self.took, 5.0)

    def test_the_second_stop_passes(self):
        self.say(MISSED)
        self.assertEqual(self.stop().get("decision"), "block")
        self.assertEqual(self.stop(active=True), {})
        self.assertEqual(self.stop(), {})                            # 기다리던 말은 정리됐다

    def test_ending_again_without_the_flag_also_passes(self):
        self.say(MISSED)
        self.assertEqual(self.stop().get("decision"), "block")
        self.assertEqual(self.stop(active=False), {})

    def test_a_new_issue_after_the_words_passes(self):
        self.say(MISSED)
        add_issue(self.db, "AB-2", "AB", "보유 쿠폰 목록 개선", "2026-12-04T00:00:30.000000+00:00")
        self.assertEqual(self.stop(), {})

    def test_an_issue_made_before_the_words_does_not_count(self):
        add_issue(self.db, "AB-2", "AB", "앞서 만든 일", "2026-12-03T23:59:00.000000+00:00")
        self.say(MISSED)
        self.assertEqual(self.stop().get("decision"), "block")

    def test_an_issue_made_one_second_before_the_words_does_not_count(self):
        """반증 2026-12-04: 앞 판은 말 전 2초 안에 생긴 이슈도 「그 뒤」로 셌다. 이제 말을 받은 시각 이후만 센다."""
        add_issue(self.db, "AB-2", "AB", "바로 앞에 만든 일", "2026-12-03T23:59:59.000000+00:00")
        self.say(MISSED)
        self.assertEqual(self.stop().get("decision"), "block")

    def test_an_issue_made_at_the_same_microsecond_counts(self):
        self.say(MISSED)
        add_issue(self.db, "AB-2", "AB", "바로 만든 일", "2026-12-04T00:00:00.000000+00:00")
        self.assertEqual(self.stop(), {})

    def test_chat_and_questions_do_not_block(self):
        for i, text in enumerate(NOT_NEW):
            self.say(text, sid="Q%d" % i)
            self.assertEqual(self.stop(sid="Q%d" % i), {}, text)

    def test_a_follow_up_word_keeps_the_waiting_one(self):
        """반증 2026-12-04: 새 결과물 말 뒤 끝나기 전에 「잠깐만」 같은 말을 덧붙이면 앞 판은 기다림을 지워 그 턴 확인이 빠졌다."""
        self.say(MISSED)
        self.say("잠깐만 그리고 하나 더 있어")
        self.say("비즈사이트 작업은 어떻게 되어가?")
        out = self.stop()
        self.assertEqual(out.get("decision"), "block", out)
        self.assertIn("개선 요청", out["reason"])                     # 덧붙인 말이 아니라 앞의 새 결과물 말을 본다
        self.assertEqual(self.stop(), {})

    def test_a_second_new_work_word_takes_over(self):
        self.say(MISSED)
        add_issue(self.db, "AB-2", "AB", "앞 말에 대한 일", "2026-12-04T00:00:10.000000+00:00")
        self.say("FAQ 페이지 하나 만들자", NOW_LATER)               # 뒤 말의 시각(00:01) 뒤에는 새 이슈가 없다
        out = self.stop(ISSUE_TRACKER_NOW=NOW_LATER)
        self.assertEqual(out.get("decision"), "block", out)
        self.assertIn("작성 요청", out["reason"])

    def test_sessions_are_kept_apart(self):
        self.say(MISSED, sid="A")
        self.assertEqual(self.stop(sid="B"), {})
        self.assertEqual(self.stop(sid="A").get("decision"), "block")

    def test_an_unreadable_ledger_does_not_block(self):
        self.say(MISSED)
        os.remove(self.db)
        self.assertEqual(self.stop(), {})

    def test_machine_words_are_not_recorded(self):
        self.say("<task-notification>일이 끝났습니다 " + MISSED)
        self.assertEqual(self.stop(), {})

    def test_nothing_of_the_words_or_session_number_is_kept(self):
        self.say(MISSED, sid="session-number-0001")
        kept = []
        for d, _, files in os.walk(self.data):
            for f in files:
                kept.append(F.read(os.path.join(d, f)))
        blob = "\n".join(kept)
        self.assertNotIn("촌스럽", blob)
        self.assertNotIn("session-number-0001", blob)

    @F.posix_only("os.chflags 로 기록 자리를 잠근다(맥·BSD)")
    @unittest.skipUnless(hasattr(os, "chflags"), "os.chflags 가 없는 기계")
    def test_a_failing_turn_check_never_stops_the_schedule_part(self):
        """턴 끝 확인이 깨져도(기록 자리를 못 씀 → 예외) 막지 않고, 같은 턴 끝의 예약 칸 맞추기는 그대로 돈다.
        반증 2026-12-04 M13: 훅이 턴 끝 확인의 예외를 삼키지 않게 바꿔도 시험이 통과했다(예외가 바깥으로 새면 예약 칸이 빠진다)."""
        self.say(MISSED)
        d = os.path.join(self.data, "ms-turn")
        os.chflags(d, stat.UF_IMMUTABLE)                 # 사용자 잠금: 그 폴더에 파일을 못 만든다(막음 상태를 못 적음 → 예외)
        self.addCleanup(os.chflags, d, 0)
        out = self.hook("Stop", self.ms, {"stop_hook_active": False, "session_crons": [
            {"id": "c1c1c1c1", "schedule": "*/30 * * * *", "recurring": True, "prompt": "지어낸 예약 글"}]})
        self.assertEqual(out, {})                          # 못 적으면 막지 않는다
        self.assertIn("c1c1c1c1", F.read(os.path.join(self.data, "schedules.json")))

    def test_a_broken_waiting_file_does_not_block_and_is_removed(self):
        self.say(MISSED)
        d = os.path.join(self.data, "ms-turn")
        (name,) = os.listdir(d)
        for bad in ({"since": "2026-12-04T00:00:00.000000+00:00", "db": ["x"]}, {"since": 5, "db": self.db}, ["x"]):
            F.write(os.path.join(d, name), json.dumps(bad))
            self.assertEqual(self.stop(), {}, bad)
            self.assertFalse(os.path.exists(os.path.join(d, name)), bad)

    def test_the_ledger_is_never_written(self):
        before = F.read(self.db, "rb")
        self.say(MISSED)
        self.stop()
        self.stop(active=True)
        self.assertEqual(F.read(self.db, "rb"), before)


class ReadOnly(unittest.TestCase):
    """장부는 읽기만(사용자 허락 2026-11-30). 반증 2026-12-04: 열기를 mode=rw 로 바꿔도 전체 1021건이 통과했다 — 그 구멍을 막는다.
    알려진 한계: WAL 장부를 읽기 전용으로 열어도 SQLite 는 곁 파일 -shm(읽는 쪽도 쓰는 공유 색인)을 고치거나 만든다. 데이터(본 파일·-wal)는 그대로다."""

    def setUp(self):
        from connectors import mindshare_ledger as ML
        self.ML = ML
        self.d = F.tmpdir("it-ms-ro-", self)

    def wal_ledger(self):
        db = F.mindshare_db(os.path.join(self.d, "wal", "book.sqlite"))
        w = sqlite3.connect(db)
        self.addCleanup(w.close)
        w.execute("PRAGMA journal_mode=WAL")
        w.execute("PRAGMA wal_autocheckpoint=0")
        add = "INSERT INTO issues VALUES ('AB-9','AB','열려 있는 쓰기 연결의 일','파생','대기',?,?,NULL,NULL,NULL,NULL,NULL,'u9')"
        w.execute(add, ("2026-12-04T00:00:05.000000+00:00",) * 2)
        w.commit()                                        # 쓰는 연결을 열어 둔 채라 -wal 에 내용이 남는다(실제 장부와 같은 꼴)
        self.assertGreater(os.path.getsize(db + "-wal"), 0)
        return db

    def test_the_ledger_connection_refuses_writes_with_and_without_wal(self):
        plain = F.mindshare_db(os.path.join(self.d, "plain", "book.sqlite"))
        for db in (plain, self.wal_ledger()):
            c = self.ML.open_ro(db)
            try:
                with self.assertRaises(sqlite3.OperationalError, msg=db):
                    c.execute("INSERT INTO decisions VALUES ('DX','AB','대기',NULL)")
            finally:
                c.close()

    def test_the_turn_check_opens_the_ledger_read_only_and_leaves_its_data(self):
        db = self.wal_ledger()
        before = (F.read(db, "rb"), F.read(db + "-wal", "rb"))
        real, seen = sqlite3.connect, []

        def spy(*a, **k):
            seen.append((a, k))
            return real(*a, **k)
        with mock.patch.object(self.ML.sqlite3, "connect", spy):
            self.assertIs(self.ML.made_since(db, "2026-12-04T00:00:00.000000+00:00"), True)
            self.assertIs(self.ML.made_since(db, "2026-12-04T00:00:06.000000+00:00"), False)
        self.assertTrue(seen)
        for a, k in seen:
            self.assertTrue(k.get("uri"), (a, k))
            self.assertIn("mode=ro", a[0])
        self.assertEqual((F.read(db, "rb"), F.read(db + "-wal", "rb")), before)


class Unchanged(_Hooked):
    def test_pmcc_issue_files_folder_stays_quiet_and_never_blocks(self):
        pm = os.path.join(self.tmp, "pm")
        F.pmcc_folder(pm, team=False)
        out = self.start(pm)
        self.assertEqual((out.get("systemMessage"), self.ctx(out)), (None, ""))
        self.assertEqual(registry.get_connection(self.data, pm)["kind"], "pmcc_files")
        self.assertEqual(self.ctx(self.say(MISSED, folder=pm)), "")
        self.assertEqual(self.stop(folder=pm), {})

    def test_pm_folder_never_blocks(self):
        pm = os.path.join(self.tmp, "pm2")
        F.pmcc_folder(pm, team=True)
        self.start(pm)
        self.say(MISSED, folder=pm)
        self.assertEqual(self.stop(folder=pm), {})

    def test_md_folder_never_blocks(self):
        md = os.path.join(self.tmp, "md")
        F.md_folder(md)
        registry.save_connection(self.data, md, {"kind": "md_folder", "cfg": {"dir": os.path.join(md, "issues")}, "how": "asked"})
        self.say(MISSED, folder=md)
        self.assertEqual(self.stop(folder=md), {})

    def test_a_plain_folder_never_blocks(self):
        w = os.path.join(self.tmp, "plain")
        os.makedirs(w)
        self.say(MISSED, folder=w)
        self.assertEqual(self.stop(folder=w), {})


class LedgerPath(unittest.TestCase):
    """Mindshare 설치기는 훅 명령을 shlex.join 으로 만든다(mindshare/install.py) — 빈칸이나 ASCII 밖 글자(한글 폴더)가 든 경로는
    따옴표로 감싼다. 찾는 쪽이 --ledger 뒤 낱말을 빈칸까지 그대로 잘라 따옴표째 파일을 찾으면 연결이 안 된다."""

    def check(self, sub):
        d = F.tmpdir("it-ms-path-", self)
        root = os.path.join(d, "office")
        db = F.mindshare_db(os.path.join(d, sub, "book.sqlite"))
        make_ms_folder(root, db)
        own = onboard.owned_of(root)
        self.assertIsNotNone(own, sub)
        self.assertEqual((own["kind"], own["cfg"]["db"]), ("mindshare_ledger", db))
        return root, db

    def test_a_ledger_path_with_a_space_is_found(self):
        self.check("My Ledger")

    def test_a_ledger_path_with_korean_letters_is_found(self):
        self.check("장부")

    def test_the_plain_path_still_works(self):
        self.check("plain")

    def test_the_settings_local_file_is_read_too(self):
        d = F.tmpdir("it-ms-path-", self)
        root = os.path.join(d, "office")
        db = F.mindshare_db(os.path.join(d, "Two Words", "book.sqlite"))
        make_ms_folder(root, db, name="settings.local.json")
        self.assertEqual(onboard.owned_of(root)["cfg"]["db"], db)

    def test_the_command_front_comes_back_whole(self):
        from connectors import mindshare_ledger as ML
        root, db = self.check("Two Words")
        pre = ML.command_prefix(root)
        self.assertEqual(shlex.split(pre), [FAKE_PY, "-P", "-m", "mindshare.cli", "--project", root, "--ledger", db])

    def test_a_missing_ledger_is_not_connected(self):
        d = F.tmpdir("it-ms-path-", self)
        root = os.path.join(d, "office")
        make_ms_folder(root, os.path.join(d, "nowhere", "book.sqlite"))
        self.assertIsNone(onboard.owned_of(root))


if __name__ == "__main__":
    unittest.main()
