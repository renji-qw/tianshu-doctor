# 天枢 · 电脑指标体检（tianshu-doctor）

一套轻量的“电脑指标体检”软件：采集本机内存、CPU、磁盘与开机时长，用 GitHub Actions 自动跑体检并把结果发布为 Artifact 与 Release；再用一个 Tkinter 小面板从 Release 拉取数据、汇总并画图。

本项目**只做软件**（采集器 + GUI + CI）：不制作 Debian ISO、不出盘、不碰内核。

## 组成

| 文件 | 作用 |
|---|---|
| `core/collect.py` | 采集本机指标，输出 `metrics.json` / `metrics.csv`。纯标准库读 `/proc`，装了 `psutil` 则优先使用。 |
| `core/report.py` | 读 `metrics.json`，用 matplotlib（Agg 后端）画内存/CPU/磁盘曲线为 `metrics.png`；matplotlib 缺失则跳过不报错。 |
| `gui/tianshu_metrics_gui.py` | Tkinter 单文件面板：填 owner / 仓库 / Tag，从 Release 下载 `metrics.json` 并汇总画图。不收密码、不碰 root、不内置内核逻辑。 |
| `.github/workflows/metrics.yml` | GitHub Actions：定时/手动体检，上传 Artifact，并在 push 时发布 Release。 |

采集指标：内存占用（MB 与 %）、CPU 占用率与逻辑核数、根分区磁盘占用率（%）、开机至今时长（uptime）。

## 三步上手

### 1. 本机采集

```bash
python3 core/collect.py --rounds 3 --interval 1 --out metrics.json --csv metrics.csv
python3 core/report.py --in metrics.json --png metrics.png
```

产出：`metrics.json`、`metrics.csv`、`metrics.png`。

### 2. 自动体检（GitHub Actions）

把代码 push 到 `main`，工作流会采集并上传 Artifact（`tianshu-metrics-<运行号>`）；push 到 `main` 时还会打 `metrics-latest` 标签，把三个文件挂到 Release。也可在 Actions 页面手动触发 `workflow_dispatch`。

### 3. 图形面板查看

Debian/Ubuntu 先装 Tk：

```bash
sudo apt-get install -y python3-tk
python3 gui/tianshu_metrics_gui.py
```

在面板里填写：

- **Owner**：仓库拥有者（你的 GitHub 用户名，即连接器默认账号）
- **仓库**：`tianshu-doctor`
- **Tag**：`metrics-latest`（默认）

点击“拉取并汇总”，程序从 `https://github.com/{owner}/{repo}/releases/download/{tag}/metrics.json` 下载数据，展示汇总并绘制曲线。面板不收集任何密码，也不需要 root 权限。

## 可选依赖

- `psutil`：采集更快更准；不装也能用（回退读 `/proc`）。
- `matplotlib`、`Pillow`：用于绘图；不装则跳过绘图、只输出文本/JSON 数据。

## 许可

AGPL-3.0-or-later。详见 [LICENSE](LICENSE)。
