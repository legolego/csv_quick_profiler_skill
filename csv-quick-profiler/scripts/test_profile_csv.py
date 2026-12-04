"""Tests for the CSV profiler. Run with:  python -m unittest discover tests"""

import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "csv-quick-profiler", "scripts"))
import profile_csv  # noqa: E402

SAMPLE = os.path.join(HERE, "..", "examples", "sales_sample.csv")


def write_tmp(text):
    f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="")
    f.write(text)
    f.close()
    return f.name


class TestSampleFile(unittest.TestCase):
    """The sample file has known, deliberately planted problems."""

    @classmethod
    def setUpClass(cls):
        cls.p = profile_csv.profile(SAMPLE)
        cls.cols = {c["name"]: c for c in cls.p["column_profiles"]}

    def test_shape(self):
        self.assertEqual(self.p["rows"], 200)
        self.assertEqual(self.p["columns"], 7)

    def test_duplicate_row_found(self):
        self.assertEqual(self.p["duplicate_rows"], 1)

    def test_types(self):
        self.assertEqual(self.cols["order_id"]["type"], "integer")
        self.assertEqual(self.cols["order_date"]["type"], "date")
        self.assertEqual(self.cols["unit_price"]["type"], "float")
        self.assertEqual(self.cols["returned"]["type"], "boolean")

    def test_price_problems(self):
        price = self.cols["unit_price"]
        self.assertIn("free", price["non_numeric_values"])
        self.assertIn(9999.0, price["outlier_examples"])

    def test_quantity_outlier(self):
        self.assertIn(500.0, self.cols["quantity"]["outlier_examples"])

    def test_inconsistent_region(self):
        self.assertIn("north", self.cols["region"]["inconsistent_variants"])

    def test_constant_column(self):
        self.assertTrue(self.cols["currency"].get("constant"))


class TestEdgeCases(unittest.TestCase):
    def test_empty_file(self):
        self.assertIn("error", profile_csv.profile(write_tmp("")))

    def test_header_only(self):
        p = profile_csv.profile(write_tmp("a,b\n"))
        self.assertIn("no data rows", p["error"])

    def test_semicolon_delimiter(self):
        p = profile_csv.profile(write_tmp("x;y\n1;2\n3;4\n"))
        self.assertEqual(p["delimiter"], ";")
        self.assertEqual(p["columns"], 2)

    def test_markdown_renders(self):
        md = profile_csv.to_markdown(profile_csv.profile(SAMPLE))
        self.assertIn("## Flags", md)


class TestMissingChart(unittest.TestCase):
    def run_chart(self, *extra):
        import subprocess
        script = os.path.join(HERE, "..", "csv-quick-profiler", "scripts", "missing_chart.py")
        out = os.path.join(tempfile.mkdtemp(), "chart.svg")
        subprocess.run([sys.executable, script, SAMPLE, "--out", out, *extra], check=True)
        import xml.dom.minidom
        xml.dom.minidom.parse(out)  # fails the test if the SVG isn't valid XML
        return open(out).read()

    def test_matrix_chart(self):
        svg = self.run_chart()
        self.assertIn("20 missing cells", svg)

    def test_bar_chart(self):
        svg = self.run_chart("--kind", "bar")
        self.assertIn(">183<", svg)  # 'returned' has 183 of 200 values present


if __name__ == "__main__":
    unittest.main()
