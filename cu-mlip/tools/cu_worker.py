"""Legacy-runtime worker; source and weights are checked before model import."""

import argparse
import os
import platform
import signal
import sys
import time
import traceback
from pathlib import Path


REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "src"))

from agent4materials.cu_contract import (
    MODEL_SHA256, PROTOCOL, REFERENCE, UNITS, digest, elastic_from_samples,
    file_digest, read_json, resolve_model_identity, review_result, save_json, validate_request,
)


def read_model_identity(potential, model_sha256):
    return resolve_model_identity(model_sha256, potential.get_ntypes(), potential.get_type_map())


def measure_elastic(calculator, positions, cell):
    import numpy as np

    reference = calculator.evaluate(positions, cell, "elastic_reference")
    samples = {"volume_a3": float(np.linalg.det(cell)), "equilibrium_energy_ev": reference["energy_ev"],
               "reference_pressure_gpa": reference["pressure_gpa"], "measurements": []}
    shear_pairs = [(1, 2), (0, 2), (0, 1)]
    for strain in PROTOCOL["strain_steps"]:
        for mode in range(6):
            for sign in (-1, 1):
                deformation = np.eye(3)
                if mode < 3:
                    deformation[mode, mode] += sign * strain
                else:
                    row, column = shear_pairs[mode - 3]
                    deformation[row, column] = deformation[column, row] = sign * strain / 2
                current_cell = cell @ deformation.T
                current_positions = positions @ deformation.T
                result = calculator.evaluate(current_positions, current_cell, "elastic_%d_%g" % (mode, sign * strain))
                stress = -result["virial"] / np.linalg.det(current_cell) * 160.2176634
                samples["measurements"].append({
                    "mode": mode, "strain": sign * strain, "energy_ev": result["energy_ev"],
                    "stress_gpa": [float(stress[row, column]) for row, column in [(0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1)]],
                    "max_force": result["fmax"], "cell_angstrom": current_cell.tolist(),
                    "virial_ev": result["virial"].tolist(),
                })
    return samples


def compute(request, model, output, report):
    validate_request(request, REPOSITORY)
    if file_digest(model) != MODEL_SHA256:
        raise ValueError("Model identity mismatch before import")
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "TF_NUM_INTRAOP_THREADS", "TF_INTRA_OP_PARALLELISM_THREADS", "DP_INTRA_OP_PARALLELISM_THREADS"):
        os.environ[name] = str(request["task"]["cpus"])
    for name in ("TF_NUM_INTEROP_THREADS", "TF_INTER_OP_PARALLELISM_THREADS", "DP_INTER_OP_PARALLELISM_THREADS"):
        os.environ[name] = "1"
    os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
    sys.path.insert(0, str(REPOSITORY / "cu-mlip/reproduction/executed"))
    import numpy as np
    from materials_core import Calculator, fcc, relax

    calculator = Calculator(str(model), output, max_evaluations=PROTOCOL["max_evaluations"])
    try:
        report.update(read_model_identity(calculator.potential, file_digest(model)))
        report.update(source_sha256=request["source_sha256"], units=UNITS, reference_state=REFERENCE,
                      runtime={"python": platform.python_version(), "numpy": np.__version__})
        positions, cell = fcc(PROTOCOL["lattice_angstrom"], PROTOCOL["repeats"])
        generator = np.random.default_rng(PROTOCOL["seed"])
        perturbed = positions + generator.normal(0, PROTOCOL["perturbation_angstrom"], positions.shape)
        for label, initial in (("bulk", perturbed), ("vacancy", positions[1:].copy())):
            final, relaxation = relax(calculator, initial, cell, label,
                                      force_tolerance=PROTOCOL["force_tolerance"], max_iterations=PROTOCOL["max_iterations"])
            prediction = calculator.evaluate(final, cell, label + "_receipt")
            report[label] = {"atoms": len(final), "energy_ev": prediction["energy_ev"],
                             "forces_ev_per_angstrom": prediction["forces"].tolist(),
                             "optimizer": {"success": relaxation["optimizer_success"],
                                           "iterations": relaxation["iterations"], "message": relaxation["optimizer_message"]}}
        report["vacancy_formation_ev"] = report["vacancy"]["energy_ev"] - 31 / 32 * report["bulk"]["energy_ev"]
        samples = measure_elastic(calculator, positions, cell)
        save_json(output / "elastic_samples.json", samples)
        report["elastic"] = elastic_from_samples(samples)
        report["status"] = "completed"
    finally:
        report["evaluations"] = calculator.count
        calculator.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    report = {"status": "started", "scientific_scope": "Bounded static Cu tool; no training, no MD, no new DFT"}
    started = time.monotonic()
    request = None
    try:
        request = read_json(args.request)
        validate_request(request, REPOSITORY)
        report["request_sha256"] = digest(request)
        if hasattr(signal, "SIGALRM"):
            def timeout_handler(signum, frame):
                raise TimeoutError("Worker exceeded bounded walltime")
            signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(request["task"]["walltime_seconds"] - 30)
        compute(request, args.model, args.output, report)
    except Exception as error:
        report.update(status="failed", error=str(error), traceback=traceback.format_exc())
    finally:
        if hasattr(signal, "SIGALRM"):
            signal.alarm(0)
        report["elapsed_seconds"] = time.monotonic() - started
        report["artifacts_sha256"] = {path.name: file_digest(path) for path in sorted(args.output.iterdir()) if path.is_file() and path.name not in ("result.json", "review.json")}
        save_json(args.output / "result.json", report)
    review = review_result(request, report, args.output) if request is not None else {"status": "rejected", "advance": "no"}
    save_json(args.output / "review.json", review)
    print(review["status"], flush=True)
    return 0 if review["status"] == "numerical_checks_pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
