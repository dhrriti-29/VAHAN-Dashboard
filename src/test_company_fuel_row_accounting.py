"""Focused regression check for company-fuel display accounting."""
import json
import shutil
import subprocess
import sys
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
WEBAPP = ROOT / "webapp"
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

import app  # noqa: E402


class CompanyFuelRowAccountingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = app.app.test_client()
        cls.api = cls.client.get("/api/perf/company-fuel").get_json()
        cls.fuel_total = cls.client.get("/api/perf/donuts").get_json()["fuel"]["total"]
        cls.node = shutil.which("node")

    def test_api_manufacturer_rows_reconcile_to_national_fuel_total(self):
        self.assertTrue(self.api["available"])
        rows = self.api["companies"]
        self.assertEqual(sum(int(row["total"]) for row in rows), self.fuel_total)
        self.assertEqual(len({row["company"] for row in rows}), len(rows))
        affected = {row["company"]: row for row in rows}
        for name in ("Awachat Industries", "Mahavir Tractor"):
            self.assertGreater(int(affected[name]["total"]), 0)
            self.assertEqual(sum(int(value) for value in affected[name]["values"]), int(affected[name]["total"]))

    def test_company_fuel_api_and_frontend_assets_remain_compatible(self):
        response = self.client.get("/api/perf/company-fuel")
        self.assertEqual(response.status_code, 200)
        self.assertTrue({"available", "buckets", "companies", "as_of"}.issubset(response.get_json()))
        html = self.client.get("/").get_data(as_text=True)
        self.assertLess(html.index("company_fuel_accounting.js"), html.index("perf.js"))
        helper = self.client.get("/static/company_fuel_accounting.js")
        try:
            self.assertEqual(helper.status_code, 200)
        finally:
            helper.close()
        frontend = self.client.get("/static/perf.js?v=20261210-company-fuel-accounting1")
        try:
            self.assertEqual(frontend.status_code, 200)
            self.assertIn(b"/api/perf/company-fuel", frontend.data)
            self.assertIn(b"buildDisplayRows", frontend.data)
        finally:
            frontend.close()

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for the frontend accounting check")
    def test_frontend_display_rows_reconcile_with_and_without_expansion(self):
        payload = {"companies": self.api["companies"], "buckets": self.api["buckets"], "source_total": self.fuel_total}
        helper = WEBAPP / "static" / "company_fuel_accounting.js"
        script = r"""
const fs = require('fs');
const accounting = require(process.argv[1]);
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const expectedNames = payload.companies.map(row => row.company).sort();
const evIndex = payload.buckets.indexOf('Electric (BEV)');
const otherIndex = payload.buckets.indexOf('Other / not applicable');
const affectedOtherTotal = payload.companies
  .filter(row => ['Awachat Industries', 'Mahavir Tractor'].includes(row.company))
  .reduce((sum, row) => sum + Number(row.values[otherIndex] || 0), 0);
for (const [focus, showAll] of [[evIndex, false], [evIndex, true], [null, false], [null, true]]) {
  const result = accounting.buildDisplayRows(payload.companies, payload.buckets, focus, showAll);
  const represented = result.rows.flatMap(row => row.represented_companies || []).sort();
  const total = result.rows.reduce((sum, row) => sum + Number(row.total || 0), 0);
  if (total !== payload.source_total) throw new Error(`Displayed total ${total} != API total ${payload.source_total}`);
  if (JSON.stringify(represented) !== JSON.stringify(expectedNames)) throw new Error('Source company rows are not represented exactly once');
  if (showAll && result.rows.some(row => row.is_collapsed)) throw new Error('Expanded toggle left collapsed rows');
  if (!showAll && result.collapsed.length && !result.rows.some(row => row.is_collapsed)) throw new Error('Collapsed rows are not represented in the chart');
  for (const name of ['Awachat Industries', 'Mahavir Tractor']) {
    const count = result.rows.reduce((n, row) => n + (row.represented_companies || []).filter(company => company === name).length, 0);
    if (count !== 1) throw new Error(`${name} represented ${count} times`);
  }
  if (!showAll && focus === evIndex) {
    const bucketRow = result.rows.find(row => row.is_collapsed && row.represented_companies.includes('Awachat Industries'));
    if (!bucketRow || !bucketRow.represented_companies.includes('Mahavir Tractor') || bucketRow.values[otherIndex] < affectedOtherTotal)
      throw new Error('The two Other / not applicable registrations are not included in the summarized chart row');
  }
}
process.stdout.write('frontend display accounting reconciles in all four modes');
"""
        result = subprocess.run(
            [self.node, "-e", script, str(helper)],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            check=False,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("reconciles in all four modes", result.stdout)


if __name__ == "__main__":
    unittest.main()
