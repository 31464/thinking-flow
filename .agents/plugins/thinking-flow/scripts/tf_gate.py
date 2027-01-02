#!/usr/bin/env python3
"""Deterministic lightweight decision gate for Thinking Flow v6.2.0 (zero-daemon, pure stdlib)."""

from __future__ import annotations

import argparse
import ast
import json
import math
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

VERSION = "6.2.0"

VAGUE_SOURCES = (
    "公开资料",
    "行业经验",
    "一般估算",
    "网络数据",
    "市场经验",
    "经验值",
    "网传",
    "常识判断",
)

PLACEHOLDER_HOSTS = {
    "example.com",
    "www.example.com",
    "example.org",
    "example.net",
    "placeholder.com",
    "via.placeholder.com",
    "a.b",
    "test.com",
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "::1",
}

PLACEHOLDER_PATTERNS = (
    re.compile(r"\bTODO\b"),
    re.compile(r"\bTBD\b"),
    re.compile(r"待补充"),
    re.compile(r"Lorem\s+ipsum", re.IGNORECASE),
    re.compile(r"https?://(?:www\.)?example\.com\b", re.IGNORECASE),
    re.compile(r"placeholder\.com", re.IGNORECASE),
)

META_LEAK_TERMS = (
    "decision.json",
    "anchor.json",
    "meta.json",
    "code_manifest.json",
    "web_manifest.json",
    "tf_gate.py",
    "Code Gate",
    "Risk Critic",
    "Value Critic",
    "Screenshot Critic",
    "Code Critic",
)

_ALLOWED_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)
_ALLOWED_UNARYOPS = (ast.UAdd, ast.USub)
_INLINE_URL_RE = re.compile(r"https?://[^\s\u4e00-\u9fff，。！？；：、）》」』】\)\]>\"']+")


def _load_json_dict(path: Path, label: str) -> tuple[dict[str, Any] | None, str | None]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return None, f"invalid {label} JSON: {exc}"
    if not isinstance(data, dict):
        return None, f"{label} JSON root must be an object, got {type(data).__name__}"
    return data, None


def _resolve_existing_file(src: str, base_dirs: list[Path]) -> Path | None:
    p = Path(src)
    if p.is_file():
        return p.resolve()
    if not p.is_absolute():
        for bd in base_dirs:
            cand = (bd / p).resolve()
            if cand.is_file():
                return cand
    return None


def _normalize_source_for_compare(src: str, base_dirs: list[Path] | None = None) -> str:
    """Normalize URL, regulation citation, or file path for reliable matching and overlap detection."""
    s = src.strip()
    if re.match(r"^https?://", s, re.IGNORECASE):
        parsed = urlparse(s)
        scheme = (parsed.scheme or "").lower()
        host = (parsed.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        port = parsed.port
        if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
            netloc = f"{host}:{port}"
        else:
            netloc = host
        path = parsed.path.rstrip("/")
        query = f"?{parsed.query}" if parsed.query else ""
        return f"{netloc}{path}{query}"

    if re.search(r"《[^》]{2,}》", s):
        return re.sub(r"\s+", "", s)

    resolved = _resolve_existing_file(s, base_dirs or [])
    if resolved is not None:
        return str(resolved).replace("\\", "/")

    norm = s.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm


def _is_valid_source(src: str, base_dirs: list[Path]) -> tuple[bool, str]:
    s = src.strip()
    if not s:
        return False, "empty source"

    # 1. URL check (reject spaces, placeholder hosts, bare invalid domains)
    if re.match(r"^https?://", s, re.IGNORECASE):
        if any(ch.isspace() for ch in s):
            return False, f"URL contains whitespace in '{s}'"
        parsed = urlparse(s)
        host = (parsed.hostname or "").lower()
        if not host or "." not in host:
            return False, f"invalid URL host in '{s}'"
        if host in PLACEHOLDER_HOSTS or host.endswith(".example.com"):
            return False, f"placeholder URL host '{host}' in '{s}'"
        if len(host.split(".")[-1]) < 2:
            return False, f"invalid TLD in URL '{s}'"
        return True, "url"

    # 2. Regulation check: 《...》 must carry article number or official doc number/year
    if re.search(r"《[^》]{2,}》", s):
        compact = re.sub(r"\s+", "", s)
        if re.search(r"(第[零一二三四五六七八九十百千万\d]+条|第\d+号|〔\d{4}〕\d+号|\d{4}年第\d+号|令第\d+号)", compact):
            return True, "regulation"
        return False, f"regulation citation missing article or document number: '{s}'"

    # 3. Existing local file check (reject directories like '.')
    if _resolve_existing_file(s, base_dirs) is not None:
        return True, "path"

    # 4. Unmatched plain text checked against vague terms
    for bad in VAGUE_SOURCES:
        if bad in s:
            return False, f"vague source term '{bad}' in '{s}'"
    if "估算" in s:
        return False, f"vague source term '估算' in '{s}'"
    return False, f"unrecognized or non-existent source '{s}'"


def safe_eval_math(expr: str) -> float:
    """Safely evaluate a pure numeric arithmetic expression via AST (no eval)."""
    if not isinstance(expr, str) or not expr.strip():
        raise ValueError("empty expression")
    tree = ast.parse(expr.strip(), mode="eval")

    def _eval(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise ValueError(f"non-numeric constant: {node.value!r}")
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, _ALLOWED_UNARYOPS):
            val = _eval(node.operand)
            return +val if isinstance(node.op, ast.UAdd) else -val
        if isinstance(node, ast.BinOp) and isinstance(node.op, _ALLOWED_BINOPS):
            left = _eval(node.left)
            right = _eval(node.right)
            if isinstance(node.op, ast.Add):
                res: Any = left + right
            elif isinstance(node.op, ast.Sub):
                res = left - right
            elif isinstance(node.op, ast.Mult):
                res = left * right
            elif isinstance(node.op, ast.Div):
                res = left / right
            elif isinstance(node.op, ast.FloorDiv):
                res = left // right
            elif isinstance(node.op, ast.Mod):
                res = left % right
            else:
                if abs(right) > 100 or abs(left) > 1e9:
                    raise ValueError(f"exponent out of safe bounds: {left}**{right}")
                res = left ** right
            if isinstance(res, complex) or not math.isfinite(res):
                raise ValueError(f"non-finite or complex result: {res!r}")
            return float(res)
        raise ValueError(f"disallowed syntax node: {type(node).__name__}")

    result = _eval(tree)
    if isinstance(result, complex) or not math.isfinite(result):
        raise ValueError(f"non-finite or complex result: {result!r}")
    return float(result)


def count_prose_chars(markdown: str) -> int:
    """Count readable prose chars excluding code fences, inline URLs, markdown punctuation, and whitespace."""
    text = re.sub(r"```.*?```", "", markdown, flags=re.DOTALL)
    text = _INLINE_URL_RE.sub("", text)
    text = re.sub(r"[|#`*>\-_=~\[\]()]", "", text)
    text = re.sub(r"\s+", "", text)
    return len(text)


def _scan_body_redlines(text: str, label: str, errors: list[str]) -> None:
    for pat in PLACEHOLDER_PATTERNS:
        m = pat.search(text)
        if m:
            errors.append(f"[{label}] placeholder detected: '{m.group(0)}'")
    for term in META_LEAK_TERMS:
        if term in text:
            errors.append(f"[{label}] meta-term leak detected: '{term}'")


def _check_close(actual: float, claimed: float, tol: float = 0.01) -> bool:
    return abs(actual - claimed) <= tol * max(1.0, abs(claimed))


def check_decision(
    decision_path: Path,
    body_path: Path,
    max_chars: int = 4800,
    min_chars: int = 80,
    workspace: Path | None = None,
) -> list[str]:
    errors: list[str] = []
    if max_chars <= 0:
        return [f"max_chars must be positive, got {max_chars}"]
    if min_chars < 0:
        return [f"min_chars must be non-negative, got {min_chars}"]
    if not decision_path.is_file():
        return [f"missing decision file: {decision_path}"]
    if not body_path.is_file():
        return [f"missing body file: {body_path}"]

    pack, err = _load_json_dict(decision_path, "decision")
    if err:
        return [err]
    assert pack is not None

    body = body_path.read_text(encoding="utf-8")
    prose_len = count_prose_chars(body)
    if prose_len == 0:
        errors.append("body.md is empty")
    elif prose_len < min_chars:
        errors.append(f"body.md readable prose length {prose_len} is below minimum {min_chars}")
    elif prose_len > max_chars:
        errors.append(
            f"body.md readable prose length {prose_len} exceeds max_chars ceiling {max_chars}; "
            "compress redundant prose while keeping routes, math, redlines, and first steps"
        )

    mode = pack.get("decision_mode")
    if not isinstance(mode, str) or mode not in ("open", "closed"):
        errors.append(f"decision.decision_mode must be 'open' or 'closed', got {mode!r}")
        mode = None

    base_dirs = [decision_path.parent]
    if workspace is not None:
        base_dirs.insert(0, workspace.resolve())

    # 1. Facts: normalized sets per kind (same comprehensive doc allowed in both if paired)
    norm_land: set[str] = set()
    norm_cons: set[str] = set()
    facts = pack.get("facts")
    if not isinstance(facts, list) or len(facts) == 0:
        errors.append("decision.facts must be a non-empty list")
    else:
        for i, item in enumerate(facts):
            if not isinstance(item, dict) or not isinstance(item.get("claim"), str) or not item["claim"].strip():
                errors.append(f"decision.facts[{i}] missing claim")
                continue
            kind = item.get("kind")
            if not isinstance(kind, str) or kind not in ("landscape", "constraint"):
                errors.append(f"decision.facts[{i}] kind must be 'landscape' or 'constraint', got {kind!r}")
                continue
            raw_src = item.get("source")
            src = raw_src.strip() if isinstance(raw_src, str) else ""
            ok, reason = _is_valid_source(src, base_dirs)
            if not ok:
                errors.append(f"decision.facts[{i}] invalid source: {reason}")
                continue
            norm = _normalize_source_for_compare(src, base_dirs)
            if kind == "landscape":
                norm_land.add(norm)
            else:
                norm_cons.add(norm)

        if mode == "open":
            if not norm_land:
                errors.append("decision.facts must contain at least 1 valid 'landscape' fact in 'open' mode")
            if not norm_cons:
                errors.append("decision.facts must contain at least 1 valid 'constraint' fact in 'open' mode")
            if norm_land and norm_cons and norm_land == norm_cons:
                errors.append(
                    "decision.facts 'landscape' and 'constraint' source sets must not be identical in 'open' mode"
                )
        elif mode == "closed":
            if not norm_land and not norm_cons:
                errors.append("decision.facts must contain at least 1 valid fact")

    # 2. Candidate pool (required in 'open' mode: >=4 candidates, >=1 rejected with reason, 2-3 kept)
    kept_names: set[str] = set()
    if mode == "open":
        pool = pack.get("candidate_pool")
        if not isinstance(pool, list) or len(pool) < 4:
            errors.append("decision.candidate_pool must be a list of at least 4 candidates when decision_mode is 'open'")
        else:
            seen_names: set[str] = set()
            rejected_count = 0
            for i, item in enumerate(pool):
                if not isinstance(item, dict):
                    errors.append(f"decision.candidate_pool[{i}] must be an object")
                    continue
                raw_name = item.get("name")
                name = raw_name.strip() if isinstance(raw_name, str) else ""
                if not name:
                    errors.append(f"decision.candidate_pool[{i}] missing name")
                    continue
                name_key = name.lower()
                if name_key in seen_names:
                    errors.append(f"decision.candidate_pool[{i}] duplicates candidate name '{name}'")
                seen_names.add(name_key)

                status = item.get("status")
                if not isinstance(status, str) or status not in ("kept", "rejected"):
                    errors.append(
                        f"decision.candidate_pool[{i}] ({name}) status must be 'kept' or 'rejected', got {status!r}"
                    )
                    continue
                if status == "rejected":
                    reason_val = item.get("reason")
                    if not isinstance(reason_val, str) or not reason_val.strip():
                        errors.append(f"decision.candidate_pool[{i}] ({name}) rejected item requires non-empty reason")
                    else:
                        rejected_count += 1
                else:
                    kept_names.add(name_key)

            if rejected_count < 1:
                errors.append(
                    f"decision.candidate_pool must contain at least 1 rejected candidate with reason, got {rejected_count}"
                )
            if not (2 <= len(kept_names) <= 3):
                errors.append(
                    f"decision.candidate_pool must keep 2 to 3 candidates in 'open' mode, got {len(kept_names)}"
                )

    # 3. Routes: name matching + normalized source subset binding
    routes = pack.get("routes")
    min_routes = 1 if mode == "closed" else 2
    if not isinstance(routes, list) or len(routes) < min_routes:
        errors.append(
            f"decision.routes must contain at least {min_routes} route(s) for decision_mode={mode or 'unknown'!r}"
        )
    else:
        seen_route_names: set[str] = set()
        for i, r in enumerate(routes):
            if not isinstance(r, dict):
                errors.append(f"decision.routes[{i}] must be an object")
                continue
            raw_rname = r.get("name")
            r_name = raw_rname.strip().lower() if isinstance(raw_rname, str) and raw_rname.strip() else ""
            if not r_name:
                errors.append(f"decision.routes[{i}] missing 'name'")
            else:
                if r_name in seen_route_names:
                    errors.append(f"decision.routes[{i}] duplicates route name '{raw_rname.strip()}'")
                seen_route_names.add(r_name)

            valid_source_count = 0
            for field, allowed_norm, kind_label in (
                ("landscape_sources", norm_land, "landscape"),
                ("constraint_sources", norm_cons, "constraint"),
            ):
                src_list = r.get(field)
                if mode == "closed" and src_list is None:
                    continue
                if not isinstance(src_list, list):
                    errors.append(f"decision.routes[{i}].{field} must be a list of strings")
                    continue
                if mode != "closed" and len(src_list) == 0:
                    errors.append(f"decision.routes[{i}].{field} must be a non-empty list of strings")
                    continue
                for j, raw_s in enumerate(src_list):
                    if not isinstance(raw_s, str) or not raw_s.strip():
                        errors.append(f"decision.routes[{i}].{field}[{j}] must be a non-empty string")
                        continue
                    norm_s = _normalize_source_for_compare(raw_s, base_dirs)
                    if norm_s not in allowed_norm:
                        errors.append(
                            f"decision.routes[{i}].{field}[{j}] not in decision '{kind_label}' sources: '{raw_s.strip()}'"
                        )
                    else:
                        valid_source_count += 1

            if mode == "closed" and valid_source_count < 1:
                errors.append(
                    f"decision.routes[{i}] must reference at least 1 valid source across landscape_sources / constraint_sources"
                )

        if mode == "open" and kept_names and seen_route_names != kept_names:
            errors.append(
                f"decision.routes names {sorted(seen_route_names)} must match decision.candidate_pool kept names {sorted(kept_names)}"
            )

    # 4. Equations (AST-verified)
    equations = pack.get("equations")
    if not isinstance(equations, list):
        errors.append("decision.equations must be a list")
    else:
        for i, eq in enumerate(equations):
            if not isinstance(eq, dict):
                errors.append(f"decision.equations[{i}] must be an object")
                continue
            label = str(eq.get("label", f"eq[{i}]"))
            expr = eq.get("expr")
            claimed = eq.get("claimed")
            if isinstance(claimed, bool) or not isinstance(claimed, (int, float)):
                errors.append(f"decision.equations[{i}] ({label}) claimed must be a number")
                continue
            try:
                actual = safe_eval_math(expr)
            except Exception as exc:
                errors.append(f"decision.equations[{i}] ({label}) invalid expr '{expr}': {exc}")
                continue
            if not _check_close(actual, float(claimed)):
                errors.append(
                    f"decision.equations[{i}] ({label}) math mismatch: expr '{expr}' = {actual:.4f}, claimed {claimed}"
                )

    # 5. Optional budget check (reject declared_budget_total without numeric budget_items)
    has_items = "budget_items" in pack and pack["budget_items"] is not None
    has_total = "declared_budget_total" in pack and pack["declared_budget_total"] is not None
    valid_items: list[float] | None = None

    if has_items:
        items = pack["budget_items"]
        if not isinstance(items, list) or any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in items):
            errors.append("decision.budget_items must be a list of numbers")
        else:
            valid_items = [float(x) for x in items]

    if has_total:
        total = pack["declared_budget_total"]
        if isinstance(total, bool) or not isinstance(total, (int, float)):
            errors.append("decision.declared_budget_total must be a number")
        elif valid_items is None or len(valid_items) == 0:
            errors.append("decision.declared_budget_total requires non-empty decision.budget_items")
        else:
            calc_total = sum(valid_items)
            if not _check_close(calc_total, float(total)):
                errors.append(
                    f"budget total mismatch: sum(budget_items) = {calc_total:.4f}, declared {total}"
                )

    _scan_body_redlines(body, str(body_path.name), errors)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Thinking Flow v{VERSION} deterministic decision gate")
    sub = parser.add_subparsers(dest="command", required=True)

    p_dec = sub.add_parser("check-decision")
    p_dec.add_argument("--decision", required=True)
    p_dec.add_argument("--body", required=True)
    p_dec.add_argument("--max-chars", type=int, default=4800)
    p_dec.add_argument("--min-chars", type=int, default=80)
    p_dec.add_argument("--workspace", default="")

    args = parser.parse_args()
    if args.command == "check-decision":
        ws = Path(args.workspace) if args.workspace else None
        errs = check_decision(
            Path(args.decision),
            Path(args.body),
            max_chars=args.max_chars,
            min_chars=args.min_chars,
            workspace=ws,
        )
        print(json.dumps({"ok": not errs, "errors": errs}, ensure_ascii=False, indent=2))
        return 0 if not errs else 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
