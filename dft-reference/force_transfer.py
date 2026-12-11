import argparse
import json
import pathlib

import numpy as np

from pair_evidence import load_task
from periodic_geometry import orthogonal_lengths
from qe_reference import digest, write_json


def match_rows(source_positions, source_labels, target_positions, target_labels, cell, tolerance=1e-8):
    lengths = orthogonal_lengths(cell)
    source, target = np.asarray(source_positions, dtype=float), np.asarray(target_positions, dtype=float)
    if source.shape != target.shape or source.shape != (len(source_labels), 3) or len(target_labels) != len(source_labels):
        raise ValueError("Coordinate/label shape mismatch")
    if not np.isfinite(source).all() or not np.isfinite(target).all():
        raise ValueError("Nonfinite coordinates")
    mapping = []
    for position, label in zip(target, target_labels):
        difference = source - position
        difference -= np.rint(difference / lengths) * lengths
        candidates = np.flatnonzero((np.linalg.norm(difference, axis=1) <= tolerance) & (np.asarray(source_labels) == label))
        if len(candidates) != 1:
            raise ValueError("Missing or ambiguous species-aware coordinate match")
        mapping.append(int(candidates[0]))
    if len(set(mapping)) != len(mapping):
        raise ValueError("Atom matching is not one-to-one")
    return mapping


def compare_forces(mlip_forces, dft_forces):
    if np.asarray(mlip_forces).dtype.kind not in "fiu" or np.asarray(dft_forces).dtype.kind not in "fiu":
        raise ValueError("Force arrays must contain actual numeric values")
    mlip, dft = np.asarray(mlip_forces, dtype=float), np.asarray(dft_forces, dtype=float)
    if mlip.shape != dft.shape or mlip.ndim != 2 or mlip.shape[1] != 3 or not len(mlip) or not np.isfinite(mlip).all() or not np.isfinite(dft).all():
        raise ValueError("Finite matching force arrays required")
    error = dft - mlip
    return {"atoms": len(mlip), "component_rmse_ev_per_angstrom": float(np.sqrt(np.mean(error ** 2))),
            "rms_atomic_vector_difference_ev_per_angstrom": float(np.sqrt(np.mean(np.sum(error ** 2, axis=1)))),
            "max_atomic_vector_difference_ev_per_angstrom": float(np.linalg.norm(error, axis=1).max()),
            "mlip_max_force_ev_per_angstrom": float(np.linalg.norm(mlip, axis=1).max()),
            "dft_max_force_ev_per_angstrom": float(np.linalg.norm(dft, axis=1).max()),
            "geometry_warning_threshold_ev_per_angstrom": .05,
            "geometry_warning_exceeded": bool(np.linalg.norm(dft, axis=1).max() > .05),
            "interpretation": "Geometry-transfer diagnostic at the same coordinates. Not a population-wide force error or an energy error bound."}


def verify_force_witness(result, geometry):
    witness = result["mlip_witness"]
    if witness["source_npz_sha256"] != result["source_npz_sha256"]:
        raise ValueError("Witness and source archive identity differ")
    if not np.allclose(witness["cell_angstrom"], geometry["signature"]["cell_angstrom"], rtol=0, atol=1e-12):
        raise ValueError("Witness and reference cells differ")
    mapping = match_rows(witness["positions_angstrom"], witness["labels"], geometry["positions_angstrom"], geometry["labels"], witness["cell_angstrom"])
    if mapping != result["dft_to_mlip_atom_indices"]:
        raise ValueError("Stored atom mapping does not match public coordinates")
    forces = np.asarray(witness["forces_ev_per_angstrom"])
    compare_forces(forces, forces)
    aligned = forces[mapping]
    if not np.array_equal(aligned, np.asarray(result["mlip_forces_in_dft_order_ev_per_angstrom"])):
        raise ValueError("Stored aligned forces do not match public source-order forces")
    return compare_forces(aligned, result["dft_forces_ev_per_angstrom"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mlip-archive", type=pathlib.Path, required=True)
    parser.add_argument("--mlip-task", required=True)
    parser.add_argument("--dft-archive", type=pathlib.Path, required=True)
    parser.add_argument("--dft-task", required=True)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    arguments = parser.parse_args()
    receipt = json.loads((arguments.mlip_archive.parent / "collection_receipt.json").read_text(encoding="utf-8"))
    source = arguments.mlip_archive / "output" / (arguments.mlip_task + ".npz")
    if not receipt["verified"] or digest(source) != receipt["sha256"][source.relative_to(arguments.mlip_archive).as_posix()]:
        raise ValueError("MLIP archive provenance mismatch")
    request_path = arguments.mlip_archive / "request.json"
    if digest(request_path) != receipt["sha256"]["request.json"]:
        raise ValueError("MLIP source request identity mismatch")
    request = json.loads(request_path.read_text(encoding="utf-8"))
    reference = load_task(arguments.dft_archive, arguments.dft_task)
    if not reference["parsed"]["accepted"]:
        raise ValueError("DFT task is not accepted")
    geometry = reference["geometry"]
    with np.load(source, allow_pickle=False) as data:
        if not np.allclose(data["cell"], geometry["signature"]["cell_angstrom"], rtol=0, atol=1e-12):
            raise ValueError("Different coordinate frames/cells")
        labels = np.asarray(["Ag", "Au"])[data["types"]].tolist()
        mapping = match_rows(data["final_positions"], labels, geometry["positions_angstrom"], geometry["labels"], data["cell"])
        forces = data["final_forces"][mapping]
        witness = {"labels": labels, "positions_angstrom": data["final_positions"].tolist(),
                   "cell_angstrom": data["cell"].tolist(), "forces_ev_per_angstrom": data["final_forces"].tolist(),
                   "source_npz_sha256": digest(source), "source_request_sha256": digest(request_path),
                   "model_sha256": request["model_sha256"],
                   "scope": "Original-order numeric geometry and force witness exported from a verified archive; no new model evaluation"}
    result = compare_forces(forces, reference["parsed"]["forces_ev_per_angstrom"])
    result.update(mlip_task=arguments.mlip_task, dft_task=arguments.dft_task, source_npz_sha256=digest(source),
                  dft_output_sha256=reference["output_sha256"], dft_input_sha256=reference["input_sha256"],
                  dft_to_mlip_atom_indices=mapping, mlip_forces_in_dft_order_ev_per_angstrom=forces.tolist(),
                  dft_forces_ev_per_angstrom=reference["parsed"]["forces_ev_per_angstrom"], mlip_witness=witness, script_sha256=digest(__file__))
    verify_force_witness(result, geometry)
    write_json(arguments.output, result)
    print(json.dumps({key: value for key, value in result.items() if not isinstance(value, list)}, indent=2))


if __name__ == "__main__":
    main()
