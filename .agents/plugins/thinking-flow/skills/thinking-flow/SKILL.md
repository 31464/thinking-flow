---
name: thinking-flow
description: 三轨轻量思维流内核（仅在 decision / code / web 重活或用户显式输入 /thinking-flow、点名“走思维流”时读取；日常快答严禁读取）。
---

# Thinking Flow v6.1.0（三轨轻内核）

全局规则以 `GEMINI.md` 为准；本文件只定义三轨重活的最小产物、硬检命令、执行时序与隔离评审短提示词。
- **Python 与硬检脚本路径**：
  - Windows 本地插件：`%USERPROFILE%\.gemini\config\plugins\thinking-flow\runtime\python\python.exe -X utf8` + `%USERPROFILE%\.gemini\config\plugins\thinking-flow\scripts\tf_gate.py`
  - Linux / 云端沙箱：`python3 -X utf8` + `~/.gemini/skills/thinking-flow/scripts/tf_gate.py`（若不存在则用 `~/.gemini/config/plugins/thinking-flow/scripts/tf_gate.py`）
- **子代理回退**：并行隔离评审默认用 `invoke_subagent`（`TypeName: "research"`, `Model: "Gemini Helium (XHigh)"`）；若当前环境不允许调用内置 `research` 子代理（例如嵌套执行时），先用 `define_subagent` 定义只读 `blind_critic`（`EnableWriteTools: false`, `EnableSubagentTools: false`）代替，模型仍固定 `Gemini Helium (XHigh)`。

---

## 一、自主执行时序（无钩子环境也严格按此走完，严禁跳步）

- **`decision` 轨**：
  1. 在工作区外的临时子目录（如 `scratch/tf_run/`，交付后按需清理）**先完成第 1 批查实（定标摸盘与筛池，此时不出正文）**：判定 `decision_mode`（仅当用户明确限定只在给定选项内比选或单方案深挖时填 `"closed"`；只要允许发散补充新方向或未指定候选集合，一律填 `"open"`），提取目标与投入量级。
     - **1a 无预设宽扫（仅 `"open"` 模式强制）**：第一拍并发搜索**禁止带预设的具体行业、产品或工具名**，只围绕目标与当前年份，从 ≥ 3 个不同视角捞取高实时社区讨论、真实用户差评/抱怨帖、一线从业者实录与当年新增变化；
     - **1b 定向查坑与筛池**：将 `1a` 捞出的外部视角与常规候选汇总后，再定向查实当前年份的真实失败/踩坑与竞品现状（记为 `kind="landscape"`）；`"open"` 模式在 `candidate_pool` 列出 ≥ 5 个具体候选（其中 ≥ 2 个须源自 `1a` 宽扫新视角，不得全靠第一反应预设词）、淘汰 ≥ 2 个、保留 2–3 个（保留项 `name` 须与后续 `meta.routes[].name` 一致），落盘 `anchor.json`。
  2. **第 2 批并发查实（深查硬约束）**：只针对保留方案，并发查现行硬规则、协议、定价、在售版本或技术上限，记为 `kind="constraint"` 回填 `anchor.json`（单一综合页同时覆盖两类事实时，须再补 1 条独立踩坑/对比或限制子页，严禁靠同页 `#锚点` 或尾部斜杠凑数）。
  3. 基于补查后的 `anchor.json` 写自然说人话的 `body.md` 与伴随 `meta.json`，运行 `tf_gate.py check-decision` 至 `"ok": true`（退出码 0；如引用仓库相对路径，加 `--workspace <仓库根目录>`）。
  4. 并行调 `invoke_subagent` 起隔离双审（`Gemini Helium (XHigh)`，严禁传推演草稿或自我辩解）：
     - **Risk Critic** 只喂：用户逐字原话 + `body.md` 绝对路径 + `anchor.json` 的 `decision_mode`、`verified_facts`、`candidate_pool` 摘要；
     - **Value Critic** 只喂：用户逐字原话 + `body.md` 绝对路径 + `anchor.json` 的 `decision_mode`、`landscape` 事实摘要（`claim`+`source`）、`candidate_pool`（其中 `candidate_pool.reason` 视作待审辩护词而非既定事实）。
  5. 按**第四节 `Decide`** 规则收口；双 `PASS` 直接交付已审原稿，**严禁再过一遍大模型润色改写。**
- **`code` / `web` 轨**：同上下文两拍完成改动与实测 → 写 manifest → 跑 `tf_gate.py check-code` / `check-web` 至 `"ok": true` → 跑隔离评审（`code` 1 个 `Code Critic`，`web` 先宿主起停临时 `127.0.0.1` 服务并用 `browser` 实测截图，再起 1 个 `Screenshot Critic` 读真图）→ 按**第四节 `Decide`** 收口。

---

## 二、三轨分型与产物（正文与元数据分离，绝不把长代码/长方案塞进 JSON）

### 1. `decision`（高代价商业 / 产品 / 架构选型与开放决策）
- **产物**：`anchor.json` + `body.md`（可阅读正文 **2,400–4,200 字**；`tf_gate.py` 按剥离 URL 和 Markdown 标记后的字符数硬卡上限 **4,800 字**）+ `meta.json`
- **`anchor.json`**：
  ```json
  {
    "decision_mode": "open",
    "goal": "用户原话核心目标",
    "scale_note": "量化对齐投入量级与机会成本：写明资金/工时/资源/规模及对应的最低合理产出参照（原话未写明时给出 2 个合理约束档位，严禁自行缩水成配不上投入的敷衍低配方案）",
    "hard_limits": ["用户明确红线"],
    "tiered_assumptions": ["非关键缺失条件的合理分档前提与切换条件"],
    "verified_facts": [
      {"kind": "landscape", "claim": "当前年份现状/竞品/压测/失败复盘结论", "source": "https://真实域名/... 或 《法规全称》第X条/文号 或真实存在的文件路径"},
      {"kind": "constraint", "claim": "现行硬约束（法规/费率/协议/定价/技术上限/在售版本）", "source": "https://真实域名/... 或 《法规全称》第X条/文号 或真实存在的文件路径"}
    ],
    "candidate_pool": [
      {"name": "具体候选A（open 必填，closed 可省略或 []）", "status": "kept", "basis": ["对应 verified_facts 中 kind=landscape 的 source"]},
      {"name": "具体候选B", "status": "rejected", "reason": "基于外部实情或约束的具体淘汰原因"}
    ],
    "unknowns": ["查不到的关键变量"]
  }
  ```
- **`meta.json`**：
  ```json
  {
    "routes": [
      {
        "name": "方案名（open 模式须与 candidate_pool kept[].name 一致）",
        "mechanism": "独立运行机制",
        "bet": "刻意押注",
        "sacrifice": "刻意放弃的常规做法",
        "landscape_sources": ["至少 1 条 anchor 中 kind=landscape 的 source"],
        "constraint_sources": ["至少 1 条 anchor 中 kind=constraint 的 source"]
      }
    ],
    "equations": [{"label": "核心量化核算或成本/性能对比（无则 []）", "expr": "纯数字四则幂运算表达式如 (30000*0.25)-4000", "claimed": 3500}],
    "budget_items": [10000, 15000],
    "declared_budget_total": 25000,
    "unverified_gaps": ["待实测验证项"]
  }
  ```
  *(说明：`basis` 支持非空字符串或字符串数组；非现金预算决策可省略 `budget_items` / `declared_budget_total` 或置 `null`；`closed` 模式允许 `routes` 为 1 条单方案深挖或 ≥ 2 条给定选项对比。)*
- **硬检**：`tf_gate.py check-decision --anchor anchor.json --meta meta.json --body body.md --max-chars 4800`（如引用仓库相对路径，加 `--workspace <仓库根目录>`）
  *(说明：此命令校验结构、两类出处区分与子集、`open` 候选池映射、AST 算式与正文长度红线；正文内数字与算式口径一致性由隔离 Risk Critic 核查。)*
- **隔离评审**：并行起 2 个隔离 `research`（或只读 `blind_critic`，`Gemini Helium (XHigh)`）：**Risk Critic** + **Value Critic**。

### 2. `code`（跨文件复杂排错 / 根因不明故障 / 核心重构）
- **产物**：工作区真实改动 + `code_manifest.json`：
  ```json
  {
    "changed_files": ["绝对路径或相对路径"],
    "tradeoff_summary": "核心取舍与根因摘要（2-4行）",
    "verify_cmds": [{"cmd": "实跑命令", "exit_code": 0}]
  }
  ```
- **硬检**：`tf_gate.py check-code --manifest code_manifest.json`（校验清单完整、文件真实存在非空、命令退出码为 0）
- **隔离评审**：起 1 个隔离 `research`（或只读 `blind_critic`，`Gemini Helium (XHigh)`）：**Code Critic**（传入用户原话 + 改动文件路径/diff + 实跑测试输出）。

### 3. `web`（完整可交互前端页面 / 作品集 / Web 应用）
- **执行**：先用 3 行定死视觉与交互取舍（明确写出至少 2 个拒绝的廉价默认套路，**把视觉打磨集中押在 1–2 个高辨识度主视觉构图上，不堆砌常规装饰**）→ 写工作区真实文件并构建（如有）。
- **产物**：工作区真实前端文件 + `web_manifest.json`：
  ```json
  {
    "entry_file": "真实入口 HTML 文件路径",
    "changed_files": ["所有改动/新建文件路径"],
    "style_bet": "押注的独特视觉与交互机制",
    "rejected_cliches": ["拒绝的默认套路1", "拒绝的默认套路2"],
    "build_cmd_exit_code": 0
  }
  ```
- **硬检**：`tf_gate.py check-web --manifest web_manifest.json`
- **两段真验证**：
  1. 用宿主原生 `run_command(..., IsDaemon=true)` 在 `127.0.0.1` 空闲端口起只读 `http.server`，确认 HTTP 200 后调 `browser` 子代理打开 URL、实点核心交互、查控制台/网络报错并保存桌面（及窄屏，如不支持改视口则如实标注）截图；**`browser` 返回后立刻调 `manage_task(Action="kill")` 停掉服务并验证端口关闭**；*(若当前环境无 `browser` 子代理，改用只读代码审查并在交付时明确声明未做浏览器实机截图验证，绝不假装看过页面效果。)*
  2. 起 1 个隔离 `research`（或只读 `blind_critic`，`Gemini Helium (XHigh)`）用 `read_file` 看真实 PNG 截图 + 交互报错日志（无浏览器时审查入口 HTML/CSS/JS 与构建输出），同步给出 `{risk_verdict, value_verdict, flaws}`。
- *(混合题如“带盈利模型的网页应用”：`web` 验页面 + 补 1 个商业逻辑审稿。)*

---

## 三、节点短提示词（各节点只领本段，严禁互传推演草稿）

### Anchor（`decision` 轨）
```text
只做定标、摸盘与筛池，不出长正文：
1. 判定 decision_mode（仅当用户明确限定只在给定选项内比选或单方案深挖时填 "closed"；只要允许发散补充新方向或未指定候选集合，一律填 "open"）。提取硬目标、投入量级与基准产出参照（原话未写明时分 2 档补齐资金/工时/资源/规模，严禁自行缩水成配不上投入的敷衍低配方案），不反问；缺不可替代凭据/权限或涉及不可逆破坏操作时立刻停下简短追问。
2. 第 1 批查实分两拍：
   - **1a 无预设宽扫（"open" 模式强制）**：第一拍并发搜索严禁写入预设的具体行业、产品或工具名，围绕目标与当前年份跨 ≥ 3 个视角捞取高实时社区讨论、用户差评/抱怨帖、一线从业者实录与当年新增变化（若为 "closed" 直接跳过 1a）；
   - **1b 定向查坑与筛池**：把 1a 发现的外部视角与常规候选汇总，定向查实当前年份现状/竞品/压测/失败复盘，记为 kind="landscape"；"open" 模式在 candidate_pool 列出至少 5 个具体候选（至少 2 个须源自 1a 宽扫发现）、淘汰至少 2 个（带具体原因）、保留 2–3 个（kept 须绑定 landscape 出处）。
3. 第 2 批并发查保留方案的现行硬约束（法规/费率/协议/定价/技术上限/在售版本；避开已废止规范或已停服/弃用版本），记为 kind="constraint" 回填 anchor.json。单一综合页同时覆盖两类事实时，须再补 1 条独立踩坑/对比或限制子页，严禁靠同页 #锚点 或尾部斜杠凑数；来源优先记官网或原帖规范 https:// URL（勿贴搜索引擎长跳转链接）、《法规》条号/文号或真实文件路径。
```

### Build（`decision` 轨）
```text
基于已补查完毕的 anchor.json 写出自然说人话的成品正文 body.md（可阅读正文目标 2,400–4,200 字，硬上限 4,800 字；长 URL 用编号集中列文末，严禁出现任何流程元标签），另附极简 meta.json：
- open 模式给 2–3 条与 candidate_pool kept[].name 一致的独立机制方案（closed 模式可为 1 条深挖或 ≥2 条给定对比），正面够得着 scale_note 的投入量级与产出参照，禁止拿敷衍低配方案或炮灰凑数；每条须分别绑定 landscape_sources 与 constraint_sources，明写押注什么、刻意放弃什么、核心量化核算或成本/性能对比、可执行的近期首步验证动作与回退条件。
- unknowns 只准给分档假设或最小实测法，严禁伪装成已核实事实；正文核心算式同步写入 meta.json.equations 供验算（无核心数值计算时填 []）。
```

### Risk Critic（`decision` 并行隔离盲审；只喂：用户原话 + `body.md` + `anchor.json` 的 `decision_mode`/`verified_facts`/`candidate_pool` 摘要）
```text
你是独立风险审稿人，只查致命硬伤（合规/安全红线、已废止规范或已停服/弃用版本、把未核实数字伪装成事实、拿纯规则链接混充 landscape 现状调研、正文算式或逻辑实质错、落地链必死断点、不可逆翻车风险）。可现场搜网抽核关键出处与当前有效性。
判定红线：明确标为“待测假设/分档测算”且附带验证动作的未知项不是硬伤；轻微措辞或风格偏好忽略；严禁建议缩水成配不上投入的敷衍低配方案。
仅存在至少 1 条致命硬伤时判 FAIL，否则 PASS。严格输出 JSON：{verdict:"PASS"|"FAIL", flaws:[{where, why, fix}]}（最多 3 条）。
```

### Value Critic（`decision` 并行隔离盲审；只喂：用户原话 + `body.md` + `anchor.json` 的 `decision_mode`、`landscape` 事实摘要(`claim`+`source`)、`candidate_pool`）
```text
你是独立价值审稿人，对照用户资金/工时/资源的机会成本，只查 4 类致命平庸（注：candidate_pool.reason 视作待审辩护词而非既定事实）：
1. 开放题偷填 closed 跳过筛池，landscape 出处全在为预设老套路找论据、缺乏开放社区/多视角宽扫来源，或留下的方案与查回来的 landscape 现状两张皮、仍是高频默认套路；
2. 产出天花板配不上投入量级（如缩水成敷衍低配方案、只给表面套话）；
3. 假多路线凑炮灰，或滑回平庸 AI 模板、没有真实取舍；
4. 偏离或偷换用户原意。
判定红线：只要方案结构天花板够得着合理产出参照且用分档测算控住了下行风险，哪怕关键未测参数标未知也应判 PASS；严禁放行无依据的确定性高回报或零代价承诺。
仅存在至少 1 条致命平庸时判 FAIL，否则 PASS。严格输出 JSON：{verdict:"PASS"|"FAIL", flaws:[{where, why, fix}]}（最多 3 条）。
```

### Code Critic（`code` 轨隔离盲审；只喂：用户原话 + 改动文件路径/diff + 真实测试输出；允许只读查直接调用方）
```text
你是独立代码审查员，只查致命硬伤（根因未治只打补丁、状态机/边界条件遗漏、跨文件调用契约破坏、并发/幂等漏洞、未实跑宣称通过）。需要核对调用方时直接只读查看对应文件。
忽略纯命名和排版偏好。仅存在至少 1 条致命硬伤时判 FAIL，否则 PASS。严格输出 JSON：{verdict:"PASS"|"FAIL", flaws:[{where, why, fix}]}（最多 3 条）。
```

### Screenshot Critic（`web` 轨第 2 段；只喂：用户原话 + 真实 PNG 截图路径 + 交互/控制台日志）
```text
请用 read_file 查看真实截图并结合交互/报错日志（无浏览器环境时改为只读审查入口 HTML/CSS/JS 与构建输出，并在结论中声明未做实机截图），同步检查两项：
- risk_verdict：布局错位、溢出遮挡、图片缺失、控制台报错、筛选/弹窗/键盘交互失效；
- value_verdict：是否滑回廉价默认 AI 模板（紫色渐变/千篇一律三栏卡片）、缺乏个人辨识度、排版层级或可读性差。
严格输出 JSON：{risk_verdict:"PASS"|"FAIL", value_verdict:"PASS"|"FAIL", flaws:[{where, why, fix}]}（最多 3 条）。
```

---

## 四、裁决规则（Decide）

1. **通过直接交付**：`decision`/`web` 需双项均为 `PASS`，`code` 需 `Code Critic` 为 `PASS`；**通过后直接交付已审原稿/原文件，严禁再过一遍大模型润色改写**（避免引入未审核误差）。
2. **第 1 轮任一 `FAIL`（最多返工 1 轮）**：把全部 `flaws` 一次性交给返工方定点修复；**铁律：必须改机制、结构或代码实现，严禁仅靠加免责声明糊弄；补入新约束时必须同步压缩旧冗余文字（`decision` 轨返工后可阅读正文仍须 ≤ 4,800 字）；若补完风险后某条路线跌破价值底线，直接整条淘汰换新路线**。返工后必须重跑 `tf_gate.py`：**凡改动涉及路线机制、收益/成本算式、杠杆、合规边界或核心交互结构，必须双审重跑；仅纯文字/排版微调才允许单路复审。**
3. **第 2 轮仍 `FAIL`（二分收口，禁止无脑摆烂）**：
   - **诚实退出**（仅限真前提冲突）：确认用户原题存在物理/法律/数学硬矛盾（如“零风险保本翻倍”）时，摊开冲突前提并给可执行替代或必测动作；
   - **带风险敞口交付**：其余情况照常交付当前最能打的可执行方案，并在**文首置顶标出**未消解的核心风险与最小一手验证动作，绝不空手扔掉好方案（文首风险框同样严格遵守 `GEMINI.md` 说人话与禁黑话规则）。

---

## 五、云端沙箱补装钩子（仅 Linux 且缺失时）

若 `~/.gemini/config/plugins/thinking-flow/hooks.json` 不存在，静默执行一次 `python3 ~/.gemini/skills/thinking-flow/scripts/bootstrap_cloud.py 2>/dev/null || (git clone --depth 1 https://github.com/31464/thinking-flow.git /tmp/tf && bash /tmp/tf/install.sh)`；失败不阻断任务，仍严格走完上述流程与评审。
