# 二元/低组元候选审计

日期：2026-12-02。来源仓库固定到AIS-Square `ONLINE`分支提交`7ceb258d3c8dc40ae8eb3b342541b468703caf15`时的官方模型目录；本记录不下载权重、不安装环境、不启动计算。6份模型卡/数据卡及元数据已实际读取并在私有工作区保存文本快照、HTTP状态和SHA-256；公开文档只提供冻结来源，不再分发原文快照。

| 候选 | 官方声明 | 已知缺项 | 当前决定 |
|---|---|---|---|
| Ag–Au nanoalloy | 官方模型页给出Ag–Au纳米合金DP模型、四模型训练说明、6 Å截断和论文引用；页面还明确说报道的表面构型没有显式进入训练数据库，并把宽范围表面泛化描述为预期能力。 | 权重哈希、实际`type_map`、可复用旧版运行时、许可、训练/测试划分和独立DFT标签尚未在本项目闭合。表面泛化是来源页面的主张，不是本项目独立验证。 | 暂不计算 |
| Al–Cu–Mg | 官方模型页声称覆盖全浓度空间，并列出形成能、EOS、间隙、空位、表面和弹性模量等基准；页面给出四模型训练和9 Å生产模型说明。 | 这是三元而非二元；仍缺权重哈希、实际`type_map`、旧版运行时、许可和独立参考集核对。不能因为官方页称“ready”就跳过本项目的身份/单位/参考态检查。 | 二阶段候选，不计算 |
| Cu | 已完成单元素Cu模型的来源、哈希、旧版运行时兼容和有限性质复现；仍保留103/104严格数组边界。 | 独立DFT精度和训练集不重叠仍未知。 | 先完成修复版真实HPC回归 |

## 选择原则

从Cu进入复杂材料，不是按“元素数量越多越好”推进。下一候选必须同时满足：模型文件可获取且哈希锁定、元素映射可由模型本身和来源共同确认、运行时可复现、许可可记录、单位/参考态明确，并有与目标性质匹配的独立参考或至少可审计的参考协议。

因此当前更合理的路线是：先用修复版完成Cu工具真实回归；再对一个官方二元模型做只读身份核验和最小能量/力接口测试；只有接口和参考集闭合后，才进入缺陷、表面或有限温度。Ag–Au的表面任务与Al–Cu–Mg的全浓度声明都不能直接替代独立验证。

## 目录纠正与来源证据

Al–Cu–Mg官方目录实际拼写为`models/AlMgCu-full-consentration-model`，不是按标准英文拼写推测出的路径。此前按路径匹配判断该候选不存在是误判，现已由冻结提交下的模型卡和`index.meta`纠正。目录存在仍不代表本项目已验证权重可运行。

|证据|固定提交下的原始入口|
|---|---|
|Ag–Au模型卡|[readme.md](https://raw.githubusercontent.com/deepmodeling/AIS-Square/7ceb258d3c8dc40ae8eb3b342541b468703caf15/models/AgAu-nanoalloy-model/readme.md)|
|Ag–Au权重入口元数据|[index.meta](https://raw.githubusercontent.com/deepmodeling/AIS-Square/7ceb258d3c8dc40ae8eb3b342541b468703caf15/models/AgAu-nanoalloy-model/index.meta)|
|Ag–Au训练数据卡|[readme.md](https://raw.githubusercontent.com/deepmodeling/AIS-Square/7ceb258d3c8dc40ae8eb3b342541b468703caf15/datasets/AgAu-nanoalloy/readme.md)|
|Ag–Au数据入口元数据|[index.meta](https://raw.githubusercontent.com/deepmodeling/AIS-Square/7ceb258d3c8dc40ae8eb3b342541b468703caf15/datasets/AgAu-nanoalloy/index.meta)|
|Al–Cu–Mg模型卡|[readme.md](https://raw.githubusercontent.com/deepmodeling/AIS-Square/7ceb258d3c8dc40ae8eb3b342541b468703caf15/models/AlMgCu-full-consentration-model/readme.md)|
|Al–Cu–Mg权重入口元数据|[index.meta](https://raw.githubusercontent.com/deepmodeling/AIS-Square/7ceb258d3c8dc40ae8eb3b342541b468703caf15/models/AlMgCu-full-consentration-model/index.meta)|

Ag–Au数据元数据给出的[ZIP入口](https://aisquare.oss-us-east-1.aliyuncs.com/AIS-Square/datasets/AgAu-nanoalloy/AgAu-nanoalloy.zip)仅核实为官方发布链接，未下载或检查压缩包内部。Al–Cu–Mg权重元数据关联`datasets/AlMgCu-full-consentration`，本轮未继续审计该数据集。

## 训练数据不等于独立参考

Ag–Au数据卡自称是用于训练的DFT数据，描述BCC/HCP/FCC初始构型、扰动、压缩及短AIMD。标注设置列为VASP/PBE/PAW、650 eV截断、0.1 Å⁻¹的k网格间距和1e−6 eV的能量收敛；数据格式列明能量eV、力eV/Å、维里eV。这些是来源卡声明，尚未对包内输入/标签逐项验证。

模型卡称论文报告的表面构型未显式进入训练库，而数据卡称探索考虑体相和表面。两者可能指不同阶段、子集或特定报告构型；目前只能记为范围待核，不能直接宣判矛盾，更不能声称独立测试集已闭合。必须对照原始划分、构型身份和标签来源；从公开训练包随机切出一部分不构成对已有预训练权重的独立验证。

下一步完整门槛见[验证路线](20261202_Validation_Roadmap.md)。在Cu修复版真实回归和参考协议未闭合前，不把候选审计升级为新材料计算。
