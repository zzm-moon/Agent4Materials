"""Redraw figures exclusively from published, measured run outputs."""

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def export(figure, destination, stem):
    figure.savefig(destination / (stem + '.png'), dpi=180, bbox_inches='tight', facecolor='white')
    figure.savefig(destination / (stem + '.svg'), bbox_inches='tight', facecolor='white')
    vector = destination / (stem + '.svg')
    vector.write_text('\n'.join(line.rstrip() for line in vector.read_text(encoding='utf-8').splitlines()) + '\n', encoding='utf-8')
    plt.close(figure)


def make_figures(root):
    destination = root / 'figures'
    destination.mkdir(exist_ok=True)
    reports = {run.name: read(run / 'output/result.json') for run in (root / 'runs').iterdir()}
    plt.rcParams.update({'font.size': 11, 'axes.spines.top': False, 'axes.spines.right': False,
                         'axes.titleweight': 'bold', 'svg.fonttype': 'none'})
    figure, axes = plt.subplots(1, 2, figsize=(12.5, 4.8), constrained_layout=True)
    colors = {108: '#97a6ba', 256: '#277c8e', 500: '#df8b22'}
    convergence = []
    for run, report in sorted(reports.items()):
        if 'binding_definition' not in report or report['status'] != 'completed':
            continue
        if report.get('perturbation_angstrom', 0) != 0:
            continue
        for item in report['results']:
            panel = axes[0 if item['host'] == 'Ag' else 1]
            values = [pair['binding_ev'] * 1000 for pair in item['pairs']]
            panel.plot(range(4), values, 'o-', linewidth=1.8, color=colors[item['perfect_atoms']],
                       label='N = %d' % item['perfect_atoms'])
            convergence.append({'run': run, 'host': item['host'], 'atoms': item['perfect_atoms'],
                                'nearest_binding_mev': values[0], 'far_binding_mev': values[-1]})
    for panel, title in zip(axes, ['Au solute in Ag host', 'Ag solute in Au host']):
        panel.axhline(0, color='#5d6674', linewidth=1)
        panel.set_xticks(range(4), ['1st shell', '2nd shell', '3rd shell', 'Far*'])
        panel.set_title(title)
        panel.set_ylabel('Binding energy (meV); positive = attraction')
        panel.legend(frameon=False)
        panel.grid(axis='y', alpha=.15)
    figure.suptitle('Single-potential predictions: dilute solute + vacancy', fontsize=15)
    figure.supxlabel('*Far = largest minimum-image distance in each periodic cell; not infinite separation.\n0 K, fixed host-equilibrium cell. Numerical convergence is NOT independent accuracy.', fontsize=10)
    export(figure, destination, 'binding_and_size')

    analysis = read(root / 'relaxation_analysis.json')
    figure, axes = plt.subplots(1, 2, figsize=(12.5, 4.8), constrained_layout=True)
    for panel, host, title in zip(axes, ['Ag', 'Au'], ['Au solute in Ag host', 'Ag solute in Au host']):
        rows = [row for row in analysis['rows'] if row['host'] == host and row['perfect_atoms'] == 256]
        coordinates = np.arange(len(rows))
        panel.bar(coordinates - .18, [row['unrelaxed_binding_ev'] * 1000 for row in rows], .36, color='#97a6ba', label='Ideal positions')
        panel.bar(coordinates + .18, [row['relaxed_binding_ev'] * 1000 for row in rows], .36, color='#277c8e', label='Locally relaxed')
        panel.axhline(0, color='#5d6674', linewidth=1)
        panel.set_xticks(coordinates, ['1st shell', '2nd shell', '3rd shell', 'Far*'])
        panel.set_ylabel('Binding energy (meV)')
        panel.set_title(title)
        panel.legend(frameon=False, fontsize=9)
        panel.grid(axis='y', alpha=.15)
    figure.suptitle('Local relaxation changes the binding-energy balance', fontsize=15)
    figure.supxlabel('N = 256 sites, fixed cell, same potential. This is not a unique chemical / elastic decomposition.\n*Far is finite and periodic. No new DFT calculation or experimentally verified mechanism.', fontsize=10)
    export(figure, destination, 'relaxation_effect')

    figure, axes = plt.subplots(2, 2, figsize=(12.5, 8.5), constrained_layout=True)
    cu_run = next(name for name in reports if 'E01_' in name)
    cu = read(root / 'runs' / cu_run / 'output/review.json')['analysis']
    names = ['C11', 'C12', 'C44']
    coordinates = np.arange(3)
    axes[0, 0].bar(coordinates - .18, [cu['constants_gpa'][name] for name in names], .36, color='#277c8e', label='This Cu run')
    axes[0, 0].bar(coordinates + .18, [cu['literature_comparison'][name]['literature_dft_gpa'] for name in names], .36, color='#97a6ba', label='Selected paper DFT')
    axes[0, 0].set_xticks(coordinates, names)
    axes[0, 0].set_ylabel('Elastic stiffness (GPa)')
    axes[0, 0].set_title('Cu: numerical checks pass; C44 differs by -7.80%')
    axes[0, 0].legend(frameon=False, fontsize=9)
    label_run = next(name for name in reports if 'E04_' in name)
    samples = read(root / 'runs' / label_run / 'output/per_sample.json')
    sample_indices = np.arange(len(samples))
    axes[0, 1].bar(sample_indices, [item['energy_error_ev_per_atom'] * 1000 for item in samples], color='#277c8e')
    axes[0, 1].axhline(0, color='#5d6674', linewidth=.8)
    axes[0, 1].set_ylabel('Energy error (meV/atom)')
    axes[0, 1].set_title('Ag-Au training subset: raw energy error')
    axes[1, 0].bar(sample_indices, [item['force_rmse_ev_per_angstrom'] for item in samples], color='#277c8e')
    axes[1, 0].set_ylabel('Force component RMSE (eV / angstrom)')
    axes[1, 0].set_title('Ag-Au training subset: force error')
    axes[1, 1].bar(sample_indices, [np.max(abs(np.array(item['stress_errors_gpa']))) for item in samples], color='#df8b22')
    axes[1, 1].set_ylabel('Maximum absolute stress-component error (GPa)')
    axes[1, 1].set_title('Compressed mixed sample exposes a large error')
    for panel in [axes[0, 1], axes[1, 0], axes[1, 1]]:
        panel.set_xticks(sample_indices, [str(index) for index in sample_indices], fontsize=8)
        panel.set_xlabel('Frozen sample index (all 16 retained)')
        panel.grid(axis='y', alpha=.15)
    figure.suptitle('Useful results and unresolved errors, shown together', fontsize=15)
    figure.supxlabel('Training-set diagnostics are NOT holdout accuracy. Literature comparisons are NOT new DFT calculations.', fontsize=10)
    export(figure, destination, 'diagnostics')

    reference_run = next(name for name in reports if 'E06_' in name)
    with np.load(root / 'runs' / reference_run / 'output/Ag_host_shell_1.npz', allow_pickle=False) as structure:
        cell, positions, types = structure['cell'], structure['initial_positions'], structure['types']
        fractional = positions @ np.linalg.inv(cell)
        fractional -= np.rint(fractional)
        positions = fractional @ cell
    selected = np.linalg.norm(positions, axis=1) < 5.2
    positions, types = positions[selected], types[selected]
    figure = plt.figure(figsize=(8.3, 6.6), constrained_layout=True)
    axis = figure.add_subplot(111, projection='3d')
    for atom_type, color, size, label in [(0, '#9db9d0', 75, 'Ag host atoms'), (1, '#e6a327', 180, 'Au solute')]:
        subset = positions[types == atom_type]
        axis.scatter(subset[:, 0], subset[:, 1], subset[:, 2], c=color, s=size, alpha=.85, edgecolor='white', label=label)
    axis.scatter([0], [0], [0], s=220, facecolor='none', edgecolor='#c64747', linewidth=2.5, label='Vacancy (no atom)')
    solute = positions[types == 1][0]
    axis.plot([0, solute[0]], [0, solute[1]], [0, solute[2]], '--', color='#c64747', linewidth=1.8)
    axis.set_xlabel('x (angstrom)')
    axis.set_ylabel('y (angstrom)')
    axis.set_zlabel('z (angstrom)')
    axis.set_box_aspect([1, 1, 1])
    axis.view_init(elev=21, azim=38)
    axis.legend(loc='upper left', frameon=False, fontsize=9)
    axis.set_title('Actual 256-site input: nearest-neighbor solute + vacancy\nLocal minimum-image view; dashed line is a distance guide', fontsize=12)
    export(figure, destination, 'local_geometry')
    (destination / 'plot_data.json').write_text(json.dumps({'binding_size': convergence,
        'sources': ['runs/*/output/result.json', 'runs/*/output/review.json', 'runs/*/output/per_sample.json',
                    'runs/*E06*/output/Ag_host_shell_1.npz'], 'no_fitted_uncertainty_bands': True}, indent=2), encoding='utf-8')
    print('Rendered four PNG/SVG figure pairs')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1] / 'experiments/20261203')
    args = parser.parse_args()
    make_figures(args.root)
