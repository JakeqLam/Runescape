import numpy as np
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.vision import encode_frame

client = TestClient(app, base_url='http://127.0.0.1')


def test_threshold_roi_pixel():
    image = np.zeros((10, 10, 3), np.uint8)
    image[2:6, 3:7] = (0, 255, 0)
    result = client.post('/api/analyze', json={'image': encode_frame(image)['image'],
        'low': [60, 255, 255], 'high': [60, 255, 255], 'roi': [3, 2, 3, 4], 'pixel': [3, 2], 'min_area': 0})
    assert result.status_code == 200
    data = result.json()
    assert data['matched_pixels'] == 12
    assert data['pixel']['rgb'] == [0, 255, 0]
    assert data['pixel']['hsv'] == [60, 255, 255]
    assert data['boxes'][0]['width'] == 3


def test_fixture_and_validation():
    assert client.post('/api/analyze', json={}).json()['matched_pixels'] == 66*70
    for body in [{'low': [180, 0, 0]}, {'roi': [0, 0, 100, 100]}, {'pixel': [-1, 0]}, {'image': 'bad'}]:
        assert client.post('/api/analyze', json=body).status_code == 422
