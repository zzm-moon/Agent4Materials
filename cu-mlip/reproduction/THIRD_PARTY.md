# 第三方来源与许可边界

本项目调用现有材料机器学习势，不把第三方模型、软件和论文写成原创工作。仓库已有MIT许可保持不变；它不改变下列外部工件的许可，也不授予外部模型或数据的新权利。本公开集不包含上游模型二进制、上游库源码或原训练数据集。

## 模型与论文

- 模型：[DeepModeling/AIS-Square Cu-dpgen-model固定模型卡](https://github.com/deepmodeling/AIS-Square/blob/27b91fc56c9897c7867b0613b258b2e3bfa4cbd3/models/Cu-dpgen-model/readme.md)。
- 原权重：[官方模型卡所指下载](https://aisquare.oss-us-east-1.aliyuncs.com/AIS-Square/models/Cu-dpgen-model/Cu-dpgen-model.pb)。本仓库只记录URL、字节数与SHA256，不代为分发。
- [AIS-Square模型详情页](https://www.aissquare.com/models/detail?name=Cu-dpgen-model&pageType=models)在2026-11-30的读取记录中声明模型许可为LGPL-3.0。这是当时观察到的模型级声明，不是数据集许可或最新法律状态的保证；使用者应自行核对完整上游条款。
- 论文：Zhang et al., *DP-GEN: A concurrent learning platform for the generation of reliable deep learning based potential energy models*, Computer Physics Communications 253 (2020) 107206；[arXiv:1910.12690v1](https://arxiv.org/html/1910.12690v1)。Table 2中的DP/DFT数值是论文参考列，本项目没有重新计算该DFT列。

原权重SHA256：`af467cda5c477a7b8eb6d4b2398e7588ec73b8656d1bd34d7042b22691bacb44`。

转换后SHA256：`ca4f6bf253998012e41d3a2d33c5d0d27ee9ba1a374ec520027bb6d899d3d0b5`。

## 软件与方法依据

- 实测推理环境：[DeePMD-kit v2.1.0](https://github.com/deepmodeling/deepmd-kit/tree/v2.1.0)，外部依赖，不打包发行。
- 模型转换调用[DeePMD-kit v2.2.11官方转换源码](https://raw.githubusercontent.com/deepmodeling/deepmd-kit/v2.2.11/deepmd/utils/convert.py)中的5个文本转换函数；本地记录的源码SHA256为`aa21690a8de398d665c154dfdd4bb911aaa835536c8532925a4f3abb721c4999`，许可记录为LGPL-3.0-or-later。该源码不随本仓库分发，`prepare_model.py`要求使用者单独提供并校验。
- 可选描述符出口处理依据：[官方v2.2.11推理实现](https://docs.deepmodeling.com/projects/deepmd/en/v2.2.11/_modules/deepmd/infer/deep_pot.html)。本项目隔离子类只放行指定可选出口，不填零、不改变权重。
- 零压空位方法依据：[历史DP-GEN空位脚本](https://github.com/deepmodeling/dpgen/blob/c4e112a8ca2385d1ed7bf544e31152f0cae6b83a/dpgen/auto_test/gen_03_vacancy.py)及[同提交LAMMPS辅助代码](https://github.com/deepmodeling/dpgen/blob/c4e112a8ca2385d1ed7bf544e31152f0cae6b83a/dpgen/auto_test/lib/lammps.py)。本次采用SciPy优化，不宣称逐命令重放原LAMMPS流程。

上游模型的四模型身份、训练种子、精确训练版本和训练数据许可未完全确认。107个原始常量保持不变，是转换检查的一部分，不足以证明旧运行时和新运行时在所有输入下数值等价。
