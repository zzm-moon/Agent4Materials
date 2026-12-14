# P23: bounded MLIP perturbation probe

Status: **executed on HPC4; finite-output and atomic-decomposition checks passed**.

P23 evaluated two deterministic perturbations derived from the already-used P21 Ag₃₀Au₁ near/far geometries with the audited converted Ag–Au DeepMD graph. The model, the explicit `[Ag, Au]` type map, and the source code were SHA-256 checked before execution. The task used one HPC4 submission (job `4097723`), 2 CPU cores, 4 GiB, no GPU, a 15-minute scheduler limit, no automatic retry, and two model evaluations.

## Results

| Evaluation | Energy (eV) | Maximum force norm (eV/Å) | Pressure (GPa) | Atomic-energy sum error (eV) | Atomic-virial sum error (eV) |
|---|---:|---:|---:|---:|---:|
| P23 near perturbed | -99.13322095335009 | 0.22482129385838545 | -1.0549533162418319 | 1.42×10⁻¹⁴ | 3.55×10⁻¹⁵ |
| P23 far perturbed | -99.10756513169648 | 0.14752114852720144 | -1.0384464241556763 | 0 | 4.44×10⁻¹⁵ |

The two evaluations returned finite energy, force, and virial outputs. The atomic energy and virial decompositions reproduced their corresponding total outputs within the frozen tolerances. The reported pair-energy difference for these **perturbed** geometries is 25.655822 meV, but it is not comparable to the P21 DFT pair difference because P23 changed the geometries and has no DFT labels for the perturbed structures.

## Interpretation and limitations

- This is a **model-execution and output-contract probe**, not a DFT comparison or accuracy certificate.
- It does not establish that the model is transferable to new structures, that the forces are accurate, or that a relaxation would be physically valid.
- It does not train or modify the model.
- The stored worker intentionally keeps summary values rather than complete force/virial arrays; a derivative audit is therefore a separate task (P24b).

## Evidence

- [`results.json`](results.json)
- [`evaluations.jsonl`](evaluations.jsonl)
- [`geometries.json`](geometries.json)
- P23 private server receipt and full logs are retained outside this public repository.
