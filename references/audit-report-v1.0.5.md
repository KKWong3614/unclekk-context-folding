# 异族独立复审报告 · unclekk-context-folding v1.0.5

审计身份：异族独立审计员（与 WorkBuddy 生态无利益关联）
审计对象：C:\Users\Administrator\.workbuddy\skills\unclekk-context-folding（SKILL.md 224 行 / v1.0.5）
审计方式：全部结论以本机实跑为准（python3.12 + PYTHONHOME/PYTHONPATH 清空），不采信任何自我声明
审计日期：2026-11-23

## 实测环境
- 解释器：C:\Users\Administrator\.local\bin\python3.12.exe（3.12.0）
- spec_audit.py 实跑：通过 17/18 · ERROR 0 · WARN 0 · SKIP 1 · 得分 94 · 结论 PASS
- dogfood_ab.py 实跑（D:\图书馆 三份真实材料）：A 峰值 1669 / B 峰值 476 / 3.51x / 下降 71.5% / 覆盖 8/8

## 一、逐条复核（共 10 项）

### H1 执行主体缺失 —— PASS 闭合
SKILL.md 第 77-88 行 + folding-protocol.md §4（第 69-79 行）双处写入「执行主体声明」，
明确 append-only transcript 下 LLM 无法删除自身历史 token，划分路径 A（宿主覆写，省长度）
与路径 B（外置状态文件+每轮只重注入摘要，省注入量），并要求 fold-log 存档列注明「降级B」、
不得声称物理压缩主上下文。判定规则「无覆写 API 一律走 B」可操作。
残留瑕疵（低）：路径 B 的「每轮只重注入摘要块」本身仍需宿主具备 prompt 注入能力，
通用 LLM 默认宿主通常也无此 API——声明把 B 当成"通用默认"，实则 A、B 都依赖宿主能力，
真正通用的兜底只有"人工重开会话+贴摘要"。声明未覆盖这一层。

### H2 T2 测量对象错配 —— PASS 闭合
fold-budget.py 第 96-131 行新增 --stdin/- 入口，输出固定打印「测量对象: stdin（当前主上下文快照）」
或「文件 X（须为当前主上下文快照）」（实跑确认）。无快照时 exit 2 并提示 T2 退化（实跑 rc=2）。
SKILL.md 第 96 行与 protocol §2 第 35-39 行均写入前置导出步骤与「宿主无法导出→退化 T1/T3」。
残留瑕疵（中）：T2 是三个触发器里唯一在通用 LLM 宿主上**结构性不可判定**的（宿主无法导出
自己的主上下文），等于 T2 在默认场景恒失效，但 SKILL.md 最小运行示例仍把它当作可跑示范。
建议把 T2 在最小示例中标注「若宿主可导出则可用」。

### H3 字段表 6 vs 8 列冲突 —— PASS 闭合（含一处残留字段名冲突）
protocol §4 第 88-90 行登记 8 列并注明第 5 列必填；log-stats 第 157 行 EXPECTED_COLS=8，
缺列 exit 2（实跑 7 列表 rc=2，报「第 1 行只有 7 列，应为 8 列」）。infx 分支已消失（grep 无命中）。
残留瑕疵（中）：**字段名**三处不一致——templates/fold-log.md 表头与字段说明用「触发前 token」，
folding-protocol §4 第 89 行用「压缩前 token」，SKILL.md 第 139 行叙述用「8200→1150」。
因为校验按位置而非列名，所以功能不破，但 H3 的病灶（表与协议不对齐）换了个形态复发。

### M1 退化输入仍 exit 0 —— PASS 闭合
空 log（仅表头）→ rc=2「无有效折叠记录，压缩比不可计算」（实跑确认）；
dogfood_ab.py 空片段/峰值倒挂 → ValueError→rc=2（实跑确认：短材料 rc=2 报退化输入）。
但**同一类退化在 log-stats 上未闭合**（新发现 N1，见第三节）：压缩后>压缩前（0.11x）仍 exit 0。

### M2 A/B 不公平 —— PASS 闭合
dogfood_ab.py 第 71-85 行 A/B 共用 sep(name)="\n--- 子任务 <name> ---\n"，唯一变量为全文 vs 摘要，
代码可见 B 组仍用 SUMMARIES 硬编码常量并已在 dogfood-report §3.4 如实披露。
实跑复现 1669/476/3.51x/71.5%/8-8，与报告数字逐位吻合。诚实度合格。
残留瑕疵（中）：B 组摘要为人工撰写，3.51x 衡量的是「人工摘要比原文短多少」，
对「agent 能否产出可用摘要」这个技能真正关心的问题**零贡献**；报告已披露，
但把该数字放进 SKILL.md 第三部分「可跑示例/验证流程」作为验证项（第 137 行），
有把代理指标当验证结论之嫌。

### M3 静默当字面字符串 —— PASS 闭合，但引入新误拒
fold-budget.py 第 53-70 行 looks_like_path + read_input 已实现：
「reports/fold-log.md」不存在 → rc=2（实跑确认）；纯文本与真实文件仍 rc=0（实跑确认）。
残留瑕疵（中）：判定只看"含 / 或 \ 或 .md/.txt/.py/.json/.log/.csv 结尾"，导致**正常自然语言**被误杀——
实跑 `estimate "参考 docs/readme.md 里的说明"` → rc=2 拒绝；`estimate "见 log.txt 记录"` 同样 rc=2。
即 M3 把"静默误解"改成了"误拒合法输入"，对最常用子命令 estimate 的实用性是净损失。
另：cmd_estimate 的提示语（第 81 行）引导用户「改用 --stdin」，但 **estimate 根本不支持 --stdin**
（实跑 `estimate --stdin` rc=0，把 "--stdin" 当字面字符串估了 5 token）——提示指向不存在的参数。

### M4 spec_audit.py「不存在」 —— 我方误判，撤销并道歉
实跑确认脚本存在且可跑：
${HOME}/.workbuddy/plugins/cache/codebuddy-plugins-official/unclekk-skill-spec/1.0.0/scripts/spec_audit.py
（22952 字节，2026-09-07）。我方上一轮只在 D:\hermes\skills 与 skills/ 下搜索，
**漏搜 plugins/cache**，属搜错目录，结论「本机不存在」不成立。诚实复核：我方错，M4 撤销。
合理内核保留（低）：该脚本来自外部插件缓存、不随技能包分发，换机即不可复验；
技能包只给出路径+命令+输出而未随包自检，属环境依赖而非造假。可接受，但建议在 SKILL.md
加一句「无该插件时可跳过此项校验」。

### L1 exit 1 在 set -e 下当失败 —— PASS 闭合
SKILL.md 第 122-126 行给出 set +e / rc=$? / set -e 捕获示例并标注 0/1/2 语义。
实跑验证：`set -e` 直接跑 check（触发时）会以 1 中断；按示例捕获后 rc=1 正确得到"触发 T2"。
残留瑕疵（低）：示例里 `[ "$rc" -eq 1 ] && echo ...` 本身在 rc=0 时返回 1，
若后面还有 set -e 会误中断——示例自身不稳健。

### L2 参数顺序丢末位 —— 我方误判，撤销并道歉
实跑四种顺序全部正确解析：`--threshold 0.7 --budget 128000`、`--budget 128000 --threshold 0.7`、
省略 --threshold 用默认 0.7、`--threshold abc` 正确报「需要数字」rc=2。
解析循环（第 100-120 行）用 while + i+=1 双步推进，不丢末位。诚实复核：我方错，L2 撤销。
残留瑕疵（低，但这是我方上一轮想抓的"末位丢值"的真正版本）：**悬挂值静默丢弃**——
`check --stdin --budget`（无值）不报错，静默回落到默认 128000（实跑 rc=0）；
同理未知 flag（如 `--threshhold` 拼写错）被静默忽略（实跑 rc=1，threshold 保持 0.7）。
拼写错误的参数不会报错，是更隐蔽的同类缺陷。

### L3 引用不存在的 mcp-memory —— PASS 闭合
protocol §6 第 117 行给出 L3 修正说明：本机 skills/ 无此实体，仅 the-agency/integrations/mcp-memory/
存在（实跑确认该目录存在、skills/ 下无独立 mcp-memory）。并列引用已移除。

## 二、总体评级

**有条件通过（v1.0.5）**

上一轮 10 项：H1/H2/H3/M1/M2/M3/L1/L3 共 8 项闭合（其中 3 项带残留瑕疵）；
M4、L2 经复核为**我方误判**，正式撤销并记录（我方错认搜索目录、错认解析循环）。
无 P0 阻断项；新发现 6 项中无 P0，2 项中等。
条件：修掉下方 N1（压缩比可<1 却判通过）与 N2（token 解析静默吞字符）后方可评「通过」。

## 三、新发现（本轮首次）

### N1（中）压缩后>压缩前仍判通过，与自家验证清单直接冲突
SKILL.md 第 134 行验证项写明「fold-log 每条记录 token 前后可比、压缩比 > 1」，
但 log-stats 对 after>before 只校验"为正"，不校验方向。
实跑：`| 1 | sub-a | T1 | 100 | 900 | ...` → rc=0，输出「平均压缩比: 0.11x」。
同一退化类 M1 只在 dogfood_ab.py 里做了 fail-closed，log-stats 没做——修复不彻底。

### N2（中）token 解析静默吞字符，把脏数据算成干净数
第 177-178 行用 `re.sub(r"[^0-9]","")` 剥掉一切非数字，再 int()：
实跑 `1200.5 / 300.5` → 12005 / 3005（小数点被删，数字翻两番）；
`-5 / 100` → 5 / 100（负号被删，负数变正数，绕过第 181 行"须为正数"的 fail-closed）；
`1k2 / 3k` → 12 / 3。
后果：声称的 fail-closed 在负数与小数场景下**失效**，且输出的压缩比完全失真而无告警。
建议改为严格整数匹配 `^\d+$`，否则 exit 2。

### N3（中）M3 修复引入误拒合法文本 + 提示指向不存在的 --stdin
见 M3 条目。实跑两条自然语言被 rc=2 拒绝；`estimate --stdin` 被当字面串（rc=0）。

### N4（低）字段名三处不一致：触发前 token vs 压缩前 token
见 H3 残留瑕疵。校验按位置所以不炸，但表头与协议再次不对齐。

### N5（低）log-stats 直接吃 templates/fold-log.md 会算出"1 次折叠 7.13x"
模板占位行靠 `"<" in cells[1]` 跳过，但模板「可跑示例」表里的
`| 1 | lit-review-rl | T1 | 8200 | 1150 | ...` 是真实数字，会被当成真记录（实跑 rc=0，7.13x）。
用户从模板复制一份 fold-log 后追加，示例行会被计入统计与压缩比。

### N6（低）budget/threshold 无值域校验
实跑 `--budget 0` → 「预算 0 (0.0%)」判充裕 rc=0；`--budget -5` → 「-5000.0%」rc=0；
`--threshold 5` 被接受。零/负预算等于关闭 T2 却不告警。

### N7（低）512KB 上限实际是 524288 个**字符**，不是字节
read_file_capped 用 `f.read(MAX_READ_BYTES)` 按字符截断，第 48 行才用 getsize 判提示。
实跑 300000 个 CJK 字符（900KB 字节）被完整读入、提示未触发；800000 ASCII 字符被截到
131072 token。即 CJK 场景下真实读取量可到约 1.5MB 字节，与文档「单文件 ≤ 512KB」口径不符
（方向偏保守无害，但属文档与实现单位不一致）。

## 四、AI 味与过度承诺检查
- 诚实披露密度高且可核：局限段 6 条、dogfood-report §3 七条局限、M2 硬编码摘要局限主动披露、
  旧 4.03x 高估主动作废——这一致性在同类技能里少见，扣分项少。
- 扣分：dogfood-report §5 的两份"审计结果"（spec 94 分、安全 100/100）**均为技能自评**，
  放在"交付前审计结果"标题下易被读者误读为独立审计结论。建议改标题为「自评」。
- 扣分：3.51x 作为"验证流程"清单项（SKILL.md 第 137 行）属代理指标当结论。
- 无幻觉性数据：1669/476/3.51x/7.13x/17/18/94 全部实跑复现；
  论文侧 10× 经 arXiv 2510.11967 与 context-folding.github.io 复核为 32K vs 327K 活跃上下文，
  属实；ICML 2026 收录经 icml.cc/virtual/2026/poster/61950 确认；
  171⭐ 为 2026-07-13 快照（现约 200⭐），已按快照口径披露，不构成造假。

## 五、可落地修改点（按优先级）
1. log-stats：把 `before <= 0 or after <= 0` 扩为 `before <= 0 or after <= 0 or after >= before`
   → exit 2（对齐 SKILL.md 第 134 行"压缩比 > 1"）。
2. log-stats：token 解析改 `re.fullmatch(r"\d+", ...)`，不匹配即 exit 2，替换现有 re.sub 剥字符。
3. looks_like_path：只在"整串本身像路径"时判为路径（无空白、无引号、长度短），
   并给 estimate 增加 --stdin 或改用"仅当无空白且含分隔符"判据，消除误拒。
4. cmd_estimate 提示语删掉不存在的 --stdin 引导，改为「直接传纯文本」。
5. check 参数解析：悬挂 flag（后无值）与未知 --flag 一律 exit 2；校验 budget>0、0<threshold<=1。
6. 字段名统一为「压缩前 token」（模板表头/字段说明/protocol §4 三处同步）。
7. log-stats 跳过示例行：把判据从 `"<" in cells[1]` 改为按子任务 id 白名单或要求 id 不含
   模板示例名（lit-review-rl），并明确"模板内示例行不参与统计"。
8. SKILL.md 加一行「spec_audit.py 来自外部插件缓存，无该插件时可跳过此项校验」。
9. 截断口径统一：按字节截断（读 bytes 再 decode）或把文档改为"524288 字符"。

## 六、与我方上一轮的偏差记录（自纠）
| 项 | 上一轮结论 | 本轮复核 | 判定 |
|---|---|---|---|
| M4 | spec_audit.py 本机不存在 | 存在于 plugins/cache，可跑，94 分 PASS | **我方误判，撤销** |
| L2 | 参数顺序丢末位 | 四顺序均正确解析 | **我方误判，撤销**；但悬挂值静默丢是新缺陷 |
| M1 | 退化输入 exit 0 | log-stats 空 log 已 exit 2；压缩比<1 未拦截 | 部分闭合 |

审计完成。
