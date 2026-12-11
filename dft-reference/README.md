# 独立DFT参考：先验证运行链，再验证材料结论

此工具用于读取已冻结的Ag–Au候选结构，生成Quantum ESPRESSO输入，并严格解析单点SCF输出。它不训练模型、不提交作业、不安装软件、不自动重试。当前结果见`../experiments/20261204_dft_sop/README.md`；此前启动失败保留在`../experiments/20261203_dft_reference/README.md`。

## 2026-12-04真实进展

- 启动修复已在计算节点实测；旧解析器误读verbose分项力已用真实输出片段修复，保留历史失败并离线重解析。
- 得到30个接受SCF，其中24个原胞、6个缺陷单点；缺陷仅2个独立几何，另有3个初始化、2个拒绝和4个未执行任务。
- 原107原子试点超时，不作标签；31原子Ag基体近远DFT差52.259meV，高截断52.140meV；对应MLIP为26.262meV。
- k4及MV0.01近邻完成，远邻排队DEADLINE未启动；不能把单边能量变化当成对收敛或误差界。
- 本轮实际输入以`reference_inputs/Dxx/<task>/pw.in`及`input_manifest.json`为准；下文最早预检参数保留历史语境，不是最终所有任务参数。

## 新增离线工具

|工具|用途|不会做什么|
|---|---|---|
|`pair_evidence.py` / `refinement_evidence.py`|严格同方法配对、单因素敏感性|不把缺失构型填零|
|`force_transfer.py`|按元素和周期坐标对齐力；导出原始顺序数值见证|不由力推算弛豫能误差|
|`local_eos.py`|5点/3点局部拟合与压力斜率诊断|不宣称完整EOS收敛|
|`energy_components.py`|打印F、E、D3的代数分解|不伪称新PBE运行|
|`stress_diagnostics.py`|三点/五点能量斜率与总应力、D3分量交叉诊断|不把未解释的剩余差归因于单一因素|
|`scheduler_evidence.py`|实时队列与记账终态的纯文本验证|不提交、重投、取消作业|
|`audit_session.py` / `session_findings.py`|输入/标签/派生结论自洽与缺项分层|不独立认证私有日志真实性|
|`make_session_figures.py` / `make_validation_figures.py` / `build_session_report.py`|本地静态图与HTML重建|不调用内联可视化服务或付费API|

```text
python -B -m unittest discover -s dft-reference -p "test_*.py" -q
python -B dft-reference/audit_session.py experiments/20261204_dft_sop
```

离线分析使用现有Python、NumPy和Matplotlib；运行器使用计算节点既有Python环境，不为本副线覆盖共享环境。完整边界与新材料模板见`../docs/mlip-reference-sop.md`。

## 为什么不能直接宣称“完成DFT复现”

- 原Ag–Au论文使用VASP/PAW，PBE标签及另行加入D3的分支。当前使用QE和PSlibrary，是一套新的独立参考方案，不是相同POTCAR/程序的逐项复现。
- 下载权重的确切checkpoint与D3阻尼/三体项未完全配对。当前输入同时准备PBE和明确指定的PBE-D3(0)、仅两体分支，供后续选择；不是默认安排8个正式大体系作业。
- 计算在MLIP弛豫构型上固定晶胞单点进行。即使SCF成功，也不等于完成DFT弛豫结合能、k点/截断收敛或实验验证。

## 输入与参数

结构来源：`experiments/20261203/reference_candidates/`中的4个107原子近邻/远邻构型，生成前逐一验证原始SHA-256。原子顺序、晶胞与坐标保持不变，不转换元素次序或重新弛豫。

赝势：QE官方目录的`Ag.pbe-n-kjpaw_psl.1.0.0.UPF`和`Au.pbe-n-kjpaw_psl.1.0.0.UPF`，均为PBE PAW、11价电子、标量相对论、不启用SOC。工具固定文件哈希并检查UPF头。赝势文件不提交本仓库；来源与许可声明另行记录。

本轮预检参数：60 Ry波函数截断、480 Ry电荷密度截断、Marzari–Vanderbilt展宽0.02 Ry、非自旋极化、SCF阈值1e-8 Ry。单原子fcc原胞用8×8×8网格，107原子输入用2×2×2网格。这些是明确的起始设置，**没有证明达到2 meV能差收敛**。60 Ry不是因数值接近就等价于论文650 eV；不同赝势需要独立收敛测试。

输入内`max_seconds=105`是预检上限，不能把这些输入不加审查地当长作业模板。`nstep=0`只做初始化，不能生成DFT能量标签。正式参考计算必须另设预算，并冻结新的请求。

## 离线使用

```text
python -B -m unittest discover -s dft-reference -p test_qe_reference.py -v
python -B dft-reference/qe_reference.py --repository . --pseudo-dir <audited-UPF-folder> --destination <new-request-folder>
```

`run_readiness.py`仅可在已授权计算节点运行；固定最多6个`pw.x`调用、每次120秒、4 MPI进程，超时即停止后续调用。4个单原子SCF用于运行冒烟检查，随后2个大胞初始化用于输入与内存预检。其结果不进入原4个缺陷结构的独立DFT标签字段。

## 批处理启动修复

2026-12-03的一次提交在QE启动前以`module: command not found`失败。修正版`run_readiness.slurm`不再依赖全局`/etc/profile`，显式加载已核验的Modules初始化脚本，记录启动阶段、校验二进制哈希及依赖库，并为后续Slurm步骤显式设定`SLURM_EXPORT_ENV=ALL`。

复制并填写`environment.example.sh`形成私有`environment.sh`，不要提交账号或站点私有路径。使用默认`preflight`模式只检查运行条件，不启动QE、MPI或调度器。`run`模式另要求Slurm分配及4任务。提交端应从白名单化的干净环境调用调度器，避免`--export=NONE`隐式获取用户登录环境；具体站点行为仍须一次新的批处理实测，**登录节点预检通过不等于计算节点修复已通过**。

上述为2026-12-03阶段：当时一提交额度已耗尽，修正版仅只读预检。2026-12-04在用户新授权与独立冻结预算下完成计算节点验证；不是在旧额度内自动重投。保留旧失败源码和回执，不覆盖历史冻结请求。

## 输出判定

仅同时满足进程成功、`JOB DONE.`、SCF收敛语句、唯一总能量、完整原子力、正确原子数及SCF残差阈值时，解析器才接受一个单点结果。初始化结果、超时结果、未收敛结果、重复拼接日志和缺力输出均不能充当能量标签。

SCF残差是迭代误差指标，不是赝势、泛函、SOC、有限尺寸或k点误差。近远能差必须在相同组成/晶胞/方法/赝势/截断/k点/展宽下计算后再相减；不同软件的绝对总能量不能直接与MLIP绝对能量相减。

## 证据复核层次

本轮额外保留原始归档独立复核、干净路径副本复核和模型元数据身份审计的白名单摘要，见`../experiments/20261204_dft_sop/integrity_summary.json`及`model_identity_audit.json`。原始归档复核不导入生产QE解析器；干净路径副本仍沿用同机Python包，不等于容器/新机器复现。快照时间晚于何项修改必须明确，不能用早期快照证明后续文件。模型元数据审计仍未解决checkpoint、训练分支或独立权重许可。完整私有日志和权重不公开。

## 2026-12-11启动链诊断补充

D14远邻配对尝试在MPI/Hydra路径失败，本轮新增有效DFT=0；先前计算节点成功不等于这次启动已修复。[本轮证据与未授权下一轮方案](../experiments/20261211_launch_audit/README.md)保留全部缺项。

`launch_diagnostics.py`只做离线分类与回执一致性检查，不提交作业；runner COMPLETE与接受SCF/初始化分开。`mpi_smoke.c`仅为下一轮准备的C源，未编译、未运行，不应直接在登录节点执行。
