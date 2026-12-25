# Recognition, assets, scores, benchmarking & OCR

Source of truth: `docs/recognition_v0.5.md` (architecture, math, data provenance, leakage
analysis, PR curves, limitations). Frozen artifacts must not change in refactors.

## Assets

- `assets/goblin/` holds original crops, masks, masked PNGs and `manifest.json` for
  `goblin_0001…0015`; good references = 13 (excluded defective masks `goblin_0011`, `goblin_0014`).
- Asset Library UI (`frontend/src/AssetLibrary.tsx`) and `backend/app/assets.py` manage capture/crop/
  GrabCut preview/metadata; keep assets and manifest compatible.

## Recognizer (`backend/app/recognition.py`)

1. Colour-model LUT over quantized HSV (18×8×8) built once from the 13 good assets.
2. `density_map` over textured likelihood pixels; peaks via `peaks_nms` (limit 120, NMS 34 px,
   HUD mask by client-area proportions).
3. 64×64 patch features (HOG 1764 + HSV hist 128 + colour-class spatial maps + stats = 2357) →
   logistic-regression score `w·x + b` (weights `recognition_model.npz`).
4. Gates: metal fraction ≥ 0.03, flat-slab (staircase) rejection, mean-shift centre refine,
   dedupe radius 38 px.
5. Box from compact mask component else local mask; asset match = masked ZNCC on resized 64×64
   patches over 13 templates (similarity clipped [0,1], `asset_id` argmax).
- Constants live at top of module; values frozen. Do not tune against held-out data.
- **Scores:** `confidence` = raw logistic logit (uncalibrated); `similarity` = masked ZNCC.
  See `docs/recognition_v0.5.md` §2 for equations.

## Benchmarks (frozen)

- Validation: 4 evaluation screenshots with reviewed GT (61 goblins). `benchmark.py`,
  `benchmark_results.json` (hash baseline `03a5374a7f1334af…`), `pr_curves.py`,
  `pr_curve_results.json`, `pr_curve_validation.png`, `pr_curve_heldout.png`.
- Held-out: `experiments/heldout_v0.5/heldout_01.png` + `ground_truth.json` (20 goblins), captured
  after baseline freeze; `heldout_02/03` unlabelled. Results: validation P .474/R .738/F1 .577
  (AP .580); held-out P .419/R .650/F1 .510 (AP .327). Known failures: scenery/water/bush/NPC FPs,
  occluded/overlap misses. Don't commit private/generated heavy files.
- Keep frozen model weights (`recognition_model.npz`), OCR atlas (`uptext_atlas.npz`), XP
  template (`xp_template.png`) intact during structural work and verify benchmark hash unchanged.

## OCR UpText (`backend/app/ocr.py`)

- Limited glyph-atlas prototype bootstrapped from saved `"Walk here"` samples (`uptext_atlas.npz`).
  Recognizes only glyphs W, a, l, k, h, e, r at that size; unknown phrases return `""` with
  `recognized=false`; confidence = mean best-vs-second template correlation margin. No external OCR
  dependency. `docs/recognition_v0.5.md` documents limits; full UpText/“Attack Goblin” coverage is
  future work.
