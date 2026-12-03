#!/usr/bin/env python3
"""Run pytest tests marked ``pg``.

Pytest exits with code 5 when the selection collects no tests. This job is
intentionally allowed to stay empty until PG integration tests land, so that
exit code is treated as success.
"""

from __future__ import annotations

import subprocess
import sys

_PYTEST_NO_TESTS_COLLECTED = 5


def main() -> int:
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "tests/",
        "-m",
        "pg",
        "-q",
        "--no-header",
        "--maxfail=10",
    ]
    proc = subprocess.run(cmd, check=False)
    if proc.returncode == _PYTEST_NO_TESTS_COLLECTED:
        print("no pg tests collected, skipping")
        return 0
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
