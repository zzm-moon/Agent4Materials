# Ag–Au独立DFT参考：环境已核查，启动修复待实跑

时间：北京时间2026-12-03。承接上一轮4个近邻／远邻缺陷结构，不增加材料种类、不训练新模型。

**本轮取得的是可审计的DFT输入和启动问题诊断，不是新的材料精度结果。新增独立DFT能量、力标签均为0。**

## 1. 实际做了什么

|项目|当前证据|结论边界|
|---|---|---|
|HPC4|SSH可用；QE 7.3.1模块可见；二进制哈希及动态库解析已核|运行输出版本尚未取得，模块版本不是实跑版本回执|
|HPC6|SSH可用；本次`module avail espresso`与默认PATH未发现QE|有限搜索，不证明整台服务器没有任何可用安装|
|VASP|两端本次模块只显示VASPKIT，默认PATH未见VASP|VASPKIT不是VASP；没有假定VASP/POTCAR许可|
|赝势|下载并解析Ag/Au PSLibrary 1.0.0 PBE PAW官方文件，固定哈希|11价电子、标量相对论；不是原论文POTCAR|
|输入|4个小原胞SCF、2个107原子初始化；另存4构型×2方法单点输入|后8份均PREPARED_NOT_EXECUTED，不是已安排的8个作业|
|一次调度|4 CPU、请求16 GiB、0 GPU、900秒walltime、0自动重试|FAILED，退出码127，计时时长00:00:00；尚未进入QE|
|启动修复|显式Modules初始化、二进制校验、阶段标记；干净环境只读预检通过|只在登录节点检验，不是批处理／MPI／SCF通过|

原始日志留在私有副线工作区。公开版仅包含脱敏摘要、哈希、输入、冻结源码和不含账号/路径的错误文本，不上传赝势或原始集群配置。

## 2. 两个启动问题必须分开

**已确认的路径问题：** QE模块添加的是`.../bin`，但实际`pw.x`位于`.../bin/bin/pw.x`。定位后采用已核验的绝对可执行路径，没有编辑系统模块。

**实际短作业失败：** 标准错误只有`bash: module: command not found`，无`pw.out`、无worker结果、无DFT标签。登录节点中仅加载`/etc/profile`却能成功，因此不能把“计算节点缺少同一初始化文件”当成已证明原因。失败可能发生在Slurm获取用户环境或批处理启动初始化阶段；当前证据不能精确区分。

Slurm官方文档说明`--export=NONE`会隐式尝试获取用户登录环境，这也是需要排查的路径。修正版避免依赖全局profile，显式加载已核验的Modules脚本；下一次提交应使用白名单干净环境和`--export=ALL`，并通过阶段标记识别实际失败点。**这仍是待批处理实测的修复，不宣称完全解决。**

本轮只提交一次，预算已耗尽。未因启动失败耗时短就增加第二次提交，也未取消任何其他作业。调度器`--test-only`预估曾出现远未来日期，与真实立即失败不一致，不能把该预估作为可用排队ETA。

## 3. 方法与来源

原论文：VASP、PAW、PBE，平面波截断650 eV，Monkhorst–Pack网格间距0.1 Å⁻¹，能量收敛阈值1e-6 eV；另有D3迁移分支。本文没有从这些方法段落核实到完整POTCAR身份、展宽、SOC及D3阻尼/三体设置；不以常见默认值补成事实。

新输入明确采用QE/PSlibrary，是**新的独立参考计算设计**，不是原VASP设置完全复现。PBE与PBE-D3(0)两体分支分开，不把缺省D3设置混写成“PBE-D3已匹配”。选定赝势各为11价电子、标量相对论，未包含显式自旋轨道耦合。Au的SOC影响、赝势与泛函系统误差仍需后续评估。

|设置|当前起始值|仍需验证|
|---|---|---|
|波函数／电荷密度截断|60／480 Ry|UPF头中Ag最低建议约45.13／180.54 Ry，Au约40.99／363.69 Ry；建议值不等于缺陷能差已收敛|
|k点|小原胞8³；107原子超胞2³|不能把2³称为原论文0.1 Å⁻¹网格等价设置|
|展宽|Marzari–Vanderbilt，0.02 Ry|展宽和k点要联合收敛；不能忽略有限展宽能量约定|
|SCF阈值|1e-8 Ry|仅控制电子迭代，不是全部误差条|
|D3分支|zero damping，关闭三体|只是明确的备选分支，尚未与旧权重精确配对|
|大胞结构|原E05的107原子MLIP弛豫几何、固定晶胞|单点不是DFT弛豫结合能|

QE许可证文本为GPL v2。PSlibrary作者主页声明GNU GPL；文件级来源、字节数、哈希与头信息已记录，不把仓库自身MIT许可证套到第三方赝势，也不在本仓库重分发UPF文件。

## 4. 成本、下一步与停止条件

此次尚未执行SCF，所以**没有实测DFT秒数、内存峰值、每SCF步成本或4个大胞总成本**。不能用MLIP推理时间估算DFT时间；Slurm的00:00:00是启动失败计时，不是“DFT很快”。请求16 GiB也不等于此次实际用到或由站点强制执行的内存量。

建议下一轮只做修正版预检，仍限定1次提交、4 CPU、16 GiB、0 GPU、900秒walltime、0自动重试；使用新目录与新冻结请求。先通过4个小原胞SCF，再做2个大胞初始化。若失败或超时即停止；不自动扩CPU、安装软件或改投大作业。

预检成功后，再单独安排一个107原子受限SCF成本试点。之后才讨论4个关键构型的成对单点，以及截断、k点、展宽收敛。近远能差稳定到2 meV仅是拟定数值目标，未达到；泛函、SOC、赝势偏差不会随该阈值自动消失。

上轮Au/Ag约+13 meV、Ag/Au约−58 meV的近远偏好仍是待检验假设。应先比较同组成近远能量差，再考虑绝对结合能。候选是看过MLIP预测后针对性选出，不是无偏测试集。

## 5. 工件与复核

- `request.json`：本轮实际冻结的资源与6项预检请求。
- `inputs/`：实际上传的预检输入；本轮均未进入QE。
- `prepared_defect_inputs/`：4构型×PBE/D3两套备选单点输入，全部未执行。
- `failed_run_source/`：实际提交的Python源码快照，不拿修正版冒充实跑版。
- `launcher_fix/`：修正的通用启动器与脱敏登录节点预检证据，未重新提交。
- `outcome.json`、`sources.json`：状态、来源、许可证边界与公开回执。
- `checks.json`、`manifest.json`：离线测试／文件完整性检查，不是材料精度分数。
- `report.html`：无外部依赖的简明状态报告。

原来的Cu/AgAu结果和候选清单没有改动。历史严格数组103/104的失败仍保留；本轮不重新解释为通过。

## 参考

1. [Ag–Au原论文方法段](https://arxiv.org/html/2108.06232v1)。
2. [QE 7.3.1输入定义源码](https://raw.githubusercontent.com/QEF/q-e/qe-7.3.1/PW/Doc/INPUT_PW.def)。
3. [Ag官方赝势目录](https://pseudopotentials.quantum-espresso.org/legacy_tables/ps-library/ag)、[Au官方赝势目录](https://pseudopotentials.quantum-espresso.org/legacy_tables/ps-library/au)。
4. [PSlibrary作者主页与许可声明](https://dalcorso.github.io/pslibrary/)、[QE 7.3.1许可证](https://raw.githubusercontent.com/QEF/q-e/qe-7.3.1/License)。
5. [Slurm sbatch环境导出说明](https://slurm.schedmd.com/sbatch.html)。
