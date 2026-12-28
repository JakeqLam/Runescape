"""Clean-room offline quest reasoning and evaluation harness (QH-001).

Pure Python standard-library contracts for typed objectives, declarative preconditions,
independent completion predicates, conditional progression, persistent state and
evidence-backed diagnostics. No live capture, input, network or game-client integration.
"""

from .contracts import (
    ContractError,
    Diagnostic,
    EvidenceRef,
    SemanticFact,
    StateView,
)
from .dataset import DatasetError, Episode, EpisodeDataset, load_episode_dataset
from .evaluation import (
    derive_metrics,
    raw_metrics_template,
    run_action_acknowledgement_baseline,
    run_episode,
    run_raw_observation_baseline,
)
from .interpreter import (
    RAW_POLICY,
    VERIFIED_POLICY,
    InterpretationPolicy,
    InterpretationResult,
    interpret_observation,
)
from .objectives import ObjectiveError, ObjectiveSpec, StepSpec, load_objective
from .predicates import (
    PredicateError,
    PredicateResult,
    evaluate_predicate,
    validate_predicate,
)
from .runner import run_benchmark
from .session import Decision, QuestSession, QuestStateStore, SessionError

__all__ = [
    "RAW_POLICY",
    "VERIFIED_POLICY",
    "ContractError",
    "DatasetError",
    "Decision",
    "Diagnostic",
    "Episode",
    "EpisodeDataset",
    "EvidenceRef",
    "InterpretationPolicy",
    "InterpretationResult",
    "ObjectiveError",
    "ObjectiveSpec",
    "PredicateError",
    "PredicateResult",
    "QuestSession",
    "QuestStateStore",
    "SemanticFact",
    "SessionError",
    "StateView",
    "StepSpec",
    "derive_metrics",
    "evaluate_predicate",
    "interpret_observation",
    "load_episode_dataset",
    "load_objective",
    "raw_metrics_template",
    "run_action_acknowledgement_baseline",
    "run_benchmark",
    "run_episode",
    "run_raw_observation_baseline",
    "validate_predicate",
]
