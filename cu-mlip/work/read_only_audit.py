import importlib.metadata
import json
import os
import pathlib
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent
LOGS = ROOT / "environment"
LOGS.mkdir(parents=True, exist_ok=True)
TARGETS = {"deepmd-kit", "deepmd-kit-gpu", "dpgen", "dpdata", "ase", "numpy", "scipy", "tensorflow", "tensorflow-cpu", "torch", "pymatgen", "lammps"}


def run_command(command, timeout=30, input_text=None):
    try:
        input_bytes = input_text.replace("\r\n", "\n").encode("utf-8") if input_text is not None else None
        completed = subprocess.run(command, input=input_bytes, capture_output=True, timeout=timeout)
        return {"command": command, "returncode": completed.returncode, "stdout": completed.stdout.decode("utf-8", errors="replace"), "stderr": completed.stderr.decode("utf-8", errors="replace")}
    except subprocess.TimeoutExpired as error:
        return {"command": command, "timed_out_seconds": timeout, "stdout": str(error.stdout or ""), "stderr": str(error.stderr or "")}


def package_metadata(prefix):
    libraries = [prefix / "Lib" / "site-packages"] + list((prefix / "lib").glob("python*/site-packages"))
    found = {}
    for library in libraries:
        if library.is_dir():
            for distribution in importlib.metadata.distributions(path=[str(library)]):
                name = distribution.metadata.get("Name", "").lower().replace("_", "-")
                if name in TARGETS:
                    found[name] = distribution.version
    return {"prefix": str(prefix), "packages": found}


local = {"checked_at_utc": datetime.now(timezone.utc).isoformat(), "platform": platform.platform(), "python": sys.version, "python_path": sys.executable, "cpu_logical": os.cpu_count()}
local["commands"] = {name: shutil.which(name) for name in ["python", "conda", "dp", "dpgen", "lmp", "lammps", "ssh", "nvidia-smi"]}
prefixes = {pathlib.Path(sys.prefix)}
registry = pathlib.Path.home() / ".conda" / "environments.txt"
if registry.is_file():
    prefixes.update(pathlib.Path(line.strip()) for line in registry.read_text(encoding="utf-8").splitlines() if line.strip())
default_envs = pathlib.Path(sys.prefix) / "envs"
if default_envs.is_dir():
    prefixes.update(path for path in default_envs.iterdir() if path.is_dir())
local["environments_metadata_only"] = [package_metadata(prefix) for prefix in sorted(prefixes) if prefix.exists()]
if local["commands"]["nvidia-smi"]:
    local["gpu_query"] = run_command([local["commands"]["nvidia-smi"], "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"], timeout=15)
(LOGS / "local.json").write_text(json.dumps(local, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(local, ensure_ascii=False, indent=2))

probe = r"""
printf '\n=== IDENTITY ===\n'
date -Is
hostname
id -un
printf '\n=== SYSTEM ===\n'
uname -srmo
getconf _NPROCESSORS_ONLN
free -h | head -n 3
printf '\n=== COMMANDS ===\n'
for command_name in python python3 conda dp dpgen lmp lammps vasp_std pw.x sbatch squeue sinfo nvidia-smi; do
  command -v "$command_name" || true
done
printf '\n=== MODULES ===\n'
if type module >/dev/null 2>&1; then
  module list 2>&1
  module -t avail 2>&1 | grep -Ei '^(deepmd|dpgen|lammps|python|CUDA|vasp|espresso)' | head -n 70
  printf '\n=== SELECTED MODULE DEFINITIONS ===\n'
  if [ "$(hostname)" = "${AUDIT_HPC4_HOST:-hpc4-login}" ]; then
    module show deepmd-kit/2.2.11-cuda11.8 2>&1
    module show deepmd-kit/2.1.0-cpu-py3.9 2>&1
    module show dpgen/0.10.4-py3.9 2>&1
  else
    module show deepmd-kit/3.2.0_tf 2>&1
    module show deepmd-kit/3.2.0_torch 2>&1
  fi
fi
printf '\n=== PARTITIONS READONLY ===\n'
if command -v sinfo >/dev/null 2>&1; then
  sinfo -h -o '%P %a %l %G' | head -n 25
fi
printf '\n=== REGISTERED ENVIRONMENTS ===\n'
if [ -r "$HOME/.conda/environments.txt" ]; then
  cat "$HOME/.conda/environments.txt"
else
  printf 'No readable user conda environment registry\n'
fi
printf '\n=== AUDIT END ===\n'
"""
for host in os.environ.get("AUDIT_SSH_HOSTS", "hpc4,hpc6").split(","):
    command = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=12", "-o", "ConnectionAttempts=1", "-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no", "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=2", host, "bash -s"]
    result = run_command(command, timeout=75, input_text=probe.strip() + "\n")
    result["checked_at_utc"] = datetime.now(timezone.utc).isoformat()
    (LOGS / (host + "_lf.json")).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n===== " + host + " =====\n" + json.dumps(result, ensure_ascii=False, indent=2))
