"""Recover only positions tied to a completed electronic energy/force record.

An optimizer may print a trial structure immediately before a time limit. It
is not assigned the energy of the preceding evaluated geometry.
"""
import re
import numpy as np
from qe_reference import FLOAT, number


def evaluated_geometries(text, initial, scf_records):
    n=len(initial['labels'])
    coordinate_blocks=[]
    for match in re.finditer(r'^\s*ATOMIC_POSITIONS\s*\(angstrom\)\s*\n',text,re.M):
        lines=text[match.end():].splitlines()[:n]
        rows=[line.split() for line in lines]
        if len(rows)!=n or any(len(row)!=4 for row in rows) or [row[0] for row in rows]!=initial['labels']:
            raise ValueError('Coordinate block is incomplete or changes atom order')
        positions=[[number(v) for v in row[1:]] for row in rows]
        if not np.isfinite(positions).all():raise ValueError('Nonfinite coordinates')
        coordinate_blocks.append((match.start(),positions))
    energies=list(re.finditer(r'^\s*!\s+total energy\s*=\s*('+FLOAT+r')\s+Ry',text,re.M))
    if len(energies)!=len(scf_records):raise ValueError('Energy/SCF record count mismatch')
    result=[]
    for m,scf in zip(energies,scf_records):
        previous=[p for offset,p in coordinate_blocks if offset<m.start()]
        positions=previous[-1] if previous else initial['positions_angstrom']
        if scf['complete_scf_force_record'] and scf['scf_accuracy_ry']<=1e-8:
            result.append({'scf_index':scf['index'],'positions_angstrom':positions,'labels':initial['labels'],
                           'energy_ev':scf['energy_ev'],'max_force_norm_ev_per_angstrom':scf['max_force_norm_ev_per_angstrom'],
                           'geometry_evaluated':True,'ionic_convergence_implied':False})
    return result
