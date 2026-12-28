"""Versioned Tutorial Island dataset/curriculum loading with hash verification."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from experiments.quest_harness.objectives import ObjectiveSpec, load_objective

from .paths import bundled_data_root


class TutorialIslandDataError(ValueError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise TutorialIslandDataError(message)


@dataclass(frozen=True)
class TutorialIslandManifest:
    root: Path
    dataset_id: str
    version: str
    files: dict[str, Path]
    hashes: dict[str, str]
    raw: dict[str, Any]


def load_manifest(root: Path | str | None = None) -> TutorialIslandManifest:
    base = Path(root) if root is not None else bundled_data_root()
    manifest_path = base / "manifest.json"
    _require(manifest_path.is_file(), f"missing TI manifest: {manifest_path}")
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    _require(raw.get("schema_version") == 1, "unsupported TI manifest schema_version")
    files: dict[str, Path] = {}
    hashes: dict[str, str] = {}
    for entry in raw.get("files", []):
        rel = entry.get("path")
        expected = entry.get("sha256")
        _require(
            isinstance(rel, str) and isinstance(expected, str),
            "invalid TI manifest file entry",
        )
        path = (base / rel).resolve()
        _require(path.is_file(), f"missing TI dataset file: {rel}")
        actual = sha256_file(path)
        _require(actual == expected, f"hash mismatch for {rel}: {expected} != {actual}")
        files[entry["id"]] = path
        hashes[entry["id"]] = actual
    return TutorialIslandManifest(
        root=base,
        dataset_id=str(raw.get("dataset_id", "")),
        version=str(raw.get("version", "")),
        files=files,
        hashes=hashes,
        raw=raw,
    )


def load_curriculum(root: Path | str | None = None) -> ObjectiveSpec:
    manifest = load_manifest(root)
    path = manifest.files["runescape_guide_v1"]
    return load_objective(path)


def load_reference(root: Path | str | None = None) -> dict[str, Any]:
    manifest = load_manifest(root)
    path = manifest.files["quest_helper_tutorial_island_reference_v1"]
    return json.loads(path.read_text(encoding="utf-8"))


def load_simulation(root: Path | str | None = None) -> dict[str, Any]:
    manifest = load_manifest(root)
    path = manifest.files["runescape_guide_reasoning_sim_v1"]
    return json.loads(path.read_text(encoding="utf-8"))


def load_recorded_annotations(root: Path | str | None = None) -> dict[str, Any]:
    manifest = load_manifest(root)
    path = manifest.files["superhehe_001.annotations"]
    return json.loads(path.read_text(encoding="utf-8"))


def load_recorded_frame_path(root: Path | str | None = None) -> Path:
    manifest = load_manifest(root)
    return manifest.files["superhehe_001"]


def load_capture_plan(root: Path | str | None = None) -> dict[str, Any]:
    manifest = load_manifest(root)
    path = manifest.files["runescape_guide_capture_plan_v1"]
    return json.loads(path.read_text(encoding="utf-8"))


def load_login_annotations(root: Path | str | None = None) -> dict[str, Any]:
    manifest = load_manifest(root)
    path = manifest.files["superhehe_login_001.annotations"]
    return json.loads(path.read_text(encoding="utf-8"))


def load_login_frame_path(root: Path | str | None = None) -> Path:
    manifest = load_manifest(root)
    return manifest.files["superhehe_login_001"]


def load_chat_ocr_calibration(root: Path | str | None = None) -> dict[str, Any]:
    manifest = load_manifest(root)
    path = manifest.files["chat_font_calibration_v1"]
    return json.loads(path.read_text(encoding="utf-8"))
