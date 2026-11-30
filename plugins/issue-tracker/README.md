# 이슈 추적기 (시제품 0.3 · 명시형)

Claude Code 에서 **「이슈로 만들어」라고 할 때만** 이슈를 만듭니다.
대화 중에 **사용자가** 지금 일과 다른 일을 꺼내면 Claude 가 한 번 묻습니다. **「"…"을 서브 이슈로 남길까요? (예 / 나중에 / 아니)」**
지금 일과 연결이 없는 다른 업무면 서브가 아니라 **「"…"을 별도 이슈로 만들까요? (예 / 아니)」** 로 묻습니다.
Claude 가 답하면서 스스로 꺼낸 제안·아이디어는 묻지 않습니다.
그렇게 생긴 **메인 이슈와 그 아래 이슈들(서브 · 엑스트라)**, 그리고 손 안 댄 지 오래된 이슈(**잊혀져가는 8~14일 · 잊혀진 15일부터**)를 보여 줍니다.
처음 켠 폴더에 이슈를 적어 둔 곳이 이미 있으면 한 번 묻고 그곳에 연결합니다(아래 「처음 켤 때」).

**원본**: `claude-issue-tracker` 저장소의 `plugins/issue-tracker/` 가 원본입니다. 다른 자리에 있는 같은 폴더는 사본이고, 원본을 고친 뒤 `diff -rq` 로 맞춥니다(따라 맞추는 도구는 없습니다).

## 이렇게 씁니다

| 하는 말 | 일어나는 일 |
|---|---|
| 「이 일 이슈로 만들어 줘」 | 메인 이슈가 생깁니다(번호 A, B, C…). 제목은 Claude 가 짧게 지어 바로 만들고, 고치라고 하면 고칩니다 |
| (지금 일을 하다가 다른 일이 생김. 예: 메일을 쓰다 「서명 템플릿 자체를 바꿔야 하는데」) | Claude 가 「서브 이슈로 남길까요?」를 한 번 묻습니다 |
| (「그거랑 상관없는데 …」처럼 다른 업무를 꺼냄) | Claude 가 「별도 이슈로 만들까요?」를 한 번 묻습니다(예: 새 메인) |
| 「예」 / 「나중에」 / 「아니」 | 서브(A-1)가 생김 / 서브가 **보류**로 생김 / 안 만들고 다시 안 물음 |
| 서브를 하다가 또 다른 일 | 그 서브 밑에 엑스트라(A-1-1)가 생깁니다 |
| 「이건 끝났어」 | 바로 **끝남**으로 바꾸고 한 줄로 알립니다(애매한 말에는 안 바꿉니다) |
| 메인을 끝내는데 진행 중인 서브가 있음 | ① 같이 끝냄 ② 따로 떼어 냄(홑 이슈로) ③ 메인을 끝내지 않음. 셋 중 하나를 묻습니다 |
| 새 세션을 열 때 | 잊혀진·잊혀져가는 이슈가 있으면 첫 화면 **첫 줄**에 알립니다(모든 폴더 · 연결한 곳의 이슈 포함) |

- 보기: Claude Code 안에서 `/issue-tracker:issues`(이 폴더 · 다른 폴더는 수만 · `all` 을 붙이면 모든 폴더) · 터미널에서 `python3 <이 폴더>/bin/issue-tracker view`(모든 폴더)
- 직접 만들기: `/issue-tracker:new <제목>`. 명령 뒤에 쓴 글은 **전부 제목**이 됩니다(200자에서 자름). 「…로 만들고 설명도 해 줘」처럼 이어 쓰면 그 말까지 제목에 들어갑니다(검증 실측).
- 두 명령은 **사용자가 칠 때만** 돕니다(`disable-model-invocation`). 명령은 셸을 쓰지 않고 위 도구 서버로 일합니다. 제목에 `$(…)`·따옴표가 있어도 글자 그대로 들어갑니다(실측).
- **보류**는 「무엇을 기다리는지」가 있을 때만 조용히 있습니다. 「나중에」로 만든 서브는 **메인이 끝날 때까지** 기다리고,
  메인이 끝나면(떼어 냈을 때) 그날부터 날 수를 셉니다. 그래서 메인을 끝낸 뒤 잊혀진 서브가 8일째부터 다시 보입니다.
  날짜를 기다리게 할 수도 있습니다(「다음 달 7일에 다시 보자」라고 하면 그날까지 보류).

## 처음 켤 때

폴더를 처음 열면 그 폴더에서 이슈를 적어 둔 곳을 찾습니다. 찾기는 **파일과 git 기록만** 봅니다(네트워크를 쓰지 않음 · 프로젝트에 아무것도 쓰지 않음).
찾은 것에 따라 네 가지로 갈립니다.

| 찾은 것 | 하는 일 |
|---|---|
| 그 폴더를 맡은 체계가 분명함(pmcc-core 의 PM 폴더 · PM 이슈 파일 모양 · Mindshare 훅) | 묻지 않고 그곳에 연결합니다. 첫 화면에 아무것도 띄우지 않습니다 |
| 이슈를 적어 둔 곳(md 이슈 폴더 `issues/` 등 · 할 일 파일 `TODO.md` 등 · 이슈를 쓰는 GitHub 저장소) | **카드 한 장으로 한 번** 묻습니다. 「1)」「2)」처럼 번호로 답합니다. 맨 끝 두 줄은 「이 컴퓨터에만 따로 적기」와 「나중에」입니다 |
| 이슈로 나눠 적는 곳은 없고 커밋이 둘 이상 | 이슈로 나눠 적는 방식과, 그 프로젝트에서 뽑은 **첫 이슈 후보**(합치지 않은 브랜치 · README 의 체크 안 된 할 일 · 최근 2주 커밋 묶음 · 코드의 TODO·FIXME 수, 최대 5개)를 한 장으로 제안합니다. 「예 / 고쳐서 / 나중에」로 답합니다 |
| 아무것도 없음(빈 폴더 등) | 묻지 않고 이 컴퓨터의 이슈 추적기 기록으로 시작합니다 |

- **카드는 폴더마다 한 번만** 뜹니다. 그 세션에 답하지 않으면 다음 세션에서 다시 묻지 않고 이 컴퓨터 기록으로 둡니다.
- **짧은 답은 훅이 직접 받습니다**(번호 · 예 · 네 · 나중에 · 아니 같은 12자 이하의 답). Claude 가 대신 고르지 않습니다.
  긴 말은 「**고쳐서 …**」 꼴만 답으로 받습니다. 「수정해줘 로그인 화면이 죽어」 같은 평소 작업 요청은 답이 아니고 **카드도 닫지 않습니다**(그 일을 시킨 뒤에 「예」라고 해도 됩니다).
- 제안에 「**예**」라고 하면 후보를 메인 이슈로 만듭니다. **이 컴퓨터의 이슈 추적기 기록에만** 만들고 저장소에는 파일을 만들지 않습니다.
  「고쳐서 2번 빼고」처럼 답하면 Claude 가 고친 목록대로 한 건씩 만듭니다. 「나중에」면 아무것도 만들지 않습니다.
- **헤드리스 세션(`claude -p` · SDK)에서는 묻지도 기억하지도 않습니다.** 다른 세션에 떠 있는 카드도 건드리지 않습니다. 다른 도구가 저장소에 띄우는 세션이 질문을 먹지 않게 하려는 것입니다.
- **git 이 느려 찾기를 시간 안에 못 끝내면**(한 번 2초 · 모두 4초) 묻지 않고 다음 세션에 다시 찾습니다. 한 번 느리면 그 찾기의 나머지 git 은 부르지 않아 세션 시작이 2초 넘게 늘지 않습니다.
  다시 찾기는 두 번까지이고, 세 번째 세션은 찾은 만큼으로 정합니다. 그동안 만드는 이슈는 이 컴퓨터 기록에 적힙니다.
- **제안 카드의 후보 글**(커밋 제목 · README 줄 · 브랜치 이름)에서 비밀값처럼 보이는 것은 「[가림]」으로 바꿔 싣습니다. 알려진 토큰 꼴(`ghp_` · `github_pat_` · `sk-` · `AKIA` · `xoxb-` 등) · 주소 속 비밀번호 · 「password=…」·「비밀번호: …」 꼴의 값 · 대문자·소문자·숫자가 섞여 붙임표·빗금 없이 32자 넘게 이어진 덩어리 · 끝이 `=` 인 긴 base64 덩어리입니다(브랜치 이름·경로처럼 붙임표·빗금으로 끊긴 글은 안 가림).
  가린 글은 카드 · 연결 기억 · 「예」로 만든 이슈 제목 어디에도 원래 글이 남지 않습니다.
- 할 일 파일은 **같은 파일이면 한 번만** 나옵니다(맥은 대소문자를 가리지 않아 `TODO.md` 와 `todo.md` 가 같은 파일입니다). 이름은 실제 파일 이름으로 보입니다.
- **이미 이 추적기로 이슈를 적어 온 폴더**(앞 판을 쓰던 폴더)는 처음 켠 폴더로 보지 않고 묻지 않습니다. 그대로 이 추적기 기록을 씁니다.
- 설치 뒤 처음 연 폴더에 카드가 뜨면 「이슈 추적기가 켜졌습니다」 줄이 먼저, 카드가 그다음에 나옵니다.

### 연결 대상

| 대상 | 무엇을 읽나 | 쓰기 |
|---|---|---|
| 이슈 추적기 기록(이 컴퓨터) | 이 플러그인의 `issues.json` | 이 플러그인만 씀 |
| PM 이슈 파일 | `issues/*.md`(pmcc-core · PM 이슈 파일 모양) | 읽기만 |
| Mindshare 장부 | Mindshare 훅이 가리키는 SQLite 장부 | 읽기만 |
| 이슈 폴더(md 파일) | `issues/` · `docs/issues/` · `.issues/` · `tasks/` · `docs/tasks/` · `backlog/` · `.github/issues/` 의 md 파일 | 읽기만 |
| 할 일 파일 | `TODO.md` · `TASKS.md` · `BACKLOG.md`(대소문자 상관없이 · 같은 파일은 한 번)의 체크 항목 | 읽기만 |
| GitHub 이슈 | 그 저장소의 이슈 100개(`gh api graphql` · 부모 · 막힘 포함) | 읽기만 |

**노션은 지원하지 않습니다.**
잊힘 판정은 대상과 상관없이 같은 규칙 하나로 합니다(진행 0~7일 · 잊혀져가는 8~14일 · 잊혀진 15일부터 · 보류는 기다리는 것이 적혀 있을 때만 조용히).

### 연결한 곳의 이슈도 저절로 보입니다

- **첫 줄 잊힘 알림**에 연결한 곳(md 폴더 · 할 일 파일 · GitHub)의 잊혀진·잊혀져가는 이슈가 이 추적기 이슈와 한 줄에 섞여 나옵니다.
  PM 이슈 파일 · Mindshare 가 맡은 폴더의 이슈는 섞지 않습니다(그 체계가 자기 자리에서 알립니다. 섞으면 같은 잊힘이 두 군데서 울리고 이 추적기 이슈가 「외 N」 뒤로 밀립니다).
  예: `이슈 추적기: 잊혀진 1 · 잊혀져가는 1. A 추적기 옛 일(잊혀진 29일) · md: 로그인 오류 고치기(잊혀져가는 10일). 보기: /issue-tracker:issues`
- **`/issue-tracker:issues`** 끝에 「연결한 곳」이 붙습니다. 지금 폴더가 연결된 곳이면 그 이슈를 펴서 보이고, 다른 연결 폴더는 수만 보입니다(`all` 을 붙이면 모두 폄).
- 판정은 어느 곳에서 읽었든 같은 규칙 하나입니다(`lib/connect/judge.py`).
- **GitHub 은 세션 시작을 늦추지 않습니다.** 받아 둔 사본으로 알리고 첫 줄 끝에 「GitHub 저장소 사본 11-28 10:00 기준」처럼 몇 시각 기준인지 적습니다.
  사본이 5분보다 오래됐으면 세션을 연 뒤 뒤에서 새로 받습니다(gh 한 번에 20초 · 모두 60초 상한 · 세션은 기다리지 않음).
  사본이 없으면 「GitHub 저장소 아직 못 받음」이라고 적습니다. 받기에 실패해도 오류로 띄우지 않고 옛 사본을 그대로 씁니다(2분 뒤에 다시 시도).
  마지막 받기가 안 됐으면 **gh 가 알려 준 만큼 까닭을 한 마디** 붙입니다: gh 로그인 안 됨(터미널에서 `gh auth login` 하라는 말 포함) · 저장소에 접근 못 함 · 네트워크 연결 안 됨 · GitHub 사용 한도 넘음 · 시간 안에 답 없음 · gh 명령 없음 · 받은 내용 모양이 다름 · 그 밖은 「까닭 모름(gh 종료 코드 N)」.
  예: `GitHub 저장소 아직 못 받음(네트워크 연결 안 됨)` · 옛 사본이 있으면 `사본 11-28 10:00 기준(새로 받지 못함: 네트워크 연결 안 됨)`. 보기와 그 폴더의 Claude 에게도 같은 까닭이 갑니다.
- 화면 없이 도는 세션(`claude -p` · SDK)에서는 연결한 곳을 읽지도 받지도 않습니다.

### 다른 곳에 연결한 폴더

이 추적기 기록이 아닌 곳에 연결한 폴더에서는:

- **PM 이슈 파일 · Mindshare 가 맡은 폴더**(처음 켤 때 묻지 않고 연결한 곳)는 세션 시작·매 턴에 아무것도 띄우지 않습니다. 그 폴더는 자기 체계가 알립니다. 그 이슈는 다른 폴더의 첫 줄 알림에도 섞지 않고, 보기(`/issue-tracker:issues all` 처럼 청할 때)에만 나옵니다.
- **md 폴더 · 할 일 파일 · GitHub 에 연결한 폴더**는 첫 줄 잊힘 알림을 띄우고, Claude 에게는 「이 폴더의 이슈가 어디 있고 어떻게 적는지」와 그 폴더의 진행 중인 이슈를 넣습니다.
- **이 추적기 기록에 이슈를 만들거나 바꾸지 않습니다.** 도구 서버(issue_new · issue_update) · 터미널 명령(new · set) · 훅(도구 호출 거절)이 모두 거절하고, 거절 글에 **그 폴더에서는 어디에 어떻게 적는지**를 적습니다.
  - md 폴더: 그 폴더(예: `issues/`)에 md 파일 하나를 만들어 머리말에 `title: 제목` · `status: open`(서브면 `parent: 부모 파일 이름`). 끝나면 `status: done`
  - 할 일 파일: `TODO.md` 등에 `- [ ] 할 일` 한 줄(아래 일은 두 칸 들여 씀). 끝나면 `[x]`
  - GitHub: 그 저장소의 이슈로(`gh issue create --repo 저장소` 또는 웹). 끝나면 그 이슈를 닫음
  그 폴더 아래 폴더에서 불러도 같습니다. 보기(issue_list · `/issue-tracker:issues` · 터미널 list · view · notice)는 됩니다. 이 추적기가 그곳에 직접 써 주지는 않습니다.
- 연결을 바꾸려면 기록 자리의 `connections.json` 에서 그 폴더 줄을 지웁니다(다음 세션에 다시 묻습니다). 바꾸는 명령은 아직 없습니다.

## 설치

필요한 것: `python3` 3.9 이상(맥 기본 `/usr/bin/python3` 로 됨). 바깥 설치는 없습니다.
네트워크는 GitHub 이슈를 연결한 폴더에서만 씁니다(아래 「무엇을 남기나」).

**이번 세션에만 켜 보기** (확인함 · Claude Code 2.1.322)

```
claude --plugin-dir <이 README 가 있는 폴더의 절대경로>
```

**한 번 설치해 두고 늘 쓰기 (장터 `claude-issue-tracker`)**

이 플러그인만 담은 저장소 `claude-issue-tracker` 가 장터 목록을 함께 갖고 있습니다. 팀원용 한 쪽 안내는 그 저장소의 `docs/install.md` 입니다.

```
claude plugin marketplace add <저장소 주소>
claude plugin install issue-tracker@claude-issue-tracker --scope user
```

모든 폴더에서 쓰는 도구라 사용자 범위(`--scope user`)로 설치합니다. 다시 열면 첫 화면에 「이슈 추적기가 켜졌습니다」가 한 번 뜹니다(PM 폴더·다른 곳에 연결한 폴더가 아닌 폴더에서).
처음 여는 폴더의 「이 폴더를 믿는지」 창은 기본 선택이 `No, exit` 입니다. 아래 화살표로 `Yes, I trust this folder` 를 고른 뒤 엔터(실측 2026-11-30 · v2.1.332).
확인한 것: 격리한 설정 폴더(`CLAUDE_CONFIG_DIR`)에서 폴더 장터와 git 원격 장터(GitHub 장터처럼 설치본이 캐시 자리에서 도는 방식) 두 가지로 설치하고, 훅·도구 서버·터미널 명령이 같은 기록 자리를 쓰는 것(`chk_live_install`).
미검증인 점: pmcc-core 팀 설치 스크립트가 사용자 설정을 덮어쓸 때 이 설치 기록이 지워지는지.

## PM 작업 방식(pmcc-core)과 함께 쓸 때

팀 공유본에는 PM 과 대화하며 일하는 방식의 플러그인 `pmcc-core` 도 있습니다. 둘 다 「이슈」를 다루지만 겹치는 이름은 없습니다
(명령 `/issue-tracker:…` 와 `/pmcc-core:…` · 도구는 이 플러그인만 냄 · pmcc-core 의 훅은 이 도구를 보지 않음 · 기록 자리도 다름).
**pmcc-core 의 PM 폴더**(`.pmcc/config.json` 이 있는 폴더와 그 아래 · 제품 저장소 `.git` 경계 안쪽은 제외)에서는:

- 세션 시작 알림·매 턴 알림·Claude 에게 주는 지시를 하지 않습니다.
- **이 추적기로 이슈를 만들거나 바꾸지 않습니다.** 도구 서버(issue_new · issue_update)와 터미널 명령(new · set)이 「이 폴더는 PMCC 이슈를 씁니다」로 거절하고,
  훅도 그 도구 호출을 허용하지 않고 거절합니다(deny · 까닭이 Claude 에게 감 · 자동 허용 끄기 설정과 상관없음).
  폴더를 알려 주는 자리가 둘(`CLAUDE_PROJECT_DIR` · 작업 폴더)이면 하나라도 PM 폴더일 때 거절합니다.
- 보기(issue_list · `/issue-tracker:issues` · 터미널 list · view · notice)는 됩니다. 승인 창 없이 허용하지는 않으므로 보기도 승인 창이 뜹니다.
- 처음 켤 때 묻지 않고 PM 이슈 파일에 연결해 둡니다(맥 이슈 창이 그 폴더를 PM 이슈 파일로 보여 주게).

까닭: 팀원 배포 준비 검증(r5 · 실제 claude · 두 플러그인 · PM 폴더)에서 pmcc-core 이슈 만들기가 승인 창에 막히자, Claude 가 이 추적기 도구로 「A」를 승인 없이 만들었습니다.
이슈가 PMCC 밖으로 새면 PM 쪽 목록·종결 절차에 잡히지 않아, 이 추적기가 막으려던 「잊힘」을 오히려 만듭니다.

**사람이 `/issue-tracker:new` 로 직접 불러도 PM 폴더에서는 거절합니다.** 명령도 Claude 가 같은 도구를 부르는 것이라, 도구 서버는 사람이 시킨 호출과 Claude 가 스스로 한 호출을 가를 수 없습니다.
가를 표시를 명령에 넣어도 Claude 가 그 표시를 똑같이 흉내 낼 수 있어 막는 힘이 없습니다. 이 추적기 이슈가 필요하면 PM 폴더가 아닌 폴더에서 엽니다.
(고르지 않은 쪽: 명령으로 부를 때만 허용 · 사람이 친 글을 훅이 보고 한 번만 쓰는 허락 파일을 남기는 방식. 앞의 것은 위 까닭으로 막는 힘이 없고, 뒤의 것은 새 상태 파일과 그 시험·만료 규칙이 늘어나는 데 비해 얻는 것이 「PM 폴더에서도 이 추적기에 적기」뿐이라 이 플러그인이 막으려는 일과 어긋납니다.)

PM 폴더를 알아보는 규칙은 pmcc-core 와 같습니다(시험이 지킴).
**한계: PM 폴더에서 주로 일하면 다른 폴더의 잊혀진 이슈 알림을 못 봅니다**(세션 시작 알림을 PM 폴더에서는 띄우지 않으므로). 가끔 `/issue-tracker:issues all` 로 봅니다.
우연히 `.pmcc/config.json` 이 있는 폴더(그 위 포함) 아래에서도 같은 일이 생기고, 그 폴더에서는 이 추적기로 만들 수도 없습니다(거절 글에 까닭이 나옵니다).

## 승인 창

이 플러그인은 **자기 도구 셋(issue_new · issue_update · issue_list)만** 승인 창 없이 쓰게 합니다(PreToolUse 훅 · 실측 승인 0번).
이 도구들은 아래 기록 파일 하나만 바꿉니다. 다른 도구·다른 MCP 서버는 건드리지 않습니다(시험이 지킴).
슬래시 명령도 따로 여는 것이 없습니다. 4단계까지의 명령 머리말 `allowed-tools: Bash(python3:*)` 는 명령이 도는 동안
`python3` 로 시작하는 Bash 를 모두 승인 없이 열었습니다(5단계 실측: 파일 쓰기까지 통과). 5단계에서 뺐습니다.

**이름이 같은 다른 서버가 있으면 자동 허용을 끕니다.** 다른 MCP 서버의 이름이 `plugin_issue-tracker_tracker`
(또는 `plugin:issue-tracker:tracker` 처럼 같은 꼴이 되는 이름)이면 도구 이름이 이 플러그인과 똑같아집니다.
5단계 실측에서 그런 서버가 이 플러그인 도구를 가리고 호출을 받았고, 이 훅이 그 호출까지 승인 없이 허용했습니다.
그래서 훅은 허용하기 전에 아래에서 같은 이름을 찾고, 있으면 허용하지 않고(평소 승인 창으로) 첫 화면과 호출 때 까닭을 알립니다.

1. 이 훅을 띄운 claude 의 명령줄: `--mcp-config`(파일 · JSON 글 · 상대 경로는 claude 가 선 폴더 기준)와 `--plugin-dir` · `--plugin-url`(이름이 `issue-tracker` 인 다른 플러그인).
   명령줄은 **낱말 경계 그대로** 읽습니다(맥 = 운영체제 프로세스 정보 · 리눅스 = `/proc`). 예전처럼 `ps` 로 읽으면 낱말이 공백으로 이어져 공백 든 경로·JSON·프롬프트를 잘못 막았습니다.
2. 이 폴더와 **그 위 폴더 전부**의 `.mcp.json`. Claude Code 가 위 폴더 것도 싣습니다(팀원 배포 준비 검증 R-x10). `.git` 경계에서도 멈추지 않습니다(Claude Code 가 어디서 멈추는지 확인하지 못해 넓게 봄).
3. `~/.claude.json`: 사용자 범위와, 이 폴더·위 폴더에 등록된 범위.
4. 관리자 설정 `managed-mcp.json`.

**못 읽으면 막는 쪽으로 갑니다.** 설정 파일이 있는데 깨져 있거나, `--mcp-config` 파일을 못 찾거나(claude 는 그런 파일로는 시작하지 않습니다 · 실측),
**이 훅을 띄운 claude 프로세스·명령줄을 못 찾으면**(윈도우 · 낯선 실행기 등) 자동 허용을 하지 않고 그 까닭을 알립니다. 그때는 이슈 도구를 쓸 때마다 평소처럼 승인 창이 뜹니다.
claude 는 위로 세 단계까지만 찾습니다(실제로는 「claude, 셸, 훅」 두 단계 · 더 위의 claude 는 이 훅을 띄운 claude 가 아님).
이 확인은 파일과 프로세스 정보를 **읽기만** 하고 아무것도 남기지 않습니다(서버 이름만 견줌). 실측 시간은 아래 「시험 돌리기」 절.

**PM 폴더·다른 곳에 연결한 폴더에서는 승인 창 없이 허용하지 않습니다.** 만들기·바꾸기는 거절하고 보기는 평소 승인 창으로 갑니다(위 절).

끄려면 환경 변수 `ISSUE_TRACKER_AUTOALLOW` 를 `0` · `false` · `off` · `no` 중 하나로(앞뒤 공백·대소문자 무시) 둡니다. 그러면 도구마다 처음 쓸 때 승인 창이 뜹니다(실측: 두 마디에 3번).

## 무엇을 남기나

- 자리: Claude Code 가 주는 `${CLAUDE_PLUGIN_DATA}/` 폴더(이 컴퓨터 안). 장터 설치면 `~/.claude/plugins/data/issue-tracker-<장터 이름>/`, `--plugin-dir` 이면 `issue-tracker-inline/` 입니다. 폴더 권한 700 · 파일 권한 600. 파일은 셋입니다.
  - `issues.json`: 이슈 기록
  - `connections.json`: 폴더별 연결 기억(아래)
  - `follow.json`: 사람이 마지막으로 말을 건 폴더(맥 이슈 창이 따라가는 신호 · 아래)
  - `remote/github-<번호>.json`: GitHub 이슈를 연결한 폴더만. 받아 둔 사본(그 저장소 이슈의 번호 · 제목 · 상태 · 날짜 · 부모 · 막힘 · 받은 시각 · 본문은 안 넣음). 옆에 시도한 시각과 안 됐을 때의 까닭 낱말 · gh 종료 코드(`.try` · gh 가 낸 글은 안 남김)와 받는 중 표시(`.refresh.lock`)
- **훅·도구 서버·터미널 명령·창 입구는 같은 자리를 씁니다.** 도구 서버 설정(`.mcp.json`)에는 이 값을 다시 적지 않습니다. 장터 설치에서 Claude Code 가 그 칸의 `${CLAUDE_PLUGIN_DATA}` 를 풀지 않고 글자 그대로 넘겨, 처음 올린 판은 도구 서버가 다른 폴더(`issue-tracker-inline`)에 쓰는 바람에 잊힘 알림이 뜨지 않았습니다(2026-11-30 실측 · v2.1.332).
  터미널 명령과 창 입구는 이 값을 받지 못합니다. GitHub 장터 설치본이면 설치 자리(`…/plugins/cache/<장터>/<플러그인>/<판>/`)에서 같은 이름을 계산하고(실제 설치로 확인 · `chk_live_install`), 그 밖에는 가장 최근에 바뀐 기록을 찾습니다.
- **기록이 두 곳으로 갈린 경우**(처음 올린 판을 썼거나 설치 방식을 바꿈): 세션을 열 때 지금 기록에 이슈가 하나도 없고 다른 `issue-tracker*` 기록 한 곳에 이슈가 있으면, 그 이슈를 옮겨 오고 첫 화면에 알립니다(원래 파일은 그대로 둠 · 한 번만).
  여러 곳이면 고르지 않고 첫 화면에 **한 번만** 알립니다. 안내에 적힌 명령을 글자 그대로 치면 됩니다(예: `python3 "<이 폴더>/bin/issue-tracker" adopt issue-tracker-inline`). 이름만 주면 지금 기록과 같은 자리 아래에서 찾습니다.
  다시 보려면 `adopt` 를 이름 없이 칩니다(고를 곳 목록). 목록이 바뀌면(다른 기록 자리가 늘면) 다시 한 번 알립니다.
- 이슈마다: 번호(일련번호 · 자리 번호 A-1) · 시각(만든 · 마지막 손댄 · 끝낸 · 떼어 낸) · 제목(200자까지) · 상태(보류면 무엇을 기다리는지) · 부모 · **작업 폴더 이름(경로 아님)**
- `issues.json` 의 그 밖: 처음 안내를 띄운 시각 · 기록을 옮겨 왔으면 어느 자리에서 언제 옮겼는지(자리 이름·시각) · 첫 화면에 알린 다른 기록 자리 이름들. **세션 번호는 남기지 않습니다**(4단계까지 있던 「세션별 다룬 이슈」 기록은 5단계에서 없앴고, 옛 파일에 있으면 다음에 쓸 때 지워집니다)
- **`connections.json` 에는 경로가 들어갑니다.** 폴더 열쇠(실제 경로의 sha256 앞 16자) · 폴더 이름 · 연결 대상 · 그 대상을 다시 읽을 자리(md 폴더 경로 · 할 일 파일 경로 · 장부 경로 · GitHub 저장소 이름 등) · 언제 어떻게 정했는지 · 카드를 띄운 세션 번호와 후보(답을 기다리는 동안만).
  연결 대상을 다시 읽으려면 그 자리가 있어야 해서 경로를 남깁니다. 이 컴퓨터 안 · 권한 600 입니다.
  git 이 느려 다음 세션에 다시 찾는 폴더는 「다시 찾는 중(how=retry)」과 다시 찾은 횟수가 들어갑니다. 카드 후보 글은 비밀값처럼 보이는 것을 가린 뒤에 들어갑니다.
- **`follow.json` 에는 경로를 남기지 않습니다.** 폴더 열쇠 · 폴더 이름 · 시각(최근 8곳)뿐입니다. 사람이 친 말일 때만 남깁니다(담당 세션 · 헤드리스 · 완료 알림 · 예약 깨우기 같은 기계 글은 거름). PM 폴더에서도 남깁니다(이슈를 만드는 일이 아니라 창이 어디를 볼지 알리는 신호라서).
- 남기지 않는 것: 프롬프트 원문 · 도구 출력 · 대화 본문
- **「마지막 손댄 날」은 이슈를 실제로 다룰 때만 옮깁니다.** 만들기 · 상태·제목 바꾸기 · 같은 일을 다시 꺼내기(Claude 가 이슈 도구로 그 이슈를 짚을 때) · 처음 켤 때 제안에 「예」로 답해 만들 때.
  **서브·엑스트라를 만들거나 바꾸면 그 위의 열린 메인도 다룬 것으로 셉니다.** 날마다 서브를 만들고 끝내며 일하는 메인이 8일째 잊혀져가는으로 뜨던 것을 고쳤습니다(팀원 배포 준비 검증).
  **목록 보기는 다룬 것으로 세지 않습니다**(보기만 해도 안 잊히면 미룬 일이 다시 묻힙니다). 끝난 서브의 제목만 고친 것도 위 메인에는 안 셉니다.
  대화를 이어 가는 것만으로는 옮기지 않고, **끝난 이슈는 어떤 길로도 옮기지 않습니다**.
  (4단계는 같은 세션에서 말을 하면 하루 한 번 옮겼는데, 5단계 검증에서 그 때문에 미뤄 둔 서브가 30일이 지나도 알림에 안 뜨는 것이 드러났습니다)
- **Claude 에게 넣는 것**: 지금 폴더의 열린 이슈 제목 목록(세션 시작 때) · 처음 켤 때의 카드. 대화와 같은 길로 모델에게 갑니다.
  md 폴더 · 할 일 파일 · GitHub 에 연결한 폴더에서는 그 대신 「이 폴더의 이슈가 어디 있고 어떻게 적는지」와 그곳의 진행 중인 이슈 제목입니다.
  **다른 폴더의 이슈 제목은 Claude 에게 자동으로 넣지 않습니다.** 첫 화면 알림(사용자 화면에만 보이는 줄)에만 나옵니다.
  사용자가 `/issue-tracker:issues all` 로 모든 폴더를 청할 때만 그 목록이 대화에 들어갑니다.
- **네트워크**: 이 플러그인은 통신 모듈을 쓰지 않습니다(시험이 지킴). 예외 하나: **GitHub 이슈를 연결한 폴더**가 있으면 그 저장소 이슈를 `gh` 명령으로 읽습니다(읽기만 · `gh` 의 로그인을 씀).
  읽는 때는 둘입니다. 세션을 연 뒤 뒤에서(사본이 5분보다 오래됐을 때 · 시간 상한 있음)와 맥 이슈 창(5분에 한 번). 터미널 명령과 보기는 받아 둔 사본만 씁니다.
  첫 연결 찾기는 네트워크를 쓰지 않고, GitHub 을 고른 폴더가 없으면 `gh` 를 부르지 않습니다.
- 지우기: 위 파일을 지우면 처음부터 다시 쌓입니다(`connections.json` 을 지우면 폴더마다 처음 켤 때처럼 다시 묻습니다).
- **파일이 깨지면** `issues.json.broken-<시각>` 으로 옆에 옮겨 두고 빈 목록으로 다시 시작합니다. 조용히 넘어가지 않습니다.
  첫 화면에 원본을 옮긴 자리를 알리고, 그 파일이 남아 있는 동안 세션마다 알립니다(확인한 뒤 지우면 멈춤). 도구·터미널 명령도 같은 내용을 알립니다.
- **이슈 하나의 칸이 빠지거나 모양이 틀리면** 그 이슈만 건너뜁니다. 나머지는 평소대로 돌고, 건너뛴 이슈는 파일에서 지우지 않습니다(첫 화면에 건너뛴 수와 파일 자리).
- 첫 화면에 여러 줄이 뜰 때 **첫 줄은 언제나 잊혀진·잊혀져가는 이슈 알림**입니다(있을 때). 그다음 처음 안내 · 연결 카드 · 깨진 파일 · 건너뛴 이슈 · 옮겨 온 기록 · 자동 허용 이야기 순서입니다.

### 약속과 그것을 지키는 시험

| 약속 | 시험(checks/) |
|---|---|
| 제목 200자에서 자름 | chk_core `test_title_is_cleaned_and_cut_to_200` |
| 파일 600 · 폴더 700 | chk_core `test_file_600_dir_700` · chk_entry `test_session_start_on_empty_store_creates_private_file_and_welcomes_once` |
| `.lock` 도 600 | chk_core `test_lock_file_600` |
| 훅은 어떤 경우에도 종료 0(스크립트·lib 가 없거나 쓰다가 예외가 나도 작업을 막지 않음) | chk_entry `test_every_hook_command_is_guarded` · `test_garbage_input_exit_0` · `test_unwritable_data_dir_exit_0` · `test_data_path_that_cannot_be_a_folder_exit_0` · `test_hook_without_its_library_still_exit_0` |
| 이슈 기록에는 폴더 이름만(경로 아님) · 프롬프트 안 남김(매 턴 알림을 켜도) | chk_core `test_folder_name_only_never_a_path` · chk_entry `test_hooks_store_no_prompt_text` |
| 다른 폴더 제목은 모델에 자동으로 안 넣음(훅 · 도구 서버) | chk_core `test_model_context_has_only_this_folder` · chk_entry `test_model_context_never_carries_other_folder_titles` |
| 담당(서브에이전트) 세션에서는 조용히 | chk_entry `test_agent_session_start_is_quiet` |
| 자기 도구 셋만 자동 허용(`issue_` 로 시작하는 다른 이름 안 됨) · 끄는 값 넷 | chk_entry `test_pre_tool_use_allows_only_own_tools` |
| 같은 이름의 다른 서버가 있으면 자동 허용 안 함(위 폴더 `.mcp.json` · 같은 이름 플러그인 · 깨진 설정 · `--mcp-config` 뒤 파일 여러 개 포함) | chk_core `SameNameServers`(`test_every_file_after_one_mcp_config_is_read` 포함) · chk_entry `test_same_name_server_turns_off_autoallow` · `test_same_name_server_given_at_launch` · `test_parent_folder_mcp_json_turns_off_autoallow` · `test_another_plugin_named_issue_tracker_turns_off_autoallow` |
| 띄운 claude 명령줄을 낱말 그대로 읽음 · 판번호 이름·node 옵션 꼴도 찾음 · 못 찾으면 자동 허용 끔 | chk_core `ProcessWords` · chk_entry `test_launch_words_with_spaces_are_read_exactly` · `test_other_claude_launch_shapes_are_found` · `test_no_claude_above_means_no_autoallow` |
| 대화만으로는 손댄 날을 안 옮김 · 끝난 이슈는 안 옮김 | chk_entry `test_talking_in_the_same_session_never_hides_a_held_sub` · chk_core `test_finished_issue_activity_never_moves` |
| 서브를 다루면 위 열린 메인도 다룬 것 · 목록 보기는 아님 | chk_core `test_handling_a_sub_counts_for_the_open_mains_above` · `test_listing_is_not_handling` · chk_entry `test_sub_work_keeps_the_main_alive_but_listing_does_not` |
| pmcc-core 의 PM 폴더에서는 조용히(알아보는 규칙은 pmcc-core 와 같음) | chk_core `PmFolder` · chk_entry `test_quiet_in_a_pmcc_pm_folder` |
| PM 폴더에서는 만들기·바꾸기 거절(훅 deny · 도구 서버 · 터미널 명령 · 자동 허용을 꺼도 · 폴더 자리 둘 중 하나라도) · 보기는 됨(승인 창) | chk_core `test_pm_folder_refusal_looks_at_every_place_given` · chk_entry `test_pm_folder_tool_calls_are_never_allowed_and_writes_are_denied` · `test_pm_folder_tool_server_refuses_to_write_but_shows` · `test_terminal_does_not_write_in_a_pm_folder` · `test_commands_open_no_shell_and_are_user_only` |
| 훅·도구 서버·터미널 명령이 같은 기록 폴더(GitHub 장터 설치 꼴 · `--plugin-dir` 꼴) · 도구 서버 설정이 Claude Code 값을 덮지 않음 · 값이 없거나 풀리지 않으면 설치 자리에서 계산 | chk_core `DataFolder` · chk_entry `InstalledLayout`(`test_marketplace_install_hook_server_and_terminal_share_one_folder` · `test_plugin_dir_layout_also_shares_one_folder`) · `test_mcp_config_does_not_overwrite_the_plugin_data_claude_code_gives` |
| 실제 Claude Code 설치에서 같은 기록 폴더 · 캐시 자리 설치본의 이름 계산이 Claude Code 가 주는 이름과 같음 | `chk_live_install`(폴더 장터 · git 원격 장터 · 기본 건너뜀) |
| 갈려 쓰인 기록을 잃지 않고 한 번 옮겨 옴(원본 그대로) · 지금 기록에 이슈가 있으면 옮기지도 알리지도 않음 | chk_core `test_other_records_and_moving_them_in` · chk_entry `test_records_split_by_the_old_bug_are_moved_once` · `test_this_record_has_issues_so_nothing_is_moved_told_or_rewritten` |
| 여러 곳이면 고르지 않음 · 안내 명령을 글자 그대로 치면 됨 · 이름으로 받음 · 한 번만 알림 · 이름 없이 치면 목록 | chk_entry `test_two_other_records_are_not_guessed` · `test_two_other_records_notice_can_be_typed_as_written` · `test_adopt_by_name_and_listing_again` · `test_two_other_records_notice_is_told_once` |
| 첫 화면 첫 줄은 언제나 잊힘 알림 | chk_entry `test_forgotten_notice_is_always_the_first_line` · chk_onboard `test_forgotten_notice_comes_before_the_card` |
| 깨진 파일을 알림 · 칸 빠진 이슈만 건너뜀 | chk_core `test_broken_file_reports_where_the_original_went` · `test_one_malformed_issue_is_skipped_and_kept` · chk_entry `test_broken_store_is_told_with_where_the_original_went` · `test_one_malformed_issue_does_not_stop_hooks_tools_or_view` |
| 명령은 셸을 안 열고 사용자만 부름 | chk_entry `test_commands_open_no_shell_and_are_user_only` |
| 처음 켤 때: 찾기는 프로젝트를 안 건드림 · 빈 폴더·PM 폴더는 안 물음 · 헤드리스는 안 물음 · 카드는 한 번 · 짧은 답은 훅이 받음 · 이미 적어 온 폴더는 안 물음 | chk_onboard `Discover` · `Flow` · `HookFlow` |
| 카드 답은 짧은 답(12자 이하)과 「고쳐서 …」 꼴만 · 평소 작업 요청은 답이 아니고 카드를 안 닫음 · 헤드리스는 떠 있는 카드를 안 건드림 | chk_onboard `CardAnswerScope` · `HookEdges` |
| 같은 할 일 파일은 한 번(실제 이름) · command-center 만 있는 폴더에서 안 죽음 · git 이 느리면 다음 세션에 다시(두 번까지 · 한 번 느리면 나머지 git 안 부름 · 이미 적어 온 폴더는 그대로) · 카드·연결 기억·이슈 제목에 비밀값처럼 보이는 글은 가림(보통 글은 그대로) | chk_onboard `FindingEdges` · `HookEdges` |
| 「예」로 만든 이슈는 이 컴퓨터 기록에만(issues_core 로 만듦 · 저장소 파일 그대로) | chk_onboard `test_commits_only_yes_writes_only_this_computer_record` · `test_propose_yes_without_a_creator_makes_nothing` |
| 연결 대상 6종 · 노션 없음 · 네트워크는 GitHub 연결의 `gh` 로만 | chk_connect `test_six_targets_and_no_notion` · `test_network_only_through_gh_in_the_github_connector` · chk_onboard `test_notion_is_not_offered_even_when_set_up` |
| 다른 곳에 연결한 폴더에서는 만들기·바꾸기 거절(훅 · 도구 서버 · 터미널 new·set · 아래 폴더에서 불러도) · 보기는 됨 · 거절 글에 그 폴더에서 적는 법 | chk_onboard `ConnectedElsewhere` · chk_connected `ThisFolder` |
| 연결한 곳(6종)의 이슈가 보기에 나옴 · 첫 줄 알림에는 맡은 폴더(PM 이슈 파일·Mindshare)를 뺀 나머지(한 규칙 · 날짜를 옮기면 잊혀진으로) · 맡은 폴더 세션은 조용히 · 헤드리스는 안 읽음 | chk_connected `FirstLine` · `View` |
| GitHub 은 받아 둔 사본으로(몇 시각 기준) · 없으면 아직 못 받음 · 느린 네트워크가 세션을 안 막음 · 실패해도 오류로 안 보이고 옛 사본 유지 · 받기 시간 상한 | chk_connected `GitHubCopy` |
| 받기가 안 된 까닭을 한 마디(첫 줄 · 보기 · 그 폴더 Claude) · 사본보다 뒤의 받기가 안 됐을 때만 · 오류처럼 보이는 낱말 없음 | chk_connected `GitHubWhy` |
| 세션 시작의 첫 줄 묶음은 맡은 폴더(PM 이슈 파일 · Mindshare)를 읽지도 않음 · 보기는 읽음 · 터미널 notice 도 맡은 폴더를 첫 줄에 안 섞음 | chk_connected `QuietFoldersAreNotRead` |
| 따라가기 신호에 경로 없음 · 기계 글 거름 | chk_onboard `test_prompt_hook_leaves_the_follow_signal_even_in_a_pm_folder` · chk_connect `Filters` · `FollowAndPin` |
| 창 입구가 설치본 기록을 읽음(가장 최근 기록으로 가지 않음) · 창이 받는 자료 열쇠가 같음 | chk_connect `test_feed_in_an_installed_copy_reads_the_install_record` · `Contract` |
| 팀원이 읽는 화면 글에 줄표·「나무」·「잊힌」·「살아 있는」 없음 · 카드에 PMCC 은어 없음 | chk_entry `test_team_screen_texts_follow_the_tone_rules` · chk_onboard `Texts` |
| 시험이 만든 임시 폴더는 시험이 지움 | chk_entry `test_temp_folders_only_through_support` |

변이 시험: 방어를 한 곳씩 망가뜨린 사본에서 위 시험이 잡는지 봤습니다. 변이 대본은 이 저장소에 넣지 않았습니다.

## 창에 넣기

**맥 이슈 창 입구(`lib/connect/feed.py`)**: 창이 10초마다 부릅니다. 무엇을 보일지는 ① 창에서 고정한 폴더 ② 사람이 마지막으로 말을 건 폴더(`follow.json`) ③ 창이 준 `--root` 순서로 고르고,
그 폴더의 연결 기억대로 대상을 읽어 같은 규칙으로 판정한 자료를 냅니다.

```
python3 -I -B <이 폴더>/lib/connect/feed.py [--data <기록 자리>] [--state <창 상태 폴더>] [--root <폴더>] [--today YYYY-MM-DD]
```

**4판 창 내보내기**(이 추적기 기록만):

```
python3 <이 폴더>/bin/issue-tracker export --json issues.json --js trees.js --key plugin
```

`trees.js` 는 `window.ISSUE_TREES` 를 지우지 않고 덧붙입니다. 창 쪽에서 `ISSUE_TREES.plugin` 을 읽으면 됩니다.
자료 모양은 3판 `tree_build.py` 와 같은 열쇠이고, 끝난 메인 이슈에도 그 아래 이슈들을 실어 둡니다.

## 설정(환경 변수 · 보통은 안 건드림)

| 이름 | 기본 | 뜻 |
|---|---|---|
| `ISSUE_TRACKER_GUIDE` | `mcp` | 「파생 제안」 지시를 넣는 자리: `mcp`(도구 서버 안내) · `start`(세션 시작) · `turn`(매 턴). 쉼표로 여럿 |
| `ISSUE_TRACKER_STATUS` | `tell` | 끝났다는 말에: `tell` 바로 바꾸고 알림 · `ask` 묻고 바꿈 |
| `ISSUE_TRACKER_AUTOALLOW` | `1` | `0`·`false`·`off`·`no`(앞뒤 공백·대소문자 무시)면 자기 도구도 승인 창을 띄움 |
| `ISSUE_TRACKER_DATA` | 없음 | 기록 폴더를 직접 지정(시험용) |
| `ISSUE_TRACKER_NOW` | 없음 | 지금 시각을 바꿈(잊힘 판정을 날짜를 옮겨 시험할 때만) |

## 알려진 한계 (시제품)

- 이슈는 사람이 말해야 생깁니다. Claude 가 파생을 못 알아채면 그 일은 이슈가 안 됩니다(대본 8개에서는 놓친 것 0 · 대본은 파생이 비교적 분명한 문장).
- 「사용자가 꺼낸 일인가」·「지금 일과 연결된 일인가」는 Claude 가 판단합니다. 모델마다 갈립니다(5단계: Sonnet 이 2회 중 1회는 묻는 대신 「말씀하시면 만들겠다」로 답함 · Haiku 는 엑스트라 자리를 틀린 적 있음).
- 「아니」라고 한 제안은 그 세션 안에서만 기억합니다(제안 문장을 저장하지 않기 때문). 다른 세션에서는 다시 물을 수 있습니다.
- **대화로만 계속 다루는 이슈는 8일째부터 「잊혀져가는」으로 보일 수 있습니다.** 손댄 날은 Claude 가 이슈 도구로 그 이슈를 짚을 때만 옮깁니다(5단계에서 고른 쪽: 잊혀진 것을 가리는 것보다 낫다).
- **연결한 곳에 이 추적기가 직접 써 주지는 않습니다.** 연결된 폴더에서 「이슈 만들어 줘」라고 하면 거절 글이 적는 법을 알려 주고, Claude 나 사용자가 그곳(md 파일 · 할 일 파일 · GitHub)에 적습니다.
- GitHub 사본은 세션을 연 뒤에 받으므로, 처음 연결한 세션과 오래 쉰 뒤 첫 세션의 알림은 그 전 사본 기준입니다(첫 줄에 기준 시각이 나옵니다).
  받기가 안 된 까닭은 gh 가 낸 글과 종료 코드로 가릅니다(gh 2.93 에서 로그인 없음 · 네트워크 끊김 두 가지만 실제로 받아 봄). gh 판이 바뀌어 글이 달라지면 「까닭 모름(gh 종료 코드 N)」으로 보일 수 있습니다.
- 카드 답 가로채기: 카드를 띄운 그 세션 · 카드가 떠 있는 동안 · 12자 이하의 번호 · 예 · 나중에 류만 훅이 받습니다. 다만 「**고쳐서**」로 시작하는 말은 길어도 답으로 받으므로, 평소 작업 요청을 「고쳐서 …」로 시작하면 카드가 닫힙니다(Claude 가 고친 목록을 만들라는 안내를 받음).
  「수정해서 2번 빼고」처럼 카드에 적힌 꼴과 다른 말은 훅이 받지 않습니다. 그때는 Claude 가 세션 시작 때 받은 카드 안내대로 처리하고, 카드는 다음 세션에 「답 없음」으로 닫힙니다.
- 비밀값 가리기는 글의 꼴로 찾습니다. 꼴에 안 맞는 비밀값(「password=」 없이 적은 짧은 비밀번호 등)은 못 가립니다. 반대로 보통 글이 가려질 때가 있습니다(붙임표 없이 32자 넘게 이어진 대문자·소문자·숫자 섞인 이름 · 「token: 만료 처리」처럼 키 이름에 쌍점이 붙은 바로 뒤 낱말).
- git 이 늘 느린 저장소는 세 번째 세션(두 번째로 다시 찾을 때)에 찾은 만큼으로 정합니다. 그때도 다 못 찾았으면 제안 없이 이 컴퓨터 기록으로 둡니다.
- 할 일 파일 이름을 대소문자 가리지 않고 찾으므로, 대소문자를 가리는 곳(리눅스 등)에서도 `Todo.md` 같은 이름을 찾습니다.
- 폴더를 옮기거나 이름을 바꾸면 연결 기억의 열쇠(실제 경로)가 달라져 처음 켠 폴더처럼 다시 묻습니다.
- 연결한 곳이 많거나 크면 세션 시작이 그만큼 늦어집니다(PMCC 이슈 폴더 하나 읽기 0.03초 실측 · 다른 곳은 재지 않음).
- 연결을 바꾸는 명령이 없습니다. `connections.json` 에서 그 폴더 줄을 지우면 다음 세션에 다시 묻습니다.
- 처음 켤 때 찾는 자리는 정해진 이름뿐입니다(위 「연결 대상」 표). 다른 이름의 이슈 폴더나 할 일 파일은 못 찾습니다.
- 이름이 같은 다른 서버 찾기는 설정 파일과 claude 명령줄을 봅니다. claude.ai 연결(커넥터)·SDK 로 붙인 서버처럼 이 컴퓨터 파일에 없는 서버는 못 찾습니다.
  설정(`settings.json`)의 `enabledPlugins` 로 켠 다른 장터의 같은 이름 플러그인, `--settings` 로 넘긴 설정은 보지 않습니다(같은 이름 플러그인 둘이 함께 실리는지 확인 못 함).
- 윈도우 · 낯선 실행기(셸 두 겹 넘게 감싸 띄움 · 판번호만 있는 실행 파일을 바로 실행)에서는 claude 를 못 찾아 자동 허용이 꺼집니다. 승인 창이 뜰 뿐 기록은 그대로 됩니다.
- 모델이 명령을 Skill 로 부르려 하면 Claude Code 가 막고 「사용자에게 직접 치라고 하라」고 알립니다. 그때 Claude 가 도구로 대신 만들지 않고 사용자에게 명령을 치라고 할 수 있습니다(5단계 실측 1회 · 사용자가 Skill 로 부르라고 시킨 경우).
- 떼어 낸 서브는 자리 번호(A-1)를 그대로 지닙니다. 번호는 한 번 붙으면 안 바뀝니다. 대신 「(A 에서 떼어 냄)」을 붙여 보여 줍니다.
- 폴더 이름이 같은 두 프로젝트(예: 둘 다 `app`)는 이 추적기 기록에서 같은 폴더로 봅니다.
- 폴더 장터(내 맥의 폴더를 장터로 등록)는 Claude Code 가 원본 폴더에서 돌립니다. 그래서 터미널 명령은 설치 자리로 기록 자리를 계산하지 못하고 가장 최근 기록을 찾습니다(훅·도구 서버는 Claude Code 값으로 맞음 · 실측).
- 기록을 옮겨 올 때 원본을 남기므로, 두 설치(개발판·장터)를 번갈아 쓰면 두 기록이 따로 늘어납니다.
- 조건이 채워진 보류는 그날부터 7일 동안 「진행」으로 보입니다(3판 규칙과 같음).
- 윈도우에서는 파일 잠금 없이 돕니다(시험 안 함).
- 긴 대화·대화 요약(compact) 뒤에도 규칙을 계속 지키는지는 시험하지 않았습니다(대본은 2~8마디).

## 시험 돌리기

```
python3 -m unittest discover -s <이 폴더>/checks -p "chk_*.py"
```

이 폴더만 떼어 내도 돕니다(이웃 폴더를 읽지 않음). 파이썬 3.9 · 3.11 둘 다 확인했습니다.
`chk_live_install` 은 실제 Claude Code 로 장터 설치를 해 보는 시험이라 기본으로 건너뜁니다. 켜려면 `ISSUE_TRACKER_LIVE=1` 을 앞에 붙입니다
(claude 로그인 필요 · 설치 방식마다 claude -p 1회, 모두 2회 · 설정 폴더는 임시 폴더 · 자동 업데이트 끔 · 끝나면 임시 설정 폴더를 지움).
시험은 운영체제 임시 폴더(`$TMPDIR`)에 시험용 폴더를 만들고, 끝나면 지웁니다(`checks/support.py`). 남겨서 보려면 `ISSUE_TRACKER_KEEP_TMP=1`.

훅 시간(맥 · 실제와 같은 「claude, 셸, 훅」 사슬 · 20번 가운데값 · 팀원 배포 준비 회차): 세션 시작 0.044초 · 도구 호출 전 0.047초(같은 방법으로 잰 4단계 판은 0.041초 · 0.044초). 첫 연결을 합친 이번 판은 다시 재지 않았습니다.
