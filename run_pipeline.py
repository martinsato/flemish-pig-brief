import argparse
from datetime import date
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
SCRIPTS = (
    "01_pigs.py",
    "02_feed.py",
    "03_signal.py",
    "04_baseline.py",
    "05_model.py",
    "06_forecast.py",
    "07_reliability.py",
    "08_summary.py",
    "09_profitability.py",
    "10_eu_markets.py",
)


def main(snapshot_date=None):
    if snapshot_date is not None:
        try:
            snapshot_date = date.fromisoformat(snapshot_date).isoformat()
        except ValueError:
            print("Snapshot date must be YYYY-MM-DD.", file=sys.stderr)
            return 1
        snapshots = {
            "01_pigs.py": PROJECT_ROOT / "data" / "raw" / f"pigs_{snapshot_date}.json",
            "02_feed.py": PROJECT_ROOT / "data" / "raw" / f"cereals_{snapshot_date}.json",
        }
        missing = [str(path) for path in snapshots.values() if not path.is_file()]
        if missing:
            print("Missing archived snapshots: " + ", ".join(missing), file=sys.stderr)
            return 1
    else:
        snapshots = {}
    for script in SCRIPTS:
        if snapshot_date is not None and script == "10_eu_markets.py":
            # The archived Belgian snapshot predates the independent EU archive.
            # Replay EU separately with its own CSV/provenance date.
            print("[pipeline] Skipping EU comparison for historical Belgian-only replay", flush=True)
            continue
        script_path = PROJECT_ROOT / script
        if not script_path.is_file():
            print(f"Pipeline failed: {script} was not found.", file=sys.stderr)
            return 1

        print(f"[pipeline] Running {script}", flush=True)
        try:
            command = [sys.executable, str(script_path)]
            if script in snapshots:
                command.extend(["--raw-file", str(snapshots[script])])
            result = subprocess.run(
                command,
                cwd=PROJECT_ROOT,
                check=False,
            )
        except OSError as exc:
            print(f"Pipeline failed to start {script}: {exc}", file=sys.stderr)
            return 1

        if result.returncode != 0:
            print(
                f"Pipeline failed at {script} (exit code {result.returncode}).",
                file=sys.stderr,
            )
            return result.returncode if result.returncode > 0 else 1

    print("[pipeline] All scripts completed.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the pig-market data pipeline")
    parser.add_argument("--snapshot-date", help="Offline replay of both archived JSON files (YYYY-MM-DD)")
    raise SystemExit(main(parser.parse_args().snapshot_date))
