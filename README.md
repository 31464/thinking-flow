# Thinking Flow v5.1

快慢自适应思维内核直接常驻于全局 `GEMINI.md`（命中前缀缓存，本地与云端新会话第 0 秒自动生效，省去重活先读 `SKILL.md` 的往返），配套零误伤双轻钩子（`PreInvocation` 文风纠偏与显式强锁 + `Stop` 单次后置盲审兜底）。一套仓库同时适配 Windows 本机与 Linux 云端沙箱。

## 仓库结构（单一真源）

```text
thinking-flow/
├── GEMINI.md                          # 说人话底线 + 快慢自适应思维内核（唯一真源）
├── install.ps1                        # Windows 本地一键同步 GEMINI.md + 安装插件并跑测
├── install.sh                         # Linux / 云端 VM 一键安装（支持 --cloud）
└── .agents/plugins/thinking-flow/
    ├── plugin.json                    # v5.1.0 插件清单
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

## v5.1 主要改动与修复

1. **取消首轮反问甩锅，一步完成全套思考与盲审**：遇到条件不全的高代价决策或复杂任务时，由 AI 自己按关键约束分档推演、先查现网实证、拉 2–3 条跨机制路线做反方拆台，并经隔离上下文盲审（`Gemini Helium (XHigh)` 或真浏览器实测）修完硬伤后紧凑交付（仅在缺不可替代凭据/权限或涉及不可逆危险操作时简短追问）。
2. **堵住 `Stop` 钩子 `<2200` 字问句绕过漏洞**：显式强锁模式下，纯文本回复仅放行 `<600` 字的极短确认/缺凭据追问，凡 `>=600` 字（哪怕末尾带 `？`）未调用 `invoke_subagent` 一律兜底拦下补盲审。
3. **保留 v5 核心修复**：思维内核常驻 `GEMINI.md`；不因 `read_file(SKILL.md)` 误触发；要求 `invoke_subagent` 出现在最后一次非维护写入之后（`send_message` 不算盲审）；`common.py` 倍增分块倒序扫描（上限 16MB）；豁免 `ab-test/` 等自维护测试目录；只在插件目录保留唯一一份 `hooks.json`。

## Windows 本地安装与校验

```powershell
powershell -ExecutionPolicy Bypass -File 'd:\appout\angrivaty\think\thinking-flow\install.ps1'
```

安装脚本会同步 `GEMINI.md` 到 `%USERPROFILE%\.gemini\config\GEMINI.md`（原文件不同时自动备份为 `GEMINI.md.bak`），清理目标插件目录里除 `runtime/` 外的旧文件，安装 v5.1 插件并自动运行 `tests/run_tests.py`。

## 云端 VM / Linux 安装与更新

```bash
rm -rf /tmp/tf && git clone --depth 1 https://github.com/31464/thinking-flow.git /tmp/tf && bash /tmp/tf/install.sh --cloud && rm -rf /tmp/tf
```

`--cloud` 会同时把 `GEMINI.md` 同步到 `~/.gemini/config/GEMINI.md`（原文件不同时先备份为 `GEMINI.md.bak`），并把 `SKILL.md` 及 `scripts/` 暂存到 `~/.gemini/skills/thinking-flow/` 供云端跨会话同步。
