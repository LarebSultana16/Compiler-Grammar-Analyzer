"""Run the two standalone check scripts as part of the pytest suite.

    tests/ui_smoke_test.py          UI smoke test (works without Streamlit)
    tests/regression_baseline.py    compares the parsers with baseline.json

Each script is executed in its own process and must exit with status 0.
Their output is included in the failure message.
"""

import subprocess
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TESTS_DIR.parent


def run_script(*args):
    return subprocess.run(
        [sys.executable, "-B", *args],
        cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=600,
    )


class TestStandaloneScripts(unittest.TestCase):

    def test_ui_smoke_test_passes(self):
        done = run_script(str(TESTS_DIR / "ui_smoke_test.py"))
        failed = [line for line in done.stdout.splitlines() if "[FAIL]" in line]
        self.assertEqual(done.returncode, 0,
                         "\n".join(failed) or done.stdout[-2000:] + done.stderr[-2000:])

    def test_regression_baseline_matches(self):
        done = run_script(str(TESTS_DIR / "regression_baseline.py"), "--check")
        self.assertEqual(done.returncode, 0,
                         done.stdout[-3000:] + done.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
