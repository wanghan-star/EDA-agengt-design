"""Yosys front end, two measurement recipes and a fail-closed SAT miter."""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
from collections import Counter
from pathlib import Path

NAME = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
COMMENTS = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
SYSTEM = re.compile(r"\$(\w+)")
ALLOWED = {"unsigned", "signed", "clog2", "bits", "size", "high", "low", "left", "right",
           "countones", "onehot", "onehot0", "ceil", "floor", "rtoi", "itor"}


def check_source(text: str) -> None:
    """Only accept self-contained synthesizable RTL, never simulator/file commands."""
    if len(text) > 300_000:
        raise RuntimeError("RTL 超过 300000 字符")
    if re.search(r"translate[_ ](?:on|off)|full_case|parallel_case", text, re.I):
        raise RuntimeError("不支持可能导致综合与仿真不一致的 pragma")
    pure = COMMENTS.sub(" ", text)
    pure = re.sub(r"(?m)^\s*`timescale\s+\d+\s*[munpf]?s\s*/\s*\d+\s*[munpf]?s\s*$", "", pure)
    pure = re.sub(r"(?m)^\s*`default_nettype\s+(?:none|wire)\s*$", "", pure)
    if ("`" in pure or re.search(r"\b(?:bind|import|export|force|release|specify|primitive|"
                                 r"initial|final|always_latch|assert|assume|cover)\b|"
                                 r"\(\*\s*\w+|#\s*\d", pure)):
        raise RuntimeError("仅支持独立、无外部文件/测试指令/属性/延时的可综合 RTL")
    bad = set(SYSTEM.findall(pure)) - ALLOWED
    if bad:
        raise RuntimeError("不支持的系统调用 " + ", ".join(sorted(bad))[:120])


def yosys(work: Path, tag: str, script: str, timeout: float) -> str:
    work.mkdir(parents=True, exist_ok=True)
    script_file = work / f"{tag}.ys"
    script_file.write_text(script.strip() + "\n", encoding="utf-8")
    log = work / f"{tag}.log"
    # -L flushes SAT witnesses even when -verify exits with an error.
    with (work / f"{tag}.stdout" if tag == "formal" else log).open("wb") as out:
        flags = ["-L", log.name] if tag == "formal" else []
        proc = subprocess.Popen(
            [os.getenv("YOSYS_BIN", "yosys"), "-Q", "-T", *flags, "-s", script_file.name],
            stdout=out, stderr=subprocess.STDOUT, cwd=work, start_new_session=True,
        )
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            raise RuntimeError(f"{tag} 超时 ({timeout:g}s)，未得到有效结果") from None
    if tag == "formal":
        stdout = work / f"{tag}.stdout"
        if not log.exists():
            stdout.replace(log)
        else:
            stdout.unlink()
    result = log.read_text(encoding="utf-8", errors="replace")
    if proc.returncode:
        if "model found: FAIL" in result:
            rows = [line.strip() for line in result.splitlines()
                    if re.search(r"\\(?:in_|gold_|gate_|trigger)", line)]
            raise RuntimeError("SAT 反例，详见 formal.log\n" + "\n".join(rows[-10:])[-650:])
        raise RuntimeError(f"{tag} 失败\n" + result.strip()[-700:])
    return result


def inspect(work: Path, name: str, top: str | None, timeout: float) -> dict:
    source = (work / name).read_text(encoding="utf-8")
    check_source(source)
    if top is not None and not NAME.fullmatch(top):
        raise RuntimeError("顶层模块名需使用简单标识符")
    select = f"-top {top}" if top else "-auto-top"
    yosys(work, "inspect", f"""
read_verilog -sv {name}
hierarchy -check {select}
proc
check -assert
write_json hierarchy.json
flatten
opt_clean
check -assert
write_json design.json
""", timeout)
    modules = json.loads((work / "design.json").read_text())["modules"]
    if len(modules) != 1:
        raise RuntimeError("请指定唯一的可展开顶层模块 --top")
    top, module = next(iter(modules.items()))
    ports = module["ports"]
    if not NAME.fullmatch(top) or any(not NAME.fullmatch(n) for n in ports):
        raise RuntimeError("顶层及端口名需使用简单标识符")
    if {p["direction"] for p in ports.values()} != {"input", "output"}:
        raise RuntimeError("要求具有输入和输出，暂不支持双向端口")
    cells = list(module["cells"].values())
    types = Counter(c["type"] for c in cells)
    if any("latch" in t.lower() for t in types):
        raise RuntimeError("检测到锁存器，检查组合逻辑的分支是否完整")
    clocks = {(tuple(c["connections"]["CLK"]), c["parameters"].get("CLK_POLARITY"))
              for c in cells if "ff" in c["type"].lower() and "CLK" in c["connections"]}
    if len(clocks) > 1:
        raise RuntimeError("暂不支持多时钟或混合边沿")
    clock, edge = None, None
    if clocks:
        clk, polarity = clocks.pop()
        clock = next((n for n, p in ports.items()
                      if p["direction"] == "input" and tuple(p["bits"]) == clk), None)
        if not clock or polarity is None:
            raise RuntimeError("仅支持输入端口直接驱动的单时钟")
        edge = "posedge" if int(polarity, 2) else "negedge"
    resets = {}
    if clock:
        bits = {tuple(p["bits"]): n for n, p in ports.items()
                if p["direction"] == "input" and len(p["bits"]) == 1}
        for cell in cells:
            for pin in ("ARST", "SRST"):
                pin_name = bits.get(tuple(cell["connections"].get(pin, [])))
                value = cell["parameters"].get(pin + "_POLARITY")
                if pin_name and value is not None:
                    resets[pin_name] = int(value, 2)
        if not resets:
            for n in bits.values():
                if n != clock and re.fullmatch(
                    r"(?:i_|in_|n_?)?(?:a?s?rst|a?reset)(?:_?[nbl])?(?:_i|_in)?", n, re.I
                ):
                    low = re.search(r"[nbl](?:_i|_in)?$|^n_?(?:rst|reset)", n, re.I)
                    resets[n] = int(not low)
    signals = {n: len(net["bits"]) for n, net in module["netnames"].items()
               if NAME.fullmatch(n) and not net.get("hide_name")}
    widths = Counter()
    for cell in cells:
        if cell["type"] in ("$add", "$sub", "$mul", "$mux", "$pmux", "$shr", "$shl", "$xor",
                            "$dff", "$adff", "$lt", "$gt", "$ge", "$le"):
            ports_used = cell["connections"]
            width = max(len(ports_used.get(k, [])) for k in ("A", "Y", "Q"))
            widths[(cell["type"], width)] += 1
    features = [f"{op[1:]}[{width}] x {count}" for (op, width), count in
                sorted(widths.items(), key=lambda p: -p[0][1] * p[1])[:12]]
    hierarchy = json.loads((work / "hierarchy.json").read_text())["modules"]
    return dict(top=top, ports=ports, params=module.get("parameter_default_values", {}),
                clock=clock, cells=dict(types.most_common()), hierarchical=len(hierarchy) > 1,
                signals=signals, resets=resets, edge=edge, features=features,
                memories=bool(module.get("memories")))


def check_interface(gold: dict, gate: dict) -> None:
    def signature(d):
        return [(n, p["direction"], len(p["bits"]), p.get("offset", 0),
                 p.get("upto", 0), p.get("signed", 0)) for n, p in d["ports"].items()]
    if signature(gold) != signature(gate) or gold["params"] != gate["params"]:
        raise RuntimeError("接口或参数不一致，保持端口顺序、方向、位宽、下标和 signed 属性及参数默认值")
    if gold["clock"] != gate["clock"] or gold.get("edge") != gate.get("edge"):
        raise RuntimeError("时钟、采样边沿或电路类型发生变化")


def _mapped(log: str) -> dict:
    areas = re.findall(r"Chip area for module '[^']+':\s*([0-9.eE+-]+)", log)
    depths = re.findall(r"Longest topological path .*?\(length=(\d+)\)", log)
    if not areas or not depths:
        raise RuntimeError("Yosys 未返回有效面积或逻辑深度，请检查 Liberty 与综合日志")
    return {"area": float(areas[-1]), "depth": int(depths[-1])}


def measure(work: Path, name: str, info: dict, lib: Path, timeout: float,
            driver: str = "BUF_X1", load: float = 5.0, *, mapped_only: bool = False) -> dict:
    # File names in Yosys scripts are fixed, even if the project path includes spaces.
    if not (work / "cells.lib").exists():
        (work / "cells.lib").symlink_to(lib.resolve(strict=True))
    prefix = f"""read_verilog -sv {name}
read_liberty -lib cells.lib
hierarchy -check -top {info['top']}
proc
"""
    course = """opt
techmap
opt
abc -liberty cells.lib
stat -liberty cells.lib
ltp
"""
    if info["hierarchical"]:
        raw = None if mapped_only else _mapped(yosys(work, "demo_raw", prefix + course, timeout))
        prefix += "flatten\n"
    else:
        raw = None
    if info["memories"]:
        prefix += "memory\nopt\n"
    if not mapped_only:
        course_log = yosys(work, "course", prefix + course, timeout)
        main = _mapped(course_log)
        if re.search(r"Area for cell type (?!\$_[A-Z]*DFF|\$scopeinfo)", course_log):
            raise RuntimeError("存在未映射的非触发器单元，无法比较面积")
    if not NAME.fullmatch(driver) or not (0 < load < 1e6):
        raise RuntimeError("驱动单元或负载参数不合法")
    (work / "abc.constr").write_text(f"set_driving_cell {driver}\nset_load {load}\n")
    mapped_log = yosys(work, "mapped", prefix + """opt
techmap
opt
dfflibmap -prepare -liberty cells.lib
abc -liberty cells.lib -constr abc.constr
ltp -noff
dfflibmap -map-only -liberty cells.lib
stat -liberty cells.lib
""", timeout)
    if re.search(r"Area for cell type (?!\$scopeinfo)", mapped_log):
        raise RuntimeError("寄存器映射不完整，详见 mapped.log")
    mapped = _mapped(mapped_log)
    delays = re.findall(r"ABC: .*?Delay\s*=\s*([0-9.]+)\s*ps", mapped_log)
    if not delays and mapped["depth"]:
        raise RuntimeError("未获得 ABC 组合延时，请检查驱动单元和负载")
    mapped["delay_ps"] = float(delays[-1]) if delays else 0.0
    if mapped_only:
        return {"mapped": mapped}
    return {"course": main, "mapped": mapped, "demo_raw": raw or main}


def critical_path(work: Path) -> dict:
    """Extract compact path features from ABC stime. Never send full tool logs."""
    path = (work / "mapped.log").read_text(errors="replace")
    stages = re.findall(r"ABC:\s*Path\s+\d+\s+--\s+\d+\s+:\s+\d+\s+(\d+)\s+(\S+)\s+A\s*=", path)
    if not stages:
        return {}
    return {"stages": len(stages) - 1, "max_fanout": max(int(n) for n, _ in stages),
            "gates": dict(Counter(g.split("_")[0] for _, g in stages if g != "pi").most_common(6))}


def cec(work: Path, top: str, timeout: float) -> str:
    for side in ("gold", "gate"):
        yosys(work, "aig_" + side, f"""read_verilog -sv {side}.v
synth -top {top} -flatten -noabc
aigmap
write_aiger -symbols {side}.aig
""", timeout)
    try:
        result = subprocess.run(
            [os.getenv("ABC_BIN", "yosys-abc"), "-c", "cec gold.aig gate.aig"],
            cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError("ABC CEC 超时") from None
    (work / "cec.log").write_text(result.stdout)
    if result.returncode or "Networks are equivalent" not in result.stdout:
        raise RuntimeError("ABC CEC 未通过 " + result.stdout[-500:])
    return "组合 ABC CEC（二值 AIG）"


def formal(work: Path, info: dict, steps: int, timeout: float, induct: bool = False,
           initial: dict[str, int] | None = None) -> str:
    """Prove combinational equality, or check all defined input traces through N ticks."""
    # Arithmetic chains benefit from ABC's structural matching. Keep explicit X/Z on SAT.
    if not info["clock"] and sum(info["cells"].get(k, 0) for k in
                                 ("$sub", "$add", "$mul", "$lt", "$gt")) >= 8:
        text = "\n".join((work / f"{s}.v").read_text() for s in ("gold", "gate"))
        if not re.search(r"'[sS]?[bBoOdDhH]?[0-9a-fA-F_]*[xXzZ?]", COMMENTS.sub("", text)):
            return cec(work, info["top"], timeout)
    script = ""
    for side in ("gold", "gate"):
        script += f"""read_verilog -sv {side}.v
hierarchy -check -top {info['top']}
proc
flatten
opt -keepdc
memory_map
opt -keepdc
async2sync
dffunmap
opt_clean
rename {info['top']} {side}
design -stash {side}
"""
    script += """design -copy-from gold gold
design -copy-from gate gate
miter -equiv -make_outputs -flatten gold gate miter
hierarchy -top miter
opt_merge -keepdc
opt_clean
"""
    args = ""
    desc = "组合 SAT"
    if info["clock"]:
        args = f"-seq {1 if induct else steps} -set-init-undef"
        desc = f"时序 BMC {steps} 步，初态 X"
        init = {**info.get("resets", {}), **(initial or {})}
        if init:
            for port, value in init.items():
                p = info["ports"].get(port, {})
                if p.get("direction") != "input" or len(p["bits"]) != 1 or value not in (0, 1):
                    raise RuntimeError("首步约束必须指定 1 位输入端口")
                args += f" -set-at 1 in_{port} {int(value)}"
            if not induct:
                args += " -prove-skip 1"
            desc += "，首步 " + ", ".join(f"{k}={v}" for k, v in init.items()) + "，第 2 步起比较"
        if induct:
            if not init:
                raise RuntimeError("归纳需要已知首拍复位，请设置 --init")
            args += f" -tempinduct -maxsteps {steps}"
            desc = desc.replace("BMC", "归纳，上限")
    script += f"sat -verify -prove trigger 0 -set-def-inputs -show-ports -dump_vcd cex.vcd {args}\n"
    log = yosys(work, "formal", script, timeout)
    success = "Induction step proven: SUCCESS!" if info["clock"] and induct else "no model found: SUCCESS!"
    if success not in log:
        raise RuntimeError("SAT 没有返回证明成功标记")
    return desc
