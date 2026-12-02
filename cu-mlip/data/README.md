# 公开数值与结构数据

这些文件选自已结束的C01—C08作业，不是新运行。仅选取`output/`中的JSON、CSV、NPZ及VASP格式结构；不提交逐次求值JSONL、调度输出、错误日志、登录节点信息或模型文件。

|轮次|实际状态|用途|
|---|---|---|
|C01|完成|输入接口、导数与不变性检查|
|C02|失败|NumPy布尔对象JSON序列化失败；留下的`result.json`为`STARTED`，不是仍在运行，也不是成功|
|C03|完成|修复序列化后的材料基线|
|C04|完成|尺寸、初态、力阈值和孤立原子参考|
|C05|完成|扩展输入和9分量导数验证|
|C06|完成|零压空位条件|
|C07|完成|五阶段新进程重放|
|C08|完成|两份N500保存结构的维里差异诊断|

每次申请2 CPU、4 GiB、0 GPU、600秒walltime；内部timeout480秒、自动重试0。8次提交全部结束，主作业计时合计738秒、分配CPU时间1476 CPU秒；这些不等于端到端研究总耗时。

JSON中的`hostname`、`job_id`、`cpu_affinity`及`executable`字段用明确的占位说明替换；诊断输入路径改为`data/`相对路径。科学浮点值、数组、结构及检查布尔结果不变。每个复制文件的原始与公开哈希见`../reproduction/publication_manifest.json`。

`../reproduction/provenance/replay_array_verification.json`中的`archive_verification`计数属于当时的私有完整归档（含日志），不等于本公开数据集的文件数。严格数组结果是103/104，通过诊断不代表这项失败消失。NPZ可以用`numpy.load(..., allow_pickle=False)`读取。
