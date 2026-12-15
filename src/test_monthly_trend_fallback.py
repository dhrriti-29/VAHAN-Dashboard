"""Regression tests for all-category gaps in the monthly company trend API."""
import sys
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import unittest


ROOT = Path(__file__).resolve().parents[1]
WEBAPP = ROOT / "webapp"
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))
import perf  # noqa: E402
import app  # noqa: E402


class MonthlyTrendFallbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = app.app.test_client()
        cls.api = cls.client.get(
            "/api/perf/monthly?company=Maruti%20Suzuki&category=Total"
        )
        cls.data = cls.api.get_json()

    def series_values(self):
        return dict(zip(self.data["labels"], self.data["series"][0]["data"]))

    def test_may_and_june_use_validated_all_category_maker_fuel_totals(self):
        self.assertEqual(self.api.status_code, 200)
        values = self.series_values()
        fallback = perf._monthly_total_fallback()
        for label in ("May 2026", "Jun 2026"):
            month = pd.to_datetime(label, format="%b %Y")
            expected = int(fallback.loc[
                fallback["dt"].eq(month) & fallback["Parent"].eq("Maruti Suzuki"), "Total"
            ].sum())
            self.assertEqual(values[label], expected)
        self.assertEqual(set(self.data["fallback_months"]), {"May 2026", "Jun 2026"})
        self.assertEqual(self.data["unavailable_months"], [])

    def test_legacy_2w_values_are_not_used_as_all_category_totals(self):
        legacy = pd.read_csv(ROOT / "company_registration_trend.csv")
        maruti = legacy[legacy.Company.eq("MARUTI SUZUKI INDIA LTD")].set_index("Month")["Registrations_2W"]
        self.assertIn("Registrations_2W", legacy.columns)
        actual = self.series_values()
        self.assertNotEqual(actual["May 2026"], int(maruti["MAY 2026"]))
        self.assertNotEqual(actual["Jun 2026"], int(maruti["JUN 2026"]))

    def test_valid_category_trend_months_remain_from_primary_source(self):
        values = self.series_values()
        primary = perf._monthly_df()
        july = primary.loc[
            primary["dt"].eq(pd.Timestamp("2026-07-01")) & primary["Parent"].eq("Maruti Suzuki"), "Total"
        ].sum()
        self.assertEqual(values["Jul 2026"], int(july))
        self.assertNotIn("Jul 2026", self.data["fallback_months"])
        self.assertEqual(self.data["category"], "Total")

    def test_missing_valid_all_category_fallback_returns_null_and_reason(self):
        legacy_months = {pd.Timestamp("2026-05-01"), pd.Timestamp("2026-06-01")}
        with patch.object(perf, "_monthly_total_fallback", return_value=pd.DataFrame(columns=["dt", "Parent", "Total"])), \
             patch.object(perf, "_legacy_months_without_total_source", return_value=legacy_months), \
             patch.object(perf, "snapshots", return_value={}):
            result = perf.monthly_trend(["Maruti Suzuki"], "Total")

        values = dict(zip(result["labels"], result["series"][0]["data"]))
        self.assertIsNone(values["May 2026"])
        self.assertIsNone(values["Jun 2026"])
        self.assertEqual(result["fallback_months"], [])
        unavailable = {item["month"]: item for item in result["unavailable_months"]}
        self.assertIn("May 2026", unavailable)
        self.assertIn("Jun 2026", unavailable)
        self.assertIn("Registrations_2W", unavailable["May 2026"]["reason"])

    def test_active_dashboard_javascript_does_not_consume_legacy_monthly_endpoint(self):
        frontend = (WEBAPP / "static" / "perf.js").read_text(encoding="utf-8")
        dashboard = (WEBAPP / "static" / "dashboard.js").read_text(encoding="utf-8")
        self.assertNotIn("/api/perf/monthly?", frontend)
        self.assertNotIn("/api/perf/monthly?", dashboard)


if __name__ == "__main__":
    unittest.main()
