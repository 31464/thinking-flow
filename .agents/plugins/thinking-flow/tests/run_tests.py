#!/usr/bin/env python3
"""Verification & latency test suite for Thinking Flow v6.1.0 plugin."""

import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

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
    )
    for c in candidates:
        if c.is_file():
            return c
    return None


def test_plugin_structure() -> None:
    # 1. plugin.json validity, v6.1.0, and allowed top-level keys only
    plugin_json_path = PLUGIN_DIR / "plugin.json"
    assert plugin_json_path.is_file(), "Missing plugin.json"
    pj = json.loads(plugin_json_path.read_text(encoding="utf-8"))
    extra_keys = set(pj.keys()) - ALLOWED_PLUGIN_KEYS
    assert not extra_keys, f"Invalid top-level keys in plugin.json: {extra_keys}"
    assert pj.get("name") == "thinking-flow", f"Unexpected plugin name: {pj.get('name')}"
    assert pj.get("version") == "6.1.0", f"Expected version 6.1.0, got: {pj.get('version')}"
    pass_check("plugin_json_v6_valid_and_clean")

    # 2. hooks.json has PreInvocation + Stop, NO PreToolUse / PostToolUse
    hooks_path = PLUGIN_DIR / "hooks.json"
    assert hooks_path.is_file(), "Missing hooks.json"
    hooks = json.loads(hooks_path.read_text(encoding="utf-8"))
    assert hooks, "hooks.json must not be empty"
    for group_name, cfg in hooks.items():
        assert "PreInvocation" in cfg, f"{group_name} missing PreInvocation"
        assert "Stop" in cfg, f"{group_name} missing Stop"
        assert "PreToolUse" not in cfg, f"{group_name} must NOT contain PreToolUse"
        assert "PostToolUse" not in cfg, f"{group_name} must NOT contain PostToolUse"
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

    # 4. SKILL.md exists, is v6.0.0 three-track kernel, and passes tone_guard
    skill_path = PLUGIN_DIR / "skills" / "thinking-flow" / "SKILL.md"
    assert skill_path.is_file(), f"Missing SKILL.md at {skill_path}"
    skill_text = skill_path.read_text(encoding="utf-8")
    assert skill_text.startswith("---"), "SKILL.md missing YAML frontmatter"
    assert "name: thinking-flow" in skill_text, "SKILL.md missing name: thinking-flow"
    for token in (
        "GEMINI.md",
        "/thinking-flow",
        "decision",
        "code",
        "web",
        "tf_gate.py",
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
    ):
        assert old_token not in skill_text, f"SKILL.md should NOT contain hardcoded/domain-biased token: {old_token}"
    sys.path.insert(0, str(SCRIPTS_DIR))
    import tone_guard

    skill_slop = tone_guard.detect_ai_slop(skill_text)
    assert not skill_slop, f"SKILL.md should have zero AI slop hits, got: {skill_slop}"
    pass_check("skill_md_v6_three_track_clean")

    # 4b. tf_gate.py exists
    tf_gate_path = SCRIPTS_DIR / "tf_gate.py"
    assert tf_gate_path.is_file(), f"Missing tf_gate.py at {tf_gate_path}"
    pass_check("tf_gate_script_present")

    # 5. GEMINI.md check (lean v6 routing kernel)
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
    pass_check("gemini_md_v6_lean_router_valid")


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


def test_pre_invocation_hook_e2e() -> list[float]:
    latencies: list[float] = []
    tmp = Path(tempfile.mkdtemp(prefix="tf_v5_pre_"))
    try:
        tp = tmp / "transcript.jsonl"

        # 1. Clean transcript -> {}
        entries = [
            {
                "step_index": 3,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "content": "本地内存缓存（如 LRU）\n优势：延迟极低、部署成本为零。\n劣势：多节点无法共享。",
            },
            {
                "step_index": 4,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "content": "继续",
            },
        ]
        write_jsonl(tp, entries)
        out_clean, ms = run_hook(
            "pre_invocation_hook.py",
            {
                "conversationId": "v5_pre",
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
        entries.append(
            {
                "step_index": 7,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "content": "非常抱歉给您带来困扰，我们要打穿价值闭环并构建产品矩阵。",
            }
        )
        entries.append(
            {
                "step_index": 8,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "content": "继续看下一步",
            }
        )
        write_jsonl(tp, entries)
        out_slop, ms = run_hook(
            "pre_invocation_hook.py",
            {
                "conversationId": "v5_pre",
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
                "conversationId": "v5_pre",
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
                "conversationId": "v5_pre",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "走思维流，帮我重构",
                "invocationNum": 1,
            },
        )
        latencies.append(ms)
        assert out_inv1 == {}, f"Expected {{}} on invocationNum=1, got: {out_inv1}"
        pass_check(f"pre_invocation_num_1_skipped ({ms:.1f}ms)")

        # 5. Meta-question mentioning 思维流 -> NOT activated, emits {}
        entries.append(
            {
                "step_index": 10,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "content": "好的，已经说明清楚。",
            }
        )
        entries.append(
            {
                "step_index": 11,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "content": "再说那个思维流的，现在有什么用？",
            }
        )
        write_jsonl(tp, entries)
        out_meta, ms = run_hook(
            "pre_invocation_hook.py",
            {
                "conversationId": "v5_pre",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "再说那个思维流的，现在有什么用？",
                "invocationNum": 0,
            },
        )
        latencies.append(ms)
        assert out_meta == {}, f"Expected {{}} on meta-question, got: {out_meta}"
        pass_check(f"pre_meta_question_not_activated ({ms:.1f}ms)")

        # 6. Explicit activation -> injects [思维流已强锁] without forcing SKILL.md read
        entries.append(
            {
                "step_index": 12,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "content": "走思维流，帮我拆一下这个方案",
            }
        )
        write_jsonl(tp, entries)
        out_act, ms = run_hook(
            "pre_invocation_hook.py",
            {
                "conversationId": "v5_pre",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "走思维流，帮我拆一下这个方案",
                "invocationNum": 0,
            },
        )
        latencies.append(ms)
        msg_act = out_act.get("injectSteps", [{}])[0].get("systemMessage", {}).get("systemMessage", "")
        assert "[思维流已强锁]" in msg_act, f"Expected [思维流已强锁], got: {out_act}"
        assert "读取并严格执行" not in msg_act, f"Should not force reading SKILL.md: {msg_act}"
        state_file = tmp / "scratch" / "thinking_flow" / "state.json"
        saved = json.loads(state_file.read_text(encoding="utf-8"))
        assert saved.get("flow_turn_step") == 12, f"Expected flow_turn_step=12, got: {saved}"
        pass_check(f"pre_explicit_activation_and_state ({ms:.1f}ms)")

        # 7. Negated command -> clears flow_turn_step and emits {}
        entries.append(
            {
                "step_index": 13,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "content": "不用走思维流，直接帮我改",
            }
        )
        write_jsonl(tp, entries)
        out_neg, ms = run_hook(
            "pre_invocation_hook.py",
            {
                "conversationId": "v5_pre",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "不用走思维流，直接帮我改",
                "invocationNum": 0,
            },
        )
        latencies.append(ms)
        assert out_neg == {}, f"Expected {{}} on negation, got: {out_neg}"
        saved_after = json.loads(state_file.read_text(encoding="utf-8"))
        assert saved_after.get("flow_turn_step") is None, f"Expected cleared flow_turn_step, got: {saved_after}"
        pass_check(f"pre_negated_not_activated_and_cleared ({ms:.1f}ms)")

        # 8. URL and file path containing /thinking-flow -> NOT activated, emits {}
        url_input = "git clone https://github.com/31464/thinking-flow.git && ls ~/.gemini/skills/thinking-flow/SKILL.md"
        entries.append(
            {
                "step_index": 14,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "content": url_input,
            }
        )
        write_jsonl(tp, entries)
        out_url, ms = run_hook(
            "pre_invocation_hook.py",
            {
                "conversationId": "v5_pre",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": url_input,
                "invocationNum": 0,
            },
        )
        latencies.append(ms)
        assert out_url == {}, f"Expected {{}} on URL/path mentioning /thinking-flow, got: {out_url}"
        pass_check(f"pre_url_and_path_not_activated ({ms:.1f}ms)")

        # 9. Standalone /thinking-flow slash command -> activated
        slash_input = "/thinking-flow 帮我分析这个方案"
        entries.append(
            {
                "step_index": 15,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "content": slash_input,
            }
        )
        write_jsonl(tp, entries)
        out_slash, ms = run_hook(
            "pre_invocation_hook.py",
            {
                "conversationId": "v5_pre",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": slash_input,
                "invocationNum": 0,
            },
        )
        latencies.append(ms)
        msg_slash = out_slash.get("injectSteps", [{}])[0].get("systemMessage", {}).get("systemMessage", "")
        assert "[思维流已强锁]" in msg_slash, f"Expected [思维流已强锁] on slash command, got: {out_slash}"
        assert "读取并严格执行" not in msg_slash, f"Should not force reading SKILL.md: {msg_slash}"
        pass_check(f"pre_slash_command_activated ({ms:.1f}ms)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return latencies


def test_stop_review_hook_e2e() -> list[float]:
    latencies: list[float] = []
    tmp = Path(tempfile.mkdtemp(prefix="tf_v5_stop_"))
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

        long_answer = "实操方案正文。" * 240  # > 1,600 chars
        short_reply = "缺少你的 GitHub 仓库权限，请先在 Plugins -> GitHub 授权后再继续。"
        medium_question_answer = "方案对比与分析。" * 110 + "\n你更偏向哪一条路线？"  # ~900 chars ending with ？

        # 1. Normal non-flow turn -> {}
        set_flow_step(None)
        write_jsonl(
            tp,
            [
                {"step_index": 1, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "解释下 LRU"},
                {"step_index": 2, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": long_answer},
            ],
        )
        out1, ms = run_hook(
            "stop_review_hook.py",
            {
                "conversationId": "v5_stop",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "解释下 LRU",
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            },
        )
        latencies.append(ms)
        assert out1 == {}, f"Expected {{}} on non-flow turn, got: {out1}"
        pass_check(f"stop_non_flow_turn_allowed ({ms:.1f}ms)")

        # 2. Reading SKILL.md without explicit lock -> {} (regression for live false-trigger)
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
        out2, ms = run_hook(
            "stop_review_hook.py",
            {
                "conversationId": "v5_stop",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "看看当前规则",
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            },
        )
        latencies.append(ms)
        assert out2 == {}, f"Expected {{}} when SKILL.md read without lock, got: {out2}"
        pass_check(f"stop_read_skill_md_without_lock_allowed ({ms:.1f}ms)")

        # 3. Active turn WITH invoke_subagent AFTER write_file -> {}
        set_flow_step(10)
        write_jsonl(
            tp,
            [
                {"step_index": 10, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流重构登录"},
                {
                    "step_index": 11,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "write_file", "args": {"Path": r"d:\app\login.py"}}],
                },
                {
                    "step_index": 12,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [
                        {
                            "name": "invoke_subagent",
                            "args": {"Role": "Blind Critic", "Model": "Gemini Helium (XHigh)"},
                        }
                    ],
                },
                {"step_index": 13, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": "已改完并通过盲审。"},
            ],
        )
        out3, ms = run_hook(
            "stop_review_hook.py",
            {
                "conversationId": "v5_stop",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "走思维流重构登录",
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            },
        )
        latencies.append(ms)
        assert out3 == {}, f"Expected {{}} when invoke_subagent ran after write_file, got: {out3}"
        pass_check(f"stop_active_with_post_write_subagent_allowed ({ms:.1f}ms)")

        # 4. Active turn WITH invoke_subagent BEFORE write_file -> continue
        set_flow_step(20)
        write_jsonl(
            tp,
            [
                {"step_index": 20, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流重构登录"},
                {
                    "step_index": 21,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [
                        {
                            "name": "invoke_subagent",
                            "args": {"Role": "Code Researcher", "TypeName": "research"},
                        }
                    ],
                },
                {
                    "step_index": 22,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "write_file", "args": {"Path": r"d:\app\login.py"}}],
                },
                {"step_index": 23, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": "已改完。"},
            ],
        )
        out4, ms = run_hook(
            "stop_review_hook.py",
            {
                "conversationId": "v5_stop",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "走思维流重构登录",
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            },
        )
        latencies.append(ms)
        assert out4.get("decision") == "continue", f"Expected continue for pre-write subagent, got: {out4}"
        pass_check(f"stop_active_with_pre_write_subagent_bounced ({ms:.1f}ms)")

        # 5. Active turn WITH send_message only (NOT invoke_subagent) -> continue
        set_flow_step(30)
        write_jsonl(
            tp,
            [
                {"step_index": 30, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流重构登录"},
                {
                    "step_index": 31,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "write_file", "args": {"Path": r"d:\app\login.py"}}],
                },
                {
                    "step_index": 32,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "send_message", "args": {"Recipient": "abc", "Message": "hi"}}],
                },
                {"step_index": 33, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": "已改完。"},
            ],
        )
        out5, ms = run_hook(
            "stop_review_hook.py",
            {
                "conversationId": "v5_stop",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "走思维流重构登录",
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            },
        )
        latencies.append(ms)
        assert out5.get("decision") == "continue", f"Expected continue when only send_message called, got: {out5}"
        pass_check(f"stop_active_with_send_message_only_bounced ({ms:.1f}ms)")

        # 6. Active turn > 256KB (>350KB padding after USER_EXPLICIT) -> still finds step 40 & bounces
        set_flow_step(40)
        big_padding = "x" * 370000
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
                {"step_index": 42, "source": "TOOL", "type": "GENERIC", "content": big_padding},
                {"step_index": 43, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": "已生成大页面。"},
            ],
        )
        out6, ms = run_hook(
            "stop_review_hook.py",
            {
                "conversationId": "v5_stop",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "走思维流做大文件",
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            },
        )
        latencies.append(ms)
        assert out6.get("decision") == "continue", f"Expected continue on >256KB turn, got: {out6}"
        pass_check(f"stop_active_over_256kb_turn_bounced ({ms:.1f}ms)")

        # 7a. Active turn giving a genuinely short (<600 chars) credential/permission reply -> {}
        set_flow_step(50)
        write_jsonl(
            tp,
            [
                {"step_index": 50, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流帮我提 PR"},
                {"step_index": 51, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": short_reply},
            ],
        )
        out7a, ms = run_hook(
            "stop_review_hook.py",
            {
                "conversationId": "v5_stop",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "走思维流帮我提 PR",
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            },
        )
        latencies.append(ms)
        assert out7a == {}, f"Expected {{}} on short reply (<600 chars), got: {out7a}"
        pass_check(f"stop_short_reply_allowed ({ms:.1f}ms)")

        # 7b. Active turn giving ~900-char answer ending with ？ without invoke_subagent -> MUST bounce
        set_flow_step(55)
        write_jsonl(
            tp,
            [
                {"step_index": 55, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流给方案"},
                {"step_index": 56, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": medium_question_answer},
            ],
        )
        out7b, ms = run_hook(
            "stop_review_hook.py",
            {
                "conversationId": "v5_stop",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "走思维流给方案",
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            },
        )
        latencies.append(ms)
        assert out7b.get("decision") == "continue", (
            f"Expected continue on >=600-char reply ending with ？, got: {out7b}"
        )
        pass_check(f"stop_medium_question_answer_bounced ({ms:.1f}ms)")

        # 8. Active turn delivering full >=1200-char answer WITHOUT invoke_subagent -> continue
        set_flow_step(60)
        write_jsonl(
            tp,
            [
                {"step_index": 60, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "走思维流给完整方案"},
                {"step_index": 61, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": long_answer},
            ],
        )
        out8, ms = run_hook(
            "stop_review_hook.py",
            {
                "conversationId": "v5_stop",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "走思维流给完整方案",
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            },
        )
        latencies.append(ms)
        assert out8.get("decision") == "continue", f"Expected continue, got: {out8}"
        pass_check(f"stop_long_deliverable_bounced ({ms:.1f}ms)")

        # 9. Maintenance writes to thinking-flow / GEMINI.md / ab-test/ -> {}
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
        out9, ms = run_hook(
            "stop_review_hook.py",
            {
                "conversationId": "v5_stop",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "走思维流更新插件",
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            },
        )
        latencies.append(ms)
        assert out9 == {}, f"Expected {{}} on maintenance/ab-test writes, got: {out9}"
        pass_check(f"stop_maintenance_ab_test_allowed ({ms:.1f}ms)")

        # 10. Same turn with continuationActive=True -> {} (1-time hard cap)
        set_flow_step(60)
        out10, ms = run_hook(
            "stop_review_hook.py",
            {
                "conversationId": "v5_stop",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "走思维流给完整方案",
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": True,
            },
        )
        latencies.append(ms)
        assert out10 == {}, f"Expected {{}} when continuationActive=True, got: {out10}"
        pass_check(f"stop_continuation_active_allowed ({ms:.1f}ms)")

        # 11. Escape hatch "跳过盲审" -> {}
        set_flow_step(60)
        write_jsonl(
            tp,
            [
                {"step_index": 60, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "给方案，跳过盲审"},
                {"step_index": 61, "source": "MODEL", "type": "PLANNER_RESPONSE", "content": long_answer},
            ],
        )
        out11, ms = run_hook(
            "stop_review_hook.py",
            {
                "conversationId": "v5_stop",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "给方案，跳过盲审",
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            },
        )
        latencies.append(ms)
        assert out11 == {}, f"Expected {{}} on escape hatch, got: {out11}"
        pass_check(f"stop_escape_hatch_allowed ({ms:.1f}ms)")

        # 12. terminationReason != NO_TOOL_CALL -> {}
        out12, ms = run_hook(
            "stop_review_hook.py",
            {
                "conversationId": "v5_stop",
                "artifactDirectoryPath": str(tmp),
                "transcriptPath": str(tp),
                "lastUserInput": "走思维流给完整方案",
                "terminationReason": "USER_CANCELED",
                "continuationActive": False,
            },
        )
        latencies.append(ms)
        assert out12 == {}, f"Expected {{}} on USER_CANCELED, got: {out12}"
        pass_check(f"stop_non_normal_reason_allowed ({ms:.1f}ms)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return latencies


def test_bootstrap_cloud_e2e() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="tf_v5_cloud_"))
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
        assert pj1.get("version") == "6.1.0", f"Expected 6.1.0, got {pj1.get('version')}"
        hk1 = json.loads((dest1 / "hooks.json").read_text(encoding="utf-8"))
        assert "PreInvocation" in hk1["thinking-flow"] and "Stop" in hk1["thinking-flow"]
        assert "PreToolUse" not in hk1["thinking-flow"]
        assert (dest1 / "skills" / "thinking-flow" / "SKILL.md").is_file()
        assert (skill_dir / "SKILL.md").is_file()
        assert (skill_dir / "scripts" / "bootstrap_cloud.py").is_file()
        assert (skill_dir / "scripts" / "tf_gate.py").is_file()
        assert (skill_dir / "scripts" / "plugin.json").is_file()
        pass_check("bootstrap_from_plugin_layout")

        # 2. Bootstrap purely from synced skill layout -> second plugin dest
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
        assert (dest2 / "plugin.json").is_file()
        hk2 = json.loads((dest2 / "hooks.json").read_text(encoding="utf-8"))
        assert "PreInvocation" in hk2["thinking-flow"] and "Stop" in hk2["thinking-flow"]
        assert "PreToolUse" not in hk2["thinking-flow"]
        assert (dest2 / "skills" / "thinking-flow" / "SKILL.md").is_file()
        for fn in ("common.py", "tone_guard.py", "tf_gate.py", "pre_invocation_hook.py", "stop_review_hook.py"):
            assert (dest2 / "scripts" / fn).is_file(), f"Missing {fn} in bootstrapped dest2"
        pass_check("bootstrap_from_synced_skill_layout")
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
    tmp = Path(tempfile.mkdtemp(prefix="tf_v61_gate_"))
    try:
        LAND_1 = "https://bench.example-tech.dev/2026-storage-report"
        LAND_2 = "https://postmortem.example-ops.dev/log-outage-case"
        CONS_1 = "https://docs.vendor-a.dev/pricing-limits"
        CONS_2 = "《数据安全法》第21条"

        def write_dec(anchor: object, meta: object, body: str) -> tuple[Path, Path, Path]:
            ap, mp, bp = tmp / "anchor.json", tmp / "meta.json", tmp / "body.md"
            ap.write_text(json.dumps(anchor, ensure_ascii=False), encoding="utf-8")
            mp.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            bp.write_text(body, encoding="utf-8")
            return ap, mp, bp

        def valid_open_anchor(**overrides) -> dict:
            d = {
                "decision_mode": "open",
                "goal": "为日志平台选择高性价比方案",
                "scale_note": "日增 5 亿条日志，月预算 1.5 万元以内",
                "hard_limits": ["保留 30 天", "按 trace_id 秒查"],
                "tiered_assumptions": ["默认单地域部署"],
                "verified_facts": [
                    {"kind": "landscape", "claim": "2026 基准对比压缩比", "source": LAND_1},
                    {"kind": "landscape", "claim": "生产故障复盘高基数索引瓶颈", "source": LAND_2},
                    {"kind": "constraint", "claim": "节点定价与配额限制", "source": CONS_1},
                    {"kind": "constraint", "claim": "安全留存要求", "source": CONS_2},
                ],
                "candidate_pool": [
                    {"name": "方案 Alpha", "status": "kept", "basis": LAND_1},
                    {"name": "方案 Beta", "status": "kept", "basis": [LAND_1, LAND_2]},
                    {"name": "方案 Gamma", "status": "rejected", "reason": "存储膨胀超预算"},
                    {"name": "方案 Delta", "status": "rejected", "reason": "缺少按小时聚合告警能力"},
                    {"name": "方案 Epsilon", "status": "rejected", "reason": "已停止维护存在风险"},
                ],
                "unknowns": ["实际查询并发峰值"],
            }
            d.update(overrides)
            return d

        def valid_open_meta(**overrides) -> dict:
            d = {
                "routes": [
                    {
                        "name": "方案 alpha",
                        "mechanism": "列式压缩与物化视图",
                        "bet": "押注高压缩与聚合性能",
                        "sacrifice": "放弃零运维托管",
                        "landscape_sources": [LAND_1],
                        "constraint_sources": [CONS_1],
                    },
                    {
                        "name": "  方案 BETA  ",
                        "mechanism": "倒排索引与流式追加",
                        "bet": "押注全文检索低内存",
                        "sacrifice": "放弃复杂跨表 SQL",
                        "landscape_sources": [LAND_2],
                        "constraint_sources": [CONS_2],
                    },
                ],
                "equations": [{"label": "月增量容量", "expr": "500000000 * 1024 * 30 / 1e12", "claimed": 15.36}],
                "budget_items": [8000, 4000, 2500],
                "declared_budget_total": 14500,
                "unverified_gaps": ["压缩后磁盘 IO 实测"],
            }
            d.update(overrides)
            return d

        good_body = (
            "# 两条机制不同的技术方案对比\n\n"
            "针对日增 5 亿条日志、保留 30 天、月预算 1.5 万元以内的约束，"
            "先比对当前年份压测报告与真实故障复盘，从 5 个具体候选中淘汰 3 个后保留两条独立机制方案。"
            "每条方案明确写清押注点、放弃的常规做法、量化估算与最小验证步骤，未测参数已标明待验。"
        )

        # 1. Valid open decision with long URLs, str + list[str] basis, case-insensitive route matching
        long_urls = "\n".join(f"- https://docs.vendor.dev/section-{i}/long-detail" for i in range(25))
        ap, mp, bp = write_dec(valid_open_anchor(), valid_open_meta(), good_body + "\n\n" + long_urls)
        res = run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp))
        assert res.returncode == 0 and json.loads(res.stdout)["ok"], res.stdout + res.stderr
        pass_check("tf_gate_open_decision_valid")

        # 2. Valid closed decision: 2 routes, candidate_pool omitted
        closed_anchor = valid_open_anchor(decision_mode="closed")
        closed_anchor.pop("candidate_pool")
        ap, mp, bp = write_dec(closed_anchor, valid_open_meta(), good_body)
        res = run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp))
        assert res.returncode == 0 and json.loads(res.stdout)["ok"], res.stdout + res.stderr
        pass_check("tf_gate_closed_2_routes_pool_omitted")

        # 3. Valid closed deep-dive: 1 route, candidate_pool=[], equations=[], budget omitted
        closed_1_meta = {
            "routes": [valid_open_meta()["routes"][0]],
            "equations": [],
            "unverified_gaps": ["线上真实延迟"],
        }
        ap, mp, bp = write_dec(valid_open_anchor(decision_mode="closed", candidate_pool=[]), closed_1_meta, good_body)
        res = run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp))
        assert res.returncode == 0 and json.loads(res.stdout)["ok"], res.stdout + res.stderr
        pass_check("tf_gate_closed_1_route_no_math_no_budget")

        # 4. Single comprehensive doc allowed in BOTH kinds when paired with another distinct source
        comp_facts = [
            {"kind": "landscape", "claim": "总览页含压测数据", "source": CONS_1},
            {"kind": "landscape", "claim": "独立故障复盘", "source": LAND_2},
            {"kind": "constraint", "claim": "总览页含限额与定价", "source": CONS_1},
        ]
        comp_meta = valid_open_meta()
        comp_meta["routes"][0]["landscape_sources"] = [CONS_1]
        comp_meta["routes"][0]["constraint_sources"] = [CONS_1]
        comp_meta["routes"][1]["landscape_sources"] = [LAND_2]
        comp_meta["routes"][1]["constraint_sources"] = [CONS_1]
        ap, mp, bp = write_dec(
            valid_open_anchor(
                verified_facts=comp_facts,
                candidate_pool=[
                    {"name": "方案 Alpha", "status": "kept", "basis": CONS_1},
                    {"name": "方案 Beta", "status": "kept", "basis": LAND_2},
                    {"name": "方案 Gamma", "status": "rejected", "reason": "超成本"},
                    {"name": "方案 Delta", "status": "rejected", "reason": "缺功能"},
                    {"name": "方案 Epsilon", "status": "rejected", "reason": "停更"},
                ],
            ),
            comp_meta,
            good_body,
        )
        res = run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp))
        assert res.returncode == 0 and json.loads(res.stdout)["ok"], res.stdout + res.stderr
        pass_check("tf_gate_comprehensive_doc_no_overwrite")

        # 5. Reject identical landscape vs constraint sets gamed via fragment / slash / scheme / case
        g_land = "https://Docs.Vendor.dev/page/"
        g_cons = "http://docs.vendor.dev/page#pricing"
        ap, mp, bp = write_dec(
            valid_open_anchor(
                verified_facts=[
                    {"kind": "landscape", "claim": "c1", "source": g_land},
                    {"kind": "constraint", "claim": "c2", "source": g_cons},
                ],
                candidate_pool=[
                    {"name": "方案 Alpha", "status": "kept", "basis": g_land},
                    {"name": "方案 Beta", "status": "kept", "basis": g_land},
                    {"name": "方案 Gamma", "status": "rejected", "reason": "r1"},
                    {"name": "方案 Delta", "status": "rejected", "reason": "r2"},
                    {"name": "方案 Epsilon", "status": "rejected", "reason": "r3"},
                ],
            ),
            valid_open_meta(
                routes=[
                    {**valid_open_meta()["routes"][0], "landscape_sources": [g_land], "constraint_sources": [g_cons]},
                    {**valid_open_meta()["routes"][1], "landscape_sources": [g_land], "constraint_sources": [g_cons]},
                ]
            ),
            good_body,
        )
        errs = json.loads(run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp)).stdout)["errors"]
        assert any("must not be identical" in e for e in errs), errs
        pass_check("tf_gate_reject_url_normalization_gaming")

        # 6. Reject bait-and-switch: kept names != meta.routes names
        bad_meta = valid_open_meta()
        bad_meta["routes"][0]["name"] = "偷换的默认老套路"
        ap, mp, bp = write_dec(valid_open_anchor(), bad_meta, good_body)
        errs = json.loads(run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp)).stdout)["errors"]
        assert any("must match anchor.candidate_pool kept names" in e for e in errs), errs
        pass_check("tf_gate_reject_open_bait_and_switch")

        # 7. Reject candidate_pool violations (<5, <2 rejected, empty reason, dup case/ws, invalid status, wrong basis)
        bad_pool = [
            {"name": "A", "status": "kept", "basis": CONS_1},
            {"name": "  a ", "status": "maybe", "basis": LAND_1},
            {"name": "B", "status": "kept", "basis": 123},
            {"name": "C", "status": "rejected", "reason": "   "},
        ]
        ap, mp, bp = write_dec(valid_open_anchor(candidate_pool=bad_pool), valid_open_meta(), good_body)
        errs = json.loads(run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp)).stdout)["errors"]
        assert any("at least 5 candidates" in e for e in errs), errs
        bad_pool_5 = [
            {"name": "方案 Alpha", "status": "kept", "basis": CONS_1},
            {"name": "  方案 alpha ", "status": "kept", "basis": 123},
            {"name": "方案 Gamma", "status": "maybe", "reason": "x"},
            {"name": "方案 Delta", "status": "rejected", "reason": ""},
            {"name": "方案 Epsilon", "status": "rejected", "reason": "valid reason"},
        ]
        ap, mp, bp = write_dec(valid_open_anchor(candidate_pool=bad_pool_5), valid_open_meta(), good_body)
        errs = json.loads(run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp)).stdout)["errors"]
        assert (
            any("duplicates candidate name" in e for e in errs)
            and any("basis not in anchor 'landscape'" in e for e in errs)
            and any("basis must be a non-empty string or list" in e for e in errs)
            and any("status must be 'kept' or 'rejected'" in e for e in errs)
            and any("requires non-empty reason" in e for e in errs)
            and any("at least 2 rejected candidates" in e for e in errs)
        ), errs
        pass_check("tf_gate_reject_candidate_pool_edge_cases")

        # 8. Reject invalid decision_mode, uppercase kind, bare-string route sources, cross-kind ref
        bad_route_meta = valid_open_meta()
        bad_route_meta["routes"][0]["landscape_sources"] = LAND_1
        bad_route_meta["routes"][1]["landscape_sources"] = [CONS_1]
        bad_route_meta["routes"][1]["constraint_sources"] = [LAND_1]
        ap, mp, bp = write_dec(
            valid_open_anchor(
                decision_mode="hybrid",
                verified_facts=[
                    {"kind": "Landscape", "claim": "bad case", "source": LAND_1},
                    {"kind": "constraint", "claim": "ok", "source": CONS_1},
                ],
            ),
            bad_route_meta,
            good_body,
        )
        errs = json.loads(run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp)).stdout)["errors"]
        assert (
            any("anchor.decision_mode" in e for e in errs)
            and any("kind must be 'landscape' or 'constraint'" in e for e in errs)
            and any("landscape_sources must be a non-empty list" in e for e in errs)
            and any("not in anchor 'landscape' sources" in e for e in errs)
            and any("not in anchor 'constraint' sources" in e for e in errs)
        ), errs
        pass_check("tf_gate_reject_invalid_mode_kind_and_cross_kind")

        # 9. Prose length bounds & disable-via-zero rejection & root type
        ap, mp, bp = write_dec(valid_open_anchor(), valid_open_meta(), "字" * 4800)
        assert run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp)).returncode == 0
        ap, mp, bp = write_dec(valid_open_anchor(), valid_open_meta(), "字" * 4801)
        assert run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp)).returncode != 0
        assert run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp), "--max-chars", "0").returncode != 0
        ap, mp, bp = write_dec(valid_open_anchor(), valid_open_meta(), "太短")
        assert run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp)).returncode != 0
        ap, mp, bp = write_dec([], {}, good_body)
        assert run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp)).returncode != 0
        pass_check("tf_gate_prose_bounds_and_root_type")

        # 10. Source precision, --workspace & no false positives on 估算
        real_file = tmp / "成本估算表.txt"
        real_file.write_text("data", encoding="utf-8")
        ws_anchor = valid_open_anchor(
            decision_mode="closed",
            verified_facts=[
                {"kind": "landscape", "claim": "法规含估算字样", "source": "《建设工程投资估算编审规程》第3条"},
                {"kind": "constraint", "claim": "相对路径文件", "source": "成本估算表.txt"},
            ],
        )
        ws_anchor.pop("candidate_pool")
        ws_meta = valid_open_meta(
            routes=[
                {**valid_open_meta()["routes"][0], "landscape_sources": ["《建设工程投资估算编审规程》第3条"], "constraint_sources": ["成本估算表.txt"]},
                {**valid_open_meta()["routes"][1], "landscape_sources": ["《建设工程投资估算编审规程》第3条"], "constraint_sources": ["成本估算表.txt"]},
            ]
        )
        ap, mp, bp = write_dec(ws_anchor, ws_meta, good_body)
        assert run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp), "--workspace", str(tmp)).returncode == 0
        bad_src_anchor = valid_open_anchor(
            decision_mode="closed",
            verified_facts=[
                {"kind": "landscape", "claim": "假域名", "source": "https://example.com/fake"},
                {"kind": "landscape", "claim": "无TLD", "source": "https://a.b"},
                {"kind": "constraint", "claim": "法规缺条号", "source": "《随便写一个法规》"},
                {"kind": "constraint", "claim": "目录冒充文件", "source": str(tmp)},
                {"kind": "constraint", "claim": "水词", "source": "行业经验估算"},
            ],
        )
        ap, mp, bp = write_dec(bad_src_anchor, ws_meta, good_body)
        serrs = json.loads(run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp)).stdout)["errors"]
        assert len([e for e in serrs if "invalid source" in e]) == 5, serrs
        pass_check("tf_gate_source_precision_and_workspace")

        # 11. AST math error, injection, budget mismatch, placeholders & meta leaks
        ap, mp, bp = write_dec(
            valid_open_anchor(),
            valid_open_meta(
                equations=[
                    {"label": "算错", "expr": "1000 * 0.2 - 50", "claimed": 300},
                    {"label": "注入", "expr": "__import__('os').system('echo pwn')", "claimed": 0},
                ],
                budget_items=[1000, 2000],
                declared_budget_total=5000,
            ),
            good_body + "\nTODO 待补充 Risk Critic anchor.json",
        )
        merrs = json.loads(run_tf_gate("check-decision", "--anchor", str(ap), "--meta", str(mp), "--body", str(bp)).stdout)["errors"]
        assert (
            any("math mismatch" in e for e in merrs)
            and any("disallowed syntax node" in e for e in merrs)
            and any("budget total mismatch" in e for e in merrs)
            and any("TODO" in e for e in merrs)
            and any("Risk Critic" in e for e in merrs)
            and any("anchor.json" in e for e in merrs)
        ), merrs
        pass_check("tf_gate_math_injection_and_leaks")

        # 12. check-code non-self-locking & check-web comment-safe placeholders
        src = tmp / "tf_gate.py"
        src.write_text("# loads meta.json and anchor.json\ndef f(): return 1\n", encoding="utf-8")
        cmp = tmp / "code_manifest.json"
        cmp.write_text(json.dumps({"changed_files": [str(src)], "tradeoff_summary": "修复校验逻辑", "verify_cmds": [{"cmd": "pytest", "exit_code": 0}]}, ensure_ascii=False), encoding="utf-8")
        assert run_tf_gate("check-code", "--manifest", str(cmp)).returncode == 0
        cmp.write_text("[]", encoding="utf-8")
        assert run_tf_gate("check-code", "--manifest", str(cmp)).returncode != 0
        html = tmp / "index.html"
        html.write_text("<!doctype html><html><body><!-- TODO ok --><script>// TODO ok\n</script><h1>Lin Zhou</h1><p>资料待补充</p></body></html>", encoding="utf-8")
        wmp = tmp / "web_manifest.json"
        wmp.write_text(json.dumps({"entry_file": str(html), "changed_files": [str(html)], "style_bet": "暗房接触印相风", "rejected_cliches": ["紫色渐变 Hero", "三栏毛玻璃卡片"], "build_cmd_exit_code": 0}, ensure_ascii=False), encoding="utf-8")
        assert run_tf_gate("check-web", "--manifest", str(wmp)).returncode == 0
        html.write_text("<html><body>TODO Lorem ipsum https://example.com/a.jpg</body></html>", encoding="utf-8")
        werrs = json.loads(run_tf_gate("check-web", "--manifest", str(wmp)).stdout)["errors"]
        assert any("Lorem ipsum" in e for e in werrs) and any("example.com" in e for e in werrs) and any("TODO" in e for e in werrs)
        pass_check("tf_gate_code_and_web_checks")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> None:
    print("Running Thinking Flow v6.1.0 structure checks...")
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
