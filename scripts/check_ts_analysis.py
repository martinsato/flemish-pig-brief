"""Independently verify R's forecast rows, chronology, metrics and selection."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

HORIZONS = (1, 4, 8, 12)
MODELS = ("naive", "seasonal_naive", "production", "arima_110", "arima_011", "sarima_110_100_52")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def equal(actual, expected, label):
    require(np.allclose(actual, expected, atol=1e-7, rtol=1e-9, equal_nan=True), f"{label} mismatch")


def verify(root, out):
    root, out = Path(root), Path(out)
    y = pd.read_csv(root/"pig_prices.csv", parse_dates=["week_start"]).query("pigClass == 'E'")
    y = y.loc[y.week_start >= "2015-11-16"].set_index("week_start").price_eur.sort_index()
    n = len(y)
    require(n >= 400 and y.index.equals(pd.date_range("2015-11-16", periods=n, freq="7D")), "Class E calendar mismatch")
    rows = pd.read_csv(out/"ts_backtest.csv", parse_dates=["origin_week","target_week"])
    scores = pd.read_csv(out/"ts_accuracy.csv")
    chosen = pd.read_csv(out/"ts_selected.csv")
    latest = pd.read_csv(out/"ts_latest.csv", parse_dates=["origin_week","target_week"])
    keys = ["phase","model","origin_week","weeks_ahead"]
    require(len(rows) == 624 and not rows.duplicated(keys).any(), "Forecast row grid mismatch")
    require(set(rows.status) <= {"ok","failed"}, "Unknown forecast status")
    require(rows.forecast_eur_100kg.notna().equals(rows.status.eq("ok")), "Forecast status/missingness mismatch")
    for model in MODELS[3:]:
        require(rows.loc[rows.model==model,"status"].eq("ok").any(), f"No successful {model} fits")
    require(np.isfinite(rows.loc[rows.status=="ok","forecast_eur_100kg"]).all(), "Nonfinite forecast")
    for phase, origins in (("validation",range(n-121,n-72,4)), ("test",range(n-61,n-12,4))):
        expected = {(phase,m,y.index[i],h) for i in origins for m in MODELS for h in HORIZONS}
        actual = set(rows.loc[rows.phase==phase,keys].itertuples(index=False,name=None))
        require(actual==expected, f"{phase} origins/keys mismatch")
    require(rows.loc[rows.phase=="validation","target_week"].max() <= rows.loc[rows.phase=="test","origin_week"].min(),
            "Validation target not yet observed at test start")
    require((rows.target_week == rows.origin_week + pd.to_timedelta(7*rows.weeks_ahead, unit="D")).all(), "Target date mismatch")
    require((rows.training_n.to_numpy() == y.index.get_indexer(rows.origin_week)+1).all(), "Training size mismatch")
    equal(rows.actual_eur_100kg, y.reindex(rows.target_week).to_numpy(), "Actual values")
    # Match the independent earlier Week 2 audit, not a second R implementation.
    earlier = pd.read_csv(root/"forecast_audit_rows.csv",parse_dates=["origin_week","target_week"])
    for model, column in (("naive","last_value"),("seasonal_naive","seasonal_naive"),("production","production")):
        sample = rows.loc[rows.model==model].merge(earlier,on=["origin_week","target_week","weeks_ahead"],validate="one_to_one")
        require(len(sample)==104,f"{model} missing benchmark audit rows")
        equal(sample.forecast_eur_100kg,sample[column],f"{model} Week 2 reproduction")
    require(len(scores)==48 and not scores.duplicated(["phase","weeks_ahead","model"]).any(),"Score grid mismatch")
    for (phase,h), group in rows.groupby(["phase","weeks_ahead"]):
        base = group.loc[group.model=="naive"]
        base_mae = np.abs(base.forecast_eur_100kg-base.actual_eur_100kg).mean()
        for model in MODELS:
            r = group.loc[group.model==model]
            s = scores.loc[(scores.phase==phase)&(scores.weeks_ahead==h)&(scores.model==model)].iloc[0]
            good = r.status=="ok"
            require(s.n_expected==13 and s.n_success==good.sum() and bool(s.complete)==(good.sum()==13), "Score counts mismatch")
            if good.sum()==13:
                error = r.forecast_eur_100kg-r.actual_eur_100kg
                mae = np.abs(error).mean()
                expected = [mae,np.sqrt(np.mean(error**2)),error.mean(),
                            100*(1-mae/base_mae) if base_mae>0 else np.nan]
            else:
                expected = [np.nan]*4
            equal(s[["mae_eur_100kg","rmse_eur_100kg","bias_eur_100kg","mae_skill_pct"]].to_numpy(dtype=float),expected,"Score")
    require(set(chosen.weeks_ahead)==set(HORIZONS) and len(chosen)==4,"Selection grid mismatch")
    require(len(latest)==4 and set(latest.weeks_ahead)==set(HORIZONS),"Latest forecast grid mismatch")
    for h in HORIZONS:
        validation=scores.loc[(scores.phase=="validation")&(scores.weeks_ahead==h)&scores.complete].copy()
        validation["order"]=validation.model.map({m:i for i,m in enumerate(MODELS)})
        winner=validation.sort_values(["mae_eur_100kg","order"]).iloc[0]
        s=chosen.loc[chosen.weeks_ahead==h].iloc[0]
        require(s.model==winner.model,"Selection not based solely on validation MAE")
        equal(s.validation_mae_eur_100kg,winner.mae_eur_100kg,"Selection MAE")
        f=latest.loc[latest.weeks_ahead==h].iloc[0]
        require(f.model==s.model and f.origin_week==y.index[-1] and f.target_week==y.index[-1]+pd.Timedelta(weeks=h),"Latest forecast mismatch")
        require(f.status in ("ok","failed") and (pd.notna(f.forecast_eur_100kg)==(f.status=="ok")),"Latest forecast status mismatch")
    # Train-only development sample and logical decisions.
    dev=pd.read_csv(out/"ts_decomposition.csv",parse_dates=["week_start"])
    cutoff=y.index[n-121]
    require(dev.week_start.iloc[-1]==cutoff and len(dev)==n-120,"Development sample leaked")
    equal(dev.log_price, np.log(y.iloc[:n-120]),"Development log prices")
    equal(dev.seasonal+dev.trend+dev.remainder,dev.log_price,"STL reconstruction")
    tests=pd.read_csv(out/"ts_stationarity.csv",parse_dates=["development_end"])
    require(len(tests)==8 and (tests.development_end==cutoff).all(),"Stationarity test dates or grid mismatch")
    require(np.isfinite(tests[["statistic","critical_5pct"]]).all().all(),"Nonfinite unit-root statistic")
    expected=np.where(tests.test.str.startswith("ADF"),tests.statistic<tests.critical_5pct,tests.statistic>tests.critical_5pct)
    require(np.array_equal(tests.reject_5pct,expected),"Stationarity decision mismatch")
    b=pd.read_csv(out/"ts_break_test.csv",parse_dates=["development_end","candidate_break_week"])
    require(len(b)==1 and b.development_end.iloc[0]==cutoff and y.index[0]<=b.candidate_break_week.iloc[0]<=cutoff,"Break date mismatch")
    require(b.reject_5pct.iloc[0]==(b.statistic.iloc[0]<b.critical_5pct.iloc[0]),"Break-test decision mismatch")
    ac=pd.read_csv(out/"ts_acf_pacf.csv")
    require(len(ac)==120 and np.isfinite(ac[["acf","pacf"]]).all().all(),"ACF/PACF grid mismatch")
    d=pd.read_csv(out/"ts_residual_diagnostics.csv")
    require(set(d.model)==set(MODELS[3:]),"Residual diagnostic model grid mismatch")
    require(d.loc[d.status=="ok","p_value"].between(0,1).all(),"Invalid Ljung-Box p-value")
    require(all((out/name).stat().st_size>1000 for name in ("ts_development.png","ts_forecasts.png","ts_analysis.md")),"Missing charts/report")
    summary=pd.DataFrame([{"reference_week": y.index[-1].date().isoformat(),"forecast_rows":len(rows),
                           "scores":len(scores),"selected_horizons":len(chosen),"status":"PASS"}])
    summary.to_csv(out/"ts_validation.csv",index=False)
    print("Independent Python verification PASS: 624 forecast rows, benchmarks, selection, and diagnostics.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",default="data/clean")
    parser.add_argument("--out",default="data/clean")
    args=parser.parse_args()
    verify(args.root,args.out)
