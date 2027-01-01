#!/usr/bin/env python3
"""Verification & latency test suite for Thinking Flow v5 plugin."""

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
    # 1. plugin.json validity, v5.0.0, and allowed top-level keys only
    plugin_json_path = PLUGIN_DIR / "plugin.json"
    assert plugin_json_path.is_file(), "Missing plugin.json"
    pj = json.loads(plugin_json_path.read_text(encoding="utf-8"))
    extra_keys = set(pj.keys()) - ALLOWED_PLUGIN_KEYS
    assert not extra_keys, f"Invalid top-level keys in plugin.json: {extra_keys}"
    assert pj.get("name") == "thinking-flow", f"Unexpected plugin name: {pj.get('name')}"
    assert pj.get("version") == "5.1.0", f"Expected version 5.1.0, got: {pj.get('version')}"
    pass_check("plugin_json_v5_valid_and_clean")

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

    # 4. SKILL.md exists and is the lean v5 explicit-lock entry
    skill_path = PLUGIN_DIR / "skills" / "thinking-flow" / "SKILL.md"
    assert skill_path.is_file(), f"Missing SKILL.md at {skill_path}"
    skill_text = skill_path.read_text(encoding="utf-8")
    assert skill_text.startswith("---"), "SKILL.md missing YAML frontmatter"
    assert "name: thinking-flow" in skill_text, "SKILL.md missing name: thinking-flow"
    for token in (
        "GEMINI.md",
        "/thinking-flow",
        "Gemini Helium (XHigh)",
        "browser",
        "127.0.0.1",
    ):
        assert token in skill_text, f"SKILL.md missing required token: {token}"
    for old_token in ("轨道 A", "轨道 B", "轨道 C", "375px", "Toast"):
        assert old_token not in skill_text, f"SKILL.md should NOT contain hardcoded domain token: {old_token}"
    pass_check("skill_md_lean_v5_entry")

    # 5. GEMINI.md check (when present in installed or repo layout)
    gemini_path = _find_gemini_md()
    assert gemini_path is not None, f"GEMINI.md not found near {PLUGIN_DIR}"
    gemini_text = gemini_path.read_text(encoding="utf-8")
    for token in (
        "【快慢自适应思维流】",
        "自己扛起全套思考",
        "禁反问甩锅",
        "跨机制",
        "127.0.0.1",
        "Gemini Helium (XHigh)",
        "最多 5 条",
    ):
        assert token in gemini_text, f"GEMINI.md missing required token: {token}"
    assert "必须按 thinking-flow 技能完成" not in gemini_text, (
        "GEMINI.md should NOT contain obsolete redirect to thinking-flow skill"
    )
    assert "第一轮只给千字内" not in gemini_text, (
        "GEMINI.md should NOT contain obsolete Turn-1 stop-and-ask rule"
    )
    pass_check("gemini_md_v5_kernel_valid")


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
        assert pj1.get("version") == "5.1.0", f"Expected 5.1.0, got {pj1.get('version')}"
        hk1 = json.loads((dest1 / "hooks.json").read_text(encoding="utf-8"))
        assert "PreInvocation" in hk1["thinking-flow"] and "Stop" in hk1["thinking-flow"]
        assert "PreToolUse" not in hk1["thinking-flow"]
        assert (dest1 / "skills" / "thinking-flow" / "SKILL.md").is_file()
        assert (skill_dir / "SKILL.md").is_file()
        assert (skill_dir / "scripts" / "bootstrap_cloud.py").is_file()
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
        for fn in ("common.py", "tone_guard.py", "pre_invocation_hook.py", "stop_review_hook.py"):
            assert (dest2 / "scripts" / fn).is_file(), f"Missing {fn} in bootstrapped dest2"
        pass_check("bootstrap_from_synced_skill_layout")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> None:
    print("Running Thinking Flow v5 structure checks...")
    test_plugin_structure()
    print("\nRunning tone_guard unit tests...")
    test_tone_guard_unit()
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
