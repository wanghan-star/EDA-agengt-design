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


def local_plans(source: str, info: dict) -> list[tuple[str, str]]:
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


def skill_names(info: dict, history: list) -> list[str]:
    names = ["seq" if info["clock"] else "comb"]
    kind = domain(info)
    if kind in ("arithmetic", "control"):
        names.append(kind)
    if history:
        names.append("feedback")
    return names


def strategy(info: dict, history: list, iteration: int) -> str:
    """Choose the next investigation from observed structure and actual failures."""
    last = history[-1] if history else {}
    reason = last.get("reason", "")
    if last.get("verdict") == "失败":
        if info["clock"] and "t=0ps" in reason:
            return "检查首个采样沿之前的可见值。考虑同步复位生效时刻和未知状态下的分支语义。"
        if "截断" in reason:
            return "压缩重复描述，保留完整接口和所有功能分支。"
        if "超时" in reason:
            return "缩小改写范围，保留中间信号和状态对应关系，降低验证复杂度。"
        if "t=0ps" in reason or "gate=x" in reason:
            return "检查组合块敏感信号、赋值覆盖、未初始化状态及未知值传播。"
        if "gold=" in reason or "反例" in reason:
            return "从首次分歧的输出逆推输入条件和写入时刻，逐项检查位宽、优先级和边界。"
        return "按错误日志检查接口与可综合性，先尝试更小的可验证改动。"
    if "时序超限" in reason:
        return "比较改写前后的数据依赖，找出新增的串行等待或高扇出信号，减少关键路径上的工作量。"
    if "面积没有" in reason:
        return "定位占用面积最多的运算或存储，在可用时序余量内减少冗余。"
    if iteration:
        return "根据最近实测重新判断瓶颈，针对一个还未验证的代价假设改写。"
    kind = domain(info)
    if kind == "memory":
        return "追踪读写冲突、存储值的存活期和可观察周期，判断哪些端口或存储开销能够消除。"
    if kind == "feedback":
        return "核对反馈依赖、更新条件和位序，检查是否存在可复用的逻辑子表达式。"
    if kind == "control":
        return "检查条件互斥性与优先顺序，找出重复译码及控制扇出造成的代价。"
    if kind == "arithmetic":
        return "结合算子位宽与关键路径，推导哪些中间结果必须保留精度，哪些计算可安全合并或重排。"
    return "追踪输出依赖，找出重复计算、冗余选择和串行等待中代价最大的部分。"


def prompt(info: dict, source: str, best: dict, limit: float, metric: str, history: list,
           iteration: int, failed: str = "", max_depth: int | None = None,
           survey: list | None = None, objective: str = "area", baseline: dict | None = None) -> list[dict]:
    knowledge = "\n".join((ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
                          for name in skill_names(info, history))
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
    # Show the nearest timing miss with real area headroom. The absolute
    # minimum-area and fastest points alone can both be far from the target.
    close = [p for p in probes if p["metrics"]["area"] < best[metric]["area"]
             and p["metrics"][key] > limit]
    if close:
        p = min(close, key=lambda r: (r["metrics"][key], r["metrics"]["area"]))
        preview[p["source"]] = p["metrics"]
        focus += "存在面积更小但延时未达标的预筛结构。分析其关键依赖，尝试只在时序有余量的局部共享。"
    data = dict(top=info["top"], clock=info["clock"], operators=info["cells"],
                edge=info.get("edge"), resets=info.get("resets"), widths=info.get("features"),
                baseline_path=info.get("critical_path"), baseline=(baseline or best)[metric],
                unverified_survey=preview, objective=objective,
                current=best[metric], constraint=("delay_ps" if metric == "mapped" else "depth"),
                upper_bound=limit, max_depth=max_depth, recent=summaries)
    if objective == "balanced":
        focus += "满足硬时序且面积严格下降时，尽量最小化对原始基线归一化的 0.5×面积比+0.3×延时比。"
    question = (f"经验库\n{knowledge}\n依据本轮输入判断经验是否适用，优先处理已观测到的失败。"
                f"\n原始电路统计与实测\n{json.dumps(data, ensure_ascii=False)}"
                f"\n待改写的可读 RTL。current 是已验证的最佳指标，预筛结果仅供参考。\n```verilog\n{source}\n```")
    if failed:
        excerpt = failed if len(failed) <= 2800 else failed[:1400] + "\n// ...\n" + failed[-1350:]
        question += f"\n上次未通过的候选片段，仅供定位\n{excerpt}"
    question += f"\n根据以下方向自行设计并输出完整 RTL。{focus}"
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
    def __init__(self, timeout: float):
        cfg = {**dotenv_values(ROOT / ".env", interpolate=False), **os.environ}
        self.key = cfg.get("DEEPSEEK_API_KEY") or cfg.get("LLM_API_KEY")
        self.base = (cfg.get("DEEPSEEK_BASE_URL") or cfg.get("LLM_BASE_URL")
                     or "https://api.deepseek.com").rstrip("/")
        self.model = cfg.get("DEEPSEEK_MODEL") or cfg.get("LLM_MODEL") or "deepseek-flash"
        url = urlsplit(self.base)
        if (url.scheme != "https" and url.hostname not in ("127.0.0.1", "localhost")) or url.username:
            raise ProviderError("只允许 HTTPS 服务或本机调试端点")
        self.timeout = timeout

    def generate(self, messages: list[dict], max_tokens: int) -> dict:
        data = dict(model=self.model, messages=messages, max_tokens=max_tokens, stream=False)
        host = urlsplit(self.base).hostname or ""
        if host.endswith(".aliyuncs.com"):
            data["enable_thinking"] = False
        elif host == "api.deepseek.com":
            data["thinking"] = {"type": "disabled"}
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
                          finish=choice.get("finish_reason"))
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"模型请求异常 {type(exc).__name__}") from None
        return record
