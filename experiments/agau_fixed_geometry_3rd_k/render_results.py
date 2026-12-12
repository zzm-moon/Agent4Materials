"""Render observed SCF traces and paired numerical sensitivity; missing is not zero."""
import argparse,json
from pathlib import Path

def render(directory):
    import matplotlib
    matplotlib.use('Agg')
    matplotlib.rcParams['svg.hashsalt'] = 'agau-p18-p19-v1'
    import matplotlib.pyplot as plt
    old=json.loads((directory.parent/'agau_fixed_geometry_2x2/observations.json').read_text())
    p18=json.loads((directory/'p18_observations.json').read_text())
    p19path=directory/'recovery_P19/observations.json'
    p19=json.loads(p19path.read_text()) if p19path.exists() else None
    analysispath=directory/'recovery_P19/pair_analysis.json'
    result=json.loads(analysispath.read_text()) if analysispath.exists() else None
    fig,axs=plt.subplots(1,3,figsize=(17,5),layout='constrained')
    for data,label,color in [(p18,'P18 near: original cap','#bc453c'),(p19,'P19 near: revised cap','#227c9d')]:
        if data:
            trace=data['rows']['near'].get('scf_trace',[])
            if trace:
                axs[0].semilogy([t['iteration'] for t in trace],[max(t['estimated_accuracy_ry'],1e-15) for t in trace],'o-',ms=7 if data is p18 else 3,label=label,color=color,markerfacecolor='none' if data is p18 else color,zorder=3 if data is p18 else 2)
    axs[0].axhline(1e-10,color='black',ls='--',label='Frozen SCF threshold')
    axs[0].set(xlabel='Completed SCF iteration',ylabel='Estimated SCF accuracy (Ry)',title='Observed electronic convergence')
    axs[0].legend(fontsize=8);axs[0].grid(alpha=.2)
    keys=['P16','P17']; values=[old['runs'][k]['deltaF_ev']*1000 for k in keys];labels=['k3 / P16\n8 MPI','k4 / P17\n16 MPI']
    if result and result['deltaF_ev'] is not None: keys.append('P19');values.append(result['deltaF_ev']*1000);labels.append('k5 / P19\n16 MPI')
    axs[1].plot(range(len(keys)),values,'o-',label='QE delta F (far - near)',color='#227c9d')
    axs[1].axhline(old['mlip_same_geometry_delta_ev']*1000,color='gray',ls='--',label='MLIP, same geometries')
    axs[1].set(xticks=range(len(keys)),xticklabels=labels,ylabel='Energy difference (meV)',title='Fixed geometries, sigma = 0.01 Ry')
    axs[1].legend(fontsize=8);axs[1].text(.02,.02,'P18 has no accepted pair.\nk3 vs k4 has an MPI-count confound.',transform=axs[1].transAxes,fontsize=8)
    if result and result['force_changes']:
        vals=[result['force_changes'][k]['max_abs_component_ev_A'] for k in ('near','far')]
        axs[2].bar(['near','far'],vals,color=['#227c9d','#d69335'])
        axs[2].axhline(.005,color='#bc453c',ls='--',label='Predeclared target')
        axs[2].legend(fontsize=8)
    else:
        axs[2].text(.5,.5,'NO ACCEPTED PAIR\nNo force-sensitivity decision',ha='center',va='center',transform=axs[2].transAxes)
    axs[2].set(ylabel='Max matched component change (eV/A)',title='k4 -> k5 force sensitivity, 16 MPI')
    fig.suptitle('Ag30Au1: execution recovery is separate from reference convergence',fontsize=14)
    for suffix in ('png', 'svg'):
        output = directory / ('p18_p19_summary.' + suffix)
        metadata = {'Date': None} if suffix == 'svg' else None
        fig.savefig(output, dpi=170, metadata=metadata)
        if suffix == 'svg':
            clean = '\n'.join(line.rstrip() for line in output.read_text(encoding='utf-8').splitlines()) + '\n'
            output.write_bytes(clean.encode('utf-8'))
    plt.close(fig)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);a=p.parse_args();render(a.directory)
