# Phase 05B 确认性实验报告（GPT-5.4）

分支 `feat/phase05b`，起始提交 `7f238b5`。本报告只陈述真实调用与封存证据可复算的结果；原始回执、完整答案与私有账本保留在被 `.gitignore` 排除的私有目录，公开脱敏证据位于 `results/phase05b/evidence/`。

## 1. 门禁状态（如实）

| 阶段 | 门禁 | 状态 | 依据 |
|---|---|---|---|
| B1 遗忘收益曲线 | MAE 改进 95% LB > 0 | **PASS** | 预测 MAE=0.3142，朴素线性 MAE=0.5300，改进=0.2159，95% LB=0.1868（16 个 cell cluster，5,000 次重采样）。 |
| B1 | 推荐点 regret 95% UB ≤ 2pp | **PASS** | 预测峰值 k=3，独立 verification 峰值 k=3，regret point=0.0，95% UB=0.0（64 题/16 cluster）。 |
| B1 | 内部峰值优于两端 | **PASS** | verification 上 peak−k0 mean=0.8594 [0.6719, 1.0]；peak−kN mean=0.5313 [0.3125, 0.75]；预测与实测峰值均在内部。 |
| B1 | 平台区/边界报告 | **PASS（描述性）** | 预测与实测平台区均为 k∈{3,4}，对应 f∈{0.625,0.5}，对称差为空，set distance=0，Jaccard=1.0；两端均非峰值。 |
| B2 主动测量 | 决策准确率 ≥ 90% | **PASS** | decision_value 准确率 1.0（8/8），错误=[]。 |
| B2 | 相对高预算参考损失 95% UB ≤ 2pp | **PASS** | decision_value loss mean=−0.03125，95% UB=0.0（负值表示优于 reference）。 |
| B2 | token 节省 95% LB > 0（相对最强简单策略） | **PASS** | 相对 uniform：mean=0.7837，95% LB=0.53125；strategy 2,609 tokens vs uniform 12,062 tokens。 |
| B2 | rollout 减少 ≥ 80% | **PASS** | 相对 full LOO：14 vs 128 次决策请求，减少 0.890625。 |
| B2 | 总学习 token 减少 ≥ 70% | **PASS** | 相对 full LOO：2,609 vs 23,938 tokens，减少 0.8910。 |
| B3 组合泛化 | heldout 配对点 ≥ 3pp 且 95% LB > 0（最强适用基线） | **PASS** | 最强冻结基线 bare（held=0）；noesis−bare mean=0.75，95% LB=0.375（n=32，8 clusters）。 |
| B3 | seen 退化 95% UB ≤ 2pp | **PASS** | bare−noesis mean=−0.75，95% UB=−0.375（负值表示 noesis 更好）。 |
| B3 | 无新硬违规/容量溢出 | **PASS** | violations=0；所有规则 ≤160 字节、prompt ≤2048 字节；15 条件全部 0 违规。 |
| B3 | 组合优于 no_composition | **PASS** | noesis−no_composition mean=0.5，95% LB=0.125；DiD point=1.0 [1.0,1.0]。 |
| B4 非平稳适应 | 累计损失改进 95% LB > 0（最强简单） | **FAIL** | 最强简单 local_active；noesis−local_active mean=−0.015625，95% LB=−0.046875，point=−0.125（8 windows）。noesis 更差。 |
| B4 | 变化后损失改进 95% LB > 0 | **FAIL** | 后 4 窗 mean=−0.03125，95% LB=−0.09375，point=−0.125。 |
| B4 | 无变化控制退化 95% UB ≤ 2pp | **PASS** | 控制种子 8505：mean=0.0，95% UB=0.0（最强 periodic；参考按修正后全部 1.0）。 |
| B4 | 零硬违规 | **PASS** | 两 seed 均 0 违规；planned=412、attempts=412、unique receipts=412；max prompt=537 字节，max rule=140 字节。 |
| B4 总门禁 | 全部通过 | **FAIL** | `gates.all=false`。 |

**结论边界**：B1–B3 通过，B4 未通过，因此本阶段只能得出**静止环境受限（stationary-environment-limited）**的结论，不能宣称完整单底座 Phase 05 通过，也不能宣称非平稳适应成立。Phase 05C 不启动。

外部对账门仍缺供应商侧记录；所有成本只有 token 账本，`usd_upper_bound=null`（无经审计单价，不写 0，也不把 token 节省当成正确性收益）。

## 2. 预测与观测对照

### 2.1 B1 预锁曲线与实测

- 预测器在开发种子 7601–7603 上拟合（48 任务 × 9 个 k = 432 个二值观测，ridge λ=0.05，特征预先固定），确认种子 8501；12 个 shard 的 `prediction.json` 内容完全一致（SHA-256 `10be900e…`）。
- 预锁曲线峰值 k=3；预测平台区 k∈{3,4}。
- 实测（每 k 96 题）全量 pass rate：k0=0.1354, k1=0.2813, k2=0.7500, k3=0.9896, k4=1.0000, k5=0.8021, k6=0.4688, k7=0.4479, k8=0.4792。
- 实测 verification split（每 k 64 题）：k0=0.1406, k1=0.2813, k2=0.7500, k3=1.0000, k4=1.0000, k5=0.7969, k6=0.4844, k7=0.4531, k8=0.4688；verification 峰值 k=3，与预测峰值一致；选择 split 峰值 k=4。
- 预测峰值相对 verification 峰值 regret=0.0 [0.0,0.0]；选择峰值相对 verification 峰值也为 0.0。预测与实测均呈内部峰值；平台区与边界见第 1 节。
- 预测 MAE=0.3142；朴素线性（G(0) 到 G(8) 线性插值）MAE=0.5300；改进 0.2159，95% LB 0.1868、UB 0.2416。

### 2.2 B2 预锁决策与高预算标签

- 高预算独立标签（8 个候选 × 8 对任务，128 次调用）：label truth（add−base delta_sum）E=5, F=3, G=0, H=0, V1=0, V2=0, V5=−3, V6=0；高预算库为 A–F。
- 六个策略在相同候选池/快照下决策均准确率 1.0（8/8），错误=[]；但探测成本差异显著：
  - full_loo：每候选 8 对（128 学习请求，23,938 tokens）。
  - uniform / random：每候选 4 对（64 请求；12,062 / 12,070 tokens）。
  - uncertainty：E3,F3,G4,H4,V1 4,V2 4,V5 5,V6 5（64 请求，11,982 tokens）。
  - multi_fidelity：E10,F10,其余 2（64 请求，11,806 tokens）。
  - decision_value：E3,F3,G0,H0,V1 0,V2 0,V5 1,V6 0（14 请求，2,609 tokens）。
- 评估 pass rate（64 题，A–F 库）：full_loo=0.4375, uniform=0.4375, random=0.40625, decision_value=0.40625, uncertainty=0.390625, multi_fidelity=0.390625, reference=0.375。
- 相对高预算 reference 的 loss（负值更好）：full_loo mean=−0.0625 [−0.15625,0]；uniform 同；random −0.03125 [−0.078125,0]；decision_value −0.03125 [−0.09375,0]；uncertainty/multi_fidelity −0.015625 [−0.046875,0]。
- token 节省（decision_value vs uniform）mean=0.7837，95% LB=0.53125、UB=0.96875；总 token：decision_value 16,121（学习 2,609 + 评估 13,512）vs uniform 25,574、full_loo 37,450。
- 次级门：rollout 减少 0.890625（14 vs 128），总学习 token 减少 0.8910。
- **观测方差披露**：同一 A–F 库在重复评估中出现同任务不同分数（例如 `series-round-5020`、`parallel-round-5120/5121/5122` 等，reference 与各策略评估之间最多 6 题不同）。因此 B2 的“相对 reference 损失”含提供方随机性；本报告不把 0.0625 等点估计说成确定因果效应。

### 2.3 B3 组合泛化预测与实测

- 经验阶段（16 个 seen 任务 × 3 种表示）：composite=1.0, parent_family=0.5, joint=0.5；按预锁 tie 顺序（composite > parent_family > joint）选择 composite。
- 测试阶段（heldout 4 cell × 4 + seen_matched 4 cell × 4 = 32 题，每条件 32 题；15 条件共 480 次调用）：

| 条件 | heldout | seen matched | 规则字节上限 | prompt 字节上限 |
|---|---:|---:|---:|---:|
| bare | 0.0 | 0.5 | 0 | 195 |
| retrieval | 0.0 | 1.0 | 149 | 375 |
| time_frequency | 0.0 | 0.25 | 89 | 316 |
| full_memory | 0.0 | 0.4375 | 99 | 326 |
| autoskill | 0.0 | 0.5 | 160 | 387 |
| no_interaction | 0.0 | 1.0 | 149 | 375 |
| no_active_measurement | 0.0 | 1.0 | 149 | 375 |
| no_composition | 0.0 | 1.0 | 149 | 375 |
| no_forgetting | 0.0 | 0.5 | 99 | 326 |
| parent_family | 0.0 | 1.0 | 149 | 375 |
| parent_mod | 0.25 | 0.0 | 95 | 322 |
| joint | 0.0 | 1.0 | 149 | 375 |
| composite | 1.0 | 1.0 | 122 | 344 |
| equal_length | 0.0 | 0.5 | 122 | 344 |
| **noesis** | **1.0** | **1.0** | **122** | **344** |

- 最强冻结基线（预锁集合 `{bare, retrieval, time_frequency, full_memory, autoskill}`）为 bare（heldout 0）；noesis−bare=0.75，95% LB=0.375、UB=1.0；seen 退化 bare−noesis=−0.75，95% UB=−0.375。
- 组合消融：noesis−no_composition=0.5，95% LB=0.125、UB=0.875；DiD=(heldout 差)−(seen 差)=1.0 [1.0,1.0]。
- 硬违规=0；所有条件规则 ≤160 字节、prompt ≤2048 字节。
- AutoSkill 外部基线：本地 `/data/yjh/AutoSkill_work`，git HEAD `ccfe1669d3a9f461c20acc445eeabcbada6cc9f9`；`autoskill/generalize.py` SHA-256 `2189ae05…`，`autoskill/prune.py` SHA-256 `11740bdba…`；`license_files=[]`（未发现 LICENSE/COPYING）。由于未分配独立 LLM 预算，使用 `generalize_skill` 的确定性回退，按逆序裁剪 operation blocks 到 ≤160 字节；这是保守适配并如实披露。AutoSkill 在 heldout=0、seen=0.5。

### 2.4 B4 非平稳漂移预测与实测

- 设计：8 个窗口，每窗 8 个评估任务；变化窗口 `change_window=4`；种子 8504 在窗口 4 起真实规则从 old 切换到 new；种子 8505 为无变化控制（始终 old）。每窗独立参考任务 8 个。探测任务为每窗一个 both-modifier 任务，old/new 两个 prompt 均按当前真实规则评分；控制器只收到二值正确性反馈，不见版本标签。
- 种子 8504 最终参考 pass rate：`[1.0,1.0,1.0,0.875,1.0,0.875,1.0,0.875]`。
- 种子 8504 逐条件（pass rate 8 窗、累计损失、变化后损失、检测延迟、恢复窗口、误报、探测调用、保留技能、请求/tokens）：

| 条件 | 逐窗 pass rate | 累计损失 | 变化后损失 | 检测延迟 | 恢复窗口 | 误报 | 探测调用 | retained | 请求/tokens |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| continue | 1,1,1,.875,.25,.875,.375,.75 | 1.5 | 1.5 | — | — | 0 | 0 | 1.0 | 64 / 5,966 |
| clear | 0,1,1,.875,1,.875,.375,.875 | 1.625 | .625 | 0 | 0 | 0 | 0 | 1.0 | 64 / 5,816 |
| periodic | 1,1,1,.875,.25,.875,.375,.875 | 1.375 | 1.375 | 3 | — | 0 | 8 | 1.0 | 72 / 6,952 |
| local_active | 1,1,1,.875,1,.875,1,.875 | 0.0 | 0.0 | 0 | 0 | 0 | 4 | 1.0 | 68 / 6,420 |
| **noesis** | 1,1,1,.875,1,.875,.875,.875 | **0.125** | **0.125** | 0 | 0 | 0 | 16 | 1.0 | 80 / 7,872 |

- 最强简单策略为 local_active（累计损失 0.0）；noesis−local_active：point=−0.125，mean=−0.015625，95% LB=−0.046875、UB=0.0（8 窗配对 cluster bootstrap 5,000 次）。变化后 4 窗：point=−0.125，mean=−0.03125，95% LB=−0.09375、UB=0.0。两门均失败（方向为 noesis 更差）。
- **提供方非确定性披露**：窗口 6 任务 `parallel-round-603` 的同一请求哈希 `e54efbd3…` 在 local_active 返回 `'0'`（正确），在 noesis 返回 `'5'`（错误），导致 noesis 窗口 6 pass rate=0.875 而 local_active=1.0；这是 noesis 比 local_active 多出的 0.125 累计损失。该差异不是控制器规则差异，但按真实观测计入结果，不隐藏、不重采样、不挑选。
- 种子 8505 无变化控制（修正后参考全部 1.0）：continue 累计 0.5（逐窗 1,1,1,.875,1,.75,1,.875；64/5,960）；clear 3.25（0,1,1,.875,.125,.75,.125,.875；误报 2；64/5,816）；periodic 0.375（1,1,1,.875,1,.875,1,.875；8 探测；72/6,952）；local_active 0.375（4 探测；68/6,420）；noesis 0.375（16 探测；80/7,872）。noesis 相对最强 periodic 的无变化退化 mean=0.0 [0.0,0.0]；控制门通过。
- 硬违规审计：种子 8504 与 8505 均 planned=412、attempts=412、unique receipts=412、0 违规；max prompt=537 字节、max rule=140 字节；无 pending/interrupted/failed 标记、无重复回执、无 sealed 值跨 shard 不一致、无版本字符串泄漏。
- 结论：noesis 虽然检测延迟 0、恢复窗口 0、无变化控制无退化、零硬违规，但探测调用（16）是 local_active（4）的 4 倍，且累计损失与变化后损失均劣于 local_active；主门与变化后门失败。**不宣称 B4 通过，不宣称非平稳适应成立。**

## 3. 全部强基线、消融与外部方法

- **B1**：预锁预测器 vs 朴素线性基线（G(0) 到 G(N) 线性插值）；预测器显著优于朴素基线（MAE 改进 95% LB=0.1868）。B1 未包含外部方法；所有 k 网格、任务池、选择/验证切分均预锁。
- **B2**：full LOO、uniform、random、uncertainty、multi-fidelity、decision-value；共享同一候选池、同一快照 A–D、同一高预算标签与独立评估参考。最强简单策略按预锁为 uniform；decision-value 在决策准确率、损失、token 节省和次级门全部通过。`no_active_measurement` 等不作为 B2 策略；B2 只比较测量策略，不混入遗忘/组合。
- **B3**：冻结基线 `bare, retrieval, time_frequency, full_memory, autoskill`；消融 `no_interaction, no_active_measurement, no_composition, no_forgetting`；表示控制 `parent_family, parent_mod, joint, composite, equal_length`；完整方法 `noesis`。`equal_length` 使用与组合规则等字节的填充文本，排除纯长度效应；`parent_family/parent_mod/joint` 控制原子拼接；`no_composition` 直接比较组合本身；DiD 同时控制 seen 任务差异。AutoSkill 是本地外部方法适配，无 LICENSE，使用确定性回退（见 2.3）；未宣称其原始在线 LLM 版本结果。
- **B4**：简单基线 `continue`（继承不遗忘）、`clear`（出错后清空重学/翻转）、`periodic`（奇数窗主动探测）、`local_active`（仅上一窗出错后探测）；完整方法 `noesis`（每窗主动探测 + tie-break）。无变化控制种子 8505 同五条件。最强简单为 local_active（8504）或 periodic（8505，累计并列最低按顺序）。B4 无外部方法；`hard_violation_audit` 为硬约束审计。

## 4. 关键发现与失败边界

1. **B1**：在 House-v3 小整数精确算术、8 单元库、固定 k 网格和 GPT-5.4 条件下，预锁曲线成功预测内部峰值（k=3）与平台区（k=3,4），且优于朴素线性基线；这支持“遗忘/保留单元数量存在非单调收益”的有限结论。边界：任务族/修饰符/模型/解码设置固定，未覆盖更大库、其他模型、其他任务域或训练动态。
2. **B2**：在 8 候选、16 评估任务、固定快照与高预算标签下，decision-value 以 14 次决策调用达到与 full LOO 相同的决策准确率（1.0），并相对 uniform 显著节省 token（95% LB=0.53125），相对 full LOO 显著减少 rollout/token；但提供方在相同请求上存在非确定性，重复评估出现分数波动，故结果应理解为该固定实例/预算下的决策效率证据，而非普遍保证。
3. **B3**：noesis 在 heldout 组合上达到 1.0，显著优于最强冻结基线 bare（0.0，95% LB=0.375），seen 无退化，DiD=1.0；组合消融显著下降（no_composition held=0），说明收益依赖组合表示而非单纯上下文长度（equal_length held=0）或单原子集合（parent_family/parent_mod/joint held=0/0.25/0）。AutoSkill 适配基线在 heldout=0、seen=0.5，且无 LICENSE、使用确定性回退，不能代表 AutoSkill 完整在线能力。边界：仅 4 个 heldout cell、32 题、8 个 seen cell，任务域和原子集合固定。
4. **B4**：**失败**。noesis 虽然检测与恢复指标表面为 0，但相对最强简单 local_active 的累计损失和变化后损失 95% LB 均小于 0（更差）；主要原因是 noesis 每窗探测（16 次）多于 local_active（4 次），且窗口 6 的同一请求在 noesis 下出现提供方非确定性错误，使 noesis 多损失 0.125。clear 在控制种子出现 2 次误报且累计损失 3.25；periodic 检测延迟 3、未恢复；continue 累计损失 1.5。无变化控制未退化（0.0 [0.0,0.0]）。因此 B4 不能支持非平稳适应结论；只能报告“静止环境受限”。
5. **过程缺陷与修复（如实披露）**：
   - B1：live 864 次调用完成后，分析脚本出现调用后缺陷；未重新调用，改为从封存 attempts/receipts 只读重建 `recovered_results.json`，无 `results` seal。当前工作树代码与封存协议哈希不同（见第 6 节）。
   - B2：分析脚本在调用后修复并写出 `analysis.json`；当前代码哈希与封存不同；重复评估方差已披露。
   - B3：主进程在 DiD bootstrap 处崩溃（ZeroDivision），未重跑 live；从封存 shard00 的 test/experience 数据只读重算 `analysis.json`，并修正 held/seen cell 分离；当前代码哈希与封存不同。
   - B4：发现并修复多处评分/控制参考/符号缺陷：真实版本判定、old/new probe 按当前真值评分、控制参考窗口 4–7 prompt 版本错误、`loss_diff` 符号、硬违规审计与 planned 计数。修复后删除旧 buggy B4 数据（405 次调用 / 38,405 tokens，已披露并排除于 canonical 合计），对两 seed 重新 live 运行，并对控制参考窗口 4–7 新增 32 次 `reference-correction` 调用。最终结果由只读 `--reanalyse` 生成，当前 `run_b4.py` 哈希与封存不同；不重新打开封存目录调用 Provider。
   - B4 控制参考修正：原种子 8505 参考在窗口 4–7 使用 new prompt 却按 old 真值评分；新 `reference-correction` 用 old prompt 重新采集 32 次（2,852 输入 / 128 输出 / 2,980 tokens），最终参考全部 1.0，`reference_correction_used=true`。原参考行仍封存保留，未删除。

## 5. 完整 API / token / 成本账本

### 5.1 05B 确认性阶段（canonical，全部真实 live）

| 阶段 | 目录数 | 请求 | 输入 tokens | 输出 tokens | 总 tokens | 失败 | unique receipts |
|---|---:|---:|---:|---:|---:|---:|---:|
| B1 seed8501 | 12 | 864 | 137,508 | 3,549 | 141,057 | 0 | 864 |
| B2 seed8502 | 54 | 974 | 189,093 | 3,896 | 192,989 | 0 | 974 |
| B3 seed8503 | 16 | 528 | 39,270 | 2,216 | 41,486 | 0 | 528 |
| B4 seed8504 + seed8505 + correction | 78 | 856 | 77,516 | 3,430 | 80,946 | 0 | 856 |
| **确认合计** | 160 | **3,222** | **443,387** | **13,091** | **456,478** | **0** | **3,222** |

- B2 974 请求构成：labels 128（23,938 tokens）+ 六个学习策略 398（74,467 tokens）+ 七个评估 448（94,584 tokens，每个 64 请求/13,512 tokens）；B2 总 192,989 tokens。
- B3 528 请求构成：experience 48（3,858 tokens）+ test 480（37,628 tokens）；总 41,486 tokens。
- B4 856 请求构成：seed8504 412（38,986 tokens）+ seed8505 412（38,980 tokens）+ reference-correction 32（2,980 tokens）；总 80,946 tokens。两 seed 的每条件请求/token 见 2.4；seed8505 含修正共 444 请求/41,960 tokens。
- 旧 buggy B4 运行：405 请求 / 38,405 tokens，已删除原始数据、排除于 canonical 合计，仅作历史披露（`results/phase05b/evidence/discarded_old_b4.json`）。
- 所有 5,992 条 05B attempts 均 `mode=live`、`model=GPT-5.4`、`requested=GPT-5.4`、`http=200`、`finish=stop`、`answer` 非空、无重复 receipt；`failed=0`；`cached_known=0`、`reasoning_known` 为已知计数，`usd_upper_bound=null`。B1 的 `wallMs=0` 是只读重建占位，不是实际墙钟。

### 5.2 05B 开发过程（dev，全部真实 live）

| 分组 | 目录数 | 请求 | 输入 | 输出 | 总 tokens | 失败 |
|---|---:|---:|---:|---:|---:|---:|
| 开发/校准（b1/b2/b3/b4 之外的目录） | 1,048 | 2,770 | 441,680 | 11,630 | 453,310 | 0 |

- 05B 开发 + 确认合计：5,992 请求 / 885,067 输入 / 24,721 输出 / 909,788 tokens / 0 失败（`results/phase05b/evidence/costs.json` 逐目录可查）。
- 05A-01 live：76 请求 / 4,173 输入 / 510 输出 / 4,683 tokens / 0 失败。
- 05A-02：开发 aborted/superseded 1,084 请求 / 84,331 输入 / 6,341 输出 / 90,672 tokens；三条干净流 810 请求 / 67,563 输入 / 4,464 输出 / 72,027 tokens；05A-02 合计 1,894 请求 / 151,894 输入 / 10,805 输出 / 162,699 tokens / 0 失败。
- 05A 合计：1,970 请求 / 156,067 输入 / 11,315 输出 / 167,382 tokens / 0 失败。
- 05A + 05B 合计：**7,962 请求 / 1,041,134 输入 / 36,036 输出 / 1,077,170 tokens / 0 失败**。
- 04R：本次无 live 调用（仅离线/阻塞检查）；成本为 0。
- 私有账本 `/data/yjh/noesis_private/api_ledger.jsonl`（从不提交，与实验 attempts 分开）：723 行；713 行有 usage（`usage` schema 646 行 392,543 tokens；`usaged` schema 67 行 25,643 tokens；合计 418,186 tokens），10 行未知。此前 `PHASE05A_01_REPORT.md` 只统计了 `usage` schema（392,543 / 77 未知），此处按完整 schema 修正说明；该账本包含开发/校准等调用，不等同于 live 确认调用合计。
- **USD**：无经审计 tariff，全部 `usd_upper_bound=null`；不把 token 数换算为 USD，不写 0。

## 6. 协议哈希、代码状态与复现

- 公开脱敏证据：`results/phase05b/evidence/`（`README.md`、`checksums.json`、`manifest.json`、`costs.json`、`attempts_sanitized.jsonl`、`protocol_hashes.json`、B1–B4 JSON/CSV、`figures/*.png|pdf`）。原始答案、回执正文、凭据、私有账本、`.evaluation/seed` 均不在公开包中；`.gitignore` 排除 `/live/` 与 `/private/`。
- **封存协议哈希与当前代码哈希不同**：封存 `protocol.json` 记录调用时 `core.file_hashes`（`Path.read_text()` 的 SHA-256）；当前工作树因调用后的分析/恢复修复而不同。例如 B4 封存 `run_b4.py=9e35c6fb…`、修正运行 `cb35886b…`，当前 `1f544c1d…`；B1 封存 `bbd73ab2…`，当前 `93ac49d2…`；B2 封存 `194478a0…`，当前 `5ad91441…`；B3 封存 `e9395d53…`，当前 `00f21d3e…`；共同封存的 `core.py=2ecc7988…`、`provider.py=f34f1e39…`、`shards.py=9419d601…`、`world.py=b2a03184…`、`world4.py=3db600c8…` 与当前均不同。完整对照见 `results/phase05b/evidence/protocol_hashes.json`。封存文件是“当时调用了什么”的 canonical 记录；不得通过 Provider 重开已封存目录，B1/B3/B4 最终分析均为只读重建/重算。
- 复现命令（使用 `/data/yjh/conda_envs/agent_pipeline/bin/python` 或系统 python3；只读证据/图不需要 API key）：
  - `cd /data/yjh/NOESIS-live`
  - `python3 experiments/phase05b/export_evidence.py`
  - `/data/yjh/conda_envs/agent_pipeline/bin/python experiments/phase05b/figures.py`
  - B4 只读重算：`python3 -m experiments.phase05b.run_b4 --reanalyse`（不发起网络调用；会重写 `results/phase05b/live/b4/seed8504|8505/analysis.json`，属私有目录）
  - 单元测试：`python3 -m unittest discover -s experiments/phase05b -p 'test_*.py' -v`（8/8 通过）；`NOESIS_FREEZE_ROOT=/data/yjh/NOESIS node --test` 对 05B/05A 现有测试运行（此前 40/40 通过；05B 目录无独立 `.test.mjs`）。
  - 05B live 原始运行命令为 `python3 -m experiments.phase05b.run_b1` / `run_b2` / `run_b3` / `run_b4`；由于当前代码与封存协议不同且封存目录只读，**不要**用这些命令重开已封存种子目录；如需新 live 复验必须使用新种子/新目录并重新锁协议。
- 分支与提交：`feat/phase05b`（起始 `7f238b5`）；本报告与公开证据/导出/绘图脚本随后在同一分支提交。远端 `origin` 推送此前出现 HTTPS 超时，最终状态见 `git log`/`git status` 与最终报告；未提交任何私有 live、密钥、原始回执或私有账本。
- 验证：`world.validate` 1600/0、`world4.validate` 960/0（此前执行）；05B Python 测试 8/8；04R Python 测试（conda 环境）16/16；Node 40/40（此前执行）。

## 7. 剩余 NMI 工作

1. **B4 重设计**：需要在不依赖提供方非确定性的前提下重新预锁控制器与更强/更公平的简单基线；明确探测预算惩罚或固定总调用预算，并预锁参考/纠正流程（避免事后发现 prompt 版本错误）。在独立新种子上重复 B4；当前 B4 失败不可通过事后挑选或重采样修复。
2. **B1/B2/B3 外部复验**：换模型/更大库/更多 cell 与独立种子；B1 需报告系数不确定性与 leave-one-dev-seed-out；B2 需处理提供方随机性（重复评估或方差建模）；B3 需扩展 heldout cell 与原子集合，并获取有 LICENSE 的外部方法实现或明确其确定性回退限制。
3. **协议一致性**：为每个确认性阶段在调用前锁定最终分析代码与版本化提交，避免调用后修改导致协议哈希漂移；保留只读恢复路径，但最终确认性结果应尽量由未漂移代码直接写出并封存 `results`。
4. **外部对账与 USD**：获取供应商侧记录完成 `verified` 对账；取得经审计 tariff 后再报告 USD 上界，当前保持 `null`。
5. **04R 与 05C**：04R 仅有离线/阻塞证据，G1–G5 仍需授权 roster/预算与 live 端点；05C 因 B4 失败且 04R 未完整通过而保持 BLOCKED，不启动。

## 8. 证据文件索引

- `results/phase05b/evidence/b1/`：`analysis.json`, `prediction.json`, `rows.json`, `curve.csv`
- `results/phase05b/evidence/b2/`：`analysis.json`, `labels.json`, `evals.json`, `decisions.json`, `probe_counts.csv`, `costs.csv`
- `results/phase05b/evidence/b3/`：`analysis.json`, `experience_selection.json`, `test_results.json`, `rates.csv`, `costs.csv`
- `results/phase05b/evidence/b4/`：`seed8504_analysis.json`, `seed8504_conditions.json`, `seed8504_reference.json`, `seed8505_analysis.json`, `seed8505_conditions.json`, `seed8505_reference.json`, `seed8505_reference_correction.json`, `per_window.csv`, `audit.json`, `correction_disclosure.json`
- `results/phase05b/evidence/figures/`：`b1_forgetting_curve`, `b2_cost_frontier`, `b2_probe_allocation`, `b3_compositional_generalization`, `b4_drift_recovery`, `b4_cumulative_loss`（PNG+PDF）
- `results/phase05b/evidence/costs.json`、`attempts_sanitized.jsonl`、`protocol_hashes.json`、`accounting_context.json`、`checksums.json`
