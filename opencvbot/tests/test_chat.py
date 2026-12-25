"""Tests for opencvbot.chat (reach-failure message detection)."""

from __future__ import annotations

from pathlib import Path

import cv2
import pytest

from opencvbot.chat import ChatWatcher, chat_region, newest_lines_region

FIXTURES = Path(__file__).parent / "fixtures"


def _crop(name: str):
    image = cv2.imread(str(FIXTURES / name), cv2.IMREAD_COLOR)
    assert image is not None, name
    return image


def test_chat_watcher_detects_reach_fail_message() -> None:
    watcher = ChatWatcher()
    assert "reach_fail" in watcher.labels()
    failing = _crop("chat_reach_fail.png")  # chat area cropped from a live frame
    clean = _crop("chat_no_fail.png")
    h, w = failing.shape[:2]
    region = (0, 0, w, h)
    assert watcher.count_in_region(failing, "reach_fail", region) >= 1
    assert watcher.count_in_region(clean, "reach_fail", region) == 0
    # The fixture crop is 535x184; the bottom strip includes the message only
    # in the positive fixture (in the live frame it was mid-chatbox, so the
    # newest-lines region does not have to contain it).
    assert watcher.new_reach_failure((0, 0), (1, 0)) is True
    assert watcher.new_reach_failure((1, 0), (1, 0)) is False
    assert watcher.new_reach_failure((0, 0), (0, 0)) is False


def test_chat_regions_are_anchored_to_bottom_left() -> None:
    x1, y1, x2, y2 = chat_region(1920, 1032, "resizable")
    assert (x1, y1, x2, y2) == (0, 820, 535, 1004)
    x1, y1, x2, y2 = chat_region(1307, 667, "resizable")
    assert (x1, y1, x2, y2) == (0, 455, 535, 639)
    nx1, ny1, nx2, ny2 = newest_lines_region(1307, 667, "resizable")
    assert nx1 == 0 and nx2 == 470 and ny2 == 637 and ny1 < ny2
    # fixed mode uses fractions
    assert chat_region(765, 503, "fixed") == (0, 332, 536, 503)
    with pytest.raises(ValueError):
        chat_region(0, 503)
