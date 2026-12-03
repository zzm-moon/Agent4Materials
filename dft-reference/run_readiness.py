import json
import os
import pathlib
import subprocess
import time
from datetime import datetime, timezone

from qe_reference import digest, parse_output, write_json


def main():
    root = pathlib.Path.cwd()
    request = json.loads((root / "request.json").read_text())
    if len(request["tasks"]) > 6 or request["max_submissions"] != 1:
        raise ValueError("Unexpected task budget")
    receipt = root / "results.json"
    if receipt.exists():
        raise ValueError("Do not reuse a run directory")
    executable = os.environ["QE_EXECUTABLE"]
    expected_binary = os.environ["QE_EXPECTED_SHA256"]
    if digest(executable) != expected_binary:
        raise ValueError("Unverified executable")
    for entry in request["pseudopotentials"].values():
        if digest(root / "pseudos" / entry["file"]) != entry["sha256"]:
            raise ValueError("Unverified pseudopotential")
    records = []
    started = time.monotonic()
    smoke_ok = True
    for task in request["tasks"]:
        record = dict(task, started_utc=datetime.now(timezone.utc).isoformat())
        if time.monotonic() - started > 700 or (task["dry_run"] and not smoke_ok):
            record.update(status="NOT_EXECUTED_GATE", accepted=False, energy_ev=None)
        else:
            directory = root / "tasks" / task["name"]
            command = ["timeout", "--signal=TERM", "--kill-after=10", "120", "mpirun", "-np", "4", executable, "-in", "pw.in"]
            before = time.monotonic()
            with (directory / "pw.out").open("w") as output, (directory / "pw.err").open("w") as error:
                result = subprocess.run(command, cwd=str(directory), stdout=output, stderr=error)
            text = (directory / "pw.out").read_text(errors="replace")
            try:
                parsed = parse_output(text, result.returncode, task["atoms"], task["dry_run"])
            except Exception as error:
                parsed = {"accepted": False, "energy_ev": None, "parser_error": str(error)}
            record.update(parsed)
            record.update(elapsed_seconds=time.monotonic() - before, input_sha256=digest(directory / "pw.in"),
                          output_sha256=digest(directory / "pw.out"), stderr_sha256=digest(directory / "pw.err"),
                          status="ACCEPTED_INITIALIZATION" if task["dry_run"] and parsed["accepted"] else
                                 "ACCEPTED_SCF_SMOKE" if parsed["accepted"] else "FAILED_NO_RETRY")
            if not task["dry_run"] and not parsed["accepted"]:
                smoke_ok = False
        records.append(record)
        write_json(receipt, {"status": "COMPLETE" if len(records) == len(request["tasks"]) else "RUNNING",
                            "runtime_seconds": time.monotonic() - started, "binary_sha256": expected_binary,
                            "requested_mpi_ranks": 4, "results": records})
        print(task["name"], record["status"], flush=True)
        if record.get("process_returncode") in (124, 137):
            raise RuntimeError("Timeout: stop suite, do not launch another MPI invocation")
    return 0 if all(record.get("accepted") for record in records) else 2


if __name__ == "__main__":
    raise SystemExit(main())
