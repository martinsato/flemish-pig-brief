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
    "08_summary.py",
)


def main():
    for script in SCRIPTS:
        script_path = PROJECT_ROOT / script
        if not script_path.is_file():
            print(f"Pipeline failed: {script} was not found.", file=sys.stderr)
            return 1

        print(f"[pipeline] Running {script}", flush=True)
        try:
            result = subprocess.run(
                [sys.executable, str(script_path)],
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
    raise SystemExit(main())
