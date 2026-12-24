from dataclasses import replace
from datetime import date
import importlib
from pathlib import Path
import tempfile
import unittest

import numpy as np
import pandas as pd

from farm_profitability import (Reference, budget, load_assumptions, load_reference,
                                scenario, sensitivity_table, simulate, simulation_summary, stress_table)

ROOT = Path(__file__).resolve().parents[1]


class FarmProfitabilityTests(unittest.TestCase):
    def setUp(self):
        self.farm, self.sim = load_assumptions(ROOT / "config/finishing_assumptions.json")
        self.ref = Reference(date(2026, 12, 7), date(2026, 12, 7), 150, 200)

    def test_budget_units_and_mortality(self):
        m = budget(self.farm, 150, 200)
        # 120 * .78 * .975 = 91.26 marketed carcass kg/placement.
        self.assertAlmostEqual(m["marketed_carcass_kg_per_placement"], 91.26)
        self.assertAlmostEqual(m["revenue_eur_per_placement"], 136.89)
        self.assertAlmostEqual(m["feed_kg_per_placement"], 266)
        self.assertAlmostEqual(m["formulated_feed_proxy_eur_t"], 280)
        self.assertAlmostEqual(m["feed_cost_eur_per_placement"], 74.48)
        self.assertAlmostEqual(m["contribution_eur_per_placement"], -12.59)
        self.assertAlmostEqual(m["margin_after_assumed_overhead_eur_per_placement"], -27.59)
        no_losses = budget(replace(self.farm, mortality_fraction=0), 150, 200)
        self.assertGreater(no_losses["contribution_eur_per_placement"], m["contribution_eur_per_placement"])
        self.assertEqual(no_losses["feed_cost_eur_per_placement"], m["feed_cost_eur_per_placement"])

    def test_break_even_prices_solve_budget(self):
        base = budget(self.farm, 150, 200)
        for threshold, margin in (
            ("contribution_break_even_eur_100kg", "contribution_eur_per_placement"),
            ("modeled_full_cost_break_even_eur_100kg", "margin_after_assumed_overhead_eur_per_placement"),
        ):
            self.assertAlmostEqual(budget(self.farm, base[threshold], 200)[margin], 0, places=10)

    def test_sensitivity_direction_and_explicit_grain_uplift(self):
        key = "contribution_eur_per_placement"
        base = scenario(self.farm, self.ref, 0, 0)
        higher_price = scenario(self.farm, self.ref, 10, 0)
        higher_grain = scenario(self.farm, self.ref, 0, 10)
        worse_fcr = scenario(self.farm, self.ref, 0, 0, 10)
        self.assertGreater(higher_price[key], base[key])
        self.assertLess(higher_grain[key], base[key])
        self.assertLess(worse_fcr[key], base[key])
        self.assertAlmostEqual(higher_grain["formulated_feed_proxy_eur_t"], 300)
        grid = sensitivity_table(self.farm, self.ref)
        self.assertEqual(len(grid), 25)
        self.assertFalse(grid.duplicated(["pig_price_change_pct", "grain_price_change_pct"]).any())
        self.assertAlmostEqual(grid.query("pig_price_change_pct==0 and grain_price_change_pct==0")[key].item(), base[key])
        self.assertEqual(len(stress_table(self.farm, self.ref)), 7)

    def test_simulation_seed_reproducibility_and_summary(self):
        first = simulate(self.farm, self.ref, self.sim)
        second = simulate(self.farm, self.ref, self.sim)
        pd.testing.assert_frame_equal(first, second)
        self.assertEqual(len(first), self.sim.draws)
        third = simulate(self.farm, self.ref, replace(self.sim, seed=self.sim.seed + 1))
        self.assertFalse(first.equals(third))
        summary = simulation_summary(first)
        self.assertTrue(((summary.fraction_below_zero >= 0) & (summary.fraction_below_zero <= 1)).all())
        self.assertTrue((summary.p05_eur <= summary.p50_eur).all())
        self.assertTrue((summary.p50_eur <= summary.p95_eur).all())
        for row in summary.itertuples():
            self.assertEqual(row.fraction_below_zero, (first[row.metric] < 0).mean())
        np.testing.assert_allclose(first.iloc[:, 0] - first.iloc[:, 1], 15)

    def test_invalid_farm_and_simulation_values(self):
        for kwargs in ({"mortality_fraction": 1}, {"carcass_yield_fraction": 0},
                       {"placement_live_kg": 121}, {"feed_conversion_kg_per_kg_gain": -1},
                       {"piglet_cost_eur_per_placed_pig": float("nan")},
                       {"feed_uplift_eur_per_t": True}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                replace(self.farm, **kwargs)
        for kwargs in ({"draws": 0}, {"seed": -1}, {"draws": 1.5},
                       {"grain_price_multiplier": (0, 1, 2)}, {"pig_price_multiplier": (1, 1, 1)}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                replace(self.sim, **kwargs)
        for prices in ((0, 200), (150, float("inf"))):
            with self.assertRaises(ValueError):
                budget(self.farm, *prices)

    def test_reference_matches_week_without_imputing_and_checks_input(self):
        header = "week_start,pig_eur_100kg,Feed barley,Feed wheat,grain_eur_t,signal\n"
        rows = ("2026-12-14,160,,,," + "\n"
                "2026-12-07,150,190,210,200,7.5\n")
        with tempfile.TemporaryDirectory() as tmp:
            signal = Path(tmp) / "signal.csv"
            signal.write_text(header + rows)
            ref = load_reference(signal)
            self.assertEqual(ref, Reference(date(2026, 12, 7), date(2026, 12, 14), 150, 200))
            for bad in (
                rows + "2026-12-07,150,190,210,200,7.5\n",
                rows.replace("200,7.5", "201,7.5"),
                rows.replace("200,7.5", "200,8"),
                rows.replace("2026-12-07", "2026-12-08"),
                rows.replace("160,,,,", "160,,,200,8"),
                header, "2026-12-14,160,,,,\n",
                rows.replace("150,190", "0,190"),
            ):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    signal.write_text(header + bad)
                    load_reference(signal)

    def test_generated_report_and_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            signal = tmp / "signal.csv"
            signal.write_text("week_start,pig_eur_100kg,Feed barley,Feed wheat,grain_eur_t,signal\n"
                              "2026-12-07,150,190,210,200,7.5\n")
            out = tmp / "out"
            importlib.import_module("09_profitability").run(
                signal, ROOT / "config/finishing_assumptions.json", out)
            expected = {"farm_profitability.csv", "farm_stress_scenarios.csv",
                        "farm_sensitivity.csv", "farm_risk_simulation.csv",
                        "farm_profitability.md", "farm_profitability.png"}
            self.assertEqual({p.name for p in out.iterdir()}, expected)
            report = (out / "farm_profitability.md").read_text()
            self.assertIn("NOT measured farm profit", report)
            self.assertIn("NOT an estimated real-world loss probability", report)
            self.assertIn("2026-12-07", report)
            self.assertIn("€-12.59", report)
            for path in out.glob("*.csv"):
                df = pd.read_csv(path)
                self.assertEqual(set(df.market_week_start), {"2026-12-07"})
                self.assertFalse(df.isna().any().any(), path.name)
            self.assertGreater((out / "farm_profitability.png").stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()
