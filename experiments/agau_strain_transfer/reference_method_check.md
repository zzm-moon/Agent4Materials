# Reference-method check — 28 December 2026

## Primary-source facts

The checked source is the explicitly versioned [Ag–Au paper, arXiv v1,
Methods II.1–II.2](https://arxiv.org/html/2108.06232v1), not an assertion about
the latest manuscript. Its labeling method uses VASP, PBE/PAW, 650 eV cutoff,
0.1 Å⁻¹ k-point spacing and a 1e-6 eV energy criterion. It distinguishes
DP-PBE from a transferred DP-PBE-D3 model. In the described transfer procedure,
the embedding network and fitting-network hidden layers are frozen and the
output layer is trained.

## What this establishes for our pilot

The current QE/PSlibrary reference is not an exact replay of those VASP
labels. Matching the functional name or increasing cutoff alone cannot
establish equivalence of pseudopotentials and energy conventions.

The paper does **not by itself map our downloaded binary hash to a specific
checkpoint**. The precise training branch and exported energy convention
remain unresolved. An initial attempt used an uppercase README filename on
the moving main branch and failed. Following the existing provenance to the
correct lowercase filename at the frozen commit succeeded. This was a source
lookup error, not evidence that a model card was absent.
Existing model provenance is retained in
[`sources.json`](../20261203/sources.json).

## Frozen official cards checked

- [Model card](https://github.com/deepmodeling/AIS-Square/blob/7ceb258d3c8dc40ae8eb3b342541b468703caf15/models/AgAu-nanoalloy-model/readme.md):
  describes a smooth DP model with a 6 Å cutoff and a DP-PBE training procedure,
  plus a brief transfer-learning section; it does not bind our binary digest
  to one of the paper's checkpoints.
- [Dataset card](https://github.com/deepmodeling/AIS-Square/blob/7ceb258d3c8dc40ae8eb3b342541b468703caf15/datasets/AgAu-nanoalloy/readme.md):
  describes VASP labels, while the directory listing includes AgAuD3 and AuD3.
  Its initial sampling already includes perturbed coordinates and cell vectors.
  Our small strains therefore cannot be advertised as a new type of
  out-of-distribution input solely because this project generated them now.

Neither card proves training membership for our exact vacancy structures or
resolves the mismatch between the generic PBE description and D3-labeled
archive directories. Retain that uncertainty rather than infer a checkpoint
from a folder name.

## Decision

Describe current differences as **MLIP versus this QE reference**, not pure
model error relative to identical training physics. Do not automatically
fine-tune the frozen graph: a documented training checkpoint and appropriate
labels are prerequisites, and this round launches no training.
