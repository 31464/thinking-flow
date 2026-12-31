#!/usr/bin/env python3
"""PreInvocation hook: verbatim prompt capture + fast tier routing (<25ms).

Strictly fires injection ONLY when invocationNum == 0 to avoid per-tool spam.
"""

import re
import sys
from pathlib import Path
from typing import Any, Dict, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    FLOW_FILES,
    emit_json,
    get_flow_dir,
    load_state,
    raw_input_path,
    read_stdin_json,
    save_state,
)

ESCAPE_PATTERNS = (
    "跳过流程",
    "不用走流",
    "免流",
    "直接干吧不用走流",
    "skip flow",
    "skip thinking",
)

FORCE_L2_PATTERNS = (
    "走流",
    "走思维流",
    "按思维流",
    "重走流程",
)

PUSHBACK_PATTERNS = (
    "又拍脑袋",
    "开始编",
    "瞎编",
    "胡编",
    "不靠谱",
    "都不行",
    "不要问我",
    "别猜",
    "别问",
    "傻逼",
    "垃圾",
    "我服了",
    "什么意思",
    "是不是疯了",
    "停一下",
    "先停",
    "算了",
    "不对",
    "错了",
    "跑偏",
    "太虚",
    "废话",
)

DEMO_ONLY_PATTERNS = (
    "比如",
    "举个例子",
    "打个比方",
    "举例说明",
)

DECISION_PATTERNS = (
    "做什么生意",
    "找个.*生意",
    "选方向",
    "定.*方向",
    "创业",
    "商业模式",
    "可行性",
    "技术选型",
    "方案对比",
    "评估一下",
    "调研",
    "扒.*差评",
    "真账",
    "能干什么",
)

HEAVY_ENG_PATTERNS = (
    "做一个",
    "做个",
    "写一个",
    "建一个",
    "开发一个",
    "前端",
    "个人主页",
    "官网",
    "单文件",
    "html",
    "插件",
    "架构",
    "重构",
    "设计方案",
    "小程序",
    "脚手架",
    "从零",
    "系统",
    "工作流",
)

DESIGN_ONLY_PATTERNS = (
    "先说思路",
    "怎么设计",
    "设计方案",
    "什么思路",
    "思维流",
    "先讨论",
    "先别写",
    "不要写代码",
    "只讲思路",
)

DIRECT_BUILD_PATTERNS = (
    "直接把交付",
    "写入",
    "开做",
    "开始做",
    "开干",
    "动手",
    "直接生成",
    "开始写",
    "落盘",
    "帮我做一个",
    "帮我做个",
    "帮我写一个",
)

LIGHT_EDIT_PATTERNS = (
    "改一下",
    "修改",
    "修一下",
    "修复",
    "加一行",
    "加个",
    "删掉",
    "删除",
    "替换",
    "更新",
    "格式化",
    "fix ",
    "rename ",
    "update ",
)

APPROVAL_PATTERNS = (
    "可以",
    "行",
    "好的",
    "好",
    "干",
    "开干",
    "开做",
    "开始做",
    "动手",
    "按这个",
    "按方案",
    "批准",
    "确认",
    "同意",
    "就这么干",
    "执行",
    "go",
    "ok",
    "lgtm",
    "proceed",
)

APPROVAL_BLOCKERS = (
    "不靠谱",
    "不行",
    "不要",
    "别",
    "停",
    "但是",
    "不过",
    "问题",
    "怀疑",
    "感觉",
    "看着",
    "不错",  # standalone "看着不错" is remark, not explicit go-ahead unless paired with action
    "怎么",
    "为什么",
    "是否",
    "能不能",
    "是不是",
    "我想知道",
    "什么意思",
)

STRONG_ACTION_APPROVAL = (
    "开做",
    "开干",
    "开始做",
    "动手",
    "按这个干",
    "按这个做",
    "就这么干",
    "批准执行",
    "执行吧",
)

PURE_QUESTION_PATTERNS = (
    "是否",
    "看看我",
    "看下",
    "查一下",
    "怎么看",
    "为什么",
    "什么意思",
    "怎么个思路",
    "你觉得应该",
    "能不能借鉴",
    "真的能干吗",
    "不会英语",
    "是什么",
)


def strip_polite_question_tail(text: str) -> str:
    return re.sub(r"[，,、\s]*(行吧|好吗|可以吗|对吧|行不行|好不好)[？?！!]*$", "", text.strip())


def has_any_regex(text: str, patterns: Tuple[str, ...]) -> bool:
    low = text.lower()
    for p in patterns:
        if re.search(p.lower(), low):
            return True
    return False


def is_positive_approval(text: str) -> bool:
    s = text.strip()
    if not s:
        return False
    # Strong explicit action command overrides polite tail like "行吧？"
    if has_any_regex(s, STRONG_ACTION_APPROVAL):
        cleaned = strip_polite_question_tail(s)
        if not has_any_regex(cleaned, ("不要", "别", "停", "不行", "不靠谱", "为什么", "怎么")):
            return True
    # Otherwise, any real question mark blocks approval
    if "?" in s or "？" in s:
        return False
    # Any pushback/hedging/question word blocks approval
    if has_any_regex(s, APPROVAL_BLOCKERS):
        return False
    # Short affirmative reply
    if len(s) <= 24:
        for kw in APPROVAL_PATTERNS:
            if s.lower() == kw or s.startswith(kw):
                return True
    return False


def reset_flow_artifacts(flow_dir: Path) -> None:
    for fname in FLOW_FILES:
        p = flow_dir / fname
        if p.exists():
            try:
                p.unlink()
            except Exception:
                pass


def classify_turn(text: str, prev_state: Dict[str, Any], flow_dir: Path) -> Tuple[Dict[str, Any], str]:
    s = (text or "").strip()
    st = dict(prev_state)
    st["turn_count"] = int(st.get("turn_count", 0)) + 1
    st["escape_hatch"] = False
    st["pushback"] = False

    # 1. Escape hatch always wins immediately
    if has_any_regex(s, ESCAPE_PATTERNS):
        st["tier"] = "L0"
        st["task_kind"] = "chat"
        st["authorized"] = True
        st["escape_hatch"] = True
        st["raw_user_input"] = s
        st["last_reason"] = "escape_hatch"
        return st, ""

    # 2. Pure short punctuation / minimal reaction -> L0, clear pending auth
    if len(re.sub(r"[\s？?！!。.…，,]+", "", s)) == 0:
        st["tier"] = "L0"
        st["task_kind"] = "chat"
        st["authorized"] = False
        st["last_reason"] = "empty_or_punctuation"
        return st, ""

    # 3. Pushback / correction / frustration -> HARD BRAKE, reset authorization
    if has_any_regex(s, PUSHBACK_PATTERNS) or re.match(r"^(停|别|不要|不对)", s):
        st["tier"] = "L0"
        st["task_kind"] = "chat"
        st["authorized"] = False
        st["pushback"] = True
        st["raw_user_input"] = s
        st["last_reason"] = "pushback_brake"
        notice = (
            "[思维流 刹车] 检测到纠偏/质疑，已清空执行授权，禁止擅自写文件或派子代理。"
            "先直面用户原话查清问题，不编造、不画新框架。"
        )
        return st, notice

    # 4. Pending L2 approval check (if previous turn was L2 awaiting approval)
    prev_l2 = prev_state.get("tier") == "L2" and not prev_state.get("authorized", False)
    if prev_l2 and is_positive_approval(s):
        st["authorized"] = True
        st["last_reason"] = "positive_approval"
        missing = [f for f in FLOW_FILES if not (flow_dir / f).exists()]
        if missing:
            notice = (
                f"[思维流 L2 已授权] 需先按序落盘极小产物(每份≤15行)至 {flow_dir}/: "
                f"{'→'.join(missing)}，过闸后解锁交付。正文说正常人话，不加标签。"
            )
            return st, notice
        return st, "[思维流 L2 已授权] 前置产物齐全，已解锁执行。完成后对照 01-anchor.md 与 03-spine.md 自验。"

    # 5. Demo / example sentence without explicit build command -> L0
    if has_any_regex(s, DEMO_ONLY_PATTERNS) and not has_any_regex(s, DIRECT_BUILD_PATTERNS):
        st["tier"] = "L0"
        st["task_kind"] = "chat"
        st["authorized"] = False
        st["last_reason"] = "demo_only"
        return st, ""

    # 6. Explicit force L2
    if has_any_regex(s, FORCE_L2_PATTERNS):
        reset_flow_artifacts(flow_dir)
        st["tier"] = "L2"
        st["task_kind"] = "decision" if has_any_regex(s, DECISION_PATTERNS) else "engineering"
        st["raw_user_input"] = s
        st["authorized"] = has_any_regex(s, DIRECT_BUILD_PATTERNS) and not has_any_regex(s, DESIGN_ONLY_PATTERNS)
        st["files_written"] = []
        st["last_reason"] = "forced_L2"
        notice = (
            f"[思维流 L2] 按序落盘极小产物(每份≤15行)至 {flow_dir}/: "
            f"01-anchor.md→02-field.md→03-spine.md→04-attack.md，过闸后解锁交付。正文说正常人话，不加标签。"
        )
        return st, notice

    # 7. Open-ended decision / research -> L2 decision
    if has_any_regex(s, DECISION_PATTERNS):
        reset_flow_artifacts(flow_dir)
        st["tier"] = "L2"
        st["task_kind"] = "decision"
        st["raw_user_input"] = s
        st["authorized"] = has_any_regex(s, DIRECT_BUILD_PATTERNS)
        st["files_written"] = []
        st["last_reason"] = "L2_decision"
        notice = (
            f"[思维流 L2-决策] 严禁空口编造。先按序落盘极小产物(每份≤15行)至 {flow_dir}/: "
            f"01-anchor.md→02-field.md→03-spine.md→04-attack.md。"
            f"02 仅写工具实测事实，04 有阻断级黑盒时禁止拍板。正文说正常人话，不加标签。"
        )
        return st, notice

    # 8. Pure design/thinking question -> L0/L2 read-only (no write auth)
    if has_any_regex(s, DESIGN_ONLY_PATTERNS) and not has_any_regex(s, DIRECT_BUILD_PATTERNS):
        reset_flow_artifacts(flow_dir)
        st["tier"] = "L2"
        st["task_kind"] = "engineering"
        st["raw_user_input"] = s
        st["authorized"] = False
        st["files_written"] = []
        st["last_reason"] = "L2_design_proposal"
        notice = (
            f"[思维流 L2-设计] 仅出方案不写业务代码（未授权写操作）。"
            f"可先看现场文档再一次发清方案，等用户正向放行再动手。"
        )
        return st, notice

    # 9. Heavy engineering / creative build -> L2 engineering
    if has_any_regex(s, HEAVY_ENG_PATTERNS):
        reset_flow_artifacts(flow_dir)
        st["tier"] = "L2"
        st["task_kind"] = "engineering"
        st["raw_user_input"] = s
        # Direct single-deliverable build command is pre-authorized ONCE 01..04 pass
        st["authorized"] = has_any_regex(s, DIRECT_BUILD_PATTERNS) or (
            ("?" not in s and "？" not in s) and not has_any_regex(s, PURE_QUESTION_PATTERNS)
        )
        st["files_written"] = []
        st["last_reason"] = "L2_engineering"
        notice = (
            f"[思维流 L2-工程] 动手前先按序落盘极小产物(每份≤15行)至 {flow_dir}/: "
            f"01-anchor.md→02-field.md→03-spine.md→04-attack.md（03 写清真取舍，04 先毒舌拆台），"
            f"过闸后解锁写入。正文说正常人话，不加标签。"
        )
        return st, notice

    # 10. Pure question / lookup -> L0 (0 overhead, inject nothing)
    if ("?" in s or "？" in s) or has_any_regex(s, PURE_QUESTION_PATTERNS):
        st["tier"] = "L0"
        st["task_kind"] = "chat"
        st["authorized"] = False
        st["raw_user_input"] = s
        st["last_reason"] = "L0_question"
        return st, ""

    # 11. Light localized edit -> L1
    if has_any_regex(s, LIGHT_EDIT_PATTERNS):
        st["tier"] = "L1"
        st["task_kind"] = "engineering"
        st["raw_user_input"] = s
        st["authorized"] = True
        st["files_written"] = []
        st["last_reason"] = "L1_light_edit"
        return st, ""

    # 12. Default conservative downgrade -> L0 (never over-trigger!)
    st["tier"] = "L0"
    st["task_kind"] = "chat"
    st["authorized"] = False
    st["raw_user_input"] = s
    st["last_reason"] = "L0_default"
    return st, ""


def main() -> None:
    payload = read_stdin_json()
    # Strictly run once per user turn (invocationNum == 0)
    if int(payload.get("invocationNum", 0)) != 0:
        emit_json({})
        return

    user_input = payload.get("lastUserInput") or ""
    flow_dir = get_flow_dir(payload)
    prev_state = load_state(flow_dir)

    new_state, notice = classify_turn(user_input, prev_state, flow_dir)
    save_state(flow_dir, new_state)
    raw_input_path(flow_dir).write_text(user_input, encoding="utf-8")

    if notice:
        emit_json(
            {
                "injectSteps": [
                    {
                        "systemMessage": {
                            "systemMessage": notice,
                        }
                    }
                ],
                "terminationBehavior": "",
            }
        )
    else:
        emit_json({})


if __name__ == "__main__":
    main()
