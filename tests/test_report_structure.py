import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("report_structure", Path(__file__).resolve().parents[1] / "scripts/check_report_structure.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class TestReportStructure(unittest.TestCase):
    def fixture(self, path):
        (path / "refs.bib").write_text("@article{known,title={Fixture}}")
        (path / "table.tex").write_text(r"\label{table:one}")
        (path / "figure.png").write_bytes(b"not-decoded-fixture")
        (path / "main.tex").write_text(r"\documentclass{article}\input{table}\cite{known}\ref{table:one}\includegraphics{figure.png}\pageref{LastPage}")

    def test_existing_inputs_citations_figures_static_pass(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            self.fixture(path)
            self.assertTrue(module.audit(path)["all_static_checks_pass"])

    def test_missing_and_duplicate_source_references_fail(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            self.fixture(path)
            with (path / "main.tex").open("a") as stream:
                stream.write(r"\input{missing}\cite{unknown}\ref{absent}\label{table:one}")
            result = module.audit(path)
            self.assertFalse(result["all_static_checks_pass"])
            self.assertEqual(result["missing_inputs"], ["missing"])
            self.assertEqual(result["missing_citation_keys"], ["unknown"])
            self.assertEqual(result["undefined_static_refs"], ["absent"])
            self.assertEqual(result["duplicate_labels"], ["table:one"])


if __name__ == "__main__":
    unittest.main()
