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
        b = src.find("\n", src.index("⟦배치 판단 끝⟧"))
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
        r = subprocess.run([OSASCRIPT, "-l", "JavaScript", prog], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)


LONG = ("[N('IT-1','ISS-261201-login-error-fix','로그인 오류 고치기','진행',0),"
        "N('IT-2','ISS-261201-pay-screen','결제 화면 정리','잊혀진',1,16),"
        "N('IT-3','ISS-261201-copy-tone','문구 다듬기','끝남',1)]")
SHORT = ("[N('ISS-2026-11-30-issue-tracker-plugin','A','범용 이슈 추적기','진행',0),"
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


if __name__ == "__main__":
    unittest.main()
