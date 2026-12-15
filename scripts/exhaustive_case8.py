"""Compare all operand pairs and both signs under the specified ready/valid schedule."""
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
base = (root / 'case/case8/rtl.v').read_text()
can1 = (root / 'examples/experts/case8/byte_div.v').read_text()
can2 = (root / 'examples/experts/case8/wrap.v').read_text()
can3 = (root / 'examples/experts/case8/split_shift.v').read_text()
bench = """
module tb;
reg [7:0] dividend, divisor;
reg clk, rst, sign, opn_valid, res_ready;
wire [15:0] r, r1, r2, r3;
wire v,v1,v2,v3;
gold d(clk,rst,dividend,divisor,sign,opn_valid,v,res_ready,r);
gate1 d1(clk,rst,dividend,divisor,sign,opn_valid,v1,res_ready,r1);
gate2 d2(clk,rst,dividend,divisor,sign,opn_valid,v2,res_ready,r2);
gate3 d3(clk,rst,dividend,divisor,sign,opn_valid,v3,res_ready,r3);
task tick;
begin
  #1; clk=1; #1; clk=0;
  if ({v,r} !== {v1,r1}) $fatal(1,"byte_div mismatch %0d %0d sign %0d", dividend,divisor,sign);
  if ({v,r} !== {v2,r2}) $fatal(1,"wrap mismatch %0d %0d sign %0d", dividend,divisor,sign);
  if ({v,r} !== {v3,r3}) $fatal(1,"split_shift mismatch %0d %0d sign %0d", dividend,divisor,sign);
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
  $display("PASS 131072 transactions each: byte_div, wrap, split_shift");
end
endmodule
"""
with tempfile.TemporaryDirectory() as td:
    designs = [text.replace("verified_radix2_div", name)
               for text, name in [(base, "gold"), (can1, "gate1"), (can2, "gate2"), (can3, "gate3")]]
    (Path(td) / 'tot.v').write_text("\n".join(designs + [bench]))
    subprocess.run(["iverilog", "-g2012", "-o", "test", "tot.v"], cwd=td, check=True)
    subprocess.run(["vvp", "test"], cwd=td, check=True, timeout=300)

