#!/usr/bin/env python3
"""电脑指标体检 - 采集器。

采集本机指标：内存占用(MB/%)、CPU 占用率与核数、磁盘占用(%)、开机至今时长(uptime)。
纯 Python 标准库实现（读 /proc）；若已安装 psutil 则优先使用 psutil。

用法示例：
    python3 core/collect.py --rounds 3 --interval 1 --out metrics.json --csv metrics.csv
"""

import argparse
import csv
import json
import os
import platform
import shutil
import socket
import sys
import time
from datetime import datetime, timezone

try:
    import psutil
except ImportError:
    psutil = None


CPU_SAMPLE_INTERVAL = 0.3  # 计算 CPU 占用率时的采样窗口（秒）


def _cpu_count():
    """返回逻辑 CPU 核数。"""
    count = os.cpu_count()
    if count:
        return count
    if psutil is not None:
        return psutil.cpu_count(logical=True) or 1
    return 1


def _read_proc_stat_cpu():
    """从 /proc/stat 读取 CPU 累计时间，返回各字段的整数列表。"""
    with open("/proc/stat", "r", encoding="utf-8") as fh:
        first = fh.readline().strip()
    parts = first.split()[1:]  # 去掉开头的 "cpu"
    return [int(x) for x in parts[:8]]  # user nice system idle iowait irq softirq steal


def _cpu_usage_stdlib():
    """用标准库通过 /proc/stat 两次采样计算 CPU 占用率(%)。"""
    try:
        first = _read_proc_stat_cpu()
        time.sleep(CPU_SAMPLE_INTERVAL)
        second = _read_proc_stat_cpu()
        # 补齐长度不一致的情况
        n = min(len(first), len(second))
        first, second = first[:n], second[:n]
        total_delta = sum(second) - sum(first)
        idle_delta = second[3] - first[3]  # idle
        if psutil is not None:
            idle_delta += second[4] - first[4]  # iowait
        if total_delta <= 0:
            return 0.0
        return round((1.0 - idle_delta / total_delta) * 100.0, 2)
    except (OSError, ValueError, IndexError):
        return 0.0


def _cpu_usage():
    """优先使用 psutil，否则回退到 /proc/stat。"""
    if psutil is not None:
        try:
            return round(psutil.cpu_percent(interval=CPU_SAMPLE_INTERVAL), 2)
        except Exception:
            pass
    return _cpu_usage_stdlib()


def _mem_info():
    """返回 (总内存MB, 已用内存MB, 已用百分比)。"""
    if psutil is not None:
        try:
            vm = psutil.virtual_memory()
            total_mb = round(vm.total / (1024 ** 2), 2)
            used_mb = round(vm.used / (1024 ** 2), 2)
            return total_mb, used_mb, round(vm.percent, 2)
        except Exception:
            pass
    # 标准库回退：读 /proc/meminfo
    info = {}
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                key, _, rest = line.partition(":")
                value = rest.strip().split()
                if value:
                    info[key] = int(value[0])  # kB
    except OSError:
        return 0.0, 0.0, 0.0
    total_kb = info.get("MemTotal", 0)
    available_kb = info.get("MemAvailable", info.get("MemFree", 0))
    used_kb = max(total_kb - available_kb, 0)
    total_mb = round(total_kb / 1024, 2)
    used_mb = round(used_kb / 1024, 2)
    pct = round(used_kb / total_kb * 100.0, 2) if total_kb else 0.0
    return total_mb, used_mb, pct


def _disk_usage():
    """返回根分区 (总GB, 已用GB, 已用百分比)。"""
    try:
        if psutil is not None:
            du = psutil.disk_usage("/")
            total, used, pct = du.total, du.used, du.percent
        else:
            du = shutil.disk_usage("/")
            total, used, free = du.total, du.used, du.free
            pct = used / total * 100.0 if total else 0.0
        return (
            round(total / (1024 ** 3), 2),
            round(used / (1024 ** 3), 2),
            round(pct, 2),
        )
    except OSError:
        return 0.0, 0.0, 0.0


def _uptime_seconds():
    """返回开机至今的秒数。"""
    try:
        with open("/proc/uptime", "r", encoding="utf-8") as fh:
            return float(fh.readline().split()[0])
    except (OSError, ValueError, IndexError):
        if psutil is not None:
            try:
                return float(time.time() - psutil.boot_time())
            except Exception:
                pass
        return 0.0


def _human_duration(seconds):
    """把秒数格式化为 'Xh Ym Zs'。"""
    seconds = int(seconds)
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days:
        return f"{days}d {hours}h {minutes}m"
    return f"{hours}h {minutes}m {secs}s"


def collect_one(round_index):
    """采集单轮指标，返回字典。"""
    total_mb, used_mb, mem_pct = _mem_info()
    cpu_pct = _cpu_usage()
    disk_total_gb, disk_used_gb, disk_pct = _disk_usage()
    uptime = _uptime_seconds()
    return {
        "round": round_index,
        "timestamp": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "memory": {
            "total_mb": total_mb,
            "used_mb": used_mb,
            "used_pct": mem_pct,
        },
        "cpu": {
            "usage_pct": cpu_pct,
            "cores": _cpu_count(),
        },
        "disk": {
            "total_gb": disk_total_gb,
            "used_gb": disk_used_gb,
            "used_pct": disk_pct,
        },
        "uptime": {
            "seconds": round(uptime, 2),
            "human": _human_duration(uptime),
        },
    }


def collect(rounds, interval):
    """采集 rounds 轮，返回完整的 payload 字典。"""
    samples = []
    for i in range(1, rounds + 1):
        if i > 1 and interval > 0:
            time.sleep(interval)
        samples.append(collect_one(i))
    return {
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "host": socket.gethostname(),
        "platform": platform.platform(),
        "source": "psutil" if psutil is not None else "stdlib-/proc",
        "cpu_count": _cpu_count(),
        "rounds": rounds,
        "samples": samples,
    }


def write_json(payload, path):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def write_csv(payload, path):
    """把采样结果写成扁平 CSV，便于表格工具打开。"""
    fieldnames = [
        "round", "timestamp",
        "mem_total_mb", "mem_used_mb", "mem_used_pct",
        "cpu_usage_pct", "cpu_cores",
        "disk_total_gb", "disk_used_gb", "disk_used_pct",
        "uptime_seconds", "uptime_human",
    ]
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for s in payload["samples"]:
            writer.writerow({
                "round": s["round"],
                "timestamp": s["timestamp"],
                "mem_total_mb": s["memory"]["total_mb"],
                "mem_used_mb": s["memory"]["used_mb"],
                "mem_used_pct": s["memory"]["used_pct"],
                "cpu_usage_pct": s["cpu"]["usage_pct"],
                "cpu_cores": s["cpu"]["cores"],
                "disk_total_gb": s["disk"]["total_gb"],
                "disk_used_gb": s["disk"]["used_gb"],
                "disk_used_pct": s["disk"]["used_pct"],
                "uptime_seconds": s["uptime"]["seconds"],
                "uptime_human": s["uptime"]["human"],
            })


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="电脑指标体检 - 采集本机指标")
    parser.add_argument("--rounds", type=int, default=1, help="采集轮数（默认 1）")
    parser.add_argument("--interval", type=float, default=1.0, help="每轮间隔秒数（默认 1）")
    parser.add_argument("--out", default="metrics.json", help="JSON 输出路径（默认 metrics.json）")
    parser.add_argument("--csv", default=None, help="CSV 输出路径（默认不输出；传入则写出）")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.rounds < 1:
        print("错误：--rounds 必须 >= 1", file=sys.stderr)
        return 2
    payload = collect(args.rounds, args.interval)
    write_json(payload, args.out)
    print(f"已写入 {args.out}（{args.rounds} 轮采样，source={payload['source']}）")
    if args.csv:
        write_csv(payload, args.csv)
        print(f"已写入 {args.csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
