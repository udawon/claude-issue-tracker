#!/usr/bin/env python3
"""실제 Claude Code 로 장터 설치 경로를 돌려 훅·도구 서버·터미널 명령이 같은 기록 폴더를 쓰는지 본다.

팀원 배포 준비 크리티컬: GitHub 장터 설치본에서 훅과 도구 서버가 다른 폴더를 써 잊힘 알림이 안 떴다.
그 전 시험은 --plugin-dir 로만 돌아 기본 폴더 이름이 우연히 같았다. 이 시험은 진짜 설치 명령을 쓴다.

기본은 건너뛴다(로그인한 claude 가 있어야 하고 claude -p 를 1회 돌린다 · 모델 호출 비용).
켜기: ISSUE_TRACKER_LIVE=1 python3 -m unittest discover -s <이 폴더> -p "chk_live_*.py"
  ISSUE_TRACKER_LIVE_CLAUDE=<claude 실행 파일 경로> 로 실행 파일을 고를 수 있다(없으면 PATH 의 claude).
격리: 설정 폴더는 임시 폴더(CLAUDE_CONFIG_DIR) · 자동 업데이트 끔(DISABLE_AUTOUPDATER=1) ·
  로그인만 원래 열쇠고리 항목을 쓴다(CLAUDE_SECURESTORAGE_CONFIG_DIR 빈 값). 내 실제 ~/.claude 설정은 바꾸지 않는다.
  임시 설정 폴더(.claude.json)에는 Claude Code 가 로그인 계정 정보를 적는다 — 그래서 끝나면 지운다
  (실패 원인을 보려고 남기려면 ISSUE_TRACKER_LIVE_KEEP=1).
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
CLAUDE = os.environ.get("ISSUE_TRACKER_LIVE_CLAUDE") or shutil.which("claude")
LIVE = os.environ.get("ISSUE_TRACKER_LIVE") == "1" and bool(CLAUDE)


@unittest.skipUnless(LIVE, "실제 claude 로 도는 시험 — ISSUE_TRACKER_LIVE=1 일 때만(로그인 필요 · claude -p 1회)")
class LiveMarketplaceInstall(unittest.TestCase):
    def test_folder_marketplace_install_uses_one_record_folder(self):
        tmp = tempfile.mkdtemp(prefix="it-live-")
        if os.environ.get("ISSUE_TRACKER_LIVE_KEEP") != "1":      # 임시 설정 폴더에 로그인 계정 정보가 적히므로 끝나면 지운다
            self.addCleanup(shutil.rmtree, tmp, True)
        mk = os.path.join(tmp, "mk")
        os.makedirs(os.path.join(mk, ".claude-plugin"))
        shutil.copytree(PLUGIN, os.path.join(mk, "plugins", "issue-tracker"), ignore=shutil.ignore_patterns("__pycache__"))
        with open(os.path.join(mk, ".claude-plugin", "marketplace.json"), "w", encoding="utf-8") as fh:
            json.dump({"name": "claude-issue-tracker", "owner": {"name": "test"}, "metadata": {"pluginRoot": "./plugins"},
                       "plugins": [{"name": "issue-tracker", "source": "./plugins/issue-tracker"}]}, fh)
        cfg, work, dbg = (os.path.join(tmp, x) for x in ("cfg", "분기보고서", "dbg"))
        os.makedirs(cfg)
        os.makedirs(work)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"CLAUDE_CONFIG_DIR": cfg, "CLAUDE_SECURESTORAGE_CONFIG_DIR": "", "DISABLE_AUTOUPDATER": "1",
                    "ENABLE_CLAUDEAI_MCP_SERVERS": "false", "ISSUE_TRACKER_DEBUG_DIR": dbg})

        def run(args):
            p = subprocess.run([CLAUDE] + args, cwd=work, env=env, capture_output=True, text=True, timeout=300,
                               stdin=subprocess.DEVNULL)
            self.assertEqual(p.returncode, 0, (args[:3], p.stdout[-800:], p.stderr[-800:]))
            return p.stdout

        run(["plugin", "marketplace", "add", mk])
        run(["plugin", "install", "issue-tracker@claude-issue-tracker", "--scope", "user"])
        run(["-p", "--model", "haiku", "안녕이라고만 답해 줘"])

        with open(os.path.join(dbg, "mcp-server.jsonl"), encoding="utf-8") as fh:
            notes = [json.loads(l) for l in fh]
        hook = [os.path.dirname(p) for p in glob.glob(os.path.join(cfg, "plugins", "data", "*", "issues.json"))]
        self.assertTrue(notes)
        for n in notes:                                                       # Claude Code 가 준 값을 덮지 않았다
            self.assertTrue(n["plugin_data_given"], n)
        self.assertEqual(len(hook), 1, hook)                                  # 기록 폴더는 한 곳만
        for n in notes:
            self.assertEqual(os.path.realpath(n["data_dir"]), os.path.realpath(hook[0]))   # 도구 서버 = 훅
        with open(os.path.join(hook[0], "issues.json"), encoding="utf-8") as fh:
            self.assertTrue(json.load(fh).get("welcomed"))
        # 터미널 명령(Bash 꼴 · CLAUDE_PLUGIN_DATA 없음)도 실제로 도는 플러그인 자리에서 같은 폴더를 찾는다
        code = "import sys; sys.path.insert(0, sys.argv[1]); import issues_core as ic; print(ic.resolve_data_dir())"
        bash_env = {k: v for k, v in env.items() if k != "ISSUE_TRACKER_DEBUG_DIR"}
        got = subprocess.run([sys.executable, "-c", code, os.path.join(notes[0]["root"], "lib")], env=bash_env,
                             capture_output=True, text=True, timeout=30).stdout.strip()
        self.assertEqual(os.path.realpath(got), os.path.realpath(hook[0]))


if __name__ == "__main__":
    unittest.main()
