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

### 分片细/粗复形的一维二元同调（`loopstrata/stratamap`）

| 模块 | 定义 |
| --- | --- |
| `stratamap/records.py` | `SimplexRecord`、`VertexMapRecord`、`Manifest`、收件状态与逐样本错误 |
| `stratamap/gf2.py` | GF(2) 稀疏链、列规约、见证组合与边界求解 |
| `stratamap/chains.py` | 全局单形身份、面边界、顶点塌缩与链边界 |
| `stratamap/central.py` | 映射锥、`map_persistence`、核/像生灭区间 |
| `stratamap/continue_count.py` | 条带跨度与转移秩双算的 `continuation_counts` |
| `stratamap/query.py` | 跨站环核对与四种可区分结局、填洞面链 |
| `stratamap/distributed.py` | 分片列规约，只交换单枢轴局部片段 |
| `stratamap/sharding.py` | 调用方切片、不透明收件编号与稳定路由 |
| `stratamap/protocol.py` | `Station`、`Coordinator`、封口、错误隔离与隐私审计 |
| `stratamap/tests/` | 集中式/分片等价、协议状态与隐私边界测试 |

映射持续同调输出两部分一维区间：细版中映成零的核类，与粗版继承自细版的像类。延续数按类的转移秩核算，不能用两个时点的维数替代。站点只持自身分片，跨站仅交换带全局身份的局部边界、环或推理摘要。

### 可回滚的增量持久同调

`PersistenceStream` 逐尺度提交闭合的单形批次，支持读取持久图、按检查点撤回和查询死亡类的填充链。

可运行工作流 `python3 -m examples.workflows filtration_stream`。拒绝非法批次，回滚后旧分支证据失效。
