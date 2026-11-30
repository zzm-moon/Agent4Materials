import base64
import hashlib
import json
import pathlib
import urllib.request
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent / "sources"
manifest = []
for label in ["Cu-dpgen-model", "Cu-dpgen-dataset"]:
    link = next(line[6:] for line in (ROOT / (label + ".index.meta")).read_text(encoding="utf-8").splitlines() if line.startswith("Link: "))
    request = urllib.request.Request(link, method="HEAD")
    result = {"source": label, "url": link, "method": "HEAD", "checked_at_utc": datetime.now(timezone.utc).isoformat(), "body_downloaded": False}
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            result.update({"http_status": response.status, "headers": dict(response.headers.items())})
    except Exception as error:
        result["error"] = str(error)
    manifest.append(result)

sources = [
    ("https://api.github.com/repos/deepmodeling/deepmd-kit/contents/doc/troubleshooting/model-compatability.md?ref=v2.2.11", "deepmd-2.2.11.model-compatibility.md", True),
    ("https://api.github.com/repos/deepmodeling/deepmd-kit/contents/doc/third-party/ase.md?ref=v2.2.11", "deepmd-2.2.11.ase.md", True),
    ("https://api.github.com/repos/deepmodeling/deepmd-kit/contents/doc/faq/rcut.md?ref=v2.2.11", "deepmd-2.2.11.rcut.md", True),
    ("https://api.github.com/repos/deepmodeling/dpgen/contents/examples/init/cu.surf.hcp.111.json?ref=0b9acec837474d2a93fa010598472feb8f69f82a", "dpgen.cu-surface-example.json", True),
    ("https://api.github.com/repos/deepmodeling/dpgen/license?ref=v0.14.0", "dpgen.LICENSE", True),
    ("https://api.github.com/repos/deepmodeling/deepmd-kit/license?ref=v2.2.11", "deepmd-2.2.11.LICENSE", True),
    ("https://arxiv.org/html/1910.12690v1", "dpgen-paper-1910.12690v1.html", False),
]
for url, name, github in sources:
    entry = {"url": url, "local_file": name, "checked_at_utc": datetime.now(timezone.utc).isoformat()}
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Cu-MLIP-readonly-audit"})
        with urllib.request.urlopen(request, timeout=25) as response:
            payload = response.read(2 * 1024 * 1024 + 1)
            if len(payload) > 2 * 1024 * 1024:
                raise ValueError("Source size limit exceeded")
        if github:
            document = json.loads(payload)
            entry["git_blob_sha"] = document["sha"]
            payload = base64.b64decode(document["content"])
        (ROOT / name).write_bytes(payload)
        entry.update({"status": "retrieved", "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()})
    except Exception as error:
        entry.update({"status": "failed", "error": str(error)})
    manifest.append(entry)
(ROOT / "details_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(manifest, ensure_ascii=False, indent=2))
