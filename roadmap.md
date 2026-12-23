# NOESIS 研究路线图 v3.0

2026-12-20 · 目标期刊 Nature Machine Intelligence · 当前执行 [GOAL 05A-01](GOAL_05A_01.md)

**科学问题**　冻结模型权重、经验不断到来而验证预算有限时，智能体能否事前预测一次知识干预对未来任务的影响，并据此决定学习、组合、重测或遗忘？

主线为知识形成 → 交互与遗忘 → 主动测量 → 闭环控制 → 独立组合泛化。模型升级是独立扩展。v3 修订执行依赖及遗忘定义，保留 [v2 原文](https://github.com/starpacker/NOESIS/blob/4828b90963206efd2e0b9e60c96286f854180621/roadmap.md) 供追溯。旧版新颖性、期刊、基线和效果断言均需单独核实。以下数学假设、指标与计划不代表已有结果。

## 0. 证据与执行状态

| 阶段 | 当前证据 | 允许的下一步 |
|---|---|---|
| [00](PHASE00.md)、[01](PHASE01.md) | 历史审计、验证理论与算符 | 继承冻结分割、独立求解视图、Σ 与账本 |
| [02](PHASE02.md)、[02.5](PHASE02_5.md)、[03](PHASE03.md) | 受控恢复、历史噪声和档案分析 | 在真实流验证结构、量程、偏置、策略收益与全成本 |
| [04](PHASE04.md)、[04.5](PHASE04_5.md) | 部分支持。旧试点 102 次请求、64 次失败。新增 Pilot-01 为固定输出演示 | Gate 04 未通过，不得宣称识别反转或达成成本目标 |
| [04R-01](PHASE04R_01_REPORT.md) | G0 历史报告通过，G1–G5 live BLOCKED | 独立运行[测量任务](GOAL_04R_01.md)，不得复用 05A 数据作确认 |
| [05A](PHASE05.md) | 已批准开发，尚未验收 | 冻结基座、空库、真实调用、可重放干预 |
| 05B / 05C | 未验收 | B 的协议可先设计，确认运行等 A 完成。C 等 04R 与 B |
| [06](GOAL_06.md) | 契约 GOAL_06.md 已执行；G0/G4 PASS，G1/G2/G3/G5/G6 FAIL；见 [PHASE06_REPORT.md](PHASE06_REPORT.md) | 不得将 FAIL 记为 PASS；未自动进入 07 |

**判定原则。** 模拟、历史档案、真实开发和独立确认各用独立目录及身份。写出报告、软件测试通过或生成 gate.json 均不能替代真实实验。每个主张绑定预测封存、原始事件摘要、分母、成本、错误与可执行复算脚本。证据不全时不得用另一阶段替代。

**货币口径（Phase 06 起）。** 依 GOAL_06 第 7 节，货币成本、费率、发票与外部计费核对在 Phase 06 前瞻性地不再纳入验收范围；缺失 USD 保持 null，不得估算价格或据此阻断科学实验，也不得追溯将历史成本依赖 gate 标为 PASS。请求/令牌计数、失败记录、模型身份与运行预算仍作为完整性与公平性证据保留。

## 1. 统一数学骨架（The Unifying Formalism）

为避免“四阶段各自为政”或“符号装饰”，NOESIS 全部理论均围绕**同一个核心数学对象——知识库效用泛函（Knowledge Utility Functional）**展开：

设候选知识单元集合 $\mathcal{K} = \{k_1, \dots, k_N\}$，每条知识表征为四元组 $k_i = (c_i, b_i, \Sigma_i, \ell_i)$，分别对应触发/适用条件、可执行的程序或声明体、合法性/安全域与上下文长度成本。代理的库配置由二值向量 $\mathbf{x} \in \{0,1\}^N$ 表示。对于任务分布 $\mathcal{D}$ 与预算约束 $B = (B_{\rm ctx}, B_{\rm eval})$，效用由**两阶段耦合过程**决定：
1. **检索与路由阶段**：$\mathbf{z}(q;\mathbf{x}) \sim \mathcal{R}_M(q; \mathbf{x})$ 从库中选择进入上下文的子集（受 $|\mathbf{z}|$ 与检索拥挤效应约束）；
2. **上下文执行与安全约束阶段**：在给定执行顺序/组合 $\pi(\mathbf{z})$ 下产生带成本与风险惩罚的净效用。

由此，全篇理论锁定在以下统一目标函数上：
$$\boxed{U_M(\mathbf{x}; \mathcal{D}, B) = \mathbb{E}_{q \sim \mathcal{D},\, \mathbf{z}\sim \mathcal{R}_M(q;\mathbf{x})} \Big[ \tilde{U}_M(\mathbf{z}; q) - \lambda_{\rm cost} C_M(\mathbf{z}; q) - \lambda_{\rm risk} \mathcal{V}_{\Sigma}(\mathbf{z}; q) \Big]}$$
* **Phase 01** 研究如何从经验流 $\mathcal{E}$ 构造可靠的原子空间 $\mathcal{K}$ 与安全边界 $\Sigma$；
* **Phase 02** 刻画 $U_M(\mathbf{x})$ 的分解展开结构及对遗忘率 $f$ 的响应 $G(f)$；
* **Phase 03** 刻画以最小实验成本 $C(q)$ 恢复 $U_M(\mathbf{x})$ 关键参数的样本复杂度；
* **Phase 04** 刻画 $U_M(\mathbf{x})$ 随模型能力矢量 $\mathbf{m}(M)$ 演化的缩放与不变量规律。

---

## 2. 分阶段实施路线图（Phases 00–07）

### Phase 00 — Research Foundation, Leakage Audit & Verification Spectrum
**核心目标：** 建立经得起 NMI 审稿人“显微镜审计”的数据、验证体系与可复现研究底座。
* **2026 前沿全景与原创性边界审计**：系统对齐 *CASCADE*（NMI 2026）、*SkillOS* / *MemSkill* / *MemRL*（NeurIPS 2026）、*AutoSkills*、*SkillsBench* 等工作，明确界定本工作的理论原创性边界。
* **原有资产审计与清洗**：全面审计 AutoSkills 代码库、执行轨迹与剪枝日志，排查验证器泄漏（Verifier Leakage）、数据时间/预训练记忆污染、统计检验多重比较偏差及 Token 计费口径不公问题。
* **建立全成本审计账本（Total Cost Accounting）**：统一定义学习总开销（包含轨迹生成、LLM 知识提取、Judge 评分、代理模型训练、主动实验查询以及跨模型重校准的全部 Token 与 Wall-clock）。
* **构建三类可控验证环境**：(1) 具有精确解析解的合成组合环境（用于检验理论边界）；(2) 确定性外部验证环境（代码/符号/数值求解器）；(3) 含偏置代理裁判的开放环境。

**Gate 00：** 完成开源基准与内部轨迹审计报告，确立公平预算计费协议与无泄漏测试基准。

---

### Phase 01 — Knowledge Formation & Non-Oracle Identifiability Theory
**核心目标：** 建立经验到知识映射的数学算符，定量回答“没有标准答案（Oracle）时，知识何时能被可靠提取、何时会发生幻觉固化”。

$$\boxed{\mathfrak{F}_{M, V, \mathcal{D}, B}: (\mathcal{E}, \mathcal{K}_{\rm old}) \longrightarrow (\mathcal{K}_{\rm new}, \mathcal{J}, \Sigma)}$$

* **形式化知识单元与验证谱系**：定义知识行为充分性（Behavioral Sufficiency）与**验证可观测性谱系** $V(\delta, \sigma^2, \rho)$（从零偏确定性验证器 $\delta=0$，到部分执行反馈，再到存在系统性偏置 $\delta>0$ 的无监督 LLM Judge）。
* **核心理论推导**：
  1. **非 Oracle 可辨识性与偏置放大定理**：推导在无外部真值校验时，知识形成算符 $\mathfrak{F}$ 发生“错误技能自激固化（False-Positive Ratchet）”的临界条件（以裁判偏差 $\delta$、信号信噪比与知识复用率表达），解释 *Ratchet* 与 *SkillsBench* 的失效机制。
  2. **跨轨迹不变量提取准则**：证明通过反事实轨迹对比、中间守恒量/类型一致性检验以及安全性约束域 $\Sigma$ 绑定，可以在不依赖终局 Oracle 的条件下将有效偏差压缩至临界阈值以下。
* **五类基础算符定义**：严格定义提取（Extract）、抽象（Abstract）、整合（Consolidate）、组合（Compose）与遗忘/退役（Retire）算符的代数性质与域保持条件。

**Gate 01：** 给出非 Oracle 可辨识性上下界定理，并在受控合成环境中复现并预测“裁判偏置相变拐点”。  
**Deliverable:** Knowledge Formation Operator & Identifiability Bounds under Imperfect Verification.

---

### Phase 02 — Decomposed Knowledge Interaction Landscape & Predictive Forgetting Theory
**核心目标：** 解耦知识相互作用的物理机制，定量预测“组合悬崖”与“有益遗忘”的精确边界。

将库配置向量 $\mathbf{x}$ 的上下文内净效用分解为**三项耦合结构**：
$$\boxed{\tilde{U}_M(\mathbf{z}; q) = \phi_M\Big( \underbrace{U_0(q) + \sum_i h_i(q) z_i + \sum_{i<j} J_{ij}(q) z_i z_j + \sum_{i<j<k} J_{ijk}(q) z_i z_j z_k}_{\text{残差结构交互项 } \boldsymbol{\theta}} - \underbrace{\Psi_M\big(\text{Load}(\mathbf{z}) - B_{\rm ctx}\big)}_{\text{全局上下文容量/注意力饱和项}} \Big)}$$
结合外部检索稀释机制 $\mathcal{R}_M(q;\mathbf{x})$（库规模越大，触发域重叠导致的路由竞争熵越高）：
* **检索拥挤 vs. 逻辑交互解耦**：利用**触发条件重叠超图（Trigger-Overlap Hypergraph）**分离两类负向作用——(a) 检索路由稀释引起的全局拥挤效应；(b) 同场景激活引起的逻辑冲突、程序过度约束或安全误演化（$J_{ij} < 0$）。
* **稀疏性检验与低阶假设**：严格检验“在扣除检索路由竞争与上下文长度饱和包络 $\Psi_M$ 后，残差交互张量 $\boldsymbol{\theta}$ 是否呈现强稀疏、模块化与低阶主导特性”（允许被证伪）。
* **遗忘–泛化响应理论**：定义单知识**边际排斥价值（Marginal Exclusion Value, ${\rm MEV}_i$）**与系统级遗忘响应曲线：
  $G_{\rm exact}(k; M, \mathcal{D}, B, \mathcal{J}) = \max_{|\mathbf{x}| = k} U_M(\mathbf{x}) - U_M(\mathbf{1})$$
  其中 k 为实际留存数，f=(N−k)/N。删除一条可获益当且仅当 G_exact(N−1)>0。旧式 |x|≤k 的可行集合随 k 缩小而嵌套，不能用来证明倒 U。改用定长最优值，与 [computeForgettingCurve](src/landscape/index.mjs) 的按基数分组一致。实际策略另测 G_π(k)=E[U(S_π,k)]−U(全库)，要求每个候选库恰有 k 条。允许单调、平坦、多峰和边界最优，离散比较，不求原点导数。

**Gate 02：** 仅凭部分交互图特征，定量预测“从未见过组合的知识子集”的效用符号与排名，并在独立分布上准确命中“最优遗忘比例 $f^*$”。  
**Deliverable:** Decomposed Knowledge Interaction Hypergraph & Predictive Forgetting–Generalization Theory.

---

### Phase 02.5 — Pre-Architecture Theory Falsification Gate（关键前置哨卡）
**核心目标：** 在投入 Phase 05 大规模确认实验前，用最小算力对三大核心假说进行残酷的证伪性检验。
* 利用 Phase 00 整理的历史 AutoSkills 轨迹与轻量级合成组合环境，直接验证：
  1. 扣除 $\mathcal{R}_M$ 与 $\Psi_M$ 后，残差交互系数是否确实满足稀疏恢复条件（如 $k$-sparse 能量占比 $\ge 80\%$）？
  2. 在非理想 Judge 噪声水平下，理论预测的最优剪枝拐点与穷举真值拐点偏差是否可控？
  3. 跨模型效用变化是否可由低维模型能力特征预测？
* **决策规则**：若局部假设被证伪（例如真实高阶项无法忽略或某类任务呈现非稀疏稠密耦合），立即修正 Phase 02/03 展开基函数或触发超图分组先验，避免带着错误假设硬造系统。

---

### Phase 03 — Knowledge Measurement Complexity & Multi-Fidelity Active Recovery
**核心目标：** 建立有限实验预算下恢复知识交互结构的样本复杂度理论，并用多保真度主动设计实现数量级降本。

$$\boxed{\mathbf{y}_{\rm full} = \Phi_{\mathcal{H}} \boldsymbol{\theta} + \boldsymbol{\epsilon}_{\rm noise} + \boldsymbol{\delta}_{\rm bias}, \qquad q^* = \arg\max_q \frac{\mathbb{E}[\Delta \mathcal{R}_{\rm decision}(q)]}{C(q)}}$$

* **结构化稀疏恢复与样本复杂度界**：
  * 结合触发超图 $\mathcal{H}$ 将潜在交互参数空间从 $O(N^2)$ 压缩至局部邻域 $O(N \cdot d_{\max})$；
  * 推导在**存在有偏代理噪声 $\delta_{\rm bias}$** 与**有限预算**下，以高概率正确判定所有知识“保留/遗忘/合并”决策的样本复杂度上界与信息论下界。
* **多保真度控制变量（Multi-Fidelity Control Variates）验证体系**：
  * **Fidelity-0（零 Rollout 历史挖掘）**：从已有执行轨迹直接抽取中间激活与归因证据；
  * **Fidelity-1（局部检索/前缀行为探针）**：只测试检索命中率、前几步工具调用格式或局部子目标（成本仅为完整 Rollout 的 5%–15%）；
  * **Fidelity-2（完整 Rollout 校准）**：作为无偏锚点，与低保真度观测构成控制变量方差缩减估计器，防止纯代理评估（如 *SkillEval*）的分布外失真。
* **决策价值导向（VoI）的序贯主动实验与早停**：不再均匀采样所有知识，而是只对决策边界附近（$\text{sign}({\rm MEV}_i)$ 不确定度最高）且信息性价比最大的组合实验 $q^*$ 分配完整 Rollout。

**Gate 03（严格全成本口径下的量化指标）：**
| Metric | Target | 明确对比基线与审计口径 |
| :--- | :--- | :--- |
| 完整 Rollout 数量 | **−80%** | 对比全量 Leave-One-Out 消融及标准在线策展（如 SkillOS / AutoSkills 等效验证循环） |
| 总学习 Token 消耗 | **−70%** | **全成本口径**（计入代理模型推理、轨迹挖掘、探针测试与主动实验选择的全部 Token） |
| 知识保留/遗忘决策准确率 | **≥90%** | 以高预算穷举/留一真值决策为金标准 |
| 相对高成本最优策展的性能损失 | **≤2 pp** | 对比算力无上限（5× 预算）的暴力子集优化上限 |

**Deliverable:** Measurement Complexity Bounds (under Biased Observers) & Multi-Fidelity Active Utility Predictor.

---

### Phase 04 / 04R — 跨模型知识迁移与测量极限

保留原 Gate 04。完全未参与拟合的新家族强模型上预测未测技能排序、识别正转负，并以严格低于 15% 的同等精度全流程 token 成本完成重校准。详见 [04R 的 A–E 与 T1/T2](PHASE04R.md)。只有 04R-01 通过才能进入 04R-02。临界点、低维漂移、交互稳定性和对数复杂度均待检验。历史任务正确率不能替代技能增益。

### Phase 05 — 冻结基座的自主知识演化

以 [完整协议](PHASE05.md) 为准。A 从[首个执行目标](GOAL_05A_01.md)建立证据链，随后扩展到独立流与真实决策覆盖。B 验证预测性遗忘、测量成本、未见组合和环境漂移。单基座路径不调用跨模型控制器。C 仅在 04R 完整验收和 B 通过后集成。原“全部最强基线”愿景改为预先列出可复现且适用的对手、锁定最强对照、完整披露各比较与无法复现项，禁止事后择弱。分开报告各项结论。

### Phase 06 — 独立跨领域验证

05B 通过后，冻结单基座算法，在独立计算物理与形式或算法数学任务上复验。前者用数值参考、残差和守恒检验，后者用编译或精确求解器。新领域须另做泄漏、许可、验证器与预算审计。未完成 C 时，排除跨模型主张。原第三领域留作独立扩展，不用多个低功效演示代替主实验。

> 2026-12-22 执行记录：本分支以 `GOAL_06.md` 的预测性激活/干扰理论契约执行，冻结单基座之外的两个模型身份（GPT-5.4、Claude-5-opus）、三个任务族（routing、算术、图 held-out）。独立确认 `conf-01`：G0 PASS（7624 行、7624 原始回执独立重建）；G4 PASS；G1/G2/G3/G5/G6 FAIL（G2 相对 Brier 提升 +0.088 未达 +0.10 阈值；G3 near16−far16 为负；G6 regret +0.078 超过 0.02 pp）。详见 [PHASE06_REPORT.md](PHASE06_REPORT.md) 与 [PHASE06_PLAN.md](PHASE06_PLAN.md)；上段旧计划描述保留作历史对照，不覆盖其原始地位。

> 2026-12-23 执行记录（Round-2 重试，保留 Round-1 原样）：新包 `experiments/phase06_v2/` 与 `results/phase06_v2/`，修正 token+字符双重匹配、提示 16,000 字节上限、公共 BIG-bench `novel_systems` 数据族（conversion 拟合 / chain_conversion 留出，graph 仅诊断），全新种子与锁定。独立确认 `conf-02`（48 个新世界、2 个冻结模型身份、7584 行、7584 原始回执独立重建，G0 PASS）：G4 PASS；G1/G2/G3/G5/G6 FAIL（G2 相对 Brier 提升 −0.027；G1 far16−neutral16 无族达到 −0.05；G3 无族达到 +0.02；G5 chain_conversion 两个模型均为负；G6 regret +0.076 超过 0.02 pp）。探索性 pilot `pilot-v2-01..19` 与公开数据集选择过程在 [PHASE06_RETRY_PLAN.md](PHASE06_RETRY_PLAN.md) 中披露；详见 [PHASE06_RETRY_REPORT.md](PHASE06_RETRY_REPORT.md)。未开始 Phase 07。

**Gate 06**　两个领域分别报告组合留出主效应、成本、负迁移、违规、失效区域和差异区间。跨域优势须逐域满足预锁标准。失败时缩小论文适用域。

### Phase 07 — 论文证据核对

主图依次展示闭环与观测量、知识形成及偏置、遗忘预测与真实扫描、主动测量前沿、未见组合收益、漂移与失效边界。04R/05C 仅在证据充足时加入。每图附可复算数据与命令，逐条核查理论假设、对照版本、训练污染、公开范围、成本和负结果。只有完成独立复算、主张与证据逐项一致后才进入投稿审阅。
