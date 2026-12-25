"""Versioned offline image fixtures, masks, hashes, and metadata."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np


class FixtureError(RuntimeError):
    """Raised when a fixture manifest or artifact fails validation."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise FixtureError(message)


@dataclass(frozen=True)
class Annotation:
    id: str
    kind: str
    path: Path
    sha256: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Fixture:
    id: str
    version: str
    image_path: Path
    image_sha256: str
    width: int
    height: int
    annotations: dict[str, Annotation]
    metadata: dict[str, Any] = field(default_factory=dict)

    def verify(self) -> None:
        _require(self.image_path.is_file(), f"Missing fixture image: {self.image_path}")
        actual = sha256_file(self.image_path)
        _require(
            actual == self.image_sha256,
            f"Fixture {self.id} image hash mismatch: expected {self.image_sha256}, got {actual}",
        )
        for annotation in self.annotations.values():
            _require(annotation.path.is_file(), f"Missing annotation {annotation.id}: {annotation.path}")
            annotation_hash = sha256_file(annotation.path)
            _require(
                annotation_hash == annotation.sha256,
                f"Annotation {annotation.id} hash mismatch: expected {annotation.sha256}, "
                f"got {annotation_hash}",
            )

    def load_image(self) -> np.ndarray:
        _require(self.image_path.is_file(), f"Missing fixture image: {self.image_path}")
        _require(
            sha256_file(self.image_path) == self.image_sha256,
            f"Fixture {self.id} image hash changed since manifest creation",
        )
        image = cv2.imread(str(self.image_path), cv2.IMREAD_COLOR)
        _require(image is not None, f"Cannot decode fixture image: {self.image_path}")
        _require(
            (image.shape[1], image.shape[0]) == (self.width, self.height),
            f"Fixture {self.id} dimensions {(image.shape[1], image.shape[0])} "
            f"do not match manifest ({self.width}, {self.height})",
        )
        return image

    def load_mask(self, annotation_id: str = "target_mask") -> np.ndarray:
        _require(annotation_id in self.annotations, f"Fixture {self.id} has no annotation {annotation_id}")
        annotation = self.annotations[annotation_id]
        _require(annotation.kind == "mask", f"Annotation {annotation_id} is not a mask")
        _require(annotation.path.is_file(), f"Missing mask: {annotation.path}")
        _require(
            sha256_file(annotation.path) == annotation.sha256,
            f"Mask hash changed for {self.id}/{annotation_id}",
        )
        mask = cv2.imread(str(annotation.path), cv2.IMREAD_GRAYSCALE)
        _require(mask is not None, f"Cannot decode mask: {annotation.path}")
        _require(mask.shape == (self.height, self.width), f"Mask shape mismatch for {self.id}")
        return mask > 127

    def load_boxes(self, annotation_id: str = "objects") -> list[dict[str, Any]]:
        _require(annotation_id in self.annotations, f"Fixture {self.id} has no annotation {annotation_id}")
        annotation = self.annotations[annotation_id]
        _require(annotation.kind == "boxes", f"Annotation {annotation_id} is not a box annotation")
        _require(
            sha256_file(annotation.path) == annotation.sha256,
            f"Box annotation hash changed for {self.id}/{annotation_id}",
        )
        data = json.loads(annotation.path.read_text(encoding="utf-8"))
        _require(isinstance(data, list), f"Box annotation must be a JSON list: {annotation.path}")
        return data


@dataclass(frozen=True)
class FixtureSet:
    set_id: str
    version: str
    manifest_path: Path
    fixtures: dict[str, Fixture]
    metadata: dict[str, Any] = field(default_factory=dict)

    def __iter__(self):
        return iter(self.fixtures.values())

    def get(self, fixture_id: str) -> Fixture:
        try:
            return self.fixtures[fixture_id]
        except KeyError as exc:
            raise FixtureError(f"Unknown fixture: {fixture_id}") from exc


def load_fixture_set(manifest_path: str | Path) -> FixtureSet:
    path = Path(manifest_path).resolve()
    _require(path.is_file(), f"Missing fixture manifest: {path}")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise FixtureError(f"Invalid JSON in {path}: {exc}") from exc
    _require(isinstance(manifest, dict), "Fixture manifest root must be an object")
    _require(manifest.get("schema_version") == 1, "Unsupported fixture manifest schema_version")
    set_id = manifest.get("set_id")
    version = manifest.get("version")
    _require(isinstance(set_id, str) and bool(set_id.strip()), "Fixture set_id must be non-empty")
    _require(isinstance(version, str) and bool(version.strip()), "Fixture set version must be non-empty")
    raw_fixtures = manifest.get("fixtures")
    _require(isinstance(raw_fixtures, list) and raw_fixtures, "Fixture manifest needs a non-empty fixtures list")

    base = path.parent
    fixtures: dict[str, Fixture] = {}
    for raw in raw_fixtures:
        _require(isinstance(raw, dict), "Each fixture entry must be an object")
        fixture_id = raw.get("id")
        fixture_version = raw.get("version")
        _require(isinstance(fixture_id, str) and bool(fixture_id), "Fixture id missing")
        _require(fixture_id not in fixtures, f"Duplicate fixture id: {fixture_id}")
        _require(isinstance(fixture_version, str) and bool(fixture_version), f"{fixture_id}: version missing")
        image_rel = raw.get("image")
        image_sha = raw.get("sha256")
        width = raw.get("width")
        height = raw.get("height")
        _require(isinstance(image_rel, str) and image_rel, f"{fixture_id}: image path missing")
        _require(isinstance(image_sha, str) and len(image_sha) == 64, f"{fixture_id}: sha256 missing")
        _require(isinstance(width, int) and isinstance(height, int) and width > 0 and height > 0,
                 f"{fixture_id}: invalid dimensions")
        annotations: dict[str, Annotation] = {}
        raw_annotations = raw.get("annotations", [])
        _require(isinstance(raw_annotations, list), f"{fixture_id}: annotations must be a list")
        for raw_annotation in raw_annotations:
            _require(isinstance(raw_annotation, dict), f"{fixture_id}: annotation must be an object")
            annotation_id = raw_annotation.get("id")
            kind = raw_annotation.get("kind")
            rel = raw_annotation.get("path")
            annotation_sha = raw_annotation.get("sha256")
            _require(isinstance(annotation_id, str) and annotation_id, f"{fixture_id}: annotation id missing")
            _require(annotation_id not in annotations, f"{fixture_id}: duplicate annotation {annotation_id}")
            _require(kind in {"mask", "boxes", "points", "polygon"}, f"{fixture_id}: bad annotation kind")
            _require(isinstance(rel, str) and rel, f"{fixture_id}: annotation path missing")
            _require(isinstance(annotation_sha, str) and len(annotation_sha) == 64,
                     f"{fixture_id}: annotation sha256 missing")
            annotations[annotation_id] = Annotation(
                id=annotation_id,
                kind=kind,
                path=(base / rel).resolve(),
                sha256=annotation_sha,
                metadata=dict(raw_annotation.get("metadata", {})),
            )
        fixture = Fixture(
            id=fixture_id,
            version=fixture_version,
            image_path=(base / image_rel).resolve(),
            image_sha256=image_sha,
            width=width,
            height=height,
            annotations=annotations,
            metadata=dict(raw.get("metadata", {})),
        )
        fixture.verify()
        fixtures[fixture_id] = fixture
    return FixtureSet(
        set_id=set_id,
        version=version,
        manifest_path=path,
        fixtures=fixtures,
        metadata=dict(manifest.get("metadata", {})),
    )
