import tempfile
import unittest
from pathlib import Path
from render import render
from test_analyze import fixture


class TestReport(unittest.TestCase):
    def test_report_cannot_hide_failed_energy_edge(self):
        matrix=fixture()
        for key in ("F_ev","internal_E_ev"):
            matrix["P28"]["rows"]["far"][key]+=.003
        with tempfile.TemporaryDirectory() as directory:
            render(matrix,directory)
            text=(Path(directory)/"report.html").read_text(encoding="utf-8")
            self.assertIn("至少一项局部稳定性要求没有达到",text)
            self.assertIn("+3.000000",text)
            self.assertIn("未达到本项局部要求",text)
            self.assertIn("不是四状态结合能",text)

    def test_local_pass_still_has_accuracy_caveat(self):
        with tempfile.TemporaryDirectory() as directory:
            render(fixture(),directory)
            text=(Path(directory)/"report.html").read_text(encoding="utf-8")
            self.assertIn("不是全面收敛或模型准确性证明",text)
            self.assertIn("没有新增独立测试结构",text)

    def test_incomplete_report_is_not_generated(self):
        matrix=fixture();del matrix["P28"]
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):render(matrix,directory)
            self.assertFalse((Path(directory)/"report.html").exists())


if __name__=="__main__":
    unittest.main()
