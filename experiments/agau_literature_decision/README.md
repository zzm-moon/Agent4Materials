# Ag–Au: literature-backed decision and archived-result analysis

Date: 2026-12-30 (Asia/Shanghai). This round runs local arithmetic and tests only: no new MLIP inference, DFT jobs, or training.

- [Readable Chinese report](report.html): what prior work establishes, what our results add, and the next bounded experiment.
- [Computed results](analysis.json): exact finite-step odd/even decomposition, model endpoint fingerprint, unlabelled local-displacement pilot, and six input SHA256 receipts.
- [Source ledger](sources.json): access levels and claim boundaries. Full papers and model weights are not redistributed.
- [Verification record](validation.json): test and structural HTML checks; not browser rendering QA.

Run from the repository root:

```console
python -m unittest discover -s experiments/agau_literature_decision -p test_analyze.py -v
python experiments/agau_literature_decision/analyze.py --output /path/to/a/new/analysis.json
```

The output path must not already exist. The analysis uses archived inputs from `agau_strain_transfer` and `20261203`. Model hashes are checked against historical metadata, not freshly loaded binary bytes.

## Decision

The original Ag–Au paper already evaluates point defects; repeating a vacancy calculation is not a new contribution. Current strain discrepancies motivate a small local-restoring-force test rather than immediate retraining or claims of universal model softening. Exact checkpoint-to-paper identity, independent reference convergence, and any publication novelty remain unresolved. The proposed next server budget is a proposal, not a submission receipt.
