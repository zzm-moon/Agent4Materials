# Ag–Au：从二元接口到一个小材料问题

本目录不训练模型、不生成新DFT标签。使用公开Ag–Au权重，研究固定周期晶胞中稀溶质与单空位的相互作用。结果是**单势模型预测**，不是新测量、独立DFT结果或论文全流程复现。

结果、来源、失败和图表：[2026-12-03实验记录](../experiments/20261203/README.md)。

## 文件与真实输入输出

|脚本|输入|输出|
|---|---|---|
|`probe.py`|已锁定SHA256的原始Ag–Au模型|官方格式转换、逐节点比较、显式`[Ag, Au]`元素顺序、自洽检查、纯组元E–V样本|
|`binary_core.py`|坐标、晶胞/PBC、显式类型、模型哈希|总能量、原子力、总维里；原子量求和与资源检查|
|`select_training.py`|来源和SHA256锁定的公开训练ZIP|不经挑误差的固定16帧诊断子集及来源索引；不是holdout|
|`label_check.py`|冻结子集、选择清单、模型|能量/力/应力误差、全部逐样本误差；不拟合能量偏置|
|`compare_robustness.py`|E06/E08已归档结果|能量/结合能差、去整体平移后的终态坐标差；不新增求值|
|`analyze_relaxation.py`|已完成的常规缺陷结果|20组弛豫能量收支；不作唯一化学/弹性机制分解|
|`prepare_reference_candidates.py`|108位点实跑结果与结构|10个待算参考结构、4个优先近/远邻构型；不启动DFT|
|`binding.py`|模型、纯组元晶格参数、超胞、初态/力阈值|固定晶胞弛豫、POSCAR/NPZ、四能量差与远邻对照|
|`verify_evidence.py`|公开证据清单和结果文件|哈希、化学计量、能量差、残余力与统计量重算|

## 关键约定

`E_bind = E(S) + E(V) - E(SV) - E(P)`：P是N原子完整基体，S是N原子含一个置换溶质的基体，V是N−1原子空位体系，SV是N−1原子溶质—空位体系。所有项使用同一个固定晶胞，溶质与基体数目在组合中完全抵消；正号表示该条件下结合有利。

“远邻”是给定周期超胞中最远的最小镜像距离，不是无限分离。所有结构为0 K静态势能极小值；没有振动熵、迁移势垒或扩散系数。单个势不能给出已校准的不确定度，数值收敛不能替代独立标签验证。

## 离线检查

```bash
python -B binary-mlip/test_binary.py
python -B binary-mlip/test_evidence.py
python -B binary-mlip/verify_evidence.py
python -B binary-mlip/compare_robustness.py
python -B binary-mlip/analyze_relaxation.py
python -B binary-mlip/make_figures.py
python -B binary-mlip/make_report.py
```

离线检查和派生分析使用现有NumPy；重绘另需现有Matplotlib，HTML打包只需标准库。证据验证器使用Python 3.9及以上；不自动安装依赖。HTML内嵌四张真实结果图，不调用外部可视化服务。

## 真实重放

先自行准备已有、合法可用的DeePMD-kit 2.1.0 CPU运行时与官方权重，核对[来源清单](../experiments/20261203/sources.json)。不要覆盖共享环境。

```bash
python -B binary-mlip/probe.py --model AgAu-nanoalloy-model.pb --output fresh-probe
python -B binary-mlip/binding.py --model fresh-probe/AgAu-converted-dp21.pb --model-sha256 <converted-sha256> --endpoints fresh-probe/endpoints.json --endpoints-sha256 <endpoints-sha256> --repeats 3 --output fresh-binding
```

源文件、请求和执行回执必须同时冻结；历史逐字节源码在实验包各run的`source/`中。`probe.py`使用官方`convert_12_to_21`，只允许已核验的节点改动，不补假描述符。脚本内部570秒停止；调度器和外层调用还需分别设置600秒walltime和580秒timeout、2 CPU、4 GiB、0 GPU、0自动重试。上面的命令不是新作业授权。

## 许可与身份边界

AIS-Square仓库根提供LGPL-3.0文本；外链模型缺少单独可核对的许可附件，下载权重与论文具体checkpoint的映射也未完全确认。本仓库不重新发布模型权重或训练压缩包。我们的转换、验证和绘图代码与上游权重分别归属；不因本仓库许可而改变第三方许可。
