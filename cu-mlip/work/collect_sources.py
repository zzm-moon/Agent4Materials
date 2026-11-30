import base64
import hashlib
import json
import pathlib
import urllib.request
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent / "sources"
ROOT.mkdir(parents=True, exist_ok=True)
MANIFEST = []


def retrieve(url, name, github_contents=False):
    entry = {"url": url, "checked_at_utc": datetime.now(timezone.utc).isoformat(), "local_file": name}
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Cu-MLIP-readonly-audit", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(request, timeout=25) as response:
            payload = response.read(4 * 1024 * 1024 + 1)
            if len(payload) > 4 * 1024 * 1024:
                raise ValueError("Metadata size limit exceeded")
            entry["http_status"] = response.status
        if github_contents:
            metadata = json.loads(payload)
            entry["git_blob_sha"] = metadata["sha"]
            payload = base64.b64decode(metadata["content"])
        (ROOT / name).write_bytes(payload)
        entry.update({"bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest(), "status": "retrieved"})
    except Exception as error:
        entry.update({"status": "failed", "error": str(error)})
    MANIFEST.append(entry)
    print(json.dumps(entry, ensure_ascii=False))
    return entry


commit = "27b91fc56c9897c7867b0613b258b2e3bfa4cbd3"
for source, destination in [
    ("models/Cu-dpgen-model/readme.md", "Cu-dpgen-model.readme.md"),
    ("models/Cu-dpgen-model/index.meta", "Cu-dpgen-model.index.meta"),
    ("datasets/Cu-dpgen/readme.md", "Cu-dpgen-dataset.readme.md"),
    ("datasets/Cu-dpgen/index.meta", "Cu-dpgen-dataset.index.meta"),
    ("models/Cu_fcc_slabs/readme", "Cu_fcc_slabs.readme.md"),
    ("models/Cu_fcc_slabs/index.meta", "Cu_fcc_slabs.index.meta"),
    ("LICENSE.md", "AIS-Square.LICENSE.md"),
]:
    retrieve("https://api.github.com/repos/deepmodeling/AIS-Square/contents/" + source + "?ref=" + commit, destination, github_contents=True)
for repository in ["dpgen", "deepmd-kit"]:
    retrieve("https://api.github.com/repos/deepmodeling/" + repository + "/releases/latest", repository + ".release.json")
    retrieve("https://api.github.com/repos/deepmodeling/" + repository + "/git/trees/master?recursive=1", repository + ".tree.json")
(ROOT / "manifest.json").write_text(json.dumps(MANIFEST, ensure_ascii=False, indent=2), encoding="utf-8")
