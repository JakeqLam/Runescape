"""Shared result types for offline experiment algorithms."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass
class AlgorithmResult:
    """Output of one algorithm invocation on one fixture.

    ``mask`` is an optional boolean pixel prediction, ``score`` an optional
    higher-is-positive scalar map for threshold-free metrics, and ``boxes`` an
    optional JSON-serializable list of predicted boxes. ``metadata`` is stored in
    the result JSON and must be JSON-serializable.
    """

    mask: np.ndarray | None = None
    score: np.ndarray | None = None
    boxes: list[dict[str, Any]] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
