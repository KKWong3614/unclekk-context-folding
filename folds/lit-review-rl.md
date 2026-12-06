# 示例子轨迹存档 · lit-review-rl

> ⚠️ 这是**演示用示例存档**，证明 `[[folds/lit-review-rl.md]]` 引用可达、折叠机制可跑通。
> 内容对应 `templates/folding-summary.md` 与 `templates/fold-log.md` 中的 `lit-review-rl` 示例。
> 实际使用时，`folds/<id>.md` 在工作目录按需生成，不由本技能预置。

## 子轨迹全文（模拟，非真实 LLM 运行）

**任务**：梳理 FoldGRPO 过程奖励设计。

- Step 1：读 raw 摘要，定位 "FoldGRPO with specific process rewards" 原话。
- Step 2：查 wiki 编译层，确认过程奖励目的是 "鼓励有效任务分解与上下文管理"。
- Step 3：查中文译稿，交叉核对三点机制描述一致。
- Step 4：判断——训练侧（FoldGRPO）需 GPU + RL 管线，本地不具备；论文摘要未给奖励公式细节。
- Step 5：决策——本技能采用纯 prompt 编排层复现结构，不做训练复刻。
- Step 6：结论归档到 fact-card.md C5，标记"仅限论文训练侧"。

## 对应折叠摘要

（见 `templates/folding-summary.md` 的 lit-review-rl 示例块；压缩前约 8200 token，摘要约 1150 token，示例估算值。）

## 变更记录

- 2026-11-23：创建演示示例存档，使示例引用可达。
