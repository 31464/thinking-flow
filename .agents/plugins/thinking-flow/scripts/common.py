#!/usr/bin/env python3
"""Minimal stdlib helpers for thinking-flow v4 PreInvocation and Stop hooks."""

import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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
        with p.open("rb") as f:
            if size > tail_bytes:
                f.seek(size - tail_bytes)
            chunk = f.read()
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
    except Exception:
        return []


def get_current_turn_entries(
    transcript_path: str,
) -> Tuple[Optional[int], List[Dict[str, Any]]]:
    entries = read_transcript_tail_entries(transcript_path)
    if not entries:
        return None, []

    last_explicit_idx: Optional[int] = None
    last_any_user_idx: Optional[int] = None
    for idx, obj in enumerate(entries):
        if obj.get("type") == "USER_INPUT":
            last_any_user_idx = idx
            if obj.get("source") == "USER_EXPLICIT":
                last_explicit_idx = idx

    pivot = last_explicit_idx if last_explicit_idx is not None else last_any_user_idx
    if pivot is None:
        return None, entries

    step_val = entries[pivot].get("step_index")
    try:
        user_step = int(step_val) if step_val is not None else None
    except Exception:
        user_step = None
    return user_step, entries[pivot + 1 :]
