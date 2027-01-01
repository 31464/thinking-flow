#!/usr/bin/env python3
"""Lightweight single-shot Stop hook for Thinking Flow v5.
Prevents skipping isolated blind review / real-media verification ONLY when
the user explicitly locked thinking-flow in the current turn.
Does NOT trigger on merely reading SKILL.md, file suffixes, or char counts.
Enforces chronological ordering: invoke_subagent must occur AFTER the last
non-maintenance deliverable write (send_message does not count as blind review).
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

PAUSE_TOOLS = {
    "ask_question",
    "exit_plan_mode",
    "enter_plan_mode",
}

CONTINUE_REASON = (
    "[思维流盲审兜底] 本轮已显式强锁 thinking-flow 并产出实质成品，但最后一次写入/定稿后尚未调用独立盲审或真实介质实测（invoke_subagent）。"
    "请按 GEMINI.md 补完隔离上下文盲审（文本/代码固定 Gemini Helium (XHigh) 按落地链走查，网页/界面起 127.0.0.1 本地 HTTP 服务用 browser 实测），"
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


def _is_maintenance_path(norm_p: str) -> bool:
    return (
        "thinking-flow" in norm_p
        or norm_p.endswith("gemini.md")
        or "/ab-test/" in norm_p
        or norm_p.startswith("ab-test/")
    )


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

    # 4. Inspect current turn transcript (progressive backwards scan, no 256KB cliff)
    transcript_path = str(payload.get("transcriptPath") or "")
    user_step, turn_entries = get_current_turn_entries(transcript_path)
    flow_dir = get_flow_dir(payload)
    state = load_state(flow_dir)

    # 5. Enforce ONLY when explicitly locked this turn (never on read_file(SKILL.md))
    explicit_active = (
        state.get("flow_turn_step") is not None
        and user_step is not None
        and state.get("flow_turn_step") == user_step
    )
    if not explicit_active:
        emit_json({})
        return

    # 6. Chronologically scan tool calls for pauses, subagent reviews, and writes
    seq = 0
    last_review_seq = -1
    last_deliverable_write_seq = -1
    wrote_maintenance = False
    final_text = ""

    for entry in turn_entries:
        for tc in entry.get("tool_calls") or []:
            if not isinstance(tc, dict):
                continue
            seq += 1
            name = tc.get("name")
            if name in PAUSE_TOOLS:
                emit_json({})
                return
            if name == "invoke_subagent":
                last_review_seq = seq
            elif name in ("write_file", "edit_file"):
                args = tc.get("args") or {}
                norm_p = _norm_path(args.get("Path"))
                if _is_maintenance_path(norm_p):
                    wrote_maintenance = True
                else:
                    last_deliverable_write_seq = seq

        if (
            entry.get("source") == "MODEL"
            and entry.get("type") == "PLANNER_RESPONSE"
            and isinstance(entry.get("content"), str)
            and entry["content"].strip()
        ):
            final_text = entry["content"].strip()

    # Do not trap self-maintenance edits to thinking-flow / GEMINI.md / ab-test/
    if wrote_maintenance and last_deliverable_write_seq == -1:
        emit_json({})
        return

    # 7. Deliverable files written: require invoke_subagent AFTER the last deliverable write
    if last_deliverable_write_seq != -1:
        if last_review_seq > last_deliverable_write_seq:
            emit_json({})
            return
        emit_json({"decision": "continue", "reason": CONTINUE_REASON})
        return

    # 8. Text-only deliverable: allow if reviewed, short, or Step 1 selector table
    if last_review_seq != -1:
        emit_json({})
        return
    if len(final_text) < 1200:
        emit_json({})
        return
    if len(final_text) < 2200 and ("?" in final_text[-160:] or "？" in final_text[-160:]):
        emit_json({})
        return

    emit_json({"decision": "continue", "reason": CONTINUE_REASON})


if __name__ == "__main__":
    main()
