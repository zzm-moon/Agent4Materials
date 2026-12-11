"""Tests for the offline evidence release gate."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import evidence_gate as gate


class EvidenceGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        evidence = self.root / "facts.json"
        evidence.write_text('{"ok": true}\n', encoding="utf-8")
        self.manifest = {
            "schema_version": 1,
            "scope": "synthetic gate",
            "items": [
                {"id": "software", "status": "PASS", "required": True,
                 "summary": "offline tests", "evidence": [{"root": "repository", "path": "facts.json", "sha256": gate.digest(evidence.read_bytes())}]},
                {"id": "physics", "status": "PARTIAL", "required": True,
                 "summary": "limited reference", "evidence": [{"root": "repository", "path": "facts.json", "sha256": gate.digest(evidence.read_bytes())}]},
                {"id": "plan", "status": "MISSING", "required": False,
                 "summary": "not needed", "evidence": []},
            ],
        }

    def test_partial_required_blocks_scientific_release(self):
        result = gate.audit(self.manifest, {"repository": self.root})
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["scientific_release"], "BLOCKED")
        self.assertEqual(result["blocking_items"], ["physics"])
        self.assertFalse(result["scientific_accuracy_accepted"])

    def test_optional_missing_does_not_block(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["items"][1]["required"] = False
        result = gate.audit(manifest, {"repository": self.root})
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["blocking_items"], [])

    def test_not_applicable_requires_evidence(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["items"][1]["status"] = "NOT_APPLICABLE"
        result = gate.audit(manifest, {"repository": self.root})
        self.assertEqual(result["status"], "PASS")

    def test_missing_evidence_blocks_pass_claim(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["items"][0]["evidence"][0]["sha256"] = "0" * 64
        result = gate.audit(manifest, {"repository": self.root})
        self.assertEqual(result["blocking_items"], ["software", "physics"])

    def test_duplicate_ids_rejected(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["items"][1]["id"] = "software"
        with self.assertRaises(ValueError):
            gate.audit(manifest, {"repository": self.root})

    def test_path_helper_rejects_escape(self):
        with self.assertRaises(ValueError):
            gate.contained(self.root, "../outside.json")
        with self.assertRaises(ValueError):
            gate.contained(self.root, "C:/outside.json")

    def test_main_writes_new_receipt_and_returns_blocked(self):
        manifest_path = self.root / "manifest.json"
        receipt_path = self.root / "receipt.json"
        manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")
        code = gate.main([str(manifest_path), "--repository", str(self.root), "--output", str(receipt_path)])
        self.assertEqual(code, 2)
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt["status"], "BLOCKED")
        with self.assertRaises(FileExistsError):
            gate.main([str(manifest_path), "--repository", str(self.root), "--output", str(receipt_path)])



class EvidenceGateV2Tests(unittest.TestCase):
    setUp = EvidenceGateTests.setUp

    def v2(self):
        m = copy.deepcopy(self.manifest)
        m['schema_version'] = 2
        for item in m['items']:
            item['assertions'] = ([{'evidence_index': 0, 'pointer': '/ok', 'expected': True}]
                                  if item['evidence'] else [])
        return m

    def test_v2_pass_still_not_accuracy(self):
        m = self.v2()
        m['items'][1]['status'] = 'PASS'
        r = gate.audit(m, {'repository': self.root})
        self.assertEqual(r['status'], 'PASS')
        self.assertFalse(r['scientific_accuracy_accepted'])
        self.assertEqual(r['new_computations'], 0)

    def test_false_assertion_blocks_even_with_correct_hash(self):
        m = self.v2()
        m['items'][0]['assertions'][0]['expected'] = False
        r = gate.audit(m, {'repository': self.root})
        self.assertIn('software', r['blocking_items'])
        self.assertTrue(r['checks'][0]['evidence'][0]['passed'])

    def test_bool_cannot_equal_integer(self):
        m = self.v2()
        m['items'][0]['assertions'][0]['expected'] = 1
        self.assertIn('software', gate.audit(m, {'repository': self.root})['blocking_items'])

    def test_missing_pointer_blocks(self):
        m = self.v2()
        m['items'][0]['assertions'][0]['pointer'] = '/absent'
        self.assertIn('software', gate.audit(m, {'repository': self.root})['blocking_items'])

    def test_positive_v2_claim_requires_assertions(self):
        m = self.v2()
        m['items'][0]['assertions'] = []
        with self.assertRaises(ValueError): gate.audit(m, {'repository': self.root})

    def test_optional_corrupt_evidence_not_silently_accepted(self):
        m = self.v2()
        m['items'][1]['required'] = False
        m['items'][1]['evidence'][0]['sha256'] = '0' * 64
        self.assertIn('physics', gate.audit(m, {'repository': self.root})['blocking_items'])

    def test_no_required_items_rejected(self):
        m = self.v2()
        for item in m['items']: item['required'] = False
        with self.assertRaises(ValueError): gate.audit(m, {'repository': self.root})

    def test_boolean_schema_rejected(self):
        m = self.v2(); m['schema_version'] = True
        with self.assertRaises(ValueError): gate.validate_manifest(m)

    def test_float_schema_rejected(self):
        m = self.v2(); m['schema_version'] = 2.0
        with self.assertRaises(ValueError): gate.validate_manifest(m)

    def test_unhashable_status_rejected(self):
        m = self.v2(); m['items'][0]['status'] = []
        with self.assertRaises(ValueError): gate.validate_manifest(m)

    def test_signed_hex_rejected(self):
        m = self.v2(); m['items'][0]['evidence'][0]['sha256'] = '+' + '0'*63
        with self.assertRaises(ValueError): gate.validate_manifest(m)

    def test_bad_assertion_index_rejected(self):
        for index in (True, -1, 1, 0.0):
            with self.subTest(index=index):
                m = self.v2(); m['items'][0]['assertions'][0]['evidence_index'] = index
                with self.assertRaises(ValueError): gate.validate_manifest(m)

    def test_invalid_pointer_escape_rejected(self):
        m = self.v2(); m['items'][0]['assertions'][0]['pointer'] = '/bad~2'
        with self.assertRaises(ValueError): gate.validate_manifest(m)

    def test_duplicate_json_keys_rejected(self):
        with self.assertRaises(ValueError): gate.decode_json(b'{"ok":true,"ok":false}')

    def test_nonfinite_numbers_rejected(self):
        for token in ('NaN', 'Infinity', '-Infinity', '1e9999'):
            with self.subTest(token=token):
                with self.assertRaises(ValueError): gate.decode_json(('{"x":'+token+'}').encode())

    def test_oversized_json_rejected(self):
        with self.assertRaises(ValueError): gate.decode_json(b' ' * (4*1024*1024+1))

    def test_expected_nan_rejected(self):
        m = self.v2(); m['items'][0]['assertions'][0]['expected'] = float('nan')
        with self.assertRaises(ValueError): gate.validate_manifest(m)

    def test_pointer_escape_and_list(self):
        self.assertEqual(gate.json_pointer({'a/b': {'~': [19]}}, '/a~1b/~0/0'), 19)
        self.assertEqual(gate.json_pointer({'x': 2}, ''), {'x': 2})

    def test_pointer_list_bounds(self):
        for p in ('/-1', '/01', '/1', '/-', '/bad'):
            with self.subTest(pointer=p):
                with self.assertRaises(ValueError): gate.json_pointer([1], p)

    def test_scalar_traversal_rejected(self):
        with self.assertRaises(ValueError): gate.json_pointer({'x': 1}, '/x/y')

    def test_nested_type_equality(self):
        self.assertTrue(gate.same_json({'a': [None, True, 2]}, {'a': [None, True, 2]}))
        self.assertFalse(gate.same_json({'a': [True]}, {'a': [1]}))
        self.assertFalse(gate.same_json({'a': 1}, {'a': 1.0}))

    def test_invalid_source_json_blocks(self):
        m = self.v2(); p = self.root/'facts.json'; p.write_bytes(b'{invalid}')
        for item in m['items']:
            for e in item['evidence']: e['sha256'] = gate.digest(p.read_bytes())
        r = gate.audit(m, {'repository': self.root})
        self.assertIn('software', r['blocking_items'])
        self.assertTrue(r['checks'][0]['evidence'][0]['passed'])

    def test_required_not_applicable_without_evidence_blocks(self):
        m = copy.deepcopy(self.manifest); m['items'][1]['status'] = 'NOT_APPLICABLE'
        m['items'][1]['evidence'] = []
        self.assertIn('physics', gate.audit(m, {'repository': self.root})['blocking_items'])

    def test_snapshot_mutation_blocks(self):
        m = self.v2(); original = Path.read_bytes; calls = 0
        target = (self.root/'facts.json').resolve()
        def read(path):
            nonlocal calls
            if path.resolve() == target:
                calls += 1
                if calls > 1: return b'{"ok": false}'
            return original(path)
        with patch.object(Path, 'read_bytes', read):
            r = gate.audit(m, {'repository': self.root})
        self.assertFalse(r['snapshot_stable'])
        self.assertIn('snapshot_changed_during_audit', r['blocking_items'])

    def test_all_nonpassing_required_states_block(self):
        for status in ('PARTIAL','MISSING','BLOCKED'):
            with self.subTest(status=status):
                m=self.v2(); m['items'][1]['status']=status
                self.assertIn('physics',gate.audit(m,{'repository':self.root})['blocking_items'])

    def test_missing_root_blocks(self):
        m=self.v2(); m['items'][0]['evidence'][0]['root']='project'
        self.assertIn('software',gate.audit(m,{'repository':self.root})['blocking_items'])

    def test_v2_cli_create_only(self):
        p=self.root/'v2.json'; o=self.root/'v2_receipt.json'
        p.write_text(json.dumps(self.v2()),encoding='utf-8')
        args=[str(p),'--repository',str(self.root),'--output',str(o)]
        self.assertEqual(gate.main(args),2)
        before=o.read_bytes()
        with self.assertRaises(FileExistsError): gate.main(args)
        self.assertEqual(o.read_bytes(),before)


if __name__ == "__main__":
    unittest.main()
