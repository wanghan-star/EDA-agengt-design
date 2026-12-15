"""Command line entry point for one design or a folder of independent cases."""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import dotenv_values

from .graph import Options, optimize
from .proposals import ROOT
from .reports import ppa, write_summary


def nonnegative(value):
    n = float(value)
    if n < 0 or not math.isfinite(n):
        raise argparse.ArgumentTypeError("必须是非负有限数")
    return n


def parse():
    p = argparse.ArgumentParser(description="LangGraph RTL 优化、差分仿真、形式检查和面积时序评估")
    inputs = p.add_mutually_exclusive_group()
    inputs.add_argument("--baseline", type=Path, help="单个 Verilog / SystemVerilog 文件")
    inputs.add_argument("--all", action="store_true", help="运行课程公开用例")
    inputs.add_argument("--batch", type=Path, help="目录下的 */rtl.v、*/rtl.sv 或顶层 *.v、*.sv")
    p.add_argument("--top", help="顶层模块，默认由 Yosys 自动选择")
    p.add_argument("--tb-file", type=Path, help="可信的额外仿真平台，实例名 tb.dut")
    p.add_argument("--outdir", type=Path)
    p.add_argument("--mode", choices=("offline", "hybrid", "deepseek"), default="offline",
                   help="离线、本地与模型联合、仅模型生成。默认不发出网络请求")
    p.add_argument("--search", choices=("fast", "auto", "deep"), default="auto",
                   help="fast 用轻量改写，auto 生成通用候选并预筛，deep 扩大结构搜索")
    p.add_argument("--objective", choices=("area", "balanced"), default="area",
                   help="时序满足且面积下降后，优先面积或按 5:3 权衡面积和延时")
    p.add_argument("--rounds", type=int, default=3, help="每个设计的最大模型轮次")
    p.add_argument("--patience", type=int, default=2, help="连续未改善的模型轮次上限")
    p.add_argument("--max-tokens", type=int, default=4096, help="单轮模型输出上限")
    p.add_argument("--jobs", type=int, default=1, help="并发用例数")
    p.add_argument("--tool-timeout", type=nonnegative, default=45, help="单个 EDA 进程超时秒数")
    p.add_argument("--model-timeout", type=nonnegative, default=120)
    p.add_argument("--steps", type=int, default=8, help="时序 BMC 展开步数")
    p.add_argument("--induct", action="store_true", help="要求时序归纳成功，失败即淘汰")
    p.add_argument("--init", action="append", default=[], metavar="NAME=0|1", help="首步输入约束，可重复")
    p.add_argument("--lib", type=Path, help="Liberty 文件")
    p.add_argument("--metric", choices=("mapped", "course"), default="mapped")
    p.add_argument("--max-delay-ps", type=nonnegative, help="默认以基线 ABC 延时为上限")
    p.add_argument("--max-depth", type=int, help="额外限制所选口径的深度")
    p.add_argument("--driver", default="BUF_X1")
    p.add_argument("--load-ff", type=nonnegative, default=5.0)
    args = p.parse_args()
    if (min(args.jobs, args.patience, args.max_tokens, args.tool_timeout,
            args.model_timeout, args.load_ff) <= 0 or args.steps < 2 or args.rounds < 0):
        p.error("并发、耐心值、输出预算、超时和负载须为正，步数至少 2，轮数不得为负")
    if args.max_depth is not None and args.max_depth < 0:
        p.error("--max-depth 不得为负")
    if args.metric == "course" and args.max_delay_ps is not None:
        p.error("--max-delay-ps 仅适用于 mapped")
    if any(not re.fullmatch(r"[A-Za-z_]\w*=[01]", s) for s in args.init):
        p.error("--init 需要 NAME=0 或 NAME=1")
    if (args.all or args.batch) and (args.top or args.tb_file or args.init):
        p.error("指定顶层、首步约束或仿真平台时请使用 --baseline")
    return p, args


def course_checks(path: Path) -> tuple[Path | None, dict]:
    """Resolve additional verification inputs only inside the bundled course directory."""
    path = path.resolve()
    if path.parent.parent != (ROOT / "case").resolve() or path.name != "rtl.v":
        return None, {}
    fixtures = ROOT / "case/tb"
    tb = fixtures / f"{path.parent.name}_tb.v"
    initial = fixtures / f"{path.parent.name}_init.json"
    return (tb if tb.is_file() else None,
            json.loads(initial.read_text(encoding="utf-8")) if initial.is_file() else {})


def main() -> int:
    parser, args = parse()
    for key, name in (("YOSYS_BIN", "yosys"), ("ABC_BIN", "yosys-abc"),
                      ("IVERILOG_BIN", "iverilog"), ("VVP_BIN", "vvp")):
        if not shutil.which(os.environ.get(key, name)):
            parser.error(f"找不到 {name}，请安装工具链或设置 {key}")
    config = dotenv_values(ROOT / ".env", interpolate=False)
    lib = (args.lib or Path(os.environ.get("LIB_FILE") or config.get("LIB_FILE")
                            or ROOT / "tech/NangateOpenCellLibrary_typical.lib"))
    if not lib.is_file():
        parser.error(f"未找到工艺库 {lib}，请运行 bash setup.sh 或传 --lib")
    batch = ROOT / "case" if args.all else args.batch
    if batch:
        paths = sorted([*batch.glob("*/rtl.v"), *batch.glob("*/rtl.sv")]) or sorted([*batch.glob("*.v"), *batch.glob("*.sv")])
        if not paths:
            parser.error("目录中没有 */rtl.v、*/rtl.sv 或 *.v、*.sv")
        out = args.outdir or ROOT / "out" / ("public" if args.all else batch.name)
    else:
        paths = [args.baseline or ROOT / "case/case1/rtl.v"]
        out = args.outdir or ROOT / "out" / (paths[0].parent.name if paths[0].stem == "rtl"
                                            and paths[0].parent.name else paths[0].stem)
    names = [path.parent.name if path.stem == "rtl" and path.parent != batch else path.stem
             for path in paths]
    if len(set(names)) != len(names):
        parser.error("批量输入存在重名文件")
    start = time.monotonic()

    def run(item):
        name, path = item
        dest = out / name if batch else out
        tb, initial = course_checks(path)
        initial.update({s[:-2]: int(s[-1]) for s in args.init})
        opt = Options(source=path, out=dest, lib=lib, top=args.top, tb=args.tb_file or tb,
                      search=args.search, objective=args.objective,
                      mode=args.mode, metric=args.metric, max_delay=args.max_delay_ps,
                      max_depth=args.max_depth, driver=args.driver, load=args.load_ff,
                      tool_timeout=args.tool_timeout, model_timeout=args.model_timeout,
                      steps=args.steps, induct=args.induct,
                      initial=initial,
                      rounds=args.rounds, patience=args.patience, max_tokens=args.max_tokens)
        try:
            result = optimize(opt)
        except (OSError, RuntimeError, ValueError) as exc:
            print(f"{name} 运行失败 {exc}", file=sys.stderr)
            return name, {"error": str(exc)}
        print(f"{name}  {ppa(result['baseline']['mapped'])} → {ppa(result['final']['mapped'])}"
              f"  {dest / 'report.md'}", flush=True)
        return name, result

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = dict(pool.map(run, zip(names, paths)))
    if batch:
        write_summary(out, results, time.monotonic() - start)
        print(out / "summary.md")
    if any("error" in r or r.get("api_error") for r in results.values()):
        return 2
    return 0 if all(r["timing_met"] for r in results.values()) else 3


if __name__ == "__main__":
    raise SystemExit(main())
