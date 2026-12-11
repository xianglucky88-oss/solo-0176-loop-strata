# solo-0176-loop-strata

点云持久同调。给定点云和最大半径，构造带预算的 Rips 复形，交付跨尺度的连通分量、环与独立复算证据。

## 运行

使用 Python 3.11.2，依赖 Python 标准库。在仓库根目录运行：

```sh
python3 --version
python3 -m compileall -q loopstrata examples
python3 -m examples.workflows all
```

也可在精确版本的容器里运行：

```sh
docker run --rm --network none -v "$PWD:/work:ro" -w /work docker.m.daocloud.io/library/python:3.11.2-slim-bullseye python -m examples.workflows all
```

通过 `import loopstrata` 使用库。公开入口为 `audit_at`、`betti`、`bottleneck`、`components_at`、`betti_curve`、`landmarks`、`lower_star`、`persistence`、`check_representative`、`rips`、`landmark_study`、`long_intervals`、`restrict_cells`。

`PersistenceStream` 逐尺度提交闭合的单形批次，支持读取持久图、按检查点撤回和查询死亡类的填充链。

## 分片细/粗复形映射持续同调（`loopstrata.stratamap`）

对共用尺度口径的细、粗复形及顶点对应，给出一维 Z2 同调的两部分生灭区间：细版映成零的**核类**与粗版继承自细版的**像类**；并对一早一晚两个尺度返回各自按类延续（转移秩）核算的独立类数。跨站环查询区分“尚未出现 / 映像退化为零链 / 仍代表非零类 / 已由面填掉”，填洞时返回边界恰为环映像、可逐站核对的面链。

站点只持自身单形与对应关系分片；跨站只交换带全局顶点身份的局部边界、环或推理摘要，任何一端都不收齐任一分辨率的完整单形清单或边界矩阵。收件编号不编码内容，支持逐样本封口、缺件/身份冲突报告，三类校验错误只拒绝所属样本。

```sh
python3 -I -m compileall -q loopstrata examples
python3 -I -c "import sys; sys.path.insert(0,'.'); from loopstrata.stratamap.tests import test_all, test_reducer_equivalence; test_all.main(); test_reducer_equivalence.main()"
python3 -I -c "import sys; sys.path.insert(0,'.'); sys.argv=['w','all']; import examples.workflows as w; w.main()"
```

| 演示 | 场景 | 正常行为 | 边界行为 |
| --- | --- | --- | --- |
| `circle` | 方环的诊断与封填 | H1 在边长出现并在对角线长度消失 | 预算不足拒绝展开 |
| `censored` | 截断半径下的持存类 | 截止半径内环存在且尚无死亡见证 | 非法半径被拒绝 |
| `lower` | 顶点信号下星滤过 | 三角形随最高顶点入场并抑制零长环 | 重复下星顶点被拒绝 |
| `curve` | 乱序尺度查询 | 同刻生灭和重复查询使用半开区间 | 无穷查询尺度被拒绝 |
| `rank` | 矩阵秩与欧拉量交叉复算 | 多个尺度上三种不变量一致 | 负运算预算被拒绝 |
| `support` | 代表环在活动尺度的证据 | 链的边界为空且不属于三角形边界张成 | 死亡后检查显式拒绝 |
| `metric` | 尺度相异的 H1 瓶颈差 | 欧氏和曼哈顿环死亡不同并按对角线备选正确匹配 | 截断造成永久类数不等时无有限距离 |
| `landmark` | 地标误差与复形规模 | 四个地标保留原方环并减少单形规模 | 非法地标数量被拒绝 |
| `ties` | 重复坐标及并查集检查 | 零距离重复点在零尺度合并 | 异维坐标被拒绝 |
| `window` | 截取原滤过并重做降秩 | 截取结果的存活条数与同尺度 Betti 一致 | 过低规约上限被拒绝 |
| `filtration_stream` | 可回滚的增量持久同调 | 同尺度原子提交后得到 Betti 数，并复算死亡填充边界 | 拒绝非法批次，回滚后旧分支证据失效 |

运行单项时把 `all` 换为表中的演示名。输入约束及模块职责见 [PROJECT_SPEC.md](PROJECT_SPEC.md)。
