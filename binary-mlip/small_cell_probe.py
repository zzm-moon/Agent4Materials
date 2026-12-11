import json
import pathlib
import signal
import time

import numpy as np

from binary_core import Calculator, ELEMENTS, digest, fcc, save, solute_sites
from binding import relax_state


def run(request, output):
    if request["perfect_atoms"] != 32 or request["max_evaluations"] != 800 or request["automatic_retries"] != 0:
        raise ValueError("Unexpected small-cell request")
    endpoint_path = pathlib.Path("endpoints.json")
    if digest(endpoint_path) != request["endpoints_sha256"]:
        raise ValueError("Endpoint hash mismatch")
    endpoints = json.loads(endpoint_path.read_text(encoding="utf-8"))
    calculator = Calculator(request["model_path"], request["model_sha256"], output, 800)
    results = []
    try:
        for host in ELEMENTS:
            positions, cell = fcc(endpoints[host]["lattice_angstrom"], 2)
            sites = solute_sites(positions, cell)
            for site in (sites[0], sites[-1]):
                types = np.full(len(positions), ELEMENTS.index(host), dtype=int)
                types[site["site_index"]] = 1 - ELEMENTS.index(host)
                name = host + "_small_" + site["label"]
                result = relax_state(calculator, positions[1:], cell, types[1:], name, 1e-4, output, 0, 0)
                result.update(host=host, solute=ELEMENTS[1 - ELEMENTS.index(host)], site=site,
                              geometry_sha256=digest(output / (name + ".vasp")),
                              geometry_role="Small periodic test, not a dilute-limit or 107-atom replacement")
                results.append(result)
        contrasts = {}
        for host in ELEMENTS:
            selected = [entry for entry in results if entry["host"] == host]
            contrasts[host] = selected[1]["energy_ev"] - selected[0]["energy_ev"]
        return {"status": "completed", "results": results, "delta_far_minus_near_ev": contrasts, "evaluations": calculator.count}
    finally:
        calculator.close()


def main():
    def stop(signum, frame):
        raise TimeoutError("540-second internal limit")

    request = json.loads(pathlib.Path("request.json").read_text(encoding="utf-8"))
    output = pathlib.Path("output")
    output.mkdir(exist_ok=False)
    started = time.monotonic()
    signal.signal(signal.SIGALRM, stop)
    signal.alarm(540)
    try:
        result = run(request, output)
    except Exception as error:
        result = {"status": "failed", "error": str(error)}
    finally:
        signal.alarm(0)
    result.update(runtime_seconds=time.monotonic() - started, model_sha256=request["model_sha256"],
                  independent_accuracy="not_validated", perfect_sites=32, defective_atoms=31)
    save(pathlib.Path("results.json"), result)
    return 0 if result["status"] == "completed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
