"""Rebuild the comparison and reject runs with mismatched baseline or constraints."""
from __future__ import annotations

import json
import statistics
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"


def load(path):
    rows = json.loads(path.read_text(encoding="utf-8"))
    for name, row in rows.items():
        if row.get("error") or row.get("api_error") or not row.get("timing_met"):
            raise ValueError(f"{path} {name} incomplete")
        old, new = row["baseline"]["mapped"], row["final"]["mapped"]
        if row["improved"]:
            trial = next(t for t in row["trials"] if t["id"] == row["winner"])
            if not (trial.get("formal") and trial.get("simulation") and trial.get("metrics") == row["final"]
                    and trial["verdict"] == "采纳" and old["area"] > new["area"]
                    and old["delay_ps"] >= new["delay_ps"]):
                raise ValueError(f"{path} {name} unverified improvement")
        elif new != old:
            raise ValueError(f"{path} {name} inconsistent fallback")
    return rows


def check_pair(a, b):
    if set(a) != set(b):
        raise ValueError("different benchmark inputs")
    for name, old in a.items():
        for key in ("sha256", "library_sha256", "yosys", "driver", "load_ff", "measure",
                    "timing_limit", "max_depth", "baseline"):
            if old[key] != b[name][key]:
                raise ValueError(f"{name} inconsistent {key}")


def value(row, key):
    a, b = row["baseline"]["mapped"][key], row["final"]["mapped"][key]
    return 1 - b/a if a else 0.0


def stats(rows):
    gains = [statistics.mean(value(row, key) for row in rows.values()) for key in ("area", "delay_ps")]
    wins = sum(value(row, "area") > 0 and value(row, "delay_ps") > 0 for row in rows.values())
    return wins, *gains


def main():
    sources = [
        ("公开 V1", ROOT / "benchmarks/reference/public-v1.json"),
        ("公开 V2 均衡", OUT / "public/summary.json"),
        ("公开 V2 面积优先", OUT / "public-area/summary.json"),
        ("自制回归 V1", OUT / "blind-v1/summary.json"),
        ("自制回归 V2", OUT / "blind-v2/summary.json"),
        ("压力集首次离线", OUT / "holdout/summary.json"),
        ("压力集首次混合", OUT / "holdout-hybrid/summary.json"),
        ("压力集追加搜索", OUT / "rescue/summary.json"),
        ("独立留出 V2", OUT / "final-check/summary.json"),
    ]
    runs = [load(path) for _, path in sources]
    for left, right in [(0,1), (0,2), (3,4), (5,6), (5,7)]:
        check_pair(runs[left], runs[right])
    lines = ["# RTL 优化实测对比", "",
             "各设计分别与原始 RTL 比较，再等权平均。未获益项计零。双降要求面积和延时都严格下降。"
             "所有批次均使用相同的 Yosys、工艺库、驱动和负载。同组输入与基线测量已逐项核对。", "",
             "| 测试 | 双降 | 平均面积降幅 | 平均 ABC 延时降幅 | 运行时模型 token |",
             "|---|---:|---:|---:|---:|"]
    for (name, path), rows in zip(sources, runs):
        wins, area, delay = stats(rows)
        tokens = sum(r["tokens"] for r in rows.values())
        link = (path.with_suffix(".md").relative_to(OUT).as_posix() if path.is_relative_to(OUT)
                else "../" + path.relative_to(ROOT).as_posix())
        lines.append(f"| [{name}]({link}) | {wins}/{len(rows)} | {area:.2%} | {delay:.2%} | {tokens:,} |")
    lines += ["", "## 公开用例的取舍", "",
              "| 用例 | 原始面积 / ps | V1 | V2 均衡 | V2 面积优先 |",
              "|---|---:|---:|---:|---:|"]
    def pair(m):
        return f"{m['area']:.3f} / {m['delay_ps']:.2f}"
    for k, base in runs[0].items():
        vals = [base["baseline"]["mapped"]] + [r[k]["final"]["mapped"] for r in runs[:3]]
        lines.append(f"| [{k}](public/{k}/report.md) | " + " | ".join(map(pair, vals)) + " |")
    lines += ["", "## 解释范围", "",
              "- 公开组启用参考候选。V1 按面积选优，V2 同时展示两种目标。均衡模式最小化 0.5 × 面积比 + 0.3 × 延时比，属于排序启发式，不能换算成正式得分。",
              "- 自制回归组和压力组均用于改进搜索。压力组前两次运行都没有双降项，之后增加了通用后备搜索。改进后的结果属于回归数据。",
              "- 独立留出组在通用搜索冻结后编写，未用于调整算法。三个自制组均关闭公开候选。样本量有限，课程隐藏用例尚未公开。",
              "- 含触发器面积由 Liberty 映射统计。延时为 ABC 组合路径估计，不含布局布线。默认参数下组合设计用 SAT 或 CEC，时序设计用复位后 8 步有界检查和差分仿真。",
              "- token 仅统计表内运行。预先编写候选、试验与调试另计。批次耗时见各汇总，部分测评在同一主机并发运行，不宜直接计算加速比。", ""]
    target = OUT / "compare.md"
    target.write_text("\n".join(lines), encoding="utf-8")
    print(target)


if __name__ == "__main__":
    main()
