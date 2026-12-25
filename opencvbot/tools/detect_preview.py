"""Preview goblin and loot detections on live frames or saved images.

Examples (run from the repository root)::

    # one live capture with annotated output
    uv run python -m opencvbot.tools.detect_preview --once --out outputs/preview_live.jpg

    # watch the live client for 15 seconds, saving annotated frames
    uv run python -m opencvbot.tools.detect_preview --duration 15 --interval 0.5 --out-dir outputs/preview

    # run offline on a saved screenshot or a directory of screenshots
    uv run python -m opencvbot.tools.detect_preview --source outputs/frame.png --out outputs/annotated.jpg
    uv run python -m opencvbot.tools.detect_preview --source debug_frames --out-dir outputs/preview

Press F12 to stop a live preview early.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from opencvbot import win32
from opencvbot.layout import resolve_layout
from opencvbot.vision import (
    DEFAULT_TEMPLATES_DIR,
    Detection,
    GoblinVision,
    annotate,
)

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp"}


def _detect(
    frame: np.ndarray,
    vision: GoblinVision,
    label: str,
    layout: str,
    threshold: float | None,
    color_loot: bool = False,
) -> list[Detection]:
    height, width = frame.shape[:2]
    exclude = resolve_layout(width, height, layout).exclusions(width, height)
    detections: list[Detection] = []
    if label in ("all", "goblin"):
        detections.extend(
            vision.find_goblins(frame, exclude=exclude, threshold=threshold)
        )
    if label in ("all", "coins"):
        detections.extend(
            vision.find_loot(
                frame,
                exclude=exclude,
                threshold=threshold,
                allow_color_fallback=color_loot,
            )
        )
    return detections


def _summary_line(detections: list[Detection], label: str) -> str:
    goblins = [d for d in detections if d.label == "goblin"]
    loot = [d for d in detections if d.label != "goblin"]
    parts = []
    if label in ("all", "goblin"):
        best = f" best={goblins[0].score:.2f}" if goblins else ""
        parts.append(f"goblins={len(goblins)}{best}")
    if label in ("all", "coins"):
        parts.append(f"loot={len(loot)}")
    return "  ".join(parts)


def _handle_image(
    path: Path,
    out_path: Path | None,
    out_dir: Path | None,
    args: argparse.Namespace,
    vision: GoblinVision,
) -> int:
    frame = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if frame is None:
        print(f"could not read image: {path}", file=sys.stderr)
        return 1
    t0 = time.perf_counter()
    detections = _detect(
        frame, vision, args.label, args.layout, args.threshold, args.color_loot
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    annotated = annotate(frame, detections)
    if out_path is not None:
        target = out_path
    elif out_dir is not None:
        target = out_dir / f"{path.stem}_annotated.jpg"
    else:
        target = None
    if target is not None:
        target.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(target), annotated)
    print(
        f"{path.name}: {frame.shape[1]}x{frame.shape[0]}  "
        f"{_summary_line(detections, args.label)}  ({elapsed_ms:.0f} ms)"
        + (f"  -> {target}" if target is not None else "")
    )
    if args.verbose:
        for det in detections:
            print(
                f"    {det.label:10s} ({det.x:4d},{det.y:4d}) {det.w:2d}x{det.h:2d} "
                f"score={det.score:.3f} src={det.source}"
            )
    return 0


def _run_live(args: argparse.Namespace, vision: GoblinVision) -> int:
    win32.enable_dpi_awareness()
    hwnd = win32.find_game_window()
    if hwnd is None:
        print(
            "No RuneLite / Old School RuneScape window found (or it is minimised). "
            "Restore the client and try again.",
            file=sys.stderr,
        )
        return 2
    print(f"capturing window {hwnd:#x} {win32.get_window_title(hwnd)!r} (F12 stops)")
    start = time.perf_counter()
    index = 0
    last_print = 0.0
    stop = False
    show = bool(args.show)
    try:
        with win32.WindowCapture(hwnd) as capture:
            while not stop:
                frame = capture.grab()
                t0 = time.perf_counter()
                detections = _detect(
                    frame,
                    vision,
                    args.label,
                    args.layout,
                    args.threshold,
                    args.color_loot,
                )
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                annotated = annotate(frame, detections)
                index += 1
                if args.out_dir is not None:
                    args.out_dir.mkdir(parents=True, exist_ok=True)
                    cv2.imwrite(str(args.out_dir / f"live_{index:04d}.jpg"), annotated)
                if args.out is not None:
                    args.out.parent.mkdir(parents=True, exist_ok=True)
                    cv2.imwrite(str(args.out), annotated)
                now = time.perf_counter()
                if args.once or now - last_print >= args.interval:
                    line = (
                        f"[{now - start:6.2f}s] frame {index}: "
                        f"{_summary_line(detections, args.label)}  ({elapsed_ms:.0f} ms)"
                    )
                    print(line, flush=True)
                    last_print = now
                if show:
                    try:
                        cv2.imshow("opencvbot preview (q quits)", annotated)
                        if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                            stop = True
                    except cv2.error as exc:
                        print(f"cannot open preview window: {exc}", file=sys.stderr)
                        show = False
                if args.verbose and (args.once or index == 1):
                    for det in detections:
                        print(
                            f"    {det.label:10s} ({det.x:4d},{det.y:4d}) {det.w:2d}x{det.h:2d} "
                            f"score={det.score:.3f} src={det.source}"
                        )
                if args.once:
                    break
                if win32.is_key_down(win32.VK_F12):
                    print("F12 pressed - stopping preview")
                    break
                deadline = t0 + args.interval
                while time.perf_counter() < deadline:
                    if win32.is_key_down(win32.VK_F12):
                        print("F12 pressed - stopping preview")
                        stop = True
                        break
                    time.sleep(min(0.05, max(0.0, deadline - time.perf_counter())))
                if stop or time.perf_counter() - start >= args.duration:
                    break
    except KeyboardInterrupt:
        print("\ninterrupted")
    finally:
        if show:
            try:
                cv2.destroyAllWindows()
            except cv2.error:
                pass
    print(f"captured {index} frame(s) in {time.perf_counter() - start:.1f}s")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m opencvbot.tools.detect_preview",
        description="Preview goblin / loot detections on the live client or saved screenshots.",
    )
    parser.add_argument(
        "--source", default="live", help="'live' or path to an image / directory"
    )
    parser.add_argument("--label", choices=("all", "goblin", "coins"), default="all")
    parser.add_argument(
        "--layout", choices=("auto", "resizable", "fixed", "none"), default="auto"
    )
    parser.add_argument(
        "--threshold", type=float, default=None, help="override the score threshold"
    )
    parser.add_argument(
        "--once", action="store_true", help="live mode: capture a single frame"
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=10.0,
        help="live mode: seconds to keep watching",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=0.6,
        help="live mode: seconds between captures",
    )
    parser.add_argument("--out", type=Path, default=None, help="annotated output file")
    parser.add_argument(
        "--out-dir", type=Path, default=None, help="directory for annotated outputs"
    )
    parser.add_argument(
        "--show", action="store_true", help="show annotated frames (q quits)"
    )
    parser.add_argument(
        "--color-loot",
        action="store_true",
        help="also use the experimental bright-yellow blob detector for coin piles",
    )
    parser.add_argument("--verbose", action="store_true", help="print every detection")
    parser.add_argument(
        "--templates-dir",
        type=Path,
        default=DEFAULT_TEMPLATES_DIR,
        help=f"template directory (default: {DEFAULT_TEMPLATES_DIR})",
    )
    args = parser.parse_args(argv)

    try:
        vision = GoblinVision(templates_dir=args.templates_dir)
    except (FileNotFoundError, ValueError) as exc:
        print(f"cannot load templates: {exc}", file=sys.stderr)
        return 2
    if not vision.has_goblin_templates:
        print(
            f"warning: no goblin_*.png templates in {vision.matcher.templates_dir}",
            file=sys.stderr,
        )

    source = args.source
    if source == "live":
        return _run_live(args, vision)

    path = Path(source)
    if path.is_dir():
        images = sorted(
            p
            for p in path.iterdir()
            if p.is_file() and p.suffix.lower() in _IMAGE_SUFFIXES
        )
        if not images:
            print(f"no images found in {path}", file=sys.stderr)
            return 1
        out_dir = args.out_dir or Path("outputs") / "preview"
        status = 0
        for image_path in images:
            status |= _handle_image(image_path, None, out_dir, args, vision)
        return status
    if not path.is_file():
        print(f"source not found: {path}", file=sys.stderr)
        return 1
    out_dir = args.out_dir
    if args.out is None and out_dir is None:
        out_dir = Path("outputs") / "preview"
    return _handle_image(path, args.out, out_dir, args, vision)


if __name__ == "__main__":
    raise SystemExit(main())
