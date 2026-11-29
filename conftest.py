"""pytest configuration.

ui_smoke_test.py is a standalone script (it runs its checks and calls
sys.exit when imported), but its name matches pytest's *_test.py pattern.
Collecting it as a test module aborts the whole run with INTERNALERROR, so
pytest must not import it directly. It still runs as part of the suite via
test_scripts.py, which executes it in a subprocess.
"""

collect_ignore = ["ui_smoke_test.py", "regression_baseline.py"]
