"""Synthetic regression fixtures: not new QE calculations."""
import copy
import unittest
from launch_diagnostics import classify_launch, summarize_receipt

class LaunchDiagnosticsTests(unittest.TestCase):
    def test_observed_d14_signature_without_root_cause_claim(self):
        r=classify_launch('', 'srun: task 0: Segmentation fault (core dumped)\n[mpiexec@node] downstream exited with status 139',255)
        self.assertEqual(r['phase'],'MPI_LAUNCH_FAILURE_NO_QE_BANNER_OBSERVED')
        self.assertIsNone(r['crashing_executable'])
        self.assertEqual(r['root_cause'],'NOT_PROVEN')
    def test_banner_prevents_premature_bootstrap_attribution(self):
        r=classify_launch('Program PWSCF v.7.3.1 starts', 'mpiexec segmentation fault',255)
        self.assertEqual(r['phase'],'QE_OUTPUT_OBSERVED_FAILURE_PHASE_UNRESOLVED')
    def test_energy_without_banner_prevents_bootstrap_attribution(self):
        r=classify_launch('! total energy = -4 Ry', 'mpiexec status 139',255)
        self.assertEqual(r['phase'],'QE_OUTPUT_OBSERVED_FAILURE_PHASE_UNRESOLVED')
    def test_empty_unknown_not_scf_nonconvergence(self):
        self.assertEqual(classify_launch('','',2)['phase'],'UNRESOLVED_FAILURE_NO_QE_BANNER_OBSERVED')
    def test_zero_exit_not_scientific_pass(self):
        self.assertFalse(classify_launch('','',0)['scientific_success_inferred'])
    def test_timeout_kept_separate(self):
        self.assertEqual(classify_launch('','mpiexec segmentation fault',124)['phase'],'EXTERNAL_TIMEOUT')
    def test_invalid_returncodes(self):
        for value in (True, None, '255', 255.0):
            with self.subTest(value=value),self.assertRaises(ValueError): classify_launch('','',value)

class ReceiptTests(unittest.TestCase):
    def row(self):
        return dict(name='near',accepted=True,status='ACCEPTED_SCF',dry_run=False,process_returncode=0,energy_ev=-12.0)
    def test_complete_means_recorded_not_passed(self):
        receipt={'status':'COMPLETE','results':[dict(name='far1',accepted=False,status='FAILED_NO_RETRY',energy_ev=None),dict(name='far2',accepted=False,status='NOT_EXECUTED_GATE',energy_ev=None)]}
        self.assertEqual(summarize_receipt(receipt,2)['accepted_scf_record_count'],0)
        self.assertEqual(summarize_receipt(receipt,2)['scientific_status'],'REJECTED_OR_NOT_EXECUTED')
    def test_honest_scf_record_not_independent_validation(self):
        r=summarize_receipt({'results':[self.row()]},1)
        self.assertEqual(r['accepted_scf_record_count'],1)
        self.assertFalse(r['independent_model_accuracy_proven'])
    def test_initialization_is_not_scf(self):
        row=self.row();row.update(status='ACCEPTED_INITIALIZATION',dry_run=True)
        r=summarize_receipt({'results':[row]},1)
        self.assertEqual(r['accepted_scf_record_count'],0)
        self.assertEqual(r['accepted_initialization_record_count'],1)
    def test_inconsistent_records_fail_closed(self):
        for field,value in [('energy_ev',None),('energy_ev',float('nan')),('energy_ev',float('inf')),('energy_ev',True),('energy_ev','-12'),('accepted',1),('process_returncode',255),('process_returncode',False),('process_returncode',0.0),('dry_run',True),('status','FAILED_NO_RETRY')]:
            row=self.row();row[field]=value
            with self.subTest(field=field,value=value): self.assertEqual(summarize_receipt({'results':[row]},1)['accepted_scf_record_count'],0)
    def test_complete_but_missing_row_stays_incomplete(self):
        self.assertEqual(summarize_receipt({'status':'COMPLETE','results':[self.row()]},2)['scientific_status'],'INCOMPLETE_TASK_RECORDS')
    def test_duplicate_names_rejected(self):
        with self.assertRaises(ValueError):summarize_receipt({'results':[self.row(),self.row()]},2)
    def test_invalid_expected_count(self):
        for value in (0,True,'2',2.0):
            with self.subTest(value=value),self.assertRaises(ValueError):summarize_receipt({'results':[]},value)
    def test_invalid_rows(self):
        for rows in (None,{},[1],[{}]):
            with self.subTest(rows=rows),self.assertRaises(ValueError):summarize_receipt({'results':rows},1)
    def test_excess_rows_rejected(self):
        a=self.row();b=dict(a,name='far')
        with self.assertRaises(ValueError):summarize_receipt({'results':[a,b]},1)

    def test_initialization_boolean_returncode_rejected(self):
        row=self.row()
        row.update(status='ACCEPTED_INITIALIZATION', dry_run=True, process_returncode=False)
        result=summarize_receipt({'results':[row]},1)
        self.assertEqual(result['accepted_initialization_record_count'],0)
        self.assertEqual(result['scientific_status'],'REJECTED_OR_NOT_EXECUTED')

    def test_qe_banner_on_stderr_protects_phase_classification(self):
        r=classify_launch('', 'Program PWSCF v.7.3.1\nmpiexec: segmentation fault', 255)
        self.assertTrue(r['qe_banner_observed'])
        self.assertEqual(r['phase'],'QE_OUTPUT_OBSERVED_FAILURE_PHASE_UNRESOLVED')

    def test_receipt_wrong_type_rejected(self):
        for value in (None, [], 'COMPLETE'):
            with self.subTest(value=value),self.assertRaises(ValueError):
                summarize_receipt(value,1)

if __name__=='__main__':unittest.main()
