# P19 recovery: P18 timeout diagnosis

This is a **new execution attempt**, not a replacement of P18 and not a new physical model.

- P18 used the same 31-atom Ag30Au1 fixed near/far geometries as P17, `5×5×5` k points, `sigma=0.01 Ry`, 16 MPI ranks, and strict SCF parsing.
- P18 near reached `estimated scf accuracy < 4.0e-10 Ry` after the 15th iteration but hit the input `max_seconds=800`; the strict `1e-10 Ry` gate was not met. P18 far was correctly not executed by the sequential failure gate.
- P19 changes only the execution caps: near `max_seconds=1000`, timeout `1050 s`; far `max_seconds=650`, timeout `700 s`. The scheduler budget remains `1800 s`, one submission, zero automatic retries, 16 MPI ranks, 64 GiB, zero GPUs.
- The target remains local sensitivity only: `|change in ΔF| <= 0.002 eV` and matched force-component change `<= 0.005 eV/Å`; passing would not certify the MLIP globally.
- If near still fails, stop. Do not silently relax the SCF threshold or use an unconverged energy.

Status: `P19_TWO_SCF_ACCEPTED`, paired decision `LOCAL_TARGETS_FAILED`.

Job `4086012` completed in `00:19:04` on 2026-12-13 Beijing time. Near/far accuracy estimates were `9.4e-11/6.3e-11 Ry`; both passed the frozen `1e-10 Ry` gate. ΔF=15.302187 meV, change from P17=-39.956791 meV. Matched force-component changes were 0.021966222/0.015211162 eV/Å (near/far); both failed the frozen 0.005 target.

See [full report](../README.md), [observations](observations.json), [analysis](pair_analysis.json), and [collection receipt](collection_receipt.json). Frozen request/provenance files retain their preparation-time state; do not regenerate them to record execution. P18 remains an archived failed attempt.
