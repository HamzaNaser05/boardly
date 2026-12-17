"""Run Alembic commands from the tests, like typing `uv run alembic ...` in apps/api.

Alembic runs as a separate process, so its own logging setup and event loop cannot
interfere with the tests. It inherits DATABASE_URL, which conftest.py sets to the
test database.
"""

import subprocess
import sys
from pathlib import Path

# The folder with alembic.ini (apps/api).
API_DIR = Path(__file__).resolve().parent.parent


def run_alembic(*args: str) -> subprocess.CompletedProcess[str]:
    """Run `alembic <args>` and return the result, including its output."""
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=API_DIR,
        capture_output=True,
        text=True,
    )
