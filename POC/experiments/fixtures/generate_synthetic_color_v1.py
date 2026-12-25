"""Deterministically generate the synthetic color-distance fixture set v1."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

SET_ID = "synthetic_color_v1"
SET_VERSION = "1.0.0"
SEED = 20261223
WIDTH, HEIGHT = 160, 96
TARGET_BGR = (64, 112, 176)
BASE_BG = (28, 32, 38)
BASE_MASK = "masks/{fixture_id}.png"
BASE_IMAGE = "images/{fixture_id}.png"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _draw_shapes(image: np.ndarray, mask: np.ndarray | None = None) -> None:
    target = TARGET_BGR
    decoys = [(42, 58, 188), (78, 142, 98), (124, 124, 124)]
    # Decoy objects: deliberately distinct from the warm target.
    cv2.ellipse(image, (86, 72), (18, 12), 0, 0, 360, decoys[0], -1, cv2.LINE_8)
    cv2.rectangle(image, (10, 70), (32, 86), decoys[1], -1, cv2.LINE_8)
    cv2.circle(image, (146, 26), 8, decoys[2], -1, cv2.LINE_8)
    # Target objects.
    cv2.ellipse(image, (42, 42), (25, 18), 0, 0, 360, target, -1, cv2.LINE_8)
    cv2.rectangle(image, (84, 14), (118, 38), target, -1, cv2.LINE_8)
    cv2.circle(image, (128, 72), 10, target, -1, cv2.LINE_8)
    if mask is not None:
        cv2.ellipse(mask, (42, 42), (25, 18), 0, 0, 360, 255, -1, cv2.LINE_8)
        cv2.rectangle(mask, (84, 14), (118, 38), 255, -1, cv2.LINE_8)
        cv2.circle(mask, (128, 72), 10, 255, -1, cv2.LINE_8)


def _add_noise(image: np.ndarray, seed: int, sigma: float) -> np.ndarray:
    rng = np.random.default_rng(seed)
    noise = rng.normal(0.0, sigma, size=image.shape).astype(np.float32)
    return np.clip(image.astype(np.float32) + noise, 0, 255).astype(np.uint8)


def _make_fixture(fixture_id: str, kind: str) -> tuple[np.ndarray, np.ndarray]:
    rng_seed = SEED + sum(ord(ch) for ch in fixture_id)
    image = np.full((HEIGHT, WIDTH, 3), BASE_BG, dtype=np.uint8)
    mask = np.zeros((HEIGHT, WIDTH), dtype=np.uint8)
    if kind == "clean":
        _draw_shapes(image, mask)
        image = _add_noise(image, rng_seed, 2.0)
    elif kind == "bright_shift":
        _draw_shapes(image, mask)
        image = np.clip(image.astype(np.int16) + 38, 0, 255).astype(np.uint8)
        image = _add_noise(image, rng_seed, 2.0)
    elif kind == "low_contrast":
        image[:] = (54, 82, 118)
        _draw_shapes(image, mask)
        image = _add_noise(image, rng_seed, 2.0)
    elif kind == "shading_gradient":
        _draw_shapes(image, mask)
        yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH]
        factor = 0.68 + 0.56 * (0.55 * (xx / (WIDTH - 1)) + 0.45 * (yy / (HEIGHT - 1)))
        image = np.clip(image.astype(np.float32) * factor[..., None], 0, 255).astype(np.uint8)
        image = _add_noise(image, rng_seed, 2.0)
    elif kind == "noisy_blurred":
        _draw_shapes(image, mask)
        image = cv2.GaussianBlur(image, (5, 5), 0)
        image = _add_noise(image, rng_seed, 11.0)
    elif kind == "close_decoys":
        image[:] = BASE_BG
        # Near neighbors in hue/luminance, plus a neutral gray decoy.
        cv2.ellipse(image, (86, 72), (18, 12), 0, 0, 360, (44, 88, 162), -1, cv2.LINE_8)
        cv2.rectangle(image, (10, 70), (32, 86), (70, 130, 150), -1, cv2.LINE_8)
        cv2.circle(image, (146, 26), 8, (140, 140, 140), -1, cv2.LINE_8)
        cv2.ellipse(image, (42, 42), (25, 18), 0, 0, 360, TARGET_BGR, -1, cv2.LINE_8)
        cv2.rectangle(image, (84, 14), (118, 38), TARGET_BGR, -1, cv2.LINE_8)
        cv2.circle(image, (128, 72), 10, TARGET_BGR, -1, cv2.LINE_8)
        cv2.ellipse(mask, (42, 42), (25, 18), 0, 0, 360, 255, -1, cv2.LINE_8)
        cv2.rectangle(mask, (84, 14), (118, 38), 255, -1, cv2.LINE_8)
        cv2.circle(mask, (128, 72), 10, 255, -1, cv2.LINE_8)
        image = _add_noise(image, rng_seed, 2.0)
    else:
        raise ValueError(f"Unknown fixture kind: {kind}")
    return image, mask


FIXTURES = [
    ("clean_patches", "clean", "Flat target patches with minor sensor-like noise."),
    ("bright_shift", "bright_shift", "Same geometry with a +38 RGB luma shift on every pixel."),
    ("low_contrast", "low_contrast", "Target patches on a background closer to the target color."),
    ("shading_gradient", "shading_gradient", "Spatial shading gradient across target and background."),
    ("noisy_blurred", "noisy_blurred", "Gaussian blur plus sigma=11 pixel noise and softened edges."),
    ("close_decoys", "close_decoys", "Near-hue/luminance decoys plus a neutral-gray decoy."),
]


def generate(output_dir: Path, *, force: bool = False) -> Path:
    manifest_path = output_dir / "manifest.json"
    if manifest_path.exists() and not force:
        raise FileExistsError(f"{manifest_path} exists; pass --force to regenerate")
    images_dir = output_dir / "images"
    masks_dir = output_dir / "masks"
    images_dir.mkdir(parents=True, exist_ok=True)
    masks_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    for fixture_id, kind, description in FIXTURES:
        image, mask = _make_fixture(fixture_id, kind)
        image_rel = BASE_IMAGE.format(fixture_id=fixture_id)
        mask_rel = BASE_MASK.format(fixture_id=fixture_id)
        image_path = output_dir / image_rel
        mask_path = output_dir / mask_rel
        if not cv2.imwrite(str(image_path), image) or not cv2.imwrite(str(mask_path), mask):
            raise RuntimeError(f"Failed writing fixture {fixture_id}")
        entries.append({
            "id": fixture_id,
            "version": SET_VERSION,
            "image": image_rel,
            "sha256": _sha256(image_path),
            "width": WIDTH,
            "height": HEIGHT,
            "metadata": {
                "description": description,
                "perturbation": kind,
                "target_rgb": [TARGET_BGR[2], TARGET_BGR[1], TARGET_BGR[0]],
                "target_bgr": list(TARGET_BGR),
            },
            "annotations": [{
                "id": "target_mask",
                "kind": "mask",
                "path": mask_rel,
                "sha256": _sha256(mask_path),
            }],
        })
    manifest = {
        "schema_version": 1,
        "set_id": SET_ID,
        "version": SET_VERSION,
        "created_at": "2026-12-23T00:00:00Z",
        "generator": "experiments.fixtures.generate_synthetic_color_v1",
        "seed": SEED,
        "metadata": {
            "description": "Synthetic color-distance parity fixtures with boolean target masks.",
            "license": "Project-owned synthetic fixture set; no upstream assets or code copied.",
            "notes": [
                "Target geometry is identical across fixtures; only color/lighting perturbations differ.",
                "clean_patches is reserved for tolerance calibration; other fixtures are evaluation-only.",
            ],
        },
        "fixtures": entries,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return manifest_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(Path(__file__).resolve().parent / "v1"))
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    print(generate(Path(args.output), force=args.force))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
