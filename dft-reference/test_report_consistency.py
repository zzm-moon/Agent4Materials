"""Synthetic consistency fixtures: no new solver or scientific results."""
import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import report_consistency as rc

class ReportConsistencyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.data = {'n': 30, 'ok': False, 'missing': None, 'a/b': {'~': [7]}}
        self.write_json(self.data)
        self.report = '## Current\nReparsed: 30/30 accepted\nRoot unresolved.\n## History\nInitially 26/30.\n'
        self.write_report(self.report)
        self.manifest = dict(schema_version=1, scope='Synthetic current claim only',
            sources=[dict(id='evidence', root='repository', path='facts.json')],
            facts=[dict(id='count', source='evidence', pointer='/n', expected=30),
                   dict(id='ok', source='evidence', pointer='/ok', expected=False),
                   dict(id='missing', source='evidence', pointer='/missing', expected=None)],
            documents=[dict(id='report', root='repository', path='report.md',
                scope=dict(start='## Current', end='## History'), rules=[
                    dict(id='count', kind='integer_matches_fact', pattern=r'Reparsed: (?P<value>[0-9]+)/30 accepted', fact='count'),
                    dict(id='limit', kind='required_literal', text='Root unresolved.'),
                    dict(id='overclaim', kind='review_literal', text='MPI repaired')])])
    def write_json(self, data):
        (self.root/'facts.json').write_text(json.dumps(data),encoding='utf-8')
    def write_report(self, text):
        (self.root/'report.md').write_text(text,encoding='utf-8')
    def run_audit(self):return rc.audit(self.manifest, {'repository':self.root})
    def assert_fails(self):self.assertGreater(self.run_audit()['failed_count'],0)
    def test_clean_selected_claims_pass(self):
        result=self.run_audit()
        self.assertEqual(result['status'],'PASS_SELECTED_CLAIMS')
        self.assertFalse(result['scientific_accuracy_accepted'])
        self.assertEqual(result['new_computations'],0)
    def test_history_not_current(self):
        self.write_report(self.report+'Historical MPI repaired in earlier run.\n')
        self.assertEqual(self.run_audit()['failed_count'],0)
    def test_wrong_current_numerator_rejected(self):
        self.write_report(self.report.replace('30/30','29/30'));self.assert_fails()
    def test_wrong_current_denominator_rejected(self):
        self.write_report(self.report.replace('30/30','30/31'));self.assert_fails()
    def test_duplicate_contradictory_current_claim_rejected(self):
        self.write_report(self.report.replace('## History','Reparsed: 29/30 accepted\n## History'));self.assert_fails()
    def test_deleted_claim_not_vacuous_pass(self):
        self.write_report(self.report.replace('Reparsed: 30/30 accepted',''));self.assert_fails()
    def test_removed_caveat_rejected(self):
        self.write_report(self.report.replace('Root unresolved.','Root proven.'));self.assert_fails()
    def test_overclaim_requires_review(self):
        self.write_report(self.report.replace('## History','MPI repaired\n## History'))
        self.assertTrue(any(c.get('review_required') for c in self.run_audit()['checks']))
    def test_quoted_overclaim_conservatively_flagged(self):
        self.write_report(self.report.replace('## History','Do not claim "MPI repaired".\n## History'));self.assert_fails()
    def test_missing_scope_start_rejected(self):
        self.write_report(self.report.replace('## Current','## Renamed'));self.assert_fails()
    def test_duplicate_scope_start_rejected(self):
        self.write_report('## Current\n'+self.report);self.assert_fails()
    def test_duplicate_scope_end_rejected(self):
        self.write_report(self.report+'## History\n');self.assert_fails()
    def test_scope_reversal_rejected(self):
        self.manifest['documents'][0]['scope']={'start':'## History','end':'## Current'};self.assert_fails()
    def test_numeric_boolean_fact_rejected(self):
        self.data['n']=True;self.write_json(self.data);self.assert_fails()
    def test_false_not_integer_zero(self):
        self.data['ok']=0;self.write_json(self.data);self.assert_fails()
    def test_null_not_zero(self):
        self.data['missing']=0;self.write_json(self.data);self.assert_fails()
    def test_missing_pointer_not_null(self):
        del self.data['missing'];self.write_json(self.data);self.assert_fails()
    def test_duplicate_json_keys_rejected(self):
        (self.root/'facts.json').write_text('{"n":30,"n":31}');self.assert_fails()
    def test_nonfinite_json_rejected(self):
        for value in ('NaN','Infinity','-Infinity','1e999'):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):rc.load_json('{"n":'+value+'}')
    def test_duplicate_ids_rejected(self):
        self.manifest['facts'].append(copy.deepcopy(self.manifest['facts'][0]))
        with self.assertRaises(ValueError):self.run_audit()
    def test_unknown_rule_kind_rejected(self):
        self.manifest['documents'][0]['rules'][0]['kind']='optional_match'
        with self.assertRaises(ValueError):self.run_audit()
    def test_empty_manifest_groups_rejected(self):
        for key in ('sources','facts','documents'):
            m=copy.deepcopy(self.manifest);m[key]=[]
            with self.subTest(key=key),self.assertRaises(ValueError):rc.audit(m,{'repository':self.root})
    def test_unknown_rule_fact_rejected(self):
        self.manifest['documents'][0]['rules'][0]['fact']='absent'
        with self.assertRaises(ValueError):self.run_audit()
    def test_unknown_config_key_rejected(self):
        self.manifest['documents'][0]['rules'][0]['skip']=True
        with self.assertRaises(ValueError):self.run_audit()
    def test_no_capture_regex_rejected(self):
        self.manifest['documents'][0]['rules'][0]['pattern']='30'
        with self.assertRaises(ValueError):self.run_audit()
    def test_empty_pattern_rejected(self):
        self.manifest['documents'][0]['rules'][0]['pattern']=''
        with self.assertRaises(ValueError):self.run_audit()
    def test_noninteger_capture_rejected(self):
        self.manifest['documents'][0]['rules'][0]['pattern']=r'(?P<value>Root)';self.assert_fails()
    def test_missing_root_fails_not_skips(self):
        self.manifest['documents'][0]['root']='project';self.assert_fails()
    def test_missing_source_fails(self):
        (self.root/'facts.json').unlink();self.assert_fails()
    def test_missing_document_fails(self):
        (self.root/'report.md').unlink();self.assert_fails()
    def test_path_escape_rejected(self):
        for path in ('../facts.json','/facts.json','C:/facts.json','..\\facts.json','https://a/b','./facts.json'):
            with self.subTest(path=path),self.assertRaises(ValueError):rc.contained(self.root,path)
    def test_pointer_escapes_and_array(self):
        self.assertEqual(rc.pointer(self.data,'/a~1b/~0/0'),7)
    def test_invalid_pointers(self):
        for value in ('n','/a~2b','/a~1b/~0/-1','/a~1b/~0/01','/n/x'):
            with self.subTest(value=value),self.assertRaises(ValueError):rc.pointer(self.data,value)
    def test_snapshot_change_during_read_fails(self):
        original=Path.read_bytes
        def changing(path):
            data=original(path)
            if path.name=='report.md':self.write_json(dict(self.data,n=31))
            return data
        with patch.object(Path,'read_bytes',changing):self.assert_fails()
    def test_source_and_report_not_modified(self):
        before={p.name:p.read_bytes() for p in self.root.iterdir()};self.run_audit()
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.root.iterdir()})
    def test_line_numbers_are_from_full_document(self):
        self.write_report('Preamble\n'+self.report)
        row=next(c for c in self.run_audit()['checks'] if c['id']=='text:report:count')
        self.assertEqual(row['lines'],[3])
    def test_file_size_cap_fails_closed(self):
        with patch.object(rc,'MAX_BYTES',10):self.assert_fails()
    def test_whole_file_scope_requires_boolean(self):
        self.manifest['documents'][0]['scope']={'whole_file':1};self.assert_fails()
    def test_whole_file_includes_previously_historical_flags(self):
        self.manifest['documents'][0]['scope']={'whole_file':True}
        self.write_report(self.report+'MPI repaired\n');self.assert_fails()
    def test_cli_existing_output_is_never_overwritten(self):
        manifest=self.root/'manifest.json';manifest.write_text(json.dumps(self.manifest))
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            result=rc.main([str(manifest),'--repository',str(self.root),'--output',str(self.root/'facts.json')])
        self.assertEqual(result,2)
        self.assertEqual(json.loads((self.root/'facts.json').read_text()),self.data)
    def test_cli_pass_fail_exit_codes(self):
        manifest=self.root/'manifest.json';manifest.write_text(json.dumps(self.manifest))
        args=[str(manifest),'--repository',str(self.root)]
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(rc.main(args),0)
        self.write_report('broken')
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(rc.main(args),1)
    def test_cli_new_output_is_created(self):
        manifest=self.root/'manifest.json';manifest.write_text(json.dumps(self.manifest))
        output=self.root/'new.json'
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(rc.main([str(manifest),'--repository',str(self.root),'--output',str(output)]),0)
        self.assertEqual(json.loads(output.read_text())['failed_count'],0)
    def test_configuration_boolean_schema_rejected(self):
        self.manifest['schema_version']=True
        with self.assertRaises(ValueError):self.run_audit()
    def test_limitation_is_explicit(self):
        self.assertTrue(any('arbitrary prose' in v for v in self.run_audit()['limitations']))

if __name__=='__main__':unittest.main()
