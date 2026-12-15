"""Differential Icarus simulation with the course and generated testbenches."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from itertools import zip_longest
from pathlib import Path


def _auto_tb(top: str, inputs: dict[str, int], clock: str | None,
             edge: str = "posedge", reset_pins: dict | None = None) -> tuple[str, str]:
    """Drive full-width words, including the high bits above 32, deterministically."""
    ids = {n: f"p{i}" for i, n in enumerate(inputs)}
    lines = ["`timescale 1ps/1ps", "module tb;"]
    lines.extend(f"reg [{w-1}:0] {ids[n]};" for n, w in inputs.items())
    bindings = ", ".join(f".{n}({v})" for n, v in ids.items())
    lines.append(f"{top} dut({bindings});")
    if clock == "":
        clocks = [n for n, w in inputs.items() if w == 1 and
                  re.fullmatch(r"(?:\w+_|[iaph])?(?:clk|clock)(?:_i|_in)?", n, re.I)]
        if len(clocks) > 1:
            raise RuntimeError("自动激励仅支持单时钟")
        clock = next(iter(clocks), None)
    if clock and inputs.get(clock) != 1:
        raise RuntimeError("时钟必须为单比特输入")
    clk = ids[clock] if clock else None
    resets = dict(reset_pins or {})
    if clk and reset_pins is None:
        for n, w in inputs.items():
            if w == 1 and re.search(r"(?:^|_)[inapsh]?(?:rst|reset)", n, re.I):
                base = re.sub(r"_(i|in)$", "", n.lower())
                resets[n] = int(not (base.endswith(("n", "_b", "_l")) or
                                     re.match(r"n_?(?:rst|reset)", base)))
    data = [n for n in inputs if n != clock and n not in resets]
    width = sum(inputs[n] for n in data)
    bus = "{" + ", ".join(ids[n] for n in data) + "}"
    lines += ["integer i, j;", "reg [31:0] x;", f"reg [{max(1,width)-1}:0] v;",
              "initial begin", "x = 32'hDEADBEEF;"]
    if clk:
        idle = int(edge == "negedge")
        lines.append(f"{clk} = {idle};")
    if not clk and width <= 12:
        count = 1 << width
        assign = f"{bus} = i;" if data else ""
        lines.append(f"for (i=0; i<{count}; i=i+1) begin {assign} #10; end")
        label = f"穷举 {count} 组"
    else:
        # Walk one-hot and inverted one-hot patterns, then sample random vectors.
        count = 1536 if clk else 4096
        walk = min(width, 256)
        label = f"边界与随机 {count}" + (" 周期" if clk else " 组")
        lines.append(f"for (i=0; i<{count}; i=i+1) begin")
        if data:
            lines += [
                f"  for (j=0; j<{width}; j=j+32) begin",
                "    x = x ^ (x << 13); x = x ^ (x >> 17); x = x ^ (x << 5);",
                "    v = (v << 32) | x;",
                "  end",
                f"  if (i < 4) {bus} = '1;",
                f"  else if (i == 4) {bus} = '0;",
                f"  else if (i == 5) {bus} = '1;",
                f"  else if (i < {6+walk}) {bus} = 1'b1 << (i-6);",
                f"  else if (i < {6+2*walk}) {bus} = ~(1'b1 << (i-{6+walk}));",
                f"  else if (i % 97 >= 5) {bus} = v;",
            ]
        if clk:
            for n, active in resets.items():
                lines.append(f"  {ids[n]} = (i<4 || i==719 || i==1055) ? {active} : {1-active};")
            for n in data:
                if inputs[n] == 1 and re.search(r"ready|rdy|valid|(?:^|_)en(?:$|_)", n, re.I):
                    lines.append(f"  if (i==719) {ids[n]} = 1;")
                    lines.append(f"  if (i>=800 && i<816) {ids[n]} = 0;")
                    lines.append(f"  if (i>=816 && i<832) {ids[n]} = 1;")
            lines.append(f"  #5; {clk}={1-idle}; #5; {clk}={idle};")
        else:
            lines.append("  #10;")
        lines.append("end")
    lines += ["#1; $finish;", "end", "endmodule", ""]
    return "\n".join(lines), label


def _run(work: Path, name: str, side: str, timeout: float) -> Path:
    binary = f"{name}_{side}.vvp"
    logfile = work / f"{name}_{side}.log"
    commands = [
        [os.getenv("IVERILOG_BIN", "iverilog"), "-g2012", "-s", "tb", "-s", "rtl_probe",
         "-o", binary, f"{name}_tb.v", f"{side}.v", "probe.v"],
        [os.getenv("VVP_BIN", "vvp"), "-N", binary, "-none"],
    ]
    try:
        # $monitor flushes every sample. Copy logs in bulk to minimize WSL mount I/O.
        with tempfile.TemporaryFile() as log:
            try:
                for cmd in commands:
                    result = subprocess.run(cmd, cwd=work, stdout=log, stderr=subprocess.STDOUT,
                                            timeout=timeout)
                    if result.returncode:
                        log.seek(max(0, log.tell() - 500))
                        tail = log.read().decode(errors="replace").strip()
                        raise RuntimeError(f"{name}/{side} 仿真失败 {tail}")
            finally:
                log.seek(0)
                with logfile.open("wb") as out:
                    shutil.copyfileobj(log, out)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"{name}/{side} 仿真工具异常 {exc}") from exc
    finally:
        (work / binary).unlink(missing_ok=True)
    return logfile


def _frames(path: Path):
    previous = None
    with path.open(errors="replace") as log:
        for line in log:
            if line.startswith("@RTL "):
                _, time, *state = line.split()
                if state != previous:
                    yield time, state
                    previous = state


def _compare(work: Path, name: str, inputs: dict, outputs: list, timeout: float) -> str:
    paths = [_run(work, name, side, timeout) for side in ("gold", "gate")]
    count, known = 0, False
    names = [*inputs, *outputs]
    for gold, gate in zip_longest(*map(_frames, paths)):
        if gold is None or gate is None or gold[0] != gate[0]:
            raise RuntimeError(f"{name} 波形时刻不一致 gold={str(gold)[:160]} gate={str(gate)[:160]}")
        time, state = gold
        if len(state) != len(names) or len(gate[1]) != len(names):
            raise RuntimeError(f"{name} 采样端口缺失")
        for port, a, b in zip(names, state, gate[1]):
            if a != b:
                stim = " ".join(f"{n}={v}" for n, v in zip(inputs, state))
                raise RuntimeError(f"{name} t={time}ps {port} gold={a} gate={b} {stim}"[:600])
            if port in outputs and ("0" in a or "1" in a):
                known = True
        count += 1
    if not known or (inputs and count < 2):
        raise RuntimeError(f"{name} 激励不足或输出全为 X/Z")
    return f"{count} 个采样时刻"


def simulate(work: Path, top: str, ports: dict, tb: Path | None, *,
             timeout: float = 20.0, clock: str | None = "", edge: str = "posedge",
             resets: dict | None = None) -> str:
    """Compare settled values including X/Z. Clock defaults to detection, None forces combinational."""
    if not all(re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_$]*", n) for n in [top, *ports]):
        raise RuntimeError("不支持转义模块名或端口名")
    inputs = {n: len(p["bits"]) for n, p in ports.items() if p["direction"] == "input"}
    outputs = [n for n, p in ports.items() if p["direction"] == "output"]
    if not outputs or len(inputs) + len(outputs) != len(ports):
        raise RuntimeError("须有输出端口且不含 inout")
    # $monitor reports the final state after the nonblocking assignments at each
    # event time. Include inputs so idle cycles still reveal missing clock edges.
    signals = ", ".join("tb.dut." + n for n in [*inputs, *outputs])
    probe = ('`timescale 1ps/1ps\nmodule rtl_probe;\ninitial $monitor("@RTL %0t' +
             " %b" * len(ports) + '", $time, ' + signals + ');\nendmodule\n')
    (work / "probe.v").write_text(probe, encoding="utf-8")
    reports = []
    if tb is not None:
        preset = tb.read_text(encoding="utf-8").replace("__SEED__", "32'hDEADBEEF")
        (work / "preset_tb.v").write_text(preset.replace("__VCD__", "preset.vcd"), encoding="utf-8")
        reports.append("预置 " + _compare(work, "preset", inputs, outputs, timeout))
    auto, label = _auto_tb(top, inputs, clock, edge, resets)
    (work / "auto_tb.v").write_text(auto, encoding="utf-8")
    reports.append(f"{label}，" + _compare(work, "auto", inputs, outputs, timeout))
    return "，".join(reports)
