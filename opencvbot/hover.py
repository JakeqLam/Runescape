"""Hover-tooltip verification.

The OSRS client prints the action tooltip for whatever the cursor is over in
the top-left corner of the viewport, e.g.::

    Attack Goblin (level-2) / 2 more options

That line is rendered in the fixed OSRS bitmap font, independent of the
goblin's animation frame, facing, camera angle or lighting.  Matching the
``Goblin`` word from that line is therefore a robust way to confirm that a
candidate point really is a goblin: hover the candidate, capture the strip,
and check the score.

Because the scene is visible behind the text, the comparison uses **masked
zero-mean normalised cross-correlation** over the glyph pixels (plus their
1 px outline) only.  The glyph mask is derived from the template itself:
bright white/yellow fill pixels dilated by one pixel.

Assets live in ``opencvbot/assets/hover`` as ``<label>.png`` (the word crop)
and ``<label>_mask.png`` (optional; derived from ``<label>.png`` if absent).
The bundled ``goblin`` template was captured at 1920x1032 resizable RuneLite
(hover text at ~x=56..106, y=31..50).  Recapture it if you change client
resolution / interface scaling (see ``tools/capture_hover.py``).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

DEFAULT_HOVER_DIR = Path(__file__).resolve().parent / "assets" / "hover"

#: Search band as fractions of the frame (used for cropped test strips when
#: passed explicitly as ``band=``): (x1, y1, x2, y2).
DEFAULT_BAND = (0.0, 0.022, 0.42, 0.060)

#: Default search band in **client pixels** for full frames: (x1, y1, x2, y2).
#: Captured frames are the RuneLite window's client area, so the tooltip is
#: rendered at the very top-left of the canvas (around rows 2-25), not below a
#: title/toolbar strip.  Starting at y=0 keeps cropped-client captures working;
#: the height/width headroom covers high-DPI/stretched interface scales and
#: legacy captures that include a frame header.
DEFAULT_BAND_PX = (0, 0, 840, 84)

#: Masked NCC score needed to accept a match.  With the glyph+shadow mask,
#: live "Attack Goblin" tooltips scored 0.64-0.86 (zoomed-out through default
#: camera) and the clean reference crop 1.00, while other tooltips ("Attack
#: Giant spider", "Walk here", "Chop down Dead tree") and the RuneLite
#: overlays stayed below 0.57.  Hover text is interface UI, so camera zoom
#: does not change it.
DEFAULT_HOVER_THRESHOLD = 0.62

#: Generic white action word for *any* attackable monster: every attackable
#: NPC's tooltip starts with ``Attack <Name> (level-N) ...``.  Matching this
#: word identifies a monster without a per-monster name template.
ATTACK_LABEL = "attack"

#: Picker value for "attack any monster" mode.
ANY_MONSTER = "any attackable monster"

#: Per-word thresholds for bundled words.  Goblin templates are short and
#: common letters, so they need a wider margin to stay clear of other tooltip
#: text (e.g. "Chop down Dead tree" peaks around 0.65 at other scales).
DEFAULT_WORD_THRESHOLDS: dict[str, float] = {ATTACK_LABEL: 0.62, "goblin": 0.70}


#: Horizontal scales tried for every word template.  RuneLite renders the
#: interface text with slightly different letter advances depending on window
#: size / UI scaling (a word can gain or lose 2-4 px over 6 characters), so a
#: single-scale match drops from 1.0 to ~0.5 on another client size.
DEFAULT_H_SCALES: tuple[float, ...] = (1.0, 0.98, 1.04)

#: Uniform interface/display scales tried for every word template (both axes).
#: RuneLite stretches the whole UI under display scaling / stretched mode, so
#: the tooltip glyph height scales too (e.g. 1.4x on a 137% fixed/stretched
#: canvas).  Search a range from small resizable windows to 4K/200% scaling.
DEFAULT_UI_SCALES: tuple[float, ...] = (
    1.00,
    1.05,
    1.10,
    1.15,
    1.20,
    1.25,
    1.30,
    1.35,
    1.40,
    1.45,
    1.50,
    0.95,
    0.90,
    0.85,
    0.80,
    0.75,
    0.70,
    1.55,
    1.60,
    1.70,
    1.80,
    1.90,
    2.00,
    2.15,
)


@dataclass(frozen=True)
class HoverResult:
    """Outcome of checking one frame's hover strip."""

    matched: bool
    score: float
    label: str | None
    location: tuple[int, int] | None  # top-left of the matched word in the frame
    scale: float = 1.0  # horizontal template scale that produced the match
    vertical_scale: float = 1.0  # vertical template scale that produced the match

    @property
    def center(self) -> tuple[int, int] | None:
        if self.location is None or self.label is None:
            return None
        return self.location

    def __bool__(self) -> bool:
        return self.matched


def derive_mask(template_bgr: np.ndarray) -> np.ndarray:
    """Glyph mask (uint8 0/255) from a hover-word crop.

    Selects bright white or yellow text fill pixels plus the dark outline
    pixels directly adjacent to them.  Pixels where the template shows scene
    background around the glyphs are left out, because the scene behind the
    tooltip changes from frame to frame.
    """
    hsv = cv2.cvtColor(template_bgr, cv2.COLOR_BGR2HSV).astype(np.int16)
    hue, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    white = (val >= 185) & (sat <= 95)
    # Coloured tooltip text: yellow names (hue ~20-40) and cyan/teal tree
    # names (hue ~60-130).  The hue windows deliberately avoid the yellow-green
    # grass/olive background hues (~22-40) where yellow overlaps but is dimmer.
    yellow = (hue >= 20) & (hue <= 40) & (sat >= 100) & (val >= 188)
    cyan = (hue >= 60) & (hue <= 130) & (sat >= 140) & (val >= 195)
    fill = (white | yellow | cyan).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    ring = cv2.dilate(fill, kernel, iterations=1)
    shadow = (val <= 95).astype(np.uint8) * 255
    mask = cv2.bitwise_or(fill, cv2.bitwise_and(ring, shadow))
    if int(mask.sum()) == 0:
        raise ValueError("could not derive a glyph mask from the template")
    return mask


def masked_ncc(
    region_gray: np.ndarray,
    template_gray: np.ndarray,
    mask: np.ndarray,
) -> tuple[float, tuple[int, int]]:
    """Sliding masked zero-mean normalised cross-correlation.

    ``region_gray`` and ``template_gray`` are float32 grayscale images; ``mask``
    is a boolean/uint8 array of the same size as the template.  Returns the best
    score and the ``(x, y)`` offset of the matching window inside the region.
    """
    th, tw = template_gray.shape[:2]
    rh, rw = region_gray.shape[:2]
    if rh < th or rw < tw:
        return 0.0, (0, 0)
    m = (mask > 0).astype(np.float32)
    count = float(m.sum())
    if count <= 0:
        return 0.0, (0, 0)

    tpl = np.asarray(template_gray, dtype=np.float32)
    tm = float((tpl * m).sum() / count)
    tz = (tpl - tm) * m
    t_den = float(np.sqrt(np.sum(tz * tz)))
    if t_den <= 1e-6:
        return 0.0, (0, 0)

    # Same masked zero-mean NCC as a direct sliding-window computation, but
    # using OpenCV's C++ template correlation (orders of magnitude faster than
    # materialising every window in numpy):
    #   num(p)  = sum m * I * (T - mean_T)          = correlate(I, tz)
    #   var(p)  = sum m * I^2 - (sum m * I)^2 / M   = correlate(I^2, m) - ...
    region = np.asarray(region_gray, dtype=np.float32)
    numerator = cv2.matchTemplate(region, tz, cv2.TM_CCORR)
    sum_i = cv2.matchTemplate(region, m, cv2.TM_CCORR)
    sum_i2 = cv2.matchTemplate(region * region, m, cv2.TM_CCORR)
    p_var = sum_i2 - (sum_i * sum_i) / count
    p_den = np.sqrt(np.maximum(p_var, 0.0))
    denominator = t_den * p_den
    scores = np.divide(
        numerator,
        denominator,
        out=np.zeros_like(numerator),
        where=denominator > 1e-6,
    )
    iy, ix = np.unravel_index(int(np.argmax(scores)), scores.shape)
    return float(scores[iy, ix]), (int(ix), int(iy))


class HoverVerifier:
    """Match hover-tooltip words in the top-left strip of a frame."""

    def __init__(
        self,
        hover_dir: Path | str = DEFAULT_HOVER_DIR,
        threshold: float = DEFAULT_HOVER_THRESHOLD,
        band: Sequence[float] | None = None,
        word_thresholds: dict[str, float] | None = None,
        band_px: Sequence[int] | None = None,
        h_scales: Sequence[float] | None = None,
        ui_scales: Sequence[float] | None = None,
    ) -> None:
        self.hover_dir = Path(hover_dir)
        if not self.hover_dir.is_dir():
            raise FileNotFoundError(
                f"hover assets directory not found: {self.hover_dir}"
            )
        if band is not None:
            if len(band) != 4:
                raise ValueError("band must be (x1, y1, x2, y2) fractions")
            self.band: tuple[float, float, float, float] | None = tuple(
                float(v) for v in band
            )
            self.band_px: tuple[int, int, int, int] | None = None
        else:
            px = band_px if band_px is not None else DEFAULT_BAND_PX
            if len(px) != 4:
                raise ValueError("band_px must be (x1, y1, x2, y2) pixels")
            self.band = None
            self.band_px = tuple(int(v) for v in px)  # type: ignore[assignment]
        self.threshold = float(threshold)
        self.word_thresholds = {
            k: float(v)
            for k, v in {**DEFAULT_WORD_THRESHOLDS, **(word_thresholds or {})}.items()
        }
        scales = tuple(
            float(s) for s in (h_scales if h_scales is not None else DEFAULT_H_SCALES)
        )
        if not scales or any(s <= 0.2 for s in scales):
            raise ValueError("h_scales must be positive scales above 0.2")
        self.h_scales = scales
        vscales = tuple(
            float(s)
            for s in (ui_scales if ui_scales is not None else DEFAULT_UI_SCALES)
        )
        if not vscales or any(s <= 0.2 for s in vscales):
            raise ValueError("ui_scales must be positive scales above 0.2")
        self.ui_scales = vscales
        # A label can have several renderings: ``<name>.png`` plus variants
        # ``<name>@<tag>.png`` (same word captured at another client size).
        self.words: dict[str, list[tuple[np.ndarray, np.ndarray]]] = {}
        for path in sorted(self.hover_dir.glob("*.png")):
            stem = path.stem
            if stem.startswith("_") or stem.endswith("_mask"):
                continue
            name = stem.partition("@")[0]
            if not name:
                continue
            image = cv2.imread(str(path), cv2.IMREAD_COLOR)
            if image is None:
                raise ValueError(f"could not read hover template: {path}")
            mask_path = self.hover_dir / f"{stem}_mask.png"
            if mask_path.is_file():
                mask = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)
                if mask is None:
                    raise ValueError(f"could not read hover mask: {mask_path}")
                if mask.shape[:2] != image.shape[:2]:
                    raise ValueError(
                        f"hover mask size differs from template: {mask_path}"
                    )
            else:
                mask = derive_mask(image)
            self.words.setdefault(name, []).append((image, mask))
        # Precompute rescaled grayscale templates + masks (uniform UI scales
        # plus small per-axis horizontal variations for font advance).
        self._scaled: dict[
            str, list[tuple[np.ndarray, np.ndarray, float, float, float]]
        ] = {}
        for name, variants in self.words.items():
            entries: list[tuple[np.ndarray, np.ndarray, float, float, float]] = []
            for image, mask in variants:
                entries.extend(self._scaled_entries(image, mask))
            self._scaled[name] = entries

    def _scaled_entries(
        self, image: np.ndarray, mask: np.ndarray
    ) -> list[tuple[np.ndarray, np.ndarray, float, float, float]]:
        """Build the multi-axis scaled grayscale/mask template variants.

        Each entry stores ``(gray, mask, width_scale, height_scale, h_factor)``
        where ``h_factor == 1.0`` marks the coarse uniform-scale pass.
        """
        base_h, base_w = image.shape[:2]
        gray_base = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
        entries: list[tuple[np.ndarray, np.ndarray, float, float, float]] = []
        seen: set[tuple[int, int]] = set()
        for vscale in self.ui_scales:
            height = max(3, round(base_h * vscale))
            for hscale in self.h_scales:
                width = max(3, round(base_w * vscale * hscale))
                key = (width, height)
                if key in seen:
                    continue
                seen.add(key)
                if width == base_w and height == base_h:
                    scaled_gray, scaled_mask = gray_base, mask
                else:
                    scaled_gray = cv2.resize(
                        gray_base, (width, height), interpolation=cv2.INTER_LINEAR
                    )
                    scaled_mask = cv2.resize(
                        mask, (width, height), interpolation=cv2.INTER_NEAREST
                    )
                entries.append(
                    (
                        scaled_gray,
                        scaled_mask,
                        float(width) / float(base_w),
                        float(height) / float(base_h),
                        float(hscale),
                    )
                )
        return entries

    def labels(self) -> list[str]:
        return sorted(self.words)

    def strip_region(self, width: int, height: int) -> tuple[int, int, int, int]:
        """Pixel region ``(x1, y1, x2, y2)`` of the hover strip in a frame."""
        if self.band is not None:
            fx1, fy1, fx2, fy2 = self.band
            x1 = max(0, min(width, round(fx1 * width)))
            y1 = max(0, min(height, round(fy1 * height)))
            x2 = max(x1 + 1, min(width, round(fx2 * width)))
            y2 = max(y1 + 1, min(height, round(fy2 * height)))
            return x1, y1, x2, y2
        px1, py1, px2, py2 = self.band_px or DEFAULT_BAND_PX
        x1 = max(0, min(max(0, width - 1), px1))
        y1 = max(0, min(max(0, height - 1), py1))
        x2 = max(x1 + 1, min(width, px2))
        y2 = max(y1 + 1, min(height, py2))
        return x1, y1, x2, y2

    def verify(
        self,
        frame: np.ndarray,
        labels: Sequence[str] | None = None,
    ) -> HoverResult:
        """Return the best matching hover word in ``frame``'s tooltip strip."""
        if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError("frame must be a BGR numpy array of shape (h, w, 3)")
        if not self.words:
            return HoverResult(False, 0.0, None, None)
        height, width = frame.shape[:2]
        x1, y1, x2, y2 = self.strip_region(width, height)
        region = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY).astype(
            np.float32
        )

        candidates: list[tuple[str, np.ndarray, np.ndarray, float, float, float]] = []
        label_names = tuple(labels) if labels is not None else tuple(self.labels())
        for name in label_names:
            entries = self._scaled.get(name)
            if not entries:
                continue
            for tpl_gray, scaled_mask, scale, vscale, hfactor in entries:
                candidates.append((name, tpl_gray, scaled_mask, scale, vscale, hfactor))
        if not candidates:
            return HoverResult(False, 0.0, None, None)

        def rank(score: float, scale: float, vscale: float) -> float:
            # Prefer the canonical rendering when scores are nearly tied across
            # rounded rescalings (keeps capture/slice coordinates stable).
            canonical = (
                0.01 if abs(vscale - 1.0) <= 1e-6 and abs(scale - 1.0) <= 0.021 else 0.0
            )
            return score + canonical

        def evaluate(
            entries: Sequence[tuple[str, np.ndarray, np.ndarray, float, float, float]],
            current: tuple[float, str | None, tuple[int, int] | None, float, float],
        ) -> tuple[float, str | None, tuple[int, int] | None, float, float]:
            best = current
            best_rank = rank(best[0], best[3], best[4])
            for name, tpl_gray, scaled_mask, scale, vscale, _hf in entries:
                score, (ox, oy) = masked_ncc(region, tpl_gray, scaled_mask)
                ranked = rank(score, scale, vscale)
                if ranked > best_rank:
                    best_rank = ranked
                    best = (score, name, (x1 + ox, y1 + oy), scale, vscale)
            return best

        state: tuple[float, str | None, tuple[int, int] | None, float, float] = (
            -1.0,
            None,
            None,
            1.0,
            1.0,
        )
        if labels is None:
            state = evaluate(candidates, state)
        else:
            # Two-pass search for responsiveness: first the uniform UI scales,
            # then the small horizontal font-advance variations only at the
            # best-scoring vertical scales.
            coarse = [c for c in candidates if abs(c[5] - 1.0) <= 1e-6]
            fine = [c for c in candidates if abs(c[5] - 1.0) > 1e-6]
            per_vscale: dict[float, float] = {}
            best_rank = rank(state[0], state[3], state[4])
            for name, tpl_gray, scaled_mask, scale, vscale, _hf in coarse:
                score, (ox, oy) = masked_ncc(region, tpl_gray, scaled_mask)
                if score > per_vscale.get(vscale, -1.0):
                    per_vscale[vscale] = score
                ranked = rank(score, scale, vscale)
                if ranked > best_rank:
                    best_rank = ranked
                    state = (score, name, (x1 + ox, y1 + oy), scale, vscale)
            top_vscales = {
                v
                for v, _score in sorted(
                    per_vscale.items(), key=lambda item: item[1], reverse=True
                )[:3]
            }
            fine_focus = [c for c in fine if c[4] in top_vscales]
            state = evaluate(fine_focus, state)

        best_score, best_label, best_loc, best_scale, best_vscale = state
        matched = best_score >= 0.0 and best_label is not None
        if best_label is not None:
            needed = self.word_thresholds.get(best_label, self.threshold)
            matched = best_score >= needed
        return HoverResult(
            bool(matched),
            float(best_score),
            best_label,
            best_loc,
            float(best_scale),
            float(best_vscale),
        )

    def save_word(self, name: str, crop_bgr: np.ndarray) -> tuple[Path, Path]:
        """Persist a word template + derived mask into the hover asset folder."""
        if not name or not name.replace("_", "").replace("-", "").isalnum():
            raise ValueError("hover word name must be alphanumeric/_/-")
        self.hover_dir.mkdir(parents=True, exist_ok=True)
        mask = derive_mask(crop_bgr)
        image_path = self.hover_dir / f"{name}.png"
        mask_path = self.hover_dir / f"{name}_mask.png"
        cv2.imwrite(str(image_path), crop_bgr)
        cv2.imwrite(str(mask_path), mask)
        # A fresh capture becomes the canonical rendering; drop old variants.
        for old in self.hover_dir.glob(f"{name}@*.png"):
            if old.name.endswith("_mask.png"):
                continue
            old_mask = self.hover_dir / f"{old.stem}_mask.png"
            old.unlink(missing_ok=True)
            old_mask.unlink(missing_ok=True)
        self.words[name] = [(crop_bgr, mask)]
        self._scaled[name] = self._scaled_entries(crop_bgr, mask)
        return image_path, mask_path


def slice_monster_name(
    frame: np.ndarray, hover_dir: Path | str = DEFAULT_HOVER_DIR
) -> tuple[int, int, int, int] | None:
    """Find the monster name in an ``Attack <Name> (level-N)`` tooltip.

    Locates the generic white ``Attack`` word with the hover verifier and
    returns a full-frame crop box ``(x1, y1, x2, y2)`` around the yellow NPC
    name that follows it (e.g. ``Goblin`` or ``Giant spider``), or ``None``
    when the frame does not show an ``Attack`` tooltip.  Used by
    ``tools/capture_hover.py --auto`` to add a new monster template without
    hand-measuring pixel boxes.
    """
    verifier = HoverVerifier(hover_dir)
    if ATTACK_LABEL not in verifier.words:
        raise FileNotFoundError(
            f"generic {ATTACK_LABEL!r} hover word missing from {Path(hover_dir)}"
        )
    if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
        raise ValueError("frame must be a BGR numpy array of shape (h, w, 3)")
    result = verifier.verify(frame, labels=(ATTACK_LABEL,))
    if not result.matched or result.location is None:
        return None
    ax, ay = result.location
    template, template_mask = verifier.words[ATTACK_LABEL][0]
    th, tw = template.shape[:2]
    mask_rows = np.where((template_mask > 0).any(axis=1))[0]
    height, width = frame.shape[:2]
    gy0 = max(0, ay + round(int(mask_rows.min()) * result.vertical_scale))
    gy1 = min(
        height,
        ay + round((int(mask_rows.max()) + 1) * result.vertical_scale),
    )
    start = ax + max(3, round(tw * result.scale))
    if start >= width or gy1 <= gy0:
        return None
    hsv = cv2.cvtColor(frame[gy0:gy1, :], cv2.COLOR_BGR2HSV).astype(np.int16)
    hue, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    # Yellow NPC names in the fixed OSRS bitmap font sit at hue ~26-33,
    # a bit redder than the green "(level-N)" suffix (~35-39) that follows.
    yellow = ((hue >= 24) & (hue <= 33) & (sat >= 80) & (val >= 180)).astype(
        np.uint8
    ) * 255
    # Keep glyph pixels that have the dark text outline next to them (the
    # tooltip sits on scenery, so colour alone is not enough).
    dark_ring = cv2.dilate((val <= 100).astype(np.uint8), np.ones((3, 3), np.uint8))
    glyphs = (yellow > 0) & (dark_ring > 0)
    columns = [
        col
        for col in range(start, min(width, start + 420))
        if bool(glyphs[:, col].any())
    ]
    if not columns:
        return None
    run = [columns[0]]
    for col in columns[1:]:
        if col - run[-1] > 10:  # > one word space -> name finished
            break
        run.append(col)
    x1 = max(0, run[0] - 3)
    x2 = min(width, run[-1] + 4)
    if x2 - x1 < 4:
        return None
    return x1, ay, x2, min(height, ay + round(th * result.vertical_scale))
