"""Read-only failure classification; not a replacement for scientific validation.

A missing PWSCF banner does not prove which executable crashed.
No function in this module submits, retries, executes MPI, or rewrites evidence.
"""
import math
import re


def classify_launch(stdout, stderr, returncode):
    if type(returncode) is not int:
        raise ValueError("returncode must be an integer")
    observed_text = stdout + "\n" + stderr
    banner = bool(re.search(r"Program\s+PWSCF", observed_text, re.IGNORECASE))
    scf = bool(re.search(r"!\s+total energy\s*=", observed_text, re.IGNORECASE))
    hydra = bool(re.search(r"mpiexec|hydra|wait_proxies_to_terminate", stderr, re.IGNORECASE))
    segfault = bool(re.search(r"segmentation fault|signal\s+11|status\s+139", stderr, re.IGNORECASE))
    if returncode == 0:
        phase = "EXIT_ZERO_REQUIRES_SCIENTIFIC_VALIDATION"
    elif returncode == 124:
        phase = "EXTERNAL_TIMEOUT"
    elif banner or scf:
        phase = "QE_OUTPUT_OBSERVED_FAILURE_PHASE_UNRESOLVED"
    elif hydra and segfault:
        phase = "MPI_LAUNCH_FAILURE_NO_QE_BANNER_OBSERVED"
    else:
        phase = "UNRESOLVED_FAILURE_NO_QE_BANNER_OBSERVED"
    return {"phase": phase, "returncode": returncode,
            "qe_banner_observed": banner, "scf_energy_observed": scf,
            "hydra_error_observed": hydra, "segfault_observed": segfault,
            "root_cause": "NOT_PROVEN", "crashing_executable": None,
            "scientific_success_inferred": False}


def summarize_receipt(receipt, expected_count):
    if type(expected_count) is not int or expected_count < 1:
        raise ValueError("expected_count must be positive integer")
    if not isinstance(receipt, dict):
        raise ValueError("receipt must be a mapping")
    rows = receipt.get("results", [])
    if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
        raise ValueError("results must be a list of records")
    names = [r.get("name") for r in rows]
    if len(rows) > expected_count or any(not isinstance(n, str) or not n for n in names) or len(set(names)) != len(names):
        raise ValueError("ambiguous or excessive task records")
    def accepted_scf(r):
        e = r.get("energy_ev")
        return (r.get("accepted") is True and r.get("status") == "ACCEPTED_SCF"
                and r.get("dry_run") is False and type(r.get("process_returncode")) is int and r.get("process_returncode") == 0
                and type(e) in (int, float) and math.isfinite(e))
    n_scf = sum(accepted_scf(r) for r in rows)
    n_init = sum(r.get("accepted") is True and r.get("status") == "ACCEPTED_INITIALIZATION"
                 and r.get("dry_run") is True and type(r.get("process_returncode")) is int and r.get("process_returncode") == 0 for r in rows)
    if len(rows) != expected_count:
        scientific = "INCOMPLETE_TASK_RECORDS"
    elif n_scf == expected_count:
        scientific = "ALL_SCF_ACCEPTED_RECORDED_NOT_INDEPENDENTLY_REVALIDATED"
    elif n_scf+n_init == expected_count:
        scientific = "INCLUDES_INITIALIZATION_NOT_ALL_SCF"
    else:
        scientific = "REJECTED_OR_NOT_EXECUTED"
    return {"original_runner_status": receipt.get("status"), "expected_tasks": expected_count,
            "recorded_tasks": len(rows), "accepted_scf_record_count": n_scf,
            "accepted_initialization_record_count": n_init,
            "scientific_status": scientific, "convergence_limit_proven": False,
            "independent_model_accuracy_proven": False}
