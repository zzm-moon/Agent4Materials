"""Audit explicit, versioned report claims against local JSON evidence.

No solver, scheduler, network, subprocess or model invocation. This is a
selected-claim consistency check, NOT a general natural-language truth detector.
The manifest is trusted configuration. JSON facts are observations from saved
receipts, not independent authentication of those receipts.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import re
import sys

MAX_BYTES = 2 * 1024 * 1024


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load_json(text):
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('duplicate JSON key: ' + key)
            result[key] = value
        return result
    def invalid_constant(value):
        raise ValueError('non-finite JSON constant: ' + value)
    def finite_float(value):
        result = float(value)
        if not math.isfinite(result):
            raise ValueError('non-finite JSON number')
        return result
    return json.loads(text, object_pairs_hook=unique_pairs,
                      parse_constant=invalid_constant, parse_float=finite_float)


def strict_equal(actual, expected):
    if type(actual) is not type(expected):
        return False
    if isinstance(actual, dict):
        return actual.keys() == expected.keys() and all(
            strict_equal(actual[k], expected[k]) for k in actual)
    if isinstance(actual, list):
        return len(actual) == len(expected) and all(
            strict_equal(a, b) for a, b in zip(actual, expected))
    return actual == expected


def pointer(value, path):
    if path == '':
        return value
    if not isinstance(path, str) or not path.startswith('/'):
        raise ValueError('JSON pointer must start with /')
    for raw in path[1:].split('/'):
        if re.search(r'~(?![01])', raw):
            raise ValueError('invalid JSON pointer escape')
        key = raw.replace('~1', '/').replace('~0', '~')
        if isinstance(value, dict):
            if key not in value:
                raise ValueError('missing JSON key: ' + key)
            value = value[key]
        elif isinstance(value, list):
            if not re.fullmatch(r'0|[1-9][0-9]*', key) or int(key) >= len(value):
                raise ValueError('invalid JSON array index: ' + key)
            value = value[int(key)]
        else:
            raise ValueError('JSON pointer traverses a scalar')
    return value


def contained(root, relative):
    if not isinstance(relative, str) or not relative or '\\' in relative or ':' in relative:
        raise ValueError('use a nonempty relative POSIX path')
    p = PurePosixPath(relative)
    if p.is_absolute() or '..' in p.parts or str(p) != relative:
        raise ValueError('non-canonical or escaping path')
    root = Path(root).resolve()
    resolved = (root / relative).resolve()
    if not resolved.is_relative_to(root) or resolved == root:
        raise ValueError('path escapes its declared root')
    return resolved


def scope_text(text, scope):
    if strict_equal(scope, {'whole_file': True}):
        return text, 0
    if not isinstance(scope, dict) or set(scope) != {'start', 'end'}:
        raise ValueError('scope requires whole_file=true or unique start/end')
    start, end = scope['start'], scope['end']
    if not isinstance(start, str) or not start or text.count(start) != 1:
        raise ValueError('scope start must occur exactly once')
    begin = text.index(start)
    if end is None:
        finish = len(text)
    else:
        if not isinstance(end, str) or not end or text.count(end) != 1:
            raise ValueError('scope end must occur exactly once')
        finish = text.index(end)
        if finish <= begin:
            raise ValueError('scope end precedes start')
    return text[begin:finish], begin


def keys(obj, required, optional=()):
    if not isinstance(obj, dict) or not set(required) <= obj.keys() or obj.keys() - set(required) - set(optional):
        raise ValueError('invalid configuration keys; expected ' + ','.join(required))


def validate_manifest(manifest):
    keys(manifest, ('schema_version', 'scope', 'sources', 'facts', 'documents'))
    if type(manifest['schema_version']) is not int or manifest['schema_version'] != 1:
        raise ValueError('unsupported manifest schema')
    if not isinstance(manifest['scope'], str) or not manifest['scope']:
        raise ValueError('audit scope must be explicit')
    for group in ('sources', 'facts', 'documents'):
        if not isinstance(manifest[group], list) or not manifest[group]:
            raise ValueError(group + ' must be nonempty')
        ids = [item.get('id') if isinstance(item, dict) else None for item in manifest[group]]
        if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
            raise ValueError(group + ' IDs must be unique strings')
    source_ids = {s['id'] for s in manifest['sources']}
    fact_ids = {f['id'] for f in manifest['facts']}
    for spec in manifest['sources'] + manifest['documents']:
        if not isinstance(spec.get('root'), str) or not spec['root'] or not isinstance(spec.get('path'), str):
            raise ValueError('root/path must be strings')
    for source in manifest['sources']:
        keys(source, ('id', 'root', 'path'))
    for fact in manifest['facts']:
        keys(fact, ('id', 'source', 'pointer', 'expected'))
        if not isinstance(fact['source'], str) or fact['source'] not in source_ids:
            raise ValueError('unknown fact source')
        if not isinstance(fact['pointer'], str):
            raise ValueError('pointer must be a string')
        if type(fact['expected']) is float and not math.isfinite(fact['expected']):
            raise ValueError('expected fact must be finite')
        if type(fact['expected']) not in (str, int, float, bool, type(None)):
            raise ValueError('facts must be scalar')
    for document in manifest['documents']:
        keys(document, ('id', 'root', 'path', 'scope', 'rules'))
        if not isinstance(document['rules'], list) or not document['rules']:
            raise ValueError('document rules must be nonempty')
        seen = set()
        for rule in document['rules']:
            keys(rule, ('id', 'kind'), ('text', 'pattern', 'fact'))
            if not isinstance(rule['id'], str) or not rule['id'] or rule['id'] in seen:
                raise ValueError('rule IDs must be unique strings')
            seen.add(rule['id'])
            if rule['kind'] in ('required_literal', 'review_literal'):
                keys(rule, ('id', 'kind', 'text'))
                if not isinstance(rule['text'], str) or not rule['text']:
                    raise ValueError('empty text rule')
            elif rule['kind'] == 'integer_matches_fact':
                keys(rule, ('id', 'kind', 'pattern', 'fact'))
                if not isinstance(rule['fact'], str) or rule['fact'] not in fact_ids:
                    raise ValueError('unknown fact in text rule')
                if not isinstance(rule['pattern'], str) or not rule['pattern']:
                    raise ValueError('empty pattern')
                if re.compile(rule['pattern']).groupindex != {'value': 1}:
                    raise ValueError('numeric rule needs exactly one named value group')
                if re.compile(rule['pattern']).groups != 1:
                    raise ValueError('unexpected capture group')
            else:
                raise ValueError('unknown text rule kind')


def audit(manifest, roots):
    validate_manifest(manifest)
    checks, files, cache, facts = [], [], {}, {}
    cache_labels = {}
    def read(spec):
        if spec['root'] not in roots:
            raise ValueError('required root unavailable: ' + spec['root'])
        path = contained(roots[spec['root']], spec['path'])
        if path not in cache:
            if path.stat().st_size > MAX_BYTES:
                raise ValueError('file exceeds size cap')
            data = path.read_bytes()
            if len(data) > MAX_BYTES:
                raise ValueError('file exceeds size cap')
            cache[path] = data
            cache_labels[path] = spec['root'] + ':' + spec['path']
        data = cache[path]
        files.append({'id': spec['id'], 'root': spec['root'], 'path': spec['path'],
                      'bytes': len(data), 'sha256': digest(data)})
        return data.decode('utf-8-sig')
    def check(identifier, passed, **details):
        checks.append({'id': identifier, 'passed': passed, **details})
    sources = {}
    for source in manifest['sources']:
        try:
            sources[source['id']] = load_json(read(source))
            check('source:' + source['id'], True)
        except (OSError, ValueError, UnicodeError) as error:
            check('source:' + source['id'], False, error=type(error).__name__)
    for fact in manifest['facts']:
        try:
            actual = pointer(sources[fact['source']], fact['pointer'])
            facts[fact['id']] = actual
            check('fact:' + fact['id'], strict_equal(actual, fact['expected']),
                  source=fact['source'], pointer=fact['pointer'],
                  actual=actual, expected=fact['expected'])
        except (KeyError, ValueError) as error:
            check('fact:' + fact['id'], False, error=str(error))
    for document in manifest['documents']:
        try:
            text = read(document)
            selected, offset = scope_text(text, document['scope'])
            check('scope:' + document['id'], True,
                  start_line=text[:offset].count('\n') + 1,
                  end_line=text[:offset+len(selected)].count('\n') + 1)
        except (OSError, ValueError, UnicodeError) as error:
            check('scope:' + document['id'], False, error=type(error).__name__)
            continue
        for rule in document['rules']:
            identifier = 'text:' + document['id'] + ':' + rule['id']
            if rule['kind'] in ('required_literal', 'review_literal'):
                matches = list(re.finditer(re.escape(rule['text']), selected))
                passed = bool(matches) if rule['kind'] == 'required_literal' else not matches
                check(identifier, passed, kind=rule['kind'],
                      review_required=rule['kind'] == 'review_literal' and bool(matches),
                      lines=[text[:offset+m.start()].count('\n')+1 for m in matches])
            else:
                matches = list(re.finditer(rule['pattern'], selected))
                values = [m.group('value') for m in matches]
                expected = facts.get(rule['fact'])
                valid = type(expected) is int and bool(values) and all(
                    re.fullmatch(r'[0-9]+', value or '') and int(value) == expected
                    for value in values)
                check(identifier, bool(valid), kind=rule['kind'], fact=rule['fact'],
                      expected=expected, observed=values,
                      lines=[text[:offset+m.start()].count('\n')+1 for m in matches])
    for path, original in cache.items():
        try:
            stable = path.stat().st_size == len(original) and digest(path.read_bytes()) == digest(original)
        except OSError:
            stable = False
        relative = cache_labels[path]
        check('snapshot_stable:' + relative, stable)
    failures = [c for c in checks if not c['passed']]
    return {'schema_version': 1, 'status': 'PASS_SELECTED_CLAIMS' if not failures else 'FAIL_REVIEW_REQUIRED',
            'scope': manifest['scope'], 'check_count': len(checks), 'failed_count': len(failures),
            'checks': checks, 'files': files,
            'manifest_sha256': digest(json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode('utf-8')),
            'scientific_accuracy_accepted': False, 'new_computations': 0,
            'limitations': ['Only configured facts and text spans are checked; arbitrary prose may escape rules.',
                           'Review phrases are conservative flags, not semantic judgments; quotes can be flagged.',
                           'Historical reports outside selected spans are not silently promoted to current evidence.',
                           'Hashes identify this local snapshot, not independent provenance authentication.',
                           'Passing software checks cannot repair MPI or validate model accuracy.']}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--repository', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--project-root', type=Path)
    parser.add_argument('--output', type=Path, help='Create a NEW receipt; never overwrite existing evidence')
    args = parser.parse_args(argv)
    try:
        roots = {'repository': args.repository}
        if args.project_root is not None:
            roots['project'] = args.project_root
        manifest = load_json(args.manifest.read_text(encoding='utf-8-sig'))
        result = audit(manifest, roots)
        result['audit_script_sha256'] = digest(Path(__file__).read_bytes())
        result['manifest_file_sha256'] = digest(args.manifest.read_bytes())
        rendered = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
        if args.output:
            with args.output.open('x', encoding='utf-8', newline='\n') as output:
                output.write(rendered)
        print(rendered, end='')
        return 0 if result['failed_count'] == 0 else 1
    except (OSError, ValueError, TypeError, re.error) as error:
        print(json.dumps({'status': 'CONFIGURATION_OR_IO_ERROR', 'error_type': type(error).__name__}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
