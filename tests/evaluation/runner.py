"""CLI runner for the evaluation suite."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    cmd = [sys.executable, "-m", "pytest", str(root / "tests" / "evaluation"), "-m", "evaluation", "-q"]
    raise SystemExit(subprocess.call(cmd))


if __name__ == "__main__":
    main()
