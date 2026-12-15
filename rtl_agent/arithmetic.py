"""Word-level candidate generation for single-module and hierarchical RTL.

Only match whole assignment expressions. Every proposed implementation still goes
through the normal simulation, formal proof and library mapping gates.
"""
from __future__ import annotations

import re

from .eda import COMMENTS

_ID = r"[A-Za-z_]\w*"
_ASSIGN = re.compile(rf"\b(?P<dst>{_ID})\s*(?:<=|=(?!=))\s*(?P<rhs>[^;]{{1,320}});")
_IF_ALU = re.compile(
    rf"\bif\s*\(\s*(?P<sel>{_ID})\s*\)\s*(?P<dst>{_ID})\s*(?P<op><=|=)\s*"
    rf"(?P<a>{_ID})\s*(?P<left>[+-])\s*(?P<b>{_ID})\s*;\s*else\s+"
    rf"(?P=dst)\s*(?P=op)\s*(?P=a)\s*(?P<right>[+-])\s*(?P=b)\s*;"
)
_CONST = r"(?:\d{1,3}'[dDhHbB])?[\da-fA-F_]{1,32}"
_ONE = r"(?:\d+'[dhb])?0*1"
_ZERO = r"(?:'0|(?:\d+'[dDhHbB])?0+|\{[\w$()+\-]+\{1'b0\}\})"
_SUBTRACT = re.compile(
    rf"\b(?P<dst>{_ID})\s*(?:<=|=)\s*\(?(?P<op>\s*(?P<x>{_ID})\s*-\s*(?P<y>{_ID}))\s*\)?\s*;"
)
_COMPARE = re.compile(
    rf"(?:(?<=\()|(?<==)|(?<=\?)|(?<=:)|(?<=&&)|(?<=\|\|))\s*"
    rf"(?P<cmp>(?P<a>{_ID})\s*(?P<rel><=|>=|<|>)\s*(?P<b>{_ID}))(?=\s*(?:\)|\?|;|&&|\|\|))"
)
_ADD_WIDE = re.compile(
    rf"\b(?P<dst>{_ID})\s*(?:<=|=)\s*(?P<op>"
    rf"(?:\{{\s*1'b0\s*,\s*(?P<x>{_ID})\s*\}}\s*\+\s*\{{\s*1'b0\s*,\s*(?P<y>{_ID})\s*\}}"
    rf"|(?P<left>{_ID})\s*\+\s*(?P<right>{_ID})))\s*;"
)


def _unparen(s: str) -> str:
    while s.startswith("(") and s.endswith(")"):
        depth = 0
        for i, char in enumerate(s):
            depth += (char == "(") - (char == ")")
            if depth == 0:
                break
        if depth or i != len(s) - 1:
            break
        s = s[1:-1]
    return s


def _constant(s: str) -> int | None:
    """Positive unsized decimal or an unsigned Verilog literal, with truncation."""
    s = s.replace("_", "").lower()
    if "'" not in s:
        return int(s) if s.isdecimal() else None
    size, literal = s.split("'")
    try:
        return int(literal[1:], {"b": 2, "d": 10, "h": 16}[literal[0]]) % (1 << int(size))
    except ValueError:
        return None


def _csd(x: str, value: int) -> str | None:
    # Nonadjacent signed digits turn runs of ones into two shifted terms.
    if not 2 < value < 2**31:
        return None
    terms = []
    pos = 0
    while value:
        if value & 1:
            digit = 2 - value % 4
            terms.append((digit, f"({x} << {pos})" if pos else x))
            value -= digit
        value >>= 1
        pos += 1
    if len(terms) > 4:
        return None
    expr = terms.pop()[1]  # Most significant nonzero digit is always +1.
    for sign, term in reversed(terms):
        expr += (" + " if sign > 0 else " - ") + term
    return expr


def _avoid_shadowing(body: str, fn: str, dst: str) -> str:
    # A user port named "sum", "a", or "carry" must never bind to a
    # function-local variable. Keep $bits calls intact for elaboration.
    names = r"\b(?:a|b|cin|en|ax|bx|carry|sum|i)\b"
    return re.sub(r"\$bits\(\w+\)|" + names,
                  lambda m: m[0] if m[0] != dst else fn + "_" + dst, body)


def _sized_net(width_source: str, suffix: str) -> str:
    """Keep a parameterized $bits declaration after its reference in lexical order.

    Icarus can elaborate a net's packed dimension before computing the width
    of a later-sorted net, yielding zero for $bits. Prefixing with the exact
    referenced identifier keeps the order independent of user naming.
    """
    return f"{width_source}__{suffix}"


def _prefix(fn: str, dst: str, inc: bool) -> str:
    """For -x keep all bits through its first one. For +1 flip through its first zero."""
    first = "a[0] ^ en" if inc else "a[0]"
    shifted = f"({'~' if inc else ''}a << ($bits({dst})-i))"
    # A left shift leaves zero-filled low bits, so use OR of inverted data for +1.
    test = f"!(|{shifted})" if inc else f"(|{shifted})"
    body = f"""
    function automatic [$bits({dst})-1:0] {fn}(input [$bits({dst})-1:0] a, input en);
        integer i;
        begin
            {fn}[0] = {first};
            for (i = 1; i < $bits({dst}); i = i+1)
                {fn}[i] = a[i] ^ (en & {test});
        end
    endfunction
"""
    return _avoid_shadowing(body, fn, dst)


def _chunks(fn: str, dst: str, n: int) -> str:
    """Add the low groups serially. Zero-padding handles non-multiple widths."""
    body = f"""
    function automatic [$bits({dst})-1:0] {fn}(
        input [$bits({dst})-1:0] a, input [$bits({dst})-1:0] b, input cin);
        integer i;
        reg [$bits({dst})+{n}-1:0] ax, bx, sum;
        reg carry;
        begin
            ax = a;
            bx = b;
            sum = 0;
            carry = cin;
            for (i = 0; i < $bits({dst}); i = i+{n})
                {{carry, sum[i +: {n}]}} = ax[i +: {n}] + bx[i +: {n}] + carry;
            {fn} = sum[$bits({dst})-1:0];
        end
    endfunction
"""
    return _avoid_shadowing(body, fn, dst)


def _variants(dst, rhs, widths, fn, signed):
    """Yield (strategy, new RHS, optional local declaration)."""
    def known(*args):
        return all(a in widths for a in args)

    if rhs.count("?") == 1:
        cond, rest = rhs.split("?")
        if rest.count(":") != 1 or not cond:
            return
        left, right = map(_unparen, rest.split(":"))
        for a, b, invert in ((left, right, False), (right, left, True)):
            flag = f"!({cond})" if invert else f"(|({cond}))"
            if known(b) and (a in (f"-{b}", f"-({b})") or re.fullmatch(rf"~{b}\+{_ONE}", a)):
                yield "neg_prefix", f"{fn}({b}, {flag})", _prefix(fn, dst, False)
                yield "neg_xor", f"({b} ^ {{$bits({dst}){{{flag}}}}}) + {flag}", ""
            if known(b) and re.fullmatch(rf"{b}\+{_ONE}", a):
                yield "conditional_inc", f"{b} + {flag}", ""
                yield "increment", f"{fn}({b}, {flag})", _prefix(fn, dst, True)
            pair = re.fullmatch(rf"({_ID})-({_ID})", a)
            if not pair or not known(*pair.groups()):
                continue
            x, y = pair.groups()
            if b in (f"{x}+{y}", f"{y}+{x}"):
                operand = f"({y} ^ {{$bits({dst}){{{flag}}}}})"
                for n in (4, 2):
                    if n < widths[dst]:
                        yield f"addsub{n}", f"{fn}({x}, {operand}, {flag})", _chunks(fn, dst, n)
                yield "addsub", f"{x} + {operand} + {flag}", ""
            if b == f"{y}-{x}" and not invert:
                yield "swapdiff", f"({flag} ? {x} : {y}) - ({flag} ? {y} : {x})", ""
            if widths[x] == widths[y] == widths[dst] and not {x, y} & signed:
                cmp = _unparen(cond)
                less = cmp in (f"{x}<{y}", f"{y}>{x}")
                ge = cmp in (f"{x}>={y}", f"{y}<={x}")
                keep_difference = (ge and not invert) or (less and invert)
                # For zero-clipping, equal operands produce zero in both
                # branches, so > and >= can share the same no-borrow test.
                zero = bool(re.fullmatch(_ZERO, b))
                if zero:
                    keep_difference |= (cmp in (f"{x}>{y}", f"{y}<{x}") and not invert)
                    keep_difference |= (cmp in (f"{x}<={y}", f"{y}>={x}") and invert)
                if keep_difference and (b in (x, y) or zero):
                    diff = _sized_net(x, fn)
                    decl = f"\n    wire [$bits({x}):0] {diff} = {{1'b0,{x}}} - {{1'b0,{y}}};\n"
                    sign = f"{diff}[$bits({x})]"
                    low = f"{diff}[$bits({x})-1:0]"
                    yield "borrow", f"{sign} ? {b} : {low}", decl
                    if zero:
                        clamp = f"{low} & {{$bits({x}){{~{sign}}}}}"
                        chunk = f"\n    wire [$bits({x}):0] {diff};\n"
                        chunk += _chunks(fn, diff, 2)
                        chunk += f"    assign {diff} = {fn}({x}, ~{{1'b0,{y}}}, 1'b1);\n"
                        yield "clamp2", clamp, chunk
        return
    mul = re.fullmatch(rf"({_ID})\*({_CONST})", rhs)
    rev = re.fullmatch(rf"({_CONST})\*({_ID})", rhs)
    if mul or rev:
        x, lit = mul.groups() if mul else rev.groups()[::-1]
        value = _constant(lit)
        if known(x) and value and (expr := _csd(x, value)):
            yield "constant", expr, ""
        return
    if re.fullmatch(rf"-{_ID}", rhs) and known(rhs[1:]):
        yield "neg_prefix", f"{fn}({rhs[1:]}, 1'b1)", _prefix(fn, dst, False)
    terms = rhs.split("+")
    if (3 <= len(terms) <= 8 and known(*terms)
            and min(widths[t] for t in terms) > 1):
        # Carry-save compression avoids an intermediate carry-propagate adder.
        # Size both words to the destination so the last carry is not lost
        # when a wide result is requested, even with unequal input widths.
        decl = ""
        queue = terms[:]
        stage = 0
        while len(queue) > 2:
            x, y, z = queue[:3]
            s = _sized_net(dst, f"{fn}_sum{stage}")
            c = _sized_net(dst, f"{fn}_carry{stage}")
            decl += (f"\n    wire [$bits({dst})-1:0] {s} = {x} ^ {y} ^ {z};\n"
                     f"    wire [$bits({dst})-1:0] {c} = "
                     f"(({x} & {y}) | (({x} ^ {y}) & {z})) << 1;\n")
            queue = queue[3:] + [s, c]
            stage += 1
        yield "compress", f"{queue[0]} + {queue[1]}", decl
        for n in (4, 2):
            yield f"chunk_csa{n}", f"{fn}({queue[0]}, {queue[1]}, 1'b0)", decl + _chunks(fn, dst, n)
        return
    inc = re.fullmatch(rf"({_ID})\+({_ONE}|{_ID})", rhs)
    if inc:
        x, en = inc.groups()
        if known(x) and (re.fullmatch(_ONE, en) or widths.get(en) == 1):
            yield "increment", f"{fn}({x}, {en})", _prefix(fn, dst, True)
            return
    sub = re.fullmatch(rf"({_ID})-({_ID})", rhs)
    if sub and 5 <= widths[dst] <= 128 and known(*sub.groups()):
        x, y = sub.groups()
        if widths[y] == widths[dst]:
            for n in (4, 2):
                yield f"diff{n}", f"{fn}({x}, ~{y}, 1'b1)", _chunks(fn, dst, n)
    add = re.fullmatch(rf"({_ID})\+({_ID})(?:\+({_ID}))?", rhs)
    if add and 6 <= widths[dst] <= 128:
        x, y, carry = add.groups()
        if known(x, y) and (not carry or widths.get(carry) == 1):
            for n in (4, 2, 8):
                if n < widths[dst]:
                    cin = carry or "1'b0"
                    yield f"chunk{n}", f"{fn}({x}, {y}, {cin})", _chunks(fn, dst, n)


def _boundaries(text, body, end, widths, signed, groups):
    """Share subtractors with unsigned predicates across statement boundaries.

    A strict comparison in the opposite direction needs a separate equality
    term. In priority chains both equality and ordering are observable.
    """
    pairs = {}
    for sub in _SUBTRACT.finditer(text, body, end):
        x, y, dst = sub["x"], sub["y"], sub["dst"]
        width = widths.get(x, 0)
        if (3 <= width <= 128 and x != y and not {x, y} & signed
                and widths.get(y) == widths.get(dst) == width):
            pairs.setdefault((x, y), []).append(sub)
    if not pairs:
        return set()
    joined, independent, simple = [], [], []
    # Compare nodes are assigned to at most one arithmetic producer.
    predicates = {}
    for cmp in _COMPARE.finditer(text, body, end):
        a, b, rel = cmp["a"], cmp["b"], cmp["rel"]
        x, y = (a, b) if rel in ("<", ">=") else (b, a)
        key = (x, y) if (x, y) in pairs else (y, x)
        if key in pairs:
            predicates.setdefault(key, []).append((cmp, x == key[0], rel in ("<", ">")))
    for i, ((x, y), subs) in enumerate(pairs.items()):
        if (x, y) not in predicates:
            continue
        fn = f"rtlopt_cmp_{i}"
        d = _sized_net(x, fn + "_d")
        if fn in text:
            continue
        for changes, chunk, share in [(joined, True, True), (independent, True, False),
                                      (simple, False, True)]:
            decl = f"\n    wire [$bits({x}):0] {d};\n"
            if chunk:
                decl += _chunks(fn, d, 2)
                term = f"{fn}({x}, ~{{1'b0,{y}}}, 1'b1)"
            else:
                term = f"{{1'b0,{x}}} - {{1'b0,{y}}}"
            decl += f"    assign {d} = {term};\n"
            for sub in subs:
                changes.append((*sub.span("op"), f"{d}[$bits({x})-1:0]", decl))
                decl = ""
            if share:
                borrow = f"{d}[$bits({x})]"
                for cmp, same, strict in predicates[x, y]:
                    if same:
                        cond = borrow if strict else "!" + borrow
                    elif strict:
                        cond = f"(!{borrow} && ({x} != {y}))"
                    else:
                        cond = f"({borrow} || ({x} == {y}))"
                    changes.append((*cmp.span("cmp"), cond, ""))
    if not simple:
        return set()
    # Saturating accumulators often use both a carry-producing add and a
    # comparison with the difference. Explore their carry structures jointly.
    covered = set()
    for n in (6, 4):
        chunks = []
        for i, add in enumerate(_ADD_WIDE.finditer(text, body, end)):
            a, b = add["x"] or add["left"], add["y"] or add["right"]
            dst = add["dst"]
            if (a, b) not in predicates and (b, a) not in predicates:
                continue
            if widths.get(dst) != widths[a] + 1:
                continue
            fn = f"rtlopt_wide_{i}"
            if fn not in text:
                chunks.append((*add.span("op"), f"{fn}({a}, {b}, 1'b0)", _chunks(fn, dst, n)))
                covered.add(i)
        if chunks:
            groups[f"sat{n}"] = simple + chunks
    groups["borrow_chain"] = joined
    groups["parallel_diff"] = independent
    groups["borrow_word"] = simple
    return covered


def plans(source: str, info: dict) -> list[tuple[str, str]]:
    """Group rewrites by family and preserve the original parameterized interfaces."""
    text = COMMENTS.sub(lambda m: " " * len(m[0]), source)
    module = re.search(rf"\bmodule\s+{re.escape(info['top'])}\b", text)
    if not module:
        return []
    boundary = re.search(r"\bendmodule\b", text[module.end():])
    if boundary is None:
        return []
    end = module.end() + boundary.start()
    widths = dict(info.get("signals", {}))
    widths.update({k: len(v["bits"]) for k, v in info["ports"].items()})
    groups = {}
    body = text.find(";", module.end(), end) + 1
    signed = {k for k, v in info["ports"].items() if v.get("signed")}
    covered = _boundaries(text, body, end, widths, signed, groups)
    for i, add in enumerate(_ADD_WIDE.finditer(text, body, end)):
        dst, x, y = add["dst"], add["x"], add["y"]
        # Bare adds are already handled by _variants. This path is
        # specifically for zero-padded operands of a widened adder.
        if i in covered or not x or not 4 <= widths.get(x, 0) <= 128 or widths.get(y) != widths[x]:
            continue
        fn = f"rtlopt_wide_{i}"
        if fn in text or widths.get(dst) != widths[x] + 1:
            continue
        for n in (2, 4, 6):
            call = f"{fn}({x}, {y}, 1'b0)"
            groups.setdefault(f"wide{n}", []).append((*add.span("op"), call, _chunks(fn, dst, n)))
    for i, m in enumerate(_IF_ALU.finditer(text, body, end)):
        dst, sel = m["dst"], m["sel"]
        if (m["left"] == m["right"] or widths.get(sel) != 1
                or not 2 <= widths.get(dst, 0) <= 256):
            continue
        fn = f"rtlopt_ifalu_{i}"
        if fn in text:
            continue
        # Procedural if with unknown select takes the else branch. Case
        # equality preserves that behavior in a four-state simulation.
        x, y = m["a"], m["b"]
        rhs = f"({sel}===1'b1)?{x}{m['left']}{y}:{x}{m['right']}{y}"
        for key, expr, declaration in _variants(dst, rhs, widths, fn, signed):
            body_text = f"{dst} {m['op']} {expr};"
            groups.setdefault(key, []).append((m.start(), m.end(), body_text, declaration))
    for i, m in enumerate(_ASSIGN.finditer(text, body, end)):
        dst = m["dst"]
        width = widths.get(dst, 0)
        if not 2 <= width <= 256:
            continue
        rhs = _unparen(re.sub(r"\s+", "", m["rhs"]))
        fn = f"rtlopt_arith_{i}"
        if fn in text:
            continue
        for key, expr, declaration in _variants(dst, rhs, widths, fn, signed):
            groups.setdefault(key, []).append((m.start("rhs"), m.end("rhs"), expr, declaration))
    result = []
    # Prefer operator sharing over alternate carry structures when both apply.
    for key, patches in sorted(groups.items(), key=lambda item: item[0].startswith("chunk")):
        if len(patches) > 16:
            continue
        code = source[:end] + "".join(p[3] for p in patches) + source[end:]
        for start, stop, expr, _ in sorted(patches, reverse=True):
            code = code[:start] + expr + code[stop:]
        result.append(("arith/" + key, code))
    return result
