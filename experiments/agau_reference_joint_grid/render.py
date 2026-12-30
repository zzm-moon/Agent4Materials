"""Render already-computed evidence, without running any materials solver."""
import argparse
import json
from pathlib import Path
from analyze import analyze


def render(matrix, destination):
    result=analyze(matrix)
    pairs=result["pair_values_meV"]
    rows=""
    for stage in ("P21","P25","P27","P28"):
        case=matrix[stage]
        rows+=f'<tr><td>{stage}</td><td>{case["grid"]}×{case["grid"]}×{case["grid"]}</td><td>{case["sigma_ry"]}</td><td>{pairs[stage]["F_ev"]:.6f}</td><td>{pairs[stage]["internal_E_ev"]:.6f}</td></tr>'
    labels={"grid_at_sigma002":"较大展宽下，加密网格", "grid_at_sigma001":"较小展宽下，加密网格",
            "smearing_at_k6":"6³网格下，减小展宽", "smearing_at_k7":"7³网格下，减小展宽"}
    edge_rows=""
    bars=""
    maximum=max(2.5,max(abs(edge["delta_F_change_meV"]) for edge in result["edges"].values())*1.18)
    for index,(name,edge) in enumerate(result["edges"].items()):
        status="达到本项局部要求" if edge["joint_pass"] else "未达到本项局部要求"
        color="#13795b" if edge["joint_pass"] else "#ab3428"
        edge_rows+=f'<tr><td>{labels[name]}</td><td>{edge["delta_F_change_meV"]:+.6f}</td><td>{edge["max_force_component_change_ev_A"]["near"]:.6f} / {edge["max_force_component_change_ev_A"]["far"]:.6f}</td><td style="color:{color}">{status}</td></tr>'
        bar_color="#13795b" if abs(edge["delta_F_change_meV"])<=2 else "#ab3428"
        width=abs(edge["delta_F_change_meV"])/maximum*430
        top=45+index*65
        bars+=f'<text x="12" y="{top+17}" font-size="15">{labels[name]}</text><rect x="230" y="{top}" width="{width}" height="27" fill="{bar_color}"/><text x="{242+width}" y="{top+19}" font-size="14">{abs(edge["delta_F_change_meV"]):.3f}</text>'
    threshold=230+2/maximum*430
    chart=f'<svg viewBox="0 0 800 340" role="img" aria-label="四种设置变化引起的能差变化绝对值，单位meV"><text x="230" y="23">能差变化的绝对值（meV）</text>{bars}<line x1="{threshold}" x2="{threshold}" y1="35" y2="285" stroke="#1769aa" stroke-width="2" stroke-dasharray="5 4"/><text x="230" y="325" font-size="13">蓝色虚线：事先设定的2 meV要求；越过线说明参考仍不稳定。</text></svg>'
    verdict="四项局部要求全部达到，但不是全面收敛或模型准确性证明。" if result["all_local_targets_passed"] else "至少一项局部稳定性要求没有达到：本轮不能宣布参考已收敛，也不能据此认证机器学习势准确。"
    grid_edge=result["edges"]["grid_at_sigma001"]
    force_message="；".join(f'{kind}: '+', '.join(str(item["atom_1based"])+item["axis"] for item in grid_edge["worst_components"][kind]) for kind in ("near","far"))
    detail=f'<div class="box"><b>最值得看的一点：</b>较小展宽下，网格加密引起的能差变化为{grid_edge["delta_F_change_meV"]:+.3f} meV；近邻结构最大力变化为{grid_edge["max_force_component_change_ev_A"]["near"]:.6f} eV/Å。能量与力要分别判断，不能只选通过的一项。<p>这里的受力变化指同一原子在两种计算设置下的结果不一致，不是原子真的经历了一次运动，也不是对精确真值的误差。</p><details><summary>展开查看原子编号与方向（用于核对，不必先读）</summary><p>{force_message}</p></details><p>图中条形颜色只判断能量；下方表格同时判断能量和力。</p><p>同一网格变化下，内部E能差改变{grid_edge["internal_E_change_meV"]:+.3f} meV。因此，即使F更稳定，也不能直接宣称零温能量已经稳定。</p></div>'
    document=f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>银—金参考核对：到底差在哪里？</title>
<style>body{{margin:0;background:#edf2f6;color:#203347;font:17px/1.8 system-ui,"Microsoft YaHei",sans-serif}}main{{max-width:1000px;background:white;margin:auto;padding:35px}}h1{{font-size:32px;line-height:1.3}}h2{{margin-top:36px}}.box{{padding:20px;background:#edf7ff;border-left:5px solid #1769aa}}table{{border-collapse:collapse;width:100%;font-size:15px}}td,th{{padding:10px;border:1px solid #d5dde5;text-align:left}}th{{background:#f2f5f8}}svg{{width:100%;height:auto}}.table{{overflow:auto}}a{{color:#1769aa}}@media(max-width:600px){{main{{padding:18px}}h1{{font-size:26px}}}}</style><main>
<h1>我们继续核对了银—金计算：调高精度，答案还会不会变？</h1>
<p>这是一次实际DFT补算的解释，不是训练新模型。新增的是同两种原子结构在另外两组设置下的计算，没有新增独立测试结构。</p>
<div class="box"><b>本轮结论：</b>{verdict}</div>
<h2>1. 为什么做这一步？</h2><p>我们关心：银晶体中，金原子放在空位旁边与放在较远位置，哪个状态能量更低？机器学习模型已经给过预测，但用于核对的DFT答案还会随数值设置变化。如果参考本身不稳，就无法把两者差异全部说成模型错误。</p>
<h2>2. 怎么做？</h2><p>保持31个原子的排列、盒子大小、计算方法和16个MPI进程不变，只改变两项设置：电子采样网格用6³或7³；展宽用0.02或0.01 Ry。网格是电子计算的采样密度，不是增加原子数。展宽是金属电子占据的数值平滑设置，不是原子温度。</p><p>以前已经完成两个较大展宽的点（P21、P25）。这次补较小展宽的两个点（P27、P28），于是能分别看“网格变化”“展宽变化”以及两者是否互相影响。</p>
<div class="table"><table><tr><th>记录</th><th>网格</th><th>展宽/Ry</th><th>远−近的F/meV</th><th>远−近的内部E/meV</th></tr>{rows}</table></div>
<p>F是所用电子展宽下的能量输出，内部E另列，二者不混用。正的远−近差表示这组计算中近邻结构的F更低；这不是四状态结合能，也不自动代表无限大晶体、零温或有限温度材料的规律。</p>
<h2>3. 效果如何？</h2><p>我们没有只看作业是否结束，而是检查改一个设置以后，目标能量差改变多少。要求保持原定：能差变化不超过2 meV，匹配原子的最大力分量变化不超过0.005 eV/Å；这两项都要满足。</p>{chart}
<div class="table"><table><tr><th>改变什么</th><th>能差变化/meV</th><th>近/远最大力变化/eV·Å⁻¹</th><th>判断</th></tr>{edge_rows}</table></div>{detail}
<p>两种展宽下网格效应的差值为{result["interaction_meV"]:+.6f} meV。这是两项设置交互的数值对比，不是统计显著性或材料物理机制证明。</p>
<h2>4. 接下来怎样解决？</h2><p>建议下一轮保留0.01 Ry展宽，将网格加密到8×8×8，仍计算同一对结构，观察能量差、内部E和金原子受力是否继续变化。这一步尚未提交，需要另行明确运行时限和重试上限；若仍不稳定，就说明不能只靠这一次加密解决，而不是放宽通过标准。独立结构的DFT标注和模型训练需要可靠的参考定义；今天并没有因软件测试通过就启动它们。</p>
<h2>5. 怎样核对？</h2><p><a href="comparison.json">全部比较数值</a> · <a href="verified_matrix.json">能量、31×3力数组与输入输出哈希</a> · <a href="README.md">方法及运行说明</a></p><p>数值由原始输出重新解析，输入/输出按SHA-256核对；原始私有归档不在此HTML中。科学输出与合成软件测试分开。两项作业各90分钟上限、16核、64 GiB、零GPU、零自动重试；实际耗时另见调度回执。</p></main></html>"""
    destination=Path(destination)
    destination.mkdir(exist_ok=True,parents=True)
    (destination / "report.html").write_text(document,encoding="utf-8",newline="\n")
    (destination / "sensitivity.svg").write_text(chart,encoding="utf-8",newline="\n")


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("matrix",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    render(json.loads(args.matrix.read_text()),args.output)
