#!/usr/bin/env python3
"""Zero-blocking PreInvocation hook for Thinking Flow v6.2.0.
Runs only on invocationNum == 0:
1. Lightweight anti-AI-slop check on previous turn (zero rerun, {} when clean).
2. Explicit opt-in lock when the user asks to run thinking-flow or /thinking-flow,
   pointing directly to the v6.2.0 three-track SKILL.md kernel.
Never intercepts tools or edits.
"""

import re
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    ESCAPE_PATTERNS,
    VERSION,
    emit_json,
    ensure_utf8_stdio,
    get_current_turn_info,
    get_flow_dir,
    load_state,
    read_stdin_json,
    save_state,
)
from tone_guard import check_prev_turn_tone

SLASH_ACTIVATE_RE = re.compile(
    r"(?:^|[\s，,。！!；;：:])/thinking-flow(?=$|[\s，,。！!；;：:？?])",
    re.IGNORECASE,
)

PHRASE_ACTIVATE_RE = re.compile(
    r"(?:^|[\s，,。！!；;：:])"
    r"(?:请|帮我|给我|咱们|这里|这次|这个(?:需求|问题|任务)?|麻烦)?\s*"
    r"(?:走|用|按|开启|启动|跑|来)\s*"
    r"(?:一?遍|个|下)?\s*"
    r"(?:思维流|thinking-flow)(?![A-Za-z0-9_./\\-])",
    re.IGNORECASE,
)

META_QUESTION_RE = re.compile(
    r"(?:思维流|thinking-flow)\s*(?:的|这玩意|这套)?\s*"
    r"(?:有什么用|有什么好处|怎么用|是什么|原理|好不好|优缺点|区别|怎么工作|干嘛的|怎么改|有点重|太重)"
    r"|(?:了解|问一下|说说|解释|介绍).{0,12}(?:思维流|thinking-flow)",
    re.IGNORECASE,
)

WAKEUP_NOTICE = (
    f"[思维流已强锁] 本轮已显式锁定按 Thinking Flow v{VERSION} 执行：请先查看 thinking-flow 技能的 SKILL.md，"
    "按对应轨道完成验证与隔离评审（decision 写 decision.json + body.md 跑通 tf_gate.py check-decision 后并行 Risk+Value 双盲审，"
    "code 直接改代码实跑测试后走 Code Critic，web 起临时 127.0.0.1 服务用 browser 实测截图后走 Screenshot Critic；"
    "评审模型默认固定 Gemini Helium (XHigh)），严禁把思考反问甩回给用户，通过后直接交付已审原稿。"
)


def is_explicit_activation(user_input: str) -> bool:
    if not user_input or not user_input.strip():
        return False
    if SLASH_ACTIVATE_RE.search(user_input):
        return True
    if META_QUESTION_RE.search(user_input):
        return False
    return bool(PHRASE_ACTIVATE_RE.search(user_input))


def _user_input_matches(transcript_content: Optional[str], last_user_input: str) -> bool:
    a = (transcript_content or "").strip()
    b = (last_user_input or "").strip()
    if not a or not b:
        return False
    return a[:120] == b[:120]


def main() -> None:
    ensure_utf8_stdio()
    payload = read_stdin_json()
    if int(payload.get("invocationNum", 0)) != 0:
        emit_json({})
        return

    flow_dir = get_flow_dir(payload)
    state = load_state(flow_dir)
    notices = []

    tone_notice = check_prev_turn_tone(payload, state)
    if tone_notice:
        notices.append(tone_notice)

    user_input = str(payload.get("lastUserInput") or "")
    transcript_path = str(payload.get("transcriptPath") or "")

    if any(pat in user_input for pat in ESCAPE_PATTERNS):
        state["flow_turn_step"] = None
    elif is_explicit_activation(user_input):
        user_step, user_content, _ = get_current_turn_info(transcript_path)
        locked_step: Optional[int] = None
        if user_step is not None and _user_input_matches(user_content, user_input):
            locked_step = user_step
        else:
            init_steps = payload.get("initialNumSteps")
            if init_steps is not None:
                try:
                    n = int(init_steps)
                    locked_step = max(0, n - 1) if n > 0 else 0
                except Exception:
                    locked_step = user_step
            else:
                locked_step = user_step
        state["flow_turn_step"] = locked_step
        notices.append(WAKEUP_NOTICE)
    else:
        state["flow_turn_step"] = None

    save_state(flow_dir, state)

    if notices:
        emit_json(
            {
                "injectSteps": [
                    {
                        "systemMessage": {
                            "systemMessage": "\n".join(notices),
                        }
                    }
                ],
                "terminationBehavior": "",
            }
        )
    else:
        emit_json({})


if __name__ == "__main__":
    main()
