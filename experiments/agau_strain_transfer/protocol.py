"""Frozen local transfer experiment, not a statistical holdout or new potential."""
import copy
import hashlib
import math
import re


def digest_bytes(data):
    return hashlib.sha256(data).hexdigest()


def read_structure(text):
    cell_text = text.split("CELL_PARAMETERS angstrom\n", 1)[1].splitlines()[:3]
    atom_text = text.split("ATOMIC_POSITIONS angstrom\n", 1)[1].split("K_POINTS", 1)[0]
    atom_lines = [line.split() for line in atom_text.splitlines() if line.strip()]
    frame = dict(cell_angstrom=[[float(value) for value in line.split()] for line in cell_text],
                 labels=[line[0] for line in atom_lines],
                 positions_angstrom=[[float(value) for value in line[1:]] for line in atom_lines])
    validate_structure(frame)
    return frame


def validate_structure(frame):
    if frame["labels"] != ["Ag"] * 30 + ["Au"]:
        raise ValueError("Expected ordered Ag30Au1")
    cell, positions = frame["cell_angstrom"], frame["positions_angstrom"]
    if len(cell) != 3 or len(positions) != 31:
        raise ValueError("Invalid geometry shape")
    if any(len(row) != 3 or any(not math.isfinite(value) for value in row) for row in cell + positions):
        raise ValueError("Invalid or nonfinite coordinates")
    if any(abs(cell[row][column]) > 1e-12 for row in range(3) for column in range(3) if row != column):
        raise ValueError("Only orthogonal cells supported")
    if any(cell[axis][axis] <= 0 for axis in range(3)):
        raise ValueError("Invalid cell lengths")
    minimum = float("inf")
    for first in range(31):
        for second in range(first):
            delta = [positions[first][axis] - positions[second][axis] for axis in range(3)]
            delta = [value - round(value / cell[axis][axis]) * cell[axis][axis]
                     for axis, value in enumerate(delta)]
            minimum = min(minimum, math.sqrt(sum(value * value for value in delta)))
    if minimum < 2.0:
        raise ValueError("Unexpected close contact under periodic boundaries")
    return minimum


def deform(parent, name, scale=1.0, au_shift=0.0):
    if scale not in (0.99, 1.0, 1.01) or au_shift not in (0.0, 0.03):
        raise ValueError("Outside the frozen deformation set")
    frame = copy.deepcopy(parent)
    frame["name"] = name
    frame["cell_angstrom"] = [[value * scale for value in row] for row in parent["cell_angstrom"]]
    frame["positions_angstrom"] = [[value * scale for value in row] for row in parent["positions_angstrom"]]
    frame["positions_angstrom"][-1][0] += au_shift
    frame["linear_scale"] = scale
    frame["volume_ratio"] = scale ** 3
    frame["au_x_shift_angstrom"] = au_shift
    frame["minimum_distance_angstrom"] = validate_structure(frame)
    return frame


def render_input(template, frame, max_seconds=2400):
    validate_structure(frame)
    text, count = re.subn(r"max_seconds=\d+", f"max_seconds={max_seconds}", template)
    if count != 1:
        raise ValueError("Missing unique runtime limit")
    cell = "\n".join(" ".join(f"{value:.13f}" for value in row) for row in frame["cell_angstrom"])
    atoms = "\n".join(label + " " + " ".join(f"{value:.13f}" for value in row)
                      for label, row in zip(frame["labels"], frame["positions_angstrom"]))
    prefix = text.split("CELL_PARAMETERS angstrom\n", 1)[0]
    suffix = "K_POINTS" + text.split("K_POINTS", 1)[1]
    return prefix + "CELL_PARAMETERS angstrom\n" + cell + "\nATOMIC_POSITIONS angstrom\n" + atoms + "\n" + suffix


def force_metrics(predicted, reference):
    if len(predicted) != 31 or len(reference) != 31:
        raise ValueError("Forces must contain 31 atoms")
    differences, vector_errors = [], []
    for prediction, target in zip(predicted, reference):
        if len(prediction) != 3 or len(target) != 3:
            raise ValueError("Forces must contain 3 components per atom")
        if not all(math.isfinite(value) for value in prediction + target):
            raise ValueError("Nonfinite force")
        error = [value - truth for value, truth in zip(prediction, target)]
        differences.extend(error)
        vector_errors.append(math.sqrt(sum(value * value for value in error)))
    return dict(component_rmse_ev_A=math.sqrt(sum(value * value for value in differences) / 93),
                max_component_error_ev_A=max(abs(value) for value in differences),
                max_error_atom_1based=vector_errors.index(max(vector_errors)) + 1,
                reference_component_rms_ev_A=math.sqrt(sum(value * value for row in reference for value in row) / 93),
                max_vector_error_ev_A=max(vector_errors), au_vector_error_ev_A=vector_errors[-1])
