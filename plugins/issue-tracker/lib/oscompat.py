"""oscompat — 맥·리눅스와 윈도우가 다르게 하는 일 몇 가지를 한곳에 모은다. 표준 라이브러리만 · python3.9 호환 · 네트워크 0.

  utf8_stdio      표준 입출력을 UTF-8 로. 윈도우 파이썬은 관(pipe)으로 주고받는 글을 시스템 코드 페이지(한국어 윈도우 cp949)로
                  읽고 쓴다(파이썬 문서 sys.stdin). Claude Code 는 훅·도구 서버와 UTF-8 로 주고받는다. 2026-12-03 맥 흉내 실측
                  (LC_ALL=ko_KR.CP949): 고치기 전 훅은 한글 든 입력을 못 읽어 아무 말도 안 했고, 도구 서버는 첫 줄에서 죽었다.
  lock · unlock   기록 파일 잠금. 맥·리눅스는 fcntl.flock(그대로) · 윈도우는 msvcrt.locking 으로 첫 바이트 하나를 건다
                  (못 걸면 LOCK_WAIT 초까지 다시 · 넘으면 OSError → 그 쓰기는 하지 않는다). 둘 다 없으면 잠그지 않는다.
                  lock(fd, wait=초) = 그 초만 기다리고 못 잡으면 OSError(맥·리눅스도 · 「지금 일하는 중」 기록 lib/glow 가 씀).
  replace         바꿔 쓰기. 윈도우는 다른 프로세스가 그 파일을 읽으려고 열어 둔 사이 os.replace 가 PermissionError 로 막힌다
                  → 잠깐 쉬고 다시(REPLACE_TRIES 번). 맥은 os.replace 그대로(다시 하지 않음).
  proc_start      그 번호 프로세스의 시작 시각(초) · 없으면 None. 윈도우만 여기서(kernel32 · 읽기 권한만) · 맥·리눅스는 부르는 쪽 것.
  claude_pid_windows  훅을 띄운 claude 실행 파일 번호(윈도우 · 프로세스 표를 위로 거슬러 이름으로 찾음). 명령줄은 읽지 않는다 —
                  그래서 도구 자동 허용(issues_core.launch_info · 명령줄을 봐야 함)에는 쓰지 않고, 예약 칸의 「살아 있나」에만 쓴다.
윈도우 쪽 코드는 이 맥에서 가짜 kernel32·msvcrt 로만 시험했다(checks/chk_windows.py). 실제 윈도우 확인은 그 파일 머리 참고.
"""
import os
import re
import sys
import time

try:
    import fcntl
except ImportError:                      # 윈도우
    fcntl = None
try:
    import msvcrt
except ImportError:                      # 맥·리눅스
    msvcrt = None

LOCK_WAIT = 30.0                         # 윈도우 잠금을 기다리는 가장 긴 시간(초 · 맥 flock 은 끝없이 기다림 · 훅 시간 상한은 5~10초)
LOCK_PAUSE = 0.02
REPLACE_TRIES = 20                       # 윈도우 바꿔 쓰기 다시 하기(0.05초씩 · 모두 1초 남짓)
REPLACE_PAUSE = 0.05
STILL_ACTIVE = 259                       # GetExitCodeProcess: 아직 도는 프로세스
QUERY_LIMITED = 0x1000                   # PROCESS_QUERY_LIMITED_INFORMATION(읽기만)
SNAP_PROCESS = 0x2                       # TH32CS_SNAPPROCESS
WALK_LIMIT = 8                           # 훅에서 claude 까지 거슬러 볼 단계(짐작: python ← py ← bash ← bash ← claude · PowerShell 이면 더 짧다)
CLAUDE_EXE = re.compile(r"^claude(?:[-_.][A-Za-z0-9_.-]*)?\.exe$")   # 소문자 claude*.exe · 데스크톱 앱 본체 Claude.exe 는 아님
EPOCH_DIFF = 11644473600                 # 1601-01-01 → 1970-01-01 초


def windows():
    return os.name == "nt"


def utf8_stdio(streams=None):
    """표준 입출력을 UTF-8 로 바꾼다(읽기 전에 부른다). 내보내는 줄 끝은 \\n 그대로(윈도우 글 모드의 \\r\\n 이 아님 ·
    도구 서버는 한 줄 = JSON 하나). 바꿀 수 없는 흐름(None · reconfigure 없음)은 그대로 둔다."""
    streams = streams if streams is not None else {"stdin": sys.stdin, "stdout": sys.stdout, "stderr": sys.stderr}
    for name, s in streams.items():
        if s is None or not hasattr(s, "reconfigure"):
            continue
        try:
            if name == "stdin":
                s.reconfigure(encoding="utf-8")
            elif name == "stderr":
                s.reconfigure(encoding="utf-8", errors="backslashreplace", newline="\n")
            else:
                s.reconfigure(encoding="utf-8", newline="\n")
        except (ValueError, OSError, AttributeError):
            pass


def lock(fd, wait=None):
    """fd(os.open 으로 연 잠금 파일)를 혼자 쓰게 건다. wait(초)를 주면 그만큼만 기다리고, 못 잡으면 OSError(맥·리눅스는
    끝없이 기다리지 않는다 — 모든 도구 끝에 도는 훅이 남이 쥔 잠금에 시간 상한까지 멈추지 않게 · 2026-12-10 검증 A4).
    wait 가 없으면 예전대로(맥·리눅스 끝없이 · 윈도우 LOCK_WAIT 초)."""
    if fcntl is not None:
        if wait is None:
            fcntl.flock(fd, fcntl.LOCK_EX)
            return
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except OSError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(LOCK_PAUSE)
    if msvcrt is None:
        return
    deadline = time.monotonic() + (LOCK_WAIT if wait is None else max(0.0, float(wait)))
    while True:
        os.lseek(fd, 0, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return
        except OSError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(LOCK_PAUSE)


def unlock(fd):
    if fcntl is not None:
        fcntl.flock(fd, fcntl.LOCK_UN)
        return
    if msvcrt is None:
        return
    os.lseek(fd, 0, os.SEEK_SET)
    try:
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    except OSError:
        pass                             # 닫으면 풀린다


def replace(src, dst):
    if not windows():
        os.replace(src, dst)
        return
    for i in range(REPLACE_TRIES):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == REPLACE_TRIES - 1:
                raise
            time.sleep(REPLACE_PAUSE)


# ─── 윈도우 프로세스(kernel32 · 읽기만) ──────────────────────────────
_K32 = None


def _kernel32():
    global _K32
    if _K32 is None:
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = ctypes.c_void_p
        k.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        k.GetProcessTimes.argtypes = [ctypes.c_void_p] + [ctypes.POINTER(ctypes.c_uint64)] * 4
        k.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
        k.CreateToolhelp32Snapshot.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
        k.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        k.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        _K32 = k
    return _K32


def proc_start_windows(pid, k32=None):
    """윈도우: 도는 프로세스의 시작 시각(1970 부터 초 · 맥 proc_pidinfo 와 같은 단위) · 끝났거나 못 열면 None."""
    import ctypes
    try:
        pid = int(pid)
        if pid <= 0:
            return None
        k = k32 or _kernel32()
        h = k.OpenProcess(QUERY_LIMITED, False, pid)
        if not h:
            return None
        try:
            code = ctypes.c_uint32(0)
            if not k.GetExitCodeProcess(h, ctypes.byref(code)) or code.value != STILL_ACTIVE:
                return None              # 끝났는데 누가 손잡이를 쥐고 있어 열린 것
            made, gone, kern, user = (ctypes.c_uint64(0) for _ in range(4))
            if not k.GetProcessTimes(h, ctypes.byref(made), ctypes.byref(gone), ctypes.byref(kern), ctypes.byref(user)):
                return None
            return int(made.value // 10_000_000) - EPOCH_DIFF
        finally:
            k.CloseHandle(h)
    except Exception:  # noqa: BLE001
        return None


def _entry_type():
    import ctypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", ctypes.c_uint32), ("cntUsage", ctypes.c_uint32), ("th32ProcessID", ctypes.c_uint32),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", ctypes.c_uint32),
                    ("cntThreads", ctypes.c_uint32), ("th32ParentProcessID", ctypes.c_uint32),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", ctypes.c_uint32), ("szExeFile", ctypes.c_wchar * 260)]
    return PROCESSENTRY32W


def process_table_windows(k32=None):
    """윈도우: {번호: (부모 번호, 실행 파일 이름)} · 못 읽으면 None."""
    import ctypes
    try:
        k = k32 or _kernel32()
        snap = k.CreateToolhelp32Snapshot(SNAP_PROCESS, 0)
        if not snap or snap == ctypes.c_void_p(-1).value:
            return None
        try:
            entry = _entry_type()()
            entry.dwSize = ctypes.sizeof(entry)
            out = {}
            ok = k.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                out[int(entry.th32ProcessID)] = (int(entry.th32ParentProcessID), str(entry.szExeFile))
                ok = k.Process32NextW(snap, ctypes.byref(entry))
            return out
        finally:
            k.CloseHandle(snap)
    except Exception:  # noqa: BLE001
        return None


def walk_to_claude(procs, start, limit=WALK_LIMIT, start_of=None, child=None):
    """procs = {번호: (부모 번호, 이름)}. start(훅의 부모)부터 위로 올라가며 처음 만난 claude 실행 파일 번호 · 없으면 None.
    start_of(번호) → 시작 시각(초 · 모르면 None)을 주면, 부모가 자식보다 늦게 뜬 고리에서 멈춘다(child = start 의 자식 · 훅 자신).
    윈도우는 부모가 끝나도 자식의 부모 번호가 그대로 남고, 그 번호를 나중에 뜬 다른 프로그램이 다시 쓸 수 있다(반증 2026-12-03 R3-3 ·
    다른 claude.exe 가 쓰면 타이머가 엉뚱한 세션에 묶인다). 같은 초는 이어진 것으로 본다 · 어느 한쪽 시각을 모르면 예전처럼 따라간다."""
    pid, seen = start, set()
    below_t = start_of(child) if start_of and child else None
    for _ in range(limit):
        if not pid or pid in seen or pid not in procs:
            return None
        here_t = start_of(pid) if start_of else None
        if here_t is not None and below_t is not None and here_t > below_t:
            return None                  # 이 번호는 자식보다 늦게 뜬 다른 프로그램(번호 재사용)
        seen.add(pid)
        ppid, name = procs[pid]
        if CLAUDE_EXE.match(os.path.basename(str(name).replace("\\", "/"))):
            return pid
        pid, below_t = ppid, (here_t if here_t is not None else below_t)   # 진짜 조상은 모든 자손보다 먼저 떴다 · 모르는 고리는 건너 비교
    return None


def claude_pid_windows(k32=None):
    procs = process_table_windows(k32)
    if not procs:
        return None
    return walk_to_claude(procs, os.getppid(), start_of=lambda p: proc_start_windows(p, k32), child=os.getpid())


def proc_start(pid):
    """윈도우만 여기서 답한다(맥·리눅스는 부르는 쪽이 제 방법으로 읽는다) · 그 밖은 None."""
    return proc_start_windows(pid) if windows() else None
