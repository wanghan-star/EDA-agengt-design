"""Long differential traces for the stack and pipelined adder, including pre-reset Xs.

The inputs under test are the default parameterizations with binary controls.
Invalid adder beats carry X data. Valid adder operands are defined 64-bit values.
"""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def run(case, top, names, bench, results=None):
    inputs = [ROOT / "case" / case / "rtl.v"] + [
        ROOT / "examples" / "experts" / case / f"{name}.v" for name in names
    ]
    if results:
        inputs[1] = results / case / "optimized.v"
        print("Validating", inputs[1], flush=True)
    with tempfile.TemporaryDirectory(prefix=case + "-stress-") as td:
        sources = []
        for path, label in zip(inputs, ["gold", *names]):
            text = path.read_text(encoding="utf-8")
            code, n = re.subn(r"\bmodule\s+" + re.escape(top) + r"\b", "module " + label, text)
            if n != 1:
                raise ValueError(f"Unexpected module declaration in {path}")
            sources.append(code)
        if results:
            bench = bench.replace("lane8, lane16, pairs:", "selected, lane16, pairs:").replace(
                "retained_top:", "selected:").replace("lane8=%h", "selected=%h")
        (Path(td) / "test.v").write_text("\n".join([*sources, bench]), encoding="utf-8")
        subprocess.run(["iverilog", "-g2012", "-s", "tb", "-o", "test", "test.v"],
                       cwd=td, check=True, timeout=30)
        subprocess.run(["vvp", "-N", "test"], cwd=td, check=True, timeout=180)


STACK = """
module tb;
    reg clk, rst, en, rw;
    reg [3:0] d;
    wire [5:0] a, b;
    gold dut(d,rw,en,rst,clk,a[5],a[4],a[3:0]);
    retained_top candidate(d,rw,en,rst,clk,b[5],b[4],b[3:0]);
    integer cycle, i, j, seed;

    task tick(input e, input r, input pop, input [3:0] x);
        begin
            en=e; rst=r; rw=pop; d=x;
            #1; clk=1; #1; clk=0; #1;
            cycle=cycle+1;
            if (a !== b) $fatal(1,"stack mismatch at %0d en=%b rst=%b rw=%b d=%h gold=%b got=%b",
                                 cycle,en,rst,rw,d,a,b);
        end
    endtask

    initial begin
        clk=0; cycle=0; seed=32'h561ea7;
        // No effective reset yet. FULL, EMPTY and dataOut can be unknown.
        for (i=0;i<32;i=i+1) tick(i[1],1'b0,i[0],i[3:0]);
        tick(0,1,0,0);
        tick(1,1,0,0);
        // Latch a full stack, check an extra push, then reset with FULL held.
        for (j=0;j<5;j=j+1) tick(1,0,0,j);
        tick(0,1,0,0);
        tick(1,1,0,0);
        if (a !== 6'b110000) $fatal(1,"unexpected FULL reset semantics %b",a);
        // Enumerate all 15-bit five-edge control strings from an enabled reset.
        for (i=0;i<32768;i=i+1) begin
            tick(1,1,0,0);
            for (j=0;j<5;j=j+1)
                tick(i[3*j+2],i[3*j+1],i[3*j],(i^j));
        end
        // All four-bit values at every depth. Read data must survive stalls.
        for (i=0;i<16;i=i+1) begin
            tick(1,1,1,0);
            for (j=0;j<4;j=j+1) tick(1,0,0,(i+j));
            for (j=3;j>=0;j=j-1) begin
                tick(1,0,1,4'hx);
                if (a[3:0] !== ((i+j)&15)) $fatal(1,"incorrect stack order");
                repeat (9) tick(0,1,0,4'hx);
            end
            tick(1,0,1,4'hx);
        end
        for (i=0;i<65536;i=i+1)
            tick($random(seed),i%911==0,$random(seed),$random(seed));
        $display("PASS case6 retained_top: %0d edges, 32768 five-edge control strings",cycle);
    end
endmodule
"""


ADDER = """
module tb;
    reg clk, rst_n, en;
    reg [63:0] a, b;
    wire [65:0] gold_bus, narrow, wide, original;
    gold d0(clk,rst_n,en,a,b,gold_bus[64:0],gold_bus[65]);
    lane8 d1(clk,rst_n,en,a,b,narrow[64:0],narrow[65]);
    lane16 d2(clk,rst_n,en,a,b,wide[64:0],wide[65]);
    pairs d3(clk,rst_n,en,a,b,original[64:0],original[65]);
    reg [64:0] sums[0:2], expected;
    reg [2:0] accepted;
    reg expected_valid, started;
    integer cycle, i, j, seed;

    task compare_outputs;
        begin
            if (gold_bus !== narrow || gold_bus !== wide || gold_bus !== original)
                $fatal(1,"adder mismatch at %0d gold=%h lane8=%h lane16=%h pairs=%h",
                       cycle,gold_bus,narrow,wide,original);
            if (started && gold_bus !== {expected_valid,expected})
                $fatal(1,"reference sum mismatch at %0d gold=%h expected=%h",
                       cycle,gold_bus,{expected_valid,expected});
        end
    endtask

    task async_reset;
        begin
            rst_n=0;
            #1; accepted=0; started=1; expected=0; expected_valid=0;
            compare_outputs;
            rst_n=1;
            #1;
        end
    endtask

    task tick(input v, input [63:0] lhs, input [63:0] rhs);
        begin
            en=v; a=lhs; b=rhs;
            #1; clk=1; #1; clk=0; #1;
            cycle=cycle+1;
            expected_valid=accepted[2];
            if (expected_valid) expected=sums[2];
            sums[2]=sums[1]; sums[1]=sums[0]; sums[0]={1'b0,lhs}+{1'b0,rhs};
            accepted={accepted[1:0],v};
            compare_outputs;
        end
    endtask

    initial begin
        clk=0; rst_n=1; cycle=0; started=0; seed=32'hb7e2d4;
        // Before reset the original output is X until a valid result emerges.
        repeat (6) tick(0,'x,'x);
        tick(1,'1,1);
        repeat (5) tick(0,'x,'x);
        async_reset;
        // An explicitly reset output must be known even if internal data is not.
        repeat (12) tick(0,'x,'x);
        // Carry propagation at each position, including lane and word boundaries.
        for (j=0;j<=64;j=j+1) begin
            tick(1,(64'd1<<j)-1,1);
            tick(1,~(64'd1<<j),64'd1<<j);
            tick(1,'1,'1);
            tick(0,'x,'x);
        end
        for (i=0;i<256;i=i+1) begin
            for (j=0;j<8;j=j+1)
                if (i[j]) tick(1,i*17,j*19);
                else tick(0,'x,'x);
            async_reset;
        end
        for (i=0;i<65536;i=i+1) begin
            if (i%257==0) async_reset;
            if (i%31<5) tick(0,'x,'x);
            else tick(1,{$random(seed),$random(seed)},{$random(seed),$random(seed)});
        end
        repeat (5) tick(0,'x,'x);
        $display("PASS case7 lane8, lane16, pairs: %0d edges, 256 enable patterns",cycle);
    end
endmodule
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, help="Test case6 and case7 optimized.v from this batch")
    results = parser.parse_args().results
    run("case6", "LIFObuffer", ["retained_top"], STACK, results)
    run("case7", "verified_adder_64bit", ["lane8", "lane16", "pairs"], ADDER, results)
