# P25: k=7 independent reference check

## Question

Does the fixed-geometry Ag₃₀Au₁ near/far energy contrast become stable when the Monkhorst–Pack grid is changed from 6³ to 7³ at the same finite smearing (`0.02 Ry`)?

This is a **local numerical-sensitivity experiment**, not a complete convergence study and not a reproduction of a published Ag–Au result.

## Method

- 31-atom periodic Ag₃₀Au₁ near/far structures reused from P21.
- PBE/PAW, explicit D3 zero-damping two-body branch, `60/480 Ry` cutoffs, 197 bands.
- Marzari–Vanderbilt smearing `0.02 Ry`, SCF threshold `1e-10 Ry`, 16 MPI ranks.
- One submission, zero automatic retries; scheduler walltime 3900 s.
- P21 inputs were reused as parents. Only the k-grid was changed from `6×6×6` to `7×7×7`; execution time budgets were independently enlarged.

The public files include the sanitized input records, parsed observations, force arrays, an input-identity audit, and a reproducible offline analysis script. Pseudopotentials and private scheduler paths are not redistributed.

## Results

| Quantity | P21 (`6³`) | P25 (`7³`) | Change |
|---|---:|---:|---:|
| `ΔF = F_far − F_near` | 34.612747 meV | 31.588882 meV | −3.023865 meV |
| Maximum matched force-component change, near | — | 0.003792 eV/Å | ≤0.005: pass |
| Maximum matched force-component change, far | — | 0.003398 eV/Å | ≤0.005: pass |

Both P25 SCF runs exited successfully and passed the parser's acceptance checks. The near and far energies were independently reparsed from the archived QE outputs, and the parsed values match `results.json`.

## Interpretation

- **Verified:** the k=7 pair result is `31.588882 meV`; the force-change limits pass.
- **Not established:** the reference is numerically converged. The frozen pair-energy target was `≤2 meV`, while the observed change is `3.023865 meV`.
- **Not established:** independent MLIP accuracy. This experiment only changes a reference-calculation parameter on reused geometries.
- QE's finite-smearing total energy is `F = E − TS`; the smearing is a numerical device here, not a measured ionic temperature.

See `observations.json`, `comparison.json`, `input_identity_audit.json`, and `analyze_p24_p26.py` in the parent study directory.
