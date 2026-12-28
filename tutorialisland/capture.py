"""Read-only live window capture helper for Tutorial Island recordings."""

from __future__ import annotations

from typing import Any


def capture_window_frame(
    *,
    pid: int | None = None,
    title_hint: str = "SuperHehe",
    full_client: bool = False,
) -> dict[str, Any]:
    """Capture one screenshot from a live RuneLite window without input.

    Returns ``frame`` (BGR numpy array), ``title``, ``pid`` and ``hwnd``.
    ``full_client`` keeps the RuneLite sidebar/full client frame; otherwise the
    game canvas is cropped and trimmed like the GUI capture path.
    """
    from opencvbot import layout, win32

    windows = win32.list_game_windows()
    selected = None
    for hwnd, title, window_pid, rect in windows:
        if pid is not None and int(window_pid) != int(pid):
            continue
        if pid is None and title_hint and title_hint.lower() not in title.lower():
            continue
        selected = (hwnd, title, int(window_pid), rect)
        break
    if selected is None:
        raise RuntimeError(
            f"no matching RuneLite window (pid={pid!r}, title_hint={title_hint!r})"
        )
    hwnd, title, window_pid, _rect = selected
    frame = win32.capture_window(hwnd)
    if frame is None:
        raise RuntimeError(f"could not capture window {title!r} (pid {window_pid})")
    if not full_client:
        x, y, width, height = layout.frame_canvas_rect(
            hwnd, frame.shape[1], frame.shape[0]
        )
        frame = frame[y : y + height, x : x + width]
        mask = frame.max(axis=2) > 5
        if mask.any():
            ys, xs = mask.nonzero()
            frame = frame[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    return {
        "frame": frame,
        "title": title,
        "pid": window_pid,
        "hwnd": int(hwnd),
        "full_client": bool(full_client),
    }
