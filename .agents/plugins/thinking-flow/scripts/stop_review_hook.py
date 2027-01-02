#!/usr/bin/env python3
"""Lightweight single-shot Stop hook for Thinking Flow v6.2.0.
Prevents skipping isolated review / real-media verification ONLY when
the user explicitly locked thinking-flow in the current turn.
Does NOT trigger on merely reading SKILL.md, file suffixes, or char counts.
Enforces chronological ordering: a non-browser invoke_subagent must occur
AFTER the last non-maintenance deliverable write (send_message and browser
subagents do not count as review).
"""

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    ESCAPE_PATTERNS,
    VERSION,
    emit_json,
    ensure_utf8_stdio,
    get_current_turn_entries,
    get_flow_dir,
    load_state,
    read_stdin_json,
)

PAUSE_TOOLS = {
    "ask_question",
    "exit_plan_mode",
    "enter_plan_mode",
}

WRITE_TOOLS = {
    "write_file",
    "edit_file",
    "multi_edit_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
}

PATH_ARG_KEYS = (
    "Path",
    "path",
    "TargetFile",
    "target_file",
    "FilePath",
    "file_path",
    "AbsolutePath",
    "absolute_path",
)

CONTINUE_REASON = (
    f"[思维流评审兜底 v{VERSION}] 本轮已显式强锁 thinking-flow 并产出实质成品，但最后一次写入/定稿后尚未调用隔离评审（invoke_subagent）。"
    "请按 thinking-flow 的 SKILL.md 补完对应轨道评审（decision 先跑通 tf_gate.py check-decision 再并行 Risk+Value Critic，"
    "code 直接实跑测试后走 Code Critic，web 起临时 127.0.0.1 服务调 browser 实测截图后再走 Screenshot Critic；"
    "模型默认固定 Gemini Helium (XHigh)），若有致命硬伤定点返工 1 轮后再按 Decide 规则收口。"
)


def _norm_path(raw_path: object) -> str:
    s = str(raw_path or "").strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        try:
            s = json.loads(s)
        except Exception:
            s = s.strip('"')
    return s.replace("\\", "/").lower()


def _extract_write_path(args: Any) -> str:
    if not isinstance(args, dict):
        return ""
    for key in PATH_ARG_KEYS:
        val = args.get(key)
        if val is not None and str(val).strip():
            return _norm_path(val)
    return ""


def _is_self_maintenance_path(norm_p: str) -> bool:
    if not norm_p:
        return False
    return (
        "thinking-flow" in norm_p
        or norm_p == "gemini.md"
        or norm_p.endswith("/gemini.md")
        or "/ab-test/" in norm_p
        or norm_p.startswith("ab-test/")
    )


def _is_ignored_metadata_path(norm_p: str) -> bool:
    """Metadata/bookmark writes that neither count as deliverables nor exempt the whole turn."""
    if not norm_p:
        return False
    if norm_p.endswith(".url.json") or norm_p == "state.json" or norm_p.endswith("/state.json"):
        return True
    if "/brain/" in norm_p and "/scratch/" not in norm_p:
        if norm_p.endswith("/task.md") or norm_p.endswith("/walkthrough.md"):
            return True
    return False


def _is_review_subagent_call(args: Any) -> bool:
    """Return True if invoke_subagent launches at least one non-browser subagent."""
    if not isinstance(args, dict):
        return True
    batch = args.get("Subagents") or args.get("subagents")
    if isinstance(batch, list) and batch:
        for item in batch:
            if not isinstance(item, dict):
                continue
            tname = str(item.get("TypeName") or item.get("type_name") or "").strip().lower()
            if tname != "browser":
                return True
        return False
    tname = str(args.get("TypeName") or args.get("type_name") or "").strip().lower()
    return tname != "browser"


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

    # 6. Chronologically scan tool calls for pauses, non-browser subagent reviews, and writes
    seq = 0
    last_pause_seq = -1
    last_review_seq = -1
    last_deliverable_write_seq = -1
    wrote_self_maintenance = False
    final_text = ""
    text_after_pause = ""

    for entry in turn_entries:
        for tc in entry.get("tool_calls") or []:
            if not isinstance(tc, dict):
                continue
            seq += 1
            name = tc.get("name")
            args = tc.get("args")
            if name in PAUSE_TOOLS:
                last_pause_seq = seq
                text_after_pause = ""
            elif name == "invoke_subagent":
                if _is_review_subagent_call(args):
                    last_review_seq = seq
            elif name in WRITE_TOOLS:
                norm_p = _extract_write_path(args)
                if _is_self_maintenance_path(norm_p):
                    wrote_self_maintenance = True
                elif _is_ignored_metadata_path(norm_p):
                    pass
                else:
                    last_deliverable_write_seq = seq

        if (
            entry.get("source") == "MODEL"
            and entry.get("type") == "PLANNER_RESPONSE"
            and isinstance(entry.get("content"), str)
            and entry["content"].strip()
        ):
            final_text = entry["content"].strip()
            if last_pause_seq > 0:
                text_after_pause = final_text

    # Allow only when a pause tool (e.g., ask_question) is the terminal tool action,
    # no deliverable writes occurred after it, and no substantial (>=600 chars) answer followed it.
    if (
        last_pause_seq > 0
        and last_pause_seq == seq
        and last_pause_seq > last_deliverable_write_seq
        and len(text_after_pause) < 600
    ):
        emit_json({})
        return

    # Do not trap genuine self-maintenance edits to thinking-flow / GEMINI.md / ab-test/
    if wrote_self_maintenance and last_deliverable_write_seq == -1:
        emit_json({})
        return

    # 7. Deliverable files written: require non-browser invoke_subagent AFTER the last deliverable write
    if last_deliverable_write_seq != -1:
        if last_review_seq > last_deliverable_write_seq:
            emit_json({})
            return
        emit_json({"decision": "continue", "reason": CONTINUE_REASON})
        return

    # 8. Text-only deliverable: allow only if reviewed or genuinely short (<600 chars)
    if last_review_seq != -1:
        emit_json({})
        return
    if len(final_text) < 600:
        emit_json({})
        return

    emit_json({"decision": "continue", "reason": CONTINUE_REASON})


if __name__ == "__main__":
    main()
