import argparse
import base64
import sys
import csv
import json
import pathlib

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'executed'))
from materials_core import mic


ROOT = pathlib.Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description='Regenerate figures from archived Cu data without model inference')
parser.add_argument('--output', type=pathlib.Path, required=True)
args = parser.parse_args()
DESTINATION = args.output
DESTINATION.mkdir(parents=True, exist_ok=False)
ARCHIVE = ROOT.parent / 'data'


def load(run):
    return json.loads((ARCHIVE / run / 'output/result.json').read_text())


baseline = load('20261201_C03_materials_fix')
size = load('20261201_C04_size')
zero = load('20261201_C06_zero_pressure')
compatibility = load('20261201_C01_box_compat')
extended = load('20261201_C05_validation')
replay = json.loads((ARCHIVE / '20261201_C07_replay/output/workflow.json').read_text())
diagnostic = load('20261201_C08_replay_diagnostic')
array_verification = json.loads((ROOT / 'provenance/replay_array_verification.json').read_text())
if replay['status'] != 'WORKFLOW_PASS' or not all(entry['pass'] for entry in replay['replay_comparisons'].values()):
    raise RuntimeError('The report requires a successful complete replay')
if diagnostic['status'] != 'DIAGNOSTIC_PASS':
    raise RuntimeError('The report requires the saved-snapshot diagnostic')
equilibrium = baseline['equilibrium']
plt.rcParams.update({'font.sans-serif': ['Microsoft YaHei', 'DejaVu Sans'], 'axes.unicode_minus': False,
                     'font.size': 11, 'axes.spines.top': False, 'axes.spines.right': False,
                     'axes.titleweight': 'bold', 'figure.facecolor': '#f5f8fb', 'axes.facecolor': 'white',
                     'axes.labelcolor': '#243449', 'text.color': '#243449', 'xtick.color': '#526277',
                     'ytick.color': '#526277', 'savefig.facecolor': '#f5f8fb'})
TEAL, BLUE, ORANGE, GREY = '#008c95', '#4665ce', '#d78526', '#77899a'


def save_figure(figure, name):
    figure.savefig(DESTINATION / (name + '.png'), dpi=170, bbox_inches='tight')
    figure.savefig(DESTINATION / (name + '.svg'), bbox_inches='tight')
    plt.close(figure)


eos = np.genfromtxt(ARCHIVE / '20261201_C03_materials_fix/output/eos.csv', delimiter=',', names=True)
figure, axes = plt.subplots(2, 2, figsize=(15.5, 10.5))
figure.suptitle('Cu机器学习势：实际计算结果与验证', fontsize=23, y=.99)
figure.text(.5, .947, '单个公开DP-PBE模型 · CPU实算 · 0 K静态计算 · 不等同于重新训练DP-GEN', ha='center', fontsize=11, color=GREY)
axis = axes[0, 0]
axis.plot(eos['volume_a3_per_atom'], (eos['energy_ev_per_atom'] - equilibrium['energy_ev_per_atom']) * 1000,
          'o-', color=TEAL, linewidth=2, label='17个实际单点')
axis.scatter([equilibrium['volume_a3_per_atom']], [0], marker='*', s=170, color=ORANGE, zorder=5, label='直接极小化')
axis.axvline(12.004, color=BLUE, linestyle=':', alpha=.7, label='论文DP：12.004 Å³/atom')
axis.set(title='A  能量—体积曲线', xlabel='体积 / Å³/atom', ylabel='E − E(min) / meV/atom')
axis.text(.48, .78, 'a0 = %.6f Å\nV0 = %.6f Å³/atom' % (equilibrium['lattice_angstrom'], equilibrium['volume_a3_per_atom']), transform=axis.transAxes,
          bbox={'facecolor': '#eef8f8', 'edgecolor': 'none', 'pad': 9})
axis.legend(fontsize=9, loc='lower left', bbox_to_anchor=(0, .03))
axis.grid(alpha=.16)

axis = axes[0, 1]
fixed = [entry for entry in baseline['vacancies'] if not entry['primitive_cell']] + size['cases'][:2]
fixed.sort(key=lambda entry: entry['perfect_atoms'])
axis.plot([1 / entry['perfect_atoms'] for entry in fixed], [entry['formation_energy_ev'] for entry in fixed],
          'o-', color=TEAL, linewidth=2, label='固定晶胞：常规立方超胞')
zero_cubic = zero['cases'][1:]
axis.plot([1 / entry['perfect_atoms'] for entry in zero_cubic], [entry['formation_energy_ev'] for entry in zero_cubic],
          's--', color=BLUE, label='零压：常规立方超胞')
axis.scatter([1/27], [baseline['vacancies'][0]['formation_energy_ev']], marker='D', color=ORANGE, s=65, label='固定晶胞：27原子菱方超胞')
axis.scatter([1/27], [zero['cases'][0]['formation_energy_ev']], marker='D', color=BLUE, s=65, label='零压：27原子菱方超胞')
axis.axhline(.99, color=GREY, linestyle=':', label='论文DP：0.99 eV（27原子）')
axis.set(title='B  空位形成能：尺寸与边界条件', xlabel='1 / 完美超胞原子数 N', ylabel='形成能 / eV', ylim=(.985, 1.019))
axis.legend(fontsize=8, loc='upper left')
axis.grid(alpha=.16)

axis = axes[1, 0]
for label, history, color in [('扰动体相32原子', baseline['bulk_relaxation']['history'], TEAL),
                              ('固定晶胞空位107原子', baseline['vacancies'][2]['relaxation']['history'], ORANGE),
                              ('零压空位26原子', zero['cases'][0]['history'], BLUE)]:
    axis.semilogy(range(len(history)), [max(entry['fmax'], 1e-12) for entry in history], '.-', label=label, color=color)
axis.axhline(1e-4, color=GREY, linestyle=':', label='固定晶胞力阈值 1e-4')
axis.axhline(1e-5, color=GREY, linestyle='--', label='零压计算力阈值 1e-5')
axis.set(title='C  弛豫收敛（包含线搜索试探）', xlabel='目标函数求值序号', ylabel='最大原子力 / eV/Å')
axis.legend(fontsize=8.4, loc='upper right')
axis.grid(alpha=.16)

displacement_data = np.load(ARCHIVE / '20261201_C04_size/output/vacancy_n500_standard_displacements.npz')
axis = axes[1, 1]
axis.scatter(displacement_data['initial_distances'], displacement_data['radial_displacement'], s=20, alpha=.6, color=TEAL)
shell = displacement_data['first_shell']
axis.scatter(displacement_data['initial_distances'][shell], displacement_data['radial_displacement'][shell], s=42, color=ORANGE, label='12个最近邻')
axis.axhline(0, color=GREY, linewidth=.8)
axis.set(title='D  空位周围局部弛豫：499原子', xlabel='初始距空位距离 / Å', ylabel='径向位移 / Å（负值＝向内）')
axis.text(.40, .15, '最近邻平均向内 %.5f Å\n箭头图另附：位移仅作显示放大' % abs(size['cases'][1]['nearest_shell_mean_radial_displacement_angstrom']), transform=axis.transAxes,
          bbox={'facecolor': '#fff5e7', 'edgecolor': 'none', 'pad': 8})
axis.legend(fontsize=9)
axis.grid(alpha=.16)
figure.tight_layout(rect=(0, .035, 1, .93), h_pad=3, w_pad=3)
figure.text(.02, .012, '数据：C03/C04/C06真实输出；文献对照：Zhang et al., CPC 253 (2020) 107206, Table 2。不同晶胞条件不可混为同一结果。', fontsize=9, color=GREY)
save_figure(figure, 'cu_results_overview')

arrays = np.load(ARCHIVE / '20261201_C04_size/output/vacancy_n500_standard_arrays.npz')
positions = mic(arrays['initial'], arrays['cell'])
first_shell_positions = positions[shell]
displacement = displacement_data['displacement'][shell]
figure = plt.figure(figsize=(11, 8))
axis = figure.add_subplot(111, projection='3d')
axis.set_facecolor('#f5f8fb')
axis.scatter(*first_shell_positions.T, color=GREY, alpha=.4, s=120, label='最近邻初始位置')
axis.scatter(*(first_shell_positions + 20 * displacement).T, color=TEAL, s=100, label='弛豫位移×20（非实际终点）')
axis.quiver(*first_shell_positions.T, *(20 * displacement).T, color=TEAL, arrow_length_ratio=.25, linewidth=2)
axis.scatter([0], [0], [0], s=130, marker='x', linewidths=3, color=ORANGE, label='移除Cu原子的位置')
axis.set(xlabel='x / Å', ylabel='y / Å', zlabel='z / Å', title='空位的12个最近邻向内移动：真实计算位移')
axis.set_box_aspect([1, 1, 1])
axis.view_init(elev=21, azim=33)
axis.legend(loc='upper left', fontsize=9)
figure.text(.15, .035, '初始最近邻距离 %.5f Å；平均径向位移 %.5f Å；所有箭头放大20倍，仅便于看清。' %
             (equilibrium['lattice_angstrom']/np.sqrt(2), size['cases'][1]['nearest_shell_mean_radial_displacement_angstrom']), fontsize=10)
save_figure(figure, 'cu_vacancy_local_relaxation')

figure, axis = plt.subplots(figsize=(15, 8.5))
axis.set(xlim=(0, 15), ylim=(0, 8.5))
axis.axis('off')
axis.text(.4, 7.8, '这个势函数的输入、内部特征与输出', fontsize=25, weight='bold')
axis.text(.4, 7.25, '推理阶段没有训练标签输入；这里使用的是已经训练好的公开Cu模型', color=GREY)


def box(left, bottom, width, height, title, description, color):
    axis.add_patch(FancyBboxPatch((left, bottom), width, height, boxstyle='round,pad=0.15', linewidth=1.5, edgecolor=color, facecolor='white'))
    axis.text(left+.15, bottom+height-.42, title, color=color, fontsize=15, weight='bold')
    axis.text(left+.15, bottom+height-.85, description, fontsize=11.5, va='top', linespacing=1.7)


def arrow(start, end):
    axis.add_patch(FancyArrowPatch(start, end, arrowstyle='-|>', mutation_scale=18, linewidth=1.6, color=GREY))


box(.4, 4.35, 3, 2.25, '① 原子结构输入', '坐标 R：N×3（Å）\n类型：N个Cu类型索引\n晶胞：3×3（Å）+ 周期边界', TEAL)
box(4, 4.35, 3.2, 2.25, '② 局部环境与描述符', '截断半径8 Å，含周期镜像\n嵌入网络：25 → 50 → 100\n局部特征 D_i：几何环境编码', BLUE)
box(7.8, 4.35, 2.7, 2.25, '③ 原子能量', '拟合网络：240×3层\n每个环境 → E_i\n总能量 E = Σ E_i', BLUE)
box(11.1, 4.35, 3.25, 2.25, '④ 能量及其导数', '总能量：eV\n原子力 F = −∂E/∂R\n维里张量 W：eV', TEAL)
for left, right in ((3.4, 4), (7.2, 7.8), (10.5, 11.1)):
    arrow((left, 5.45), (right, 5.45))
box(.4, 1.5, 6.8, 1.9, '描述符不是总能量或受力', 'D_i编码局部几何环境；能量E和力F是预测输出。\n缺失 o_descriptor 导出口 ≠ 能量计算内部没有描述符。', ORANGE)
box(7.8, 1.5, 6.55, 1.9, '维里 ≠ 应力，也不是单一数值', 'W有9个分量；本流程静态应力约定 σ = −W/V。\n原子维里之和＝总维里；原子级分配不是唯一可观测量。', ORANGE)
arrow((12.6, 4.35), (12.6, 3.55))
axis.text(.4, .65, '验证链：有限差分 → 对称性/批量/网格 → E–V → 弛豫 → 空位 → 尺寸/条件敏感性 → 完整重跑', fontsize=13, color=TEAL, weight='bold')
axis.text(.4, .15, '架构来自官方Cu模型卡；尺寸与输出约定由本轮推理实测核对。该示意图不是新的模型训练结果。', fontsize=9, color=GREY)
save_figure(figure, 'cu_model_workflow')

comparisons = [
    {'property': 'V0 / A^3 per atom', 'this_work': equilibrium['volume_a3_per_atom'], 'paper_DP': 12.004, 'paper_DFT': 12.00, 'condition': '0 K perfect FCC'},
    {'property': 'E_bulk - E_isolated / eV per atom', 'this_work': size['cohesive_energy_bulk_minus_isolated_ev'], 'paper_DP': -3.7098, 'paper_DFT': -3.712, 'condition': 'single atom in 19 A box'},
    {'property': 'vacancy formation / eV', 'this_work': zero['cases'][0]['formation_energy_ev'], 'paper_DP': .99, 'paper_DFT': 1.020, 'condition': '27-atom primitive supercell before removal; zero pressure'}]
for entry in comparisons:
    entry['difference_vs_paper_DP'] = entry['this_work'] - entry['paper_DP']
with (DESTINATION / 'paper_comparison.csv').open('w', newline='', encoding='utf-8-sig') as handle:
    writer = csv.DictWriter(handle, fieldnames=list(comparisons[0]))
    writer.writeheader()
    writer.writerows(comparisons)
summary = {'equilibrium': equilibrium, 'paper_comparison': comparisons,
           'full_replay_status': replay['status'], 'full_replay_seconds': replay['elapsed_seconds'],
           'full_replay_comparisons': replay['replay_comparisons'],
           'strict_array_comparison_pass': array_verification['pass'],
           'strict_array_total': len(array_verification['arrays']),
           'strict_array_failed': [item for item in array_verification['arrays'] if not item['pass']],
           'snapshot_diagnostic_status': diagnostic['status'],
           'snapshot_diagnostic_checks': len(diagnostic['checks']),
           'fixed_cell_vacancy_500_ev': size['cases'][1]['formation_energy_ev'],
           'size_256_to_500_difference_ev': size['size_256_to_500_difference_ev'],
           'force_tightening_difference_ev': size['force_tightening_difference_ev'],
           'perturbed_start_difference_ev': size['perturbed_start_difference_ev'],
           'initial_checks': len(compatibility['checks']), 'extended_checks': len(extended['checks']),
           'zero_pressure_cases': [{key: entry[key] for key in ('perfect_atoms', 'formation_energy_ev', 'relaxation_volume_a3', 'fmax_ev_per_angstrom', 'max_absolute_stress_gpa')} for entry in zero['cases']]}
(DESTINATION / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')


def image(name):
    encoded = base64.b64encode((DESTINATION / (name + '.png')).read_bytes()).decode()
    return '<img alt="' + name + '" src="data:image/png;base64,' + encoded + '">'


table_rows = ''.join('<tr><td>%s</td><td>%.8f</td><td>%.6f</td><td>%+.8f</td></tr>' %
                      (entry['property'], entry['this_work'], entry['paper_DP'], entry['difference_vs_paper_DP']) for entry in comparisons)
html = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cu机器学习势复现学习报告</title><style>
body{font-family:"Microsoft YaHei",sans-serif;background:#edf3f8;color:#243449;margin:0;line-height:1.8}main{max-width:1150px;margin:auto;padding:40px 24px}h1{font-size:34px}h2{border-left:5px solid #008c95;padding-left:14px;margin-top:45px}img{width:100%;height:auto;border-radius:14px;margin:12px 0}table{width:100%;border-collapse:collapse;background:white}th,td{padding:12px;border-bottom:1px solid #dbe4eb;text-align:left}code{background:#e1eaf2;padding:2px 5px}.note{background:#fff4df;padding:20px;border-radius:12px}.good{background:#e2f3ef;padding:20px;border-radius:12px}a{color:#4665ce}footer{color:#667788;margin-top:40px}@media(max-width:700px){main{padding:20px 12px}h1{font-size:27px}table{font-size:12px}th,td{padding:6px}}
</style><main><p>AI4Materials独立学习副线 · 2026-12-02 · 所有科学结果来自保存的CPU计算输出；本页为公开版</p>
<h1>从接口失败，到可检查的Cu体相与空位计算</h1>
<div class="good"><b>已跑通：</b>预训练势推理、能量/力/维里自检、FCC能量—体积曲线、扰动体相弛豫、单空位局部弛豫、尺寸收敛和零压条件对照。论文三个选定指标在显示精度附近吻合。</div>
<div class="note"><b>范围：</b>这是公开预训练模型的推理与选定材料性质复现，不是重新完成DP-GEN主动学习/DFT标注/训练，也没有证明单个权重对应论文四模型中的哪一个。不要将这份报告视为SmCo验证或Agent科学发现。</div>
<h2>1. 输入、架构与输出</h2>''' + image('cu_model_workflow') + '''
<p>输入不是“晶格常数→空位能”的黑箱表格，而是每个原子的真实几何结构。能量来自局部环境；力是能量对坐标的负梯度。改变结构、施加应变或去掉一个原子后，模型重新计算能量与力。</p>
<h2>2. 这次实际算出了什么</h2>''' + image('cu_results_overview') + '''
<h2>3. 与论文比较：先对齐定义和边界条件</h2><table><tr><th>性质</th><th>本次</th><th>论文DP</th><th>差值</th></tr>''' + table_rows + '''</table>
<p>来源：Zhang et al., <i>Computer Physics Communications</i> 253 (2020) 107206，arXiv:1910.12690v1，Table 2。论文DP数值有四模型统计含义；这里只运行一个公开权重，没有重建其标准差。</p>
<div class="note"><b>两个容易误判的地方：</b><br>① 原始体相每原子能量约−3.72714 eV，必须减去孤立Cu原子约−0.01734 eV，才得到可比较的−3.70979 eV。<br>② 同一27原子超胞，固定晶胞空位能约1.01384 eV，零压变胞后约0.98974 eV。不是修改模型“对答案”，而是核对历史官方脚本后补齐了不同的弛豫条件。两个结果都保留。</div>
<h2>4. 空位周围的原子做了什么</h2>''' + image('cu_vacancy_local_relaxation') + '''
<p>去掉一个Cu原子后，最近邻原子向空位靠近。在500原子完美超胞对应的499原子缺陷结构里，最近邻平均向内约0.02622 Å。形成能不是迁移势垒，也不能单凭它宣称扩散或高温动力学验证成功。</p>
<h2>5. 修复与验证链</h2><ul>
<li>只跳过缺失的可选描述符导出；其他必需张量缺失仍报错，没有制造描述符。</li>
<li>只把旧图要求的晶胞输入恢复为“帧数×9”；原始模型和转换模型均不改。</li>
<li>初始23项检查、扩展42项检查通过；包括全部9个维里分量、一般旋转、平移、批量以及不同邻居网格。</li>
<li>邻居表边界警告保留在日志中；本轮不变性和导数检验未发现其改变结果，但不作全构型可靠性保证。</li>
<li>256→500原子固定晶胞形成能差约0.865 meV；额外检查更严格力阈值及不同初始扰动。该相邻尺寸差不等于无限大超胞误差的严格上界。</li>
<li>一个材料作业因NumPy布尔值JSON写盘失败；已修复并单独保留失败目录，没有删除失败证据。</li>
<li>整套五阶段在新进程完整重放成功：C07重放，调度计时208秒；5个参考指标全部通过，最大绝对差约8.53e-14（各自单位）。这是同环境可重复性，不是独立DFT验证。</li>
</ul>
<div class="note"><b>不能隐藏的一项严格检查失败：</b>额外逐数组核查为103/104通过。500原子参考超胞的零压维里差5.93e-6 eV，超过统一1e-6门槛。两次优化终态坐标本身差约1.10e-7 Å；C08将两份保存结构分别重新求值，同一结构的力与保存值差为0、维里差约1e-14 eV，且都满足原力/应力收敛标准。证据支持“略有不同的优化终点”，不是“同一输入算出了不同答案”。保留原失败，不把它改写为104/104或逐比特复现。</div>
<h2>6. 如何复跑与查看原始证据</h2><p>项目根目录的 <code>10_Cu势函数复现结果与问题闭环_20261202.md</code> 是总报告；<code>reproduction/README.md</code> 提供复跑说明。完整重跑终态及数值对比保存在 <code>data/20261201_C07_replay/output/workflow.json</code>。公开集含选定POSCAR、JSON、NPZ、CSV和源码；原始Slurm日志与模型权重仅留在私有归档。</p>
<p>来源链接：<a href="https://arxiv.org/html/1910.12690v1">论文全文</a> · <a href="https://github.com/deepmodeling/AIS-Square/tree/27b91fc56c9897c7867b0613b258b2e3bfa4cbd3/models/Cu-dpgen-model">官方模型卡</a> · <a href="https://github.com/deepmodeling/dpgen/blob/c4e112a8ca2385d1ed7bf544e31152f0cae6b83a/dpgen/auto_test/gen_03_vacancy.py">2019年官方空位生成器</a></p>
<footer>图表由render_results.py从实际归档结果生成；PNG/SVG可独立使用。HTML内嵌图片，不依赖外网或内联可视化服务。</footer></main></html>'''
(DESTINATION / 'Cu势函数复现_图文报告.html').write_text(html, encoding='utf-8')
print(json.dumps({'destination': str(DESTINATION), 'files': [path.name for path in DESTINATION.iterdir()]}, ensure_ascii=False, indent=2))
