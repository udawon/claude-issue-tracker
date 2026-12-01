---
description: 이슈 추적기. 새 판이 나왔는지 지금 확인하고, 있으면 받을지 묻습니다
disable-model-invocation: true
---
mcp__plugin_issue-tracker_tracker__plugin_update 도구를 choice 없이 한 번 부르세요(확인만 하고 아무것도 바꾸지 않습니다).

도구가 새 판이 있다고 돌려주면, 그 글 속의 물음(「지금 업데이트할까요? 예 / 아니오 / 나중에」)을 고치지 말고 사용자에게 그대로 물으세요.
사용자가 답하면 같은 도구를 한 번 더 부릅니다: 「예」 → choice="yes" · 「아니오」 → choice="no" · 「나중에」 → choice="later". 사용자 대신 고르지 않습니다.
새 판이 없거나 확인하지 못했다는 글이면 그 글을 그대로 보여 주고 멈춥니다. 이 명령에서는 다른 도구를 쓰지 않습니다.
