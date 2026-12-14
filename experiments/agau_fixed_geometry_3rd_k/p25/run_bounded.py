import json
import os
import pathlib
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone

from qe_reference import digest, parse_output, write_json


def validate_request(request):
    if request["max_submissions"] != 1 or request["gpus"] != 0:
        raise ValueError("P25 submission/GPU budget mismatch")
    if request["slurm_walltime_seconds"] != 3900 or request["wrapper_timeout_seconds"] != 3840:
        raise ValueError("P25 frozen walltime mismatch")
    if request["cpus"] != 16 or request["memory_gib"] != 64:
        raise ValueError("P25 frozen resources mismatch")
    if [t["timeout_seconds"] for t in request["tasks"]] != [2650,1050]:
        raise ValueError("P25 frozen task budgets mismatch")
    if request["kpoint_grid"] != [7,7,7,0,0,0] or request["smearing_width_ry"] != 0.02:
        raise ValueError("P25 scientific variable mismatch")
    ranks = request["cpus"]
    walltime = request["slurm_walltime_seconds"]
    tasks = request["tasks"]
    if type(ranks) is not int or not 1 <= ranks <= 16:
        raise ValueError("Invalid CPU budget")
    if type(walltime) is not int or not 120 <= walltime <= 3900 or walltime % 60 or request["automatic_retries"] != 0:
        raise ValueError("Invalid execution budget")
    if type(request["memory_gib"]) is not int or not 1 <= request["memory_gib"] <= 64:
        raise ValueError("Invalid memory budget")
    if not tasks or len(tasks) > 32 or len({task["name"] for task in tasks}) != len(tasks):
        raise ValueError("Invalid task list")
    for task in tasks:
        if not re.fullmatch(r"[A-Za-z0-9_]+", task["name"]) or type(task["timeout_seconds"]) is not int or not 1 <= task["timeout_seconds"] <= walltime - 60:
            raise ValueError("Invalid task identity or timeout")
        if type(task["atoms"]) is not int or task["atoms"] < 1 or type(task["dry_run"]) is not bool:
            raise ValueError("Invalid atom count or calculation kind")
        if task["method"] not in ("pbe", "pbe_d3zero_2body"):
            raise ValueError("Unspecified scientific method")
    if sum(task["timeout_seconds"] + 10 for task in tasks) > walltime - 30:
        raise ValueError("Task timeouts exceed total budget")


def build_command(task, ranks, executable, timer=None):
    command = ["timeout", "--signal=TERM", "--kill-after=10", str(task["timeout_seconds"])]
    if timer is not None:
        command += [timer, "-v", "-o", "resource_usage.txt"]
    return command + ["mpirun", "-np", str(ranks), executable, "-in", "pw.in"]


def main():
    root = pathlib.Path.cwd()
    request = json.loads((root / "request.json").read_text())
    validate_request(request)
    receipt = root / "results.json"
    if receipt.exists():
        raise ValueError("Never reuse a run directory")
    if int(os.environ["SLURM_NTASKS"]) != request["cpus"]:
        raise ValueError("Scheduler/request CPU mismatch")
    executable = os.environ["QE_EXECUTABLE"]
    if digest(executable) != request["binary_sha256"]:
        raise ValueError("Binary hash mismatch")
    for entry in request["pseudopotentials"].values():
        if digest(root / "pseudos" / entry["file"]) != entry["sha256"]:
            raise ValueError("Pseudopotential hash mismatch")
    records = []
    timer = shutil.which("time")
    started = time.monotonic()
    failed = False
    for task in request["tasks"]:
        directory = root / "tasks" / task["name"]
        if digest(directory / "pw.in") != task["input_sha256"]:
            raise ValueError("Input hash mismatch")
        record = dict(task, started_utc=datetime.now(timezone.utc).isoformat(),
                      resource_timer=timer, resource_measurement_scope="launcher children; not an MPI aggregate peak" if timer else "external timer unavailable; use QE estimates and scheduler accounting")
        if failed or time.monotonic() - started + task["timeout_seconds"] > request["slurm_walltime_seconds"] - 30:
            record.update(status="NOT_EXECUTED_GATE", accepted=False, energy_ev=None)
        else:
            command = build_command(task, request["cpus"], executable, timer)
            before = time.monotonic()
            with (directory / "pw.out").open("w") as output, (directory / "pw.err").open("w") as error:
                result = subprocess.run(command, cwd=str(directory), stdout=output, stderr=error)
            text = (directory / "pw.out").read_text(errors="replace")
            try:
                parsed = parse_output(text, result.returncode, task["atoms"], task["dry_run"])
            except Exception as error:
                parsed = {"accepted": False, "energy_ev": None, "parser_error": str(error)}
            record.update(parsed)
            record.update(elapsed_seconds=time.monotonic() - before, command=command,
                          output_sha256=digest(directory / "pw.out"), stderr_sha256=digest(directory / "pw.err"),
                          status="ACCEPTED_INITIALIZATION" if task["dry_run"] and parsed["accepted"] else
                                 "ACCEPTED_SCF" if parsed["accepted"] else "FAILED_NO_RETRY")
            failed = not parsed["accepted"]
        records.append(record)
        write_json(receipt, {"status": "COMPLETE" if len(records) == len(request["tasks"]) else "RUNNING",
                            "runtime_seconds": time.monotonic() - started, "results": records})
        print(task["name"], record["status"], flush=True)
    return 0 if all(record.get("accepted") for record in records) else 2


if __name__ == "__main__":
    raise SystemExit(main())
