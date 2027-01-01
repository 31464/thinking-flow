#!/usr/bin/env python3
"""Zero-blocking PreInvocation hook for Thinking Flow v6.0.0.
Runs only on invocationNum == 0:
1. Lightweight anti-AI-slop check on previous turn (zero rerun, {} when clean).
2. Explicit opt-in lock when the user asks to run thinking-flow or /thinking-flow,
   pointing directly to the three-track SKILL.md kernel and tf_gate.py.
Never intercepts tools or edits.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    emit_json,
    ensure_utf8_stdio,
    get_current_turn_entries,
    get_flow_dir,
    load_state,
    read_stdin_json,
    save_state,
)
from tone_guard import check_prev_turn_tone

ESCAPE_PATTERNS = (
    "不用走思维流",
    "不走思维流",
    "别走思维流",
    "跳过思维流",
    "不用思维流",
    "跳过流程",
    "不用走流",
    "跳过盲审",
    "不用盲审",
)

ACTIVATE_RE = re.compile(
    r"(?:^|[\s，,。！!；;：:])(?:(?:走|用|按|开启|启动|跑|来一?遍)\s*(?:思维流|thinking-flow)|/thinking-flow(?=$|[\s，,。！!；;：:]))",
    re.IGNORECASE,
)

WAKEUP_NOTICE = (
    "[思维流已强锁] 本轮已显式锁定按 Thinking Flow v6.0.0 执行：请先读取 thinking-flow 技能的 SKILL.md，"
    "按对应轨道（decision / code / web）完成补查与产物，跑通 tf_gate.py 硬检后再做隔离评审"
    "（decision 并行 Risk+Value Critic，code 跑 Code Critic，web 起临时 127.0.0.1 服务用 browser 实测并审真图），"
    "严禁把思考反问甩回给用户，双 PASS 后直接交付已审原稿。"
)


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
    elif ACTIVATE_RE.search(user_input):
        user_step, _ = get_current_turn_entries(transcript_path)
        if user_step is None:
            init_steps = payload.get("initialNumSteps")
            try:
                user_step = int(init_steps) if init_steps is not None else None
            except Exception:
                user_step = None
        state["flow_turn_step"] = user_step
        notices.append(WAKEUP_NOTICE)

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
