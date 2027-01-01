#!/usr/bin/env python3
"""Lightweight single-shot Stop hook for Thinking Flow v4.
Prevents skipping isolated blind review / real-media verification ONLY when
thinking-flow is active in the current turn and a substantive deliverable was produced.
Daily chats and turns without thinking-flow emit {} immediately.
"""

import json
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
)

ESCAPE_PATTERNS = (
    "跳过盲审",
    "不用盲审",
    "跳过流程",
    "不用走流",
    "不走思维流",
    "别走盲审",
    "跳过思维流",
)

REVIEW_OR_PAUSE_TOOLS = {
    "invoke_subagent",
    "send_message",
    "ask_question",
    "exit_plan_mode",
    "enter_plan_mode",
}

CONTINUE_REASON = (
    "[思维流盲审兜底] 本轮已启用 thinking-flow 并产出实质成品，但尚未调用独立盲审或真实介质实测（invoke_subagent）。"
    "请按 SKILL.md 补完隔离上下文盲审（文本/代码固定 Gemini Helium (XHigh) 按落地链走查，网页/界面起本地 HTTP 服务用 browser 实测），"
    "若有致命硬伤定点返工 1 轮后再交付。"
)


def _norm_path(raw_path: object) -> str:
    s = str(raw_path or "").strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        try:
            s = json.loads(s)
        except Exception:
            s = s.strip('"')
    return s.replace("\\", "/").lower()


def main() -> None:
    ensure_utf8_stdio()
    payload = read_stdin_json()

    # 1. Hard 1-time cap: never loop
    if payload.get("continuationActive"):
        emit_json({})
        return

    # 2. Only guard normal turn completion
    term = str(payload.get("terminationReason") or "")
    if term and term != "NO_TOOL_CALL":
        emit_json({})
        return

    # 3. Respect explicit escape hatches
    user_input = str(payload.get("lastUserInput") or "")
    if any(pat in user_input for pat in ESCAPE_PATTERNS):
        emit_json({})
        return

    # 4. Inspect current turn transcript
    transcript_path = str(payload.get("transcriptPath") or "")
    user_step, turn_entries = get_current_turn_entries(transcript_path)
    flow_dir = get_flow_dir(payload)
    state = load_state(flow_dir)

    # 5. Check whether thinking-flow is active this turn
    explicit_active = (
        state.get("flow_turn_step") is not None
        and user_step is not None
        and state.get("flow_turn_step") == user_step
    )
    skill_loaded = False
    for entry in turn_entries:
        for tc in entry.get("tool_calls") or []:
            if not isinstance(tc, dict):
                continue
            if tc.get("name") == "read_file":
                args_str = json.dumps(tc.get("args") or {}, ensure_ascii=False).lower()
                if "thinking-flow" in args_str and "skill.md" in args_str:
                    skill_loaded = True
                    break
        if skill_loaded:
            break

    if not explicit_active and not skill_loaded:
        emit_json({})
        return

    # 6. Scan tool calls for review/pause signals and deliverable writes
    wrote_deliverable = False
    wrote_plugin_or_rule = False
    final_text = ""

    for entry in turn_entries:
        for tc in entry.get("tool_calls") or []:
            if not isinstance(tc, dict):
                continue
            name = tc.get("name")
            if name in REVIEW_OR_PAUSE_TOOLS:
                emit_json({})
                return
            if name in ("write_file", "edit_file"):
                args = tc.get("args") or {}
                norm_p = _norm_path(args.get("Path"))
                if "thinking-flow" in norm_p or norm_p.endswith("gemini.md"):
                    wrote_plugin_or_rule = True
                else:
                    wrote_deliverable = True

        if (
            entry.get("source") == "MODEL"
            and entry.get("type") == "PLANNER_RESPONSE"
            and isinstance(entry.get("content"), str)
            and entry["content"].strip()
        ):
            final_text = entry["content"].strip()

    # Do not trap self-maintenance edits to thinking-flow / GEMINI.md
    if wrote_plugin_or_rule and not wrote_deliverable:
        emit_json({})
        return

    # 7. Allow short clarifications or v4 Step 1 selector tables waiting for user choice
    if not wrote_deliverable:
        if len(final_text) < 1200:
            emit_json({})
            return
        if len(final_text) < 2200 and ("?" in final_text[-160:] or "？" in final_text[-160:]):
            emit_json({})
            return

    # 8. Bounce once to complete blind review / real-media check
    emit_json({"decision": "continue", "reason": CONTINUE_REASON})


if __name__ == "__main__":
    main()
