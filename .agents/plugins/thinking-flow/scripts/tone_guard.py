#!/usr/bin/env python3
"""Zero-rerun anti-AI-slop detector for Thinking Flow v6.2.0 PreInvocation.
Pure stdlib, progressive tail scan, strictly calibrated to avoid penalizing clear lists
or accurate written Chinese / technical terms.
"""

import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_last_assistant_turn

BUZZWORDS = (
    "闭环",
    "赋能",
    "抓手",
    "切口",
    "打穿",
    "产品矩阵",
    "价值闭环",
    "私域触达",
    "降维打击",
    "底层逻辑",
    "深度融合",
    "历史性机遇",
    "质的飞跃",
    "强劲动能",
    "全景展现",
)

APOLOGY_PATTERNS = (
    r"非常抱歉给您带来",
    r"对此我深表歉意",
    r"这确实是我的疏忽",
    r"确保不再犯类似错误",
)

TRANSLATIONESE_STRONG = (
    r"这不仅.{1,25}更是",
    r"不是.{1,18}而是.{1,18}(?:重塑|重构|变革|升华|机遇)",
)

TRANSLATIONESE_WEAK = (
    r"存在.{1,12}挑战",
    r"取决于您的.{1,15}(?:规模|方向|演进)",
    r"深度.{1,8}差异化",
    r"具有深远意义",
)

FILLER_PATTERNS = (
    r"各有优劣.{0,12}取决于",
    r"综上所述",
    r"总而言之",
    r"不难发现",
    r"值得注意的是",
    r"需要指出的是",
    r"建议您.{0,6}聚焦核心场景",
)

EXEMPT_USER_KEYWORDS = ("ai味", "举例", "示例")


def read_last_assistant_reply(transcript_path: str) -> Tuple[Optional[int], str]:
    step_idx, content, _ = read_last_assistant_turn(transcript_path)
    return step_idx, content


def strip_code_and_quotes(text: str) -> str:
    # Remove fenced code blocks
    cleaned = re.sub(r"```.*?```", "", text or "", flags=re.DOTALL)
    # Remove markdown blockquote lines
    kept_lines = [ln for ln in cleaned.splitlines() if not re.match(r"^\s*>", ln)]
    out = "\n".join(kept_lines)
    # Remove inline code spans and short quoted mentions so discussing bad words isn't flagged
    out = re.sub(r"`[^`\n]+`", "", out)
    out = re.sub(r"“[^”\n]{1,40}”", "", out)
    out = re.sub(r"‘[^’\n]{1,40}’", "", out)
    out = re.sub(r"「[^」\n]{1,40}」", "", out)
    out = re.sub(r'"[^"\n]{1,40}"', "", out)
    return out.strip()


def detect_ai_slop(text: str) -> List[str]:
    cleaned = strip_code_and_quotes(text)
    if not cleaned:
        return []
    flags: List[str] = []

    # 1. Buzzwords: require >= 2 distinct hits
    hits = [w for w in BUZZWORDS if w in cleaned]
    if len(hits) >= 2:
        flags.append(f"黑话({'/'.join(hits[:2])})")

    # 2. Kowtow apologies
    if any(re.search(pat, cleaned) for pat in APOLOGY_PATTERNS):
        flags.append("空洞道歉")

    # 3. Translationese / symmetric binary sentences
    strong_hit = any(re.search(pat, cleaned) for pat in TRANSLATIONESE_STRONG)
    weak_hits = sum(1 for pat in TRANSLATIONESE_WEAK if re.search(pat, cleaned))
    if strong_hit or weak_hits >= 2:
        flags.append("翻译腔/对称句")

    # 4. Filler openers / closers
    if any(re.search(pat, cleaned) for pat in FILLER_PATTERNS):
        flags.append("废话套话")

    # 5. Forced outline in short reply
    if len(cleaned) < 260 and all(tok in cleaned for tok in ("首先", "其次", "最后")):
        flags.append("短回复硬凑大纲")

    return flags


def check_prev_turn_tone(payload: Dict[str, Any], state: Dict[str, Any]) -> str:
    transcript_path = str(payload.get("transcriptPath") or "")
    step_idx, content, prev_user_input = read_last_assistant_turn(transcript_path)
    if step_idx is None or step_idx == state.get("last_tone_step"):
        return ""
    state["last_tone_step"] = step_idx

    # Exempt when the prompt that produced this reply explicitly asked for AI-slop examples
    prompt_to_check = (prev_user_input or str(payload.get("lastUserInput") or "")).lower()
    if any(kw in prompt_to_check for kw in EXEMPT_USER_KEYWORDS):
        return ""

    flags = detect_ai_slop(content)
    if not flags:
        return ""
    return f"[文风纠偏] 上轮出现{','.join(flags[:2])}，本轮直白说人话，正常加粗、分点列举和书面语照留。"
