"""new_work — 사용자의 말이 「따로 남는 새 결과물을 맡기는 말」로 보이는지 글자 규칙으로 가른다. 같은 글이면 같은 답(모델 없음).

어디에 쓰나: 자기 장부가 있는 폴더(Mindshare)의 턴 끝 확인(lib/connect/ms_turn · 0.8.0). 그 폴더에서는 Claude 가 이슈를
그 장부 명령으로 만들어야 이슈 추적기 창에 줄이 생긴다. 이 판정은 「만들었나」를 턴 끝에 한 번 묻는 문턱일 뿐이다 — 막는 것은
말 하나에 한 번이고, 두 번째로 끝내면 지나간다. 그래서 틀려도(헛걸림) 드는 값은 한 번 더 끝내기다.

기준의 정본: PMCC command-center/lib/issue_slot.py 의 CRITERION(사용자 인터뷰로 정한 이슈 기준 2026-12-03 ·
ISS-2026-12-03-tracker-research-requests 「확정 기준」 · 1단계 detect v2). 이 파일은 그 사본이다 — 이 플러그인은 PMCC 가 없는
다른 맥에도 깔리므로 PMCC 코드를 가져다 쓸 수 없다. 정본과 다른 곳은 둘뿐이다(정본을 고치면 여기도 맞춘다):
  ① 「개선 요청」 줄: 결과물의 모양·방식을 바꿔 달라는 말(「목록 보여주는 방식 개선해줘」). 2026-12-04 Mindshare 에서 실제로
     놓친 말이 이 꼴이었다(ISS-2026-12-04-mindshare-subissue-miss · 정본 낱말 묶음으로는 안 걸린다 · checks/chk_ms_turn 정답표)
  ② 경로 빼기: 따옴표로 감싼 경로는 빈칸이 있어도 통째로 뺀다(화면 캡처를 끌어다 붙인 말 · 「스크린샷 2026-12-04 오전 8.45.02.png」)
  ③ 헛걸림 넷을 뺀다(실제 Mindshare 사람 말 1,266건에 되돌려 본 막힘 52건 표본에서 분명히 틀린 꼴만 · 2026-12-04):
     「이슈로 만들지 말고」(만들지 말라는 말이 「명시」에 걸림) · 「완료처리해줘」·「종결처리해줘」(닫기) → 「만들지 말라·닫기」 줄 ·
     「수정사항」·「수정요청사항」(지금 결과물 고침) → 고침 묶음 · 「만들어져 있는거야?」(묻는 말) → 「만들어」 뒤에 져·졌이면 안 셈
애매한 말을 어떻게 다룰지(가·나·다)는 사용자 결정이 아직 없다(DEC-20261203-266) — 분명한 경우만 「새 일」로 본다.
조사·확인 부탁(「확인해줘」)은 그 결정 전이라 걸지 않는다. 표준 라이브러리만 · 3.9.
"""
from __future__ import annotations

import collections
import re

# ═══ 새 일 알아보기 기준 — 바꿀 때는 이 블록(CRITERION)만 고친다(정본 PMCC issue_slot.CRITERION 과 같은 꼴) ═══
#   min_chars   이보다 짧은 말은 보지 않는다(태그·파일 경로를 뺀 길이)
#   words       낱말 묶음. 한 칸 = 정규식 조각 하나. 어디서 찾나: core = 태그·경로를 뺀 글 어디든 · start = 그 글 첫머리 · raw = 원래 글
#   rules       위에서부터 처음 맞는 줄이 답. (까닭 이름, 새 일인가, 모두 걸려야 하는 묶음, 하나라도 걸리면 안 되는 묶음)
#   examples    지어낸 예시와 기대 답(시험이 하나씩 돌려 본다)
CRITERION = {
    "sentence": ("사용자가 따로 남는 결과물(문서·HTML·시안·기능·보고서 · 「개선해줘」처럼 결과물을 새로 바꿔 달라는 말 포함)을 "
                 "맡기면, 그 턴에 이슈를 세우고 한 줄로 알린다."),
    "min_chars": 12,
    "words": {
        "explicit": ("core", ("별개 이슈", "별도 이슈", "메인 이슈로", "서브 이슈로", "엑스트라 이슈로",
                              "이슈로 (만들|넣|세워|등록)", "개선사항으로", "요청사항")),
        "make": ("core", ("만들어(?![져졌])", "그려", "추가해", "추가했으면", "추가하고", "추가가 가능", "넣어줘", "넣어 줘",
                          "정리하고 싶", "보여줘", "보여줄래", "모아줘", "모아줄래", "구상해", "설계해", "점검을 추가",
                          "정해주면", "활용하게", "사용하게 하")),
        "thing": ("core", ("html", "HTML", "페이지", "플로우 ?맵", "시안", "매뉴얼", "소개서", "보고서", "예시 ?화면",
                           "기능", "영역", "칸", "저장공간", "효과", "대시보드", "플러그인 형태", "룰")),
        "ask": ("core", ("해줘", "해 줘", "줄래", "주었으면", "줬으면", "주면", "했으면 좋겠", "가능해", "가능할까",
                         "가능한가", "할 수 있어", "있을까", "어때", "안돼", "싶어", "싶은데")),
        "redesign": ("core", ("다시 설계", "재설계", "설계하는 과정")),
        "feature_verb": ("core", ("추가", "넣", "개선", "새로")),
        # ① 개선 요청(이 사본에만): 바꿔 달라는 말 + 바꿀 대상이 결과물의 모양·방식
        "improve": ("core", ("개선해", "개선 ?좀", "개선 ?부탁", "개선했으면", "개선하자", "개선하고 싶",
                             "(새로|다시) 디자인해", "디자인을? (새로|다시) (해|만들|잡아)")),
        "surface": ("core", ("방식", "형태", "화면", "디자인", "목록", "팝업", "레이아웃", "UI", "UX", "ui", "ux",
                             "구성", "모양")),
        "speech_cmd": ("raw", ("<command-name>/(pstack:)?sharpen</command-name>", r"^\s*/(pstack:)?sharpen\b")),
        "answer_start": ("start", (r"\d", r"[1-9]\.", "추천", "응 (그렇게|진행|추천|알겠|바로|지워|그래)",
                                   "오케이 (다|완료|기다)", "PM 추천", "이대로", "바로 진행", "문안 그대로")),
        "fix": ("core", ("말고 ", "빠져있", "다르게 해줘", r"(ISS|MISC)-20\d\d-\d\d-\d\d-", "이어 ?가자", "작업 이어서",
                         "이어서 해", "수정 ?(요청 ?)?사항")),
        # ③ 만들지 말라·닫기(이 사본에만): 「명시」보다 앞에서 본다
        "no_new": ("core", ("이슈로 ?(만들|넣|세우|세워|등록하)지 ?말", "(완료|종결) ?처리")),
        "progress": ("core", ("어떻게 되어가", "어디까지", "진행 ?상황", "다 ?되면 알려", "기다릴게", "끝나면 알려",
                              "설명해줘", "설명해줄래", "알려줘$", "무엇을 보면")),
    },
    "rules": (
        ("만들지 말라·닫기", False, ("no_new",), ()),
        ("명시", True, ("explicit",), ()),
        ("고침·기존 이슈", False, ("fix",), ()),
        ("결정 답", False, ("answer_start",), ("speech_cmd",)),
        ("만들기+결과물", True, ("make", "thing"), ()),
        ("개선 요청", True, ("improve", "surface"), ()),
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
        ("오케이 다 되면 알려줘", False),
        ("2번으로 진행해줘", False),
        ("제목 말고 본문을 고쳐줘", False),
        ("그 페이지 어디까지 됐어?", False),
        ("이 문장 표현 좀 개선해줘 너무 길어", False),
        ("목록 화면 개선 작업은 어디까지 됐어?", False),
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
