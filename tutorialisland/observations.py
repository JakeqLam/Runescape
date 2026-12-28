"""Real pixel observation recording and replay using QH-002 observers."""

from __future__ import annotations

import hashlib
import json
import shutil
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from experiments.quest_grounding.adapter import (
    GroundedFrameObservation,
    build_qh_observation,
)
from experiments.quest_grounding.contracts import EntityObservationSet
from experiments.quest_grounding.dialogue import DialogueObserver
from experiments.quest_grounding.entities import FrozenGoblinEntityObserver
from experiments.quest_grounding.inventory import InventoryObserver
from experiments.quest_grounding.spatial import SpatialObserver
from experiments.quest_grounding.world import WorldObserver
from opencvbot.chat_ocr import ChatOcr

from .storage import annotations_dir, recordings_dir

RECORDING_SCHEMA_VERSION = 1
_DEFAULT_CHAT_OCR: ChatOcr | None = None


def _default_chat_ocr() -> ChatOcr:
    global _DEFAULT_CHAT_OCR
    if _DEFAULT_CHAT_OCR is None:
        _DEFAULT_CHAT_OCR = ChatOcr()
    return _DEFAULT_CHAT_OCR


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def observe_pixel_frame(
    frame: np.ndarray,
    *,
    observation_id: str,
    sequence: int,
    source_id: str,
    captured_at_ms: int,
    source_kind: str = "recorded_pixel_frame",
    freshness_ttl_ms: int = 5000,
    include_world: bool = True,
) -> dict[str, Any]:
    """Convert one real BGR frame into QH-002 perceptions + QH-001 envelope."""
    started = time.perf_counter()
    try:
        entities = FrozenGoblinEntityObserver().observe(
            frame, captured_at_ms=captured_at_ms
        )
    except (ImportError, FileNotFoundError, RuntimeError) as exc:
        # The archived POC detector is not bundled into the standalone exe; keep
        # the entity block explicitly unavailable rather than claiming absence.
        entities = EntityObservationSet(
            available=False,
            coverage=(),
            diagnostics=(f"entity_provider_unavailable:{type(exc).__name__}",),
        )
    grounded = GroundedFrameObservation(
        inventory=InventoryObserver().observe(frame, captured_at_ms=captured_at_ms),
        dialogue=DialogueObserver(ocr=_default_chat_ocr()).observe(
            frame, captured_at_ms=captured_at_ms
        ),
        entities=entities,
        spatial=SpatialObserver().observe(frame, captured_at_ms=captured_at_ms),
        world=(
            WorldObserver().observe(frame, captured_at_ms=captured_at_ms)
            if include_world
            else None
        ),
    )
    observation = build_qh_observation(
        grounded,
        observation_id=observation_id,
        sequence=sequence,
        source_id=source_id,
        provider_version="ti001-pixel-grounding-1.0.0",
        captured_at_ms=captured_at_ms,
        evaluated_at_ms=captured_at_ms + 100,
        freshness_ttl_ms=freshness_ttl_ms,
        source_kind=source_kind,
    )
    return {
        "observation": observation,
        "perception": {
            "world": grounded.world.to_dict() if grounded.world else None,
            "inventory": grounded.inventory.to_dict() if grounded.inventory else None,
            "dialogue": grounded.dialogue.to_dict() if grounded.dialogue else None,
            "entities": grounded.entities.to_dict() if grounded.entities else None,
            "spatial": grounded.spatial.to_dict() if grounded.spatial else None,
        },
        "latency_ms": round((time.perf_counter() - started) * 1000.0, 3),
        "manual_semantic_input_used": False,
    }


def _save_frame(frame: np.ndarray, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    ok = cv2.imwrite(str(path), frame)
    if not ok:
        raise RuntimeError(f"could not write frame {path}")
    return sha256_file(path)


def record_frame_episode(
    frame: np.ndarray,
    *,
    episode_id: str | None = None,
    source_id: str = "live_readonly_capture",
    output_path: Path | str | None = None,
    notes: str = "",
) -> Path:
    """Persist a real frame + pixel-derived QH observation in independent data dir."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    episode_id = episode_id or f"recording_{stamp}"
    target = (
        Path(output_path) if output_path else recordings_dir() / f"{episode_id}.json"
    )
    frames_dir = target.parent / f"{target.stem}_frames"
    image_path = frames_dir / "frame_0001.png"
    captured_ms = int(time.time() * 1000)
    image_sha = _save_frame(frame, image_path)
    observed = observe_pixel_frame(
        frame,
        observation_id=f"{episode_id}_obs_0001",
        sequence=1,
        source_id=source_id,
        captured_at_ms=captured_ms,
    )
    episode = {
        "schema_version": RECORDING_SCHEMA_VERSION,
        "episode_id": episode_id,
        "title": episode_id,
        "kind": "recorded_real_pixel_frame",
        "provenance": {
            "source_id": source_id,
            "captured_at_ms": captured_ms,
            "capture_is_read_only": True,
            "manual_semantic_input_used": False,
            "notes": notes,
        },
        "frames": [
            {
                "frame_index": 0,
                "image_path": image_path.relative_to(target.parent).as_posix(),
                "image_sha256": image_sha,
                "width": int(frame.shape[1]),
                "height": int(frame.shape[0]),
                "observation": observed["observation"],
                "perception": observed["perception"],
                "observation_latency_ms": observed["latency_ms"],
            }
        ],
        "annotations": [],
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(episode, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return target


def record_frame_files(
    paths: list[Path | str],
    *,
    episode_id: str,
    source_id: str = "recorded_files",
    output_path: Path | str | None = None,
    notes: str = "",
) -> Path:
    target = (
        Path(output_path) if output_path else recordings_dir() / f"{episode_id}.json"
    )
    frames_dir = target.parent / f"{target.stem}_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    frames_payload = []
    base_ms = int(time.time() * 1000)
    for index, raw_path in enumerate(paths):
        src = Path(raw_path)
        frame = cv2.imread(str(src), cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError(f"could not read frame {src}")
        dest = frames_dir / f"frame_{index + 1:04d}{src.suffix or '.png'}"
        shutil.copyfile(src, dest)
        observed = observe_pixel_frame(
            frame,
            observation_id=f"{episode_id}_obs_{index + 1:04d}",
            sequence=index + 1,
            source_id=source_id,
            captured_at_ms=base_ms + index * 1000,
        )
        frames_payload.append(
            {
                "frame_index": index,
                "image_path": dest.relative_to(target.parent).as_posix(),
                "image_sha256": sha256_file(dest),
                "width": int(frame.shape[1]),
                "height": int(frame.shape[0]),
                "observation": observed["observation"],
                "perception": observed["perception"],
                "observation_latency_ms": observed["latency_ms"],
            }
        )
    episode = {
        "schema_version": RECORDING_SCHEMA_VERSION,
        "episode_id": episode_id,
        "title": episode_id,
        "kind": "recorded_real_pixel_frames",
        "provenance": {
            "source_id": source_id,
            "captured_at_ms": base_ms,
            "capture_is_read_only": True,
            "manual_semantic_input_used": False,
            "notes": notes,
        },
        "frames": frames_payload,
        "annotations": [],
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(episode, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return target


def load_episode(path: Path | str) -> dict[str, Any]:
    episode_path = Path(path)
    raw = json.loads(episode_path.read_text(encoding="utf-8"))
    if (
        not isinstance(raw, dict)
        or raw.get("schema_version") != RECORDING_SCHEMA_VERSION
    ):
        raise ValueError(f"unsupported episode manifest {episode_path}")
    if not isinstance(raw.get("frames"), list) or not raw["frames"]:
        raise ValueError(f"episode has no frames: {episode_path}")
    raw["_path"] = str(episode_path)
    return raw


def load_bundled_simulation() -> dict[str, Any]:
    from .curriculum import load_simulation

    return load_simulation()


def append_annotation(
    episode_path: Path | str,
    *,
    note: str,
    expected_status: str = "",
    expected_active_step: str = "",
    frame_index: int = 0,
) -> Path:
    path = Path(episode_path)
    episode = json.loads(path.read_text(encoding="utf-8"))
    annotations = episode.setdefault("annotations", [])
    annotations.append(
        {
            "frame_index": int(frame_index),
            "note": note,
            "expected_status": expected_status,
            "expected_active_step": expected_active_step,
            "created_at_ms": int(time.time() * 1000),
        }
    )
    target = annotations_dir() / f"{path.stem}.annotations.json"
    target.write_text(
        json.dumps(
            {"episode_id": episode.get("episode_id"), "annotations": annotations},
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    path.write_text(
        json.dumps(episode, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return target


def list_recordings() -> list[Path]:
    directory = recordings_dir()
    return sorted(directory.glob("*.json"))
