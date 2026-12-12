# P18 timeout diagnosis and P19 recovery outcome (2026-12-13)

## Verified P18 outcome

- Job `4085934` on HPC4 completed with Slurm state `FAILED`, batch exit `2:0`, elapsed `00:13:29`; this is a controlled runner rejection, not a scheduler crash.
- The first task, `Ag_near_k5_sigma001_scf`, launched QE successfully with QE `7.3.1`, 16 MPI ranks, and the expected executable hash.
- QE printed `JOB DONE.` and returned code `0`, but the bounded input cap `max_seconds=800` stopped the calculation before the required `1e-10 Ry` SCF criterion was reached. The last printed estimate was `4.0e-10 Ry`; the parser therefore rejected the task because the SCF result and complete force block were absent.
- The second task was `NOT_EXECUTED_GATE`, so P18 has no valid near/far pair energy and no `ΔF` result.
- P18 archive SHA-256: `f1fbee92af3bbefe05c2f450c57b09dbce2d67575bda4d6e05e434377d57971b`. Compact raw evidence is private under `work/20261212_QE_P18_k5_sigma001/verified_snapshot/`; no scratch directory was published.

## Interpretation

This failure is fixable as a resource-budget mismatch. It is not evidence that `5×5×5` QE is scientifically invalid, and it is not evidence of MPI failure. The cost is nonlinear: k-point refinement increased the near-case SCF work enough that the previous per-task cap became binding.

## P19 controlled recovery

P19 keeps the scientific inputs fixed and changes only the execution cap: near `max_seconds=1000`, timeout `1050 s`; far `max_seconds=650`, timeout `700 s`. The total remains within one 1800-second scheduler allocation, with 16 MPI ranks, 64 GiB, zero GPUs, one submission, and zero automatic retries.

P19 remains a local numerical sensitivity experiment. Even if both tasks pass, it cannot be called a converged DFT reference, a paper reproduction, or global MLIP validation.

## Transferable SOP rule

When a calculation prints a normal completion marker but lacks the requested accuracy and force block, distinguish solver-level controlled stopping from successful scientific acceptance. Preserve the raw output, identify the binding cap, revise only the declared execution budget, and rerun once under a new immutable attempt identity. Never accept the last printed energy as a converged value.

## Final outcome

P19 job `4086012` completed in 19m04s; two strict SCFs were accepted (near 847.370s, far 296.552s). Execution recovery succeeded. Scientific local sensitivity did not: ΔF changed by -39.956791 meV and near/far matched force-component changes were 0.021966222/0.015211162 eV/Å. No target was relaxed.

The verified P19 archive contains 22 files / 309981 bytes; SHA-256 `4f349e73583d2cca60dde3df6088a5103791f524ebef19256dcc07e24d99cc34`.

See [full result and next controlled experiment](agau_fixed_geometry_3rd_k/README.md) and [transferable SOP](../docs/scf-timeout-recovery-sop.md).

Operational correction: the remote `runs` directory existed. The earlier scp transfer error concerned an absent destination child and recursive SFTP canonicalization, not absence of the root. Explicit child-directory creation and individual-file transfers succeeded.

Status: P18 verified timeout failure; P19 execution/SCF success; k-grid sensitivity targets failed.
