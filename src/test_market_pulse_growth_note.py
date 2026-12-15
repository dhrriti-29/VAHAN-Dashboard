"""Focused checks for Market Pulse 30-day growth explanation rendering."""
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


NODE_SCRIPT = r"""
const fs = require('fs');
const display = require(process.argv[1]);
const value = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(display.format(
  value.growth_pct, value.growth_note, value.growth_days, value.growth_prev_days
)));
"""


@unittest.skipUnless(shutil.which("node"), "Node.js is required for frontend display checks")
class MarketPulseGrowthNoteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.node = shutil.which("node")
        cls.helper = WEBAPP / "static" / "growth_kpi_display.js"
        cls.client = app.app.test_client()

    def render(self, payload):
        result = subprocess.run(
            [self.node, "-e", NODE_SCRIPT, str(self.helper)],
            input=json.dumps(payload), text=True, encoding="utf-8",
            capture_output=True, check=False, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_unavailable_growth_shows_api_note(self):
        note = "Exact comparison unavailable: snapshot 2026-11-10 is missing."
        result = self.render({"growth_pct": None, "growth_note": note})
        self.assertEqual(result["value"], "—")
        self.assertEqual(result["label"], note)
        self.assertFalse(result["available"])

    def test_unavailable_growth_without_note_is_clean(self):
        result = self.render({"growth_pct": None, "growth_note": "  "})
        self.assertEqual(result["value"], "—")
        self.assertEqual(result["label"], "")
        self.assertEqual(result["title"], "")

    def test_available_growth_keeps_existing_value_and_period_label(self):
        result = self.render({
            "growth_pct": 2.5, "growth_note": "should not be shown",
            "growth_days": 30, "growth_prev_days": 30,
        })
        self.assertEqual(result["value"], "+2.5%")
        self.assertEqual(result["label"], "Daily average · 30-day period vs prior 30-day period")
        self.assertTrue(result["available"])

    def test_current_kpi_api_supplies_missing_boundary_explanation(self):
        response = self.client.get("/api/perf/kpis")
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        if payload["growth_pct"] is None:
            self.assertTrue(payload["growth_note"])
            periods = app.perf._periods(app.perf.snapshots())
            missing_boundary = (
                periods["last"] - app.perf.timedelta(days=app.perf.WINDOW_DAYS)
                if periods["w_start"] is None
                else periods["w_start"] - app.perf.timedelta(days=app.perf.WINDOW_DAYS)
            )
            self.assertIn(missing_boundary.strftime("%Y-%m-%d"), payload["growth_note"])
            self.assertIn(payload["growth_note"], self.render(payload)["label"])
        else:
            self.assertTrue(payload["growth_pct"] is not None)
            self.assertIn("Daily average", self.render(payload)["label"])

    def test_template_loads_helper_before_renderer_with_fresh_asset_version(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        body = response.get_data(as_text=True)
        self.assertLess(body.index("growth_kpi_display.js"), body.index("perf.js"))
        self.assertIn("20261210-growth-note1", body)
