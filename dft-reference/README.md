# 独立DFT参考：先验证运行链，再验证材料结论

此工具用于读取已冻结的Ag–Au候选结构，生成Quantum ESPRESSO输入，并严格解析单点SCF输出。它不训练模型、不提交作业、不安装软件、不自动重试。当前状态及失败记录见`../experiments/20261203_dft_reference/README.md`。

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

本轮一提交额度已耗尽，修正版只做只读预检，未重投。保留旧失败源码和回执，不覆盖历史冻结请求。

## 输出判定

仅同时满足进程成功、`JOB DONE.`、SCF收敛语句、唯一总能量、完整原子力、正确原子数及SCF残差阈值时，解析器才接受一个单点结果。初始化结果、超时结果、未收敛结果、重复拼接日志和缺力输出均不能充当能量标签。

SCF残差是迭代误差指标，不是赝势、泛函、SOC、有限尺寸或k点误差。近远能差必须在相同组成/晶胞/方法/赝势/截断/k点/展宽下计算后再相减；不同软件的绝对总能量不能直接与MLIP绝对能量相减。
