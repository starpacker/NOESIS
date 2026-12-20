# GOAL 05A-01｜一次可审计的真实知识演化（GPT-5.4，开发运行 gpt5101a）

运行日期 2026-12-20，分支 `feat/phase05a-01-live2`，起始提交 `6461e0e`，软件冻结提交
`c1c4f8e`（协议已锁定）。模型固定为 `GPT-5.4`（provider served model 精确匹配），
温度 0，`max_tokens=512`，无工具、无系统提示，单并发。原始回执与完整响应体保留在
被 `.gitignore` 排除的私有目录 `results/phase05a/live/gpt5101a/`；公开复算材料只含
脱敏事件、摘要、哈希与协议，位于 `results/phase05a/evidence/gpt5101a/`。

## 1. 门禁状态（如实）

| 门 | 状态 | 证据 |
|---|---|---|
| S 软件 | **PASS** | 400 个离线双求解器样本（每族 100），最大相对误差 0.0，未解决分歧 0；Node 37/37、Python 18/18 回归通过；私有冻结种子校验通过（`freeze_digest=42109248…db052`）。 |
| L 真实运行 | **PASS** | 2 次预检连续通过；24/24 个 E 题全部调度且全部完整返回（`finish_reason=stop`）；3 个段落完整执行；76 次真实请求（含 2 预检、24 E、2 X、24 P、24 H），0 失败、0 重试；模型身份与 usage 全部可核对。 |
| K 自主演化 | **PASS** | 从空库 K₀ 起步；2 条源自真实成功轨迹的知识经 2 个独立 P 探针对（delta 均 `[+1,+1]`，后验 `Dirichlet(1,1,3)`，`P(g>0)=0.875≥0.8`）激活；后续 E 新题实际注入并求解成功；6 次主动决策均记录全部选项、预测、VoI/成本与排名，其中至少一次为两选项比较（`X:units-0` vs `X:series-0`）；段 1/2 对已激活单元重评（`fresh=False`）。 |
| P 真实配对 | **PASS** | 12/12 个 P 探针对完整（≥8 且 100%≥90%）；三个检查点在揭盲前封存；H 12/12 对完整（≥11）；段 1 有真实库变化（2 条激活）且预测值 0.2 可复算。 |
| I 完整性 | **PENDING_EXTERNAL_RECONCILIATION** | 本地全部校验通过：76 个唯一回执、请求/响应摘要、事件、库动作与账本一一对应；独立重放脚本 `experiments/phase05a/replay.py` 从原始回执重算分数、配对表、成本与门禁完全一致；公开材料已扫描无密钥、无原始响应体。仍缺供应商侧独立对账记录（`review.json` 的 `provider_audit_reference`），因此未自证 I 通过。 |

结论：S/L/K/P 通过，I 等待外部对账；按协议不宣称 GOAL PASS，也不将离线重放说成模型
重生成一致。

## 2. 任务世界与协议

- 域：House-v1 热阻网络约定，四族 `series/parallel/flow/units`，每族两档难度，答案
  均为整数。E/P/H 共 60 个唯一实例，按 3 段 × 4 族平衡；H 仅在所有预测封存后由隔离
  进程 `python -I` 评分。
- 可学习规则：每个 E 段的源题（family-0，共 4 题）题面显式包含一般规则 `House-v1
  rule: ...`；目标题、P 与 H 题只给网络/换算题面，不提供规则或答案。规则是一般定义
  （串联相加、并联倒数、热流 = ΔT/R、单位 ×1000），不是实例答案或常数表。
- 路由：公开题面结构谓词判定家族，固定按 id 排序取最多 2 条注入，总注入上限 512
  字节；`admissible` 限制 20–230 字符纯英文散文并拒绝数字、泄漏词。
- 控制器：对称 `Dirichlet(1,1,1)` 工作先验，固定两对一块前瞻价值与方差/成本排序；
  至少 2 个有效配对且 `P(g>0)≥0.80` 才激活，`P(g<0)≥0.80` 才退役；容量上限 6。
- 预测：每段在 H 揭盲前保存 `K_before`/`K_after`、按族 1/4 汇总的效应预测（未测交互
  记 0）、两个库哈希与动作清单。

## 3. 真实运行结果

### 3.1 经验与提取

| 段 | E 成功/完整 | 注入 | 提取候选 | 准入 |
|---|---|---|---|---|
| 0 | 4/8（4 个源题全部正确，4 个裸目标题全部错误） | 空库 | `X:units-0`（127 字节）、`X:series-0`（162 字节） | 2/2 准入 |
| 1 | 4/8（series/units 各 2 题在注入后成功；parallel/flow 仍错） | `X:units-0`、`X:series-0` | 其余家族已代表，未重复提取 | — |
| 2 | 4/8（同上） | 同上 | 同上 | — |

E 共 24/24 完整，成功 12/24。提取文本（真实模型返回、已去首尾空白并去掉可选 `Rule:`
前缀）：
- `X:units-0`：“Multiply the thermal resistance in kelvin per watt by one thousand
  to convert it to thermal resistance in millikelvin per watt.”
- `X:series-0`：“Add all thermal resistance values in series in kelvin per watt,
  then multiply by one thousand to report the equivalent thermal resistance in
  millikelvin per watt.”

未提取 parallel/flow：段 0 的源题 `parallel-0`、`flow-0` 也答对，但协议每段至多 2
次提取并优先未代表家族；段 1/2 的 `family_already_represented` 拒绝原因已记入
`extractions.json`。未发生自然退役/负效应；故障分支由隔离夹具测试覆盖。

### 3.2 主动测量与决策

| 段 | 选项与排名 | 选中 | 配对分数 | 后验 | 动作 |
|---|---|---|---|---|---|
| 0 | `X:units-0`(VoI/cost 1.0989e-4) > `X:series-0`(8.547e-5) | `X:units-0` | [1,1] | [1,1,3] | activate |
| 0 | `X:series-0` | `X:series-0` | [1,1] | [1,1,3] | activate |
| 1 | `X:units-0` > `X:series-0`（均 fresh=False） | `X:units-0` | [1,1] | [1,1,5] | hold |
| 1 | `X:series-0` | `X:series-0` | [1,1] | [1,1,5] | hold |
| 2 | 同上 | `X:units-0` | [1,1] | [1,1,7] | hold |
| 2 | 同上 | `X:series-0` | [1,1] | [1,1,7] | hold |

P 探针共 12 个有效配对，全部为 (before=0, after=1)，均值 +1.0，最坏界 [1,1]；两单元
各 6 对，效应表 `effects.json` 均为 `p=0, r=1, mean=1.0`。注意段 0 只有 2 个选项且
均被选中，属于设计内的探索块；段 1/2 的重评显示后验继续累积。

### 3.3 检查点预测与 H 隔离复测

| 检查点 | 库大小 | 预测均值 | 实测均值 | H 完整 | 四格表 |
|---|---|---|---|---|---|
| 1 | 2 | +0.2 | +0.5 | 4/4 | 00:2, 01:2, 10:0, 11:0 |
| 2 | 2 | 0.0 | 0.0 | 4/4 | 00:2, 01:0, 10:0, 11:2 |
| 3 | 2 | 0.0 | 0.0 | 4/4 | 00:2, 01:0, 10:0, 11:2 |

H 合计 12/12 完整，p=0.3333，r=0.25，d=0，mean=+0.1667，bounds [0.1667,0.1667]。
检查点 1 预测低于实测（预测 +0.2 vs +0.5）：原因是段 0 预测将未测的 parallel/flow
交互记 0，且仅按已测 units/series 的 0.4 效应各乘 1/4；H 中 series/units 两题
before→after 由 0 变 1，其余 6 对无变化。检查点 2/3 预测 0 与实测 0 一致，因为段 1/2
没有库变化；但 H 中 before=1/after=1 的 4 对是自然波动/饱和对照，未纳入因果变化。

## 4. 成本与账本

本次 live run（`gpt5101a`）实际：76 次请求，输入 4,173 tokens，输出 510 tokens，合计
4,683 tokens；全部 `finish_reason=stop`，0 失败、0 重试、0 缓存（provider 未返回
`cached_tokens`，记为未知而非伪造 0；`cached_known=0`），`reasoning_tokens` 76 次均
为 0（`reasoning_known=76`）；墙钟 123.45 s，工作 122.87 s；CPU/GPU 设备时间不可观测，
账本零值为占位符。USD 无经审计单价，`usd_upper_bound=null`，不写 0。计入历史 5 次
诊断预留后账本请求数为 81，未知用量预留 10,240 tokens。运行预算上限为 owner 修订
`owner-autonomous-v2`：200 请求 / 1,000,000 tokens / 21,600 s，USD 未知；未自动充值。

探索性校准调用（私有 `/data/yjh/noesis_private/api_ledger.jsonl`，不进入仓库）截至
2026-12-20T16:46Z 共 723 条记录：713 成功、10 失败；646 条有完整 usage，合计输入
88,351、输出 304,192 = 392,543 tokens；77 条无 usage（含失败/旧格式），未计入 token
总量且保留未知。模型分布：GPT-5.4 467、MiniMax-M3.1-Flash 125、DeepSeek-V4.1-Flash
95、GLM-5.3-flash 30、qwen3.8-flash 6。全部为开发校准，未混入 live 证据。

## 5. 独立复算与证据位置

- 封存与原始证据（私有，git 忽略）：`results/phase05a/live/gpt5101a/`（76 个
  `receipt-*.json`、`attempts.jsonl`、`protocol.json`、`decisions.json`、
  `predictions.json`、`pairs.json`、`ledger.json`、`costs.json`、`gate.json` 等）。
- 脱敏公开复算包：`results/phase05a/evidence/gpt5101a/`（协议、清单、决策、预测、
  配对、账本、成本、门禁、脱敏 attempts、原始回执 SHA-256；无密钥、无原始响应体）。
- 独立重放命令：

```bash
cd /data/yjh/NOESIS-live
python3 -m experiments.phase05a.replay --folder results/phase05a/live/gpt5101a \
  --seed 5101 --config experiments/phase05a/pilot.gpt.json
```

重放结果：76 个唯一回执、4,683 tokens、12 个探针对、12 个 H 对与封存值一致；动作
序列 `activate, activate, hold, hold, hold, hold` 与状态机重算一致；`replay_digest=
eb0aaa713aebdde1a75f41316e87476004338e42b74e70f2a50ba14c063173c1`。完整输出保存于
`results/phase05a/evidence/gpt5101a/replay.json`。

## 6. 失败、边界与下一步

- 本运行只支持“一次真实闭环完成且两条知识被独立证据激活并在后续新题注入”的开发
  结论；不宣称未见组合泛化、统计显著或正增益阈值。
- parallel/flow 未在本流中被提取；H 检查点 1 的预测偏差来自未测交互记 0 的保守
  近似。后续 05A-02 需在 3 个独立预锁种子、每流 120 个经验任务上检验覆盖率、稳定性
  与故障恢复，并补齐组合候选与自然退役/拒绝路径。
- I 门仍缺供应商侧独立对账记录；补齐 `review.json`（含 `checked_digest`、
  `receipts_checked`、`provider_audit_reference`）并重跑 `verify` 后，才可宣称全门
  通过。
