"""Optional Quest Helper-style reference provider (never required by reasoning)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .curriculum import load_reference


@dataclass(frozen=True)
class ReferenceGuidance:
    step_id: str
    guidance: str
    expected_observation: dict[str, Any] | None
    confidence: float
    source: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_id": self.step_id,
            "guidance": self.guidance,
            "expected_observation": self.expected_observation,
            "confidence": self.confidence,
            "source": self.source,
        }


class OptionalReferenceProvider:
    """Locally recorded reference guidance with explicit provenance boundaries.

    This is deliberately an optional provider, not a Quest Helper runtime binding:
    upstream Quest Helper has no verified external API/Tutorial Island helper. The
    provider loads recorded reference data and can be disabled entirely.
    """

    name = "recorded_quest_helper_tutorial_island_reference_v1"

    def __init__(
        self, *, enabled: bool | None = None, reference_path: Path | str | None = None
    ) -> None:
        if enabled is None:
            enabled = os.environ.get(
                "TUTORIAL_ISLAND_DISABLE_REFERENCE", ""
            ).strip() not in {"1", "true", "yes"}
        self._guidance: dict[str, ReferenceGuidance] = {}
        self.metadata: dict[str, Any] = {}
        self.source_path: Path | None = None
        self.error: str | None = None
        if enabled:
            try:
                raw = (
                    load_reference()
                    if reference_path is None
                    else __import__("json").loads(
                        Path(reference_path).read_text(encoding="utf-8")
                    )
                )
                self.metadata = {
                    "reference_id": raw.get("reference_id"),
                    "version": raw.get("version"),
                    "kind": raw.get("kind"),
                    "provider_model": raw.get("provider_model"),
                    "quest_helper_upstream": raw.get("quest_helper_upstream"),
                    "tsps_bridge_reference": raw.get("tsps_bridge_reference"),
                    "source_attribution": raw.get("source_attribution", []),
                    "limitations": raw.get("limitations", []),
                }
                for entry in raw.get("steps", []):
                    if not isinstance(entry, dict) or not entry.get("step_id"):
                        continue
                    step_id = str(entry["step_id"])
                    self._guidance[step_id] = ReferenceGuidance(
                        step_id=step_id,
                        guidance=str(entry.get("guidance", "")),
                        expected_observation=entry.get("expected_observation"),
                        confidence=float(entry.get("confidence", 0.0)),
                        source=str(entry.get("source", "recorded_reference")),
                    )
            except Exception as exc:  # noqa: BLE001 - optional provider must not break app
                self.error = str(exc)

    @property
    def available(self) -> bool:
        return bool(self._guidance) and self.error is None

    @property
    def status(self) -> str:
        if self.available:
            return "available_optional_recorded_reference"
        return "unavailable_optional_provider"

    def guidance_for(self, step_id: str | None) -> ReferenceGuidance | None:
        if step_id is None:
            return None
        return self._guidance.get(step_id)

    def status_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "available": self.available,
            "status": self.status,
            "error": self.error,
            "metadata": self.metadata,
            "step_ids": sorted(self._guidance),
            "mandatory_dependency": False,
        }
