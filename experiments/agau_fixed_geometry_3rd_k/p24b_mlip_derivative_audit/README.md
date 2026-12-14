# P24b: MLIP derivative and symmetry audit

## Question

Does the existing Ag–Au Deep Potential produce internally consistent energies, forces, and virials under basic transformations and finite-difference checks?

This is a **model-interface and numerical-consistency audit**. It is not DFT validation, transferability testing, relaxation validation, or accuracy certification.

## Method

- Deterministic 32-atom equiatomic Ag₁₆Au₁₆ periodic cell.
- fcc lattice parameter `4.15 Å`, two repeats, Gaussian displacement `σ=0.025 Å`, fixed seed `20261215`.
- 18 model evaluations, at most 24 allowed; two CPU cores, 4 GiB, no GPU; walltime 900 s; no automatic retries.
- Translation, atom/type permutation, and rigid rotation checks compare energy, forces, and virials.
- Six force finite differences use a `1e-4 Å` displacement; one `xx` strain derivative checks the virial convention.

## Results

All 11 checks passed the frozen limits. The largest observed errors were:

| Check family | Maximum error | Limit |
|---|---:|---:|
| Symmetry/invariance | `8.53e-14` (virial) | `1e-7` |
| Force finite difference | `5.59e-9 eV/Å` | `1e-4 eV/Å` |
| Virial energy derivative | `6.17e-6 eV` | `1e-4 eV` |

The worker output and an independent offline recalculation from `samples.json` agree within floating-point rounding. The earlier P24 attempt failed before inference because its request/evidence integrity checks were not satisfied; P24b is the repaired, separate attempt and the failed record is intentionally retained in the private archive.

## Interpretation

The model API is numerically self-consistent for this one deterministic mixed cell. That does **not** show that the model is accurate for Ag–Au, stable during relaxation, or reliable outside its training domain. DFT-labelled holdouts and broader structure/temperature coverage remain necessary.

## Reuse and limits

The published request replaces a private model path with `MODEL_PATH_REQUIRED`; it is not byte-identical to the frozen server request. The original request hash is in the execution receipt. For reruns, recreate a `source/` directory with the two archived Python files, use a separate nonexisting `output/` directory, supply the verified model path, and submit a bounded server job in the documented legacy environment. Only six force components and the xx strain derivative were checked at one finite-difference step: this is not a full Hessian, full strain tensor or step-size-convergence test.
