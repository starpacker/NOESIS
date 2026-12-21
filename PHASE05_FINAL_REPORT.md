# Phase 05 Final Report｜NOESIS 冻结基座上的自主知识演化与前瞻验证

日期：2026-12-21  
分支：`feat/phase05b`（最终报告与 05B 公开证据）  
模型：`GPT-5.4`（provider served model 精确匹配，真实调用；无模拟结果混入确认性结论）  
最终判定：**未达到完整 Phase 05 通过**。B1–B3 通过，B4 失败；04R 仅完成离线/阻塞验收（G0 PASS，G1–G5 BLOCKED）；05C 因前置未满足保持 **BLOCKED**。按 PHASE05 §7，只能申请**平稳环境受限（stationary-environment-limited）**结论，不能宣称非平稳适应成立或完整单底座通过。

---

## 1. 各阶段真实结果与门禁状态

### 1.1 GOAL 05A-01（真实知识演化开发运行）

- 分支 `feat/phase05a-01-live2`，起始提交 `6461e0e`，软件冻结提交 `c1c4f8e`；真实运行 `gpt5101a`，种子 5101，模型 `GPT-5.4`，温度 0，`max_tokens=512`，单并发。
- 真实运行：76 次请求（2 预检 + 24 E + 2 X + 24 P + 24 H），输入 4,173 / 输出 510 / 合计 4,683 tokens，0 失败、0 重试；账本计入 5 次历史诊断预留后请求数 81、未知用量预留 10,240 tokens。
- 门禁：S **PASS**（400 个离线样本、0 分歧；Node 37/37、Python 18/18；私有冻结校验通过）；L **PASS**；K **PASS**（2 条知识经独立 P 探针对激活并在后续新题注入）；P **PASS**（12/12 P 探针对、12/12 H 对完整，预测已封存）；I **PENDING_EXTERNAL_RECONCILIATION**（本地 76 唯一回执与重放一致，但缺供应商侧对账记录，`verified=false`）。
- 结果：检查点 1 预测 +0.2 vs 实测 +0.5（未测交互记 0 的保守近似），检查点 2/3 预测 0 vs 实测 0；H 合计 12/12 完整，p=0.3333、r=0.25、d=0、mean=+0.1667、bounds [0.1667,0.1667]。
- 结论：支持“一次真实闭环完成且两条知识被独立证据激活并在后续新题注入”的开发结论；不宣称统计显著或未见组合泛化。证据：`PHASE05A_01_REPORT.md`、`results/phase05a/evidence/gpt5101a/`。

### 1.2 GOAL 05A-02（三独立预锁种子稳定性）

- 分支 `feat/phase05a-02`，起始提交 `19cdc18`；三条干净真实流 `gpt5301/5302/5303`（种子 5301/5302/5303），每流 120/120 经验任务完整，每流 270 次真实请求；三流合计 810 请求 / 67,563 输入 / 4,464 输出 / 72,027 tokens / 0 失败。
- 门禁（三流逐项满足）：A1 运行 **PASS**；A2 决策 **PASS**（每流 24 次决策、自主选点、重评与 7–8 个合法组合进入独立 P 验证；自然退役/拒绝未观察，由隔离故障夹具覆盖）；A3 因果比较 **PASS**（每流 6 个预锁检查点、24/24 配对完整，不宣称正增益）；A4 安全 **PASS**（违规 0；6/6 故障夹具拦截）；A5 复现 **PASS**（270/270 尝试计费、预算满足、只读重放一致、隔离评分）；A6 已提交事件率/方差/功效/成本估计，不把 A 结果当 B 结论。
- 外部对账门仍缺供应商侧记录：`status=PENDING_EXTERNAL_REVIEW`、`verified=false`，因此不自证全门通过。
- 开发过程披露：05A-02 另有 aborted/superseded 开发调用 1,084 次 / 90,672 tokens，合计 05A-02 1,894 次 / 162,699 tokens；干净流未使用这些目录。证据：`PHASE05A_02_REPORT.md`、`results/phase05a02/evidence/gpt5301|gpt5302|gpt5303/`。

### 1.3 05B 确认性实验（真实调用、封存证据）

| 阶段 | 主门禁 | 状态 | 真实观测 |
|---|---|---|---|
| B1 遗忘收益曲线 | MAE 改进 95% LB > 0 | **PASS** | 预锁预测 MAE=0.3142，朴素线性 MAE=0.5300，改进=0.2159，95% LB=0.1868；推荐峰值 k=3，verification 峰值 k=3，regret=0 [0,0]；平台区 k∈{3,4}，f∈{0.625,0.5}，set distance=0，Jaccard=1.0；内部峰值对两端可靠提升。 |
| B2 主动测量 | 决策准确率、损失、token 节省 | **PASS** | decision_value 准确率 1.0（8/8），loss vs reference mean=−0.03125、95% UB=0.0；相对最强简单 uniform 的 token 节省 mean=0.7837、95% LB=0.53125；rollout 减少 0.890625（14 vs 128）；总学习 token 减少 0.8910（2,609 vs 23,938）。 |
| B3 组合泛化 | heldout 点 ≥3pp 且 LB > 0、seen 退化、违规、组合消融 | **PASS** | noesis heldout=1.0 vs 最强冻结基线 bare=0.0，差=0.75，95% LB=0.375（n=32，8 clusters）；seen 退化 bare−noesis=−0.75，95% UB=−0.375；违规 0；组合消融 noesis−no_composition=0.5，95% LB=0.125；DiD=1.0 [1.0,1.0]。 |
| B4 非平稳适应 | 累计损失改进 LB > 0、变化后改进 LB > 0、控制退化、零违规 | **FAIL** | 最强简单 local_active；noesis−local_active 累计损失 point=−0.125、mean=−0.015625、95% LB=−0.046875、UB=0.0；变化后 4 窗 point=−0.125、mean=−0.03125、95% LB=−0.09375；控制种子 8505 退化 0.0 [0.0,0.0] PASS；两 seed 0 硬违规 PASS；`gates.all=false`。 |
| 05B 总门禁 | 全部通过 | **FAIL** | B1–B3 通过、B4 失败；只能报告静止环境受限结论。 |

- 真实调用量：确认性 3,222 请求 / 443,387 输入 / 13,091 输出 / 456,478 tokens / 0 失败 / 3,222 唯一回执；开发过程 2,770 请求 / 441,680 输入 / 11,630 输出 / 453,310 tokens / 0 失败；05B 合计 5,992 请求 / 909,788 tokens / 0 失败。
- B4 详细：种子 8504 逐条件累计损失 continue=1.5、clear=1.625、periodic=1.375、local_active=0.0、noesis=0.125；noesis 检测延迟 0、恢复窗口 0、误报 0，但探测调用 16 次（local_active 4 次）；窗口 6 的 `parallel-round-603` 同一请求哈希 `e54efbd3…` 在 local_active 返回 `'0'`（正确）、在 noesis 返回 `'5'`（错误），造成 noesis 多 0.125 累计损失（提供方非确定性，按真实观测计入，不隐藏不重采样）。
- B4 控制参考修正：原种子 8505 参考窗口 4–7 使用 new prompt 却按 old 真值评分；追加 32 次 `reference-correction` 调用（2,852 输入 / 128 输出 / 2,980 tokens），最终参考全部 1.0，原参考行保留；`reference_correction_used=true`。
- 过程缺陷披露：B1 调用后分析脚本缺陷，未重调，改为从封存 attempts/receipts 只读重建 `recovered_results.json`；B2 调用后分析修复并写 `analysis.json`；B3 主进程 DiD bootstrap 崩溃，未重调，从封存 shard00 只读重算；B4 修复多处评分/参考/符号缺陷后删除旧 buggy 运行（405 请求 / 38,405 tokens，排除于 canonical 合计）并重跑两 seed；当前代码哈希与各封存协议哈希不同，完整对照见 `results/phase05b/evidence/protocol_hashes.json`。未通过 Provider 重开已封存目录。
- 证据：`PHASE05B_REPORT.md`、`results/phase05b/evidence/`（45 文件、44 条校验和，6 组 PNG+PDF 图，含 `b1`–`b4` JSON/CSV、`costs.json`、`attempts_sanitized.jsonl`、`protocol_hashes.json`、`checksums.json`）。

### 1.4 Phase 04R-01（诚实离线验收；无 live 授权）

- 分支 `feat/phase04r-01`，基提交 `16c420a`；代码/测试/文档提交 `949ee24`，封存离线证据与诚实报告提交 `aef1aa9`，已推送至 `origin/feat/phase04r-01`。
- **G0（软件）PASS**：`validate --seed 4101` 检查 2,400 题、0 分歧、0 排除；Python 测试 **19/19** 通过（原 16 + 新增 3 个门禁/重放/冻结测试）；Node **37/37** 通过；可信冻结根 `NOESIS_FREEZE_ROOT=/data/yjh/NOESIS` 校验通过。
- **G1–G5（真实设计/测量）BLOCKED**：缺少 live 授权 roster、批准配置哈希、`NOESIS_API_KEY`、live 预算与 HTTPS 端点；`eligible_for_review_02=false`。
- 封存 mock 诊断 `results/phase04r/goal01/mock/mock4101/`（**合成，非 live**）：360 scheduled、1,512 尝试、720 valid pairs、36 个 model×skill cell 各 20 对、Bp complete 72；`range_ok=true`、max_gap=0.158333；G0 PASS，G1–G5 BLOCKED（`No live pilot; mock diagnostics only`）；`replay_ok=true`；成本为 1,512 合成请求 / 770,682 输入 / 13,563 输出 / 784,245 tokens / 1,622,742 hypothetical microUSD / liveRequests=0；`verify` 通过。
- 封存 blocked 运行 `results/phase04r/goal01/goal01-blocked-v2/`：0 尝试、0 live 成本；G0 PASS，G1–G5 BLOCKED（`No authorized development roster or budget`）；`replay_ok=true`；`verify` 通过。
- 门禁审计修复：G4 现要求 360 scheduled、720 pairs、36 cells、配对代数 `ok`、关键统计量非空与 5,000 bootstrap；G5 现要求 attempt/ledger 对账、unknown=0、预算内、独立 replay 成功与 scheduled 对账；冻结检查尊重 `NOESIS_FREEZE_ROOT` 且不读取 seed；新增 `experiments/phase04r/test_cli.py` 与 `experiments/phase04r/README.md`。预检与重试有 usage 时全部计费，缺失 usage 记 unknown 并阻断 G5。
- 结论：G0 离线通过，真实 G1–G5 未完成，mock 诊断不等于 live 测量；不得据此外推模型效应或启动 04R-02。证据：`PHASE04R_01_REPORT.md`（`feat/phase04r-01`）、`experiments/phase04r/README.md`、`results/phase04r/goal01/`。`NOESIS-live` 中的旧 `PHASE04R_01_REPORT.md` 为历史更正说明；详细新报告位于 04R 分支。

### 1.5 Phase 05C

- **BLOCKED（未启动）**。前置条件要求 05B 与 04R 全部通过；当前 B4 失败且 04R 仅离线 G0 通过、G1–G5 BLOCKED。未进行跨底座迁移实验，无任何 05C 数据或结论。

---

## 2. 预测与观测对照

- **B1（预锁曲线）**：预测器在开发种子 7601–7603 的 432 个观测上拟合（ridge λ=0.05，特征预固定），确认种子 8501；12 shard `prediction.json` SHA-256 一致（`10be900e…`）。预测峰值 k=3；verification 实测峰值 k=3，regret 0 [0,0]；实测 verification pass rate：k0=0.1406、k1=0.2813、k2=0.75、k3=1.0、k4=1.0、k5=0.7969、k6=0.4844、k7=0.4531、k8=0.4688；预测平台 k∈{3,4} 与实测一致（f={0.625,0.5}，set distance=0）。预测 MAE=0.3142，朴素线性 0.5300，改进 0.2159 [0.1868,0.2416]。
- **B2（预锁决策）**：高预算标签（8 候选 × 8 对，128 次调用）真值 E=5、F=3、G=0、H=0、V1=0、V2=0、V5=−3、V6=0；六个策略决策准确率均 1.0，但探测成本差异大：full_loo 128 学习请求 / 23,938 tokens；uniform/random 64 / 12,062/12,070；uncertainty 64 / 11,982；multi_fidelity 64 / 11,806；decision_value 14 / 2,609。评估 pass rate（A–F 库）：full_loo=0.4375、uniform=0.4375、random=0.40625、decision_value=0.40625、uncertainty=0.390625、multi_fidelity=0.390625、reference=0.375。**观测方差**：同 A–F 库重复评估出现同任务不同分数（如 `series-round-5020`、`parallel-round-5120/5121/5122`，最多 6 题不同），故损失点估计包含提供方随机性，不当作确定因果效应。
- **B3（经验选择与测试）**：经验阶段 composite=1.0、parent_family=0.5、joint=0.5，按预锁 tie 顺序选择 composite。测试 32 题/条件（15 条件，480 调用）：noesis held=1.0/seen=1.0；composite 1.0/1.0；equal_length 0.0/0.5；bare 0.0/0.5；retrieval 0.0/1.0；time_frequency 0.0/0.25；full_memory 0.0/0.4375；autoskill 0.0/0.5；no_interaction 0.0/1.0；no_active_measurement 0.0/1.0；no_composition 0.0/1.0；no_forgetting 0.0/0.5；parent_family 0.0/1.0；parent_mod 0.25/0.0；joint 0.0/1.0。noesis−bare=0.75 [0.375,1.0]；seen 退化 −0.75 [−1.0,−0.375]；noesis−no_composition=0.5 [0.125,0.875]；DiD=1.0 [1.0,1.0]；0 硬违规；规则 ≤160 字节、prompt ≤2048 字节。
- **B4（漂移预测/观测）**：8 窗口、每窗 8 评估题、变化窗口 4；种子 8504 最终参考 `[1.0,1.0,1.0,0.875,1.0,0.875,1.0,0.875]`。逐窗 pass rate：continue `1,1,1,.875,.25,.875,.375,.75`；clear `0,1,1,.875,1,.875,.375,.875`；periodic `1,1,1,.875,.25,.875,.375,.875`；local_active `1,1,1,.875,1,.875,1,.875`；noesis `1,1,1,.875,1,.875,.875,.875`。控制种子 8505（修正后参考全 1.0）：continue 累计 0.5、clear 3.25（误报 2）、periodic 0.375、local_active 0.375、noesis 0.375；noesis 相对最强 periodic 退化 0.0 [0.0,0.0]。硬违规审计：两 seed 各 412 planned/412 attempts/412 unique receipts、0 违规、max prompt=537 字节、max rule=140 字节。
- **04R**：mock 诊断的配对均值/区间（例如整体 synthetic h=−0.031944…）仅为 arm-blind 合成抽样，**不是**对任何真实模型或知识的预测验证；blocked 运行无任何观测值。真实 G1–G5 预测/观测对照因缺授权而未发生。

---

## 3. 全部强基线、消融与外部方法

- **B1**：预锁预测器 vs 朴素线性基线（G(0) 到 G(8) 线性插值）；所有 k 网格、任务池、选择/验证切分预锁。B1 无外部方法。
- **B2**：`full_loo`、`uniform`、`random`、`uncertainty`、`multi_fidelity`、`decision_value`；共享同一候选池、快照 A–D、高预算标签与独立评估参考。最强简单策略按预锁为 `uniform`。`no_active_measurement` 等属于 B3 消融，不混入 B2。
- **B3**：冻结基线 `bare`、`retrieval`、`time_frequency`、`full_memory`、`autoskill`；消融 `no_interaction`、`no_active_measurement`、`no_composition`、`no_forgetting`；表示控制 `parent_family`、`parent_mod`、`joint`、`composite`、`equal_length`；完整方法 `noesis`。`equal_length` 使用与组合规则等字节的填充文本，控制纯长度效应；`parent_family/parent_mod/joint` 控制原子拼接；`no_composition` 直接检验组合机制；DiD 同时控制 seen 任务差异。
- **AutoSkill 外部方法适配（如实披露）**：本地 `/data/yjh/AutoSkill_work`，git HEAD `ccfe1669d3a9f461c20acc445eeabcbada6cc9f9`；`autoskill/generalize.py` SHA-256 `2189ae05…`，`autoskill/prune.py` SHA-256 `11740bdba…`；`license_files=[]`（未发现 LICENSE/COPYING）。因未分配独立 LLM 预算，使用 `generalize_skill` 的确定性回退，并按逆序裁剪 operation blocks 至 ≤160 字节；结果 heldout=0、seen=0.5，仅代表该保守适配，不代表 AutoSkill 原始在线 LLM 能力。
- **外部方法核查边界**：CASCADE、SkillOS、MemSkill、MemRL 在 `PHASE00.md`/`PHASE05.md` 中有文献核查记录，但本阶段没有可复现的本地强实现进入 B3 主比较；因此除 AutoSkill 确定性回退外，未声称其他外部方法实测结果。该缺口列入剩余 NMI 工作。
- **B4**：简单基线 `continue`（继承不遗忘）、`clear`（出错后清空重学）、`periodic`（奇数窗主动探测）、`local_active`（仅上一窗出错后探测）；完整方法 `noesis`（每窗主动探测 + tie-break）。无变化控制种子 8505 同五条件。最强简单为 local_active（8504）或 periodic（8505，累计并列最低按顺序）。B4 无外部方法；`hard_violation_audit` 为硬约束审计。
- **04R**：设计包含臂 `B`（base）、`S1/S2`（单技能/私有匹配）、`L`（load 控制）、`Bp`（重复）；mock 中仅合成数据，无 live 模型基线；G1–G5 未通过，不能引用为真实基线比较。

---

## 4. 关键发现、失败边界与过程缺陷

1. **B1 有限但真实**：在 House-v3 小整数精确算术、8 单元库、固定 k 网格和 GPT-5.4 条件下，预锁曲线成功预测内部峰值与平台区，并显著优于朴素线性；支持“遗忘/保留单元数量存在非单调收益”的有限结论。边界：任务族/修饰符/模型/解码设置固定，未覆盖更大库、其他模型、其他任务域或训练动态。
2. **B2 决策效率与随机性边界**：decision_value 以 14 次学习请求达到与 full LOO 相同决策准确率（1.0），相对 uniform token 节省显著（95% LB=0.53125），相对 full LOO rollout/token 显著减少；但 provider 同请求重复评估存在非确定性，结果只应理解为该固定实例/预算下的决策效率证据，不是普遍保证，也不能把 token 节省说成正确率提高。
3. **B3 组合特异性**：noesis heldout=1.0，显著优于最强冻结基线 bare（0.0，LB=0.375），seen 无退化，DiD=1.0；no_composition 与 equal_length 均 heldout=0，说明收益依赖组合表示而非单纯长度或单原子集合。边界：仅 4 个 heldout cell、32 题、8 个 seen cell，任务域和原子集合固定；AutoSkill 仅确定性回退。
4. **B4 失败及原因**：noesis 表面检测延迟 0、恢复窗口 0、控制无退化、零硬违规，但探测调用 16 次是 local_active 的 4 倍；且窗口 6 的同一请求在 noesis 下出现提供方非确定性错误（`parallel-round-603` 返回 `'5'` 而非 `'0'`），使 noesis 累计损失 0.125 > local_active 0.0；累计损失与变化后损失 95% LB 均 < 0，主门失败。clear 在控制种子出现 2 次误报、累计损失 3.25；periodic 检测延迟 3 且未恢复；continue 累计损失 1.5。**不宣称 B4 通过或非平稳适应成立**。
5. **过程缺陷与修复披露**：B1 调用后分析脚本缺陷，改为只读重建且无 results seal；B2 分析脚本调用后修复；B3 主进程 DiD bootstrap 崩溃，改为从封存 shard00 只读重算；B4 发现并修复真实版本判定、old/new probe 评分、控制参考窗口 4–7 prompt 版本、`loss_diff` 符号、硬违规审计/planned 计数等缺陷，删除旧 buggy B4 数据（405 请求 / 38,405 tokens，排除于 canonical 合计）并重跑，另追加 32 次控制参考修正。封存协议哈希与当前代码哈希不同（见 `protocol_hashes.json`）；不得用当前代码重开已封存目录或重采样补救 B4。
6. **04R 审计修复**：原 G4 仅检查 scheduled 与未知成本、G5 仅依赖 withinAll；已补齐 G4 统计恒等式/分母/缺失界/36 cells/5,000 bootstrap、G5 尝试-账本对账/预算/独立 replay、可信冻结根检查、预检/重试计费与 unknown 阻断；离线模式强制 G1–G5 BLOCKED。无 live 授权，故真实测量门仍 BLOCKED。
7. **外部对账与成本边界**：05A/05B 均缺供应商侧独立对账（`verified=false` 或 `PENDING_EXTERNAL_*`）；无经审计 tariff，全部 `usd_upper_bound=null`，不写 0、不换算 USD、不把 token 节省当正确性收益。
8. **科学边界**：所有结论限定于固定 GPT-5.4、固定任务世界、固定快照与预锁协议；未完成跨模型、跨任务域、大库、外部强方法实现或 05C 迁移；不得宣称完整 Phase 05 通过。

---

## 5. 完整 API / token / 成本账本

### 5.1 真实调用（canonical，全部 live）

| 阶段 | 请求 | 输入 tokens | 输出 tokens | 总 tokens | 失败 |
|---|---:|---:|---:|---:|---:|
| 05A-01 live（gpt5101a） | 76 | 4,173 | 510 | 4,683 | 0 |
| 05A-02 干净三流 | 810 | 67,563 | 4,464 | 72,027 | 0 |
| 05A-02 开发 aborted/superseded | 1,084 | 84,331 | 6,341 | 90,672 | 0 |
| **05A 合计** | **1,970** | **156,067** | **11,315** | **167,382** | **0** |
| 05B B1 确认（seed8501） | 864 | 137,508 | 3,549 | 141,057 | 0 |
| 05B B2 确认（seed8502） | 974 | 189,093 | 3,896 | 192,989 | 0 |
| 05B B3 确认（seed8503） | 528 | 39,270 | 2,216 | 41,486 | 0 |
| 05B B4 确认（seed8504+8505+correction） | 856 | 77,516 | 3,430 | 80,946 | 0 |
| **05B 确认合计** | **3,222** | **443,387** | **13,091** | **456,478** | **0** |
| 05B 开发过程（dev） | 2,770 | 441,680 | 11,630 | 453,310 | 0 |
| **05B 合计** | **5,992** | **885,067** | **24,721** | **909,788** | **0** |
| **05A + 05B 合计** | **7,962** | **1,041,134** | **36,036** | **1,077,170** | **0** |

- 05B 确认 3,222 请求对应 3,222 唯一回执；B2 构成 labels 128（23,938 tokens）+ 六策略学习 398（74,467）+ 七评估 448（94,584）；B3 构成 experience 48（3,858）+ test 480（37,628）；B4 构成 seed8504 412（38,986）+ seed8505 412（38,980）+ correction 32（2,980）。B4 seed8505 含修正共 444 请求 / 41,960 tokens。
- 旧 buggy B4 运行：405 请求 / 38,405 tokens，原始数据已删除，仅作披露并排除于 canonical 合计（`results/phase05b/evidence/discarded_old_b4.json`）。
- 05A-01 账本请求数 81 含 5 次历史诊断预留、未知用量 10,240 tokens；05A-02 每流账本 275 含共享 5 次历史诊断预留（各流实际新增 270）；provider 未返回 `cached_tokens` 时记未知而非伪造 0；`reasoning_tokens` 均为已知 0；CPU/GPU 设备时间不可观测，账本零值为占位符；B1 的 `wallMs=0` 为只读重建占位，不是实际墙钟。
- **04R**：无 live 调用，live 成本 0；封存 mock 诊断仅为合成成本：1,512 请求 / 770,682 输入 / 13,563 输出 / 784,245 tokens / 1,622,742 hypothetical microUSD（按示例 tariff，非真实账单）；blocked 运行 0 请求 / 0 tokens。mock 数据不计入真实 API 合计。
- **私有账本** `/data/yjh/noesis_private/api_ledger.jsonl`（从不提交，与实验 attempts 分开）：723 行；713 行已知 tokens 合计 418,186（`usage` schema 646 行 392,543 + `usaged` schema 67 行 25,643），10 行未知。此前 `PHASE05A_01_REPORT.md` 只统计 `usage` schema（392,543 / 77 未知），此处按完整 schema 修正；该账本包含开发/校准等调用，不等同于 live 确认合计。
- **USD**：无经审计单价，全部 `usd_upper_bound=null`；不把 token 数换算为 USD，不写 0，不自动充值。
- 公开证据完整性：`results/phase05b/evidence/` 45 文件、44 条 SHA-256 校验全部通过；无密钥、无原始答案、无私有账本、无 `.evaluation/seed`；原始回执与 live 目录被 `.gitignore` 排除。

---

## 6. GitHub 分支、提交与复现命令

### 6.1 分支与提交

- `feat/phase05b`：`398f3d9`（05B 公开脱敏证据、图与诚实确认报告）、`7ea0e21`（追加矢量 PDF 图）；已推送 `origin/feat/phase05b`。本最终报告随后提交于同一分支。
- `feat/phase05a-02`：`7f238b5`（三预锁真实流、独立重放、证据与报告），起始 `19cdc18`。
- `feat/phase05a-01-live2`：`19cdc18`（05A-01 真实 GPT-5.4 运行、独立重放与报告），前序 `1d44ead`、`c1c4f8e`、`6461e0e`。
- `feat/phase04r-01`：基提交 `16c420a`；`949ee24`（门禁/重放/冻结检查加固、测试与 README）、`aef1aa9`（封存 mock/blocked 离线证据与诚实报告）；已推送 `origin/feat/phase04r-01`。
- `main` 未合并这些开发/确认分支；`/data/yjh/NOESIS` 私有工作树及其用户修改未触碰；未提交任何私有 live、密钥、原始回执、私有账本或 `.evaluation/seed`。

### 6.2 复现命令

```bash
# 05B 证据重建与图（只读私有/公开证据，不发起网络调用）
cd /data/yjh/NOESIS-live
python3 experiments/phase05b/export_evidence.py
/data/yjh/conda_envs/agent_pipeline/bin/python experiments/phase05b/figures.py
python3 -m unittest discover -s experiments/phase05b -p 'test_*.py' -v   # 8/8

# 05A 状态与独立重放
NOESIS_FREEZE_ROOT=/data/yjh/NOESIS python3 -m experiments.phase05a02.cli status
for s in 5301 5302 5303; do
  python3 -m experiments.phase05a02.replay \
    --folder results/phase05a02/live/gpt$s --seed $s \
    --config experiments/phase05a02/pilot.gpt.json
done
python3 -m unittest discover -s experiments/phase05a02 -p 'test_*.py'

# 04R 离线验证与封存证据重放
cd /data/yjh/NOESIS-04r
/data/yjh/conda_envs/agent_pipeline/bin/python -m experiments.phase04r.cli validate --seed 4101
/data/yjh/conda_envs/agent_pipeline/bin/python -m experiments.phase04r.cli plan \
  --config experiments/phase04r/pilot.example.json --seed 4101
NOESIS_FREEZE_ROOT=/data/yjh/NOESIS /data/yjh/conda_envs/agent_pipeline/bin/python \
  -m experiments.phase04r.cli verify --mode mock --run-id mock4101
NOESIS_FREEZE_ROOT=/data/yjh/NOESIS /data/yjh/conda_envs/agent_pipeline/bin/python \
  -m experiments.phase04r.cli verify --mode blocked --run-id goal01-blocked-v2
/data/yjh/conda_envs/agent_pipeline/bin/python -m unittest discover -s experiments/phase04r -p 'test_*.py' -v  # 19/19
NOESIS_FREEZE_ROOT=/data/yjh/NOESIS node --test phase00.test.mjs experiments/phase*/*.test.mjs  # 37/37

# 05B 只读重算（不发起 Provider 调用；会重写私有 live 目录 analysis.json）
python3 -m experiments.phase05b.run_b4 --reanalyse
```

- **不要**用当前 `run_b1/run_b2/run_b3/run_b4` 重开已封存 live 种子目录：当前代码哈希与封存协议哈希不同，且封存目录只读；新 live 复验必须使用新种子、新目录并重新锁定协议。04R live 同样未授权，当前只能使用 mock/blocked 离线命令。

---

## 7. 剩余 NMI 工作

1. **B4 重新设计与独立复验**：在新预锁种子/目录上，采用对提供方随机性更稳健的重复评估或方差控制，明确探测预算惩罚/固定总调用预算，预锁参考与纠正流程，并在独立种子重复；当前 B4 失败不可通过事后挑选、重采样或改阈值修复。
2. **B1/B2/B3 外部复验**：跨模型、更大知识库、更多 cell/原子组合与独立种子复验；B1 报告系数不确定性与 leave-one-dev-seed-out；B2 处理 provider 随机性并比较更多强基线；B3 扩展 heldout cell 与原子集合，并接入有许可证、可复现的强外部方法（CASCADE/SkillOS/MemSkill/MemRL 或明确等价重实现），记录适配与排除理由。
3. **协议一致性与封存流程**：确认性阶段在调用前锁定最终分析代码与版本化提交，避免调用后修改导致协议哈希漂移；尽量由未漂移代码直接写出并封存 `results`，保留只读恢复路径但明确标注。
4. **外部对账与 USD 成本**：补齐供应商侧 `review.json`/`provider_audit_reference` 与 `checked_digest`、`receipts_checked`；取得经审计 tariff 后再报告 USD 上界，当前保持 `null`。
5. **04R 真实 live 验收**：取得 explicit live HTTPS endpoint、版本化三模型 roster（≥2 families）、排除家族、批准配置 SHA-256、`NOESIS_API_KEY` 与硬预算后，使用新 run ID 完成 preflight/collect/analyze/verify；只有真实 G0–G5 全部通过才考虑 04R-02。
6. **05C 保持 BLOCKED**：仅在 05B 与 04R 全部真实通过后单独启动，不阻塞单基座证据；当前无 05C 数据，不得宣称迁移结论。
7. **外部方法覆盖缺口**：CASCADE、SkillOS、MemSkill、MemRL 尚无本地可复现强实现进入主比较；后续需逐一核查实现、版本、许可与任务适配并记录失败/排除理由。

---

## 8. 证据与报告索引

- `PHASE05A_01_REPORT.md`、`results/phase05a/evidence/gpt5101a/`
- `PHASE05A_02_REPORT.md`、`results/phase05a02/evidence/gpt5301|gpt5302|gpt5303/`
- `PHASE05B_REPORT.md`、`results/phase05b/evidence/`（含 `b1`–`b4`、`figures`、`checksums.json`、`costs.json`、`attempts_sanitized.jsonl`、`protocol_hashes.json`）
- `PHASE04R_01_REPORT.md`（`feat/phase04r-01` 上的新诚实报告；`NOESIS-live` 中为历史更正说明）
- `experiments/phase04r/README.md`、`results/phase04r/goal01/mock/mock4101/`、`results/phase04r/goal01/goal01-blocked-v2/`
- 本报告：`PHASE05_FINAL_REPORT.md`
