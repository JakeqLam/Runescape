"""Reusable offline experiment harness and knowledge registry.

This package is isolated from live capture and input code. It provides deterministic
fixture handling, metric computation, result/report generation, diagnostic overlays,
baseline regression checks, and validation for the persistent knowledge base.
"""
from .config import ExperimentConfig, load_config
from .fixtures import Fixture, FixtureSet, load_fixture_set
from .knowledge import (
    KnowledgeError,
    load_knowledge,
    render_knowledge_report,
    validate_knowledge,
)
from .metrics import average_precision, box_metrics, mask_metrics, timing_stats
from .runner import run_experiment

__all__ = [
    "ExperimentConfig",
    "Fixture",
    "FixtureSet",
    "KnowledgeError",
    "average_precision",
    "box_metrics",
    "load_config",
    "load_fixture_set",
    "load_knowledge",
    "mask_metrics",
    "render_knowledge_report",
    "run_experiment",
    "timing_stats",
    "validate_knowledge",
]
