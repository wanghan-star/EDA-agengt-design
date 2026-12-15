# LangGraph RTL 优化 Agent

Agent 从输入的 Verilog 或 SystemVerilog 出发，现场生成候选。LangGraph 调度结构分析、候选生成、差分仿真、形式检查和 Yosys 映射，按实测结果决定继续改写还是保留当前实现。

## 运行

项目在 Ubuntu 和 Windows 的 WSL Ubuntu 上运行。工具链使用 Python 3.11 以上、Yosys、ABC 和 Icarus Verilog。首次安装会创建隔离环境，下载并校验 Nangate45 Liberty 工艺库。

```bash
sudo apt install yosys iverilog python3 python3-venv
bash setup.sh
bash run_demo.sh --baseline examples/unseen/rtl.v --search deep --objective balanced
```

Windows 在项目根目录运行。相对路径从项目根目录解析。

```powershell
wsl.exe -d Ubuntu -- bash -lc "bash setup.sh"
.\run.ps1 --all --mode offline --search deep --objective area --jobs 4 --outdir out/v4-public
.\run.ps1 --all --mode hybrid --search deep --objective area --rounds 1 --max-tokens 3072 --jobs 3 --outdir out/v4-hybrid
.\run.ps1 --batch benchmarks/blind --search deep --objective area --jobs 2 --outdir out/v4-regression
```

Linux 下用 `bash run_demo.sh` 替换 `.\run.ps1`。`--batch` 读取子目录的 `rtl.v` 或 `rtl.sv`，也支持同目录下各自独立的顶层文件。训练或调试时可用单例 `--baseline path/to/rtl.sv --top module_name`。

| 模式 | 生成过程 |
|---|---|
| `offline`（默认） | 按输入电路的算子、位宽和连接关系生成局部重写，结合 Yosys 通用变换搜索 |
| `deepseek` | 每轮在线请求模型生成，读取相应 Skill，使用验证与综合反馈改进 |
| `hybrid` | 本地搜索后，模型结合实测和失败记录进一步生成，深搜可再次优化通过功能检查的模型输出 |

在线模式从项目根目录 `.env` 或环境变量读取 `DEEPSEEK_API_KEY`、`DEEPSEEK_BASE_URL` 和 `DEEPSEEK_MODEL`。可参考 [.env.example](.env.example)，百炼使用个人工作空间的 OpenAI 兼容地址。模型将收到允许发送的设计源码、经验文档、结构摘要和必要的失败反馈。每次模型调用都发出新请求。通过 `--rounds`、`--max-tokens`、`--patience` 控制资源开销。

## Agent 如何决策

```mermaid
flowchart LR
  A[输入 RTL 与基线测量] --> B{计划}
  B --> C[本次结构搜索与预筛]
  C --> B
  B --> D[生成候选]
  D --> E[接口、差分仿真与形式检查]
  E -->|通过| F[完整综合与时序复测]
  F --> G[评审与记录]
  E -->|失败| G
  D -->|重复或异常| G
  G --> B
  B -->|结束| H[输出最佳 RTL 与证据]
```

[图编排](rtl_agent/graph.py)的每次执行都从原始设计建立状态。候选来源限于本次输入产生的结构变换、本轮模型回复和本次执行中的派生改写。每轮验证都与最初输入比较。公开题附带的仿真平台和首拍约束由命令行入口按随附文件路径加载，作用于验证环节。外部目录中相同的文件名不会触发课程测试台。

[结构搜索](rtl_agent/search.py)结合[算术改写](rtl_agent/arithmetic.py)、[优先选择逻辑](rtl_agent/priority.py)和通用逻辑分解。例如，遇到纯选择器网络时会对各控制值追踪输出位的连接，确认所有数据位和填充值的一致性后才探索等价结构。预筛估计值仅用于排序，入围者必须通过独立验证和完整复测。

深搜会在[算术与反馈分析](rtl_agent/cones.py)中识别共享操作数、加减选择、未知分支和寄存器反馈，按实际位宽划分数据路径。对于有明显面积收益但时序略超限的候选，会尝试另一种逻辑分解再测量。

[时序协议分析](rtl_agent/protocol.py)通过有效位寄存器链推导延迟，并在 Icarus 中注入数据标记、连续事务、复位和停顿。观测与预期行为吻合时，生成不同分段的流水加法或不同深度的栈存储候选。探测只用于形成假设，无法识别时仍运行常规搜索。对固定宽度改写，遇到支持的参数化模块头会保留其他参数取值下的原始实现。

[模型策略](rtl_agent/proposals.py)按当前电路和最近一轮的结果选择经验文档。文档描述适用前提、观测方法、资源取舍与反例构造。具体结构、位宽和控制条件由当前设计推导。

| Skill | 关注的问题 |
|---|---|
| [组合逻辑](skills/comb/SKILL.md) | 哪些运算有真实依赖，哪些选择条件能安全重排？ |
| [时序逻辑](skills/seq/SKILL.md) | 复位、反压、停顿和状态更新会在哪一拍影响输出？ |
| [数值运算](skills/arithmetic/SKILL.md) | 哪些中间位会影响进位、舍入、饱和或异常标志？ |
| [控制逻辑](skills/control/SKILL.md) | 哪些事件能够同时发生，优先级和控制扇出如何影响代价？ |
| [实验反馈](skills/feedback/SKILL.md) | 如何根据失败波形、超时或面积时序冲突选择下一轮假设？ |

## 测量与验收

- `--search fast` 使用轻量改写，`auto` 默认为通用结构搜索，`deep` 扩大变换组合，在没有合格候选时追加逻辑分解搜索。
- `--metric mapped` 默认采用 Yosys 统计含触发器的标准单元面积，ABC 使用 BUF_X1 驱动及 5 fF 负载估计组合延迟。`--max-delay-ps` 默认取原始延迟，`--max-depth` 可增加深度限制。`--metric course` 使用展开层次后的课程 Demo 面积和逻辑深度。切换工艺时传 `--lib`，按需调整 `--driver` 和 `--load-ff`。
- 严格缩小面积且满足时序后，`--objective area` 默认按面积选优，`balanced` 最小化相对原始设计的 `0.5 × 面积比 + 0.3 × 延迟比`。验证失败或超时的候选淘汰。缺少合格候选时输出原始设计。
- [接口与形式检查](rtl_agent/eda.py)比较端口和默认参数。组合电路采用 SAT 或 ABC CEC。时序默认 `--steps 8` 有界检查，`--induct` 可要求归纳成功。`--init NAME=0` 可补充首步约束。课程栈设计的额外首拍使能条件记在 [测试台配置](case/tb/case6_init.json)。
- [差分仿真](rtl_agent/sim.py)检查逐时刻输出，保留可观察的 X/Z。单例可用 `--tb-file` 指定可信测试台，实例名为 `tb.dut`。默认只验证默认参数与指定有界范围，时序形式检查使用确定输入。ABC 延迟估计不含布线寄生与完整时钟约束。
- 支持单文件可展开设计和输入端口直接驱动的单时钟上升沿或下降沿。多时钟、混合边沿、锁存器、双向端口和外部 include 超出当前支持范围。

## 实测与复核

V4 使用面积优先目标和输入设计的延时上限。公开题各项均以自身原版为分母，再对 8 例等权平均。截图参考值为面积下降 11.95%、延时下降 7.28%。

| 运行 | 面积和延时同时下降 | 平均面积降幅 | 平均延时降幅 | 模型 token |
|---|---:|---:|---:|---:|
| [公开题，DeepSeek 混合搜索](results/hybrid-v4.md) | 8/8 | 13.68% | 12.08% | 30,710 |
| [公开题，离线深搜](results/area-v4.md) | 8/8 | 13.51% | 11.39% | 0 |
| [自制回归组，离线深搜](results/regression-v4.md) | 8/8 | 8.03% | 10.32% | 0 |

混合搜索每例请求一次 DeepSeek。累加器的模型方案先因延时 370.47 ps 超限被淘汰，随后图中的再综合分支对该方案做逻辑分解。新候选通过验证，最终面积 155.876、延时 336.03 ps。其余 7 例获选 RTL 与同批离线输出逐字节相同。模型回复会有波动，已验证的本地结果始终参与比较。

混合搜索中，移位器、栈和流水加法器的两项降幅都超过参考。组合除法器的面积和延时分别下降 4.62% 和 1.02%，与参考差距最大。自制回归组参与过开发，无法据此推算课程隐藏题成绩。V3 历史数据见[均衡目标离线记录](results/public.md)和[同版混合记录](results/hybrid.md)。

`out/<批次>/<用例>/` 包含当前执行的 `optimized.v`、`report.md`、`report.json`、`flow.mmd` 和 `runs/`。仓库中的 [results](results) 保存指标、输入指纹、候选来源、Skill 名称、模型用量与验证结论。前述报告可通过下面的命令复核，运行长序列脚本前先生成公开题批次。

```bash
~/.venvs/eda-work/bin/python -m unittest discover -s tests -v
python3 scripts/compare.py out/v4-public results/area-v4
python3 scripts/compare.py out/v4-hybrid results/hybrid-v4
python3 scripts/compare.py out/v4-regression results/regression-v4
python3 scripts/stress_sequential.py --results out/v4-public
python3 scripts/exhaustive_case8.py --results out/v4-public
python3 scripts/check_holdout.py
python3 scripts/check_final.py
```

`scripts/compare.py` 核对输出与本次原始输入或获选候选的内容，生成 Markdown 和 JSON 测量记录。长序列脚本直接读取该次运行输出。case6 和 case7 分别检查 262,921 与 67,873 拍，case8 在固定握手时序下核对 131,072 组符号及操作数组合。

[方案报告](output/pdf/RTL优化Agent方案报告.pdf) · [课程原始设计与测试台](https://github.com/alex00153/opti_demo/tree/f6380d5996c515b34ae791de821a6c04987f6cec) · [课程 MIT 许可](case/LICENSE) · [Nangate45 工艺库来源](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/tree/master/flow/platforms/nangate45)
