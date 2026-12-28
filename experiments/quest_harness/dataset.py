"""Versioned observation-episode fixture loading with SHA-256 verification."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .contracts import ContractError, sha256_file


class DatasetError(ContractError):
    """Raised when an episode manifest, file hash or episode schema is invalid."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise DatasetError(message)


@dataclass(frozen=True)
class Episode:
    id: str
    title: str
    split: str
    description: str
    provenance: dict[str, Any]
    observations: tuple[dict[str, Any], ...]
    metadata: dict[str, Any] = field(default_factory=dict)

    def observation_ids(self) -> tuple[str, ...]:
        return tuple(str(obs["observation_id"]) for obs in self.observations)


@dataclass(frozen=True)
class EpisodeDataset:
    manifest_path: Path
    set_id: str
    version: str
    description: str
    provenance: dict[str, Any]
    license: str
    guide_path: Path
    episodes: tuple[Episode, ...]
    manifest: dict[str, Any]
    file_hashes: dict[str, str]

    def get_episode(self, episode_id: str) -> Episode:
        for episode in self.episodes:
            if episode.id == episode_id:
                return episode
        raise DatasetError(f"unknown episode id {episode_id!r}")

    @property
    def episode_ids(self) -> tuple[str, ...]:
        return tuple(episode.id for episode in self.episodes)


def _validate_observation(
    observation: Any, *, episode_id: str, index: int
) -> dict[str, Any]:
    path = f"episode[{episode_id}].observations[{index}]"
    _require(isinstance(observation, dict), f"{path} must be an object")
    for key in (
        "observation_id",
        "source_kind",
        "source_id",
        "provider_version",
        "payload_kind",
    ):
        _require(
            isinstance(observation.get(key), str) and observation[key].strip(),
            f"{path} requires non-empty {key}",
        )
    _require(
        isinstance(observation.get("sequence"), int)
        and not isinstance(observation.get("sequence"), bool)
        and observation["sequence"] >= 1,
        f"{path} sequence must be a positive integer",
    )
    for key in ("captured_at_ms", "freshness_ttl_ms"):
        _require(
            isinstance(observation.get(key), int)
            and not isinstance(observation.get(key), bool),
            f"{path} {key} must be an integer",
        )
    _require(
        observation["freshness_ttl_ms"] >= 0,
        f"{path} freshness_ttl_ms must be non-negative",
    )
    if "evaluated_at_ms" in observation:
        _require(
            isinstance(observation["evaluated_at_ms"], int)
            and not isinstance(observation["evaluated_at_ms"], bool),
            f"{path} evaluated_at_ms must be an integer",
        )
    _require(
        isinstance(observation.get("payload"), dict),
        f"{path} payload must be an object",
    )
    payload_sha = observation.get("payload_sha256")
    _require(
        isinstance(payload_sha, str) and len(payload_sha) == 64,
        f"{path} requires 64-hex payload_sha256",
    )
    _require(
        isinstance(observation.get("redacted", True), bool),
        f"{path} redacted must be boolean",
    )
    _require(
        isinstance(observation.get("expected", {}), dict),
        f"{path} expected must be an object",
    )
    return observation


def load_episode_dataset(manifest_path: str | Path) -> EpisodeDataset:
    path = Path(manifest_path)
    _require(path.is_file(), f"missing episode manifest {path}")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DatasetError(f"invalid manifest JSON {path}: {exc}") from exc
    _require(isinstance(manifest, dict), "episode manifest root must be an object")
    _require(
        manifest.get("schema_version") == 1,
        "unsupported episode manifest schema_version",
    )
    for key in ("set_id", "version", "description", "provenance", "license"):
        _require(
            isinstance(manifest.get(key), str) and manifest[key].strip(),
            f"episode manifest requires non-empty {key}",
        )
    files = manifest.get("files")
    _require(isinstance(files, list) and files, "episode manifest requires files list")
    by_id: dict[str, dict[str, Any]] = {}
    base = path.parent
    file_hashes: dict[str, str] = {}
    for index, entry in enumerate(files):
        _require(isinstance(entry, dict), f"manifest.files[{index}] must be an object")
        for key in ("id", "kind", "path", "sha256"):
            _require(
                isinstance(entry.get(key), str) and entry[key].strip(),
                f"manifest.files[{index}] requires non-empty {key}",
            )
        _require(
            entry["id"] not in by_id, f"duplicate manifest file id {entry['id']!r}"
        )
        resolved = (base / entry["path"]).resolve()
        _require(resolved.is_file(), f"manifest file missing: {entry['path']}")
        actual_hash = sha256_file(resolved)
        _require(
            actual_hash == entry["sha256"].lower(),
            f"hash mismatch for {entry['path']}: manifest {entry['sha256']} != actual {actual_hash}",
        )
        file_hashes[entry["id"]] = actual_hash
        by_id[entry["id"]] = {**entry, "resolved_path": resolved}
    _require("quest_guide" in by_id, "manifest requires quest_guide file entry")
    _require("episodes" in by_id, "manifest requires episodes file entry")
    guide_path = by_id["quest_guide"]["resolved_path"]
    episodes_path = by_id["episodes"]["resolved_path"]
    try:
        episodes_document = json.loads(episodes_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DatasetError(f"invalid episodes JSON {episodes_path}: {exc}") from exc
    _require(
        isinstance(episodes_document, dict), "episodes document root must be an object"
    )
    _require(
        episodes_document.get("schema_version") == 1,
        "unsupported episodes schema_version",
    )
    _require(
        episodes_document.get("episode_set_id") == manifest["set_id"],
        "episodes episode_set_id does not match manifest set_id",
    )
    _require(
        episodes_document.get("version") == manifest["version"],
        "episodes version does not match manifest version",
    )
    raw_episodes = episodes_document.get("episodes")
    _require(
        isinstance(raw_episodes, list) and raw_episodes,
        "episodes list must be non-empty",
    )
    episodes: list[Episode] = []
    seen_ids: set[str] = set()
    for index, raw in enumerate(raw_episodes):
        _require(isinstance(raw, dict), f"episodes[{index}] must be an object")
        for key in ("id", "title", "split", "description"):
            _require(
                isinstance(raw.get(key), str) and raw[key].strip(),
                f"episodes[{index}] requires non-empty {key}",
            )
        episode_id = raw["id"].strip()
        _require(episode_id not in seen_ids, f"duplicate episode id {episode_id!r}")
        seen_ids.add(episode_id)
        provenance = raw.get("provenance", {})
        _require(
            isinstance(provenance, dict),
            f"episode {episode_id} provenance must be an object",
        )
        raw_observations = raw.get("observations")
        _require(
            isinstance(raw_observations, list) and raw_observations,
            f"episode {episode_id} requires non-empty observations",
        )
        observations = tuple(
            _validate_observation(obs, episode_id=episode_id, index=obs_index)
            for obs_index, obs in enumerate(raw_observations)
        )
        obs_ids: set[str] = set()
        last_sequence = 0
        for obs in observations:
            obs_id = obs["observation_id"]
            _require(
                obs_id not in obs_ids,
                f"episode {episode_id} duplicate observation_id {obs_id!r}",
            )
            obs_ids.add(obs_id)
            _require(
                obs["sequence"] > last_sequence,
                f"episode {episode_id} sequences must be strictly increasing",
            )
            last_sequence = obs["sequence"]
        metadata = raw.get("metadata", {})
        _require(
            isinstance(metadata, dict),
            f"episode {episode_id} metadata must be an object",
        )
        episodes.append(
            Episode(
                id=episode_id,
                title=raw["title"].strip(),
                split=raw["split"].strip(),
                description=raw["description"].strip(),
                provenance=provenance,
                observations=observations,
                metadata=metadata,
            )
        )
    manifest_eps = manifest.get("episodes")
    _require(
        isinstance(manifest_eps, list) and manifest_eps,
        "manifest requires episodes list",
    )
    manifest_ids: set[str] = set()
    for entry in manifest_eps:
        _require(isinstance(entry, dict), "manifest.episodes entries must be objects")
        episode_id = entry.get("id")
        _require(
            isinstance(episode_id, str) and episode_id.strip(),
            "manifest episode requires id",
        )
        _require(
            episode_id not in manifest_ids,
            f"duplicate manifest episode id {episode_id!r}",
        )
        manifest_ids.add(episode_id)
        matching = next(
            (episode for episode in episodes if episode.id == episode_id), None
        )
        _require(
            matching is not None, f"manifest references unknown episode {episode_id!r}"
        )
        if "split" in entry:
            _require(
                entry["split"] == matching.split,
                f"manifest split mismatch for episode {episode_id!r}",
            )
        if "observation_count" in entry:
            _require(
                entry["observation_count"] == len(matching.observations),
                f"manifest observation_count mismatch for episode {episode_id!r}",
            )
    _require(manifest_ids == seen_ids, "manifest and episodes file episode ids differ")
    return EpisodeDataset(
        manifest_path=path,
        set_id=manifest["set_id"],
        version=manifest["version"],
        description=manifest["description"],
        provenance=dict(manifest["provenance"])
        if isinstance(manifest["provenance"], dict)
        else {"description": manifest["provenance"]},
        license=manifest["license"],
        guide_path=guide_path,
        episodes=tuple(episodes),
        manifest=manifest,
        file_hashes=file_hashes,
    )
