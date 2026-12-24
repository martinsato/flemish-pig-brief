import contextlib
import io
import subprocess
import sys
import unittest
from unittest.mock import call, patch

import run_pipeline


class PipelineTests(unittest.TestCase):
    def test_runs_scripts_in_order_with_current_interpreter_and_project_root(self):
        with patch.object(
            run_pipeline.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 0),
        ) as run:
            with contextlib.redirect_stdout(io.StringIO()):
                result = run_pipeline.main()

        self.assertEqual(result, 0)
        expected_calls = [
            call(
                [sys.executable, str(run_pipeline.PROJECT_ROOT / script)],
                cwd=run_pipeline.PROJECT_ROOT,
                check=False,
            )
            for script in run_pipeline.SCRIPTS
        ]
        self.assertEqual(run.call_args_list, expected_calls)

    def test_stops_at_failed_script_and_reports_its_name_and_exit_code(self):
        results = [
            subprocess.CompletedProcess([], 0),
            subprocess.CompletedProcess([], 0),
            subprocess.CompletedProcess([], 0),
            subprocess.CompletedProcess([], 7),
        ]
        stderr = io.StringIO()
        with patch.object(run_pipeline.subprocess, "run", side_effect=results) as run:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(stderr):
                result = run_pipeline.main()

        self.assertEqual(result, 7)
        self.assertEqual(run.call_count, 4)
        self.assertIn("04_baseline.py", stderr.getvalue())
        self.assertIn("exit code 7", stderr.getvalue())


    def test_snapshot_replay_passes_files_only_to_ingestion_scripts(self):
        with patch.object(run_pipeline.subprocess, "run",
                          return_value=subprocess.CompletedProcess([], 0)) as run:
            with contextlib.redirect_stdout(io.StringIO()):
                result = run_pipeline.main("2026-12-16")
        self.assertEqual(result, 0)
        commands = [c.args[0] for c in run.call_args_list]
        for i, prefix in enumerate(("pigs", "cereals")):
            self.assertEqual(commands[i][-2], "--raw-file")
            self.assertEqual(commands[i][-1], str(run_pipeline.PROJECT_ROOT / "data" /
                "raw" / f"{prefix}_2026-12-16.json"))
        self.assertNotIn(str(run_pipeline.PROJECT_ROOT / "10_eu_markets.py"), [c[1] for c in commands])
        self.assertEqual(len(commands), len(run_pipeline.SCRIPTS) - 1)
        for command in commands[2:]:
            self.assertEqual(len(command), 2)

    def test_missing_snapshots_fail_before_running_scripts(self):
        with patch.object(run_pipeline.subprocess, "run") as run:
            with contextlib.redirect_stderr(io.StringIO()):
                result = run_pipeline.main("2000-01-01")
        self.assertEqual(result, 1)
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
