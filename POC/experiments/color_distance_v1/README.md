# Color-Distance Parity v1

Initial Phase 2C offline experiment. It compares clean-room implementations of seven normalized color
metrics described in the upstream architecture study, using only synthetic fixtures and the reusable
harness. No upstream script or binary was executed, and the frozen v0.5 recognizer was not touched.

## Protocol

- Fixture set: `synthetic_color_v1@1.0.0` (6 fixtures, 160×96, SHA-256 verified).
- Metrics: RGB, HSV, HSL, XYZ, LAB, LCh, Simba-style DeltaE; channel multipliers all `[1, 1, 1]`.
- Calibration: one tolerance per metric selected only on `clean_patches` as the midpoint between the
  maximum target distance and nearest background distance. No other fixture contributes to calibration.
- Evaluation: tolerance reused unchanged on all six fixtures.
- Metrics: mask IoU, Dice, precision, recall, F1, accuracy; pixel average precision (threshold-free);
  median/p95 wall-clock time over 5 repeats after 1 warmup.
- Regression: result compared against `results/baseline.json`; deterministic mask/AP metrics must not
  drop, latency checks are off by default because they are environment-dependent.

## Reproduce

```powershell
uv run --locked python -m experiments.harness run `
  --config experiments/color_distance_v1/config.json
```

First-time baseline creation intentionally uses `--write-baseline`. The committed `latest.json` shows a
passing regression comparison against `baseline.json`; baseline itself was created from the first run.

## Aggregate results (latest run)

| Metric | IoU | F1 | Pixel AP | Median ms |
|---|---:|---:|---:|---:|
| `lab_pct` | **0.941** | **0.968** | **0.999** | 3.037 |
| `hsl_pct` | 0.784 | 0.806 | 0.998 | 1.056 |
| `rgb_pct` | 0.759 | 0.793 | 0.962 | **0.632** |
| `lch_pct` | 0.758 | 0.790 | 0.999 | 3.190 |
| `deltae_pct` | 0.743 | 0.782 | 0.959 | 3.170 |
| `hsv_pct` | 0.743 | 0.782 | 0.998 | 1.260 |
| `xyz_pct` | 0.624 | 0.680 | 0.834 | 2.882 |

## Observations

1. **LAB was strongest overall** on this fixture set: best aggregate IoU/F1/AP and best shading/noise
   performance; RGB was ~4.8× faster in median wall-clock time.
2. **Brightness broke fixed-threshold transfer for 6/7 metrics**: only LAB kept mask IoU 1.0 on
   `bright_shift`; other metrics were ~0 even though HSV/HSL/LCh pixel AP remained ~1.0. Threshold-free
   ranking quality did not imply threshold calibration transfer.
3. **Shading separated metrics**: shading-gradient IoU was LAB 1.0, HSL .997, LCh .992, HSV .909,
   RGB .779, DeltaE .718, XYZ .221.
4. **Close decoys favored different metrics**: DeltaE .992 IoU and HSL .973 beat LAB .785 and LCh .712;
   all recalls were 1.0, so the differences were false positives from decoys.
5. **Clean calibration margin was misleading**: RGB had the largest clean margin (9.94 pp) but failed
   brightness; LAB had 7.48 pp and retained brightness masks.
6. **Low contrast was not discriminative**: all seven metrics achieved IoU 1.0.

## Interpretations and hypotheses

- LAB's D65 lightness/chroma geometry aligned best with these synthetic illumination scalings at one
  clean-frame tolerance; this is a hypothesis to test on real offline captures and more colors.
- Fixed tolerance reuse without illumination normalization is not supported as a general policy.
- Pixel AP and fixed-threshold mask metrics are both necessary: AP diagnoses ranking, mask IoU diagnoses
  calibration/mask usability.
- Simba-style DeltaE's close-decoy precision did not make it a general replacement for LAB.

## Failed / disproven in this scope

- Uniform tolerance transfer across brightness shifts for RGB/HSV/HSL/XYZ/LCh/DeltaE.
- Using clean calibration margin to pick the metric expected to be robust.
- Treating near-perfect pixel AP as evidence that a fixed threshold is usable.

## Limitations

- Six small synthetic fixtures, one target color, one geometry, one shift magnitude, one calibration frame.
- Clean-room math is not runtime-validated against upstream Simba binaries; LUT/rounding differences possible.
- Pixel AP is not object-level AP; no real capture, no boxes, no temporal sequence.
- Timing is local CPython/OpenCV/NumPy and includes Python overhead.

## Artifacts

- Configuration: `config.json`
- Machine-readable results: `results/latest.json`, `results/baseline.json`
- Generated report: `results/latest_report.md`
- Diagnostic grids (TP green, FP red, FN blue): `diagnostics/*.png`
- Knowledge entries: `experiments/knowledge/knowledge.json`
