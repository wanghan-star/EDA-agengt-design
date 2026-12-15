"""Small real Yosys designs, independent of model access or stored candidates."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from rtl_agent import eda


COMB = """module dut #(parameter K=3) (
    input [3:0] a, input [3:0] b, output [3:0] y
);
    assign y = a ^ b;
endmodule"""

SEQ = """module dut(input clk, rst_n, en, d, output reg q);
    always @(posedge clk)
        if (!rst_n) q <= 0;
        else if (en) q <= d;
endmodule"""

LIB = Path(__file__).resolve().parents[1] / "tech" / "NangateOpenCellLibrary_typical.lib"


class SourceTests(unittest.TestCase):
    def test_reject_unsupported_source(self):
        for snippet in [
            '$display("hello");', '$readmemh("rom.hex", mem);', '`include "other.v"',
            "initial q = 0;", "always #5 clk = ~clk;", "assume (a);",
            "// synthesis translate_off", "(* blackbox *) module empty; endmodule",
        ]:
            with self.subTest(snippet=snippet), self.assertRaises(RuntimeError):
                eda.check_source(snippet)

    def test_allow_synthesizable_expressions(self):
        eda.check_source("`timescale 1ns/1ps\n// $display and initial in comments\n"
                         "assign y = $signed(a) >>> $clog2(4);")


@unittest.skipUnless(shutil.which(os.getenv("YOSYS_BIN", "yosys")), "requires Yosys")
class YosysTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="eda tests with spaces ")
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)

    def inspect(self, source, side="gold", top=None):
        name = f"{side}.v"
        (self.work / name).write_text(source)
        return eda.inspect(self.work, name, top, 15)

    def pair(self, source, candidate):
        info = self.inspect(source)
        gate = self.inspect(candidate, "gate", info["top"])
        eda.check_interface(info, gate)
        return info

    def test_parameter_and_port_changes(self):
        gold = self.inspect(COMB)
        for before, after in [
            ("K=3", "K=4"), ("[3:0] a", "[0:3] a"), ("[3:0] a", "[4:1] a"),
            ("[3:0] a", "[2:0] a"), ("[3:0] a", "signed [3:0] a"),
            ("a, input [3:0] b", "b, input [3:0] a"),
        ]:
            with self.subTest(change=after):
                gate = self.inspect(COMB.replace(before, after), "gate", "dut")
                with self.assertRaises(RuntimeError):
                    eda.check_interface(gold, gate)

    def test_reject_latch_and_invalid_top(self):
        latch = "module dut(input a,b, output reg y); always @(*) if (a) y=b; endmodule"
        with self.assertRaisesRegex(RuntimeError, "锁存器"):
            self.inspect(latch)
        with self.assertRaisesRegex(RuntimeError, "标识符"):
            self.inspect(COMB, top="dut; help")

    def test_comb_sat(self):
        info = self.pair(COMB, COMB.replace("a ^ b", "(a | b) & ~(a & b)"))
        self.assertIsNone(info["clock"])
        self.assertIn("SAT", eda.formal(self.work, info, 4, 15))
        info = self.pair(COMB, COMB.replace("a ^ b", "a | b"))
        with self.assertRaisesRegex(RuntimeError, "反例|proof did fail"):
            eda.formal(self.work, info, 4, 15)
        self.assertGreater((self.work / "cex.vcd").stat().st_size, 0)

    @unittest.skipUnless(shutil.which(os.getenv("ABC_BIN", "yosys-abc")), "requires ABC")
    def test_abc_cec_correct_and_incorrect(self):
        self.pair(COMB, COMB.replace("a ^ b", "(a | b) & ~(a & b)"))
        self.assertIn("CEC", eda.cec(self.work, "dut", 15))
        self.pair(COMB, COMB.replace("a ^ b", "a | b"))
        with self.assertRaisesRegex(RuntimeError, "CEC"):
            eda.cec(self.work, "dut", 15)

    def test_sequential_reset_then_wrong_enable(self):
        info = self.pair(SEQ, SEQ.replace("else if (en) q <= d;", "else q <= en ? d : q;"))
        self.assertEqual("clk", info["clock"])
        self.assertIn("rst_n=0", eda.formal(self.work, info, 5, 15))
        info = self.pair(SEQ, SEQ.replace("if (en)", "if (!en)"))
        with self.assertRaisesRegex(RuntimeError, "反例|proof did fail"):
            eda.formal(self.work, info, 5, 15)
        self.assertIn("-set-at 1 in_rst_n 0", (self.work / "formal.ys").read_text())
        self.assertGreater((self.work / "cex.vcd").stat().st_size, 0)

    def test_reject_invalid_initial_constraint(self):
        info = self.pair(SEQ, SEQ)
        for constraint in ({"q": 0}, {"en": 2}, {"no_such_port": 1}):
            with self.subTest(constraint=constraint), self.assertRaises(RuntimeError):
                eda.formal(self.work, info, 5, 15, initial=constraint)

    @unittest.skipUnless(LIB.is_file(), "requires the local Nangate45 library")
    def test_measure_library_path_with_spaces(self):
        info = self.inspect(COMB)
        lib = self.work / "standard cells.lib"
        lib.symlink_to(LIB)
        result = eda.measure(self.work, "gold.v", info, lib, 20)
        for profile in ("course", "mapped"):
            self.assertGreater(result[profile]["area"], 0)
            self.assertGreater(result[profile]["depth"], 0)
        self.assertGreater(result["mapped"]["delay_ps"], 0)
