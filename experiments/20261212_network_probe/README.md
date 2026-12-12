# 2026-12-12 HPC access probe

This is an execution-access record, not a materials result.

## Observed state

- From the current local execution environment, `Tianhe-HPC4` at `192.168.4.10:22` timed out with a bounded SSH probe.
- `Tianhe-HPC6` at `192.168.7.10:22` also timed out with a bounded SSH probe.
- The local PATH has no `pw.x`, `mpirun`, or `mpicc`.
- No scheduler submission was made in this probe, and no QE energy, force, relaxation, or MLIP accuracy result is inferred.

## Frozen next action

When SSH access is reachable again, run exactly one 8-rank MPI smoke test before any new QE calculation:

- 1 submission, 0 automatic retries
- 8 MPI ranks, 4 GiB, 0 GPU
- 300 s scheduler walltime
- require non-MPI hostname launch, `MPI_Init`, `MPI_Allreduce` sum 36, all eight `MPI_Finalize` lines, and exit code 0
- stop at the first failure; do not switch launchers or PMI settings in the same attempt

Only after this diagnostic succeeds should the next fixed-MPI Ag–Au k-point calculation be submitted. This boundary prevents an execution failure from being presented as a physical or numerical result.
