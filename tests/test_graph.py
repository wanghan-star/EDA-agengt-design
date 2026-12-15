"""Regression tests for the LangGraph control flow. No network or credentials required."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from rtl_agent import proposals
from rtl_agent.graph import Options, assess, optimize
from rtl_agent.proposals import ROOT, DeepSeek, ProviderError


RTL = "module add(input [7:0] a, b, output [7:0] y); assign y = a+b; endmodule"
LIB = ROOT / "tech/NangateOpenCellLibrary_typical.lib"


def reply(text):
    return dict(text=text, model="local_test", input_tokens=10, output_tokens=30,
                finish="stop", cached=False)


class PolicyTests(unittest.TestCase):
    def test_ppa_guard(self):
        base = {"mapped": dict(area=10, delay_ps=25, depth=4)}
        for area, delay, depth, ok in [(7, 26, 3, False), (10, 20, 4, False),
                                        (9, 25, 4, True), (8, 22, 5, False)]:
            m = {"mapped": dict(area=area, delay_ps=delay, depth=depth)}
            self.assertEqual(assess(m, base, base, 25, "mapped", 4)[0], ok)

    def test_rtl_blocks_and_dedup(self):
        self.assertEqual(proposals.extract(f"```sv\n{RTL}\n```").strip(), RTL)
        self.assertEqual(proposals.rtl_digest(RTL), proposals.rtl_digest("// x\n" + RTL.replace("+", " + ")))
        with self.assertRaises(RuntimeError):
            proposals.extract("```verilog\n" + RTL)

    @patch("rtl_agent.proposals.dotenv_values", return_value={})
    @patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test-secret", "DEEPSEEK_MODEL": "test",
                             "DEEPSEEK_BASE_URL": "http://localhost:8888/v1"})
    @patch("rtl_agent.proposals.requests.post")
    def test_cache_and_http_errors(self, post, _):
        post.return_value = Mock(status_code=200)
        post.return_value.json.return_value = dict(
            choices=[dict(message={"content": RTL}, finish_reason="stop")],
            usage={"prompt_tokens": 3, "completion_tokens": 5})
        with tempfile.TemporaryDirectory() as d:
            client = DeepSeek(Path(d), 20)
            self.assertEqual(client.generate([], 50)["input_tokens"], 3)
            cached = client.generate([], 50)
            self.assertTrue(cached["cached"])
            self.assertEqual(cached["output_tokens"], 0)
            self.assertEqual(post.call_count, 1)
            self.assertNotIn("test-secret", next(Path(d).glob("*.json")).read_text())
            post.return_value.status_code = 401
            with self.assertRaisesRegex(ProviderError, "HTTP 401"):
                client.generate([], 51)


@unittest.skipUnless(LIB.exists(), "run setup.sh first")
class AgentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.rtl = root / "design.sv"
        self.rtl.write_text(RTL)
        self.opt = Options(self.rtl, root / "out", LIB, mode="deepseek", rounds=2)

    @patch("rtl_agent.graph.proposals.DeepSeek")
    def test_failure_route_and_best_fallback(self, api):
        model = api.return_value
        model.model = "local_test"
        model.generate.side_effect = [reply(RTL.replace("a+b", "a-b")), reply("//same\n" + RTL)]
        result = optimize(self.opt)
        self.assertEqual(result["winner"], "baseline")
        self.assertEqual(result["tokens"], 80)
        self.assertEqual([h["verdict"] for h in result["trials"]], ["失败", "跳过"])
        self.assertIn("gold=", model.generate.call_args.args[0][1]["content"])
        folder = self.opt.out / result["trace"]
        self.assertFalse((folder / "try_01/mapped.log").exists())
        self.assertEqual((self.opt.out / "optimized.v").read_text(), RTL)
        self.assertIn("review --> plan", (self.opt.out / "flow.mmd").read_text())

    @patch("rtl_agent.graph.proposals.DeepSeek")
    def test_provider_failure_stops_early(self, api):
        model = api.return_value
        model.model = "local_test"
        model.generate.side_effect = ProviderError("HTTP 401")
        result = optimize(self.opt)
        self.assertEqual(model.generate.call_count, 1)
        self.assertIsNone(result["tokens"])
        self.assertTrue(result["api_error"])
        self.assertFalse(result["improved"])

    def test_non_public_design(self):
        self.opt.mode = "offline"
        self.opt.source = ROOT / "examples/unseen/rtl.v"
        self.opt.experts = False
        self.opt.max_delay = 600.0
        result = optimize(self.opt)
        self.assertTrue(result["improved"])
        self.assertEqual(result["tokens"], 0)
        winner = next(t for t in result["trials"] if t["id"] == result["winner"])
        self.assertIn("SAT", winner["formal"])
        self.assertLess(result["final"]["mapped"]["area"], result["baseline"]["mapped"]["area"])
        self.assertEqual(result, json.loads((self.opt.out / "report.json").read_text()))


if __name__ == "__main__":
    unittest.main()
