#!/usr/bin/env python3
"""selftest.py — 固化 fold-budget.py 的回归用例（unclekk-context-folding）。

用途：把历轮审计发现（N1-N7 / M-NEW-1/2 / M1 / L1）的修复固化为可执行断言，
     避免只能手测。只读被测脚本、临时文件写系统 temp（不写技能包）、subprocess 调用、无网络。

运行：python scripts/selftest.py        通过打印 PASS N/N、退出 0；失败打印 FAIL 明细、退出 1。
"""
import os
import sys
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BUDGET = os.path.join(HERE, "fold-budget.py")
PY = sys.executable

PASS = 0
FAIL = 0


def run(args, stdin_bytes=None):
    # 安全边界：列表参数 + shell=False（无 shell 注入面）；目标固定为本技能内 fold-budget.py；
    # 无网络、无外部命令；仅用于测真实 CLI 退出码语义（exit 0/1/2），不是执行任意指令。
    p = subprocess.run([PY, BUDGET] + args, input=stdin_bytes,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=False)
    return p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace")


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("[PASS] %s" % name)
    else:
        FAIL += 1
        print("[FAIL] %s — %s" % (name, detail))


def foldlog(rows, header_title="## 记录表"):
    cols = "| # | 子任务 id | 触发原因 | 压缩前 token | 压缩后 token | 摘要指针 | 回写位置 | 存档路径 |\n"
    sep = "|---|---|---|---|---|---|---|---|\n"
    s = "%s\n%s%s" % (header_title, cols, sep)
    for r in rows:
        s += "| " + " | ".join(str(x) for x in r) + " |\n"
    return s


def write_tmp(tmpdir, name, text):
    path = os.path.join(tmpdir, name)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


def main():
    with tempfile.TemporaryDirectory() as d:
        # N1 压缩比<=1 拒绝
        p = write_tmp(d, "n1.md", foldlog([[1, "x", "T1", 100, 200, "A", "B", "C"]]))
        rc, out = run(["log-stats", p])
        check("N1 压缩后>=压缩前 exit2", rc == 2 and "压缩比≤1" in out, "rc=%d %s" % (rc, out[:120]))

        # N2 token 非整数拒绝（吞字符）
        for bad in ("100.5", "-5", "1e3"):
            p = write_tmp(d, "n2.md", foldlog([[1, "x", "T1", bad, 50, "A", "B", "C"]]))
            rc, out = run(["log-stats", p])
            check("N2 token=%s exit2" % bad, rc == 2 and "非纯整数" in out, "rc=%d" % rc)

        # N1 合法场景放行
        p = write_tmp(d, "ok.md", foldlog([[1, "x", "T1", 8200, 1150, "A", "B", "C"]]))
        rc, out = run(["log-stats", p])
        check("N1 合法记录 exit0", rc == 0 and "7.13x" in out, "rc=%d %s" % (rc, out[:120]))

        # N5/M-NEW-2 「可跑示例」区不统计；「用法示例」不再误吞
        p = write_tmp(d, "ex.md", foldlog([[1, "a", "T1", 8200, 1150, "A", "B", "C"]], "## 可跑示例"))
        rc, out = run(["log-stats", p])
        check("N5 示例区数据 exit2+区分文案", rc == 2 and "但「## 记录表」下无有效记录" in out, "rc=%d %s" % (rc, out[:120]))
        p = write_tmp(d, "usage.md", foldlog([[1, "a", "T1", 8200, 1150, "A", "B", "C"]], "## 用法示例"))
        rc, out = run(["log-stats", p])
        check("M-NEW-2 用法示例标题不吞记录", rc == 0 and "折叠次数: 1" in out, "rc=%d %s" % (rc, out[:120]))

        # M-NEW-2 「记录表」复位
        s = foldlog([[9, "demo", "T1", 5000, 900, "A", "B", "C"]], "## 可跑示例")
        s += "\n" + foldlog([[1, "a", "T1", 8200, 1150, "A", "B", "C"]], "## 记录表")
        p = write_tmp(d, "reset.md", s)
        rc, out = run(["log-stats", p])
        check("M-NEW-2 记录表复位后统计", rc == 0 and "#1 a" in out and "demo" not in out, "rc=%d" % rc)

        # M1 空 log fail-closed
        p = write_tmp(d, "empty.md", foldlog([]))
        rc, out = run(["log-stats", p])
        check("M1 空 log exit2", rc == 2 and "无有效折叠记录" in out, "rc=%d" % rc)

        # N3 路径判定：像路径但不存在 exit2；自然语言按字面
        rc, out = run(["estimate", "nope.md"])
        check("N3 不存在路径 exit2", rc == 2 and "不存在" in out, "rc=%d" % rc)
        rc, out = run(["estimate", "参考 docs/readme.md 的说明"])
        check("N3 含空白自然语言按字面", rc == 0 and "估算 token" in out, "rc=%d" % rc)

        # N6 值域 + 悬挂值 + 未知 flag
        rc, out = run(["check", "--stdin", "--budget"])
        check("N6 悬挂参数 exit2", rc == 2 and "缺少参数值" in out, "rc=%d" % rc)
        rc, out = run(["check", "--stdin", "--budget", "0"], b"abc")
        check("N6 budget 非正 exit2", rc == 2 and "必须为正数" in out, "rc=%d" % rc)
        rc, out = run(["check", "--stdin", "--threshold", "1.5"], b"abc")
        check("N6 threshold 越界 exit2", rc == 2, "rc=%d" % rc)
        rc, out = run(["check", "--stdin", "--bogus", "3"], b"abc")
        check("N6 未知 flag exit2", rc == 2 and "未知参数" in out, "rc=%d" % rc)

        # H2 check stdin 触发/充裕退出码
        rc, out = run(["check", "--stdin", "--budget", "5", "--threshold", "0.1"], "中文测试快照".encode("utf-8"))
        check("H2 check 触发 exit1", rc == 1 and "建议触发折叠" in out, "rc=%d" % rc)
        rc, out = run(["check", "--stdin", "--budget", "128000"], b"short")
        check("H2 check 充裕 exit0", rc == 0, "rc=%d" % rc)

        # M-NEW-1 stdin 截断提示（700KB）与边界不误报（512KB）
        rc, out = run(["check", "--stdin", "--budget", "128000"], b"A" * 700000)
        check("M-NEW-1 700KB stdin 提示截断", "stdin 超过 512KB" in out, out[:120])
        rc, out = run(["check", "--stdin", "--budget", "128000"], b"A" * (512 * 1024))
        check("M-NEW-1 512KB 边界不误报", "stdin 超过 512KB" not in out, out[:120])

        # N7 文件路径侧截断提示
        p = write_tmp(d, "big.md", "A" * 700000)
        rc, out = run(["check", p, "--budget", "128000"])
        check("N7 文件超 512KB 提示", "已按字节截断" in out, out[:120])

        # 未知命令
        rc, out = run(["bogus"])
        check("未知命令 exit2", rc == 2, "rc=%d" % rc)

    print("-" * 40)
    print("PASS %d / %d" % (PASS, PASS + FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
