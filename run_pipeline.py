import subprocess
import sys
from pathlib import Path


SCRIPTS = (
    "01_pigs.py",
    "02_feed.py",
    "03_signal.py",
    "04_baseline.py",
    "05_model.py",
    "06_forecast.py",
    "08_summary.py",
)


def find_project_root(script_file=None, start_dir=None):
    candidates = []
    if script_file:
        candidates.append(Path(script_file).resolve().parent)

    working_directory = Path(start_dir or Path.cwd()).resolve()
    candidates.extend((working_directory, *working_directory.parents))
    for candidate in dict.fromkeys(candidates):
        if all((candidate / script).is_file() for script in SCRIPTS):
            return candidate

    raise FileNotFoundError(
        "Could not locate the project root. Run this from the repository "
        "directory, or change the notebook's working directory to the "
        "directory containing run_pipeline.py."
    )


PROJECT_ROOT = find_project_root(globals().get("__file__"))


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
