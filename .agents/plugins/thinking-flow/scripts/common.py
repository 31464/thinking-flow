#!/usr/bin/env python3
"""Shared utilities for the thinking-flow Antigravity plugin.
Zero external dependencies (Python 3 standard library only).
"""

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


FLOW_FILES = [
    "01-anchor.md",
    "02-field.md",
    "03-spine.md",
    "04-attack.md",
]

READ_ONLY_TOOLS = {
    "view_file",
    "list_dir",
    "grep_search",
    "find_by_name",
    "google_search",
    "google:browse",
    "lookup_skill",
    "lookup_skills",
    "list_skills",
    "get_skill_resources",
    "update_focus",
    "update_steps",
    "ask_question",
    "manage_subagents",
    "manage_task",
}

WRITE_TOOLS = {
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
}

SAFE_READONLY_CMD_PREFIXES = (
    "ls",
    "pwd",
    "cat ",
    "head ",
    "tail ",
    "wc ",
    "stat ",
    "file ",
    "which ",
    "whoami",
    "date",
    "uname",
    "python3 --version",
    "node --version",
    "gh auth status",
    "gh repo list",
    "gh repo view",
    "git status",
    "git log",
    "git diff",
    "git branch",
    "git remote",
    "rg ",
    "grep ",
    "find ",
    "tree ",
    "du ",
    "df ",
    "ps ",
    "echo ",
    "true",
)

MUTATING_SHELL_TOKENS = (
    ">",
    ">>",
    " rm ",
    "rm -",
    " mv ",
    " cp ",
    " mkdir ",
    " touch ",
    " chmod ",
    " chown ",
    " sed -i",
    " tee ",
    "git commit",
    "git push",
    "git checkout",
    "git reset",
    "git merge",
    "gh repo create",
    "npm install",
    "pip install",
    "apt-get",
    "sudo ",
)


def read_stdin_json() -> Dict[str, Any]:
    try:
        raw = sys.stdin.read()
        if not raw or not raw.strip():
            return {}
        return json.loads(raw)
    except Exception:
        return {}


def emit_json(obj: Dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False))
    sys.stdout.flush()


def get_flow_dir(payload: Dict[str, Any]) -> Path:
    art_dir = (payload.get("artifactDirectoryPath") or "").strip()
    if art_dir:
        base = Path(art_dir) / "scratch" / "thinking_flow"
    else:
        cid = (payload.get("conversationId") or "default").strip()
        digest = hashlib.sha256(cid.encode("utf-8")).hexdigest()[:16]
        base = Path("/tmp") / "thinking_flow" / digest
    base.mkdir(parents=True, exist_ok=True)
    return base


def state_path(flow_dir: Path) -> Path:
    return flow_dir / "state.json"


def ledger_path(flow_dir: Path) -> Path:
    return flow_dir / "evidence_log.jsonl"


def raw_input_path(flow_dir: Path) -> Path:
    return flow_dir / "00-user-raw.txt"


def load_state(flow_dir: Path) -> Dict[str, Any]:
    p = state_path(flow_dir)
    if not p.exists():
        return {
            "tier": "L0",
            "task_kind": "chat",
            "raw_user_input": "",
            "authorized": False,
            "escape_hatch": False,
            "pushback": False,
            "files_written": [],
            "turn_count": 0,
            "updated_at": 0,
        }
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {
            "tier": "L0",
            "task_kind": "chat",
            "raw_user_input": "",
            "authorized": False,
            "escape_hatch": False,
            "pushback": False,
            "files_written": [],
            "turn_count": 0,
            "updated_at": 0,
        }


def save_state(flow_dir: Path, st: Dict[str, Any]) -> None:
    st["updated_at"] = round(time.time(), 3)
    state_path(flow_dir).write_text(
        json.dumps(st, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def append_ledger(flow_dir: Path, entry: Dict[str, Any]) -> None:
    entry["ts"] = round(time.time(), 3)
    with ledger_path(flow_dir).open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def load_ledger(flow_dir: Path) -> List[Dict[str, Any]]:
    p = ledger_path(flow_dir)
    if not p.exists():
        return []
    out: List[Dict[str, Any]] = []
    try:
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                out.append(json.loads(line))
    except Exception:
        pass
    return out


def is_readonly_shell_command(cmd: str) -> bool:
    s = (cmd or "").strip()
    if not s:
        return True
    # Strip harmless stderr/devnull redirects before checking for file write redirects
    sanitized = re.sub(r"\b2\s*>&\s*1\b", "", s)
    sanitized = re.sub(r"\b1\s*>&\s*2\b", "", sanitized)
    sanitized = re.sub(r"\b2\s*>\s*/dev/null\b", "", sanitized)
    sanitized = re.sub(r"\b&\s*>\s*/dev/null\b", "", sanitized)
    lower = f" {sanitized.lower()} "
    for tok in MUTATING_SHELL_TOKENS:
        if tok in lower:
            return False
    # Split chained &&, ||, ; or | segments and verify each segment starts with safe prefix
    segments = re.split(r"&&|\|\||;|\|", sanitized)
    for seg in segments:
        seg = seg.strip()
        if not seg:
            continue
        if not any(seg == p.strip() or seg.startswith(p) for p in SAFE_READONLY_CMD_PREFIXES):
            return False
    return True


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def extract_section(md: str, heading_keywords: Tuple[str, ...]) -> str:
    lines = (md or "").splitlines()
    collecting = False
    buf: List[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#"):
            title = stripped.lstrip("#").strip()
            if any(k in title for k in heading_keywords):
                collecting = True
                continue
            if collecting:
                break
        elif collecting:
            buf.append(line)
    return "\n".join(buf).strip()


def extract_bullets(section_text: str) -> List[str]:
    items: List[str] = []
    for line in (section_text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        m = re.match(r"^(?:[-*+•]|\d+[.)、])\s*(.+)$", s)
        if m:
            items.append(m.group(1).strip())
        elif not items:
            items.append(s)
    return items


def extract_urls_and_domains(text: str) -> Tuple[Set[str], Set[str]]:
    urls = set(re.findall(r"https?://[^\s\)\]>\"'`]+", text or ""))
    domains: Set[str] = set()
    for u in urls:
        m = re.match(r"https?://([^/:?#]+)", u)
        if m:
            domains.add(m.group(1).lower().lstrip("www."))
    return urls, domains


def extract_abs_paths(text: str) -> Set[str]:
    # Match Unix absolute paths like /home/... or /opt/...
    raw = re.findall(r"(?:/(?:home|opt|etc|usr|var|workspace|tmp)/[A-Za-z0-9._/\-]+)", text or "")
    return {p.rstrip(".,;:)`\"'") for p in raw}


def flow_file_index(target_path: str, flow_dir: Path) -> Optional[int]:
    """Return 1..4 if target_path is one of 01-anchor.md..04-attack.md in flow_dir."""
    if not target_path:
        return None
    try:
        tp = Path(target_path).resolve()
        fd = flow_dir.resolve()
        if tp.parent == fd and tp.name in FLOW_FILES:
            return FLOW_FILES.index(tp.name) + 1
    except Exception:
        pass
    return None
