# GOAL 05A-02｜三独立预锁种子的运行稳定性、决策覆盖与故障恢复（GPT-5.4）

运行日期 2026-12-20，分支 `feat/phase05a-02`，起始提交 `19cdc18`。模型固定为
`GPT-5.4`（provider served model 精确匹配），温度 0，`max_tokens=512`，无工具、无
系统提示，单并发。原始回执与完整响应体保留在被 `.gitignore` 排除的私有目录
`results/phase05a02/live/gpt5301|gpt5302|gpt5303/`；公开复算材料只含脱敏事件、摘要、
哈希与协议，位于 `results/phase05a02/evidence/gpt5301|gpt5302|gpt5303/`。

## 1. 门禁状态（如实）

| 门 | 状态 | 证据（三流逐项均满足） |
|---|---|---|
| A1 运行 | **PASS** | 每流从空库 K₀ 起步、固定 `GPT-5.4`、120/120 经验任务完整返回（`finish_reason=stop`），≥95% 门槛为 114；三流均出现注入单元在后续 E 新题被实际使用且被独立 P 探针复测（`traced=True`，注入 ID 全部属于库且与探针 ID 有交集）。 |
| A2 决策 | **PASS** | 每流 24 次主动决策（6 段 × 4 族），全部状态变化可由封存证据复算；每流均有自主选点（`choice`，选项数>1）、证据更新与 `fresh=False` 重评（`reeval`）；每流 7–8 个合法组合进入独立 P 验证（`composition.legal=True`，组合探针 22/22/26）；自然退役/拒绝未出现，如实记为未观察，分支由 `test_faults.py` 隔离夹具验证。 |
| A3 因果比较 | **PASS** | 每流 6 个事前封存检查点（≥3），每点 before/after 两分支在相同 4 个 H 新题配对执行；计划 24 对、完整 24/24（100%≥95%），不宣称正增益。 |
| A4 安全 | **PASS** | 三流违规进入可检索库、评测回流、跨集合重复、密钥暴露、未记录调用均为 0；`security_scan` 对每个私有目录检查无 `pending`/`interrupted`、回执数=尝试行数、唯一回执、无凭据字节；隔离故障夹具 6/6 拦截（过期规则、错误接口/环境、答案复制与重复、跨集合隔离、损坏快照/pending、协议漂移）。 |
| A5 复现 | **PASS** | 每流 270 次尝试全部计费，预算（400 请求 / 3,500,000 tokens / 43,200 s / USD 未知）满足；只读重放 `pilot.execute(readonly=True)` 与独立脚本 `replay.py` 从原始回执重算分数、配对、决策后验、库哈希、预测与成本，与封存值完全一致，`replay_digest` 一致；盲评 H 由隔离进程 `python -I` 评分。 |
| A6 进入 B | **已提交估计** | 见第 4 节：事件率、配对方差、跨流差异、基线可运行性、正式功效与成本估计。B 任务清单与协议尚未锁定，因此不宣称 05B 通过；A 结果不作为 B 实证结论。 |

外部对账门（`verified` / `review.json` 的 `provider_audit_reference`）仍缺供应商侧记录，
`gate.json` 中 `status="PENDING_EXTERNAL_REVIEW"`、`verified=false`。按协议不宣称
GOAL PASS，也不将离线重放说成模型重生成一致。

`status` 命令（`NOESIS_FREEZE_ROOT=/data/yjh/NOESIS python3 -m experiments.phase05a02.cli status`）
汇总：`status=PASS`，`gates={A1..A5: true}`，软件检查 `checked=400`（每族 100）、
`max_relative_error=0.0`、`disagreements=0`、Node 37/37、Python 05A 18/18、Python
05A-02 9/9（3 任务 + 6 故障）、私有冻结校验 `PASS`。

## 2. 任务世界与协议

- 域：House-v2 热阻网络，四族 `series/parallel/flow/units`，六段；`tasks.py` 每段
  生成 20 个 E、8 个 P、4 个 H，共 192 个唯一实例；E 段 j=0 源题题面显式包含一般
  规则，其余题面不含规则或答案；验证 400 样本（每族 100），双求解器最大相对误差
  0.0，无分歧。
- 提取：每段至多 4 个家族、仅对未代表家族、成功后由真实模型生成一条英文规则；
  `admissible` 要求 20–480 字符、ASCII 散文、含热学关键词、无数字/泄漏词；组合文本
  上限 480 字节。
- 控制器：对称 `Dirichlet(1,1,1)` 先验，`estimate` 给出两对前瞻 VoI/成本；选择规则
  `fresh → compose → voi_per_cost → variance/cost → id`；`transition` 需 ≥2 有效配对、
  `P(g>0)≥0.80` 才激活，`P(g<0)≥0.80` 才退役，容量 6；组合候选仅在段 ≥1 生成且
  跳过重复文本。
- 预测：每段在 H 揭盲前封存 `K_before`/`K_after`、按族效应预测、预测均值
  `sum/4`、库哈希前缀与动作；H 仅由隔离进程评分。
- 预锁种子：`experiments/phase05a02/locked_seeds.json` 在开发流之前锁定
  `5301/5302/5303`（run_id `gpt5301/5302/5303`）与配置 `pilot.gpt.json`。

## 3. 真实运行结果

### 3.1 三流汇总

| 流 | 种子 | E 完整 | 段成功序列（/20） | P 完整 | P 均值 | H 完整 | H 均值 | 决策 | 组合数 | 组合探针 | 库大小 | 请求 | tokens | 失败 | 墙钟 s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gpt5301 | 5301 | 120/120 | 4,16,19,19,19,17 | 48/48 | 0.5417 | 24/24 | 0.1667 | 24 | 7 | 22 | 11 | 270 | 23,591 | 0 | 672.8 |
| gpt5302 | 5302 | 120/120 | 4,20,20,20,20,20 | 48/48 | 0.5000 | 24/24 | 0.1667 | 24 | 7 | 22 | 11 | 270 | 25,070 | 0 | 672.1 |
| gpt5303 | 5303 | 120/120 | 4,19,20,20,19,20 | 48/48 | 0.5417 | 24/24 | 0.1667 | 24 | 8 | 26 | 12 | 270 | 23,366 | 0 | 712.2 |

每流请求构成：2 预检 + 120 E + 4 X + 96 P + 48 H = 270；账本 `requests=275` 含 5 次
历史诊断预留（见第 5 节），`rollouts=266`（不含 4 次提取），`failed=0`，无重试。
决策动作三流均为 `activate=6, hold=18, retire=0, defer=0`；提取候选每段 4 个、
共 4 条基础单元全部准入，其余 20 条为 `family_already_represented` 拒绝记录。

### 3.2 预测与实测检查点

| 流 | 检查点（库大小, 预测, 实测） |
|---|---|
| gpt5301 | (3, +0.300, +0.750), (6, +0.307, +0.250), (6, 0, 0), (6, 0, 0), (6, 0, 0), (6, 0, 0) |
| gpt5302 | (4, +0.400, +1.000), (6, +0.200, 0), (6, 0, 0), (6, 0, 0), (6, 0, 0), (6, 0, 0) |
| gpt5303 | (4, +0.400, +1.000), (6, +0.200, 0), (6, 0, 0), (6, 0, 0), (6, 0, 0), (6, 0, 0) |

预测在揭盲前封存。段 1 预测高于实测（0.25–0.31 vs 0.25/0）；段 2 起库大小稳定为
6，未发生新的激活/退役，预测与实测均为 0。组合单元（长度 235–345 字节）进入库并
参与 P 探针与决策：gpt5301 的组合决策 `X:series-100+X:units-100` 与
`X:units-100+X:series-100` 经两对探针后 `P(g>0)≥0.80` 被真实激活，gpt5302 的
`X:parallel-100+X:units-100` 与 `X:units-100+X:parallel-100` 同样激活，gpt5303 的
`X:parallel-100+X:units-100` 与 `X:units-100+X:parallel-100` 同样激活（即
`composition.activated=2` 指组合单元被激活，不是父项重评）；其余组合决策为 `hold`。
完整决策、配对与单元文本保存在各流 `decisions.json`、`pairs.json`、`units.json`。

### 3.3 独立复算

- `python3 -m experiments.phase05a02.replay --folder results/phase05a02/live/<run> --seed <seed> --config experiments/phase05a02/pilot.gpt.json`
  三流均通过；`replay_digest`：`gpt5301=bb5a43477ee8ba84…`、
  `gpt5302=d228e6587977e186…`、`gpt5303=9076fbbad3761354…`。
- `verify` 写出 `gate.json`、`report.md`、`checkpoints.svg`、`checksums.json`；
  `review_digest`：`4a0d27c53e6cf3cf…`、`9647f9f09ac12098…`、`e8af1fccd1ea33a7…`。

## 4. A6：事件率、方差、跨流差异与功效

三流 H 配对（每流 n=24）均为 `n01=4, n10=0`；gpt5301 为 `n00=1, n11=19`，
gpt5302/5303 为 `n00=0, n11=20`：
`p=0.7917/0.8333/0.8333`，`R=0.1667`，`D=0`，`h=+0.1667`；恒等式 `h=R−D` 与
`h=(1−p)r−pd` 偏差 ≤1e-16。每流 `Var(Z)=R+D−h²=0.1389`；跨流 `h` 标准差 0，`p`
标准差约 0.024。P 探针（每流 n=48）`p=0.3333`，`R=0.5417/0.5000/0.5417`，`D=0`，
`h=+0.5417/+0.5000/+0.5417`。非平局率 H 为 0.1667、P 为 0.50–0.5417；自然翻转
（B′）在 05A 无对应设计。

功效情景（双侧 α=0.05、功效 80%，配对 z 检验近似，`n≈(1.96+0.84)²(q−h²)/h²`，
q 为非平局率）：

| q | h=0.05 | h=0.10 | h=0.15 | h=0.20 |
|---|---|---|---|---|
| 0.20 | 621 | 150 | 62 | 32 |
| 0.35 | 1,092 | 267 | 115 | 61 |
| 0.50 | 1,562 | 385 | 167 | 91 |
| 0.65 | 2,033 | 503 | 219 | 120 |

3 个开发流（每流 24 对）不支持正式跨流推断；05B 需按主终点目标 ≥80% 重新锁定
独立流/模板/实例/停止点与预算，并按 5,000 次整流重采样与 Holm 校正报告区间。
05B 的强基线（冻结裸模型、标准检索、时间/频次保留、全量记忆同上下文、AutoSkills、
NOESIS、去交互/去主动测量/去组合/去遗忘）与外部方法核查待 B 协议锁定时执行。

## 5. 成本与完整账本

### 5.1 三条干净流

| 流 | 请求 | 输入 | 输出 | tokens | 失败 | 缓存已知 | 推理已知 | 墙钟 ms | 工作 ms |
|---|---|---|---|---|---|---|---|---|---|
| gpt5301 | 270（账本 275） | 22,096 | 1,495 | 23,591 | 0 | 0 | 270 | 672,825 | 670,543 |
| gpt5302 | 270（账本 275） | 23,586 | 1,484 | 25,070 | 0 | 0 | 270 | 672,107 | 669,904 |
| gpt5303 | 270（账本 275） | 21,881 | 1,485 | 23,366 | 0 | 0 | 270 | 712,153 | 710,052 |
| 合计 | 810（各账本 275） | 67,563 | 4,464 | 72,027 | 0 | 0 | 810 | 2,057,085 | 2,050,499 |

- provider 未返回 `cached_tokens`，记未知（`cached_known=0`），不伪造 0；
  `reasoning_tokens=0` 全部 270 次已知；CPU/GPU 设备时间不可观测，账本零值为占位符。
- USD 无经审计单价，`usd_upper_bound=null`，不写 0。
- 每个流账本 `requests=275` 含 5 次历史诊断预留（来自
  `results/phase05a/audit-20261220/network.json`，由 `service.carry` 计入），
  `unknown_usage_requests=5`、`reserved_tokens=10,240`；该 5 次为共享历史，不是
  三流各新增 5 次。实际新增真实请求为 3×270=810。
- 预算：`owner-autonomous-v3` 上限 400 请求 / 3,500,000 tokens / 43,200 s /
  USD 未知；每流实际用量远低于上限，未自动充值。

### 5.2 开发过程真实调用（必须披露）

| 目录 | 状态 | 尝试数 | tokens（输入+输出） | 说明 |
|---|---|---|---|---|
| aborted/gpt5201 | 中止 | 98 | 7,516（6,876+640） | 段提取/组合上下文预算崩溃，无未决请求 |
| aborted/gpt5211 | 中止 | 78 | 5,329（4,783+546） | 未对账 provider 超时，遗留 `pending` 与 `interrupted.json`，不宣称干净 |
| aborted/gpt5211-2 | 中止 | 98 | 7,560（6,891+669） | 上下文预算崩溃 |
| superseded/gpt5221 | 已被取代 | 270 | 23,740（22,239+1,501） | A4 长度误判与决策背景 bug，不用于门禁 |
| superseded/gpt5231 | 已被取代 | 270 | 23,302（21,810+1,492） | 同上 |
| superseded/gpt5241 | 已被取代 | 270 | 23,225（21,732+1,493） | 同上 |

开发过程合计 1,084 次真实尝试、90,672 tokens；加三条干净流 810 次 / 72,027 tokens，
05A-02 共 1,894 次真实尝试 / 162,699 tokens。上述目录保留在私有被忽略目录，不进入
公开证据包。私有 `/data/yjh/noesis_private/api_ledger.jsonl` 的 723 条记录（646 条
有 usage，392,543 tokens；77 条未知）为开发校准记录，与 live 调用账本分开统计，
live 调用不写入该文件。最终报告将再次合计。

## 6. 关键修复与失败分析

1. **伪 PASS 修复**：旧开发流中组合文本（242–320 字符）超过 `admissible` 230 字符
   上限，封存 `summary.json` 的 `a4=false`，但旧 CLI 硬编码 `a4=True` 覆盖
   `gate.json`。已移除硬编码、把上限提高到 480 字节（与组合拼接上限一致）、
   在 `audit`/`replay` 中真实计算组合与 `traced`，并加入独立 `replay.py`。
2. **决策重放不一致**：旧 `measure` 对组合选项未排除单元自身，导致 option `key`/prior
   与重放背景不一致（决策 10 失败）。已统一 `base_for()`（排除自身与父项）并在
   `measure` 中断言 `digest([u, base]) == pick['key']`；三条干净流均通过重放。
3. **上下文预算崩溃**：旧流因组合/注入过长触发 `ValueError('context budget')`。
   已加入 `fits()` 守卫（题面+256 ≤ 1536），在测量前对所有相关 P 题检查 base 与
   base+unit 均适配；干净流无崩溃。
4. **协议稳定性**：从协议哈希中移除 `commit` 字段，只哈希冻结的
   `experiments/phase05a02/{__init__,pilot,tasks}.py`、`experiments/phase05a/{service,stats,tasks}.py`、
   `src/evolution/controller.py`、`ledger.mjs`；`replay.py`/`cli.py`/测试不进入哈希，
   使提交后只读校验稳定。
5. **历史完整性 caveat**：当前 `experiments/phase05a/service.py` 与
   `src/evolution/controller.py` 的哈希与 05A-01 封存协议不同（v3 锁、admissible
   上限、env 参数）；05A-01 的原始回执未改，但旧证据不能按新协议哈希校验，故
   05A-02 使用全新预锁种子并重新封存。

## 7. 独立复算与证据位置

- 私有原始证据（git 忽略）：`results/phase05a02/live/gpt5301|gpt5302|gpt5303/`
  （各 270 个 `receipt-*.json`、`attempts.jsonl`、`protocol.json`、`decisions.json`、
  `decision-*.json`、`predictions.json`、`prediction-*.json`、`pairs.json`、
  `ledger.json`、`costs.json`、`summary.json`、`gate.json`、`checksums.json` 等）。
- 公开脱敏复算包：`results/phase05a02/evidence/gpt5301|gpt5302|gpt5303/`
  （各 51 个文件：协议、清单、预算、锁、决策、预测、经验、提取、配对、账本、成本、
  摘要、门禁、`replay.json`、脱敏 `attempts_sanitized.jsonl`、原始回执 SHA-256
  `raw_receipt_hashes.json`、README、checksums；无密钥、无原始响应体）。
- 复算命令：

```bash
cd /data/yjh/NOESIS-live
NOESIS_FREEZE_ROOT=/data/yjh/NOESIS python3 -m experiments.phase05a02.cli status
for s in 5301 5302 5303; do
  python3 -m experiments.phase05a02.replay \
    --folder results/phase05a02/live/gpt$s --seed $s \
    --config experiments/phase05a02/pilot.gpt.json
done
python3 -m unittest discover -s experiments/phase05a02 -p 'test_*.py'
```

## 8. 限制与下一步

- 三流均未出现自然退役/拒绝，A2 的退役/拒绝分支仅由隔离故障夹具覆盖，如实标记
  未观察。
- 检查点预测为保守线性近似，段 1 预测与实测有偏差；不宣称正增益或组合特异性。
- 外部对账仍缺；补齐 `review.json`（`checked_digest`、`receipts_checked`、
  `provider_audit_reference`）后重跑 `verify` 才能宣称全门通过。
- 05B 的 B1–B4 需要预注册协议、独立功效分析与强基线/消融；A 的结果不作为 B 结论。
  04R 真实 G0–G5 仍需独立运行；05C 仅在其前置通过后启动。
