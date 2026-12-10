"""창 목록 두 줄 시험 — 이름이 긴 장부는 줄마다 두 줄(위 제목 · 아래 날짜 뗀 코드명), 번호가 짧은 장부는 지금처럼 한 줄.

2026-12-01 원님: 「우리가 이슈명을 길게 늘어뜨렸잖아? 그래서 이슈 추적기 스티키에서 보기에도 좋지 않은데 개선할 수 있는 방법
있을까? 그렇다고 모든 이슈를 2줄보기로 바꾸자니 PMCC나 Mindshare는 이슈번호를 간략하게 사용한단 말이지」 → PM 추천 채택.

가르는 기준(화면 하나 = 자료 하나):
  창은 한 번에 한 곳의 자료만 그린다(lib/connect/feed.py payload_for 가 고른 곳 하나 · 탭을 바꾸거나 자동으로 따라가면
  자료가 통째로 바뀐다 · 「모아 보기」는 같은 자료의 메인 이슈를 칸으로 늘어놓은 것). 그래서 판정은 줄마다가 아니라 자료마다
  한 번 한다: 자료 안에 ISS-YYMMDD-코드명 번호가 하나라도 있으면 그 화면의 이슈 줄을 모두 두 줄로 그린다. 한 폴더 기록에
  옛 글자 번호(A · A-1)와 새 이름이 섞여 있어도 줄 높이가 고르다(옛 번호 줄도 아래 줄에 A-1 을 적는다).

지킬 것:
  LongNameView  판정: 새 이름이 하나라도 있으면 두 줄(끝난 이슈만 새 이름이어도) · PMCC 번호·BK-n·#n·옛 글자 번호만이면 한 줄
  TwoLineRows   두 줄 줄: 위 줄 = 제목 + (접힌 수) + 오른쪽 상태 · 아래 줄 = 날짜 뗀 코드명(작은 회색) · 날짜 붙은 전체 이름은
                화면 글에 안 나온다(읽어 주기 글·풍선·복사에만)
                잊힌 줄은 위 줄 = 제목만(지금처럼 제목 자리를 넓힌다) · 아래 줄 = 코드명 + 오른쪽에 빨간 점과 잊힌 날수
                섞인 기록의 옛 번호 줄도 두 줄 · 끝난 이슈 펼친 줄도 두 줄 · 접힌 줄·「끝난 메인 이슈 N개」 줄은 그대로 한 줄
  OneLineRows   번호가 짧은 장부는 지금 그대로(번호 + 제목 + 상태 한 줄 · 잊힌 줄은 지금의 두 줄)
  FullNameTips  반증 V5: 방사형 마디의 읽어 주기 글과 나무 머리 풍선에 안쪽 번호(IT-n)가 남아 있었다 → 전체 이름으로
                모아 보기 칸에도 마우스를 올리면 전체 이름
  DetachedMark  떼어 낸 메인(Mindshare 장부 · 플러그인 자체)은 제목 바로 아래 줄에 「(<옛 부모>에서 파생)」 · 모르면 「(파생)」 ·
                목록 글과 같은 문구(support.DERIVED_CASES 한 표) ·
                진짜 메인·서브 줄은 표시 없음 · 풍선·읽어 주기 글에도 · 3층보다 깊은 줄도 그린다 ·
                「에서 파생)」 꼬리는 줄지 않는 조각(옛 부모 이름만 말줄임 · 같은 줄 코드명이 먼저 줆) ·
                이름이 긴 장부의 잊힌 줄은 표시를 셋째 줄로(반증 2026-12-02: 340 폭에서 「파생」이 잘림)
  StateLegend   바닥줄 아래 한 줄: 「진행 = 7일 안에 손댐 · 보류는 기다릴 날짜·조건이 적힌 것만」 · 마우스를 올리면 잊힘 날수까지
  QuestionMark  사용자 답을 기다리는 Mindshare 결정 카드가 걸린 이슈 줄은 제목 아래 줄에 「답 기다리는 질문 N」(서브·엑스트라도 ·
                날짜·다른 이슈 기다림은 안 셈 · 파생 표시와 한 줄 · 잊힌 줄·두 줄 보기·이름이 긴 장부는 이미 있는 아래 줄에 · 풍선에도 · 0.8.0)
"""
from __future__ import annotations

import json
import os
import subprocess
import unittest

import support as F  # noqa: E402  창 띄우기 덫 · 임시 폴더

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
HTML_FILE = os.path.join(PLUGIN, "window", "issue_window.html")
OSASCRIPT = "/usr/bin/osascript"

# 화면 요소 흉내(맥 기본 JavaScript 에는 문서가 없다) — 목록 줄 함수가 쓰는 것만
FAKE_DOM = r"""
function Nd(tag){this.tag=tag;this.className='';this.children=[];this.attrs={};this.dataset={};this._t='';var s=this;
  this.classList={add:function(c){var a=s.className?s.className.split(' '):[];if(a.indexOf(c)<0)a.push(c);s.className=a.join(' ');},
    contains:function(c){return (' '+s.className+' ').indexOf(' '+c+' ')>=0;},remove:function(){}};}
Nd.prototype.appendChild=function(c){this.children.push(c);return c;};
Nd.prototype.setAttribute=function(k,v){this.attrs[k]=String(v);};
Nd.prototype.getAttribute=function(k){return this.attrs[k];};
Object.defineProperty(Nd.prototype,'textContent',{get:function(){return this._t+this.children.map(function(c){return c.textContent;}).join('');},
  set:function(v){this._t=String(v);this.children=[];}});
var document={createElement:function(t){return new Nd(t);},createElementNS:function(ns,t){return new Nd(t);},
  createTextNode:function(t){var n=new Nd('#text');n._t=String(t);return n;}};
var SVGNS='';
function el(tag,cls,txt){var e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e;}
function sv(tag,a){var e=document.createElementNS(SVGNS,tag);if(a)for(var k in a)if(a[k]!=null)e.setAttribute(k,a[k]);return e;}
function chev(){return sv('svg');}
function check(){return sv('svg');}
function Sticky(){}
function kids(n){return n.children.filter(function(c){return c.tag!=='#text'||c._t;});}
function has(n,c){return n.classList.contains(c);}
function find(n,c){if(n.classList&&has(n,c))return n;for(var i=0;i<n.children.length;i++){var r=find(n.children[i],c);if(r)return r;}return null;}
/* 줄 모양을 사람이 읽을 꼴로: [[줄 이름, [칸 이름=글자, …]], …] */
function shape(li){var b=li.children.filter(function(c){return has(c,'rb');})[0],cx=find(b,'cx');
  return {li:li.className,cx:cx.className,aria:b.getAttribute('aria-label'),
    lines:kids(cx).map(function(ln){return [ln.className,kids(ln).map(function(c){return (c.className||'#')+'='+c.textContent;})];})};}
function T(nodes,fin){return {meta:null,trees:[{root:nodes[0].id,code:nodes[0].code,nodes:nodes}],finished_trees:fin||[]};}
function N(id,code,title,state,depth,days){return {id:id,code:code,title:title,state:state,depth:depth||0,days:days||0,parent:null};}
function rowsOf(t,lv){var s=Object.create(Sticky.prototype);s.lv=lv||'da';s.st={finOpen:false};s.T=t;s.M=model(t);
  var tr=s.M.trees[0],L=fullLines(tr);return L.map(function(ln,i){return shape(s.lRow(ln,L,i,tr));});}
function cells(t){var s=Object.create(Sticky.prototype);s.lv='da';s.st={};s.rs={};s.T=t;s.M=model(t);s.tool=el('div');s.body=el('div');
  s.rGrid();var g=find(s.body,'cgrid');return g.children.map(function(c){return {title:c.title,parts:kids(c).filter(function(x){return x.tag!=='svg';})
    .map(function(x){return (x.className||'#')+'='+x.textContent;})};});}
function finRow(t){var s=Object.create(Sticky.prototype);s.lv='da';s.st={finOpen:true};s.T=t;s.M=model(t);var f=s.M.finished[0];
  return shape(s.lRow({kind:'finitem',depth:0,n:{id:f.root,code:f.code,title:f.title,state:'끝남'}},[0],0,null));}
"""


@unittest.skipUnless(os.path.exists(OSASCRIPT), "맥 기본 JavaScript(osascript)가 없는 기계")
class _Rows(unittest.TestCase):
    def html(self):
        return F.read(HTML_FILE)

    def js(self, expr):
        src = self.html()
        a = src.index("⟦배치 판단 시작⟧")
        a = src.rfind("\n", 0, a) + 1
        b = src.find("\n", src.index("⟦빛 판단 끝⟧"))     # 배치 판단 + 바로 뒤 빛 판단(「지금 일하는 중」 · 2026-12-10 · 모아 보기 칸이 쓴다)
        c = src.index("Sticky.prototype.lGutter")
        d = src.index("/* ── 방사형 ── */")
        e = src.index("Sticky.prototype.rNode")
        f = src.index("Sticky.prototype.growIn")
        g = src.index("Sticky.prototype.rGrid")
        h = src.index("Sticky.prototype.nodeById")
        prelude = ("var FORG={'잊혀져가는':1,'잊혀진':1};var ORDER=['끝남','진행','보류','잊혀져가는','잊혀진','파일 없음'];"
                   "var SCLS={'끝남':'done','진행':'run','보류':'hold','잊혀져가는':'fade','잊혀진':'gone','파일 없음':'ghost'};"
                   "var CAP=3;function tw(t,s,w){return t.length*s*0.6;}\n")
        prog = os.path.join(F.tmpdir("it-rows-js-", self), "p.js")
        with open(prog, "w", encoding="utf-8") as fh:
            fh.write(prelude + FAKE_DOM + src[a:b] + "\n" + src[c:d] + "\n" + src[e:f] + "\n" + src[g:h] +
                     "\nJSON.stringify(" + expr + ");\n")
        r = subprocess.run([OSASCRIPT, "-l", "JavaScript", prog], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)


LONG = ("[N('IT-1','ISS-261201-login-error-fix','로그인 오류 고치기','진행',0),"
        "N('IT-2','ISS-261201-pay-screen','결제 화면 정리','잊혀진',1,16),"
        "N('IT-3','ISS-261201-copy-tone','문구 다듬기','끝남',1)]")
SHORT = ("[N('ISS-2026-01-15-sample-plugin-work','A','범용 이슈 추적기','진행',0),"
         "N('ISS-2026-11-27-x','A-1','이슈 창 고치기','잊혀진',1,16)]")
MIXED = ("[N('IT-1','A','옛 메인','진행',0),N('IT-4','ISS-261201-new-sub-work','새 서브','진행',1),"
         "N('IT-2','A-1','옛 서브','보류',1)]")


class LongNameView(_Rows):
    def test_any_new_name_in_the_data_turns_the_whole_view_to_two_lines(self):
        got = self.js("[model(T(%s)).nm, model(T(%s)).nm, model(T(%s)).nm]" % (LONG, SHORT, MIXED))
        self.assertEqual(got, [True, False, True])

    def test_short_numbers_from_other_ledgers_stay_one_line(self):
        got = self.js("[model(T([N('BK-3','BK-3','장부 일','진행',0)])).nm, model(T([N('#12','#12','깃허브 일','진행',0)])).nm,"
                      "model(T([N('ISS-2026-12-01-long-pmcc-id','B','PM 일','진행',0)])).nm, model({meta:null,trees:[],finished_trees:[]}).nm]")
        self.assertEqual(got, [False, False, False, False])                 # PMCC 의 긴 ISS- 아이디는 번호가 아니다(번호는 B)

    def test_a_new_name_only_among_finished_issues_still_counts(self):
        got = self.js("model(T(%s,[{root:'IT-9',code:'ISS-261130-old-done-work',title:'끝난 일',state:'끝남'}])).nm" % SHORT)
        self.assertTrue(got)


class TwoLineRows(_Rows):
    def test_title_on_top_with_state_on_the_right_and_the_short_name_below(self):
        main = self.js("rowsOf(T(%s))[0]" % LONG)
        self.assertIn("nm", main["cx"].split())
        self.assertIn("nml", main["li"].split())                            # 줄 높이·표시점 자리는 줄(li) 단위로 맞춘다
        self.assertEqual(len(main["lines"]), 2, main)
        top, below = main["lines"]
        self.assertEqual([c.split("=")[0] for c in top[1]], ["tt", "st"])
        self.assertEqual(top[1][0], "tt=로그인 오류 고치기")
        self.assertEqual(top[1][1], "st=진행")
        self.assertEqual(below[1], ["cd=login-error-fix"])
        self.assertIn("ISS-261201-login-error-fix", main["aria"])           # 읽어 주기 글은 전체 이름

    def test_forgotten_row_keeps_the_title_line_wide_and_puts_the_red_state_below(self):
        sub = self.js("rowsOf(T(%s))[1]" % LONG)
        top, below = sub["lines"]
        self.assertEqual(top[1], ["tt=결제 화면 정리"])
        self.assertEqual([c.split("=")[0] for c in below[1]], ["cd", "st"])
        self.assertEqual(below[1][0], "cd=pay-screen")
        self.assertEqual(below[1][1], "st=잊혀진 16일")

    def test_no_dated_full_name_is_drawn_as_row_text(self):
        rows = self.js("rowsOf(T(%s)).map(function(r){return r.lines.map(function(l){return l[1].join('|');}).join('/');})" % LONG)
        self.assertEqual(len(rows), 3)
        for r in rows:
            self.assertNotIn("ISS-261201", r)
            self.assertNotIn("IT-", r)

    def test_mixed_folder_rows_are_all_two_lines_and_the_old_number_sits_below(self):
        rows = self.js("rowsOf(T(%s))" % MIXED)
        self.assertEqual([len(r["lines"]) for r in rows], [2, 2, 2])
        self.assertEqual(rows[0]["lines"][1][1], ["cd=A"])
        self.assertEqual(rows[1]["lines"][1][1], ["cd=new-sub-work"])

    def test_finished_item_rows_follow_the_view_and_the_folded_summary_does_not(self):
        fin = self.js("finRow(T(%s,[{root:'IT-9',code:'ISS-261130-old-done-work',title:'끝난 일',state:'끝남'}]))" % LONG)
        self.assertEqual(len(fin["lines"]), 2)
        self.assertEqual(fin["lines"][1][1], ["cd=old-done-work"])
        summ = self.js("(function(){var t=T(%s),s=Object.create(Sticky.prototype);s.lv='da';s.st={};s.T=t;s.M=model(t);"
                       "var tr=s.M.trees[0],L=[{kind:'main',n:tr.root,depth:0},{kind:'summary',depth:1,counts:[['진행',2]],root:tr.root.id}];"
                       "return shape(s.lRow(L[1],L,1,tr));})()" % LONG)
        self.assertNotIn("nm", summ["cx"].split())
        self.assertEqual(len(summ["lines"]), 1)

    def test_css_gives_the_name_line_small_grey_type_and_even_row_heights(self):
        src = self.html()
        for need in (".cx.nm", ".l2n"):
            self.assertIn(need, src)
        rule = src[src.index(".l2n{"):src.index("}", src.index(".l2n{"))]
        self.assertIn("color:var(--text-2)", rule)
        self.assertIn("white-space:nowrap", rule)
        for lv in ("lv-main", "lv-sub", "lv-ex", "lv-fi"):
            self.assertIn(".win.v6 li.nml.%s > .rb{min-height:" % lv, src)  # 한 화면 안 같은 단계 줄은 높이가 같다
        for lv in ("lv-main", "lv-sub", "lv-ex"):
            self.assertIn(".win.v6 li.nml.%s{--mid:" % lv, src)            # 표시점·잇는 선은 위 줄(제목) 가운데에


class OneLineRows(_Rows):
    def test_short_number_ledger_rows_are_drawn_exactly_as_before(self):
        rows = self.js("rowsOf(T(%s))" % SHORT)
        main, sub = rows
        self.assertNotIn("nm", main["cx"].split())
        self.assertNotIn("nml", main["li"].split())
        self.assertEqual(len(main["lines"]), 1)
        self.assertEqual([c.split("=")[0] for c in main["lines"][0][1]], ["cd", "tt", "st"])
        self.assertEqual(main["lines"][0][1][0], "cd=A")
        self.assertIn("fg2", sub["cx"].split())                             # 잊힌 줄은 지금처럼 상태를 아래 줄로
        self.assertEqual([c.split("=")[0] for c in sub["lines"][0][1]], ["cd", "tt"])


class FullNameTips(_Rows):
    def test_radial_node_reading_text_names_the_issue_not_the_inner_number(self):
        aria = self.js("(function(){var n=N('IT-7','ISS-261201-login-fix','로그인 고치기','진행',1);"
                       "return Sticky.prototype.rNode({kind:'node',n:n,depth:1,x:0,y:0,lab:null}).getAttribute('aria-label');})()")
        self.assertIn("ISS-261201-login-fix", aria)
        self.assertNotIn("IT-7", aria)
        other = self.js("(function(){var n=N('ISS-2026-11-30-x','A','PM 일','진행',1);"
                        "return Sticky.prototype.rNode({kind:'node',n:n,depth:1,x:0,y:0,lab:null}).getAttribute('aria-label');})()")
        self.assertIn("ISS-2026-11-30-x", other)                            # PMCC 는 지금처럼 그 아이디

    def test_tip_text_gives_the_full_name_once(self):
        got = self.js("[tipText(N('IT-7','ISS-261201-login-fix','로그인 고치기','진행')),"
                      "tipText(N('ISS-2026-11-30-x','A','PM 일','진행')),tipText(N('#12','#12','깃허브 일','진행')),"
                      "tipText(N('IT-3',null,'번호 없는 일','진행'))]")
        self.assertEqual(got, ["ISS-261201-login-fix 로그인 고치기", "A PM 일 · ISS-2026-11-30-x", "#12 깃허브 일",
                               "번호 없는 일 · IT-3"])

    def test_grid_cells_follow_the_view_title_then_short_name_below(self):
        two = ("[N('IT-1','ISS-261201-login-error-fix','로그인 오류 고치기','진행',0),N('IT-2','ISS-261201-pay-screen','결제','진행',1)]")
        t = "{meta:null,trees:[{root:'IT-1',code:'ISS-261201-login-error-fix',nodes:%s},{root:'IT-9',code:'ISS-261201-mail-fix',nodes:[N('IT-9','ISS-261201-mail-fix','메일 고치기','진행',0)]}],finished_trees:[]}" % two
        cs = self.js("cells(%s)" % t)
        first = cs[0]["parts"]
        self.assertEqual([p.split("=")[0] for p in first], ["cl-l1", "cl-t", "cl-n"])   # 상태 · 제목 · 아래 코드명
        self.assertNotIn("login-error-fix", first[0])                       # 위 줄에서 번호가 상태와 자리를 다투지 않는다
        self.assertEqual(first[2], "cl-n=login-error-fix")
        self.assertEqual(cs[0]["title"], "ISS-261201-login-error-fix 로그인 오류 고치기")
        short = ("{meta:null,trees:[{root:'P1',code:'A',nodes:[N('P1','A','PM 일','진행',0)]},"
                 "{root:'P2',code:'B',nodes:[N('P2','B','PM 일 둘','진행',0)]}],finished_trees:[]}")
        cs2 = self.js("cells(%s)" % short)
        self.assertEqual([p.split("=")[0] for p in cs2[0]["parts"]], ["cl-l1", "cl-t"])   # 짧은 번호는 지금처럼
        self.assertIn("A", cs2[0]["parts"][0])

    def test_tree_head_and_grid_cells_use_the_tip_text(self):
        src = self.html()
        rt = src[src.index("Sticky.prototype.rTree"):src.index("Sticky.prototype.rNode")]
        self.assertIn("h.title=tipText(tr.root)", rt)
        self.assertNotIn("tr.root.id;t.appendChild(h)", rt)
        grid = src[src.index("Sticky.prototype.rGrid"):src.index("Sticky.prototype.mini")]
        self.assertIn("c.title=tipText(tr.root)", grid)


def det(n, frm):
    """노드 꼴(창 자료) 하나에 떼어 냄 칸을 붙인다(lib/connect/payload 가 맨 위 이슈에만 싣는 detached_from)."""
    return "Object.assign(%s,{detached:true,detached_from:%s})" % (n, json.dumps(frm))


class DetachedMark(_Rows):
    """2026-12-02 Mindshare 점검 글(판 89283f908a0f): 부모가 닫혀 맨 위로 떼어 낸 일 134건(열린 메인 63건 중 45건)이 진짜 메인과 똑같이
    보였다. 플러그인 자체 이슈의 목록 글과 같은 문구 · 옛 부모를 모르면 짧게.
    문구: 2026-12-02 원님 「떼어 낸 이슈의 경우 "파생"단어를 사용해줘」 → 같은 날 「생각해보니 '~~에서 파생' 이거면 충분할거 같아!」 →
    「(EN-1-10에서 파생)」 · 모르면 「(파생)」.
    자리: 목록 글은 제목 바로 뒤 같은 줄이지만, 340 폭 창에서 같은 줄에 두면 제목과 표시가 둘 다 잘렸다(2026-12-02 캡처
    「표 양식 ...  (ISS-261202-quarter-report 에서 떼어 …」 · 「(EN-1-12 에서 떼...」). 그래서 제목 바로 아래 줄에 둔다.
    이름은 창이 줄에 쓰는 꼴(ISS-YYMMDD- 를 뗀 코드명)로 · 풍선·읽어 주기 글은 전체 이름."""

    def test_a_detached_main_shows_its_old_parent_right_under_the_title(self):
        row = self.js("rowsOf(T([%s]))[0]" % det("N('EQ','EQ','결제 화면 정리','진행',0)", "EN-1-10"))
        self.assertEqual(row["lines"], [["l1", ["cd=EQ", "tt=결제 화면 정리", "st=진행"]], ["l2d", ["df=(EN-1-10에서 파생)"]]])
        self.assertIn("dml", row["li"].split())                             # 두 줄 높이는 줄(li) 단위로 맞춘다
        self.assertIn("결제 화면 정리 (EN-1-10에서 파생)", row["aria"])           # 읽어 주기 글에도

    def test_an_unknown_old_parent_says_detached_only(self):
        row = self.js("rowsOf(T([%s]))[0]" % det("N('ER','ER','옛 부모 모름','진행',0)", ""))
        self.assertEqual(row["lines"][1], ["l2d", ["df=(파생)"]])

    def test_true_mains_and_sub_rows_have_no_mark(self):
        rows = self.js("rowsOf(T([N('ES','ES','그냥 메인','진행',0),%s]))" % det("N('ES-1','ES-1','이상한 자료','진행',1)", "X"))
        self.assertEqual([[[c.split("=")[0] for c in ln[1]] for ln in r["lines"]] for r in rows], [[["cd", "tt", "st"]], [["cd", "tt", "st"]]])
        self.assertNotIn("dml", rows[0]["li"].split())

    def test_the_mark_keeps_its_place_in_the_other_row_shapes(self):
        gone = self.js("rowsOf(T([%s]))[0]" % det("N('EQ','EQ','오래 둔 일','잊혀진',0,20)", "EN-1-10"))
        self.assertEqual([[c.split("=")[0] for c in ln[1]] for ln in gone["lines"]], [["cd", "tt"], ["st", "df"]])   # 잊힌 줄: 아래 줄 = 상태 · 표시
        longn = self.js("rowsOf(T([%s]))[0]" % det("N('IT-4','ISS-261201-pay-screen','결제 화면','진행',0)", "ISS-261130-main-work"))
        self.assertEqual([[c.split("=")[0] for c in ln[1]] for ln in longn["lines"]], [["tt", "st"], ["cd", "df"]])   # 이름이 긴 장부: 아래 줄 = 코드명 · 표시
        self.assertEqual(longn["lines"][1][1][1], "df=(main-work에서 파생)")      # 줄에는 창이 쓰는 짧은 이름
        self.assertIn("(ISS-261130-main-work에서 파생)", longn["aria"])           # 읽어 주기 글은 전체 이름

    def test_a_forgotten_row_with_a_long_name_puts_the_mark_on_its_own_third_line(self):
        """반증 2026-12-02: 340 폭 이름이 긴 장부의 잊힌 줄에서 코드명·표시·상태가 한 줄에 몰려 「(old-main-work로부터 …」처럼 「파생」 낱말이
        잘렸다. 잊힌 줄은 위 줄 = 제목 · 둘째 줄 = 코드명 + 상태 · 셋째 줄 = 파생 표시."""
        row = self.js("rowsOf(T([%s]))[0]" % det("N('IT-4','ISS-261101-forgotten-detached','잊혀진 떼어 낸 일','잊혀진',0,20)",
                                                  "ISS-261001-old-main-work"))
        self.assertEqual([[c.split("=")[0] for c in ln[1]] for ln in row["lines"]], [["tt"], ["cd", "st"], ["df"]])
        self.assertEqual([ln[0] for ln in row["lines"]], ["l1", "l2n", "l2d"])
        self.assertEqual(row["lines"][2][1][0], "df=(old-main-work에서 파생)")

    def test_the_tail_of_the_mark_is_its_own_piece_that_never_shrinks(self):
        """「에서 파생)」 꼬리는 따로 둔 조각(dfs)이고 줄어들지 않는다 · 자리가 모자라면 옛 부모 이름(dfn)이 말줄임 · 같은 줄 코드명이 먼저 준다."""
        got = self.js("(function(){var a=dfEl(%s),b=dfEl(%s);return [a.children.map(function(c){return (c.className||'#')+'='+c.textContent;}),"
                      "b.children.map(function(c){return (c.className||'#')+'='+c.textContent;})];})()"
                      % (det("N('IT-4','ISS-261202-pay-screen','결제 화면','진행',0)", "ISS-261130-main-work"),
                         det("N('ER','ER','모름','진행',0)", "")))
        self.assertEqual(got, [["#=(", "dfn=main-work", "dfs=에서 파생)"], ["dfs=(파생)"]])
        css = self.html()
        self.assertRegex(css, r"\n\.dfs\{flex:0 0 auto\}")
        self.assertRegex(css, r"\n\.dfn\{[^}]*text-overflow:ellipsis")
        self.assertRegex(css, r"\n\.l2n\.hasdf \.cd\{flex:0 100 auto;min-width:3em\}")
        self.assertNotRegex(css, r"\n\.df\{[^}]*text-overflow")             # 표시 통째 말줄임이 아니라 이름만

    def test_hover_text_carries_the_mark_too(self):
        got = self.js("[tipText(%s),tipText(%s),tipText(N('ES','ES','그냥 메인','진행',0))]" % (
            det("N('EQ','EQ','결제 화면 정리','진행',0)", "EN-1-10"), det("N('ER','ER','모름','진행',0)", "")))
        self.assertEqual(got, ["EQ 결제 화면 정리 (EN-1-10에서 파생)", "ER 모름 (파생)", "ES 그냥 메인"])

    def test_rows_deeper_than_three_levels_still_draw(self):
        """4층 깊이 쪽지는 Mindshare 가 고친다(PM 판단). 추적기는 3층보다 깊은 것이 와도 깨지지 않는다."""
        nodes = ",".join("N('A%s','A%s','깊이 %d','진행',%d)" % ("-1" * d, "-1" * d, d, d) for d in range(6))
        rows = self.js("rowsOf(T([%s])).map(function(r){return r.lines[0][1];})" % nodes)
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[5][1], "tt=깊이 5")


class DerivedWording(_Rows):
    """창의 파생 문구(derivedText)가 목록 글(lib/issues_core.derived_text)과 같은 답을 낸다 — 같은 표 support.DERIVED_CASES.
    두 벌(파이썬 · 창 JavaScript)이라 갈라지면 같은 이슈가 창과 목록에서 다르게 보인다. 표 밖 이름 수백 개도 두 쪽을 맞대 본다."""

    def test_every_case_in_the_shared_table(self):
        names = [name for name, _ in F.DERIVED_CASES]
        got = self.js("%s.map(function(x){return [x,derivedText(x)];})" % json.dumps(names, ensure_ascii=False))
        self.assertEqual([tuple(x) for x in got], [(name, want) for name, want in F.DERIVED_CASES])

    def test_window_and_text_lists_agree_beyond_the_table(self):
        import sys
        sys.path.insert(0, os.path.join(PLUGIN, "lib"))
        import issues_core as ic
        words = ["main", "work", "page", "home", "type", "shape", "deck", "check", "map", "app", "help", "web", "hub", "doc",
                 "sync", "kit", "toolkit", "reboot", "layout", "scout", "book", "bomb", "big", "log", "free", "me", "plan",
                 "tracking", "ui", "fix", "auth", "trek", "diet", "audit", "edit", "unit", "step", "talk", "watt", "jpeg"]
        names = (["N-%d" % i for i in range(0, 131)] + ["N-%d" % (10 ** k) for k in range(0, 16)] +
                 [chr(c) for c in range(65, 91)] + [chr(c) for c in range(97, 123)] +
                 [a + b for a in "AEMNLRX" for b in "ABMNLRSZ"] + [w.upper() for w in words] +
                 ["x-" + w for w in words] + ["ISS-261202-" + w for w in words] + ["가", "갈", "감", "힣", "ㄱ", "a1b", "v2.0", " ", "AB ", "감 "])     # 끝 빈칸은 떼고 읽는다
        got = self.js("%s.map(function(x){return derivedText(x);})" % json.dumps(names, ensure_ascii=False))
        self.assertEqual(list(zip(names, got)), [(x, ic.derived_text(x)) for x in names])


class StateLegend(_Rows):
    """2026-12-02 Mindshare 점검 글 부탁 (가) · PM 판단: 창에 상태 낱말 뜻을 보인다. Mindshare 「보류」 139건이 창에서 보류 0
    (기다릴 것이 안 적혀 날수대로 진행·잊혀져가는·잊혀진)이라 헷갈렸다. 보류 표시 규칙(12/1 원님 결정 「가」)은 바꾸지 않는다."""

    def test_the_legend_line_says_what_the_state_words_mean(self):
        got = self.js("(function(){var s=Object.create(Sticky.prototype);s.leg=el('div','wleg');s.drawLegend();"
                      "return [s.leg.textContent,s.leg.title];})()")
        self.assertEqual(got[0], "진행 = 7일 안에 손댐 · 보류는 기다릴 날짜·조건이 적힌 것만")
        for want in ("8~14일", "15일", "날수대로"):
            self.assertIn(want, got[1])

    def test_the_window_builds_the_legend_under_the_footer(self):
        src = self.html()
        ctor = src[src.index("function Sticky(cfg){"):src.index("Sticky.prototype.mount")]
        self.assertLess(ctor.index("w.appendChild(this.foot)"), ctor.index("w.appendChild(this.leg)"))
        self.assertLess(ctor.index("w.appendChild(this.leg)"), ctor.index("w.appendChild(this.pop)"))
        self.assertIn("this.drawLegend()", src[src.index("Sticky.prototype.render=function"):src.index("/* ── 목록 ── */")])
        css = src[src.index("<style>"):src.index("</style>")]
        self.assertIn(".wleg{", css)
        self.assertNotIn("—", got_legend_text(src))


def qs(n, *ids, src="ms_decision"):
    """노드 꼴 하나에 기다림(hold_reasons · lib/connect/payload)을 붙인다. Mindshare 결정 카드 = src ms_decision."""
    return "Object.assign(%s,{hold_reasons:%s})" % (n, json.dumps([{"src": src, "what": i} for i in ids]))


class QuestionMark(_Rows):
    """2026-12-04(ISS-2026-12-04-mindshare-subissue-miss): Mindshare 결정 카드(사용자 답을 기다리는 질문)를 이 추적기가 읽어
    자료(hold_reasons · src ms_decision)에는 실었지만 창은 하나도 안 그렸다. 그래서 질문이 걸린 이슈가 그냥 「진행」으로 보였다.
    이슈 줄 아래에 「답 기다리는 질문 N」(작은 회색 · 파생 표시와 같은 자리 꼴) · 날짜·다른 이슈를 기다리는 것은 세지 않는다 ·
    풍선·읽어 주기 글에도."""

    def test_a_row_with_open_questions_says_how_many_under_the_title(self):
        row = self.js("rowsOf(T([%s]))[0]" % qs("N('AB','AB','화면 점검','진행',0)", "Q11", "Q12"))
        self.assertEqual(row["lines"], [["l1", ["cd=AB", "tt=화면 점검", "st=진행"]], ["l2d", ["qn=답 기다리는 질문 2"]]])
        self.assertIn("dml", row["li"].split())                             # 두 줄 높이는 줄(li) 단위로
        self.assertIn("답 기다리는 질문 2", row["aria"])

    def test_sub_and_extra_rows_get_it_too(self):
        rows = self.js("rowsOf(T([N('AB','AB','메인','진행',0),%s,%s]))" % (
            qs("Object.assign(N('AB-2','AB-2','목록 개선','진행',1),{parent:'AB'})", "Q1"),
            qs("Object.assign(N('AB-2-1','AB-2-1','목록 시안','진행',2),{parent:'AB-2'})", "Q2", "Q3")))
        self.assertEqual([r["lines"][-1] for r in rows[1:]], [["l2d", ["qn=답 기다리는 질문 1"]], ["l2d", ["qn=답 기다리는 질문 2"]]])
        self.assertEqual([r["li"].split()[1] for r in rows[1:]], ["lv-sub", "lv-ex"])
        self.assertTrue(all("dml" in r["li"].split() for r in rows[1:]))
        self.assertNotIn("dml", rows[0]["li"].split())                      # 질문 없는 줄은 한 줄 그대로

    def test_only_questions_are_counted(self):
        got = self.js("[qCount(%s),qCount(%s),qCount(%s),qCount(N('A','A','x','진행',0))]" % (
            qs("N('A','A','x','진행',0)", "2026-12-20", src="date"), qs("N('A','A','x','진행',0)", "A-1", src="issue"),
            "Object.assign(N('A','A','x','진행',0),{hold_reasons:[{src:'ms_decision',what:'Q1'},{src:'date',what:'2026-12-20'}]})"))
        self.assertEqual(got, [0, 0, 1, 0])
        row = self.js("rowsOf(T([%s]))[0]" % qs("N('A','A','날짜 기다림','진행',0)", "2026-12-20", src="date"))
        self.assertEqual(len(row["lines"]), 1)

    def test_it_sits_beside_the_other_second_line_marks(self):
        both = self.js("rowsOf(T([%s]))[0]" % qs(det("N('EQ','EQ','결제 화면 정리','진행',0)", "EN-1-10"), "Q9"))
        self.assertEqual(both["lines"][1], ["l2d", ["df=(EN-1-10에서 파생)", "qn=답 기다리는 질문 1"]])
        gone = self.js("rowsOf(T([%s]))[0]" % qs("N('EQ','EQ','오래 둔 일','잊혀진',0,20)", "Q9"))
        self.assertEqual([[c.split("=")[0] for c in ln[1]] for ln in gone["lines"]], [["cd", "tt"], ["st", "qn"]])
        two = self.js("rowsOf(T([%s]),'na')[0]" % qs("N('EQ','EQ','두 줄 보기','진행',0)", "Q9"))
        self.assertEqual([c.split("=")[0] for c in two["lines"][1][1]], ["cd", "qn", "st"])
        longn = self.js("rowsOf(T([%s]))[0]" % qs("N('IT-4','ISS-261201-pay-screen','결제 화면','진행',0)", "Q9"))
        self.assertEqual([[c.split("=")[0] for c in ln[1]] for ln in longn["lines"]], [["tt", "st"], ["cd", "qn"]])

    def test_the_hover_text_names_it(self):
        self.assertIn("답 기다리는 질문 2", self.js("tipText(%s)" % qs("N('AB','AB','화면 점검','진행',0)", "Q1", "Q2")))

    def test_the_style_for_it_exists(self):
        css = self.html()[self.html().index("<style>"):self.html().index("</style>")]
        self.assertIn(".qn{", css)
        for lv in ("lv-sub", "lv-ex"):
            self.assertIn("li.dml.%s" % lv, css)


def got_legend_text(src):
    a = src.index("var LEGEND=")
    return src[a:src.index("\n", a)]


if __name__ == "__main__":
    unittest.main()
