"""Illustrative purchased-piglet finishing budget, in EUR per pig placed.

Market quotes are Belgian class E carcass EUR/100 kg and the 50/50 wheat/barley
EUR/t proxy, from the same reference week. Farm assumptions are NOT survey data.
The model charges full feed and other costs to every placement, including losses.
"""
from dataclasses import dataclass, fields
from datetime import date
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd


def _number(value, name):
    if (isinstance(value, (bool, np.bool_)) or
            not isinstance(value, (int, float, np.integer, np.floating)) or
            not math.isfinite(value)):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


@dataclass(frozen=True)
class Farm:
    placement_live_kg: float
    sale_live_kg: float
    carcass_yield_fraction: float
    feed_conversion_kg_per_kg_gain: float
    mortality_fraction: float
    piglet_cost_eur_per_placed_pig: float
    feed_uplift_eur_per_t: float
    other_variable_cost_eur_per_placed_pig: float
    allocated_overhead_eur_per_placed_pig: float

    def __post_init__(self):
        for f in fields(self):
            if _number(getattr(self, f.name), f.name) < 0:
                raise ValueError(f"{f.name} must be nonnegative")
        if not 0 < self.placement_live_kg < self.sale_live_kg:
            raise ValueError("Require positive placement weight below sale weight")
        if not 0 < self.carcass_yield_fraction <= 1:
            raise ValueError("Carcass yield must be in (0, 1]")
        if self.feed_conversion_kg_per_kg_gain <= 0:
            raise ValueError("Feed conversion must be positive")
        if not 0 <= self.mortality_fraction < 1:
            raise ValueError("Mortality must be in [0, 1)")


@dataclass(frozen=True)
class Simulation:
    draws: int
    seed: int
    pig_price_multiplier: tuple
    grain_price_multiplier: tuple
    feed_conversion_multiplier: tuple

    def __post_init__(self):
        if type(self.draws) is not int or not 1 <= self.draws <= 1_000_000:
            raise ValueError("draws must be an integer in [1, 1000000]")
        if type(self.seed) is not int or not 0 <= self.seed < 2**64:
            raise ValueError("seed must be a nonnegative integer below 2^64")
        for name in ("pig_price_multiplier", "grain_price_multiplier", "feed_conversion_multiplier"):
            values = getattr(self, name)
            if not isinstance(values, (list, tuple)) or len(values) != 3:
                raise ValueError(f"{name} needs three values: minimum, mode, maximum")
            low, mode, high = (_number(x, name) for x in values)
            if not 0 < low <= mode <= high or low == high:
                raise ValueError(f"{name} requires 0 < minimum <= mode <= maximum and a nonzero range")
            object.__setattr__(self, name, (low, mode, high))


@dataclass(frozen=True)
class Reference:
    week_start: date
    latest_pig_week: date
    pig_eur_100kg: float
    grain_eur_t: float

    def __post_init__(self):
        if (type(self.week_start) is not date or type(self.latest_pig_week) is not date
                or self.week_start.weekday() != 0 or self.latest_pig_week.weekday() != 0
                or self.latest_pig_week < self.week_start):
            raise ValueError("Reference dates must be ordered Monday week starts")
        for name in ("pig_eur_100kg", "grain_eur_t"):
            if _number(getattr(self, name), name) <= 0:
                raise ValueError(f"{name} must be positive")


def load_assumptions(path):
    with Path(path).open(encoding="utf-8") as file:
        raw = json.load(file)
    if not isinstance(raw, dict) or set(raw) != {"farm", "simulation"}:
        raise ValueError("Assumptions require exactly farm and simulation sections")
    try:
        return Farm(**raw["farm"]), Simulation(**raw["simulation"])
    except TypeError as exc:
        raise ValueError(f"Invalid assumption fields: {exc}") from exc


def load_reference(path):
    """Use the last actually observed matched quote, not separate latest values."""
    columns = ["week_start", "pig_eur_100kg", "Feed barley", "Feed wheat",
               "grain_eur_t", "signal"]
    df = pd.read_csv(path, usecols=columns)
    if df.empty:
        raise ValueError("No market rows")
    days = pd.to_datetime(df.week_start, format="%Y-%m-%d", errors="raise")
    if days.isna().any() or days.duplicated().any() or (days.dt.weekday != 0).any():
        raise ValueError("Market weeks must be unique, valid Mondays")
    for col in columns[1:]:
        df[col] = pd.to_numeric(df[col], errors="raise")
        present = df[col].dropna()
        if not np.isfinite(present).all() or (present <= 0).any():
            raise ValueError(f"Nonpositive or nonfinite quote in {col}")
    df["week_start"] = days
    if df.pig_eur_100kg.isna().any():
        raise ValueError("Missing Class E price in signal rows")
    matched = df[["Feed barley", "Feed wheat"]].notna().all(axis=1)
    if not (df.grain_eur_t.notna().equals(matched) and df.signal.notna().equals(matched)):
        raise ValueError("Grain proxy/signal missingness differs from source quotes")
    complete = df.loc[matched].sort_values("week_start")
    if complete.empty:
        raise ValueError("No complete same-week pig and grain quotes")
    expected = (complete["Feed barley"] + complete["Feed wheat"]) / 2
    if not np.allclose(complete.grain_eur_t, expected, rtol=1e-10, atol=1e-10):
        raise ValueError("Grain proxy does not reconcile to wheat and barley")
    if not np.allclose(complete.signal, 10 * complete.pig_eur_100kg / expected,
                       rtol=1e-10, atol=1e-10):
        raise ValueError("Signal does not reconcile to source quotes")
    row = complete.iloc[-1]
    return Reference(row.week_start.date(), df.week_start.max().date(),
                     float(row.pig_eur_100kg), float(row.grain_eur_t))


def budget(farm, pig_eur_100kg, grain_eur_t, fcr_multiplier=1.0):
    """Scalar or array inputs; no rounding until display. All margins per placement."""
    pig, grain, fcr_multiplier = (np.asarray(x, dtype=float)
                                 for x in (pig_eur_100kg, grain_eur_t, fcr_multiplier))
    for arr in (pig, grain, fcr_multiplier):
        if not np.isfinite(arr).all() or (arr <= 0).any():
            raise ValueError("Prices and FCR multipliers must be finite and positive")
    marketed_kg = (1 - farm.mortality_fraction) * farm.sale_live_kg * farm.carcass_yield_fraction
    feed_kg = (farm.sale_live_kg - farm.placement_live_kg) * farm.feed_conversion_kg_per_kg_gain * fcr_multiplier
    feed_eur_t = grain + farm.feed_uplift_eur_per_t
    feed_cost = feed_kg * feed_eur_t / 1000
    revenue = pig * marketed_kg / 100
    variable = feed_cost + farm.piglet_cost_eur_per_placed_pig + farm.other_variable_cost_eur_per_placed_pig
    total = variable + farm.allocated_overhead_eur_per_placed_pig
    return {
        "pig_eur_100kg": pig, "grain_eur_t": grain, "formulated_feed_proxy_eur_t": feed_eur_t,
        "marketed_carcass_kg_per_placement": marketed_kg, "feed_kg_per_placement": feed_kg,
        "revenue_eur_per_placement": revenue, "feed_cost_eur_per_placement": feed_cost,
        "piglet_cost_eur_per_placement": farm.piglet_cost_eur_per_placed_pig,
        "other_variable_cost_eur_per_placement": farm.other_variable_cost_eur_per_placed_pig,
        "variable_cost_eur_per_placement": variable,
        "contribution_eur_per_placement": revenue - variable,
        "allocated_overhead_eur_per_placement": farm.allocated_overhead_eur_per_placed_pig,
        "modeled_total_cost_eur_per_placement": total,
        "margin_after_assumed_overhead_eur_per_placement": revenue - total,
        "contribution_break_even_eur_100kg": 100 * variable / marketed_kg,
        "modeled_full_cost_break_even_eur_100kg": 100 * total / marketed_kg,
    }


STRESSES = (
    ("base", 0, 0, 0),
    ("pig_price_down_10pct", -10, 0, 0),
    ("grain_price_up_10pct", 0, 10, 0),
    ("joint_adverse", -10, 10, 0),
    ("joint_favorable", 10, -10, 0),
    ("feed_conversion_worse_10pct", 0, 0, 10),
    ("joint_adverse_and_worse_fcr", -10, 10, 10),
)


def scenario(farm, ref, pig_pct, grain_pct, fcr_pct=0):
    return budget(farm, ref.pig_eur_100kg * (1 + pig_pct / 100),
                  ref.grain_eur_t * (1 + grain_pct / 100), 1 + fcr_pct / 100)


def stress_table(farm, ref):
    return pd.DataFrame([
        {"scenario": name, "pig_price_change_pct": p, "grain_price_change_pct": g,
         "fcr_change_pct": f, **scenario(farm, ref, p, g, f)}
        for name, p, g, f in STRESSES
    ])


def sensitivity_table(farm, ref):
    rows = []
    for p in (-20, -10, 0, 10, 20):
        for g in (-20, -10, 0, 10, 20):
            model = scenario(farm, ref, p, g)
            rows.append({"pig_price_change_pct": p, "grain_price_change_pct": g,
                         "contribution_eur_per_placement": float(model["contribution_eur_per_placement"]),
                         "margin_after_assumed_overhead_eur_per_placement":
                             float(model["margin_after_assumed_overhead_eur_per_placement"])})
    return pd.DataFrame(rows)


def simulate(farm, ref, config):
    """Independent triangular assumptions; not fitted probabilities or forecasts."""
    rng = np.random.default_rng(config.seed)
    p = rng.triangular(*config.pig_price_multiplier, size=config.draws)
    g = rng.triangular(*config.grain_price_multiplier, size=config.draws)
    f = rng.triangular(*config.feed_conversion_multiplier, size=config.draws)
    result = budget(farm, ref.pig_eur_100kg * p, ref.grain_eur_t * g, f)
    return pd.DataFrame({key: result[key] for key in
                         ("contribution_eur_per_placement", "margin_after_assumed_overhead_eur_per_placement")})


def simulation_summary(draws):
    return pd.DataFrame([
        {"metric": name, "draws": len(values), "mean_eur": float(values.mean()),
         "p05_eur": float(values.quantile(.05)), "p50_eur": float(values.quantile(.5)),
         "p95_eur": float(values.quantile(.95)),
         "draws_below_zero": int((values < 0).sum()),
         "fraction_below_zero": float((values < 0).mean())}
        for name, values in draws.items()
    ])
