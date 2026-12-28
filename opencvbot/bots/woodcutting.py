"""Woodcutting bot: chop hover-verified trees, bank logs via a recorded macro.

Tree candidates come from foliage-coloured connected regions (dark olive /
green canopy blobs) across zoom scales, then every candidate is hover-probed
and must match a tree tooltip word (``oak`` / ``tree``: "Chop down Oak tree",
"Chop down Tree").  Depleted stumps stop matching, so the bot naturally moves
on to another tree.

Banking: after every ``chop_seconds`` of chopping (default 90 s) the bot
replays the selected **bank macro** recorded with the route recorder - walk
to the bank on the minimap, open the bank, deposit everything, and walk back.
No bank macro is required to chop; without one the bot just keeps chopping.
"""

from __future__ import annotations

import math
import time
from collections.abc import Iterable, Sequence
from typing import Any

import cv2
import numpy as np

from opencvbot import input as wininput
from opencvbot import win32
from opencvbot.antiban import BreakScheduler, LongBreakScheduler
from opencvbot.bots.base import (
    TREE_WORD_THRESHOLDS,
    BotRunContext,
    BotSpec,
    OptionField,
    Tally,
    focus_ready,
    make_input,
    tree_word_choices,
)
from opencvbot.candidates import Candidate, in_zones
from opencvbot.hover import DEFAULT_HOVER_DIR, HoverVerifier
from opencvbot.layout import frame_exclusions
from opencvbot.macro import play_named_macro
from opencvbot.pathing import SearchPath
from opencvbot.plugin_feed import (
    FeedSnapshot,
    TargetFeed,
    feed_canvas_mapping,
)
from opencvbot.probe import HoverScanner
from opencvbot.storage import list_macros

#: Foliage palette (OpenCV HSV): tree canopies are darker olive-green than the
#: Lumbridge grass/dirt (grass/dirt hue ~22-25, V varied) - tuned on real
#: 1920x1032 frames at the zoomed-out view, with generous V bounds.
FOLIAGE_HSV_LOWER = (30, 90, 55)
FOLIAGE_HSV_UPPER = (52, 255, 128)
#: Plausible canopy blob bounds in pixels (works from zoomed-out to zoomed-in).
MIN_CANOPY_AREA = 500
MAX_CANOPY_AREA = 150000
MAX_TREE_CANDIDATES = 16


def _valid_mask(
    shape: tuple[int, int], exclude: Iterable[Sequence[int]] | None
) -> np.ndarray:
    height, width = shape
    valid = np.ones((height, width), dtype=np.uint8)
    if not exclude:
        return valid
    for zone in exclude:
        x1, y1, x2, y2 = (int(v) for v in zone)
        x1, x2 = max(0, min(width, x1)), max(0, min(width, x2))
        y1, y2 = max(0, min(height, y1)), max(0, min(height, y2))
        if x2 > x1 and y2 > y1:
            valid[y1:y2, x1:x2] = 0
    return valid


def tree_candidates(
    frame: np.ndarray,
    exclude: Iterable[Sequence[int]] | None = None,
    max_candidates: int = MAX_TREE_CANDIDATES,
) -> list[Candidate]:
    """Propose canopy blob centres, ranked by size and nearness to the player."""
    if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
        raise ValueError("frame must be a BGR numpy array of shape (h, w, 3)")
    height, width = frame.shape[:2]
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV).astype(np.int16)
    mask = cv2.inRange(hsv, np.array(FOLIAGE_HSV_LOWER), np.array(FOLIAGE_HSV_UPPER))
    valid = _valid_mask((height, width), exclude)
    mask = cv2.bitwise_and(mask, valid)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    count, _labels, stats, centroids = cv2.connectedComponentsWithStats(
        mask, connectivity=8
    )
    cx0, cy0 = width * 0.5, height * 0.5
    raw: list[tuple[float, int, int]] = []
    for index in range(1, count):
        bw = int(stats[index, cv2.CC_STAT_WIDTH])
        bh = int(stats[index, cv2.CC_STAT_HEIGHT])
        area = int(stats[index, cv2.CC_STAT_AREA])
        if not (MIN_CANOPY_AREA <= area <= MAX_CANOPY_AREA):
            continue
        aspect = bw / float(max(bh, 1))
        fill = area / float(max(bw * bh, 1))
        if not (0.45 <= aspect <= 2.8) or not (0.25 <= fill <= 0.96):
            continue
        cx, cy = (int(v) for v in centroids[index])
        if not (0 <= cx < width and 0 <= cy < height):
            continue
        base = math.sqrt(min(area, 25000))
        distance = math.hypot(cx - cx0, cy - cy0)
        raw.append((base / (1.0 + distance / 300.0), cx, cy))
    raw.sort(reverse=True)
    candidates: list[Candidate] = []
    for score, cx, cy in raw[:max_candidates]:
        candidates.append(Candidate(cx, cy, round(score, 3), "tree"))
    return candidates


def _bank_macro_choices() -> list[str]:
    return ["(none)", *list_macros("bank")]


def _parse_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def feed_tree_candidates(
    snapshot: FeedSnapshot,
    left: int,
    top: int,
    width: int,
    height: int,
    exclude: Iterable[Sequence[int]],
    labels: Sequence[str],
    rng: Any,
    *,
    canvas_rect: tuple[int, int, int, int, int] | None = None,
) -> list[Candidate]:
    """Tree candidates from Target Lens exported objects (random order)."""
    wanted = {str(label).lower() for label in labels}
    candidates: list[Candidate] = []
    seen_points: set[tuple[int, int]] = set()
    mapping = feed_canvas_mapping(
        snapshot, canvas_rect=canvas_rect, client_rect=(left, top)
    )
    for obj in snapshot.objects:
        if not obj.reachable:
            continue
        if not any("chop" in action.lower() for action in obj.actions):
            continue
        if obj.category and obj.category != "tree":
            continue
        name = obj.name.lower()
        if wanted and not any(label in name for label in wanted):
            continue
        point = mapping.screen_point(hit=obj.hit, screen_hit=obj.screen_hit)
        if point is None:
            continue
        sx, sy = point
        fx, fy = sx - left, sy - top
        if not (0 <= fx < width and 0 <= fy < height):
            continue
        if in_zones(fx, fy, exclude):
            continue
        if (fx, fy) in seen_points:
            continue
        seen_points.add((fx, fy))
        candidates.append(
            Candidate(
                x=fx,
                y=fy,
                score=float(1.0 / (1.0 + max(0, obj.distance))),
                source="targetlens",
            )
        )
    rng.shuffle(candidates)
    return candidates


def _tree_labels(verifier: HoverVerifier, tree_word: str) -> list[str]:
    available = [
        word
        for word in verifier.labels()
        if word in TREE_WORD_THRESHOLDS or "tree" in word
    ]
    word = tree_word.strip().lower()
    if word in ("", "any", "(any)"):
        return available
    return [word] if word in verifier.labels() else []


def run(options: dict[str, Any], ctx: BotRunContext) -> Tally:
    ctx.timer.start()
    tally = Tally(
        label="chops",
        started_at=ctx.timer.started_at,
        timer=ctx.timer,
    )
    tree_word = str(options.get("tree_word") or "any").strip().lower()
    bank_macro = str(options.get("bank_macro") or "(none)").strip()
    chop_seconds = max(10.0, _parse_float(options.get("chop_seconds"), 90.0))
    log = ctx.log

    try:
        verifier = HoverVerifier(
            DEFAULT_HOVER_DIR, word_thresholds=TREE_WORD_THRESHOLDS
        )
    except (FileNotFoundError, ValueError) as exc:
        log(f"asset error: {exc}")
        return tally
    labels = _tree_labels(verifier, tree_word)
    if not labels:
        log(
            f"no tree hover word template for {tree_word!r} (available tree words: "
            f"{_tree_labels(verifier, 'any') or 'none'}). Capture 'Chop down Oak tree' / "
            "'Chop down Tree' with tools/capture_hover.py."
        )
        return tally

    has_bank = bank_macro.lower() not in ("", "(none)", "none")
    if has_bank:
        log(
            f"banking: macro {bank_macro!r} after every {chop_seconds:.0f}s of chopping"
        )
    else:
        log("banking disabled (no bank macro selected) - logs stay in the inventory")

    try:
        mouse, require_foreground = make_input(ctx)
    except (RuntimeError, ValueError) as exc:
        log(f"input init failed: {exc}")
        return tally
    if require_foreground and not win32.focus_window(ctx.hwnd):
        log("could not focus RuneLite yet - will keep trying")
    path = SearchPath(ctx.rng, policy=ctx.policy)
    deadline = time.monotonic() + ctx.duration if ctx.duration else 0.0

    with win32.WindowCapture(ctx.hwnd) as capture:
        rect = win32.get_client_rect(ctx.hwnd)
        if rect is None:
            log("game window has no client area")
            return tally
        left, top, width, height = rect
        exclude = list(frame_exclusions(ctx.hwnd, width, height, ctx.layout))
        scanner = HoverScanner(
            mouse=mouse,
            grab=capture.grab,
            verifier=verifier,
            offset=(left, top),
            rng=ctx.rng,
            max_probes=ctx.max_probes,
            max_candidates=ctx.max_candidates,
            probe_speed=ctx.probe_speed,
        )
        last_bank = time.monotonic()
        idle_scans = 0
        feed_reader = ctx.feed if ctx.feed is not None else TargetFeed()
        long_breaks = LongBreakScheduler(
            ctx.rng,
            break_after_minutes=ctx.break_after_minutes,
            break_for_minutes=ctx.break_for_minutes,
        )
        short_breaks = BreakScheduler(ctx.rng, ctx.policy)
        log(
            f"woodcutting started (tooltips: {', '.join(labels)}) - "
            f"{'cursor' if require_foreground else 'background'} input, F12 stops"
        )
        while not ctx.stopping():
            if deadline and time.monotonic() >= deadline:
                break
            if ctx.max_actions and tally.actions >= ctx.max_actions:
                break
            if long_breaks.due():
                length = long_breaks.take()
                tally.bump("breaks")
                log(
                    f"taking a scheduled break for {length / 60.0:.1f} min "
                    f"(configured {ctx.break_for_minutes:g} min, random +/- 1-30 min)"
                )
                if not ctx.long_break(length, feed=feed_reader):
                    break
                log("break finished - resuming")
                continue
            if short_breaks.due():
                length = short_breaks.take()
                tally.bump("breaks")
                log(f"taking a short idle break ({length:.0f}s)")
                if not ctx.sleep(length):
                    break
                continue
            now = time.monotonic()
            if has_bank and now - last_bank >= chop_seconds:
                if not focus_ready(ctx.hwnd, require_foreground):
                    if not ctx.sleep(0.25):
                        break
                    continue
                log(f"chopping time reached - replaying bank macro {bank_macro!r}")
                played = play_named_macro(
                    bank_macro,
                    mouse=mouse,
                    hwnd=ctx.hwnd,
                    stop=ctx.stopping,
                    rng=ctx.rng,
                    layout=ctx.layout,
                    log=log,
                )
                tally.bump("bank_trips")
                tally.bump("bank_clicks", played)
                last_bank = time.monotonic()
                if not ctx.sleep(ctx.rng.uniform(0.3, 0.7)):
                    break
                continue
            if not focus_ready(ctx.hwnd, require_foreground):
                if not ctx.sleep(0.25):
                    break
                continue
            try:
                frame = capture.grab()
            except RuntimeError:
                if not ctx.sleep(0.3):
                    break
                continue
            tally.bump("scans")
            snapshot = feed_reader.read()
            plugin_active = snapshot is not None and snapshot.logged_in
            if plugin_active:
                canvas_rect = win32.find_game_canvas(ctx.hwnd)
                candidates = feed_tree_candidates(
                    snapshot,
                    left,
                    top,
                    width,
                    height,
                    exclude,
                    labels,
                    ctx.rng,
                    canvas_rect=canvas_rect,
                )
                if not candidates:
                    # Target Lens is active: never wander the mouse/camera
                    # around; just wait quietly for a tree box to appear.
                    idle_scans += 1
                    if idle_scans >= 6 and idle_scans % 6 == 0:
                        log(
                            f"still looking: {idle_scans} looks without a tree "
                            "in the Target Lens feed (waiting quietly, no mouse "
                            "movement)"
                        )
                    if not ctx.sleep(ctx.rng.uniform(0.35, 0.75)):
                        break
                    continue
            else:
                candidates = tree_candidates(
                    frame, exclude=exclude, max_candidates=ctx.max_candidates
                )
            target = None
            if candidates:
                target = scanner.find_target(
                    frame,
                    exclude=exclude,
                    labels=tuple(labels),
                    stop=ctx.stopping,
                    candidates=candidates,
                )
            if target is None:
                idle_scans += 1
                if plugin_active:
                    if not ctx.sleep(ctx.rng.uniform(0.25, 0.55)):
                        break
                    continue
                step = path.plan(idle_scans)
                if not ctx.sleep(step.pause):
                    break
                if step.rotate and require_foreground and focus_ready(ctx.hwnd, True):
                    key = wininput.VK_LEFT if step.rotate < 0 else wininput.VK_RIGHT
                    wininput.press_key(key, hold=step.rotate_hold)
                    log("no verified tree - nudged camera to look for trees")
                elif step.drift:
                    mouse.drift(radius=step.drift_radius)
                continue
            idle_scans = 0
            tally.bump("probes", target.probes)
            if not ctx.sleep(ctx.policy.reaction_delay(ctx.rng)):
                break
            if not focus_ready(ctx.hwnd, require_foreground):
                continue
            if not mouse.click_current(
                "left", dwell=ctx.policy.dwell, hold=ctx.policy.hold
            ):
                continue
            tally.actions += 1
            tally.bump(target.label)
            ctx.record_progress(
                "chop",
                {"chops": tally.actions, "tree": target.label},
            )
            log(
                f"chop #{tally.actions}: clicked verified tree word "
                f"'{target.label}' at ({target.x},{target.y}) "
                f"[hover={target.hover_score:.2f}, probes={target.probes}]"
            )
            # Keep chopping at human pace; the next scan re-verifies the tree
            # (depleted stumps stop matching and another canopy is chosen).
            if not ctx.sleep(ctx.rng.uniform(1.5, 2.8)):
                break
    log("woodcutting stopped: " + tally.summary())
    return tally


SPEC = BotSpec(
    id="woodcutting",
    name="Woodcutting — chop & bank logs",
    tagline="Oak / tree tooltips · optional bank macro",
    description=(
        "Finds tree canopies by foliage colour, hover-verifies the 'Chop down Oak tree' / "
        "'Chop down Tree' tooltip, and clicks to chop.  After the chop interval it replays "
        "the selected bank macro (recorded once: walk to bank, open bank, deposit inventory, "
        "walk back) to bank the logs.  Needs an axe equipped or in the inventory."
    ),
    options=(
        OptionField(
            key="tree_word",
            label="Tree tooltip word",
            kind="choice",
            default="any",
            choices=lambda: ["any", *tree_word_choices()],
            help="'any' accepts all captured tree words (oak, tree, ...).",
        ),
        OptionField(
            key="chop_seconds",
            label="Chop seconds per bank trip",
            kind="float",
            default="90",
            help="Chopping time before replaying the bank macro (seconds).",
        ),
        OptionField(
            key="bank_macro",
            label="Bank macro",
            kind="choice",
            default="(none)",
            choices=_bank_macro_choices,
            help="Recorded macro (use the Record bank macro button) - walk to bank, deposit, return.",
        ),
    ),
    runner=run,
    antiban_details=(
        "Humanised mouse paths (human_path): Fitts-law speed, curved Bezier trajectory, hand tremor, overshoot/correction and jittered settle/dwell/hold timing.",
        "PlayerSense per-account profile is loaded on START and tunes reaction, pause and mouse-speed traits consistently across sessions.",
        "Trees are chosen randomly among visible verified options and the tooltip is hover-checked before clicking; while the Target Lens feed is active the bot waits quietly without random mouse/camera wandering.",
        "Randomized 1.5-2.8 s chop wait, short idle breaks, scheduled long breaks with +/-1-30 minute jitter, and jittered bank-macro replay delays.",
    ),
)
