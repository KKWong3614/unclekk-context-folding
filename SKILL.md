---
slug: unclekk-context-folding
name: unclekk-context-folding
displayName: UncleKK 上下文折叠术 | Context-Folding for Long-Horizon Tasks
version: 1.0.9
summary: >-
  给长程任务装一个"上下文预算管理器"：子任务做完就折叠成结构化摘要回写，中间步骤就地压缩，
  让主上下文始终精简。纯 prompt 编排层，通用 LLM 可跑，无需 GPU/训练。
description: >-
  Load for long-horizon tasks nearing context budget or multi-step subtasks; fold completed
  subtasks into structured summaries and compress intermediate steps. Triggers: 长程任务/上下文预算/多步子任务/上下文溢出.
description_zh: >-
  长程任务、上下文逼近预算、多步子任务、上下文溢出、中间步骤膨胀时加载；把完成子任务折叠成结构化摘要回写，
  压缩中间步骤，保持主上下文精简。
description_en: Fold completed subtasks into structured summaries; keep long-horizon main context lean.
license: MIT
tags: [context-management, long-horizon, agent, folding, prompt-orchestration, unclekk]
triggers: [长程任务, 上下文预算, 逼近预算, 上下文溢出, 多步子任务, 中间步骤膨胀, context folding, 折叠, 上下文管理]
---

# UncleKK 上下文折叠术 | Context-Folding for Long-Horizon Tasks

**写给谁 | Audience**：所有 Agent 用户——从没写过工作流的新手（照「最小运行示例」复制即可）到维护复杂长程任务的专业用户。
术语首次出现即解释：*子轨迹*（sub-trajectory）= 为完成一个子任务而展开的一段独立工具调用序列；*折叠*（fold）= 把这段序列压成一句摘要回写。

## 一句话定位

> 给长程任务装一个"上下文预算管理器"——子任务做完就折叠成结构化摘要回写，中间步骤就地压缩，让主上下文始终精简。

**论文锚点**：源于 Context-Folding（arXiv:2510.11967，ICML 2026），论文证明了"分支子轨迹→完成后折叠→压中间步骤留简洁摘要"机制，在 Deep Research / SWE 上以约 1/10 活跃上下文匹配或超越 ReAct（[[fact-card.md]] C1-C6）。
**本技能是纯 prompt 编排层**（任务书推荐方案），复现机制结构，**不复刻 FoldGRPO 训练**、不宣称达到论文全效（见「局限」）。

## 最小运行示例 | Minimal example（60 秒可跑）

先设 `SKILL_ROOT` 指向本技能目录（**路径用环境变量，不硬编码机器路径**，规则 14），再复制运行：

```bash
export SKILL_ROOT="${HOME}/.workbuddy/skills/unclekk-context-folding"
python "$SKILL_ROOT/scripts/fold-budget.py" estimate "这是一个中文测试句子 with some English words"
# T2 需宿主能导出主上下文；若不能，跳过此行、只用 T1（子任务完成）+T3（轮次）触发折叠
printf '%s' "这里是当前主上下文快照文本" | python "$SKILL_ROOT/scripts/fold-budget.py" check --stdin --budget 128000 --threshold 0.7
```

PowerShell 等价：

```powershell
$env:SKILL_ROOT = "$env:USERPROFILE\.workbuddy\skills\unclekk-context-folding"
python "$env:SKILL_ROOT\scripts\fold-budget.py" estimate "这是一个中文测试句子 with some English words"
"这里是当前主上下文快照文本" | python "$env:SKILL_ROOT\scripts\fold-budget.py" check --stdin --budget 128000
```

---

## 何时使用 | When to use（自动触发条件）

- 长程任务：预计要跨多个子任务、几十步工具调用才能完成。
- 上下文逼近预算：主上下文 token 占用达到预算阈值（默认 70%）。
- 多步子任务：一个子任务产出结果后，后续步骤不再需要它的中间过程。
- 上下文溢出/中间步骤膨胀：出现"忘了前面决策""重复踩坑""token 不够"迹象。

**不适用 | Out of scope**：
- 单步/短任务——折叠开销大于收益。
- 需要完整保留推理链的审计场景（除非启用存档策略）——折叠会丢中间步骤。
- 不与 `cross-agent-memory`（跨会话记忆）、`unclekk-metacog-self-evolve`（能力优化）重叠；只管"单次任务内上下文篇幅"。
- 不做论文选题/入库（`paper-topic-scout` / `arxiv-github-vault-ingest`）、不做通用脚手架（`skill-creator`）、不替代安全审计（`skills-security-check`）。

---

## 第一部分 · 操作指令（Operating Instructions）

> 论文依据标注在括号；无原话支撑处标「工程实现」。完整协议见 [[folding-protocol.md]]。

### 🔴 执行主体声明（动手前必读，工程实现）

> 论文说"agent 主动折叠"，但主流 agent 运行时的对话 transcript 是 **append-only** 的——**LLM 本身无法删除自己历史里的 token**。本技能是纯 prompt 编排层，因此必须先明确"谁来物理执行移除"：

| 路径 | 执行者 | 做法 | 真正节省的是什么 |
|---|---|---|---|
| **A · 宿主可覆写 context** | 宿主/框架（原生 API） | Agent 按本技能产出摘要块 + 回写指令；宿主用其 context 管理 API 裁剪 transcript、移除中间步骤 | 模型可见上下文**长度** |
| **B · 无覆写能力（通用 LLM/agent，默认）** | Agent 自身（构造 prompt 时） | 降级为"外置状态文件 + 每轮只重注入摘要块"：旧子轨迹落盘存档，后续每轮只注入摘要块，不重放中间步骤全文 | 每轮**注入量**与注意力负担；**不是**历史 transcript 长度 |

**判定规则**：若宿主不提供 context 覆写/裁剪 API → 一律走路径 B，并在 fold-log「存档路径」列注明 `降级B`；**不得声称"物理压缩了主上下文"**。论文 10× 出自 FoldGRPO 训练环境（非工程"路径 A"专属）；路径 B 不承诺同等倍率。
**通用兜底（第三层）**：A/B 都依赖宿主能力（覆写 API / prompt 注入）。若两者皆无，本技能只产出摘要文件，由**人工重开会话粘贴摘要**续接——折叠退化为人工交接，不自动生效。

> 来源：异族独立审计 H1（2026-11-23）。原稿误将"移除中间步骤"当作 LLM 可直接执行的动作，本声明修复。

**Step 0 · 建账**：任务开始，初始化 `templates/fold-log.md`（空表），确定上下文预算 `B` 与触发比例 `θ`（默认 0.7）。【工程实现】

**Step 1 · 分支**：识别可独立完成的子任务，为其开出子轨迹；每个子任务一个 kebab-case id。（论文 "procedurally branch into a sub-trajectory"，C3 已证明）

**Step 2 · 判定触发**：子轨迹结束时按三触发器判定（[[folding-protocol.md]] §2）：
- T1 子任务完成（贴论文 "fold it upon completion"，C4）→ 折叠；
- T2 主上下文 token ≥ B×θ → 折叠。【工程实现】**前置步骤**：先把**当前主上下文导出为快照**（`--stdin` 管道或快照文件），再 `scripts/fold-budget.py check --stdin ...` 测该快照——测量对象是主上下文快照，**不是任意文件**；宿主无法导出主上下文时 T2 不可判定，退化只用 T1/T3（见 H2 修复说明）。
- T3 工具轮次 ≥ N（默认 10）且无新增有效信息 → 折叠。【工程实现】

🔴 **CHECKPOINT**：子任务结果未定型 / 中间产物未落盘 / 折叠会丢不可逆上下文且无法存档 → **停**，不强行折叠，fail-closed 上报。

**Step 3 · 折叠**：按 `templates/folding-summary.md` 四段式压缩子轨迹为摘要（结论/关键决策/产物路径/未解决问题）。四段字段是工程实现；"留简洁摘要"是论文 C4。

**Step 4 · 回写**：按 [[folding-protocol.md]] §4 把摘要写回主上下文（`FOLD-START/FOLD-END` 块），中间步骤就地移除；在 fold-log 追加一行。**第三层**：不回写宿主，只落盘摘要+登记 log，待人工重开会话粘贴续接。

**Step 5 · 存档（可选）**：需回查时把子轨迹全文存 `folds/<id>.md`，摘要中用 `[[folds/<id>.md]]` 引用（[[folding-protocol.md]] §5，工程实现）。

**Step 6 · 复核**：跑 `scripts/fold-budget.py log-stats` 确认压缩比；确认主上下文不含中间步骤全文（等于没折叠则不合格）。**第三层**：改验摘要已落盘、log 已登记，向人工交接。

---

## 第二部分 · 可执行工具（Executable Tools）

| 工具 | 用途 | 输入契约 | 输出契约 | 副作用 |
|---|---|---|---|---|
| `scripts/fold-budget.py estimate` | token 启发式估算 | 文件路径或字面字符串 | 估算 token + 字符明细 | 无：只读本地、不联网、不执行外部命令 |
| `scripts/fold-budget.py check` | 判定主上下文快照是否逼近预算（T2） | `--stdin` 或快照文件 + `--budget` + `--threshold` | 快照占用率 + 是否触发（退出码 1=需折叠；set -e 下需显式捕获） | 同上 |
| `scripts/fold-budget.py log-stats` | 统计折叠次数/压缩比 | fold-log.md 路径 | 折叠次数 + 累计压缩前后 token + 压缩比 | 同上 |
| `scripts/dogfood_ab.py` | A/B dogfood 复现（真实材料） | `--raw/--wiki/--zh` 三材料路径 | token 峰值对比 + 压缩比 + 覆盖率 | 同上（只读） |
| `scripts/selftest.py` | 回归断言 | 无参 | PASS/FAIL+退出码 | 写系统 temp |

所有工具**按需调用，非自动执行**；纯 Python 标准库，无依赖、无 GPU、无网络。

> **L1 · exit 1 是业务语义非失败**：`check` 返回 1=建议折叠、0=充裕、2=错误。`set -e` 下须捕获，否则被当失败中断：
> ```bash
> set +e; printf '%s' "$SNAPSHOT" | python "$SKILL_ROOT/scripts/fold-budget.py" check --stdin; rc=$?; set -e
> if [ "$rc" -eq 1 ]; then echo "触发 T2"; fi   # 用 if 而非 &&：rc=0 时本行仍返回 0，不触发 set -e
> ```

---

## 第三部分 · 验证流程（Verification Procedures）

- [ ] 四段式摘要齐备，结论/决策/产物/遗留无遗漏（对照 `templates/folding-summary.md`）。
- [ ] 折叠后主上下文不含中间步骤全文（含则不合格）。
- [ ] fold-log 每条记录 token 前后可比、压缩比 > 1。
- [ ] 若启用存档，`[[folds/<id>.md]]` 引用可达。
- [ ] `python scripts/selftest.py` 全 PASS。
- [ ] A/B dogfood 有量化记录（见 [[dogfood-report.md]]）——**仅机制方向性证据**：3.51x 是人工摘要长度比，不证明 agent 摘要能力，不作结论。

**可跑示例**：`templates/folding-summary.md` 的 `lit-review-rl` + `templates/fold-log.md` 记录（8200→1150，7.13x，估算非论文实测）+ 存档 `folds/lit-review-rl.md`。真实材料 dogfood 见 [[dogfood-report.md]]（公平 3.51x）。

**良品判据**：三段自洽（指令提到的输出工具能产出、验证能检查）+ 每条主张可溯源（[[fact-card.md]]）+ 局限单列 + ≥1 可跑示例。

---

## 局限 | Limitations（诚实披露，单列）

- **论文材料仅摘要级**：正文方法细节、过程奖励设计、实验配置未入库；凡摘要未展开处（触发器阈值/摘要格式/回写格式/存档）均为**工程实现**，非论文结论。
- **10× 是特定基准结果**：Deep Research / SWE 下的活跃上下文倍率；本技能描述为"在部分长程任务上可显著压缩"，不承诺普适 10 倍。
- **可学习性依赖训练**：论文折叠行为由 FoldGRPO 训练而来；纯 prompt 只近似结构，效果需 dogfood 实测。
- **摘要信息损失**：折叠丢中间步骤，模板设计不当会丢关键上下文 → 必须配存档/回查。
- **指标为快照**：ICML 2026、171⭐、SS 引用 91 为截至 2026-07-13 入库快照、按任务书照抄、非实时核验；中等热度，禁止攀比高星。
- **安全面**：任务含敏感数据时先限定处理边界再折叠；过 `skills-security-check`。

---

## FAQ

**Q1. 子任务还没做完，但预算快满了，折不折？**
A. 不折半成品。先落盘已有产物，再按 T2 折叠已完成部分；若中间步骤是后续唯一依据且无法存档 → fail-closed 停下。实例：调研到一半 token 到 70%，先存草稿到 `folds/`，再折。

**Q2. 折叠和摘要式上下文管理（summarization）有什么不同？**
A. 论文摘要明确"显著优于依赖摘要式管理的模型"（C6）。区别：折叠是**子任务完成时结构化压中间步骤 + 可回查存档**，摘要式是笼统压缩全文。本技能用四段式 + 可选存档体现这个区别。

**Q3. 会不会丢信息？**
A. 会丢中间步骤——这是折叠的本意。防丢靠两点：四段式摘要保结果/决策/产物/遗留；可选存档保全文供 `[[...]]` 回查。坑点：只折叠不存档 = 不可追溯。

**Q4. 需要 GPU 或训练吗？**
A. 不需要。纯 prompt 编排 + 一个只读 Python 标准库脚本。论文的 FoldGRPO 训练侧本技能不采用（无 GPU、论文细节不足）。

**Q5. 和跨会话记忆是什么关系？**
A. 正交。记忆管"跨会话留存"，折叠管"单次任务内中间步骤丢弃+摘要回写"。长程任务里两者可同时用。

---

## 参考文件 | References

- [[folding-protocol.md]] — 四部件协议（触发器/摘要/回写/存档），全标工程实现
- [[fact-card.md]] — 三材料核对+C1-C6 主张+E1-E4 实现+冲突披露
- [[dogfood-report.md]] — A/B 量化+自评；[[audit-report-v1.0.5.md]]、[[audit-report-v1.0.7.md]] 随包复审报告
- `templates/folding-summary.md` — 四段式折叠摘要模板 + 可跑示例
- `templates/fold-log.md` — 折叠记录表 + 可跑示例
- `folds/lit-review-rl.md` — 演示用示例存档（证明存档引用可达）
- `scripts/fold-budget.py` — 只读 token 预算检查器
- `scripts/dogfood_ab.py` — 可复现 A/B 实验脚本（只读）

---

## 审计报告样例 | Sample audit report

实测 `spec_audit.py --path <本技能目录>` 结论（脚本见 [[dogfood-report.md]] §5.1，外部插件、无则可跳过）：

```
[PASS] C01-C15 全部 ERROR/WARN 项 · [PASS] C17 · [PASS] C18
[SKIP] C16 双语顺序（未指定 --target，非缺陷）
----------------------------------------------------------------
通过 17/18 · ERROR 0 · WARN 0 · SKIP 1 · 得分 94
结论: PASS
```

> 行数字节数以实测为准；完整审计见 [[dogfood-report.md]] §5。

---

## 步数上限与兜底 | Step budget & fail-safe

| 项 | 上限 | 超限行为 |
|---|---|---|
| 单次任务折叠次数 | 建议 ≤ 20 | 超出提示复核任务是否该拆分 |
| fold-budget 扫描文件 | 单文件 ≤ 512KB | 超限截断后估算，不报错 |
| 脚本异常 | 任意 | 工具异常跳过、人工估算（fail-open）；退化输入（空 log / 空材料 / 压缩比≤1）fail-closed exit 2 |

**兜底原则**：折叠触发器判定失败或脚本异常 → 停下/跳过该步并如实报告，不带着错误压缩比继续。

---

## 变更记录 | Changelog

- **v1.0.9**：补齐 L-NEW-1/2/4——两复审报告随包分发（修复断链歧义）；星标口径统一为「截至 2026-07-13 快照、按任务书照抄、非实时核验」；新增 `scripts/selftest.py` 固化 21 条回归断言。
- v1.0.8：第三轮 5 项实修（stdin 截断/示例区匹配/10×归因/字符数口径/第三层兜底）。v1.0.7：5 项残留清理。v1.0.6：N1-N7。v1.0.5：L1/L3。v1.0.4：M1。v1.0.3：M2/M3/M4。v1.0.2：H1-H3。v1.0.1：真实 dogfood。v1.0.0：初版。
