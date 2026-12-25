"""Capture game screenshots and cut out template crops.

Examples (run from the repository root)::

    # list templates currently in the library
    uv run python -m opencvbot.tools.capture_template --list

    # save a full client screenshot for offline experiments
    uv run python -m opencvbot.tools.capture_template --shot outputs/frame.png

    # drag a box around a goblin in the live client and save it as
    # assets/templates/goblin_core_e.png
    uv run python -m opencvbot.tools.capture_template --name goblin_core_e

    # non-interactive: crop a known box (frame pixel coordinates)
    uv run python -m opencvbot.tools.capture_template --name goblin_core_e --box 887,438,914,472

Template names follow ``<label>[_<variant>].png``; the label (``goblin``,
``coins``, ...) is the part before the first underscore.  Keep crops tight and
capture several poses / camera angles for better recall.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2

from opencvbot import win32
from opencvbot.vision import DEFAULT_TEMPLATES_DIR

_SELECT_MAX_WIDTH = 1500
_SELECT_MAX_HEIGHT = 820


def _parse_box(text: str) -> tuple[int, int, int, int]:
    try:
        values = [int(part) for part in text.split(",")]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--box expects x1,y1,x2,y2 integers") from exc
    if len(values) != 4:
        raise argparse.ArgumentTypeError("--box expects exactly four integers")
    x1, y1, x2, y2 = values
    if x2 <= x1 or y2 <= y1:
        raise argparse.ArgumentTypeError("--box requires x2 > x1 and y2 > y1")
    return x1, y1, x2, y2


def _next_free_path(directory: Path, name: str) -> Path:
    path = directory / f"{name}.png"
    if not path.exists():
        return path
    index = 2
    while (directory / f"{name}_{index}.png").exists():
        index += 1
    return directory / f"{name}_{index}.png"


def _select_box_interactive(
    frame, window_title: str
) -> tuple[int, int, int, int] | None:
    """Let the user drag a rectangle on a scaled-down copy of the frame."""
    height, width = frame.shape[:2]
    scale = min(1.0, _SELECT_MAX_WIDTH / width, _SELECT_MAX_HEIGHT / height)
    preview = cv2.resize(frame, None, fx=scale, fy=scale) if scale < 1.0 else frame
    x, y, w, h = cv2.selectROI(
        window_title, preview, showCrosshair=True, fromCenter=False
    )
    cv2.destroyAllWindows()
    if w <= 0 or h <= 0:
        return None
    x1 = round(x / scale)
    y1 = round(y / scale)
    x2 = round((x + w) / scale)
    y2 = round((y + h) / scale)
    return x1, y1, x2, y2


def _grab_live_frame() -> tuple[int, object]:
    win32.enable_dpi_awareness()
    hwnd = win32.find_game_window()
    if hwnd is None:
        raise SystemExit(
            "No RuneLite / Old School RuneScape window found (or it is minimised). "
            "Restore the client first."
        )
    frame = win32.capture_window(hwnd)
    return hwnd, frame


def _cmd_list(templates_dir: Path) -> int:
    if not templates_dir.is_dir():
        print(f"Templates directory does not exist yet: {templates_dir}")
        return 1
    files = sorted(p for p in templates_dir.glob("*.png") if not p.name.startswith("_"))
    if not files:
        print(f"No templates in {templates_dir}")
        return 0
    counts: dict[str, int] = {}
    for path in files:
        label = path.stem.split("_", 1)[0]
        counts[label] = counts.get(label, 0) + 1
        size = cv2.imread(str(path))
        dims = f"{size.shape[1]}x{size.shape[0]}" if size is not None else "unreadable"
        print(f"  {path.name:32s} {dims:10s} [{label}]")
    print(f"\n{len(files)} template(s) in {templates_dir}")
    print("Labels: " + ", ".join(f"{k} ({v})" for k, v in sorted(counts.items())))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m opencvbot.tools.capture_template",
        description="Capture the OSRS client and save template crops for OpenCV matching.",
    )
    parser.add_argument(
        "--list", action="store_true", help="list existing templates and exit"
    )
    parser.add_argument(
        "--shot", metavar="PATH", help="save a full client screenshot to PATH"
    )
    parser.add_argument(
        "--name",
        metavar="NAME",
        help="template base name to save, e.g. goblin_core_e (creates NAME.png)",
    )
    parser.add_argument(
        "--box",
        type=_parse_box,
        metavar="X1,Y1,X2,Y2",
        help="crop rectangle in client-frame pixels (skips the interactive selector)",
    )
    parser.add_argument(
        "--force", action="store_true", help="overwrite an existing template file"
    )
    parser.add_argument(
        "--templates-dir",
        type=Path,
        default=DEFAULT_TEMPLATES_DIR,
        help=f"template directory (default: {DEFAULT_TEMPLATES_DIR})",
    )
    parser.add_argument(
        "--title",
        action="append",
        dest="titles",
        help="window title substring to look for (repeatable; default RuneLite / Old School RuneScape)",
    )
    args = parser.parse_args(argv)

    templates_dir: Path = args.templates_dir
    if args.list:
        return _cmd_list(templates_dir)

    if not args.shot and not args.name:
        parser.error("choose --list, --shot PATH or --name NAME")

    if args.name:
        name = args.name.strip()
        if (
            not name
            or name.startswith("_")
            or not name.replace("_", "").replace("-", "").isalnum()
        ):
            parser.error(
                "--name must look like goblin_core_e (letters, digits, - and _)"
            )
        if "_" not in name:
            print(f"warning: {name!r} has no underscore, so its label is {name!r}")

    titles = tuple(args.titles) if args.titles else win32.DEFAULT_TITLE_HINTS
    try:
        hwnd, frame = (
            _grab_live_frame() if not args.titles else _grab_with_titles(titles)
        )
    except SystemExit as exc:
        print(exc, file=sys.stderr)
        return 2
    except RuntimeError as exc:
        print(f"capture failed: {exc}", file=sys.stderr)
        return 2
    height, width = frame.shape[:2]
    print(f"window {hwnd:#x} {win32.get_window_title(hwnd)!r}  client {width}x{height}")

    if args.shot:
        shot_path = Path(args.shot)
        shot_path.parent.mkdir(parents=True, exist_ok=True)
        if not cv2.imwrite(str(shot_path), frame):
            print(f"could not write {shot_path}", file=sys.stderr)
            return 2
        print(f"saved screenshot: {shot_path}")

    if args.name:
        box = args.box
        if box is None:
            try:
                box = _select_box_interactive(
                    frame, "Drag around the target, then ENTER"
                )
            except cv2.error as exc:
                print(
                    "interactive selection is not available in this OpenCV build "
                    f"({exc}); pass --box X1,Y1,X2,Y2 instead",
                    file=sys.stderr,
                )
                return 2
            if box is None:
                print("selection cancelled", file=sys.stderr)
                return 1
        x1, y1, x2, y2 = box
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            print(
                f"box {box} is outside the {width}x{height} client frame",
                file=sys.stderr,
            )
            return 2
        crop = frame[y1:y2, x1:x2]
        templates_dir.mkdir(parents=True, exist_ok=True)
        if args.force:
            out_path = templates_dir / f"{args.name}.png"
        else:
            out_path = _next_free_path(templates_dir, args.name)
        if not cv2.imwrite(str(out_path), crop):
            print(f"could not write {out_path}", file=sys.stderr)
            return 2
        print(
            f"saved template: {out_path}  ({crop.shape[1]}x{crop.shape[0]} px, "
            f"box {x1},{y1},{x2},{y2}, label {out_path.stem.split('_', 1)[0]!r})"
        )
        print(
            "check it with: uv run python -m opencvbot.tools.detect_preview --source live --once"
        )
    return 0


def _grab_with_titles(titles: tuple[str, ...]) -> tuple[int, object]:
    win32.enable_dpi_awareness()
    hwnd = win32.find_game_window(title_hints=titles)
    if hwnd is None:
        raise SystemExit(f"No window whose title contains any of {titles} was found.")
    frame = win32.capture_window(hwnd)
    return hwnd, frame


if __name__ == "__main__":
    raise SystemExit(main())
