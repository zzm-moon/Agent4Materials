"""Mocked parser fixtures exercise byte and request guards, not scientific accuracy."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from analyze import read_case, sha, EXPECTED_BINARY, EXPECTED_PSEUDOS, RY_TO_EV


class TestRawLoader(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.request=dict(cpus=16,kpoint_grid=[6,6,6,0,0,0],smearing_width_ry=.01,binary_sha256=EXPECTED_BINARY,
                          pseudopotentials={symbol:{"sha256":value} for symbol,value in EXPECTED_PSEUDOS.items()},tasks=[])
        self.results=dict(status="COMPLETE",results=[])
        for kind in ("near","far"):
            name="Ag_"+kind+"_test"
            folder=self.root/"tasks"/name;folder.mkdir(parents=True)
            (folder/"pw.in").write_text("nat=31 conv_thr=1.0d-10 max_seconds=3750 degauss=0.01\nK_POINTS automatic\n6 6 6 0 0 0")
            (folder/"pw.out").write_text("Parallel version (MPI), running on 16 processors\nSYNTHETIC LOADER FIXTURE")
            self.request["tasks"].append(dict(name=name,atoms=31,input_sha256=sha(folder/"pw.in")))
            self.results["results"].append(dict(name=name,accepted=True,process_returncode=0,energy_ev=-100.,output_sha256=sha(folder/"pw.out")))
        self.parsed=dict(accepted=True,program_versions=["7.3.1"],scf_accuracy_ev=1e-11*RY_TO_EV,energy_ev=-100.,
                         forces_ev_per_angstrom=[[0.,0.,0.] for _ in range(31)],
                         diagnostics=dict(internal_energy_ev=-99.9,smearing_correction_ev=-.1))
        self.save()

    def save(self):
        for name,value in [("request.json",self.request),("results.json",self.results)]:
            (self.root/name).write_text(json.dumps(value))

    def load(self):
        with patch("analyze.parse_output",return_value=self.parsed):
            return read_case("P27",self.root)

    def test_valid_fixture(self):
        self.assertEqual(set(self.load()["rows"]),{"near","far"})

    def test_explicit_k8_extension(self):
        self.request["kpoint_grid"] = [8,8,8,0,0,0]
        for task in self.request["tasks"]:
            path = self.root / "tasks" / task["name"] / "pw.in"
            path.write_text(path.read_text().replace("6 6 6 0 0 0", "8 8 8 0 0 0"))
            task["input_sha256"] = sha(path)
        self.save()
        with patch("analyze.parse_output", return_value=self.parsed):
            self.assertEqual(read_case("P29", self.root, settings=(8, .01))["grid"], 8)

    def test_k8_setting_without_matching_input_rejected(self):
        self.request["kpoint_grid"] = [8,8,8,0,0,0]
        self.save()
        with self.assertRaisesRegex(ValueError, "Input file"):
            read_case("P29", self.root, settings=(8, .01))

    def test_mutated_input(self):
        next((self.root/"tasks").glob("*/pw.in")).write_text("tampered")
        with self.assertRaisesRegex(ValueError,"byte identity"):self.load()

    def test_mutated_output(self):
        next((self.root/"tasks").glob("*/pw.out")).write_text("tampered")
        with self.assertRaisesRegex(ValueError,"byte identity"):self.load()

    def test_result_receipt_energy_mismatch(self):
        self.results["results"][0]["energy_ev"]=-101.;self.save()
        with self.assertRaisesRegex(ValueError,"Raw energy"):self.load()

    def test_wrong_mpi_in_raw_output_even_with_valid_hash(self):
        folder=self.root/"tasks"/self.request["tasks"][0]["name"]
        (folder/"pw.out").write_text("Parallel version (MPI), running on 8 processors")
        self.results["results"][0]["output_sha256"]=sha(folder/"pw.out");self.save()
        with self.assertRaisesRegex(ValueError,"MPI"):self.load()

    def test_strict_scf_overrides_legacy_parser_acceptance(self):
        self.parsed["scf_accuracy_ev"]=1e-9*RY_TO_EV
        with self.assertRaisesRegex(ValueError,"strict frozen"):self.load()

    def test_partial_receipt(self):
        self.results["status"]="RUNNING";self.save()
        with self.assertRaisesRegex(ValueError,"Incomplete"):self.load()

    def test_failed_process(self):
        self.results["results"][0]["process_returncode"]=124;self.save()
        with self.assertRaisesRegex(ValueError,"Rejected"):self.load()

    def test_parser_rejection(self):
        self.parsed["accepted"]=False
        with self.assertRaisesRegex(ValueError,"Raw output rejected"):self.load()

    def test_raw_mpi_marker_required(self):
        folder=self.root/"tasks"/self.request["tasks"][0]["name"]
        (folder/"pw.out").write_text("MPI evidence absent")
        self.results["results"][0]["output_sha256"]=sha(folder/"pw.out");self.save()
        with self.assertRaisesRegex(ValueError,"MPI"):self.load()


if __name__=="__main__":
    unittest.main()
