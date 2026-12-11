"""Bounded fixed-cell QE BFGS evidence; SCF success is not ionic convergence."""
import math,re
from qe_reference import FLOAT,number,RY_TO_EV,BOHR_TO_ANGSTROM

def parse_relax(text,returncode,expected_labels,force_norm_limit=0.01,scf_limit_ry=1e-8):
    reasons=[]; n=len(expected_labels)
    atoms=re.findall(r'number of atoms/cell\s*=\s*(\d+)',text)
    if atoms!=[str(n)]: reasons.append('atom_count_mismatch')
    versions=re.findall(r'Program PWSCF\s+v\.(\S+)',text)
    if len(versions)!=1: reasons.append('program_banner_mismatch')
    if returncode!=0: reasons.append('nonzero_exit')
    if 'JOB DONE.' not in text: reasons.append('missing_job_done')
    if 'Error in routine' in text or 'convergence NOT achieved' in text: reasons.append('electronic_or_runtime_failure')
    energy_matches=list(re.finditer(r'^\s*!\s+total energy\s*=\s*('+FLOAT+r')\s+Ry',text,re.M))
    steps=[]
    for i,m in enumerate(energy_matches):
        block=text[m.end():energy_matches[i+1].start() if i+1<len(energy_matches) else len(text)]
        accuracy=re.findall(r'estimated scf accuracy\s*<\s*('+FLOAT+r')\s+Ry',block)
        converged=re.findall(r'convergence has been achieved in\s+(\d+) iterations',block)
        sections=re.findall(r'Forces acting on atoms \(cartesian axes, Ry/au\):[ \t]*\n\s*\n((?:[ \t]*atom[^\n]*\n)+)',block)
        rows=re.findall(r'atom\s+(\d+)\s+type\s+\d+\s+force\s*=\s*('+FLOAT+r')\s+('+FLOAT+r')\s+('+FLOAT+r')',sections[0]) if len(sections)==1 else []
        valid=len(rows)==n and [int(row[0]) for row in rows]==list(range(1,n+1)) and len(converged)==1 and bool(accuracy)
        raw_forces=[[number(v) for v in row[1:]] for row in rows] if valid else None
        forces=[[v*RY_TO_EV/BOHR_TO_ANGSTROM for v in row] for row in raw_forces] if raw_forces else None
        steps.append({'index':i,'energy_ev':number(m.group(1))*RY_TO_EV,'scf_accuracy_ry':number(accuracy[0]) if accuracy else None,'scf_iterations':int(converged[0]) if len(converged)==1 else None,'forces_ry_bohr':raw_forces,'forces_ev_per_angstrom':forces,'max_force_norm_ev_per_angstrom':max(math.sqrt(sum(v*v for v in row)) for row in forces) if forces else None,'max_force_component_ev_per_angstrom':max(abs(v) for row in forces for v in row) if forces else None,'complete_scf_force_record':valid})
    if not steps or not all(s['complete_scf_force_record'] and s['scf_accuracy_ry']<=scf_limit_ry for s in steps): reasons.append('incomplete_or_unconverged_scf_records')
    ionic=bool(re.search(r'bfgs converged in',text,re.I)) and 'End of BFGS Geometry Optimization' in text
    convergence_match=re.search(r'bfgs converged in\s+(\d+)\s+scf cycles and\s+(\d+)\s+bfgs steps',text,re.I)
    ionic_convergence_basis='not_demonstrated'
    if ionic and convergence_match:
        ionic_convergence_basis='fresh_initial_geometry' if int(convergence_match.group(2))==0 else 'multi_step_bfgs'
    if not ionic: reasons.append('ionic_convergence_not_demonstrated')
    final_sections=re.findall(r'Begin final coordinates(.*?)End final coordinates',text,re.S)
    positions=None; labels=None
    if len(final_sections)==1:
        cm=re.search(r'ATOMIC_POSITIONS\s*\(angstrom\)\s*\n((?:[^\n]+\n){'+str(n)+r'})',final_sections[0])
        if cm:
            rows=[line.split() for line in cm.group(1).splitlines()]
            if len(rows)==n and all(len(row)==4 for row in rows):
                labels=[row[0] for row in rows];positions=[[number(v) for v in row[1:]] for row in rows]
    if labels!=expected_labels: reasons.append('final_coordinates_missing_or_label_mismatch')
    if not steps or steps[-1]['max_force_norm_ev_per_angstrom'] is None or steps[-1]['max_force_norm_ev_per_angstrom']>force_norm_limit: reasons.append('final_force_norm_above_limit')
    # Record the native component criterion separately; never weaken the existing
    # predeclared Euclidean-norm gate. Printed values have finite precision.
    thresholds=re.findall(r'force convergence thresh\.\s*=\s*('+FLOAT+r')',text,re.I)
    threshold=number(thresholds[-1]) if len(thresholds)==1 else None
    gradients=re.findall(r'Gradient error\s*=\s*('+FLOAT+r')\s+Ry/Bohr',text)
    for step in steps:
        raw=step['forces_ry_bohr']
        step.update(forces_ry_bohr=raw,
                    max_force_component_ry_bohr=max(abs(v) for row in raw for v in row) if raw else None,
                    max_force_norm_ry_bohr=max(math.sqrt(sum(v*v for v in row)) for row in raw) if raw else None)
    component=steps[-1]['max_force_component_ry_bohr'] if steps else None
    native_satisfied=(component < threshold) if component is not None and threshold is not None else None
    # A clear component violation is an additional rejection, not a replacement gate.
    if component is not None and threshold is not None and component > threshold+5.1e-9:
        reasons.append('final_qe_force_component_above_threshold')
    delta=steps[-1]['energy_ev']-steps[-2]['energy_ev'] if len(steps)>=2 else None
    return {'accepted':not reasons,'force_threshold_ry_bohr':threshold,'qe_force_threshold_satisfied':native_satisfied,'qe_printed_gradient_error_ry_bohr':number(gradients[-1]) if gradients else None,'generic_force_norm_limit_ev_per_angstrom':force_norm_limit,'force_criterion_scope':'unconstrained fixed-cell relaxation; component observation separate from generic norm gate','calculation_kind':'fixed_cell_ionic_relaxation','rejection_reasons':reasons,'process_returncode':returncode,'program_versions':versions,'ionic_convergence_printed':ionic,'ionic_convergence_basis':ionic_convergence_basis,'independent_optimizer_history':ionic_convergence_basis=='multi_step_bfgs','scf_records':steps,'final_energy_ev':steps[-1]['energy_ev'] if not reasons else None,'last_observed_energy_ev':steps[-1]['energy_ev'] if steps else None,'last_observed_force_norm_ev_per_angstrom':steps[-1]['max_force_norm_ev_per_angstrom'] if steps else None,'last_energy_change_ev':delta,'final_positions_angstrom':positions,'final_labels':labels,'energy_convention':'QE total energy F=E-TS at the specified smearing','cell_relaxed':False,'finite_size_converged':False,'paper_reproduction':False}
