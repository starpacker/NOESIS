下面为你重构并升级为 **NOESIS v2.0 完整立项与冲击 *Nature Machine Intelligence (NMI)* 的研究路线图**（可直接作为团队立项宪章与论文框架），并在后半部分附上**作为 NMI 立项专家的深度理论构建指引**，拆解建立这套定量理论最核心的数学抓手、可证伪关键点与避坑策略。

---

# Part I. NOESIS — Research Roadmap v2.0 (NMI-Ready Edition)

**Target Journal:** *Nature Machine Intelligence* (Article)  
**Working Title:** *A predictive theory of knowledge formation, interaction, and co-evolution in artificial agents*  
**核心科学定位：** 不是提出“又一个会攒技能的 Agent”，而是建立一套**解释、定量预测并最优控制人工智能体在有限预算下知识形成、干涉、遗忘、测量与跨模型演化**的统一科学理论，并由理论直接导出自主演化架构 NOESIS。

---

## 0. 文献坐标与核心贡献（Why NOESIS & Why NMI）

### 0.1 2026 年领域困局与 NOESIS 的历史位置
截至 2026 年末，Agent 自主技能与记忆演化领域已经形成清晰的三层格局，但正处于**“经验系统繁荣、定量理论真空”**的临界点：
1. **系统工程层**：*CASCADE*（*NMI*, Dec 2026）、*AutoSkills / SkillX*、*SkillOS* / *MemSkill* / *MemRL*（*NeurIPS 2026*）已证明 Agent 可以通过反思与 RL 策略持续积累和筛选技能，并在科学任务中实现跨模型复用。
2. **实证诊断层**：*SkillsBench*、*Agent Skills Can Be Harmful*、*Demystifying Agent Skills*、*Ratchet*、*The Blind Curator* 与 *Knowledge-Boundary Law* 等研究在 2026 年揭示了一系列反直觉现象——**技能增加导致“组合悬崖（Composition Cliff）”、库扩容导致检索精度断崖暴跌、无 Oracle 时自主剪枝发生“裁判坍塌”、技能 65.7% 靠“程序锚定”而非“事实注入”、模型升级后部分旧技能反而致害**。
3. **理论缺失层（NOESIS 专属生态位）**：现有工作只回答了“*能做（Systems）*”或“*会坏（Diagnostics）*”，**没有任何框架能够从数学上解释这些失败边界，更无法在运行前定量预测未见知识组合的效用、最佳遗忘拐点、最小测量样本量以及模型升级后的效用符号反转**。

### 0.2 五大核心贡献（Sharpened Contributions for NMI）
| 维度 | 核心贡献（Contribution） | 解决的关键科学悖论 | 与 2026 前沿工作的本质区分 |
| :--- | :--- | :--- | :--- |
| **C1. 形成与可辨识理论** | 建立带**验证信道参数（偏差 $\delta$、方差 $\sigma^2$）**的知识形成算符 $\mathfrak{F}$，推导无外部 Oracle 条件下知识可辨识性界限与**偏置放大相变定理**。 | 为何无外部校验器时自生成技能平均失效、LLM Judge 会引发淘汰雪崩？ | 首次用数学刻画 *Ratchet* / *SkillsBench* 发现的“无校验幻觉固化”阈值，并给出基于多轨不变量的稳定提取条件。 |
| **C2. 分解交互与遗忘理论** | 提出**“检索竞争 + 上下文容量饱和 + 残差结构交互”**三层分解的知识效用景观 $U_M(\mathbf{x})$，推导**遗忘–泛化倒 U 型相变函数** $G(f)$ 与最优库容边界 $N^*$。 | 为何知识越多性能反而断崖式下降（组合悬崖）？何时遗忘反而显著提升泛化？ | 超越传统语义图谱与简单 Shapley 归因，首次从理论上将“检索稀释/注意力饱和”与“真实逻辑协同/冲突”解耦并定量预测遗忘拐点。 |
| **C3. 测量复杂度与主动恢复** | 将知识价值评估形式化为**触发超图约束下的多保真度稀疏恢复**，给出信息论样本复杂度上下界，设计基于决策期望收益（VoI）的序贯实验策略。 | 如何不用暴力的 $O(N)$ 或 $O(2^N)$ Rollout 即可精准判断海量知识的留存与组合价值？ | 相比 *SkillOS*（盲目试错 RL）与 *SkillEval*（纯无执行启发式），在严格的**全成本–准确率帕累托前沿**上实现理论可证的降本增效。 |
| **C4. 模型–知识共演化定律** | 将基础模型解耦为**三维能力向量** $\mathbf{m}(M)=(\kappa_{\rm param},\kappa_{\rm proc},\kappa_{\rm ctx})$，建立补偿型/程序锚定型/环境型知识的**效用缩放与符号反转律**及 $O(\log N)$ 跨模型重校准机制。 | 基础模型升级后，哪些外部知识依然不可替代、哪些冗余、哪些会反转为负干扰？ | 超越 *CASCADE* 的经验迁移与静态“知识边界律”，实现跨代未见大模型上的零/少样本效用景观预测与免全量重测剪枝。 |
| **C5. 理论导出闭环与跨界科学验证** | 由 C1–C4 严格导出带**安全/合法性约束**的自主演化架构 **NOESIS**，在强客观验证器支撑的跨学科科学任务上实现超越最强基线的组合能力涌现。 | 一套纯理论推导的自主知识组织与实验闭环能否真正产生跨任务结构的新科学求解能力？ | 在匹配严格总计算预算下，首次用同一套定量理论统一解释系统行为并在真实科学推理上击败 CASCADE、AutoSkills 与 SkillOS。 |

---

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
- [x] Phase 04R-01: Mock infrastructure verification completed (Gate Reports 0-5 generated).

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
  $$G(f; M, \mathcal{D}, B, \mathcal{J}) = \max_{|\mathbf{x}| \le (1-f)N} U_M(\mathbf{x}) - U_M(\mathbf{1})$$
  推导 $G'(0) > 0$（**有益遗忘区间**）的充要条件，并给出最优留存规模 $N^*$ 的解析/半解析预测公式。

**Gate 02：** 仅凭部分交互图特征，定量预测“从未见过组合的知识子集”的效用符号与排名，并在独立分布上准确命中“最优遗忘比例 $f^*$”。  
**Deliverable:** Decomposed Knowledge Interaction Hypergraph & Predictive Forgetting–Generalization Theory.

---

### Phase 02.5 — Pre-Architecture Theory Falsification Gate（关键前置哨卡）
**核心目标：** 在投入 Phase 05 大规模系统开发前，用最小算力对三大核心假说进行残酷的证伪性检验。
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

### Phase 04 — Model–Knowledge Co-Evolution & Cross-Model Recalibration
- [x] Phase 04R-01: Mock infrastructure verification completed (Gate Reports 0-5 generated).
**核心目标：** 揭示基础模型能力演化如何重塑外部知识的价值版图，实现免全量重测的跨模型知识迁移与剪枝。

$$\boxed{U_M(\mathbf{x}; \mathcal{D}, B) \approx \mathcal{T}\big(\mathbf{m}(M),\, \boldsymbol{\theta}_{\rm inv}(\mathcal{K}, \mathcal{D}),\, B\big)}$$

* **基础模型能力的三维解耦**：拒绝粗糙的“参数量单轴假设”，将模型能力刻画为三个正交可测维度：
  $$\mathbf{m}(M) = \big(\kappa_{\rm param}(M),\; \kappa_{\rm proc}(M),\; \kappa_{\rm ctx}(M)\big)$$
  分别代表（零技能）参数化知识覆盖度、多步程序执行稳定性、以及长上下文抗干扰容量。
* **三类知识的机理分类与效用相变预测**：
  1. **补偿型知识（Compensatory）**：弥补参数化知识盲区——随 $\kappa_{\rm param}$ 提升呈单调衰减，当新模型内化该知识后可能因冗余/陈旧反转为**负效用**；
  2. **程序锚定型知识（Procedural Anchoring）**：规范工作流与工具调用——对中等 $\kappa_{\rm proc}$ 模型带来最大正增益，但对顶尖推理模型可能因“过度限制探索路径”产生**效用符号反转（$h_i: + \to -$）**；
  3. **环境/私有不变量知识（Environmental / Irreducible）**：本地工具协议、私有数据约束、特定物理边界——效用保持**跨模型高度不变**。
* **不变量发现与 $O(\log N)$ 跨模型重校准**：
  * 检验任务逻辑层的结构交互拓扑（$J_{ij}$ 的正负协同模式）在多大程度上具有跨模型不变性；
  * 当基座模型从 $M_1$ 升级为全新未参与拟合的强模型 $M_2$ 时，仅需在 $O(\log N)$ 个锚定探针任务上测量 $\Delta \mathbf{m}$，即可零样本/少样本重构整个知识库在 $M_2$ 上的效用预测图谱，自动淘汰过时或致害技能。

**Gate 04：** 在完全未参与拟合的新一代强模型（Out-of-family / Stronger Frontier Model）上，成功预测技能效用排名、识别发生“符号反转”的知识子集，并以 $<15\%$ 的重验证成本完成知识库重校准。  
**Deliverable:** Model–Knowledge Scaling Laws & Cross-Model Zero/Few-Shot Knowledge Recalibration.

---

### Phase 05 — NOESIS: Theory-Derived Autonomous Knowledge-Evolving Agent
**核心目标：** 将 Phases 01–04 的数学理论无损编译为自主演化闭环系统，作为理论的最强工程验证载体。

```
[Foundation Model + Environment] 
       │  (Experience Stream E + Partial Signals V)
       ▼
[Phase 01: Verification-Aware Knowledge Formation] ──► Candidate Units + Safety Domain Σ
       │
       ▼
[Phase 02: Decomposed Interaction & Crowding Graph] ──► Retrieval Dilution & MEV Estimates
       │
       ▼
[Phase 03: Multi-Fidelity Surrogate & VoI Experimenter] ──► Cost-Optimal Probe / Rollout Schedule
       │
       ▼
[Phase 04: Model-State Monitor & Cross-Model Recalibrator] ──► Shift Compensation for M → M'
- [x] Phase 04R-01: Mock infrastructure verification completed (Gate Reports 0-5 generated).
       │
       ▼
[Principled Organization Controller: Retain · Forget · Abstract · Compose · Quarantine(Σ)]
       │
       └──► [Continual Capability Growth under Frozen Base Weights]
```

* **理论与算法严格一一对应**：系统中的每一次剪枝由 ${\rm MEV}_i < 0$ 触发，每一次抽样由 $q^*$ 触发，每一次安全隔离由 $\mathcal{V}_\Sigma$ 触发，**杜绝任何脱离理论的黑盒魔改补丁**。
* **预算严格对齐的公平擂台**：在完全相同的基座模型、经验池、检索器、存储上限与总 Token 预算下，全面对比：**Standard RAG**、**Reflexion/Dynamic KB**、**AutoSkills**、**CASCADE (NMI 2026)**、**SkillOS (NeurIPS 2026)** 及 **MemSkill / MemRL**。
* **严格组合留出验证（Compositional Hold-out）**：测试阶段任务要求同时组合多个在训练期**从未共现**的独立原子知识，直接检验理论预测的组合协同是否真正转化为新问题求解能力。

**Gate 05：** 在匹配总预算下，持续学习与未见组合泛化显著超越包括 CASCADE 与 SkillOS 在内的全部最强基线，同时保持知识库规模自限与无“技能误演化”安全退化。

---

### Phase 06 — High-Verifiability Cross-Domain Scientific Validation
**核心目标：** 吸取领域教训（避免多而不精、避免生物医学基准预训练泄漏），将三个科学演示精准设计为**验证理论三大正交预测能力**且**具备强可验证性**的跨学科科学战场：

| 科学演示场景 | 重点验证的 NOESIS 理论机制 | 客观验证器与防泄漏设计（为什么科学界信服） |
| :--- | :--- | :--- |
| **1. Computational Physics**<br>*(偏微分方程求解、物理约束与参数反演)* | **组合泛化与“组合悬崖”克服**<br>检验独立习得的数值离散、边界处理与反演模块在未见多物理耦合任务中的协同组合能力。 | **天然精确物理验证器**：PDE 残差、能量/质量守恒律、边界条件满足度与参考高精度数值解对比，完全免除主观 LLM Judge 偏差。 |
| **2. Formal / Symbolic Mathematics**<br>*(形式化证明策略提取、抽象与跨模型迁移)* | **跨模型共演化与“程序锚定符号反转”**<br>检验从弱到强模型升级后，证明策略技能的价值坍塌、冗余消除与 $O(\log N)$ 重校准。 | **零幻觉符号/形式化验证器**：Lean 4 / SymPy / Isabelle 形式化编译器返回确定性 Pass/Fail 与中间 Proof-state 反馈，完美支撑多保真度前缀验证。 |
| **3. Biomedical / Molecular Discovery**<br>*(跨独立研究/数据集的知识迁移与分布漂移下的有益遗忘)* | **分布迁移下的识别、过时知识剪枝与安全边界 $\Sigma$**<br>检验跨实验批次/靶点迁移时，哪些旧知识会产生负迁移并必须被主动遗忘。 | **严格防泄漏设计**：严禁使用 MedQA 等已泄露静态 QA 集；采用时间切分后的真实新发布临床/组学验证集、分子对接/成药性模拟打分器（如 ADMET/Binding Affinity 物理模拟）或反事实知识扰动测试，并同步纳入 **SciSkillBench** 对标。 |

**Gate 06：** 跨领域实验与统计显著性检验、完整消融实验、Theory-Breakdown（理论失效边界）分析全部闭环，形成不可辩驳的证据链。

---

### Phase 07 — NMI Manuscript Packaging & Submission
**NMI 主文章 6 图叙事蓝图（Main Figures Blueprint）：**
* **Fig. 1（问题与统一理论框架）**：2026 经验悖论（组合悬崖 + 检索稀释 + 裁判坍塌）与 NOESIS 统一效用泛函及两阶段分解示意图。
* **Fig. 2（Phase 01 & 02 理论预测与实证命中）**：非 Oracle 偏置相变界 + 扣除拥挤与容量后的稀疏交互超图 + 遗忘–泛化倒 U 曲线实测与理论公式贴合度。
* **Fig. 3（Phase 03 复杂度理论与帕累托前沿）**：样本复杂度理论界 vs. 实测收敛曲线；多保真度 VoI 策略在决策准确率–总 Token 开销上的帕累托支配图（-80% Rollout / -70% Token）。
* **Fig. 4（Phase 04 跨模型能力三维解耦与符号反转预测）**：三类知识随 $(\kappa_{\rm param},\kappa_{\rm proc},\kappa_{\rm ctx})$ 变化的缩放律，以及在未见强模型上的零/少样本效用重校准与负效用反转捕获。
- [x] Phase 04R-01: Mock infrastructure verification completed (Gate Reports 0-5 generated).
* **Fig. 5（Phase 05 闭环系统与组合泛化擂台）**：NOESIS 在匹配预算下对比 CASCADE、SkillOS、AutoSkills 等基线的长期持续成长曲线与未见组合任务跃迁。
* **Fig. 6（Phase 06 跨领域科学能力涌现与失效边界诚实披露）**：计算物理、形式数学、防泄漏生物发现三大场景的定量增长与安全边界分析。

---
---

# Part II. NMI 立项专家深度指引：构建代理知识定量理论的关键技术抓手

作为立项评估专家，在真正动手推导公式与搭建验证环境时，决定这篇工作是“平庸的符号包装”还是“载入领域史册的 *NMI* 定量理论”，取决于以下 **6 个最核心的技术断点（Critical Points）**。请务必在研发早期逐一击破：

### Key Point 1：如何保住稀疏性假设，不被“检索稀释”和“注意力饱和”掀翻桌子？
* **直觉陷阱**：如果你直接把“从检索库选入上下文并执行”的端到端任务得分拿去做布尔傅里叶/伊辛展开 $U_M(\mathbf{x}) = U_0 + \sum h_i x_i + \sum J_{ij} x_i x_j + \dots$，实测一定会发现**高阶系数 $J_{ijk\dots}$ 巨大无比、矩阵一点也不稀疏**——因为你每多往库里加 1 条无关技能，检索器 $\mathcal{R}_M$ 分给正确技能的概率就被摊薄一次，这就把库内几百个不相关技能全耦合在了一起！
* **专家解法（核心数学抓手）**：**“先剥壳、再稀疏”**。
  1. 在理论建模时，必须显式把 $\mathcal{R}_M(q;\mathbf{x})$ 的检索命中概率（如基于触发相似度矩阵 $S_{ij}$ 的 Softmax 竞争项）单独提出来，或者分别在**“已知激活上下文子集 $\mathbf{z}$”**与**“库级路由期望”**两个层级上建模；
  2. 在上下文执行层 $\tilde{U}_M(\mathbf{z})$ 中，把单调递减的 Token 负载惩罚 $\Psi_M(\sum \ell_i z_i - B_{\rm ctx})$ 与全局注意力过载项作为**显式非线性包络**剥离出去。
  3. **检验标准**：剥离这两项之后，残差交互系数 $J_{ij}, J_{ijk}$ 的能量分布会立刻呈现高度稀疏的**块状/稀疏超图结构**（仅在共享输入输出接口或同一子工作流的知识对之间存在强 $J_{ij}$）。**这本身就是一篇可以写进主文 Fig. 2 的重大发现！**

### Key Point 2：如何把“无 Oracle 提取”做成一个真正漂亮的数学定理？
* **直觉陷阱**：不要写“我们的提取算法不依赖 Oracle 也能提得很准”，审稿人不会信，而且 *SkillsBench* 已经证明没有验证器时自生成技能平均无增益。
* **专家解法（核心数学抓手）**：将无 Oracle 情况建模为一个**带偏置的动态不动点问题（Fixed-Point Stability under Judge Bias）**。
  * 设真实任务收益为 $r^*(k)$，代理裁判的打分为 $\hat{r}(k) = r^*(k) + \delta_{\rm judge}(k) + \epsilon$。如果知识库把一条其实无效甚至有害但“看起来格式很漂亮、很符合 LLM 审美”的技能 $k_{\rm bad}$ 吸收进来，导致后续轨迹更迎合裁判偏置 $\delta_{\rm judge}$，就会形成正反馈锁死（即文献中的 *Ratchet* 效应）。
  * 你完全可以推导一个极其干净的**偏置免疫条件（Bias-Resistance Inequality）**：当采用“跨独立子任务反事实对比（Counterfactual Difference: $r(q, \mathbf{z}\cup\{k\}) - r(q, \mathbf{z})$）”配合“结构化/物理不变量过滤 $\Sigma$”时，偏置 $\delta$ 的影响只要小于真实差异的半带宽就能收敛；一旦超过阈值，系统必然发生相变崩溃。**能解释别人发现的灾难，并给出精确的临界阈值公式，这就是顶级理论的质感。**

### Key Point 3：如何让“遗忘–泛化理论”真正具有**事前预测力**，而不是事后拟合？
* **专家解法**：如果等把库剪了一遍、跑完测试集才画出一张倒 U 型曲线，那叫“事后实验现象”，不叫“预测理论”。
* 真正的**Predictive Theory**测试写法应该是：
  1. 在**初始全库状态 $\mathbf{x}=\mathbf{1}$** 下，通过 Phase 03 的低成本局部测量，估计出单点线性收益 $h_i$、负向交互总量 $\sum_{j} J_{ij}^-$ 以及检索拥挤度梯度；
  2. 利用理论公式**提前算出**：“在当前模型与任务分布下，该库的最优遗忘比例预测值为 $\hat{f}^* = 34\% \pm 3\%$，继续删到 $50\%$ 之后泛化将开始暴跌”；
  3. 然后再在**独立测试集**上扫描真实 $f \in [0\%, 80\%]$，展示实测最高点恰好落在 $\hat{f}^*$ 附近！
  一旦做出这种**“先由公式算出拐点，再做实验精准命中”**的图，NMI 审稿人几乎无法拒绝。

### Key Point 4：Phase 03 的“多保真度测量”如何避免变成“启发式拼凑”？
* **常见错误**：直接用 LLM 静态打分去过滤 80% 技能，剩下 20% 跑 Rollout——审稿人会问：“如果静态打分对某个核心隐性技能判错了怎么办？你的 `-80%` 只是在偷工减料！”
* **专家解法（Control Variates + Conformal / Bayesian Credible Bounds）**：
  * 利用统计学中的**多保真度控制变量估计（Multi-Fidelity Monte Carlo / Control Variates）**：把便宜的局部测试分数 $\tilde{y}$（如检索命中、前 2 步工具语法与状态转移匹配度）与昂贵的完整 Rollout 分数 $y$ 结合：
    $$\hat{\mu}_{\rm MF} = \bar{y}_{\rm small} - \alpha \big(\bar{\tilde{y}}_{\rm small} - \bar{\tilde{y}}_{\rm large}\big)$$
    只要 $\tilde{y}$ 与 $y$ 的相关系数达到 $\rho$，方差就能严格缩减 $(1 - \rho^2)$ 倍，且**渐近无偏**！
  * 再叠加**主动实验的置信区间早停**：只对“均值置信区间跨越 $0$ 线（即无法确定到底该留还是该删）”的那部分模糊知识 $i$ 分配额外 Rollout；对于置信下界明显 $>0$ 或上界明显 $<0$ 的知识直接停机决策。这样既满足严格的统计学保证，又能实打实砍掉 80% 的 Rollout！

### Key Point 5：如何设计 Phase 04 的实验，让“跨模型共演化”惊艳审稿人？
- [x] Phase 04R-01: Mock infrastructure verification completed (Gate Reports 0-5 generated).
* **操作建议**：不要只测两个模型（比如 GPT-4o 和 GPT-4o-mini）。要构建一个**至少包含 5–6 个覆盖不同能力坐标的模型梯队**（例如跨家族 + 同家族尺寸梯队：7B/8B → 32B → 70B+ → Reasoning Model 如 o3/R1 类模型）。
* **最能打动 NMI 的核心实证设计（“符号反转捕获实验”）**：
  * 先将知识人工或自动标定为三类：**Compensatory（事实补全）**、**Procedural Anchoring（死板步骤脚手架）**、**Environmental（私有协议/客观约束）**。
  * 在弱模型上拟合规律后，面对一个**从未参与训练/拟合的最强推理模型**：
    1. 预测哪一批 Procedural 技能的边际效用 $h_i$ 会从强正数 **反转为显著负数**（因为强推理模型不需要保姆级步骤约束，强行塞入反而限制其搜索空间）；
    2. 预测哪些 Environmental 知识即使对最强模型依然保持高正效用；
    3. 仅用 **10% 的探针预算** 完成全库重校准，使最强模型在加载剪枝后知识库时性能显著高于“直接沿用弱模型最优库”（证明了**“强模型不能盲目继承弱模型觉得好用的技能库”**这一深刻反直觉结论！）。

### Key Point 6：NMI 审稿人的“三个最爱挑的刺”（务必提前封堵）
1. **“你的理论是否隐含预设了静态封闭世界？”**
   * **对策**：在 Phase 05 必须专门设计一组**Non-stationary Drift（非平稳分布漂移）**测试——比如任务环境在运行到第 500 轮时接口或物理参数发生突变，展示 NOESIS 理论如何通过验证信号衰减自动检测到相关知识的 ${\rm MEV}_i$ 转负并快速完成局部“忘旧纳新”，而不必推倒重来。
2. **“安全与误演化（Skill Misevolution）怎么处理？”**
   * **对策**：在 Phase 01 的证据结构 $\Sigma$ 与 Phase 02 的目标函数惩罚项 $\lambda_{\rm risk}\mathcal{V}_\Sigma$ 中显式纳入不变量/合规检查，并做一组对抗测试：故意混入“历史任务中能投机取巧拿高分但违反物理守恒/安全规范”的经验轨迹，证明标准自演化 Agent（如无约束 AutoSkills）会把这类捷径固化并传染给后续任务，而 NOESIS 的验证与安全隔离机制能够阻断这种误演化。
3. **“理论在什么情况下会失效？（Limitations & Breakdown Regime）”**
   * **对策**：*Nature* 系列期刊极度反感“包治百病”的吹嘘，极其欣赏**清晰标定自身理论边界**的科学诚实。在论文末尾（以及 Roadmap 的 Phase 06 Gate 中）主动列出 2–3 类本理论明确不适用的边界条件——例如：**极度稠密的非局部耦合任务（任何一处微调改变全局语义，交互张量完全不可压缩）**、**不可观测的纯主观审美任务（$\rho \approx 0$ 且 $\delta \gg \text{SNR}$）**。这不仅不会减分，反而会极大提升审稿人对整套理论可信度的信任。

---

