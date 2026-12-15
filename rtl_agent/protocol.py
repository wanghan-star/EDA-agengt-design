"""Discover candidate transaction-level rewrites from live sequential RTL.

Probes reject incompatible protocols early. They never authorize a replacement:
the normal independent differential and formal checks are still mandatory.
"""
from __future__ import annotations

import os
import random
import subprocess
import tempfile
from itertools import permutations, product
from pathlib import Path

from . import eda


def _observe(source, info, vectors, timeout):
    """Sample after NBA updates, keeping X/Z intact even on inactive cycles."""
    clk, ports = info["clock"], info["ports"]
    inputs = [n for n, p in ports.items() if p["direction"] == "input" and n != clk]
    outputs = [n for n, p in ports.items() if p["direction"] == "output"]
    pins = {n: f"p{i}" for i, n in enumerate(ports)}
    lines = ["module probe_top;"]
    for n, p in ports.items():
        kind = "reg" if p["direction"] == "input" else "wire"
        lines.append(f"{kind} [{len(p['bits'])-1}:0] {pins[n]};")
    lines.append(f"{info['top']} dut({', '.join(pins.values())});")
    idle = int(info["edge"] == "negedge")
    lines.append(f"initial begin {pins[clk]} = {idle};")
    display = ' '.join('%b' for _ in outputs)
    args = ', '.join(pins[n] for n in outputs)
    for row in vectors:
        lines.extend(f"{pins[n]} = {len(ports[n]['bits'])}'d{row[n]};" for n in inputs)
        lines.append(f'#2 {pins[clk]} = {1-idle}; #2 $display("{display}", {args}); {pins[clk]} = {idle};')
    lines.append("end endmodule")
    with tempfile.TemporaryDirectory(prefix="rtl-observe-") as tmp:
        Path(tmp, "input.v").write_text(source)
        Path(tmp, "stim.v").write_text("\n".join(lines))
        for cmd in ([os.getenv("IVERILOG_BIN", "iverilog"), "-g2012", "-s", "probe_top",
                     "-o", "sim", "input.v", "stim.v"], [os.getenv("VVP_BIN", "vvp"), "sim"]):
            run = subprocess.run(cmd, cwd=tmp, timeout=timeout, capture_output=True, text=True, check=True)
    rows = run.stdout.splitlines()
    if len(rows) != len(vectors) or any(len(row.split()) != len(outputs) for row in rows):
        raise ValueError("Incomplete protocol trace")
    return [dict(zip(outputs, row.split())) for row in rows]


def _header(info, registers):
    decls = []
    for name, port in info["ports"].items():
        kind = "reg" if name in registers else "wire"
        w = len(port["bits"])
        width = f"[{w-1}:0] " if w > 1 else ""
        decls.append(f"{port['direction']} {kind} {width}{name}")
    return f"module {info['top']}(\n    " + ",\n    ".join(decls) + "\n);"


def _valid_chain(module, valid, ready, reset, active):
    """Trace an unbroken async-clear valid delay line. Derive latency from Q/D edges."""
    def pin(n):
        return module["ports"][n]["bits"][0]

    links = {}
    for c in module["cells"].values():
        if c["type"] != "$adff":
            continue
        p, v = c["connections"], c["parameters"]
        if (p["ARST"] == [pin(reset)] and int(v["ARST_POLARITY"], 2) == active
                and not v["ARST_VALUE"].strip("0")):
            links.update(zip(p["Q"], p["D"]))
    bit = pin(ready)
    for depth in range(1, 17):
        if bit not in links:
            return None
        bit = links[bit]
        if bit == pin(valid):
            return depth
    return None


def _lane_sum(info, a, b, valid, y, ready, latency, sizes):
    """Register partial sums once, transport group carries, then align the result."""
    rst, active = next(iter(info["resets"].items()))
    clk = f"{info['edge']} {info['clock']}"
    clear = rst if active else "!" + rst
    edge = "posedge" if active else "negedge"
    w = sum(sizes)
    high = len(info["ports"][y]["bits"]) - 1
    lines = [_header(info, {y}), f"reg [{latency-1}:0] vg_pipe;",
             f"assign {ready} = vg_pipe[{latency-1}];",
             f"always @({clk} or {edge} {rst}) begin",
             f"  if ({clear}) vg_pipe <= 0;",
             f"  else vg_pipe <= {{vg_pipe[{latency-2}:0], {valid}}};", "end"]
    # Output has its own enable. Internal data is unobservable during bubbles.
    lines.extend([f"wire [{len(sizes)}:0] vg_c;", "assign vg_c[0] = 0;",
                  f"wire [{high}:0] vg_result;"])
    lo = 0
    for i, size in enumerate(sizes):
        part = f"[{lo+size-1}:{lo}]"
        s, t = f"vg_s{i}", f"vg_t{i}"
        lines.extend([f"reg [{size}:0] {s};", f"always @({clk}) {s} <= {a}{part} + {b}{part};",
                      f"assign vg_c[{i+1}] = {s}[{size}] | ((&{s}[{size-1}:0]) & vg_c[{i}]);"])
        if latency >= 4:
            lines.extend([f"reg [{size-1}:0] {t}; reg {t}_cin;",
                          f"always @({clk}) begin {t} <= {s}[{size-1}:0]; {t}_cin <= vg_c[{i}]; end",
                          f"assign vg_result{part} = {t} + {t}_cin;"])
        else:
            lines.append(f"assign vg_result{part} = {s}[{size-1}:0] + vg_c[{i}];")
        lo += size
    if high == w:
        if latency >= 4:
            lines.extend(["reg vg_top;", f"always @({clk}) vg_top <= vg_c[{len(sizes)}];",
                          f"assign vg_result[{w}] = vg_top;"])
        else:
            lines.append(f"assign vg_result[{w}] = vg_c[{len(sizes)}];")
    word = "vg_result"
    for i in range(max(1, latency - 3)):
        lines.extend([f"reg [{high}:0] vg_align{i};", f"always @({clk}) vg_align{i} <= {word};"])
        word = f"vg_align{i}"
    lines.extend([f"always @({clk} or {edge} {rst})", f"  if ({clear}) {y} <= 0;",
                  f"  else if (vg_pipe[{latency-2}]) {y} <= {word};", "endmodule"])
    return "\n".join(lines) + "\n"


def _adder(source, info, module, data, controls, results, flags, timeout, steps):
    a, b = data
    valid, y, ready = controls[0], results[0], flags[0]
    reset, active = next(iter(info["resets"].items()))
    width, other, out = (len(info["ports"][n]["bits"]) for n in (a, b, y))
    latency = _valid_chain(module, valid, ready, reset, active)
    if (width != other or out not in (width, width+1) or not 6 <= width <= 256
            or not latency or not 3 <= latency <= steps - 2 or not info["cells"].get("$add")):
        return []
    rng = random.Random(149)
    # Include back-to-back carries, long invalid intervals, and a mid-flight flush.
    mask = (1 << width) - 1
    vectors = []
    for i in range(112):
        x, z = ((mask, 1) if i % 9 == 1 else (rng.getrandbits(width), rng.getrandbits(width)))
        vectors.append({reset: active if i in (0, 55) else 1-active, valid: int(i % 19 < 10),
                        a: x, b: z})
    trace = _observe(source, info, vectors, timeout)
    queue, held = [None] * (latency-1), 0
    for vec, sample in zip(vectors, trace):
        if vec[reset] == active:
            queue, held, head = [None] * (latency-1), 0, None
        else:
            queue.append((vec[a] + vec[b]) % (1 << out) if vec[valid] else None)
            head = queue.pop(0)
            if head is not None:
                held = head
        if sample[ready] != str(int(head is not None)) or sample[y] != f"{held:0{out}b}":
            return []
    plans = []
    # A wider least significant lane has no incoming carry correction.
    splits = set()
    for count in range(1, min(16, width // 3) + 1):
        q, r = divmod(width, count)
        splits.add((q+1,) * r + (q,) * (count-r))
        if r and q+r <= 2*q:
            splits.add((q+r,) + (q,) * (count-1))
    for sizes in sorted(splits, key=lambda s: (len(s), s)):
        label = "lanes/" + "_".join(map(str, sizes))
        plans.append((label, _lane_sum(info, a, b, valid, y, ready, latency, sizes)))
    return plans


def _stack_trace(actions, depth, width, clear_full):
    """Reference trace for a bounded push/pop store with invalid read data."""
    contents, full, value = [], "x", "x" * width
    for reset, enable, pop, word in actions:
        if enable:
            if reset:
                contents.clear()
                value = "0" * width
                if clear_full:
                    full = "0"
            else:
                value = "x" * width
                if pop and contents:
                    value = f"{contents.pop():0{width}b}"
                elif not pop and len(contents) < depth:
                    contents.append(word)
                full = str(int(len(contents) == depth))
        yield (str(int(not contents)), full, value)


def _stack_rtl(info, data, y, enable, pop, empty, full, depth, clear_full, split, fold, saturate):
    """Reuse the vacant word for a held read. Only an accepted push may overwrite it."""
    width = len(info["ports"][data]["bits"])
    reset, active = next(iter(info["resets"].items()))
    clear = reset if active else "!" + reset
    clk = f"{info['edge']} {info['clock']}"
    # The full flag can be stale after reset. In that case qualify it with
    # the next-highest occupancy bit before feeding it back into the shifter.
    n = depth - int(fold)
    top = f"vg_used[{depth-2}]"
    limit = (f"({full} & {top})" if not clear_full else full) if fold else f"vg_used[{depth-1}]"
    occupied = [f"vg_used[{i}]" for i in range(depth-1)] + [limit]
    writes = []
    lines = [_header(info, {full}), f"reg [{n-1}:0] vg_used;", "reg vg_zero, vg_read;",
             f"assign {empty} = !vg_used[0];"]
    for i, bit in enumerate(occupied):
        lines.append(f"reg [{width-1}:0] vg_word{i};")
        prev = f"{occupied[i-1]} && " if i else ""
        if fold and saturate and i == depth-1:
            # The previous bit already qualifies a possibly stale full flag.
            bit = full
        writes.append(f"    if (!({pop}) && {prev}!{bit}) vg_word{i} <= {data};")

    def select(lo, hi):
        if lo == hi:
            return f"vg_word{lo}"
        mid = (lo+hi)//2 if split else hi-1
        return f"({occupied[mid]} ? {select(mid+1, hi)} : {select(lo, mid)})"

    down = f"{{{limit}, vg_used[{n-1}:1]}}" if n > 1 else limit
    up = f"{{vg_used[{n-2}:0], 1'b1}}" if n > 1 else "1'b1"
    # Empty pops shift in another zero. Pushes need a guard even when
    # saturated, to preserve unknown occupancy before the first reset.
    pop_guard = "" if saturate == "pop" else "if (vg_used[0]) "
    lines.extend([f"assign {y} = vg_zero ? {width}'b0 : vg_read ? {select(0, depth-1)} : {width}'bx;",
                  f"always @({clk}) begin", f"  if ({enable}) begin",
                  f"    vg_zero <= {clear};", f"    vg_read <= ({pop}) && vg_used[0];",
                  f"    if ({clear}) begin", "      vg_used <= 0;"])
    if clear_full:
        lines.append(f"      {full} <= 0;")
    lines.extend([f"    end else if ({pop}) begin", f"      {pop_guard}vg_used <= {down};",
                  f"      {full} <= !vg_used[0] && {top};",
                  "    end else begin", f"      if (!{limit}) vg_used <= {up};",
                  f"      {full} <= {top};", "    end", *writes, "  end", "end", "endmodule"])
    return "\n".join(lines) + "\n"


def _storage(source, info, data, controls, y, flags, timeout, steps):
    width = len(info["ports"][data]["bits"])
    if len(info["ports"][y]["bits"]) != width or width > 128 or steps < 4:
        return []
    reset, active = next(iter(info["resets"].items()))
    cap = min(16, steps-2)
    rng = random.Random(177)
    # Overflow and underflow, reverse tag order, disabled reset, reset while full,
    # idle holds after a read, and a longer random walk distinguish protocols.
    actions = [(1, 1, 0, 0)]
    for flush in (False, True):
        actions.extend((0, 1, 0, (i+1) % (1 << width)) for i in range(cap+2))
        actions.extend([(1, 0, 0, 0), (int(flush), 1, 1, 0), (0, 0, 0, 0)])
        actions.extend((0, 1, 1, 0) for _ in range(cap+1))
    actions.extend((int(i % 47 == 0), rng.randrange(2), rng.randrange(2), rng.getrandbits(width))
                   for i in range(150))
    for (en, direction), (en_high, read_high) in product(permutations(controls), product((1, 0), repeat=2)):
        vectors = [{reset: active if clear else 1-active, en: e if en_high else 1-e,
                    direction: r if read_high else 1-r, data: val} for clear, e, r, val in actions]
        trace = _observe(source, info, vectors, timeout)
        for empty, full in permutations(flags):
            actual = [(s[empty], s[full], s[y]) for s in trace]
            for depth, clear_full in product(range(2, cap+1), (False, True)):
                if actual != list(_stack_trace(actions, depth, width, clear_full)):
                    continue
                enable = en if en_high else "!" + en
                read = direction if read_high else "!" + direction
                return [(f"occupancy/{depth}_balanced{int(balanced)}_fold{int(fold)}_{mode or 'guarded'}",
                         _stack_rtl(info, data, y, enable, read, empty, full, depth, clear_full, balanced, fold, mode))
                        for balanced, fold in product((True, False), repeat=2)
                        for mode in (None, "pop")]
    return []


def plans(source, info, module, timeout, steps):
    ports = info["ports"]
    if (not info["clock"] or len(info["resets"]) != 1 or any(
            not eda.NAME.fullmatch(n) or n.startswith("vg_") or p.get("offset") or p.get("upto")
            or p.get("signed") or p["direction"] == "inout" for n, p in ports.items())):
        return []
    groups = [[], [], [], []]
    for name, p in ports.items():
        if name != info["clock"] and name not in info["resets"]:
            groups[2 * (p["direction"] == "output") + (len(p["bits"]) == 1)].append(name)
    data, controls, results, flags = groups
    try:
        if list(map(len, groups)) == [2, 1, 1, 1]:
            return _adder(source, info, module, *groups, timeout, steps)
        if list(map(len, groups)) == [1, 2, 1, 2]:
            return _storage(source, info, data[0], controls, results[0], flags, timeout, steps)
    except (ValueError, OSError, subprocess.SubprocessError):
        # Unknown dialect, unavailable simulator, malformed trace, or a timeout.
        return []
    return []
