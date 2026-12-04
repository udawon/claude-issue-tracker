"""new_work — 사용자의 말이 「따로 남는 새 결과물을 맡기는 말」로 보이는지 글자 규칙으로 가른다. 같은 글이면 같은 답(모델 없음).

어디에 쓰나: 자기 장부가 있는 폴더(Mindshare)의 턴 끝 확인(lib/connect/ms_turn · 0.8.0). 그 폴더에서는 Claude 가 이슈를
그 장부 명령으로 만들어야 이슈 추적기 창에 줄이 생긴다. 이 판정은 「만들었나」를 턴 끝에 한 번 묻는 문턱일 뿐이다 — 막는 것은
말 하나에 한 번이고, 두 번째로 끝내면 지나간다. 그래서 틀려도(헛걸림) 드는 값은 한 번 더 끝내기다. 대신 놓치면 아무 일도 안 일어난다
— 사용자 목적이 「알아서 척척 쌓는다」라서 놓침을 더 무겁게 본다(반증 2026-12-04: 새 결과물 말 30개 중 19개를 놓쳤다).

기준의 바탕: PMCC command-center/lib/issue_slot.py 의 CRITERION(사용자 인터뷰로 정한 이슈 기준 2026-12-03 ·
ISS-2026-12-03-tracker-research-requests 「확정 기준」 · 1단계 detect v2). 이 파일은 그 사본에서 출발했다 — 이 플러그인은 PMCC 가
없는 다른 맥에도 깔리므로 PMCC 코드를 가져다 쓸 수 없다. 정본과 다른 곳(정본을 고치면 여기도 견준다):
  ① 결과물 낱말을 둘로 나눴다 — 만드는 말(make·write)과 결과물(thing·artifact). 정본은 「만들어」 쪽 낱말이 좁아
     「써줘·작성해줘·뽑아줘·짜줘·잡아줘·만들자·제안해줘·붙여줘·남겨줘」와 「발표 자료·설명자료·배너 이미지·문안·템플릿·스크립트」를
     놓쳤다 → 「작성 요청」 줄. 결과물 낱말이 만드는 말 바로 앞(같은 문장 · 10자 안)에 있을 때만 건다 — 멀리 떨어진 「페이지」와
     「번호를 붙여줄래」를 엮지 않게(실제 대화 되돌림에서 나온 헛걸림)
  ② 결과물 단위로 바꿔 달라는 말 — 「개선해줘」(improve + surface) · 「바꿔줘·손봐줘·리뉴얼」(결과물 단위 바로 뒤 · 「결과물 바꾸기」 줄).
     ★「이 색 바꿔줘」처럼 결과물 안의 작은 부분을 고치는 말은 새 일이 아니다: 바꿀 대상이 결과물 단위(화면·페이지·목록·팝업·
     레이아웃·방식·형태·구성·흐름·UI·UX·디자인·대시보드)일 때만 새 일로 보고, 작은 부분 낱말(색·글자·폰트·오타·간격·여백·정렬·
     「○○만」)나 「○○ 형태로 바꿔줘」(그 꼴로 고쳐 달라는 말)가 함께 있으면 안 본다. 2026-12-04 놓친 말이 「○○ 보여주는 방식 개선해줘」로 ②의 꼴이었다
  ③ 「있었으면 좋겠어」 + 결과물(바라는 꼴로 맡기는 말)
  ④ 경로 빼기: 따옴표로 감싼 경로는 빈칸이 있어도 통째로 뺀다(화면 캡처를 끌어다 붙인 말)
  ⑤ 헛걸림 빼기: 「이슈로 만들지 말고」 · 「완료처리·종결처리」(닫기) → 맨 앞 「만들지 말라·닫기」 줄 ·
     「수정사항」 · 「수정요청사항」 · 「개선 요청사항이 있어」(지금 결과물 고침 목록) → 「명시」보다 앞 「고침 목록」 줄(반증: 「명시」가
     「요청사항」을 먼저 잡아 「수정 요청사항이야 1. …」이 새 일이 됐다) · 「만들어져 있는거야?」(묻는 말) → 「만들어」 뒤에 져·졌이면 안 셈 ·
     「상태 보여줄래」(보여 주기만) → 「보여줘」는 결과물 낱말(thing)과 함께일 때만 새 일(「만들기+부탁」에서 뺌) ·
     결과물 낱말(thing)에 「목업」을 더함(「시안」과 같은 것 · 「어떻게 바꿀건지 목업으로 보여줄래?」)
잰 숫자(checks/chk_ms_turn 의 정답표 · 반증 세트 그대로): 새 결과물 말 30개 놓침 19 → 0 · 실제 대화에서 놓친 5개 → 0 ·
새 일 아닌 흔한 말 46개 헛걸림 1 → 0. 실제 Mindshare 대화 되돌림(그 턴에 새 이슈가 없어 한 번 막혔을 말)은 ISS 보고에 적는다.
애매한 말을 어떻게 다룰지(가·나·다)는 사용자 결정이 아직 없다(DEC-20261203-266). 조사·확인 부탁(「확인해줘」)은 걸지 않는다.
표준 라이브러리만 · 3.9.
"""
from __future__ import annotations

import collections
import re

# ═══ 새 일 알아보기 기준 — 바꿀 때는 이 블록(CRITERION)만 고친다(정본 PMCC issue_slot.CRITERION 과 같은 꼴) ═══
#   min_chars   이보다 짧은 말은 보지 않는다(태그·파일 경로를 뺀 길이)
#   words       낱말 묶음. 한 칸 = 정규식 조각 하나. 어디서 찾나: core = 태그·경로를 뺀 글 어디든 · start = 그 글 첫머리 · raw = 원래 글
#   rules       위에서부터 처음 맞는 줄이 답. (까닭 이름, 새 일인가, 모두 걸려야 하는 묶음, 하나라도 걸리면 안 되는 묶음)
#   examples    지어낸 예시와 기대 답(시험이 하나씩 돌려 본다)
_ASKV = "(줘|줄래|주세요|주면|줬으면|주었으면|줘볼래|봐)"          # 부탁 꼬리(「써줘」 「써 줄래」 「제안해줘볼래」)
_NOT_HANGUL = "(?:^|(?<![가-힣]))"                              # 앞이 한글이 아님(「진짜 줘」「그걸로 써줘(쓰다=사용)」를 안 셈)
_NEAR = "[^.?!\n]{0,10}?"                                     # 결과물 낱말과 만드는 말 사이: 같은 문장 · 10자 안(그 결과물을 만드는 말일 때만)
_WRITE = (_NOT_HANGUL + "써 ?" + _ASKV, "작성해", "작성 ?부탁", "뽑아 ?" + _ASKV, _NOT_HANGUL + "짜 ?" + _ASKV,
          "잡아 ?" + _ASKV, "만들어 ?" + _ASKV, "만들자", "만들어 ?보자", "붙여 ?" + _ASKV, "남겨 ?" + _ASKV,
          "제안해 ?" + _ASKV, "그려 ?" + _ASKV, "정리해 ?" + _ASKV, "준비해 ?" + _ASKV)
_ARTIFACT = ("자료", "문서", "초안", "문안", "카피", "템플릿", "양식", "비교표", "가격표", "요약표", "일정표", "표로", "표를",
             "엑셀", "시트", "스크립트", "리포트", "보고서", "목업", "이미지", "배너", "그래프", "차트", "설문", "문항", "메일",
             "안내문", "공지문", "기획서", "제안서", "가이드", "설명서", "매뉴얼", "슬라이드", "시각화", "리스트", "다이어그램",
             "흐름도", "시안", "페이지", "html", "HTML", "소개서", "플로우 ?맵", "대시보드", "랜딩", r"\d ?(개|가지|안)(?![가-힣])",
             "[두세네] ?(가지|개)", "몇 ?(개|가지)")
_CHANGE = ("바꿔 ?" + _ASKV, "손봐 ?" + _ASKV, "리뉴얼", "갈아엎", "뜯어고쳐")
_UNIT = ("화면", "페이지", "레이아웃", "목록", "팝업", "방식", "형태", "구성", "흐름", "UI", "UX", "ui", "ux", "디자인",
         "대시보드", "랜딩")
_WISH = ("있었으면 좋겠", "있으면 좋겠", "생겼으면 좋겠", "생기면 좋겠")


def _near(objs, verbs):
    """결과물 낱말(objs)이 만드는 말(verbs) 바로 앞(같은 문장 · 10자 안)에 있을 때만 걸리는 정규식 조각 하나."""
    return "(%s)%s(%s)" % ("|".join(objs), _NEAR, "|".join(verbs))


CRITERION = {
    "sentence": ("사용자가 따로 남는 결과물(문서·HTML·시안·기능·보고서 · 「개선해줘」처럼 결과물을 새로 바꿔 달라는 말 포함)을 "
                 "맡기면, 그 턴에 이슈를 세우고 한 줄로 알린다."),
    "min_chars": 12,
    "words": {
        "no_new": ("core", ("이슈로 ?(만들|넣|세우|세워|등록하)지 ?말", "(완료|종결) ?처리")),
        "fix_list": ("core", ("(수정|개선) ?요청 ?사항", "수정 ?사항")),
        "explicit": ("core", ("별개 이슈", "별도 이슈", "메인 이슈로", "서브 이슈로", "엑스트라 이슈로",
                              "이슈로 (만들|넣|세워|등록)", "개선사항으로", "요청사항")),
        "make": ("core", ("만들어(?![져졌])", "그려", "추가해", "추가했으면", "추가하고", "추가가 가능", "넣어줘", "넣어 줘",
                          "정리하고 싶", "모아줘", "모아줄래", "구상해", "설계해", "점검을 추가",
                          "정해주면", "활용하게", "사용하게 하")),
        "show": ("core", ("보여줘", "보여줄래")),
        "thing": ("core", ("html", "HTML", "페이지", "플로우 ?맵", "시안", "목업", "매뉴얼", "소개서", "보고서", "예시 ?화면",
                           "기능", "영역", "칸", "저장공간", "효과", "대시보드", "플러그인 형태", "룰")),
        # ① 작성 요청: 결과물 낱말 바로 뒤(10자 안)에 만들어 내는 말 — 「보고서 작성해줘」 「초안 써줘」 「시안을 3개 정도 제안해줘」
        "write_obj": ("core", (_near(_ARTIFACT, _WRITE),)),
        # ② 결과물 단위로 바꿔 달라는 말 — 작은 부분 고침은 안 본다
        "improve": ("core", ("개선해", "개선 ?좀", "개선 ?부탁", "개선했으면", "개선하자", "개선하고 싶",
                             "(새로|다시) 디자인해", "디자인을? (새로|다시) (해|만들|잡아)")),
        "surface": ("core", ("방식", "형태", "화면", "디자인", "목록", "팝업", "레이아웃", "UI", "UX", "ui", "ux",
                             "구성", "모양")),
        "change_obj": ("core", (_near(_UNIT, _CHANGE),)),
        # 작은 부분 고침 · 「○○ 형태로 바꿔줘」(그 꼴로 고쳐 달라는 말)는 새 일이 아니다
        "small_part": ("core", ("색", "글자", "글씨", "폰트", "오타", "띄어쓰기", "간격", "여백", "정렬", "[가-힣]만 ",
                                "(형태|방식|모양)으?로 (바꿔|손봐)")),
        # ③ 바라는 꼴: 결과물 낱말 바로 뒤에 「있었으면 좋겠어」
        "wish_obj": ("core", (_near(_ARTIFACT, _WISH),)),
        "ask": ("core", ("해줘", "해 줘", "줄래", "주었으면", "줬으면", "주면", "했으면 좋겠", "가능해", "가능할까",
                         "가능한가", "할 수 있어", "있을까", "어때", "안돼", "싶어", "싶은데")),
        "redesign": ("core", ("다시 설계", "재설계", "설계하는 과정")),
        "feature_verb": ("core", ("추가", "넣", "개선", "새로")),
        "speech_cmd": ("raw", ("<command-name>/(pstack:)?sharpen</command-name>", r"^\s*/(pstack:)?sharpen\b")),
        "answer_start": ("start", (r"\d", r"[1-9]\.", "추천", "응 (그렇게|진행|추천|알겠|바로|지워|그래)",
                                   "오케이 (다|완료|기다)", "PM 추천", "이대로", "바로 진행", "문안 그대로")),
        "fix": ("core", ("말고 ", "빠져있", "다르게 해줘", r"(ISS|MISC)-20\d\d-\d\d-\d\d-", "이어 ?가자", "작업 이어서",
                         "이어서 해")),
        "progress": ("core", ("어떻게 되어가", "어디까지", "진행 ?상황", "다 ?되면 알려", "기다릴게", "끝나면 알려",
                              "설명해줘", "설명해줄래", "알려줘$", "무엇을 보면")),
    },
    "rules": (
        ("만들지 말라·닫기", False, ("no_new",), ()),
        ("고침 목록", False, ("fix_list",), ()),
        ("명시", True, ("explicit",), ()),
        ("고침·기존 이슈", False, ("fix",), ()),
        ("결정 답", False, ("answer_start",), ("speech_cmd",)),
        ("만들기+결과물", True, ("make", "thing"), ()),
        ("보여주기+결과물", True, ("show", "thing"), ()),
        ("작성 요청", True, ("write_obj",), ()),
        ("결과물 바꾸기", True, ("change_obj",), ("small_part",)),
        ("개선 요청", True, ("improve", "surface"), ()),
        ("바라는 결과물", True, ("wish_obj",), ()),
        ("다시 설계", True, ("redesign",), ()),
        ("진행·질문", False, ("progress",), ()),
        ("다듬기 명령", True, ("speech_cmd",), ()),
        ("만들기+부탁", True, ("make", "ask"), ()),
        ("기능 요청", True, ("thing", "feature_verb", "ask"), ()),
    ),
    "short_reason": "짧음",
    "default_reason": "-",
    "examples": (
        ("지난 회의 순서를 HTML 페이지로 만들어서 보여줘", True),
        ("이 건은 별개 이슈로 세워서 따로 관리하자", True),
        ("알림 기능은 꺼두고 처음부터 다시 설계하자", True),
        ("진행상황을 한눈에 보는 대시보드 페이지 만들어줘", True),
        ("설정 화면에서 목록 보여주는 방식도 개선해줘", True),
        ("이번 분기 결과 보고서 작성해줘", True),
        ("주문 화면 레이아웃 바꿔줘 버튼이 너무 아래야", True),
        ("오케이 다 되면 알려줘", False),
        ("2번으로 진행해줘", False),
        ("제목 말고 본문을 고쳐줘", False),
        ("그 페이지 어디까지 됐어?", False),
        ("이 문장 표현 좀 개선해줘 너무 길어", False),
        ("목록 화면 개선 작업은 어디까지 됐어?", False),
        ("주문 화면 버튼 색만 파랑으로 바꿔줘", False),
        ("먼저 넓은 화면 기준으로 수정요청사항이야. 1. 두 상자 크기를 같게 해줘", False),
    ),
}

_WHERE = ("core", "start", "raw")
_Group = collections.namedtuple("_Group", "where rx")
_Judge = collections.namedtuple("_Judge", "min_chars short default rules")


def compile_criterion(c):
    """CRITERION 꼴 → 판정에 쓰는 꼴. 어디 하나라도 틀리면 ValueError(일부만 적용하지 않는다)."""
    try:
        groups = {}
        for name, (where, words) in c["words"].items():
            if where not in _WHERE or not words or not all(isinstance(w, str) and w for w in words):
                raise ValueError("낱말 묶음 %r 이 틀렸습니다" % name)
            body = "(" + "|".join(words) + ")"
            groups[name] = _Group(where, re.compile((r"^\s*" + body) if where == "start" else body))
        rules = []
        for reason, verdict, need, unless in c["rules"]:
            if not isinstance(verdict, bool) or not need or not isinstance(reason, str) or not reason:
                raise ValueError("규칙 %r 이 틀렸습니다" % (reason,))
            for g in tuple(need) + tuple(unless):
                if g not in groups:
                    raise ValueError("규칙 %r 의 묶음 %r 이 없습니다" % (reason, g))
            rules.append((reason, verdict, tuple(groups[g] for g in need), tuple(groups[g] for g in unless)))
        n = c["min_chars"]
        if not isinstance(n, int) or n < 0:
            raise ValueError("min_chars 가 틀렸습니다")
        return _Judge(n, str(c["short_reason"]), str(c["default_reason"]), tuple(rules))
    except (KeyError, TypeError, re.error) as e:
        raise ValueError("기준을 읽지 못했습니다: %r" % e) from e


_JUDGE = compile_criterion(CRITERION)
_QUOTED_PATH = re.compile(r"""(['"])(?:~|/(?:Users|var|private|tmp|Volumes|home))/[^'"\n]*\1""")
_BARE_PATH = re.compile(r"'?/(Users|var|private|tmp)/[^'\s]+'?")


def _core(text):
    t = re.sub(r"<pasted_content[^>]*>.*?</pasted_content>", " ", text, flags=re.S)
    t = _QUOTED_PATH.sub(" ", t)                  # ② 빈칸이 든 경로(화면 캡처)를 통째로
    t = _BARE_PATH.sub(" ", t)
    return re.sub(r"<[^>]+>", " ", t)


def _hit(group, raw, core):
    if group.where == "raw":
        return bool(group.rx.search(raw))
    if group.where == "start":
        return bool(group.rx.match(core.strip()))
    return bool(group.rx.search(core))


def looks_like_new_work(text, criterion=None):
    """→ (새 결과물을 맡기는 말로 보이나, 까닭). criterion 을 주면 그 기준으로 본다(시험 · 미리 대 보기)."""
    j = _JUDGE if criterion is None else compile_criterion(criterion)
    raw = text if isinstance(text, str) else ""
    core = _core(raw)
    if len(core.strip()) < j.min_chars:
        return False, j.short
    for reason, verdict, need, unless in j.rules:
        if all(_hit(g, raw, core) for g in need) and not any(_hit(g, raw, core) for g in unless):
            return verdict, reason
    return False, j.default
