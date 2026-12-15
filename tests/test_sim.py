import shutil
import tempfile
import unittest
from pathlib import Path

from rtl_agent.sim import simulate


@unittest.skipUnless(shutil.which("iverilog") and shutil.which("vvp"), "requires Icarus Verilog")
class SimulationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)

    def check(self, golden, candidate, inputs, tb=None, **options):
        (self.work / "gold.v").write_text(golden)
        (self.work / "gate.v").write_text(candidate)
        ports = {n: {"direction": "input", "bits": list(range(w))} for n, w in inputs.items()}
        ports["y"] = {"direction": "output", "bits": [0]}
        return simulate(self.work, "d", ports, tb, **options)

    def test_exhaustive_and_x(self):
        gold = "module d(input [7:0] a, output y); assign y = a == 231 ? 1'bx : ^a; endmodule"
        self.assertIn("穷举 256", self.check(gold, gold, {"a": 8}))
        with self.assertRaisesRegex(RuntimeError, "y gold=x gate=0 a=11100111"):
            self.check(gold, gold.replace("1'bx", "1'b0"), {"a": 8})

    def test_upper_bits(self):
        gold = "module d(input [63:0] a, output y); assign y = a[63]; endmodule"
        with self.assertRaisesRegex(RuntimeError, "y gold=1 gate=0 a=10{63}"):
            self.check(gold, gold.replace("a[63]", "a[63] & (|a[62:0])"), {"a": 64})

    def test_reset_and_stalls(self):
        gold = """module d(input clk, rst_n, valid, ready, output reg y);
            always @(posedge clk or negedge rst_n)
              if (!rst_n) y <= 0; else if (ready) y <= valid;
            endmodule"""
        inputs = {"clk": 1, "rst_n": 1, "valid": 1, "ready": 1}
        self.assertIn("周期", self.check(gold, gold, inputs))
        with self.assertRaisesRegex(RuntimeError, "ready=0"):
            self.check(gold, gold.replace("if (ready)", ""), inputs)

    def test_clock_from_yosys(self):
        gold = """module d(input tick, rst, output reg y);
            always @(posedge tick) y <= rst ? 0 : ~y;
            endmodule"""
        self.assertIn("周期", self.check(gold, gold, {"tick": 1, "rst": 1}, clock="tick"))
        comb = "module d(input clk, output y); assign y=clk; endmodule"
        self.assertIn("穷举 2", self.check(comb, comb, {"clk": 1}, clock=None))

    def test_preset(self):
        tb = self.work / "course.v"
        tb.write_text("""`timescale 1ps/1ps
            module tb;
              reg a;
              wire y;
              d dut(a,y);
              initial begin
                $dumpfile("__VCD__"); $dumpvars(1,dut);
                a = __SEED__; #5; a = 0; #5; $finish;
              end
            endmodule""")
        gold = "module d(input a, output y); assign y=a; endmodule"
        self.assertIn("预置 2", self.check(gold, gold, {"a": 1}, tb))
        with self.assertRaisesRegex(RuntimeError, "预置|preset"):
            self.check(gold, gold.replace("y=a", "y=~a"), {"a": 1}, tb)

    def test_inconclusive(self):
        gold = "module d(input a, output y); assign y=1'bx; endmodule"
        with self.assertRaisesRegex(RuntimeError, "X/Z"):
            self.check(gold, gold, {"a": 1})

    def test_bad_module(self):
        gold = "module d(input a, output y); assign y=a; endmodule"
        with self.assertRaisesRegex(RuntimeError, "gate 仿真失败"):
            self.check(gold, "bad syntax", {"a": 1})
