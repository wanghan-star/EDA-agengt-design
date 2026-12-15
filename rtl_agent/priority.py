"""Factor complete cyclic one-hot grant tables and priority-encoder loops."""
from __future__ import annotations

import re
from .eda import COMMENTS


def _rotate(text: str, source: str, widths: dict) -> list[tuple[str, str]]:
    """Match a complete N×N cyclic table. Derive each column from its predecessors."""
    for table in re.finditer(r"\bcase\s*\(\s*(\w+)\s*\)(.*?)\bendcase\b", text, re.S):
        pointer, body = table.groups()
        n = 1 << min(6, widths.get(pointer, 0))
        if not 4 <= n <= 16:
            continue
        row = re.compile(r"(?:\d+'d)?(\d+)\s*:\s*begin(.*?)\bend\b", re.S)
        rows = row.findall(body)
        if len(rows) != n or row.sub("", body).strip() or sorted(int(i) for i, _ in rows) != list(range(n)):
            continue
        branch = re.compile(r"(?:else\s+)?if\s*\(\s*(\w+)\s*\[\s*(\d+)\s*\]\s*\)"
                            r"\s*(\w+)\s*=\s*\d+'b([01_]+)\s*;")
        if any(branch.sub("", r).strip() for _, r in rows):
            continue
        terms = [(int(i), branch.findall(r)) for i, r in rows]
        if any(len(seq) != n for _, seq in terms):
            continue
        req, _, grant, _ = terms[0][1][0]
        if widths.get(req) != n or widths.get(grant) != n:
            continue
        if any(a != req or b != grant or int(idx) != (i+j) % n or int(val, 2) != 1 << int(idx)
               for i, seq in terms for j, (a, idx, b, val) in enumerate(seq)):
            continue
        def expand(style):
            # The enclosing case preserves the prior assignment on an unknown state.
            lines = [f"case ({pointer})", "            " + ", ".join(map(str, range(n))) + ": begin"]
            for k in range(n):
                p = f"({pointer} == {(k+1)%n})"
                for j in range(2, n+1):
                    i = (k+j) % n
                    p = f"(({pointer} == {i}) | (~{req}[{(i-1)%n}] & {p}))"
                if style == "prefix":
                    terms = []
                    for j in range(n):
                        before = [f"~{req}[{(k-r)%n}]" for r in range(1,j+1)]
                        terms.append("(" + " & ".join([f"({pointer} == {(k-j)%n})", *before]) + ")")
                    p = "(" + " | ".join(terms) + ")"
                if style == "carry":
                    # Start at any requesting predecessor to break the circular dependency.
                    p = "1'b1"
                    for j in range(2, n+1):
                        i = (k+j) % n
                        p = f"(({pointer} == {i}) | (~{req}[{(i-1)%n}] & {p}))"
                lines.append(f"                {grant}[{k}] = {req}[{k}] & {p};")
            return "\n".join([*lines, "            end", "        endcase"])
        return [(f"control/rotate_{style}", source[:table.start()] + expand(style) + source[table.end():])
                for style in ("carry", "chain", "prefix")]
    return []


def _encoder(text: str, source: str, widths: dict) -> list[tuple[str, str]]:
    loop = re.search(
        r"\bfor\s*\(\s*(\w+)\s*=\s*(\d+)\s*;\s*\1\s*>=\s*0\s*;\s*\1\s*=\s*\1\s*-\s*1\s*\)"
        r"\s*begin\s+if\s*\(\s*(\w+)\s*\[\s*\1\s*\]\s*\)\s*begin\s+"
        r"(\w+)\s*=\s*\1(?:\s*\[\s*\d+\s*:\s*0\s*\])?\s*;\s*"
        r"(\w+)\s*=\s*(?:\d+'b)?1\s*<<\s*\1\s*;\s*end\s*end\b", text)
    if not loop:
        return []
    _, hi, req, idx, grant = loop.groups()
    n, k = widths.get(req), widths.get(idx)
    if not n or not k or n != widths.get(grant) or not 4 <= n <= 64 or int(hi) != n-1:
        return []
    result = []
    for style in ("isolate", "reduce"):
        lines = ([f"{grant} = {req} & (-{req});"] if style == "isolate" else
                 [f"{grant}[0] = {req}[0];"] +
                 [f"{grant}[{i}] = {req}[{i}] & ~(|{req}[{i-1}:0]);" for i in range(1,n)])
        for bit in range(k):
            mask = sum(1 << i for i in range(n) if (i >> bit) & 1)
            lines.append(f"{idx}[{bit}] = |({grant} & {n}'h{mask:x});")
        result.append(("control/encode_" + style, source[:loop.start()] +
                       "\n        ".join(lines) + source[loop.end():]))
    return result


def plans(source: str, info: dict) -> list[tuple[str, str]]:
    if info["params"] or info["hierarchical"]:
        return []
    text = COMMENTS.sub(lambda m: " " * len(m[0]), source)
    return _rotate(text, source, info["signals"]) + _encoder(text, source, info["signals"])
