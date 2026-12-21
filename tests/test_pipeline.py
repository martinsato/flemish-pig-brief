import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import call, patch

import run_pipeline


class PipelineTests(unittest.TestCase):
    def test_discovers_project_root_when_run_from_a_pasted_cell_without_file(self):
        with tempfile.TemporaryDirectory() as directory:
            project_root = run_pipeline.Path(directory)
            nested_directory = project_root / "notebooks" / "analysis"
            nested_directory.mkdir(parents=True)
            for script in run_pipeline.SCRIPTS:
                (project_root / script).touch()

            source = (
                run_pipeline.Path(__file__).resolve().parents[1] / "run_pipeline.py"
            ).read_text(encoding="utf-8")
            namespace = {"__name__": "pasted_notebook_cell"}
            original_directory = os.getcwd()
            try:
                os.chdir(nested_directory)
                exec(compile(source, "<notebook-cell>", "exec"), namespace)
            finally:
                os.chdir(original_directory)

        self.assertNotIn("__file__", namespace)
        self.assertEqual(namespace["PROJECT_ROOT"], project_root)

    def test_missing_project_root_has_actionable_error(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(
                FileNotFoundError, "change the notebook's working directory"
            ):
                run_pipeline.find_project_root(start_dir=directory)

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


if __name__ == "__main__":
    unittest.main()
