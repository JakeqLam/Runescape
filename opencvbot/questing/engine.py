"""Clean-room WaspQuests-style sequential quest engine.

The design follows the public architectural pattern of sequential quest
state machines: an ordered list of repeatable typed steps, each with an
action handler, optional independent completion predicate, per-step timeout,
and bounded retries before the quest aborts.  No upstream code or assets are
copied; this module only depends on the small ``QuestEnvironment`` protocol so
it can be tested offline and driven by the live Target Lens environment.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol


class StepKind(str, Enum):
    """Typed quest actions (mirrors the WaspQuests step taxonomy)."""

    TALK = "talk"
    CONVERSATION = "conversation"
    INTERACT_OBJECT = "interact_object"
    INTERACT_NPC = "interact_npc"
    WALK = "walk"
    WAIT = "wait"
    CUTSCENE = "cutscene"
    CLICK_ITEM = "click_item"
    COMBINE = "combine"
    USE_ON_OBJECT = "use_on_object"
    USE_ON_NPC = "use_on_npc"
    LOOT = "loot"
    CUSTOM = "custom"


@dataclass(frozen=True)
class QuestStep:
    """One sequential quest step.

    ``options`` holds 1-based dialogue option choices (WaspQuests-style, e.g.
    ``(1, 1)`` for two consecutive option 1s).  ``verify`` is an optional
    independent completion predicate evaluated by the environment; when it is
    empty the engine treats a successful action as completion (the WaspQuests
    default).  ``optional`` steps are skipped after exhausting their attempts.
    """

    id: str
    kind: StepKind
    target: str = ""
    action: str = ""
    options: tuple[int, ...] = ()
    item: str = ""
    item2: str = ""
    world: tuple[int, int, int] | None = None
    tolerance: float = 2.5
    timeout: float = 15.0
    max_attempts: int = 5
    optional: bool = False
    verify: str | Callable[[Any], bool | None] = ""
    max_clicks: int = 18
    note: str = ""

    def label(self) -> str:
        target = (
            self.target
            or self.item
            or (f"{self.world[0]},{self.world[1]}" if self.world is not None else "")
        )
        return f"{self.id} ({self.kind.value}{': ' + target if target else ''})"


@dataclass(frozen=True)
class QuestDefinition:
    id: str
    name: str
    description: str
    steps: tuple[QuestStep, ...]
    quest_points: int = 0
    final_verify: str | Callable[[Any], bool | None] = ""
    source: str = "OSRS Wiki quick guide (clean-room step encoding)"


@dataclass
class QuestResult:
    status: str
    quest_id: str
    completed_steps: list[str] = field(default_factory=list)
    skipped_steps: list[str] = field(default_factory=list)
    #: Unverified steps skipped because a later observable state was already
    #: true (WaspScripts-style "already ahead" recovery).
    ahead_steps: list[str] = field(default_factory=list)
    failed_step: str | None = None
    message: str = ""
    total_actions: int = 0

    @property
    def completed(self) -> bool:
        return self.status in {"completed", "completed_unverified"}


class QuestEnvironment(Protocol):
    """Adapter contract used by :class:`QuestEngine`."""

    def execute(self, step: QuestStep) -> bool: ...

    def check(self, condition: str | Callable[[Any], bool | None] | None) -> Any: ...

    def sleep(self, seconds: float) -> bool: ...

    def log(self, message: str) -> None: ...


class QuestEngine:
    """Run a :class:`QuestDefinition` as a sequential, retrying state machine."""

    def __init__(
        self,
        quest: QuestDefinition,
        env: QuestEnvironment,
        *,
        rng: Any | None = None,
        stop: Callable[[], bool] | None = None,
        on_step: Callable[[int, QuestStep, str], None] | None = None,
        wait_after: float = 0.35,
        retry_delay: tuple[float, float] = (0.45, 0.9),
        lookahead: int = 6,
    ) -> None:
        self.quest = quest
        self.env = env
        self.rng = rng
        self.stop = stop or (lambda: False)
        self.on_step = on_step
        self.wait_after = float(wait_after)
        self.retry_delay = retry_delay
        self.lookahead = max(0, int(lookahead))

    def _delay(self) -> float:
        if self.rng is not None:
            return float(self.rng.uniform(*self.retry_delay))
        return (self.retry_delay[0] + self.retry_delay[1]) * 0.5

    def _notify(self, index: int, step: QuestStep, outcome: str) -> None:
        if self.on_step is not None:
            try:
                self.on_step(index, step, outcome)
            except Exception:  # noqa: BLE001 - progress callbacks must not abort
                return

    @staticmethod
    def _observable_ahead_verify(verify: Any) -> bool:
        """True for positive-state predicates usable for look-ahead.

        Ephemeral UI predicates (``dialogue``/``not_dialogue``), bare
        ``plane:`` checks and negative ``not_item:`` predicates are excluded:
        they can be true before the item/step is reached (no dialogue open,
        ground floor, or item not acquired yet), which would skip steps by
        mistake.  Positive inventory items, world positions, rewards and
        tutorial/quest widget hints can prove a later step is already done.
        """
        if not isinstance(verify, str):
            return False
        text = verify.strip().lower()
        return text.startswith(
            (
                "item:",
                "pos:",
                "reward",
                "quest_reward",
                "widget_text:",
                "chatbox_contains:",
            )
        )

    @staticmethod
    def _persistent_ahead_barrier(verify: str) -> bool:
        """True for durable progress predicates (items/position/reward).

        An unmet durable predicate blocks look-ahead (the player has not done
        that step yet).  Transient widget/chatbox hints are not barriers: a
        tutorial hint advances as tasks are completed, so an old hint text
        being gone must not prevent skipping ahead to a later current hint.
        """
        text = verify.strip().lower()
        return text.startswith(("item:", "pos:", "reward", "quest_reward"))

    def _find_ahead(self, index: int, steps: tuple[QuestStep, ...]) -> int | None:
        """Find a later step whose persistent completion predicate is true.

        Mirrors WaspScripts-style "already ahead" behaviour: if the user
        already completed one or more unobservable steps (a conversation, a
        door, a wait), the next observable state (inventory item, world
        position or reward) is already true.  The search stops at the first
        observable predicate that is not true, so it can never jump across an
        unmet item/position step just because some unrelated later state is
        true.
        """
        if self.lookahead <= 0:
            return None
        limit = min(len(steps), index + 1 + self.lookahead)
        for ahead in range(index + 1, limit):
            verify = steps[ahead].verify
            if not isinstance(verify, str):
                continue
            # Composite OR predicates (e.g. "item:x|not_dialogue") must only
            # use their positive observable parts for look-ahead; otherwise
            # the ephemeral "not_dialogue" branch looks true with no dialogue
            # open and skips whole tutorial sequences.
            parts = [
                part.strip()
                for part in verify.split("|")
                if part.strip() and self._observable_ahead_verify(part.strip())
            ]
            if not parts:
                continue
            try:
                verdicts = [self.env.check(part) for part in parts]
            except Exception:  # noqa: BLE001 - bad predicate never skips
                return None
            if any(verdict is True for verdict in verdicts):
                return ahead
            if any(self._persistent_ahead_barrier(part) for part in parts):
                return None
            # Only transient UI hints here and none matched: keep looking at
            # later steps for a current positive observable state.
        return None

    def _skip_to_ahead(
        self,
        index: int,
        ahead: int,
        steps: tuple[QuestStep, ...],
        result: QuestResult,
    ) -> int:
        for skipped_index in range(index, ahead):
            skipped_step = steps[skipped_index]
            result.ahead_steps.append(skipped_step.id)
            self.env.log(
                f"quest: [{skipped_index + 1}/{len(steps)}] {skipped_step.label()} "
                f"already ahead -> skipping to {steps[ahead].id}"
            )
            self._notify(skipped_index, skipped_step, "ahead")
        return ahead

    def run(self) -> QuestResult:
        steps = self.quest.steps
        total = len(steps)
        result = QuestResult("running", self.quest.id)
        self.env.log(f"quest: starting {self.quest.name} - {total} sequential step(s)")
        index = 0
        while index < total:
            if self.stop():
                result.status = "stopped"
                result.message = "stopped before all steps completed"
                self.env.log("quest: stopped")
                return result
            step = steps[index]
            attempts = 0
            while True:
                if self.stop():
                    result.status = "stopped"
                    result.message = "stopped during a step"
                    return result
                # Independent completion check first: makes every step
                # repeatable/resumable if the state is already satisfied.
                if step.verify:
                    pre = self.env.check(step.verify)
                    if pre is True:
                        self.env.log(
                            f"quest: [{index + 1}/{total}] {step.label()} "
                            "already complete"
                        )
                        result.completed_steps.append(step.id)
                        self._notify(index, step, "already_complete")
                        index += 1
                        break
                # WaspScripts-style ahead check: if a later observable state
                # (item, consumed item, position, reward) is already true, the
                # unverified steps between here and there were already done.
                ahead_index = self._find_ahead(index, steps)
                if ahead_index is not None:
                    index = self._skip_to_ahead(index, ahead_index, steps, result)
                    if not self.env.sleep(self.wait_after):
                        result.status = "stopped"
                        result.message = "stopped after skipping ahead"
                        return result
                    break
                self.env.log(f"quest: [{index + 1}/{total}] {step.label()}")
                try:
                    acknowledged = bool(self.env.execute(step))
                except Exception as exc:  # noqa: BLE001 - report step error as retry
                    self.env.log(
                        f"quest: step {step.id} action error: "
                        f"{type(exc).__name__}: {exc}"
                    )
                    acknowledged = False
                if acknowledged:
                    result.total_actions += 1
                    verified = self._await_completion(step)
                    if verified is True:
                        result.completed_steps.append(step.id)
                        self._notify(index, step, "completed")
                        index += 1
                        if not self.env.sleep(self.wait_after):
                            result.status = "stopped"
                            result.message = "stopped after completing a step"
                            return result
                        break
                    self.env.log(
                        f"quest: step {step.id} did not verify as complete (retrying)"
                    )
                else:
                    self.env.log(f"quest: step {step.id} action could not be sent")
                ahead_index = self._find_ahead(index, steps)
                if ahead_index is not None:
                    index = self._skip_to_ahead(index, ahead_index, steps, result)
                    if not self.env.sleep(self.wait_after):
                        result.status = "stopped"
                        result.message = "stopped after skipping ahead"
                        return result
                    break
                attempts += 1
                if attempts > max(0, int(step.max_attempts)):
                    if step.optional:
                        self.env.log(
                            f"quest: optional step {step.id} skipped after "
                            f"{attempts} attempt(s)"
                        )
                        result.skipped_steps.append(step.id)
                        self._notify(index, step, "skipped")
                        index += 1
                        break
                    result.status = "failed"
                    result.failed_step = step.id
                    result.message = (
                        f"step {step.id} failed after {attempts} attempt(s)"
                    )
                    self.env.log("quest: " + result.message)
                    return result
                self.env.log(
                    f"quest: retrying step {step.id} ({attempts}/{step.max_attempts})"
                )
                if not self.env.sleep(self._delay()):
                    result.status = "stopped"
                    result.message = "stopped during retry wait"
                    return result
        # All sequential steps done; run the independent final predicate.
        if self.quest.final_verify:
            final = self.env.check(self.quest.final_verify)
            if final is True:
                self.env.log(f"quest: {self.quest.name} verified complete")
                result.status = "completed"
            elif final is False:
                self.env.log(
                    f"quest: {self.quest.name} steps finished but final "
                    "completion predicate is false - verify the quest reward"
                )
                result.status = "failed"
                result.message = "final completion predicate failed"
                return result
            else:
                self.env.log(
                    f"quest: {self.quest.name} steps finished; final state "
                    "unknown - verify the reward/journal manually"
                )
                result.status = "completed_unverified"
            result.message = "all steps completed"
        else:
            self.env.log(f"quest: {self.quest.name} steps finished")
            result.status = "completed"
            result.message = "all steps completed"
        return result

    def _await_completion(self, step: QuestStep) -> bool | None:
        if not step.verify:
            # WaspQuests default: acknowledged action counts as completion.
            return True
        deadline = time.monotonic() + max(0.0, float(step.timeout))
        while True:
            verdict = self.env.check(step.verify)
            if verdict is True:
                return True
            if self.stop():
                return False
            if time.monotonic() >= deadline:
                return False if verdict is False else None
            if not self.env.sleep(0.18):
                return False


def step(
    step_id: str,
    kind: StepKind | str,
    *,
    target: str = "",
    action: str = "",
    options: Sequence[int] = (),
    item: str = "",
    item2: str = "",
    world: tuple[int, int, int] | None = None,
    tolerance: float = 2.5,
    timeout: float = 15.0,
    max_attempts: int = 5,
    optional: bool = False,
    verify: str | Callable[[Any], bool | None] = "",
    max_clicks: int = 18,
    note: str = "",
) -> QuestStep:
    """Convenience builder for concise quest definitions."""
    return QuestStep(
        id=step_id,
        kind=kind if isinstance(kind, StepKind) else StepKind(str(kind)),
        target=target,
        action=action,
        options=tuple(int(v) for v in options),
        item=item,
        item2=item2,
        world=world,
        tolerance=float(tolerance),
        timeout=float(timeout),
        max_attempts=int(max_attempts),
        optional=bool(optional),
        verify=verify,
        max_clicks=int(max_clicks),
        note=note,
    )
