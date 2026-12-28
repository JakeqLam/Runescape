"""Tests for opencvbot.win32 (Windows-only parts are skipped elsewhere)."""

from __future__ import annotations

import numpy as np
import pytest

from opencvbot import win32

pytestmark = pytest.mark.skipif(not win32.IS_WINDOWS, reason="Windows-only helpers")


def test_game_window_guard_rejects_browser_titles() -> None:
    assert not win32._is_game_window(
        "opencv vs runelite plugin for botting runescape - Google Search - Google Chrome",
        "Chrome_WidgetWin_1",
        "RuneLite",
    )
    assert not win32._is_game_window(
        "runelite dev mode add jagex account not working - Google Search - Google Chrome",
        "Chrome_WidgetWin_1",
        "RuneLite",
    )
    assert win32._is_game_window("RuneLite - Qwilogo", "SunAwtFrame", "RuneLite")
    assert win32._is_game_window("RuneLite - Someone", "", "RuneLite")
    assert win32._is_game_window(
        "Old School RuneScape", "SunAwtFrame", "Old School RuneScape"
    )


def test_find_game_window_returns_none_for_bogus_title() -> None:
    assert (
        win32.find_game_window(title_hints=("__definitely_not_a_real_window__",))
        is None
    )


def test_list_windows_returns_hwnd_title_pairs() -> None:
    windows = win32.list_windows()
    assert isinstance(windows, list)
    for hwnd, title in windows[:20]:
        assert isinstance(hwnd, int) and hwnd > 0
        assert isinstance(title, str) and title


def test_capture_screen_returns_bgr_array() -> None:
    frame = win32.capture_screen(0, 0, 64, 48)
    assert frame.shape == (48, 64, 3)
    assert frame.dtype == np.uint8


def test_window_capture_rejects_invalid_handle() -> None:
    with pytest.raises(ValueError):
        win32.WindowCapture(0)


def test_get_window_rect_of_invalid_handle_is_none() -> None:
    assert win32.get_window_rect(0) is None


def test_client_crop_bounds_accounts_for_custom_window_border() -> None:
    window = (133, 205, 1348, 752)
    client = (141, 205, 1332, 744)
    assert win32._client_crop_bounds(window, client) == (8, 0, 1332, 744)
    assert win32._client_crop_bounds((0, 0, 100, 100), (10, 10, 95, 95)) is None


def test_get_client_rect_of_invalid_handle_is_none() -> None:
    assert win32.get_client_rect(0) is None


def test_focus_window_returns_false_for_invalid_handle() -> None:
    assert win32.focus_window(0) is False


def test_live_client_smoke() -> None:
    """If RuneLite is open, capture it and make sure the frame is sane."""
    hwnd = win32.find_game_window()
    if hwnd is None:
        pytest.skip("no RuneLite / OSRS window running")
    rect = win32.get_client_rect(hwnd)
    assert rect is not None
    width, height = rect[2], rect[3]
    assert width >= 700 and height >= 480
    frame = win32.capture_window(hwnd)
    assert frame.shape == (height, width, 3)
    assert frame.dtype == np.uint8
    assert frame.mean() > 5  # not a black frame
