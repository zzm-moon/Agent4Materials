# Ag–Au local deformation pilot

[December 28 results](results_20261228/README.md) ·
[Illustrated Chinese report](results_20261228/report.html).
Two new DFT labels and eight MLIP evaluations completed on the server.
No training or Git publication was performed in this round.

## Scientific question

Does a frozen pretrained Ag–Au potential reproduce the energy and atomic-force
response to small deformations of an existing Ag30Au1 vacancy/solute cell?
This is a deliberately small **new-geometry comparison**, not a training run,
a full DP-GEN reproduction, or an independent statistical benchmark.

Start with the [illustrated Chinese report](results_20261228/report.html) for
the actual outcome, including missing or rejected DFT labels. The
[machine-readable comparison](results_20261228/comparison.json) is the
numerical source for the report; the existence of this README alone does not
assert that a pending calculation completed.

## Experimental design

Two existing, ordered 31-atom geometries place one Au atom near to or far from
an Ag vacancy. All atomic coordinates and the cell are frozen in
[`frozen_geometries.json`](frozen_geometries.json). The baseline geometry is
not an ideal, unrelaxed lattice: its atoms already have local displacements.

Six candidates are generated deterministically:

| Parent | Change | Newly selected DFT? |
|---|---|---|
| Far Au | Scale cell and coordinates by 0.99 | Yes |
| Far Au | Scale cell and coordinates by 1.01 | Yes |
| Far Au | Move only Au by +0.03 Å along x | No |
| Near Au | Scale cell and coordinates by 0.99 | No |
| Near Au | Scale cell and coordinates by 1.01 | No |
| Near Au | Move only Au by +0.03 Å along x | No |

The two symmetric far-cell strains were selected **before** new predictions
or labels, for interpretability and lower historical reference cost. Linear
strain ±1% changes volume by −2.9701%/+3.0301%. There is no relaxation in
these evaluations. The eight MLIP frames include both reused baselines.
Related perturbations are not independent structures, and exclusion from the
original model training data is not established.

## Methods and comparison

- MLIP: a converted legacy pretrained Ag–Au Deep Potential; type map
  `[Ag, Au]`; SHA-256
  `fd2df743fbde3d0d9c66c88cbcb7f3fce203224650eaf38534e3f8c3cb9c63e1`.
  DeepMD 2.1.0 CPU inference, no changed weights. Checkpoint-to-paper mapping,
  full training membership and weight redistribution permission remain open.
- Reference: QE 7.3.1, PBE plus explicitly selected zero-damping two-body D3,
  scalar-relativistic PAW PSlibrary pseudopotentials, 60/480 Ry cutoffs,
  unshifted 8×8×8 k grid, MV smearing 0.01 Ry, 197 bands, nonmagnetic,
  16 MPI processes, strict 1e-10 Ry SCF criterion.
- New reference conditions match the reused P29 far baseline except geometry
  and execution time limits. This QE protocol is not demonstrated identical
  to the pretrained potential's original VASP labels.
  The [versioned primary-source method check](reference_method_check.md)
  records the known differences and unresolved checkpoint identity.
- Each method first subtracts its **own** undeformed far-cell energy. Only
  those shifts are compared; absolute MLIP and QE energy zeros are not mixed.
  QE F and internal E shifts are reported separately without choosing the
  better-agreeing convention after seeing results.
- Force comparison uses all ordered 31×3 components, RMSE, maximum component
  and vector errors, and Au error. Force-response RMSE separately compares
  changes from each method's baseline; a small response error does not erase
  a large absolute-force bias.
- Previous 2 meV / 0.005 eV/Å targets concern **reference-setting sensitivity**,
  not model accuracy. This pilot has no post-hoc model acceptance threshold.

## Execution boundaries

The December 28 round permits exactly two new scheduler submissions and no
automatic calculation retries:

| Worker | CPU / RAM / GPU | Slurm walltime | Additional limits |
|---|---|---|---|
| P30, two QE single points | 16 / 64 GiB / 0 | 90 min | wrapper 5340 s; each call 2500 s; QE 2400 s |
| P31, eight MLIP evaluations | 2 / 4 GiB / 0 | 15 min | wrapper 840 s; internal 600 s; 8 evaluations |

The maximum allocation is 24.5 CPU-hours, not a measured utilization or
financial cost. Calculations and inference run on the server, not locally.
The P29 reference job predates this round; collecting and reparsing its
output does not count as a newly performed DFT calculation.

A copied executable path contained `bin/bin/pw.x`. Preflight stopped before
submission. The actual `bin/pw.x` matched the frozen executable hash, so only
this round's path was corrected. Original failure and corrected configuration
identities are preserved in the execution receipt. There was no solver retry.
The local analysis version of `protocol.py` later adds reporting metrics; it
does not replace the hash-locked source snapshot used by the completed worker.

## Reproduce analysis without launching jobs

From the repository root, using already collected, checksum-verified archives:

```powershell
python experiments/agau_strain_transfer/compare.py --qe <P30_ARCHIVE_DIR> --mlip <P31_ARCHIVE_DIR> --baseline <P29_ARCHIVE_DIR> --output <NEW_OUTPUT_DIR>
```

The loader validates files, request/source/model identity, exact ordered
geometries, unchanged physics settings, MPI/version evidence, final SCF
criteria, energy convention and force shape. It refuses to overwrite the
output directory. Rejected or unexecuted tasks remain explicitly unlabelled.
The original cluster archives are not implied to be in this repository;
reported snapshots support the arithmetic replay, not a new solver run.

To regenerate the saved report (no MLIP or DFT evaluations):

```powershell
python experiments/agau_strain_transfer/render.py experiments/agau_strain_transfer/results_20261228
python -B -m unittest discover -s experiments/agau_strain_transfer -p "test_*.py" -v
```

`execution_receipt.json` supplies actual scheduler/collection provenance to
the renderer; never fabricate that receipt for a fresh calculation. Synthetic
fixtures test software guards only. Saved-evidence tests recompute the
reported arithmetic from the provided snapshots, not from new calculations.

## What this does not establish

No complete cutoff/k-grid/smearing-limit/supercell convergence; no independent
holdout certification; no proof of training-data exclusion; no four-state
vacancy–solute binding energy; no diffusion barrier or phase diagram; no new
model training; no autonomous-agent benchmark. A successful small comparison
is a basis for deciding the next discriminating calculation, not for claiming
the entire Ag–Au materials problem is solved.
