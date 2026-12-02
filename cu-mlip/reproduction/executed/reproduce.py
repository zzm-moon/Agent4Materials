import argparse
import hashlib
import json
import pathlib
import sys
import time
import traceback
from types import SimpleNamespace


def save(path, value):
    from materials_core import save as save_native
    save_native(path, value)


def main():
    parser = argparse.ArgumentParser(description='Bounded Cu pretrained-model verification and materials workflow')
    parser.add_argument('--model', required=True, type=pathlib.Path)
    parser.add_argument('--original', required=True, type=pathlib.Path)
    parser.add_argument('--output', required=True, type=pathlib.Path)
    parser.add_argument('--gates', type=pathlib.Path, default=pathlib.Path(__file__).with_name('gates.json'))
    parser.add_argument('--expected', type=pathlib.Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    report = {'status': 'STARTED', 'stages': [], 'scientific_scope': 'Public pretrained Cu model inference workflow, not full DP-GEN training reproduction'}
    started = time.monotonic()
    try:
        import verify_compatibility
        import science_baseline
        import size_convergence
        import extended_validation
        import zero_pressure_vacancy
        stages = [
            ('compatibility', verify_compatibility.run, 'ENGINEERING_AND_SELF_CONSISTENCY_PASS'),
            ('baseline', science_baseline.execute, 'BASELINE_PASS'),
            ('size', size_convergence.execute, 'CONVERGENCE_PASS'),
            ('extended', extended_validation.execute, 'EXTENDED_VALIDATION_PASS'),
            ('zero_pressure', zero_pressure_vacancy.execute, 'ZERO_PRESSURE_PASS')]
        for name, function, expected_status in stages:
            stage_started = time.monotonic()
            directory = args.output / name
            directory.mkdir(exist_ok=False)
            stage_report = {'status': 'STARTED'}
            stage_args = SimpleNamespace(model=str(args.model), original=args.original,
                gates=args.gates, output=directory,
                compatibility=str(args.output / 'compatibility/result.json'),
                baseline=str(args.output / 'baseline/result.json'),
                validation=str(args.output / 'extended/result.json'))
            save(directory / 'result.json', stage_report)
            try:
                function(stage_args, stage_report)
            except Exception as error:
                stage_report.update(status='FAILED', error=str(error), traceback=traceback.format_exc())
                raise
            finally:
                stage_report['elapsed_seconds'] = time.monotonic() - stage_started
                save(directory / 'result.json', stage_report)
                report['stages'].append({'stage': name, 'status': stage_report['status'], 'seconds': stage_report['elapsed_seconds']})
                save(args.output / 'workflow.json', report)
            if stage_report['status'] != expected_status:
                raise RuntimeError('Stage did not pass: ' + name)
        baseline = json.loads((args.output / 'baseline/result.json').read_text())
        size = json.loads((args.output / 'size/result.json').read_text())
        zero = json.loads((args.output / 'zero_pressure/result.json').read_text())
        metrics = {'lattice_angstrom': baseline['equilibrium']['lattice_angstrom'],
                   'volume_a3_per_atom': baseline['equilibrium']['volume_a3_per_atom'],
                   'cohesive_ev_per_atom': size['cohesive_energy_bulk_minus_isolated_ev'],
                   'fixed_vacancy_500_ev': size['cases'][1]['formation_energy_ev'],
                   'zero_pressure_vacancy_27_ev': zero['cases'][0]['formation_energy_ev']}
        report['metrics'] = metrics
        if args.expected:
            expected = json.loads(args.expected.read_text())
            comparisons = {name: {'actual': metrics[name], 'reference': item['value'],
                                  'absolute_error': abs(metrics[name] - item['value']),
                                  'tolerance': item['tolerance'],
                                  'pass': abs(metrics[name] - item['value']) <= item['tolerance']}
                           for name, item in expected.items()}
            report['replay_comparisons'] = comparisons
            if not all(item['pass'] for item in comparisons.values()):
                raise RuntimeError('Replay comparison failed')
        report['status'] = 'WORKFLOW_PASS'
    except Exception as error:
        report.update(status='FAILED', error=str(error), traceback=traceback.format_exc())
        traceback.print_exc()
    report['elapsed_seconds'] = time.monotonic() - started
    report['script_sha256'] = {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                               for path in pathlib.Path(__file__).parent.glob('*.py')}
    save(args.output / 'workflow.json', report)
    print(json.dumps(report, indent=2), flush=True)
    return 0 if report['status'] == 'WORKFLOW_PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
