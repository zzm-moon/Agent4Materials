import pathlib
import unittest

import build_session_report as report


ROOT = pathlib.Path(__file__).resolve().parents[1] / "experiments/20261204_dft_sop"


class SessionReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.documents = report.render_documents(ROOT)

    def test_all_local_assets_and_section_links_exist(self):
        resources = report.referenced_file_hashes(ROOT, self.documents["report.html"])
        self.assertIn("figures/pair_validation.png", resources)
        self.assertIn("../../docs/mlip-reference-sop.md", resources)
        self.assertIn("ag_stress_diagnostics.json", resources)
        self.assertGreaterEqual(len(resources), 15)

    def test_counts_do_not_claim_distinct_geometries_for_repeated_scf(self):
        text = self.documents["README.md"]
        self.assertIn("接受30个SCF（24原胞 + 6缺陷单点）", text)
        self.assertIn("缺陷只有2个独立几何", text)
        self.assertIn("不是完整论文/DP-GEN/实验复现", text)

    def test_missing_pairs_and_failures_remain_explicit(self):
        for text in self.documents.values():
            self.assertIn("DEADLINE", text)
            self.assertIn("未启动", text)
            self.assertIn("1700秒", text)
            self.assertIn("103/104", text)

    def test_reported_pair_and_cost_values_come_from_evidence(self):
        text = self.documents["README.md"]
        for value in ("52.258515", "52.140417", "26.262398", "-0.118097", "18.262222", "47.533333"):
            self.assertIn(value, text)

    def test_pressure_diagnostics_preserve_unresolved_scope(self):
        text = self.documents["report.html"]
        for value in ("+0.157276", "+0.048064", "-0.002083", "-0.001971"):
            self.assertIn(value, text)
        self.assertIn("不应仅凭此表给出唯一归因", text)

    def test_scripts_and_remote_resources_are_rejected(self):
        for text in ('<script></script>', '<img src="https://example.com/a.png">',
                     '<iframe src="a.html"></iframe>', '<img onerror="alert(1)">'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                report.referenced_file_hashes(ROOT, text)

    def test_missing_and_escaping_assets_are_rejected(self):
        for text in ('<img src="missing.png">', '<a href="../../../outside.txt">x</a>',
                     '<a href="#missing">x</a>', '<div id="x"></div><div id="x"></div>'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                report.referenced_file_hashes(ROOT, text)

    def test_table_escapes_evidence_text(self):
        value = report.table(["<field>"], [["<script>bad</script>"]])
        self.assertNotIn("<script>", value)
        self.assertIn("&lt;script&gt;bad&lt;/script&gt;", value)

    def test_integrity_audits_preserve_counts_and_scope(self):
        for text in self.documents.values():
            for value in ("289", "3488993", "665", "1112"):
                self.assertIn(value, text)
            self.assertIn("不是", text)
            self.assertIn("同机", text)
            self.assertIn("TLS EOF", text)

    def test_audit_records_are_referenced_with_hashes(self):
        resources = report.referenced_file_hashes(ROOT, self.documents["report.html"])
        self.assertIn("integrity_summary.json", resources)
        self.assertIn("model_identity_audit.json", resources)
        self.assertIn("figures/periodic_cells.png", resources)


if __name__ == "__main__":
    unittest.main()
