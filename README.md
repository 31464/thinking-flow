# Thinking Flow v5

快慢自适应思维内核直接常驻于全局 `GEMINI.md`（命中前缀缓存，本地与云端新会话第 0 秒自动生效，省去重活先读 `SKILL.md` 的往返），配套零误伤双轻钩子（`PreInvocation` 文风纠偏与显式强锁 + `Stop` 单次后置盲审兜底）。一套仓库同时适配 Windows 本机与 Linux 云端沙箱。

## 仓库结构（单一真源）

```text
thinking-flow/
├── GEMINI.md                          # 说人话底线 + 快慢自适应思维内核（唯一真源）
├── install.ps1                        # Windows 本地一键同步 GEMINI.md + 安装插件并跑测
├── install.sh                         # Linux / 云端 VM 一键安装（支持 --cloud）
└── .agents/plugins/thinking-flow/
    ├── plugin.json                    # v5.0.0 插件清单
    ├── hooks.json                     # PreInvocation + Stop（零 PreToolUse，仅插件目录唯一一份）
    ├── skills/thinking-flow/SKILL.md  # 轻量 /thinking-flow 显式强锁与云端补钩子入口
    ├── scripts/
    │   ├── common.py                  # 分块倒序扫描 transcript，消除 256KB 截断
    │   ├── tone_guard.py
    │   ├── pre_invocation_hook.py     # 文风检查 + 显式强锁（不再引导重读 SKILL.md）
    │   ├── stop_review_hook.py        # 仅强锁时生效；要求 blind review 发生在最后一次写入之后
    │   └── bootstrap_cloud.py         # 云端 VM 自举脚本（兼容插件目录/技能目录）
    └── tests/run_tests.py             # 结构、文风、端到端与云端自举回归测试
```

## v5 主要改动与修复

1. **思维内核常驻 `GEMINI.md`**：日常问答、翻译、局部小改自动快答；高代价开放决策、复杂开发和完整成品交付无需手敲“走思维流”，直接从第 1 个思考 token 启动选型追问、反方拆台与隔离盲审（`SKILL.md` 退化为 `/thinking-flow` 显式强锁入口）。
2. **消除旧版 `Stop` 钩子的 3 个真 bug**：
   - 不再因 `read_file(SKILL.md)` 误判启用盲审；
   - 改为按时间顺序校验：`invoke_subagent` 必须出现在**最后一次非维护写入之后**（`send_message` 不算盲审）；
   - `common.py` 改为倍增分块倒序扫描（最高 16MB），避免单轮超 256KB 截丢 `USER_INPUT`；同时豁免 `ab-test/` 等自维护测试目录。
3. **单一 `hooks.json`**：只在 `~/.gemini/config/plugins/thinking-flow/hooks.json` 保留唯一一份，绝不在 `~/.gemini/config/hooks.json` 放重复配置导致双倍执行。

## Windows 本地安装与校验

```powershell
powershell -ExecutionPolicy Bypass -File 'd:\appout\angrivaty\think\thinking-flow\install.ps1'
```

安装脚本会同步 `GEMINI.md` 到 `%USERPROFILE%\.gemini\config\GEMINI.md`（原文件不同时自动备份为 `GEMINI.md.bak`），清理目标插件目录里除 `runtime/` 外的旧文件，安装 v5 插件并自动运行 `tests/run_tests.py`。

## 云端 VM / Linux 安装与更新

```bash
rm -rf /tmp/tf && git clone --depth 1 https://github.com/31464/thinking-flow.git /tmp/tf && bash /tmp/tf/install.sh --cloud && rm -rf /tmp/tf
```

`--cloud` 会同时把 `GEMINI.md` 同步到 `~/.gemini/config/GEMINI.md`（原文件不同时先备份为 `GEMINI.md.bak`），并把 `SKILL.md` 及 `scripts/` 暂存到 `~/.gemini/skills/thinking-flow/` 供云端跨会话同步。
