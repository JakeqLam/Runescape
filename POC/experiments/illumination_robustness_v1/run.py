"""Run the Phase 3C illumination-robustness experiment."""
from __future__ import annotations

import sys
from pathlib import Path

from experiments.harness.cli import main

EXPERIMENT_DIR = Path(__file__).resolve().parent


if __name__ == "__main__":
    raise SystemExit(
        main(["run", "--config", str(EXPERIMENT_DIR / "config.json"), *sys.argv[1:]])
    )
