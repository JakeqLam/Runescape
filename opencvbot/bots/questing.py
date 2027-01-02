"""Questing bot: clean-room sequential quest steps driven by Target Lens.

The runner binds a :class:`~opencvbot.questing.engine.QuestEngine` to a
:class:`~opencvbot.questing.live.LiveQuestEnvironment`.  Steps are executed in
order; every step carries an independent completion predicate (inventory item,
position, plane, dialogue state or quest-reward screen) and is retried a
bounded number of times.  All interactions use the humanised mouse backend
(NPC/object clicks, inventory clicks, right-click menu rows and clicked
dialogue options) with no keyboard shortcuts.
"""

from __future__ import annotations

import random
from typing import Any

from opencvbot import win32
from opencvbot.bots.base import (
    BotRunContext,
    BotSpec,
    OptionField,
    Tally,
    make_input,
)
from opencvbot.plugin_feed import TargetFeed, target_lens_inactive_warning
from opencvbot.questing import (
    QuestEngine,
    get_quest_definition,
    quest_choices,
)
from opencvbot.questing.live import LiveQuestEnvironment
from opencvbot.viewport import wrap_for_canvas


def run(options: dict[str, Any], ctx: BotRunContext) -> Tally:
    ctx.timer.start()
    tally = Tally(label="quest steps", started_at=ctx.timer.started_at, timer=ctx.timer)
    raw_quest = str(options.get("quest") or "Romeo & Juliet").strip()
    quest = get_quest_definition(raw_quest)
    if quest is None:
        ctx.log(
            f"questing: unknown quest {raw_quest!r}; available: "
            + ", ".join(quest_choices())
        )
        return tally
    ctx.log(
        f"questing: {quest.name} - {len(quest.steps)} sequential step(s), "
        "clicked dialogue options, no keybinds"
    )
    feed_reader = ctx.feed if ctx.feed is not None else TargetFeed()
    try:
        snapshot = feed_reader.read()
    except Exception:  # noqa: BLE001 - optional feed
        snapshot = None
    if snapshot is None:
        ctx.log(
            target_lens_inactive_warning(
                "questing needs the live read-only Target Lens feed for NPCs, "
                "objects, ground items, inventory, menu rows and player position"
            )
        )
        return tally
    try:
        raw_mouse, require_foreground = make_input(ctx)
    except (RuntimeError, ValueError) as exc:
        ctx.log(f"input init failed: {exc}")
        return tally
    if require_foreground:
        ctx.log("Input: cursor via SendInput (RuneLite will be focused).")
        if not win32.focus_window(ctx.hwnd):
            ctx.log("Could not focus RuneLite yet - the bot keeps trying.")
    else:
        ctx.log("Input: background window messages; your real mouse stays free.")

    def _on_step(index: int, step: Any, outcome: str) -> None:
        if outcome in {"completed", "already_complete"}:
            tally.actions += 1
            tally.bump("completed")
            ctx.record_progress(
                "quest_step",
                {
                    "quest": quest.id,
                    "step": step.id,
                    "index": index + 1,
                    "total": len(quest.steps),
                    "outcome": outcome,
                },
            )
            pause = ctx.policy.action_pause_delay(ctx.rng)
            if pause > 0.0 and not ctx.stopping():
                ctx.log(f"quest: human pause before next step: waiting {pause:.1f}s")
                ctx.antiban_sleep(pause)
        elif outcome == "ahead":
            tally.bump("ahead")
        elif outcome == "skipped":
            tally.bump("skipped")
        elif outcome == "failed":
            tally.bump("failed")

    try:
        with win32.WindowCapture(ctx.hwnd) as raw_capture:
            transform, capture, mouse = wrap_for_canvas(
                ctx.hwnd,
                capture=raw_capture,
                mouse=raw_mouse,
                feed=feed_reader,
            )
            env = LiveQuestEnvironment(
                ctx,
                feed=feed_reader,
                mouse=mouse,
                capture=capture,
                transform=transform,
                log=ctx.log,
                rng=ctx.rng if isinstance(ctx.rng, random.Random) else random.Random(),
            )
            engine = QuestEngine(
                quest,
                env,
                rng=ctx.rng,
                stop=ctx.stopping,
                on_step=_on_step,
                wait_after=0.3,
            )
            result = engine.run()
    except Exception as exc:  # noqa: BLE001 - report in UI, never crash runner
        ctx.log(f"questing stopped with error: {type(exc).__name__}: {exc}")
        return tally

    ctx.log(
        f"questing: {quest.name} {result.status}"
        + (f" at {result.failed_step}" if result.failed_step else "")
        + f" - {result.message}; {tally.summary()}"
    )
    return tally


SPEC = BotSpec(
    id="questing",
    name="Questing",
    tagline="Tutorial Island, Ernest the Chicken, Romeo & Juliet - sequential steps",
    description=(
        "Clean-room WaspQuests-style sequential quest state machine. Every quest "
        "is an ordered list of typed steps (walk, talk, clicked dialogue options, "
        "interact with NPC/object, pick up ground items, combine/use items) with "
        "independent completion predicates and bounded retries. Interactions use "
        "the live read-only Target Lens feed (player position, inventory items, "
        "exported quest NPCs/objects, ground items and right-click menu rows) "
        "plus humanised mouse movement/clicks. Dialogue options are clicked with "
        "the mouse like the skilling inventory-tab helper - no keybinds are "
        "sent. Without the Target Lens feed the bot logs the standard inactive "
        "warning and stops. The first request/step also checks whether a step "
        "is already satisfied, so a partially completed quest can be resumed. "
        "Requires the updated Target Lens jar (quest NPC/object export) and "
        "RuneLite restarted after the plugin install."
    ),
    options=(
        OptionField(
            key="quest",
            label="Quest",
            kind="choice",
            default="Romeo & Juliet",
            choices=lambda: quest_choices(),
            help=(
                "Sequential quest script to run: Tutorial Island, Ernest the "
                "Chicken or Romeo & Juliet. Scripts encode OSRS Wiki dialogue "
                "option numbers, NPC/object names, items and world coordinates."
            ),
        ),
    ),
    runner=run,
    accent="#8b6cc1",
    antiban_details=(
        "Humanised mouse paths (human_path) and randomized click/dialogue/retry waits; no random mouse or camera sweeping.",
        "Dialogue options, Continue prompts, inventory slots, NPC/object targets and right-click menu rows are all clicked with the mouse - never keybinds.",
        "Every step is verified by an independent predicate (inventory item, world position, plane, dialogue state or quest reward) and retried a bounded number of times instead of blind clicking.",
        "PlayerSense profile and short pause timing scale the click/retry waits; Target Lens reachability and plane checks skip unreachable or wrong-floor entities.",
    ),
)
