# MPI probe bundle

This bundle is an operational gate, not a materials-science calculation.

Run it only from a Slurm compute allocation with `SLURM_SUBMIT_DIR` set. It deliberately uses the corrected submit-directory handling that avoids the earlier `/var/spool/slurm` working-directory failure.

The bundle performs one non-MPI hostname launch, compiles `mpi_smoke.c` with the site `mpicc`, then checks `MPI_Init`, `MPI_Allreduce` (expected sum 36), all eight `MPI_Finalize` lines, and zero exit status. It does not execute QE.

The request is frozen at one submission, zero automatic retries, eight tasks, 4 GiB, zero GPU, and 300 seconds walltime. Do not modify launcher or PMI settings within the same attempt.
