#!/usr/bin/env python3
"""Automated regression & latency test suite for thinking-flow hard gates."""

import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PLUGIN_DIR / "scripts"
CASES_FILE = Path(__file__).resolve().parent / "replay_cases.json"


def run_hook(script_name: str, payload: dict) -> tuple[dict, float]:
    t0 = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / script_name)],
        input=json.dumps(payload, ensure_ascii=False),
        text=True,
        capture_output=True,
        cwd=str(PLUGIN_DIR),
        timeout=5,
    )
    dt_ms = (time.perf_counter() - t0) * 1000.0
    assert proc.returncode == 0, f"{script_name} failed: {proc.stderr}"
    out = json.loads(proc.stdout) if proc.stdout.strip() else {}
    return out, dt_ms


def test_routing_cases() -> list[float]:
    data = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    latencies = []
    for case in data["routing_cases"]:
        tmp = Path(tempfile.mkdtemp(prefix="tf_route_"))
        try:
            flow_dir = tmp / "scratch" / "thinking_flow"
            flow_dir.mkdir(parents=True, exist_ok=True)
            if case.get("prev_state"):
                (flow_dir / "state.json").write_text(
                    json.dumps(case["prev_state"], ensure_ascii=False), encoding="utf-8"
                )
            out, ms = run_hook(
                "router.py",
                {
                    "conversationId": case["id"],
                    "artifactDirectoryPath": str(tmp),
                    "lastUserInput": case["input"],
                    "invocationNum": 0,
                },
            )
            latencies.append(ms)
            st = json.loads((flow_dir / "state.json").read_text(encoding="utf-8"))
            assert st["tier"] == case["expect_tier"], f"{case['id']}: tier {st['tier']} != {case['expect_tier']}"
            assert st["authorized"] == case["expect_authorized"], (
                f"{case['id']}: auth {st['authorized']} != {case['expect_authorized']}"
            )
            if "expect_pushback" in case:
                assert st["pushback"] == case["expect_pushback"], f"{case['id']}: pushback mismatch"
            if "expect_task_kind" in case:
                assert st["task_kind"] == case["expect_task_kind"], f"{case['id']}: task_kind mismatch"
            if "expect_escape" in case:
                assert st["escape_hatch"] == case["expect_escape"], f"{case['id']}: escape mismatch"
            if "expect_injection" in case:
                has_inj = bool(out.get("injectSteps"))
                assert has_inj == case["expect_injection"], f"{case['id']}: injection {has_inj} != {case['expect_injection']}"

            # Verify invocationNum > 0 returns empty {} (debounced!)
            out2, ms2 = run_hook(
                "router.py",
                {
                    "conversationId": case["id"],
                    "artifactDirectoryPath": str(tmp),
                    "lastUserInput": case["input"],
                    "invocationNum": 1,
                },
            )
            latencies.append(ms2)
            assert out2 == {}, f"{case['id']}: invocationNum=1 should return empty dict"
            print(f"  [PASS] {case['id']} ({ms:.1f}ms): {case['desc']}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return latencies


def test_hard_gates_end_to_end() -> list[float]:
    tmp = Path(tempfile.mkdtemp(prefix="tf_gates_"))
    latencies = []
    try:
        flow_dir = tmp / "scratch" / "thinking_flow"
        prompt = "帮我做一个面向独立开发者的个人主页单文件 HTML"

        # 1. Route L2 engineering
        _, ms = run_hook(
            "router.py",
            {
                "conversationId": "e2e_1",
                "artifactDirectoryPath": str(tmp),
                "lastUserInput": prompt,
                "invocationNum": 0,
            },
        )
        latencies.append(ms)

        # 2. Trying to write index.html immediately MUST be DENIED
        out, ms = run_hook(
            "gate.py",
            {
                "artifactDirectoryPath": str(tmp),
                "toolCall": {"name": "write_to_file", "args": {"TargetFile": "/tmp/index.html", "CodeContent": "<html/>"}},
            },
        )
        latencies.append(ms)
        assert out["decision"] == "deny", "Should block writing target before 01..04"
        print(f"  [PASS] gate_block_early_write ({ms:.1f}ms)")

        # 3. Trying to skip to 02-field.md before 01-anchor.md MUST be DENIED
        out, ms = run_hook(
            "gate.py",
            {
                "artifactDirectoryPath": str(tmp),
                "toolCall": {
                    "name": "write_to_file",
                    "args": {"TargetFile": str(flow_dir / "02-field.md"), "CodeContent": "## 已实测事实\n无\n## 未看到的空白\n无"},
                },
            },
        )
        latencies.append(ms)
        assert out["decision"] == "deny" and "保序闸" in out["reason"]
        print(f"  [PASS] gate_block_step_skip ({ms:.1f}ms)")

        # 4. Paraphrasing user prompt in 01-anchor.md MUST be DENIED
        out, ms = run_hook(
            "gate.py",
            {
                "artifactDirectoryPath": str(tmp),
                "toolCall": {
                    "name": "write_to_file",
                    "args": {
                        "TargetFile": str(flow_dir / "01-anchor.md"),
                        "CodeContent": "## 用户原话\n做一个网页\n## 真目标\n做个好看的主页\n## 未确认前提\n无",
                    },
                },
            },
        )
        latencies.append(ms)
        assert out["decision"] == "deny" and "逐字保留" in out["reason"]
        print(f"  [PASS] gate_block_paraphrase ({ms:.1f}ms)")

        # 5. Valid 01-anchor.md MUST be ALLOWED
        anchor_md = f"## 用户原话\n{prompt}\n## 真目标\n交付一个有独特辨识度的独立开发者单页主页\n## 未确认前提\n无"
        out, ms = run_hook(
            "gate.py",
            {
                "artifactDirectoryPath": str(tmp),
                "toolCall": {"name": "write_to_file", "args": {"TargetFile": str(flow_dir / "01-anchor.md"), "CodeContent": anchor_md}},
            },
        )
        latencies.append(ms)
        assert out["decision"] == "allow"
        (flow_dir / "01-anchor.md").write_text(anchor_md, encoding="utf-8")
        print(f"  [PASS] gate_allow_01_anchor ({ms:.1f}ms)")

        # 6. Fabricating unvisited URL in 02-field.md MUST be DENIED by evidence ledger
        bad_field = "## 已实测事实\n打开实测了 https://coolapk.com/reviews 发现大量差评\n## 未看到的空白\n无"
        out, ms = run_hook(
            "gate.py",
            {
                "artifactDirectoryPath": str(tmp),
                "toolCall": {"name": "write_to_file", "args": {"TargetFile": str(flow_dir / "02-field.md"), "CodeContent": bad_field}},
            },
        )
        latencies.append(ms)
        assert out["decision"] == "deny" and "证据账本" in out["reason"]
        print(f"  [PASS] gate_block_fabricated_url ({ms:.1f}ms)")

        # 7. Valid 02-field.md (no unvisited claims) ALLOWED
        good_field = "## 已实测事实\n从零新建单文件 HTML，无依赖现有仓库文件\n## 未看到的空白\n用户未提供真实项目名与邮箱，需用可替换占位"
        out, ms = run_hook(
            "gate.py",
            {
                "artifactDirectoryPath": str(tmp),
                "toolCall": {"name": "write_to_file", "args": {"TargetFile": str(flow_dir / "02-field.md"), "CodeContent": good_field}},
            },
        )
        latencies.append(ms)
        assert out["decision"] == "allow"
        (flow_dir / "02-field.md").write_text(good_field, encoding="utf-8")
        print(f"  [PASS] gate_allow_02_field ({ms:.1f}ms)")

        # 8. Fluff trade-off in 03-spine.md MUST be DENIED
        fluff_spine = "## 押注特质\n简洁专业现代感\n## 刻意放弃\n- 放弃低质量冗余设计\n- 放弃复杂差体验"
        out, ms = run_hook(
            "gate.py",
            {
                "artifactDirectoryPath": str(tmp),
                "toolCall": {"name": "write_to_file", "args": {"TargetFile": str(flow_dir / "03-spine.md"), "CodeContent": fluff_spine}},
            },
        )
        latencies.append(ms)
        assert out["decision"] == "deny" and "反敷衍" in out["reason"]
        print(f"  [PASS] gate_block_fluff_spine ({ms:.1f}ms)")

        # 9. Concrete trade-off in 03-spine.md ALLOWED
        good_spine = (
            "## 押注特质\n瑞士印刷索引风：纯米白纸底+墨黑高对比排版+单色朱红索引标，靠字体层级和项目数据表抓眼球\n"
            "## 刻意放弃\n"
            "- 刻意放弃深色霓虹渐变 Hero 背景与漂浮粒子动效\n"
            "- 刻意放弃三栏圆角毛玻璃卡片和虚构的客户评价墙"
        )
        out, ms = run_hook(
            "gate.py",
            {
                "artifactDirectoryPath": str(tmp),
                "toolCall": {"name": "write_to_file", "args": {"TargetFile": str(flow_dir / "03-spine.md"), "CodeContent": good_spine}},
            },
        )
        latencies.append(ms)
        assert out["decision"] == "allow"
        (flow_dir / "03-spine.md").write_text(good_spine, encoding="utf-8")
        print(f"  [PASS] gate_allow_03_spine ({ms:.1f}ms)")

        # 10. Blocking blackbox in 04-attack.md MUST block writing code or invoking subagents
        blocking_attack = (
            "## 致命反例\n"
            "- 大字号标题在 375px 手机屏幕可能折行挤爆首屏，需用 clamp() 自适应\n"
            "- 无真实头像图时留空像坏图，直接用排版编号替代图片框\n"
            "## 核心黑盒\n- 阻断级：缺少客户品牌色规范"
        )
        out, ms = run_hook(
            "gate.py",
            {
                "artifactDirectoryPath": str(tmp),
                "toolCall": {"name": "write_to_file", "args": {"TargetFile": str(flow_dir / "04-attack.md"), "CodeContent": blocking_attack}},
            },
        )
        latencies.append(ms)
        assert out["decision"] == "allow"
        (flow_dir / "04-attack.md").write_text(blocking_attack, encoding="utf-8")

        out, ms = run_hook(
            "gate.py",
            {
                "artifactDirectoryPath": str(tmp),
                "toolCall": {"name": "write_to_file", "args": {"TargetFile": "/tmp/index.html", "CodeContent": "<html/>"}},
            },
        )
        latencies.append(ms)
        assert out["decision"] == "deny" and "黑盒锁死" in out["reason"]
        print(f"  [PASS] gate_block_on_blocking_blackbox ({ms:.1f}ms)")

        # 11. Acceptable blackbox unlocks target HTML write
        clean_attack = blocking_attack.replace("阻断级：缺少客户品牌色规范", "可接受：项目名与邮箱使用清晰的独立开发者样例占位")
        (flow_dir / "04-attack.md").write_text(clean_attack, encoding="utf-8")
        out, ms = run_hook(
            "gate.py",
            {
                "artifactDirectoryPath": str(tmp),
                "toolCall": {"name": "write_to_file", "args": {"TargetFile": "/tmp/index.html", "CodeContent": "<html/>"}},
            },
        )
        latencies.append(ms)
        assert out["decision"] == "allow"
        print(f"  [PASS] gate_unlock_after_04 ({ms:.1f}ms)")

        # 12. Ledger logs browsed URL and allows verified citation
        _, ms = run_hook(
            "ledger.py",
            {
                "artifactDirectoryPath": str(tmp),
                "toolCall": {"name": "google:browse", "args": {"urls": ["https://www.1688.com"]}},
            },
        )
        latencies.append(ms)
        verified_field = "## 已实测事实\n打开实测了 https://www.1688.com 首页商机榜正常加载\n## 未看到的空白\n抖音与小红书后台需登录"
        out, ms = run_hook(
            "gate.py",
            {
                "artifactDirectoryPath": str(tmp),
                "toolCall": {"name": "write_to_file", "args": {"TargetFile": str(flow_dir / "02-field.md"), "CodeContent": verified_field}},
            },
        )
        latencies.append(ms)
        assert out["decision"] == "allow"
        print(f"  [PASS] ledger_verified_url_pass ({ms:.1f}ms)")

        # 13. L1 auto-escalation to L2 on 3rd file or invoke_subagent
        _, ms = run_hook(
            "router.py",
            {
                "conversationId": "l1_test",
                "artifactDirectoryPath": str(tmp),
                "lastUserInput": "把按钮颜色改一下",
                "invocationNum": 0,
            },
        )
        for idx in (1, 2):
            run_hook(
                "ledger.py",
                {
                    "artifactDirectoryPath": str(tmp),
                    "toolCall": {"name": "write_to_file", "args": {"TargetFile": f"/tmp/f{idx}.py"}},
                },
            )
        out, ms = run_hook(
            "gate.py",
            {
                "artifactDirectoryPath": str(tmp),
                "toolCall": {"name": "write_to_file", "args": {"TargetFile": "/tmp/f3.py", "CodeContent": "x=1"}},
            },
        )
        latencies.append(ms)
        assert out["decision"] == "deny" and "自动升档" in out["reason"]
        print(f"  [PASS] gate_L1_auto_escalate_to_L2 ({ms:.1f}ms)")

        # 14. L0 read-only diagnostic commands with 2>&1 / 2>/dev/null / echo MUST be ALLOWED,
        # while actual file redirect `echo hi > /tmp/x.txt` MUST be DENIED
        _, ms = run_hook(
            "router.py",
            {
                "conversationId": "l0_shell_test",
                "artifactDirectoryPath": str(tmp),
                "lastUserInput": "是吗",
                "invocationNum": 0,
            },
        )
        latencies.append(ms)
        for safe_cmd in (
            "ls -la /tmp 2>&1 || true",
            "find /tmp -name foo 2>/dev/null || true",
            "echo ok",
        ):
            out, ms = run_hook(
                "gate.py",
                {
                    "artifactDirectoryPath": str(tmp),
                    "toolCall": {"name": "run_command", "args": {"CommandLine": safe_cmd}},
                },
            )
            latencies.append(ms)
            assert out["decision"] == "allow", f"Should allow read-only command: {safe_cmd}"
        out, ms = run_hook(
            "gate.py",
            {
                "artifactDirectoryPath": str(tmp),
                "toolCall": {"name": "run_command", "args": {"CommandLine": "echo hi > /tmp/hack.txt"}},
            },
        )
        latencies.append(ms)
        assert out["decision"] == "deny", "Should deny actual file redirection in L0"
        print(f"  [PASS] gate_L0_readonly_redirects_and_block_write ({ms:.1f}ms)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return latencies


def main() -> None:
    print("Running routing replay cases...")
    l1 = test_routing_cases()
    print("\nRunning hard-gate end-to-end tests...")
    l2 = test_hard_gates_end_to_end()
    all_ms = l1 + l2
    avg_ms = sum(all_ms) / len(all_ms)
    max_ms = max(all_ms)
    print(f"\nALL {len(all_ms)} CHECKS PASSED | avg={avg_ms:.1f}ms | max={max_ms:.1f}ms")


if __name__ == "__main__":
    main()
