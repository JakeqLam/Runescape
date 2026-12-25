"""Unit tests for deterministic coordinate transformations."""
from __future__ import annotations

import pytest

from backend.app import coordinates as c


def test_fit_contain_letterboxing():
    box = c.fit_contain(c.Size(2560, 1369), c.Size(1280, 900))
    assert box.scale == pytest.approx(0.5)
    assert box.rendered_width == pytest.approx(1280)
    assert box.rendered_height == pytest.approx(684.5)
    assert box.offset_x == pytest.approx(0)
    assert box.offset_y == pytest.approx((900 - 684.5) / 2)


def test_preview_to_image_and_back_with_letterbox():
    image = c.Size(2560, 1369)
    container = c.Size(1280, 900)
    box = c.fit_contain(image, container)
    preview = c.Point(box.offset_x + 512, box.offset_y + 256)
    image_pt = c.preview_to_image(preview, image, container)
    assert image_pt is not None
    assert image_pt.x == pytest.approx(1024)
    assert image_pt.y == pytest.approx(512)
    back = c.image_to_preview(image_pt, image, container)
    assert back.x == pytest.approx(preview.x)
    assert back.y == pytest.approx(preview.y)


def test_preview_outside_image_returns_none_unless_clamped():
    image = c.Size(1000, 500)
    container = c.Size(1000, 1000)
    # image is letterboxed vertically: offset_y = 250
    assert c.preview_to_image(c.Point(10, 10), image, container) is None
    clamped = c.preview_to_image(c.Point(10, 10), image, container, clamp=True)
    assert clamped.x == 10 and clamped.y == 0
    inside = c.preview_to_image(c.Point(500, 500), image, container)
    assert inside.x == pytest.approx(500) and inside.y == pytest.approx(250)


def test_roi_roundtrip():
    roi = c.Roi(100, 50, 200, 100)
    img_pt = c.Point(140, 70)
    roi_pt = c.image_to_roi(img_pt, roi)
    assert (roi_pt.x, roi_pt.y) == (40, 20)
    back = c.roi_to_image(roi_pt, roi)
    assert (back.x, back.y) == (140, 70)


def test_image_client_desktop_with_negative_monitor_coordinates():
    bounds = c.Bounds(left=-1920, top=-200, width=2560, height=1369)
    image = c.Size(2560, 1369)
    img_pt = c.Point(1000, 500)
    client = c.image_to_client(img_pt, image, bounds)
    assert (client.x, client.y) == (1000, 500)
    desktop = c.client_to_desktop(client, bounds)
    assert (desktop.x, desktop.y) == (-920, 300)
    back = c.desktop_to_client(desktop, bounds)
    assert (back.x, back.y) == (1000, 500)
    assert c.inside_client(client, bounds)


def test_image_client_scaling_for_resized_capture():
    bounds = c.Bounds(left=10, top=20, width=1280, height=684)
    image = c.Size(2560, 1368)
    client = c.image_to_client(c.Point(1000, 400), image, bounds)
    assert client.x == pytest.approx(500)
    assert client.y == pytest.approx(200)
    back = c.client_to_image(client, image, bounds)
    assert back.x == pytest.approx(1000) and back.y == pytest.approx(400)


def test_resolve_spaces_all_spaces():
    bounds = c.Bounds(left=100, top=50, width=2560, height=1369)
    image = c.Size(2560, 1369)
    container = c.Size(1280, 900)
    roi = c.Roi(200, 100, 400, 300)
    box = c.fit_contain(image, container)
    preview_pt = c.Point(box.offset_x + 400 * box.scale, box.offset_y + 200 * box.scale)
    result = c.resolve_spaces(preview_pt, "preview", image=image, container=container, bounds=bounds, roi=roi)
    assert result["image"] == {"x": 400.0, "y": 200.0}
    assert result["client"] == {"x": 400.0, "y": 200.0}
    assert result["desktop"] == {"x": 500.0, "y": 250.0}
    assert result["roi"] == {"x": 200.0, "y": 100.0}


@pytest.mark.parametrize("space,point", [
    ("client", c.Point(-1, 10)),
    ("client", c.Point(3000, 10)),
    ("image", c.Point(9999, 10)),
])
def test_resolve_spaces_rejects_out_of_bounds(space, point):
    bounds = c.Bounds(left=0, top=0, width=2560, height=1369)
    with pytest.raises(ValueError):
        c.resolve_spaces(point, space, image=c.Size(2560, 1369), bounds=bounds)


def test_resolve_spaces_unknown_space():
    with pytest.raises(ValueError):
        c.resolve_spaces(c.Point(0, 0), "nowhere")
