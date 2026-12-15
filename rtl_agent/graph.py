"""A bounded LangGraph search. Every candidate is checked against the original RTL."""
from __future__ import annotations

import re
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import eda, proposals, search
from .reports import write_case
from .sim import simulate


@dataclass
class Options:
    source: Path
    out: Path
    lib: Path
    top: str | None = None
    tb: Path | None = None
    mode: str = "offline"
    metric: str = "mapped"
    max_delay: float | None = None
    max_depth: int | None = None
    steps: int = 8
    induct: bool = False
    initial: dict[str, int] = field(default_factory=dict)
    driver: str = "BUF_X1"
    load: float = 5.0
    tool_timeout: float = 45
    model_timeout: float = 120
    rounds: int = 3
    max_tokens: int = 4096
    patience: int = 2
    experts: bool = True
    candidates: tuple[Path, ...] = ()
    cache: Path | None = None
    search: str = "auto"
    objective: str = "area"


class State(TypedDict, total=False):
    info: dict
    baseline: dict
    best: dict
    best_info: dict
    public_experts: bool
    explored: bool
    refining: bool
    survey: list[dict]
    best_rtl: str
    winner: str
    limit: float
    queue: list[tuple[str, str]]
    tb: Path | None
    initial: dict
    seen: set[str]
    history: list[dict]
    trial: dict
    llm_round: int
    stalled: int
    stop: str
    api_error: str
    start: float
    report: dict


def assess(metrics: dict, best: dict, baseline: dict, limit: float, metric: str,
           max_depth: int | None = None, objective: str = "area") -> tuple[bool, str]:
    m, b = metrics[metric], best[metric]
    key = "delay_ps" if metric == "mapped" else "depth"
    if m[key] > limit or (max_depth is not None and m["depth"] > max_depth):
        return False, "时序超限，减少串行选择、进位链或高扇出控制"
    if m["area"] >= baseline[metric]["area"]:
        return False, "面积没有严格下降，尝试复用互斥数据通路或消除冗余状态"
    if search.objective(m, baseline[metric], key, objective) >= search.objective(b, baseline[metric], key, objective):
        return False, "未优于当前已验证的最优方案"
    return True, "验证与时序通过，更新最优解"


def build_graph(opt: Options, work: Path, source: str):
    metric = opt.metric
    lib = work / "library.lib"
    shutil.copyfile(opt.lib, lib)
    provider = (None if opt.mode == "offline" else
                proposals.DeepSeek(opt.cache, opt.model_timeout))

    def measure(folder, name, info):
        return eda.measure(folder, name, info, lib, opt.tool_timeout, opt.driver, opt.load)

    def baseline(state: State):
        folder = work / "baseline"
        folder.mkdir()
        (folder / "gold.v").write_text(source)
        info = eda.inspect(folder, "gold.v", opt.top, opt.tool_timeout)
        scores = measure(folder, "gold.v", info)
        public = proposals.public_case(source)
        tb = opt.tb
        init = opt.initial.copy()
        if public:
            tb = tb or proposals.ROOT / "case/tb" / f"{public}_tb.v"
            # The public stack accepts synchronous reset only on enabled edges.
            if public == "case6":
                init.setdefault("EN", 1)
        plans = [("file/" + p.name, p.read_text(encoding="utf-8-sig")) for p in opt.candidates]
        info["critical_path"] = eda.critical_path(folder)
        expert = bool(public and opt.experts and opt.mode != "deepseek")
        if expert or (opt.search == "fast" and opt.mode != "deepseek"):
            plans.extend(proposals.local_plans(source, info, public, opt.experts))
        if metric == "mapped":
            limit = opt.max_delay if opt.max_delay is not None else scores[metric]["delay_ps"]
        else:
            limit = opt.max_depth if opt.max_depth is not None else scores[metric]["depth"]
        return dict(info=info, baseline=scores, best=scores, best_info=info, best_rtl=source, winner="baseline",
                    public_experts=expert, survey=[], refining=False,
                    explored=opt.mode == "deepseek" or opt.search == "fast" or (expert and opt.search == "auto"),
                    limit=limit, queue=plans, tb=tb, initial=init, history=[], seen={proposals.rtl_digest(source)},
                    llm_round=0, stalled=0, api_error="")

    def plan(state: State):
        idx = len(state["history"]) + 1
        trial = {"id": f"try_{idx:02}", "started": time.monotonic()}
        if state["queue"]:
            (name, text), *remaining = state["queue"]
            trial.update(source=name, rtl=text)
            return {"queue": remaining, "trial": trial}
        if not state["explored"]:
            return {"trial": {"survey": True}}
        if state["api_error"]:
            return {"stop": state["api_error"]}
        if provider is None or state["llm_round"] >= opt.rounds:
            return {"stop": "本地方案已评完" if provider is None else "达到模型轮次上限"}
        if state["stalled"] >= opt.patience:
            return {"stop": "连续多轮模型候选无改善"}
        trial.update(source="llm/" + provider.model,
                     strategy=proposals.strategy(state["info"], state["history"], state["llm_round"]))
        return {"trial": trial, "llm_round": state["llm_round"] + 1}

    def explore(state: State):
        queue, records = search.explore(state, opt, work, lib)
        print(f"{state['info']['top']} 预筛 {len(records)} 个不同结构，入围 {len(queue)} 个", flush=True)
        return {"queue": queue, "survey": state["survey"] + records, "explored": True, "refining": False}

    def generate(state: State):
        t = state["trial"].copy()
        folder = work / t["id"]
        folder.mkdir()
        (folder / "gold.v").write_text(source)
        error = ""
        try:
            if t["source"].startswith("llm/"):
                prev = state["history"][-1] if state["history"] else None
                failed = ""
                if prev and prev["verdict"] == "失败":
                    last = work / prev["id"] / "gate.v"
                    if last.exists():
                        failed = last.read_text()
                readable = state["best_rtl"]
                if ("Generated by Yosys" in readable or len(readable) > max(8000, len(source)*2)):
                    readable = source
                messages = proposals.prompt(state["info"], readable, state["best"],
                                            state["limit"], metric, state["history"],
                                            state["llm_round"] - 1, failed, opt.max_depth,
                                            state["survey"], opt.objective, state["baseline"])
                reply = provider.generate(messages, opt.max_tokens)
                text = reply.pop("text")
                t["usage"] = reply
                if reply["finish"] == "length":
                    raise RuntimeError("模型返回截断，请简化 RTL 或增大 --max-tokens")
                rtl = proposals.extract(text)
            elif t["source"] == "yosys/share" and not t.get("rtl"):
                t.pop("rtl", None)
                rtl = proposals.rewrite(folder, state["info"], opt.tool_timeout)
            else:
                rtl = t.pop("rtl")
            t["rtl_digest"] = proposals.rtl_digest(rtl)
            if t["rtl_digest"] in state["seen"]:
                t.update(verdict="跳过", reason="重复的 RTL，请换一种微架构")
            else:
                (folder / "gate.v").write_text(rtl)
        except proposals.ProviderError as exc:
            error = str(exc)
            t.update(verdict="失败", reason=error)
        except (RuntimeError, OSError, ValueError) as exc:
            t.update(verdict="失败", reason=str(exc))
        return {"trial": t, "api_error": error}

    def verify(state: State):
        t = state["trial"].copy()
        folder, info = work / t["id"], state["info"]
        try:
            gate = eda.inspect(folder, "gate.v", info["top"], opt.tool_timeout)
            eda.check_interface(info, gate)
            t["simulation"] = simulate(folder, info["top"], info["ports"], state["tb"],
                                       timeout=opt.tool_timeout, clock=info["clock"],
                                       resets=info["resets"], edge=info["edge"])
            t["formal"] = eda.formal(folder, info, opt.steps, opt.tool_timeout, opt.induct, state["initial"])
            t["gate"] = gate
        except (OSError, RuntimeError, ValueError) as exc:
            t.update(verdict="失败", reason=str(exc))
        return {"trial": t}

    def synthesize(state: State):
        t = state["trial"].copy()
        try:
            gate = t.pop("gate")
            scores = measure(work / t["id"], "gate.v", gate)
            accept, reason = assess(scores, state["best"], state["baseline"], state["limit"],
                                    metric, opt.max_depth, opt.objective)
            if accept:
                gate["critical_path"] = eda.critical_path(work / t["id"])
                t["accepted_info"] = gate
            t.update(metrics=scores, verdict="采纳" if accept else "淘汰", reason=reason)
        except (OSError, RuntimeError, ValueError) as exc:
            t.update(verdict="失败", reason=str(exc))
        return {"trial": t}

    def review(state: State):
        t = state["trial"].copy()
        t["seconds"] = round(time.monotonic() - t.pop("started"), 3)
        changes = {"history": state["history"] + [t]}
        if "rtl_digest" in t:
            changes["seen"] = state["seen"] | {t["rtl_digest"]}
        if t["verdict"] == "采纳":
            changes.update(best=t["metrics"], best_info=t.pop("accepted_info"),
                           best_rtl=(work / t["id"] / "gate.v").read_text(),
                           winner=t["id"], stalled=0)
            # The survey is ordered by the exact same cost and constraints.
            # Stop once its highest-ranked valid entry has been remeasured.
            if any(r.get("shortlisted") and r.get("rtl_digest") == t["rtl_digest"]
                   and r["metrics"] == t["metrics"][metric] for r in state["survey"]):
                changes["queue"] = []
        elif t["source"].startswith("llm/"):
            changes["stalled"] = state["stalled"] + 1
            if (not state["info"]["clock"] and t["verdict"] == "失败"
                    and "t=0ps" in t["reason"] and opt.mode == "hybrid"):
                rtl = (work / t["id"] / "gate.v").read_text()
                fixed = re.sub(r"\balways\s*@\s*\(\s*\w+(?:\s*(?:,|\bor\b)\s*\w+)*\s*\)",
                               "always @*", rtl)
                if rtl != fixed:
                    changes["queue"] = [("repair/sensitivity", fixed)] + state["queue"]
        if opt.mode == "hybrid" and opt.search == "deep" and t["source"].startswith("llm/") and "metrics" in t:
            m = t["metrics"][metric]
            key = "delay_ps" if metric == "mapped" else "depth"
            if m["area"] <= state["best"][metric]["area"] * 1.04 and m[key] <= state["limit"] * 1.15:
                changes.update(explored=False, refining=True)
        print(f"{state['info']['top']} {t['id']} {t['source']} {t['verdict']} "
              f"{t.get('metrics', {}).get(metric, t['reason'][:100])}", flush=True)
        return changes

    def finish(state: State):
        return {"report": write_case(opt, state, work)}

    graph = StateGraph(State)
    for fn in (baseline, plan, explore, generate, verify, synthesize, review, finish):
        graph.add_node(fn.__name__, fn)
    graph.add_edge(START, "baseline")
    graph.add_edge("baseline", "plan")
    graph.add_conditional_edges("plan", lambda s: "finish" if s.get("stop") else
                                ("explore" if s["trial"].get("survey") else "generate"),
                                ["finish", "generate", "explore"])
    graph.add_edge("explore", "plan")
    graph.add_conditional_edges("generate", lambda s: "review" if "verdict" in s["trial"] else "verify",
                                ["review", "verify"])
    graph.add_conditional_edges("verify", lambda s: "review" if "verdict" in s["trial"] else "synthesize",
                                ["review", "synthesize"])
    graph.add_edge("synthesize", "review")
    graph.add_edge("review", "plan")
    graph.add_edge("finish", END)
    return graph.compile()


def optimize(opt: Options) -> dict:
    start = time.monotonic()
    source = opt.source.read_text(encoding="utf-8-sig")
    if (opt.out / "optimized.v").resolve() == opt.source.resolve():
        raise ValueError("输出不能覆盖输入 RTL")
    with tempfile.TemporaryDirectory(prefix="rtl-opt-") as tmp:
        graph = build_graph(opt, Path(tmp), source)
        (Path(tmp) / "flow.mmd").write_text(graph.get_graph().draw_mermaid(), encoding="utf-8")
        result = graph.invoke({"start": start}, {"recursion_limit": 120 + 40*opt.rounds + 6*len(opt.candidates)})
        return result["report"]
