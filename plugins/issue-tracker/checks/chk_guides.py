"""안내 글 시험(2026-12-01) — 사람이 읽는 안내가 실제 동작과 맞는지.

  Guides  지우기 명령은 기록을 남기는 --keep-data 가 먼저 보임 · 기록까지 지우는 명령은 바로 앞에 「되돌릴 수 없」 경고 ·
          이름 예시는 새 꼴(ISS-YYMMDD-코드명) · 연결 명령(/issue-tracker:connect) 안내 · 새 이슈 명령은 Claude 에게 코드명을 짓게 함
          (저장소 docs/install.md 는 플러그인만 받은 경우 없어 그 시험만 건너뜀)
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))

import support as F  # noqa: E402


class Guides(unittest.TestCase):
    INSTALL = os.path.join(os.path.dirname(os.path.dirname(PLUGIN)), "docs", "install.md")

    def install_text(self):
        if not os.path.exists(self.INSTALL):
            self.skipTest("저장소의 docs/install.md 가 없음(플러그인만 받은 경우)")
        return F.read(self.INSTALL)

    def test_uninstall_keeps_the_records_by_default_and_deleting_them_is_a_separate_warned_step(self):
        """2026-12-01: `claude plugin uninstall` 은 기본으로 기록 폴더(~/.claude/plugins/data/<이름>/)까지 지운다
        (도움말: --keep-data = Preserve the plugin's persistent data directory). 안내의 지우기 명령은 기록을 남겨야 한다."""
        lines = self.install_text().splitlines()
        cmds = [(i, l.strip()) for i, l in enumerate(lines) if l.strip().startswith("claude plugin uninstall")]
        self.assertTrue(cmds)
        self.assertIn("--keep-data", cmds[0][1])                                # 먼저 보이는 명령 = 기록을 남김
        for i, c in cmds:
            if "--keep-data" not in c:                                           # 기록까지 지우는 명령은 바로 앞에 경고
                near = "\n".join(lines[max(0, i - 8):i])
                self.assertIn("되돌릴 수 없", near, c)
        self.assertNotIn("휴지통으로 옮깁니다", "\n".join(l for l in lines if "적어 둔 이슈까지" in l and "--keep-data" in l))

    def test_examples_use_the_new_names_and_the_connect_command_is_told(self):
        for path, text in ((self.INSTALL, self.install_text()), (os.path.join(PLUGIN, "README.md"), F.read(os.path.join(PLUGIN, "README.md")))):
            self.assertIn("ISS-", text, path)
            self.assertIn("/issue-tracker:connect", text, path)
            for old in ("번호 **A**", "A, B, C 순서", "(예: A, A-1)", ": A 「"):
                self.assertNotIn(old, text, (path, old))

    def test_the_new_command_tells_claude_to_give_a_name(self):
        src = F.read(os.path.join(PLUGIN, "commands", "new.md"))
        self.assertIn("name", src)
        self.assertIn("영어", src)


if __name__ == "__main__":
    unittest.main()
