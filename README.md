# thinking-flow

Antigravity 通用硬闸思维流插件（独立、零耦合、纯 Python 标准库、单次钩子 ~40ms）。

核心原则：**能用闸的不用话，能验产物的不验脑子，能拿掉的判断不留给模型。**

## 怎么让其他会话直接用上（3 种方式）

### 方式 1：远端网页会话自动生效（推荐）
在 Antigravity 里把本仓库 `31464/thinking-flow` 关联到你的 **Project（项目资源）** 中。
以后在该项目下新开的任何远端会话，VM 克隆本仓库后会自动发现 `.agents/plugins/thinking-flow/`，**无需手动安装，直接生效**。

### 方式 2：本机 Antigravity CLI / IDE / 桌面端永久全局生效
在本机克隆本仓库并执行一键安装脚本（装进 `~/.gemini/config/plugins/thinking-flow/`）：

```bash
git clone https://github.com/31464/thinking-flow.git
bash thinking-flow/install.sh
```

装完后，本机所有项目的新会话自动生效。随时可以在 `~/.gemini/config/config.json` 里一键开关：

```json
{
  "plugins": {
    "thinking-flow": { "enabled": false }
  }
}
```

### 方式 3：无项目关联的临时远端会话
在新会话里直接对 Agent 说一句话：
> 拉取 `31464/thinking-flow` 并运行 `install.sh` 启用思维流插件

---

## 思维流与硬闸一览

- **3 档分流（`scripts/router.py`，`PreInvocation` 仅 `invocationNum==0` 跑一次）**：
  - `L0`：问答、闲聊、举例（`比如...`）、纠偏/质疑（触发刹车并清空待执行授权）→ 零多余流程；
  - `L1`：单/双文件小修 → 免打扰直走（改第 3 个文件或调用子代理时自动升档 `L2`）；
  - `L2`：重工程、前端/产品设计、开放决策/调研、或口头喊 `走流` → 强制按序写齐 4 份 ≤15 行极小产物。
  - **逃生口**：说 `跳过流程` / `不用走流` 当回合直接放行。
- **4 份极小产物（写入当前会话 `scratch/thinking_flow/`，绝不污染项目仓库与聊天正文）**：
  1. `01-anchor.md`（破题）：逐字锁死用户原话（禁转述）+ 真目标 + 未确认前提
  2. `02-field.md`（看现场）：已实测事实（与只读工具账本对账，禁空口编来源）+ 未看到的空白
  3. `03-spine.md`（立骨取舍）：押注特质 + 至少 2 条具体的刻意放弃（反空话黑名单）
  4. `04-attack.md`（毒舌拆台）：至少 2 条致命反例 + 核心黑盒分级（`阻断级` 硬锁死拍板与子代理）
- **4 把硬闸（`scripts/gate.py` + `scripts/ledger.py`）**：
  - 保序与逐字原话闸
  - 只读证据账本对账闸
  - 反敷衍取舍闸 + 阻断级黑盒锁死闸
  - 正向授权闸（不再把吐槽/质疑/反问误判为同意执行）

## 运行回归考题集

```bash
python3 .agents/plugins/thinking-flow/tests/run_tests.py
```

新增翻车考题只需往 `.agents/plugins/thinking-flow/tests/replay_cases.json` 加一条用户原话，再跑脚本即可验收拦截率与延迟。
