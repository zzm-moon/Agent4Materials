"""Run one materials task through a fixed, replaceable workflow."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class MaterialTask:
    name: str
    system: str
    stage: int
    temperature_k: float
    max_cpu_hours: float
    question: str = ""
    notes: str = ""


def load_task(path: Path) -> MaterialTask:
    data: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or "=" not in line:
            continue
        key, value = line.split("=", 1)
        data[key.strip()] = value.strip().strip('"')
    return MaterialTask(
        name=data["name"],
        system=data["system"],
        stage=int(data["stage"]),
        temperature_k=float(data["temperature_k"]),
        max_cpu_hours=float(data["max_cpu_hours"]),
        question=data.get("question", ""),
        notes=data.get("notes", ""),
    )


def run_simulation(task: MaterialTask) -> dict[str, str]:
    """Placeholder for the external simulation program."""
    return {
        "status": "not_run",
        "reason": "计算程序尚未接入。本步只保留任务记录。",
        "system": task.system,
    }


def review(task: MaterialTask, simulation: dict[str, str]) -> dict[str, str]:
    if simulation["status"] != "completed":
        return {
            "advance": "no",
            "next_stage": str(task.stage),
            "reason": "本轮计算未完成，不提高体系复杂度。",
        }
    return {
        "advance": "review_required",
        "next_stage": str(task.stage + 1),
        "reason": "计算完成后，先人工确认资源消耗，再进入更高复杂度。",
    }


def run(task_path: Path, output_root: Path) -> Path:
    task = load_task(task_path)
    if task.max_cpu_hours <= 0:
        raise ValueError("max_cpu_hours 必须大于 0")
    simulation = run_simulation(task)
    decision = review(task, simulation)
    destination = output_root / task.name
    destination.mkdir(parents=True, exist_ok=True)
    record = {
        "task": asdict(task),
        "simulation": simulation,
        "review": decision,
    }
    result = destination / "record.json"
    result.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="运行一轮 Agent4Materials 任务")
    parser.add_argument("task", type=Path, help="材料任务文件，TOML 风格的 key = value")
    parser.add_argument("--output", type=Path, default=Path("outputs"))
    args = parser.parse_args()
    print(run(args.task, args.output))


if __name__ == "__main__":
    main()
