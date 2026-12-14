# P21: fixed-geometry k=6 reference diagnostic

Status: **executed; SCF accepted; local k-grid energy target not met**.

HPC4 job 4096756 completed (exit 0:0; scheduler elapsed 36 min 37 s). Two SCF calculations, zero new independent geometries. Same 31-atom Ag30Au1 near/far structures, 16 MPI, MV smearing 0.02 Ry; k grid changed from 5 cubed to 6 cubed. No ionic relaxation or training in this task.

All pair differences use far minus near.

| Quantity | Value |
|---|---:|
| P21 delta F (meV) | 34.612747 |
| P21 delta internal E (meV) | 31.200712 |
| P21 delta (-TS) (meV) | 3.411900 |
| P21 minus P20 delta F (meV) | +9.757187 |
| near maximum matched force-component change (eV/A) | 0.004410214 |
| far maximum matched force-component change (eV/A) | 0.004130992 |

Predeclared limits: 2 meV for the pair-energy change; 0.005 eV/A for each matched force-component change. See [comparison.json](comparison.json) for separate pass/fail flags. SCF convergence does not imply k-grid convergence, and the spread between grids is not a calibrated error bar. This reference is not a converged zero-temperature ground truth for MLIP accuracy certification.

## Evidence

- [Observations and atom-resolved forces](observations.json)
- [Comparison](comparison.json)
- [Archive verification](collection_receipt.json): 22 files, 449640 bytes, individually hash checked; raw outputs and pseudopotentials remain in the private archive.
- [Original task and budget](../p20/next_k6_task.md)
- [Same-geometry MLIP diagnostic](../p22_mlip_reference_probe/README.md)

Near/far outputs were reparsed from the collected original QE outputs. A previously partial local snapshot was preserved rather than overwritten. The verified collection is separate.
