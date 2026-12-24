from datetime import date
import unittest

import numpy as np
import pandas as pd

from forecast_audit import (HORIZONS, MODELS, PERIODS, audit_metrics,
                            candidate_predictions, interval_score, interval_widths,
                            market_scenarios, rolling_audit)
from forecast_model import build_features


def prices():
    t = np.arange(380)
    return pd.Series(150 + 0.05*t + 8*np.sin(t/8) + 2*np.cos(t/3),
                     index=pd.date_range("2015-11-16", periods=len(t), freq="7D"))


class ForecastAuditTests(unittest.TestCase):
    def test_all_candidate_models_are_origin_safe(self):
        y = prices()
        altered = y.copy()
        origin = 220
        altered.iloc[origin+1:] += 900
        for h in HORIZONS:
            first = candidate_predictions(y, build_features(y), origin, h)
            second = candidate_predictions(altered, build_features(altered), origin, h)
            self.assertEqual(set(first), set(MODELS))
            for model in MODELS:
                self.assertAlmostEqual(first[model], second[model], places=9)
            self.assertEqual(first["last_value"], y.iloc[origin])
            self.assertEqual(first["seasonal_naive"], y.iloc[origin+h-52])
            self.assertEqual(first["production"],
                             first["last_value"] if h == 1 else first["direct_regression"])

    def test_interval_calibration_uses_only_matured_errors(self):
        errors = pd.Series([1., 2., 3., 1000., 2000.], index=[168, 169, 170, 171, 172])
        widths, count = interval_widths(errors, 170)
        self.assertEqual(count, 3)
        self.assertAlmostEqual(widths["expanding_80"], 2.6)
        self.assertAlmostEqual(widths["expanding_90"], 2.8)
        altered = errors.copy()
        altered.loc[171:] *= 100
        self.assertEqual(interval_widths(altered, 170), (widths, count))
        with self.assertRaisesRegex(ValueError, "matured"):
            interval_widths(errors, 167)

    def test_rolling_rows_and_aggregate_metrics(self):
        y = prices()
        audit = rolling_audit(y)
        self.assertEqual(len(audit), 4*156)
        self.assertFalse(audit.duplicated(["weeks_ahead", "target_week"]).any())
        origins = pd.to_datetime(audit.origin_week)
        targets = pd.to_datetime(audit.target_week)
        self.assertTrue(((targets-origins).dt.days == 7*audit.weeks_ahead).all())
        self.assertTrue((audit.width_expanding_90 >= audit.width_expanding_80).all())
        # All 156 forecast targets are shared by all horizons.
        self.assertEqual(audit.groupby("target_week").size().unique().tolist(), [4])
        points, ranges = audit_metrics(audit)
        self.assertEqual(len(points), 4*2*6)
        self.assertEqual(len(ranges), 4*2*4)
        one = points[(points.weeks_ahead == 1) & (points.model == "production")]
        self.assertTrue(np.allclose(one.mae_skill_pct, 0))
        self.assertTrue(np.allclose(ranges.coverage_pct + ranges.below_pct + ranges.above_pct, 100))
        self.assertTrue((points.rmse_eur_100kg >= points.mae_eur_100kg - 1e-12).all())

    def test_interval_score_penalizes_misses_and_width(self):
        actual = np.array([10., 7., 13.])
        low = np.array([8., 8., 8.])
        high = np.array([12., 12., 12.])
        np.testing.assert_allclose(interval_score(actual, low, high, .8), [4., 14., 14.])

    def test_short_history_rejected(self):
        with self.assertRaisesRegex(ValueError, "pre-test"):
            rolling_audit(prices().iloc[:300])

    def test_stress_scenarios_use_last_complete_same_week(self):
        frame = pd.DataFrame({
            "week_start": pd.to_datetime(["2026-12-07", "2026-12-14"]),
            "pig_eur_100kg": [140., 150.], "grain_eur_t": [200., np.nan],
            "signal": [7., np.nan],
        })
        result = market_scenarios(frame)
        self.assertTrue(result.reference_week.eq("2026-12-07").all())
        self.assertAlmostEqual(result.iloc[0].signal_kg_grain_per_kg_pig, 7.)
        self.assertAlmostEqual(result.iloc[3].signal_kg_grain_per_kg_pig, 7*.9/1.1)
        self.assertAlmostEqual(result.iloc[3].change_vs_observed_pct, -18.18181818181818)
        frame.loc[0,"signal"] = 1
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            market_scenarios(frame)

    def test_cannot_calibrate_against_missing_same_week_signal(self):
        empty = pd.DataFrame({"week_start":[date(2026,12,7)],"signal":[np.nan],
                              "pig_eur_100kg":[140.],"grain_eur_t":[np.nan]})
        with self.assertRaisesRegex(ValueError, "complete"):
            market_scenarios(empty)


if __name__ == "__main__":
    unittest.main()
