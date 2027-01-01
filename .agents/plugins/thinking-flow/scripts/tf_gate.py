#!/usr/bin/env python3
"""Deterministic lightweight gate for Thinking Flow v6.1.0 (zero-daemon, pure stdlib)."""

from __future__ import annotations

import argparse
import ast
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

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


def _load_json_dict(path: Path, label: str) -> tuple[dict[str, Any] | None, str | None]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return None, f"invalid {label} JSON: {exc}"
    if not isinstance(data, dict):
        return None, f"{label} JSON root must be an object, got {type(data).__name__}"
    return data, None


def _normalize_source_for_compare(src: str) -> str:
    """Normalize URL/text source for overlap comparison (ignores scheme, fragment, trailing slash)."""
    s = src.strip()
    if re.match(r"^https?://", s, re.IGNORECASE):
        parsed = urlparse(s)
        netloc = (parsed.netloc or "").lower()
        path = parsed.path.rstrip("/")
        query = f"?{parsed.query}" if parsed.query else ""
        return f"{netloc}{path}{query}"
    return s


def _is_valid_source(src: str, base_dirs: list[Path]) -> tuple[bool, str]:
    s = src.strip()
    if not s:
        return False, "empty source"

    # 1. URL check (reject placeholder hosts / bare invalid domains)
    if re.match(r"^https?://", s, re.IGNORECASE):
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
        if re.search(r"(第[零一二三四五六七八九十百千万\d]+条|第\d+号|〔\d{4}〕\d+号|\d{4}年第\d+号|令第\d+号)", s):
            return True, "regulation"
        return False, f"regulation citation missing article or document number: '{s}'"

    # 3. Existing local file check (reject directories like '.')
    p = Path(s)
    if p.is_file():
        return True, "path"
    if not p.is_absolute():
        for bd in base_dirs:
            cand = (bd / s).resolve()
            if cand.is_file():
                return True, "relative_path"

    # 4. Only unmatched plain text is checked against vague terms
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
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
            if isinstance(node.op, ast.FloorDiv):
                return left // right
            if isinstance(node.op, ast.Mod):
                return left % right
            if isinstance(node.op, ast.Pow):
                if abs(right) > 100 or abs(left) > 1e9:
                    raise ValueError(f"exponent out of safe bounds: {left}**{right}")
                return left ** right
        raise ValueError(f"disallowed syntax node: {type(node).__name__}")

    return _eval(tree)


def count_prose_chars(markdown: str) -> int:
    """Count readable prose chars excluding markdown URLs, table borders, and excess whitespace."""
    text = re.sub(r"```.*?```", "", markdown, flags=re.DOTALL)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[|#`*>\-_=~\[\]()]", "", text)
    text = re.sub(r"\s+", "", text)
    return len(text)


def _strip_comments_and_tests(text: str, suffix: str) -> str:
    if suffix in (".html", ".htm"):
        # Remove HTML comments, script/style bodies for visible-text placeholder scan
        cleaned = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
        cleaned = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", cleaned, flags=re.DOTALL | re.IGNORECASE)
        cleaned = re.sub(r"<[^>]+>", " ", cleaned)
        return cleaned
    if suffix in (".js", ".mjs", ".ts", ".tsx", ".jsx", ".css"):
        cleaned = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
        if suffix != ".css":
            cleaned = re.sub(r"//.*", "", cleaned)
        return cleaned
    return text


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
    anchor_path: Path,
    meta_path: Path,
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
    if not anchor_path.is_file():
        return [f"missing anchor file: {anchor_path}"]
    if not meta_path.is_file():
        return [f"missing meta file: {meta_path}"]
    if not body_path.is_file():
        return [f"missing body file: {body_path}"]

    anchor, err = _load_json_dict(anchor_path, "anchor")
    if err:
        return [err]
    meta, err = _load_json_dict(meta_path, "meta")
    if err:
        return [err]
    assert anchor is not None and meta is not None

    body = body_path.read_text(encoding="utf-8")
    prose_len = count_prose_chars(body)
    if prose_len == 0:
        errors.append("body.md is empty")
    elif prose_len < min_chars:
        errors.append(f"body.md readable prose length {prose_len} is below minimum {min_chars}")
    elif prose_len > max_chars:
        errors.append(
            f"body.md readable prose length {prose_len} exceeds max_chars ceiling {max_chars}; compress redundant prose while keeping routes, math, redlines, and first steps"
        )

    mode = anchor.get("decision_mode")
    if not isinstance(mode, str) or mode not in ("open", "closed"):
        errors.append(f"anchor.decision_mode must be 'open' or 'closed', got {mode!r}")
        mode = None

    for field in ("goal", "scale_note"):
        if not isinstance(anchor.get(field), str) or not anchor[field].strip():
            errors.append(f"anchor.{field} must be a non-empty string")
    for field in ("hard_limits", "tiered_assumptions", "unknowns"):
        val = anchor.get(field)
        if not isinstance(val, list) or not all(isinstance(x, str) and x.strip() for x in val):
            errors.append(f"anchor.{field} must be a list of non-empty strings")

    base_dirs = [anchor_path.parent]
    if workspace is not None:
        base_dirs.insert(0, workspace.resolve())

    # Separate sets so a single comprehensive doc can appear in both kinds without overwriting
    landscape_sources: set[str] = set()
    constraint_sources: set[str] = set()
    vfacts = anchor.get("verified_facts")
    if not isinstance(vfacts, list) or len(vfacts) == 0:
        errors.append("anchor.verified_facts must be a non-empty list")
    else:
        for i, item in enumerate(vfacts):
            if not isinstance(item, dict) or not isinstance(item.get("claim"), str) or not item["claim"].strip():
                errors.append(f"anchor.verified_facts[{i}] missing claim")
                continue
            kind = item.get("kind")
            if not isinstance(kind, str) or kind not in ("landscape", "constraint"):
                errors.append(
                    f"anchor.verified_facts[{i}] kind must be 'landscape' or 'constraint', got {kind!r}"
                )
                continue
            raw_src = item.get("source")
            src = raw_src.strip() if isinstance(raw_src, str) else ""
            ok, reason = _is_valid_source(src, base_dirs)
            if not ok:
                errors.append(f"anchor.verified_facts[{i}] invalid source: {reason}")
            elif kind == "landscape":
                landscape_sources.add(src)
            else:
                constraint_sources.add(src)

        if not landscape_sources:
            errors.append("anchor.verified_facts must contain at least 1 valid 'landscape' fact")
        if not constraint_sources:
            errors.append("anchor.verified_facts must contain at least 1 valid 'constraint' fact")
        if landscape_sources and constraint_sources:
            norm_land = {_normalize_source_for_compare(s) for s in landscape_sources}
            norm_cons = {_normalize_source_for_compare(s) for s in constraint_sources}
            if norm_land == norm_cons:
                errors.append(
                    "anchor.verified_facts 'landscape' and 'constraint' source sets must not be identical (fragment/slash/scheme ignored)"
                )

    kept_names: set[str] = set()
    if mode == "open":
        pool = anchor.get("candidate_pool")
        if not isinstance(pool, list) or len(pool) < 5:
            errors.append("anchor.candidate_pool must be a list of at least 5 candidates when decision_mode is 'open'")
        else:
            seen_names: set[str] = set()
            rejected_count = 0
            for i, item in enumerate(pool):
                if not isinstance(item, dict):
                    errors.append(f"anchor.candidate_pool[{i}] must be an object")
                    continue
                raw_name = item.get("name")
                name = raw_name.strip() if isinstance(raw_name, str) else ""
                if not name:
                    errors.append(f"anchor.candidate_pool[{i}] missing name")
                    continue
                name_key = name.lower()
                if name_key in seen_names:
                    errors.append(f"anchor.candidate_pool[{i}] duplicates candidate name '{name}'")
                seen_names.add(name_key)

                status = item.get("status")
                if not isinstance(status, str) or status not in ("kept", "rejected"):
                    errors.append(
                        f"anchor.candidate_pool[{i}] ({name}) status must be 'kept' or 'rejected', got {status!r}"
                    )
                    continue
                if status == "rejected":
                    reason_val = item.get("reason")
                    if not isinstance(reason_val, str) or not reason_val.strip():
                        errors.append(f"anchor.candidate_pool[{i}] ({name}) rejected item requires non-empty reason")
                    else:
                        rejected_count += 1
                else:
                    kept_names.add(name_key)
                    basis_val = item.get("basis")
                    basis_items: list[str] = []
                    if isinstance(basis_val, str):
                        if basis_val.strip():
                            basis_items = [basis_val.strip()]
                        else:
                            errors.append(f"anchor.candidate_pool[{i}] ({name}) kept item basis must be non-empty")
                    elif isinstance(basis_val, list):
                        if not basis_val or not all(isinstance(b, str) and b.strip() for b in basis_val):
                            errors.append(
                                f"anchor.candidate_pool[{i}] ({name}) kept item basis list must contain non-empty strings"
                            )
                        else:
                            basis_items = [b.strip() for b in basis_val]
                    else:
                        errors.append(
                            f"anchor.candidate_pool[{i}] ({name}) kept item basis must be a non-empty string or list of non-empty strings"
                        )
                    for b in basis_items:
                        if b not in landscape_sources:
                            errors.append(
                                f"anchor.candidate_pool[{i}] ({name}) basis not in anchor 'landscape' sources: '{b}'"
                            )

            if rejected_count < 2:
                errors.append(
                    f"anchor.candidate_pool must contain at least 2 rejected candidates with reasons, got {rejected_count}"
                )
            if not (2 <= len(kept_names) <= 3):
                errors.append(
                    f"anchor.candidate_pool must keep 2 to 3 candidates in 'open' mode, got {len(kept_names)}"
                )

    routes = meta.get("routes")
    min_routes = 1 if mode == "closed" else 2
    if not isinstance(routes, list) or len(routes) < min_routes:
        errors.append(f"meta.routes must contain at least {min_routes} route(s) for decision_mode={mode or 'unknown'!r}")
    else:
        seen_mech: set[str] = set()
        seen_route_names: set[str] = set()
        for i, r in enumerate(routes):
            if not isinstance(r, dict):
                errors.append(f"meta.routes[{i}] must be an object")
                continue
            for rf in ("name", "mechanism", "bet", "sacrifice"):
                val = r.get(rf)
                if not isinstance(val, str) or not val.strip():
                    errors.append(f"meta.routes[{i}] missing '{rf}'")
            r_name = r.get("name").strip().lower() if isinstance(r.get("name"), str) and r.get("name").strip() else ""
            if r_name:
                if r_name in seen_route_names:
                    errors.append(f"meta.routes[{i}] duplicates route name '{r.get('name').strip()}'")
                seen_route_names.add(r_name)
            mech = (
                r.get("mechanism").strip().lower()
                if isinstance(r.get("mechanism"), str) and r.get("mechanism").strip()
                else ""
            )
            if mech:
                if mech in seen_mech:
                    errors.append(f"meta.routes[{i}] duplicates mechanism '{mech}'")
                seen_mech.add(mech)

            for field, allowed_set, kind_label in (
                ("landscape_sources", landscape_sources, "landscape"),
                ("constraint_sources", constraint_sources, "constraint"),
            ):
                src_list = r.get(field)
                if not isinstance(src_list, list) or len(src_list) == 0:
                    errors.append(f"meta.routes[{i}].{field} must be a non-empty list of strings")
                    continue
                for j, raw_s in enumerate(src_list):
                    if not isinstance(raw_s, str) or not raw_s.strip():
                        errors.append(f"meta.routes[{i}].{field}[{j}] must be a non-empty string")
                        continue
                    s = raw_s.strip()
                    if s not in allowed_set:
                        errors.append(
                            f"meta.routes[{i}].{field}[{j}] not in anchor '{kind_label}' sources: '{s}'"
                        )

        if mode == "open" and kept_names and seen_route_names != kept_names:
            errors.append(
                f"meta.routes names {sorted(seen_route_names)} must match anchor.candidate_pool kept names {sorted(kept_names)}"
            )

    equations = meta.get("equations")
    if not isinstance(equations, list):
        errors.append("meta.equations must be a list")
    else:
        for i, eq in enumerate(equations):
            if not isinstance(eq, dict):
                errors.append(f"meta.equations[{i}] must be an object")
                continue
            label = str(eq.get("label", f"eq[{i}]"))
            expr = eq.get("expr")
            claimed = eq.get("claimed")
            if isinstance(claimed, bool) or not isinstance(claimed, (int, float)):
                errors.append(f"meta.equations[{i}] ({label}) claimed must be a number")
                continue
            try:
                actual = safe_eval_math(expr)
            except Exception as exc:
                errors.append(f"meta.equations[{i}] ({label}) invalid expr '{expr}': {exc}")
                continue
            if not _check_close(actual, float(claimed)):
                errors.append(
                    f"meta.equations[{i}] ({label}) math mismatch: expr '{expr}' = {actual:.4f}, claimed {claimed}"
                )

    if "budget_items" in meta and meta["budget_items"] is not None:
        items = meta["budget_items"]
        if not isinstance(items, list) or any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in items):
            errors.append("meta.budget_items must be a list of numbers")
        elif "declared_budget_total" in meta and meta["declared_budget_total"] is not None:
            total = meta["declared_budget_total"]
            if isinstance(total, bool) or not isinstance(total, (int, float)):
                errors.append("meta.declared_budget_total must be a number")
            else:
                calc_total = sum(float(x) for x in items)
                if not _check_close(calc_total, float(total)):
                    errors.append(
                        f"budget total mismatch: sum(budget_items) = {calc_total:.4f}, declared {total}"
                    )

    _scan_body_redlines(body, str(body_path.name), errors)
    return errors


def _resolve_file(path_str: str, base_dir: Path) -> Path:
    p = Path(path_str)
    if p.is_absolute():
        return p
    return (base_dir / p).resolve()


def check_code(manifest_path: Path) -> list[str]:
    """Validate code manifest integrity (existence of changed files and verify_cmds exit_code == 0)."""
    errors: list[str] = []
    if not manifest_path.is_file():
        return [f"missing manifest file: {manifest_path}"]
    m, err = _load_json_dict(manifest_path, "manifest")
    if err:
        return [err]
    assert m is not None

    base_dir = manifest_path.parent
    changed = m.get("changed_files")
    if not isinstance(changed, list) or not changed:
        errors.append("changed_files must be a non-empty list")
    else:
        for f in changed:
            fp = _resolve_file(str(f), base_dir)
            if not fp.is_file():
                errors.append(f"changed_file does not exist: {fp}")
            elif fp.stat().st_size == 0:
                errors.append(f"changed_file is empty: {fp}")
            else:
                # Only scan for Lorem ipsum in source files; do NOT scan META_LEAK_TERMS
                # so modifying tooling or repos with meta.json never false-locks.
                text = fp.read_text(encoding="utf-8", errors="ignore")
                if re.search(r"Lorem\s+ipsum", text, re.IGNORECASE):
                    errors.append(f"[{fp.name}] placeholder detected: 'Lorem ipsum'")

    if not isinstance(m.get("tradeoff_summary"), str) or not m["tradeoff_summary"].strip():
        errors.append("tradeoff_summary is required and non-empty")

    vcmds = m.get("verify_cmds")
    if not isinstance(vcmds, list) or not vcmds:
        errors.append("verify_cmds must be a non-empty list")
    else:
        for i, item in enumerate(vcmds):
            if not isinstance(item, dict) or not str(item.get("cmd", "")).strip():
                errors.append(f"verify_cmds[{i}] missing cmd")
                continue
            code = item.get("exit_code")
            if isinstance(code, bool) or code != 0:
                errors.append(f"verify_cmds[{i}] ({item.get('cmd')}) exit_code must be 0, got {code!r}")

    return errors


def check_web(manifest_path: Path) -> list[str]:
    errors: list[str] = []
    if not manifest_path.is_file():
        return [f"missing manifest file: {manifest_path}"]
    m, err = _load_json_dict(manifest_path, "manifest")
    if err:
        return [err]
    assert m is not None

    base_dir = manifest_path.parent
    entry = str(m.get("entry_file", "")).strip()
    if not entry:
        errors.append("entry_file is required")
    else:
        ep = _resolve_file(entry, base_dir)
        if not ep.is_file() or ep.stat().st_size == 0:
            errors.append(f"entry_file missing or empty: {ep}")

    if not isinstance(m.get("style_bet"), str) or not m["style_bet"].strip():
        errors.append("style_bet is required and non-empty")

    cliches = m.get("rejected_cliches")
    if not isinstance(cliches, list) or len([c for c in cliches if str(c).strip()]) < 2:
        errors.append("rejected_cliches must list at least 2 non-empty rejected defaults")

    if "build_cmd_exit_code" in m and m["build_cmd_exit_code"] is not None:
        if isinstance(m["build_cmd_exit_code"], bool) or m["build_cmd_exit_code"] != 0:
            errors.append(f"build_cmd_exit_code must be 0, got {m['build_cmd_exit_code']!r}")

    changed = m.get("changed_files")
    if not isinstance(changed, list) or not changed:
        errors.append("changed_files must be a non-empty list")
    else:
        for f in changed:
            fp = _resolve_file(str(f), base_dir)
            if not fp.is_file() or fp.stat().st_size == 0:
                errors.append(f"changed_file missing or empty: {fp}")
                continue
            suf = fp.suffix.lower()
            if suf in (".html", ".htm", ".css", ".js", ".mjs", ".ts", ".tsx", ".jsx"):
                raw = fp.read_text(encoding="utf-8", errors="ignore")
                if re.search(r"Lorem\s+ipsum", raw, re.IGNORECASE):
                    errors.append(f"[{fp.name}] placeholder detected: 'Lorem ipsum'")
                for bad_url in (r"https?://(?:www\.)?example\.com\b", r"placeholder\.com"):
                    m_url = re.search(bad_url, _strip_comments_and_tests(raw, suf), re.IGNORECASE)
                    if m_url:
                        errors.append(f"[{fp.name}] placeholder URL detected: '{m_url.group(0)}'")
                if suf in (".html", ".htm"):
                    visible = _strip_comments_and_tests(raw, suf)
                    for pat in (re.compile(r"\bTODO\b"), re.compile(r"\bTBD\b")):
                        mp = pat.search(visible)
                        if mp:
                            errors.append(f"[{fp.name}] visible placeholder detected: '{mp.group(0)}'")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Thinking Flow v6.1.0 deterministic gate")
    sub = parser.add_subparsers(dest="command", required=True)

    p_dec = sub.add_parser("check-decision")
    p_dec.add_argument("--anchor", required=True)
    p_dec.add_argument("--meta", required=True)
    p_dec.add_argument("--body", required=True)
    p_dec.add_argument("--max-chars", type=int, default=4800)
    p_dec.add_argument("--min-chars", type=int, default=80)
    p_dec.add_argument("--workspace", default="")

    p_code = sub.add_parser("check-code")
    p_code.add_argument("--manifest", required=True)

    p_web = sub.add_parser("check-web")
    p_web.add_argument("--manifest", required=True)

    args = parser.parse_args()
    if args.command == "check-decision":
        ws = Path(args.workspace) if args.workspace else None
        errs = check_decision(
            Path(args.anchor),
            Path(args.meta),
            Path(args.body),
            max_chars=args.max_chars,
            min_chars=args.min_chars,
            workspace=ws,
        )
        print(json.dumps({"ok": not errs, "errors": errs}, ensure_ascii=False, indent=2))
        return 0 if not errs else 1
    if args.command == "check-code":
        errs = check_code(Path(args.manifest))
        print(json.dumps({"ok": not errs, "errors": errs}, ensure_ascii=False, indent=2))
        return 0 if not errs else 1
    if args.command == "check-web":
        errs = check_web(Path(args.manifest))
        print(json.dumps({"ok": not errs, "errors": errs}, ensure_ascii=False, indent=2))
        return 0 if not errs else 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
