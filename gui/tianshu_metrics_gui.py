#!/usr/bin/env python3
"""电脑指标体检 - Tkinter 面板。

单文件 GUI：输入 owner / 仓库 / Tag，点击“拉取并汇总”，
从 GitHub Release 下载 metrics.json，展示汇总数据并绘制曲线。

依赖：Debian 自带 python3-tk；matplotlib 可选（缺失则只显示文本汇总）。
安全约束：不收集任何密码、不涉及 root 权限、不内置任何内核/采集逻辑。
"""

import json
import os
import tempfile
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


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


def build_url(owner, repo, tag):
    """拼接 Release 下载 URL；对参数做 URL 编码。"""
    owner_q, repo_q, tag_q = quote(owner, safe=""), quote(repo, safe=""), quote(tag, safe="")
    return f"https://github.com/{owner_q}/{repo_q}/releases/download/{tag_q}/metrics.json"


def fetch_metrics(url, timeout=20):
    """下载并解析 metrics.json。"""
    req = Request(url, headers={"User-Agent": "tianshu-metrics-gui/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    return json.loads(raw)


def summarize(payload):
    """把采样结果格式化为可读文本。"""
    lines = [
        f"主机：{payload.get('host', '-')}",
        f"平台：{payload.get('platform', '-')}",
        f"数据源：{payload.get('source', '-')}  |  CPU 核数：{payload.get('cpu_count', '-')}",
        f"生成时间：{payload.get('generated_at', '-')}",
        "",
        f"{'轮次':<6}{'内存%':>8}{'CPU%':>8}{'磁盘%':>8}{'运行时长':>14}",
        "-" * 46,
    ]
    for s in payload.get("samples", []):
        lines.append(
            f"{s.get('round', ''):<6}"
            f"{s.get('memory', {}).get('used_pct', '-'):>8}"
            f"{s.get('cpu', {}).get('usage_pct', '-'):>8}"
            f"{s.get('disk', {}).get('used_pct', '-'):>8}"
            f"{s.get('uptime', {}).get('human', '-'):>14}"
        )
    return "\n".join(lines)


class TianshuMetricsGUI:
    def __init__(self, root):
        self.root = root
        root.title("天枢 · 电脑指标体检")
        root.geometry("760x620")
        self._build_ui()

    def _build_ui(self):
        frame = ttk.Frame(self.root, padding=12)
        frame.pack(fill=tk.BOTH, expand=True)

        # 输入区
        input_box = ttk.LabelFrame(frame, text="Release 位置", padding=10)
        input_box.pack(fill=tk.X, pady=(0, 10))

        self.owner_var = tk.StringVar()
        self.repo_var = tk.StringVar(value="tianshu-doctor")
        self.tag_var = tk.StringVar(value="metrics-latest")

        rows = [
            ("Owner", self.owner_var),
            ("仓库", self.repo_var),
            ("Tag", self.tag_var),
        ]
        for i, (label, var) in enumerate(rows):
            ttk.Label(input_box, text=label).grid(row=i, column=0, sticky="w", padx=(0, 8), pady=4)
            ttk.Entry(input_box, textvariable=var, width=50).grid(row=i, column=1, sticky="ew", pady=4)
        input_box.columnconfigure(1, weight=1)

        self.fetch_btn = ttk.Button(
            input_box, text="拉取并汇总", command=self.on_fetch
        )
        self.fetch_btn.grid(row=0, column=2, rowspan=3, sticky="ns", padx=(12, 0))

        self.status_var = tk.StringVar(value="就绪。填写 owner 后点击“拉取并汇总”。")
        ttk.Label(frame, textvariable=self.status_var, foreground="#555").pack(anchor="w", pady=(0, 6))

        # 汇总文本区
        text_box = ttk.LabelFrame(frame, text="指标汇总", padding=8)
        text_box.pack(fill=tk.BOTH, expand=True)
        self.text = tk.Text(text_box, wrap="none", font=("DejaVu Sans Mono", 10))
        self.text.pack(fill=tk.BOTH, expand=True)

        # 图片显示区（matplotlib/PIL 可用时）
        self.image_label = ttk.Label(frame, text="")
        self.image_label.pack(pady=6)
        self._photo = None  # 保持引用，防止被 GC

    def set_status(self, msg):
        self.status_var.set(msg)

    def on_fetch(self):
        owner = self.owner_var.get().strip()
        repo = self.repo_var.get().strip()
        tag = self.tag_var.get().strip() or "metrics-latest"
        if not owner or not repo:
            messagebox.showwarning("输入不完整", "请填写 Owner 和仓库名。")
            return
        url = build_url(owner, repo, tag)
        self.fetch_btn.config(state=tk.DISABLED)
        self.set_status(f"正在拉取：{url}")
        threading.Thread(target=self._fetch_worker, args=(url,), daemon=True).start()

    def _fetch_worker(self, url):
        try:
            payload = fetch_metrics(url)
        except HTTPError as exc:
            self.root.after(0, lambda: self._fail(f"HTTP {exc.code}：未找到该 Release 资产。"))
            return
        except (URLError, ValueError, OSError) as exc:
            self.root.after(0, lambda: self._fail(f"拉取失败：{exc}"))
            return
        self.root.after(0, lambda: self._success(payload))

    def _fail(self, msg):
        self.fetch_btn.config(state=tk.NORMAL)
        self.set_status(msg)
        messagebox.showerror("拉取失败", msg)

    def _success(self, payload):
        self.fetch_btn.config(state=tk.NORMAL)
        self.set_status("拉取成功。")
        self.text.delete("1.0", tk.END)
        self.text.insert(tk.END, summarize(payload))
        self._draw(payload)

    def _draw(self, payload):
        """尝试用 matplotlib 画图并在面板中显示；缺失则优雅跳过。"""
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except ImportError:
            self.set_status("拉取成功（未安装 matplotlib，跳过绘图）。")
            return

        series = [
            ("内存占用率 (%)", "memory", "used_pct", "tab:blue"),
            ("CPU 占用率 (%)", "cpu", "usage_pct", "tab:red"),
            ("磁盘占用率 (%)", "disk", "used_pct", "tab:green"),
        ]
        fp = _setup_cjk_font()
        title_kw = {"fontproperties": fp} if fp else {}
        samples = payload.get("samples", [])
        xs = list(range(1, len(samples) + 1))
        fig, axes = plt.subplots(3, 1, figsize=(7.2, 6), sharex=True)
        fig.suptitle("电脑指标体检报告", fontsize=13, **title_kw)
        for ax, (title, key, subkey, color) in zip(axes, series):
            ys = [s.get(key, {}).get(subkey) for s in samples]
            ax.plot(xs, ys, marker="o", color=color, linewidth=2)
            ax.set_title(title, **title_kw)
            ax.set_ylim(0, 100)
            ax.grid(True, linestyle="--", alpha=0.4)
        axes[-1].set_xlabel("采样轮次", **title_kw)
        fig.tight_layout(rect=(0, 0, 1, 0.96))

        tmp_png = os.path.join(tempfile.gettempdir(), "tianshu_metrics_gui.png")
        fig.savefig(tmp_png, dpi=100)
        plt.close(fig)

        # 尝试在窗口内显示 PNG（需要 Pillow）；无 Pillow 则仅提示文件路径
        try:
            from PIL import Image, ImageTk
            img = Image.open(tmp_png)
            img.thumbnail((720, 520))
            self._photo = ImageTk.PhotoImage(img)
            self.image_label.config(image=self._photo, text="")
            self.set_status(f"拉取成功，图表已生成：{tmp_png}")
        except ImportError:
            self.image_label.config(image=None, text=f"图表已保存：{tmp_png}")
            self.set_status("拉取成功（未安装 Pillow，图片未内嵌显示）。")


def main():
    root = tk.Tk()
    TianshuMetricsGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
