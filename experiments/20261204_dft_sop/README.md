# 2026-12-04：独立DFT参考与可迁移SOP

## Material Passport
- 类型：有界计算结果与复现核查；北京时间；报告生成2026-12-04T02:58:34+08:00。
- 输入：既有Cu/AgAu证据及冻结Ag/Au结构；不改SmCo主线。
- 本轮方法：QE7.3.1、PSlibrary PAW、PBE-D3(0)两体；标量相对论、无SOC；固定MLIP坐标。
- 证据范围：真实单点、局部数值敏感性和软件契约；不是完整论文/DP-GEN/实验复现。

## 先看结果
- 接受30个SCF（24原胞 + 6缺陷单点）；缺陷只有2个独立几何，不能把重复加密算成6个独立结构。
- 定义Δ=far−near：31原子Ag基体MLIP为26.262398meV；DFT基线为52.258515meV，80/640Ry加密为52.140417meV。
- 截断成对变化-0.118097meV，通过冻结2meV局部门槛；这不是误差条，也不是MLIP精度阈值。
- k4和展宽0.01的近邻完成；远邻D13为DEADLINE、未启动。成对敏感性未知，不填零、不重投。
- 固定几何直接D3差为1.006141meV；去除此加和项的差为51.252374meV。这是代数分解、不是新的PBE计算或checkpoint识别。
- 最大DFT残余力0.061196eV/Å，提示几何转移尚未完成；原107原子缺陷DFT标签仍缺失。
- 已有5点E(V)的差分压力与打印应力比较：Ag/Au总差仍约0.157/0.048GPa，D3分量差约−0.002GPa；只排查了部分因素，不锁定原因，不声称EOS完全收敛。见`ag_stress_diagnostics.json`和`au_stress_diagnostics.json`，新增SCF为0。

## 失败与资源
- D02旧解析器误拒绝verbose总力，离线修复重解析；不重算。
- D04缺可选外部计时器导致启动前失败；D05原107原子SCF在1700秒外限停止；D13排队期限终止。
- 12/12次提交；保守预留47.533333/48逻辑CPU小时；AllocCPUS×Elapsed为18.262222逻辑CPU小时；0自动重试。全部本轮作业终态。
- no-SMT下8MPI进程实配16逻辑CPU；排队时间不计分配运行时长；CPU时间不等于有效利用率。

## 旧证据重新核验
- Cu文件192份、性质5/5；严格数组103/104，virial失败保留；本轮新增Cu求值0。
- 旧AgAu文件/算术713/713；Cu离线工具契约68/68。这些不等于独立物理精度。

## 阅读与复核
- 原始私有归档12批、289文件、3488993字节独立复核；30个SCF由另一提取逻辑核对能量和总力。只支持本地内容与算术一致，不是物理精度证明。
- 历史干净路径快照665文件完成9项检查，仍用同机Python包；不覆盖之后的身份探查/最终文档，不称新机器复现。见[完整性摘要](integrity_summary.json)。
- [模型身份审计](model_identity_audit.json)只读检查1112节点，检出Ag Au/ener，仍未确认论文checkpoint、训练分支或独立许可。首次TLS EOF及替代读取恢复均保留；新增模型求值0。
- [离线图文报告](report.html)、[结构化结论](session_findings.json)、[决定与失败](decision_log.md)。
- [完整SOP](../../docs/mlip-reference-sop.md)、[迁移任务模板](../../docs/templates/mlip_reference_task.md)。
- [39份冻结输入索引](input_manifest.json)、[接受的单点CSV](scf_summary.csv)、[全部子任务状态](completed_summary.json)。
- [能量分解](ag_baseline_energy_components.json)、[来源核验](source_audit.json)、[离线审计](offline_audit.json)。
- 图中未执行项不填0；没有独立误差条。参考输出私有归档，公开标签保留输入/输出/程序/赝势哈希。力比较提供原始顺序几何/力见证以复核逐原子映射。

```text
python -B -m unittest discover -s dft-reference -p "test_*.py" -q
python -B dft-reference/audit_session.py experiments/20261204_dft_sop
python -B dft-reference/build_session_report.py experiments/20261204_dft_sop
```

## 下一轮最小任务（未提交）
只补冻结D13的两个远邻SCF；建议新预算1次提交、8MPI/按16逻辑CPU预留、64GiB、1680秒walltime、每调用外限900/700秒、0重试，预留7.467逻辑CPU小时。先核查队列窗口与输入哈希。完成后先看配对敏感性，再讨论独立弛豫；不扩组元或温度。见[不可直接执行的结构化提案](next_round_proposal.json)：新授权、排队期限和收集余量未填写前不得提交。

## 未闭合
完整k点/展宽收敛、DFT弛豫、稀释极限、原107原子目标、权重checkpoint方法身份、原POTCAR、D3细节、SOC/方法偏差、外链权重许可和实验验证均未闭合。仓库只在本地更新，本轮未自动commit/push。
