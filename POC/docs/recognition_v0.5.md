# Recognition v0.5 baseline — architecture, data provenance, metrics

Frozen baseline: live read-only goblin recognition preview (checkpointed locally as v0.5).
No new dependencies were introduced for this checkpoint. Model weights and benchmark results
are preserved as-is.

## 1. Architecture

```
grab_client_area (MSS, physical client pixels)
        │  BGR frame 2560×1369 (capture window)
        ▼
backend/app/recognition.py: detect(image)
  1. Preprocess
     - HSV conversion
     - colour-model LUT lookup: per-pixel log-likelihood-ratio code (18×8×8 HSV bins)
       built once from the 13 good reference assets (goblin_0011 / goblin_0014 excluded)
     - texture map: local 5×5 std of grayscale > 8
     - density map: mean of (likelihood > 3.0) * texture over 40×40 window
  2. Proposals (peaks_nms)
     - local maxima of density map, ≥ 0.05, greedy NMS radius 34 px, capped 120
     - filtered by client-relative HUD exclusion mask (sidebar, minimap/orbs, inventory,
       chat box, bottom hotbar)
  3. Patch classification
     - each peak → 64×64 RGB crop (clamped to image bounds)
     - feature vector (2357 dims):
         * 1764-dim HOG (8×8 cells, 9 unsigned bins, 2×2 L2-normalised blocks)
         * 128-bin coarse HSV histogram (8×4×4, sqrt normalised)
         * 7 colour-class spatial maps (8×8 grid): metal, bright, yellow, vivid, brown, green, dark
         * statistics: class fractions, V/S mean/std, metal↔yellow adjacency, LUT likelihood stats
     - linear score s = w·x + b (logistic-regression weights, 2357 + bias)
  4. Verification gates
     - s > 0 (optionally min_confidence)
     - metal-pixel fraction (S<85 & V>95) inside the 64×64 crop ≥ 0.03
     - flat-slab rejection: reject mask components with width ≥ 80, height ≤ 40, area ≥ 400
       (suppresses the hut staircase)
     - centre refinement: 4 mean-shift iterations over the local colour mask (radius 44)
     - duplicate suppression by refined centre distance ≤ 38 px
  5. Box + asset match
     - box = compact mask-component bbox when area ≥ 150, dims ≤ 92 and aspect ≤ 2.4,
       otherwise local mask bbox (radius 46); small boxes expanded to ≥ 44 px
     - asset_id, similarity = best resized-64×64 masked ZNCC over the 13 reference assets
```

Live preview (`POST /api/capture` with `recognize: true`) returns the JPEG frame, detections,
stage timings, cursor position relative to the client area, and the UpText OCR result. The
frontend draws all boxes/labels in SVG inside Vision Studio; the game client is never modified.

## 2. Mathematical meaning of the displayed scores

### `confidence` (detection score)
`confidence = w·x + b`, the raw linear output (logit) of a class-balanced logistic-regression
classifier trained on patch features. It is **not a calibrated probability**. It ranks patches
by similarity to the training foreground vs background distributions. A sigmoid `σ(s)` would
give the model's in-training posterior, but no probability calibration (Platt/isotonic) was
fitted. Threshold 0 corresponds to the classifier decision boundary at 0.5 uncalibrated
posterior.

### `similarity` (asset match score)
For a 64×64 patch `I` (3 channels) and a reference template `T` resized to 64×64 with eroded
binary mask `M`, let `mean_T,c = Σ(T_c·M)/ΣM`, `mean_I,c = mean(I_c)` over the crop, and
`T0_c = (T_c − mean_T,c)·M`, `I0_c = I_c − mean_I,c`. Then

```
similarity = clip( Σ_c Σ_p I0_c(p)·T0_c(p)
                   / sqrt( Σ_c Σ_p I0_c(p)^2·M(p) · Σ_c Σ_p T0_c(p)^2 ), 0, 1 )
```

i.e. masked zero-mean normalised cross-correlation (ZNCC) between the candidate crop and the
closest of the 13 good reference crops. `asset_id` is the argmax template. Range [0,1] (negative
correlations clipped to 0). It measures linear appearance correlation to a single reference
appearance (colour layout + coarse structure), not object-identity probability. Values around
0.1–0.4 were observed for true detections.

### OCR confidence
`confidence` in the UpText result is the mean margin between the best and best-different-label
glyph template correlation; `recognized` requires best correlation > 0.82 and margin > 0.06 for
every glyph and no `?`. It is a template-match separation score, not a probability.

## 3. Data provenance

### Classifier training data (reference/development only)
- 4 reference screenshots (`8be332177e806c714044.png`, `bffccb1db54f7bffefdb.png`,
  `5618b55ab4ff971eb2d.png`, `96c21d98043eb218cfe6.png`) plus the 13 good reference crops
  (`goblin_0001…0015` except `0011`, `0014`) that were captured from them.
- The 4 reference screenshots were scanned with the same colour-density peak proposal
  (120 peaks each = 480 peaks). Peak crops were manually labelled from contact sheets:
  164 positive goblin peaks, 309 negative peaks, 7 uncertain excluded (`ref_peak_labels.json`).
- Negatives include: UI panels/icons/text (XP tracker, minimap, inventory, hotbar, chat),
  trees/bushes/grass, water/rocks/bones/scenery, player/NPC, and goblin-like terrain.
- Training set after augmentation (3 random ±5 px shifts per labelled peak): 1892 samples,
  656 positive / 1236 negative (class-balanced logistic regression).
- Positives from mid-shift augmentation are deliberately jittered so the classifier tolerates
  ±5 px proposal offsets.

### Classifier validation data (parameter-selection set)
- The 4 evaluation screenshots (`9471e595ac73f9098a5e.png`, `29d2c6662c8204304b95.png`,
  `90500b58d23d046c577b.png`, `9877ea668122b0b0980c.png`) with manually reviewed annotations:
  61 goblins (14/18/14/15; one clipped top-edge goblin in shot 3 marked ignore).
- **Did these influence training or parameter selection?** They did **not** contribute pixels or
  labels to classifier weight fitting, and no evaluation screenshot was used in the negative
  training set. However, architecture choices and hand-set parameters were selected while
  inspecting results on these screenshots: density window 40 / threshold 3.0 / texture 8,
  peak radius 34, HUD region proportions, metal fraction 0.03, flat-slab rule, mean-shift
  parameters, box rules, 38 px duplicate radius, and the 44 px minimum box. `ground_truth.json`
  was also corrected once during review (missing shot-4 goblin at 728–776 × 187–221).
  Therefore these four shots are a **validation/development benchmark, not a pristine held-out
  test set**.

### Held-out evaluation data (fresh, captured after the v0.5 implementation freeze)
- `experiments/heldout_v0.5/`: three live captures from the RuneLite client in a new area
  (heldout_01/02/03.png, ~2 s apart, player moved; all captured after the model weights were
  fixed). `heldout_02` and `heldout_03` are unlabelled.
- `heldout_01.png` was manually annotated with 20 visible goblins (plus two top-edge clipped
  partial goblins and a player/NPC explicitly ignored). Annotations were reviewed with zoomed
  crops/numbered boxes (`heldout_v0.5/heldout01_gt_proposal.png`, `ground_truth.json`).
- Nothing in this dataset was used for training or threshold selection.

### OCR atlas
- `backend/app/uptext_atlas.npz`: 7 samples of the saved `"Walk here"` UpText strip (from
  7 screenshots, including 4 validation shots). Glyph atlas covers only `W a l k h e r`
  rendered at this font size; other words/phrases are reported as unrecognized (`—`).
  Saved-sample exact match: 7/7, CER 0, latency ~1–2 ms per frame. This is a feasibility
  prototype, not a general OCR engine.

## 4. Frozen benchmark results

Validation benchmark (4 shots, 61 GT, strict IoU ≥ 0.5, default threshold 0):
Precision 0.474 · Recall 0.738 · F1 0.577 · mean IoU 0.74 · latency median ~205 ms.
Best-F1 operating point at threshold 7.5: P 0.623 · R 0.623 · F1 0.623.

Precision–recall evaluation over confidence thresholds (`experiments/recognition_v0.5.0/pr_curve_results.json`,
plots `pr_curve_validation.png`, `pr_curve_heldout.png`):

| Dataset | GT | AP (IoU≥0.5) | Default P / R / F1 | Best-F1 threshold → P / R / F1 |
|---|---|---|---|---|
| validation (4 shots) | 61 | 0.580 | 0.474 / 0.738 / 0.577 | 7.5 → 0.623 / 0.623 / 0.623 |
| held-out (heldout_01) | 20 | 0.327 | 0.419 / 0.650 / 0.510 | 0.0 → 0.419 / 0.650 / 0.510 |

Held-out failures (at threshold 0, 31 detections: 13 TP / 18 FP / 7 FN):
- FPs: water/fishing spots & ripples, trees/bushes/foliage, house/stair scenery,
  player/NPC (pink/green), and a few truncated top-edge partial objects.
- FNs: overlapping goblin pairs (one box missed/merged), goblins near walls/bridge,
  and small/occluded goblins.
- Mean IoU of matched TPs: 0.81. No duplicate pairs with IoU > 0.3 were found in that frame,
  but duplicate detections can occur when the 38 px centre merge radius separates nearby
  goblins (or two peaks on one goblin).

Hashes (artifact freeze):
- `backend/app/recognition_model.npz` `df66e12941600c37…`
- `backend/app/uptext_atlas.npz` `82ef4d15dc29dd91…`
- `experiments/recognition_v0.5.0/benchmark_results.json` `03a5374a7f1334af…`

## 5. Known limitations

1. Patch classifier cannot separate all static scenery (rocks/foliage/water/fishing spots/player)
   from goblins; precision is low (~0.42–0.47) at default threshold.
2. Raw `confidence` is an uncalibrated logit; `similarity` is a ZNCC appearance score, not a
   probability or unique identity.
3. Duplicate suppression by centre distance can still leave duplicates or merge two nearby
   goblins; no post-box IoU NMS.
4. HUD exclusion uses client-area proportions tuned for the OSRS fixed-resizable layout.
5. Boxes come from colour-mask components; occluded/overlapping goblins get partial boxes.
6. Latency ~200 ms/frame for recognition + ~35 ms capture; ~4 FPS achieved live (target 5 FPS).
7. OCR glyph coverage is limited to `W a l k h e r`; no full UpText ("Attack Goblin") read.

## 6. Recommended next experiments (not implemented in this checkpoint)

1. Retrain/evaluate classifier with richer hard negatives from dev data only (foliage, water
   ripples, fishing spots, players), add colour-constancy/edge features, then re-measure on the
   frozen held-out set.
2. Replace centre-distance dedupe with calibrated box-IoU NMS and test overlapping-goblin recall.
3. Fit a probability calibrator (Platt/isotonic) on validation data; report ECE along with PR.
4. Box regression/template-aligned box estimation to raise IoU and separate overlapping pairs.
5. Expand OCR using an OSRS pixel-font atlas for the full UpText vocabulary and use UpText
   ("Attack Goblin") as a confirmation gate before interacting.
6. Collect more held-out frames (with manual GT) across camera positions and HUD states.

## 7. Commands
- Tests: `uv run --locked pytest -q`
- Lint: `uv run --locked ruff check backend`
- Frontend build: `cd frontend && npm run build`
- Recompute PR curves: `uv run --locked python experiments/recognition_v0.5.0/pr_curves.py`
- Recompute validation benchmark: `uv run --locked python experiments/recognition_v0.5.0/benchmark.py`
