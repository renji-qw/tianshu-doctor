#!/usr/bin/env python3
"""电脑指标体检 - 报告绘图。

读取 metrics.json，用 matplotlib（Agg 后端）绘制内存/CPU/磁盘曲线并保存为 metrics.png。
若 matplotlib 缺失则优雅跳过，不报错（仅打印提示并返回 0）。

用法示例：
    python3 core/report.py --in metrics.json --png metrics.png
"""

import argparse
import json
import os
import sys


FONT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets", "fonts", "NotoSansSC-Subset.otf",
)


def _setup_cjk_font():
    """加载仓库内嵌的简体中文子集字体，返回 FontProperties 或 None。"""
    if not os.path.exists(FONT_PATH):
        return None
    try:
        from matplotlib import font_manager as fm
        fm.fontManager.addfont(FONT_PATH)
        return fm.FontProperties(fname=FONT_PATH)
    except Exception:
        return None


def load_metrics(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _series(payload, key, subkey):
    """从 payload['samples'] 中抽取某指标序列。"""
    values = []
    for s in payload.get("samples", []):
        value = s.get(key, {}).get(subkey)
        if isinstance(value, (int, float)):
            values.append(value)
    return values


def plot(payload, png_path):
    """绘制三张子图并保存；matplotlib 缺失返回 False。"""
    try:
        import matplotlib
        matplotlib.use("Agg")  # 必须在 import pyplot 之前设置
        import matplotlib.pyplot as plt
    except ImportError:
        print("提示：未安装 matplotlib，跳过绘图（不影响指标数据）。", file=sys.stderr)
        return False

    fp = _setup_cjk_font()
    title_kw = {"fontproperties": fp} if fp else {}

    mem_pct = _series(payload, "memory", "used_pct")
    cpu_pct = _series(payload, "cpu", "usage_pct")
    disk_pct = _series(payload, "disk", "used_pct")
    rounds = list(range(1, max(len(mem_pct), len(cpu_pct), len(disk_pct)) + 1))

    def pad(values):
        return values + [None] * (len(rounds) - len(values))

    fig, axes = plt.subplots(3, 1, figsize=(9, 10), sharex=True)
    fig.suptitle("电脑指标体检报告", fontsize=15, **title_kw)

    configs = [
        (axes[0], pad(mem_pct), "内存占用率 (%)", "tab:blue"),
        (axes[1], pad(cpu_pct), "CPU 占用率 (%)", "tab:red"),
        (axes[2], pad(disk_pct), "磁盘占用率 (%)", "tab:green"),
    ]
    for ax, values, title, color in configs:
        ax.plot(rounds, values, marker="o", color=color, linewidth=2)
        ax.set_title(title, **title_kw)
        ax.set_ylabel("%")
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.set_ylim(0, 100)
    axes[-1].set_xlabel("采样轮次", **title_kw)
    axes[-1].set_xticks(rounds)

    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(png_path, dpi=120)
    plt.close(fig)
    print(f"已写入 {png_path}")
    return True


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="电脑指标体检 - 读 metrics.json 画图")
    parser.add_argument("--in", dest="input_path", default="metrics.json", help="输入 JSON（默认 metrics.json）")
    parser.add_argument("--png", default="metrics.png", help="输出 PNG（默认 metrics.png）")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        payload = load_metrics(args.input_path)
    except (OSError, ValueError) as exc:
        print(f"错误：无法读取 {args.input_path}: {exc}", file=sys.stderr)
        return 2
    plot(payload, args.png)
    return 0


if __name__ == "__main__":
    sys.exit(main())
