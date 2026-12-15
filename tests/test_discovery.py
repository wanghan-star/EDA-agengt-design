"""Metamorphic and negative tests for live structure/transaction discovery."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from rtl_agent import cones, eda, protocol, search
from rtl_agent.sim import simulate


class QualifierTests(unittest.TestCase):
    def test_sparse_encoding_must_not_be_a_range(self):
        source = """always @* case (op)
          2'd0: carry = sign;
          2'd2: carry = 0;
          default: carry = 1'bx;
        endcase"""
        self.assertIn("case (op)", cones._defined_case(source, "carry"))
        self.assertIn("op <= ", cones._defined_case(source.replace("2'd2", "2'd1"), "carry"))
        self.assertFalse(cones._defined_case(source, "different"))

    def test_irregularly_initialized_phase_is_not_folded(self):
        text = """t <= 2; run <= 1;
          else if (run) begin if (t[4]) begin t <= 0; run <= 0;
          end else t <= t+1; end"""
        self.assertFalse(list(cones._phases(text, {"signals": {"run": 1, "t": 5}, "ports": {}})))


@unittest.skipUnless(all(shutil.which(s) for s in ("yosys", "iverilog", "vvp")), "requires EDA tools")
class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def inspect(self, source):
        self.source = source
        (self.work / "gold.v").write_text(source)
        self.info = eda.inspect(self.work, "gold.v", None, 10)
        self.module = json.loads((self.work / "design.json").read_text())["modules"][self.info["top"]]

    def verify(self, body):
        info = self.info
        (self.work / "gate.v").write_text(search.parameter_guard(self.source, body, info))
        eda.check_interface(info, eda.inspect(self.work, "gate.v", info["top"], 10))
        simulate(self.work, info["top"], info["ports"], None, clock=info["clock"],
                 edge=info["edge"], resets=info["resets"])
        eda.formal(self.work, info, 8, 20)

    def test_non_multiple_groups_and_undefined_enable(self):
        self.inspect("""module encode #(parameter LEN=9)
          (input [LEN-1:0] d, input [1:0] op, output [LEN-1:0] z);
          reg cy;
          always @* case (op)
            2'd0: cy = 0;
            2'd1: cy = 1;
            2'd2: cy = d[2];
            default: cy = 1'bx;
          endcase
          assign z = d + cy;
        endmodule""")
        plans = dict(cones.plans(self.source, self.info, 10))
        self.verify(plans["increment/groups_4"])

    def test_repeated_operand_across_unrelated_differences(self):
        self.inspect("""module offsets(input [5:0] x,y,z,base, output [5:0] a,b,c);
          assign a=x-base;
          assign b=y-base;
          assign c=z-base;
        endmodule""")
        plans = cones.plans(self.source, self.info, 10)
        self.assertTrue(plans)
        self.verify(plans[0][1])

    def test_odd_pipeline_negedge_valid_and_adversarial_operand(self):
        source = """module pipe(input phi, flush, fire, input [10:0] j,k,
                               output reg [11:0] total, output done);
          reg [2:0] marks;
          reg [11:0] t,u;
          assign done=marks[2];
          always @(negedge phi or posedge flush)
            if (flush) begin marks<=0; total<=0; end
            else begin
              marks <= {marks[1:0],fire};
              if (marks[1]) total<=u;
            end
          always @(negedge phi) begin t<=j+k; u<=t; end
        endmodule"""
        self.inspect(source)
        self.assertFalse(protocol.plans(source, self.info, self.module, 10, 4))
        plans = protocol.plans(source, self.info, self.module, 10, 8)
        self.assertGreater(len(plans), 1)
        self.verify(plans[-1][1])
        self.inspect(source.replace("j+k", "j+(k^1'b1)"))
        self.assertFalse(protocol.plans(self.source, self.info, self.module, 10, 8))

    def test_active_low_store_enable_non_power_of_two_depth(self):
        source = """module store(input clk,rst,hold,put,input [4:0] item,
                                output vacant,limit,output reg [4:0] value);
          reg [4:0] storage[0:2];
          reg [1:0] count;
          assign vacant=count==0;
          assign limit=count==3;
          always @(posedge clk) if (!hold) begin
            if (rst) begin count<=0; value<=0; end
            else begin
              value<=5'bx;
              if (put && !limit) begin storage[count]<=item; count<=count+1'b1; end
              if (!put && !vacant) begin value<=storage[count-1'b1]; count<=count-1'b1; end
            end
          end
        endmodule"""
        self.inspect(source)
        plans = protocol.plans(source, self.info, self.module, 10, 8)
        self.assertTrue(plans)
        self.assertTrue(all(label.startswith("occupancy/3_") for label, _ in plans))
        self.verify(plans[0][1])
        self.inspect(source.replace("value<=5'bx", "value<=0"))
        self.assertFalse(protocol.plans(self.source, self.info, self.module, 10, 8))


if __name__ == "__main__":
    unittest.main()
