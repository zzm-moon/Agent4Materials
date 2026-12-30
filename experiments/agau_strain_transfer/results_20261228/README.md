# December 28 result: two new strained-geometry references

[Open the illustrated Chinese report](report.html).

This is an exploratory comparison, not retraining or independent validation.
The previous work mostly varied reference settings on unchanged structures.
This round changes the actual geometry and evaluates both the frozen MLIP and
the stated QE reference on exactly the same ordered atoms.

## Measured results

Each energy is a change from that method's own unstrained far baseline.
Units are meV per entire 31-atom cell, not per atom.

| Linear strain | MLIP Δenergy | QE ΔF | MLIP − QE ΔF | QE Δinternal E |
|---|---:|---:|---:|---:|
| −1% | 44.287906 | 98.568077 | −54.280171 | 96.112521 |
| +1% | 240.264559 | 207.464779 | +32.799780 | 210.356261 |

| Linear strain | Force-component RMSE (eV/Å) | Force-change RMSE (eV/Å) | Reference force-component RMS (eV/Å) |
|---|---:|---:|---:|
| −1% | 0.02480602 | 0.00323468 | 0.01118090 |
| +1% | 0.01905110 | 0.00315820 | 0.00808015 |

Both sampled endpoints are higher in energy than the baseline under both
methods. This does not establish an exact minimum or a bulk modulus.
Force-change agreement is better than absolute-force agreement: the far
baseline already has a component RMSE of 0.02176321 eV/Å. Subtracting baseline
forces helps diagnose response but does not remove the underlying bias.
No model-accuracy threshold was introduced after observing the data.

Differences here mean MLIP versus the specified QE reference. The reference
is not proven equivalent to the original model labels; see the
[method check](../reference_method_check.md). Changing F to internal E does
not eliminate the observed energy differences.

## What actually ran

- P30: two strict SCF single points, scheduler COMPLETED/0:0, 37m06s at 16 CPU.
- P31: eight model evaluations, scheduler COMPLETED/0:0, 3m35s at 2 CPU.
- Total new allocated CPU-time: 10.012778 CPU-hours; zero GPUs, zero solver retries.
- Six new candidate geometries; two new DFT-labeled geometries. Four candidates
  have MLIP predictions only. They are related perturbations, not an independent
  test set or verified exclusions from the original training data.
- P29 was an older completed job collected this round, not a new computation.
  Its k7→k8 local check passes, but coarser failed checks remain failed and
  this does not establish convergence of the strained cells.
- The copied executable path failed preflight before submission and was
  corrected after checking the executable hash. No training or Git push.

## Next discriminating experiment

Label the already frozen `Ag_far_au_shift` structure using the same reference:
move Au by +0.03 Å along x while keeping the cell fixed. This tests a localized,
symmetry-breaking response rather than uniform volume deformation. Compare
all 93 force components and energy changes, preserving the current baseline.
It requires a separate bounded execution budget and has not run as DFT.

Do not start training merely to reduce these two observed errors. First define
the target reference and acquire enough distinct configurations to separate
training, model selection and testing; these inspected pilot points cannot be
reused as blind validation.

## Reproducibility

`comparison.json` contains all reported values; `verified_labels.json`,
`verified_predictions.json` and `verified_baseline.json` retain the numerical
inputs used to recompute them. `execution_receipt.json` records archive hashes,
resources and historical/current accounting. Original cluster archives remain
in the private project directory, without redistributed weights or potentials.
Software tests replay arithmetic and data checks; they do not run DFT or prove
materials accuracy. See the [experiment instructions](../README.md).
