#!/usr/bin/env python3
"""Verification & latency test suite for Thinking Flow v6.2.0 plugin."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

EXPECTED_VERSION = "6.2.0"
PLUGIN_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PLUGIN_DIR / "scripts"
ALLOWED_PLUGIN_KEYS = {
    "name",
    "description",
    "logo",
    "suggestedPrompts",
    "displayName",
    "version",
    "author",
    "homepage",
    "repository",
    "disabled",
}

PASSED_COUNT = 0


def pass_check(label: str) -> None:
    global PASSED_COUNT
    PASSED_COUNT += 1
    print(f"  [PASS] {label}")


def run_hook(script_name: str, payload: dict) -> tuple[dict, float]:
    t0 = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", str(SCRIPTS_DIR / script_name)],
        input=json.dumps(payload, ensure_ascii=False),
        text=True,
        encoding="utf-8",
        capture_output=True,
        cwd=str(PLUGIN_DIR),
        timeout=5,
    )
    dt_ms = (time.perf_counter() - t0) * 1000.0
    assert proc.returncode == 0, f"{script_name} failed: {proc.stderr}"
    out = json.loads(proc.stdout) if proc.stdout.strip() else {}
    return out, dt_ms


def write_jsonl(path: Path, entries: list[dict]) -> None:
    path.write_text(
        "\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n",
        encoding="utf-8",
    )


def _find_gemini_md() -> Path | None:
    candidates = (
        PLUGIN_DIR.parent.parent / "GEMINI.md",
        PLUGIN_DIR.parent.parent.parent / "GEMINI.md",
        Path.home() / ".gemini" / "config" / "GEMINI.md",
    )
    for c in candidates:
        if c.is_file():
            return c
    return None


def _find_repo_root() -> Path | None:
    cand = PLUGIN_DIR.parent.parent.parent
    if (cand / "install.sh").is_file() and (cand / "install.ps1").is_file():
        return cand
    return None


def test_plugin_structure() -> None:
    # 1. plugin.json validity, v6.2.0, and allowed top-level keys only
    plugin_json_path = PLUGIN_DIR / "plugin.json"
    assert plugin_json_path.is_file(), "Missing plugin.json"
    pj = json.loads(plugin_json_path.read_text(encoding="utf-8"))
    extra_keys = set(pj.keys()) - ALLOWED_PLUGIN_KEYS
    assert not extra_keys, f"Invalid top-level keys in plugin.json: {extra_keys}"
    assert pj.get("name") == "thinking-flow", f"Unexpected plugin name: {pj.get('name')}"
    assert pj.get("version") == EXPECTED_VERSION, f"Expected version {EXPECTED_VERSION}, got: {pj.get('version')}"
    pass_check("plugin_json_v62_valid_and_clean")

    # 2. hooks.json has PreInvocation + Stop with -X utf8, NO PreToolUse / PostToolUse
    hooks_path = PLUGIN_DIR / "hooks.json"
    assert hooks_path.is_file(), "Missing hooks.json"
    hooks = json.loads(hooks_path.read_text(encoding="utf-8"))
    assert hooks, "hooks.json must not be empty"
    for group_name, cfg in hooks.items():
        assert "PreInvocation" in cfg, f"{group_name} missing PreInvocation"
        assert "Stop" in cfg, f"{group_name} missing Stop"
        assert "PreToolUse" not in cfg, f"{group_name} must NOT contain PreToolUse"
        assert "PostToolUse" not in cfg, f"{group_name} must NOT contain PostToolUse"
        for hook_group in ("PreInvocation", "Stop"):
            for item in cfg[hook_group]:
                assert "-X utf8" in item.get("command", ""), f"{hook_group} command missing -X utf8: {item}"
    pass_check("hooks_json_preinvocation_and_stop_only")

    # 3. Obsolete files are gone
    obsolete = [
        PLUGIN_DIR / "rules" / "AGENTS.md",
        PLUGIN_DIR / "scripts" / "gate.py",
        PLUGIN_DIR / "scripts" / "ledger.py",
        PLUGIN_DIR / "scripts" / "router.py",
        PLUGIN_DIR / "scripts" / "tone_guard_hook.py",
    ]
    for p in obsolete:
        assert not p.exists(), f"Obsolete file should be removed: {p}"
    pass_check("obsolete_files_removed")

    # 4. SKILL.md exists, is deduplicated v6.2.0 three-track kernel, and passes tone_guard
    skill_path = PLUGIN_DIR / "skills" / "thinking-flow" / "SKILL.md"
    assert skill_path.is_file(), f"Missing SKILL.md at {skill_path}"
    skill_text = skill_path.read_text(encoding="utf-8")
    assert skill_text.startswith("---"), "SKILL.md missing YAML frontmatter"
    assert "name: thinking-flow" in skill_text, "SKILL.md missing name: thinking-flow"
    assert len(skill_text.encode("utf-8")) <= 10500, f"SKILL.md too large ({len(skill_text.encode('utf-8'))}B)"
    for token in (
        f"v{EXPECTED_VERSION}",
        "GEMINI.md",
        "/thinking-flow",
        "decision",
        "code",
        "web",
        "tf_gate.py",
        "decision.json",
        "Gemini Helium (XHigh)",
        "browser",
        "127.0.0.1",
        "IsDaemon",
        "blind_critic",
        "bootstrap_cloud.py",
        "decision_mode",
        "candidate_pool",
        "landscape_sources",
        "constraint_sources",
        "无预设宽扫",
        "--workspace",
        "无浏览器",
        "view_file",
    ):
        assert token in skill_text, f"SKILL.md missing required token: {token}"
    for old_token in (
        "轨道 A",
        "轨道 B",
        "轨道 C",
        "375px",
        "Toast",
        "赛道",
        "税法文号",
        "微利零工",
        "低时薪零工",
        "14–21 天",
        "平台抽成",
        "税率",
        "已下线型号",
        "转化率",
        "保底高回报",
        "本金/工时",
        "anchor.json",
        "meta.json",
        "code_manifest.json",
        "web_manifest.json",
        "check-code",
        "check-web",
        "2,400–4,200",
    ):
        assert old_token not in skill_text, f"SKILL.md should NOT contain obsolete/domain-biased token: {old_token}"

    sys.path.insert(0, str(SCRIPTS_DIR))
    import tone_guard

    skill_slop = tone_guard.detect_ai_slop(skill_text)
    assert not skill_slop, f"SKILL.md should have zero AI slop hits, got: {skill_slop}"
    pass_check("skill_md_v62_three_track_clean")

    # 4b. Version consistency across scripts & repo installers
    for py_name in ("common.py", "tf_gate.py", "bootstrap_cloud.py"):
        src_txt = (SCRIPTS_DIR / py_name).read_text(encoding="utf-8")
        assert f'VERSION = "{EXPECTED_VERSION}"' in src_txt, f"{py_name} VERSION mismatch"
    for py_name in ("tone_guard.py", "pre_invocation_hook.py", "stop_review_hook.py"):
        src_txt = (SCRIPTS_DIR / py_name).read_text(encoding="utf-8")
        assert f"v{EXPECTED_VERSION}" in src_txt, f"{py_name} docstring missing v{EXPECTED_VERSION}"
        assert "v6.0.0" not in src_txt and "v6.1.0" not in src_txt, f"{py_name} contains stale version string"
    repo_root = _find_repo_root()
    if repo_root is not None:
        for installer in ("install.sh", "install.ps1"):
            inst_txt = (repo_root / installer).read_text(encoding="utf-8")
            assert EXPECTED_VERSION in inst_txt, f"{installer} missing version {EXPECTED_VERSION}"
            assert "6.0.0" not in inst_txt and "6.1.0" not in inst_txt, f"{installer} contains stale version string"
    pass_check("version_consistency_v62")

    # 5. GEMINI.md check (lean routing kernel)
    gemini_path = _find_gemini_md()
    assert gemini_path is not None, f"GEMINI.md not found near {PLUGIN_DIR}"
    gemini_text = gemini_path.read_text(encoding="utf-8")
    for token in (
        "【流程路由】",
        "默认快答",
        "严禁读 `SKILL.md`",
        "decision",
        "code",
        "web",
        "thinking-flow",
    ):
        assert token in gemini_text, f"GEMINI.md missing required token: {token}"
    for old_token in ("【快慢自适应思维流】", "必须按 thinking-flow 技能完成", "第一轮只给千字内", "最多 5 条"):
        assert old_token not in gemini_text, (
            f"GEMINI.md should NOT contain obsolete v4/v5 token: {old_token}"
        )
    pass_check("gemini_md_v62_lean_router_valid")


def test_tone_guard_unit() -> None:
    sys.path.insert(0, str(SCRIPTS_DIR))
    import tone_guard

    tp_cases = [
        ("buzzwords", "这个产品必须打穿价值闭环，建立私域触达和产品矩阵，实现深度赋能。"),
        ("apology", "非常抱歉给您带来困扰，这确实是我的疏忽，对此我深表歉意，确保不再犯类似错误。"),
        ("filler_redis", "这两种方案各有优劣，具体选型取决于您的业务规模。综上所述建议您聚焦核心场景做减法。"),
        ("translationese_strong", "这不仅是一次代码重构，更是对整个研发体系的彻底重塑。"),
        ("forced_outline", "首先你要检查配置，其次重启服务，最后验证日志。"),
    ]
    for name, txt in tp_cases:
        flags = tone_guard.detect_ai_slop(txt)
        assert flags, f"tone_guard missed true positive {name}: {txt}"
        pass_check(f"tone_tp_{name}: {flags}")

    fp_cases = [
        (
            "user_quoted_lru_redis",
            "本地内存缓存（如 LRU）\n优势：延迟极低、部署成本为零、无网络 IO 开销。\n劣势：存在数据一致性挑战，多节点部署时无法共享状态。",
        ),
        (
            "plain_prose",
            "只要你现在还是单台机器跑服务，直接用进程内内存缓存就够了，快、省事、少管一个组件。等哪天真要扩到多台机器再换 Redis。",
        ),
        (
            "blockquote_and_code",
            "这段分析很直白：\n> 非常抱歉给您带来困扰，我们要打穿价值闭环和产品矩阵。\n```text\n综上所述，这不仅是重构更是升华。\n```",
        ),
        (
            "inline_quoted_mention",
            "也删掉了 `AGENTS.md` 自己里的“切口”“一枪打穿”。",
        ),
        (
            "bold_and_bullets",
            "**核心改动**：\n- 修复了 Windows 路径匹配。\n- 保留正常的**加粗重点**和分点说明。",
        ),
    ]
    for name, txt in fp_cases:
        flags = tone_guard.detect_ai_slop(txt)
        assert not flags, f"tone_guard false positive on {name}: {flags}"
        pass_check(f"tone_fp_zero_{name}")

    # Regression: preceding user prompt asking for AI-slop examples exempts previous turn even when current turn says "继续",
    # and replies buried behind >40KB of tool output are still scanned.
    tmp = Path(tempfile.mkdtemp(prefix="tf_v62_tone_"))
    try:
        tp = tmp / "transcript.jsonl"
        write_jsonl(
            tp,
            [
                {"step_index": 1, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "请举例说明什么是AI味"},
                {"step_index": 2, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": "非常抱歉给您带来困扰，我们要打穿价值闭环和产品矩阵。"},
                {"step_index": 3, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "明白了，继续"},
            ],
        )
        st1 = {"last_tone_step": None}
        msg_exempt = tone_guard.check_prev_turn_tone({"transcriptPath": str(tp), "lastUserInput": "明白了，继续"}, st1)
        assert msg_exempt == "", f"Should exempt reply produced by AI-slop example prompt, got: {msg_exempt}"

        write_jsonl(
            tp,
            [
                {"step_index": 10, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "帮我改一下配置"},
                {"step_index": 11, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": "非常抱歉给您带来困扰，我们要打穿价值闭环和产品矩阵。"},
                {"step_index": 12, "source": "TOOL", "type": "GENERIC", "content": "z" * 45000},
                {"step_index": 13, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "继续"},
            ],
        )
        st2 = {"last_tone_step": None}
        msg_big = tone_guard.check_prev_turn_tone({"transcriptPath": str(tp), "lastUserInput": "继续"}, st2)
        assert "[文风纠偏]" in msg_big, f"Should catch slop reply beyond 32KB tail, got: {msg_big!r}"
        pass_check("tone_prev_turn_exemption_and_large_tail")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_pre_invocation_hook_e2e() -> list[float]:
    latencies: list[float] = []
    tmp = Path(tempfile.mkdtemp(prefix="tf_v62_pre_"))
    try:
        tp = tmp / "transcript.jsonl"
        state_file = tmp / "scratch" / "thinking_flow" / "state.json"

        # 1. Clean transcript -> {}
        entries = [
            {
                "step_index": 3,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "content": "本地内存缓存（如 LRU）\n优势：延迟极低、部署成本为零。\n劣势：多节点无法共享。",
            },
            {"step_index": 4, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "继续"},
        ]
        write_jsonl(tp, entries)
        out_clean, ms = run_hook(
            "pre_invocation_hook.py",
            {
                "conversationId": "v62_pre",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "继续",
                "invocationNum": 0,
            },
        )
        latencies.append(ms)
        assert out_clean == {}, f"Expected {{}} on clean turn, got: {out_clean}"
        pass_check(f"pre_clean_turn_empty ({ms:.1f}ms)")

        # 2. Slop transcript -> injects [文风纠偏]
        entries.extend(
            [
                {
                    "step_index": 7,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "content": "非常抱歉给您带来困扰，我们要打穿价值闭环并构建产品矩阵。",
                },
                {"step_index": 8, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "继续看下一步"},
            ]
        )
        write_jsonl(tp, entries)
        out_slop, ms = run_hook(
            "pre_invocation_hook.py",
            {
                "conversationId": "v62_pre",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "继续看下一步",
                "invocationNum": 0,
            },
        )
        latencies.append(ms)
        msg = out_slop.get("injectSteps", [{}])[0].get("systemMessage", {}).get("systemMessage", "")
        assert "[文风纠偏]" in msg, f"Expected [文风纠偏], got: {out_slop}"
        pass_check(f"pre_slop_turn_injected ({ms:.1f}ms)")

        # 3. Same step_index -> deduped, emits {}
        out_dedup, ms = run_hook(
            "pre_invocation_hook.py",
            {
                "conversationId": "v62_pre",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "再看看",
                "invocationNum": 0,
            },
        )
        latencies.append(ms)
        assert out_dedup == {}, f"Expected deduped {{}}, got: {out_dedup}"
        pass_check(f"pre_same_step_deduped ({ms:.1f}ms)")

        # 4. invocationNum == 1 -> immediately emits {}
        entries.append(
            {
                "step_index": 9,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "content": "综上所述，我们要打穿价值闭环并实现深度赋能。",
            }
        )
        write_jsonl(tp, entries)
        out_inv1, ms = run_hook(
            "pre_invocation_hook.py",
            {
                "conversationId": "v62_pre",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "走思维流，帮我重构",
                "invocationNum": 1,
            },
        )
        latencies.append(ms)
        assert out_inv1 == {}, f"Expected {{}} on invocationNum=1, got: {out_inv1}"
        pass_check(f"pre_invocation_num_1_skipped ({ms:.1f}ms)")

        # 5. Meta-questions mentioning 思维流 (including "开启思维流有什么好处？") -> NOT activated
        entries.extend(
            [
                {"step_index": 10, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": "好的，已经说明清楚。"},
                {"step_index": 11, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "我想了解怎么用，开启思维流有什么好处？"},
            ]
        )
        write_jsonl(tp, entries)
        for mq in ("再说那个思维流的，现在有什么用？", "我想了解怎么用，开启思维流有什么好处？"):
            out_meta, ms = run_hook(
                "pre_invocation_hook.py",
                {
                    "conversationId": "v62_pre",
                    "artifactDirectoryPath": str(tmp),
                    "transcriptPath": str(tp),
                    "lastUserInput": mq,
                    "invocationNum": 0,
                },
            )
            latencies.append(ms)
            assert out_meta == {}, f"Expected {{}} on meta-question '{mq}', got: {out_meta}"
        pass_check(f"pre_meta_questions_not_activated ({ms:.1f}ms)")

        # 6. Explicit & natural Chinese activations -> injects [思维流已强锁] with v6.2.0
        for step_no, phrase in (
            (12, "走思维流，帮我拆一下这个方案"),
            (13, "请走思维流帮我分析两种架构的区别"),
            (14, "帮我用思维流分析一下"),
            (15, "咱们走一遍思维流"),
            (16, "走个思维流看下"),
            (17, "/thinking-flow？"),
        ):
            entries.append({"step_index": step_no, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": phrase})
            write_jsonl(tp, entries)
            out_act, ms = run_hook(
                "pre_invocation_hook.py",
                {
                    "conversationId": "v62_pre",
                    "artifactDirectoryPath": str(tmp),
                    "transcriptPath": str(tp),
                    "lastUserInput": phrase,
                    "invocationNum": 0,
                },
            )
            latencies.append(ms)
            msg_act = out_act.get("injectSteps", [{}])[0].get("systemMessage", {}).get("systemMessage", "")
            assert "[思维流已强锁]" in msg_act and f"v{EXPECTED_VERSION}" in msg_act, f"Failed on '{phrase}': {out_act}"
            assert "读取并严格执行" not in msg_act, f"Should not force reading SKILL.md: {msg_act}"
            saved = json.loads(state_file.read_text(encoding="utf-8"))
            assert saved.get("flow_turn_step") == step_no, f"Expected flow_turn_step={step_no}, got: {saved}"
        pass_check(f"pre_natural_and_explicit_activations ({ms:.1f}ms)")

        # 7. Normal non-flow turn clears stale flow_turn_step
        entries.append({"step_index": 18, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "顺便问下今天天气"})
        write_jsonl(tp, entries)
        out_norm, ms = run_hook(
            "pre_invocation_hook.py",
            {
                "conversationId": "v62_pre",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "顺便问下今天天气",
                "invocationNum": 0,
            },
        )
        latencies.append(ms)
        assert out_norm == {}, f"Expected {{}} on normal turn, got: {out_norm}"
        assert json.loads(state_file.read_text(encoding="utf-8")).get("flow_turn_step") is None
        pass_check(f"pre_normal_turn_clears_stale_lock ({ms:.1f}ms)")

        # 8. Unflushed current USER_INPUT -> falls back to initialNumSteps - 1 (0-based)
        out_unflushed, ms = run_hook(
            "pre_invocation_hook.py",
            {
                "conversationId": "v62_pre",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "/thinking-flow 首轮未刷盘测试",
                "initialNumSteps": 20,
                "invocationNum": 0,
            },
        )
        latencies.append(ms)
        assert "[思维流已强锁]" in out_unflushed.get("injectSteps", [{}])[0].get("systemMessage", {}).get("systemMessage", "")
        saved_unflushed = json.loads(state_file.read_text(encoding="utf-8"))
        assert saved_unflushed.get("flow_turn_step") == 19, f"Expected initialNumSteps-1=19, got: {saved_unflushed}"
        pass_check(f"pre_unflushed_step_index_zero_based ({ms:.1f}ms)")

        # 8b. Short flushed previous USER_INPUT ("好" / "/thinking-flow") must NOT prefix-match longer unflushed turn
        for prev_step, prev_txt, curr_txt, init_n in (
            (19, "好", "好的，走思维流帮我分析架构", 25),
            (20, "/thinking-flow", "/thinking-flow 帮我重构支付", 26),
        ):
            entries.append({"step_index": prev_step, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": prev_txt})
            write_jsonl(tp, entries)
            out_pref, ms = run_hook(
                "pre_invocation_hook.py",
                {
                    "conversationId": "v62_pre",
                    "artifactDirectoryPath": str(tmp),
                    "transcriptPath": str(tp),
                    "lastUserInput": curr_txt,
                    "initialNumSteps": init_n,
                    "invocationNum": 0,
                },
            )
            latencies.append(ms)
            assert "[思维流已强锁]" in out_pref.get("injectSteps", [{}])[0].get("systemMessage", {}).get("systemMessage", "")
            saved_pref = json.loads(state_file.read_text(encoding="utf-8"))
            assert saved_pref.get("flow_turn_step") == init_n - 1, (
                f"Short prev '{prev_txt}' falsely matched '{curr_txt}': {saved_pref}"
            )
        pass_check(f"pre_short_prev_input_not_falsely_matched ({ms:.1f}ms)")

        # 9. Negated command -> clears flow_turn_step and emits {}
        entries.append({"step_index": 21, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "不用走思维流，直接帮我改"})
        write_jsonl(tp, entries)
        out_neg, ms = run_hook(
            "pre_invocation_hook.py",
            {
                "conversationId": "v62_pre",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "不用走思维流，直接帮我改",
                "invocationNum": 0,
            },
        )
        latencies.append(ms)
        assert out_neg == {}, f"Expected {{}} on negation, got: {out_neg}"
        assert json.loads(state_file.read_text(encoding="utf-8")).get("flow_turn_step") is None
        pass_check(f"pre_negated_not_activated_and_cleared ({ms:.1f}ms)")

        # 10. URL and file path containing /thinking-flow -> NOT activated
        url_input = "git clone https://github.com/31464/thinking-flow.git && ls ~/.gemini/skills/thinking-flow/SKILL.md"
        entries.append({"step_index": 22, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": url_input})
        write_jsonl(tp, entries)
        out_url, ms = run_hook(
            "pre_invocation_hook.py",
            {
                "conversationId": "v62_pre",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": url_input,
                "invocationNum": 0,
            },
        )
        latencies.append(ms)
        assert out_url == {}, f"Expected {{}} on URL/path mentioning /thinking-flow, got: {out_url}"
        pass_check(f"pre_url_and_path_not_activated ({ms:.1f}ms)")

        # 11. Standalone /thinking-flow slash command -> activated
        slash_input = "/thinking-flow 帮我分析这个方案"
        entries.append({"step_index": 23, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": slash_input})
        write_jsonl(tp, entries)
        out_slash, ms = run_hook(
            "pre_invocation_hook.py",
            {
                "conversationId": "v62_pre",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": slash_input,
                "invocationNum": 0,
            },
        )
        latencies.append(ms)
        msg_slash = out_slash.get("injectSteps", [{}])[0].get("systemMessage", {}).get("systemMessage", "")
        assert "[思维流已强锁]" in msg_slash, f"Expected [思维流已强锁] on slash command, got: {out_slash}"
        pass_check(f"pre_slash_command_activated ({ms:.1f}ms)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return latencies


def test_stop_review_hook_e2e() -> list[float]:
    latencies: list[float] = []
    tmp = Path(tempfile.mkdtemp(prefix="tf_v62_stop_"))
    try:
        tp = tmp / "transcript.jsonl"
        state_dir = tmp / "scratch" / "thinking_flow"
        state_dir.mkdir(parents=True, exist_ok=True)
        state_file = state_dir / "state.json"

        def set_flow_step(step: int | None) -> None:
            state_file.write_text(
                json.dumps({"last_tone_step": None, "flow_turn_step": step, "updated_at": 0}),
                encoding="utf-8",
            )

        def call_stop(last_input: str, **extra) -> tuple[dict, float]:
            payload = {
                "conversationId": "v62_stop",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": last_input,
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            }
            payload.update(extra)
            out, ms = run_hook("stop_review_hook.py", payload)
            latencies.append(ms)
            return out, ms

        long_answer = "实操方案正文。" * 240
        short_reply = "缺少你的 GitHub 仓库权限，请先在 Plugins -> GitHub 授权后再继续。"
        medium_question_answer = "方案对比与分析。" * 110 + "\n你更偏向哪一条路线？"

        # 1. Normal non-flow turn -> {}
        set_flow_step(None)
        write_jsonl(
            tp,
            [
                {"step_index": 1, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "解释下 LRU"},
                {"step_index": 2, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": long_answer},
            ],
        )
        out1, ms = call_stop("解释下 LRU")
        assert out1 == {}, f"Expected {{}} on non-flow turn, got: {out1}"
        pass_check(f"stop_non_flow_turn_allowed ({ms:.1f}ms)")

        # 2. Reading SKILL.md without explicit lock -> {}
        set_flow_step(None)
        write_jsonl(
            tp,
            [
                {"step_index": 5, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "看看当前规则"},
                {
                    "step_index": 6,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [
                        {
                            "name": "read_file",
                            "args": {"Path": r"C:\Users\Administrator\.gemini\config\plugins\thinking-flow\skills\thinking-flow\SKILL.md"},
                        }
                    ],
                },
                {"step_index": 7, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": long_answer},
            ],
        )
        out2, ms = call_stop("看看当前规则")
        assert out2 == {}, f"Expected {{}} when SKILL.md read without lock, got: {out2}"
        pass_check(f"stop_read_skill_md_without_lock_allowed ({ms:.1f}ms)")

        # 3. Active turn WITH non-browser invoke_subagent AFTER write_to_file (TargetFile) + post-review .url.json/walkthrough.md -> {}
        set_flow_step(10)
        write_jsonl(
            tp,
            [
                {"step_index": 10, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流重构登录"},
                {
                    "step_index": 11,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "write_to_file", "args": {"TargetFile": "/home/antigravity/app/login.py"}}],
                },
                {
                    "step_index": 12,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [
                        {
                            "name": "invoke_subagent",
                            "args": {"Subagents": [{"TypeName": "research", "Role": "Code Critic", "Model": "Gemini Helium (XHigh)"}]},
                        }
                    ],
                },
                {
                    "step_index": 13,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [
                        {"name": "write_to_file", "args": {"TargetFile": "/home/antigravity/.gemini/jetski/brain/conv1/walkthrough.md"}},
                        {"name": "write_to_file", "args": {"TargetFile": "/home/antigravity/.gemini/jetski/brain/conv1/PR.url.json"}},
                    ],
                },
                {"step_index": 14, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": "已改完并通过盲审。"},
            ],
        )
        out3, ms = call_stop("走思维流重构登录")
        assert out3 == {}, f"Expected {{}} after review + metadata artifact writes, got: {out3}"
        pass_check(f"stop_post_write_subagent_and_metadata_allowed ({ms:.1f}ms)")

        # 4. Active turn WITH replace_file_content(TargetFile) WITHOUT post-write review -> continue
        set_flow_step(15)
        write_jsonl(
            tp,
            [
                {"step_index": 15, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流重构登录"},
                {
                    "step_index": 16,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "replace_file_content", "args": {"TargetFile": "/home/antigravity/app/login.py"}}],
                },
                {"step_index": 17, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": "改好了。"},
            ],
        )
        out4a, ms = call_stop("走思维流重构登录")
        assert out4a.get("decision") == "continue", f"Expected continue for replace_file_content without review, got: {out4a}"
        pass_check(f"stop_replace_file_content_bounced ({ms:.1f}ms)")

        # 5. Orchestrator exit_plan_mode at start of turn followed by deliverable write -> MUST bounce!
        set_flow_step(18)
        write_jsonl(
            tp,
            [
                {"step_index": 18, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流重构登录"},
                {
                    "step_index": 19,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "exit_plan_mode", "args": {"plan": "step 1"}}],
                },
                {
                    "step_index": 20,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "write_to_file", "args": {"TargetFile": "/home/antigravity/app/login.py"}}],
                },
                {"step_index": 21, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": "已改完。"},
            ],
        )
        out_orch, ms = call_stop("走思维流重构登录")
        assert out_orch.get("decision") == "continue", f"Expected continue after exit_plan_mode + write, got: {out_orch}"
        pass_check(f"stop_orchestrator_exit_plan_mode_not_bypassed ({ms:.1f}ms)")

        # 6. Terminal ask_question pause -> allowed
        set_flow_step(22)
        write_jsonl(
            tp,
            [
                {"step_index": 22, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流删库"},
                {
                    "step_index": 23,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "ask_question", "args": {"questions": []}}],
                },
            ],
        )
        out_pause, ms = call_stop("走思维流删库")
        assert out_pause == {}, f"Expected {{}} when terminal tool is ask_question, got: {out_pause}"
        pass_check(f"stop_terminal_pause_tool_allowed ({ms:.1f}ms)")

        # 6b. exit_plan_mode followed by substantial (>=600 chars) unreviewed text with NO writes -> MUST bounce!
        set_flow_step(220)
        write_jsonl(
            tp,
            [
                {"step_index": 220, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流做选型"},
                {
                    "step_index": 221,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "exit_plan_mode", "args": {"plan": "plan"}}],
                },
                {"step_index": 222, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": long_answer},
            ],
        )
        out_pause_long, ms = call_stop("走思维流做选型")
        assert out_pause_long.get("decision") == "continue", (
            f"Expected continue when exit_plan_mode followed by unreviewed long text, got: {out_pause_long}"
        )
        pass_check(f"stop_exit_plan_mode_with_long_text_bounced ({ms:.1f}ms)")

        # 6c. Writing only metadata (.url.json / brain task.md) + unreviewed long text -> MUST bounce!
        set_flow_step(225)
        write_jsonl(
            tp,
            [
                {"step_index": 225, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流给商业方案"},
                {
                    "step_index": 226,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [
                        {"name": "write_to_file", "args": {"TargetFile": "/home/antigravity/.gemini/jetski/brain/c1/task.md"}},
                        {"name": "write_to_file", "args": {"TargetFile": "/home/antigravity/.gemini/jetski/brain/c1/Ref.url.json"}},
                    ],
                },
                {"step_index": 227, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": long_answer},
            ],
        )
        out_meta_long, ms = call_stop("走思维流给商业方案")
        assert out_meta_long.get("decision") == "continue", (
            f"Metadata-only writes must NOT bypass long-text review check: {out_meta_long}"
        )
        # Also verify lowercase 'subagents' batch key works
        write_jsonl(
            tp,
            [
                {"step_index": 225, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流给商业方案"},
                {
                    "step_index": 226,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "invoke_subagent", "args": {"subagents": [{"type_name": "research"}]}}],
                },
                {"step_index": 227, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": long_answer},
            ],
        )
        out_lc, ms = call_stop("走思维流给商业方案")
        assert out_lc == {}, f"Lowercase subagents review should pass, got: {out_lc}"
        pass_check(f"stop_metadata_only_bounced_and_lowercase_subagents ({ms:.1f}ms)")

        # 7. Web track calling ONLY browser subagent after writing HTML (no Screenshot Critic) -> MUST bounce!
        set_flow_step(24)
        write_jsonl(
            tp,
            [
                {"step_index": 24, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流做作品集"},
                {
                    "step_index": 25,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "write_to_file", "args": {"TargetFile": "/home/antigravity/site/index.html"}}],
                },
                {
                    "step_index": 26,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [
                        {"name": "invoke_subagent", "args": {"Subagents": [{"TypeName": "browser", "Role": "Web Tester"}]}}
                    ],
                },
                {"step_index": 27, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": "页面做好了。"},
            ],
        )
        out_browser, ms = call_stop("走思维流做作品集")
        assert out_browser.get("decision") == "continue", f"Expected continue when only browser subagent ran, got: {out_browser}"
        pass_check(f"stop_browser_subagent_not_counted_as_review ({ms:.1f}ms)")

        # 8. Active turn WITH invoke_subagent BEFORE write_file -> continue
        set_flow_step(28)
        write_jsonl(
            tp,
            [
                {"step_index": 28, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流重构登录"},
                {
                    "step_index": 29,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "invoke_subagent", "args": {"Role": "Code Researcher", "TypeName": "research"}}],
                },
                {
                    "step_index": 30,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "write_file", "args": {"Path": r"d:\app\login.py"}}],
                },
                {"step_index": 31, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": "已改完。"},
            ],
        )
        out4, ms = call_stop("走思维流重构登录")
        assert out4.get("decision") == "continue", f"Expected continue for pre-write subagent, got: {out4}"
        pass_check(f"stop_active_with_pre_write_subagent_bounced ({ms:.1f}ms)")

        # 9. Active turn WITH send_message only -> continue
        set_flow_step(35)
        write_jsonl(
            tp,
            [
                {"step_index": 35, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流重构登录"},
                {
                    "step_index": 36,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "write_file", "args": {"Path": r"d:\app\login.py"}}],
                },
                {
                    "step_index": 37,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "send_message", "args": {"Recipient": "abc", "Message": "hi"}}],
                },
                {"step_index": 38, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": "已改完。"},
            ],
        )
        out5, ms = call_stop("走思维流重构登录")
        assert out5.get("decision") == "continue", f"Expected continue when only send_message called, got: {out5}"
        pass_check(f"stop_active_with_send_message_only_bounced ({ms:.1f}ms)")

        # 10. Active turn > 256KB -> still finds step 40 & bounces
        set_flow_step(40)
        write_jsonl(
            tp,
            [
                {"step_index": 40, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流做大文件"},
                {
                    "step_index": 41,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "write_file", "args": {"Path": r"d:\app\index.html"}}],
                    "content": "",
                },
                {"step_index": 42, "source": "TOOL", "type": "GENERIC", "content": "x" * 370000},
                {"step_index": 43, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": "已生成大页面。"},
            ],
        )
        out6, ms = call_stop("走思维流做大文件")
        assert out6.get("decision") == "continue", f"Expected continue on >256KB turn, got: {out6}"
        pass_check(f"stop_active_over_256kb_turn_bounced ({ms:.1f}ms)")

        # 11. Short reply (<600 chars) -> {}, >=600 chars with ？ -> bounce, long deliverable -> bounce
        set_flow_step(50)
        write_jsonl(
            tp,
            [
                {"step_index": 50, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流帮我提 PR"},
                {"step_index": 51, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": short_reply},
            ],
        )
        out7a, ms = call_stop("走思维流帮我提 PR")
        assert out7a == {}
        pass_check(f"stop_short_reply_allowed ({ms:.1f}ms)")

        set_flow_step(55)
        write_jsonl(
            tp,
            [
                {"step_index": 55, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流给方案"},
                {"step_index": 56, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": medium_question_answer},
            ],
        )
        out7b, ms = call_stop("走思维流给方案")
        assert out7b.get("decision") == "continue"
        pass_check(f"stop_medium_question_answer_bounced ({ms:.1f}ms)")

        set_flow_step(60)
        write_jsonl(
            tp,
            [
                {"step_index": 60, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流给完整方案"},
                {"step_index": 61, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": long_answer},
            ],
        )
        out8, ms = call_stop("走思维流给完整方案")
        assert out8.get("decision") == "continue"
        pass_check(f"stop_long_deliverable_bounced ({ms:.1f}ms)")

        # 12. Maintenance writes to thinking-flow / GEMINI.md / ab-test/ -> {}
        set_flow_step(70)
        write_jsonl(
            tp,
            [
                {"step_index": 70, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流更新插件"},
                {
                    "step_index": 71,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [
                        {"name": "edit_file", "args": {"Path": r"d:\appout\angrivaty\think\thinking-flow\GEMINI.md"}},
                        {"name": "write_file", "args": {"Path": r"d:\appout\angrivaty\think\ab-test\sample.html"}},
                    ],
                },
                {"step_index": 72, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": long_answer},
            ],
        )
        out9, ms = call_stop("走思维流更新插件")
        assert out9 == {}
        pass_check(f"stop_maintenance_ab_test_allowed ({ms:.1f}ms)")

        # 13. continuationActive, shared escape hatch ("不用思维流"), and USER_CANCELED -> {}
        set_flow_step(60)
        out10, ms = call_stop("走思维流给完整方案", continuationActive=True)
        assert out10 == {}
        pass_check(f"stop_continuation_active_allowed ({ms:.1f}ms)")

        write_jsonl(
            tp,
            [
                {"step_index": 60, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "给方案，不用思维流"},
                {"step_index": 61, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": long_answer},
            ],
        )
        out11, ms = call_stop("给方案，不用思维流")
        assert out11 == {}
        pass_check(f"stop_escape_hatch_allowed ({ms:.1f}ms)")

        out12, ms = call_stop("走思维流给完整方案", terminationReason="USER_CANCELED")
        assert out12 == {}
        pass_check(f"stop_non_normal_reason_allowed ({ms:.1f}ms)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return latencies


def test_bootstrap_cloud_e2e() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="tf_v62_cloud_"))
    try:
        bootstrap_script = SCRIPTS_DIR / "bootstrap_cloud.py"
        assert bootstrap_script.is_file(), f"Missing bootstrap_cloud.py at {bootstrap_script}"

        # 1. Bootstrap from plugin layout -> plugin dest + staged skill dir
        dest1 = tmp / "plugin1"
        skill_dir = tmp / "skill_stage"
        proc1 = subprocess.run(
            [
                sys.executable,
                "-X",
                "utf8",
                str(bootstrap_script),
                "--dest",
                str(dest1),
                "--skill-dir",
                str(skill_dir),
                "--skip-tests",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
        )
        assert proc1.returncode == 0, f"bootstrap plugin layout failed: {proc1.stderr} {proc1.stdout}"
        res1 = json.loads(proc1.stdout)
        assert res1.get("ok") is True and res1.get("layout") == "plugin", f"Unexpected output: {res1}"
        pj1 = json.loads((dest1 / "plugin.json").read_text(encoding="utf-8"))
        assert pj1.get("version") == EXPECTED_VERSION, f"Expected {EXPECTED_VERSION}, got {pj1.get('version')}"
        hk1 = json.loads((dest1 / "hooks.json").read_text(encoding="utf-8"))
        assert "-X utf8" in hk1["thinking-flow"]["PreInvocation"][0]["command"]
        assert (dest1 / "skills" / "thinking-flow" / "SKILL.md").is_file()
        assert (skill_dir / "SKILL.md").is_file()
        assert (skill_dir / "scripts" / "tf_gate.py").is_file()
        pass_check("bootstrap_from_plugin_layout")

        # 2. In-place bootstrap inside dest1 itself must NOT self-destruct!
        proc_inplace = subprocess.run(
            [
                sys.executable,
                "-X",
                "utf8",
                str(dest1 / "scripts" / "bootstrap_cloud.py"),
                "--dest",
                str(dest1),
                "--skip-tests",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
        )
        assert proc_inplace.returncode == 0, f"in-place bootstrap failed: {proc_inplace.stderr} {proc_inplace.stdout}"
        res_in = json.loads(proc_inplace.stdout)
        assert res_in.get("ok") is True and res_in.get("inPlace") is True, res_in
        assert (dest1 / "plugin.json").is_file() and (dest1 / "skills" / "thinking-flow" / "SKILL.md").is_file()
        assert (dest1 / "scripts" / "bootstrap_cloud.py").is_file()
        pass_check("bootstrap_in_place_no_self_destruct")

        # 3. Bootstrap purely from synced skill layout -> second plugin dest
        dest2 = tmp / "plugin2"
        proc2 = subprocess.run(
            [
                sys.executable,
                "-X",
                "utf8",
                str(skill_dir / "scripts" / "bootstrap_cloud.py"),
                "--dest",
                str(dest2),
                "--skip-tests",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
        )
        assert proc2.returncode == 0, f"bootstrap skill layout failed: {proc2.stderr} {proc2.stdout}"
        res2 = json.loads(proc2.stdout)
        assert res2.get("ok") is True and res2.get("layout") == "skill", f"Unexpected output: {res2}"
        for fn in ("common.py", "tone_guard.py", "tf_gate.py", "pre_invocation_hook.py", "stop_review_hook.py"):
            assert (dest2 / "scripts" / fn).is_file(), f"Missing {fn} in bootstrapped dest2"
        pass_check("bootstrap_from_synced_skill_layout")

        # 4. Plain `bash install.sh` (without --cloud) in a brand-new empty HOME must sync GEMINI.md and pass
        repo_root = _find_repo_root()
        if repo_root is not None and os.name != "nt":
            fresh_home = tmp / "fresh_home"
            fresh_home.mkdir()
            env = dict(os.environ)
            env["HOME"] = str(fresh_home)
            proc_sh = subprocess.run(
                ["bash", str(repo_root / "install.sh")],
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=20,
            )
            assert proc_sh.returncode == 0, f"fresh-HOME install.sh failed:\n{proc_sh.stdout}\n{proc_sh.stderr}"
            assert (fresh_home / ".gemini" / "config" / "GEMINI.md").is_file()
            assert (fresh_home / ".gemini" / "config" / "plugins" / "thinking-flow" / "plugin.json").is_file()
            pass_check("install_sh_fresh_home_without_cloud")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run_tf_gate(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(SCRIPTS_DIR / "tf_gate.py"), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_tf_gate_unit() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="tf_v62_gate_"))
    try:
        LAND_1 = "https://bench.example-tech.dev/2026-storage-report"
        LAND_2 = "https://postmortem.example-ops.dev/log-outage-case"
        CONS_1 = "https://docs.vendor-a.dev/pricing-limits"
        CONS_2 = "《数据安全法》第21条"

        def write_dec(pack: object, body: str) -> tuple[Path, Path]:
            dp, bp = tmp / "decision.json", tmp / "body.md"
            dp.write_text(json.dumps(pack, ensure_ascii=False), encoding="utf-8")
            bp.write_text(body, encoding="utf-8")
            return dp, bp

        def valid_open_pack(**overrides) -> dict:
            d = {
                "decision_mode": "open",
                "facts": [
                    {"kind": "landscape", "claim": "2026 基准对比压缩比", "source": LAND_1},
                    {"kind": "landscape", "claim": "生产故障复盘高基数索引瓶颈", "source": LAND_2},
                    {"kind": "constraint", "claim": "节点定价与配额限制", "source": CONS_1},
                    {"kind": "constraint", "claim": "安全留存要求", "source": CONS_2},
                ],
                "candidate_pool": [
                    {"name": "方案 Alpha", "status": "kept"},
                    {"name": "方案 Beta", "status": "kept"},
                    {"name": "方案 Gamma", "status": "rejected", "reason": "存储膨胀超预算"},
                    {"name": "方案 Delta", "status": "rejected", "reason": "缺少按小时聚合告警能力"},
                ],
                "routes": [
                    {
                        "name": "方案 alpha",
                        "landscape_sources": ["https://www.bench.example-tech.dev:443/2026-storage-report/"],
                        "constraint_sources": [CONS_1],
                    },
                    {
                        "name": "  方案 BETA  ",
                        "landscape_sources": [LAND_2],
                        "constraint_sources": ["《数据安全法》 第 21 条"],
                    },
                ],
                "equations": [{"label": "月增量容量", "expr": "500000000 * 1024 * 30 / 1e12", "claimed": 15.36}],
                "budget_items": [8000, 4000, 2500],
                "declared_budget_total": 14500,
            }
            d.update(overrides)
            return d

        good_body = (
            "# 两条机制不同的技术方案对比\n\n"
            "针对日增 5 亿条日志、保留 30 天、月预算 1.5 万元以内的约束，"
            "先比对当前年份压测报告与真实故障复盘，从 4 个具体候选中淘汰 2 个后保留两条独立机制方案。"
            "每条方案明确写清押注点、放弃的常规做法、量化估算与最小验证步骤，未测参数已标明待验。"
        )

        # 1. Valid open decision (4 candidates, normalized URL/www/port/regulation subset matching, long URLs)
        long_urls = "\n".join(f"- https://docs.vendor.dev/section-{i}/long-detail" for i in range(25))
        dp, bp = write_dec(valid_open_pack(), good_body + "\n\n" + long_urls)
        res = run_tf_gate("check-decision", "--decision", str(dp), "--body", str(bp))
        assert res.returncode == 0 and json.loads(res.stdout)["ok"], res.stdout + res.stderr
        pass_check("tf_gate_open_decision_normalized_valid")

        # 2. Valid closed single-source deep dive (omitted candidate_pool & omitted landscape_sources)
        closed_single = {
            "decision_mode": "closed",
            "facts": [{"kind": "constraint", "claim": "现行接口配额上限", "source": CONS_1}],
            "routes": [{"name": "单方案深挖", "constraint_sources": [CONS_1]}],
            "equations": [],
        }
        dp, bp = write_dec(closed_single, good_body)
        res = run_tf_gate("check-decision", "--decision", str(dp), "--body", str(bp))
        assert res.returncode == 0 and json.loads(res.stdout)["ok"], res.stdout + res.stderr
        pass_check("tf_gate_closed_single_source_valid")

        # 3. Closed mode still rejects cross-kind mixing & zero-source routes
        bad_closed = {
            "decision_mode": "closed",
            "facts": [{"kind": "constraint", "claim": "仅规则源", "source": CONS_1}],
            "routes": [
                {"name": "串类路线", "landscape_sources": [CONS_1], "constraint_sources": []},
                {"name": "空源路线", "landscape_sources": [], "constraint_sources": []},
            ],
            "equations": [],
        }
        dp, bp = write_dec(bad_closed, good_body)
        errs = json.loads(run_tf_gate("check-decision", "--decision", str(dp), "--body", str(bp)).stdout)["errors"]
        assert any("not in decision 'landscape' sources" in e for e in errs) and any("at least 1 valid source" in e for e in errs), errs
        pass_check("tf_gate_closed_reject_cross_kind_and_empty")

        # 4. Single comprehensive doc allowed in BOTH kinds in open mode when paired with distinct source
        comp = valid_open_pack(
            facts=[
                {"kind": "landscape", "claim": "总览页含压测数据", "source": CONS_1},
                {"kind": "landscape", "claim": "独立故障复盘", "source": LAND_2},
                {"kind": "constraint", "claim": "总览页含限额与定价", "source": CONS_1},
            ],
            routes=[
                {"name": "方案 Alpha", "landscape_sources": [CONS_1], "constraint_sources": [CONS_1]},
                {"name": "方案 Beta", "landscape_sources": [LAND_2], "constraint_sources": [CONS_1]},
            ],
        )
        dp, bp = write_dec(comp, good_body)
        assert run_tf_gate("check-decision", "--decision", str(dp), "--body", str(bp)).returncode == 0
        pass_check("tf_gate_comprehensive_doc_no_overwrite")

        # 5. Reject identical landscape vs constraint gamed via www/port/fragment/slash/scheme/case in open mode
        g_land = "https://www.Docs.Vendor.dev:443/page/"
        g_cons = "http://docs.vendor.dev/page#pricing"
        dp, bp = write_dec(
            valid_open_pack(
                facts=[
                    {"kind": "landscape", "claim": "c1", "source": g_land},
                    {"kind": "constraint", "claim": "c2", "source": g_cons},
                ],
                routes=[
                    {"name": "方案 Alpha", "landscape_sources": [g_land], "constraint_sources": [g_cons]},
                    {"name": "方案 Beta", "landscape_sources": [g_land], "constraint_sources": [g_cons]},
                ],
            ),
            good_body,
        )
        errs = json.loads(run_tf_gate("check-decision", "--decision", str(dp), "--body", str(bp)).stdout)["errors"]
        assert any("must not be identical" in e for e in errs), errs
        pass_check("tf_gate_reject_url_normalization_gaming")

        # 6. Reject bait-and-switch: kept names != routes names
        bad_routes = valid_open_pack()
        bad_routes["routes"][0]["name"] = "偷换的默认老套路"
        dp, bp = write_dec(bad_routes, good_body)
        errs = json.loads(run_tf_gate("check-decision", "--decision", str(dp), "--body", str(bp)).stdout)["errors"]
        assert any("must match decision.candidate_pool kept names" in e for e in errs), errs
        pass_check("tf_gate_reject_open_bait_and_switch")

        # 7. Reject candidate_pool violations (<4, <1 rejected, empty reason, duplicate name, invalid status)
        dp, bp = write_dec(valid_open_pack(candidate_pool=[{"name": "A", "status": "kept"}] * 3), good_body)
        errs3 = json.loads(run_tf_gate("check-decision", "--decision", str(dp), "--body", str(bp)).stdout)["errors"]
        assert any("at least 4 candidates" in e for e in errs3), errs3
        bad_pool_4 = [
            {"name": "方案 Alpha", "status": "kept"},
            {"name": "  方案 alpha ", "status": "kept"},
            {"name": "方案 Gamma", "status": "maybe", "reason": "x"},
            {"name": "方案 Delta", "status": "rejected", "reason": "   "},
        ]
        dp, bp = write_dec(valid_open_pack(candidate_pool=bad_pool_4), good_body)
        errs4 = json.loads(run_tf_gate("check-decision", "--decision", str(dp), "--body", str(bp)).stdout)["errors"]
        assert (
            any("duplicates candidate name" in e for e in errs4)
            and any("status must be 'kept' or 'rejected'" in e for e in errs4)
            and any("requires non-empty reason" in e for e in errs4)
            and any("at least 1 rejected candidate" in e for e in errs4)
        ), errs4
        pass_check("tf_gate_reject_candidate_pool_edge_cases")

        # 8. Inline Chinese URL must NOT swallow trailing Chinese prose in count_prose_chars!
        inline_cn = "据官网https://vendor.com/pricing，目前基础版定价为每年12000元且超过50万次调用后按阶梯收费。"
        sys.path.insert(0, str(SCRIPTS_DIR))
        import tf_gate

        cn_count = tf_gate.count_prose_chars(inline_cn)
        assert cn_count >= 35, f"Inline URL swallowed Chinese prose! counted only {cn_count}"
        dp, bp = write_dec(valid_open_pack(), "字" * 4800)
        assert run_tf_gate("check-decision", "--decision", str(dp), "--body", str(bp)).returncode == 0
        dp, bp = write_dec(valid_open_pack(), "字" * 4801)
        assert run_tf_gate("check-decision", "--decision", str(dp), "--body", str(bp)).returncode != 0
        assert run_tf_gate("check-decision", "--decision", str(dp), "--body", str(bp), "--max-chars", "0").returncode != 0
        dp, bp = write_dec(valid_open_pack(), "太短")
        assert run_tf_gate("check-decision", "--decision", str(dp), "--body", str(bp)).returncode != 0
        dp, bp = write_dec([], good_body)
        assert run_tf_gate("check-decision", "--decision", str(dp), "--body", str(bp)).returncode != 0
        pass_check("tf_gate_prose_bounds_and_chinese_inline_url")

        # 9. Source precision, relative path normalization, --workspace, whitespace URL & loopback rejection
        real_file = tmp / "成本估算表.txt"
        real_file.write_text("data", encoding="utf-8")
        ws_pack = {
            "decision_mode": "closed",
            "facts": [
                {"kind": "landscape", "claim": "法规含估算字样", "source": "《建设工程投资估算编审规程》第3条"},
                {"kind": "constraint", "claim": "相对路径文件", "source": "./成本估算表.txt"},
            ],
            "routes": [
                {
                    "name": "本地核算方案",
                    "landscape_sources": ["《建设工程投资估算编审规程》 第3条"],
                    "constraint_sources": ["成本估算表.txt"],
                }
            ],
            "equations": [],
        }
        dp, bp = write_dec(ws_pack, good_body)
        assert run_tf_gate("check-decision", "--decision", str(dp), "--body", str(bp), "--workspace", str(tmp)).returncode == 0

        bad_src_pack = {
            "decision_mode": "closed",
            "facts": [
                {"kind": "landscape", "claim": "假域名", "source": "https://example.com/fake"},
                {"kind": "landscape", "claim": "无TLD", "source": "https://a.b"},
                {"kind": "landscape", "claim": "含空格绕过", "source": "https://github.com 行业经验估算"},
                {"kind": "landscape", "claim": "环回地址", "source": "http://127.0.0.1:8080/test"},
                {"kind": "constraint", "claim": "法规缺条号", "source": "《随便写一个法规》"},
                {"kind": "constraint", "claim": "目录冒充文件", "source": str(tmp)},
                {"kind": "constraint", "claim": "水词", "source": "行业经验估算"},
            ],
            "routes": [{"name": "r", "constraint_sources": ["《随便写一个法规》"]}],
            "equations": [],
        }
        dp, bp = write_dec(bad_src_pack, good_body)
        serrs = json.loads(run_tf_gate("check-decision", "--decision", str(dp), "--body", str(bp)).stdout)["errors"]
        assert len([e for e in serrs if "invalid source" in e]) == 7, serrs
        pass_check("tf_gate_source_precision_whitespace_and_workspace")

        # 10. Math error, AST injection, complex/inf safety, orphan budget total, placeholders & decision.json leak
        bad_math = valid_open_pack(
            equations=[
                {"label": "算错", "expr": "1000 * 0.2 - 50", "claimed": 300},
                {"label": "注入", "expr": "__import__('os').system('echo pwn')", "claimed": 0},
                {"label": "复数", "expr": "(-1) ** 0.5", "claimed": 0},
                {"label": "溢出", "expr": "1e300 * 1e300", "claimed": 0},
            ],
            budget_items=None,
            declared_budget_total=5000,
        )
        dp, bp = write_dec(bad_math, good_body + "\nTODO 待补充 Risk Critic decision.json")
        res_m = run_tf_gate("check-decision", "--decision", str(dp), "--body", str(bp))
        assert res_m.returncode == 1, res_m.stderr
        merrs = json.loads(res_m.stdout)["errors"]
        assert (
            any("math mismatch" in e for e in merrs)
            and any("disallowed syntax node" in e for e in merrs)
            and any("non-finite or complex" in e for e in merrs)
            and any("requires non-empty decision.budget_items" in e for e in merrs)
            and any("TODO" in e for e in merrs)
            and any("Risk Critic" in e for e in merrs)
            and any("decision.json" in e for e in merrs)
        ), merrs
        pass_check("tf_gate_math_complex_budget_and_leaks")

        # 11. Removed check-code / check-web subcommands exit non-zero cleanly
        assert run_tf_gate("check-code", "--manifest", "x.json").returncode != 0
        assert run_tf_gate("check-web", "--manifest", "x.json").returncode != 0
        pass_check("tf_gate_code_web_subcommands_removed")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> None:
    print(f"Running Thinking Flow v{EXPECTED_VERSION} structure checks...")
    test_plugin_structure()
    print("\nRunning tone_guard unit tests...")
    test_tone_guard_unit()
    print("\nRunning tf_gate unit tests...")
    test_tf_gate_unit()
    print("\nRunning pre_invocation_hook e2e tests...")
    pre_lat = test_pre_invocation_hook_e2e()
    print("\nRunning stop_review_hook e2e tests...")
    stop_lat = test_stop_review_hook_e2e()
    print("\nRunning bootstrap_cloud e2e tests...")
    test_bootstrap_cloud_e2e()

    pre_avg, pre_max = sum(pre_lat) / len(pre_lat), max(pre_lat)
    stop_avg, stop_max = sum(stop_lat) / len(stop_lat), max(stop_lat)
    print(
        f"\nALL {PASSED_COUNT} CHECKS PASSED | pre avg={pre_avg:.1f}ms max={pre_max:.1f}ms"
        f" | stop avg={stop_avg:.1f}ms max={stop_max:.1f}ms"
    )


if __name__ == "__main__":
    main()
