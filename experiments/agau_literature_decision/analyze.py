"""Reanalyse archived results; no inference or electronic-structure jobs."""

import argparse
import hashlib
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
STRAIN = "experiments/agau_strain_transfer/"
INPUTS = {
    "comparison": STRAIN + "results_20261228/comparison.json",
    "predictions": STRAIN + "results_20261228/verified_predictions.json",
    "protocol": STRAIN + "frozen_protocol.json",
    "geometries": STRAIN + "frozen_geometries.json",
    "endpoints": "experiments/20261203/runs/20261203_E03_agau_probe_repair/output/result.json",
    "sources": "experiments/20261203/sources.json",
}
MODEL_SHA = "fd2df743fbde3d0d9c66c88cbcb7f3fce203224650eaf38534e3f8c3cb9c63e1"


def decompose(minus, plus):
    if not all(math.isfinite(value) for value in (minus, plus)):
        raise ValueError("Non-finite endpoint")
    return {"minus": minus, "plus": plus, "odd": (plus - minus) / 2,
            "even": (plus + minus) / 2}


def analyse(root=ROOT):
    data, receipts = {}, {}
    for name, relative in INPUTS.items():
        raw = (root / relative).read_bytes()
        data[name] = json.loads(raw)
        receipts[name] = {"path": relative, "sha256": hashlib.sha256(raw).hexdigest()}
    if receipts["geometries"]["sha256"] != data["protocol"]["geometries_sha256"]:
        raise ValueError("Frozen geometry digest mismatch")
    graph = data["endpoints"]["graph_audit"]
    if graph["converted_sha256"] != MODEL_SHA:
        raise ValueError("Unexpected historical model digest")
    if graph["original_sha256"] != data["sources"]["model_and_license"][0]["sha256"]:
        raise ValueError("Historical model provenance mismatch")
    frames = {item["name"]: item for item in data["geometries"]}
    for name, scale in (("Ag_far_compress", .99), ("Ag_far_expand", 1.01)):
        if not math.isclose(frames[name]["linear_scale"], scale, abs_tol=1e-12):
            raise ValueError("Unexpected strain scale")
    comparison = data["comparison"]["comparisons"]
    minus, plus = comparison["Ag_far_compress"], comparison["Ag_far_expand"]
    responses = {"MLIP": decompose(minus["mlip_shift_meV_cell"], plus["mlip_shift_meV_cell"])}
    for method in ("F_ev", "internal_E_ev"):
        responses[method] = decompose(minus[method]["dft_shift_meV_cell"],
                                      plus[method]["dft_shift_meV_cell"])
    discrepancy = {field: responses["MLIP"][field] - responses["F_ev"][field]
                   for field in ("minus", "plus", "odd", "even")}
    frame = frames["Ag_far_au_shift"]
    if frame["dft_this_round"] or "Ag_far_au_shift" in comparison:
        raise ValueError("Pilot label status has changed; review analysis")
    au_index = frame["labels"].index("Au")
    predictions = data["predictions"]
    baseline = predictions["Ag_far_baseline"]
    shifted = predictions["Ag_far_au_shift"]
    pilot = {
        "dft_label_present_in_archived_round": False,
        "displacement_angstrom": frame["au_x_shift_angstrom"],
        "energy_change_meV_cell": 1000 * (shifted["energy_ev"] - baseline["energy_ev"]),
        "baseline_au_force_ev_A": baseline["forces_ev_A"][au_index],
        "shifted_au_force_ev_A": shifted["forces_ev_A"][au_index],
    }
    fingerprint = {}
    for element, pbe, d3 in (("Ag", 4.15, 4.07), ("Au", 4.16, 4.10)):
        fingerprint[element] = {
            "observed_lattice_angstrom": data["endpoints"]["endpoints"][element]["lattice_angstrom"],
            "paper_DP_PBE_angstrom": pbe, "paper_DP_PBE_D3_angstrom": d3,
        }
    return {"input_receipts": receipts, "energy_unit": "meV/cell",
            "responses": responses, "MLIP_minus_QE_F": discrepancy,
            "local_pilot": pilot, "endpoint_fingerprint": fingerprint,
            "new_simulations": 0, "model_identity_proven": False,
            "limitations": ["Post-hoc finite-step decomposition, not a mechanism proof",
                            "Odd/even parts include higher-order terms",
                            "Historical digest checked, model bytes not reopened",
                            "QE reference differs from original VASP labels"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = analyse()
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
