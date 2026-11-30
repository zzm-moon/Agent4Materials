import hashlib
import json
import os
import pathlib
import subprocess
import urllib.request
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent
records = []
sources = [
    ("https://docs.deepmodeling.com/projects/deepmd/en/v2.2.11/troubleshooting/model-compatability.html", "deepmd-2.2.11.model-compatibility.html"),
    ("https://docs.deepmodeling.com/projects/deepmd/en/v2.2.11/troubleshooting/howtoset_rcut.html", "deepmd-2.2.11.rcut.html"),
    ("https://docs.deepmodeling.com/projects/deepmd/en/v2.2.11/third-party/ase.html", "deepmd-2.2.11.ase.html"),
    ("https://docs.deepmodeling.com/projects/deepmd/en/v2.2.11/license.html", "deepmd-2.2.11.license.html"),
    ("https://docs.deepmodeling.com/projects/dpgen/en/stable/overview/overview.html", "dpgen.overview.html"),
    ("https://www.aissquare.com/models/detail?name=Cu-dpgen-model&pageType=models", "aissquare.model-page.html"),
]
for url, name in sources:
    entry = {"url": url, "local_file": name, "checked_at_utc": datetime.now(timezone.utc).isoformat()}
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=15) as response:
            payload = response.read(1024 * 1024 + 1)
            if len(payload) > 1024 * 1024:
                raise ValueError("Source size limit exceeded")
            entry["http_status"] = response.status
        (ROOT / "sources" / name).write_bytes(payload)
        entry.update({"status": "retrieved", "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()})
    except Exception as error:
        entry.update({"status": "failed", "error": str(error)})
    records.append(entry)
(ROOT / "sources" / "final_checks_manifest.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(records, ensure_ascii=False, indent=2))

probe = r"""
prefix="${AUDIT_HPC4_SITE_PACKAGES:?set AUDIT_HPC4_SITE_PACKAGES}"
printf '=== NUMPY STATIC VERSION FILES ===\n'
for source_file in "$prefix/numpy/version.py" "$prefix/numpy/_version.py"; do
  if [ -r "$source_file" ]; then
    printf '%s\n' "$source_file"
    grep -n -E '^(__version__|version|short_version|full_version)|"version"' "$source_file" | head -n 10
  fi
done
printf '\n=== TENSORFLOW NUMPY DECLARED REQUIREMENT ===\n'
grep -i '^Requires-Dist: numpy' "$prefix/tensorflow-2.14.0.dist-info/METADATA"
printf '\n=== BIN LINK TARGETS CPU ===\n'
ls -l "${AUDIT_HPC4_CPU_LIB:?set AUDIT_HPC4_CPU_LIB}"/libdeepmd* "${AUDIT_HPC4_CPU_LIB}"/liblammps* 2>/dev/null
printf '\n=== END ===\n'
"""
command = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=12", "-o", "ConnectionAttempts=1", "-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no", os.environ.get("AUDIT_HPC4_SSH_HOST", "hpc4"), "bash -s"]
try:
    completed = subprocess.run(command, input=probe.strip().encode("utf-8") + b"\n", capture_output=True, timeout=30)
    result = {"command": command, "checked_at_utc": datetime.now(timezone.utc).isoformat(), "returncode": completed.returncode, "stdout": completed.stdout.decode("utf-8", errors="replace"), "stderr": completed.stderr.decode("utf-8", errors="replace")}
except subprocess.TimeoutExpired:
    result = {"command": command, "status": "timeout", "timeout_seconds": 30}
(ROOT / "environment" / "HPC4_numpy_static.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(result, ensure_ascii=False, indent=2))
print("REFERENCE_DERIVED_A_ANGSTROM", (4 * 12.004) ** (1 / 3))
