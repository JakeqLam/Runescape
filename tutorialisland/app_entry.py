"""Entry point for TutorialIsland.exe and `python -m tutorialisland`."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from tutorialisland import APP_NAME, APP_VERSION, data_dir
from tutorialisland.run import run_and_write


def _write_payload(output_path: str | None, payload: dict) -> None:
    if output_path:
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n"
        )


def smoke_test(output_path: str | None = None) -> int:
    import traceback

    payload: dict = {
        "app": APP_NAME,
        "version": APP_VERSION,
        "ok": False,
        "data_dir": str(data_dir()),
        "gui_importable": False,
    }
    try:
        from tutorialisland.curriculum import (
            load_curriculum,
            load_manifest,
            load_reference,
        )

        manifest = load_manifest()
        objective = load_curriculum()
        reference = load_reference()
        result = run_and_write(output_dir=data_dir() / "benchmark")
        payload.update(
            {
                "ok": bool(result["aggregate"]["independent_decision_accuracy"] == 1.0),
                "manifest_dataset_id": manifest.dataset_id,
                "manifest_version": manifest.version,
                "manifest_files": len(manifest.files),
                "curriculum_objective": objective.objective_id,
                "curriculum_steps": list(objective.step_ids),
                "reference_id": reference.get("reference_id"),
                "reference_optional": True,
                "benchmark_experiment": result["experiment"]["id"],
                "aggregate": result["aggregate"],
                "regression": result.get("regression", {}).get("status"),
            }
        )
        try:
            import tkinter  # noqa: F401

            from tutorialisland import gui as _gui  # noqa: F401

            payload["gui_importable"] = True
        except Exception as exc:  # noqa: BLE001 - smoke report records import failure
            payload["gui_import_error"] = str(exc)
    except Exception as exc:  # noqa: BLE001 - frozen smoke must record failures
        payload["error"] = f"{type(exc).__name__}: {exc}"
        payload["traceback"] = traceback.format_exc()
    _write_payload(output_path, payload)
    return 0 if payload["ok"] and payload["gui_importable"] else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="TutorialIsland", description=APP_NAME)
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Run headless offline self-test and exit",
    )
    parser.add_argument(
        "--smoke-output", default=None, help="Write smoke-test JSON result to path"
    )
    parser.add_argument(
        "--run-benchmark",
        action="store_true",
        help="Run initial RuneScape Guide benchmark and exit",
    )
    parser.add_argument("--version", action="store_true", help="Print version and exit")
    args = parser.parse_args(argv)
    if args.version:
        print(APP_VERSION)
        return 0
    if args.smoke_test:
        return smoke_test(args.smoke_output)
    if args.run_benchmark:
        result = run_and_write()
        print(
            json.dumps(
                {
                    "experiment": result["experiment"]["id"],
                    "aggregate": result["aggregate"],
                    "regression": result.get("regression", {}).get("status"),
                },
                indent=2,
            )
        )
        return 0
    from tutorialisland.gui import main as gui_main

    return gui_main()


if __name__ == "__main__":
    raise SystemExit(main())
