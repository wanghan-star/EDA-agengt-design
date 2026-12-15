"""Propose local datapath changes in the input or a normalized Yosys word netlist."""
from __future__ import annotations

import json
import re
import tempfile
from collections import Counter
from pathlib import Path

from . import arithmetic, eda


def _range_qualifier(source, tree):
    """Compress dense unsigned case labels with a single X default."""
    def number(text):
        m = re.fullmatch(r"(\d+)'([bdh])([0-9a-fA-F]+)", text)
        if not m or int(m[1]) > 32:
            return None
        try:
            return int(m[3], {"h": 16, "b": 2, "d": 10}[m[2]]) % (1 << int(m[1]))
        except ValueError:
            return None

    names = dict(re.findall(r"\blocalparam\s+(\w+)\s*=\s*(\S+?)\s*;", source))
    inner = re.compile(r"\bcase\s*\(\s*(\w+)\s*\)((?:(?!\b(?:case|endcase)\b).)*)\bendcase\b", re.S)
    while match := inner.search(tree):
        keys = set()
        default = False
        for branch in match[2].split(";"):
            if not branch.strip():
                continue
            item = re.fullmatch(r"\s*([\w',\s]+):\s*vg_defined = ([01])", branch)
            if not item:
                return ""
            if item[1].strip() == "default" and item[2] == "0":
                default = True
                continue
            if item[2] != "1":
                return ""
            for label in item[1].split(","):
                token = label.strip()
                val = number(names.get(token, token))
                if val is None:
                    return ""
                keys.add(val)
        if match[0] == tree:
            if default and keys and max(keys)+1 == len(keys):
                bits = max(1, max(keys).bit_length())
                return f"wire vg_defined = {match[1]} <= {bits}'d{max(keys)};"
            break
        # Only coalesce a nested case if it enumerates all selector values.
        if default or "default" in match[2]:
            return ""
        selector = match[1]
        width = re.search(rf"\[(\d+):0\]\s*{selector}\b", source)
        if not width or int(width[1]) > 8 or len(keys) != 2 << int(width[1]):
            return ""
        tree = tree[:match.start()] + "vg_defined = 1;" + tree[match.end():]
    return ""


def _defined_case(source, en):
    """Duplicate only the decision tree of a combinational case driving en.

    Masking on the (possibly X) result itself is unsound. A separate known
    bit tracks whether a concrete input selected an explicitly unknown arm.
    """
    clean = eda.COMMENTS.sub(" ", source)
    for block in re.finditer(r"\balways\s*@\s*(?:\(\s*\*\s*\)|\*)\s*(?:begin\s+)?(?=case\b)", clean):
        nested = 0
        for token in re.finditer(r"\b(case|endcase)\b", clean[block.end():]):
            nested += 1 if token[0] == "case" else -1
            if nested:
                continue
            tree = clean[block.end():block.end()+token.end()]

            def replace(m):
                if m[1] != en:
                    return m[0]
                return "vg_defined = " + ("0;" if re.fullmatch(r"(?:1'?[bh]|')?[xX]", m[2].strip()) else "1;")
            body = re.sub(r"\b(\w+)\s*=(?!=)\s*([^;]+);", replace, tree)
            if "vg_defined = 0;" in body and not re.search(r"\b(?!vg_defined\b)\w+\s*=(?!=)", body):
                compact = _range_qualifier(clean, body)
                return compact or "reg vg_defined;\nalways @* begin\n  vg_defined = 0;\n  " + body + "\nend"
            break
    return ""


def _increments(source, info):
    """Group carry propagation at adjustable boundaries. Keep a four-state enable."""
    widths = info["signals"]
    plain = eda.COMMENTS.sub(lambda m: " " * len(m[0]), source)
    for match in re.finditer(r"\bassign\s+(\w+)\s*=\s*(\w+)\s*\+\s*(\w+)\s*;", plain):
        y, a, en = match.groups()
        if widths.get(a) == 1:
            a, en = en, a
        w = widths.get(a, 0)
        if not (4 <= w <= 256 and widths.get(y) == w and widths.get(en) == 1):
            continue
        known = _defined_case(source, en)
        for block in (*range(1, 17), 20, 24, 32):
            if block >= w:
                break
            lines = [f"wire [{w-1}:0] vg_inc;"]
            for lo in range(0, w, block):
                part = f"[{min(w, lo+block)-1}:{lo}]"
                cin = f"({en} & (&{a}[{lo-1}:0]))" if lo else en
                if known and lo:
                    cin = f"(vg_defined ? {cin} : 1'bx)"
                lines.append(f"assign vg_inc{part} = {a}{part} + {cin};")
            # A Verilog '+' with X on the increment input makes the entire
            # result unknown, including groups that would have killed carry.
            if known:
                lines.append(known)
            lines.append(f"assign {y} = vg_inc;")
            yield f"increment/groups_{block}", source[:match.start()] + "\n".join(lines) + source[match.end():]
        return


def _span(signal, sizes):
    m = re.fullmatch(r"(\w+)\[(\d+):0\]", signal)
    return int(m[2])+1 if m else sizes.get(signal, 0)


def _alu(text, eq, sizes):
    """Fuse a sum/difference mux. Test sum-zero independently of upper carry."""
    for dst, expr in eq.items():
        mux = re.fullmatch(r"(\w+) \? (\S+) : (\S+)", expr)
        if not mux:
            continue
        sel, left, right = mux.groups()
        for sub, add, flag in ((left, right, sel), (right, left, "!"+sel)):
            diff = re.fullmatch(r"(\S+) - (\S+)", eq.get(sub, ""))
            if not diff:
                continue
            x, y = diff.groups()
            if eq.get(add) not in (x+" + "+y, y+" + "+x):
                continue
            w = _span(dst, sizes)
            if not 4 <= w <= 256 or any(_span(t, sizes) != w for t in (x, y, add, sub)):
                continue
            # Use a guard bit to inject the carry without a second serial adder.
            alu = f"(({{{x}, 1'b1}} + {{({y} ^ {{{w}{{{flag}}}}}), {flag}}}) >> 1)"
            fused = text.replace(f"assign {dst} = {expr};", f"assign {dst} = {alu};")
            yield "alu/shared", fused
            if "! "+add not in eq.values():
                continue
            # If low sum bits are zero, carry out of each position is a|b.
            # A nonzero high bit is therefore detected by XOR with shifted
            # OR. Sweep cuts between the serial and parallel predicates.
            ax, by = x.split("[")[0], y.split("[")[0]
            # Split the lower result and carry generation from the shared
            # upper path. Start near the most significant power-of-two cuts.
            stride = max(1, (w+1)//8)
            groups = range(2*stride, w, stride)
            for cut in [0, *range(stride*3, w, stride), w]:
                terms = []
                if cut:
                    terms.append(f"vg_value[{cut-1}:0]")
                if cut < w:
                    pos = f"[{w-1}:{cut}]"
                    if cut:
                        prev = f"[{w-2}:{cut-1}]"
                        cy = f"({ax}{prev} | {by}{prev})"
                    else:
                        cy = f"(({x} | {y}) << 1)"
                    terms.append(f"({ax}{pos} ^ {by}{pos} ^ {cy})")
                test = "!{" + ", ".join(terms) + "}"
                decl = f"wire [{w-1}:0] vg_value = {alu};\n  assign {dst} = vg_value;"
                s = text.replace(f"assign {dst} = {expr};", decl)
                # The sum-zero observer may also be active on subtraction.
                # These are hypotheses; the SAT miter rejects such cuts.
                s = s.replace(f"= ! {add};", f"= {test};")
                if cut in (0, w):
                    yield f"alu/zero_cut_{cut}", s
                for k in groups:
                    if k < cut-stride or k < w//2:
                        continue
                    a, b = f"{ax}[{k-1}:0]", f"{by}[{k-1}:0]"
                    hi = f"[{w-1}:{k}]"
                    low_diff = f"{{({a}>={b}),({a}-{b})}}"
                    low_add = f"({{1'b0,{a}}} + {{1'b0,{b}}})"
                    data = f"({flag} ? ~{by}{hi} : {by}{hi})"
                    split = f"""wire [{w-1}:0] vg_value;
  wire vg_ci;
  assign {{vg_ci,vg_value[{k-1}:0]}} = ({flag} ? {low_diff} : {low_add});
  assign vg_value{hi} = ({{{ax}{hi},vg_ci}} + {{{data},1'b1}}) >> 1;"""
                    candidate = s.replace(f"wire [{w-1}:0] vg_value = {alu};", split)
                    yield f"alu/parallel_{k}_zero_{cut}", candidate
            return


def _repeated_rhs(text, eq, sizes):
    """Hoist a repeated unsigned subtrahend, varying where the shared path starts."""
    pattern = re.compile(r"(.+) - (?:\{ 1'h0, (\w+) \}|(\w+))")
    rows = []
    for dst, expr in eq.items():
        if match := pattern.fullmatch(expr):
            x, extended, word = match.groups()
            b = extended or word
            w = sizes.get(b, 0)
            if 2 <= w <= 128 and sizes.get(dst) in (w, w+1):
                rows.append((dst, x, b))
    for b, count in Counter(row[2] for row in rows).most_common(2):
        if count < 2:
            continue
        terms = [(dst, x) for dst, x, key in rows if key == b]
        width = sizes[b]
        decl = f"wire [{width}:0] vg_minus = -{{1'b0, {b}}};\n  "
        # A late shared prefix can dominate a recurrence. Keep some operations
        # independent, or switch the final stages back to native subtraction.
        for start, stop in [(0, count), (1, count), (0, count-1), (1, count-1),
                            (2, count), (0, count-2), (2, count-1), (1, count-2)]:
            if stop-start < 2:
                continue
            for reverse in (False, True):
                s = text.replace("assign ", decl+"assign ", 1)
                for dst, x in terms[start:stop]:
                    val = "vg_minus + " + x if reverse else x + " + vg_minus"
                    s = s.replace(f"assign {dst} = {eq[dst]};", f"assign {dst} = {val};")
                yield f"hoist/{b}_{start}_{stop}_{int(reverse)}", s


def _feedback(text, eq, sizes):
    """Absorb enable logic and move an accumulator's load before its adder."""
    simple = text
    pairs = {}
    for dst, rhs in eq.items():
        if match := re.fullmatch(r"(\w+) && (\w+)", rhs):
            pairs[dst] = match.groups()
    for dst, expr in eq.items():
        disj = re.fullmatch(r"\| \{ (\w+), (\w+) \}", expr)
        if not disj:
            continue
        a, b = disj.groups()
        for en, term in ((a, b), (b, a)):
            if en in pairs.get(term, ()):
                simple = simple.replace(f"assign {dst} = {expr};", f"assign {dst} = {en};")
    # Drop explicit terminal clear when the enabled increment already
    # wraps modulo the register width.
    for dst, rhs in eq.items():
        clear = re.fullmatch(r"(\w+) \? (\d+)'h0+ : (\w+)\[(\d+):0\]", rhs)
        if not clear or clear[1] not in pairs or int(clear[2]) != int(clear[4])+1:
            continue
        _, pred = pairs[clear[1]]
        test = re.fullmatch(r"(\w+) == (\d+)'h([a-f0-9]+)", eq.get(pred, ""))
        w = int(clear[2])
        if not test or not 1 <= w <= 256 or int(test[3], 16) != (1 << w)-1 or sizes.get(test[1]) != w:
            continue
        if re.fullmatch(rf"{test[1]} \+ \d+'[dh]1", eq.get(clear[3], "")):
            simple = simple.replace(f"assign {dst} = {rhs};", f"assign {dst} = {clear[3]}[{w-1}:0];")
    for dst, rhs in eq.items():
        mux = re.fullmatch(r"(\w+) \? (\S+(?:, \w+ \})?) : (\S+)", rhs.replace("{ ", "{"))
        if not mux:
            continue
        sel, load, val = mux.groups()
        if sel not in pairs:
            continue
        en, condition = pairs[sel]
        add = re.fullmatch(r"(\w+) \+ (\w+)", eq.get(val, ""))
        if not add:
            continue
        acc, x = add.groups()
        if load != x and not re.fullmatch(r"\{\d+'h0+, "+re.escape(x)+r" \}", load):
            continue
        update = re.search(rf"if \((\w+)\) {acc} <= {dst};", text)
        if not update:
            continue
        w = sizes.get(acc, 0)
        if not 2 <= w <= 256:
            continue
        # Once a write is enabled, its select need not include the enable again.
        if f"assign {update[1]} = {en};" in simple:
            direct = simple.replace(f"assign {dst} = {sel} ?", f"assign {dst} = {condition} ?")
            yield "feedback/bypass", direct
        for pred in (sel, condition):
            options = [f"({pred} ? {w}'b0 : {acc}) + {x}",
                       f"{x} + ({pred} ? {w}'b0 : {acc})",
                       f"({acc} & {{{w}{{!{pred}}}}}) + {x}"]
            for i, val in enumerate(options):
                new = simple.replace(f"assign {dst} = {rhs};", f"assign {dst} = {val};")
                yield f"feedback/{pred}_{i}", new


def plans(source, info, timeout):
    ops = info["cells"]
    if not (ops.get("$add") or ops.get("$sub")) or "vg_" in source:
        return []
    candidates = []
    if not info["hierarchical"]:
        candidates.extend(_increments(source, info))
    if not (ops.get("$sub") or info["clock"]):
        return candidates
    with tempfile.TemporaryDirectory(prefix="rtl-cones-") as tmp:
        path = Path(tmp)
        (path / "seed.v").write_text(source)
        eda.yosys(path, "cones", f"""read_verilog -sv seed.v
hierarchy -check -top {info['top']}
proc
flatten
opt -full -keepdc
write_json net.json
write_verilog -noattr -noparallelcase -simple-lhs words.v
""", timeout)
        net = json.loads((path / "net.json").read_text())["modules"][info["top"]]
        text = (path / "words.v").read_text()
    eq = dict(re.findall(r"^  assign (\S+) = (.+);$", text, re.M))
    sizes = {name: len(sig["bits"]) for name, sig in net["netnames"].items()}
    for msb, name in re.findall(r"(?:wire|reg) \[(\d+):0\] (\w+);", text):
        sizes[name] = int(msb) + 1
    candidates.extend(_alu(text, eq, sizes))
    candidates.extend(_repeated_rhs(text, eq, sizes))
    if info["clock"]:
        candidates.extend(_phases(source, info))
        candidates.extend(_feedback(text, eq, sizes))
    return candidates[:48]


def _negate_high(text):
    """Separate the top bit of a padded negate from its low word."""
    pattern = re.compile(
        r"(\([^;?]+\))\s*\?\s*\{\s*1'b1\s*,\s*(\w+)\s*\}\s*:\s*"
        r"~\s*\{\s*1'b0\s*,\s*\2\s*\}\s*\+\s*1'b1"
    )

    def split(m):
        pred, word = m.groups()
        return f"{{(({pred}) | (|{word})), ({pred} ? {word} : -{word})}}"
    return pattern.sub(split, text)


def _phases(source, info):
    """Derive a one-based iteration counter's terminal phase from busy and wrap."""
    plain = eda.COMMENTS.sub(lambda m: " " * len(m[0]), source)
    pattern = (r"\belse\s+if\s*\(\s*(\w+)\s*\)\s*begin\s+"
               r"if\s*\(\s*(\w+)\s*\[\s*(\d+)\s*\]\s*\)\s*begin")
    for match in re.finditer(pattern, plain):
        busy, cnt, high = match.groups()
        width = info["signals"].get(cnt)
        if (not width or not 2 <= width <= 16 or int(high) != width-1
                or info["signals"].get(busy) != 1 or cnt in info["ports"]):
            continue
        assignments = re.findall(rf"\b{cnt}\s*<=\s*([^;]+);", plain)
        terms = {re.sub(r"\s+|(?:\d+)?'[bdh]0*(?=[01]\b)", "", a) for a in assignments}
        if terms != {"0", "1", cnt+"+1"}:
            continue
        # Folding is valid only if the busy bit is set on entry to the
        # counting phase and cleared on the same transitions as the count.
        write = rf"\b(?:{busy}|{cnt})\s*<="
        constant = r"(?:(?:\d+)?'[bdh]0*)?"
        pair = (rf"\b{cnt}\s*<=\s*{constant}([01])\s*;\s*"
                rf"{busy}\s*<=\s*{constant}\1\s*;")
        paired = re.findall(pair, plain)
        if (set(paired) != {"0", "1"} or len(paired) != len(assignments)-1
                or len(re.findall(write, plain)) != 2*len(paired)+1):
            continue
        # Require a matching clear in the terminal branch. A similar-looking
        # counter may intentionally hold its busy bit high past wrap.
        clear = re.match(r"\s*" + pair, plain[match.end():])
        if not clear or clear[1] != "0":
            continue
        for label, text in [("word", source), *arithmetic.plans(source, info)[:6]]:
            bit = rf"\b{cnt}\s*\[\s*{high}\s*\]"
            low = f"{cnt}[{width-2}:0]"
            for tag, terminal in (("zero", f"({busy} && !{low})"), ("reduce", f"(!(|{low}) & {busy})")):
                folded = re.sub(bit, terminal, text)
                yield f"phase/{label}_{tag}", folded
                split = _negate_high(folded)
                if split != folded:
                    yield f"phase/{label}_{tag}_extended", split
        return
