# Ag–Au: joint k-grid and smearing reference diagnostic

## Question and planned comparison

Can the far-minus-near energy difference for two fixed Ag30Au1 periodic
defect structures be treated as numerically stable when electronic sampling
and smearing change together?

This stage fills the missing low-smearing corners of a 2×2 matrix. It is a
designed reference-sensitivity experiment, not a published-paper training
reproduction or a model-accuracy benchmark.

| Record | k grid | Marzari–Vanderbilt width / Ry | Verified state |
|---|---|---|---|
| P21 | 6×6×6, unshifted | 0.02 | Previously completed and re-parsed |
| P25 | 7×7×7, unshifted | 0.02 | Previously completed and re-parsed |
| P27 | 6×6×6, unshifted | 0.01 | Completed; 2 strict SCFs; 35m48s |
| P28 | 7×7×7, unshifted | 0.01 | Completed; 2 strict SCFs; 43m09s |

## Completed result: December 15, 2026

Four new SCF evaluations completed on the same two reused geometries; zero
new independent geometries and zero new model training. Total scheduler
elapsed time was 78m57s across the two serial jobs, approximately 21.05
allocated CPU-hours. This is allocation-time accounting, not measured CPU
utilization or a monetary cost estimate.

| Corner | Far-minus-near F / meV |
|---|---:|
| P21, k6 / .02 Ry | 34.612747 |
| P25, k7 / .02 Ry | 31.588882 |
| P27, k6 / .01 Ry | 33.402113 |
| P28, k7 / .01 Ry | 32.156239 |

| Edge | Change in paired F / meV | Near / far max force-component change / eV/Å | Outcome |
|---|---:|---|---|
| k6→k7 at .02 Ry | −3.023865 | .003792 / .003398 | Energy fails; forces pass |
| k6→k7 at .01 Ry | −1.245873 | .005680 / .003710 | Energy passes; near force fails |
| .02→.01 Ry at k6 | −1.210635 | .004389 / .002412 | Both pass locally |
| .02→.01 Ry at k7 | +.567357 | .004227 / .002100 | Both pass locally |

The new force failure is localized to atom 31 (Au), equal y/z changes of
0.005679567 eV/Å. This is the **change between settings**, not a force error
against an exact reference. The y/z components change from −0.002396783 to
+0.003282785 eV/Å. Its scientific cause is not isolated by this observation.

All four F contrasts are positive in this narrow setup, but local stability
has **not** passed. In particular, at .01 Ry the internal-energy contrast
changes from 34.309340 to 30.104501 meV as the grid increases, even though
the F change is smaller. This is a reason not to label finite-smearing F
agreement as zero-temperature convergence or to choose a width merely to pass.

Read [the illustrated Chinese explanation](report.html),
[the complete comparison](comparison.json), and
[the verified matrix](verified_matrix.json). All file identities and scalar
acceptance checks were re-evaluated from the raw archives. The local private
archive has 46 verified files totaling 946,772 bytes, excluding redistributed
pseudopotentials and solver scratch. No Git push is implied by local files.

At the December 15 snapshot, the next discriminating calculation was a
**proposal, not yet submitted in that snapshot**: k8 at
the same .01 Ry width for both fixed geometries, retaining the same criteria
and inspecting the Au force components as well as F/internal E. Even success
would not erase failed coarser-grid edges or establish the zero-width limit.
Its resource budget was to be declared separately; that round ended after two jobs.

December 28 update: the subsequently completed P29 k8 job has been collected
and strictly re-parsed in the [local-deformation pilot](../agau_strain_transfer/README.md).
At .01 Ry, k7→k8 changes the pair F contrast by −1.474041 meV and the largest
near/far force components by 0.001779/0.000677 eV/Å. This particular edge passes
the frozen local criteria; the earlier failed edges above remain failed.
This check does not establish convergence for the newly strained structures.

The known P21→P25 energy change is −3.023865 meV, already outside the 2 meV
local target. The new jobs cannot erase that failed edge. Their purpose is
to identify whether the discrepancy changes with smearing and to guide the
next reference protocol, rather than to keep rerunning until a pass appears.

## Fixed conditions

- 31 atoms, identical ordered near/far coordinates and cell across all corners.
- QE 7.3.1, 16 MPI processes, PBE, scalar-relativistic PSlibrary 1.0.0 PAW
  pseudopotentials, explicitly selected zero-damping two-body D3 branch.
- 60/480 Ry wavefunction/density cutoffs, 197 bands, nonmagnetic calculation.
- Strict SCF residual criterion: 1e-10 Ry. This is not a convergence proof
  for the k grid, smearing, basis cutoff, or supercell size.
- New job limits: two submissions total, each 16 CPUs / 64 GiB / zero GPUs,
  90-minute scheduler walltime, 89-minute wrapper, zero automatic retries.
- Near/far call timeouts are 3850/1250 seconds; solver `max_seconds` values
  are 3750/1150 seconds. A failed first call blocks the second call.

The new strict parser rejects SCF residuals above the declared 1e-10 Ry.
The old general parser permits up to 1e-8 Ry; historical outputs are therefore
rechecked explicitly against 1e-10 Ry, rather than trusted from acceptance
flags alone. The already archived P21/P25 outputs meet the stricter criterion.

## Review rules

For each of the four matrix edges, compare:

1. Change in the paired finite-smearing energy F: at most 2 meV in magnitude.
2. Maximum matched force-component change: at most 0.005 eV/angstrom for
   each geometry.

Both criteria must pass for an edge. Failed or incomplete pairs cannot pass.
Even all local edges passing would not establish independent model accuracy,
zero-temperature convergence, infinite-cell binding energy, or an alloy phase
diagram. These two geometries are reused, not new independent holdout samples.

`F`, internal `E`, and the printed `-TS` correction are retained separately.
The paired quantity is **not** the earlier four-state solute–vacancy binding
energy. Atom count, reference definition, and constraints differ.

## Reproduce analysis

Synthetic software tests (not physics calculations):

```bash
python -m unittest discover -s experiments/agau_reference_joint_grid -p 'test_*.py' -v
```

Given complete raw archive directories containing `request.json`,
`results.json`, and `tasks/<name>/pw.in` plus `pw.out`:

```bash
python experiments/agau_reference_joint_grid/analyze.py +  --p21 P21_ARCHIVE --p25 P25_ARCHIVE --p27 P27_ARCHIVE --p28 P28_ARCHIVE +  --output REVIEW_DIRECTORY
python experiments/agau_reference_joint_grid/render.py +  REVIEW_DIRECTORY/verified_matrix.json REVIEW_DIRECTORY
```

The analyzer verifies byte hashes, atom order and physical-input identity,
raw 16-MPI evidence, strict SCF convergence, energy conventions and finite
31×3 force arrays before calculating the comparisons. Raw archive locations
are supplied by the operator, not embedded private paths. Model weights and
pseudopotential files are not redistributed in this experiment directory.

No new model training is part of this diagnostic. This is a scope decision
for these two jobs, not a permanent prohibition on training experiments.
