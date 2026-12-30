"""Evaluate frozen structures without reading DFT labels or changing weights."""
import json
import pathlib
import signal
import time
import numpy as np
from binary_core import Calculator, digest, save, ELEMENTS


def main():
    root = pathlib.Path.cwd()
    request = json.loads((root / "request.json").read_text())
    if request["automatic_retries"] != 0 or request["max_evaluations"] != 8:
        raise ValueError("Frozen evaluation budget mismatch")
    if digest(root / "geometries.json") != request["geometries_sha256"]:
        raise ValueError("Geometry identity mismatch")
    frames = json.loads((root / "geometries.json").read_text())
    if len(frames) != 8 or len({frame["name"] for frame in frames}) != 8:
        raise ValueError("Expected eight uniquely named frozen frames")
    def expired(signum, stack):
        raise TimeoutError("600-second internal inference limit")
    signal.signal(signal.SIGALRM, expired)
    signal.alarm(600)
    started = time.monotonic()
    calculator, records = None, []
    try:
        output = root / "output"
        output.mkdir(exist_ok=True)
        calculator = Calculator(request["model_path"], request["model_sha256"], output, 8)
        for frame in frames:
            types = np.array([ELEMENTS.index(label) for label in frame["labels"]], dtype=int)
            value = calculator.evaluate(frame["positions_angstrom"], frame["cell_angstrom"], types, frame["name"])
            records.append(dict(name=frame["name"], energy_ev=value["energy_ev"],
                                forces_ev_A=np.asarray(value["forces"]).tolist(),
                                fmax_ev_A=value["fmax_ev_per_angstrom"]))
        result = dict(status="COMPLETE", records=records, evaluations=calculator.count)
    except Exception as error:
        result = dict(status="FAILED_NO_RETRY", error=str(error), records=records)
    finally:
        signal.alarm(0)
        if calculator is not None:
            calculator.close()
    result.update(runtime_seconds=time.monotonic() - started, model_sha256=request["model_sha256"],
                  geometries_sha256=request["geometries_sha256"], trained=False)
    save(root / "results.json", result)
    return 0 if result["status"] == "COMPLETE" else 2


if __name__ == "__main__":
    raise SystemExit(main())
