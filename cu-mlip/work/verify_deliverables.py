import ast
import hashlib
import json
import os
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
problems = []
for source in (ROOT / "work").glob("*.py"):
    ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
for source in (ROOT / "work" / "sources").glob("*manifest.json"):
    for entry in json.loads(source.read_text(encoding="utf-8")):
        if entry.get("status") == "retrieved":
            destination = source.parent / entry["local_file"]
            actual = hashlib.sha256(destination.read_bytes()).hexdigest()
            if actual != entry["sha256"]:
                problems.append("SOURCE_HASH_MISMATCH:" + str(destination))
for host in os.environ.get("AUDIT_SSH_HOSTS", "hpc4,hpc6").split(","):
    record = json.loads((ROOT / "work" / "environment" / (host + "_lf.json")).read_text(encoding="utf-8"))
    if record.get("returncode") != 0 or "AUDIT END" not in record.get("stdout", ""):
        problems.append("REMOTE_AUDIT_INCOMPLETE:" + host)
for document in ROOT.glob("*.md"):
    text = document.read_text(encoding="utf-8")
    if "\ufffd" in text:
        problems.append("REPLACEMENT_CHARACTER:" + str(document))
    if text.count("```") % 2:
        problems.append("UNBALANCED_FENCE:" + str(document))
    if re.search(r"(?i)(BEGIN .*PRIVATE KEY|sk-[A-Za-z0-9]{20,})", text):
        problems.append("POSSIBLE_SECRET:" + str(document))
inventory = []
for artifact in sorted(ROOT.rglob("*")):
    if artifact.is_file() and artifact.name != "delivery_inventory.json":
        payload = artifact.read_bytes()
        inventory.append({"path": str(artifact.relative_to(ROOT)), "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()})
result = {"scope": "File integrity and audit receipts only; no ML inference or physics validation", "file_count": len(inventory), "total_bytes": sum(entry["bytes"] for entry in inventory), "problems": problems, "files": inventory}
(ROOT / "work" / "delivery_inventory.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({key: value for key, value in result.items() if key != "files"}, ensure_ascii=False, indent=2))
raise SystemExit(1 if problems else 0)
