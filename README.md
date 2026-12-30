# Agent4Materials

**Bounded, evidence-aware workflows for reproducible materials simulations.**

Agent4Materials is an open research prototype for organizing machine-learning-potential (MLIP) and first-principles calculations into small, auditable stages. The project starts with simple systems and asks a deliberately narrow question at each stage: **is the current evidence strong enough to justify the next calculation?**

The repository is intended for readers who want to inspect the workflow, reproduce the published checks, or adapt the task-card and review pattern to another material system.

## What this project does

The workflow separates four concerns that are often mixed together in exploratory materials projects:

1. **Task definition** — freeze the system, scientific question, resource budget, and stopping conditions.
2. **Preparation** — validate the request and record the model, source, and numerical protocol.
3. **Bounded execution** — run a narrowly scoped worker without implicit retries or automatic escalation.
4. **Evidence review** — check identities, outputs, numerical conditions, and failure states before recommending the next stage.

```text
task card
    ↓
prepare and freeze inputs
    ↓
bounded MLIP or DFT execution
    ↓
review outputs and evidence
    ↓
advance, stop, or diagnose
```

This diagram describes the research workflow, not a unified execution API. The implemented `prepare/run/review` CLI is currently restricted to the fixed Cu stage-0 protocol. Ag–Au MLIP and DFT experiments use separate study scripts; they are not automatically launched by this CLI.

The “agent” in this repository currently means an evidence-aware workflow layer. It is **not** a claim that an autonomous agent has already outperformed a script, and it does not train a new foundation model.

## Current results

Latest calculation snapshot: **December 28, 2026** (Asia/Shanghai).
The [Ag–Au deformation pilot](experiments/agau_strain_transfer/results_20261228/README.md)
moves beyond changing numerical settings on unchanged atoms: it evaluates
six new candidate geometries with a pretrained potential and obtains two new
DFT references for ±1% uniform linear strain. Both methods predict higher
energies at these two endpoints, but the MLIP − QE energy-change differences
are **−54.280 / +32.800 meV per 31-atom cell**, and force-component RMSEs are
**0.024806 / 0.019051 eV/Å**. These are comparisons to the specified QE method,
not an accuracy certification against identical training physics.

See the [illustrated explanation](experiments/agau_strain_transfer/results_20261228/report.html),
[method and source check](experiments/agau_strain_transfer/reference_method_check.md),
and [beginner-oriented validation SOP](docs/reference-validation-learning-sop.md).
The earlier [joint diagnostic](experiments/agau_reference_joint_grid/README.md)
retains its failed edges. A subsequently collected k8 reference passes one
local check; full convergence remains open.

The [December 30 literature and archived-result review](experiments/agau_literature_decision/README.md)
checks what prior Ag–Au research already establishes and reanalyzes the strain
response without new simulations. It retains unresolved checkpoint identity
and reference-method differences, and distinguishes the proposed next test
from completed calculations. Full papers and model weights are not redistributed.

| Study | Status | What is supported by the public evidence |
|---|---|---|
| **fcc Cu MLIP** | Partial reproduction and finite-property validation | Inference with one public pretrained Cu potential; fcc relaxation, energy–volume behavior, vacancy calculations, local relaxation, and finite-strain elastic calculations are documented. |
| **Ag–Au binary pilot** | Reference diagnostics plus two new strained-geometry labels | Local reference checks and same-geometry MLIP/QE energy-and-force comparisons are documented; absolute-force differences persist, and global convergence and independent accuracy are not established. |
| **Agent comparison benchmark** | Not completed | No frozen benchmark has yet established an advantage over a conventional script or manual workflow. |
| **Full DP-GEN/DFT training reproduction** | Not completed | The repository does not reproduce the complete sampling, labeling, multi-model training, and active-learning pipeline. |

### Cu MLIP

The Cu study reproduces selected properties from a public pretrained model rather than retraining the model. The documented checks include:

- fcc equilibrium structure and energy–volume behavior;
- single-vacancy formation energy and local relaxation;
- finite-strain elastic constants;
- force, virial, periodic-boundary, neighbor-grid, symmetry, and multi-frame consistency checks.

Five-stage replay and five saved property-reference checks passed. These references come from earlier calculations with the same model, not an independent test set.

The strict array audit is **103/104**, with one failure intentionally retained. The failed item is the zero-pressure virial comparison for the 500-atom reference cell; its threshold was not relaxed. This is a numerical and protocol audit, not an independent proof of generalization accuracy.

Start with [`cu-mlip/README.md`](cu-mlip/README.md) for the scientific setup, reported values, model provenance, figures, and limitations. The detailed report is [`cu-mlip/10_Cu势函数复现结果与问题闭环_20261202.md`](cu-mlip/10_Cu势函数复现结果与问题闭环_20261202.md).

![Cu energy-volume, vacancy, and boundary-condition results](cu-mlip/results_20261202/cu_results_overview.png)

### Ag–Au binary reference study

The subsequent [k=6 diagnostic](experiments/agau_fixed_geometry_3rd_k/p21/README.md) completed, but the pair-energy change from k=5 was **9.757187 meV**, above the frozen 2 meV target. A [two-geometry MLIP probe](experiments/agau_fixed_geometry_3rd_k/p22_mlip_reference_probe/README.md) gave a pair-energy difference of **27.629172 meV**, versus the finite-smearing DFT value of **34.612747 meV**. These reused structures are not an independent holdout, and agreement with an unconverged reference does not certify model accuracy. No new model was trained.


The Ag–Au work is intentionally smaller than a materials-discovery campaign. The four-corner reference study keeps each 31-atom Ag₃₀Au₁ near/far geometry fixed while varying k-point sampling and electronic smearing. Grid refinement at 0.02 Ry changes the pair energy by **−3.023865 meV**, exceeding the local **2 meV** target. At 0.01 Ry the energy change passes, but the near-geometry maximum force-component change is **0.005679567 eV/Å**, above **0.005 eV/Å**. Both smearing edges pass locally. These are separate numerical-sensitivity tests: passing force changes do not compensate for failed energy changes, or vice versa.

The subsequent k7→k8 edge at 0.01 Ry changes the pair F by −1.474041 meV and
the largest near/far force components by 0.001779/0.000677 eV/Å. It passes the
same local criteria without erasing the failed coarser-grid edges. The new
strain study then compares actual geometric responses under this provisional
reference protocol. Its force-change RMSEs (0.003235/0.003158 eV/Å) are smaller
than its absolute-force errors; both remain visible rather than reporting
only the better-looking metric.

These results are **not** a binary-material accuracy certification, a global
convergence proof, or complete alloy validation. The new cases are related
perturbations; training-data exclusion is unresolved. Start with the
[deformation pilot](experiments/agau_strain_transfer/README.md); earlier stages
remain in [`experiments/agau_fixed_geometry_3rd_k/README.md`](experiments/agau_fixed_geometry_3rd_k/README.md).

## Reproduce the public checks

The package requires Python 3.11 or newer and has no mandatory third-party Python dependencies for the task-card workflow.

```powershell
git clone https://github.com/zzm-moon/Agent4Materials.git
cd Agent4Materials
$env:PYTHONPATH = "src"
python -B -m agent4materials.workflow examples/cu_static_elastic.json `
  --mode prepare `
  --output outputs/cu-static-elastic-prepared
```

The command above only validates and prepares a frozen request, writing `request.json` and `record.json`; it does not evaluate the potential. Every invocation requires a new output directory. A real Cu MLIP run requires an externally supplied, audited legacy DeePMD runtime and model file:

```powershell
python -B -m agent4materials.workflow examples/cu_static_elastic.json `
  --mode run `
  --python "PATH_TO_LEGACY_PYTHON" `
  --model "PATH_TO_AUDITED_MODEL.pb" `
  --output outputs/cu-static-elastic-run
```

Replace the quoted placeholders with existing absolute paths. The documented Cu calculation environment used Python 3.9.7 and DeePMD-kit 2.1.0, separate from the Python 3.11+ orchestration environment. Scientific-worker dependencies and model preparation are described in the [Cu study](cu-mlip/README.md); the commands above do not install them.

To review an existing run offline, retain its original request and calculation outputs:

```powershell
python -B -m agent4materials.workflow outputs/cu-static-elastic-run/request.json --mode review --result outputs/cu-static-elastic-run/calculation/result.json --output outputs/cu-static-elastic-review
```

Model weights, pseudopotentials, cluster credentials, and private raw job logs are excluded from the publication. The provenance and third-party boundaries are documented in [`cu-mlip/reproduction/THIRD_PARTY.md`](cu-mlip/reproduction/THIRD_PARTY.md).

To run the public validation suite for the latest Ag–Au study:

```powershell
python -B -m unittest discover `
  -s experiments/agau_strain_transfer `
  -p "test_*.py" `
  -v
```

The tests validate software behavior, parsing, analysis, and evidence handling. A passing software test is not equivalent to a successful DFT calculation or a materials-accuracy result.

## Repository map

```text
src/agent4materials/                  Task cards, bounded workflow, and review logic
examples/                            Public task-card examples
cu-mlip/                             Cu model reproduction and scientific report
binary-mlip/                         Binary-MLIP interfaces and small-study scaffolding
dft-reference/                       Reference-calculation utilities and contracts
experiments/                         Reproducible study records, tests, and evidence
docs/approach.md                     Why the workflow advances one difficulty at a time
docs/scope.md                        Current scope and explicit non-goals
docs/work-review/README.md           Itemized public work review with evidence boundaries
```

The detailed experiment directories retain failure records and intermediate decisions. The root README intentionally summarizes those records instead of presenting a personal execution diary.

## Evidence and reproducibility policy

Each public result should make it possible to distinguish:

- **verified** — supported by a current public file, test, hash, or numerical result;
- **executed** — a calculation or software action actually ran;
- **planned** — a proposed next step that has not produced evidence;
- **not established** — a claim for which the available data are insufficient.

The project keeps these categories separate because a completed job can still produce a numerically unconverged reference, and a passing software test can still say nothing about an MLIP's independent physical accuracy.

For the 47-item illustrated work-review snapshot through the earlier paired-reference stage (P19), see [`docs/work-review/README.md`](docs/work-review/README.md). Later studies, including the December 28 deformation pilot, are linked above; the original 47-item HTML is a historical snapshot, not a complete current index. Most detailed study reports are in Chinese. For reusable procedures, see [`docs/reference-validation-learning-sop.md`](docs/reference-validation-learning-sop.md), [`docs/mlip-reference-sop.md`](docs/mlip-reference-sop.md), and [`docs/scf-timeout-recovery-sop.md`](docs/scf-timeout-recovery-sop.md).

## Known limitations and next steps

The latest bounded results are recorded in the Ag–Au study:

- [December 28 deformation pilot](experiments/agau_strain_transfer/results_20261228/README.md): two new strict DFT labels, eight model evaluations and retained absolute/response-force differences. Next proposed label: a fixed-cell Au displacement to distinguish local response from uniform volume response. It is not yet a DFT result.
- [P25 k=7 reference check](experiments/agau_fixed_geometry_3rd_k/p25/README.md) reduced the fixed-geometry pair-energy change to 3.023865 meV, but did not pass the frozen 2 meV target.
- [P24b MLIP derivative audit](experiments/agau_fixed_geometry_3rd_k/p24b_mlip_derivative_audit/README.md) passed all 11 internal numerical checks on one deterministic mixed cell; this is not an accuracy result.
- [P26 HPC6 compatibility probe](experiments/agau_fixed_geometry_3rd_k/p26_hpc6_compatibility_probe/README.md) loaded the model with DeepMD-kit 3.2.0, but the worker ran on CPU despite a queue-required GPU allocation, so GPU validation remains open.

The following are intentionally open:

- reproduce a complete DP-GEN-style sampling, DFT labeling, and multi-model training loop;
- establish independent holdout accuracy for the public Cu potential and future binary models;
- define and run a fair script-versus-agent benchmark with frozen tasks, cost accounting, and failure rules;
- improve the numerical reference protocol before treating the Ag–Au study as a materials conclusion;
- extend the workflow to additional binary systems only after the current evidence gates are satisfied.

Increasing the number of elements, temperatures, or supercell sizes is not treated as progress by itself. The intended next step is the smallest experiment that resolves the current uncertainty.

## Attribution and license

The source code in this repository is released under the [MIT License](LICENSE). Upstream model, software, and data provenance are listed separately in the relevant study documentation; see [`cu-mlip/reproduction/THIRD_PARTY.md`](cu-mlip/reproduction/THIRD_PARTY.md) before reusing the Cu model or its outputs.

If you use this repository, please cite the repository version and the upstream model or software sources used for the specific calculation. The repository is a research prototype, and its documented limitations are part of the intended record.
