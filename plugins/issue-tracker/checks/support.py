"""시험 도우미: 임시 폴더 만들기(끝나면 지움) · 연결 대상 시험용 가짜 자료(지어낸 이름만 · 개인정보 없음).

이름이 chk_*.py 가 아니라서 시험 모듈로 읽히지 않는다. 시험 파일이 import 해서 쓴다.

임시 폴더: 시험이 운영체제 임시 폴더에 만든 폴더를 지우지 않아 한 번 돌 때마다 it-* 폴더 80개가 쌓였다
(2026-11-30 검증: 58,613개). 모든 시험은 여기 tmpdir() 로만 임시 폴더를 만든다 — 시험이 끝나면(case 를 주면 그 시험
끝에, 아니면 프로세스가 끝날 때) 지운다. 시험 PluginFiles.test_temp_folders_only_through_support 가 지킨다.
ISSUE_TRACKER_KEEP_TMP=1 이면 지우지 않는다(실패 원인을 볼 때).

창 덫(2026-12-01 반증 1차 크리티컬 1: 전체 시험이 진짜 이슈 창을 띄웠다 · InstalledLayout 이 끄는 값 없이 세션 시작 훅을 돌림):
  이 파일을 읽는 순간 ① TRACKER_WINDOW_TRAP(덫 파일 자리)을 이 프로세스 환경에 넣고 ② 이 프로세스가 띄우는 모든 하위 프로세스에
  그 값을 넣는다(시험이 환경을 처음부터 새로 만들어 넘겨도 · subprocess.Popen 을 감쌈). 플러그인의 창 띄우기 두 곳
  (lib/window_launch 의 spawn_detached · spawn_window)은 이 값이 있으면 창·창 켜기 프로그램을 띄우지 않고 덫 파일에 한 줄 적는다.
  ③ 시험 하나가 끝날 때 덫 파일에 새 줄이 생겼으면 그 시험을 실패로 돌린다(unittest.TestCase.run 을 감쌈).
  그래서 시험은 진짜 창을 띄울 수 없고, 띄우려 한 시험은 빨개진다. 모든 chk_*.py 가 이 파일을 읽는지는 chk_window 가 지킨다.
"""
import atexit
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

_MADE = []


def _keep():
    return os.environ.get("ISSUE_TRACKER_KEEP_TMP") == "1"


def tmpdir(prefix, case=None):
    """임시 폴더 하나. case(unittest.TestCase)를 주면 그 시험이 끝날 때 지운다. 어느 쪽이든 프로세스 끝에 한 번 더 본다."""
    d = tempfile.mkdtemp(prefix=prefix)
    _MADE.append(d)
    if case is not None and not _keep():
        case.addCleanup(shutil.rmtree, d, True)
    return d


def keep(d):
    """tmpdir() 로 만든 폴더 d 를 프로세스 끝에 지우지 않는다(실패한 진짜 창 시험의 기록을 볼 때 · chk_window_body.EdgeStripLive)."""
    if d in _MADE:
        _MADE.remove(d)


@atexit.register
def _sweep():
    if _keep():
        return
    for d in _MADE:
        shutil.rmtree(d, True)


# ─── 창 덫 ─────────────────────────────────────────────────────
TRAP_ENV = "TRACKER_WINDOW_TRAP"          # lib/window_launch.TRAP_ENV 와 같은 이름(시험이 지킴)
TRAP = os.path.join(tmpdir("it-trap-"), "window-trap.jsonl")
os.environ[TRAP_ENV] = TRAP


# ─── 시험을 돌리는 쪽의 진입점(2026-12-09) ─────────────────────
# 이 추적기는 진입점 CLAUDE_CODE_ENTRYPOINT 로 다른 프로그램이 띄운 자동 작업을 가른다(issues_core.headless · 그때는 규칙도 안 싣고
# 새 이슈도 안 만든다). 시험을 claude -p 같은 자동 작업 안에서 돌리면 그 값이 이 프로세스에 들어와, 기본 환경(os.environ)을 읽는
# 시험(make_mains · guide_places 등)이 시험 내용과 상관없이 빨개진다(실측: 진입점 sdk-cli 로 전체를 돌리면 chk_close_sort MadeBy 1건).
# 그래서 이 파일을 읽는 순간 그 값을 뺀다. 진입점을 보는 시험은 값을 직접 준다(하위 프로세스 도우미는 이미 CLAUDE* 를 모두 뺀다).
# 진입점이 비면 headless 는 띄운 claude 의 명령줄(launch_mode)도 안 읽는다 — 그래서 시험을 돌리는 claude 가 -p 로 떴어도 이 프로세스
# 안의 판정이 그 claude 를 따라 갈리지 않는다(하위 프로세스는 부모가 시험 python 이라 launch_mode 가 거기서 멈춘다).
os.environ.pop("CLAUDE_CODE_ENTRYPOINT", None)


def trap_lines(path=None):
    try:
        with open(path or TRAP, encoding="utf-8") as fh:
            return [l for l in fh.read().splitlines() if l.strip()]
    except OSError:
        return []


if not getattr(subprocess.Popen, "_tracker_trap", False):
    _popen_init = subprocess.Popen.__init__

    def _init(self, *args, **kw):
        env = kw.get("env")
        if env is not None and TRAP_ENV not in env:       # 처음부터 새로 만든 환경에도 덫을 넣는다(시험이 따로 준 덫은 그대로)
            env = dict(env)
            env[TRAP_ENV] = TRAP
            kw["env"] = env
        _popen_init(self, *args, **kw)
    subprocess.Popen.__init__ = _init
    subprocess.Popen._tracker_trap = True

if not getattr(unittest.TestCase, "_tracker_trap", False):
    _case_run = unittest.TestCase.run

    def _run(self, result=None):
        before = len(trap_lines())
        out = _case_run(self, result)
        new = trap_lines()[before:]
        if new and result is not None:
            try:
                raise AssertionError("시험이 진짜 이슈 창(또는 창 켜기)을 띄우려 했습니다. 막았고 이 시험을 실패로 돌립니다. "
                                     "세션 시작 훅을 부르는 시험은 ISSUE_TRACKER_WINDOW=0 이나 ISSUE_TRACKER_WINDOW_DRY 를 주십시오: %s"
                                     % new[:3])
            except AssertionError:
                result.addFailure(self, sys.exc_info())
        return out
    unittest.TestCase.run = _run
    unittest.TestCase._tracker_trap = True


# ─── 윈도우 자동 시험(.github/workflows/windows.yml · 2026-12-03) ─────────────
# 맥·리눅스에서만 뜻이 있는 시험(가짜 #!/bin/sh 실행 파일 · /bin/sh 로 띄우기 · 권한 비트 · chmod 로 못 읽게 하기 · 맥 프로세스·
# launchctl · 맥 창)은 윈도우에서 까닭을 달고 건너뛴다. 실패를 숨기지 않는다 — 건너뛴 시험은 unittest 가 까닭과 함께 센다.
ON_WINDOWS = os.name == "nt"


def posix_only(why):
    """윈도우에서 건너뛰는 표시(묶음·시험 어디에나). why = 건너뛰는 까닭 한 줄."""
    return unittest.skipIf(ON_WINDOWS, "윈도우에서 건너뜀: " + why)


def assert_mode(case, path, mode):
    """파일·폴더 권한(600 · 700 등)을 본다. 윈도우는 권한 비트가 없어(os.chmod 는 읽기 전용 표시만 · 파이썬 문서) 보지 않는다.
    그 시험의 나머지 확인은 윈도우에서도 돈다."""
    if not ON_WINDOWS:
        import stat
        case.assertEqual(oct(stat.S_IMODE(os.stat(path).st_mode)), oct(mode), path)


def home_env(home):
    """홈 폴더를 바꾸는 환경 값. 윈도우 파이썬의 expanduser 는 HOME 이 아니라 USERPROFILE 을 본다(3.8 부터 · 파이썬 문서).
    맥·리눅스는 예전 그대로 HOME 하나."""
    return {"HOME": home, "USERPROFILE": home} if ON_WINDOWS else {"HOME": home}


def tz_name(name):
    """하위 프로세스에 줄 TZ 값. 맥·리눅스는 이름 그대로(Asia/Seoul). 윈도우 C 런타임은 지역 이름을 못 읽고 「이름+시차」 꼴만
    읽는다(KST-9 = 서울 · UTC0) — 이름을 그대로 주면 세계 표준시로 돈다."""
    if not ON_WINDOWS:
        return name
    return {"Asia/Seoul": "KST-9", "UTC": "UTC0"}[name]


def tool_path(*dirs):
    """가짜 명령 폴더를 앞에 둔 PATH. 맥·리눅스 = dirs:/usr/bin:/bin(예전 그대로). 윈도우 = dirs;git 이 든 폴더 — 경로 구분이 ; 이고
    /usr/bin 이 없다. 러너의 진짜 gh 가 든 폴더는 넣지 않는다(시험이 진짜 GitHub 에 닿으면 안 됨)."""
    if ON_WINDOWS:
        import shutil
        git = shutil.which("git")
        return os.pathsep.join(list(dirs) + ([os.path.dirname(git)] if git else []))
    return ":".join(list(dirs) + ["/usr/bin", "/bin"])


def fake_command(bindir, name, sh_text):
    """가짜 명령 하나. 맥·리눅스 = #!/bin/sh 대본(실행 권한). 윈도우 = 같은 이름 .cmd 도 함께 둔다 — 「있는가」(shutil.which)만
    맞춘다. 대본 내용(느린 git · 실패하는 gh)이 도는 것은 맥·리눅스에서만이다(그런 시험은 윈도우에서 건너뛴다)."""
    os.makedirs(bindir, exist_ok=True)
    p = os.path.join(bindir, name)
    write(p, "#!/bin/sh\n" + sh_text)
    os.chmod(p, 0o755)
    if ON_WINDOWS:
        write(p + ".cmd", "@exit /b 0\n")
    return p


def read(path, mode="r"):
    """파일 전체를 읽고 바로 닫는다(시험의 ResourceWarning 방지)."""
    if "b" in mode:
        with open(path, "rb") as fh:
            return fh.read()
    with open(path, mode, encoding="utf-8") as fh:
        return fh.read()


# ─── 연결 대상 시험용 가짜 자료 ─────────────────────────────────
def write(path, text, mtime=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    if mtime:
        t = time.mktime(time.strptime(mtime, "%Y-%m-%d")) + 12 * 3600
        os.utime(path, (t, t))


def plugin_store(d):
    db = {"v": 1, "seq": 4, "roots": 2, "welcomed": "2026-11-01T00:00:00+00:00", "issues": {
        "1": {"n": 1, "code": "A", "title": "메일 템플릿 정리", "st": "진행", "t0": "2026-10-01T01:00:00+00:00",
              "t1": "2026-10-01T01:00:00+00:00", "pa": None, "proj": "app", "kids": 2},
        "2": {"n": 2, "code": "A-1", "title": "서명 바꾸기", "st": "보류", "t0": "2026-10-02T01:00:00+00:00",
              "t1": "2026-10-02T01:00:00+00:00", "pa": 1, "proj": "app",
              "hold": {"until": "parent", "t": "2026-10-02T01:00:00+00:00"}},
        "3": {"n": 3, "code": "A-2", "title": "첨부 이름", "st": "끝남", "t0": "2026-10-03T01:00:00+00:00",
              "t1": "2026-11-27T01:00:00+00:00", "end": "2026-11-27T01:00:00+00:00", "pa": 1, "proj": "app"},
        "4": {"n": 4, "code": "B", "title": "다른 폴더 일", "st": "진행", "t0": "2026-11-29T01:00:00+00:00",
              "t1": "2026-11-29T01:00:00+00:00", "pa": None, "proj": "other"}}}
    write(os.path.join(d, "issues.json"), json.dumps(db, ensure_ascii=False))
    return d


def mindshare_db(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE issues(id TEXT PRIMARY KEY, parent_id TEXT, title TEXT, kind TEXT, status TEXT, created_at TEXT,
      last_activity_at TEXT, closed_at TEXT, split_at TEXT, origin_parent_id TEXT, derived_from TEXT,
      continues_from TEXT, file_uid TEXT);
    CREATE TABLE decisions(id TEXT PRIMARY KEY, issue_id TEXT, status TEXT, answered_at TEXT);
    """)
    rows = [("AB", None, "현황판 다듬기", "필수", "진행", "2026-10-01T00:00:00+00:00", "2026-10-01T00:00:00+00:00", None, None, None, None, None, "u1"),
            ("AB-1", "AB", "칸 이름", "파생", "진행", "2026-10-02T00:00:00+00:00", "2026-11-28T00:00:00+00:00", None, None, None, None, None, "u2"),
            ("AC", None, "결정 기다림", "필수", "대기", "2026-10-01T00:00:00+00:00", "2026-10-05T00:00:00+00:00", None, None, None, None, None, "u3"),
            ("AD", None, "보류 낱말만", "필수", "보류", "2026-10-01T00:00:00+00:00", "2026-10-05T00:00:00+00:00", None, None, None, None, None, "u4"),
            ("AE", None, "끝난 일", "필수", "완료", "2026-10-01T00:00:00+00:00", "2026-10-05T00:00:00+00:00", "2026-10-05T00:00:00+00:00", None, None, None, None, "u5")]
    c.executemany("INSERT INTO issues VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    c.execute("INSERT INTO decisions VALUES ('D1','AC','대기',NULL)")
    c.commit()
    c.close()
    return path


def md_folder(root):
    d = os.path.join(root, "issues")
    write(os.path.join(d, "README.md"), "# 이슈 적는 법\n")
    write(os.path.join(d, "login-fix.md"), "---\ntitle: 로그인 오류 고치기\nstatus: open\ncreated: 2026-11-01\n"
          "updated: 2026-11-20\n---\n본문\n")
    write(os.path.join(d, "login-copy.md"), "---\nstatus: done\nparent: login-fix\ncreated: 2026-11-02\n---\n# 오류 문구\n")
    write(os.path.join(d, "slow-page.md"), "# 느린 화면 살피기\n\n- 2026-11-27 원인 후보 적음\n", mtime="2026-10-01")
    write(os.path.join(d, "wait-vendor.md"), "---\nstatus: open\nupdated: 2026-10-01\nwait_until: 2026-12-10\n---\n# 업체 답 기다림\n")
    return d


def todo_file(root):
    p = os.path.join(root, "TODO.md")
    write(p, "# 할 일\n\n- [ ] 결제 화면 정리 (2026-11-20)\n  - [ ] 버튼 문구\n  - [x] 색 바꾸기\n- [x] 로그인 고침\n"
             "- [ ] 오래된 일\n", mtime="2026-10-01")
    return p


def git(root, *args, env_date=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_AUTHOR_NAME="tester", GIT_AUTHOR_EMAIL="tester@localhost", GIT_COMMITTER_NAME="tester",
               GIT_COMMITTER_EMAIL="tester@localhost", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    if env_date:
        env.update(GIT_AUTHOR_DATE=env_date, GIT_COMMITTER_DATE=env_date)
    return subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True, encoding="utf-8", env=env, check=True).stdout


def git_project(root, remote=None, issue_refs=False):
    os.makedirs(root, exist_ok=True)
    git(root, "init", "-q", "-b", "main")
    write(os.path.join(root, "README.md"), "# 데모 앱\n\n## 할 일\n- [ ] 첫 화면 안내 문구\n- [x] 설치 안내\n")
    write(os.path.join(root, "src", "pay.py"), "def pay():\n    # TODO: 환불 경로 막기\n    return 1\n")
    write(os.path.join(root, "src", "auth.py"), "def login():\n    # FIXME: 세션 만료 처리\n    return 2\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "feat(pay): 결제 첫 판" + (" (#12)" if issue_refs else ""), env_date="2026-11-20T10:00:00+09:00")
    write(os.path.join(root, "src", "pay.py"), "def pay():\n    # TODO: 환불 경로 막기\n    return 2\n")
    git(root, "commit", "-q", "-am", "fix(pay): 금액 반올림" + (" fixes #13" if issue_refs else ""), env_date="2026-11-26T10:00:00+09:00")
    git(root, "checkout", "-q", "-b", "feat/coupon")
    write(os.path.join(root, "src", "coupon.py"), "def coupon():\n    return 0\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "feat(coupon): 쿠폰 입력 칸", env_date="2026-11-28T10:00:00+09:00")
    git(root, "checkout", "-q", "main")
    if remote:
        git(root, "remote", "add", "origin", remote)
    return root


def drop_turn_rule(ctx):
    """훅이 매 말 넣는 이 추적기의 규칙 글(짧은 규칙 또는 전문 + 열린 나무 · 기본 자리 turn)을 뺀 나머지.
    카드 · 새 판 알림처럼 다른 것을 보는 시험이 「그 밖에 아무것도 안 넣었다」를 따질 때 쓴다(규칙 글은 2026-12-02 부터 기본으로 매 말 들어간다)."""
    import issues_core as ic
    heads = (ic.short_text("mcp"), ic.short_text("cli"), ic.guide_text("tell", "mcp").splitlines()[0])
    return "\n\n".join(p for p in (ctx or "").split("\n\n") if not p.startswith(heads))


def legacy_attach(db, child, parent):
    """이 판 전에 만든 깊은 나무 흉내: 지금 도구는 엑스트라(3단) 밑을 만들지 않으므로, 메인으로 만든 이슈의 부모 칸(pa)을 직접 잇는다.
    저장 파일의 옛 깊은 나무가 바로 이 모양(부모 칸만 있음)이다. 4단 이상을 다루는 시험(읽기·닫기·옮기기·아주 깊은 사슬)이 쓴다."""
    db["issues"][str(child["n"])]["pa"] = parent["n"]
    return db["issues"][str(child["n"])]


def pmcc_folder(root, team=True):
    if team:
        write(os.path.join(root, ".pmcc", "config.json"), "{}")
    else:
        os.makedirs(os.path.join(root, "command-center", "state"), exist_ok=True)
    write(os.path.join(root, "issues", "ISS-2026-11-01-main.md"),
          "---\nid: ISS-2026-11-01-main\ntitle: 메인 일\nstatus: in_progress\ncreated: 2026-11-01\n---\n"
          "## 진행 로그\n- [2026-11-02 10:00] 시작\n")
    write(os.path.join(root, "issues", "ISS-2026-11-02-sub.md"),
          "---\nid: ISS-2026-11-02-sub\ntitle: 서브 일\nstatus: todo\nparent: ISS-2026-11-01-main\ncreated: 2026-11-02\n"
          "ask_after: 2026-12-10\n---\n## 진행 로그\n- [2026-11-03 10:00] 미룸\n")
    return root


# ─── 파생 표시 문구(2026-12-02 원님: 「생각해보니 '~~에서 파생' 이거면 충분할거 같아!」) ─────────────────
# 목록 글(lib/issues_core.derived_text)과 이슈 창(window/issue_window.html derivedText)이 같은 답을 내야 한다.
# 두 시험(chk_naming · chk_name_rows)이 이 표 하나를 함께 읽는다. 옛 부모 이름 뒤에 늘 「에서 파생」 · 이름을 모르면 「파생」.
# 앞서(4fe1dcd) 읽는 소리의 받침으로 「로부터/으로부터」를 고르던 것은 뺐다 — 받침에 따라 갈리는 이름(그때 표의 받침 있는 이름 ·
# 숫자 · 대문자 이름 · 읽는 소리가 갈리는 낱말)을 일부러 남겨 늘 같은 「에서」인지 본다.
DERIVED_CASES = [
    ("결제", "결제에서 파생"), ("메일", "메일에서 파생"), ("회의록", "회의록에서 파생"), ("작업본", "작업본에서 파생"),
    ("A-1", "A-1에서 파생"), ("C-3", "C-3에서 파생"), ("K-0", "K-0에서 파생"), ("EN-1-10", "EN-1-10에서 파생"),
    ("BK-100", "BK-100에서 파생"), ("#1000000000000", "#1000000000000에서 파생"),
    ("A", "A에서 파생"), ("EN", "EN에서 파생"), ("PM", "PM에서 파생"), ("URL", "URL에서 파생"), ("m", "m에서 파생"),
    ("PMCC", "PMCC에서 파생"), ("JSON", "JSON에서 파생"),
    ("ISS-261201-main-work", "ISS-261201-main-work에서 파생"), ("main-work", "main-work에서 파생"),
    ("disk-cleanup", "disk-cleanup에서 파생"), ("graph-redesign", "graph-redesign에서 파생"), ("deck", "deck에서 파생"),
    ("kit", "kit에서 파생"), ("reboot", "reboot에서 파생"), ("日本", "日本에서 파생"), ("café", "café에서 파생"),
    ("이슈)", "이슈)에서 파생"),
    # 옛 부모를 모름
    ("", "파생"),
]


# ─── 큰 나무 묶기·잊힘 띠(2026-12-02 원님 결정 「추천 조합 — ㉮ 한 단계씩 + ㉯ 묶기(잊힌 잎도 묶음) + 잊힘 띠」) ─────────────
# 규칙 정본 lib/connect/bigtree.py(group_kids · strip)와 이슈 창(window/issue_window.html ⟦배치 판단⟧ groupKids · stripOf)이
# 같은 답을 내야 한다. 두 쪽 시험(chk_bigtree)이 이 표 하나를 함께 읽는다. 지어낸 번호·제목만.
# 묶음 칸 = "b:<상태>:<형제 id 쉼표>:<그 아래까지 수>:<가장 짧은 날>:<가장 긴 날>"(날 모름 = -) · 마디 칸 = "n:<id>"
# 띠 조각 = [종류(self·node·bundle), id 또는 묶음 열쇠, 수, 글] · 조각 수의 합 = total(지금 이슈 자신이 잊혔으면 self 1 포함)
def _bn(i, parent, state, days=None, code=None):
    return {"id": i, "code": code or i, "title": "지어낸 " + i, "parent": parent, "state": state, "days": days}


BIG_CASES = [
    {"name": "같은 상태 더미·잊힌 가지·잊힌 잎",
     "nodes": [_bn("R", None, "진행", 1), _bn("R-1", "R", "진행", 2), _bn("R-2", "R", "끝남"), _bn("R-2-1", "R-2", "끝남"),
               _bn("R-2-2", "R-2", "끝남"), _bn("R-3", "R", "끝남"), _bn("R-4", "R", "잊혀져가는", 8),
               _bn("R-4-1", "R-4", "잊혀져가는", 8), _bn("R-4-2", "R-4", "잊혀져가는", 8), _bn("R-4-3", "R-4", "잊혀져가는", 9),
               _bn("R-4-4", "R-4", "잊혀져가는", 12), _bn("R-4-5", "R-4", "끝남"), _bn("R-5", "R", "잊혀져가는", 8),
               _bn("R-6", "R", "잊혀져가는", 10), _bn("R-7", "R", "잊혀진", 20), _bn("R-8", "R", "진행", 3),
               _bn("R-8-1", "R-8", "잊혀진", 30), _bn("R-9", "R", "진행", 1)],
     "groups": {"R": ["b:진행:R-1,R-9:2:1:2", "b:끝남:R-2,R-3:4:-:-", "n:R-4", "b:잊혀져가는:R-5,R-6:2:8:10", "n:R-7", "n:R-8"],
                "R-4": ["b:잊혀져가는:R-4-1,R-4-2,R-4-3,R-4-4:4:8:12", "n:R-4-5"],
                "R-8": ["n:R-8-1"], "R-2": ["b:끝남:R-2-1,R-2-2:2:-:-"]},
     "groups_no_leaf": {"R": ["b:진행:R-1,R-9:2:1:2", "b:끝남:R-2,R-3:4:-:-", "n:R-4", "n:R-5", "n:R-6", "n:R-7", "n:R-8"]},
     "strip": {"R": {"total": 9, "gone": True, "gone_n": 2, "fade_n": 7,
                     "parts": [["node", "R-4", 5, "R-4 포함 5"], ["bundle", "b:R:잊혀져가는", 2, "바로 밑 잊혀져가는 2"],
                               ["node", "R-7", 1, "R-7"], ["node", "R-8", 1, "R-8 밑 1"]]},
               "R-4": {"total": 5, "gone": False, "gone_n": 0, "fade_n": 5,
                       "parts": [["self", "R-4", 1, "R-4"], ["bundle", "b:R-4:잊혀져가는", 4, "바로 밑 잊혀져가는 4"]]},
               "R-2": {"total": 0, "gone": False, "gone_n": 0, "fade_n": 0, "parts": []}}},
    {"name": "보류·파일 없음·섞인 가지 · 날 모르는 잊힌 잎 · 새 이름은 짧게",
     "nodes": [_bn("IT-1", None, "진행", 0, "ISS-261201-main-work"), _bn("IT-2", "IT-1", "보류", 2),
               _bn("IT-3", "IT-1", "보류", 3), _bn("IT-4", "IT-1", "보류", 1), _bn("IT-5", "IT-4", "진행", 1),
               _bn("IT-6", "IT-1", "파일 없음"), _bn("IT-7", "IT-1", "잊혀진", None, "ISS-261120-old-copy"),
               _bn("IT-8", "IT-1", "잊혀진", None), _bn("IT-9", "IT-1", "진행", 2, "ISS-261125-pay-fix"),
               _bn("IT-10", "IT-9", "잊혀진", 16)],
     "groups": {"IT-1": ["b:보류:IT-2,IT-3:2:2:3", "n:IT-4", "n:IT-6", "b:잊혀진:IT-7,IT-8:2:-:-", "n:IT-9"]},
     "groups_no_leaf": {"IT-1": ["b:보류:IT-2,IT-3:2:2:3", "n:IT-4", "n:IT-6", "n:IT-7", "n:IT-8", "n:IT-9"]},
     "strip": {"IT-1": {"total": 3, "gone": True, "gone_n": 3, "fade_n": 0,
                        "parts": [["bundle", "b:IT-1:잊혀진", 2, "바로 밑 잊혀진 2"], ["node", "IT-9", 1, "pay-fix 밑 1"]]},
               "IT-9": {"total": 1, "gone": True, "gone_n": 1, "fade_n": 0, "parts": [["node", "IT-10", 1, "IT-10"]]}}},
    {"name": "잊힌 메인 · 아래는 모두 끝남(검증 A) · 메인과 아래가 모두 잊힘",
     "nodes": [_bn("M", None, "잊혀진", 20)] + [_bn("M-%d" % i, "M", "끝남") for i in range(1, 6)] +
              [_bn("Q", "M", "잊혀진", 20), _bn("Q-1", "Q", "잊혀진", 20), _bn("Q-2", "Q", "잊혀진", 21)],
     "groups": {"M": ["b:끝남:M-1,M-2,M-3,M-4,M-5:5:-:-", "n:Q"], "Q": ["b:잊혀진:Q-1,Q-2:2:20:21"]},
     "groups_no_leaf": {"Q": ["n:Q-1", "n:Q-2"]},
     "strip": {"M": {"total": 4, "gone": True, "gone_n": 4, "fade_n": 0,
                     "parts": [["self", "M", 1, "M"], ["node", "Q", 3, "Q 포함 3"]]},
               "Q": {"total": 3, "gone": True, "gone_n": 3, "fade_n": 0,
                     "parts": [["self", "Q", 1, "Q"], ["bundle", "b:Q:잊혀진", 2, "바로 밑 잊혀진 2"]]}}},
]
