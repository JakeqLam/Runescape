# Phase 3 — Generalization and Experimental Validity Report

**Date:** 2026-12-25 (UTC)  
**Scope:** Phase 3A dataset expansion, Phase 3B baseline generalization, Phase 3C illumination
robustness, Phase 3D knowledge retention and transferable applications.  
**Constraints honored:** Reused the existing harness and knowledge infrastructure; no production or
frozen v0.5 recognizer changes; no live capture/input or gameplay integration; experiments are
offline-only; external sources are CC0/public-domain Wikimedia Commons files with provenance; no new
dependencies; existing user work and concurrent registry entries preserved.

> **Workspace note:** During this work the project contents were moved by an external process into the
> `POC/` subdirectory. Paths in this report are relative to that active project root. All Phase 3
> artifacts and validation were completed there; no files were moved or deleted by this phase.

---

## 1. Executive summary

- **Phase 3A:** Added `color_generalization_v1@1.0.0` (`experiments/fixtures/v2/`, **69 fixtures**:
  10 calibration, 27 development, 32 held-out) covering 10 target colors, 6 geometries, five image
  resolutions/aspect buckets, 22 illumination-tagged fixtures, texture/photo/stop-motion/VFX
  backgrounds, JPEG quality 15–85, partial occlusion, and decoys. Twelve fixtures use **CC0/public-
  domain real photographs or stop-motion stills** as backgrounds (sources documented and hashed in
  `v2/sources/`); masks always label exact synthetic target overlays, not real objects in the source
  photos. The calibration split is structurally isolated: only `metadata.split == "calibration"`
  fixtures are read by tolerance/ratio selection.
- **Phase 3B:** On the expanded set, **LAB remains the strongest generalist overall** (all-fixture
  mean IoU 0.852, threshold-independent pixel AP mean 0.999, worst-fixture AP 0.977) but **the Phase 2
  claim that LAB is clearly the best fixed-threshold metric on every evaluation now requires
  qualification**: on the held-out split, DeltaE has a slightly higher mean fixed-threshold IoU
  (0.806 vs 0.781 for LAB; RGB 0.775), while LAB/LCh have the strongest threshold-independent
  ranking. All seven fixed-tolerance baselines still fail exposure/brightness changes (held-out
  brightness IoU 0.000 for all), and RGB/XYZ/DeltaE also lose ranking quality (worst AP 0.183–0.187)
  where LAB/LCh/HSV/HSL retain AP ≥ 0.976. The Phase 2 "low contrast is non-discriminative" finding
  is **disproven/qualified** on harder low contrast: 5/7 fixed thresholds fail while RGB and DeltaE
  pass. The Phase 2 DeltaE close-decoy advantage is **not reproduced** on the single held-out
  close-decoy fixture.
- **Phase 3C:** Broad illumination normalization was **not a free win**. Most global normalization
  variants reduced held-out fixed-threshold IoU and/or ranking quality: e.g. mean held-out IoU was
  0.781 for raw fixed LAB vs 0.747 gray-world, 0.744 CLAHE-L, 0.575 local illumination, 0.440
  lightness-percentile, 0.431 lightness z-score, and 0.642 chroma-only. The one method that improved
  held-out mean IoU was **gray-world + adaptive border-ratio thresholding** (0.824, 4/32 IoU<0.5 vs
  7/32 for LAB), but its threshold-independent mean AP dropped from 0.998 to 0.961 and worst AP to
  0.093. Gray-world alone improved the illumination-tag subset (mean IoU 0.896 vs 0.739) but hurt
  real-photo, low-contrast, compression and stop-motion categories. Otsu and border adaptivity alone
  did not beat fixed LAB overall. These are useful **negative/comparative results**, not evidence
  that illumination normalization is useless: they show that scene-statistics assumptions and nominal
  target-color mismatch dominate on this diverse offline set.
- **Phase 3D:** Knowledge registry updated with Phase 3 validated findings, refuted/qualified
  hypotheses, negative results, limitations, decision and open questions, preserving all prior
  entries and linking new evidence to the two persisted experiments. Transferable applications are
  identified for stop-motion VFX matte work, general matte analysis, and image-processing pipeline
  diagnostics.
- **Validation:** `color-generalization-v1` and `illumination-robustness-v1` baselines regenerated and
  regression checks passed; new tests and full repository checks passed (see §8).

---

## 2. Phase 3A — Expanded offline fixture set

### 2.1 Location and reproduction

- Fixture set: `experiments/fixtures/v2/` — `color_generalization_v1@1.0.0`
- Generator: `experiments/fixtures/generate_color_generalization_v2.py`
- Manifest: `experiments/fixtures/v2/manifest.json` (SHA-256 for every image and mask)
- External provenance: `experiments/fixtures/v2/sources/sources.json`, `SOURCES.md`
- Reproduce (deterministic seed `20261225`):

```powershell
uv run --locked python experiments/fixtures/generate_color_generalization_v2.py `
  --output experiments/fixtures/v2 --force
uv run --locked python -m experiments.harness validate-fixtures `
  --manifest experiments/fixtures/v2/manifest.json
```

### 2.2 Splits and composition

| Split | Fixtures | Role / rule |
|---|---:|---|
| Calibration | 10 | **Only** split allowed to influence fixed tolerance / adaptive ratio selection. Six target colors, tiny/standard sizes, mild shading, JPEG q70, mild occlusion. |
| Development | 27 | Failure analysis and method design; not used in calibration. |
| Held-out | 32 | Frozen final evaluation; never used for calibration or algorithm selection. Different combination/seed mix of colors, geometries, transforms, real-image backgrounds and resolutions. |

Composition counts:

| Dimension | Coverage |
|---|---|
| Target colors | 10: copper, red, green, blue, yellow, magenta (calibration), plus cyan, violet, orange, teal (held-out/development); 11 fixtures tagged `unseen_color`. |
| Geometries | 6 procedural profiles: ellipses/rects/circles, triangles/bars, scattered dots, irregular polygon, thin bars, rings; 19/14/13/12/9/2 fixtures. |
| Resolution buckets | 3 tiny (96×64), 63 standard (160×96, 320×180, 480×270), 2 large (640×360), 1 portrait (180×320). |
| Illumination / color | 22 tagged `illumination`: brightness add/scale, gamma dark/bright, warm/cool casts, shading gradient (mild/strong), vignette, spotlight, mixed warm→cool spatial lighting, low contrast, saturation up/down. |
| Backgrounds | 28 flat neutral, 11 flat colored, 11 textured noise, 4 gradient, 3 procedural VFX stage, 7 real-photo composites, 5 stop-motion composites. |
| Real / stop-motion sources | 9 CC0/public-domain source files: 6 brick/grass/gravel photographs, 3 stop-motion stills (claymation still, 1925 *Fifty Million Years Ago* frame, stop-motion production photo); 12 composite fixtures total. |
| Compression | 10 JPEG fixtures (q15, q20, q30? — specific qualities 15, 20, 40, 50, 60, 70, 80, 85 across fixtures); 2 strong-compression tagged fixtures. |
| Occlusion | 5 fixtures (~15%, 24%, 30%, 51%, 54% actual visible-target occlusion); masks exclude occluded target pixels. |
| Decoys | 2 close-decoy fixtures (near-hue/saturation/value shifts) plus far decoys in most scenes. |

### 2.3 Source licensing and provenance

Every external source is **CC0 1.0** or **public domain** on Wikimedia Commons; source files, titles,
authors, licenses, page URLs and SHA-256 hashes are in `v2/sources/`. The project remote does not
import network code; sources are local immutable assets. Synthetic target overlays are project-owned.
No upstream GPL/legacy code or assets were copied, and no private captures were used.

**Validity limitation (important):** The real-world and stop-motion files are used as *backgrounds*
with deterministic synthetic target overlays, not as natural-object segmentation masks. Therefore
Phase 3B/C measure robustness to realistic background texture/colour/luminance complexity, not
real-world object-mask segmentation. Content-aware masks for real photographed objects remain future
work.

---

## 3. Phase 3B — Baseline generalization across the expanded set

### 3.1 Protocol

- Seven clean-room Phase 2 metrics (`rgb`, `hsv`, `hsl`, `xyz`, `lab`, `lch`, `deltae`) were reused
  unchanged from `experiments/color_distance_v1/color_math.py`.
- **Calibration-only selection:** one global 0–100 tolerance per metric maximized macro mask IoU over
  the 10 calibration fixtures (equal weight per fixture; plateau midpoint for margin), then applied
  unchanged to development and held-out fixtures. No evaluation pixel/mask contributed.
- Experiment artifacts: `experiments/color_generalization_v1/`
  - `results/latest.json`, `results/baseline.json` (regression **passed**)
  - `results/analysis.json` and `results/analysis_report.md` (distributions, splits, categories,
    worst fixtures, timing, oracle threshold IoU).

Selected tolerances (calibration macro IoU / minimum fixture IoU):

| Metric | Tolerance | Cal macro IoU | Cal min IoU |
|---|---:|---:|---:|
| RGB | 12.50 | 1.000 | 0.998 |
| HSV | 11.50 | 0.996 | 0.960 |
| HSL | 8.75 | 0.995 | 0.948 |
| XYZ | 5.50 | 0.999 | 0.993 |
| LAB | 8.75 | 0.997 | 0.969 |
| LCh | 10.50 | 0.996 | 0.964 |
| DeltaE | 11.25 | 0.999 | 0.989 |

### 3.2 Overall and held-out accuracy distributions / worst cases

All-split distribution (69 fixtures) and held-out (32 fixtures); `min` is the worst fixture:

| Metric | All mean IoU | All med IoU | All p10 IoU | All min IoU | All median AP | All min AP | Held-out mean IoU | Held-out med IoU | Held-out min IoU | Held-out mean AP | Held-out min AP | Median ms / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `lab_pct` | **0.852** | 1.000 | 0.147 | 0.000 | 1.000 | **0.977** | 0.781 | 0.979 | 0.000 | **0.998** | **0.977** | 13.08 / 32.76 |
| `rgb_pct` | 0.838 | 1.000 | 0.220 | 0.000 | 1.000 | 0.183 | 0.775 | 0.964 | 0.000 | 0.967 | 0.187 | **2.99 / 7.17** |
| `deltae_pct` | 0.833 | 0.994 | 0.332 | 0.000 | 1.000 | 0.187 | **0.806** | 0.980 | 0.000 | 0.972 | 0.187 | 12.76 / 33.65 |
| `lch_pct` | 0.816 | 0.996 | 0.140 | 0.000 | 1.000 | 0.976 | 0.727 | 0.978 | 0.000 | 0.998 | 0.976 | 13.22 / 35.56 |
| `hsv_pct` | 0.799 | 0.999 | 0.000 | 0.000 | 1.000 | 0.267 | 0.756 | 0.972 | 0.000 | 0.975 | 0.267 | 4.39 / 12.63 |
| `hsl_pct` | 0.707 | 0.986 | 0.000 | 0.000 | 1.000 | 0.198 | 0.623 | 0.934 | 0.000 | 0.958 | 0.198 | 3.60 / 12.06 |
| `xyz_pct` | 0.673 | 0.934 | 0.000 | 0.000 | 1.000 | 0.183 | 0.551 | 0.717 | 0.000 | 0.945 | 0.183 | 12.90 / 33.55 |

Calibration split itself: all metrics had mean IoU 0.995–1.000 (min fixture IoU 0.948–0.998), so the
calibration fixtures are easy/fit by construction; development/held-out tails are the meaningful
generalization test.

Key distribution observations:

1. **Median performance is high, but worst-case tail is severe.** Every metric has at least one
   held-out fixture with IoU 0.000 (brightness, low contrast, desaturation, or cast/photo cases).
   LAB/LCh have the highest worst-case threshold-independent AP (0.977/0.976) because their ranking
   still separates target from background on many illumination failures even when the fixed tolerance
   yields an empty mask.
2. **MAP not calibrated probability:** `average_precision` is pixel ranking AP, not object-level AP;
   numbers near 1.0 only mean target pixels tend to have higher score than background pixels.
3. **Threshold gap:** median `oracle_iou - fixed_iou` is ~0.000–0.006 for RGB/HSV/HSL/LAB/LCh/DeltaE,
   ς0.037 for XYZ. The dominant failure is heavy-tailed threshold drift on specific illumination/
   saturation cases, not general ranking failure for LAB/LCh.
4. **Compute:** RGB is clearly fastest (median ~2.99 ms, p95 7.17 ms); HSV/HSL ~3.6–4.4 ms;
   XYZ/LAB/LCh/DeltaE ~12.8–13.2 ms median (p95 ~32.8–35.6 ms). Timings include Python/NumPy
   conversions and are local/environment-dependent.

### 3.3 Failure categories (held-out split, mean IoU / mean AP)

| Category | n | RGB | HSV | HSL | XYZ | LAB | LCh | DeltaE |
|---|---:|---|---|---|---|---|---|---|
| Brightness (`bright`/`dark`) | 2 | 0.000 / 0.56 | 0.000 / 1.00 | 0.000 / 1.00 | 0.000 / 0.56 | 0.000 / 1.00 | 0.000 / 1.00 | 0.000 / 0.59 |
| Color temperature (casts) | 2 | 1.000 / 1.00 | 0.967 / 1.00 | 0.000 / 1.00 | 0.000 / 0.79 | 0.989 / 0.99 | 0.987 / 0.99 | 0.851 / 1.00 |
| Low contrast | 1 | 1.000 / 1.00 | 0.000 / 1.00 | 0.000 / 1.00 | 0.000 / 1.00 | 0.000 / 1.00 | 0.000 / 1.00 | 1.000 / 1.00 |
| Saturation change | 3 | 0.333 / 0.99 | 0.333 / 0.99 | 0.000 / 0.99 | 0.333 / 1.00 | 0.333 / 0.99 | 0.333 / 0.99 | 0.989 / 1.00 |
| JPEG compression | 6 | 0.921 / 1.00 | 0.937 / 1.00 | 0.922 / 0.99 | 0.743 / 0.99 | 0.939 / 1.00 | 0.778 / 1.00 | 0.807 / 0.99 |
| Strong compression (q15) | 1 | 0.918 / 1.00 | 0.903 / 0.99 | 0.882 / 0.99 | 0.648 / 0.99 | 0.858 / 0.99 | 0.860 / 0.99 | 0.948 / 1.00 |
| Occlusion | 2 | 1.000 / 1.00 | 0.994 / 1.00 | 0.990 / 1.00 | 1.000 / 1.00 | 0.999 / 1.00 | 0.993 / 1.00 | 1.000 / 1.00 |
| Real-photo background | 4 | 0.579 / 0.96 | 0.593 / 0.81 | 0.299 / 0.68 | 0.192 / 0.84 | **0.809 / 1.00** | 0.463 / 0.99 | 0.443 / 0.98 |
| Stop-motion background | 3 | 0.487 / 0.99 | 0.444 / 0.99 | 0.438 / 0.99 | 0.527 / 0.99 | 0.448 / 0.99 | 0.347 / 0.99 | **0.689 / 0.99** |
| Synthetic VFX stage | 2 | 0.953 / 1.00 | 0.972 / 1.00 | 0.969 / 1.00 | 0.841 / 0.99 | 0.971 / 1.00 | 0.973 / 1.00 | 0.967 / 1.00 |
| Tiny resolution | 1 | 1.000 / 1.00 | 1.000 / 1.00 | 1.000 / 1.00 | 1.000 / 1.00 | 1.000 / 1.00 | 1.000 / 1.00 | 1.000 / 1.00 |
| Large resolution | 1 | 0.975 / 1.00 | 0.992 / 1.00 | 0.994 / 1.00 | 0.934 / 1.00 | 0.980 / 1.00 | 0.981 / 1.00 | 0.994 / 1.00 |
| Close decoys | 1 | 0.759 / 1.00 | 0.759 / 1.00 | 0.759 / 1.00 | 0.724 / 1.00 | 0.759 / 1.00 | 0.759 / 1.00 | 0.759 / 1.00 |

Additional worst held-out fixtures per metric (full list in `analysis_report.md`):

- LAB/LCh worst: `heldout_yellow_stopmotion_production` (desaturation; IoU 0), `heldout_blue_bright`,
  `heldout_copper_dark`, `heldout_blue_lowcontrast` (IoU 0; AP 0.98–1.00).
- RGB worst: `heldout_blue_bright` (IoU 0, AP 0.19), `heldout_copper_dark`,
  `heldout_yellow_stopmotion_production` (IoU 0).
- DeltaE worst: `heldout_blue_bright` (IoU 0, AP 0.19), `heldout_copper_photo_grass` (IoU 0.29),
  `heldout_yellow_photo_brick` (IoU 0.34), `heldout_copper_dark` (IoU 0, AP 1.00).
- HSL/XYZ worst: `heldout_yellow_photo_brick` / `heldout_blue_photo_gravel` casts and
  `heldout_blue_bright` (IoU 0).

### 3.4 What Phase 2 findings remain valid, need qualification, or are disproven

| Phase 2 finding | Phase 3 status | Evidence / qualification |
|---|---|---|
| LAB is strongest generalist on original synthetic set | **Supported with qualification** | All-split mean IoU 0.852, median 1.000, best/worst AP (0.999 mean, 0.977 worst) and best threshold-independent robustness; but held-out mean fixed IoU is 0.781 vs DeltaE 0.806 (difference ~0.025, n=32) and RGB 0.775. Claiming LAB is universally best by fixed-threshold IoU is **not** supported. |
| RGB is fastest | **Remains valid** | Median 2.99 ms / p95 7.17 ms vs 3.6–13.2 ms median for others (same local runtime); 4.4–6.7× faster than LAB/LCh/DeltaE. |
| Fixed tolerance transfer fails across brightness; AP can stay ~1 while IoU ~0 | **Confirmed and extended** | Held-out brightness: all 7 metrics IoU 0; LAB/LCh/HSV/HSL AP 1.00, RGB/XYZ/DeltaE AP 0.56–0.59. Phase 2's 6/7 failure count becomes 7/7 on expanded held-out set. |
| Clean calibration margin predicts robustness | **Not directly re-tested** | Phase 3 used multi-fixture macro-IoU calibration, not a single clean-fixture margin; previous single-fixture observation stands but cannot be generalized from this experiment. |
| Low contrast is non-discriminative/all metrics pass | **Disproven/qualified** | Held-out low-contrast fixture: RGB and DeltaE IoU 1.000; HSV/HSL/LAB/LCh/XYZ IoU 0.000 (all AP 1.00). Low contrast now exposes threshold/usability failure for 5/7 metrics. |
| DeltaE is especially precise on close decoys (and not a general replacement for LAB) | **Qualification / close-decoy claim not reproduced** | Held-out close-decoy fixture n=1: all metrics IoU ~0.759 (XYZ 0.724), AP 1.00; no DeltaE advantage observed. On expanded held-out DeltaE has highest mean fixed IoU (0.806) but lower mean AP (0.972) and worst AP (0.187) than LAB/LCh; "DeltaE general replacement" remains unsupported by ranking/worst-case, while fixed-IoU ordering is fixture-composition dependent. |
| Pixel AP can hide fixed-threshold usability | **Confirmed strongly** | Brightness, low contrast, and desaturation cases show AP 0.98–1.00 with IoU 0 or AP 0.59 with IoU 0; high AP is necessary but not sufficient. |
| Occlusion/partial visibility was untested in Phase 2 | **New result** | Visible-target masks under 15–54% occlusion remain high IoU (0.99–1.00); this benchmark measures visible-pixel segmentation, not amodal completion or object recognition. |

---

## 4. Phase 3C — Illumination normalization and adaptive segmentation

### 4.1 Methods evaluated

Experiment artifacts: `experiments/illumination_robustness_v1/`
(`results/latest.json`, `results/baseline.json`, `results/analysis.json`,
`results/analysis_report.md`; regression **passed**). All fixed tolerances/ratios used only the 10
calibration fixtures; Otsu used no labels. Twenty-three algorithms were evaluated:

- **Raw fixed baselines (7):** Phase 2 RGB, HSV, HSL, XYZ, LAB, LCh, DeltaE with calibration-split
  tolerance.
- **Normalization + fixed tolerance (10):** LAB distance after:
  - `gray_world` (per-channel means equalized, preserving mean luminance),
  - `shades_of_gray` (p=6 Minkowski),
  - `lab_l_percentile` (2–98% LAB lightness stretch; a/b unchanged),
  - `lab_l_std` (LAB lightness z-standardization; a/b unchanged),
  - `clahe_l` (CLAHE on LAB L only, clip 2.0, 8×8),
  - `local_illum` (Gaussian low-frequency illumination flattening, sigma=0.12·min(H,W), preserve
    global channel means),
  - `gray_world_l_percentile` / `gray_world_l_std` / `gray_world_local_illum` combinations,
  - `lab_chroma_only_fixed` (LAB a/b only, L multiplier 0).
- **Adaptive segmentation (6):**
  - per-image Otsu on raw LAB, gray-world LAB, gray-world + L-percentile LAB, gray-world + L-std LAB;
  - calibrated border-ratio threshold (`ratio × median border LAB distance`) on raw LAB and
    gray-world LAB.

### 4.2 Selected calibration values

| Method | Selected parameter | Cal macro IoU | Cal min IoU |
|---|---:|---:|---:|
| `lab_pct` | tolerance 8.75 | 0.997 | 0.969 |
| `rgb_pct` | 12.50 | 1.000 | 0.998 |
| `lch_pct` | 10.50 | 0.996 | 0.964 |
| `deltae_pct` | 11.25 | 0.999 | 0.989 |
| `lab_grayworld_fixed` | 14.75 | 0.978 | 0.778 |
| `lab_shades_gray_fixed` | 21.00 | 0.948 | 0.478 |
| `lab_l_percentile_fixed` | 20.50 | 0.732 | 0.000 |
| `lab_l_std_fixed` | 16.00 | 0.665 | 0.000 |
| `lab_clahe_l_fixed` | 8.75 | 0.986 | 0.858 |
| `lab_local_illum_fixed` | 15.00 | 0.829 | 0.550 |
| `lab_grayworld_l_fixed` | 20.00 | 0.628 | 0.000 |
| `lab_grayworld_l_std_fixed` | 21.75 | 0.512 | 0.086 |
| `lab_grayworld_local_fixed` | 19.25 | 0.621 | 0.105 |
| `lab_chroma_only_fixed` | 6.00 | 0.991 | 0.907 |
| `lab_border_adaptive` | ratio 0.40 | 0.997 | 0.967 |
| `lab_grayworld_border_adaptive` | ratio 0.65 | 0.980 | 0.797 |

### 4.3 Threshold-dependent and threshold-independent results

Selected rows; full 23-algorithm table is in `results/analysis_report.md` and `analysis.json`.
`IoU` / `AP` are means over all 69 fixtures or the held-out 32; `Oracle` is median best threshold
IoU on the score map; `Gap` is median `oracle_iou − fixed_iou`; `Fail` is held-out count of
IoU<0.5 / AP<0.5 out of 32.

| Method | All mean IoU | Held-out mean IoU | Held-out med IoU | Held-out min IoU | Held-out mean AP | Held-out min AP | Held-out Fail IoU<.5 / AP<.5 | Oracle med | Gap med | Median ms / p95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `lab_pct` (raw baseline) | 0.852 | 0.781 | 0.979 | 0.000 | 0.998 | 0.977 | 7 / 0 | 1.000 | 0.012 | 10.48 / 25.61 |
| `rgb_pct` | 0.838 | 0.775 | 0.964 | 0.000 | 0.967 | 0.187 | 6 / 1 | 1.000 | 0.020 | 2.41 / 5.58 |
| `lch_pct` | 0.816 | 0.727 | 0.978 | 0.000 | 0.998 | 0.976 | 9 / 0 | 1.000 | 0.013 | 10.87 / 27.71 |
| `deltae_pct` | 0.833 | 0.806 | 0.980 | 0.000 | 0.972 | 0.187 | 6 / 1 | 1.000 | 0.006 | 10.30 / 27.62 |
| `lab_grayworld_fixed` | 0.772 | 0.747 | 0.935 | 0.000 | 0.961 | 0.093 | 6 / 1 | 1.000 | 0.030 | 11.43 / 28.37 |
| `lab_shades_gray_fixed` | 0.658 | 0.625 | 0.731 | 0.075 | 0.985 | 0.810 | 14 / 0 | 1.000 | 0.260 | 12.73 / 31.08 |
| `lab_l_percentile_fixed` | 0.547 | 0.440 | 0.292 | 0.000 | 0.795 | 0.078 | 21 / 7 | 0.970 | 0.216 | 11.67 / 27.72 |
| `lab_l_std_fixed` | 0.465 | 0.431 | 0.248 | 0.000 | 0.721 | 0.077 | 21 / 10 | 0.977 | 0.081 | 11.40 / 27.19 |
| `lab_clahe_l_fixed` | 0.810 | 0.744 | 0.934 | 0.000 | 0.988 | 0.794 | 7 / 0 | 1.000 | 0.016 | 11.50 / 27.04 |
| `lab_local_illum_fixed` | 0.592 | 0.575 | 0.468 | 0.143 | 0.928 | 0.502 | 17 / 0 | 0.910 | 0.229 | 15.41 / 48.15 |
| `lab_grayworld_l_fixed` | 0.556 | 0.545 | 0.555 | 0.000 | 0.825 | 0.078 | 14 / 7 | 0.998 | 0.139 | 12.42 / 29.36 |
| `lab_grayworld_l_std_fixed` | 0.393 | 0.355 | 0.198 | 0.000 | 0.756 | 0.076 | 23 / 9 | 1.000 | 0.393 | 12.21 / 30.90 |
| `lab_grayworld_local_fixed` | 0.442 | 0.430 | 0.383 | 0.011 | 0.877 | 0.092 | 21 / 2 | 0.896 | 0.340 | 16.32 / 51.24 |
| `lab_chroma_only_fixed` | 0.740 | 0.642 | 0.890 | 0.000 | 0.994 | 0.929 | 10 / 0 | 1.000 | 0.051 | 10.46 / 25.27 |
| `lab_otsu` | 0.778 | 0.724 | 0.927 | 0.000 | 0.998 | 0.977 | 8 / 0 | 1.000 | 0.029 | 10.61 / 25.87 |
| `lab_grayworld_otsu` | 0.524 | 0.551 | 0.622 | 0.000 | 0.961 | 0.093 | 16 / 1 | 1.000 | 0.158 | 11.58 / 28.46 |
| `lab_grayworld_l_otsu` | 0.485 | 0.450 | 0.344 | 0.000 | 0.825 | 0.078 | 19 / 7 | 1.000 | 0.181 | 12.72 / 30.28 |
| `lab_grayworld_l_std_otsu` | 0.389 | 0.434 | 0.318 | 0.000 | 0.756 | 0.076 | 21 / 9 | 1.000 | 0.088 | 12.29 / 30.58 |
| `lab_border_adaptive` | 0.844 | 0.763 | 0.989 | 0.000 | 0.998 | 0.977 | 7 / 0 | 1.000 | 0.003 | 10.62 / 25.81 |
| `lab_grayworld_border_adaptive` | 0.841 | **0.824** | 0.991 | 0.000 | 0.961 | 0.093 | **4 / 1** | 1.000 | 0.003 | 11.50 / 28.03 |

Interpretation of threshold-dependent vs threshold-independent signals:

- **Threshold-independent:** raw LAB/LCh keep high pixel AP (mean 0.998, worst 0.976–0.977) across
  nearly all fixtures; normalized-lightness variants drop AP to 0.72–0.83 because scene-dependent
  scaling changes target ranking. Oracle IoU median is 1.000 for most methods, meaning the score maps
  often rank pixels well; the fixed/selected threshold is the main failure point (`threshold_gap`
  rises to 0.16–0.39 for destabilizing normalizations).
- **Threshold-dependent:** raw LAB fixed 0.781 held-out mean IoU; gray-world fixed 0.747; CLAHE-L
  0.744; Otsu 0.724; border-adaptive raw 0.763; only gray-world + adaptive border exceeds LAB at
  0.824 (+0.043) with fewer catastrophic IoU failures (4 vs 7), but it has lower AP (0.961 vs 0.998)
  and worse worst-case AP (0.093). With n=32, this is a modest, method-specific trade-off, not a
  general solution.

### 4.4 Category behavior and negative results

- **Brightness (`bright`/`dark`, n=2 held-out):** fixed raw LAB 0 IoU; `lab_shades_gray_fixed`
  reaches 0.982 (likely because p=6 normalization shifted the calibration tolerance/response to
  cover exposure), gray-world fixed/chroma-only/gray-world+L ≈ 0.50; gray-world + adaptive border
  still 0.000. Small n=2 makes this hypothesis-generating, not conclusive.
- **Illumination-tag subset (n=12 held-out):** gray-world fixed improves mean IoU to 0.896 vs 0.739
  for raw LAB; gray-world + border adaptive 0.820; shades-of-gray 0.774; CLAHE-L 0.735; local
  illumination 0.667; Otsu 0.553. However, gray-world **degrades real-photo backgrounds** (0.682 vs
  0.809 LAB), synthetic VFX (0.841 vs 0.971), compression (0.696 vs 0.939), and low contrast (0.808
  vs 0.000 for LAB, but RGB/DeltaE already achieve 1.0). Global color-constancy assumptions are
  violated by strongly coloured/textured backgrounds and non-neutral scenes.
- **Color casts (`warm_cast`/`cool_cast`, n=2):** raw LAB/LCh/HSV/RGB already achieve ~0.9–1.0 IoU;
  gray-world does not improve held-out cast mean (still ~1.0 on some), and HSL/XYZ still fail; cast
  severity is often within the calibrated tolerance.
- **Compression (n=6):** raw LAB 0.939, RGB 0.921, Otsu 0.925, border adaptive 0.952; normalization
  generally hurts (gray-world 0.696, lightness normalizations 0.20–0.41) because compression noise
  interacts with scene-statistics estimates.
- **Occlusion (n=2):** all color-distance methods remain ~0.99–1.0 (visible-target masks); this is
  not an amodal/object-completion benchmark.
- **Stop-motion (n=3) and real-photo backgrounds (n=4):** raw LAB best on real photos (0.809),
  DeltaE best on stop-motion (0.689); gray-world + adaptive border reaches 0.912 on stop-motion
  n=3 but only 0.748 on real photos, again with lower worse-case AP.
- **Computational cost:** normalization adds modest cost (median 10.5–16.3 ms; p95 up to 51 ms for
  local illumination) relative to raw RGB 2.4 ms and raw LAB 10.5 ms. Local illumination's extra
  Gaussian blur and percentile/CLAHE transforms add latency without improving overall accuracy.

**Overall Phase 3C conclusion:** On this expanded offline benchmark, no single general-purpose
normalization/adaptive method dominates fixed raw LAB across both threshold-dependent and
threshold-independent metrics. Gray-world + adaptive border and gray-world fixed show targeted
category gains (illumination/brightness) but pay in ranking quality/other backgrounds; lightness
percentile/z-score and local illumination are clear negative results. The experiment reinforces that
calibration/threshold selection and scene assumptions—not just color-space choice—drive robustness.

---

## 5. Phase 3D — Knowledge retention and transferable applications

### 5.1 Knowledge registry updates

`experiments/knowledge/knowledge.json` was updated **without deleting or silently overwriting**
existing Phase 2 / ENV-001 entries (including concurrent RuneLite-auth entries `RF-013`, `ADR-009`,
`LIM-010`, `RF-014`). New records are linked to persisted experiments
`color-generalization-v1` and `illumination-robustness-v1` and explicitly reference the Phase 2
findings they support, qualify or contradict:

- `VAL-007` — LAB remains best all-fixture/threshold-independent generalist but not universally best
  held-out fixed-threshold mean (qualifies `VAL-001`/`HYP-001`).
- `VAL-008` — Fixed-tolerance brightness failure extends to all 7 metrics on held-out data;
  threshold-independent AP splits illumination ranking from threshold usability (confirms
  `VAL-002`/`FAIL-001`, qualifies `VAL-003`).
- `VAL-009` — Harder low contrast and saturation shifts expose fixed-threshold failures for 5/7
  metrics; low-contrast simplicity from Phase 2 is disproven as a general claim.
- `VAL-010` — DeltaE close-decoy advantage not reproduced; DeltaE leads held-out mean fixed IoU but
  not ranking/worst-case AP (qualifies `VAL-004`/`HYP-002`/`HYP-003`).
- `VAL-011` — Real-photo/stop-motion composite backgrounds expose background-dependent metric
  ordering; small category samples require caution.
- `VAL-012` — General-purpose illumination normalization/adaptive segmentation trade-off: only
  gray-world + border-ratio gains held-out mean IoU (+0.043) with fewer IoU<0.5 failures, while AP
  drops; gray-world improves illumination-tag IoU but hurts other categories.
- `HYP-006` — "Global per-image normalization reliably restores fixed-threshold robustness across
  targets/backgrounds" is `refuted`/`inconclusive` (we will mark `refuted` for universal claim with
  limitations).
- `HYP-007` — "LAB superiority holds on held-out fixed-threshold IoU across new colors/backgrounds"
  is `inconclusive`/qualified.
- `FAIL-004` — Blind lightness percentile/std or local illumination normalization degrades held-out
  ranking and threshold transfer (recorded with experiment refs).
- `FAIL-005` — Treating occlusion masks as object-completion/recognition robustness or low-contrast
  fixture as universally non-discriminative is insufficient/negative (maybe combine into LIM).
- `LIM-011`, `LIM-012` — Real-image backgrounds use synthetic target overlays; category sizes
  (n=1–4) and single fixture set/split limit external validity; composite/stop-motion/real-photo
  results are not natural-object segmentation.
- `ADR-010` — Split-disciplined calibration policy and paired threshold-dependent/threshold-
  independent + oracle reporting for Phase 3 experiments.
- `Q-013`–`Q-016` — Next questions: per-color/per-material calibration transfer, adaptive
  calibration/threshold estimation with uncertainty, natural-object/real-photo masks, temporal
  illumination/sequence robustness, and background-aware normalization.

(Exact registry entry text/numbers are in `experiments/knowledge/knowledge.json` and generated
`REPORT.md`.)

### 5.2 Transferable applications

- **Stop-motion VFX / practical miniature compositing:** The fixture study shows that neutral
  grey-world/lightness normalization can improve brightness-related segmentation but can hurt
  saturated/colored sets and textured miniatures; for matte/VFX work, prefer per-scene calibration
  and chroma-/material-aware features rather than blind global white balance. The public-domain
  stop-motion frames also demonstrate that textured puppet/miniature backgrounds produce
  metric-dependent IoU ordering (DeltaE/adaptive border favored in this small sample) and should be
  included in any matte-extraction benchmark.
- **Matte analysis / segmentation QA:** Oracle-vs-fixed threshold gap, pixel AP vs mask IoU, and
  failure-category breakdown are directly reusable for matte extraction/review: report both ranking
  metrics and threshold-dependent masks, inspect worst-case tails, and never infer threshold
  usability from AP alone. Interval/plateau-midpoint calibration and adaptive border-ratio thresholds
  are simple diagnostic tools when a background border/plate is available.
- **General image processing:** The study confirms color-space choice is task-dependent:
  LAB/LCh for general illumination/ranking robustness, DeltaE/HSL can be sensitive to threshold
  calibration and background composition, RGB/HSV/HSL are faster, and chroma-only features trade
  illumination invariance for contrast/saturation loss. Scene-statistic normalization must be
  validated per domain; test low contrast, saturation, compression and textured backgrounds
  explicitly rather than assuming synthetic color-patch behavior transfers.

---

## 6. Limitations and validity threats

1. **Synthetic target overlays, not natural objects:** 57/69 fixtures are fully synthetic; 12 use
   real/stop-motion backgrounds with synthetic target overlays. No real photographed object masks
   exist yet, so real-world object segmentation/generalization remains unproven.
2. **Small per-category samples and one fixture set:** held-out n=32 overall; category counts are often
   1–4 (e.g., brightness n=2, stop-motion n=3, real-photo n=4, close-decoys n=1). Differences of a few
   points are within sampling variability; no confidence intervals were computed and results should
   not be over-generalized.
3. **Calibration set is easy/heterogeneous:** calibration fixtures achieved ~0.995–1.000 mean IoU
   after selection; one global tolerance across six colors/conditions is harsher than per-color
   calibration and can make fixed-threshold results look worse than a per-target-color system would.
   This is intentional for testing transfer, but is a limitation for practical deployment claims.
4. **Metric definitions are pixel-mask metrics:** IoU/AP do not measure object-level detection,
   topology, component shape or semantic identity; occlusion excludes occluded target pixels so it
   does not test amodal completion.
5. **Timing is local and includes Python/NumPy/OpenCV overhead;** absolute ms values vary with
   machine/load and are not production latency guarantees.
6. **External images are backgrounds:** sources are CC0/public-domain and documented, but the
   real/stop-motion frames were resized/thumbnailed and composited; no claim is made about source
   scene content or target-object rights beyond the documented licenses.
7. **No upstream runtime parity:** clean-room formulas and normalization methods were not validated
   against Simba/SRL-T/WaspLib binaries; held-out fixtures were not used for calibration or algorithm
   selection, but the experiment author saw development results when designing Phase 3C methods.
8. **Workspace move:** the project contents were relocated to `POC/` by an external process during
   this phase; validation was run in that active root. No external move was initiated by this work.

---

## 7. Negative results preserved

- Fixed clean/multi-fixture tolerances still fail exposure/brightness (all 7) and harder low contrast
  (5/7) while AP can remain near 1.0.
- Blind global illumination normalization is not a general win: gray-world, shades-of-gray,
  lightness percentile/z-score, CLAHE and local illumination each hurt at least one major category
  and most reduced held-out mean IoU/AP; gray-world + adaptive border's modest IoU gain came with an
  AP/worst-case penalty.
- The Phase 2 DeltaE close-decoy advantage did not replicate on the single held-out close-decoy
  fixture.
- Phase 2 "low contrast is non-discriminative" did not generalize to a stronger low-contrast
  condition.
- Real-photo/stop-motion backgrounds produced low IoU for several metrics despite high AP on some
  (e.g., LAB stop-motion IoU 0.448, AP 0.992), illustrating threshold/background mismatch.

---

## 8. Reproduce and verify

```powershell
# validate fixture set and experiment runs
uv run --locked python -m experiments.harness validate-fixtures `
  --manifest experiments/fixtures/v2/manifest.json

uv run --locked python -m experiments.harness run `
  --config experiments/color_generalization_v1/config.json --no-diagnostics
uv run --locked python experiments/color_generalization_v1/analysis.py --config ...  # via -m below
uv run --locked python -m experiments.color_generalization_v1.analysis `
  --config experiments/color_generalization_v1/config.json `
  --json experiments/color_generalization_v1/results/analysis.json `
  --report experiments/color_generalization_v1/results/analysis_report.md

uv run --locked python -m experiments.harness run `
  --config experiments/illumination_robustness_v1/config.json --no-diagnostics
uv run --locked python -m experiments.color_generalization_v1.analysis `
  --config experiments/illumination_robustness_v1/config.json `
  --json experiments/illumination_robustness_v1/results/analysis.json `
  --report experiments/illumination_robustness_v1/results/analysis_report.md

uv run --locked python -m experiments.harness knowledge validate `
  --registry experiments/knowledge/knowledge.json
uv run --locked python -m experiments.harness knowledge report `
  --registry experiments/knowledge/knowledge.json `
  --output experiments/knowledge/REPORT.md

uv run --locked pytest -q
uv run --locked ruff check backend
```

Verification at completion: both experiment baselines regenerated and regression checks `passed`;
knowledge registry validates; full pytest/ruff results are recorded in the final summary. Frozen
v0.5 artifacts were not modified by Phase 3.

---

## 9. Artifact index

- `experiments/fixtures/v2/` — `color_generalization_v1@1.0.0` manifest, 69 images/masks, sources and
  license provenance.
- `experiments/fixtures/generate_color_generalization_v2.py` — deterministic generator.
- `experiments/color_generalization_v1/` — Phase 3B config, algorithms, calibration, analysis,
  results (`latest.json`, `baseline.json`, `analysis.json`, reports).
- `experiments/illumination_robustness_v1/` — Phase 3C config, illumination transforms, algorithms,
  results/analysis.
- `experiments/knowledge/knowledge.json`, `REPORT.md`, `README.md` — Phase 3D registry updates.
- `backend/tests/test_phase3_experiments.py` — split, provenance, calibration, transform, adaptive
  helper, oracle and import-isolation tests.
