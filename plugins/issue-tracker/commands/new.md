---
description: 이슈 추적기 — 새 메인 이슈를 만듭니다 (예 /issue-tracker:new 결제 페이지 오류 수정)
argument-hint: <제목>
disable-model-invocation: true
---
사용자가 이슈 추적기 명령으로 새 메인 이슈를 청했습니다.

mcp__plugin_issue-tracker_tracker__issue_new 도구를 한 번 불러 메인 이슈를 만드세요. parent 는 주지 않습니다.
제목(title)은 아래 「제목:」 뒤의 글을 고치지 말고 그대로 씁니다. 그 글이 비었으면 만들지 말고 제목을 물어보세요.

제목: $ARGUMENTS

도구가 돌려준 한 줄을 그대로 보여 주고, 이 대화에서는 그 이슈를 「지금 다루는 이슈」로 봅니다. 이 명령에서는 다른 도구를 쓰지 않습니다.
도구가 「이 폴더는 PMCC 이슈를 씁니다」라며 거절하면 그 글을 그대로 보여 주고 멈춥니다. 다른 길로 만들지 않습니다(터미널 명령·다른 도구 모두).
