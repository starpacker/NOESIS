# NOESIS Workspace — Asset Map & Quickstart Guide (NMI Sprint)

## Reviewer guide · 2026-12-20

**[研究路线图](./roadmap.md) → [Phase 04](./PHASE04.md) → [04.5 方案](./PHASE04_5_PROTOCOL.md) → [04.5 结果与局限](./PHASE04_5.md)**。Gate 04 未通过。[04R-01](PHASE04R_01_REPORT.md) 的真实 G1–G5 均被阻塞。可启动[冻结基座 Phase 05A](PHASE05.md)，跨模型 05C 尚未放行。

**05A-01**（[报告](./PHASE05A_01_REPORT.md)）：单条真实流 S/L/K/P 通过，I 待外部对账。**05A-02**（[报告](./PHASE05A_02_REPORT.md)）：3 个预锁种子 `5301/5302/5303` 的三条独立流全部 120/120 经验完整、A1–A5 通过，独立重放一致，I 仍待外部对账；A6 估计已提交，05B 尚未开始。

**Codex 从 [GOAL 05A-01](GOAL_05A_01.md) 开始。** 路线图描述研究目标，不代表已验证结论。

前期报告：[00](./PHASE00.md) · [01](./PHASE01.md) · [02](./PHASE02.md) · [02.5 假设修订](./PHASE02_5.md) · [03](./PHASE03.md)。[实验代码](./experiments/)与[结果](./results/)一并提供；外部档案及 API 配置不在本仓库。Node 22 离线回归：`node --test phase00.test.mjs experiments/phase*/*.test.mjs`。测试通过仅说明实现检查通过。

**建议讨论：** 档案任务预测的优势能否迁移到技能增益？如何用独立分级探针选定更强模型，再在完全配对的空集、单技能、双技能条件下检验交互和反转？应如何让少量重测与全量重测达到相同精度后比较成本？

---

> **工作目录**：`/data/yjh/NOESIS` — [Phase 00 首轮审计](./PHASE00.md) · [复算结果](./phase00.json)（下文资产地图为历史记录，非独立验证结论）  
> **目标期刊**：*Nature Machine Intelligence* (Article) — *A predictive theory of knowledge formation, interaction, and co-evolution in artificial agents*  
> **前序工作**：AutoSkills（ICLR 2027 投稿未中，已全部归档并同步至 GitHub `starpacker/AutoSkill` `main@ccfe166`）  
> **文档更新日期**：2026-12-19

本 README 汇总了服务器 `/data/yjh` 上与前序项目（AutoSkills / BioMniBench / BioDSBench / SkillOpt / Imaging-101）相关的**全部代码、数据、历史实验记录、论文源码、模型工具链与已知踩坑**，并与 [`roadmap.md`](./roadmap.md) 的 Phases 00–07 直接对齐，方便你在 `/data/yjh/NOESIS` 下立刻起步。

---

## 1. 全景目录地图（Where Everything Lives）

### 1.1 代码仓库（Code & Harnesses）

| 目录 | 是否 Git | 远端 / 角色 | 说明 |
|---|---|---|---|
| `/data/yjh/AutoSkill_work/` | ✅ Git (`main@ccfe166`) | `starpacker/AutoSkill` | **最干净的统一代码+聚合结果+论文源码镜像**（约 20 MB，所有 API key 已脱敏；优先从此读历史脚本与聚合表） |
| `/data/yjh/my_claude_biomnibench/` | ✅ Git（⚠️ 有未提交本地改动） | `starpacker/biomnibench-adapter` | **核心 Bun/TypeScript Agent Harness**：负责 Oracle Skill 生成（`generate`）、消融剪枝（`ablate`）、渲染（`render`）、评估（`cli.ts`）及多模型 profile 注入 |
| `/data/yjh/my_claude_harness_biodsbench/` | ✅ Git (`cleanup/publishable-harness`) | `Godlikegu/my_claude` | BioDSBench-R 专用 Bun Harness 副本（含 R 环境软链与 `skill_transfer/`） |
| `/data/yjh/skill-transfer-eval/` | ❌ 非 Git | 主实验工作台（**~5 TB**） | **所有 Python 实验编排脚本 + 全量原始实验数据**（含多模型、4-arm 对齐、2×2 剪枝、Eq5/Eq8 门控、选择器 V7/V10、历史日志） |
| `/data/yjh/ablation-selfselect/` | ❌ 非 Git | Self-select 消融工作台（125 GB） | 「模型全库自选（Self-select）vs V10 选择器」及匿名化库对照实验脚本与结果 |
| `/data/yjh/skill-opt/` | ✅ Git (`repo/`) | `microsoft/SkillOpt` | 基线方法 SkillOpt 代码与输出（含独立 `venv/`） |
| `/data/yjh/rebuttal/` | ❌ 非 Git | 论文工作目录（1.1 MB） | ICLR 2027 论文最新 LaTeX 源码（已同步干净版到 `AutoSkill_work/paper/source/`）+ 内部 rebuttal 笔记与审稿意见（`_rebuttal_*.md`, `reviewer_original.md`） |

> ⚠️ **注意**：`/home/yjh`（VS Code 默认 workspace）里仅有零散旧脚本，**不是**真实工作区；所有核心资产全部在 `/data/yjh/` 下。

---

### 1.2 Benchmark 数据集与任务环境（Datasets & Benchmarks）

| 领域（对应 NOESIS Phase 06） | 路径 | 规模 / 内容 | 验证器类型 |
|---|---|---|---|
| **Biomedical (Python)** — BioMniBench | `/data/yjh/biomnibench-organized/` | **52** 个生物数据分析任务（`da-1-3` 等） | 执行输出 + LLM Judge (`qwen3.5-plus`) |
| **Biomedical (R)** — BioDSBench-R | `/data/yjh/my_claude_biomnibench/tasks/biodsbench_r/` | **166** 个 R 任务（论文表用 39 题子集与 159 题全集） | 代码执行 + 验证器 |
| **Biomedical (原始元数据)** | `/data/yjh/BioDSBench_hf/`<br>`/data/yjh/BioDSBench_imaging101_release/`<br>`/data/yjh/BioDSA/` | R/Python schema JSONL、任务分类标签、release 资产 | — |
| **Computational Physics / Inverse Problems** | `/data/yjh/imaging-101/`（58 tasks）<br>`/data/yjh/inverse_benchmark_details/`<br>`/data/yjh/*_sandbox/` + `*_env/` | 物理反演/成像计算任务与独立 Conda 沙箱（如 `cil_tomo`, `hippylib_bayesian`, `phiflow_pde`, `torch_radon_ct`, `fastmri_recon`, `diffpy_pdf` 等） | **确定性数值/物理残差验证器**（可直接复用为 Phase 06 场景 1 底座） |
| **Formal / Symbolic Math** | *需新建（建议置于 `/data/yjh/NOESIS/benchmarks/formal_math/`）* | Lean 4 / SymPy 验证环境 | 确定性形式化编译器（Phase 06 场景 2） |

---

### 1.3 既有 Skill 资产库（Skills & Bundles）

| 资产 | 路径 | 数量 / 大小 | 说明 |
|---|---|---|---|
| 原始 Oracle Skill Bundles（未剪枝） | `/data/yjh/biomnibench-skill-bundles/` | 50–51 个任务（3.6 MB） | 含 `oracle_skill_manifest.json`、原子操作 `ops`、脚本与依赖 |
| BioMniBench 渲染技能 | `/data/yjh/biomnibench-skills/` | 66 个（3.6 MB） | 渲染后的 `SKILL.md` |
| 剪枝后 Bundles（最小核心技能） | `/data/yjh/skill-transfer-eval/pruned_bundles/` | 18 个任务（404 KB） | 经 `ablate` 验证剪枝后保留的核心 ops |
| 泛化后技能（Full / Pruned / Shortened） | `/data/yjh/skill-transfer-eval/generalized_skills/`（49）<br>`.../generalized_skills_pruned/`（16）<br>`.../generalized_skills_shortened/`（16）<br>`.../shortened_skills/`（34） | 合计 ~2.4 MB | 4-arm 对齐实验所用各形态技能文本，可直接做长度/token/结构对比与检索拥挤实验 |
| BioDSBench-R Oracle 技能 | `/data/yjh/skill-transfer-eval/oracle_skills_165/` | 165 个（704 KB） | R 任务技能库 |
| 多模型生成 Bundles | `/data/yjh/skill-transfer-eval/multimodel/{claude,gpt,gpt-sol}/bundles/` | Claude 16 / GPT 2 / GPT-sol 1 | `Claude-5-opus` 与 `GPT-6.1-{terra,sol}` 独立生成的技能资产 |

---

## 2. 已有实验结果总账（可以直接用于 Phase 00 审计与 Phase 02.5 理论证伪！）

### 2.1 轻量聚合结果（推荐直接读取，总计 < 500 KB）

全部干净汇总文件已归档在 `/data/yjh/AutoSkill_work/`（与 `/data/yjh/skill-transfer-eval/rebuttal_data/` 同步）：

| 实验主题 | 聚合文件路径 | 核心已验证数据 | 对 NOESIS 的直接价值 |
|---|---|---|---|
| **主表 & 跨任务类型结果** | `/data/yjh/AutoSkill_work/research/EXPERIMENT_TABLES_BY_TASKTYPE.md`<br>`.../research/biodsbench_r_39_aggregate.json`<br>`.../research/V10_Selector_Report.md`<br>`.../research/BENCH_CLEANING_REPORT.md` | BioMniBench（37 pairs, 16 sources, DeepSeek）：No-skill `0.790` → Ours w/o sel `0.870` → **Ours w/ V10 sel `0.917`**。<br>BioDSBench-R（39 tasks）：No-skill `30/39 (76.9%)` → SkillOpt `31/39 (79.5%)` → **Ours `39/39 (100%)`**。 | Phase 00 基线校准 & 数据清洗参考 |
| **4-Arm 技能形态对齐（A5）** | `/data/yjh/AutoSkill_work/rebuttal_results/rebuttal_data/arm_aligned_comparison.{json,md}`<br>`.../arm_{full,shorten,pruned,pruned_raw}_rewards.json` | 统一 solver (`DeepSeek-V4-Flash-0731`)、37 对齐：<br>• `full` (~171行): **0.8435**<br>• `shorten` (LLM压缩, 55行): **0.8619**<br>• `pruned` (验证剪枝+泛化): **0.8516**<br>• `pruned_raw` (验证剪枝无泛化, 16行): **0.8541** | **Phase 02 / 02.5 重要实证信号**：纯文本压缩与验证剪枝在单技能迁移上的差距、上下文长度惩罚 $\Psi_M$ 的实证基线 |
| **2×2 剪枝消融（E1–E4）** | `/data/yjh/AutoSkill_work/rebuttal_results/new_ablations/pruning_ablation_{raw,summary}.csv`<br>`.../rebuttal_results.md`<br>`.../experiment_methodology.md` | 50 tasks × 4 arms（binary verifier `reward===1`）：<br>• `E1` (random × LOO): 5.36 evals/task, 3.42 ops dropped, avg `0.8397`<br>• `E2` (prio × LOO): 8.86 evals/task, 6.34 ops dropped, avg `0.8156`<br>• `E3` (random × block): 5.66 evals/task, 6.12 ops dropped, avg `0.8706`<br>• `E4` (prio × block): **3.90 evals/task**, 5.12 ops dropped, avg `0.8108` | **Phase 03 测量复杂度直接基线**：含每次剪枝的精确 eval 次数与 baseline_failed 比例 |
| **门控消融（Eq5 & Eq8）** | `/data/yjh/AutoSkill_work/rebuttal_results/new_ablations/eq5_gate_ablation*.{json,csv}`<br>`.../eq8_gate_ablation*.{json,csv}`<br>`.../equation_code_mapping.md` | • **Eq5** (`margin=0`): `G1-None` 0.8435 → `G1-Full` **0.8851** (+4.16 pp, rollback 45.95%)<br>• **Eq8**: 3-gate 开关对 selection_rate (0.40→1.00) 与 missed_beneficial_rate 的完整敏感度表 | **Phase 00 代码–公式对齐审计样板**（`equation_code_mapping.md` 已逐条记录了论文公式与代码的差异！） |
| **剪枝前后对比 & 阈值消融** | `/data/yjh/AutoSkill_work/rebuttal_results/rebuttal_data/pruning_before_after.json`<br>`.../before_after_summary.json`<br>`.../pruning_threshold_ablation.json`<br>`.../selector_ablation.json` | 49 任务历史消融记录（ops 删减统计、阈值扫描、选择器特征消融） | **Phase 02.5 零成本离线验证数据源**：直接拟合单 op 边际价值与遗忘曲线 $G(f)$ |
| **全库自选 vs 选择器（Self-Select）** | `/data/yjh/ablation-selfselect/ABLATION_REPORT.md`<br>`.../ABLATION_ANON_REPORT.md`<br>`.../results_{selfselect,anon}.json` | BioMniBench（23 tasks）：全库自选 `0.8478` vs V10 选择器 `0.917` (**Δ = −0.0692**)<br>BioDSBench（20 tasks）：自选 `0.9000` vs V10 `0.95` | **Phase 02「检索拥挤/路由稀释」现成铁证**：把全库暴露给 Agent 直接导致 −6.9 pp 下跌 |
| **多模型强基座实验** | `/data/yjh/AutoSkill_work/rebuttal_results/multimodel/claude/transfer_rewards.json`<br>`.../gpt-sol/transfer_noskill_rewards.json`<br>`/data/yjh/_multimodel_plan.md` | No-skill（37 pairs）：DeepSeek `0.790` < GPT-6.1-sol `0.8222` < Claude-5-opus `0.8871`（均未达 DeepSeek+Ours `0.917`）；<br>单源 `da-5-1` full-skill baseline：GPT-6.1-terra `16/100`，GPT-6.1-sol `16/100`，Claude-5-opus `88/100` | **Phase 04 跨模型共演化第一批实证**：不同模型家族在同技能下的能力差异与程序遵循度差异 |
| **全局结果索引** | `/data/yjh/skill-transfer-eval/results_index.json`（175 KB）<br>`.../transfer_matrix.json`（26 KB）<br>`.../summary/all_results.json`（29 KB） | 全量 baselines / oracles / pruned_skills / transfers 的统一索引 | Phase 00/02.5 离线分析的入口 JSON |

### 2.2 全量原始轨迹与运行目录（仅在需要深挖轨迹/Token/中间步骤时访问）

全部位于 `/data/yjh/skill-transfer-eval/`（总计约 **5 TB**，切勿拷贝或纳入 git）：
* `rebuttal_data/new_ablations/runs/{E1,E2,E3,E4}/`（2.0 TB）：2×2 剪枝全部原始轨迹与 judge 记录
* `ablations/`（873 GB，50 tasks）：历史留一法（LOO）消融全套轨迹与 `ablation_summary.json`
* `generalized/`（686 GB）：历史泛化迁移轨迹
* `multimodel/`（406 GB）：GPT-6.1-terra / GPT-6.1-sol / Claude-5-opus 全部中间运行日志
* `transfer/`（151 GB）、`baseline/`（124 GB）、`transfer_{pruned,pruned_raw,shortened,full}/`（各 ~91–94 GB）：各 arm 逐轮轨迹、`run_summary.json`、`judge_result_round_*.json`

> 💡 **Phase 00 / 03 挖矿提示**：每条原始轨迹目录内都包含 `logs/run_summary.json`、`run_manifest.json`、`.judge_private/*/judge_result_round_*.json` 以及 `workspace/skill_application.json`，可直接离线抽取 **Token 消耗、轮次、工具调用序列、中间失败原因与 Judge 打分**，零 API 成本启动 Phase 00 全成本账本与 Phase 03 Fidelity-0 历史挖掘！

---

## 3. 核心模块代码位置速查（论文模块 ↔ 源码）

| 逻辑模块 | 核心源码文件 | 说明 |
|---|---|---|
| **Skill Authoring（生成）** | `/data/yjh/my_claude_biomnibench/src/oracle-skills/{generate,queryEngineAuthor,prompts,operationKinds,materialize}.ts` | Agentic 多轮生成技能草稿与脚本 |
| **Verify-Guided Pruning（剪枝）** | `/data/yjh/my_claude_biomnibench/src/oracle-skills/{ablate,lifecyclePrune,cli}.ts` | 支持 `--order-mode {seeded-random,ablation-priority-desc}`、`--search-mode {loo,block}`、`--timeout-seconds`、`--max-rounds` |
| **Skill Generalization（泛化/压缩）** | `/data/yjh/AutoSkill_work/generalize_skill.py`<br>`/data/yjh/AutoSkill_work/rebuttal_experiments/{shorten_skill,generalize_shortened}.py` | 任务无关化改写与 LLM 压缩 |
| **Skill Selector（选择器 V7 / V10）** | `/data/yjh/AutoSkill_work/autoskill/selector/`<br>`/data/yjh/AutoSkill_work/skill_selector_v10/`<br>`/data/yjh/skill-transfer-eval/skill_selector/` | V7（PAVA isotonic + James-Stein shrinkage）与 V10（启发式兼容度 + 阈值门控） |
| **多模型 & 消融编排器** | `/data/yjh/AutoSkill_work/rebuttal_experiments/run_multimodel_pipeline.py`<br>`.../run_pruning_ablation_2x2.py`<br>`.../run_transfer_arm.py`<br>`.../run_eq5_gate_ablation.py`<br>`.../run_eq8_gate_ablation.py`<br>`.../run_noskill_baseline.py` | 脱敏版在 `AutoSkill_work/rebuttal_experiments/`；带本地路径与运行配置的可执行版在 `/data/yjh/skill-transfer-eval/` |
| **复现入口脚本** | `/data/yjh/skill-transfer-eval/reproduce.sh` | 一键跑 harness 单测 + Eq5/Eq8 离线消融 + pruning 2×2（`offline` / `trial` / `full`） |
| **论文源码 & 审稿意见** | `/data/yjh/rebuttal/main.tex`（及 `sections/`, `appendix/`, `tables/`, `figures/`）<br>`/data/yjh/rebuttal/reviewer_original.md`<br>`/data/yjh/rebuttal/_rebuttal_reviewer_response.md` | **务必重读 `reviewer_original.md`** —— ICLR 审稿人的核心质疑（可执行验证器普适性、单模型局限、LLM Judge 透明度、公式与代码一致性）正是 NOESIS 理论要从根源解决的问题 |

---

## 4. 运行环境、模型与关键踩坑备忘（Operational Notes）

### 4.1 工具链
* **Bun**：`/home/yjh/.bun/bin/bun`（v1.4.2，用于运行 TypeScript harness）
* **Python**：`/usr/bin/python3`（3.14.4）；另见 `/home/yjh/miniconda3/` 与 `/data/yjh/conda_envs/`、`/data/yjh/my_claude_biomnibench/shared_venv`
* **模型配置文件**：
  * Harness profiles：`/data/yjh/my_claude_biomnibench/config/eval-model-profiles.local.json`
  * Python API 配置：`/data/yjh/skill-transfer-eval/api_config.py`（⚠️ **含明文 API key，严禁提交到任何 Git 仓库**；NOESIS 新代码一律通过环境变量 `ANTHROPIC_API_KEY` / `QWEN_API_KEY` 读取）

### 4.2 已验证可用的 API 模型端点（`https://api.gpugeek.com`）
* `Vendor3/DeepSeek-V4-Flash-0731`（原论文主求解模型）
* `Vendor3/qwen3.5-plus`（固定 LLM Judge）
* `Vendor2/Claude-5-opus` / `Vendor2/Claude-4.7-opus`
* `Vendor2/GPT-6.1-terra` / `Vendor2/GPT-6.1-sol`
* *提示*：`GPT-6.1-*` 与 `Claude-5-opus` 为隐藏模型（不在 `/v1/models` 列表中，但按名直调可用），走 Anthropic 兼容 `/v1/messages`。

### 4.3 必须记住的 5 个历史硬踩坑（别再重踩！）
1. **Base URL 斜杠陷阱**：Anthropic 兼容客户端传 `ANTHROPIC_BASE_URL="https://api.gpugeek.com"`（**不要**带 `/v1`）；OpenAI 兼容 Judge 传 `QWEN_BASE_URL="https://api.gpugeek.com/v1"`（**必须**带 `/v1`）。
2. **Claude-5-opus 流式挂死 & thinking 块**：
   * 工具调用/StructuredOutput 流式可能 mid-stream 静默挂起，务必设置：`CLAUDE_ENABLE_STREAM_WATCHDOG=1`、`CLAUDE_STREAM_IDLE_TIMEOUT_MS=120000`、`API_TIMEOUT_MS=900000`。
   * `Claude-5-opus` 即使关闭 thinking 仍可能把 `content[0]` 返回为 `type=="thinking"`，解析回复时**绝不能**只读 `content[0]["text"]`，必须拼接所有 `block["type"] == "text"`。
3. **Ablate 超时陷阱**：`cli.ts ablate` 默认 eval 超时 600s 对慢模型严重不够，务必显式传 `--timeout-seconds 2700`（生产环境为 7200s）和 `--max-rounds`。
4. **旧论文代码与公式的已知差异（Phase 00 审计起点）**：详见 `/data/yjh/AutoSkill_work/rebuttal_results/new_ablations/equation_code_mapping.md`。旧版 AutoSkills 实际剪枝采用的是**二值门控**（`reward === 1`），不含论文 prose 中的 $z\cdot\text{SE}$ 边际项；NOESIS 中必须做到**理论公式 ↔ 代码实现严格 1:1 对应**（Roadmap Phase 05 红线）。
5. **待清理项**：`/data/yjh/my_claude_biomnibench/` 当前有一批 11 月份的未提交改动（包含上述 watchdog/ablate/prompts 修复），后续若要在 NOESIS 中复用或分叉该 harness，建议先对其做一次 commit 或打 tag 固定基线。

---

## 5. NOESIS 冲刺起步建议（Recommended Workspace Layout & Day-1 Actions）

### 5.1 建议在 `/data/yjh/NOESIS/` 下建立的目录结构
```text
/data/yjh/NOESIS/
├── README.md                  # 本文件（资产地图与起步指南）
├── roadmap.md                 # NMI 完整研究路线图 v2.0（Phases 00–07）
├── docs/                      # Phase 00 审计报告、文献矩阵、理论推导笔记（LaTeX/MD）
├── theory/                    # 符号推导、解析验证脚本与合成环境（Phase 01–04 理论验证）
├── src/                       # NOESIS 核心框架代码（严禁硬编码 API key）
│   ├── formation/             # Phase 01: Verification-Aware Knowledge Formation & Σ
│   ├── landscape/             # Phase 02: 检索稀释 + 上下文饱和 Ψ_M + 稀疏交互超图 & MEV
│   ├── measurement/           # Phase 03: 多保真度控制变量 + VoI 主动实验调度
│   ├── coevolution/           # Phase 04: 3D 模型能力画像 & O(log N) 跨模型重校准
│   └── agent/                 # Phase 05: 理论导出闭环架构 NOESIS
├── experiments/               # 实验脚本、全成本账本（Total Cost Accounting）、复现脚本
├── benchmarks/                # 统一任务接口（软链至 biomnibench / imaging-101，新增 formal_math）
├── results/                   # 仅放轻量聚合 JSON/CSV/图表（大体积 raw runs 放到外部或在 .gitignore 排除）
└── paper/                     # NMI 主文与 6 张核心图（Fig. 1–6）生成脚本
```

### 5.2 Day-1 零成本快速启动清单（对接 Roadmap Phase 00 → Phase 02.5）

1. **初始化 NOESIS 仓库与环境**：
   ```bash
   cd /data/yjh/NOESIS
   git init
   # 配置 .gitignore（排除 logs/, raw_runs/, .env, api_config.py, __pycache__/）
   ```
2. **启动 Phase 00 资产与泄漏审计（零 API 成本）**：
   * 精读 `/data/yjh/AutoSkill_work/rebuttal_results/new_ablations/equation_code_mapping.md` 与 `/data/yjh/rebuttal/reviewer_original.md`；
   * 写审计脚本扫描 `/data/yjh/skill-transfer-eval/ablations/*/ablation_summary.json`、`results_index.json` 与 `/data/yjh/ablation-selfselect/results_*.json`，补齐**全成本账本**（精确统计历史每次生成/剪枝/迁移的 Token 与 Wall-clock）。
3. **启动 Phase 02.5 前置理论证伪（零/极低 API 成本）**：
   * 利用已有的 50 任务 LOO 消融记录（`ablations/` + `rebuttal_data/pruning_before_after.json`）、全库自选数据（`ablation-selfselect/`）和 4-arm 长度对比（`arm_aligned_comparison.json`），立即检验：
     1. 剥离检索拥挤（self-select 掉点 −6.9 pp）与长度负载 $\Psi_M$ 后，残差交互项是否稀疏；
     2. 能否仅用已有单 op 信号事前预测遗忘曲线 $G(f)$ 拐点；
     3. 利用 `multimodel/` 已有数据（DeepSeek / GPT-6.1-terra / GPT-6.1-sol / Claude-5-opus）做第一版跨模型能力画像分析。
4. **盘活现有科学 Benchmark（为 Phase 06 铺路）**：
   * **计算物理**：直接评估 `/data/yjh/imaging-101/`（58 个反演物理任务 + 确定性数值验证器）能否作为 Phase 06 场景 1 的现成底座；
   * **生物发现**：整理 `/data/yjh/biomnibench-organized/` 与 `/data/yjh/BioDSBench_hf/` 的防泄漏时间/靶点切分方案；
   * **形式数学**：规划 Lean 4 / SymPy 轻量沙箱搭建。

---

## 6. 快速验收命令（验证路径与工具链正常）

```bash
# 1. 验证 Bun 与 Python
/home/yjh/.bun/bin/bun --version && python3 --version

# 2. 运行 harness 核心剪枝单元测试（无 API 消耗）
cd /data/yjh/my_claude_biomnibench
/home/yjh/.bun/bin/bun test src/oracle-skills/oracleSkills.test.ts
/home/yjh/.bun/bin/bun test src/oracle-skills/lifecyclePrune.test.ts

# 3. 跑一遍离线门控消融验证脚本链路（无 API 消耗）
cd /data/yjh/skill-transfer-eval && bash reproduce.sh offline
```
