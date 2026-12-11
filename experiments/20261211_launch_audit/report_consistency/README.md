# Selected report-consistency audit

This directory records a manifest-driven, read-only audit of selected claims in
the current public and private handoff reports. It is deliberately narrower
than a natural-language fact checker and does not execute QE, MPI, a scheduler,
or a model.

## Latest local rerun

- Public manifest: `report_consistency_manifest.json`
- Public receipt: `../../../../work/20261211_pair_completion/report_consistency/public_audit_20261211_rerun.json`
- Private manifest: `../../../../work/20261211_pair_completion/report_consistency/private_manifest.json`
- Private receipt: `../../../../work/20261211_pair_completion/report_consistency/private_audit_20261211_rerun.json`
- Public result: `PASS_SELECTED_CLAIMS`, 72 checks, 0 failed checks.
- Private result: `PASS_SELECTED_CLAIMS`, 91 checks, 0 failed checks.

Both receipts retain `new_computations=0` and
`scientific_accuracy_accepted=false`. A pass means only that the configured
facts, selected text scopes, hashes, and conservative review rules agree with
the saved local snapshot. It does not prove the D14 root cause, repair MPI,
authenticate private logs, establish DFT convergence, or validate Cu/Ag-Au
model accuracy.

## Rules and limitations

The auditor rejects duplicate or non-finite JSON, strict-type mismatches,
missing pointers, missing or ambiguous report scopes, path escapes, changed
inputs during reading, and contradictory integer claims. `review_literal`
rules intentionally flag possible overclaims even when the phrase occurs in a
quotation or a warning. Every manifest is configuration, not independent
provenance; every receipt is a local snapshot and must be regenerated after
the audited reports change.

The historical `181/181` count remains a baseline receipt for the earlier
offline DFT-tool suite. The later `225/225` count includes the 44 new
report-consistency tests; it is a software-test count, not a count of new DFT
calculations and not a scientific accuracy score.