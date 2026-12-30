"""Replay saved reported arithmetic; does not execute a model or DFT solver."""
from pathlib import Path
from html.parser import HTMLParser
import unittest

from compare import compare, read_json, reference_edge

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results_20261228"


class ReportLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.scripts = 0
        self.figures = 0

    def handle_starttag(self, tag, attributes):
        values = dict(attributes)
        if tag == "a" and "href" in values:
            self.links.append(values["href"])
        self.scripts += tag == "script"
        self.figures += tag == "svg"


@unittest.skipUnless((RESULTS / "comparison.json").exists(), "No collected result snapshot yet")
class TestSavedEvidence(unittest.TestCase):
    def test_report_links_and_offline_figures(self):
        parser = ReportLinks()
        parser.feed((RESULTS / "report.html").read_text(encoding="utf-8"))
        self.assertEqual(parser.scripts, 0)
        saved = read_json(RESULTS / "comparison.json")
        self.assertEqual(parser.figures, 3 if saved["new_dft_labels"] else 1)
        for link in parser.links:
            self.assertNotIn("://", link)
            self.assertTrue((RESULTS / link).is_file(), link)

    def test_allocation_receipt_excludes_historical_job(self):
        receipt = read_json(RESULTS / "execution_receipt.json")
        current = [job for job in receipt["jobs"] if not job["historical_job_collected_this_round"]]
        self.assertEqual(len(current), receipt["new_submissions"])
        actual = sum(job["elapsed_seconds"] * job["allocated_cpus"] / 3600 for job in current)
        self.assertAlmostEqual(receipt["new_allocated_cpu_hours"], actual)
        self.assertLessEqual(actual, receipt["maximum_allocated_cpu_hours"])
        self.assertEqual(receipt["calculation_retries"], 0)
        self.assertEqual(receipt["training_jobs"], 0)

    def test_reference_edge_recomputed(self):
        computed = reference_edge(read_json(HERE.parent / "agau_reference_joint_grid/verified_matrix.json")["P28"],
                                  read_json(RESULTS / "verified_baseline.json"))
        self.assertEqual(computed, read_json(RESULTS / "reference_k8_extension.json"))
        self.assertFalse(computed["applies_to_new_strain_structures"])

    def test_recompute_every_comparison_field(self):
        computed = compare(read_json(HERE / "frozen_geometries.json"),
                           read_json(RESULTS / "verified_predictions.json"),
                           read_json(RESULTS / "verified_baseline.json"),
                           read_json(RESULTS / "verified_labels.json"))
        saved = read_json(RESULTS / "comparison.json")
        for key, value in computed.items():
            self.assertEqual(value, saved[key], key)

    def test_claims_remain_bounded(self):
        saved = read_json(RESULTS / "comparison.json")
        self.assertFalse(saved["model_accuracy_certified"])
        self.assertFalse(saved["global_reference_converged"])
        self.assertFalse(saved["trained"])
        self.assertFalse(saved["original_training_exclusion_verified"])
        self.assertEqual(saved["statistically_independent_structures_claimed"], 0)
        self.assertIsNone(saved["accuracy_threshold"])
        self.assertEqual(saved["new_dft_labels"] + len(saved["unlabelled_candidates"]), 6)

    def test_labels_are_only_preselected_candidates(self):
        labels = read_json(RESULTS / "verified_labels.json")
        frozen = read_json(HERE / "frozen_protocol.json")
        self.assertTrue(set(labels).issubset(frozen["selected_dft"]))
        self.assertEqual(len(read_json(RESULTS / "verified_predictions.json")), 8)


if __name__ == "__main__":
    unittest.main()
