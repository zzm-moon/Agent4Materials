import json
import os
import pathlib
import subprocess
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent / "environment"
probe = r"""
printf '\n=== IDENTITY ===\n'
date -Is
hostname
if [ "$(hostname)" = "${AUDIT_HPC4_HOST:-hpc4-login}" ]; then
  prefixes="${AUDIT_HPC4_PREFIXES:?set AUDIT_HPC4_PREFIXES}"
else
  prefixes="${AUDIT_HPC6_PREFIXES:?set AUDIT_HPC6_PREFIXES}"
fi
for prefix in $prefixes; do
  printf '\n=== PREFIX %s ===\n' "$prefix"
  for executable in python python3 dp dpgen lmp lmp_mpi; do
    if [ -e "$prefix/bin/$executable" ]; then ls -l "$prefix/bin/$executable"; fi
  done
  for metadata in "$prefix"/lib/python*/site-packages/{deepmd_kit,deepmd_kit_gpu,ase,dpdata,dpgen,tensorflow,tensorflow_cpu,numpy,scipy,torch,pymatgen}-*.dist-info/METADATA; do
    if [ -r "$metadata" ]; then
      printf '%s\n' "$metadata"
      grep -m 1 '^Name:' "$metadata"
      grep -m 1 '^Version:' "$metadata"
    fi
  done
  for metadata in "$prefix"/conda-meta/{deepmd-kit,libdeepmd,lammps,ase,dpdata,dpgen,tensorflow}*.json; do
    if [ -r "$metadata" ]; then basename "$metadata"; fi
  done
done
printf '\n=== VASP MODULE NAMES ONLY ===\n'
if type module >/dev/null 2>&1; then module -t avail vasp 2>&1 | head -n 15; fi
printf '\n=== METADATA AUDIT END ===\n'
"""
for host in os.environ.get("AUDIT_SSH_HOSTS", "hpc4,hpc6").split(","):
    command = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=12", "-o", "ConnectionAttempts=1", "-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no", host, "bash -s"]
    try:
        completed = subprocess.run(command, input=probe.strip().encode("utf-8") + b"\n", capture_output=True, timeout=45)
        result = {"checked_at_utc": datetime.now(timezone.utc).isoformat(), "command": command, "returncode": completed.returncode, "stdout": completed.stdout.decode("utf-8", errors="replace"), "stderr": completed.stderr.decode("utf-8", errors="replace")}
    except subprocess.TimeoutExpired:
        result = {"command": command, "status": "timeout", "timeout_seconds": 45}
    (ROOT / (host + "_packages.json")).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
