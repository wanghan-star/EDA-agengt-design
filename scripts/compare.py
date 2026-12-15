"""Export verified measurements from one batch without embedding RTL or prompts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean


def measurement(name: str, row: dict, folder: Path) -> dict:
    if row.get("error") or row.get("api_error") or not row.get("timing_met"):
        raise ValueError(f"{name}: incomplete run")
    if row["measure"] != "mapped":
        raise ValueError(f"{name}: expected mapped area and delay")
    old, new = row["baseline"]["mapped"], row["final"]["mapped"]
    reference = folder / row["trace"] / "baseline/gold.v"
    source = "baseline"
    if row["improved"]:
        trial = next(t for t in row["trials"] if t["id"] == row["winner"])
        if not (trial.get("formal") and trial.get("simulation") and trial.get("metrics") == row["final"]
                and trial["verdict"] == "采纳" and old["area"] > new["area"]
                and new["delay_ps"] <= row["timing_limit"]["delay_ps"]):
            raise ValueError(f"{name}: unverified improvement")
        reference = folder / row["trace"] / trial["id"] / "gate.v"
        source = trial["source"]
    elif new != old:
        raise ValueError(f"{name}: inconsistent fallback")
    if (folder / "optimized.v").read_bytes() != reference.read_bytes():
        raise ValueError(f"{name}: unexpected output")
    trials = [{key: t[key] for key in ("id", "source", "verdict", "skills", "prompt_sha256",
                                       "usage", "rtl_digest", "simulation", "formal") if key in t}
              for t in row["trials"]]
    data = {k: row[k] for k in ("top", "sha256", "library_sha256", "yosys", "driver", "load_ff",
                                 "timing_limit", "mode", "search", "objective", "steps", "induct",
                                 "winner", "model_responses", "tokens", "seconds")}
    data.update(original=old, final=new, source=source, trials=trials, surveyed=len(row["survey"]))
    return data


def saving(row, key):
    original = row["original"][key]
    return 1 - row["final"][key] / original if original else 0.0


def main():
    parser = argparse.ArgumentParser(description="核验单例或批量结果，导出不含 RTL 的测量记录")
    parser.add_argument("run", type=Path, help="含 summary.json 或 report.json 的运行目录")
    parser.add_argument("output", type=Path, help="输出文件前缀")
    args = parser.parse_args()
    batch = args.run / "summary.json"
    if batch.is_file():
        rows = json.loads(batch.read_text(encoding="utf-8"))
        records = {name: measurement(name, row, args.run / name) for name, row in rows.items()}
    else:
        row = json.loads((args.run / "report.json").read_text(encoding="utf-8"))
        records = {args.run.name: measurement(args.run.name, row, args.run)}
    lines = ["# RTL 实测记录", "",
             "以各自的输入为基线，面积含触发器，延迟采用 ABC 组合路径估计。保留原版的用例按零收益计。", "",
             "| 用例 | 原面积 | 新面积 | 面积降幅 | 原延迟 ps | 新延迟 ps | 延迟降幅 | 选中来源 | 模型回复 | token | 秒 |",
             "|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|"]
    for name, row in records.items():
        a, b = row["original"], row["final"]
        lines.append(f"| {name} | {a['area']:.3f} | {b['area']:.3f} | {saving(row, 'area'):.2%} | "
                     f"{a['delay_ps']:.2f} | {b['delay_ps']:.2f} | {saving(row, 'delay_ps'):.2%} | "
                     f"{row['source']} | {row['model_responses']} | "
                     f"{row['tokens']} | {row['seconds']} |")
    wins = sum(saving(r, "area") > 0 and saving(r, "delay_ps") > 0 for r in records.values())
    area = mean(saving(r, "area") for r in records.values())
    delay = mean(saving(r, "delay_ps") for r in records.values())
    lines += ["", f"面积与延迟同时下降 {wins}/{len(records)}。等权平均面积下降 {area:.2%}，"
              f"延迟下降 {delay:.2%}。", ""]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.with_suffix(".md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    args.output.with_suffix(".json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n",
                                               encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
