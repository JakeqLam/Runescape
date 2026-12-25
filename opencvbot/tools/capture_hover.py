"""Capture (or re-capture) a hover-tooltip word template from the live game.

The verifier matches words from the OSRS top-left action tooltip, e.g.
``Attack Goblin (level-2) / 2 more options``.  To (re)capture a word:

1. Hover a known example of the target in the client::

       uv run python -m opencvbot.tools.capture_hover --at 886,392 --name goblin

   This hovers the client pixel, waits for the tooltip and saves the whole
   tooltip strip to ``outputs/hover_strip_<name>.png`` (scaled 2x) for
   inspection.

2. Re-run with the pixel box around the word (from the saved strip, box is in
   full-frame client pixels)::

       uv run python -m opencvbot.tools.capture_hover --at 886,392 \
           --name goblin --box 56,31,106,50

   For any monster whose tooltip is ``Attack <Name>``, ``--auto`` slices the
   yellow name word automatically (no box needed)::

       uv run python -m opencvbot.tools.capture_hover --at 886,392 \
           --name giant_spider --auto

   The crop is stored as ``assets/hover/<name>.png`` plus a derived glyph mask
   ``<name>_mask.png``.  For coins the word to crop is ``Coins`` from the
   ``Take Coins`` tooltip, saved as name ``coins``.  The bundled ``attack``
   template is the generic white action word shared by every attackable
   monster's tooltip (used by the "any attackable monster" picker option).

Use ``--hover-dir`` to target another directory.  The bundled ``goblin``
template was captured at 1920x1032 resizable RuneLite; recapture if you change
client resolution or interface scaling.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import cv2

from opencvbot import win32
from opencvbot.antiban import HumanMouse
from opencvbot.hover import DEFAULT_HOVER_DIR, HoverVerifier


def _parse_pair(text: str, what: str) -> tuple[int, int]:
    try:
        x, y = (int(part) for part in text.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{what} expects X,Y integers") from exc
    return x, y


def _parse_box(text: str) -> tuple[int, int, int, int]:
    try:
        x1, y1, x2, y2 = (int(part) for part in text.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--box expects X1,Y1,X2,Y2 integers") from exc
    if x2 <= x1 or y2 <= y1:
        raise argparse.ArgumentTypeError("--box requires X2 > X1 and Y2 > Y1")
    return x1, y1, x2, y2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m opencvbot.tools.capture_hover",
        description="Hover a client point and capture an OSRS tooltip word template.",
    )
    parser.add_argument(
        "--at",
        required=True,
        type=lambda s: _parse_pair(s, "--at"),
        metavar="X,Y",
        help="client pixel to hover (e.g. 886,392)",
    )
    parser.add_argument(
        "--name", required=True, help="word name to save, e.g. goblin or coins"
    )
    parser.add_argument(
        "--box",
        type=_parse_box,
        default=None,
        metavar="X1,Y1,X2,Y2",
        help="crop box in full-frame client pixels (omit to just save the strip)",
    )
    parser.add_argument(
        "--auto",
        action="store_true",
        help="auto-slice the monster name after the generic 'Attack' word (no --box needed)",
    )
    parser.add_argument("--hover-dir", type=Path, default=DEFAULT_HOVER_DIR)
    parser.add_argument(
        "--settle", type=float, default=0.30, help="seconds to wait for the tooltip"
    )
    parser.add_argument(
        "--strip-out",
        type=Path,
        default=None,
        help="where to save the inspection strip",
    )
    args = parser.parse_args(argv)

    win32.enable_dpi_awareness()
    hwnd = win32.find_game_window()
    if hwnd is None:
        print(
            "No RuneLite / Old School RuneScape window found (or it is minimised).",
            file=sys.stderr,
        )
        return 2
    if not win32.focus_window(hwnd):
        print("could not bring the game window to the foreground", file=sys.stderr)
        return 2
    rect = win32.get_client_rect(hwnd)
    if rect is None:
        print("game window has no client area", file=sys.stderr)
        return 2
    left, top, width, height = rect
    hover_x, hover_y = args.at
    if not (0 <= hover_x < width and 0 <= hover_y < height):
        print(
            f"--at {hover_x},{hover_y} is outside the {width}x{height} client area",
            file=sys.stderr,
        )
        return 2

    mouse = HumanMouse(guard=lambda: win32.is_foreground(hwnd))
    if not mouse.hover(left + hover_x, top + hover_y):
        print("hover failed (lost foreground?)", file=sys.stderr)
        return 2
    time.sleep(max(0.05, args.settle))

    with win32.WindowCapture(hwnd) as capture:
        frame = capture.grab()

    # Save the top-left tooltip strip for inspection.
    x1 = 0
    x2 = max(1, min(width, 880))
    y1 = max(0, min(max(0, height - 1), 18))
    y2 = max(y1 + 1, min(height, 72))
    strip = frame[y1:y2, x1:x2]
    strip_path = args.strip_out or Path("outputs") / f"hover_strip_{args.name}.png"
    strip_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(
        str(strip_path),
        cv2.resize(strip, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST),
    )
    print(f"saved hover strip ({x1},{y1})-({x2},{y2}) scaled 2x: {strip_path}")
    print(f"frame coordinates: strip covers x {x1}..{x2}, y {y1}..{y2}")

    if args.box is None and not args.auto:
        print(
            "inspect the strip, then rerun with --box X1,Y1,X2,Y2 (full-frame client pixels) "
            "or --auto (monster name after 'Attack') to save the word"
        )
        return 0

    if args.box is None:
        from opencvbot.hover import slice_monster_name

        try:
            box = slice_monster_name(frame, args.hover_dir)
        except FileNotFoundError as exc:
            print(f"--auto failed: {exc}", file=sys.stderr)
            return 2
        if box is None:
            print(
                "--auto: no 'Attack <name>' tooltip found above the threshold in this frame; "
                "inspect the saved strip and use --box instead",
                file=sys.stderr,
            )
            return 1
        print(f"--auto: sliced monster name box {box[0]},{box[1]},{box[2]},{box[3]}")
        bx1, by1, bx2, by2 = box
    else:
        bx1, by1, bx2, by2 = args.box
    if not (0 <= bx1 < bx2 <= width and 0 <= by1 < by2 <= height):
        print(
            f"--box {bx1},{by1},{bx2},{by2} is outside the {width}x{height} client area",
            file=sys.stderr,
        )
        return 2
    crop = frame[by1:by2, bx1:bx2]
    verifier = HoverVerifier(args.hover_dir) if args.hover_dir.is_dir() else None
    if verifier is None:
        args.hover_dir.mkdir(parents=True, exist_ok=True)
        verifier = HoverVerifier(args.hover_dir)
    image_path, mask_path = verifier.save_word(args.name, crop)
    print(
        f"saved hover word '{args.name}': {image_path} ({crop.shape[1]}x{crop.shape[0]}), {mask_path}"
    )
    result = verifier.verify(frame, labels=(args.name,))
    print(
        f"self-check on this frame: matched={result.matched} score={result.score:.3f}"
    )
    return 0 if result.matched else 1


if __name__ == "__main__":
    raise SystemExit(main())
