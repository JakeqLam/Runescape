import base64
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app import assets, main
from backend.app.vision import encode_frame
from backend.app.windows import Bounds, CaptureError, Window

client = TestClient(main.app, base_url="http://127.0.0.1")


@pytest.fixture
def asset_env(tmp_path, monkeypatch):
    root = tmp_path / "assets"
    screenshots = tmp_path / "screenshots"
    monkeypatch.setenv("VISION_ASSET_ROOT", str(root))
    monkeypatch.setenv("VISION_ASSET_SCREENSHOT_DIR", str(screenshots))
    monkeypatch.setenv("VISION_ASSET_CATEGORIES", "goblin,wolf")
    monkeypatch.setenv("VISION_ASSET_GRABCUT_PADDING", "12")
    monkeypatch.setenv("VISION_ASSET_GRABCUT_ITERATIONS", "5")
    assets._clear_preview_cache()
    return root, screenshots


def synthetic_scene(object_color=(40, 210, 40), background=35, size=(100, 120)):
    height, width = size
    image = np.full((height, width, 3), background, dtype=np.uint8)
    cv2.rectangle(image, (35, 30), (64, 59), object_color, -1)
    cv2.circle(image, (50, 44), 6, tuple(max(0, c - 30) for c in object_color), -1)
    return image


def decode_data_url(value):
    _header, payload = value.split(",", 1)
    raw = base64.b64decode(payload)
    return cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_UNCHANGED)


def decode_frame(frame):
    return decode_data_url(frame["image"])


def import_image(image, filename="scene.png"):
    response = client.post(
        "/api/assets/screenshots/import",
        json={"filename": filename, "image": encode_frame(image)["image"]},
    )
    assert response.status_code == 200, response.text
    return response.json()


def make_preview(source, crop, padding=12, iterations=3):
    response = client.post(
        "/api/assets/preview",
        json={
            "screenshot": source["screenshot"],
            "crop": crop,
            "padding_px": padding,
            "iterations": iterations,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def save_payload(source, preview, crop, **overrides):
    parameters = preview.get("parameters") or preview["segmentation"]["parameters"]
    payload = {
        "category": "goblin",
        "screenshot": source["screenshot"],
        "source": source["source"],
        "crop": crop,
        "padding_px": parameters["padding_px"],
        "iterations": parameters["iterations"],
        "preview_token": preview["preview_token"],
        "visual": {
            "orientation": "S",
            "pose": "idle",
            "camera_perspective": "top-down",
            "camera_zoom": "1x",
            "notes": "synthetic fixture",
        },
        "quality": {"human_score": 85, "review_status": "approved"},
    }
    payload.update(overrides)
    return payload


def save_asset(source, preview, crop, **overrides):
    response = client.post("/api/assets", json=save_payload(source, preview, crop, **overrides))
    assert response.status_code == 200, response.text
    return response.json()


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class FakeWindowService:
    def __init__(self, windows, titles=None, apps=None, resolve_error=None):
        self.windows = windows
        self.titles = titles or {}
        self.apps = apps or {}
        self.resolve_error = resolve_error
        self.grabs = []

    def enumerate(self):
        return self.windows

    def resolve(self, window_id, pid):
        if self.resolve_error:
            raise self.resolve_error
        self.grabs.append((window_id, pid))
        return Bounds(10, 20, 8, 6)

    def title(self, window_id):
        return self.titles.get(window_id, "")

    def process_name(self, pid):
        return self.apps.get(pid)


def test_runelite_window_detection_and_preselection(asset_env, monkeypatch):
    runelite = Window("101", 42, "RuneLite - AzDestroy0r", False, Bounds(0, 0, 800, 600))
    notepad = Window("102", 43, "Notepad - RuneLite notes", False, Bounds(0, 0, 400, 300))
    service = FakeWindowService([notepad, runelite], apps={42: "RuneLite.exe", 43: "notepad.exe"})
    monkeypatch.setattr(main.services, "windows", lambda: service)

    data = client.get("/api/assets/windows").json()
    assert data["runelite_count"] == 1
    assert data["runelite_available"] is True
    assert data["preselected_id"] == "101"
    by_id = {item["id"]: item for item in data["windows"]}
    assert by_id["101"]["is_runelite"] is True
    assert by_id["101"]["application"] == "RuneLite"
    assert by_id["102"]["is_runelite"] is False
    assert by_id["102"]["application"] == "notepad"

    second = Window("103", 44, "RuneLite - Other", False, Bounds(0, 0, 800, 600))
    service.windows = [runelite, second]
    data = client.get("/api/assets/windows").json()
    assert data["runelite_count"] == 2
    assert data["preselected_id"] is None

    service.windows = [notepad]
    data = client.get("/api/assets/windows").json()
    assert data["runelite_count"] == 0
    assert data["runelite_available"] is False
    assert data["preselected_id"] is None


def test_capture_stores_lossless_provenance_and_rejects_unavailable_window(asset_env, monkeypatch):
    _root, screenshots = asset_env
    service = FakeWindowService(
        [Window("101", 42, "RuneLite - AzDestroy0r", False, Bounds(10, 20, 8, 6))],
        titles={"101": "RuneLite - AzDestroy0r"},
        apps={42: "RuneLite.exe"},
    )
    monkeypatch.setattr(main.services, "windows", lambda: service)

    class FakeScreen:
        def __init__(self):
            self.monitors = [{"left": 0, "top": 0, "width": 100, "height": 100, "name": "virtual"}]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def grab(self, region):
            frame = np.zeros((region["height"], region["width"], 4), dtype=np.uint8)
            frame[:, :, 0] = 11
            frame[:, :, 1] = 22
            frame[:, :, 2] = 33
            frame[:, :, 3] = 255
            return frame

    import mss

    monkeypatch.setattr(mss, "MSS", FakeScreen)
    response = client.post("/api/assets/capture", json={"window_id": "101", "pid": 42})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["width"] == 8 and data["height"] == 6
    assert data["source"]["type"] == "window_capture"
    assert data["source"]["application"] == "RuneLite"
    assert data["source"]["window_title"] == "RuneLite - AzDestroy0r"
    assert data["source"]["window_id"] == "101"
    stored = screenshots / data["screenshot"]
    assert stored.is_file()
    stored_image = cv2.imdecode(np.frombuffer(stored.read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
    assert stored_image.shape == (6, 8, 3)
    assert np.all(stored_image == np.array([11, 22, 33], dtype=np.uint8))
    assert hashlib.sha256(stored.read_bytes()).hexdigest() == data["source_sha256"]

    service.resolve_error = CaptureError("Selected window closed.")
    error = client.post("/api/assets/capture", json={"window_id": "101", "pid": 42})
    assert error.status_code == 409
    assert "closed" in error.json()["detail"]
    assert len(list(screenshots.glob("*.png"))) == 1


def test_import_local_image_and_reject_unsupported_input(asset_env):
    image = synthetic_scene()
    imported = import_image(image, filename="../nested/scene.png")
    assert imported["source"]["type"] == "imported_image"
    assert imported["source"]["application"] is None
    assert imported["source"]["original_filename"] == "scene.png"
    assert imported["width"] == 120 and imported["height"] == 100
    assert np.array_equal(decode_frame(imported), image)

    bad_format = client.post(
        "/api/assets/screenshots/import",
        json={"filename": "x.gif", "image": "data:image/gif;base64,R0lGODlhAQABAAAAACw="},
    )
    assert bad_format.status_code == 422
    bad_data = client.post(
        "/api/assets/screenshots/import",
        json={"filename": "x.png", "image": "data:image/png;base64,not-base64!"},
    )
    assert bad_data.status_code == 422
    bad_header = client.post(
        "/api/assets/screenshots/import",
        json={"filename": "x.png", "image": "not-a-data-url"},
    )
    assert bad_header.status_code == 422


def test_preview_crop_mask_transparency_and_validation(asset_env):
    source = import_image(synthetic_scene())
    crop = {"x": 25, "y": 20, "width": 50, "height": 50}
    preview = make_preview(source, crop, padding=12, iterations=3)
    expected_source = synthetic_scene()
    original = decode_frame(preview["original"])
    assert original.shape == (50, 50, 3)
    assert np.array_equal(original, expected_source[20:70, 25:75])
    seg = preview["segmentation"]
    assert seg["method"] == "grabcut"
    assert seg["parameters"] == {"padding_px": 12, "iterations": 3}
    assert seg["status"] == "succeeded"
    assert seg["failure_details"] is None
    assert seg["sharpness"]["method"] == "laplacian_variance"
    assert seg["sharpness"]["value"] >= 0
    mask = decode_frame(preview["mask"])
    assert mask.shape == (50, 50)
    assert set(np.unique(mask)) <= {0, 255}
    assert 0 < int(cv2.countNonZero(mask)) < 2500
    rgba = decode_frame(preview["asset"])
    assert rgba.shape == (50, 50, 4)
    assert np.array_equal(rgba[:, :, :3], original)
    assert np.array_equal(rgba[:, :, 3], mask)
    assert seg["foreground_pixels"] == int(cv2.countNonZero(mask))
    assert seg["connected_components"] >= 1
    assert 0 < seg["foreground_coverage_pct"] < 100
    assert preview["checksums"]["mask_sha256"]
    assert preview["checksums"]["asset_sha256"]
    assert len(preview["preview_token"]) == 64

    for bad_crop in (
        {"x": -1, "y": 0, "width": 10, "height": 10},
        {"x": 0, "y": 0, "width": 0, "height": 10},
        {"x": 100, "y": 0, "width": 30, "height": 10},
    ):
        response = client.post(
            "/api/assets/preview",
            json={"screenshot": source["screenshot"], "crop": bad_crop},
        )
        assert response.status_code == 422
    traversal = client.post(
        "/api/assets/preview",
        json={"screenshot": "../scene.png", "crop": crop},
    )
    assert traversal.status_code == 422


def test_save_asset_manifest_checksums_and_review_updates(asset_env):
    root, screenshots = asset_env
    source = import_image(synthetic_scene())
    crop = {"x": 25, "y": 20, "width": 50, "height": 50}
    preview = make_preview(source, crop)
    stored_screenshot = screenshots / source["screenshot"]
    before = stored_screenshot.read_bytes()
    entry = save_asset(source, preview, crop)
    assert entry["id"] == "goblin_0001"
    assert entry["category"] == "goblin"
    assert entry["source"]["application"] is None
    assert entry["source"]["window_title"] is None
    assert entry["source"]["screenshot"] == source["screenshot"]
    assert entry["source"]["screenshot_sha256"] == source["source_sha256"]
    assert entry["source"]["crop"] == crop
    assert entry["source"]["crop_width"] == 50 and entry["source"]["crop_height"] == 50
    assert entry["visual"]["orientation"] == "S"
    assert entry["visual"]["pose"] == "idle"
    assert entry["quality"] == {"human_score": 85, "review_status": "approved"}
    assert entry["benchmark"] == {"recognition_score": None, "benchmark_id": None}
    assert entry["segmentation"]["status"] == "succeeded"
    assert len(entry["segmentation"]["attempts"]) == 1
    assert entry["segmentation"]["attempts"][0]["status"] == "succeeded"

    category_dir = root / "goblin"
    assert entry["files"]["original"]["path"] == "original/goblin_0001.png"
    assert entry["files"]["mask"]["path"] == "masks/goblin_0001.png"
    assert entry["files"]["asset"]["path"] == "masked/goblin_0001.png"
    for spec in entry["files"].values():
        path = category_dir / spec["path"]
        assert path.is_file()
        assert sha256_file(path) == spec["sha256"]
    assert sha256_file(category_dir / entry["files"]["original"]["path"]) == preview["checksums"]["original_sha256"]
    assert sha256_file(category_dir / entry["files"]["mask"]["path"]) == preview["checksums"]["mask_sha256"]
    assert sha256_file(category_dir / entry["files"]["asset"]["path"]) == preview["checksums"]["asset_sha256"]

    original = cv2.imread(str(category_dir / entry["files"]["original"]["path"]), cv2.IMREAD_UNCHANGED)
    expected = synthetic_scene()[20:70, 25:75]
    assert np.array_equal(original, expected)
    mask = cv2.imread(str(category_dir / entry["files"]["mask"]["path"]), cv2.IMREAD_UNCHANGED)
    rgba = cv2.imread(str(category_dir / entry["files"]["asset"]["path"]), cv2.IMREAD_UNCHANGED)
    assert mask.shape == (50, 50)
    assert rgba.shape == (50, 50, 4)
    assert np.array_equal(rgba[:, :, 3], mask)
    assert np.array_equal(rgba[:, :, :3], expected)
    assert stored_screenshot.read_bytes() == before
    assert hashlib.sha256(before).hexdigest() == source["source_sha256"]

    manifest = json.loads((category_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == 1 and manifest["category"] == "goblin"
    assert assets.validate_manifest(manifest, "goblin") == manifest
    assert manifest["assets"] == [entry]

    sheet_path = category_dir / "contact-sheet.png"
    assert sheet_path.is_file()
    sheet_before = sheet_path.read_bytes()
    sheet_image = cv2.imdecode(np.frombuffer(sheet_before, np.uint8), cv2.IMREAD_COLOR)
    assert sheet_image is not None and sheet_image.shape[0] > 160 and sheet_image.shape[1] > 480
    assert client.get("/api/assets/goblin/contact-sheet").content == sheet_before

    original_response = client.get("/api/assets/goblin/goblin_0001/files/original")
    assert original_response.status_code == 200
    assert original_response.headers["content-type"] == "image/png"
    assert original_response.content == (category_dir / entry["files"]["original"]["path"]).read_bytes()
    assert client.get("/api/assets/goblin/goblin_9999/files/original").status_code == 404
    assert client.get("/api/assets/goblin/goblin_0001/files/unknown").status_code == 404

    for invalid in ({"human_score": -1}, {"human_score": 101}, {"human_score": "high"},
                    {"review_status": "maybe"}, {"orientation": "UP"}, {"unknown": 1}):
        response = client.patch("/api/assets/goblin/goblin_0001", json=invalid)
        assert response.status_code == 422, invalid
    updated = client.patch(
        "/api/assets/goblin/goblin_0001",
        json={
            "human_score": 70,
            "review_status": "rejected",
            "orientation": "E",
            "camera_zoom": "2x",
            "notes": "needs retake",
        },
    )
    assert updated.status_code == 200
    updated_entry = updated.json()
    assert updated_entry["quality"] == {"human_score": 70, "review_status": "rejected"}
    assert updated_entry["visual"]["orientation"] == "E"
    assert updated_entry["visual"]["camera_zoom"] == "2x"
    assert updated_entry["visual"]["notes"] == "needs retake"
    assert updated_entry["benchmark"] == {"recognition_score": None, "benchmark_id": None}
    persisted = json.loads((category_dir / "manifest.json").read_text(encoding="utf-8"))
    assert persisted["assets"][0] == updated_entry
    sheet_after = sheet_path.read_bytes()
    assert sheet_after != sheet_before
    assert client.get("/api/assets?category=goblin").json()["assets"][0]["id"] == "goblin_0001"


def test_stale_preview_and_duplicate_original_prevention(asset_env):
    root, _ = asset_env
    source = import_image(synthetic_scene())
    crop = {"x": 25, "y": 20, "width": 50, "height": 50}
    preview = make_preview(source, crop)
    stale = client.post(
        "/api/assets",
        json=save_payload(source, preview, crop, preview_token="0" * 64),
    )
    assert stale.status_code == 409
    assert not (root / "goblin" / "manifest.json").exists()

    entry = save_asset(source, preview, crop)
    assert entry["id"] == "goblin_0001"
    original_path = root / "goblin" / entry["files"]["original"]["path"]
    original_bytes = original_path.read_bytes()
    duplicate = client.post("/api/assets", json=save_payload(source, preview, crop))
    assert duplicate.status_code == 409
    assert "goblin_0001" in duplicate.json()["detail"]
    manifest = json.loads((root / "goblin" / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["assets"]) == 1
    assert not (root / "goblin" / "original" / "goblin_0002.png").exists()
    assert original_path.read_bytes() == original_bytes


def test_preview_cache_saves_exact_result_when_grabcut_is_nondeterministic(asset_env, monkeypatch):
    root, _ = asset_env
    source = import_image(synthetic_scene())
    crop = {"x": 25, "y": 20, "width": 50, "height": 50}
    calls = []

    def nondeterministic_grabcut(image, mask, rect, bgd, fgd, iterations, mode):
        calls.append(1)
        mask[:] = cv2.GC_BGD
        x, y, width, height = rect
        inset = 3 + len(calls)
        mask[y + inset:y + height - inset, x + inset:x + width - inset] = cv2.GC_FGD

    monkeypatch.setattr(assets.cv2, "grabCut", nondeterministic_grabcut)
    first = make_preview(source, crop)
    assert len(calls) == 1
    first_mask = decode_frame(first["mask"])
    first_asset = decode_frame(first["asset"])

    second = make_preview(source, crop)
    assert len(calls) == 2
    assert second["preview_token"] != first["preview_token"]
    assert second["checksums"]["mask_sha256"] != first["checksums"]["mask_sha256"]

    entry = save_asset(source, first, crop)
    assert len(calls) == 2
    assert entry["files"]["mask"]["sha256"] == first["checksums"]["mask_sha256"]
    assert entry["files"]["asset"]["sha256"] == first["checksums"]["asset_sha256"]
    category_dir = root / "goblin"
    saved_mask = cv2.imread(
        str(category_dir / entry["files"]["mask"]["path"]), cv2.IMREAD_UNCHANGED
    )
    saved_asset = cv2.imread(
        str(category_dir / entry["files"]["asset"]["path"]), cv2.IMREAD_UNCHANGED
    )
    assert np.array_equal(saved_mask, first_mask)
    assert np.array_equal(saved_asset, first_asset)


def test_preview_cache_rejects_expired_and_mismatched_tokens(asset_env, monkeypatch):
    root, _ = asset_env
    source = import_image(synthetic_scene())
    crop = {"x": 25, "y": 20, "width": 50, "height": 50}
    now = [1000.0]
    monkeypatch.setattr(assets, "_preview_clock", lambda: now[0])
    preview = make_preview(source, crop)

    wrong_crop = client.post(
        "/api/assets",
        json=save_payload(source, preview, {"x": 26, "y": 20, "width": 49, "height": 50}),
    )
    assert wrong_crop.status_code == 409
    wrong_parameters = client.post(
        "/api/assets",
        json=save_payload(source, preview, crop, padding_px=11),
    )
    assert wrong_parameters.status_code == 409
    other_source = import_image(
        synthetic_scene(object_color=(210, 40, 40)), filename="other.png"
    )
    wrong_source = client.post(
        "/api/assets",
        json=save_payload(other_source, preview, crop),
    )
    assert wrong_source.status_code == 409
    assert not (root / "goblin" / "manifest.json").exists()

    now[0] += assets.PREVIEW_CACHE_TTL_SECONDS
    expired = client.post("/api/assets", json=save_payload(source, preview, crop))
    assert expired.status_code == 409
    assert "stale or expired" in expired.json()["detail"]
    assert not (root / "goblin" / "manifest.json").exists()
    assert not list((root / "goblin").glob("original/*.png"))


def test_preview_cache_capacity_evicts_oldest_token(asset_env, monkeypatch):
    _root, _ = asset_env
    monkeypatch.setattr(assets, "PREVIEW_CACHE_MAX_ENTRIES", 2)
    now = [500.0]
    monkeypatch.setattr(assets, "_preview_clock", lambda: now[0])
    source = import_image(synthetic_scene())
    crops = [
        {"x": 25, "y": 20, "width": 40, "height": 40},
        {"x": 26, "y": 21, "width": 40, "height": 40},
        {"x": 27, "y": 22, "width": 40, "height": 40},
    ]
    previews = []
    for crop in crops:
        now[0] += 1.0
        previews.append(make_preview(source, crop))
    assert len(assets._PREVIEW_CACHE) == 2

    evicted = client.post(
        "/api/assets",
        json=save_payload(source, previews[0], crops[0]),
    )
    assert evicted.status_code == 409
    entry = save_asset(source, previews[-1], crops[-1])
    assert entry["id"] == "goblin_0001"
    assert len(assets._PREVIEW_CACHE) == 2


def test_identical_masks_alone_do_not_reject_different_crops(asset_env, monkeypatch):
    def fake_grabcut(image, mask, rect, bgd, fgd, iterations, mode):
        mask[:] = cv2.GC_BGD
        x, y, w, h = rect
        if w > 6 and h > 6:
            mask[y + 3:y + h - 3, x + 3:x + w - 3] = cv2.GC_FGD

    monkeypatch.setattr(assets.cv2, "grabCut", fake_grabcut)
    source_a = import_image(synthetic_scene(object_color=(40, 210, 40)), filename="a.png")
    source_b = import_image(synthetic_scene(object_color=(210, 40, 40)), filename="b.png")
    crop = {"x": 25, "y": 20, "width": 50, "height": 50}
    preview_a = make_preview(source_a, crop)
    preview_b = make_preview(source_b, crop)
    assert preview_a["checksums"]["original_sha256"] != preview_b["checksums"]["original_sha256"]
    assert preview_a["checksums"]["mask_sha256"] == preview_b["checksums"]["mask_sha256"]

    entry_a = save_asset(source_a, preview_a, crop)
    entry_b = save_asset(source_b, preview_b, crop)
    assert entry_a["id"] == "goblin_0001"
    assert entry_b["id"] == "goblin_0002"
    assert entry_a["files"]["mask"]["sha256"] == entry_b["files"]["mask"]["sha256"]


def test_filename_collision_never_overwrites_existing_file(asset_env):
    root, _ = asset_env
    existing = root / "goblin" / "original" / "goblin_0001.png"
    existing.parent.mkdir(parents=True, exist_ok=True)
    existing.write_bytes(b"pre-existing")

    source = import_image(synthetic_scene())
    crop = {"x": 25, "y": 20, "width": 50, "height": 50}
    preview = make_preview(source, crop)
    entry = save_asset(source, preview, crop)
    assert entry["id"] == "goblin_0002"
    assert existing.read_bytes() == b"pre-existing"
    assert (root / "goblin" / "original" / "goblin_0002.png").is_file()


def test_segmentation_failure_is_preserved_and_retry_keeps_id(asset_env, monkeypatch):
    root, _ = asset_env
    source = import_image(synthetic_scene())
    crop = {"x": 25, "y": 20, "width": 50, "height": 50}

    def empty_grabcut(image, mask, rect, bgd, fgd, iterations, mode):
        mask[:] = cv2.GC_BGD

    with monkeypatch.context() as patch:
        patch.setattr(assets.cv2, "grabCut", empty_grabcut)
        preview = make_preview(source, crop)
        assert preview["segmentation"]["status"] == "failed"
        assert "empty foreground" in preview["segmentation"]["failure_details"].lower()
        assert preview["mask"] is None and preview["asset"] is None
        assert preview["segmentation"]["foreground_pixels"] == 0

        entry = save_asset(source, preview, crop)
        assert entry["id"] == "goblin_0001"
        assert entry["segmentation"]["status"] == "failed"
        assert entry["files"]["mask"] is None and entry["files"]["asset"] is None
        assert entry["files"]["original"]["path"] == "original/goblin_0001.png"
        category_dir = root / "goblin"
        original_path = category_dir / entry["files"]["original"]["path"]
        original_before = original_path.read_bytes()
        assert original_path.is_file()
        assert not (category_dir / "masks" / "goblin_0001.png").exists()
        assert not (category_dir / "masked" / "goblin_0001.png").exists()
        assert client.get("/api/assets/goblin/goblin_0001/files/mask").status_code == 404

    retried = client.post("/api/assets/goblin/goblin_0001/retry", json={})
    assert retried.status_code == 200, retried.text
    updated = retried.json()
    assert updated["id"] == "goblin_0001"
    assert updated["segmentation"]["status"] == "succeeded"
    assert updated["segmentation"]["failure_details"] is None
    assert len(updated["segmentation"]["attempts"]) == 2
    assert updated["segmentation"]["attempts"][0]["status"] == "failed"
    assert updated["segmentation"]["attempts"][1]["status"] == "succeeded"
    assert original_path.read_bytes() == original_before
    assert updated["files"]["original"]["sha256"] == entry["files"]["original"]["sha256"]
    assert updated["files"]["mask"] is not None and updated["files"]["asset"] is not None
    assert (category_dir / updated["files"]["mask"]["path"]).is_file()
    assert (category_dir / updated["files"]["asset"]["path"]).is_file()
    manifest = json.loads((category_dir / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["assets"]) == 1 and manifest["assets"][0]["id"] == "goblin_0001"
    assert client.post("/api/assets/goblin/goblin_0001/retry", json={}).status_code == 409


def test_atomic_save_failure_leaves_no_manifest_entry_or_partial_files(asset_env, monkeypatch):
    root, _ = asset_env
    first_source = import_image(synthetic_scene())
    crop_one = {"x": 25, "y": 20, "width": 50, "height": 50}
    first_preview = make_preview(first_source, crop_one)
    first = save_asset(first_source, first_preview, crop_one)
    assert first["id"] == "goblin_0001"

    other = synthetic_scene(object_color=(210, 60, 60), background=50, size=(100, 120))
    second_source = import_image(other, filename="second.png")
    crop_two = {"x": 25, "y": 20, "width": 40, "height": 40}
    second_preview = make_preview(second_source, crop_two)

    def failing_replace(src, dst):
        raise OSError("simulated manifest write failure")

    monkeypatch.setattr(assets.os, "replace", failing_replace)
    response = client.post("/api/assets", json=save_payload(second_source, second_preview, crop_two))
    assert response.status_code == 500
    category_dir = root / "goblin"
    manifest = json.loads((category_dir / "manifest.json").read_text(encoding="utf-8"))
    assert [entry["id"] for entry in manifest["assets"]] == ["goblin_0001"]
    assert not (category_dir / "original" / "goblin_0002.png").exists()
    assert not (category_dir / "masks" / "goblin_0002.png").exists()
    assert not (category_dir / "masked" / "goblin_0002.png").exists()
    assert not list(category_dir.glob(".manifest-*"))
    assert not list(category_dir.glob(".contact-sheet-*"))


def test_concurrent_metadata_updates_are_not_lost(asset_env):
    source = import_image(synthetic_scene())
    crop = {"x": 25, "y": 20, "width": 50, "height": 50}
    preview = make_preview(source, crop)
    save_asset(source, preview, crop)
    updates = [
        {"orientation": "N"},
        {"pose": "walking"},
        {"camera_perspective": "isometric"},
        {"camera_zoom": "max"},
        {"human_score": 64},
        {"review_status": "pending"},
        {"notes": "concurrent review"},
    ]

    def patch(payload):
        with TestClient(main.app, base_url="http://127.0.0.1") as local_client:
            return local_client.patch("/api/assets/goblin/goblin_0001", json=payload).status_code

    with ThreadPoolExecutor(max_workers=len(updates)) as pool:
        statuses = list(pool.map(patch, updates))
    assert statuses == [200] * len(updates)
    manifest = json.loads((asset_env[0] / "goblin" / "manifest.json").read_text(encoding="utf-8"))
    entry = manifest["assets"][0]
    assert entry["visual"]["orientation"] == "N"
    assert entry["visual"]["pose"] == "walking"
    assert entry["visual"]["camera_perspective"] == "isometric"
    assert entry["visual"]["camera_zoom"] == "max"
    assert entry["visual"]["notes"] == "concurrent review"
    assert entry["quality"]["human_score"] == 64
    assert entry["quality"]["review_status"] == "pending"


def test_invalid_manifest_and_request_paths(asset_env):
    root, _ = asset_env
    category_dir = root / "goblin"
    category_dir.mkdir(parents=True)
    (category_dir / "manifest.json").write_text(
        json.dumps({"schema_version": 1, "category": "goblin", "assets": [{"id": "bad"}]}),
        encoding="utf-8",
    )
    assert client.get("/api/assets?category=goblin").status_code == 500
    assert client.get("/api/assets?category=../evil").status_code == 422
    assert client.get("/api/assets?category=unknown").status_code == 422
    source = import_image(synthetic_scene())
    crop = {"x": 25, "y": 20, "width": 50, "height": 50}
    preview = make_preview(source, crop)
    assert client.post(
        "/api/assets",
        json=save_payload(source, preview, crop, category="../evil"),
    ).status_code == 422
    assert client.post(
        "/api/assets",
        json=save_payload(source, preview, crop, category="unknown"),
    ).status_code == 422
