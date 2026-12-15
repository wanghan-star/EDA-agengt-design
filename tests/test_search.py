"""Coverage for structural search, parameter fallback and real graph acceptance."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rtl_agent import eda, priority, proposals, search
from rtl_agent.graph import Options, assess, optimize
from rtl_agent.sim import simulate
from rtl_agent.__main__ import course_checks

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "tech/NangateOpenCellLibrary_typical.lib"


class SearchTests(unittest.TestCase):
    def test_constraints_precede_weighted_objective(self):
        def m(area, delay):
            return {"mapped": dict(area=area, delay_ps=delay, depth=5)}
        baseline, best, fast = m(100, 200), m(80, 180), m(85, 110)
        self.assertFalse(assess(fast, best, baseline, 200, "mapped")[0])
        self.assertTrue(assess(fast, best, baseline, 200, "mapped", objective="balanced")[0])
        for bad in (m(40, 201), m(100, 10)):
            self.assertFalse(assess(bad, best, baseline, 200, "mapped", objective="balanced")[0])

    def test_fixtures_only_apply_to_bundled_inputs(self):
        for i in range(1, 9):
            path = ROOT / f"case/case{i}/rtl.v"
            tb, init = course_checks(path)
            self.assertEqual(tb, ROOT / f"case/tb/case{i}_tb.v")
            self.assertEqual(init, {"EN": 1} if i == 6 else {})
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "case6/rtl.v"
            copy.parent.mkdir()
            shutil.copyfile(ROOT / "case/case6/rtl.v", copy)
            self.assertEqual(course_checks(copy), (None, {}))

    def test_strategy_uses_structure_and_feedback(self):
        info = {"clock": "clk", "top": "generic", "ports": {}, "cells": {"$mul": 2}}
        self.assertEqual(proposals.skill_names(info, []), ["seq", "arithmetic"])
        history = [{"verdict": "淘汰", "reason": "时序超限"}]
        self.assertIn("feedback", proposals.skill_names(info, history))
        self.assertIn("关键路径", proposals.strategy(info, history, 1))

    def test_prompt_uses_structure_and_path(self):
        info = dict(top="uart", ports={"grant_out": {}}, clock="osc", cells={"$pmux": 1},
                    edge="negedge", features=["pmux[5]"], critical_path={"max_fanout": 42})
        self.assertEqual(proposals.domain(info), "control")
        messages = proposals.prompt(info, "module uart; endmodule", {"mapped": {}}, 40, "mapped",
                                    [], 0, objective="balanced")
        for term in ("negedge", "max_fanout", "pmux[5]", "balanced", "轮询"):
            self.assertIn(term, messages[1]["content"])
        info["ports"] = {}
        self.assertNotEqual(proposals.domain(info), "control")

    def test_initial_state_feedback_distinguishes_clocked_logic(self):
        trace = [{"verdict": "失败", "reason": "auto t=0ps grant gold=0 gate=x"}]
        self.assertIn("同步复位", proposals.strategy({"clock": "phi"}, trace, 1))
        self.assertIn("敏感信号", proposals.strategy({"clock": None}, trace, 1))

    def test_rotating_priority_requires_complete_table(self):
        s = (ROOT / "benchmarks/blind/s2_arbiter/rtl.v").read_text()
        info = dict(hierarchical=False, params={}, signals={"request": 4, "grant": 4, "first": 2})
        self.assertEqual(len(priority.plans(s, info)), 3)
        self.assertEqual(priority.plans(s.replace("4'b0010", "4'b0100", 1), info), [])


@unittest.skipUnless(shutil.which("iverilog") and shutil.which("yosys") and LIB.exists(), "requires EDA tools")
class IntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def test_parameter_fallback_for_other_width(self):
        src = """module width_test #(parameter W = 4)(input [W-1:0] a, output [W-1:0] y);
          assign y = a + 1'b1;
        endmodule"""
        (self.d / "gold.v").write_text(src)
        info = eda.inspect(self.d, "gold.v", None, 10)
        candidate = search.lower(self.d, src, info, search.recipes(info, False)["share"], 10)
        (self.d / "gate.v").write_text(candidate)
        eda.check_interface(info, eda.inspect(self.d, "gate.v", info["top"], 10))
        eda.formal(self.d, info, 4, 10)
        bench = """module tb;
          reg [6:0] a;
          wire [6:0] y;
          width_test #(.W(7)) t(a, y);
          integer i;
          initial for(i=0;i<128;i=i+1) begin
            a=i; #1; if(y !== (a+1'b1)) $fatal(1,"width mismatch");
          end
        endmodule"""
        (self.d / "tb.v").write_text(bench)
        subprocess.run(["iverilog", "-g2012", "-s", "tb", "-o", "test", "tb.v", "gate.v"],
                       cwd=self.d, check=True, timeout=10)
        subprocess.run(["vvp", "-N", "test"], cwd=self.d, check=True, timeout=10)

    def test_infer_shift_from_hierarchical_mux_wiring(self):
        import json
        src = """module stage(input [4:0] x, input b, output [4:0] z);
          assign z=b ? {x[3:0],1'b0} : x;
        endmodule
        module example(input [4:0] x, input [1:0] n, output [4:0] z);
          wire [4:0] tmp;
          stage u(x,n[0],tmp);
          assign z=n[1] ? {tmp[2:0],2'b00} : tmp;
        endmodule"""
        for valid in (True, False):
            source = src if valid else src.replace("2'b00", "2'b01")
            (self.d / "gold.v").write_text(source)
            info = eda.inspect(self.d, "gold.v", "example", 10)
            mod = json.loads((self.d / "design.json").read_text())["modules"]["example"]
            candidates = search.shift_plans(source, info, mod)
            self.assertEqual(bool(candidates), valid)
            if valid:
                (self.d / "gate.v").write_text(candidates[-1][1])
                self.assertIn("SAT", eda.formal(self.d, info, 4, 10))

    def test_unusual_clock_and_reset(self):
        src = """module sink(input pulse, wipe_b, d, output reg y);
        always @(negedge pulse or negedge wipe_b)
          if (!wipe_b) y <= 0; else y <= d;
        endmodule"""
        for side in ("gate", "gold"):
            (self.d / f"{side}.v").write_text(src)
        info = eda.inspect(self.d, "gold.v", None, 10)
        self.assertEqual((info["clock"], info["edge"], info["resets"]), ("pulse", "negedge", {"wipe_b": 0}))
        simulate(self.d, "sink", info["ports"], None, timeout=10, clock=info["clock"],
                 resets=info["resets"], edge=info["edge"])
        self.assertIn("wipe_b=0", eda.formal(self.d, info, 4, 10))
        (self.d / "gate.v").write_text(src.replace("negedge pulse", "posedge pulse"))
        with self.assertRaisesRegex(RuntimeError, "边沿"):
            eda.check_interface(info, eda.inspect(self.d, "gate.v", "sink", 10))

    def test_unverified_cheap_rtl_is_never_accepted(self):
        path = self.d / "add.v"
        src = "module dut(input [7:0] a,b, output [7:0] y); assign y=a+b; endmodule"
        path.write_text(src)
        with patch.object(search, "explore", return_value=(
                [("arith/bad", src.replace("a+b", "a&b"))],
                [{"source": "arith/bad", "shortlisted": True, "metrics": dict(area=1, delay_ps=1, depth=1)}])):
            r = optimize(Options(path, self.d / "out", LIB))
        self.assertEqual(r["trials"][0]["verdict"], "失败")
        self.assertEqual(r["winner"], "baseline")
        self.assertEqual((self.d / "out/optimized.v").read_text(), src)


if __name__ == "__main__":
    unittest.main()
