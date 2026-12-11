import argparse
import html
import json
import pathlib
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from string import Template
from urllib.parse import unquote, urlsplit

from audit_session import read_json
from qe_reference import digest, write_json
from session_findings import build_findings


def table(headers, rows):
    heading = "".join("<th>" + html.escape(str(value)) + "</th>" for value in headers)
    body = "".join("<tr>" + "".join("<td>" + html.escape(str(value)) + "</td>" for value in row) + "</tr>" for row in rows)
    return '<div class="table-scroll"><table><thead><tr>' + heading + "</tr></thead><tbody>" + body + "</tbody></table></div>"


class ReportResources(HTMLParser):
    def __init__(self):
        super().__init__()
        self.resources = []
        self.ids = set()
        self.fragments = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag in ("script", "iframe", "object", "embed") or any(name.startswith("on") for name in values):
            raise ValueError("Report must not execute scripts or embedded services")
        if "id" in values:
            if values["id"] in self.ids:
                raise ValueError("Duplicate report section ID")
            self.ids.add(values["id"])
        for field in ("src", "href"):
            if field not in values:
                continue
            target = urlsplit(values[field])
            if target.scheme or target.netloc:
                raise ValueError("Report references must be offline local resources")
            if target.path:
                self.resources.append(unquote(target.path))
            elif target.fragment:
                self.fragments.append(target.fragment)


def referenced_file_hashes(root, report):
    parser = ReportResources()
    parser.feed(report)
    parser.close()
    if set(parser.fragments) - parser.ids:
        raise ValueError("Report has an unresolved section link")
    repository = root.resolve().parents[1]
    files = {}
    for relative in sorted(set(parser.resources)):
        target = (root / relative).resolve()
        if not target.is_relative_to(repository) or not target.is_file():
            raise ValueError("Report reference is missing or outside the repository: " + relative)
        files[relative] = digest(target)
    return files


def render_documents(root):
    findings = build_findings(root)
    primary, counts, resources = findings["primary_result"], findings["counts"], findings["resources"]
    summary = read_json(root / "completed_summary.json")
    prior = read_json(root / "prior_rechecks.json")
    components = read_json(root / "ag_baseline_energy_components.json")["differences_mev"]
    cutoff = read_json(root / "ag_cutoff_sensitivity.json")
    refined = read_json(root / "ag_pair_c80_k3.json")["comparison"]
    ag_eos, au_eos = (read_json(root / (symbol + "_local_eos.json")) for symbol in ("ag", "au"))
    integrity = read_json(root / "integrity_summary.json")
    archive, snapshot = integrity["private_archive_recheck"], integrity["clean_snapshot_1"]
    model_identity = read_json(root / "model_identity_audit.json")
    updated = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
    refinement_rows = []
    labels = {"cutoff": "截断60/480→80/640Ry", "kmesh": "网格3³→4³", "smearing": "MV展宽0.02→0.01Ry"}
    for item in findings["refinements"]:
        paired = "缺失，不能判断" if item["paired_change_mev"] is None else f'{item["paired_change_mev"]:+.6f}meV'
        verdict = "通过局部2meV变化门槛" if item["status"] == "WITHIN_LOCAL_TOLERANCE" else "配对未完成"
        refinement_rows.append([labels[item["kind"]], item["near_status"], item["far_status"], paired, verdict])
    run_rows = []
    for record in summary["resource_accounting"]:
        run = next((item for item in summary["runs"] if item["run"] == record["run"]), None)
        if run:
            task_summary = "; ".join(f'{status}: {sum(item["current_status"] == status for item in run["tasks"])}' for status in ("ACCEPTED_SCF", "ACCEPTED_INITIALIZATION", "REJECTED", "NOT_EXECUTED") if any(item["current_status"] == status for item in run["tasks"]))
        else:
            task_summary = "4个31原子MLIP弛豫；53次势求值；不是DFT"
        scheduler = record["scheduler"]
        run_rows.append([record["run"], scheduler["state"], record["walltime_seconds"], f'{scheduler["elapsed_seconds"]}s', task_summary])
    eos_rows = [[symbol, f'{data["fit_five_points"]["fcc_lattice_angstrom"]:.6f}', f'{data["fit_central_three"]["fcc_lattice_angstrom"]:.6f}', f'{data["fit_five_points"]["local_bulk_modulus_gpa"]:.2f}', f'{data["three_point_slope_minus_analytic_pressure_gpa"]:+.3f}'] for symbol, data in (("Ag", ag_eos), ("Au", au_eos))]
    pressure_rows = []
    for symbol in ("Ag", "Au"):
        stress = read_json(root / (symbol.lower() + "_stress_diagnostics.json"))
        comparison, witness = stress["comparison"], stress["stress_witness"]
        pressure_rows.append([symbol, f'{witness["total_pressure_gpa"]:+.3f}',
            f'{comparison["total_three_point_pressure_gpa"]:+.6f}', f'{comparison["total_five_point_pressure_gpa"]:+.6f}',
            f'{comparison["total_five_point_minus_printed_gpa"]:+.6f}', f'{comparison["d3_five_point_minus_printed_gpa"]:+.6f}'])
    source_rows = [[entry["name"], entry["status"], entry.get("sha256", "不可用"), entry["url"]] for entry in read_json(root / "source_audit.json")["sources"]]
    parameters = table(["层级", "本轮设置", "边界"], [
        ["输入", "31原子Ag基体：30Ag+1Au，另有1个空位；近/远两个构型", "32个理想位点，不是107原子稀释目标"],
        ["结构", "单势MLIP弛豫坐标；固定同一晶胞", "未做DFT离子弛豫或变胞"],
        ["参考方法", "QE7.3.1 / PSlibrary PAW / PBE-D3(0)，仅两体", "不是原论文VASP/POTCAR的精确复制"],
        ["电子结构", "Ag/Au各11价电子；nspin=1；标量相对论；无SOC", "方法与下载checkpoint的配对未完成"],
        ["基线", "60/480Ry；3×3×3，偏移000；MV0.02Ry；197条带", "有展宽的F，不是直接的零展宽极限"],
        ["电子收敛", "conv_thr=1e-8Ry；严格总能量/总力解析", "SCF残差不是材料能差误差条"],
    ])
    template = Template('''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ag–Au独立参考与可迁移SOP · 2026-12-04</title>
<style>
:root{--ink:#172c39;--muted:#526878;--line:#d7e2e7;--teal:#087f8c;--amber:#9e5d17;--paper:#fff;--bg:#edf3f5}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.75 "Segoe UI","Microsoft YaHei",sans-serif}main{max-width:1160px;margin:auto;padding:34px 24px 80px}header{background:#173848;color:white;border-radius:20px;padding:36px;margin-bottom:22px}h1{font-size:34px;line-height:1.4;margin:12px 0}h2{font-size:27px;line-height:1.4}h3{font-size:20px}p{margin:12px 0}.eyebrow{font-size:13px;letter-spacing:2px;color:#90ddd8}.lead{color:#dbedf1}.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:13px;margin:22px 0}.metric{padding:18px;border:1px solid var(--line);border-radius:12px;background:var(--paper)}.metric strong{font-size:29px;display:block;color:var(--teal)}.metric span{font-size:14px;color:var(--muted)}section{background:white;padding:28px;border-radius:16px;margin:18px 0;scroll-margin-top:12px}a{color:#066e85}nav{display:flex;flex-wrap:wrap;gap:10px 20px;padding:12px 4px;font-size:15px}.callout{border-left:5px solid var(--amber);background:#fff5e7;padding:16px 20px}.good{border-left-color:var(--teal);background:#eaf7f5}.flow{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}.flow div{padding:17px;background:#eef5f7;border-radius:10px}.flow b{display:block;color:var(--teal)}.table-scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px;margin:18px 0}th,td{text-align:left;vertical-align:top;border-bottom:1px solid var(--line);padding:12px 10px}th{background:#edf5f6}td{overflow-wrap:anywhere}figure{margin:26px 0}img{display:block;width:100%;height:auto;border-radius:10px;border:1px solid var(--line)}figcaption,.fine{font-size:14px;color:var(--muted)}code{font-family:Consolas,monospace;background:#edf3f5;padding:2px 5px;border-radius:4px}pre{background:#edf3f5;padding:18px;overflow:auto;font-size:13px}details{border:1px solid var(--line);border-radius:8px;padding:13px 17px;margin:10px 0}summary{font-weight:600;cursor:pointer}.equation{font:20px/1.8 Consolas,monospace;padding:15px;background:#edf5f6;border-radius:9px}footer{font-size:14px;color:var(--muted);margin-top:25px}.two{display:grid;grid-template-columns:1fr 1fr;gap:16px}
@media(max-width:760px){main{padding:14px 12px 45px}header,section{padding:21px}h1{font-size:27px}.metrics,.flow{grid-template-columns:1fr 1fr}.two{display:block}table{min-width:620px}}@media print{body{background:white}main{max-width:none;padding:0}nav{display:none}section{break-inside:avoid;border:1px solid #ccc}header{color:black;background:white;border:1px solid #ccc}.lead,.eyebrow{color:#444}}
</style></head><body><main>
<header><div class="eyebrow">AGENT4MATERIALS / 有界计算 · 独立证据 · 可复盘决策</div><h1>从“势能算出来”到“结果能信多少”</h1><p class="lead">Cu → 简单Ag–Au → 小规模独立DFT参考。此次新增真实参考，不扩组元、不训练模型、不把程序跑通等同于科学验证。</p><div class="fine" style="color:#bed8e0">北京时间2026-12-04 · 报告生成：$updated · 全部图表可离线查看，无可视化服务或网络请求</div></header>
<div class="metrics"><div class="metric"><strong>$scf</strong><span>严格接受的SCF：$primitive个原胞 + $defect个缺陷单点</span></div><div class="metric"><strong>$geometries</strong><span>实际独立缺陷几何；加密计算不增加样本多样性</span></div><div class="metric"><strong>$dft meV</strong><span>基线DFT近远差；MLIP为$mlip meV</span></div><div class="metric"><strong>尚未闭环</strong><span>缺远邻加密配对、DFT弛豫、尺寸及方法身份</span></div></div>
<nav><a href="#answer">结论</a><a href="#framework">框架与输入</a><a href="#results">配对验证</a><a href="#energy">能量定义</a><a href="#eos">原胞诊断</a><a href="#failures">失败与预算</a><a href="#sop">迁移SOP</a><a href="#concepts">概念串联</a><a href="#evidence">复核入口</a></nav>
<section id="answer"><h2>01 / 本轮推进了什么？没有证明什么？</h2><p>已修复批处理启动链，获得真实DFT单点，并对同一31原子近/远构型进行了基线和更高截断的完整配对。两套参考设置都给出“近邻更低能”的排序，与MLIP一致，但幅度存在约$gap meV差异。</p><div class="callout"><b>不能宣布“Ag–Au势已准确复现”。</b>截断检验通过只是一个局部门槛；k点与展宽只有近邻完成，远邻排队达到DEADLINE而未启动。原107原子目标仍无有效缺陷SCF对，也没有DFT弛豫、稀释极限或实验验证。</div><p>现有Cu证据重新核验：文件$cu_files/$cu_files、性质$cu_properties/5；严格数组仍为$cu_arrays/104，原virial失败未放宽阈值。旧Ag–Au文件/算术检查$binary_checks/$binary_checks，以及Cu工具离线契约$contract_checks/$contract_checks通过，均不是新的独立精度证据。</p></section>
<section id="framework"><h2>02 / 输入 → 模型 → 参考 → 材料问题</h2><div class="flow"><div><b>①材料问题</b>同一有限周期体系中，溶质靠近空位还是远离空位能量更低？</div><div><b>②MLIP候选</b>元素、坐标、晶胞 → 局部环境 → 原子能求和 → 能量与力 → 弛豫。</div><div><b>③DFT单点</b>保持这些几何不动，用明确的电子结构方法重新求电子自洽能量和力。</div><div><b>④分层判断</b>先验程序与单位，再验参数、配对、几何转移，最后才讨论材料外推。</div></div>$parameters<p>本轮的参考是新的QE方法，不是原文VASP标签器的逐字复制。公开模型卡与论文可核对，但权重哈希到具体PBE/PBE-D3 checkpoint、seed及原POTCAR的对应尚未闭合。模型外链权重的独立许可也仍待核。</p><figure><img src="figures/periodic_cells.png" alt="Ag基体31与107原子近远构型，红圈显示同一空位的周期副本"><figcaption>输入结构示意：灰点为Ag，橙点为Au溶质；红圈是同一个空位在周期边界的副本，不是八个空位。上排31原子、下排107原子是不同浓度和镜像相互作用问题；本轮DFT完整近远对只完成上排。</figcaption></figure></section>
<section id="results"><h2>03 / 为什么必须比较成对能差？</h2><div class="equation">ΔF = F_far − F_near</div><p>正值只表示在这一晶胞、组成、几何和方法下，近邻构型更低能。不同程序的绝对总能量零点不同，不能拿MLIP绝对能量直接减QE绝对能量；应比较各自方法内部定义相同的差值。</p>$refinement_table<p>基线为$dft meV，加密截断为$refined meV，改变$cutoff_change meV；与事先冻结的2meV局部变化门槛相比，这一项通过。<b>2meV不是“MLIP必须准确到2meV”的门槛，也不是统计置信区间。</b></p><figure><img src="figures/pair_validation.png" alt="两套完整近远差、缺失加密项，以及DFT残余力和对齐后力误差"><figcaption>实测数据；缺失配对不画零值。底部力指标只针对这两个构型，不能当整个模型的泛化误差。</figcaption></figure><p>MLIP结构上仍有最高约$maxforce eV/Å的DFT残余力，超过0.05eV/Å几何转移警示。它说明“在MLIP下已经放松”不等于“在DFT下已经放松”；但不能凭力值直接推算弛豫后的能量修正。</p></section>
<section id="energy"><h2>04 / 总能量、内能和D3不是同一列</h2><p>QE有展宽时打印的总量是F=E−TS，另打印内能E及数值展宽修正。这里的MV展宽不是离子温度计。固定几何下，QE7.3.1把依赖几何的D3色散能作为加和项加入总量；源码版本、哈希和行号已归档。</p><div class="two"><div class="callout good"><b>无需新算，能确认的：</b>直接D3近远贡献为$dispersion meV；去掉这一加和项后，对应差为$pbe_component meV。单独切换这一个显式项并不能消除约$gap meV的幅度差。</div><div class="callout"><b>仍不能确认的：</b>这不是重新运行PBE，不会改变结构，也不能识别MLIP权重的训练分支。数值收敛、几何、赝势和其他方法差异仍在。</div></div><figure><img src="figures/energy_definition_and_missing_pair.png" alt="已接受能量的代数分解和不能替代成对检验的近邻单边参数变化"><figcaption>右图是近邻自身总能量变化；远邻未知，误差抵消未知，不能把这些柱子当近远差的不确定度。</figcaption></figure></section>
<section id="eos"><h2>05 / 小原胞便宜，能帮忙诊断，但不能代替缺陷</h2><p>用Ag/Au各5个体积点观察局部能量曲线，并同时保留中央3点拟合。下表中a是换算的fcc常规晶格常数；B是局部二次曲率得到的体模量。所有点使用80/640Ry、16³网格、MV0.02Ry。</p>$eos_table<figure><img src="figures/endpoint_eos.png" alt="Ag和Au局部E-V采样与三点五点拟合"><figcaption>三点二次拟合的近零残差不是统计可靠性证明；换拟合窗口也不是测量置信区间。</figcaption></figure><h3>再问一层：能量曲线的斜率与应力是否自洽？</h3><p>同一体积处，压力可由能量的体积导数得到，也可直接从QE打印应力得到。为区分有限体积步长影响，本轮只使用已有5点数据，比较三点与五点中心差分；又把D3分量单独对照。下表单位全部为GPa，差值均为“差分压力−打印压力”。</p>$pressure_table<div class="callout"><b>有进展，但不能强行解释剩余误差。</b>五点差分减小了Ag/Au总压力差，仍分别约0.157/0.048GPa；D3分量差仅约−0.002GPa，不能解释剩余全部差异。基组、积分网格、展宽或步长等仍是待核因素，不应仅凭此表给出唯一归因。此分析新增SCF为0，也没有证明应力或EOS完全收敛。</div><p><a href="ag_stress_diagnostics.json">Ag压力见证</a> · <a href="au_stress_diagnostics.json">Au压力见证</a>：包含短数值片段、原始输出哈希及可重算关系；不公开完整集群日志。</p><figure><img src="figures/sensitivity_and_scale.png" alt="原胞参数敏感性以及31和107原子MLIP近远差对比"><figcaption>A–C为DFT原胞诊断，D仅为MLIP尺寸对照。不能把原胞每原子变化乘原子数当缺陷能差误差条。</figcaption></figure></section>
<section id="failures"><h2>06 / 所有尝试、失败和实际成本</h2>$run_table<div class="callout"><b>三个不同的“没成功”：</b>D04缺可选计时工具，QE尚未启动；D05大胞试点在1700秒外限停止，未完成SCF；D13在队列中达到最晚允许启动时刻，根本没运行。它们都不能被解释成“模型或构型物理上不成立”。</div><p>D02实际SCF已完成，旧解析器把verbose分项力混入总力后误拒绝；修复只重解析旧输出，没有重算。D13收集还遇到已退出任务不再被squeue按ID查询识别的问题，已改用“实时队列无目标 + sacct明确终态”双证据，不把查询错误当完成。</p><p>共$submissions/$submission_limit次提交；保守预留$reserved/$budget逻辑CPU小时；按AllocCPUS×Elapsed核算为$allocated逻辑CPU小时。no-SMT下8个MPI进程实际分配16个逻辑CPU，不能按8少算。排队未启动的实际分配运行时间为0，并不意味着失败可以从记录删除。</p><figure><img src="figures/resource_accounting.png" alt="每次提交保守预留核时与实际分配时间的对比"><figcaption>这是资源分配口径，不是有效CPU利用率；整批COMPLETED也不自动保证每个子任务科学有效。</figcaption></figure><p>全部本轮作业已进入终态。没有修改SmCo主线、取消其他作业、安装共享环境、调用付费API或提交额外计算。本轮报告与SOP在本地仓库，未自动commit/push。</p></section>
<section id="sop"><h2>07 / 可迁移的是判断流程，不是一组万能参数</h2><ol><li><b>把目标量写成公式。</b>固定符号、参考态、几何约束、组成和适用范围。</li><li><b>先确认模型与方法身份。</b>元素映射、权重/源码/赝势哈希、训练分支和独立许可分开记录。</li><li><b>用便宜测试排除错误层。</b>本地契约 → 计算节点小SCF → 目标规模初始化；初始化不能升级为标签。</li><li><b>先测一个构型的成本。</b>记录walltime、内存、进程数、最晚启动时间、提交次数和0次自动重试。</li><li><b>冻结配对，再做单因素加密。</b>必须两边齐全、同一能量定义；单边或原胞敏感性只能提供诊断。</li><li><b>区分数值与物理验证。</b>之后才处理独立弛豫、尺寸、方法偏差、温度、实验及模型适用域。</li><li><b>保留失败，最小修复。</b>先判断启动、调度、SCF、解析、配对或身份哪层有问题，再改变对应因素。</li><li><b>交付可重算的证据链。</b>原始输出私有归档，脱敏输入/标签/哈希/脚本公开；报告中的结论可以追到输入与回执。</li></ol><p><a href="../../docs/mlip-reference-sop.md">阅读完整SOP</a> · <a href="../../docs/templates/mlip_reference_task.md">复制新材料任务模板</a> · <a href="decision_log.md">查看本轮证据—简明依据—动作记录</a></p><h3>下一轮最小动作，不立即扩材料</h3><p>优先只补D13缺的两个远邻SCF，使用原冻结输入、同一赝势/二进制。建议新预算：最多1次提交、8MPI进程/按16逻辑CPU预留、64GiB、1680秒walltime，两个调用外限900/700秒，自动重试0；保守预留7.467逻辑CPU小时。先核查队列窗口；任何一项未完成或未过门槛都继续保留失败，不自动加时。</p><p>配对结果出来后，再决定是继续参数加密，还是设计有界DFT弛豫。当前还不应进入迁移势垒、高温动力学或更复杂材料。以上是下一轮提案，<b>未提交，也不继承本轮已经用尽的预算</b>。</p></section>
<section id="concepts"><h2>08 / 给初学者的概念串联</h2><details open><summary>描述符、能量和力是什么关系？</summary><p>局部描述符是把一个原子附近“有哪些元素、相距多远、方向如何”的环境编码成神经网络可用的数值表示。模型用它预测原子能，再求和为体系能量。力是能量对坐标的负导数。能量、力一般是预测目标或输出，不是这里所说的局部结构描述符。中间张量缺失也要先区分可选导出口和必需输出，不能用零数组假装补好模型。</p></details><details><summary>为什么有了能量，还必须看力？</summary><p>能量告诉我们两个构型相对高低，力告诉我们当前结构朝哪边继续放松。两个方法可能给出相同排序，却对平衡坐标不同意。把MLIP最小点拿去做DFT单点时若仍有明显力，应标记几何转移风险；单个力值并不给出弛豫能量误差。</p></details><details><summary>SCF、单点、弛豫、MD为何不能互换？</summary><p>SCF是在固定原子位置下把电子问题自洽求解；单点输出这一几何的能量和力；弛豫需要反复更新原子坐标并多次求力；MD用力积分运动方程，涉及时间步、温控和采样。一个SCF成功只完成其中最小的一环。</p></details><details><summary>维里量、应力、原子维里量是什么？</summary><p>维里量是描述体系能量对应变响应、连接微观相互作用与宏观应力的张量量。不同程序的符号、体积归一化和动能项约定可能不同，应以接口定义为准；势模型输出通常不自动包含MD中的动能贡献。原子维里量是体系贡献的一种原子分解，其局部归属并非唯一可观测量；先验证求和、符号、单位，再讨论局部应力。本轮部分任务不请求应力，缺失项不填零。</p></details><details><summary>为什么小胞不是原大胞的廉价替身？</summary><p>周期边界使空位和溶质在空间重复。31原子来自32个理想位点，空位位点分数1/32；107原子来自108位点，分数1/108。相互作用、弛豫约束及周期镜像都变了。模型6Å截断也不意味着缺陷相隔超过6Å就无相互作用，因为共同邻居和整个晶格的弹性响应仍可耦合。</p></details><details><summary>模拟数据能弥补实验或公开数据不足吗？</summary><p>可以提出和筛选新构型、新条件下的假设，但模拟标签不是无误差真值。应把有限的高成本参考放在决定结论的构型、模型分歧或适用域边界；先证明“这个小问题在这些条件下可靠”，再扩大使用范围。研究价值来自问题选择、物理定义与可信检验，不只是数据是否公开。</p></details></section>
<section id="evidence"><h2>09 / 如何独立复核</h2><p><a href="session_findings.json">结构化结论与缺项</a> · <a href="input_manifest.json">$inputs份冻结输入索引</a> · <a href="completed_summary.json">完整任务状态</a> · <a href="scf_summary.csv">单点数值表</a> · <a href="offline_audit.json">离线审计回执</a> · <a href="source_audit.json">来源与身份缺口</a></p><pre>python -B -m unittest discover -s dft-reference -p "test_*.py" -q
python -B dft-reference/audit_session.py experiments/20261204_dft_sop
python -B dft-reference/session_findings.py experiments/20261204_dft_sop --output experiments/20261204_dft_sop/session_findings.json
python -B dft-reference/make_session_figures.py
python -B dft-reference/make_validation_figures.py
python -B dft-reference/build_session_report.py experiments/20261204_dft_sop</pre><p>这些命令不连接HPC、不读取权重、不新增DFT或势求值。逐原子力的原始顺序、几何和重排映射也提供了公开数值见证，可以离线重建；但哈希只能建立内容关联，不能单凭公开摘要独立认证私有原始日志真实发生过。</p><details><summary>已核对的一手来源及哈希</summary>$source_table</details><p>程序/数值检查通过，不会把未通过或缺失的科学验证变成通过。各图提供PNG与SVG，并附数据、脚本哈希；没有虚构误差条或把缺项填零。</p></section>
<section id="integrity"><h2>额外审计：证据一致，不等于物理正确</h2><p>私有原始归档共$archive_batches批、$archive_files个文件，合计$archive_bytes字节，重新按收集回执核验。另用独立提取逻辑检查$archive_scf个接受SCF的最终能量及总力，未导入生产QE解析器，与公开标签一致。这只证明本地归档与标签的内容及算术关系，不独立认证远程运行或物理精度。</p><p>02:32的干净路径副本含$snapshot_files个文件，9项检查均完成：单元测试、Cu/二元历史证据、DFT审计及图文重建。仍使用同机已安装Python包，不是容器/新机器复现；该历史快照不覆盖随后新增的模型身份探查与最终文档。<a href="integrity_summary.json">白名单回执摘要</a>保留时间、哈希与边界，不发布私有完整日志。</p><p>对原始Ag–Au模型只读查看$model_nodes个节点及Const字符串，检出<code>Ag Au</code>元素映射和<code>ener</code>模型类型；没有解决论文checkpoint、训练seed、PBE/PBE-D3分支或独立许可。并未执行模型，也不把“未检出特定命名”当作所有元数据必然缺失。首次schema下载发生TLS EOF，保留失败后通过已有GitHub连接补读固定版本schema，未关闭TLS校验。<a href="model_identity_audit.json">模型身份审计</a>列明范围与来源。</p><div class="callout">可迁移的流程：先冻结问题与输入，再测成本、成对计算、检查目标差值的敏感性；每次只升级证据实际支持的结论。排队期限、运行walltime和归档余量必须分别预算。</div></section>
<footer>本页是可观察证据、简明判断依据、预算与停止条件的整理，不是内部推理逐字稿。新计算需新预算；磁性、带电、表面、长程和多相材料必须重新设计方法，不能直接套用Ag/Au参数。</footer>
</main></body></html>''')
    report = template.substitute(updated=updated, scf=counts["accepted_scf"], primitive=counts["accepted_scf"]-counts["accepted_defect_scf"], defect=counts["accepted_defect_scf"], geometries=findings["distinct_accepted_defect_geometries"],
        archive_batches=archive["archive_batches"], archive_files=archive["archive_files"], archive_bytes=archive["archive_bytes"], archive_scf=archive["accepted_scf_checked"], snapshot_files=snapshot["file_count"], model_nodes=model_identity["nodes"],
        dft=f'{primary["reference_delta_mev"]:.3f}', mlip=f'{primary["mlip_delta_mev"]:.3f}', gap=f'{primary["reference_minus_mlip_mev"]:.3f}',
        cu_files=prior["cu"]["checksummed_files"], cu_properties=prior["cu"]["property_checks_passed"], cu_arrays=prior["cu"]["strict_arrays_passed"], binary_checks=prior["binary"]["passed"], contract_checks=prior["cu_contract"]["passed"],
        parameters=parameters, refinement_table=table(["检验", "近邻", "远邻", "成对差的变化", "结论"], refinement_rows),
        refined=f'{refined["reference_delta_ev"]*1000:.3f}', cutoff_change=f'{cutoff["observed_change_mev"]:+.6f}', maxforce=f'{primary["maximum_reference_force_ev_per_angstrom"]:.6f}',
        dispersion=f'{components["d3"]:.3f}', pbe_component=f'{components["pbe_component_f"]:.3f}', eos_table=table(["元素", "5点a / Å", "3点a / Å", "5点局部B / GPa", "斜率−应力压力 / GPa"], eos_rows),
        pressure_table=table(["元素", "打印总压力", "三点差分总压力", "五点差分总压力", "五点总差", "五点D3差"], pressure_rows),
        run_table=table(["阶段", "调度终态", "walltime / s", "分配运行时长", "子任务结果"], run_rows), submissions=resources["submissions"], submission_limit=resources["submission_limit"],
        reserved=f'{resources["reserved_logical_cpu_hours"]:.3f}', budget=resources["reservation_limit_cpu_hours"], allocated=f'{resources["allocated_elapsed_logical_cpu_hours"]:.3f}', inputs=findings["inputs"],
        source_table=table(["来源", "获取状态", "SHA-256", "一手URL"], source_rows))
    markdown = f'''# 2026-12-04：独立DFT参考与可迁移SOP

## Material Passport
- 类型：有界计算结果与复现核查；北京时间；报告生成{updated}。
- 输入：既有Cu/AgAu证据及冻结Ag/Au结构；不改SmCo主线。
- 本轮方法：QE7.3.1、PSlibrary PAW、PBE-D3(0)两体；标量相对论、无SOC；固定MLIP坐标。
- 证据范围：真实单点、局部数值敏感性和软件契约；不是完整论文/DP-GEN/实验复现。

## 先看结果
- 接受{counts["accepted_scf"]}个SCF（{counts["accepted_scf"]-counts["accepted_defect_scf"]}原胞 + {counts["accepted_defect_scf"]}缺陷单点）；缺陷只有{findings["distinct_accepted_defect_geometries"]}个独立几何，不能把重复加密算成6个独立结构。
- 定义Δ=far−near：31原子Ag基体MLIP为{primary["mlip_delta_mev"]:.6f}meV；DFT基线为{primary["reference_delta_mev"]:.6f}meV，80/640Ry加密为{refined["reference_delta_ev"]*1000:.6f}meV。
- 截断成对变化{cutoff["observed_change_mev"]:+.6f}meV，通过冻结2meV局部门槛；这不是误差条，也不是MLIP精度阈值。
- k4和展宽0.01的近邻完成；远邻D13为DEADLINE、未启动。成对敏感性未知，不填零、不重投。
- 固定几何直接D3差为{components["d3"]:.6f}meV；去除此加和项的差为{components["pbe_component_f"]:.6f}meV。这是代数分解、不是新的PBE计算或checkpoint识别。
- 最大DFT残余力{primary["maximum_reference_force_ev_per_angstrom"]:.6f}eV/Å，提示几何转移尚未完成；原107原子缺陷DFT标签仍缺失。
- 已有5点E(V)的差分压力与打印应力比较：Ag/Au总差仍约0.157/0.048GPa，D3分量差约−0.002GPa；只排查了部分因素，不锁定原因，不声称EOS完全收敛。见`ag_stress_diagnostics.json`和`au_stress_diagnostics.json`，新增SCF为0。

## 失败与资源
- D02旧解析器误拒绝verbose总力，离线修复重解析；不重算。
- D04缺可选外部计时器导致启动前失败；D05原107原子SCF在1700秒外限停止；D13排队期限终止。
- {resources["submissions"]}/{resources["submission_limit"]}次提交；保守预留{resources["reserved_logical_cpu_hours"]:.6f}/{resources["reservation_limit_cpu_hours"]}逻辑CPU小时；AllocCPUS×Elapsed为{resources["allocated_elapsed_logical_cpu_hours"]:.6f}逻辑CPU小时；0自动重试。全部本轮作业终态。
- no-SMT下8MPI进程实配16逻辑CPU；排队时间不计分配运行时长；CPU时间不等于有效利用率。

## 旧证据重新核验
- Cu文件{prior["cu"]["checksummed_files"]}份、性质5/5；严格数组103/104，virial失败保留；本轮新增Cu求值0。
- 旧AgAu文件/算术{prior["binary"]["passed"]}/{prior["binary"]["total"]}；Cu离线工具契约68/68。这些不等于独立物理精度。

## 阅读与复核
- 原始私有归档{archive["archive_batches"]}批、{archive["archive_files"]}文件、{archive["archive_bytes"]}字节独立复核；{archive["accepted_scf_checked"]}个SCF由另一提取逻辑核对能量和总力。只支持本地内容与算术一致，不是物理精度证明。
- 历史干净路径快照{snapshot["file_count"]}文件完成9项检查，仍用同机Python包；不覆盖之后的身份探查/最终文档，不称新机器复现。见[完整性摘要](integrity_summary.json)。
- [模型身份审计](model_identity_audit.json)只读检查{model_identity["nodes"]}节点，检出Ag Au/ener，仍未确认论文checkpoint、训练分支或独立许可。首次TLS EOF及替代读取恢复均保留；新增模型求值0。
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
'''
    return {"report.html": report, "README.md": markdown}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("experiment", type=pathlib.Path)
    arguments = parser.parse_args()
    root = arguments.experiment
    documents = render_documents(root)
    references = referenced_file_hashes(root, documents["report.html"])
    for name, text in documents.items():
        (root / name).write_text(text, encoding="utf-8")
    sources = sorted(path for path in root.glob("*.json") if path.name not in ("report_provenance.json", "final_receipt.json"))
    write_json(root / "report_provenance.json", {"script_sha256": digest(__file__), "source_sha256": {path.name: digest(path) for path in sources},
               "documents_sha256": {name: digest(root / name) for name in documents}, "referenced_files_sha256": references, "offline_only": True})
    print(root / "report.html")


if __name__ == "__main__":
    main()
