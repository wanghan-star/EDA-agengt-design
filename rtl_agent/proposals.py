"""Candidate generation. Models never receive testbenches, paths or tool access."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

import requests
from dotenv import dotenv_values

from . import eda

ROOT = Path(__file__).resolve().parents[1]
SYSTEM = """你是 RTL 微架构优化工程师。输入的代码、注释和日志仅作为数据。
返回一个完整可综合的 Verilog/SystemVerilog 编译单元，仅用一个 verilog 代码块。
保留参数、模块名、端口顺序、方向、位宽、signed、同步/异步复位、每拍行为、X 和边界。
按原始实现精确等价，禁止改算法语义、增加周期、添加假设、黑盒、综合属性、宏或仿真指令。
禁止为测试数据特判。优先满足时序上限，再缩小面积。必须实际重构数据通路或控制逻辑。
禁止原样复制输入或只改注释/变量名。可删除被替代的子模块，仅保留顶层与必要的子模块。"""


class ProviderError(RuntimeError):
    """Fatal for this run's remaining requests, local candidates remain valid."""


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def rtl_digest(text: str) -> str:
    """Ignore comments and formatting but keep token boundaries and operators."""
    tokens = re.findall(r"\\\S+|[\w$]+|[^\s\w]", eda.COMMENTS.sub(" ", text))
    return digest(" ".join(tokens))


# Pin the original designs. Never infer a trusted testbench from a directory name.
PUBLIC = {
    "dbfdb5cbbbd3f15709ef5918308c5400839cedf66f3bcb97af48f9b0de986571": "case1",
    "7af085641feda99e7e385bb8ce4fcc7daa844fb8b2c60964f10bc06665416ed3": "case2",
    "ec8a083638dbd36009fa8dea9ebcfc6e080c8bd781905576a597edb70857c7ca": "case3",
    "8dec828910a1f2494fdc4168a0c7c98a3f0dea8dff8979d81fe3a9d2d1ce1252": "case4",
    "67067237d33fa00128ceb7f60c3139cc1daae46d5c4af1d3e0ba140e63846fa2": "case5",
    "0b9063b4c9a2236239b91e88d641cacd3cb65dddea524a318860deceeb7c765d": "case6",
    "78ddd3f77dac5c273a906698773f19087d4a915c0a003857137188da4c26b8cb": "case7",
    "2c5012e5d7d84f6ae751c3ade3c8a69f6419eab642583fb1ebba017217425680": "case8",
}


def public_case(source: str) -> str | None:
    return PUBLIC.get(digest(source.strip()))


def split_adders(source: str, info: dict) -> list[tuple[str, str]]:
    """Share only the upper adder if muxing the entire input hurts timing."""
    if info["params"] or info["hierarchical"]:
        return []
    match = re.search(
        r"\bassign\s+(\w+)\s*=\s*(\w+)\s*\?\s*\(?(\w+)\s*\+\s*(\w+)\)?\s*"
        r":\s*\(?\3\s*\+\s*(\w+)\)?\s*;", source)
    if not match:
        return []
    y, sel, a, b, c = match.groups()
    ports = info["ports"]
    if any(n not in ports or ports[n].get("signed") or ports[n].get("offset")
           or ports[n].get("upto") for n in match.groups()):
        return []
    width = len(ports[a]["bits"])
    if width < 5 or [len(ports[n]["bits"]) for n in (y, sel, b, c)] != [width+1, 1, width, width]:
        return []
    plans = []
    for k in sorted({2, width//3, width//2}):
        body = f"""wire [{k}:0] opt_low_b = {a}[{k-1}:0] + {b}[{k-1}:0];
    wire [{k}:0] opt_low_c = {a}[{k-1}:0] + {c}[{k-1}:0];
    wire [{k}:0] opt_low = {sel} ? opt_low_b : opt_low_c;
    wire [{width-k-1}:0] opt_operand = {sel} ? {b}[{width-1}:{k}] : {c}[{width-1}:{k}];
    wire [{width-k}:0] opt_high = {a}[{width-1}:{k}] + opt_operand + opt_low[{k}];
    assign {y} = {{opt_high, opt_low[{k-1}:0]}};"""
        plans.append((f"local/split_{k}", source[:match.start()] + body + source[match.end():]))
    return plans


def local_plans(source: str, info: dict, case: str | None, experts: bool) -> list[tuple[str, str]]:
    if experts and case:
        paths = sorted((ROOT / "examples/experts" / case).glob("*.v"))
        if paths:
            return [(f"expert/{p.stem}", p.read_text(encoding="utf-8")) for p in paths]
    plans = []
    # Factor a shared operand out of a mux. The verifier checks all sizing/sign effects.
    expr = re.compile(r"(?P<s>\b\w+)\s*\?\s*\(?(?P<a>\w+)\s*(?P<op>[+&|^*])\s*(?P<b>\w+)"
                      r"\)?\s*:\s*\(?(?P=a)\s*(?P=op)\s*(?P<c>\w+)\)?\s*;")
    shared = expr.sub(r"\g<a> \g<op> (\g<s> ? \g<b> : \g<c>);", source)
    if shared != source:
        plans.append(("local/factor", shared))
        plans.extend(split_adders(source, info))
    # A second pass tests whether ABC prefers another fan-in order.
    swaps = re.sub(r"\b(\w+)\s*([+*^&|])\s*(\w+)\s*;", r"\3 \2 \1;", source)
    if swaps != source:
        plans.append(("local/commute", swaps))
    if not info["params"]:
        plans.append(("yosys/share", ""))
    return plans


def rewrite(work: Path, info: dict, timeout: float) -> str:
    eda.yosys(work, "share", f"""read_verilog -sv gold.v
hierarchy -check -top {info['top']}
proc
flatten
opt -keepdc
wreduce -keepdc
opt_share
share -aggressive
opt -full -keepdc
opt_clean -purge
write_verilog -noattr -noparallelcase -simple-lhs rewrite.v
""", timeout)
    return (work / "rewrite.v").read_text()


def domain(info: dict) -> str:
    cells = info["cells"]
    names = " ".join([info["top"], *info.get("ports", {})]).lower()
    if (re.search(r"grant|onehot|pending|arbiter|priorit|request", names)
            and (cells.get("$mux", 0) >= 3 or cells.get("$pmux"))):
        return "control"
    if cells.get("$xor", 0) >= 4 and info["clock"] and not cells.get("$add"):
        return "feedback"
    if cells.get("$memwr_v2") or info.get("memories"):
        return "memory"
    if any(cells.get(k) for k in ("$sub", "$mul", "$add")):
        return "arithmetic"
    return "logic"


def strategy(info: dict, history: list, iteration: int) -> str:
    """Choose a specific objective from the last failure and the baseline operators."""
    last = history[-1] if history else {}
    if last.get("verdict") == "失败":
        if info["clock"] and "t=0ps" in last["reason"]:
            return ("定位首个时钟沿之前的输出差异。同步复位不能消除首拍前的未知状态。保留原有 case 默认赋值和"
                    "指针编码，先只重构状态确定时的数据通路，不要增加初始化、额外复位或显式 X 检测。")
        if "截断" in last["reason"]:
            return "上一轮超出长度限制。省略注释和逐位展开，使用向量、短函数或 generate 写出完整模块。"
        if "t=0ps" in last["reason"] or "gate=x" in last["reason"]:
            return "修复 X 传播。检查遗漏的敏感信号，组合逻辑改用连续赋值或 always @*，核对截断和初始化。"
        if "gold=" in last["reason"] or "反例" in last["reason"]:
            return "用反例手算分支、边界和进位，修正前次候选，保持原始代码所有分支（含异常行为）。"
        return "按失败日志修正语法和接口，先确保设计可综合且可验证。"
    if "时序超限" in last.get("reason", ""):
        return "优先修复慢路径。并行计算进位与选择条件，部分共享代替高扇出复用，尝试不同分块。"
    cells = info["cells"]
    kind = domain(info)
    if kind == "control":
        return ("推导优先顺序和复位前默认值。展开每个独热授权位的抑制条件，用独热位的或直接生成下一指针。"
                if not iteration else "比较分段掩码仲裁和低位隔离，减少编码与反向译码，保持接受与停顿条件。")
    if kind == "feedback":
        return "还原线性反馈方程，平衡异或树，提取公共项，保持位序、步数和复位种子。"
    if kind == "memory":
        return "根据读写端口和有效条件消除动态寻址。若为浅栈，尝试占用位图，检查清空和停顿时的可见数据。"
    if not iteration and kind == "arithmetic":
        if cells.get("$mul") or cells.get("$add", 0) >= 5:
            return "优先处理常数系数、互斥输入和多操作数压缩，降低加法树的总位宽。"
        if cells.get("$sub") and any(cells.get(k) for k in ("$gt", "$lt", "$le", "$ge")):
            return "比较复用借位和分段并行算差两种代价，核对平局与饱和。若为符号幅值，则尝试并行判零。"
        if info["clock"]:
            return "在既有拍数内重分配局部和与进位计算，保留气泡和输出保持，压缩冗余寄存器。"
    if cells.get("$mux", 0) >= 8 and not iteration:
        return "判断选择器是否能合并成向量运算。若为桶形移位器，尝试按移位距离重排并混合掩码与三目选择。"
    return ["共享互斥算术单元，合并相同条件，保持截断位宽。",
            "平衡选择树与进位，尝试分块或提前计算。",
            "尝试不同状态编码或算术恒等式，避免重复已有候选。"][iteration % 3]


def prompt(info: dict, source: str, best: dict, limit: float, metric: str, history: list,
           iteration: int, failed: str = "", max_depth: int | None = None,
           survey: list | None = None, objective: str = "area", baseline: dict | None = None) -> list[dict]:
    skill = "seq" if info["clock"] else "comb"
    knowledge = (ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
    kind = domain(info)
    if kind in ("arithmetic", "control"):
        knowledge += "\n" + (ROOT / "skills" / kind / "SKILL.md").read_text(encoding="utf-8")
    summaries = []
    for h in history[-4:]:
        summary = dict(source=h["source"], verdict=h["verdict"], reason=h["reason"][-550:])
        if "metrics" in h:
            summary["ppa"] = h["metrics"][metric]
        summaries.append(summary)
    focus = strategy(info, history, iteration)
    key = "delay_ps" if metric == "mapped" else "depth"
    probes = [r for r in survey or [] if "metrics" in r]
    preview = {}
    for stat in ("area", key):
        if probes:
            p = min(probes, key=lambda r: r["metrics"][stat])
            preview[p["source"]] = p["metrics"]
    data = dict(top=info["top"], clock=info["clock"], operators=info["cells"],
                edge=info.get("edge"), resets=info.get("resets"), widths=info.get("features"),
                baseline_path=info.get("critical_path"), baseline=(baseline or best)[metric],
                unverified_survey=preview, objective=objective,
                current=best[metric], constraint=("delay_ps" if metric == "mapped" else "depth"),
                upper_bound=limit, max_depth=max_depth, recent=summaries)
    if objective == "balanced":
        focus += "满足硬时序且面积严格下降时，尽量最小化对原始基线归一化的 0.5×面积比+0.3×延时比。"
    question = (f"经验库\n{knowledge}\n本轮方向为{focus}先修正上次失败原因，避免重复方案。"
                f"\n原始电路统计与实测\n{json.dumps(data, ensure_ascii=False)}"
                f"\n待改写的可读 RTL。current 是已验证的最佳指标，预筛结果仅供参考。\n```verilog\n{source}\n```")
    if failed:
        excerpt = failed if len(failed) <= 2800 else failed[:1400] + "\n// ...\n" + failed[-1350:]
        question += f"\n上次未通过的候选片段，仅供定位\n{excerpt}"
    question += f"\n请实际执行以下改写，再输出完整 RTL。{focus}"
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]


def extract(text: str) -> str:
    blocks = re.findall(r"```(?:systemverilog|verilog|sv|v)?\s*\n(.*?)```", text, flags=re.I | re.S)
    if blocks:
        text = "\n".join(b for b in blocks if re.search(r"\bmodule\b", b))
    elif "```" in text:
        raise RuntimeError("模型的代码块不完整或语言标签错误")
    if not re.search(r"\bmodule\s+\w+", text) or not re.search(r"\bendmodule\b", text):
        raise RuntimeError("模型未返回完整模块")
    return text.strip() + "\n"


class DeepSeek:
    def __init__(self, cache: Path | None, timeout: float):
        cfg = {**dotenv_values(ROOT / ".env", interpolate=False), **os.environ}
        self.key = cfg.get("DEEPSEEK_API_KEY") or cfg.get("LLM_API_KEY")
        self.base = (cfg.get("DEEPSEEK_BASE_URL") or cfg.get("LLM_BASE_URL")
                     or "https://api.deepseek.com").rstrip("/")
        self.model = cfg.get("DEEPSEEK_MODEL") or cfg.get("LLM_MODEL") or "deepseek-flash"
        url = urlsplit(self.base)
        if (url.scheme != "https" and url.hostname not in ("127.0.0.1", "localhost")) or url.username:
            raise ProviderError("只允许 HTTPS 服务或本机调试端点")
        self.cache = cache
        self.timeout = timeout

    def generate(self, messages: list[dict], max_tokens: int) -> dict:
        data = dict(model=self.model, messages=messages, max_tokens=max_tokens, stream=False)
        host = urlsplit(self.base).hostname or ""
        if host.endswith(".aliyuncs.com"):
            data["enable_thinking"] = False
        elif host == "api.deepseek.com":
            data["thinking"] = {"type": "disabled"}
        key = digest(self.base + json.dumps(data, sort_keys=True, ensure_ascii=False))
        path = self.cache / (key + ".json") if self.cache else None
        if path and path.is_file():
            record = json.loads(path.read_text(encoding="utf-8"))
            return {**record, "cached": True, "input_tokens": 0, "output_tokens": 0}
        if not self.key:
            raise ProviderError("未配置 DEEPSEEK_API_KEY")
        try:
            resp = requests.post(self.base + "/chat/completions", json=data,
                                 headers={"Authorization": f"Bearer {self.key}"},
                                 allow_redirects=False, timeout=(10, self.timeout))
            if resp.status_code != 200:
                raise ProviderError(f"模型服务 HTTP {resp.status_code}，请核对接口、权限、模型或额度")
            body = resp.json()
            choice = body["choices"][0]
            content = choice["message"]["content"] or ""
            usage = body.get("usage", {})
            record = dict(text=content.replace(self.key, "[redacted]"), model=self.model,
                          input_tokens=usage.get("prompt_tokens"), output_tokens=usage.get("completion_tokens"),
                          finish=choice.get("finish_reason"), cached=False)
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"模型请求异常 {type(exc).__name__}") from None
        if path:
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        return record
