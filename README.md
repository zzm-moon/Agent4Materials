# Agent4Materials

这个仓库用来试一条新路线：让智能体参与材料计算模拟，并且把计算规模控制在现有资源以内。先从Cu走到简单二元材料，不把增加组元或做大规模模拟本身当成目标。

## 最新结果：Ag–Au固定几何四角敏感性

[完整结果、输入与图](experiments/agau_fixed_geometry_2x2/README.md) · [可迁移SOP](docs/mlip-reference-sop.md)

P14–P17已完成同一31原子Ag30Au1周期胞的near/far配对：3³/4³ k网格 × MV 0.02/0.01Ry展宽，共8个SCF、只有2个独立几何。ΔF=F_far−F_near依次为 **50.726242、51.297817、50.236301、55.258978meV**。P17不再是待运行任务，不重复提交。

单独改变参数时能差变化较小，但联合改变后的变化为+4.533meV；四角代数交互为+4.451meV。逐原子力敏感性仍超过0.005eV/Å目标，**独立参考尚未数值收敛**。同几何MLIP能差为27.629172meV，不能把全部方法差异归因于MLIP。

这是真实固定几何DFT结果，不是软件测试计数、论文训练全复现或全局模型benchmark。两档参数不足以给出收敛极限；k3/k4分别使用8/16 MPI进程，归因仍有执行配置混杂。下一项最小计算应控制MPI进程数与其余参数，再补第三档k网格；暂不跳到107原子或新材料。每次新任务独立冻结walltime、最大提交次数与自动重试上限。

第三档5³ k点任务[P18](experiments/agau_fixed_geometry_3rd_k/README.md)已经冻结，使用16 MPI进程、64 GiB、1800 s walltime、1次提交且0次自动重试；当前尚未执行。2026-12-12（北京时间）从本地环境对HPC4/HPC6的SSH端口22复核仍超时，因此不能把P18任务卡或本地门禁检查写成新的DFT结果。

Cu历史严格数组检查仍为103/104，一项维里差超限；本轮Ag–Au结果不改变该记录。

### 历史启动失败与离线审计（保留）

[早期配对补算与启动失败审计](experiments/20261211_launch_audit/README.md)记录了当时新增有效DFT为0和远邻缺失；这是历史快照，不是P14–P17之后的现状。后续QE已实际完成上述配对，不据此宣称已确定早期MPI失败的唯一根因。

历史181/181与225/225是离线软件测试，不是DFT次数，也不是材料精度验收。[历史测试回执](experiments/20261211_launch_audit/offline_test_summary_v2.json) · [历史报告一致性入口](experiments/20261211_launch_audit/report_consistency/README.md)。

## 历史阶段：2026-12-04

截至2026-12-04（北京时间），[Cu副线](cu-mlip/README.md)已通过修复版真实回归并得到有限应变弹性常数；[Ag–Au二元小实验](experiments/20261203/README.md)由MLIP预测推进到少量独立DFT单点对照。数值自检、训练样本误差、文献对照和独立精度验证分开记录。没有完成自主Agent基准或自动升级材料阶段。

12月4日后续：[独立参考结果与SOP](experiments/20261204_dft_sop/README.md) · [离线图文报告](experiments/20261204_dft_sop/report.html) · [可迁移SOP](docs/mlip-reference-sop.md)。计算节点启动修复已实测，新增30个严格接受的SCF（24个原胞、6个缺陷单点；缺陷仅2个独立几何）。31原子Ag基体近远差：MLIP约26.262meV，QE基线约52.259meV；截断成对变化约−0.118meV。**该历史阶段k点/展宽配对尚缺远邻；后续固定几何配对已由P14–P17补齐，但数值收敛、原107原子验证和论文checkpoint身份配对仍未完成。**历史启动失败仍保留在[12月3日记录](experiments/20261203_dft_reference/README.md)。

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
- 简单二元已有小范围独立DFT参考，整体验证仍未闭合。30个SCF不是30个独立缺陷样本；截断检验通过不代表完整数值/物理准确。不得宣称论文全流程完成或Agent比脚本更有效。
