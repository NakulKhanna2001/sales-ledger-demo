import html
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HEADER = "event_id,order_id,date,kind,amount\n"


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.source = self.dir / "source.csv"
        self.report = self.dir / "sales-report.html"

    def cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "sales_ledger.py"), *args],
                              cwd=self.dir, capture_output=True, text=True, timeout=10)

    def build(self, *args):
        result = self.cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.report.is_file(), "CLI did not write sales-report.html")
        return self.report.read_text(encoding="utf-8")

    def totals(self, page):
        return dict(re.findall(r'<data id="(net|gross|refunds)" value="([\d.]+)"', page))

    def test_demo_from_another_directory(self):
        page = self.build()
        self.assertEqual(self.totals(page), {"net": "18000.00", "gross": "20000.00", "refunds": "2000.00"})
        self.assertIn("₹18,000.00", page)
        self.assertIn('id="row-4"', page)
        self.assertRegex(page, r'Duplicate of <a href="#row-3">row 3</a>')

    def test_each_metric_traces_only_its_contributing_rows(self):
        page = self.build()
        for key, rows in {"net": [2, 3, 5, 6, 7, 8], "gross": [2, 3, 5, 7], "refunds": [6, 8]}.items():
            card = re.search(fr'<section id="metric-{key}".*?</section>', page, re.S)
            self.assertIsNotNone(card)
            self.assertEqual([int(n) for n in re.findall(r'href="#row-(\d+)"', card.group())], rows)

    def test_repeated_and_corrected_snapshots(self):
        first = self.build()
        self.assertEqual(self.build(), first)
        corrected = self.build(ROOT / "examples" / "sales-corrected.csv", "-o", self.report)
        self.assertEqual(self.totals(corrected), {"net": "18300.00", "gross": "20300.00", "refunds": "2000.00"})
        self.assertEqual(self.build(ROOT / "examples" / "sales-corrected.csv"), corrected)

    def test_invalid_rows_leave_previous_report_intact(self):
        existing = "previous report"
        self.report.write_text(existing)
        sale = "A,O,2026-01-01,sale,10\n"
        bad_snapshots = {
            "conflicting event": sale + "A,O,2026-01-01,sale,11\n",
            "second sale": sale + "B,O,2026-01-01,sale,10\n",
            "unknown order": sale + "B,P,2026-01-01,refund,2.01\n",
            "refunds exceed": sale + "B,O,2026-01-02,refund,6\nC,O,2026-01-03,refund,5\n",
            "before its sale": sale + "B,O,2025-12-31,refund,1\n",
            "amount": "A,O,2026-01-01,sale,10.001\n",
            "positive": "A,O,2026-01-01,sale,0.00\n",
            "date": "A,O,2026-02-30,sale,1\n",
            "kind": "A,O,2026-01-01,undo,1\n",
            "order_id": "A,,2026-01-01,sale,1\n",
            "5 columns": "A,O,2026-01-01,sale\n",
        }
        for expected, rows in bad_snapshots.items():
            with self.subTest(expected=expected):
                self.source.write_text(HEADER + rows, encoding="utf-8")
                result = self.cli(self.source)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(expected, result.stderr.lower())
                self.assertIn("row ", result.stderr.lower())
                self.assertEqual(self.report.read_text(), existing)

    def test_refund_before_sale_in_file_and_exact_paise(self):
        self.source.write_text(HEADER + "R,O,2026-01-02,refund,0.10\nS,O,2026-01-01,sale,0.30\n"
                               + "R,O,2026-01-02,refund,0.1\n", encoding="utf-8")
        page = self.build(self.source)
        self.assertEqual(self.totals(page), {"net": "0.20", "gross": "0.30", "refunds": "0.10"})
        self.assertIn('Duplicate of <a href="#row-2">row 2</a>', page)

    def test_csv_identifiers_are_literal_text_in_html(self):
        event = "<script>alert(1)</script>"
        self.source.write_text(HEADER + event + ',"=x & y",2026-01-01,sale,10\n', encoding="utf-8")
        page = self.build(self.source)
        self.assertNotIn(event, page)
        self.assertIn(html.escape(event), page)
        self.assertIn("=x &amp; y", page)

    def test_header_order_utf8_bom_and_empty_snapshot(self):
        self.source.write_text("\ufeffkind,amount,date,order_id,event_id\n", encoding="utf-8")
        page = self.build(self.source)
        self.assertEqual(self.totals(page), dict.fromkeys(["net", "gross", "refunds"], "0.00"))
        self.assertIn("No events", page)
        self.source.write_text("amount,kind,date,order_id,order_id\n", encoding="utf-8")
        result = self.cli(self.source)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("header", result.stderr.lower())

    def test_input_cannot_be_its_own_output(self):
        self.source.write_text(HEADER, encoding="utf-8")
        result = self.cli(self.source, "--output", self.source)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.source.read_text(), HEADER)

    def test_multiline_csv_records_do_not_get_misleading_line_numbers(self):
        self.source.write_text(HEADER + '"\nSALE-1",O,2026-01-01,sale,1\n', encoding="utf-8")
        result = self.cli(self.source)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("row 2", result.stderr.lower())
        self.assertIn("one physical line", result.stderr.lower())

    def test_opening_online_report_needs_no_external_assets(self):
        page = self.build()
        self.assertIn('<link rel="icon" href="data:,">', page)
        self.assertNotRegex(page, r'(?:href|src)="https?://')


if __name__ == "__main__":
    unittest.main()
