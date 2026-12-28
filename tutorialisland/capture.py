"""Read-only live window capture helper for Tutorial Island recordings."""

from __future__ import annotations

from typing import Any


def _local_canvas_geometry(
    hwnd: int, geometry: tuple[int, int, int, int]
) -> tuple[int, int, int, int]:
    from opencvbot import win32

    origin_x, origin_y, width, height = geometry
    try:
        client = win32.get_client_rect(int(hwnd))
    except Exception:  # noqa: BLE001 - best-effort client offset
        client = None
    if client is not None:
        origin_x -= int(client[0])
        origin_y -= int(client[1])
    return int(origin_x), int(origin_y), int(width), int(height)


def capture_window_frame(
    *,
    hwnd: int | None = None,
    pid: int | None = None,
    title: str | None = None,
    title_hint: str = "SuperHehe",
    full_client: bool = False,
    redact_login_identity: bool = True,
) -> dict[str, Any]:
    """Capture one screenshot from a live RuneLite window without input.

    Returns ``frame`` (BGR numpy array), client descriptor fields and the
    shared session state.  ``full_client`` keeps the RuneLite sidebar/full
    client frame; otherwise the game canvas is cropped and trimmed like the GUI
    capture path.  Login-screen captures have the character-name strip under
    Play Now redacted by default (credentials are never handled or captured).
    """
    from opencvbot import session, win32

    clients = session.list_game_clients()
    if hwnd is not None:
        client = session.select_game_client(clients, hwnd=hwnd)
    elif pid is not None:
        client = session.select_game_client(clients, pid=pid)
    elif title:
        client = session.select_game_client(clients, title=title)
    elif title_hint:
        client = session.select_game_client(clients, title_hint=title_hint)
    else:
        client = session.select_game_client(clients)
    if client is None:
        raise RuntimeError(
            "no matching RuneLite window "
            f"(hwnd={hwnd!r}, pid={pid!r}, title={title!r}, title_hint={title_hint!r})"
        )
    raw_frame = win32.capture_window(client.hwnd)
    if raw_frame is None:
        raise RuntimeError(
            f"could not capture window {client.title!r} (pid {client.pid})"
        )
    geometry_screen = session.canvas_geometry(client.hwnd, raw_frame, None)
    canvas_crop = session.canvas_view(raw_frame, geometry_screen, client.hwnd)
    if canvas_crop is raw_frame:
        state = session.detect_session_state(raw_frame, canvas_width=geometry_screen[2])
    else:
        state = session.detect_session_state(
            canvas_crop, canvas_width=canvas_crop.shape[1]
        )
    redaction = session.SessionRedactionResult(raw_frame, False, "disabled")
    if full_client:
        frame = raw_frame
        local_geometry = _local_canvas_geometry(client.hwnd, geometry_screen)
    else:
        frame = canvas_crop.copy()
        local_geometry = (
            _local_canvas_geometry(client.hwnd, geometry_screen)
            if canvas_crop is raw_frame
            else (0, 0, int(geometry_screen[2]), int(geometry_screen[3]))
        )
    if redact_login_identity:
        redaction = session.redact_login_identity(frame, state, local_geometry)
        frame = redaction.frame
    if not full_client:
        mask = frame.max(axis=2) > 5
        if mask.any():
            ys, xs = mask.nonzero()
            frame = frame[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    return {
        "frame": frame,
        "hwnd": int(client.hwnd),
        "title": client.title,
        "pid": int(client.pid),
        "character": client.character,
        "full_client": bool(full_client),
        "session_state": state,
        "redacted": bool(redaction.redacted),
        "redaction_reason": redaction.reason,
        "redaction_regions": redaction.regions,
    }
