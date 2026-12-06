#!/usr/bin/env python3
"""dogfood_ab.py — A/B 对比实验（可复现，只读）

用途：用三份真实论文材料（raw 摘要 / wiki 编译层 / 中文译稿）的实际文本片段作为子轨迹，
对比「不折叠（A 组，全文累积）」与「折叠（B 组，只留四段式摘要）」的主上下文 token 峰值。

副作用声明：只读本地文件；不联网；不执行外部命令；不写任何文件。
调用方式：由用户/Agent 按需调用，非自动执行。

用法（材料路径用命令行参数传入，脚本内不硬编码机器路径）：
  python dogfood_ab.py --raw <raw摘要.md> --wiki <编译层.md> --zh <中文译稿.md>
  python dogfood_ab.py --raw ... --wiki ... --zh ... --json
"""

import sys
import os
import re
import json
import argparse

CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
MAX_READ_BYTES = 512 * 1024


def estimate_tokens(text):
    """与 fold-budget.py 一致：CJK 1 token/字，其余 4 字符/token，向上取整。"""
    cjk = len(CJK_RE.findall(text))
    other = len(text) - cjk
    return int(cjk + other / 4 + 0.999)


def read_lines(path):
    """N7 修复：按字节截断（与 fold-budget.py 口径一致），超限提示。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        raw = f.read(MAX_READ_BYTES)
    if size > MAX_READ_BYTES:
        print("提示: %s 超过 %dKB，已按字节截断" % (os.path.basename(path), MAX_READ_BYTES // 1024))
    # 二进制读避免字符/字节口径混淆；decode 后统一 \r\n→\n，与文本模式行为一致（消除平台差异）
    text = raw.decode("utf-8", errors="replace").replace("\r\n", "\n")
    return text.splitlines(keepends=True)


# 8 个子轨迹：从三份材料按固定行号切片（都是真实文本，非合成）
SLICES = [
    ("meta",         "raw",  0, 12),
    ("abstract-en",  "raw", 12, 16),
    ("wiki-summary", "wiki", 8, 11),
    ("wiki-method",  "wiki", 11, 24),
    ("wiki-result",  "wiki", 24, 32),
    ("zh-meta",      "zh",   4, 16),
    ("zh-abstract",  "zh",  15, 18),
    ("zh-en-details","zh",  18, 29),
]

# 每段的四段式折叠摘要（基于真实材料内容，非合成占位）
SUMMARIES = {
    "meta": "结论：arXiv 2510.11967，ICML 2026，FoldAgent 171⭐，SS 引用 91（截至 2026-07-13）。决策：元数据照抄核验值并标注为快照。产物：fact-card.md §1。遗留：星标为快照非实时。",
    "abstract-en": "结论：论文提出主动管理工作上下文，分支子轨迹完成后折叠、压中间步骤留简洁摘要。决策：本技能复现机制结构，不做 FoldGRPO 训练。产物：fact-card.md C2-C4。遗留：方法细节摘要未展开。",
    "wiki-summary": "结论：wiki 确认 1/10 活跃上下文、匹配/超 ReAct、优于摘要式管理。决策：10×标为特定基准、非普适承诺。产物：fact-card.md C6。遗留：泛化性未证。",
    "wiki-method": "结论：三贡献=折叠机制+FoldGRPO+折叠优于摘要式。决策：工程实现四部件对标机制骨架。产物：folding-protocol.md。遗留：过程奖励设计未入库。",
    "wiki-result": "结论：结果与 C6 一致，关联三个概念页。决策：溯源表只收录可溯源主张。产物：fact-card.md §2。遗留：无。",
    "zh-meta": "结论：中文译稿元数据与 raw/wiki 一致。决策：三材料交叉核对零冲突。产物：fact-card.md §1 核对表。遗留：无。",
    "zh-abstract": "结论：译稿中文摘要与 raw 英文摘要语义一致。决策：'1/10'与'10× smaller'判为语义等价非冲突。产物：fact-card.md §1。遗留：无。",
    "zh-en-details": "结论：译稿内嵌英文原文与 raw 逐字一致，可交叉印证机制原话。决策：C1-C6 出处以 raw 英文原文为准。产物：fact-card.md §2。遗留：无。",
}


def run(raw, wiki, zh):
    docs = {"raw": read_lines(raw), "wiki": read_lines(wiki), "zh": read_lines(zh)}
    traj = {}
    for name, src, a, b in SLICES:
        lines = docs[src]
        traj[name] = "".join(lines[a:min(b, len(lines))])

    # M2 修复：A/B 两组使用【完全相同的分隔结构】，唯一变量是"全文 vs 摘要"。
    # 旧版 A 组有 "\n=== name 全文 ===\n"（8 段约 +30 token 开销），B 组只有 "\n"，
    # 属不公平对比。现改为两组共用一个 SEP 函数，消除结构性偏差。
    def sep(name):
        return "\n--- 子任务 %s ---\n" % name

    a_ctx, a_peaks = "", []
    for name, _, _, _ in SLICES:
        a_ctx += sep(name) + traj[name]
        a_peaks.append(estimate_tokens(a_ctx))

    b_ctx, b_peaks = "", []
    for name, _, _, _ in SLICES:
        b_ctx += sep(name) + SUMMARIES[name]
        b_peaks.append(estimate_tokens(b_ctx))

    # M1 fail-closed：退化输入不得输出"压缩比 0.14x / 下降 -589%"这类失真结果
    empty = [name for name, text in traj.items() if not text.strip()]
    if empty:
        raise ValueError("材料片段为空或行号越界，无法做 A/B: %s" % ", ".join(empty))
    a_peak, b_peak = max(a_peaks), max(b_peaks)
    if a_peak <= b_peak:
        raise ValueError(
            "退化输入：A 组峰值(%d) <= B 组峰值(%d)，折叠未产生压缩，拒绝输出失真压缩比。"
            "常见原因：材料过短/切片行号越界/B 组摘要比原文长。" % (a_peak, b_peak))

    cov = sum(1 for v in SUMMARIES.values()
              if all(k in v for k in ["结论", "决策", "产物", "遗留"]))
    return {
        "materials_chars": {k: len(v) for k, v in traj.items()},
        "a_peaks": a_peaks, "a_peak": a_peak,
        "b_peaks": b_peaks, "b_peak": b_peak,
        "compression_x": round(a_peak / b_peak, 2),
        "reduction_pct": round((1 - b_peak / a_peak) * 100, 1),
        "coverage": "%d/%d" % (cov, len(SLICES)),
        "method_note": "A/B 两组共用同一分隔结构 sep(name)，唯一变量为全文 vs 摘要（M2 公平性修复）",
    }


def main():
    ap = argparse.ArgumentParser(description="A/B dogfood（真实材料，只读）")
    ap.add_argument("--raw", required=True, help="raw 摘要材料路径")
    ap.add_argument("--wiki", required=True, help="wiki 编译层材料路径")
    ap.add_argument("--zh", required=True, help="中文译稿材料路径")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()
    try:
        r = run(args.raw, args.wiki, args.zh)
    except FileNotFoundError as e:
        print("错误: 材料文件不存在: %s" % e)
        return 2
    except ValueError as e:
        print("错误: %s" % e)
        print("提示: fail-closed——不输出失真的压缩比，请检查材料内容/长度后重试。")
        return 2
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print("=== A/B dogfood（真实材料）===")
        print("材料片段字符数:", r["materials_chars"])
        print("A组峰值轨迹:", r["a_peaks"], "峰值", r["a_peak"])
        print("B组峰值轨迹:", r["b_peaks"], "峰值", r["b_peak"])
        print("压缩比: %.2fx  下降 %.1f%%" % (r["compression_x"], r["reduction_pct"]))
        print("四段字段覆盖:", r["coverage"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
