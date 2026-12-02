# Agent4Materials

这个仓库用来试一条新路线：让智能体参与材料计算模拟，并且把计算规模控制在现有资源以内。起点是简单材料，后面再考虑高熵合金和高温体系。

截至2026-12-02，已经在独立的[Cu机器学习势副线](cu-mlip/README.md)跑通预训练势推理、FCC体相平衡、能量—体积曲线、单空位弛豫与收敛检查。主目录现在包含一个有界的Cu任务卡编排器，可以准备、调用和复核真实Cu worker；它仍不是自主Agent基准，也没有自动升级材料阶段。

## 问题

复杂材料的计算很容易直接堆组元、堆温度、堆超胞。资源不够时，这种做法经常停在准备输入，拿不到可以比较的结果。

Agent4Materials 先把一轮模拟收成一张任务卡：

- 这是什么体系
- 温度和资源上限是多少
- 这一轮要回答的问题是什么
- 结果是否足够进入下一轮

智能体的目标是整理任务、检查记录、决定先不升级还是建议升级。Cu副线已由确定性Python脚本调用DeePMD完成静态能量、体相和空位结构计算；新增有限应变worker已实现但尚未通过真实运行，不能报告新的弹性常数。当前编排器只允许固定的Cu stage 0、有限资源和0次自动重试。接入真正的Agent对照、动力学以及高熵体系仍是后续工作。

## 推进顺序

1. **简单体系。** 二元晶体或结构明确的小体系。先确认任务卡、资源上限和结果记录能串起来。
2. **加一个难度。** 只增加组元、温度或缺陷中的一项，并和上一轮使用同一套记录格式。
3. **高熵或高温。** 组元更多，或者温度明显高于前一轮。进入这一步之前，前一轮必须有完成的计算和人工确认。

占位示例任务在 `examples/simple_binary.toml`，对应第1步的规划；已经实算的副线起点是更简单的单元素fcc Cu，而不是二元晶体。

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
- 新worker首次HPC试跑因旧模型的空元素映射而在求值前失败；兼容修复后离线68/68通过，真实回归待完成。详见[工具接入记录](cu-mlip/reproduction/20261202_Tool_Integration.md)。
- 后续依次做修复版真实回归、独立参考验证、低组元候选和Agent同预算对照；[验证路线](cu-mlip/reproduction/20261202_Validation_Roadmap.md)区分完成项、待核项和停止条件。
