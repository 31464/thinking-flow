#!/usr/bin/env python3
"""PostToolUse hook: maintains append-only read-only evidence ledger
and tracks written target files for L1->L2 auto-escalation.
"""

import sys
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    WRITE_TOOLS,
    append_ledger,
    emit_json,
    extract_urls_and_domains,
    flow_file_index,
    get_flow_dir,
    load_state,
    read_stdin_json,
    save_state,
)


def main() -> None:
    payload = read_stdin_json()
    tool_call = payload.get("toolCall") or {}
    tool_name = tool_call.get("name") or ""
    args = tool_call.get("args") or {}
    error = payload.get("error") or ""
    ok = not bool(error)

    flow_dir = get_flow_dir(payload)

    entry: Dict[str, Any] = {
        "tool": tool_name,
        "ok": ok,
    }
    if error:
        entry["error"] = str(error)[:200]

    if tool_name == "view_file":
        entry["path"] = args.get("AbsolutePath") or ""
        append_ledger(flow_dir, entry)
    elif tool_name == "google:browse":
        urls: List[str] = args.get("urls") or []
        all_domains = set()
        for u in urls:
            _, ds = extract_urls_and_domains(str(u))
            all_domains.update(ds)
        entry["urls"] = urls
        entry["domains"] = sorted(all_domains)
        append_ledger(flow_dir, entry)
    elif tool_name == "google_search":
        entry["queries"] = args.get("queries") or []
        append_ledger(flow_dir, entry)
    elif tool_name == "run_command":
        entry["cmd"] = (args.get("CommandLine") or "")[:300]
        append_ledger(flow_dir, entry)
    elif tool_name in WRITE_TOOLS and ok:
        target = args.get("TargetFile") or ""
        if target and flow_file_index(target, flow_dir) is None:
            st = load_state(flow_dir)
            files = list(st.get("files_written") or [])
            if target not in files:
                files.append(target)
                st["files_written"] = files
                save_state(flow_dir, st)

    emit_json({})


if __name__ == "__main__":
    main()
