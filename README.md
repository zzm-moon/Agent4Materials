# Agent4Materials

这个仓库用来试一条新路线：让智能体参与材料计算模拟，并且把计算规模控制在现有资源以内。先从Cu走到简单二元材料，不把增加组元或做大规模模拟本身当成目标。

## 可逐项核对的工作汇总

[47项工作图文核对HTML（公开版）](docs/work-review/README.md)：逐项列出内容、方法、预期效果、实际结果和证据边界，保留8张内嵌图。内容快照截至P19；本地未公开的原始记录不冒充公开证据。

## 正在推进：P21已提交，尚无数值结果

2026-12-14 20:27:25（北京时间），HPC4作业4096756已提交；20:46只读快照为`PENDING / AssocGrpCpuLimit`。同一near/far固定几何下，仅将k5改为k6，保持0.02Ry展宽；16 MPI、64GiB、0 GPU、3600秒walltime、最多1次提交、0次自动重试。P21尚无新增SCF结果，不计入已完成成果；30分钟排队观察截止20:57:25，不自动取消或跨机器重复提交。[冻结任务卡](experiments/agau_fixed_geometry_3rd_k/p20/next_k6_task.md)。

## 最新结果：P20补齐k5、展宽0.02Ry角点，参考仍未收敛

[本轮结果、输入与图](experiments/agau_fixed_geometry_3rd_k/README.md) · [前一轮四角比较](experiments/agau_fixed_geometry_2x2/README.md) · [可迁移SOP](docs/scf-timeout-recovery-sop.md)

2026-12-14（北京时间），HPC4上P20作业4096471实际完成，耗时20分23秒，新增**2个严格接受的SCF、0个新独立几何**。P20在P19的固定31原子Ag30Au1 near/far几何上保持5³ k网格，仅把MV展宽从0.01Ry改为0.02Ry；near/far均通过1e-10Ry门槛。该尝试限1提交、0自动重试，16 MPI、64GiB、0GPU、1800秒walltime。

同一31原子Ag30Au1周期胞下，P19的`k5,σ=0.01Ry`给出ΔF=**15.302187meV**，P20的`k5,σ=0.02Ry`给出ΔF=**24.855560meV**，展宽边变化**+9.553373meV**，超过冻结2meV目标；相应内部能量差变化为+8.457163meV。P19→P20的near/far最大匹配力分量变化为0.004793822/0.002038885eV/Å，均低于0.005参考，但这不能抵消能量边未通过。**执行问题已恢复，但参考数值收敛尚未通过。**

P14–P17的历史结果与P18失败保留。新四角P15/P17/P19/P20均为16 MPI，已完成同一执行配置下的四边与交互分析；四条能量边均未通过2meV局部目标，不能宣称收敛。旧k3的8 MPI限制只适用于涉及k3的历史对比。没有新增训练，也不能把与不变的MLIP值27.629172meV之间的差全部归因于势函数。下一步先做同几何的更密k网格有界诊断，不直接扩大超胞或材料范围。

HPC4/HPC6此前的连接超时属于历史记录，本轮已验证连接恢复；实际P18/P19/P20计算在HPC4完成。Cu历史严格数组检查仍为103/104，本轮未重跑或改写该结果。

P20的脱敏观察记录、离线分析和图见[`experiments/agau_fixed_geometry_3rd_k/p20/`](experiments/agau_fixed_geometry_3rd_k/p20/)。P20新增结果是已验证的局部数值敏感性证据，不是论文完整复现、DFT收敛证明或MLIP精度认证。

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
