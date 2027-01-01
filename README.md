# Thinking Flow v6.0.0

极简路由常驻全局 `GEMINI.md`（日常问答/翻译/小改零延迟、零额外消耗、命中前缀缓存），重活按三轨轻量思维内核（`SKILL.md`）+ 确定性 Python 硬检（`tf_gate.py`）+ 并行隔离评审（Risk/Value、Code、浏览器实测 + 真图审稿）运行，配套零误伤双轻钩子（`PreInvocation` 文风纠偏与显式强锁 + `Stop` 单次后置评审兜底）。

## 仓库结构（单一真源，15 个干净文件）

```text
thinking-flow/
├── GEMINI.md                          # 说人话底线 + 极简快慢路由（常驻唯一真源）
├── install.ps1                        # Windows 本地一键同步 GEMINI.md + 安装插件并跑测
├── install.sh                         # Linux / 云端 VM 一键安装（支持 --cloud）
└── .agents/plugins/thinking-flow/
    ├── plugin.json                    # v6.0.0 插件清单
    ├── hooks.json                     # PreInvocation + Stop（零 PreToolUse，插件目录唯一一份）
    ├── skills/thinking-flow/SKILL.md  # 三轨轻内核 + 隔离评审短提示词 + 云端补钩子入口
    ├── scripts/
    │   ├── common.py                  # 倍增分块倒序扫描 transcript（上限 16MB）
    │   ├── tone_guard.py              # 轻量 AI 腔/黑话检测
    │   ├── tf_gate.py                 # 确定性硬检 CLI（check-decision / check-code / check-web）
    │   ├── pre_invocation_hook.py     # 文风检查 + 显式强锁指向 v6.0.0 三轨流程
    │   ├── stop_review_hook.py        # 仅强锁时生效；要求评审发生在最后一次写入之后
    │   └── bootstrap_cloud.py         # 云端 VM 自举脚本（兼容插件目录/技能目录）
    └── tests/run_tests.py             # 结构、文风、tf_gate、钩子端到端与云端自举回归测试
```

## v6.0.0 相对 v5.1 的核心升级

1. **瘦身 `GEMINI.md`，把重活移交三轨引擎**：全局只留说人话底线与客观快慢路由，避免长篇思维说教挤占上下文和角色污染。
2. **三轨分型，正文与元数据分离**：
   - `decision`（高代价商业/产品/架构决策）：`Anchor` 定标并回填补查 → 自然 Markdown `body.md`（目标 2,400–4,200 字，硬上限 4,800 可阅读字）+ 伴随 `meta.json` → `tf_gate.py check-decision` → 并行隔离 `Risk Critic` + `Value Critic`（治好单边盲审缩水成微利零工的毛病）。
   - `code`（跨文件排错/核心重构）：同上下文两拍 → `code_manifest.json` → `tf_gate.py check-code` → 隔离 `Code Critic`（核对直接调用方与真实测试输出）。
   - `web`（完整交互前端）：3 行定死视觉取舍 → `web_manifest.json` → `tf_gate.py check-web` → 宿主原生 `IsDaemon=true` 临时 `127.0.0.1` 服务 + `browser` 实测截图（检完即停）→ 隔离 `Screenshot Critic` 读真图。
3. **确定性硬检 `tf_gate.py`**：AST 安全验算、预算总和校验、出处格式与子集防绕过（拒绝假域名/缺条号法规/目录冒充文件，不误杀含“估算”的正式法规与文件）、可阅读字数硬上限（禁止 `--max-chars 0` 关闸）、`check-code` 不自锁工具名、`check-web` 忽略注释里的 `TODO`。
4. **防死循环与防摆烂双出口**：最多返工 1 轮（涉及机制/算式/合规边界变动必须双审重跑）；第 2 轮仍 `FAIL` 仅在物理/法律/数学硬矛盾时“诚实退出”，其余走“带风险敞口交付”（文首置顶标红未消解风险，原稿不二次润色）。
5. **嵌套子代理回退**：若当前环境不允许调内置 `research`，自动用 `define_subagent` 建只读 `blind_critic` 完成隔离评审（模型固定 `Gemini Helium (XHigh)`）。

## Windows 本地安装与校验

```powershell
powershell -ExecutionPolicy Bypass -File 'd:\appout\angrivaty\think\thinking-flow\install.ps1'
```

## 云端 VM / Linux 安装与更新

```bash
rm -rf /tmp/tf && git clone --depth 1 https://github.com/31464/thinking-flow.git /tmp/tf && bash /tmp/tf/install.sh --cloud && rm -rf /tmp/tf
```

`--cloud` 会同时把 `GEMINI.md` 同步到 `~/.gemini/config/GEMINI.md`（原文件不同时先备份为 `GEMINI.md.bak`），并把 `SKILL.md` 及包含 `tf_gate.py` 在内的全部 `scripts/` 暂存到 `~/.gemini/skills/thinking-flow/` 供云端跨会话自动同步。
