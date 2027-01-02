#!/usr/bin/env python3
"""Minimal stdlib helpers for Thinking Flow v6.2.0 PreInvocation and Stop hooks."""

import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

VERSION = "6.2.0"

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
    "别走盲审",
)

DEFAULT_STATE = {
    "last_tone_step": None,
    "flow_turn_step": None,
    "updated_at": 0,
}


def ensure_utf8_stdio() -> None:
    for stream in (sys.stdin, sys.stdout):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass


def read_stdin_json() -> Dict[str, Any]:
    ensure_utf8_stdio()
    try:
        raw = sys.stdin.read()
        if not raw or not raw.strip():
            return {}
        return json.loads(raw)
    except Exception:
        return {}


def emit_json(obj: Dict[str, Any]) -> None:
    ensure_utf8_stdio()
    sys.stdout.write(json.dumps(obj, ensure_ascii=False))
    sys.stdout.flush()


def get_flow_dir(payload: Dict[str, Any]) -> Path:
    art_dir = (payload.get("artifactDirectoryPath") or "").strip()
    if art_dir:
        base = Path(art_dir) / "scratch" / "thinking_flow"
    else:
        cid = (payload.get("conversationId") or "default").strip()
        digest = hashlib.sha256(cid.encode("utf-8")).hexdigest()[:16]
        base = Path(tempfile.gettempdir()) / "thinking_flow" / digest
    base.mkdir(parents=True, exist_ok=True)
    return base


def state_path(flow_dir: Path) -> Path:
    return flow_dir / "state.json"


def load_state(flow_dir: Path) -> Dict[str, Any]:
    p = state_path(flow_dir)
    if not p.exists():
        return dict(DEFAULT_STATE)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return dict(DEFAULT_STATE)
        merged = dict(DEFAULT_STATE)
        merged.update(data)
        return merged
    except Exception:
        return dict(DEFAULT_STATE)


def save_state(flow_dir: Path, st: Dict[str, Any]) -> None:
    st["updated_at"] = round(time.time(), 3)
    state_path(flow_dir).write_text(
        json.dumps(st, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _parse_json_entries(chunk: bytes, drop_partial_first: bool) -> List[Dict[str, Any]]:
    if drop_partial_first:
        nl = chunk.find(b"\n")
        if nl != -1:
            chunk = chunk[nl + 1 :]
        else:
            return []
    text = chunk.decode("utf-8", errors="ignore")
    entries: List[Dict[str, Any]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        if isinstance(obj, dict):
            entries.append(obj)
    return entries


def read_transcript_tail_entries(
    transcript_path: str, tail_bytes: int = 262144
) -> List[Dict[str, Any]]:
    if not transcript_path:
        return []
    p = Path(transcript_path)
    if not p.is_file():
        return []
    try:
        size = p.stat().st_size
        if size <= 0:
            return []
        drop_partial = size > tail_bytes
        with p.open("rb") as f:
            if drop_partial:
                f.seek(size - tail_bytes)
            chunk = f.read()
        return _parse_json_entries(chunk, drop_partial_first=drop_partial)
    except Exception:
        return []


def _extract_step_index(entry: Dict[str, Any]) -> Optional[int]:
    step_val = entry.get("step_index")
    try:
        return int(step_val) if step_val is not None else None
    except Exception:
        return None


def get_current_turn_info(
    transcript_path: str,
    max_scan_bytes: int = 16 * 1024 * 1024,
) -> Tuple[Optional[int], Optional[str], List[Dict[str, Any]]]:
    """Return (user_step_index, user_input_content, entries_after_user_input)."""
    if not transcript_path:
        return None, None, []
    p = Path(transcript_path)
    if not p.is_file():
        return None, None, []
    try:
        size = p.stat().st_size
        if size <= 0:
            return None, None, []

        limit = min(size, max_scan_bytes)
        window = min(262144, limit)
        entries: List[Dict[str, Any]] = []

        with p.open("rb") as f:
            while True:
                read_start = max(0, size - window)
                f.seek(read_start)
                chunk = f.read(size - read_start)
                entries = _parse_json_entries(chunk, drop_partial_first=(read_start > 0))

                for idx in range(len(entries) - 1, -1, -1):
                    obj = entries[idx]
                    if obj.get("type") == "USER_INPUT" and obj.get("source") == "USER_EXPLICIT":
                        content = obj.get("content") if isinstance(obj.get("content"), str) else None
                        return _extract_step_index(obj), content, entries[idx + 1 :]

                if read_start == 0 or window >= limit:
                    break
                window = min(window * 2, limit)

        for idx in range(len(entries) - 1, -1, -1):
            obj = entries[idx]
            if obj.get("type") == "USER_INPUT":
                content = obj.get("content") if isinstance(obj.get("content"), str) else None
                return _extract_step_index(obj), content, entries[idx + 1 :]

        return None, None, entries
    except Exception:
        return None, None, []


def get_current_turn_entries(
    transcript_path: str,
    max_scan_bytes: int = 16 * 1024 * 1024,
) -> Tuple[Optional[int], List[Dict[str, Any]]]:
    step, _, entries = get_current_turn_info(transcript_path, max_scan_bytes=max_scan_bytes)
    return step, entries


def read_last_assistant_turn(
    transcript_path: str,
    max_scan_bytes: int = 2 * 1024 * 1024,
) -> Tuple[Optional[int], str, str]:
    """Return (assistant_step_index, assistant_content, preceding_user_input).

    Uses progressive doubling backwards scan so long replies or large tool outputs
    beyond 32KB are still found without reading the entire transcript.
    """
    if not transcript_path:
        return None, "", ""
    p = Path(transcript_path)
    if not p.is_file():
        return None, "", ""
    try:
        size = p.stat().st_size
        if size <= 0:
            return None, "", ""

        limit = min(size, max_scan_bytes)
        window = min(32768, limit)

        with p.open("rb") as f:
            while True:
                read_start = max(0, size - window)
                f.seek(read_start)
                chunk = f.read(size - read_start)
                entries = _parse_json_entries(chunk, drop_partial_first=(read_start > 0))

                reply_idx: Optional[int] = None
                for idx in range(len(entries) - 1, -1, -1):
                    obj = entries[idx]
                    if (
                        obj.get("source") == "MODEL"
                        and obj.get("type") == "PLANNER_RESPONSE"
                        and isinstance(obj.get("content"), str)
                        and obj["content"].strip()
                    ):
                        reply_idx = idx
                        break

                if reply_idx is not None:
                    prev_user = ""
                    for j in range(reply_idx - 1, -1, -1):
                        u = entries[j]
                        if u.get("type") == "USER_INPUT" and isinstance(u.get("content"), str):
                            prev_user = u["content"]
                            break
                    if prev_user or read_start == 0 or window >= limit:
                        reply_obj = entries[reply_idx]
                        return _extract_step_index(reply_obj), reply_obj["content"], prev_user

                if read_start == 0 or window >= limit:
                    break
                window = min(window * 2, limit)
    except Exception:
        return None, "", ""
    return None, "", ""
