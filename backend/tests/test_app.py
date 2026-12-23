import base64
from dataclasses import asdict
from unittest.mock import Mock

import cv2
import numpy as np
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.vision import FIXTURE_PATH, fixture_image
from backend.app.windows import Bounds, CaptureError, Window

client = TestClient(main.app, base_url="http://127.0.0.1")


def decode(payload: dict) -> np.ndarray:
    return cv2.imdecode(
        np.frombuffer(base64.b64decode(payload["image"].split(",")[1]), dtype=np.uint8),
        cv2.IMREAD_UNCHANGED,
    )


def test_health_and_original_fixture():
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/fixtures").json()["fixtures"][0]["id"] == "goblin"
    response = client.get("/api/fixtures/goblin")
    assert response.status_code == 200
    frame = response.json()
    assert (frame["width"], frame["height"]) == (66, 70)
    assert np.array_equal(decode(frame), fixture_image())
    assert FIXTURE_PATH.exists()


def test_edges_are_real_opencv_output():
    response = client.get("/api/fixtures/goblin?mode=edges")
    assert response.status_code == 200
    edges = decode(response.json())
    assert edges.shape == (70, 66)
    assert set(np.unique(edges)) == {0, 255}
    expected = cv2.Canny(cv2.cvtColor(fixture_image(), cv2.COLOR_BGR2GRAY), 50, 150)
    assert np.array_equal(edges, expected)


def test_invalid_fixture_mode():
    assert client.get("/api/fixtures/goblin?mode=bad").status_code == 422


def test_geometry_negative_desktop_coordinates():
    desktop = Bounds(-1920, 0, 3840, 1080)
    assert Bounds(-1800, 50, 800, 600).within(desktop)
    assert not Bounds(-2000, 50, 800, 600).within(desktop)
    assert not Bounds(0, 0, 0, 20).within(desktop)


def test_window_discovery_contract(monkeypatch):
    service = Mock()
    item = Window("123", 456, "Demo", False, Bounds(-100, 70, 800, 600))
    service.enumerate.return_value = [item]
    monkeypatch.setattr(main.services, "windows", lambda: service)
    assert client.get("/api/windows").json() == {"windows": [asdict(item)]}


def test_capture_rejects_closed_window(monkeypatch):
    service = Mock()
    service.resolve.side_effect = CaptureError("Selected window closed.")
    monkeypatch.setattr(main.services, "windows", lambda: service)
    response = client.post("/api/capture", json={"window_id": "123", "pid": 456})
    assert response.status_code == 409
    assert "closed" in response.json()["detail"]


def test_capture_moves_with_client_area(monkeypatch):
    import mss

    service = Mock()
    service.resolve.side_effect = [Bounds(10, 20, 12, 10), Bounds(40, 50, 8, 6)]
    monkeypatch.setattr(main.services, "windows", lambda: service)
    captured = []

    class FakeScreen:
        def __init__(self):
            self.monitors = [{"left": 0, "top": 0, "width": 100, "height": 100, "name": "virtual"}]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def grab(self, region):
            captured.append(region)
            return np.zeros((region["height"], region["width"], 4), dtype=np.uint8)

    monkeypatch.setattr(mss, "MSS", FakeScreen)
    for expected in [(12, 10), (8, 6)]:
        result = client.post("/api/capture", json={"window_id": "123", "pid": 456})
        assert result.status_code == 200
        frame = result.json()
        assert (frame["width"], frame["height"]) == expected
        assert decode(frame).shape[:2] == expected[::-1]
    assert captured[0]["left"] == 10 and captured[1]["left"] == 40
    assert service.resolve.call_count == 2


def test_request_restrictions():
    assert client.post("/api/capture", json={"window_id": "bad", "pid": 456}).status_code == 422
    assert client.get("/api/health", headers={"Origin": "https://example.com"}).status_code == 403
    assert client.get("/api/health", headers={"Host": "example.com"}).status_code == 400
