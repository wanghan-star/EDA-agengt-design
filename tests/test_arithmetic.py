"""Non-course operands, parameterized widths, and real SAT checks."""
import shutil
import tempfile
import unittest
from pathlib import Path

from rtl_agent import arithmetic, eda, sim


def comb(rhs, width=9):
    return f"""module example #(parameter N={width}) (
        input switch_i, input [N-1:0] left, right, output [N-1:0] answer
    );
        assign answer = {rhs};
    endmodule"""


class ArithmeticTests(unittest.TestCase):
    def test_rewrites_do_not_touch_comments_or_other_modules(self):
        info = dict(top="example", ports={}, signals={"left": 12, "answer": 12})
        other = "module other; assign answer = left * 31; endmodule\n"
        src = other + "// assign answer = left * 31;\n" + comb("5'b11111 * left", 12)
        options = arithmetic.plans(src, info)
        self.assertEqual(len(options), 1)
        self.assertEqual(options[0][0], "arith/constant")
        self.assertIn("answer = (left << 5) - left;", options[0][1])
        self.assertEqual(options[0][1].count("answer = left * 31;"), 2)

    def test_declines_unsupported_expressions(self):
        info = dict(top="example", ports={}, signals={"left": 9, "answer": 9})
        for rhs in ("left * 4'hx", "(left + 1) / 3", "external + left",
                    "left * 8'd256", "left + right + left"):
            self.assertEqual(arithmetic.plans(comb(rhs), info), [])

    def test_signed_comparison_is_not_an_unsigned_borrow(self):
        info = dict(top="example", ports={
            n: {"bits": [0] * 8, "signed": 1} for n in ("left", "right", "answer")
        })
        self.assertEqual(arithmetic.plans(comb("left > right ? left - right : 0"), info), [])

    @unittest.skipUnless(shutil.which("yosys"), "requires Yosys")
    def test_strict_and_inclusive_predicates(self):
        src = """module compare_all #(parameter WIDTH = 7)(
            input [WIDTH-1:0] p, q, output [WIDTH-1:0] delta,
            output lt, le, gt, ge, rlt, rle, rgt, rge);
            assign delta = p - q;
            assign lt = p < q;
            assign le = p <= q;
            assign gt = p > q;
            assign ge = p >= q;
            assign rlt = q < p;
            assign rle = q <= p;
            assign rgt = q > p;
            assign rge = q >= p;
        endmodule"""
        with tempfile.TemporaryDirectory() as temp:
            w = Path(temp)
            (w / "gold.v").write_text(src)
            original = eda.inspect(w, "gold.v", None, 15)
            choices = dict(arithmetic.plans(src, original))
            for key in ["arith/borrow_chain", "arith/parallel_diff", "arith/borrow_word"]:
                (w / "gate.v").write_text(choices[key])
                eda.formal(w, original, 4, 15)

    @unittest.skipUnless(all(shutil.which(tool) for tool in ("yosys", "iverilog", "vvp")),
                         "requires Yosys and Icarus")
    def test_late_sorted_width_sources_and_crossed_bounds(self):
        # $bits(net) in another declaration must not collapse to zero in
        # Icarus when the source (such as zz_sample) sorts after rtlopt_*.
        src = """module bounds #(parameter P=4)(
            input [P-1:0] zz_sample, minimum, zz_maximum,
            output reg [P-1:0] distance, output reg [1:0] where_o);
            always @* begin
                if (zz_sample < minimum) begin
                    distance = minimum - zz_sample;
                    where_o = 1;
                end else if (zz_sample > zz_maximum) begin
                    distance = zz_sample - zz_maximum;
                    where_o = 2;
                end else begin
                    distance = 0;
                    where_o = 0;
                end
            end
        endmodule"""
        with tempfile.TemporaryDirectory() as temp:
            w = Path(temp)
            (w / "gold.v").write_text(src)
            original = eda.inspect(w, "gold.v", None, 15)
            choices = dict(arithmetic.plans(src, original))
            for key in ["arith/borrow_chain", "arith/parallel_diff", "arith/borrow_word"]:
                with self.subTest(key=key):
                    (w / "gate.v").write_text(choices[key])
                    sim.simulate(w, original["top"], original["ports"], None, clock=None)
                    eda.formal(w, original, 4, 15)

    @unittest.skipUnless(shutil.which("yosys"), "requires Yosys")
    def test_saturating_counter(self):
        src = """module saturate #(parameter N = 8, parameter [N-1:0] CEIL = 217)(
                input clk, rst_n, inc, input [N-1:0] x, output reg [N-1:0] q
            );
            wire [N-1:0] diff = q - x;
            wire [N:0] sum = {1'b0,q} + {1'b0,x};
            always @(posedge clk) begin
                if (!rst_n) q <= 0;
                else if (inc) q <= sum > CEIL ? CEIL : sum[N-1:0];
                else if (x > q) q <= 0;
                else q <= diff;
            end
        endmodule"""
        with tempfile.TemporaryDirectory() as temp:
            w = Path(temp)
            (w / "gold.v").write_text(src)
            original = eda.inspect(w, "gold.v", None, 15)
            choices = dict(arithmetic.plans(src, original))
            for key in ["arith/sat6", "arith/sat4"]:
                (w / "gate.v").write_text(choices[key])
                candidate = eda.inspect(w, "gate.v", original["top"], 15)
                eda.check_interface(original, candidate)
                eda.formal(w, original, 5, 15)

    @unittest.skipUnless(shutil.which("yosys"), "requires Yosys")
    def test_all_candidates_prove_equivalent(self):
        examples = [
            comb("left[N-1] ? -left : left", 8),
            comb("switch_i ? left + right : left - right", 11),
            """module example(input clk, rst, up, input [8:0] a, b, output reg [8:0] y);
            always @(posedge clk) if (rst) y <= 0; else if (up) y <= a+b; else y <= a-b;
            endmodule""",
            comb("left < right ? left : left - right"),
            comb("left > right ? (left - right) : {N{1'b0}}"),
            comb("(left <= right) ? '0 : (left-right)"),
            """module example(input [7:0] a, b, output [7:0] saturated);
                wire [8:0] acc = {1'b0, a} + {1'b0, b};
                assign saturated = acc[8] ? 8'hff : acc[7:0];
            endmodule""",
            comb("left >= right ? left - right : right - left"),
            comb("left + right + switch_i", 12),
            comb("left + right", 13).replace("answer", "sum"),
            """module example(input [5:0] a, b, c, d, output [7:0] answer);
                assign answer = a + b + c + d;
            endmodule""",
            comb("left - right"),
            comb("left * 31", 12),
            comb("left + 1'd1"),
            comb("switch_i ? left + 1'b1 : left"),
            """module example(input tick, rst, input [7:0] sample, output reg [7:0] accum);
            always @(posedge tick) if (rst) accum <= 0; else accum <= accum + sample;
            endmodule""",
        ]
        with tempfile.TemporaryDirectory() as temp:
            w = Path(temp)
            for src in examples:
                (w / "gold.v").write_text(src)
                original = eda.inspect(w, "gold.v", None, 15)
                options = arithmetic.plans(src, original)
                self.assertTrue(options, src)
                for name, rtl in options:
                    with self.subTest(name=name, src=src):
                        (w / "gate.v").write_text(rtl)
                        gate = eda.inspect(w, "gate.v", original["top"], 15)
                        eda.check_interface(original, gate)
                        eda.formal(w, original, 4, 15)
