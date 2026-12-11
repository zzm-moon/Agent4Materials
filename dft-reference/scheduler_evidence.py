import re


TERMINAL_STATES = frozenset({
    "BOOT_FAIL", "CANCELLED", "COMPLETED", "DEADLINE", "FAILED", "NODE_FAIL",
    "OUT_OF_MEMORY", "PREEMPTED", "REVOKED", "TIMEOUT",
})


def require_terminal_snapshot(job_id, queue_text, accounting_text):
    if not isinstance(job_id, str) or not re.fullmatch(r"[0-9]+", job_id):
        raise ValueError("A verified numeric job ID is required")
    for line in queue_text.splitlines():
        fields = line.strip().split("|")
        if fields[0] == job_id:
            raise ValueError("The target job is still in the live queue")
    rows = [line.strip().split("|") for line in accounting_text.splitlines()
            if line.strip().split("|")[0] == job_id]
    if len(rows) != 1 or len(rows[0]) < 5:
        raise ValueError("Expected one complete parent-job accounting record")
    record = rows[0]
    state = record[1].split()[0] if record[1] else ""
    if state not in TERMINAL_STATES:
        raise ValueError("Accounting has not established a known terminal state")
    if not re.fullmatch(r"[0-9]+:[0-9]+", record[2]):
        raise ValueError("Invalid scheduler exit status")
    if not record[3].isdigit() or not record[4].isdigit():
        raise ValueError("Missing scheduler elapsed or CPU accounting")
    return {
        "state": state,
        "exit_code": record[2],
        "elapsed_seconds": int(record[3]),
        "allocated_cpus": int(record[4]),
        "not_in_live_queue": True,
        "scientific_success": False,
        "scope": "Terminal scheduling evidence only; inspect each scientific output separately",
    }
