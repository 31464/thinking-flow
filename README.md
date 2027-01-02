# Thinking Flow v6.2.0

极简路由常驻全局 `GEMINI.md`（日常问答/翻译/小改零延迟、零额外消耗、命中前缀缓存），重活按三轨轻量思维内核（`SKILL.md`）+ `decision` 确定性精简硬检（`tf_gate.py`）+ `code`/`web` 实测真图直审与隔离盲审运行，配套零误伤双轻钩子（`PreInvocation` 文风纠偏与显式强锁 + `Stop` 单次后置评审兜底）。

## 仓库结构（单一真源，15 个干净文件）

```text
thinking-flow/
├── GEMINI.md                          # 说人话底线 + 极简快慢路由（常驻唯一真源）
├── install.ps1                        # Windows 本地一键同步 GEMINI.md + 安装插件并跑测
├── install.sh                         # Linux / 云端 VM 一键安装（支持 --cloud，并自动同步已有技能镜像）
└── .agents/plugins/thinking-flow/
    ├── plugin.json                    # v6.2.0 插件清单
    ├── hooks.json                     # PreInvocation + Stop（零 PreToolUse，-X utf8）
    ├── skills/thinking-flow/SKILL.md  # 去重精简三轨轻内核 + 隔离评审短提示词 + 云端补钩子入口
    ├── scripts/
    │   ├── common.py                  # 倍增分块倒序扫描 transcript + 共享版本号与逃生词
    │   ├── tone_guard.py              # 轻量 AI 腔/黑话检测（倍增尾扫 + 上轮输入精确豁免）
    │   ├── tf_gate.py                 # decision 轨确定性硬检 CLI（check-decision）
    │   ├── pre_invocation_hook.py     # 文风检查 + 自然中文触发/元问题隔离 + 显式强锁
    │   ├── stop_review_hook.py        # 仅强锁时生效；全写文件工具兼容 + 排除 browser 顶替 + 末步暂停豁免
    │   └── bootstrap_cloud.py         # 云端 VM 自举脚本（兼容插件/技能目录，原地防自毁）
    └── tests/run_tests.py             # 结构、文风、tf_gate、钩子端到端与云端自举回归测试
```

## v6.2.0 核心机制

1. **瘦身 `GEMINI.md`，把重活移交三轨引擎**：全局只留说人话底线与客观快慢路由，日常快答零开销。
2. **去重瘦身三轨流程，砍掉形式主义账本**：
   - `decision`（高代价商业/产品/职业/架构选型与开放决策）：
     - `open` 模式两批查实（第 1a 拍无预设宽扫 ≥ 3 视角 → 第 1b 拍定向查坑并锁定 ≥ 4 候选、淘汰 ≥ 1、保留 2–3 条独立路线 → 第 2 批并发深查保留路线的现行硬约束）；`closed` 模式跳过宽扫与候选池，单批并发同时查实给定选项的现状踩坑与硬约束；
     - 查完后**一次性落盘** `decision.json`（只留 5 项机器校验骨架，砍掉 9 个表单废话字段与重复 `basis`）+ `body.md`（写透即止，无字数下限，纯正文硬上限 4,800 字）→ `tf_gate.py check-decision` → 并行隔离 `Risk Critic`（含算式与预算核对）+ `Value Critic`（默认固定 `Gemini Helium (XHigh)`，宿主报不支持时回退继承最强可用模型并注明）。
   - `code`（跨文件排错/核心重构）：零 manifest、零 `tf_gate.py`；定根因改代码并实跑测试命令 → 隔离 `Code Critic`（核对直接调用方与真实测试输出）。
   - `web`（完整交互前端）：零 manifest、零 `tf_gate.py`；2–3 行定视觉取舍 → 写代码并构建 → 宿主原生 `IsDaemon=true` 临时 `127.0.0.1` 服务 + `browser` 实测截图（检完即停；无浏览器环境降级只读审查并声明）→ 隔离 `Screenshot Critic`。
3. **精简且更稳的 `tf_gate.py`**：仅保留 `check-decision`，支持 URL（去 `www.`/默认端口/锚点/尾部斜杠）、法规空白与文件路径归一化匹配，修复中文紧跟行内 URL 吞字数、含空格假 URL 与复数/溢出算式异常；`open` 严卡双类来源非重合与防偷换候选，`closed` 放宽为至少 1 条有效出处且允许单边缺省。
4. **防死循环与防摆烂双出口**：双 `PASS` 原稿直出不再润色；最多返工 1 轮（涉及机制/算式/合规边界变动必须双审重跑）；第 2 轮仍 `FAIL` 仅在物理/法律/数学硬矛盾时“诚实退出”，其余走“带风险敞口交付”。
5. **更牢的双轻钩子**：修复 Orchestrator `exit_plan_mode` 整轮绕过、`browser` 子代理顶替审稿、多写文件工具名（`write_to_file`/`replace_file_content`/`multi_replace_file_content` 与 `TargetFile`）漏检、`bootstrap_cloud.py` 原地自毁及自然中文唤醒漏锁问题。

## Windows 本地安装与校验

```powershell
powershell -ExecutionPolicy Bypass -File 'd:\appout\angrivaty\think\thinking-flow\install.ps1'
```

## 云端 VM / Linux 安装与更新

```bash
rm -rf /tmp/tf && git clone --depth 1 https://github.com/31464/thinking-flow.git /tmp/tf && bash /tmp/tf/install.sh --cloud && rm -rf /tmp/tf
```

`install.sh` 默认即会把 `GEMINI.md` 同步到 `~/.gemini/config/GEMINI.md`（原文件不同时先备份为 `GEMINI.md.bak`），并在 `~/.gemini/skills/thinking-flow/` 已存在时同步更新；加 `--cloud` 会从零创建并暂存该个人技能目录（含 `SKILL.md` 及全部 `scripts/`）供云端跨会话自动同步。
