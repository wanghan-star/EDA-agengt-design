"""Check the original holdout designs or <result_dir>/<case>/optimized.v with Icarus."""

import argparse
from pathlib import Path
import itertools
import random
import tempfile
import subprocess


def run_cases(dataset, cases):
    parser = argparse.ArgumentParser(
        description="Compare RTL against independently generated reference vectors using Icarus."
    )
    parser.add_argument(
        "result_dir",
        nargs="?",
        type=Path,
        help="Directory with <case>/optimized.v. Defaults to the original benchmark RTL.",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / "benchmarks" / dataset
    for name, top, inn, outn, inputs, bindings in cases:
        if args.result_dir is None:
            source = next((root / name).glob("rtl.*"))
        else:
            source = (args.result_dir / name / "optimized.v").resolve()
        if not source.is_file():
            parser.error(f"Missing RTL file {source}")
        vector_check(source, name, top, inn, outn, inputs(), bindings)


def vector_check(source, name, top, inn, outn, gen, bindings):
    bench = f"""module tb;
      reg clock;
      reg [{inn-1}:0] stim;
      wire [{outn-1}:0] got;
      reg [{outn-1}:0] expected;
      integer file, rc, i;
      {top} dut({bindings});
      initial begin
        clock=0;
        file=$fopen("samples","r");
        if(!file) $fatal(1,"Cannot open samples");
        i=0;
        while (!$feof(file)) begin
          rc=$fscanf(file,"%h %h\\n",stim,expected);
          if(rc!=2) $fatal(1,"vector framing");
          #1; clock=1; #1; clock=0; #1;
          if(got!==expected) $fatal(1,"sample %0d stim=%h got=%h expected=%h",i,stim,got,expected);
          i=i+1;
        end
        if(!i) $fatal(1,"No input vectors");
        $display("PASS {name} %0d",i);
      end
    endmodule"""

    with tempfile.TemporaryDirectory() as td:
        temp = Path(td)
        (temp / "bench.v").write_text(bench)
        with (temp / "samples").open("w") as f:
            for iv, ov in gen:
                if not 0 <= iv < 2**inn or not 0 <= ov < 2**outn:
                    raise ValueError((name, iv, ov))
                f.write(f"{iv:x} {ov:x}\n")
        subprocess.run(
            ["iverilog", "-g2012", "-s", "tb", "-o", "sim", "bench.v", str(source)],
            check=True,
            cwd=temp,
        )
        subprocess.run(["vvp", "-N", "sim"], check=True, cwd=temp, timeout=200)


def median():
    for a in itertools.product(range(-32, 32), repeat=3):
        m = sorted(a)[1]
        yield ((a[0] & 63) << 12) | ((a[1] & 63) << 6) | (a[2] & 63), (
            (m & 63) << 8
        ) | (a.index(m) << 6) | (max(a) - min(a))


def packed_bcd(n):
    return ((n // 100) << 8) | ((n // 10 % 10) << 4) | (n % 10)


def decimal():
    for a, b, i in itertools.product(range(1000), range(1000), range(2)):
        n = a + b + i
        yield (packed_bcd(a) << 13) | (packed_bcd(b) << 1) | i, (
            packed_bcd(n % 1000) << 2
        ) | ((n >= 1000) << 1)
    for i in range(8192):
        n = i // 2
        if (n >> 8) > 9 or ((n >> 4) & 15) > 9 or (n & 15) > 9:
            yield (n << 13) | (0x789 << 1) | (i & 1), 1
            yield (0x456 << 13) | (n << 1) | (i & 1), 1


def packer():
    rng = random.Random(1019)
    hold = None
    valid = word = keep = last = 0
    for i in range(65536):
        rst, flush, vi, octet, li, ready = (
            i % 1003 != 0,
            rng.randrange(43) == 0,
            rng.randrange(3) != 0,
            rng.randrange(256),
            rng.randrange(7) == 0,
            rng.randrange(3) != 0,
        )
        if i % 243 < 18:
            ready = False
        if not rst:
            hold = None
            valid = word = keep = last = 0
        elif flush:
            hold = None
            valid = keep = last = 0
        elif ready or not valid:
            valid = 0
            if vi:
                if hold is not None:
                    valid = 1
                    word = hold + 256 * octet
                    last = li
                    keep = 3
                    hold = None
                elif li:
                    valid = last = keep = 1
                    word = octet
                else:
                    hold = octet
        ri = rst and not flush and (ready or not valid)
        yield (rst << 12) | (flush << 11) | (vi << 10) | (octet << 2) | (
            li << 1
        ) | ready, (ri << 20) | (valid << 19) | (word << 3) | (keep << 1) | last


def pwm():
    rng = random.Random(5447)
    period, duty, phase, shadow = 4, 2, 0, None
    for i in range(65536):
        rst, run, wr, terminal, high = (
            i % 4001 == 0,
            rng.randrange(4) != 0,
            rng.randrange(4) == 0,
            rng.randrange(64),
            rng.randrange(64),
        )
        if i % 4001 <= 10:
            run = True
            wr = True
            terminal = 0
            high = i % 2
        wrap = False
        if rst:
            period, duty, phase, shadow = 4, 2, 0, None
        else:
            if run:
                phase = (phase + 1) % period
                if phase == 0:
                    wrap = True
                    if shadow:
                        period, duty = shadow
                        shadow = None
            if wr:
                shadow = (terminal + 1, high)
        y = run and phase < duty
        yield (rst << 14) | (run << 13) | (wr << 12) | (terminal << 6) | high, (
            y << 2
        ) | (wrap << 1) | (shadow is not None)


if __name__ == "__main__":
    run_cases(
        "holdout",
        [
            (
                "h1_median",
                "middle_sample",
                18,
                14,
                median,
                "stim[17:12],stim[11:6],stim[5:0],got[13:8],got[7:6],got[5:0]",
            ),
            (
                "h3_packer",
                "frame_packer",
                13,
                21,
                packer,
                "clock,stim[12],stim[11],stim[10],got[20],stim[9:2],stim[1],got[19],stim[0],got[18:3],got[2:1],got[0]",
            ),
            (
                "h4_pwm",
                "buffered_pwm",
                15,
                3,
                pwm,
                "clock,stim[14],stim[13],stim[12],stim[11:6],stim[5:0],got[2],got[1],got[0]",
            ),
            (
                "h2_decimal",
                "decimal_total",
                25,
                14,
                decimal,
                "stim[24:13],stim[12:1],stim[0],got[13:2],got[1],got[0]",
            ),
        ],
    )
