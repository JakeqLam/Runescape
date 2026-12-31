"""Tests for opencvbot.layout."""

from __future__ import annotations

import pytest

from opencvbot.layout import (
    FIXED,
    RESIZABLE,
    exclusions_in_frame,
    frame_canvas_rect,
    frame_exclusions,
    inventory_slot_center,
    is_fixed_classic_canvas,
    is_fixed_classic_snapshot,
    resolve_layout,
)


def _contains(rects, x: int, y: int) -> bool:
    return any(x1 <= x < x2 and y1 <= y < y2 for x1, y1, x2, y2 in rects)


def test_resolve_layout_auto() -> None:
    assert resolve_layout(1920, 1032, "auto") is RESIZABLE
    assert resolve_layout(1280, 720, "auto") is RESIZABLE
    assert resolve_layout(765, 503, "auto") is RESIZABLE
    assert resolve_layout(765, 503, "fixed") is FIXED
    assert resolve_layout(1920, 1032, "fixed") is FIXED
    assert resolve_layout(800, 600, "resizable") is RESIZABLE
    assert resolve_layout(1920, 1032, "none").exclusions(1920, 1032) == []
    with pytest.raises(ValueError):
        resolve_layout(1920, 1032, "ultrawide")


def test_exclusions_are_valid_pixel_rectangles() -> None:
    for layout in (RESIZABLE, FIXED):
        for width, height in ((1920, 1032), (1280, 720), (765, 503)):
            rects = layout.exclusions(width, height)
            assert len(rects) == layout.entry_count
            for x1, y1, x2, y2 in rects:
                assert 0 <= x1 < x2 <= width
                assert 0 <= y1 < y2 <= height


def test_resizable_hud_zones_are_excluded_and_playfield_is_not() -> None:
    rects = RESIZABLE.exclusions(1920, 1032)
    # minimap / orbs, chatbox, side panel, bottom tab bar, toolbar strip
    assert _contains(rects, 1800, 100)
    assert _contains(rects, 200, 950)
    assert _contains(rects, 1800, 880)
    assert _contains(rects, 1600, 1020)
    assert _contains(rects, 960, 5)
    # open playfield around the player and the centre of the screen
    for x, y in ((960, 516), (500, 300), (1200, 600), (700, 700), (1500, 500)):
        assert not _contains(rects, x, y), (x, y)


def test_resizable_hud_zones_stay_anchored_when_window_is_resized() -> None:
    # The user resized the RuneLite window to 1307x667 in a live session.
    rects = RESIZABLE.exclusions(1307, 667)
    assert _contains(rects, 1197, 110)  # minimap centre (width-110, 110)
    assert _contains(rects, 450, 600)  # chatbox (left-bottom 535x212)
    assert _contains(rects, 1200, 500)  # side panel (right-bottom)
    assert _contains(rects, 900, 650)  # tab bar
    assert _contains(rects, 500, 10)  # top toolbar strip
    for x, y in ((650, 300), (700, 200), (400, 400), (900, 420)):
        assert not _contains(rects, x, y), (x, y)


def test_fixed_hud_zones_leave_central_viewport() -> None:
    rects = FIXED.exclusions(765, 503)
    assert _contains(rects, 650, 80)  # minimap (top of right side panel)
    assert _contains(rects, 100, 450)  # chatbox
    assert _contains(rects, 650, 250)  # side panel
    assert not _contains(rects, 382, 200)  # scene viewport
    # The top-left of the fixed-classic viewport is playfield, not HUD.
    assert not _contains(rects, 100, 100)
    assert not _contains(rects, 100, 250)


def test_fixed_exclusions_shift_with_canvas_inside_client_frame() -> None:
    # RuneLite fixed client: canvas 765x503 at client offset (4, 27) in an
    # 804x534 client frame (RuneLite toolbar/sidebar around the game canvas).
    rects = exclusions_in_frame(
        804,
        534,
        "fixed",
        canvas_offset=(4, 27),
        canvas_size=(765, 503),
    )
    assert _contains(rects, 4 + 650, 27 + 80)  # minimap
    assert _contains(rects, 4 + 650, 27 + 250)  # side panel
    assert _contains(rects, 4 + 100, 27 + 450)  # chatbox
    assert not _contains(rects, 4 + 100, 27 + 100)  # playfield top-left
    assert not _contains(rects, 4 + 250, 27 + 250)  # playfield centre


def test_resized_exclusions_shift_with_canvas_inside_large_client_frame() -> None:
    # Live resized RuneLite: 807x717 canvas at (4, 27) inside a 1088x748 client
    # because the RuneLite sidebar is expanded (277 px) on the right.
    rects = exclusions_in_frame(
        1088,
        748,
        "resizable",
        canvas_offset=(4, 27),
        canvas_size=(807, 717),
    )
    assert _contains(rects, 635, 468)  # inventory side panel inside canvas
    assert _contains(rects, 700, 100)  # minimap/orbs inside canvas
    assert _contains(rects, 100, 600)  # chatbox inside canvas
    assert _contains(rects, 100, 10)  # RuneLite top toolbar
    assert not _contains(rects, 405, 426)  # live cow target in playfield
    assert not _contains(rects, 300, 200)  # central playfield


def test_fixed_classic_layout_detection_prefers_resized_flag() -> None:
    from types import SimpleNamespace

    assert is_fixed_classic_canvas(765, 503)
    assert not is_fixed_classic_canvas(1243, 754)
    assert is_fixed_classic_snapshot(
        SimpleNamespace(canvas_w=765, canvas_h=503, is_resized=False)
    )
    # Resizable mode can keep a 765x503 canvas right after switching layout.
    assert not is_fixed_classic_snapshot(
        SimpleNamespace(canvas_w=765, canvas_h=503, is_resized=True)
    )
    # Old plugin jars have no resized flag: canvas-size fallback.
    assert is_fixed_classic_snapshot(
        SimpleNamespace(canvas_w=765, canvas_h=503, is_resized=None)
    )


def test_exclusions_reject_non_positive_sizes() -> None:
    with pytest.raises(ValueError):
        RESIZABLE.exclusions(0, 1032)
    with pytest.raises(ValueError):
        RESIZABLE.exclusions(1920, -1)


def test_inventory_slot_centers_match_fixed_and_resizable_captures() -> None:
    # Fixed - Classic 765x503: live capture showed inventory icon column
    # centres canvas x=578,620,662,704 and row centres canvas y=230+36*row.
    assert inventory_slot_center(765, 503, 0, layout="fixed") == (578, 230)
    assert inventory_slot_center(765, 503, 1, layout="fixed") == (620, 230)
    assert inventory_slot_center(765, 503, 2, layout="fixed") == (662, 230)
    assert inventory_slot_center(765, 503, 3, layout="fixed") == (704, 230)
    assert inventory_slot_center(765, 503, 27, layout="fixed") == (704, 446)
    # Resizable 1161x721: centres anchored to bottom-right side panel.
    assert inventory_slot_center(1161, 721, 0, layout="resizable") == (
        984,
        450,
    )
    assert inventory_slot_center(1161, 721, 3, layout="resizable") == (
        1110,
        450,
    )
    assert inventory_slot_center(1161, 721, 27, layout="resizable") == (
        1110,
        666,
    )
    with pytest.raises(ValueError):
        inventory_slot_center(765, 503, 28, layout="fixed")


def test_inventory_tab_centers_match_fixed_and_resizable_captures() -> None:
    from opencvbot.layout import inventory_tab_center

    assert inventory_tab_center(765, 503, layout="fixed") == (639, 181)
    assert inventory_tab_center(1920, 1032, layout="resizable") == (1776, 722)
    assert inventory_tab_center(1161, 721, layout="resizable") == (1017, 411)


def test_frame_canvas_rect_uses_live_awt_canvas_inside_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from opencvbot import win32

    monkeypatch.setattr(
        win32, "find_game_canvas", lambda _hwnd: (11, 145, 232, 765, 503)
    )
    monkeypatch.setattr(win32, "get_client_rect", lambda _hwnd: (141, 205, 1046, 534))
    assert frame_canvas_rect(8194568, 1046, 534) == (4, 27, 765, 503)
    # Fallback: whole frame when no live child geometry is available.
    monkeypatch.setattr(win32, "find_game_canvas", lambda _hwnd: None)
    assert frame_canvas_rect(8194568, 900, 600) == (0, 0, 900, 600)


def test_classic_fixed_frame_exclusions_shift_to_canvas(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from opencvbot import win32

    monkeypatch.setattr(
        win32, "find_game_canvas", lambda _hwnd: (11, 145, 232, 765, 503)
    )
    monkeypatch.setattr(win32, "get_client_rect", lambda _hwnd: (141, 205, 1046, 534))
    rects = frame_exclusions(8194568, 1046, 534, "auto")
    # Auto picks the fixed layout from the 765x503 canvas, not the 1046-wide
    # client frame; zones are shifted by the canvas origin (4, 27).
    assert _contains(rects, 650, 100)  # fixed minimap zone (right side)
    assert _contains(rects, 30, 400)  # fixed chatbox shifted down by 27 px
    assert _contains(rects, 600, 250)  # fixed right-hand side panel
    assert _contains(rects, 800, 100)  # RuneLite sidebar outside the canvas
    assert _contains(rects, 500, 10)  # title bar above the canvas
    # A playfield point above the real chatbox must stay available; the old
    # resizable-on-full-frame auto layout wrongly excluded it.
    assert not _contains(rects, 28, 328)
    assert not _contains(rects, 300, 250)
