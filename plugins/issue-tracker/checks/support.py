"""시험 도우미: 임시 폴더 만들기(끝나면 지움) · 연결 대상 시험용 가짜 자료(지어낸 이름만 · 개인정보 없음).

이름이 chk_*.py 가 아니라서 시험 모듈로 읽히지 않는다. 시험 파일이 import 해서 쓴다.

임시 폴더: 시험이 운영체제 임시 폴더에 만든 폴더를 지우지 않아 한 번 돌 때마다 it-* 폴더 80개가 쌓였다
(2026-11-30 검증: 58,613개). 모든 시험은 여기 tmpdir() 로만 임시 폴더를 만든다 — 시험이 끝나면(case 를 주면 그 시험
끝에, 아니면 프로세스가 끝날 때) 지운다. 시험 PluginFiles.test_temp_folders_only_through_support 가 지킨다.
ISSUE_TRACKER_KEEP_TMP=1 이면 지우지 않는다(실패 원인을 볼 때).
"""
import atexit
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import time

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


@atexit.register
def _sweep():
    if _keep():
        return
    for d in _MADE:
        shutil.rmtree(d, True)


def read(path, mode="r"):
    """파일 전체를 읽고 바로 닫는다(시험의 ResourceWarning 방지)."""
    if "b" in mode:
        with open(path, mode) as fh:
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
    return subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True, env=env, check=True).stdout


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
