import argparse
import json
import math
import pathlib

from pair_evidence import compare_pair
from qe_reference import digest, write_json


def finite_number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("A finite numeric energy component is required")
    return value


def decompose_pair(pair):
    comparison = compare_pair(pair["near"], pair["far"], pair["comparison"].get("mlip_delta_ev"))
    if not comparison["accepted_pair"]:
        raise ValueError("A fully accepted same-method pair is required")
    if comparison != pair["comparison"]:
        raise ValueError("Stored pair comparison is stale")
    values = {}
    for member in ("near", "far"):
        system = pair[member]["geometry"]["signature"]["namelists"]["system"]
        if system["input_dft"].lower() != "pbe" or system["vdw_corr"].lower() != "grimme-d3" or system.get("dftd3_version") != 3 or system.get("dftd3_threebody") is not False:
            raise ValueError("Only this explicit PBE-D3 zero-damped two-body method is supported")
        parsed = pair[member]["parsed"]
        diagnostics = parsed["diagnostics"]
        energy = finite_number(parsed["energy_ev"])
        internal = finite_number(diagnostics["internal_energy_ev"])
        smearing = finite_number(diagnostics["smearing_correction_ev"])
        dispersion = finite_number(diagnostics["d3_energy_ev"])
        if abs(energy - internal - smearing) > 5e-7:
            raise ValueError("Printed energy decomposition does not close within rounding tolerance")
        values[member] = {"total_f_ev": energy, "internal_e_ev": internal,
                          "smearing_minus_ts_ev": smearing, "d3_ev": dispersion,
                          "pbe_component_f_ev": energy - dispersion,
                          "closure_residual_ev": energy - internal - smearing}
    differences = {key.removesuffix("_ev"): (values["far"][key] - values["near"][key]) * 1000 for key in values["near"]}
    return {
        "accepted_decomposition": True,
        "definition": "Each difference is far minus near at identical fixed input geometries",
        "members": values,
        "differences_mev": differences,
        "direct_d3_fraction_of_reference_minus_mlip": (
            differences["d3"] / (comparison["reference_minus_mlip_delta_ev"] * 1000)
            if comparison.get("reference_minus_mlip_delta_ev") not in (None, 0) else None),
        "new_scf_calls": 0,
        "separate_pbe_execution": False,
        "fully_converged_reference": False,
        "method_checkpoint_match_confirmed": False,
        "scope": "Algebraic decomposition of printed accepted QE energies, not a new calculation or a zero-smearing extrapolation",
        "limitations": [
            "The PBE component is obtained by subtracting the additive geometry-dependent D3 term in QE 7.3.1; no separate PBE execution was performed",
            "Removing D3 does not relax the geometry or identify which model checkpoint generated it",
            "Changing smearing, geometry, pseudopotential, SOC or other method settings remains untested by this decomposition",
            "The fractional D3 contribution is descriptive, not a causal attribution of model error",
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pair", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    arguments = parser.parse_args()
    result = decompose_pair(json.loads(arguments.pair.read_text(encoding="utf-8")))
    result.update(pair_sha256=digest(arguments.pair), script_sha256=digest(__file__))
    write_json(arguments.output, result)
    print(json.dumps(result["differences_mev"], indent=2))


if __name__ == "__main__":
    main()
