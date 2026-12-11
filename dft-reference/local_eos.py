import argparse
import copy
import json
import pathlib

import numpy as np

from pair_evidence import load_task
from qe_reference import digest, write_json


EV_A3_TO_GPA = 160.2176634


def centered_stencil_diagnostics(volumes, energies):
    volumes, energies = np.asarray(volumes, dtype=float), np.asarray(energies, dtype=float)
    if volumes.shape != (5,) or energies.shape != (5,) or not np.isfinite(volumes).all() or not np.isfinite(energies).all() or np.any(volumes <= 0):
        raise ValueError("Five finite positive-volume samples are required")
    spacings = np.diff(volumes)
    step = float(np.mean(spacings))
    if step <= 0 or not np.allclose(spacings, step, rtol=1e-8, atol=1e-10):
        raise ValueError("Centered stencil requires ordered, equally spaced volumes")
    shifted = energies - energies[2]
    derivative_three = (shifted[3] - shifted[1]) / (2 * step)
    derivative_five = (shifted[0] - 8 * shifted[1] + 8 * shifted[3] - shifted[4]) / (12 * step)
    curvature_five = (-shifted[0] + 16 * shifted[1] - 30 * shifted[2] + 16 * shifted[3] - shifted[4]) / (12 * step ** 2)
    return {"volume_step_angstrom3": step,
            "three_point_pressure_gpa": float(-derivative_three * EV_A3_TO_GPA),
            "five_point_pressure_gpa": float(-derivative_five * EV_A3_TO_GPA),
            "five_point_curvature_ev_per_angstrom6": float(curvature_five),
            "bulk_modulus_at_reference_volume_gpa": float(volumes[2] * curvature_five * EV_A3_TO_GPA),
            "scope": "Central finite-difference diagnostics at the reference volume, not at the fitted minimum; no confidence interval or numerical convergence claim"}


def fit_local_quadratic(volumes, energies):
    volumes, energies = np.asarray(volumes, dtype=float), np.asarray(energies, dtype=float)
    if volumes.ndim != 1 or len(volumes) < 3 or energies.shape != volumes.shape:
        raise ValueError("At least three matched one-dimensional samples required")
    if not np.isfinite(volumes).all() or not np.isfinite(energies).all() or np.any(volumes <= 0) or len(np.unique(volumes)) != len(volumes):
        raise ValueError("Distinct positive volumes and finite energies required")
    volume_origin = float(np.median(volumes))
    energy_origin = float(np.min(energies))
    coefficients = np.polyfit(volumes - volume_origin, energies - energy_origin, 2)
    quadratic, linear, constant = coefficients
    if quadratic <= 0:
        raise ValueError("Local energy curve is not convex")
    equilibrium_volume = volume_origin - linear / (2 * quadratic)
    if not volumes.min() < equilibrium_volume < volumes.max():
        raise ValueError("Energy minimum is not bracketed by sampled volumes")
    residuals = energies - energy_origin - np.polyval(coefficients, volumes - volume_origin)
    return {"method": "Local quadratic in atomic volume; no zero-temperature extrapolation",
            "volume_origin_angstrom3": volume_origin, "energy_origin_ev": energy_origin,
            "polynomial_coefficients": coefficients.tolist(),
            "polynomial_definition": "E-E_origin = c2*(V-V_origin)^2 + c1*(V-V_origin) + c0; E in eV, V in angstrom^3",
            "equilibrium_volume_angstrom3_per_atom": float(equilibrium_volume),
            "fcc_lattice_angstrom": float((4 * equilibrium_volume) ** (1 / 3)),
            "local_bulk_modulus_gpa": float(equilibrium_volume * 2 * quadratic * EV_A3_TO_GPA),
            "max_abs_fit_residual_mev_per_atom": float(np.max(np.abs(residuals)) * 1000),
            "pressure_at_volume_origin_gpa": float(-linear * EV_A3_TO_GPA),
            "physical_accuracy_validated": False, "numerical_convergence_validated": False}


def compare_samples(samples):
    anchor = samples[0]
    signature = copy.deepcopy(anchor["geometry"]["signature"])
    signature.pop("cell_angstrom")
    for sample in samples:
        parsed = sample["parsed"]
        if not parsed["accepted"] or parsed["expected_atoms"] != 1 or parsed["calculation_kind"] != "scf_single_point":
            raise ValueError("Only accepted one-atom SCF samples may form this EOS")
        other = copy.deepcopy(sample["geometry"]["signature"])
        cell = np.asarray(other.pop("cell_angstrom"))
        if not np.allclose(np.diag(cell), 0) or np.any(cell[np.triu_indices(3, 1)] <= 0) or not np.allclose(cell + np.diag(np.ones(3) * cell[0, 1]), np.ones((3, 3)) * cell[0, 1], rtol=1e-12, atol=1e-12):
            raise ValueError("Expected the generated FCC primitive cell")
        if signature != other or sample["geometry"]["positions_angstrom"] != [[0, 0, 0]]:
            raise ValueError("EOS changes more than the atomic volume")
        for key in ("binary_sha256", "pseudopotentials", "current_parser_sha256"):
            if sample[key] != anchor[key]:
                raise ValueError("EOS reference identity mismatch")
        if parsed["energy_convention"] != anchor["parsed"]["energy_convention"]:
            raise ValueError("EOS energy convention mismatch")


def build_curve(samples, symbol):
    if len(samples) != 5 or any(sample["geometry"]["labels"] != [symbol] for sample in samples):
        raise ValueError("Exactly five pure-element samples required")
    compare_samples(samples)
    points = sorted([{"task": sample["task"], "volume_angstrom3_per_atom": float(np.linalg.det(sample["geometry"]["signature"]["cell_angstrom"])),
                      "energy_ev_per_atom": sample["parsed"]["energy_ev"], "input_sha256": sample["input_sha256"],
                      "output_sha256": sample["output_sha256"]} for sample in samples], key=lambda row: row["volume_angstrom3_per_atom"])
    volumes = [point["volume_angstrom3_per_atom"] for point in points]
    energies = [point["energy_ev_per_atom"] for point in points]
    broad = fit_local_quadratic(volumes, energies)
    narrow = fit_local_quadratic(volumes[1:4], energies[1:4])
    central = next(sample for sample in samples if sample["task"] == points[2]["task"])
    pressure_kbar = central["parsed"].get("diagnostics", {}).get("pressure_kbar")
    analytic_pressure = pressure_kbar / 10 if pressure_kbar is not None else None
    stencil = centered_stencil_diagnostics(volumes, energies)
    stencil["five_point_minus_analytic_pressure_gpa"] = stencil["five_point_pressure_gpa"] - analytic_pressure if analytic_pressure is not None else None
    return {"element": symbol, "points": points, "fit_five_points": broad, "fit_central_three": narrow,
            "fit_window_lattice_difference_angstrom": narrow["fcc_lattice_angstrom"] - broad["fcc_lattice_angstrom"],
            "fit_window_bulk_modulus_difference_gpa": narrow["local_bulk_modulus_gpa"] - broad["local_bulk_modulus_gpa"],
            "reference_mlip_lattice_angstrom": float((4 * volumes[2]) ** (1 / 3)),
            "central_analytic_pressure_gpa": analytic_pressure,
            "three_point_slope_minus_analytic_pressure_gpa": narrow["pressure_at_volume_origin_gpa"] - analytic_pressure if analytic_pressure is not None else None,
            "centered_stencil_diagnostics": stencil,
            "method": "PBE-D3 zero-damping two-body, scalar-relativistic PAW, 80/640 Ry, 16^3 k mesh, MV 0.02 Ry",
            "limitations": ["Finite numerical smearing free-energy convention", "No EOS-specific k/cutoff convergence", "Local fit-window sensitivity is not a statistical confidence interval", "Finite-volume energy slopes and analytic stress need not agree at the present basis/grid and fit-window resolution; no specific cause is established", "Not original-paper checkpoint validation"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--central-archive", type=pathlib.Path, required=True)
    parser.add_argument("--curve-archive", type=pathlib.Path, required=True)
    parser.add_argument("--symbol", choices=("Ag", "Au"), required=True)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    arguments = parser.parse_args()
    samples = [load_task(arguments.central_archive, arguments.symbol + "_cut80_k16_sigma02")]
    samples += [load_task(arguments.curve_archive, arguments.symbol + "_eos_v%03d" % scale) for scale in (96, 98, 102, 104)]
    result = build_curve(samples, arguments.symbol)
    result["script_sha256"] = digest(__file__)
    write_json(arguments.output, result)
    print(json.dumps({key: value for key, value in result.items() if key != "points"}, indent=2))


if __name__ == "__main__":
    main()
