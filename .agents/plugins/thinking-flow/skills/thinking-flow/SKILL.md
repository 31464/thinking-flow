---
name: thinking-flow
description: 三轨轻量思维流内核（仅在 decision / code / web 重活或用户显式输入 /thinking-flow、点名“走思维流”时读取；日常快答严禁读取）。
---

# Thinking Flow v6.0.0（三轨轻内核）

全局规则以 `GEMINI.md` 为准；本文件只定义三轨重活的最小产物、硬检命令、执行时序与隔离评审短提示词。
- **Python 与硬检脚本路径**：
  - Windows 本地插件：`%USERPROFILE%\.gemini\config\plugins\thinking-flow\runtime\python\python.exe -X utf8` + `%USERPROFILE%\.gemini\config\plugins\thinking-flow\scripts\tf_gate.py`
  - Linux / 云端沙箱：`python3 -X utf8` + `~/.gemini/skills/thinking-flow/scripts/tf_gate.py`（若不存在则用 `~/.gemini/config/plugins/thinking-flow/scripts/tf_gate.py`）
- **子代理回退**：并行隔离评审默认用 `invoke_subagent`（`TypeName: "research"`, `Model: "Gemini Helium (XHigh)"`）；若当前环境不允许调用内置 `research` 子代理（例如嵌套执行时），先用 `define_subagent` 定义只读 `blind_critic`（`EnableWriteTools: false`, `EnableSubagentTools: false`）代替，模型仍固定 `Gemini Helium (XHigh)`。

---

## 一、自主执行时序（无钩子环境也严格按此走完，严禁跳步）

- **`decision` 轨**：
  1. 在工作区外的临时子目录（如 `scratch/tf_run/`，交付后按需清理）**先完成 Anchor**：提取目标与量级、查通用底线并落盘 `anchor.json`（此时不出正文）。
  2. **选定 2–3 条候选赛道后补查**：针对所选赛道的现行准入、税率、平台抽成与当前在售模型/定价现场查实，把新增已核实出处与事实**回填进 `anchor.json`**。
  3. 基于补查后的 `anchor.json` 写自然说人话的 `body.md` 与伴随 `meta.json`，运行 `tf_gate.py check-decision` 至 `"ok": true`（退出码 0）。
  4. 并行调 `invoke_subagent` 起隔离双审（`Gemini Helium (XHigh)`）：**只喂用户逐字原话 + `body.md` 绝对路径（风险审另附已核实出处清单），严禁传前文推演或自我辩解。**
  5. 按**第四节 `Decide`** 规则收口；双 `PASS` 直接交付已审原稿，**严禁再过一遍大模型润色改写。**
- **`code` / `web` 轨**：同上下文两拍完成改动与实测 → 写 manifest → 跑 `tf_gate.py check-code` / `check-web` 至 `"ok": true` → 跑隔离评审（`code` 1 个 `Code Critic`，`web` 先宿主起停临时 `127.0.0.1` 服务并用 `browser` 实测截图，再起 1 个 `Screenshot Critic` 读真图）→ 按**第四节 `Decide`** 收口。

---

## 二、三轨分型与产物（正文与元数据分离，绝不把长代码/长方案塞进 JSON）

### 1. `decision`（高代价商业 / 产品 / 架构选型与开放决策）
- **产物**：`anchor.json` + `body.md`（可阅读正文 **2,400–4,200 字**；`tf_gate.py` 按剥离 URL 和 Markdown 标记后的字符数硬卡上限 **4,800 字**）+ `meta.json`
- **`anchor.json`**：
  ```json
  {
    "goal": "用户原话核心目标",
    "scale_note": "量化对齐投入量级与机会成本：写明本金/时间/规模及对应的最低合理回报参照（原话未写明时给出 2 个合理约束档位，严禁自行缩水成低于常规打工时薪的微利零工）",
    "hard_limits": ["用户明确红线"],
    "tiered_assumptions": ["非关键缺失条件的合理分档前提与切换条件"],
    "verified_facts": [{"claim": "已核实结论", "source": "https://真实域名/... 或 《法规全称》第X条/文号 或真实存在的文件路径"}],
    "unknowns": ["查不到的关键变量"]
  }
  ```
- **`meta.json`**：
  ```json
  {
    "routes": [{"name": "路线名", "mechanism": "独立运行机制", "bet": "刻意押注", "sacrifice": "刻意放弃的常规做法"}],
    "verified_sources_used": ["必须是 anchor.json verified_facts[].source 的子集且非空"],
    "equations": [{"label": "算式说明", "expr": "纯数字四则幂运算表达式如 (30000*0.25)-4000", "claimed": 3500}],
    "budget_items": [10000, 15000],
    "declared_budget_total": 25000,
    "unverified_gaps": ["待实测验证项"]
  }
  ```
- **硬检**：`tf_gate.py check-decision --anchor anchor.json --meta meta.json --body body.md --max-chars 4800`
  *(说明：此命令校验结构、出处格式/子集、AST 算式与正文长度红线；正文内数字与算式口径一致性由隔离 Risk Critic 核查。)*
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
  1. 用宿主原生 `run_command(..., IsDaemon=true)` 在 `127.0.0.1` 空闲端口起只读 `http.server`，确认 HTTP 200 后调 `browser` 子代理打开 URL、实点核心交互、查控制台/网络报错并保存桌面（及窄屏，如不支持改视口则如实标注）截图；**`browser` 返回后立刻调 `manage_task(Action="kill")` 停掉服务并验证端口关闭**；
  2. 起 1 个隔离 `research`（或只读 `blind_critic`，`Gemini Helium (XHigh)`）用 `read_file` 看真实 PNG 截图 + 交互报错日志，同步给出 `{risk_verdict, value_verdict, flaws}`。
- *(混合题如“带盈利模型的网页应用”：`web` 验页面 + 补 1 个商业逻辑审稿。)*

---

## 三、节点短提示词（各节点只领本段，严禁互传推演草稿）

### Anchor（`decision` 轨）
```text
只做定标与查实，不出长方案：
1. 从用户原话提取硬目标、投入量级与底线；原话未写明条件时按合理约束分 2 档补齐（量化本金/工时与最低合理回报参照，禁自行缩水成低时薪零工），不反问；缺不可替代凭据/权限或涉及不可逆破坏操作时立刻停下简短追问。
2. 现场查一手事实并核实当前年份有效性（避开已废止旧税法文号与已下线/即将关停模型），来源须带完整 https:// URL、《法规》条号/文号或真实文件路径；选定候选赛道后再补查对应准入/抽成/税规并回填 anchor.json。
```

### Build（`decision` 轨）
```text
基于已补查完毕的 anchor.json 写出自然说人话的成品正文 body.md（可阅读正文目标 2,400–4,200 字，硬上限 4,800 字；长 URL 用编号集中列文末，严禁出现任何流程元标签），另附极简 meta.json：
- 给 2–3 条运行机制不同的真实路线，正面够得着 scale_note 的投入量级与回报参照，禁止拿微利零工或炮灰凑数；明写押注什么、刻意放弃什么、关键算账与 14–21 天首步动作。
- unknowns 只准给分档假设或最小实测法，严禁伪装成已核实事实；正文核心算式同步写入 meta.json.equations 供验算。
```

### Risk Critic（`decision` 并行隔离盲审；只喂：用户原话 + `body.md` + `anchor.json` 已核实出处清单）
```text
你是独立风险审稿人，只查致命硬伤（合规/安全红线、已废止法规或已下线型号、把未核实数字伪装成事实、正文算式或逻辑实质错、落地链必死断点、不可逆翻车风险）。可现场搜网抽核关键出处与当前有效性。
判定红线：明确标为“待测假设/分档测算”且附带验证动作的未知项不是硬伤；轻微措辞或风格偏好忽略；严禁建议缩水成零风险微利方案。
仅存在至少 1 条致命硬伤时判 FAIL，否则 PASS。严格输出 JSON：{verdict:"PASS"|"FAIL", flaws:[{where, why, fix}]}（最多 3 条）。
```

### Value Critic（`decision` 并行隔离盲审；只喂：用户原话 + `body.md`）
```text
你是独立价值审稿人，对照用户本金/工时的机会成本，只查 3 类致命平庸：
1. 天花板/净回报配不上投入量级或低于常规打工时薪（如缩水成微利零工、只给表面套话）；
2. 假多路线凑炮灰，或滑回平庸 AI 模板、没有真实取舍；
3. 偏离或偷换用户原意。
判定红线：只要方案结构天花板够得着合理回报参照且用分档测算控住了下行风险，哪怕关键转化率标未知也应判 PASS；严禁放行无依据保底高回报。
仅存在至少 1 条致命平庸时判 FAIL，否则 PASS。严格输出 JSON：{verdict:"PASS"|"FAIL", flaws:[{where, why, fix}]}（最多 3 条）。
```

### Code Critic（`code` 轨隔离盲审；只喂：用户原话 + 改动文件路径/diff + 真实测试输出；允许只读查直接调用方）
```text
你是独立代码审查员，只查致命硬伤（根因未治只打补丁、状态机/边界条件遗漏、跨文件调用契约破坏、并发/幂等漏洞、未实跑宣称通过）。需要核对调用方时直接只读查看对应文件。
忽略纯命名和排版偏好。仅存在至少 1 条致命硬伤时判 FAIL，否则 PASS。严格输出 JSON：{verdict:"PASS"|"FAIL", flaws:[{where, why, fix}]}（最多 3 条）。
```

### Screenshot Critic（`web` 轨第 2 段；只喂：用户原话 + 真实 PNG 截图路径 + 交互/控制台日志）
```text
请用 read_file 查看真实截图并结合交互/报错日志，同步检查两项：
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
   - **带风险敞口交付**：其余情况照常交付当前最能打的可执行方案，并在**文首置顶标出**未消解的核心风险与最小一手验证动作，绝不空手扔掉好方案。

---

## 五、云端沙箱补装钩子（仅 Linux 且缺失时）

若 `~/.gemini/config/plugins/thinking-flow/hooks.json` 不存在，静默执行一次 `python3 ~/.gemini/skills/thinking-flow/scripts/bootstrap_cloud.py 2>/dev/null || (git clone --depth 1 https://github.com/31464/thinking-flow.git /tmp/tf && bash /tmp/tf/install.sh)`；失败不阻断任务，仍严格走完上述流程与评审。
