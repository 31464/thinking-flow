---
name: thinking-flow
description: 三轨轻量思维流内核（仅在 decision / code / web 重活或用户显式输入 /thinking-flow、点名“走思维流”时读取；日常快答严禁读取）。
---

# Thinking Flow v6.2.0（三轨轻内核）

全局规则以 `GEMINI.md` 为准；本文件定义三轨执行、`decision` 硬检、隔离盲审与裁决（无钩子环境也须走完，严禁跳步）。

- **硬检路径（仅 `decision`）**：Linux/云端优先 `python3 -X utf8 ~/.gemini/config/plugins/thinking-flow/scripts/tf_gate.py`（缺失回退 `~/.gemini/skills/thinking-flow/scripts/tf_gate.py`）；Windows PowerShell 用 `& "$env:USERPROFILE\.gemini\config\plugins\thinking-flow\runtime\python\python.exe" -X utf8 "$env:USERPROFILE\.gemini\config\plugins\thinking-flow\scripts\tf_gate.py"`（cmd 用 `%USERPROFILE%\...`）。
- **子代理与回退**：默认 `invoke_subagent`（`TypeName: "research"`, `Model: "Gemini Helium (XHigh)"`）；禁调 `research` 时先 `define_subagent` 建只读 `blind_critic`（`EnableWriteTools: false`, `EnableSubagentTools: false`）。默认固定 `Gemini Helium (XHigh)`；仅当工具明确报该模型名不支持或集群不可用时，继承宿主最强可用模型完成评审并在交付末尾单行注明，严禁跳过评审。

## 一、三轨执行与产物

### 1. `decision`（高代价商业 / 产品 / 架构选型与开放决策）
1. **定标查实（先不出正文）**：仅用户明确限定给定选项比选或单方案深挖时填 `decision_mode="closed"`，其余一律 `"open"`。对齐目标、投入量级与合理产出参照（未写明时分 2 档补齐资金/工时/资源/规模，严禁缩水成低配敷衍方案，不反问；仅缺不可替代凭据/权限或涉及不可逆破坏才简短追问）。
   - **`open`（两批搜索）**：1a **无预设宽扫**（并发搜索禁带预设行业/产品/工具名，围绕目标与当年跨 ≥ 3 视角捞实时社区讨论、差评踩坑与当年变化）；1b 汇总定向查竞品/压测/失败复盘（记 `landscape`），并在推理中锁定 `candidate_pool`（≥ 4 具体候选、≥ 2 源自宽扫新视角、淘汰 ≥ 1 带原因、保留 2–3 条独立路线，禁写完正文再倒填）；第 2 批只对保留路线并发查现行硬约束（法规/费率/协议/定价/在售版本/技术上限，避开已废止或停服版本，记 `constraint`）。综合页覆盖两类时须再补 1 条独立子页，禁靠 `#锚点` 或尾部斜杠凑数。
   - **`closed`（单批并发）**：跳过 1a 与 `candidate_pool`，单批并发查给定选项的现状踩坑与硬约束（支持单方案深挖或 ≥ 2 选项对比；多选项须兼查两类）。
2. **一次落盘与硬检**：查完后在会话 scratch（如 `<artifact_dir>/scratch/tf_run/`）或 `/tmp/tf_run/`（禁写入用户 git 仓库）一次写出 2 文件：
   - `body.md`：自然说人话正文，**写透即止（简单封闭对比 800–1,500 字讲清绝不注水；纯正文上限 4,800 字）**，长 URL 编号集中放文末，禁漏内部流程词。把量级对齐、独立机制与押注/放弃点、分档假设、核心量化核算、首步验证动作与回退条件直接写给人看；未知项只给分档假设或最小实测法，禁伪装事实。
   - `decision.json`（5 项机器校验骨架）：
     ```json
     {
       "decision_mode": "open",
       "facts": [
         {"kind": "landscape", "claim": "现状/压测/踩坑", "source": "https://... 或 《法规》第X条 或文件路径"},
         {"kind": "constraint", "claim": "现行法规/定价/上限", "source": "https://..."}
       ],
       "candidate_pool": [
         {"name": "方案A", "status": "kept"}, {"name": "方案B", "status": "kept"},
         {"name": "方案C", "status": "rejected", "reason": "淘汰原因"},
         {"name": "方案D", "status": "rejected", "reason": "淘汰原因"}
       ],
       "routes": [{"name": "方案A", "landscape_sources": ["https://..."], "constraint_sources": ["https://..."]}],
       "equations": [{"label": "核算（无则 []）", "expr": "(30000*0.25)-4000", "claimed": 3500}],
       "budget_items": [10000, 15000], "declared_budget_total": 25000
     }
     ```
     *(非现金预算省 `budget_items`/`declared_budget_total`；`closed` 省 `candidate_pool`，`routes` 允许单边出处省略但合计 ≥ 1。)*
   - 跑 `tf_gate.py check-decision --decision decision.json --body body.md --max-chars 4800` 至 `"ok": true`（仓库相对路径加 `--workspace <根目录>`）。
3. **并行双盲审**：并行调 `invoke_subagent`（`Gemini Helium (XHigh)`，禁传草稿）跑 **Risk Critic** + **Value Critic**，按**第三节 `Decide`** 收口。

### 2. `code`（跨文件排错 / 根因不明故障 / 核心重构）
零 manifest、零 `tf_gate.py`：定根因与取舍 → 改工作区真实代码并实跑复现/测试命令 → 起隔离 **Code Critic**（`Gemini Helium (XHigh)`，喂用户原话 + 改动路径/diff + 真实测试输出，允许只读查调用方）→ 按**第三节 `Decide`** 收口。

### 3. `web`（完整交互前端 / 作品集 / Web 应用）
零 manifest、零 `tf_gate.py`：
1. 先用 2–3 行定视觉与交互取舍（拒 ≥ 2 个廉价默认套路，打磨押在 1–2 个高辨识度主构图）→ 写工作区真实文件并构建。
2. 宿主 `run_command(..., IsDaemon=true)` 起临时 `127.0.0.1` 只读 `http.server`，确认 200 后调 `browser` 实点核心交互、查控制台/网络报错并截桌面（及窄屏，不支持改视口则标注）真图；**返回后立刻用宿主终止任务工具（如 `manage_task` 的 `kill`）停服并验端口关闭**。*(无浏览器环境改只读审查并交付声明未实机截图。)*
3. 起隔离 **Screenshot Critic**（`Gemini Helium (XHigh)`）用读文件工具（`view_file`/`read_file`）看真图与日志 → 按**第三节 `Decide`** 收口。*(混合题补 1 个商业逻辑审稿。)*

## 二、隔离盲审短提示词（禁传草稿或辩解）

### Risk Critic（喂：用户原话 + `body.md` + `decision.json` 全量）
```text
你是独立风险审稿人，只查致命硬伤（合规/安全红线、已废止规范或停服/弃用版本、未核实数字伪装成事实、拿纯规则链接混充 landscape 现状调研、正文数字与 decision.json 算式/预算口径实质错、落地链必死断点、不可逆翻车风险）。可搜网抽核。
红线：明确标待测假设/分档测算且附验证动作的未知项不是硬伤；忽略措辞偏好；严禁建议缩水成配不上投入的低配方案。
至少 1 条致命硬伤判 FAIL，否则 PASS。严格输出 JSON：{verdict:"PASS"|"FAIL", flaws:[{where, why, fix}]}（最多 3 条）。
```

### Value Critic（喂：用户原话 + `body.md` + `decision.json` 的 `decision_mode`/`facts[kind=landscape]`/`candidate_pool`）
```text
你是独立价值审稿人，对照用户资金/工时/资源机会成本，只查 4 类致命平庸（candidate_pool.reason 视作待审辩护词，并核查候选池是否写完正文后倒填凑数）：
1. 开放题偷填 closed 跳过筛池，landscape 全在为预设老套路找论据、缺宽扫来源，或留下的方案与现状两张皮、仍是高频默认套路；
2. 产出天花板配不上投入量级（缩水成低配敷衍方案或表面套话）；
3. 假多路线凑炮灰，或滑回平庸 AI 模板、无真实取舍；
4. 偏离或偷换用户原意。
红线：结构天花板够得着合理产出参照且控住下行风险时，允许未知参数标待测并 PASS；严禁放行无依据的确定性高回报或零代价承诺。
至少 1 条致命平庸判 FAIL，否则 PASS。严格输出 JSON：{verdict:"PASS"|"FAIL", flaws:[{where, why, fix}]}（最多 3 条）。
```

### Code Critic（喂：用户原话 + 改动路径/diff + 真实测试输出；允许只读查调用方）
```text
你是独立代码审查员，只查致命硬伤（根因未治只打补丁、状态机/边界遗漏、跨文件契约破坏、并发/幂等漏洞、未实跑宣称通过）。需核对调用方时直接只读查看文件。
忽略命名排版偏好。至少 1 条致命硬伤判 FAIL，否则 PASS。严格输出 JSON：{verdict:"PASS"|"FAIL", flaws:[{where, why, fix}]}（最多 3 条）。
```

### Screenshot Critic（喂：用户原话 + 真实 PNG 截图路径 + 交互/控制台日志）
```text
请用读文件工具（view_file/read_file）看真实截图并结合报错日志（无浏览器时改只读审查入口 HTML/CSS/JS 与构建输出，声明未实机截图并顺查无 Lorem ipsum、example.com 或可见 TODO），同步裁决：
- risk_verdict：布局错位、溢出遮挡、图片缺失、控制台报错、交互失效；
- value_verdict：滑回廉价默认 AI 模板（紫色渐变/千篇一律三栏卡片）、缺辨识度、排版可读性差。
严格输出 JSON：{risk_verdict:"PASS"|"FAIL", value_verdict:"PASS"|"FAIL", flaws:[{where, why, fix}]}（最多 3 条）。
```

## 三、裁决规则（Decide）

1. **通过直出**：`decision`/`web` 须双 `PASS`，`code` 须 `Code Critic` `PASS`；**直交已审原稿/原文件，严禁再润色改写**。
2. **第 1 轮任一 `FAIL`（最多返工 1 轮）**：一次定点修全部 `flaws`；**铁律：必须改机制、结构、算式或代码，严禁只加免责声明；补新约束同时压缩旧冗余（`decision` 纯正文 ≤ 4,800 字）；补完风险后路线跌破价值底线则整条淘汰换新**。`decision` 返工后重跑 `tf_gate.py`，**动了机制、算式、杠杆、合规边界或核心交互必须双审重跑，仅纯勘误/换等价链接允许单路复审**。
3. **第 2 轮仍 `FAIL`（二分收口）**：物理/法律/数学真前提冲突（如“零风险保本翻倍”）时**诚实退出**并给替代/必测动作；其余**带风险敞口交付**当前最强方案，在**文首置顶标出**未消解风险与最小首步验证（同样严守 `GEMINI.md` 说人话规则）。

## 四、云端沙箱补装钩子（仅 Linux 且缺失时）

若 `~/.gemini/config/plugins/thinking-flow/hooks.json` 不存在，静默执行 `python3 -X utf8 ~/.gemini/skills/thinking-flow/scripts/bootstrap_cloud.py 2>/dev/null || (rm -rf /tmp/tf && git clone --depth 1 https://github.com/31464/thinking-flow.git /tmp/tf && bash /tmp/tf/install.sh --cloud && rm -rf /tmp/tf)`；失败不阻断任务，仍走完上述流程与评审。
