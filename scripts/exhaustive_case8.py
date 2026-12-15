"""Compare all operand pairs and both signs under the specified ready/valid schedule."""
import argparse
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
bench = """
module tb;
reg [7:0] dividend, divisor;
reg clk, rst, sign, opn_valid, res_ready;
wire [15:0] r, r1;
wire v,v1;
gold d(clk,rst,dividend,divisor,sign,opn_valid,v,res_ready,r);
gate1 d1(clk,rst,dividend,divisor,sign,opn_valid,v1,res_ready,r1);
task tick;
begin
  #1; clk=1; #1; clk=0;
  if ({v,r} !== {v1,r1}) $fatal(1,"result mismatch %0d %0d sign %0d", dividend,divisor,sign);
end
endtask
integer k;
initial begin
  clk=0; rst=1; dividend=0; divisor=0; sign=0; opn_valid=0; res_ready=0;
  tick;
  rst=0;
  for(k=0;k<131072;k=k+1) begin
    {sign,dividend,divisor}=k;
    opn_valid=1; tick; opn_valid=0;
    repeat(8) tick;
    if(v !== 1'b1) $fatal(1,"missing result");
    sign=!sign; tick; sign=!sign;
    res_ready=1; tick; res_ready=0;
  end
  $display("PASS case8 131072 transactions");
end
endmodule
"""
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, default=root / "out/public")
    path = parser.parse_args().results / "case8/optimized.v"
    gold = (root / "case/case8/rtl.v").read_text(encoding="utf-8")
    gate = path.read_text(encoding="utf-8")
    designs = [gold.replace("verified_radix2_div", "gold"), gate.replace("verified_radix2_div", "gate1")]
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / "tot.v").write_text("\n".join(designs + [bench]), encoding="utf-8")
        subprocess.run(["iverilog", "-g2012", "-s", "tb", "-o", "test", "tot.v"], cwd=td, check=True)
        subprocess.run(["vvp", "-N", "test"], cwd=td, check=True, timeout=300)
