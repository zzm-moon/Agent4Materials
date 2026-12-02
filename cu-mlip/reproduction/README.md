# 公开Cu复现包

此目录把**实际执行的科学代码**、**选定执行证据**与**新公开辅助工具**分开，不改写私有原始归档。源码和配置位于`executed/`（C07）、`diagnostic_executed/`（C08），均按字节复制；`run.sh`等集群专用启动器不公开。

## 1. 不计算也能复核

从仓库根目录，在已有NumPy的Python环境运行：

```bash
python -B cu-mlip/reproduction/verify_publication.py
python -B cu-mlip/reproduction/render_results.py --output cu-mlip/outputs/report-check
```

第一条只校验静态文件/源码哈希、5项保存指标及104项数组比较；退出0表示结果与已记录证据一致（**仍含1项失败**）。第二条另需Matplotlib、SciPy及可用的中文字体，只从已保存数据绘图，不导入DeePMD。输出目录必须不存在，避免覆盖。

发布用`render_results.py`只调整归档位置、输出位置与公开说明；已执行离线重绘并核对数值，不是新势函数计算。中文字体不一致可能影响图形外观，不影响JSON/NPZ数值。

## 2. 原计算环境（未自动安装）

|软件|实测版本|
|---|---|
|Python|3.9.7|
|DeePMD-kit|2.1.0，CPU|
|TensorFlow|2.7.0|
|NumPy|1.21.2|
|SciPy|1.7.3|

不需要ASE、LAMMPS、VASP、GPU或付费API执行本套静态流程。**不要把仓库主目录Python≥3.11的Agent占位原型环境与这里混用。**适配器有明确版本检查，换版本需要重新验证，不应删除检查来强行运行。

## 3. 模型不随仓库分发

来源和许可见[THIRD_PARTY.md](THIRD_PARTY.md)，机器可读记录见`provenance/model_record.json`及`provenance/converter_source_manifest.json`。分别从记录的官方URL取得原始模型和官方转换源码，自行核对上游条款；不要使用来历不明的同名文件。

如果已有私有归档中的原始及转换模型，核对SHA256后直接进行第4节。否则可在已核对的DeePMD环境中，给以下工具提供本地文件：

```bash
timeout --signal=TERM --kill-after=10s 120s python -B cu-mlip/reproduction/prepare_model.py \
  --original /path/to/Cu-dpgen-model.original.pb \
  --upstream /path/to/deepmd_convert_v2_2_11.upstream.py \
  --output /path/to/new-preparation/output
```

`new-preparation/output`和其同级`tmp`必须均不存在。工具先验证两份外部输入哈希，调用已记录的官方转换函数，核验107个原始常量及输出模型哈希；不下载、不安装、不自动重试。若转换后的字节哈希不同，立即停止，不改预期哈希来放行。

**状态边界：**`prepare_model.py`的`convert`函数逐字复制自已使用的本地转换工具；新命令行和保存包装仅做语法核查，未为本次GitHub发布重新运行TensorFlow转换。历史转换证据在`provenance/conversion_manifest.json`。不要把公开包装器视为跨平台安装或环境锁文件。

## 4. 真实科学复跑（需要另行批准预算）

原轮次8次提交已全部终态，授权不自动延续。准备与复跑都应在集群允许的计算资源内执行，不能在登录节点启动整套计算；分区/账号/队列必须由使用者按所在集群选择。

已使用的上限：每次2 CPU、4 GiB、0 GPU、walltime600秒，内部timeout480秒、终止宽限10秒、自动重试0；新机器可能不能在同一时限内完成，应记录超时而非无限重试。

在分配好的计算节点和上述版本环境内：

```bash
export OMP_NUM_THREADS=2
export OPENBLAS_NUM_THREADS=2
export MKL_NUM_THREADS=2
export TF_NUM_INTRAOP_THREADS=2
export TF_NUM_INTEROP_THREADS=1
export TF_INTRA_OP_PARALLELISM_THREADS=2
export TF_INTER_OP_PARALLELISM_THREADS=1
export DP_INTRA_OP_PARALLELISM_THREADS=2
export DP_INTER_OP_PARALLELISM_THREADS=1
export KMP_BLOCKTIME=0
export PYTHONNOUSERSITE=1
export CUDA_VISIBLE_DEVICES=-1
timeout --signal=TERM --kill-after=10s 480s python -B cu-mlip/reproduction/executed/reproduce.py \
  --original /path/to/Cu-dpgen-model.original.pb \
  --model /path/to/Cu-dpgen-model.converted-dp21.pb \
  --output /path/to/new-scientific-output \
  --gates cu-mlip/reproduction/executed/gates.json \
  --expected cu-mlip/reproduction/executed/reference_metrics.json
```

原执行还限制了CPU亲和性；其机器特定编号已脱敏。环境变量示例不承诺不同硬件/调度绑核的逐比特一致性。输出目录必须不存在。原代码核对模型与运行库源码哈希，不会因为结果接近而替换模型身份。

流程依次执行compatibility、baseline、size、extended、zero_pressure；每一阶段必须满足既定门槛，失败即写出失败结果，不用后续成功覆盖。阅读退出码、`workflow.json`和各阶段`result.json`，不能只凭调度任务消失判断完成。

## 5. 证据边界

- `reference_metrics.json`是先前同模型结果，不是论文目标，也不是独立DFT验证。
- `data/`保留相同初态/不同弛豫停点的两份N500数组，离线可以重新得到严格数组的1项失败。
- 原始力、维里及结构数值没有因脱敏而改变；变更清单见`publication_manifest.json`。
- `SHA256SUMS`检查的是这份公开包，不能替代模型来源、许可、物理收敛或泛化准确性的检查。
- 尚未开展Agent基准、主动学习、DFT标注或训练；模型文件之外的上游源码/数据需按各自许可取得。
