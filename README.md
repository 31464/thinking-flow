# Thinking Flow v4

通用四步思维流与落地链独立盲审协议，配套不拦写代码的双轻钩子（`PreInvocation` 轻唤醒与文风纠偏 + `Stop` 单次防跳盲审兜底）。一套仓库同时适配 Windows 本机与 Linux 云端沙箱。

## 仓库结构（单一真源）

```text
thinking-flow/
├── GEMINI.md                          # 5 行常驻底线模板（与本机/云端保持一致）
├── install.ps1                        # Windows 本地一键安装并跑测
├── install.sh                         # Linux / 云端 VM 一键安装（支持 --cloud）
└── .agents/plugins/thinking-flow/
    ├── plugin.json                    # v4.0.0 插件清单
    ├── hooks.json                     # PreInvocation + Stop（零 PreToolUse）
    ├── skills/thinking-flow/SKILL.md  # 通用四步思维流 + 落地链盲审协议
    ├── scripts/
    │   ├── common.py
    │   ├── tone_guard.py
    │   ├── pre_invocation_hook.py
    │   ├── stop_review_hook.py
    │   └── bootstrap_cloud.py         # 云端 VM 自举脚本（兼容插件目录/技能目录）
    └── tests/run_tests.py             # 31 项回归测试
```

## Windows 本地安装与校验

```powershell
powershell -ExecutionPolicy Bypass -File 'd:\appout\angrivaty\think\thinking-flow\install.ps1'
```

安装脚本会清理目标目录里除了 `runtime/` 之外的旧文件，同步 v4 插件并自动运行 `tests/run_tests.py`。本地只装插件版，不额外写重复的 `~/.gemini/skills/thinking-flow`。

## 云端 VM / Linux 安装与自举

1. **有仓库或拉取最新仓库（推荐）**：
   ```bash
   git clone --depth 1 https://github.com/31464/thinking-flow.git /tmp/tf && bash /tmp/tf/install.sh --cloud
   ```
   `--cloud` 会同时把 `GEMINI.md` 同步到 `~/.gemini/config/GEMINI.md`（若原文件不同先备份为 `GEMINI.md.bak`），并把 `SKILL.md` 及 `scripts/` 暂存到 `~/.gemini/skills/thinking-flow/` 供云端跨会话同步验证。
2. **空白云端会话自举**（若云端同步了 `~/.gemini/skills/thinking-flow/scripts/`）：
   ```bash
   python3 ~/.gemini/skills/thinking-flow/scripts/bootstrap_cloud.py
   ```
3. **云端两项实测验证命令**：
   - 检查同步清单是否包含 `scripts/`：`cat ~/.skills-sync-manifest.json 2>/dev/null || find ~ -maxdepth 3 -name '.skills-sync-manifest.json'`
   - 装完后发一句消息测试钩子是否当场触发：查看 `scratch/thinking_flow/state.json` 是否出现 `flow_turn_step` 并更新时间戳。
