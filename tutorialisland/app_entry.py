"""Entry point for TutorialIsland.exe and `python -m tutorialisland`."""

from __future__ import annotations

import argparse
import json
import traceback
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
            from tutorialisland.ti002 import run_and_write as run_ti002

            ti002 = run_ti002(output_dir=data_dir() / "benchmark")
            payload["ti002_experiment"] = ti002["experiment"]["id"]
            payload["ti002_aggregate"] = ti002["aggregate"]
            payload["ti002_regression"] = ti002.get("regression", {}).get("status")
            payload["ok"] = bool(
                payload["ok"]
                and ti002["aggregate"]["ocr_fixed_tutorial_font_abstained"]
                and ti002["aggregate"]["real_frame_completion_fail_closed"]
                and ti002.get("regression", {}).get("status")
                in {"passed", "baseline_created"}
            )
        except Exception as exc:  # noqa: BLE001 - smoke must report failures
            payload["ti002_error"] = f"{type(exc).__name__}: {exc}"
            payload["ok"] = False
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


def capture_window(
    *,
    pid: int | None,
    title_hint: str,
    full_client: bool,
    episode_id: str | None,
    result_output: str | None,
) -> int:
    from tutorialisland.capture import capture_window_frame
    from tutorialisland.observations import record_frame_episode

    payload: dict = {
        "app": APP_NAME,
        "version": APP_VERSION,
        "ok": False,
        "data_dir": str(data_dir()),
    }
    try:
        captured = capture_window_frame(
            pid=pid, title_hint=title_hint, full_client=full_client
        )
        frame = captured["frame"]
        source_id = f"live:{captured['title']}"
        path = record_frame_episode(
            frame,
            episode_id=episode_id,
            source_id=source_id,
            notes="Captured read-only from live RuneLite window via TutorialIsland CLI.",
        )
        episode = json.loads(path.read_text(encoding="utf-8"))
        frame_entry = episode["frames"][0]
        perception = frame_entry["perception"]
        payload.update(
            {
                "ok": True,
                "episode_path": str(path),
                "source_window": captured["title"],
                "source_pid": captured["pid"],
                "full_client": captured["full_client"],
                "frame_width": frame_entry["width"],
                "frame_height": frame_entry["height"],
                "frame_sha256": frame_entry["image_sha256"],
                "world": perception.get("world"),
                "dialogue_panel_present": (perception.get("dialogue") or {}).get(
                    "panel_present"
                ),
                "dialogue_abstained": (perception.get("dialogue") or {}).get(
                    "abstained"
                ),
            }
        )
    except Exception as exc:  # noqa: BLE001 - CLI capture must report failures
        payload["error"] = f"{type(exc).__name__}: {exc}"
        payload["traceback"] = traceback.format_exc()
    _write_payload(result_output, payload)
    if result_output is None:
        print(json.dumps(payload, indent=2))
    return 0 if payload["ok"] else 1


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
    parser.add_argument(
        "--run-ti002",
        action="store_true",
        help="Run TI-002 real-frame evaluation and exit",
    )
    parser.add_argument(
        "--capture-window",
        action="store_true",
        help="Capture and record one read-only live RuneLite frame, then exit",
    )
    parser.add_argument("--pid", type=int, default=None, help="RuneLite window PID")
    parser.add_argument(
        "--title",
        default="SuperHehe",
        help="RuneLite window title substring (default SuperHehe)",
    )
    parser.add_argument(
        "--full-client",
        action="store_true",
        help="Keep RuneLite sidebar in the recorded capture",
    )
    parser.add_argument("--episode-id", default=None, help="Recorded episode id")
    parser.add_argument(
        "--result-output",
        default=None,
        help="Write capture/result JSON to this path",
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
    if args.run_ti002:
        from tutorialisland.ti002 import run_and_write as run_ti002

        result = run_ti002()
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
    if args.capture_window:
        return capture_window(
            pid=args.pid,
            title_hint=args.title,
            full_client=args.full_client,
            episode_id=args.episode_id,
            result_output=args.result_output,
        )
    from tutorialisland.gui import main as gui_main

    return gui_main()


if __name__ == "__main__":
    raise SystemExit(main())
