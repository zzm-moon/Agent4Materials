# Agent4Materials

这个仓库用来试一条新路线：让智能体参与材料计算模拟，并且把计算规模控制在现有资源以内。先从Cu走到简单二元材料，不把增加组元或做大规模模拟本身当成目标。

截至2026-12-03（北京时间），[Cu副线](cu-mlip/README.md)已通过修复版真实回归并得到有限应变弹性常数；在用户新的探索授权下，[Ag–Au二元小实验](experiments/20261203/README.md)已进入空位—溶质相互作用预测。数值自检、训练样本误差、文献对照和独立精度验证分开记录。没有完成自主Agent基准或自动升级材料阶段。

最新后续：[独立DFT参考准备与启动诊断](experiments/20261203_dft_reference/README.md)。已核实QE二进制及Ag/Au赝势、冻结小测试输入；一次有界批处理在QE启动前失败。启动修复仅通过登录节点预检，**新增DFT能量标签仍为0**，不得将环境准备当作缺陷精度验证。

## 问题

复杂材料的计算很容易直接堆组元、堆温度、堆超胞。资源不够时，这种做法经常停在准备输入，拿不到可以比较的结果。

Agent4Materials 先把一轮模拟收成一张任务卡：

- 这是什么体系
- 温度和资源上限是多少
- 这一轮要回答的问题是什么
- 结果是否足够进入下一轮

智能体的目标是整理任务、检查记录、决定先不升级还是建议升级。Cu的真实有限应变worker已通过数值检查，但这不是可迁移精度证明。当前编排器仍只允许固定Cu stage 0、有限资源和0次自动重试；二元实验由单独、显式授权的脚本执行，不是绕过`advance=no`的自动升级。Agent效用对照与动力学仍未完成。

## 推进顺序

1. **把Cu做扎实。** 核对体相、空位、弹性与数值实现，保留不通过的检查。
2. **只迈一小步。** 用Ag–Au稀溶质—空位问题检查二元类型、参考态、局部弛豫与尺寸效应。
3. **补独立证据。** 优先验证少量最关键构型，而不是增加组元、温度或规模。高熵与高温不作为当前推进目标。

`examples/simple_binary.toml`仍是占位规划。真正执行的起点是fcc Cu，随后是`binary-mlip/`中的Ag–Au小实验；不要把占位任务卡当作实跑记录。

## 一轮里面发生什么

```text
任务卡 -> 资源检查 -> prepare/run/review -> outputs/<任务名>/record.json
```

复盘仍只有两种建议：

- 计算没完成：停在当前阶段。
- 计算完成：可以讨论下一阶段，但不自动开算。

## 运行有界Cu工具

Python 3.11 及以上。

先只生成冻结请求，不启动计算：

```powershell
$env:PYTHONPATH = "src"
python -B -m agent4materials.workflow examples/cu_static_elastic.json --mode prepare --output outputs/cu-static-elastic-prepared
```

真实运行需要显式提供已经存在的旧版DeePMD运行时和已核验权重：

```powershell
python -B -m agent4materials.workflow examples/cu_static_elastic.json --mode run --python <legacy-python> --model <audited-model.pb> --output outputs/cu-static-elastic-run
```

`review`可以对冻结请求和已有结果做离线复核。`outputs/`不提交；当前工具不安装环境、不训练模型、不自动重试，也不自动推进到下一材料阶段。

## 目录

```text
docs/approach.md          为什么这样分阶段
docs/scope.md             现在做和现在不做的事
examples/                 任务卡
src/agent4materials/      任务读取、Cu有界编排和复盘
```

更具体的边界写在 [docs/scope.md](docs/scope.md)，分阶段的理由写在 [docs/approach.md](docs/approach.md)。

## 当前副线

[cu-mlip/](cu-mlip/README.md) 是第一条具体副线，包含实跑源码、选定原始数值与结构、3组结果图、离线HTML报告、模型来源及哈希、失败诊断和离线核验工具。

- 五阶段重放和5项性质参考检查通过；附加严格数组检查为**103/104**，保留1项失败和诊断，不更改阈值。
- 这是**单个公开预训练Cu势的推理与选定性质复现**，不是DP-GEN采样/DFT/四模型训练全流程复现，也没有完成Agent对照。
- 公开文件排除模型权重、集群账号/节点/家目录/安装绝对路径、原始作业日志和网页快照。第三方归属见[来源说明](cu-mlip/reproduction/THIRD_PARTY.md)。
- Cu计算实测Python3.9.7/DeePMD2.1.0，和本目录要求Python3.11的任务编排器分开运行；不要因此升级或覆盖原计算环境。
- 新worker首次HPC试跑的失败保留；修复版真实回归已通过，Cu弹性常数与逐项检查见[本轮证据](experiments/20261203/README.md)。历史[工具接入记录](cu-mlip/reproduction/20261202_Tool_Integration.md)描述的是当时状态。
- 简单二元的计算接口已走通，独立参考验证仍未闭合。本轮只形成待验证的材料假设，不声称已完成论文全流程、获得新DFT数据或证明Agent比脚本更有效。
