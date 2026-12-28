"""Dataset manifest loading and hash verification for grounded visual observations."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .contracts import Rect

ANNOTATIONS_PATH = (
    Path(__file__).resolve().parent / "annotations" / "real_screenshots_v1.json"
)
CAPTURE_PLAN_PATH = (
    Path(__file__).resolve().parent
    / "annotations"
    / "cooks_assistant_capture_plan.json"
)
REPO_ROOT = Path(__file__).resolve().parents[2]


class DatasetError(ValueError):
    """Raised when an annotation/dataset manifest or referenced asset is invalid."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class AnnotatedFrame:
    frame_id: str
    path: Path
    sha256: str
    width: int
    height: int
    captured_at_ms: int | None
    timestamp_provenance: str
    layout: str | None
    annotations: dict[str, Any]


@dataclass(frozen=True)
class GroundingDataset:
    root: Path
    dataset_id: str
    version: str
    description: str
    provenance: str
    frames: tuple[AnnotatedFrame, ...]
    manifest_path: Path

    def by_id(self, frame_id: str) -> AnnotatedFrame:
        for frame in self.frames:
            if frame.frame_id == frame_id:
                return frame
        raise DatasetError(f"unknown annotated frame {frame_id!r}")


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise DatasetError(message)


def load_annotations(
    path: Path | str = ANNOTATIONS_PATH, *, repo_root: Path = REPO_ROOT
) -> GroundingDataset:
    manifest_path = Path(path)
    _require(manifest_path.is_file(), f"missing grounding annotations: {manifest_path}")
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DatasetError(f"invalid annotation JSON: {exc}") from exc
    _require(isinstance(raw, dict), "annotation manifest root must be an object")
    _require(raw.get("schema_version") == 1, "unsupported annotation schema_version")
    for key in ("dataset_id", "version", "description", "provenance"):
        _require(
            isinstance(raw.get(key), str) and raw[key].strip(),
            f"annotation manifest requires non-empty {key}",
        )
    raw_frames = raw.get("frames")
    _require(
        isinstance(raw_frames, list) and raw_frames,
        "annotation frames must be a non-empty list",
    )
    frames: list[AnnotatedFrame] = []
    seen: set[str] = set()
    for index, entry in enumerate(raw_frames):
        prefix = f"frames[{index}]"
        _require(isinstance(entry, dict), f"{prefix} must be an object")
        frame_id = entry.get("id")
        _require(
            isinstance(frame_id, str) and frame_id.strip(), f"{prefix} requires id"
        )
        _require(frame_id not in seen, f"duplicate frame id {frame_id!r}")
        seen.add(frame_id)
        relative = entry.get("path")
        _require(
            isinstance(relative, str) and relative.strip(), f"{prefix} requires path"
        )
        file_path = (repo_root / relative).resolve()
        try:
            file_path.relative_to(repo_root.resolve())
        except ValueError as exc:
            raise DatasetError(f"{prefix} path escapes repository: {relative}") from exc
        _require(file_path.is_file(), f"{prefix} image missing: {relative}")
        expected_hash = entry.get("sha256")
        _require(
            isinstance(expected_hash, str) and len(expected_hash) == 64,
            f"{prefix} sha256 invalid",
        )
        actual_hash = sha256_file(file_path)
        _require(actual_hash == expected_hash, f"{prefix} hash mismatch for {relative}")
        width, height = entry.get("width"), entry.get("height")
        _require(
            isinstance(width, int)
            and width > 0
            and isinstance(height, int)
            and height > 0,
            f"{prefix} width/height must be positive integers",
        )
        captured = entry.get("captured_at_ms")
        _require(
            captured is None
            or (isinstance(captured, int) and not isinstance(captured, bool)),
            f"{prefix} captured_at_ms must be integer or null",
        )
        annotations = {
            key: value
            for key, value in entry.items()
            if key
            not in {
                "id",
                "path",
                "sha256",
                "width",
                "height",
                "captured_at_ms",
                "timestamp_provenance",
                "layout",
            }
        }
        frames.append(
            AnnotatedFrame(
                frame_id=frame_id,
                path=file_path,
                sha256=expected_hash,
                width=width,
                height=height,
                captured_at_ms=captured,
                timestamp_provenance=str(entry.get("timestamp_provenance", "unknown")),
                layout=entry.get("layout"),
                annotations=annotations,
            )
        )
    return GroundingDataset(
        root=repo_root,
        dataset_id=raw["dataset_id"],
        version=raw["version"],
        description=raw["description"],
        provenance=raw["provenance"],
        frames=tuple(frames),
        manifest_path=manifest_path,
    )


def load_capture_plan(path: Path | str = CAPTURE_PLAN_PATH) -> dict[str, Any]:
    plan_path = Path(path)
    _require(plan_path.is_file(), f"missing Cook's Assistant capture plan: {plan_path}")
    try:
        raw = json.loads(plan_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DatasetError(f"invalid capture plan JSON: {exc}") from exc
    _require(
        isinstance(raw, dict) and raw.get("schema_version") == 1, "invalid capture plan"
    )
    return raw


def load_goblin_ground_truth(
    frame: AnnotatedFrame, *, repo_root: Path = REPO_ROOT
) -> tuple[list[Rect], list[Rect]]:
    reference = frame.annotations.get("entity_ground_truth")
    _require(isinstance(reference, dict), "frame lacks entity_ground_truth reference")
    relative = reference.get("path")
    _require(
        isinstance(relative, str) and relative.strip(),
        "entity_ground_truth requires path",
    )
    gt_path = (repo_root / relative).resolve()
    _require(gt_path.is_file(), f"entity ground truth missing: {relative}")
    expected_hash = reference.get("sha256")
    _require(
        isinstance(expected_hash, str) and sha256_file(gt_path) == expected_hash,
        "entity ground truth hash mismatch",
    )
    raw = json.loads(gt_path.read_text(encoding="utf-8"))
    shot_id = reference.get("shot")
    shot = (raw.get("shots") or {}).get(shot_id)
    _require(isinstance(shot, dict), f"missing ground-truth shot {shot_id!r}")
    positives = [Rect.from_list(item["bbox"]) for item in shot.get("objects", [])]
    ignored = [
        Rect.from_list(item["bbox"])
        for item in raw.get("ignore", [])
        if item.get("shot") == shot_id and "bbox" in item
    ]
    return positives, ignored


def load_capture_plan_status() -> dict[str, Any]:
    plan = load_capture_plan()
    return {
        "plan_id": plan.get("plan_id"),
        "status": plan.get("status"),
        "minimum_unique_frames": plan.get("capture_matrix", {}).get(
            "minimum_unique_frames"
        ),
        "minimum_episodes": plan.get("capture_matrix", {}).get("minimum_episodes"),
        "blocking_reason": plan.get("blocking_reason"),
    }
