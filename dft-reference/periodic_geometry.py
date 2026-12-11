import argparse
import itertools
import json
import pathlib

import numpy as np

from qe_reference import digest, read_poscar, write_json


def orthogonal_lengths(cell):
    matrix = np.asarray(cell, dtype=float)
    if matrix.shape != (3, 3) or not np.isfinite(matrix).all() or not np.allclose(matrix, np.diag(np.diag(matrix)), atol=1e-12):
        raise ValueError("Only positive diagonal cells are supported")
    lengths = np.diag(matrix)
    if np.any(lengths <= 0):
        raise ValueError("Positive cell lengths required")
    return lengths


def vacancy_image_distances(position, cell, cutoff):
    lengths = orthogonal_lengths(cell)
    if not np.isfinite(cutoff) or cutoff <= 0:
        raise ValueError("Positive finite cutoff required")
    wrapped = np.asarray(position, dtype=float) % lengths
    radius = int(np.ceil(cutoff / lengths.min())) + 1
    images = np.asarray(list(itertools.product(range(-radius, radius + 1), repeat=3)), dtype=float) * lengths
    radii = np.linalg.norm(images - wrapped, axis=1)
    selected = np.sort(radii[radii < cutoff])
    return selected.tolist()


def audit_structure(structure, host, cutoff=6.0):
    lengths = orthogonal_lengths(structure["cell"])
    positions = np.asarray(structure["positions"], dtype=float)
    labels = np.asarray(structure["labels"])
    if positions.shape != (len(labels), 3) or not np.isfinite(positions).all():
        raise ValueError("Invalid coordinate array")
    solutes = np.flatnonzero(labels != host)
    if len(solutes) != 1 or np.count_nonzero(labels == host) != len(labels) - 1:
        raise ValueError("Exactly one substitutional solute required")
    solute = positions[solutes[0]]
    minimum_vector = solute - np.rint(solute / lengths) * lengths
    difference = positions[:, None, :] - positions[None, :, :]
    difference -= np.rint(difference / lengths) * lengths
    radii = np.linalg.norm(difference, axis=2)
    np.fill_diagonal(radii, np.inf)
    images = vacancy_image_distances(solute, structure["cell"], cutoff)
    return {"atoms": len(labels), "perfect_sites": len(labels) + 1,
            "cell_lengths_angstrom": lengths.tolist(), "solute": str(labels[solutes[0]]), "host": host,
            "vacancy_site_fraction": 1 / (len(labels) + 1), "solute_occupied_atom_fraction": 1 / len(labels),
            "solute_reference_vacancy_distance_angstrom": float(np.linalg.norm(minimum_vector)),
            "nearest_atom_distance_angstrom": float(radii.min()), "model_cutoff_angstrom": cutoff,
            "shortest_cell_length_over_twice_cutoff": float(lengths.min() / (2 * cutoff)),
            "vacancy_images_within_solute_cutoff": len(images), "vacancy_image_distances_angstrom": images,
            "reference_vacancy_position_angstrom": [0, 0, 0],
            "distance_scope": "Distance from relaxed solute to the removed ideal lattice site, not a relaxed vacancy center",
            "interpretation": "Geometric periodicity diagnostic only. A finite cutoff does not bound elastic relaxation or many-atom mediated interactions."}


def gather(repository):
    small = repository / "experiments/20261204_dft_sop/small_cell_candidates"
    large = repository / "experiments/20261203/reference_candidates"
    manifest_small = json.loads((small / "manifest.json").read_text(encoding="utf-8"))
    manifest_large = json.loads((large / "candidate_manifest.json").read_text(encoding="utf-8"))
    records = []
    for directory, entries in ((small, manifest_small["candidates"]), (large, manifest_large["candidates"])):
        for entry in entries:
            if directory == large and entry["priority"] != "first: near/far contrast":
                continue
            path = directory / entry["file"]
            expected = entry.get("geometry_sha256", entry.get("sha256"))
            if digest(path) != expected:
                raise ValueError("Geometry provenance mismatch: " + path.name)
            structure = read_poscar(path)
            record = audit_structure(structure, entry["host"])
            record.update(name=path.stem, file=path.relative_to(repository).as_posix(), sha256=expected,
                          arrangement="far" if "far" in path.stem else "near")
            records.append(record)
    return records


def plot(repository, records, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 10, "axes.titlesize": 12})
    figure = plt.figure(figsize=(12, 10), layout="constrained")
    selected = sorted((record for record in records if record["host"] == "Ag"), key=lambda item: (item["atoms"], item["arrangement"] == "far"))
    for index, record in enumerate(selected):
        axis = figure.add_subplot(2, 2, index + 1, projection="3d")
        structure = read_poscar(repository / record["file"])
        lengths = np.asarray(record["cell_lengths_angstrom"])
        positions = np.asarray(structure["positions"]) % lengths
        host_mask = np.asarray(structure["labels"]) == record["host"]
        axis.scatter(*positions[host_mask].T, s=18, color="#8299a4", alpha=.65, label="Ag")
        axis.scatter(*positions[~host_mask].T, s=90, color="#ee9b22", edgecolor="#5d3b00", label="Au solute")
        corners = np.asarray(list(itertools.product((0, 1), repeat=3))) * lengths
        axis.scatter(*corners.T, s=55, facecolors="none", edgecolors="#c44740", linewidths=1.3, label="Vacancy periodic copies")
        for left, right in itertools.combinations(corners, 2):
            if np.count_nonzero(left != right) == 1:
                axis.plot(*np.stack((left, right)).T, color="#b8c4cc", linewidth=.7)
        axis.set(xlabel="x (A)", ylabel="y (A)", zlabel="z (A)")
        axis.set_box_aspect((1, 1, 1))
        axis.view_init(elev=20, azim=35)
        axis.set_title("%d atoms | %s | d(site, solute)=%.3f A\nVacancy fraction %.3f%%; %d vacancy images inside 6 A" %
                       (record["atoms"], record["arrangement"], record["solute_reference_vacancy_distance_angstrom"],
                        record["vacancy_site_fraction"] * 100, record["vacancy_images_within_solute_cutoff"]), pad=15)
        if index == 0:
            axis.legend(loc="upper left", fontsize=8)
    figure.suptitle("Finite-periodic structures are different physical questions\nRed rings are boundary copies of ONE missing site, not eight vacancies", fontsize=15)
    figure.savefig(output / "periodic_cells.png", dpi=160)
    figure.savefig(output / "periodic_cells.svg")
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[1])
    arguments = parser.parse_args()
    output = arguments.repository / "experiments/20261204_dft_sop"
    records = gather(arguments.repository)
    write_json(output / "periodic_geometry.json", {"records": records, "script_sha256": digest(__file__)})
    (output / "figures").mkdir(exist_ok=True)
    plot(arguments.repository, records, output / "figures")
    print(json.dumps([{key: row[key] for key in ("name", "solute_reference_vacancy_distance_angstrom", "vacancy_images_within_solute_cutoff")} for row in records], indent=2))


if __name__ == "__main__":
    main()
