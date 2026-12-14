# P26: HPC6 runtime compatibility probe

## Question

Can the unchanged Ag–Au Deep Potential be loaded and evaluated with the stock DeepMD-kit 3.2.0 TensorFlow API on HPC6?

## Method

- One saved P23 near-perturbed 31-atom geometry.
- Same model bytes as the HPC4 probe; public model SHA-256: `fd2df743fbde3d0d9c66c88cbcb7f3fce203224650eaf38534e3f8c3cb9c63e1`.
- One evaluation, 2 CPU cores, 4 GiB, one accepted corrected submission, zero automatic retries, 600 s scheduler walltime.
- The queue required a GPU allocation, so the corrected Slurm request reserved one GPU. **The launch script explicitly set `CUDA_VISIBLE_DEVICES=-1`; the inference itself ran on CPU.** Therefore this is not a GPU validation.

## Results

- DeepMD-kit version: `3.2.0`.
- Status: finite energy, force and virial outputs.
- Energy: `-99.13322095334954 eV`.
- Compared with the archived HPC4 P23 result on the identical geometry and model, the energy difference is `5.54e-13 eV`; the maximum force norm difference is `2.0e-15 eV/Å`.
- The HPC4 record did not retain the full force array, so componentwise cross-runtime force equivalence is not claimed.

## Submission history and limitation

The first CPU-only submission was rejected by the HPC6 partition policy. A corrected request with one GPU allocation was accepted; because the worker disabled GPU visibility, the scientific inference remained CPU-only. This establishes a runtime/API compatibility point, not GPU performance or materials accuracy.

## Reuse

The copied worker is execution evidence, not a turnkey package. Use a dedicated server job, an existing compatible environment, and the exact model hash; do not run inference on a login node. Preserve the geometry/worker hashes and provide an external timeout. This CPU probe launched with `CUDA_VISIBLE_DEVICES=-1`.
