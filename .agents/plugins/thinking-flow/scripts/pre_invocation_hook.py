#!/usr/bin/env python3
"""Zero-blocking PreInvocation hook for Thinking Flow v5.
Runs only on invocationNum == 0:
1. Lightweight anti-AI-slop check on previous turn (zero rerun, {} when clean).
2. Explicit opt-in lock when the user asks to run thinking-flow or /thinking-flow
   (reuses GEMINI.md directly without forcing an extra SKILL.md read).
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
    "[思维流已强锁] 本轮已显式锁定按 GEMINI.md 的四步思维流执行（无需额外读取 SKILL.md）。"
    "由你独立完成全套思考、查证与反方拆台（条件不全按约束分档推演，不反问甩锅）；"
    "交付前必须在最后一次写入/定稿后完成隔离上下文独立盲审或真实浏览器实测，再紧凑交付。"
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
