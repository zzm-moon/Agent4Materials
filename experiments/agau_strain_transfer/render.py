"""Render a self-contained Chinese explanation from verified calculation data."""
import argparse
import html
import json
import math
from pathlib import Path


NAMES = {
    "Ag_far_baseline": "远位 Au：未变形基准",
    "Ag_near_baseline": "近位 Au：未变形基准",
    "Ag_far_compress": "远位 Au：长度压缩 1%",
    "Ag_far_expand": "远位 Au：长度拉伸 1%",
    "Ag_near_compress": "近位 Au：长度压缩 1%",
    "Ag_near_expand": "近位 Au：长度拉伸 1%",
    "Ag_far_au_shift": "远位 Au：沿 x 移动 0.03 Å",
    "Ag_near_au_shift": "近位 Au：沿 x 移动 0.03 Å",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def escape(value):
    return html.escape(str(value), quote=True)


def number(value, digits=3):
    return f"{value:.{digits}f}"


def structure_chart(frame):
    length = frame["cell_angstrom"][0][0]
    parts = ['<svg role="img" aria-label="实际远位基准结构按四个名义 z 层绘制" viewBox="0 0 1000 300">']
    for layer in range(4):
        left = 25 + layer * 245
        parts.append(f'<rect x="{left}" y="45" width="205" height="205" fill="#f8fafc" stroke="#94a3b8"/>')
        parts.append(f'<text x="{left}" y="25" font-size="16">名义 z/L = {layer/4:g}</text>')
        for atom, (position, species) in enumerate(zip(frame["positions_angstrom"], frame["labels"]), 1):
            if round(position[2] / length * 4) % 4 != layer:
                continue
            horizontal = left + 17 + position[0] / length * 183
            vertical = 232 - position[1] / length * 183
            color = "#c96a12" if species == "Au" else "#7e99b5"
            title = f"{species} #{atom}: ({position[0]:.6f}, {position[1]:.6f}, {position[2]:.6f}) Å"
            parts.append(f'<circle cx="{horizontal:.3f}" cy="{vertical:.3f}" r="11" fill="{color}"><title>{escape(title)}</title></circle>')
            parts.append(f'<text x="{horizontal:.3f}" y="{vertical+4:.3f}" text-anchor="middle" fill="white" font-size="11">{atom}</text>')
    parts.append('<text x="25" y="284" font-size="15">灰蓝：Ag；橙：Au。数字对应输入原子编号；每层为实际 x/y 投影，z 按最近名义层归组。</text></svg>')
    return "".join(parts)


def energy_chart(comparisons):
    if not comparisons:
        return "<p>没有通过检查的新增 DFT 标签，不能绘制预测与参考的对照图。</p>"
    bars = []
    for name, row in comparisons.items():
        bars.extend([(name, "MLIP", row["mlip_shift_meV_cell"], "#165dce"),
                     (name, "DFT ΔF", row["F_ev"]["dft_shift_meV_cell"], "#11876b"),
                     (name, "DFT ΔE", row["internal_E_ev"]["dft_shift_meV_cell"], "#c96a12")])
    low = min(0., min(bar[2] for bar in bars))
    high = max(0., max(bar[2] for bar in bars))
    span = max(high - low, 1.)
    low -= span * .1
    high += span * .18
    scale = 470 / (high - low)
    zero = 250 - low * scale
    height = len(bars) * 48 + 65
    parts = [f'<svg role="img" aria-label="变形引起的能量变化对比" viewBox="0 0 850 {height}">',
             f'<line x1="{zero}" x2="{zero}" y1="10" y2="{height-45}" stroke="#555"/>']
    for index, (name, method, value, color) in enumerate(bars):
        top = 15 + index * 48
        end = 250 + (value - low) * scale
        label = NAMES[name] + " / " + method
        parts.append(f'<text x="5" y="{top+20}" font-size="14">{escape(label)}</text>')
        parts.append(f'<rect x="{min(zero,end):.3f}" y="{top}" width="{max(abs(end-zero),.7):.3f}" height="29" fill="{color}"><title>{escape(label)}: {value:.6f} meV/晶胞</title></rect>')
        parts.append(f'<text x="{max(zero,end)+8:.3f}" y="{top+20}" font-size="14">{value:.3f}</text>')
    parts.append(f'<text x="250" y="{height-10}" font-size="14">单位：meV / 整个 31 原子晶胞；同一方法内减去未变形基准</text></svg>')
    return "".join(parts)


def force_chart(labels, predictions):
    if not labels:
        return "<p>暂无新增参考力，不能将模型自己输出的力当成精度证据。</p>"
    points = [(name, atom + 1, axis, truth, predictions[name]["forces_ev_A"][atom][axis])
              for name, label in labels.items() for atom, vector in enumerate(label["forces_ev_A"])
              for axis, truth in enumerate(vector)]
    bound = max(.01, max(max(abs(point[3]), abs(point[4])) for point in points)) * 1.12
    center, radius = 250., 185.
    parts = ['<svg role="img" aria-label="模型力与 DFT 参考力逐分量对比" viewBox="0 0 610 510">',
             '<line x1="65" y1="435" x2="435" y2="65" stroke="#888" stroke-dasharray="5 4"/>',
             '<line x1="65" y1="250" x2="435" y2="250" stroke="#bbb"/>',
             '<line x1="250" y1="65" x2="250" y2="435" stroke="#bbb"/>']
    for tick in (-1., -.5, 0., .5, 1.):
        horizontal, vertical = center + tick * radius, center - tick * radius
        parts.append(f'<text x="{horizontal}" y="458" text-anchor="middle" font-size="13">{tick*bound:.2f}</text>')
        parts.append(f'<text x="53" y="{vertical+4}" text-anchor="end" font-size="13">{tick*bound:.2f}</text>')
    for name, atom, axis, truth, prediction in points:
        color = "#165dce" if "compress" in name else "#c96a12"
        title = f"{NAMES[name]}，原子 {atom}，{'xyz'[axis]} 分量：DFT={truth:.6f}，MLIP={prediction:.6f} eV/Å"
        parts.append(f'<circle cx="{center+truth/bound*radius:.3f}" cy="{center-prediction/bound*radius:.3f}" r="3.5" fill="{color}" opacity=".65"><title>{escape(title)}</title></circle>')
    parts.extend(['<text x="250" y="495" text-anchor="middle">横轴：DFT 力分量（eV/Å）</text>',
                  '<text transform="translate(17 250) rotate(-90)" text-anchor="middle">纵轴：MLIP 力分量（eV/Å）</text>',
                  '<text x="450" y="110" fill="#165dce">蓝：压缩</text>',
                  '<text x="450" y="140" fill="#c96a12">橙：拉伸</text>',
                  '<text x="450" y="180">虚线：完全吻合</text></svg>'])
    return "".join(parts)


def render(folder):
    result = read_json(folder / "comparison.json")
    labels = read_json(folder / "verified_labels.json")
    predictions = read_json(folder / "verified_predictions.json")
    receipt = read_json(folder / "execution_receipt.json")
    edge = read_json(folder / "reference_k8_extension.json")
    frames = read_json(folder.parent / "frozen_geometries.json")
    parent = next(frame for frame in frames if frame["name"] == "Ag_far_baseline")
    comparisons = result["comparisons"]
    rows, force_rows = [], []
    for name, row in comparisons.items():
        rows.append('<tr>' + ''.join(f'<td>{escape(value)}</td>' for value in (
            NAMES[name], number(row["mlip_shift_meV_cell"]), number(row["F_ev"]["dft_shift_meV_cell"]),
            number(row["F_ev"]["mlip_minus_dft_meV_cell"]), number(row["internal_E_ev"]["dft_shift_meV_cell"]),
            number(row["internal_E_ev"]["mlip_minus_dft_meV_cell"]))) + '</tr>')
        error = row["force_errors"]
        force_rows.append('<tr>' + ''.join(f'<td>{escape(value)}</td>' for value in (
            NAMES[name], number(error["component_rmse_ev_A"], 5), number(row["force_change_errors"]["component_rmse_ev_A"], 5), number(error["reference_component_rms_ev_A"], 5),
            number(error["max_vector_error_ev_A"], 5), error["max_error_atom_1based"], number(error["au_vector_error_ev_A"], 5))) + '</tr>')
    candidates = []
    baseline_rows = []
    for kind, error in result["baseline_force_errors"].items():
        baseline_rows.append('<tr>' + ''.join(f'<td>{escape(value)}</td>' for value in (
            NAMES["Ag_" + kind + "_baseline"], number(error["component_rmse_ev_A"], 5),
            number(error["reference_component_rms_ev_A"], 5), number(error["max_vector_error_ev_A"], 5))) + '</tr>')
    for kind, records in result["mlip_response_meV_cell"].items():
        for name, shift in records.items():
            state = "有新增 DFT 对照" if name in labels else "只有预测，尚无新增 DFT 对照"
            candidates.append(f'<tr><td>{escape(NAMES[name])}</td><td>{shift:.3f}</td><td>{state}</td></tr>')
    quantitative = "本轮未获得可接受的新 DFT 标签，保留失败与未完成状态。"
    if comparisons:
        quantitative = "；".join(f'{NAMES[name]}：模型相对 DFT ΔF 的偏差为 {row["F_ev"]["mlip_minus_dft_meV_cell"]:+.3f} meV/晶胞，力分量 RMSE 为 {row["force_errors"]["component_rmse_ev_A"]:.5f} eV/Å' for name, row in comparisons.items()) + "。"
    interpretation = "数据不完整，不对压缩与拉伸的联合趋势作判断。"
    if set(comparisons) == {"Ag_far_compress", "Ag_far_expand"}:
        compression = comparisons["Ag_far_compress"]
        expansion = comparisons["Ag_far_expand"]
        if all(row[key]["dft_shift_meV_cell"] > 0 for row in comparisons.values() for key in ("F_ev", "internal_E_ev")) and all(row["mlip_shift_meV_cell"] > 0 for row in comparisons.values()):
            interpretation = "两种方法都预测：这两个有限幅度的变形端点比未变形基准能量高。它们并非完全吻合："
            interpretation += f'压缩时模型相对 DFT ΔF 的偏差为 {compression["F_ev"]["mlip_minus_dft_meV_cell"]:+.3f} meV，拉伸时为 {expansion["F_ev"]["mlip_minus_dft_meV_cell"]:+.3f} meV。'
            interpretation += f'改看 DFT 内部能量 ΔE 后，偏差仍为 {compression["internal_E_ev"]["mlip_minus_dft_meV_cell"]:+.3f}/{expansion["internal_E_ev"]["mlip_minus_dft_meV_cell"]:+.3f} meV；不能只靠切换能量列消除差异。'
            interpretation += "三个相关点不能证明基准处恰好是能量最低点，也不足以报告可靠体模量。"
    execution = escape(json.dumps(receipt, ensure_ascii=False, indent=2))
    output = f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>银金局部变形：预测与 DFT 的第一次新增结构对照</title>
<style>body{{font-family:Segoe UI,Microsoft YaHei,sans-serif;background:#f3f5f8;color:#172838;margin:0;line-height:1.8}}main{{max-width:1100px;margin:auto;padding:30px 24px}}section{{background:white;border-radius:14px;padding:25px;margin:20px 0}}h1,h2,h3{{line-height:1.4}}h1{{font-size:32px}}.lead{{font-size:19px}}.note{{border-left:5px solid #c96a12;background:#fff4df;padding:15px}}.good{{border-left:5px solid #11876b;background:#eaf7f2;padding:15px}}table{{width:100%;border-collapse:collapse;font-size:14px}}th,td{{text-align:left;border-bottom:1px solid #dce3e8;padding:10px}}th{{background:#edf2f7}}.scroll{{overflow-x:auto}}svg{{display:block;width:100%;height:auto;font-family:Segoe UI,Microsoft YaHei,sans-serif}}.flow{{display:flex;gap:14px;flex-wrap:wrap}}.flow div{{flex:1;min-width:190px;padding:16px;background:#eef3fa;border-radius:9px}}code,pre{{font-family:Consolas,monospace}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}}a{{color:#165dce}}.small{{font-size:14px;color:#516170}}</style></head><body><main>
<p class="small">AI4Materials · 2026-12-28 · 新增局部变形试算，不是完整训练复现</p>
<h1>把银金晶胞压一压、拉一拉：<br>机器学习势跟得上吗？</h1>
<p class="lead">之前我们反复检查同一对结构的 DFT 参考是否稳定。这一轮向前走一步：真的改变原子结构，拿模型的预测去和新做的 DFT 计算对照。</p>
<section><h2>1. 这次到底完成了什么？</h2>
<p>构建 <strong>6 个新候选结构</strong>，连同 2 个旧基准一起做了 <strong>8 次预训练势推断</strong>。从中预先选定压缩和拉伸两项做 DFT；最终有 <strong>{result['new_dft_labels']} / 2 个新增 DFT 标签</strong>通过原始输出复核。</p>
<p class="good">{quantitative}</p>
<p><strong>用人话说：</strong>{interpretation}</p>
<p class="note">这里的“完成”是小规模计算与对照完成，不等于模型准确性认证。模型没有重新训练；这些是已有结构的相关扰动，不是独立测试集；参考的全面收敛尚未完成。</p></section>
<section><h2>2. 输入是什么？为什么先这样做？</h2>
<p>输入是一个有周期性边界的 <strong>31 原子 Ag₃₀Au₁ 晶胞</strong>：相对于对应的 32 位点母体，移去一个原子产生空位，再用一个 Au 替换 Ag。近位/远位表示 Au 与空位的相对位置，不是两种成分。</p>
<p>本轮 DFT 固定远位构型，把三条晶胞边和全部原子坐标同时乘以 0.99 或 1.01。原子种类、编号、相对分数坐标不变。这让我们先问一个简单的问题：“局部压缩/拉伸时，模型能否给出和参考一致的能量及受力变化？”</p>
{structure_chart(parent)}
<p class="small">这是冻结坐标直接画出的远位基准，不是示意生成的晶体。原子已偏离理想晶格，所以按最近名义层分组；鼠标停留可读实际三维坐标。近位基准另有自己的坐标，本图不代表它。</p>
<p><strong>长度 ±1% 不等于体积 ±1%</strong>：体积实际变化为 −2.9701% / +3.0301%。本轮不做结构弛豫，因此比较的是同一指定结构上的单点值，避免两个方法各自放松到不同结构后失去可比性。</p>
<div class="flow"><div><strong>① 冻结几何</strong><br>坐标、晶胞、Ag/Au 顺序、扰动幅度</div><div><strong>② 两条计算路线</strong><br>旧 MLIP：快速推断<br>QE / DFT：求电子自洽参考</div><div><strong>③ 同结构比较</strong><br>能量变化、93 个力分量<br>保留失败与无标签结构</div></div>
<p class="small">先选远位两端是因为对称扰动容易解释，且旧参考中远位计算比近位更快；不是看完结果后挑容易通过的结构。Au 平移和近位变形只做了预测，不能借用远位 DFT 宣称已验证。</p></section>
<section><h2>3. 用什么算法和计算设置？</h2>
<p><strong>MLIP</strong> 使用已存在的 Ag–Au Deep Potential 模型。它从原子邻域生成描述符，经神经网络求原子能，再求和得到总能；原子力来自能量对坐标的负梯度。本轮服务器使用 DeepMD 2.1.0 CPU 推断，不改权重、不训练。</p>
<p><strong>DFT</strong> 使用 Quantum ESPRESSO 7.3.1，PBE + D3 零阻尼两体项、标量相对论 PAW 赝势、60/480 Ry 截断、8×8×8 k 点、0.01 Ry 展宽、197 条能带、非磁性、16 MPI 进程；电子自洽阈值为 10⁻¹⁰ Ry。它是本项目的参考路线，不是已证明与原模型训练所用 VASP 标签完全一致的路线。</p>
<p>这轮新增结构的算法脚本与冻结清单：<a href="../protocol.py">几何与指标代码</a> · <a href="../mlip_probe.py">模型推断代码</a> · <a href="../compare.py">原始结果核对代码</a> · <a href="../frozen_protocol.json">预先冻结的方案</a> · <a href="../frozen_geometries.json">全部坐标</a>。</p></section>
<section><h2>4. 能量结果：先减自己的基准，再比较变化</h2>
<p>模型的绝对能量与 QE 的绝对能量零点不同，不能直接相减。这里对每种方法单独计算：<code>Δ能量 = 变形结构能量 − 未变形远位结构能量</code>，然后比较这些变化。</p>
{energy_chart(comparisons)}
<div class="scroll"><table><thead><tr><th>结构</th><th>MLIP Δ能量</th><th>DFT ΔF</th><th>MLIP − ΔF</th><th>DFT ΔE</th><th>MLIP − ΔE</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p class="small">表中全部单位为 meV/31 原子晶胞；除以 31 才是 meV/atom。正值表示比未变形基准能量高。</p>
<p>QE 有限展宽输出的总能采用 <code>F = E − TS</code> 口径；E 是其输出的内部能量。这里并列报告 ΔF 和 ΔE，<strong>不能事后选更接近模型的一列当“真值”</strong>。展宽不是已完成真实温度热力学计算的证据。原模型训练标签口径仍需追溯。</p></section>
<section><h2>5. 原子力：模型是否也知道“往哪里动”？</h2>
<p>每个原子有 x/y/z 三个力分量，31 个原子共 93 个。图中一个点就是一个分量；越靠近虚线越吻合。鼠标停在点上可查看具体原子和数值。大量零分量会重叠，所以还必须看误差表，不能只凭散点“看着不错”。</p>
{force_chart(labels,predictions)}
<div class="scroll"><table><thead><tr><th>结构</th><th>力分量 RMSE</th><th>力变化 RMSE</th><th>DFT 分量 RMS</th><th>最大原子向量误差</th><th>对应原子编号</th><th>Au 向量误差</th></tr></thead><tbody>{''.join(force_rows)}</tbody></table></div>
<p>单位均为 eV/Å。<strong>RMSE</strong> 是所有分量误差平方平均后开方；DFT RMS 给出参考力自身的大小，避免把看似小的误差脱离信号尺度解释。原子向量误差同时合并该原子的三个方向，Au 对应第 31 个原子。</p></section>
<section><h3>为什么还看“力变化”的误差？</h3><p>先在每种方法内部做 <code>δ力 = 变形后的力 − 自己未变形时的力</code>，再计算两种方法 δ力 的 RMSE。这可部分扣除基准结构上已有的系统偏差，帮助判断模型是否抓住变形引起的响应。<strong>响应误差小不代表绝对力准确</strong>，两列必须一起保留。远位 Au 受对称性影响可能接近零力，因此也不能只挑 Au 一个原子来证明效果。</p>
<p>未变形结构本身也已有差异。下面使用本轮模型推断与归档重读的 P29 参考，不能把这些基准项算成新增 DFT：</p>
<table><thead><tr><th>未变形基准</th><th>力分量 RMSE</th><th>DFT 分量 RMS</th><th>最大原子向量误差</th></tr></thead><tbody>{''.join(baseline_rows)}</tbody></table>
<p class="small">单位：eV/Å。若参考结构接近受力平衡，其参考力本来就小，误差/参考力的比值会变得很大。因此保留绝对值和参考尺度，不用百分比夸大或掩盖偏差。</p></section>
<section><h2>6. 哪些还只是预测？</h2><table><thead><tr><th>新增候选</th><th>MLIP Δ能量（meV/晶胞）</th><th>证据状态</th></tr></thead><tbody>{''.join(candidates)}</tbody></table>
<p>新预测可用于决定下一步算什么，但不能自动充当训练真值。尚无 DFT 的候选仍明确留空；不能让模型自己预测、自己验收。</p></section>
<section><h2>7. 过程中修了什么，仍然卡在哪里？</h2>
<ul><li>发现复制的 QE 环境脚本把路径写成了 <code>bin/bin/pw.x</code>。提交前检查拦截了它；核对真实程序及 SHA-256 后，仅修正本轮路径为 <code>bin/pw.x</code>。原失败日志保留，没有重跑计算。</li>
<li>P29 旧作业归档并重解析：k7→k8、展宽 0.01 Ry 时，近远位 ΔF 改变 {edge['pair_changes_meV']['F_ev']:+.5f} meV；近/远位最大力分量改变分别为 {edge['max_force_component_change_ev_A']['near']:.6f}/{edge['max_force_component_change_ev_A']['far']:.6f} eV/Å。该局部检查{'通过' if edge['local_pass'] else '未通过'}，但不能抹去旧矩阵的失败项，<strong>也不能将它当作新压缩/拉伸结构的收敛证明</strong>。</li>
<li>只有一个小晶胞、一种稀溶质成分、相关扰动；未检查更大晶胞、广泛构型和完整截断收敛。也未证明这些结构排除于原模型训练数据之外。官方数据卡的初始采样本来就包含晶胞与坐标扰动，因此不能仅凭“我们新生成了这些结构”就宣称分布外泛化。</li>
<li>本轮对照的是能量响应和力，不是空位–溶质四态结合能，不是扩散势垒，也不是相图。</li></ul>
<p class="note">以前的 2 meV / 0.005 eV/Å 指标检查的是“改 DFT 参数后参考变化有多大”，不是模型精度合格线。本轮没有为让模型过关临时设定精度阈值。</p></section>
<section><h2>8. 下一步如何用这个结果，而不是继续堆流水账？</h2>
<ol><li>先确认误差来自哪里：把模型训练标签的能量/赝势/泛函口径，与当前 QE 参考分开讨论；不能看到不一致就马上训练。</li>
<li>优先给冻结候选“远位 Au 沿 x 移动 0.03 Å”补一个 DFT 单点（需要下一轮预算）。晶胞不变、仅移动一个原子，检查原来因对称性接近零的 Au 力如何变化，并同时检查其余原子，而不是只挑 Au 的一个数。它能把局部邻域响应与体积变化的影响部分分开；现在它只有模型预测，不能报精度。</li>
<li>若相同参考下局部受力仍明显偏离，再制定小训练/验证集和一个与预训练模型可比的基线。先确定任务和验证集，再训练；不把本轮反复查看的结构包装成盲测。</li></ol>
<p>可迁移 SOP：<strong>定义物理问题 → 冻结几何与参考口径 → 预算内做新标签 → 同结构对照 → 分离数值误差与模型误差 → 决定是否补数据/训练</strong>。本轮真正新增的是几何变化下的参考数据与可审查对照，而不是新模型。</p></section>
<section><h2>9. 原始依据和执行记录</h2><p><a href="comparison.json">完整对照数值</a> · <a href="verified_labels.json">新增参考能量与力</a> · <a href="verified_predictions.json">模型逐结构输出</a> · <a href="verified_baseline.json">旧基准重解析</a> · <a href="reference_k8_extension.json">P29 局部敏感性</a> · <a href="execution_receipt.json">执行回执</a></p>
<p><a href="../reference_method_check.md">上游论文方法与当前参考的区别</a> · <a href="../README.md">实验方法、资源预算与重算命令</a></p>
<details><summary>展开作业、耗时、归档与失败记录</summary><pre>{execution}</pre></details>
<p class="small">HTML 自带样式和 SVG 图，无 CDN、无付费 API、无 JavaScript 依赖。脚本测试只证明数据处理规则，不能代替物理正确性。</p></section>
</main></body></html>'''
    if not math.isfinite(result["mlip_runtime_seconds"]):
        raise ValueError("Nonfinite runtime")
    destination = folder / "report.html"
    destination.write_text(output, encoding="utf-8")
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    print(render(parser.parse_args().folder))
