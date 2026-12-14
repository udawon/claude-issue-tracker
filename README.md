# claude-issue-tracker

Claude Code 에 일을 맡기면 Claude 가 알아서 이슈로 적어 두고(메인 · 서브 · 엑스트라 3단 · 만든 뒤 답 끝에 한 줄로 알림 · 「이슈로 만들어」라고 하지 않아도 됨), 오래 손대지 않은 일을 알려 주는 플러그인입니다.
자리가 틀렸으면 「지워」·「메인으로」·「○○ 밑으로」라고 하면 됩니다.
이미 있는 이슈는 「이슈 정리해 줘」라고 하면 Claude 가 열린 이슈 전체로 메인·서브 정리 안을 한 번에 보여 주고, 「좋아」라고 하면 그때 옮깁니다(열린 메인 이슈가 쌓이면 한 번 먼저 제안합니다 · 「정리 되돌려」로 되돌림).
끝난 것 같은데 열려 있는 이슈는 그 폴더의 하루 첫 대화에서 「이 N건 닫을까요?」로 한 번에 묻고 답한 것만 닫습니다. 날짜를 정한 일은 그날 「오늘 볼 일」로 알립니다(묻기 끄기 `ISSUE_TRACKER_CLOSE_ASK=0`).
이미 쓰던 분은 0.6.0 을 받은 뒤 처음 여는 세션에 이 한 줄을 한 번 봅니다: 「이슈 추적기 0.6.0: 이제 Claude 가 맡긴 일을 알아서 이슈로 만들고 한 줄로 알립니다 · 끄려면 ~/.claude/settings.json 의 "env" 에 "ISSUE_TRACKER_GUIDE": "off" 를 넣습니다」
처음 여는 폴더에 이슈를 적어 둔 곳(이슈 폴더 · 할 일 파일 · GitHub 이슈 등)이 있으면 한 번 묻고 그곳에 연결합니다(자세한 것은 플러그인 폴더의 README).
이슈 번호는 `ISS-261201-quarter-report` 처럼 **ISS-날짜-이름** 꼴입니다(이름은 Claude 가 제목을 보고 영어로 짓습니다). 이어 볼 곳을 바꾸려면 `/issue-tracker:connect` 를 입력합니다.
기록은 내 맥 안의 파일에만 남습니다. GitHub 이슈를 연결한 폴더에서만 `gh` 로 그 저장소의 이슈를 읽어 옵니다(읽기만).
새 판이 나오면 대화에서 「지금 업데이트할까요? 예 / 아니오 / 나중에」를 묻습니다. 그래서 하루 한 번 이 저장소의 판 번호·바뀐 점 파일 둘을 읽고, 「예」라고 하면 Claude Code 의 `claude plugin` 명령이 새 판을 받습니다. `ISSUE_TRACKER_UPDATE_CHECK=0` 이면 확인·카드·받기를 모두 하지 않습니다(`/issue-tracker:update` 포함).
맥에서는 `claude` 를 열 때 화면 위에 늘 떠 있는 작은 **이슈 창**이 저절로 뜹니다(다시 켜기 `/issue-tracker:window` · 끄기 `ISSUE_TRACKER_WINDOW=0` · 맥 전용 · 자세한 것은 [docs/install.md](docs/install.md) 「이슈 창」).

## 설치 (두 줄)

```
claude plugin marketplace add udawon/claude-issue-tracker
```
```
claude plugin install issue-tracker@claude-issue-tracker --scope user
```

이 저장소는 공개입니다. GitHub 계정이나 로그인 없이 위 두 줄로 설치합니다. 내 컴퓨터에 git 이 있어야 합니다. Claude Code 가 장터를 git 으로 받기 때문입니다(Claude Code 2.1.332 프로그램 안의 안내 글 「Git is required to install marketplaces.」 · 2026-12-02 확인). 맥에서 `git --version` 이 안 되면 `xcode-select --install` 로 설치합니다.
설치 뒤 처음 여는 폴더에서는 「이 폴더를 믿는지」 묻는 창이 뜹니다. 기본 선택이 `No, exit` 라서 엔터만 누르면 꺼집니다. 아래 화살표(↓)로 `Yes, I trust this folder` 를 고른 뒤 엔터를 누릅니다.
처음 설치하는 분은 [docs/install.md](docs/install.md) 를 따라 합니다. 준비물(git 포함)과 설치가 됐는지 확인하는 법이 있습니다.

**윈도우**: 같은 두 줄로 설치합니다. 준비물은 Git for Windows 와 `python3` 이름으로 뜨는 파이썬 3.9 이상입니다(python.org 의 Python install manager 로 설치하면 그 이름이 생깁니다).
터미널 `claude` 와 데스크톱 앱 Code 화면에서 이슈 만들기·알림·목록·예약 칸 기록·새 판 알림이 돌게 고쳤고, 이슈 창은 아직 맥에서만 뜹니다(윈도우 창은 준비 중).
윈도우 실물에서는 아직 써 보지 않았습니다(맥에서 윈도우를 흉내 낸 시험만 통과). 자세한 것은 [docs/install.md](docs/install.md) 「윈도우에서 쓰기」.
지울 때는 적어 둔 이슈를 남기는 `--keep-data` 를 붙입니다(빼면 이슈 기록까지 지워짐 · [docs/install.md](docs/install.md) 「지우기」).

## 들어 있는 것

| 자리 | 무엇 |
|---|---|
| `plugins/issue-tracker/` | 플러그인 본체. 동작·알려진 한계·시험은 그 폴더의 README 에 있습니다 |
| `.claude-plugin/marketplace.json` | 장터 목록(이 플러그인 하나) |
| `docs/install.md` | 설치 안내 |

## 원본

이 저장소의 `plugins/issue-tracker/` 가 원본입니다. 다른 자리에 있는 같은 폴더는 사본이고, 원본을 고친 뒤 `diff -rq` 로 맞춥니다(따라 맞추는 도구는 없습니다).

## 새 판 내보내기 (관리자용)

커밋마다 묻지 않습니다. **판 번호를 올려 main 에 올린 것**이 「내보낸 새 판」입니다.

1. `plugins/issue-tracker/.claude-plugin/plugin.json` 의 `"version"` 을 올립니다(예: `0.4.0` → `0.4.1` · 숫자.숫자.숫자).
2. `plugins/issue-tracker/CHANGELOG.md` 맨 위에 `## 0.4.1` 절을 하나 더하고, 팀원이 알아들을 말로 1~3줄을 `- ` 로 적습니다(물음에 그대로 보임 · 시험이 판 번호와 맞는지 봄).
3. 시험을 돌리고(아래 「시험」) 두 파일을 함께 커밋해 main 에 올립니다(push).
4. 그 뒤 쓰는 사람마다 **새로 연 대화**에서 묻습니다. 대화를 연 뒤에 새 판을 알게 되면 그날 그 대화에서는 한 줄로 알리기만 하고, **다음 날 첫 새 대화**에서 묻습니다.
   그래서 하루에 한 번만 대화를 여는 사람은 내보낸 다음 날 첫 대화에서 알림을, 그다음 날 첫 대화에서 물음을 봅니다(바로 보려면 `/issue-tracker:update`).

판 번호를 안 올린 커밋은 이미 설치한 사람에게 가지 않습니다(Claude Code 도 판 번호가 바뀐 때만 새 사본을 받음 · `claude plugin update` 도 「already at the latest version」).
다만 새로 설치하는 사람은 main 맨 끝을 받습니다. 아직 내보내지 않을 작업은 다른 가지에 두었다가, 내보낼 때 main 에 합치고 판 번호를 올리는 편이 안전합니다.

## 시험

```
python3 -m unittest discover -s plugins/issue-tracker/checks -p "chk_*.py"
```

파이썬 3.9 과 3.11 에서 돌려 봤습니다. 바깥 설치는 필요 없습니다.
윈도우 시험은 `.github/workflows/windows.yml` 에 있습니다(GitHub 의 윈도우 컴퓨터에서 파이썬 3.9 · 3.13 으로 윈도우 시험과 전체 시험을 돌림). 이 저장소에 올려야 돕니다.
맥에서만 뜻이 있는 시험(가짜 `#!/bin/sh` 명령 · `/bin/sh` · 파일 권한 · 맥 정기 작업 · 맥 창)은 윈도우에서 까닭을 달고 건너뜁니다(실패로 숨기지 않고 건너뛴 수로 셉니다). 윈도우 컴퓨터에서 실제로 돌려 본 적은 아직 없습니다.
