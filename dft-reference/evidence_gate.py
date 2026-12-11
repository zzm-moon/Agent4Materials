"""Offline evidence-state gate; never runs a solver or scheduler."""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path, PurePosixPath

STATES = {"PASS", "PARTIAL", "MISSING", "BLOCKED", "NOT_APPLICABLE"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def decode_json(raw):
    if len(raw) > 4 * 1024 * 1024:
        raise ValueError("JSON file exceeds size limit")

    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key: " + key)
            result[key] = value
        return result

    def invalid_constant(value):
        raise ValueError("non-finite JSON constant: " + value)

    def finite_float(value):
        result = float(value)
        if not math.isfinite(result):
            raise ValueError("non-finite JSON number")
        return result

    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_pairs,
                      parse_constant=invalid_constant, parse_float=finite_float)


def load_json(path):
    with Path(path).open('rb') as source:
        return decode_json(source.read(4 * 1024 * 1024 + 1))


def json_pointer(value, pointer):
    if pointer == '':
        return value
    if not isinstance(pointer, str) or not pointer.startswith('/'):
        raise ValueError('pointer must be empty or start with slash')
    for token in pointer[1:].split('/'):
        if re.search(r'~(?![01])', token):
            raise ValueError('invalid JSON pointer escape')
        token = token.replace('~1', '/').replace('~0', '~')
        if isinstance(value, dict):
            if token not in value:
                raise ValueError('missing JSON pointer key')
            value = value[token]
        elif isinstance(value, list):
            if not re.fullmatch(r'0|[1-9][0-9]*', token):
                raise ValueError('invalid JSON array index')
            index = int(token)
            if index >= len(value):
                raise ValueError('JSON array index out of bounds')
            value = value[index]
        else:
            raise ValueError('JSON pointer traverses scalar')
    return value


def same_json(actual, expected):
    if type(actual) is not type(expected):
        return False
    if isinstance(actual, dict):
        return actual.keys() == expected.keys() and all(same_json(actual[k], expected[k]) for k in actual)
    if isinstance(actual, list):
        return len(actual) == len(expected) and all(same_json(a, b) for a, b in zip(actual, expected))
    return actual == expected


def contained(root, relative):
    if not isinstance(relative, str) or not relative or "\\" in relative or ":" in relative:
        raise ValueError("path must be relative POSIX")
    candidate = PurePosixPath(relative)
    if candidate.is_absolute() or ".." in candidate.parts or str(candidate) != relative:
        raise ValueError("path is non-canonical or escapes root")
    root = Path(root).resolve()
    resolved = (root / relative).resolve()
    if not resolved.is_relative_to(root) or resolved == root:
        raise ValueError("path escapes root")
    return resolved


def validate_manifest(manifest):
    if not isinstance(manifest, dict) or set(manifest) != {"schema_version", "scope", "items"}:
        raise ValueError("manifest keys are schema_version, scope, items")
    if type(manifest["schema_version"]) is not int or manifest["schema_version"] not in (1, 2) or not isinstance(manifest["scope"], str) or not manifest["scope"].strip():
        raise ValueError("unsupported or empty scope")
    items = manifest["items"]
    if not isinstance(items, list) or not items:
        raise ValueError("items must be nonempty")
    seen = set()
    for item in items:
        required = {"id", "status", "required", "summary", "evidence"}
        if manifest["schema_version"] == 2:
            required.add("assertions")
        if not isinstance(item, dict) or set(item) != required:
            raise ValueError("each item requires id, status, required, summary, evidence")
        if not isinstance(item["id"], str) or not item["id"].strip() or item["id"] in seen:
            raise ValueError("item ids must be unique")
        if not isinstance(item["status"], str) or item["status"] not in STATES:
            raise ValueError("unsupported evidence state")
        if type(item["required"]) is not bool or not isinstance(item["summary"], str) or not item["summary"].strip():
            raise ValueError("invalid evidence fields")
        if not isinstance(item["evidence"], list):
            raise ValueError("evidence must be a list")
        for evidence in item["evidence"]:
            if not isinstance(evidence, dict) or set(evidence) != {"root", "path", "sha256"}:
                raise ValueError("evidence requires root, path, sha256")
            if not isinstance(evidence["root"], str) or evidence["root"] not in {"repository", "project"}:
                raise ValueError("unsupported evidence root")
            if not isinstance(evidence["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", evidence["sha256"]):
                raise ValueError("evidence sha256 must be 64 hex characters")
        assertions = item.get("assertions", [])
        if not isinstance(assertions, list):
            raise ValueError('assertions must be a list')
        if manifest['schema_version'] == 2 and item['status'] in {'PASS', 'NOT_APPLICABLE'} and not assertions:
            raise ValueError('v2 positive claims require source assertions')
        for assertion in assertions:
            if not isinstance(assertion, dict) or set(assertion) != {'evidence_index', 'pointer', 'expected'}:
                raise ValueError('assertion requires evidence_index, pointer, expected')
            index = assertion['evidence_index']
            if type(index) is not int or not 0 <= index < len(item['evidence']):
                raise ValueError('invalid evidence index')
            pointer = assertion['pointer']
            if not isinstance(pointer, str) or (pointer and not pointer.startswith('/')) or re.search(r'~(?![01])', pointer):
                raise ValueError('invalid JSON pointer')
            encoded = json.dumps(assertion['expected'], allow_nan=False, ensure_ascii=False).encode('utf-8')
            if not same_json(decode_json(encoded), assertion['expected']):
                raise ValueError('expected must be a JSON value')
        seen.add(item["id"])
    if not any(item['required'] for item in items):
        raise ValueError('at least one required item must be declared')


def audit(manifest, roots):
    validate_manifest(manifest)
    checks = []
    cache = {}
    for item in manifest['items']:
        evidence_results = []
        contents = []
        for evidence in item['evidence']:
            raw = None
            try:
                path = contained(roots[evidence['root']], evidence['path'])
                if path not in cache:
                    cache[path] = path.read_bytes()
                raw = cache[path]
                actual = digest(raw)
                evidence_results.append({**evidence, 'exists': True, 'sha256': actual,
                                         'expected_sha256': evidence['sha256'],
                                         'passed': actual == evidence['sha256']})
            except (KeyError, OSError, ValueError) as error:
                evidence_results.append({**evidence, 'exists': False, 'passed': False,
                                         'error': type(error).__name__})
            contents.append(raw)
        assertion_results = []
        for assertion in item.get('assertions', []):
            try:
                raw = contents[assertion['evidence_index']]
                if raw is None:
                    raise ValueError('assertion source unavailable')
                actual = json_pointer(decode_json(raw), assertion['pointer'])
                assertion_results.append({**assertion, 'actual': actual,
                                          'passed': same_json(actual, assertion['expected'])})
            except (OSError, ValueError, TypeError) as error:
                assertion_results.append({**assertion, 'passed': False, 'error': type(error).__name__})
        integrity_ok = all(r['passed'] for r in evidence_results)
        assertions_ok = all(r['passed'] for r in assertion_results)
        evidence_ok = bool(evidence_results) and integrity_ok
        state_ok = item['status'] in {'PASS', 'NOT_APPLICABLE'}
        passed = integrity_ok and assertions_ok and (not item['required'] or (state_ok and evidence_ok))
        checks.append({'id': item['id'], 'status': item['status'], 'required': item['required'],
                       'passed': passed, 'summary': item['summary'], 'evidence': evidence_results,
                       'assertions': assertion_results})
    snapshot_failures = []
    for path, raw in cache.items():
        try:
            stable = digest(path.read_bytes()) == digest(raw)
        except OSError:
            stable = False
        if not stable:
            snapshot_failures.append(str(path))
    blockers = [c['id'] for c in checks if not c['passed']]
    if snapshot_failures:
        blockers.append('snapshot_changed_during_audit')
    status = 'PASS' if not blockers else 'BLOCKED'
    return {'schema_version': manifest['schema_version'], 'scope': manifest['scope'], 'status': status,
            'scientific_release': status, 'blocking_items': blockers, 'checks': checks,
            'required_item_count': sum(i['required'] for i in manifest['items']),
            'snapshot_stable': not snapshot_failures,
            'snapshot_failure_count': len(snapshot_failures),
            'manifest_sha256': digest(json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode('utf-8')),
            'new_computations': 0, 'scientific_accuracy_accepted': False,
            'limitations': ['Configured states, listed file hashes and explicit JSON assertions only; no independent truth or accuracy validation.',
                            'Summary prose is NOT semantically verified; bind numerical claims with assertions.',
                            'NOT_APPLICABLE needs explicit scientific justification; this tool cannot decide applicability.',
                            'scientific_release is a legacy name for the configured gate only, not scientific approval.',
                            'v1 has no source-value assertions; prefer v2 for new manifests.']}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--repository", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    roots = {"repository": args.repository}
    if args.project_root is not None:
        roots["project"] = args.project_root
    result = audit(load_json(args.manifest), roots)
    result["gate_script_sha256"] = digest(Path(__file__).read_bytes())
    result["manifest_file_sha256"] = digest(args.manifest.read_bytes())
    rendered = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output:
        if args.output.exists():
            raise FileExistsError("refusing to overwrite receipt")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            output.write(rendered)
    else:
        print(rendered, end="")
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
