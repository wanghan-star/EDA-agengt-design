"""Validate final_check designs, optionally reading <result_dir>/<case>/optimized.v."""

import itertools
import random

from check_holdout import run_cases


def scale():
    rng = random.Random(65587)

    def sample(a, b, s):
        delta = a - b
        whole, rem = divmod(abs(delta), 2**s)
        rounded = (whole + (2 * rem >= 2**s)) * (-1 if delta < 0 else 1)
        clamped = min(127, max(-128, rounded))
        return (a << 12) | (b << 2) | s, ((clamped & 255) << 1) | (clamped != rounded)

    for d, s in itertools.product(range(-1023, 1024), range(4)):
        yield sample(max(d, 0), max(-d, 0), s)
        yield sample(1023 + min(d, 0), 1023 - max(d, 0), s)
    for _ in range(65536):
        yield sample(rng.randrange(1024), rng.randrange(1024), rng.randrange(4))


def spans():
    for addr, n, rev in itertools.product(range(512), range(1, 33), range(2)):
        step = -1 if rev else 1
        addresses = range(addr, addr + step * n, step)
        first = sum(a // 32 == addr // 32 for a in addresses)
        last = addresses[-1]
        yield (
            (addr << 6) | ((n - 1) << 1) | rev,
            (first << 16)
            | ((n - first) << 10)
            | ((last % 512) << 1)
            | (not 0 <= last < 512),
        )


def fir():
    rng = random.Random(9087)
    history = []
    result = 0
    for i in range(65536):
        reset = i % 2549 == 0
        clear = rng.randrange(79) == 0
        take = rng.randrange(3) != 0
        weighted = rng.randrange(2)
        x = rng.randrange(256)
        if i % 128 < 16:
            x = 255 if i % 128 < 8 else 0
            take = True
            weighted = i % 2
        if reset or clear:
            history = []
            result = 0
        elif take:
            history = (history + [x])[-4:]
            weights = [1, 3, 3, 1] if weighted else [1] * 4
            total = sum(
                k * v for k, v in zip(weights, [0] * (4 - len(history)) + history)
            )
            result = int(total / sum(weights) + 0.5)
        yield (
            (reset << 11) | (clear << 10) | (take << 9) | (weighted << 8) | x,
            (result << 1) | (len(history) == 4),
        )


def debounce():
    rng = random.Random(5551)
    level = 0
    streak = [0] * 3
    for i in range(65536):
        rst_n = i % 2017 != 0
        enable = rng.randrange(5) != 0
        limit = rng.randrange(8)
        raw = rng.randrange(8)
        if i % 128 < 32:
            limit = (i // 128) % 8
            raw = 7 if i % 128 < 16 else 0
            enable = True
        previous = level
        if not rst_n:
            previous = level = 0
            streak = [0] * 3
        elif enable:
            for k in range(3):
                mask = 1 << k
                streak[k] = streak[k] + 1 if (raw ^ level) & mask else 0
                if streak[k] > limit:
                    level ^= mask
                    streak[k] = 0
        yield (
            (rst_n << 7) | (enable << 6) | (limit << 3) | raw,
            (level << 6) | ((level & ~previous) << 3) | (previous & ~level),
        )


if __name__ == "__main__":
    run_cases(
        "final_check",
        [
            (
                "f1_scale",
                "pixel_delta",
                22,
                9,
                scale,
                "stim[21:12],stim[11:2],stim[1:0],got[8:1],got[0]",
            ),
            (
                "f2_span",
                "line_span",
                15,
                22,
                spans,
                "stim[14:6],stim[5:1],stim[0],got[21:16],got[15:10],got[9:1],got[0]",
            ),
            (
                "f3_fir",
                "smooth_window",
                12,
                9,
                fir,
                "clock,stim[11],stim[10],stim[9],stim[8],stim[7:0],got[8:1],got[0]",
            ),
            (
                "f4_debounce",
                "switch_bank",
                8,
                9,
                debounce,
                "clock,stim[7],stim[6],stim[5:3],stim[2:0],got[8:6],got[5:3],got[2:0]",
            ),
        ],
    )
