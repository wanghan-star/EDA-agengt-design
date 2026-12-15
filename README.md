# RTL 优化 Agent V2

用 Python 和 LangGraph 编排 RTL 生成、Icarus 差分仿真、Yosys 形式检查、标准单元映射与报告输出。可独立离线运行，也可让 DeepSeek 根据本地 Skill 和上一轮验证结果生成新方案。

**建议先看 [实测对比](out/compare.md)**。公开题包含 Codex 编写的候选，另外三批自制电路全部禁用了公开候选。第一次测评未通过时序的方案、模型反例以及保留原版的用例都计入记录。课程隐藏题未公开。

按每例原始 RTL 为基线，在 Yosys 0.52 与 Nangate45 上实测，公开 8 例均衡模式等权平均面积下降 **12.23%**，ABC 估算延时下降 **17.80%**。面积优先模式对应 **14.41%** 和 **7.32%**。独立留出组 4 例中 2 例同时改善，其余 2 例保留原版，包括一个形式检查超时的滤波器。

| 目的 | 推荐选项 | 报告 |
|---|---|---|
| 同时重视面积和延时 | `--search deep --objective balanced` | [公开均衡结果](out/public/summary.md) |
| 时序合格后尽量减小面积 | `--search deep --objective area` | [公开面积优先结果](out/public-area/summary.md) |
| 检查陌生电路上的通用搜索 | `--no-experts --search deep --objective balanced` | [独立留出结果](out/final-check/summary.md) |

## 在本机运行

在项目目录用 PowerShell 执行。项目使用 WSL 的 Ubuntu 工具链，Python 环境位于 `~/.venvs/eda-work`。输入路径写成相对项目根目录的路径或 WSL 绝对路径。

```powershell
# 一次性安装或自检，当前电脑已经完成
wsl.exe -d Ubuntu -- bash -lc "bash setup.sh"

# 离线复现 8 个公开用例，无模型费用
.\run.ps1 --all --jobs 3 --search deep --objective balanced --outdir out/public
.\run.ps1 --all --jobs 3 --search deep --objective area --outdir out/public-area

# 复现实验时，建议另外指定输出目录，以便与交付包的实测快照比较
.\run.ps1 --batch benchmarks/blind --no-experts --search deep --objective balanced --jobs 2 --outdir out/blind-new
.\run.ps1 --batch benchmarks/holdout --no-experts --search deep --objective balanced --jobs 2 --outdir out/rescue-new
.\run.ps1 --batch benchmarks/final_check --no-experts --search deep --objective balanced --jobs 2 --outdir out/final-new

# 只用 DeepSeek 和 Skill 生成候选，不读专家 RTL
.\run.ps1 --baseline case/case1/rtl.v --mode deepseek --rounds 1 --max-tokens 1152 --outdir out/my-run

# 在自建测试上联合搜索，禁用公开参考候选
.\run.ps1 --baseline examples/unseen/rtl.v --mode hybrid --no-experts --rounds 2 --outdir out/new

# 新目录中的独立用例，每个子目录有一个 rtl.v 或 rtl.sv。也支持直接放置多个独立 .v 或 .sv
.\run.ps1 --batch my_cases --mode hybrid --no-experts --search deep --objective balanced --rounds 3 --jobs 2
```

Linux 下将 `.\run.ps1` 换成 `bash run_demo.sh`。新环境建议 Python 3.11 或更新版，实测 Python 3.14.4、LangGraph 1.3.3、Yosys 0.52。安装命令如下。

```bash
sudo apt install yosys iverilog python3 python3-venv
bash setup.sh
bash run_demo.sh --help
~/.venvs/eda-work/bin/python -m unittest discover -s tests -v
python3 scripts/exhaustive_case8.py
python3 scripts/stress_sequential.py --results out/public
python3 scripts/check_holdout.py out/rescue
python3 scripts/check_final.py out/final-check
python3 scripts/compare.py
```

`setup.sh` 用 uv 或 venv 创建隔离环境，并按课程仓库给出的 [OpenROAD Nangate45 库](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/tree/master/flow/platforms/nangate45) 获取工艺文件并核对 SHA-256。工艺库按其原有许可使用，未打入交付包。已有库可用 `LIB_FILE` 或 `--lib` 指定。如自定义库没有 BUF_X1，需要同时传入 `--driver`。可通过 `RTL_VENV` 选择其他 Python 环境。

## 接入模型

从交付包安装时复制 `.env.example` 为 `.env`。已有配置请保留。进程环境变量优先于文件。

| 变量 | 用途 |
|---|---|
| `DEEPSEEK_API_KEY` | 模型平台的访问密钥，只留在本机 |
| `DEEPSEEK_BASE_URL` | OpenAI 兼容地址，填写到 `/v1` 或平台提供的根路径，程序追加 `/chat/completions` |
| `DEEPSEEK_MODEL` | 模型标识。课程百炼工作空间实测 `deepseek-v4.1-flash` |

百炼密钥需搭配本人工作空间的 OpenAI 兼容地址。示例配置中的 DeepSeek 官方接口仅供官方密钥使用。也支持课程 Demo 的 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL`。不向服务端发送密钥以外的配置文件、工具权限或测试平台。在线模式会发送待优化的 RTL、相关 Skill、指标和近期错误摘要，只应处理允许发送的设计。

| 模式 | 候选来源 | 适用场景 |
|---|---|---|
| `offline`（默认） | 已知输入的 Codex 专家候选，其他输入用本地规则和 Yosys 重写 | 无网络复现 |
| `deepseek` | 由模型读取组合或时序 Skill 自行生成，仍运行全套验证 | 观察模型独立能力 |
| `hybrid` | 本地方案先评，再由模型结合当前最佳继续改进 | 实际搜索与新用例 |

`--no-experts` 禁用专家候选。公开用例依据固定的源码 SHA-256 匹配，忽略首尾空白与行尾差异。同名文件被替换也不会触发原有候选或测试台。匹配的公开原件仍运行预置测试和独立测试。指定 `--candidate local.v` 可加入独立的人工候选。`--tb-file` 指定可信的 Icarus 测试平台，需要 `tb.dut` 实例，可使用课程的 `__SEED__` 和 `__VCD__` 占位符。

## 选择搜索强度

- `fast` 运行轻量规则或公开参考候选。`auto` 为默认值，对陌生电路再按结构生成候选并预筛。`deep` 还对参考候选、接近约束的结构与模型输出尝试二次优化。若本地尚无获益方案，额外尝试最多 24 种通用逻辑分解和映射组合，找到两个可行候选后结束额外预筛。深搜会显著增加运行时间。
- 默认 `area` 先满足延时上限并严格缩小面积，再最小化面积，同面积选择延时较小者。`balanced` 在相同硬约束下最小化 `0.5 × 面积比 + 0.3 × 延时比`，分母为各自原始 RTL 测量值。这是便于选优的近似目标，实际排名取决于其他参赛方案、token 和用时。
- `deepseek` 模式跳过本地自动生成与预筛，以便单独考察模型。`hybrid` 在本地搜索后才调用模型。模型失败或未进一步改善时保留已验证的本地结果。

## LangGraph 控制流

[图的实现](rtl_agent/graph.py) 使用 StateGraph、条件边和共享状态。每次运行都从编译后的图导出 `flow.mmd`。

```mermaid
flowchart LR
  A[基线与电路分析] --> B{选择下一方案}
  B --> H[结构搜索与映射预筛]
  H --> B
  B --> C[生成 RTL]
  C --> D[接口、仿真与形式检查]
  D -->|通过| E[综合和时序评估]
  D -->|失败| F[记录反例和更新最优解]
  C -->|重复或异常| F
  E --> F
  F --> B
  B -->|停止| G[最佳 RTL 和报告]
```

- [候选与策略](rtl_agent/proposals.py) 从 Yosys 读取位宽、算子分布、关键路径门型与扇出，结合历史指标和失败原因，加载[组合](skills/comb/SKILL.md)或[时序](skills/seq/SKILL.md)经验，按需追加[算术](skills/arithmetic/SKILL.md)与[仲裁控制](skills/control/SKILL.md)规则。
- [结构搜索](rtl_agent/search.py) 调用[算术生成器](rtl_agent/arithmetic.py)和[优先编码生成器](rtl_agent/priority.py)，尝试互斥运算共享、饱和加减、比较与借位复用、常系数移位、分段进位和轮询授权，再比较 Yosys 通用门级重写。简单 ANSI 参数头可把默认参数的优化结果包在 generate 中，其他参数回退到原始实现。复杂参数头跳过此类重写。结构化结果可能比手写 RTL 更长。
- 预筛仅排序。入围的候选逐一与原始 RTL 做独立接口、仿真和形式验证，再完整测量。若排名首位的有效候选复测一致，结束该批验证。`survey` 记录未验证的估算值，`trials` 才包含验证结论。
- [验证与综合](rtl_agent/eda.py) 使用 Yosys 提取模块接口、默认参数和时钟。[差分仿真](rtl_agent/sim.py) 保留 X/Z，并在每个事件时刻比较稳定后的端口值。组合小输入穷举，其余做边界与随机激励。组合用 SAT，较长且无显式 X/Z 的算术链用二值 AIG 加 ABC CEC。时序做复位后的有界检查。
- 每轮发送可读 RTL、最多 4 轮摘要、基线与当前最优指标、预筛极值、必要时上一版错误片段及相应 Skill。如果当前最佳是冗长的自动生成网表，改用原始代码作为模型输入。通过 `--rounds`、`--max-tokens`、`--patience` 和超时限额控制调用。默认每个设计最多 3 次请求，每次最多 4096 输出 token，连续 2 轮无改善停止。模型回复按请求指纹缓存在 `out/.cache`，命中不再调用，仍重新验证。`--no-cache` 强制重新请求。
- 默认使用含触发器的映射面积，ABC 以 BUF_X1 驱动和 5 fF 负载估计组合延时。候选需满足 `--max-delay-ps`（缺省为原始延时）且面积严格小于基线。`--max-depth` 可另设硬限制。`--metric course` 以展开层次后的 Demo 面积和逻辑深度比较。原始 Demo 的抓取值只供排查，层次设计的最后一个子模块不能代表整个设计。
- `--steps 8` 为默认时序检查范围。首先查找触发器复位端口和极性，无直接连接时按常见命名推断。用 `--init rst_n=0 --init en=1` 覆盖或补充首步形式约束。case6 按预置激励在首步约束 EN=1 使复位有效。`--induct` 要求归纳成功，超时或无法证明均淘汰。可用 `--tool-timeout 90` 调整主验证流程每个 EDA 子进程的秒数，预筛采用更短的限额。时序 BMC 只覆盖有限步。
- 仅支持单文件、可展开、可综合的 RTL，参数按默认值验证。时序支持直接输入的单时钟上升沿或下降沿。双向端口、外部 include、门控/多时钟、混合边沿、锁存器和仿真系统任务会被拒绝。基础语法过滤与超时不能替代操作系统隔离。执行不可信设计时应在隔离环境运行。

## 验证证据与边界

公开组的两套最终输出都用 `scripts/stress_sequential.py` 做了补充检查。case6 覆盖 262,921 拍，包含所有五拍控制串和满栈复位。case7 覆盖 67,873 拍，包含所有八拍使能串、边沿间复位和独立 65 位加法参考。case8 的 `byte_div`、`wrap`、`split_shift` 各通过 131,072 种符号与操作数组合，握手时序固定。

时序形式检查要求输入二值确定，初始寄存器按 X 处理。差分仿真检查实际观测到的 X 和 Z，包括停顿和复位边界。case7 分段进位可能改变有效操作数中主动注入 X 的传播范围，不能据此宣称任意四态输入等价。ABC 延时未包含时钟树、布线寄生和完整建立保持分析。

自制回归组说明见 [benchmarks/blind](benchmarks/blind/README.md)。第一批留出输入的初始离线与混合测试均为 0/4，后来用于检查追加逻辑分解后的效果，现列为[时序压力回归](benchmarks/holdout/README.md)。[第二批留出组](benchmarks/final_check/README.md)在通用策略冻结后独立编写。对照脚本按 SHA-256、工具链、工艺、约束和原始指标检查可比性，平均值计入保留原版的零收益项。

## 查看结果

默认批量结果位于 [out/public/summary.md](out/public/summary.md)。各用例包含 `optimized.v`、`report.md`、`report.json`、`flow.mmd` 与独立的 `runs/<时间戳>/`。如果没有候选同时满足验证、时序和面积规则，`optimized.v` 保留输入。批量汇总中 token 只统计本次服务响应，供应商失败时显示未知。进程退出码 0 表示流程正常，2 表示输入、工具或服务异常，3 表示未达到指定的时序上限。

Git 仓库中的结果快照保留报告、候选、验证脚本与关键测试结论，省略批量生成的逐轮工具日志。运行评测即可生成本次完整日志。对照脚本默认读取交付快照路径，建议将新的实验指定到独立的 `--outdir`。

交付包中还保留了 [DeepSeek 读取 Skill 后独立生成 case1](out/skills/case1/report.md)、[case6 超时序限制](out/skills/case6/report.md)、[case3 两轮修复记录](out/feedback/case3/report.md)和[自建新电路](out/unseen/report.md)的运行证据。另见[方案报告](output/pdf/RTL优化Agent方案报告.pdf)。这些是不同调试阶段的实测快照，模型重新生成的内容可能不同。

第一版开发阶段 13 次优化请求共 28,561 token，另有一次 10 token 的连通性测试。第二版的[仲裁器混合测试](out/transfer/arbiter/report.md)和[压力集混合测试](out/holdout-hybrid/summary.md)共 10 次请求、32,166 token，未进一步改善本地结果。仲裁器模型候选在首个时钟沿前出现 X 差异，两次均被拦截，已据此细化初态故障提示。离线测评本身使用 0 个模型 token，未计前期候选设计与调试成本。

调试时在某一轮的工作目录内为 `cells.lib` 创建指向工艺库的软链接，即可用 `yosys -s mapped.ys` 复测。目录中的 `formal.log` 或 `cec.log`、仿真记录和可选 `cex.vcd` 用于定位反例。网络调用的完整请求体与密钥不写入报告。隐藏用例没有公开，`examples/unseen` 是单独编写的泛化测试。

## 来源

`case/` 及测试平台取自 [alex00153/opti_demo](https://github.com/alex00153/opti_demo/tree/f6380d5996c515b34ae791de821a6c04987f6cec)，保留 [MIT 许可](case/LICENSE)。图编排参考 [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)，模型接口采用 [OpenAI 兼容对话格式](https://api-docs.deepseek.com/zh-cn/)。提交前应按课程最终评测脚本和具体工艺约束复测。
