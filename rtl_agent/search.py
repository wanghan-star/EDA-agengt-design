"""Cost-guided local design space exploration, independent of benchmark names."""
from __future__ import annotations

import json
from itertools import permutations
import re
import tempfile
from pathlib import Path

from . import arithmetic, cones, eda, priority, proposals, protocol


def objective(m: dict, base: dict, key: str, policy: str = "area") -> tuple:
    """Minimize a relative cost; timing feasibility is enforced separately."""
    if policy == "balanced":
        cost = 0.5 * m["area"] / (base["area"] or 1) + 0.3 * m[key] / (base[key] or 1)
        return (cost, m["area"], m[key])
    return m["area"], m[key]


def parameter_guard(source: str, lowered: str, info: dict) -> str:
    """Keep the original implementation for other parameter combinations.

    Yosys emits an elaborated, fixed-width module. Only specialize a simple
    ANSI header with plain numeric defaults. Verilog selects a single branch.
    """
    if not info["params"]:
        return lowered
    top = info["top"]
    plain = eda.COMMENTS.sub(lambda m: " " * len(m[0]), source)
    decl = re.search(rf"\bmodule\s+({re.escape(top)})\s*#\s*\([^;]+\)\s*\([^;]*\)\s*;", plain, re.S)
    if not decl or not re.search(r"\binput\b", decl[0]):
        raise RuntimeError("参数化回写需要 ANSI 端口和模块头参数")
    named, cond = [], []
    for param, bits in info["params"].items():
        if not (eda.NAME.fullmatch(param) and re.fullmatch(r"[01]{1,256}", bits)
                and re.search(rf"\b{re.escape(param)}\s*=", decl[0])):
            raise RuntimeError("仅对可明确比较的数值参数启用特化")
        named.append(f".{param}({param})")
        cond.append(f"($bits({param}) == {len(bits)} && {param} == {len(bits)}'b{bits})")
    pins = ", ".join(f".{n}({n})" for n in info["ports"])
    reference, fixed = top + "_generic", top + "_mapped_rtl"
    if reference in source or fixed in source:
        raise RuntimeError("参数版辅助模块名冲突")
    original = source[:decl.start(1)] + reference + source[decl.end(1):]
    body, matches = re.subn(rf"\bmodule\s+{re.escape(top)}(?=\s*[(#])", f"module {fixed}", lowered, count=1)
    if matches != 1:
        raise RuntimeError("找不到重写后的顶层模块")
    return f"""{source[decl.start():decl.end()]}
    // Optimized elaboration. Keep the parameterized path for every other configuration.
    generate
      if ({" && ".join(cond)}) begin : optimized
        {fixed} implementation({pins});
      end else begin : original
        {reference} #({", ".join(named)}) implementation({pins});
      end
    endgenerate
endmodule

{body}

{original}
"""


def recipes(info: dict, deep: bool) -> dict[str, str]:
    """Generate alternative technology-independent Verilog. Never change the evaluator."""
    types = info["cells"]
    seq = bool(info["clock"])
    word = "proc; flatten; opt -keepdc; wreduce -keepdc; opt_share; share -aggressive; opt -full -keepdc"
    base = "synth -top " + info["top"] + " -flatten -noabc"
    passes = {"share": word}
    if types.get("$mul") or types.get("$add", 0) >= 3:
        passes["compress"] = word + "; alumacc; techmap; opt"
    if seq and (types.get("$pmux") or types.get("$eq", 0) > 2):
        passes["fsm_binary"] = "proc; flatten; opt; fsm -encoding binary; opt -full"
    passes["logic"] = base + "; abc -g simple"
    passes["aig"] = base + "; abc -g aig"
    if deep or types.get("$mux", 0) >= 4 or types.get("$pmux"):
        passes["fast"] = base + "; abc -fast -g simple"
    if deep or seq:
        passes["balance"] = base + "; abc -g simple -script +strash;balance;rewrite;refactor;balance;map"
    if deep:
        passes["gates"] = base + "; abc -g gates"
        passes["word_logic"] = word + "; techmap; opt; abc -g simple"
        if seq:
            passes["unmap"] = base + "; dffunmap; abc -g simple"
        if types.get("$mux", 0) >= 5:
            passes["onehot"] = "proc; flatten; opt; pmuxtree; opt -full; techmap; opt; abc -g gates"
    return passes


def lower(work: Path, source: str, info: dict, recipe: str, timeout: float, original: str = "") -> str:
    (work / "seed.v").write_text(source)
    eda.yosys(work, "rewrite", f"""read_verilog -sv seed.v
hierarchy -check -top {info['top']}
{recipe}
clean -purge
write_verilog -noattr -noparallelcase -simple-lhs design.v
""", timeout)
    return parameter_guard(original or source, (work / "design.v").read_text(), info)


def timing_recipes(info: dict) -> dict[str, str]:
    """Different Boolean decompositions for designs that missed one hard bound."""
    base = f"synth -top {info['top']} -flatten -noabc"
    word = "proc; flatten; opt; memory; opt; techmap; opt"
    result = {}
    for tag, frontend in (("synth", base), ("word", word)):
        for i, gates in enumerate(("cmos", "all", "cmos3", "simple,-MUX", "gates,MUX")):
            result[f"{tag}_{i}"] = f"{frontend}; abc -g {gates}"
        for i, gates in enumerate(("aig", "gates", "cmos", "all")):
            result[f"{tag}_fast_{i}"] = f"{frontend}; abc -fast -g {gates}"
        # Rebalance before and after zero-cost rewriting. No technology
        # library or delay constraint from the evaluator is modified here.
        for i, script in enumerate(("balance;rewrite;refactor;rewrite;balance",
                                    "dc2;dch;map", "balance;rewrite;balance;rewrite;map")):
            flow = script if script.endswith(";map") else script + ";map"
            result[f"{tag}_tree_{i}"] = frontend + "; abc -g all -script +strash;" + flow
    return result


def mux_shift(module: dict) -> tuple[str, str, str, str] | None:
    """Prove a structural mux network routes every word exactly like a logical shift.

    Each select assignment leaves a wiring problem. Compare bit identities, so
    the check covers every possible data word without enumerating its values.
    """
    ports = module["ports"]
    inputs = [n for n, v in ports.items() if v["direction"] == "input"]
    outputs = [n for n, v in ports.items() if v["direction"] == "output"]
    if len(inputs) != 2 or len(outputs) != 1:
        return None
    y = outputs[0]
    dest = ports[y]["bits"]
    links = {}
    for cell in module["cells"].values():
        if cell["type"] == "$scopeinfo":
            continue
        if cell["type"] != "$mux":
            return None
        pins = cell["connections"]
        for target, a, b in zip(pins["Y"], pins["A"], pins["B"]):
            links[target] = (pins["S"][0], a, b)
    for operand, ctrl in permutations(inputs):
        data, selects = ports[operand]["bits"], ports[ctrl]["bits"]
        if len(data) != len(dest) or len(data) > 256 or not 2 <= len(selects) <= 8:
            continue
        if any(sel not in selects for sel, _, _ in links.values()):
            continue
        directions = {">>": 1, "<<": -1}
        for value in range(1 << len(selects)):
            choice = {bit: (value >> index) & 1 for index, bit in enumerate(selects)}
            routed = []
            for bit in dest:
                visited = set()
                while bit in links:
                    if bit in visited:
                        return None
                    visited.add(bit)
                    sel, a, b = links[bit]
                    bit = b if choice[sel] else a
                routed.append(bit)
            for op, sign in list(directions.items()):
                indices = range(sign * value, sign * value + len(data))
                if any(bit != (data[i] if 0 <= i < len(data) else "0") for i, bit in zip(indices, routed)):
                    del directions[op]
            if not directions:
                break
        if len(directions) == 1:
            return y, operand, next(iter(directions)), ctrl
    return None


def shift_plans(source: str, info: dict, module: dict | None = None) -> list[tuple[str, str]]:
    """Explore stage orders for unsigned shifts inferred from RTL or wiring."""
    if info["params"] or info["clock"]:
        return []
    ports = info["ports"]
    match = re.search(r"\bassign\s+(\w+)\s*=\s*(\w+)\s*(>>|<<)\s*(\w+)\s*;", source)
    if match and not info["hierarchical"]:
        y, operand, op, ctrl = match.groups()
        prefix, suffix = source[:match.start()], source[match.end():]
    else:
        routing = mux_shift(module) if module else None
        if not routing:
            return []
        y, operand, op, ctrl = routing
        declarations = []
        for name, port in ports.items():
            declarations.append(f"{port['direction']} wire [{len(port['bits'])-1}:0] {name}")
        prefix = f"module {info['top']}(" + ", ".join(declarations) + ");\n    "
        suffix = "\nendmodule\n"
    if any(n not in ports or ports[n].get("signed") or ports[n].get("upto")
           or ports[n].get("offset") for n in (y, operand, ctrl)):
        return []
    width = len(ports[y]["bits"])
    size = len(ports[ctrl]["bits"])
    if len(ports[operand]["bits"]) != width or not 2 <= size <= 8:
        return []
    seq = tuple(range(size))
    plans = []
    # Bound the factorial search for wide control buses.
    orders = list(permutations(seq)) if size <= 3 else [seq, seq[::-1], seq[::2]+seq[1::2], seq[1::2]+seq[::2]]
    for index, order in enumerate(orders):
        for style in ("mux", "mask", "alternating"):
            lines = []
            prev = operand
            for k, stage in enumerate(order):
                bit = f"{ctrl}[{stage}]"
                value = f"({prev} {op} {1<<stage})"
                name = f"shift_stage_{k}"
                if style == "mask" or (style == "alternating" and k % 2 == 0):
                    expr = f"({{{width}{{{bit}}}}} & {value}) | ({{{width}{{~{bit}}}}} & {prev})"
                else:
                    expr = f"{bit} ? {value} : {prev}"
                lines.append(f"wire [{width-1}:0] {name} = {expr};")
                prev = name
            lines.append(f"assign {y} = {prev};")
            plans.append((f"shift/{style}_{index}", prefix + "\n    ".join(lines) + suffix))
    return plans


def explore(state: dict, opt, work: Path, lib: Path) -> tuple[list, list]:
    """Rank speculative candidates; only the main graph may verify and accept a result."""
    deep = opt.search == "deep"
    minimum = state["best"][opt.metric]
    baseline = state["baseline"][opt.metric]
    key = "delay_ps" if opt.metric == "mapped" else "depth"
    bound = objective(minimum, baseline, key, opt.objective)
    seen = set(state["seen"])
    seen.update(r.get("rtl_digest") for r in state["survey"])
    gold = (work / "baseline/gold.v").read_text()
    seed = state["best_rtl"]
    records, ranked = [], []
    info = state["best_info"]
    module = None
    if not state["refining"] and not info["clock"] and set(info["cells"]) - {"$scopeinfo"} == {"$mux"}:
        design = json.loads((work / "baseline/design.json").read_text())
        module = design["modules"][info["top"]]
    queue = priority.plans(seed, info) + arithmetic.plans(seed, info) + shift_plans(seed, info, module)
    queue += [(name, rtl) for name, rtl in proposals.local_plans(seed, info) if rtl]
    # Cap source-level operators separately so the synthesis recipes always get a turn.
    queue = queue[:18 if deep else 9]
    if deep and not state["refining"]:
        if info["clock"]:
            design = json.loads((work / "baseline/design.json").read_text())
            module = design["modules"][info["top"]]
            inferred = protocol.plans(seed, info, module, min(opt.tool_timeout, 10), opt.steps)
        else:
            inferred = []
        try:
            inferred.extend(cones.plans(seed, info, min(opt.tool_timeout, 12)))
        except (OSError, RuntimeError, ValueError) as exc:
            records.append({"source": "cones/normalize", "error": str(exc)[-200:]})
        for tag, body in inferred:
            try:
                queue.append((tag, parameter_guard(gold, body, info)))
            except RuntimeError as exc:
                records.append({"source": tag, "error": str(exc)[-200:]})
    transformations = recipes(info, deep)
    queue += [("yosys/" + tag, seed) for tag in transformations]
    if state["refining"]:
        parent = state["history"][-1]
        seed = (work / parent["id"] / "gate.v").read_text()
        queue = [(parent["id"] + "/" + tag, seed) for tag in ("logic", "balance", "gates", "word_logic")]
    # Re-map promising word-level variants, including near misses. A failed
    # proposal is never a reference for equivalence or for the timing limit.
    seeds = []

    def probe(label, text, recipe=None):
        entry = {"source": label}
        try:
            with tempfile.TemporaryDirectory(prefix="rtl-probe-") as tmp:
                path = Path(tmp)
                if recipe:
                    text = lower(path, text, info, recipe, min(opt.tool_timeout, 12), gold)
                digest = proposals.rtl_digest(text)
                if digest in seen:
                    return
                seen.add(digest)
                (path / "gate.v").write_text(text)
                gate = eda.inspect(path, "gate.v", info["top"], min(opt.tool_timeout, 12))
                eda.check_interface(state["info"], gate)
                m = eda.measure(path, "gate.v", gate, lib, min(opt.tool_timeout, 15),
                                opt.driver, opt.load, mapped_only=opt.metric == "mapped")[opt.metric]
                entry.update(metrics=m, rtl_digest=digest)
                score = objective(m, baseline, key, opt.objective)
                feasible = m[key] <= state["limit"] and (opt.max_depth is None or m["depth"] <= opt.max_depth)
                entry["timing_met"] = feasible
                if deep and not recipe and m["area"] <= minimum["area"] * 1.03 and m[key] <= 1.12 * state["limit"]:
                    seeds.append((score, label, text))
                if feasible and m["area"] < baseline["area"] and score < bound:
                    ranked.append((score, label, text, entry))
        except (OSError, ValueError, RuntimeError) as exc:
            entry["error"] = str(exc)[-200:]
        records.append(entry)
    for label, text in queue:
        probe(label, text, transformations.get(label.split("/", 1)[1]) if label.startswith(("yosys/", "try_")) else None)
    for _, parent, text in sorted(seeds)[:2]:
        for tag in ("logic", "gates", "balance"):
            probe(parent + "+" + tag, text, transformations[tag])
    if deep:
        # Rebalance the best area-saving near miss separately. The first
        # technology mapping can hide a viable feedback or carry rewrite.
        misses = {r["source"] for r in records if not r.get("timing_met")}
        close = [item for item in seeds if item[1] in misses]
        if close:
            _, parent, text = min(close)
            for tag, recipe in timing_recipes(info).items():
                if tag.startswith("word_fast_"):
                    probe(parent + "+" + tag, text, recipe)
    if deep and not state["refining"] and not ranked and state["winner"] == "baseline":
        # No feasible candidate. Focus a second pass on the tradeoff between
        # delay and area. Stop after two feasible choices to bound runtime.
        for tag, recipe in timing_recipes(info).items():
            probe("timing/" + tag, seed, recipe)
            if len(ranked) >= 2:
                break
    chosen = []
    for _, label, text, entry in sorted(ranked, key=lambda row: row[0])[:5 if deep else 3]:
        entry["shortlisted"] = True
        chosen.append((label, text))
    (work / "survey.json").write_text(json.dumps(records, ensure_ascii=False, indent=2))
    return chosen, records
