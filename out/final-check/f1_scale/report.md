# pixel_delta 优化记录

**保留原 RTL**　baseline　|　mapped　|　delay_ps ≤ 893.69

搜索 deep，目标 balanced。公开参考候选关闭。预筛 34 个结构，0 个入围。

| 测量项目 | 原始 | 最终 | 降幅 |
|---|---:|---:|---:|
| 标准单元面积（含触发器） | 312.55 | 312.55 | 0.00% |
| ABC 估算延时（ps） | 893.69 | 893.69 | 0.00% |
| 寄存器间最长逻辑深度 | 19 | 19 | 0.00% |
| Demo 展开后面积 | 275.31 | 275.31 | 0.00% |
| Demo 展开后深度 | 18 | 18 | 0.00% |
| 原脚本直接提取的面积 | 275.31 | 275.31 | 仅供排查 |
| 原脚本直接提取的深度 | 18 | 18 | 仅供排查 |

ABC 采用 BUF_X1 驱动、5 fF 负载。延时只覆盖映射后的组合路径，未计入布线。原脚本可能仅提取最后一个子模块，且不计部分触发器。

## 候选过程

| 编号 | 来源 | 面积 / 深度 / ps | 结论 | 备注 |
|---|---|---:|---|---|

## 结构预筛

预筛仅用于排序，未经验证的测量值不计入优化结果。按目标顺序送验，首个通过且复测一致的入围方案可结束本轮。

| 变换 | 面积 / 深度 / ps（如有） | 时序达标 | 入围 |
|---|---:|---|---|
| arith/neg_prefix | 323.456 / 20 / 877.83 | 是 | — |
| yosys/share | 测量失败 | — | — |
| yosys/compress | 测量失败 | — | — |
| yosys/logic | 测量失败 | — | — |
| yosys/aig | 测量失败 | — | — |
| yosys/fast | 测量失败 | — | — |
| yosys/balance | 测量失败 | — | — |
| yosys/gates | 测量失败 | — | — |
| yosys/word_logic | 测量失败 | — | — |
| yosys/onehot | 测量失败 | — | — |
| timing/synth_0 | 测量失败 | — | — |
| timing/synth_1 | 测量失败 | — | — |
| timing/synth_2 | 测量失败 | — | — |
| timing/synth_3 | 测量失败 | — | — |
| timing/synth_4 | 测量失败 | — | — |
| timing/synth_fast_0 | 测量失败 | — | — |
| timing/synth_fast_1 | 测量失败 | — | — |
| timing/synth_fast_2 | 测量失败 | — | — |
| timing/synth_fast_3 | 测量失败 | — | — |
| timing/synth_tree_0 | 测量失败 | — | — |
| timing/synth_tree_1 | 测量失败 | — | — |
| timing/synth_tree_2 | 测量失败 | — | — |
| timing/word_0 | 测量失败 | — | — |
| timing/word_1 | 测量失败 | — | — |
| timing/word_2 | 测量失败 | — | — |
| timing/word_3 | 测量失败 | — | — |
| timing/word_4 | 测量失败 | — | — |
| timing/word_fast_0 | 测量失败 | — | — |
| timing/word_fast_1 | 测量失败 | — | — |
| timing/word_fast_2 | 测量失败 | — | — |
| timing/word_fast_3 | 测量失败 | — | — |
| timing/word_tree_0 | 测量失败 | — | — |
| timing/word_tree_1 | 测量失败 | — | — |
| timing/word_tree_2 | 测量失败 | — | — |

## 等价检查

基线主要算子为 add[32] x 3, mux[8] x 5, gt[11] x 2, sub[11] x 2, ge[10] x 2, pmux[11] x 1, mux[11] x 1, mux[1] x 5。


BMC 只覆盖所列步数。所有参数按默认值展开，未证明其他参数取值。

停止条件为本地方案已评完。用时 31.433 s，模型 token 0，缓存命中 0 次。

Yosys 0.52 (git sha1 fee39a3284c90249e1d9684cf6944ffbbcbb8f90)
