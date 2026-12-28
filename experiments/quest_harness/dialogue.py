"""Clean-room semantic dialogue comprehension over transcribed text.

This layer consumes already-transcribed dialogue turns/options from recorded observations.
It deliberately does not perform pixel OCR and never selects or clicks an option.
"""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

from .contracts import (
    ContractError,
    DialogueState,
    normalize_dialogue_text,
    tokenize_dialogue,
)


@dataclass(frozen=True)
class DialogueTopicSpec:
    topic_id: str
    description: str
    required_term_groups: tuple[tuple[str, ...], ...]
    min_group_similarity: float = 0.75
    min_confidence: float = 0.6

    def to_dict(self) -> dict[str, Any]:
        return {
            "description": self.description,
            "required_term_groups": [
                list(group) for group in self.required_term_groups
            ],
            "min_group_similarity": self.min_group_similarity,
            "min_confidence": self.min_confidence,
        }


@dataclass(frozen=True)
class DialogueMatch:
    topic_id: str
    confidence: float
    group_scores: tuple[float, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic_id": self.topic_id,
            "confidence": round(self.confidence, 6),
            "group_scores": [round(score, 6) for score in self.group_scores],
        }


def validate_topic_spec(spec: Any, path: str = "dialogue_topic") -> DialogueTopicSpec:
    if not isinstance(spec, dict):
        raise ContractError(f"{path}: topic spec must be an object")
    topic_id = spec.get("topic_id") or spec.get("id")
    if not isinstance(topic_id, str) or not topic_id.strip():
        raise ContractError(f"{path}: topic_id must be non-empty")
    description = spec.get("description", "")
    if not isinstance(description, str):
        raise ContractError(f"{path}: description must be a string")
    groups = spec.get("required_term_groups")
    if not isinstance(groups, list) or not groups:
        raise ContractError(f"{path}: required_term_groups must be a non-empty list")
    normalized_groups: list[tuple[str, ...]] = []
    for group_index, group in enumerate(groups):
        if not isinstance(group, list) or not group:
            raise ContractError(
                f"{path}.required_term_groups[{group_index}] must be non-empty"
            )
        terms: list[str] = []
        for term_index, term in enumerate(group):
            if not isinstance(term, str) or not term.strip():
                raise ContractError(
                    f"{path}.required_term_groups[{group_index}][{term_index}] must be non-empty text"
                )
            terms.append(normalize_dialogue_text(term))
        normalized_groups.append(tuple(terms))
    min_group_similarity = spec.get("min_group_similarity", 0.75)
    if not isinstance(min_group_similarity, (int, float)) or isinstance(
        min_group_similarity, bool
    ):
        raise ContractError(f"{path}: min_group_similarity must be numeric")
    if not 0.0 <= float(min_group_similarity) <= 1.0:
        raise ContractError(f"{path}: min_group_similarity must be within [0, 1]")
    min_confidence = spec.get("min_confidence", 0.6)
    if not isinstance(min_confidence, (int, float)) or isinstance(min_confidence, bool):
        raise ContractError(f"{path}: min_confidence must be numeric")
    if not 0.0 <= float(min_confidence) <= 1.0:
        raise ContractError(f"{path}: min_confidence must be within [0, 1]")
    return DialogueTopicSpec(
        topic_id=topic_id.strip().lower(),
        description=description,
        required_term_groups=tuple(normalized_groups),
        min_group_similarity=float(min_group_similarity),
        min_confidence=float(min_confidence),
    )


def load_topic_specs(raw: dict[str, Any] | None) -> dict[str, DialogueTopicSpec]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ContractError("dialogue_topics must be an object")
    topics: dict[str, DialogueTopicSpec] = {}
    for key, value in raw.items():
        if not isinstance(value, dict):
            raise ContractError(f"dialogue_topics[{key!r}] must be an object")
        payload = dict(value)
        payload["topic_id"] = key
        spec = validate_topic_spec(payload, f"dialogue_topics.{key}")
        if spec.topic_id in topics:
            raise ContractError(f"duplicate dialogue topic {spec.topic_id!r}")
        topics[spec.topic_id] = spec
    return topics


def _token_similarity(left: str, right: str, *, fuzzy: bool) -> float:
    if left == right:
        return 1.0
    if not fuzzy:
        return 0.0
    return SequenceMatcher(None, left, right).ratio()


def _group_score(
    group: tuple[str, ...],
    tokens: tuple[str, ...],
    *,
    fuzzy: bool,
) -> float:
    if not tokens:
        return 0.0
    best = 0.0
    for term in group:
        term_tokens = tuple(token for token in term.split(" ") if token)
        if len(term_tokens) > 1:
            # Phrase terms are matched by contiguous normalized substring/token window.
            for index in range(len(tokens) - len(term_tokens) + 1):
                window = tuple(tokens[index : index + len(term_tokens)])
                if fuzzy:
                    score = SequenceMatcher(
                        None, " ".join(term_tokens), " ".join(window)
                    ).ratio()
                else:
                    score = 1.0 if window == term_tokens else 0.0
                best = max(best, score)
        else:
            for token in tokens:
                best = max(best, _token_similarity(term, token, fuzzy=fuzzy))
    return best


def match_topics(
    text: str,
    topic_specs: dict[str, DialogueTopicSpec],
    *,
    confidence_cap: float = 1.0,
    fuzzy: bool = True,
    ocr_map: bool = True,
) -> tuple[list[DialogueMatch], float | None]:
    tokens = tokenize_dialogue(text, ocr_map=ocr_map)
    matches: list[DialogueMatch] = []
    best_partial = 0.0
    for topic_id in sorted(topic_specs):
        spec = topic_specs[topic_id]
        scores = tuple(
            _group_score(group, tokens, fuzzy=fuzzy)
            for group in spec.required_term_groups
        )
        if scores:
            best_partial = max(best_partial, sum(scores) / len(scores))
        if not scores or any(score < spec.min_group_similarity for score in scores):
            continue
        semantic_score = sum(scores) / len(scores)
        confidence = min(semantic_score, max(0.0, min(1.0, confidence_cap)))
        if confidence >= spec.min_confidence:
            matches.append(
                DialogueMatch(
                    topic_id=topic_id,
                    confidence=confidence,
                    group_scores=scores,
                )
            )
    return matches, best_partial


def extract_dialogue_text(
    payload: dict[str, Any],
) -> tuple[str | None, tuple[str, ...], float]:
    speaker = payload.get("speaker")
    if speaker is not None and not isinstance(speaker, str):
        raise ContractError("dialogue speaker must be a string or null")
    raw_lines = payload.get("lines", [])
    if not isinstance(raw_lines, list):
        raise ContractError("dialogue lines must be a list")
    lines: list[str] = []
    speakers: list[str] = []
    for entry in raw_lines:
        if isinstance(entry, str):
            lines.append(entry)
        elif isinstance(entry, dict) and isinstance(entry.get("text"), str):
            lines.append(entry["text"])
            entry_speaker = entry.get("speaker")
            if isinstance(entry_speaker, str) and entry_speaker.strip():
                speakers.append(entry_speaker.strip())
        else:
            raise ContractError("dialogue line must be a string or object with text")
    if speaker is None and speakers:
        speaker = speakers[0]
    raw_confidence = payload.get("confidence", 1.0)
    if isinstance(raw_confidence, bool) or not isinstance(raw_confidence, (int, float)):
        raise ContractError("dialogue confidence must be numeric")
    return speaker, tuple(lines), float(raw_confidence)


def interpret_dialogue(
    payload: dict[str, Any] | None,
    topic_specs: dict[str, DialogueTopicSpec],
    *,
    observation_id: str,
    confidence: float = 1.0,
    fuzzy: bool = True,
    ocr_map: bool = True,
    abstain_blocks: bool = True,
) -> tuple[DialogueState, bool, float | None, list[str]]:
    """Parse a dialogue payload into normalized semantic state.

    Returns ``(dialogue_state, abstained, best_partial_score, conflict_messages)``. The
    caller constructs BlockMeta so stale/contradicted observation handling stays centralized.
    """
    raw = payload or {}
    if not isinstance(raw, dict):
        raise ContractError("dialogue payload must be an object")
    speaker, lines, text_confidence = extract_dialogue_text(raw)
    active = bool(raw.get("active", bool(lines)))
    raw_options = raw.get("options", [])
    if not isinstance(raw_options, list) or not all(
        isinstance(item, str) for item in raw_options
    ):
        raise ContractError("dialogue options must be a list of strings")
    normalized_options = tuple(
        sorted(
            {
                normalize_dialogue_text(option, ocr_map=ocr_map)
                for option in raw_options
                if normalize_dialogue_text(option, ocr_map=ocr_map)
            }
        )
    )
    normalized_lines = tuple(
        normalize_dialogue_text(line, ocr_map=ocr_map) for line in lines if line.strip()
    )
    topic_matches: list[DialogueMatch] = []
    best_partial = 0.0
    if active and normalized_lines:
        joined = " . ".join(normalized_lines)
        topic_matches, best_partial = match_topics(
            joined,
            topic_specs,
            confidence_cap=min(confidence, text_confidence),
            fuzzy=fuzzy,
            ocr_map=ocr_map,
        )
    topics = tuple(sorted(match.topic_id for match in topic_matches))
    abstained = bool(active and not topics)
    state_confidence = (
        max(match.confidence for match in topic_matches) if topic_matches else None
    )
    state = DialogueState(
        active=active,
        speaker=speaker.strip()
        if isinstance(speaker, str) and speaker.strip()
        else None,
        lines=tuple(lines),
        options=normalized_options,
        topics=topics,
        seen_topics=topics,
        confidence=state_confidence,
        abstained=abstained if abstain_blocks else False,
    )
    return state, abstained if abstain_blocks else False, best_partial, []
