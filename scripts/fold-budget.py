#!/usr/bin/env python3
"""fold-budget.py — 上下文预算检查器（unclekk-context-folding 的可执行工具段）

用途（工程实现，非论文结论）：
  1. estimate  : 估算文本 token 数（启发式，不联网、不用 tokenizer）
  2. check     : 判断"当前主上下文快照"token 是否逼近预算阈值（折叠触发器 T2）
  3. log-stats : 统计 fold-log.md 的折叠次数与压缩比

副作用声明：只读本地文件/stdin；不联网；不执行外部命令；不写任何文件。
调用方式：由用户/Agent 按需调用，非自动执行。

⚠️ 测量对象（H2 修复）：check 测的是"当前主上下文的快照文本"，不是任意文件。
   T2 前置步骤：先把当前主上下文导出为快照（管道 stdin 或文件），再 check。
   若宿主无法导出主上下文 → T2 不可判定，退化为只用 T1/T3，不要拿无关文件充数。

用法：
  python fold-budget.py estimate <file-or-string>
  python fold-budget.py check --stdin --budget 128000 --threshold 0.7   # 管道输入主上下文快照
  cat context-snapshot.md | python fold-budget.py check - --budget 128000
  python fold-budget.py check <context-snapshot.md> --budget 128000 --threshold 0.7
  python fold-budget.py log-stats <fold-log.md>
"""

import sys
import os
import re

# token 估算启发式：CJK 字符约 1 token/字，英文约 1 token/4 字符，取偏保守值。
CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")


def estimate_tokens(text):
    """返回 (估算token, 明细)。规则：CJK 每字 1 token；其余按 4 字符 1 token。"""
    cjk = len(CJK_RE.findall(text))
    other = len(text) - cjk
    other_tokens = other / 4.0
    total = int(cjk + other_tokens + 0.999)  # 向上取整，偏保守
    return total, {"cjk_chars": cjk, "other_chars": other, "other_tokens": round(other_tokens, 1)}


MAX_READ_BYTES = 512 * 1024  # 单文件读取上限：512KB，超限截断（兜底，对应 SKILL.md 步数表）


def read_file_capped(path):
    """N7 修复：按【字节】截断（非字符），真正限制 ≤512KB；超限提示后只读前缀。"""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        raw = f.read(MAX_READ_BYTES)          # 真·字节上限
    if size > MAX_READ_BYTES:
        print("提示: 文件超过 %dKB（实际 %d 字节），已按字节截断读取" % (MAX_READ_BYTES // 1024, size))
    return raw.decode("utf-8", errors="replace").replace("\r\n", "\n")  # 二进制读后统一换行，与文本模式一致


def read_stdin_capped():
    """M-NEW-1 修复：stdin 也按【字节】截断并提示，与文件侧行为一致。
    文本模式 read(N) 读的是字符数，中文下会低估占用；且静默截断会让 T2 测量对象失真。"""
    buf = getattr(sys.stdin, "buffer", None)
    if buf is None:  # 极端兜底：stdin 无二进制层（如被替换的伪流）
        return sys.stdin.read(MAX_READ_BYTES).replace("\r\n", "\n")
    raw = buf.read(MAX_READ_BYTES)
    if len(raw) >= MAX_READ_BYTES and buf.read(1):  # 探测是否还有剩余字节
        print("提示: stdin 超过 %dKB，已按字节截断读取（仅前 %d 字节参与估算，占用率被低估）"
              % (MAX_READ_BYTES // 1024, MAX_READ_BYTES))
    return raw.decode("utf-8", errors="replace").replace("\r\n", "\n")


def looks_like_path(s):
    """N3 修复：仅当整串本身像路径时判 true，避免误拒含路径符号的自然语言。"""
    if not s or len(s) > 260:
        return False
    # 关键：自然语言含空白；路径整串无空白。先排除含空白者。
    if any(ch.isspace() for ch in s):
        return False
    if "/" in s or "\\" in s:               # 整串无空白 + 含路径分隔符
        return True
    if re.fullmatch(r"[\w.\-]+\.(md|txt|py|json|log|csv)", s, re.IGNORECASE):  # 纯文件名
        return True
    return False


def read_input(arg):
    """已存在文件→读内容；'像路径但不存在'→报错退出（M3 fail-closed）；否则字面字符串。"""
    if os.path.isfile(arg):
        return read_file_capped(arg), True
    if looks_like_path(arg):
        raise ValueError("输入看起来像文件路径但不存在: %s" % arg)
    return arg, False


def cmd_estimate(args):
    if not args:
        print("用法: fold-budget.py estimate <file-or-string>")
        return 2
    try:
        text, is_file = read_input(args[0])
    except ValueError as e:
        print("错误: %s" % e)
        print("提示: 若确为字面文本，请避免整串形如路径（如 'xxx.md'）；estimate 无 --stdin 参数。")
        return 2
    total, detail = estimate_tokens(text)
    print("模式: estimate")
    print("输入: %s" % ("文件 " + args[0] if is_file else "字面字符串"))
    print("字符数: %d (CJK %d / 其他 %d)" % (len(text), detail["cjk_chars"], detail["other_chars"]))
    print("估算 token: %d" % total)
    print("说明: 启发式估算，非精确 tokenizer；用于相对比较，勿当精确值。")
    return 0


def cmd_check(args):
    if not args:
        print("用法: fold-budget.py check --stdin | <context-snapshot.md> --budget N --threshold 0.7")
        return 2
    # 解析：第一个非 -- 参数作为快照文件路径；"--stdin" 或 "-" 表示从 stdin 读主上下文快照
    src, use_stdin = None, False
    budget, threshold = 128000, 0.7
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("--stdin", "-"):
            use_stdin = True
        elif a in ("--budget", "--threshold"):
            # N6/L2-residual：悬挂值（后无参）必须报错，不再静默回落默认
            if i + 1 >= len(args) or args[i + 1].startswith("--"):
                print("错误: %s 缺少参数值" % a)
                return 2
            try:
                if a == "--budget":
                    budget = int(args[i + 1])
                else:
                    threshold = float(args[i + 1])
            except ValueError:
                print("错误: %s 需要%s" % (a, "整数" if a == "--budget" else "数字"))
                return 2
            i += 1
        elif a.startswith("--"):
            # 拼错的 flag 不再静默忽略
            print("错误: 未知参数 %s" % a)
            return 2
        else:
            src = a
        i += 1

    # N6 值域校验：budget 必须正；threshold 必须在 (0, 1]
    if budget <= 0:
        print("错误: --budget 必须为正数（当前 %d），零/负预算等于关闭 T2" % budget)
        return 2
    if not (0 < threshold <= 1):
        print("错误: --threshold 必须在 (0, 1] 区间（当前 %s）" % threshold)
        return 2

    if use_stdin:
        text = read_stdin_capped()
        label = "stdin（当前主上下文快照）"
    elif src and os.path.isfile(src):
        text = read_file_capped(src)
        label = "文件 %s（须为当前主上下文快照）" % src
    else:
        print("错误: 未提供可测的主上下文快照。用 --stdin 管道输入，或传快照文件路径。")
        print("提示: T2 测量对象必须是【当前主上下文】，不是任意文件；宿主无法导出时请退化用 T1/T3。")
        return 2

    total, detail = estimate_tokens(text)
    ratio = total / budget if budget else 0.0
    triggered = ratio >= threshold
    print("模式: check")
    print("测量对象: %s" % label)
    print("估算 token: %d / 预算 %d (%.1f%%)" % (total, budget, ratio * 100))
    print("触发阈值: %.0f%%" % (threshold * 100))
    print("注意: 估算基于快照文本，非宿主真实 tokenizer；T2 仅作方向性判定。")
    if triggered:
        print("判定: ⚠️ 快照逼近预算 —— 建议触发折叠 (T2)")
        return 1  # 退出码 1 = 需折叠；调用方若为 set -e 环境需显式处理
    print("判定: ✅ 快照预算充裕 —— 暂不触发")
    return 0


def cmd_log_stats(args):
    if not args or not os.path.isfile(args[0]):
        print("用法: fold-budget.py log-stats <fold-log.md>")
        return 2
    path = args[0]
    text = read_file_capped(path)
    lines = text.splitlines(keepends=True)
    rows = []
    errors = []
    skipped_example = 0  # M-NEW-2：被示例区吞掉的数据行数，用于区分报错文案
    EXPECTED_COLS = 8  # 与 templates/fold-log.md 表头一致（H3 修复）
    in_example = False  # N5：模板「可跑示例」区之后的表格行不参与统计
    for ln in lines:
        s = ln.strip()
        if s.startswith("#"):
            # M-NEW-2：精确匹配模板小标题，不用子串（原 "示例" in s 会吞掉「用法示例」下的真实表）
            title = s.lstrip("#").strip()
            if title == "可跑示例":
                in_example = True
            elif title == "记录表":  # 显式复位：真实记录表在示例区之后也能被统计
                in_example = False
            continue
        if not s.startswith("|"):
            continue
        if in_example:      # 示例区里的表格（含真实数字）不当作真记录
            if s.strip("|").split("|")[0].strip().isdigit():
                skipped_example += 1
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        # 跳过表头与分隔行
        if len(cells) < 5 or cells[0] in ("#", "---") or set(cells[0]) <= {"-", ":"}:
            continue
        if not cells[0].isdigit():  # 只统计首列是序号的数据行
            continue
        # 模板占位行（第 2 列含 <...>）跳过，不参与统计也不报错
        if "<" in cells[1]:
            continue
        # H3 fail-closed：非占位数据行必须齐 8 列，且"压缩后 token"必须有有效数字
        if len(cells) < EXPECTED_COLS:
            errors.append("第 %s 行只有 %d 列，应为 %d 列（缺列会导致压缩比失真）"
                          % (cells[0], len(cells), EXPECTED_COLS))
            continue
        # N2 修复：严格整数匹配，不再用 re.sub 吞掉小数点/负号/字母（那些会伪造出干净数字）
        raw_before, raw_after = cells[3].strip(), cells[4].strip()
        if not re.fullmatch(r"\d+", raw_before) or not re.fullmatch(r"\d+", raw_after):
            errors.append("第 %s 行 token 非纯整数（压缩前='%s'，压缩后='%s'），拒绝静默吞字符"
                          % (cells[0], raw_before, raw_after))
            continue
        before, after = int(raw_before), int(raw_after)
        if before <= 0 or after <= 0:
            errors.append("第 %s 行 token 无效（压缩前=%d，压缩后=%d），须均为正数"
                          % (cells[0], before, after))
            continue
        # N1 修复：对齐 SKILL.md 验证项"压缩比>1"——压缩后必须严格小于压缩前
        if after >= before:
            errors.append("第 %s 行压缩后(%d) >= 压缩前(%d)，压缩比≤1，不满足验证要求"
                          % (cells[0], after, before))
            continue
        rows.append((cells[0], cells[1], cells[2], before, after))
    if errors:
        print("错误: fold-log 字段不合规（fail-closed，不输出失真的压缩比）:")
        for e in errors:
            print("  - " + e)
        return 2
    # M1 fail-closed：无任何真实折叠记录时，压缩比不可计算，不得静默返回 0 继续流程
    if not rows:
        # M-NEW-2：区分「真空日志」与「记录被示例区吞掉」，避免误导用户重复补录
        if skipped_example:
            print("错误: 「## 可跑示例」区有 %d 行数据，但「## 记录表」下无有效记录。"
                  % skipped_example)
            print("提示: 真实 8 列记录须登记在「## 记录表」下；示例区表格不参与统计。")
        else:
            print("错误: fold-log 中无有效折叠记录（只有表头/占位行），压缩比不可计算。")
            print("提示: 先完成至少一次折叠并登记 8 列记录，再跑 log-stats；空日志不视为通过验证。")
        return 2
    print("模式: log-stats")
    print("文件: %s" % path)
    print("折叠次数: %d" % len(rows))
    total_before = sum(r[3] for r in rows)
    total_after = sum(r[4] for r in rows)
    print("累计压缩前 token: %d" % total_before)
    print("累计压缩后 token: %d" % total_after)
    print("平均压缩比: %.2fx" % (total_before / total_after))
    for r in rows:
        print("  - #%s %s [%s] %d -> %d" % (r[0], r[1], r[2], r[3], r[4]))
    return 0


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    cmd = sys.argv[1]
    rest = sys.argv[2:]
    handlers = {
        "estimate": cmd_estimate,
        "check": cmd_check,
        "log-stats": cmd_log_stats,
    }
    if cmd not in handlers:
        print("未知命令: %s" % cmd)
        print("可用: estimate / check / log-stats")
        return 2
    return handlers[cmd](rest)


if __name__ == "__main__":
    sys.exit(main())
