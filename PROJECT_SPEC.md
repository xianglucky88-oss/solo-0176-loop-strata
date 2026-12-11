# 点云持久同调

给定点云和最大半径，构造带预算的 Rips 复形，交付跨尺度的连通分量、环与独立复算证据。

## 行为契约

点坐标必须同维且有限。滤过同值时先纳入面。有限区间采用左闭右开，截止时仍存活的类保留无穷死亡端。复形生成和列规约分别受预算约束。

## 计算流程

方环生灭、列规约的代表链与独立秩复查、含无穷端区间的瓶颈匹配。

`examples/workflows.py` 提供完整输入、公开入口调用和预期结果。每项演示覆盖正常和失败或预算边界。

## 源码职责

| 模块 | 定义 |
| --- | --- |
| `loopstrata/cloud.py` | `cloud` |
| `loopstrata/distance.py` | `distance` |
| `loopstrata/simplex.py` | `Simplex` |
| `loopstrata/faces.py` | `faces` |
| `loopstrata/filtration.py` | `filtration` |
| `loopstrata/radius_graph.py` | `radius_graph` |
| `loopstrata/cliques.py` | `triangles` |
| `loopstrata/rips.py` | `rips` |
| `loopstrata/lower_star.py` | `lower_star` |
| `loopstrata/bitindices.py` | `indices` |
| `loopstrata/boundary.py` | `Boundary`、`boundary` |
| `loopstrata/chains.py` | `chain_boundary` |
| `loopstrata/pivot.py` | `highest` |
| `loopstrata/reduce_columns.py` | `Reduction`、`reduce_columns` |
| `loopstrata/interval.py` | `Interval` |
| `loopstrata/barcode.py` | `barcode` |
| `loopstrata/persistence.py` | `Persistence`、`persistence` |
| `loopstrata/betti.py` | `betti` |
| `loopstrata/curve.py` | `betti_curve` |
| `loopstrata/unionfind.py` | `Components` |
| `loopstrata/connectivity.py` | `components_at` |
| `loopstrata/euler.py` | `euler_at` |
| `loopstrata/binary_rank.py` | `binary_rank` |
| `loopstrata/audit.py` | `audit_at` |
| `loopstrata/representative.py` | `check_representative` |
| `loopstrata/matching.py` | `perfect_matching` |
| `loopstrata/diagram.py` | `by_dimension` |
| `loopstrata/diagram_cost.py` | `point_cost`、`diagonal_cost` |
| `loopstrata/bottleneck.py` | `bottleneck` |
| `loopstrata/window.py` | `restrict_cells`、`long_intervals` |
| `loopstrata/landmark.py` | `landmarks` |
| `loopstrata/stability.py` | `landmark_study` |
| `loopstrata/stream_basis.py` | 增量列约化状态与回滚 |
| `loopstrata/stream.py` | 尺度事务、快照和死亡填充查询 |
| `loopstrata/eps.py` | `Eps` |
| `loopstrata/star_loss.py` | `complex_cells`、`finite_loss`、`loss_and_slope` |
| `loopstrata/forecast.py` | `Segment`、`SampleProfile`、`sample_profile`、`pack_profile`、`unpack_profile` |
| `loopstrata/merge.py` | `BatchForecast`、`batch_forecast` |
| `loopstrata/gradient.py` | `batch_step_gradient` |
| `loopstrata/topo_step.py` | `TopoSample`、`StepReport`、`topo_step` |

### 可回滚的增量持久同调

`PersistenceStream` 逐尺度提交闭合的单形批次，支持读取持久图、按检查点撤回和查询死亡类的填充链。

可运行工作流 `python3 -m examples.workflows filtration_stream`。拒绝非法批次，回滚后旧分支证据失效。

### 拓扑正则训练步

每个样本是一份固定复形，单样本损失为指定维度所有有限持久区间的长度之和，批损失取最高的指定数量样本损失的等权均值。顶点分数、方向与正上限是绝对值不超过一千的有限浮点数，相等、并列与步长命中一律按这些输入实际表示的有理数判定，返回值均为可用有理数复算的精确值。

`topo_step` 交付单样本与批的当前损失、沿正步长的单侧变化率，以及上限内各自的最大可预测步长：从零到该步长真实损失处处等于以初始变化率作出的线性预测，中途失配后再次相交不能延长，条码或入选样本更换但损失仍落在预测上也不提前截断。批最大步长对各原始顶点分数的普通梯度在方向与上限固定下给出；两侧扰动不能给出同一个一阶近似（含步长本身跳变）时报告不可微。

`sample_profile` 在样本所在工作端独立产出分段线性档案，`batch_forecast` 汇总回包：填充包与重复回包不改变入选结果，同批改分片、交换回包顺序或不同样本里几乎同时发生的事件，都与集中核算一致。
