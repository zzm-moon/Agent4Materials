"""Prepare, execute, or review the isolated Cu tool using separate runtimes."""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
import tomllib
from pathlib import Path

from .cu_contract import make_request, read_json, review_result, save_json, validate_request


REPOSITORY = Path(__file__).resolve().parents[2]


def load_task(path: Path) -> dict:
    if path.suffix == ".json":
        return read_json(path)
    with path.open("rb") as stream:
        return tomllib.load(stream)


def execute_command(command, destination, timeout_seconds, cpus):
    destination = Path(destination)
    environment = os.environ.copy()
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "TF_NUM_INTRAOP_THREADS", "DP_INTRA_OP_PARALLELISM_THREADS"):
        environment[name] = str(cpus)
    for name in ("TF_NUM_INTEROP_THREADS", "DP_INTER_OP_PARALLELISM_THREADS"):
        environment[name] = "1"
    environment.update(PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1", CUDA_VISIBLE_DEVICES="-1")
    environment.pop("PYTHONPATH", None)
    options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    started = time.monotonic()
    with (destination / "stdout.log").open("wb") as stdout, (destination / "stderr.log").open("wb") as stderr:
        process = subprocess.Popen(command, cwd=destination, env=environment, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr, **options)
        timed_out = False
        try:
            process.wait(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
                if process.poll() is None:
                    process.kill()
            else:
                os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=10)
    return {"status": "timed_out" if timed_out else "exited", "returncode": process.returncode,
            "elapsed_seconds": time.monotonic() - started, "automatic_retries": 0}


def run_simulation(request, destination, python_executable, model):
    command = [str(python_executable), "-B", str(REPOSITORY / "cu-mlip/tools/cu_worker.py"),
               "--request", str(destination / "request.json"), "--model", str(model), "--output", str(destination / "calculation")]
    execution = execute_command(command, destination, request["task"]["walltime_seconds"] - 20, request["task"]["cpus"])
    result_path = destination / "calculation/result.json"
    result = read_json(result_path) if result_path.is_file() else {"status": "missing_result"}
    review = review_result(request, result, result_path.parent)
    if execution["status"] != "exited" or execution["returncode"] != 0:
        review.update(status="rejected", advance="no")
        review["checks"]["process_completed"] = False
    return {"execution": execution, "result": result, "review": review}


def main():
    parser = argparse.ArgumentParser(description="Bounded Cu tool; no autonomous stage escalation")
    parser.add_argument("task", type=Path, help="Task JSON/TOML, or original request JSON for review")
    parser.add_argument("--mode", choices=("prepare", "run", "review"), default="prepare")
    parser.add_argument("--output", type=Path, required=True, help="New record directory")
    parser.add_argument("--python", type=Path, default=Path(sys.executable), help="Separate simulation Python")
    parser.add_argument("--model", type=Path)
    parser.add_argument("--result", type=Path)
    args = parser.parse_args()
    destination = args.output.resolve()
    destination.mkdir(parents=True, exist_ok=False)
    record = {"status": "started", "mode": args.mode, "new_calculation": False}
    exit_code = 1
    try:
        if args.mode == "review":
            if args.result is None:
                raise ValueError("review requires --result and the unchanged original request")
            request = read_json(args.task)
            validate_request(request)
            review = review_result(request, read_json(args.result), args.result.parent)
            record.update(status=review["status"], review=review)
            exit_code = 0 if review["status"] == "numerical_checks_pass" else 1
        else:
            request = make_request(load_task(args.task), REPOSITORY)
            save_json(destination / "request.json", request)
            if args.mode == "prepare":
                record["status"] = "prepared_not_run"
                exit_code = 0
            else:
                if args.model is None or not args.model.is_file() or not args.python.is_file():
                    raise ValueError("run requires an existing model and simulation Python")
                record["new_calculation"] = True
                outcome = run_simulation(request, destination, args.python.resolve(), args.model.resolve())
                record.update(outcome)
                record["status"] = outcome["review"]["status"]
                exit_code = 0 if record["status"] == "numerical_checks_pass" else 1
        record["request"] = request
    except Exception as error:
        record.update(status="rejected", error=str(error))
    save_json(destination / "record.json", record)
    print(str(destination / "record.json"))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
