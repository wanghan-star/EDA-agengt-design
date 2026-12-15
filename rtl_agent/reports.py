"""Portable evidence per trial and compact Markdown/JSON reports."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path


def saving(old: float, new: float) -> str:
    return f"{(1-new/old):.2%}" if old else "—"


def ppa(row: dict) -> str:
    delay = f" / {row['delay_ps']:.2f}" if "delay_ps" in row else ""
    return f"{row['area']:.3f} / {row['depth']}{delay}"


def write_case(opt, state: dict, work: Path) -> dict:
    out = opt.out
    out.mkdir(parents=True, exist_ok=True)
    evidence = out / "runs" / str(time.time_ns())
    history = state["history"]
    for folder in sorted(work.iterdir()):
        if folder.is_dir():
            shutil.copytree(folder, evidence / folder.name,
                            ignore=shutil.ignore_patterns("cells.lib", "*.aig", "hierarchy.json", "design.json"))
    trace = evidence.relative_to(out).as_posix()
    old, new = state["baseline"], state["best"]
    key = "delay_ps" if opt.metric == "mapped" else "depth"
    timing_ok = (new[opt.metric][key] <= state["limit"]
                 and (opt.max_depth is None or new[opt.metric]["depth"] <= opt.max_depth))
    usage = [t["usage"] for t in history if "usage" in t]
    survey = state["survey"]
    info = state["info"]
    features = {k: info[k] for k in ("clock", "edge", "resets", "features", "critical_path")}
    features["initial"] = {**info["resets"], **state["initial"]}
    tokens = [u[k] for u in usage for k in ("input_tokens", "output_tokens")]
    version = subprocess.check_output([os.getenv("YOSYS_BIN", "yosys"), "-V"], text=True).strip()
    result = dict(top=state["info"]["top"], source=opt.source.name,
                  sha256=hashlib.sha256((work / "baseline/gold.v").read_bytes()).hexdigest(),
                  yosys=version, library_sha256=hashlib.sha256((work / "library.lib").read_bytes()).hexdigest(),
                  mode=opt.mode, measure=opt.metric, load_ff=opt.load, driver=opt.driver,
                  objective=opt.objective, search=opt.search,
                  design=features, preset_tb=opt.tb.name if opt.tb else None,
                  survey=survey, steps=opt.steps, induct=opt.induct,
                  timing_limit={key: state["limit"]}, max_depth=opt.max_depth, timing_met=timing_ok,
                  winner=state["winner"], improved=state["winner"] != "baseline", trace=trace,
                  baseline=old, final=new, trials=history, stop=state["stop"], api_error=state["api_error"],
                  tokens=sum(tokens) if None not in tokens and not state["api_error"] else None,
                  model_responses=len(usage), seconds=round(time.monotonic()-state["start"], 3))
    conclusion = "采纳优化" if result["improved"] else "保留原 RTL"
    if not timing_ok:
        conclusion += "，未达到指定时序上限"
    lines = [f"# {result['top']} 优化记录", "",
             f"**{conclusion}**　{result['winner']}　|　{opt.metric}　|　{key} ≤ {state['limit']}", "",
             f"模式 {opt.mode}，搜索 {opt.search}，目标 {opt.objective}。"
             f"预筛 {len(survey)} 个结构，{sum(bool(r.get('shortlisted')) for r in survey)} 个入围。", "",
             "| 测量项目 | 原始 | 最终 | 降幅 |", "|---|---:|---:|---:|"]
    for kind, label, stat in [("mapped", "标准单元面积（含触发器）", "area"),
                              ("mapped", "ABC 估算延时（ps）", "delay_ps"),
                              ("mapped", "寄存器间最长逻辑深度", "depth"),
                              ("course", "Demo 展开后面积", "area"),
                              ("course", "Demo 展开后深度", "depth"),
                              ("demo_raw", "原脚本直接提取的面积", "area"),
                              ("demo_raw", "原脚本直接提取的深度", "depth")]:
        a, b = old[kind][stat], new[kind][stat]
        delta = "仅供排查" if kind == "demo_raw" else saving(a,b)
        lines.append(f"| {label} | {a} | {b} | {delta} |")
    lines += ["", f"ABC 采用 {opt.driver} 驱动、{opt.load:g} fF 负载。延时只覆盖映射后的组合路径，未计入布线。"
              "原脚本可能仅提取最后一个子模块，且不计部分触发器。", "", "## 候选过程", "",
              "| 编号 | 来源 | 面积 / 深度 / ps | 结论 | 备注 |", "|---|---|---:|---|---|"]
    for trial in history:
        reason = " ".join(trial["reason"].split()).replace("|", "／")[:220]
        score = ppa(trial["metrics"]["mapped"]) if "metrics" in trial else "—"
        lines.append(f"| [{trial['id']}]({trace}/{trial['id']}/) | {trial['source']} | {score} | "
                     f"{trial['verdict']} | {reason} |")
    if survey:
        lines += ["", "## 结构预筛", "",
                  "预筛仅用于排序，未经验证的测量值不计入优化结果。按目标顺序送验，首个通过且复测一致的入围方案可结束本轮。", "",
                  "| 变换 | 面积 / 深度 / ps（如有） | 时序达标 | 入围 |", "|---|---:|---|---|"]
        for row in survey:
            score = ppa(row["metrics"]) if "metrics" in row else "测量失败"
            lines.append(f"| {row['source']} | {score} | {'是' if row.get('timing_met') else '—'} | "
                         f"{'是' if row.get('shortlisted') else '—'} |")
    lines.extend(["", "## 等价检查", "", "基线主要算子为 " + ", ".join(info["features"]) + "。", ""])
    if info["clock"]:
        lines.extend([f"时钟为 {info['edge']} {info['clock']}。首步输入约束为 `{json.dumps(features['initial'])}`。"
                      "形式检查使用二值输入，仿真比较观测到的 X/Z，未覆盖主动注入未知值的所有情况。", ""])
    for t in history:
        lines.append(f"- {t['id']}　{t.get('simulation','仿真未通过或未执行')}。"
                     f"{t.get('formal','形式检查未通过或未执行')}。")
        if t.get("strategy"):
            lines.append(f"  - 本轮策略为{t['strategy']}")
            lines.append("  - 读取的 Skill 为 " + "、".join(t["skills"]))
    lines.extend(["", "BMC 只覆盖所列步数。所有参数按默认值展开，未证明其他参数取值。", "",
                  f"停止条件为{state['stop']}。用时 {result['seconds']} s，"
                  f"模型 token {result['tokens'] if result['tokens'] is not None else '未知'}，"
                  f"收到模型回复 {result['model_responses']} 次。", "", version, ""])
    (out / "optimized.v").write_text(state["best_rtl"], encoding="utf-8")
    shutil.copyfile(work / "flow.mmd", out / "flow.mmd")
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    (out / "report.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def write_summary(out: Path, results: dict, elapsed: float):
    out.mkdir(parents=True, exist_ok=True)
    lines = ["# 批量优化结果", "", "面积包含触发器。延时为 ABC 估计值，单位 ps。降幅为正表示改善。", "",
             "| 用例 | 原面积 | 新面积 | 面积降幅 | 原延时 | 新延时 | 延时降幅 | 最终方案 | 模型 token | 秒 |",
             "|---|---:|---:|---:|---:|---:|---:|---|---:|---:|"]
    for name, r in results.items():
        if "error" in r:
            lines.append(f"| {name} | — | — | — | — | — | — | 运行失败 | — | — |")
            continue
        a, b = r["baseline"]["mapped"], r["final"]["mapped"]
        winner = next((t["source"] for t in r["trials"] if t["id"] == r["winner"]), "保留原版")
        lines.append(f"| [{name}]({name}/report.md) | {a['area']:.3f} | {b['area']:.3f} | "
                     f"{saving(a['area'],b['area'])} | {a['delay_ps']:.2f} | {b['delay_ps']:.2f} | "
                     f"{saving(a['delay_ps'],b['delay_ps'])} | {winner} | "
                     f"{r['tokens'] if r['tokens'] is not None else '未知'} | {r['seconds']} |")
    lines += ["", f"共 {len(results)} 项，采纳 {sum(r.get('improved', False) for r in results.values())} 项。"
              f"批量运行墙钟时间 {elapsed:.2f} 秒。各用例详情含验证范围、失败原因及对照指标。", ""]
    valid = [r for r in results.values() if "error" not in r]
    if valid:
        def mean(key):
            return sum(1 - r["final"]["mapped"][key] / r["baseline"]["mapped"][key]
                       for r in valid if r["baseline"]["mapped"][key]) / len(valid)
        lines += [f"按 {len(valid)} 个完成用例等权平均，含保留原版的零收益项。面积下降 {mean('area'):.2%}，"
                  f"估算延时下降 {mean('delay_ps'):.2%}。共预筛 {sum(len(r['survey']) for r in valid)} 个结构。", ""]
    (out / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
