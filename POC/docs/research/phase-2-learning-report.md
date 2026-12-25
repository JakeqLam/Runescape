# Phase 2 — Experimental Learning Infrastructure Report

**Date:** 2026-12-23/24 UTC  
**Scope:** Phase 2A experiment harness, Phase 2B knowledge retention, Phase 2C initial color-distance parity experiment.  
**Constraints honored:** Existing user changes preserved; no upstream script/client/binary executed; no production/frozen recognizer changes; no new dependencies or lockfile edits; experiments are isolated from live capture/input code; private captures were not used.

## 1. Executive summary

- Built a reusable offline harness under `experiments/harness/` with versioned fixture hashing, reproducible JSON configs, timing, mask/box/AP metrics, diagnostic grids, result JSON, Markdown reports, baseline regression comparison, and knowledge validation.
- Created the versioned synthetic fixture set `synthetic_color_v1@1.0.0` (6 fixtures, masks, SHA-256 manifest, deterministic generator).
- Implemented and ran `color-distance-v1`, comparing seven clean-room color metrics. All seven achieved perfect calibration on `clean_patches`, then were tested unchanged on five perturbed fixtures.
- Established a persistent 48-entry knowledge registry covering all requested categories with strict evidence rules: validated findings must cite persisted experiments, observations are separated from interpretations, and failed approaches are retained.
- Highest-value immediate follow-up: **adaptive/lighting-robust thresholding** — fixed clean-frame tolerances failed brightness transfer for 6/7 metrics even when ranking AP stayed near 1.0.

## 2. What was implemented

### Phase 2A — Experiment harness (`experiments/harness/`)

| Capability | Implementation / artifact |
|---|---|
| Versioned image fixtures | `fixtures/v1/manifest.json`, `generate_synthetic_color_v1.py`, SHA-256 verification in `harness/fixtures.py` |
| Reproducible configs | Schema-versioned JSON (`color_distance_v1/config.json`), loader/validator in `harness/config.py` |
| Ground-truth masks/annotations | Fixture `target_mask` and optional box annotations; mask and box loaders + hashes |
| Algorithm comparison | `build_algorithms(config, fixture_set)` contract; registry validation and multi-algorithm runner |
| Execution timing | Warmup/repetitions, per-fixture and aggregate median/mean/min/max/p95 in ms |
| Accuracy/precision/recall/IoU | `harness/metrics.py`: TP/FP/FN/TN, accuracy, precision, recall, F1, IoU, Dice, pixel AP, greedy box metrics |
| Annotated diagnostics | Per-fixture grids with TP green / FP red / FN blue and algorithm metrics (`diagnostics/*.png`) |
| Machine-readable JSON | `results/latest.json` and `results/baseline.json` with environment, config, fixture hashes, metrics, timings, regression |
| Human-readable reports | Generated `results/latest_report.md`; study README |
| Baseline regression | Configured deterministic mask/AP comparison with tolerance; optional latency check; `latest.json` records `regression.status = passed` |
| Tests | `backend/tests/test_experiment_harness.py` — 11 tests covering fixtures, metrics, config, color math, calibration, runner/baseline/diagnostics, knowledge validation |

### Phase 2B — Knowledge retention (`experiments/knowledge/`)

- Persistent registry: `experiments/knowledge/knowledge.json` — **48 entries**:
  - 6 research findings
  - 8 algorithm descriptions
  - 5 hypotheses
  - 6 validated findings
  - 3 failed approaches
  - 7 known limitations
  - 7 architectural decisions
  - 6 open questions
- Human view: generated `experiments/knowledge/REPORT.md`.
- Evidence rules enforced by `harness/knowledge.py` and tests:
  - explicit `evidence_kind` (`observation` vs `interpretation`);
  - separate `observation` and `interpretation` fields;
  - validated findings require `evidence_kind=observation`, non-empty observation, limitations, and at least one *known* experiment reference;
  - failed approaches require experiment references;
  - experiment IDs are discovered from persisted result JSON documents;
  - status cannot be `proposed` for validated findings.

### Phase 2C — Initial color-distance parity experiment

- Location: `experiments/color_distance_v1/`.
- Clean-room math: `color_math.py` (NumPy only), algorithms/calibration in `algorithms.py`.
- Seven metrics: RGB, HSV, HSL, XYZ, LAB, LCh, Simba-style DeltaE; all normalized to 0–100 with `[1,1,1]` channel weights.
- Calibration: one tolerance per metric selected only on `clean_patches` via midpoint between maximum target distance and minimum background distance. All seven got calibration IoU 1.0.
- Persisted artifacts: config, baseline/latest JSON, generated report, six diagnostic PNGs, README.
- Rerun regression passed all comparisons for 7 algorithms × 5 deterministic metrics; latency regression is disabled by design.

## 3. Measured results (observations)

Aggregate over six synthetic fixtures (mean per-fixture values):

| Algorithm | IoU | F1 | Pixel AP | Median time (ms) |
|---|---:|---:|---:|---:|
| `lab_pct` | **0.9414** | **0.9677** | **0.9994** | 3.037 |
| `hsl_pct` | 0.7844 | 0.8055 | 0.9983 | 1.056 |
| `rgb_pct` | 0.7594 | 0.7928 | 0.9624 | **0.632** |
| `lch_pct` | 0.7575 | 0.7904 | 0.9989 | 3.190 |
| `deltae_pct` | 0.7435 | 0.7816 | 0.9592 | 3.170 |
| `hsv_pct` | 0.7425 | 0.7822 | 0.9976 | 1.260 |
| `xyz_pct` | 0.6240 | 0.6804 | 0.8345 | 2.882 |

Per-fixture IoU highlights:

| Fixture | LAB | HSL | RGB | LCh | DeltaE | HSV | XYZ |
|---|---:|---:|---:|---:|---:|---:|---:|
| `clean_patches` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| `bright_shift` | **1.000** | 0.000 | 0.000 | 0.001 | 0.000 | 0.000 | 0.000 |
| `low_contrast` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| `shading_gradient` | **1.000** | 0.997 | 0.779 | 0.992 | 0.718 | 0.909 | 0.221 |
| `noisy_blurred` | **0.863** | 0.736 | 0.846 | 0.841 | 0.751 | 0.705 | 0.651 |
| `close_decoys` | 0.785 | 0.973 | 0.931 | 0.712 | **0.992** | 0.842 | 0.873 |

Additional observations:

1. On `bright_shift`, pixel AP remained **1.0** for HSV, HSL and LCh while fixed-threshold mask IoU was ~0.0–0.001. RGB/DeltaE AP was 0.7855; XYZ AP was 0.2086.
2. Clean calibration margins (percentage points) were RGB 9.936, LAB 7.477, LCh 6.507, HSV 6.284, HSL 5.380, DeltaE 4.716, XYZ 2.590. Largest margin (RGB) did not predict perturbation robustness.
3. On `close_decoys`, every metric recalled all target pixels (recall 1.0); differences were false positives from decoys. DeltaE had best precision/IoU (0.992), LAB/LCh had most false positives.
4. Low contrast did not discriminate metrics: all seven achieved IoU 1.0.
5. Timing ordering on this machine: RGB (~0.63 ms) fastest, HSL (~1.06), HSV (~1.26), XYZ (~2.88), LAB (~3.04), DeltaE (~3.17), LCh (~3.19). These include Python/NumPy conversion overhead and are environment-dependent.

## 4. What was learned

- **Observations:** LAB was the strongest generalist on the synthetic set; RGB was fastest; DeltaE was most precise on close decoys; the low-contrast fixture was too easy.
- **Observations:** Fixed clean-frame tolerance transfer is fragile. Threshold-free ranking and fixed-threshold mask usability diverged under brightness.
- **Interpretation:** LAB's D65 lightness/chroma geometry likely matched the synthetic multiplicative/additive lighting perturbations better than the other spaces under a single threshold. This is a hypothesis, not a general law.
- **Interpretation:** Metric choice is task-dependent: LAB for general illumination/shading robustness, DeltaE/HSL for close-decoy precision, RGB for speed baseline. A single “best metric” claim would be premature.
- **Interpretation:** Threshold-free AP should be paired with calibrated-threshold mask metrics; AP alone can hide unusable threshold drift.

## 5. What was disproven or failed in this scope

1. **Blind fixed-tolerance reuse across brightness shift failed** for RGB, HSV, HSL, XYZ, LCh and DeltaE on this fixture. Only LAB kept perfect masks. This does not prove universal failure, but rules out the naive policy here.
2. **Selecting a metric by clean calibration margin failed**: RGB had the widest margin and failed brightness; LAB had a smaller margin and succeeded.
3. **Using near-perfect pixel AP as proof of fixed-threshold usability failed**: HSV/HSL/LCh had AP ≈ 1 on brightness shift and mask IoU ≈ 0.
4. **DeltaE as a general replacement for LAB was not supported**: DeltaE won close-decoys precision but had lower aggregate IoU and failed brightness/shading/noise more strongly.
5. **Low contrast as a stress test was not informative** on this generation: all metrics scored 1.0.

## 6. What remains uncertain / limitations

- Only six 160×96 synthetic images, one target color and one geometry were tested; no real offline captures, multiple colors, scales, compression artifacts, or spatial color-temperature changes.
- Formulas are clean-room implementations from documented mathematical definitions; upstream Simba was not executed, so binary/runtime parity and LUT/rounding differences are unverified. LCh/DeltaE upstream approximations may have transcription nuances.
- Calibration uses one frame and a deterministic midpoint; no confidence intervals, threshold uncertainty, cross-validation, or held-out calibration robustness.
- Timing excludes memory and compiled implementations; values are local only.
- Mask IoU/pixel AP do not measure object-level accuracy, boxes, OCR, or temporal stability. Box metrics are implemented/tested but unused by this initial fixture.
- Upstream docs site and some WaspLib submodules remained unavailable; findings rely on in-repo source/comments.
- All results are offline and isolated; no live/client/production claims are made.

## 7. Next highest-value research opportunity

**Experiment E10 — Adaptive/illumination-robust color thresholding.** Reuse the harness and add:
- fixtures with multiple brightness scales, per-channel color-temperature shifts, local illumination fields, and curated non-private real offline crops (with held-out provenance discipline);
- algorithms: per-image normalization (gray-world/white balance/CLAHE-like luminance normalization), chromaticity-only distance, robust per-channel quantile normalization, local adaptive thresholding, and two-stage calibration using a background estimate;
- metrics: fixed-threshold IoU/F1 vs oracle-threshold IoU, AP, calibration error, timing, and failure diagnostics;
- acceptance criterion: reduce threshold drift under lighting transforms without degrading `clean_patches` or violating held-out discipline.

This is prioritized because Phase 2C found a clear, reproducible failure (fixed-threshold brightness transfer) that direct illumination-robust methods can address. A later follow-up should use the harness for masked template matching/cache parity and morphology ablations.

## 8. Reproduce / verification

```powershell
uv run --locked python -m experiments.harness validate-fixtures --manifest experiments/fixtures/v1/manifest.json
uv run --locked python -m experiments.harness run --config experiments/color_distance_v1/config.json
uv run --locked python -m experiments.harness knowledge validate --registry experiments/knowledge/knowledge.json
uv run --locked python -m experiments.harness knowledge report --registry experiments/knowledge/knowledge.json --output experiments/knowledge/REPORT.md
```

Tests: 11 harness/knowledge tests added; full repository suite passed (`131 passed, 1 warning`); Ruff for backend and new experiment files passed; frontend build passed. No upstream scripts were executed.
