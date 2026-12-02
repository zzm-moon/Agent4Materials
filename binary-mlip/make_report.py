"""Build a standalone, offline HTML report from archived evidence and plots."""

import argparse
import base64
import html
import json
from pathlib import Path


def make_report(root):
    def read(relative):
        return json.loads((root / relative).read_text(encoding='utf-8'))

    def figure(stem, caption):
        image = base64.b64encode((root / 'figures' / (stem + '.png')).read_bytes()).decode('ascii')
        return '<figure><img alt="' + html.escape(caption, quote=True) + '" src="data:image/png;base64,' + image + '"><figcaption>' + html.escape(caption) + '</figcaption></figure>'

    runs = read('run_summary.json')
    robustness = read('robustness_comparison.json')
    sources = read('sources.json')
    training_run = next(row for row in runs if '_E04_' in row['name'])
    training = read('runs/' + training_run['name'] + '/output/result.json')
    evaluation_count = sum(row['evaluations'] for row in runs)
    binding_rows = []
    for run in runs:
        result = read('runs/' + run['name'] + '/output/result.json')
        if 'binding_definition' not in result or result['status'] != 'completed' or result['perturbation_angstrom']:
            continue
        for host in result['results']:
            nearest = host['pairs'][0]
            binding_rows.append('<tr><td>' + host['solute'] + '溶质 / ' + host['host'] + '基体</td><td>' + str(host['perfect_atoms']) +
                                '</td><td>%+.3f</td><td>%+.3f</td></tr>' % (nearest['binding_ev'] * 1000, nearest['preference_over_far_ev'] * 1000))
    attempts = ''.join('<tr><td>' + html.escape(row['name']) + '</td><td>' + row['scheduler_state'] +
                       '</td><td>' + row['scheduler_elapsed'] + '</td><td>' + str(row['evaluations']) + '</td></tr>' for row in runs)
    document = '''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cu到Ag–Au：一步小的材料模拟探索</title>
<style>
:root{color-scheme:light;--ink:#193146;--accent:#167b85;--muted:#546b78}*{box-sizing:border-box}
body{margin:0;background:#edf2f4;color:var(--ink);font:17px/1.8 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:1120px;margin:auto;padding:42px 28px}header{padding:30px 0;border-bottom:3px solid var(--accent)}
h1{font-size:clamp(30px,5vw,48px);line-height:1.25;margin:15px 0}h2{margin-top:0;font-size:27px;line-height:1.45}
h3{font-size:20px}.eyebrow{font-size:14px;letter-spacing:2px;color:var(--accent);font-weight:700}
.lead{font-size:21px}.badge{display:inline-block;border-radius:20px;background:#dceeed;padding:3px 13px;font-size:14px;margin:4px}
section{background:white;margin:24px 0;padding:28px;border-radius:14px;border:1px solid #d8e3e8}
.notice{border-left:5px solid #d69a31;background:#fff7e8;padding:16px 20px;margin:20px 0}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:18px}.metric{background:#f1f7f8;border-radius:8px;padding:18px}
.metric b{font-size:30px;display:block;color:var(--accent)}small,figcaption{color:var(--muted);font-size:14px}
.flow{display:grid;grid-template-columns:repeat(5,1fr);gap:9px}.flow div{border-top:4px solid var(--accent);background:#f1f7f8;padding:12px;font-size:15px}
figure{margin:24px 0}img{display:block;width:100%;height:auto}figcaption{padding:10px 0}
.table-wrap{overflow:auto}table{width:100%;border-collapse:collapse;font-size:15px}th,td{text-align:left;padding:10px;border-bottom:1px solid #dce5eb}th{background:#eef5f7}
code{background:#edf2f5;padding:2px 5px;overflow-wrap:anywhere}a{color:#086b85}li{margin:8px 0}footer{font-size:14px;color:var(--muted)}
@media(max-width:740px){main{padding:20px 14px}section{padding:20px 16px}.grid,.flow{grid-template-columns:1fr}.metric b{font-size:25px}}
@media print{body{background:white}main{max-width:none;padding:0}section{break-inside:avoid}a{color:inherit}}
</style></head><body><main>
<header><div class="eyebrow">2026-12-02 → 2026-12-03 · 北京时间 · 有界探索记录</div>
<h1>不急着增加组元，<br>先让一个小问题算得清楚。</h1>
<p class="lead">从Cu回归测试到Ag–Au稀溶质—空位相互作用：计算路线已走通，独立准确性还未闭合。</p>
<span class="badge">实际执行</span><span class="badge">固定晶胞 · 0 K</span><span class="badge">单势预测 · 非DFT真值</span>
</header>
<section><h2>这轮到底做了什么？</h2><div class="grid">
<div class="metric"><b>8个</b>短作业全部终态<br><small>7个完成、1个失败被保留</small></div>
<div class="metric"><b>__EVALUATIONS__次</b>真实模型求值<br><small>离线分析不增加求值</small></div>
<div class="metric"><b>2种</b>互换的稀溶质环境<br><small>Au在Ag中 / Ag在Au中</small></div></div>
<p>每作业2 CPU、4 GiB、0 GPU，walltime 600秒，0次自动重试。不安装、不训练、不调用付费API，不修改SmCo主线。</p>
<div class="notice"><strong>先纠正一个前提：</strong>公开数据可获得，不等于问题已经解决。价值不只是拿到文件，而是构造可检验的问题、控制参考态与数值误差，再用独立证据检验预测。模拟能产生尚无标签的候选，但不能自行成为证明自身正确的真值。</div></section>
<section><h2>输入 → 模型 → 输出 → 材料问题</h2><div class="flow">
<div><strong>① 输入</strong><br>晶胞、坐标、Ag/Au身份、边界条件</div>
<div><strong>② 势模型</strong><br>局部邻域特征 → 内部描述符 → 原子能量</div>
<div><strong>③ 输出</strong><br>总能量、原子力、维里；不是训练标签</div>
<div><strong>④ 操作</strong><br>删除一个原子、置换一个溶质、固定晶胞弛豫</div>
<div><strong>⑤ 检查</strong><br>能量作差、超胞尺寸、数值自洽、独立标签缺口</div></div>
<p>描述符是模型内部对局部原子环境的编码，能量、力是由模型预测的物理量；二者不能混叫。维里与晶胞应变的能量响应相联系，采用统一约定才能换算应力。</p>
__GEOMETRY__</section>
<section><h2>一个具体问题：溶质旁边的空位更有利吗？</h2>
<p><code>E_bind = E(S) + E(V) − E(SV) − E(P)</code>。P为完整基体，S为单溶质，V为单空位，SV为溶质与空位共存。原子与元素计数在组合中相抵，所有项使用同一固定晶胞。</p>
<p><strong>正号：</strong>相对分开的参考缺陷，该固定晶胞下结合有利。<strong>远邻：</strong>只是本周期超胞的最远最小镜像距离，不是无限分离。</p>
<div class="table-wrap"><table><thead><tr><th>体系</th><th>完整晶格位点数</th><th>最近邻结合能 / meV</th><th>远邻能量−近邻能量 / meV</th></tr></thead><tbody>__BINDING_ROWS__</tbody></table></div>
__BINDING__<div class="notice">约13 meV的正信号很小；数值稳定不等于模型误差小。当前只得到待检验的不对称性假设，不是新机制、真实捕获行为或扩散系数。</div></section>
<section><h2>局部弛豫不是可有可无</h2>
<p>256位点最近邻Au/Ag：+8.254 → +13.046 meV；Ag/Au：−81.594 → −59.957 meV。分别约+4.792与+21.637 meV的修正，来自已有输出的能量收支分析。</p>
__RELAXATION__<p>定义R(X)=E_ideal(X)−E_relaxed(X)，则修正=R(SV)−R(S)−R(V)。未弛豫项不能直接当成纯化学项，弛豫修正也不是唯一的纯弹性项。</p>
<p>联合加入0.01 Å初态扰动并收紧力阈值后，最大结合能差为<strong>__ROBUSTNESS__ eV</strong>。这是一次联合稳健性检查，不是置信区间，也不是全局最低能证明。</p></section>
<section><h2>成果与误差必须同时看</h2>
<p>Cu真实回归通过数值检查；C11/C12/C44为172.308/120.688/75.224 GPa。C44相对所选论文DFT仍有−7.80%偏差。历史严格数组核查103/104的失败也保留。</p>
<p>Ag–Au关联公开训练包固定16帧：能量RMSE <strong>__ENERGY_RMSE__ meV/atom</strong>，力分量RMSE <strong>__FORCE_RMSE__ eV/Å</strong>，应力分量RMSE <strong>__STRESS_RMSE__ GPa</strong>。全部样本保留，未事后拟合能量偏置。</p>
__DIAGNOSTICS__<p>这些不是holdout结果，模型checkpoint与标签版本也未完全配对。每原子能量RMSE不能直接转换成结合能误差条；不能用一个势的自洽性替代独立精度。</p></section>
<section><h2>8次尝试，包括失败</h2><div class="table-wrap"><table><thead><tr><th>冻结实验</th><th>调度终态</th><th>调度耗时</th><th>求值次数</th></tr></thead><tbody>__ATTEMPTS__</tbody></table></div>
<p>E02在第一次数值求值前因旧图格式预期错误而失败；E03经原图检查，采用官方1.2→2.1转换后运行成功。未添加假描述符、未改训练权重。</p></section>
<section><h2>下一步：少量独立标签，而不是更多材料</h2><ol>
<li>已准备4个优先构型：两种基体各一对最近邻/远邻，先检验能量差的符号与量级。</li>
<li>另有6个参考结构；需要绝对结合能时才加入。10个结构均标为<strong>PREPARED_NOT_EXECUTED</strong>，没有提交DFT。</li>
<li>先核对代码与赝势许可、泛函与D3具体版本、相对论设置、截断和k点；再估算成本和新预算。</li>
<li>MLIP几何上的DFT单点不等于DFT弛豫结果；拟定2 meV数值收敛目标尚未执行，更不是DFT本身的误差承诺。</li></ol>
<p>本轮不扩展第三种材料、不声称完成DP-GEN训练闭环，也不声称Agent已胜过固定脚本。</p></section>
<section><h2>来源与可检查工件</h2><p>公开模型原始SHA256：<code>__MODEL_HASH__</code>。完整来源、请求、每轮源码与产物均在同目录证据包中。</p>
<p><a href="README.md">完整中文记录</a> · <a href="sources.json">来源清单</a> · <a href="manifest.json">证据哈希</a> · <a href="reference_candidates/candidate_manifest.json">参考候选</a> · <a href="QA.md">验收边界</a></p>
<p><a href="https://arxiv.org/html/1910.12690v1">Cu DP-GEN原论文</a> · <a href="https://arxiv.org/html/2108.06232v1">Ag–Au原论文</a>。下载权重未被证明等同论文特定checkpoint；不重新发布权重或训练包。</p></section>
<footer>离线静态报告，图片已嵌入；没有外部可视化服务或JavaScript依赖。图来自实际计算产物，不是实验图。由binary-mlip/make_report.py生成。</footer>
</main></body></html>'''
    replacements = {'__EVALUATIONS__': str(evaluation_count), '__BINDING_ROWS__': ''.join(binding_rows),
                    '__ATTEMPTS__': attempts, '__ROBUSTNESS__': '%.4g' % robustness['max_abs_binding_change_ev'],
                    '__ENERGY_RMSE__': '%.3f' % (training['energy_rmse_ev_per_atom'] * 1000),
                    '__FORCE_RMSE__': '%.5f' % training['force_rmse_ev_per_angstrom'],
                    '__STRESS_RMSE__': '%.3f' % training['stress_rmse_gpa'],
                    '__MODEL_HASH__': sources['model_and_license'][0]['sha256'],
                    '__GEOMETRY__': figure('local_geometry', '实际256位点输入的局部视图：空圈是删去的原子位点，虚线不是化学键。'),
                    '__BINDING__': figure('binding_and_size', '同一个势、相同边界定义下的尺寸比较；Au基体没有500位点结果。'),
                    '__RELAXATION__': figure('relaxation_effect', '理想格点与局部弛豫对照；没有新增模型求值。'),
                    '__DIAGNOSTICS__': figure('diagnostics', 'Cu文献对照与Ag–Au训练包诊断并列保留，不把训练包误差称为泛化误差。')}
    for marker, value in replacements.items():
        document = document.replace(marker, value)
    (root / 'report.html').write_text(document, encoding='utf-8')
    print('Wrote standalone report.html with four embedded figures')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1] / 'experiments/20261203')
    make_report(parser.parse_args().root)
