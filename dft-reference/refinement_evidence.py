import argparse
import copy
import json
import math
import pathlib

from pair_evidence import compare_pair
from qe_reference import digest, write_json


def compare_refinement(baseline, refined, kind, tolerance_mev=2.0):
    if kind not in ("cutoff", "kmesh", "smearing") or not math.isfinite(tolerance_mev) or tolerance_mev <= 0:
        raise ValueError("Explicit refinement kind and positive tolerance required")
    reasons = []
    for name, pair in (("baseline", baseline), ("refined", refined)):
        stored = pair["comparison"]
        current = compare_pair(pair["near"], pair["far"], stored.get("mlip_delta_ev"))
        if current != stored:
            reasons.append(name + "_stale_pair_comparison")
        if not current["accepted_pair"]:
            reasons.append(name + "_unaccepted_pair")
    changed = False
    parameter_records = []
    for member in ("near", "far"):
        left, right = baseline[member], refined[member]
        for key in ("binary_sha256", "pseudopotentials", "current_parser_sha256"):
            if left[key] != right[key]:
                reasons.append(member + "_" + key + "_mismatch")
        for key in ("positions_angstrom", "labels"):
            if left["geometry"][key] != right["geometry"][key]:
                reasons.append(member + "_geometry_changed")
        signatures = [copy.deepcopy(entry["geometry"]["signature"]) for entry in (left, right)]
        if kind == "kmesh":
            values = [signature.pop("k_mesh") for signature in signatures]
            if values[0][3:] != values[1][3:] or any(after < before for before, after in zip(values[0][:3], values[1][:3])):
                reasons.append("kmesh_not_same_offset_refinement")
        else:
            keys = ("ecutwfc", "ecutrho") if kind == "cutoff" else ("degauss",)
            values = [[signature["namelists"]["system"].pop(key) for key in keys] for signature in signatures]
            if kind == "cutoff" and any(after < before for before, after in zip(*values)):
                reasons.append("cutoffs_not_refined")
            if kind == "smearing" and not 0 < values[1][0] < values[0][0]:
                reasons.append("smearing_width_not_reduced")
        changed = changed or values[0] != values[1]
        parameter_records.append({"member": member, "before": values[0], "after": values[1]})
        if signatures[0] != signatures[1]:
            reasons.append(member + "_additional_scientific_settings_changed")
        if left["parsed"]["energy_convention"] != right["parsed"]["energy_convention"]:
            reasons.append(member + "_energy_convention_changed")
    if not changed:
        reasons.append("no_refinement")
    result = {"comparison_valid": not reasons, "rejection_reasons": sorted(set(reasons)), "kind": kind,
              "parameters": parameter_records, "tolerance_mev": tolerance_mev,
              "observed_change_mev": None, "within_tolerance": None,
              "fully_converged_reference": False,
              "scope": "Sensitivity between two tested settings at identical geometries, not an error bound or a confidence interval"}
    if not reasons:
        difference = (refined["comparison"]["reference_delta_ev"] - baseline["comparison"]["reference_delta_ev"]) * 1000
        result.update(observed_change_mev=difference, within_tolerance=abs(difference) <= tolerance_mev)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=pathlib.Path, required=True)
    parser.add_argument("--refined", type=pathlib.Path, required=True)
    parser.add_argument("--kind", choices=("cutoff", "kmesh", "smearing"), required=True)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    arguments = parser.parse_args()
    baseline = json.loads(arguments.baseline.read_text(encoding="utf-8"))
    refined = json.loads(arguments.refined.read_text(encoding="utf-8"))
    result = compare_refinement(baseline, refined, arguments.kind)
    result.update(baseline_sha256=digest(arguments.baseline), refined_sha256=digest(arguments.refined))
    write_json(arguments.output, result)
    print(json.dumps(result, indent=2))
    return 0 if result["comparison_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
