#!/usr/bin/env python3
"""실제 Claude Code 로 장터 설치 경로를 돌려 훅·도구 서버·터미널 명령이 같은 기록 폴더를 쓰는지 본다.

팀원 배포 준비 크리티컬: GitHub 장터 설치본에서 훅과 도구 서버가 다른 폴더를 써 잊힘 알림이 안 떴다.
그 전 시험은 --plugin-dir 로만 돌아 기본 폴더 이름이 우연히 같았다. 이 시험은 진짜 설치 명령을 쓴다.
설치 방식 두 가지를 돌린다:
  ① 폴더 장터(내 맥 폴더를 장터로) : Claude Code 가 원본 폴더에서 돌린다. 설치 자리 계산(plugin_data_from_root)은 안 탄다
  ② git 원격 장터(git-subdir · 이 맥 안의 git 저장소를 file:// 로) : GitHub 장터처럼 설치본이 캐시 자리
     (<설정>/plugins/cache/<장터>/<플러그인>/<판>/)에서 돈다. 터미널 명령이 쓰는 설치 자리 계산이 실제 Claude Code 가
     주는 기록 폴더 이름과 같은지 여기서 문다(검증 결함 4: ①만 있어서 그 계산이 실제 설치에서 한 번도 안 돌았다)

기본은 건너뛴다(로그인한 claude 가 있어야 하고 claude -p 를 설치 방식마다 1회씩 돌린다 · 모델 호출 비용).
켜기: ISSUE_TRACKER_LIVE=1 python3 -m unittest discover -s <이 폴더> -p "chk_live_*.py"
  ISSUE_TRACKER_LIVE_CLAUDE=<claude 실행 파일 경로> 로 실행 파일을 고를 수 있다(없으면 PATH 의 claude).
격리: 설정 폴더는 임시 폴더(CLAUDE_CONFIG_DIR) · 자동 업데이트 끔(DISABLE_AUTOUPDATER=1) ·
  로그인만 원래 열쇠고리 항목을 쓴다(CLAUDE_SECURESTORAGE_CONFIG_DIR 빈 값). 내 실제 ~/.claude 설정은 바꾸지 않는다.
  임시 설정 폴더(.claude.json)에는 Claude Code 가 로그인 계정 정보를 적는다. 그래서 끝나면 지운다
  (실패 원인을 보려고 남기려면 ISSUE_TRACKER_LIVE_KEEP=1).
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
CLAUDE = os.environ.get("ISSUE_TRACKER_LIVE_CLAUDE") or shutil.which("claude")
LIVE = os.environ.get("ISSUE_TRACKER_LIVE") == "1" and bool(CLAUDE)
if os.environ.get("ISSUE_TRACKER_LIVE_KEEP") == "1":                 # 남겨 두기: 시험 도우미도 지우지 않게
    os.environ["ISSUE_TRACKER_KEEP_TMP"] = "1"

import support  # noqa: E402

MARKET = "claude-issue-tracker"


@unittest.skipUnless(LIVE, "실제 claude 로 도는 시험: ISSUE_TRACKER_LIVE=1 일 때만(로그인 필요 · 설치 방식마다 claude -p 1회)")
class LiveMarketplaceInstall(unittest.TestCase):
    def setUp(self):
        self.tmp = support.tmpdir("it-live-", self)     # 끝나면 지운다(임시 설정 폴더에 로그인 계정 정보가 적힘)
        self.cfg, self.work, self.dbg = (os.path.join(self.tmp, x) for x in ("cfg", "분기보고서", "dbg"))
        os.makedirs(self.cfg)
        os.makedirs(self.work)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        self.env.update({"CLAUDE_CONFIG_DIR": self.cfg, "CLAUDE_SECURESTORAGE_CONFIG_DIR": "", "DISABLE_AUTOUPDATER": "1",
                         "ENABLE_CLAUDEAI_MCP_SERVERS": "false", "ISSUE_TRACKER_DEBUG_DIR": self.dbg})

    def run_claude(self, args):
        p = subprocess.run([CLAUDE] + args, cwd=self.work, env=self.env, capture_output=True, text=True, encoding="utf-8", timeout=300,
                           stdin=subprocess.DEVNULL)
        self.assertEqual(p.returncode, 0, (args[:3], p.stdout[-800:], p.stderr[-800:]))
        return p.stdout

    def install_and_open(self, marketplace_dir):
        self.run_claude(["plugin", "marketplace", "add", marketplace_dir])
        self.run_claude(["plugin", "install", "issue-tracker@%s" % MARKET, "--scope", "user"])
        self.run_claude(["-p", "--model", "haiku", "안녕이라고만 답해 줘"])

    def installed_python(self, root, code):
        """설치된 사본의 lib 로 짧은 파이썬을 돌린다. 터미널(Bash) 꼴: Claude Code 값(CLAUDE_PLUGIN_DATA)이 없다."""
        env = {k: v for k, v in self.env.items() if k != "ISSUE_TRACKER_DEBUG_DIR"}
        p = subprocess.run([sys.executable, "-I", "-B", "-c", "import sys; sys.path.insert(0, sys.argv[1]); " + code,
                            os.path.join(root, "lib")], env=env, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def check_one_folder(self):
        """→ (도구 서버가 돈 자리, 기록 폴더). 훅·도구 서버·터미널 명령이 같은 기록 폴더를 쓰는지 본다."""
        with open(os.path.join(self.dbg, "mcp-server.jsonl"), encoding="utf-8") as fh:
            notes = [json.loads(l) for l in fh]
        hook = [os.path.dirname(p) for p in glob.glob(os.path.join(self.cfg, "plugins", "data", "*", "issues.json"))]
        self.assertTrue(notes)
        for n in notes:                                                       # Claude Code 가 준 값을 덮지 않았다
            self.assertTrue(n["plugin_data_given"], n)
        self.assertEqual(len(hook), 1, hook)                                  # 기록 폴더는 한 곳만
        for n in notes:
            self.assertEqual(os.path.realpath(n["data_dir"]), os.path.realpath(hook[0]))   # 도구 서버 = 훅
        with open(os.path.join(hook[0], "issues.json"), encoding="utf-8") as fh:
            self.assertTrue(json.load(fh).get("welcomed"))
        root = notes[0]["root"]
        got = self.installed_python(root, "import issues_core as ic; print(ic.resolve_data_dir())")
        self.assertEqual(os.path.realpath(got), os.path.realpath(hook[0]))     # 터미널 명령도 같은 폴더
        return root, hook[0]

    def test_folder_marketplace_install_uses_one_record_folder(self):
        mk = os.path.join(self.tmp, "mk")
        os.makedirs(os.path.join(mk, ".claude-plugin"))
        shutil.copytree(PLUGIN, os.path.join(mk, "plugins", "issue-tracker"), ignore=shutil.ignore_patterns("__pycache__"))
        with open(os.path.join(mk, ".claude-plugin", "marketplace.json"), "w", encoding="utf-8") as fh:
            json.dump({"name": MARKET, "owner": {"name": "test"}, "metadata": {"pluginRoot": "./plugins"},
                       "plugins": [{"name": "issue-tracker", "source": "./plugins/issue-tracker"}]}, fh)
        self.install_and_open(mk)
        self.check_one_folder()

    @unittest.skipUnless(shutil.which("git"), "git 이 있어야 git 원격 장터를 만든다")
    def test_git_marketplace_install_runs_from_the_cache_and_the_name_matches(self):
        remote = os.path.join(self.tmp, "remote")
        os.makedirs(remote)
        shutil.copytree(PLUGIN, os.path.join(remote, "plugins", "issue-tracker"), ignore=shutil.ignore_patterns("__pycache__"))
        support.git(remote, "init", "-q", "-b", "main")
        support.git(remote, "add", "-A")
        support.git(remote, "commit", "-q", "-m", "plugin")
        mk = os.path.join(self.tmp, "mk-git")
        os.makedirs(os.path.join(mk, ".claude-plugin"))
        with open(os.path.join(mk, ".claude-plugin", "marketplace.json"), "w", encoding="utf-8") as fh:
            json.dump({"name": MARKET, "owner": {"name": "test"}, "plugins": [{"name": "issue-tracker", "source": {
                "source": "git-subdir", "url": "file://" + remote, "path": "plugins/issue-tracker", "ref": "main"}}]}, fh)
        self.install_and_open(mk)
        root, data = self.check_one_folder()
        cache = os.path.realpath(os.path.join(self.cfg, "plugins", "cache"))
        self.assertTrue(os.path.realpath(root).startswith(cache + os.sep), root)      # 원본 자리가 아니라 캐시 자리에서 돌았다
        computed = self.installed_python(root, "import issues_core as ic; print(ic.plugin_data_from_root(ic.PLUGIN_ROOT))")
        self.assertNotEqual(computed, "None")
        self.assertEqual(os.path.realpath(computed), os.path.realpath(data))          # 설치 자리 계산 = Claude Code 가 준 이름
        self.assertEqual(os.path.basename(data), "issue-tracker-%s" % MARKET)


if __name__ == "__main__":
    unittest.main()
