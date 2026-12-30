"""Tests for hover-tooltip verification, candidate proposal and hover probing."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from opencvbot.candidates import (
    Candidate,
    color_candidates,
    motion_candidates,
    multi_scale_color_candidates,
    propose_candidates,
)
from opencvbot.hover import (
    DEFAULT_HOVER_DIR,
    DEFAULT_HOVER_THRESHOLD,
    HoverResult,
    HoverVerifier,
    derive_mask,
)
from opencvbot.probe import HoverScanner
from opencvbot.vision import Detection

FIXTURES = Path(__file__).parent / "fixtures"
# The strip fixtures are the top 120 rows of a 1920x1032 client capture; map the
# verifier band onto the same pixel rows of the shorter test frame.
STRIP_BAND = (0.0, 31 / 120, 0.45, 51 / 120)


def _strip(name: str) -> np.ndarray:
    image = cv2.imread(str(FIXTURES / name), cv2.IMREAD_COLOR)
    assert image is not None, name
    return image


def _fixture_frame() -> np.ndarray:
    image = cv2.imread(str(FIXTURES / "g060_player_area.jpg"), cv2.IMREAD_COLOR)
    assert image is not None
    return image


# ------------------------------------------------------------------ hover words
def test_bundled_goblin_hover_template_and_mask_exist() -> None:
    image = cv2.imread(str(DEFAULT_HOVER_DIR / "goblin.png"), cv2.IMREAD_COLOR)
    mask = cv2.imread(str(DEFAULT_HOVER_DIR / "goblin_mask.png"), cv2.IMREAD_GRAYSCALE)
    assert image is not None and mask is not None
    assert image.shape[:2] == mask.shape[:2]
    assert mask.dtype == np.uint8
    assert set(np.unique(mask).tolist()) <= {0, 255}
    assert (mask > 0).mean() > 0.1
    derived = derive_mask(image)
    assert derived.shape == mask.shape


def test_verifier_accepts_goblin_tooltip_strip() -> None:
    verifier = HoverVerifier(band=STRIP_BAND)
    assert verifier.labels() == ["attack", "chop", "goblin", "oak", "tree"]
    strip = _strip("hover_goblin_strip.jpg")
    result = verifier.verify(strip, labels=("goblin",))
    assert isinstance(result, HoverResult)
    assert result.matched and result.label == "goblin"
    assert result.score >= 0.95
    # the word "Goblin" in the tooltip line sits at x=56..106, y=31..50
    assert result.location == (56, 31)
    # With all labels the generic white "Attack" action word also matches.
    generic = verifier.verify(strip)
    assert generic.matched and generic.label in {"attack", "goblin"}


def test_default_band_matches_client_cropped_tooltip_at_top() -> None:
    # WindowCapture now crops to the RuneLite client area, so the canvas (and
    # its top-left tooltip) start at frame row 0 rather than below a title bar.
    strip = _strip("hover_goblin_strip.jpg")
    frame = np.zeros_like(strip)
    shift = 27
    frame[: strip.shape[0] - shift] = strip[shift:]
    verifier = HoverVerifier()
    attack = verifier.verify(frame, labels=("attack",))
    assert attack.matched and attack.label == "attack"
    assert attack.score >= 0.70
    assert attack.location is not None and attack.location[1] < 22


def test_scaled_ui_live_goblin_tooltip_matches_in_both_axes() -> None:
    # Real capture at 137% display/stretched interface scaling: the tooltip is
    # ~1.4x larger than the reference template in BOTH width and height.
    strip = _strip("hover_scaled_goblin_strip.png")
    assert strip.shape == (64, 840, 3)
    verifier = HoverVerifier(band=(0.0, 0.0, 1.0, 1.0))
    result = verifier.verify(strip, labels=("goblin",))
    assert result.matched and result.label == "goblin"
    assert result.score >= 0.75
    assert result.scale > 1.2 and result.vertical_scale > 1.2
    attack = verifier.verify(strip, labels=("attack",))
    assert attack.matched and attack.label == "attack"
    assert attack.score >= 0.75


def test_scaled_ui_live_goblin_tooltip_matches_background_hover_capture() -> None:
    # Real background-mode (posted-message) hover capture: same 137% UI scale
    # but with a bright grass background instead of the cursor-mode scene.
    strip = _strip("hover_scaled_bg_goblin_strip.png")
    assert strip.shape == (64, 840, 3)
    verifier = HoverVerifier(band=(0.0, 0.0, 1.0, 1.0))
    result = verifier.verify(strip, labels=("goblin",))
    assert result.matched and result.label == "goblin"
    assert result.score >= 0.70
    assert result.scale > 1.2 and result.vertical_scale > 1.2


def test_hover_matching_is_scale_invariant_across_resolutions() -> None:
    positive = _strip("hover_goblin_strip.jpg")
    negative = _strip("hover_spider_strip.jpg")
    for scale in (0.75, 1.0, 1.25, 1.8, 2.0):
        pos = cv2.resize(
            positive, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR
        )
        neg = cv2.resize(
            negative, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR
        )
        band_px = (0, round(22 * scale), round(840 * scale), round(70 * scale))
        verifier = HoverVerifier(band_px=band_px)
        matched = verifier.verify(pos, labels=("goblin",))
        assert matched.matched and matched.label == "goblin", (scale, matched)
        assert matched.score >= 0.70, (scale, matched.score)
        rejected = verifier.verify(neg, labels=("goblin",))
        assert not rejected.matched and rejected.score < 0.70, (scale, rejected)


def test_verifier_rejects_other_tooltips_and_missing_tooltip() -> None:
    verifier = HoverVerifier(band=STRIP_BAND)
    spider = verifier.verify(
        _strip("hover_spider_strip.jpg"), labels=("goblin", "oak", "tree")
    )  # "Attack Giant spider ..." is not a goblin
    assert not spider.matched
    assert spider.score < 0.65
    empty = verifier.verify(_strip("hover_none_strip.jpg"))  # plugin overlay only
    assert not empty.matched
    # Multi-axis scale search adds more chances for a background overlay to
    # score ~0.53; it must still stay well below the 0.70 goblin threshold.
    assert empty.score < 0.65
    assert not (spider and empty)


def test_generic_attack_word_matches_any_attackable_monster_tooltip() -> None:
    verifier = HoverVerifier(band=STRIP_BAND)
    assert (DEFAULT_HOVER_DIR / "attack.png").is_file()
    assert (DEFAULT_HOVER_DIR / "attack_mask.png").is_file()
    goblin = verifier.verify(_strip("hover_goblin_strip.jpg"), labels=("attack",))
    assert goblin.matched and goblin.label == "attack" and goblin.score >= 0.74
    spider = verifier.verify(_strip("hover_spider_strip.jpg"), labels=("attack",))
    assert spider.matched and spider.score >= 0.74
    none = verifier.verify(_strip("hover_none_strip.jpg"), labels=("attack",))
    assert not none.matched and none.score < 0.5
    # "Walk here" / tree tooltips are not attack actions.
    other_band = HoverVerifier(band=(0.0, 8 / 39, 1.0, 27 / 39))
    walk = other_band.verify(_strip("hover_walkhere.jpg"), labels=("attack",))
    assert not walk.matched and walk.score < 0.58


# Live 1307x667 resized-window tooltip captures (rows 20..50 of the frame for
# the 30-row strips; the spider strip is rows 18..70).
_LIVE_30_ROW_BAND = (0.0, 2 / 30, 1.0, 1.0)
_LIVE_SPIDER_BAND = (0.0, 4 / 52, 1.0, 50 / 52)


def test_live_generic_attack_word_accepts_monsters_and_rejects_scenery() -> None:
    verifier = HoverVerifier(band=_LIVE_30_ROW_BAND)
    spider_verifier = HoverVerifier(band=_LIVE_SPIDER_BAND)
    for name in ("live_tip_attack_goblin.png", "live_tip_attack_goblin2.png"):
        result = verifier.verify(_strip(name), labels=("attack",))
        assert result.matched and result.label == "attack", name
        assert result.score >= 0.74, name
    duck = verifier.verify(_strip("live_tip_attack_duck.png"), labels=("attack",))
    assert duck.matched and duck.score >= 0.74
    spider = spider_verifier.verify(
        _strip("live_tip_attack_spider.png"), labels=("attack",)
    )
    assert spider.matched and spider.score >= 0.74
    for name in (
        "live_tip_chop_oak.png",
        "live_tip_chop_dead.png",
        "live_tip_walkhere.png",
    ):
        negative = verifier.verify(_strip(name), labels=("attack",))
        assert not negative.matched and negative.score < 0.62, name


def test_live_goblin_hover_word_accepts_only_goblins() -> None:
    verifier = HoverVerifier(band=_LIVE_30_ROW_BAND)
    # The live-rendered variant ("goblin@live.png") plus the horizontal scale
    # search must recognise independent captures of "Attack Goblin ...".
    for name in ("live_tip_attack_goblin.png", "live_tip_attack_goblin2.png"):
        result = verifier.verify(_strip(name), labels=("goblin",))
        assert result.matched and result.label == "goblin", name
        assert result.score >= 0.70, name
    for name in (
        "live_tip_attack_duck.png",
        "live_tip_chop_oak.png",
        "live_tip_chop_dead.png",
        "live_tip_walkhere.png",
    ):
        negative = verifier.verify(_strip(name), labels=("goblin",))
        assert not negative.matched, name
        assert negative.score < 0.70, name
    # Same check on the 120-row fixture strips (1920 rendering, canonical
    # goblin.png) with the multi-scale verifier.
    strip_verifier = HoverVerifier(band=STRIP_BAND)
    real = strip_verifier.verify(_strip("hover_goblin_strip.jpg"), labels=("goblin",))
    assert real.matched and real.score >= 0.95 and real.location == (56, 31)
    fake = strip_verifier.verify(_strip("hover_spider_strip.jpg"), labels=("goblin",))
    assert not fake.matched


def test_slice_monster_name_finds_goblin_and_giant_spider(tmp_path: Path) -> None:
    from opencvbot.hover import slice_monster_name

    goblin_strip = _strip("hover_goblin_strip.jpg")
    goblin_box = slice_monster_name(goblin_strip)
    assert goblin_box == (57, 33, 104, 49)
    spider_box = slice_monster_name(_strip("hover_spider_strip.jpg"))
    assert spider_box == (60, 33, 145, 49)
    # Sliced crops are usable hover words straight away.
    verifier = HoverVerifier(tmp_path, band=STRIP_BAND)
    for box, strip in (
        (goblin_box, goblin_strip),
        (spider_box, _strip("hover_spider_strip.jpg")),
    ):
        x1, y1, x2, y2 = box
        verifier.save_word("name", strip[y1:y2, x1:x2])
        result = verifier.verify(strip, labels=("name",))
        assert result.matched and result.score > 0.95
    # Non-attack tooltips have no monster name to slice.
    assert slice_monster_name(_strip("hover_walkhere.jpg")) is None
    assert slice_monster_name(_strip("hover_none_strip.jpg")) is None


def test_verifier_accepts_dim_background_tooltip_and_rejects_walk_here() -> None:
    # 39-row tooltip strips: the word sits on rows 8..26 of the strip.
    band = (0.0, 8 / 39, 1.0, 27 / 39)
    verifier = HoverVerifier(band=band)
    dim = verifier.verify(_strip("hover_goblin_dim.jpg"), labels=("goblin",))
    assert dim.matched and dim.label == "goblin"
    assert dim.score >= DEFAULT_HOVER_THRESHOLD + 0.08
    attack = verifier.verify(_strip("hover_goblin_dim.jpg"), labels=("attack",))
    assert attack.matched and attack.label == "attack"
    walk = verifier.verify(_strip("hover_walkhere.jpg"))
    assert not walk.matched
    assert walk.score < DEFAULT_HOVER_THRESHOLD


def test_save_word_roundtrip(tmp_path: Path) -> None:
    strip = _strip("hover_goblin_strip.jpg")
    crop = strip[31:50, 56:106]
    saver = HoverVerifier(tmp_path)
    assert saver.labels() == []
    image_path, mask_path = saver.save_word("goblin", crop)
    assert image_path.name == "goblin.png" and image_path.is_file()
    assert mask_path.name == "goblin_mask.png" and mask_path.is_file()
    assert saver.labels() == ["goblin"]
    with pytest.raises(ValueError):
        saver.save_word("bad name!", crop)
    reloaded = HoverVerifier(tmp_path, band=STRIP_BAND)
    result = reloaded.verify(strip)
    assert result.matched and result.score > 0.99


def test_verifier_rejects_bad_input() -> None:
    verifier = HoverVerifier(band=STRIP_BAND)
    with pytest.raises(ValueError):
        verifier.verify(np.zeros((20, 20), dtype=np.uint8))
    with pytest.raises(ValueError):
        HoverVerifier(band=(0.0, 0.1, 0.2))
    with pytest.raises(FileNotFoundError):
        HoverVerifier(FIXTURES / "does-not-exist")


# ------------------------------------------------------------------- candidates
def test_color_candidates_find_goblins_in_real_frame() -> None:
    frame = _fixture_frame()
    candidates = color_candidates(frame)
    assert len(candidates) >= 2
    for cand in candidates:
        assert isinstance(cand, Candidate)
        assert cand.source == "color" and cand.score > 0
        assert 0 <= cand.x < frame.shape[1] and 0 <= cand.y < frame.shape[0]
    # A goblin in the fixture sits around (67..94, 48..82); a window centred on it is proposed.
    assert any(abs(c.x - 77) <= 12 and abs(c.y - 83) <= 20 for c in candidates)


def test_color_candidates_respect_exclusions_and_reject_bad_frames() -> None:
    frame = _fixture_frame()
    candidates = color_candidates(frame)
    assert candidates
    top = candidates[0]
    excluded = color_candidates(
        frame, exclude=[(top.x - 25, top.y - 25, top.x + 25, top.y + 25)]
    )
    assert all(c != top for c in excluded)
    # too small for the window
    assert color_candidates(np.zeros((10, 10, 3), dtype=np.uint8)) == []
    with pytest.raises(ValueError):
        color_candidates(np.zeros((50, 50), dtype=np.uint8))


def test_propose_candidates_puts_template_hits_first_and_dedupes() -> None:
    frame = _fixture_frame()
    hit = Detection("goblin", 60, 40, 30, 40, 0.9, "goblin_x.png")
    candidates = propose_candidates(frame, template_hits=[hit], max_candidates=6)
    assert len(candidates) <= 6
    assert candidates[0].source == "template"
    assert (candidates[0].x, candidates[0].y) == hit.center
    # No two proposals closer than the minimum separation.
    for i, a in enumerate(candidates):
        for b in candidates[i + 1 :]:
            assert (a.x - b.x) ** 2 + (a.y - b.y) ** 2 >= 22**2


# ----------------------------------------------------------------------- probing
class _FakeMouse:
    def __init__(self) -> None:
        self.calls: list[tuple[int, int]] = []

    def hover(self, x: int, y: int, **_kwargs: object) -> bool:
        self.calls.append((x, y))
        return True


def test_motion_candidates_find_changed_regions_and_ignore_global_changes() -> None:
    frame = _fixture_frame()
    prev = frame.copy()
    # Make a 35x35 block differ between the frames (as a walking goblin would).
    prev[150:185, 200:235] = frame[250:285, 60:95]
    motion = motion_candidates(prev, frame)
    assert motion
    assert all(c.source == "motion" for c in motion)
    assert any(abs(c.x - 217) <= 22 and abs(c.y - 167) <= 22 for c in motion)
    assert all(185 <= c.x <= 250 and 135 <= c.y <= 200 for c in motion)
    # Identical frames have no motion at all.
    assert motion_candidates(frame, frame) == []
    # A completely different view (camera moved) is rejected as global change.
    other = _fixture_frame()[::-1, ::-1].copy()
    assert motion_candidates(other, frame) == []
    # An exclusion zone covering the changed block drops all its motion candidates.
    assert motion_candidates(prev, frame, exclude=[(185, 135, 255, 205)]) == []


def test_propose_candidates_orders_template_then_motion_then_colour() -> None:
    frame = _fixture_frame()
    hit = Detection("goblin", 60, 40, 30, 40, 0.9, "goblin_x.png")
    motion = Candidate(300, 200, 6.0, "motion")
    candidates = propose_candidates(
        frame, template_hits=[hit], motion_hits=[motion], max_candidates=8
    )
    assert len(candidates) <= 8
    assert candidates[0].source == "template"
    assert candidates[1] == motion
    assert any(c.source == "color" for c in candidates[2:])


def test_hover_scanner_uses_prev_frame_motion_candidates() -> None:
    frame = _fixture_frame()
    prev = frame.copy()
    prev[150:185, 200:235] = frame[250:285, 60:95]
    positive = _strip("hover_goblin_strip.jpg")
    verifier = HoverVerifier(band=STRIP_BAND)
    mouse = _FakeMouse()
    scanner = HoverScanner(
        mouse=mouse,  # type: ignore[arg-type]
        grab=lambda: positive,
        verifier=verifier,
        offset=(5, 7),
        max_probes=2,
    )
    target = scanner.find_target(frame, prev_frame=prev, labels=("goblin",))
    assert target is not None
    assert target.source == "motion" and target.label == "goblin"
    motion = motion_candidates(prev, frame)
    assert (target.x, target.y) in {(c.x, c.y) for c in motion}
    assert mouse.calls == [(target.x + 5, target.y + 7)]


def test_hover_scanner_confirms_target_with_fake_mouse() -> None:
    frame = _fixture_frame()
    positive = _strip("hover_goblin_strip.jpg")
    verifier = HoverVerifier(band=STRIP_BAND)
    mouse = _FakeMouse()
    scanner = HoverScanner(
        mouse=mouse,  # type: ignore[arg-type]
        grab=lambda: positive,
        verifier=verifier,
        offset=(10, 20),
        max_probes=5,
        max_candidates=5,
    )
    target = scanner.find_target(frame, labels=("goblin",))
    assert target is not None
    assert target.label == "goblin" and target.source == "color"
    assert target.hover_score > 0.95 and target.probes == 1
    assert scanner.probes == 1 and scanner.verified == 1
    first_candidate = propose_candidates(frame, max_candidates=5)[0]
    assert mouse.calls == [(first_candidate.x + 10, first_candidate.y + 20)]
    assert (target.x, target.y) == (first_candidate.x, first_candidate.y)


def test_hover_scanner_rejects_false_candidates() -> None:
    frame = _fixture_frame()
    negative = _strip("hover_spider_strip.jpg")
    verifier = HoverVerifier(band=STRIP_BAND)
    mouse = _FakeMouse()
    scanner = HoverScanner(
        mouse=mouse,  # type: ignore[arg-type]
        grab=lambda: negative,
        verifier=verifier,
        max_probes=3,
        max_candidates=10,
    )
    assert scanner.find_target(frame, labels=("goblin",)) is None
    assert scanner.probes == 3 and scanner.verified == 0
    assert len(mouse.calls) == 3


def test_hover_scanner_stops_when_guard_or_stop_says_so() -> None:
    frame = _fixture_frame()
    positive = _strip("hover_goblin_strip.jpg")
    verifier = HoverVerifier(band=STRIP_BAND)
    mouse = _FakeMouse()
    scanner = HoverScanner(
        mouse=mouse,  # type: ignore[arg-type]
        grab=lambda: positive,
        verifier=verifier,
    )
    assert scanner.find_target(frame, labels=("goblin",), stop=lambda: True) is None
    assert mouse.calls == []

    class _AbortingMouse(_FakeMouse):
        def hover(self, x: int, y: int, **_kwargs: object) -> bool:
            super().hover(x, y)
            return False  # guard abort mid-probe (foreground lost)

    aborting = _FakeMouse()
    scanner.mouse = _AbortingMouse()  # type: ignore[assignment]
    assert scanner.find_target(frame, labels=("goblin",)) is None
    assert aborting.calls == []
    assert len(scanner.mouse.calls) == 1


def test_multi_scale_color_candidates_cover_a_zoomed_out_view() -> None:
    # Saved live frame at a zoomed-out / high camera pitch: goblins are much
    # smaller than the default 33x51 window expects.
    frame = cv2.imread(str(FIXTURES / "zoom_out_frame.jpg"), cv2.IMREAD_COLOR)
    assert frame is not None and frame.shape == (1032, 1920, 3)
    single = color_candidates(frame)
    multi = multi_scale_color_candidates(frame)
    assert len(multi) > len(single)
    assert all(c.source == "color" and c.score > 0 for c in multi)
    # Positions that hover verification confirmed as goblins on this frame:
    # (762, 581), (513, 562), (820, 203), (1374, 297), (930, 928).
    verified = [(757, 581), (513, 562), (824, 203), (1374, 297), (926, 928)]
    covered = sum(
        any(abs(c.x - vx) <= 28 and abs(c.y - vy) <= 28 for c in multi)
        for vx, vy in verified
    )
    assert covered >= 4
    # And the merged proposal list actually includes those colour candidates.
    proposed = propose_candidates(frame, max_candidates=16)
    assert any(c.source == "color" for c in proposed[:8])


def test_propose_candidates_interleaves_motion_and_colour() -> None:
    frame = _fixture_frame()
    motion = [Candidate(100, 100, 6.0, "motion"), Candidate(300, 150, 6.0, "motion")]
    candidates = propose_candidates(frame, motion_hits=motion, max_candidates=6)
    assert candidates[0].source == "motion"
    assert any(c.source == "color" for c in candidates[:3])
    assert len(candidates) <= 6


def test_propose_candidates_prefer_motion_puts_all_motion_blobs_first() -> None:
    frame = _fixture_frame()  # 420x330, viewport centre (210, 165)
    motion = [
        Candidate(30, 30, 6.0, "motion"),
        Candidate(150, 120, 6.0, "motion"),
        Candidate(260, 200, 6.0, "motion"),
    ]
    candidates = propose_candidates(
        frame, motion_hits=motion, max_candidates=8, prefer_motion=True
    )

    def nearness(c: Candidate) -> float:
        return c.score / (1.0 + ((c.x - 210) ** 2 + (c.y - 165) ** 2) ** 0.5 / 300.0)

    expected_motion = sorted(motion, key=lambda c: -nearness(c))
    assert candidates[:3] == expected_motion
    assert any(c.source == "color" for c in candidates[3:])
    assert len(candidates) <= 8


def test_hover_scanner_prefer_motion_and_multi_probe_budget() -> None:
    frame = _fixture_frame()
    prev = frame.copy()
    # Three changed blocks -> at least three moving-blob candidates.
    prev[60:95, 50:85] = frame[150:185, 20:55]
    prev[200:235, 160:195] = frame[60:95, 300:335]
    prev[230:265, 260:295] = frame[40:75, 100:135]
    negative = _strip("hover_spider_strip.jpg")
    verifier = HoverVerifier(band=STRIP_BAND)
    mouse = _FakeMouse()
    scanner = HoverScanner(
        mouse=mouse,  # type: ignore[arg-type]
        grab=lambda: negative,
        verifier=verifier,
        max_probes=8,
        max_candidates=12,
    )
    rejected: list[Candidate] = []
    target = scanner.find_target(
        frame,
        prev_frame=prev,
        labels=("goblin",),
        max_probes=3,
        probe_gap=(0.0, 0.0),
        prefer_motion=True,
        on_reject=rejected.append,
    )
    assert target is None
    # Three probes were made (the realistic per-look budget) instead of one
    # or a full sweep, all on motion blobs first, and each failed spot was
    # reported for caching.
    assert scanner.probes == 3
    assert len(rejected) == 3
    # Moving blobs come first; the colour fallback fills the remaining budget.
    assert [c.source for c in rejected[:2]] == ["motion", "motion"]


def test_hover_scanner_priority_candidates_are_probed_first() -> None:
    frame = _fixture_frame()
    prev = frame.copy()
    prev[60:95, 50:85] = frame[150:185, 20:55]
    negative = _strip("hover_spider_strip.jpg")
    verifier = HoverVerifier(band=STRIP_BAND)
    mouse = _FakeMouse()
    scanner = HoverScanner(
        mouse=mouse,  # type: ignore[arg-type]
        grab=lambda: negative,
        verifier=verifier,
        offset=(10, 20),
        max_probes=2,
        max_candidates=10,
    )
    priority = [
        Candidate(120, 150, 20.0, "minimap"),
        Candidate(260, 100, 19.0, "minimap"),
    ]
    rejected: list[Candidate] = []
    target = scanner.find_target(
        frame,
        prev_frame=prev,
        labels=("goblin",),
        max_probes=2,
        probe_gap=(0.0, 0.0),
        prefer_motion=True,
        priority_candidates=priority,
        on_reject=rejected.append,
    )
    assert target is None
    assert scanner.probes == 2
    # Minimap-projected spots are tried before generated candidates.
    assert [(c.x, c.y, c.source) for c in rejected] == [
        (120, 150, "minimap"),
        (260, 100, "minimap"),
    ]
    assert mouse.calls == [(130, 170), (270, 120)]


def test_tree_hover_words_accept_tree_and_oak_but_not_dead_tree() -> None:
    band = (0.0, 5 / 44, 1.0, 32 / 44)
    verifier = HoverVerifier(band=band, word_thresholds={"oak": 0.66, "tree": 0.66})
    oak = cv2.imread(str(FIXTURES / "hover_word_oak.jpg"), cv2.IMREAD_COLOR)
    tree = cv2.imread(str(FIXTURES / "hover_word_tree.jpg"), cv2.IMREAD_COLOR)
    assert oak is not None and tree is not None
    r_oak = verifier.verify(oak, labels=("oak", "tree"))
    assert r_oak.matched and r_oak.label == "oak" and r_oak.score > 0.95
    r_tree = verifier.verify(tree, labels=("oak", "tree"))
    assert r_tree.matched and r_tree.label == "tree" and r_tree.score > 0.95
    # The generic "Chop down" prefix template accepts every species tooltip
    # (Oak, Willow, Maple, Yew, Magic, ...).
    generic = HoverVerifier(band=band, word_thresholds={"chop": 0.66})
    for image in (oak, tree):
        r_chop = generic.verify(image, labels=("chop",))
        assert r_chop.matched and r_chop.label == "chop" and r_chop.score > 0.95
    # "Chop down Dead tree" is close to "Chop down Tree" - the stricter tree
    # threshold must reject it.
    dead = cv2.imread(str(FIXTURES / "hover_dead_tree.jpg"), cv2.IMREAD_COLOR)
    assert dead is not None
    dead_band = (0.0, 8 / 39, 1.0, 27 / 39)
    dead_verifier = HoverVerifier(
        band=dead_band, word_thresholds={"oak": 0.66, "tree": 0.66}
    )
    r_dead = dead_verifier.verify(dead, labels=("oak", "tree"))
    assert not r_dead.matched and r_dead.score < 0.66


def test_hover_scanner_candidate_filter_can_exclude_everything() -> None:
    frame = _fixture_frame()
    positive = _strip("hover_goblin_strip.jpg")
    verifier = HoverVerifier(band=STRIP_BAND)
    mouse = _FakeMouse()
    scanner = HoverScanner(
        mouse=mouse,  # type: ignore[arg-type]
        grab=lambda: positive,
        verifier=verifier,
    )
    target = scanner.find_target(
        frame, labels=("goblin",), candidate_filter=lambda candidates: []
    )
    assert target is None
    assert mouse.calls == []
    assert scanner.probes == 0


def test_hover_scanner_reports_rejected_candidates_and_probe_budget() -> None:
    frame = _fixture_frame()
    negative = _strip("hover_spider_strip.jpg")
    verifier = HoverVerifier(band=STRIP_BAND)
    mouse = _FakeMouse()
    rejected: list[Candidate] = []
    scanner = HoverScanner(
        mouse=mouse,  # type: ignore[arg-type]
        grab=lambda: negative,
        verifier=verifier,
        max_probes=8,
        max_candidates=8,
    )
    target = scanner.find_target(
        frame, labels=("goblin",), max_probes=1, on_reject=rejected.append
    )
    assert target is None
    assert len(rejected) == 1 and rejected[0].source == "color"
    assert len(mouse.calls) == 1  # one hover check per look
