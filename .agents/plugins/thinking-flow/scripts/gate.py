#!/usr/bin/env python3
"""PreToolUse hard gate: enforces step order, verbatim anchor, evidence ledger,
anti-fluff trade-offs, blocking blackbox lock, and positive authorization.
"""

import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    FLOW_FILES,
    READ_ONLY_TOOLS,
    WRITE_TOOLS,
    emit_json,
    extract_abs_paths,
    extract_bullets,
    extract_section,
    extract_urls_and_domains,
    flow_file_index,
    get_flow_dir,
    is_readonly_shell_command,
    load_ledger,
    load_state,
    normalize_ws,
    read_stdin_json,
    save_state,
)

# Generic fluff phrases that do NOT count as real trade-offs unless paired with a concrete pattern
FLUFF_ONLY_WORDS = (
    "低质",
    "低质量",
    "冗余",
    "过度复杂",
    "复杂",
    "差体验",
    "不好",
    "垃圾",
    "丑陋",
    "性能差",
    "无效",
    "无意义",
    "bug",
    "错误",
)


def deny(reason: str) -> None:
    emit_json({"decision": "deny", "reason": reason})


def allow() -> None:
    emit_json({"decision": "allow"})


def is_fluff_item(item: str) -> bool:
    s = re.sub(r"[`*_~（）()【】\[\]：:，,。.\s\-]", "", item.lower())
    if len(s) < 6:
        return True
    # Strip known fluff words; if almost nothing concrete remains, it's fake trade-off fluff
    rem = s
    for w in FLUFF_ONLY_WORDS:
        rem = rem.replace(w, "")
    rem = re.sub(r"(放弃|刻意|避免|不做|不写|不用|不采用|设计|功能|代码|方案|内容|页面)", "", rem)
    return len(rem) < 3


def validate_01_anchor(content: str, state: Dict[str, Any]) -> Optional[str]:
    raw = (state.get("raw_user_input") or "").strip()
    if raw:
        # Check verbatim inclusion (allowing whitespace normalization across lines)
        norm_content = normalize_ws(content)
        # Take first non-empty line or up to first 60 chars of raw input as verbatim anchor
        first_line = next((ln.strip() for ln in raw.splitlines() if ln.strip()), raw)
        probe = normalize_ws(first_line[:80])
        if probe and probe not in norm_content:
            return (
                "硬闸拦截 [01-anchor.md]：未逐字保留用户原话（禁止转述改写）。"
                f"请在 `## 用户原话` 下原样贴入：{first_line[:80]}"
            )
    goal = extract_section(content, ("真目标", "真实目标", "目标"))
    if len(goal.strip()) < 4:
        return "硬闸拦截 [01-anchor.md]：缺少 `## 真目标`（需一句话写清真正要达成的结果）。"
    premises = extract_section(content, ("未确认前提", "隐含前提", "前提"))
    if not premises.strip():
        return "硬闸拦截 [01-anchor.md]：缺少 `## 未确认前提`（若确实没有请明确写 `无`）。"
    return None


def validate_02_field(content: str, flow_dir: Path) -> Optional[str]:
    facts = extract_section(content, ("已实测事实", "实测事实", "现场事实"))
    gaps = extract_section(content, ("未看到的空白", "空白", "未核实", "边界"))
    if not facts.strip():
        return "硬闸拦截 [02-field.md]：缺少 `## 已实测事实`（无外部依赖可写 `从零新建，无现有文件`）。"
    if not gaps.strip():
        return "硬闸拦截 [02-field.md]：缺少 `## 未看到的空白`（若全部已看清请明确写 `无`）。"

    ledger = load_ledger(flow_dir)
    ok_entries = [e for e in ledger if e.get("ok")]

    # Collect actually accessed paths, domains, and whether any web search/browse succeeded
    seen_paths = set()
    seen_domains = set()
    has_web_tool = False
    for e in ok_entries:
        t = e.get("tool", "")
        if t == "view_file" and e.get("path"):
            seen_paths.add(str(e["path"]))
        elif t == "run_command" and e.get("cmd"):
            # Record any absolute path mentioned in a succeeded command
            for p in extract_abs_paths(e["cmd"]):
                seen_paths.add(p)
        elif t in ("google:browse", "google_search"):
            has_web_tool = True
            for d in e.get("domains", []):
                seen_domains.add(d.lower())

    # 1) Cross-check claimed local absolute paths in 已实测事实
    claimed_paths = extract_abs_paths(facts)
    for cp in claimed_paths:
        # Ignore flow_dir internal files
        if str(flow_dir) in cp:
            continue
        matched = any(cp == sp or cp.startswith(sp.rstrip("/") + "/") or sp.startswith(cp.rstrip("/") + "/") for sp in seen_paths)
        if not matched:
            return (
                f"证据账本拦截 [02-field.md]：你在 `已实测事实` 中引用了本地路径 `{cp}`，"
                f"但工具账本里没有成功读取过该路径。请先用 view_file/run_command 实测，或移到 `未看到的空白`。"
            )

    # 2) Cross-check claimed URLs/domains in 已实测事实
    claimed_urls, claimed_domains = extract_urls_and_domains(facts)
    if claimed_urls:
        if not has_web_tool:
            return (
                "证据账本拦截 [02-field.md]：你在 `已实测事实` 中列出了网页链接，"
                "但本会话尚未成功执行过任何网页搜索或浏览工具。禁止空口编造已核验网址。"
            )
        browsed_domains = set()
        for e in ok_entries:
            if e.get("tool") == "google:browse":
                for d in e.get("domains", []):
                    browsed_domains.add(d.lower())
        # If explicit browse was used, require domain match when claiming "已打开/实测页面"
        if browsed_domains and ("打开" in facts or "实测页" in facts):
            unseen = [d for d in claimed_domains if d not in browsed_domains]
            if unseen:
                return (
                    f"证据账本拦截 [02-field.md]：声称打开实测了 `{', '.join(unseen)}`，"
                    f"但 google:browse 账本中不存在这些域名。请先实测打开或移入 `未看到的空白`。"
                )

    return None


def validate_03_spine(content: str) -> Optional[str]:
    bet = extract_section(content, ("押注特质", "核心特质", "押注", "立骨"))
    drop = extract_section(content, ("刻意放弃", "放弃", "取舍"))
    if len(bet.strip()) < 6:
        return "硬闸拦截 [03-spine.md]：缺少 `## 押注特质`（需写清这次死磕的 1–2 个锋利特征）。"
    bullets = extract_bullets(drop)
    if len(bullets) < 2:
        return "硬闸拦截 [03-spine.md]：`## 刻意放弃` 至少列出 2 条具体的常规做法（每条用 `- ` 开头）。"
    fluff = [b for b in bullets if is_fluff_item(b)]
    if fluff:
        return (
            f"反敷衍闸拦截 [03-spine.md]：`刻意放弃` 不能写空话（检测到：{fluff[0]}）。"
            "必须写出被放弃的具体常规设计/套路（例如“放弃紫色渐变 Hero 和三栏圆角卡片”）。"
        )
    return None


def validate_04_attack(content: str) -> Optional[str]:
    attacks = extract_section(content, ("致命反例", "毒舌拆台", "拆台", "硬伤"))
    blackbox = extract_section(content, ("核心黑盒", "黑盒", "未核实黑盒"))
    bullets = extract_bullets(attacks)
    if len(bullets) < 2:
        return "硬闸拦截 [04-attack.md]：`## 致命反例` 至少写出 2 条能直接推翻方案的硬伤与应对（每条用 `- ` 开头）。"
    if not blackbox.strip():
        return "硬闸拦截 [04-attack.md]：缺少 `## 核心黑盒`（请明确标注 `阻断级`、`可接受` 或 `无`）。"
    if not any(tag in blackbox for tag in ("阻断级", "可接受", "无")):
        return "硬闸拦截 [04-attack.md]：`## 核心黑盒` 必须明确标注等级：`阻断级`、`可接受` 或 `无`。"
    return None


def has_blocking_blackbox(flow_dir: Path) -> bool:
    p = flow_dir / "04-attack.md"
    if not p.exists():
        return False
    try:
        txt = p.read_text(encoding="utf-8")
        bb = extract_section(txt, ("核心黑盒", "黑盒", "未核实黑盒"))
        # Blocking if "阻断级" appears and is NOT negated like "无阻断级"
        if "阻断级" in bb and not re.search(r"(无|没有|不存在)\s*阻断级", bb):
            return True
    except Exception:
        pass
    return False


def main() -> None:
    payload = read_stdin_json()
    tool_call = payload.get("toolCall") or {}
    tool_name = tool_call.get("name") or ""
    args = tool_call.get("args") or {}

    # 1. Always allow read-only tools immediately
    if tool_name in READ_ONLY_TOOLS:
        allow()
        return

    flow_dir = get_flow_dir(payload)
    state = load_state(flow_dir)

    # 2. Escape hatch bypasses all gates for this turn
    if state.get("escape_hatch"):
        allow()
        return

    # 3. Allow read-only shell commands immediately
    if tool_name == "run_command":
        cmd = args.get("CommandLine") or ""
        if is_readonly_shell_command(cmd):
            allow()
            return

    tier = state.get("tier", "L0")

    # 4. Writing to flow artifacts 01..04: enforce strict sequence & content validation
    if tool_name in WRITE_TOOLS:
        target = args.get("TargetFile") or ""
        f_idx = flow_file_index(target, flow_dir)
        if f_idx is not None:
            # Verify all prior flow files exist
            for prev_i in range(1, f_idx):
                prev_file = flow_dir / FLOW_FILES[prev_i - 1]
                if not prev_file.exists():
                    deny(
                        f"保序闸拦截：禁止跳步写入 `{FLOW_FILES[f_idx - 1]}`，"
                        f"必须先完成前置产物 `{prev_file}`。"
                    )
                    return
            content = args.get("CodeContent") or args.get("ReplacementContent") or ""
            err: Optional[str] = None
            if f_idx == 1:
                err = validate_01_anchor(content, state)
            elif f_idx == 2:
                err = validate_02_field(content, flow_dir)
            elif f_idx == 3:
                err = validate_03_spine(content)
            elif f_idx == 4:
                err = validate_04_attack(content)
            if err:
                deny(err)
                return
            allow()
            return

    # 5. L0 (chat / Q&A / pushback / demo): block target writes, mutating commands, and subagents
    if tier == "L0":
        if tool_name in WRITE_TOOLS or tool_name == "invoke_subagent" or tool_name == "run_command":
            if state.get("pushback"):
                deny("刹车闸拦截：用户正在纠偏/质疑，禁止写文件、跑写命令或派子代理，请先直面问题。")
            else:
                deny("判档闸拦截 [L0]：当前为问答/讨论/举例档位，禁止擅自写文件或派子代理。")
            return
        allow()
        return

    # 6. L1 (light edit): allow up to 2 files; auto-escalate to L2 on 3rd file or invoke_subagent
    if tier == "L1":
        if tool_name == "invoke_subagent":
            state["tier"] = "L2"
            state["authorized"] = False
            save_state(flow_dir, state)
            deny(
                f"自动升档拦截 [L1→L2]：试图调用子代理，已自动升为 L2 重流。"
                f"请先按序完成 {flow_dir}/01-anchor.md→04-attack.md 并获用户正向授权。"
            )
            return
        if tool_name in WRITE_TOOLS:
            target = args.get("TargetFile") or ""
            written = set(state.get("files_written") or [])
            if target and target not in written and len(written) >= 2:
                state["tier"] = "L2"
                state["authorized"] = False
                save_state(flow_dir, state)
                deny(
                    f"自动升档拦截 [L1→L2]：已修改超过 2 个文件，属于重改动，已自动升为 L2 重流。"
                    f"请先完成 {flow_dir}/01-anchor.md→04-attack.md 并等待用户确认。"
                )
                return
        allow()
        return

    # 7. L2 (heavy engineering / open decision): enforce 01..04 completion, blackbox lock, and authorization
    if tier == "L2":
        missing = [f for f in FLOW_FILES if not (flow_dir / f).exists()]
        if missing:
            deny(
                f"保序闸拦截 [L2]：执行 `{tool_name}` 前必须先完成思维流产物。"
                f"下一步请先写入 `{flow_dir / missing[0]}`。"
            )
            return

        # Blocking blackbox check
        if has_blocking_blackbox(flow_dir):
            if tool_name == "invoke_subagent":
                deny(
                    "黑盒锁死闸拦截 [L2]：04-attack.md 存在 `阻断级` 未核实黑盒，"
                    "禁止大开子代理继续盲跑，请先补齐一手实测或向用户坦白数据边界。"
                )
                return
            if tool_name in WRITE_TOOLS:
                target = (args.get("TargetFile") or "").lower()
                code_exts = (".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".html", ".css", ".sh")
                if target.endswith(code_exts):
                    deny(
                        "黑盒锁死闸拦截 [L2]：04-attack.md 存在 `阻断级` 黑盒，"
                        "禁止在核心前提未核实时直接写业务代码。"
                    )
                    return

        # Positive authorization gate
        if not state.get("authorized", False):
            deny(
                "授权闸拦截 [L2]：思维流产物 01–04 已齐，但尚未收到用户的正向放行指令。"
                "请将极简方案发给用户一次，等用户明确同意后再执行写操作或派子代理。"
            )
            return

        allow()
        return

    allow()


if __name__ == "__main__":
    main()
