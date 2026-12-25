# Color-distance parity across seven color spaces

- **Experiment:** `color-distance-v1` version `1.0.0`
- **Generated:** 2026-12-24T04:07:22Z
- **Config:** `experiments/color_distance_v1/config.json`
- **Git commit:** `ad50759`
- **Runtime:** Python 3.12.16, OpenCV 5.1.0, NumPy 2.5.5
- **Fixture set:** `synthetic_color_v1` version `1.0.0` (6 fixtures)

Offline comparison of normalized color-distance formulas on a versioned synthetic fixture set. Each metric calibrates one tolerance on clean_patches only, then reuses it unchanged on brightness, low-contrast, shading, blur/noise, and close-decoy fixtures. Reports mask IoU/precision/recall/F1, pixel average precision and runtime.

> Phase 2C initial experiment for the offline learning framework. Does not modify or feed the frozen v0.5 recognizer.

This report contains measured outputs of offline fixtures only. It does not use live capture, input automation, or production integrations.

## Fixtures

| Fixture | Version | Size | SHA-256 prefix | Annotations |
| --- | --- | --- | --- | --- |
| `clean_patches` | 1.0.0 | 160×96 | 78809067e0a8 | target_mask (mask) |
| `bright_shift` | 1.0.0 | 160×96 | 78d97f11ac44 | target_mask (mask) |
| `low_contrast` | 1.0.0 | 160×96 | 7fd6f7424993 | target_mask (mask) |
| `shading_gradient` | 1.0.0 | 160×96 | 418ef3147bd5 | target_mask (mask) |
| `noisy_blurred` | 1.0.0 | 160×96 | 26811f29d9a0 | target_mask (mask) |
| `close_decoys` | 1.0.0 | 160×96 | caf6caa0143d | target_mask (mask) |

## Algorithm setup

```json
{
  "algorithms": {
    "deltae_pct": {
      "calibration_iou": 1.0,
      "margin_pct": 4.716268,
      "metric": "deltae",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "nearest_background_distance_pct": 7.61978,
      "selection_method": "midpoint_between_max_target_and_min_background",
      "target_max_distance_pct": 2.903511,
      "tolerance_pct": 5.261646
    },
    "hsl_pct": {
      "calibration_iou": 1.0,
      "margin_pct": 5.379908,
      "metric": "hsl",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "nearest_background_distance_pct": 7.611208,
      "selection_method": "midpoint_between_max_target_and_min_background",
      "target_max_distance_pct": 2.2313,
      "tolerance_pct": 4.921254
    },
    "hsv_pct": {
      "calibration_iou": 1.0,
      "margin_pct": 6.284233,
      "metric": "hsv",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "nearest_background_distance_pct": 8.340002,
      "selection_method": "midpoint_between_max_target_and_min_background",
      "target_max_distance_pct": 2.055769,
      "tolerance_pct": 5.197886
    },
    "lab_pct": {
      "calibration_iou": 1.0,
      "margin_pct": 7.476727,
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "nearest_background_distance_pct": 9.497372,
      "selection_method": "midpoint_between_max_target_and_min_background",
      "target_max_distance_pct": 2.020644,
      "tolerance_pct": 5.759008
    },
    "lch_pct": {
      "calibration_iou": 1.0,
      "margin_pct": 6.50738,
      "metric": "lch",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "nearest_background_distance_pct": 8.267545,
      "selection_method": "midpoint_between_max_target_and_min_background",
      "target_max_distance_pct": 1.760164,
      "tolerance_pct": 5.013855
    },
    "rgb_pct": {
      "calibration_iou": 1.0,
      "margin_pct": 9.936146,
      "metric": "rgb",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "nearest_background_distance_pct": 12.211557,
      "selection_method": "midpoint_between_max_target_and_min_background",
      "target_max_distance_pct": 2.275411,
      "tolerance_pct": 7.243484
    },
    "xyz_pct": {
      "calibration_iou": 1.0,
      "margin_pct": 2.590266,
      "metric": "xyz",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "nearest_background_distance_pct": 4.224809,
      "selection_method": "midpoint_between_max_target_and_min_background",
      "target_max_distance_pct": 1.634543,
      "tolerance_pct": 2.929676
    }
  },
  "calibration_fixture": "clean_patches",
  "calibration_mask_annotation": "target_mask",
  "calibration_note": "Tolerances are selected once on clean_patches and reused unchanged on all evaluation fixtures. No other fixture contributes to threshold selection.",
  "parity_note": "Formulas follow the mathematical definitions documented in the upstream architecture study; upstream Simba code and scripts were not executed. This is clean-room mathematical parity, not runtime binary parity."
}
```

## Aggregate results

| Algorithm | IoU | Precision | Recall | F1 | Accuracy | Pixel AP | Median ms | p95 ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `deltae_pct` | 0.743 | 0.831 | 0.745 | 0.782 | 0.949 | 0.959 | 3.170 | 3.769 |
| `hsl_pct` | 0.784 | 0.828 | 0.789 | 0.806 | 0.962 | 0.998 | 1.056 | 1.378 |
| `hsv_pct` | 0.743 | 0.807 | 0.769 | 0.782 | 0.954 | 0.998 | 1.260 | 1.599 |
| `lab_pct` | 0.941 | 0.964 | 0.977 | 0.968 | 0.988 | 0.999 | 3.037 | 3.511 |
| `lch_pct` | 0.758 | 0.952 | 0.806 | 0.790 | 0.954 | 0.999 | 3.190 | 3.874 |
| `rgb_pct` | 0.759 | 0.822 | 0.771 | 0.793 | 0.958 | 0.962 | 0.632 | 0.774 |
| `xyz_pct` | 0.624 | 0.811 | 0.646 | 0.680 | 0.934 | 0.834 | 2.882 | 3.625 |

### Algorithm descriptions

- `deltae_pct`: Simba-style CIE94-like DeltaE approximation with channel multipliers.
- `hsl_pct`: Weighted HSL distance with saturation-gated hue and normalized 0-100 scale.
- `hsv_pct`: Weighted HSV distance with saturation-gated hue and normalized 0-100 scale.
- `lab_pct`: D65 CIELAB Euclidean distance with channel multipliers.
- `lch_pct`: CIELAB-derived LCh distance with chroma-gated hue and normalized scale.
- `rgb_pct`: Euclidean RGB distance normalized by the weighted RGB cube diagonal.
- `xyz_pct`: D65-normalized XYZ Euclidean distance with channel multipliers.

## Per-fixture results

| Fixture | Algorithm | IoU | Precision | Recall | F1 | Pixel AP | Median ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `clean_patches` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.681 |
| `clean_patches` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.067 |
| `clean_patches` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.221 |
| `clean_patches` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.463 |
| `clean_patches` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.351 |
| `clean_patches` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.641 |
| `clean_patches` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.023 |
| `bright_shift` | `deltae_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.786 | 3.131 |
| `bright_shift` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 1.330 |
| `bright_shift` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 1.317 |
| `bright_shift` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.138 |
| `bright_shift` | `lch_pct` | 0.001 | 1.000 | 0.001 | 0.001 | 1.000 | 3.331 |
| `bright_shift` | `rgb_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.786 | 0.621 |
| `bright_shift` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.209 | 3.155 |
| `low_contrast` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.500 |
| `low_contrast` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.059 |
| `low_contrast` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.153 |
| `low_contrast` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.811 |
| `low_contrast` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.038 |
| `low_contrast` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.675 |
| `low_contrast` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.958 |
| `shading_gradient` | `deltae_pct` | 0.718 | 1.000 | 0.718 | 0.836 | 0.996 | 3.093 |
| `shading_gradient` | `hsl_pct` | 0.997 | 1.000 | 0.997 | 0.999 | 1.000 | 1.046 |
| `shading_gradient` | `hsv_pct` | 0.909 | 1.000 | 0.909 | 0.952 | 1.000 | 1.342 |
| `shading_gradient` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.259 |
| `shading_gradient` | `lch_pct` | 0.992 | 1.000 | 0.992 | 0.996 | 1.000 | 3.025 |
| `shading_gradient` | `rgb_pct` | 0.779 | 1.000 | 0.779 | 0.876 | 1.000 | 0.665 |
| `shading_gradient` | `xyz_pct` | 0.221 | 1.000 | 0.221 | 0.362 | 0.845 | 2.410 |
| `noisy_blurred` | `deltae_pct` | 0.751 | 0.997 | 0.753 | 0.858 | 0.974 | 2.898 |
| `noisy_blurred` | `hsl_pct` | 0.736 | 0.997 | 0.738 | 0.848 | 0.990 | 1.024 |
| `noisy_blurred` | `hsv_pct` | 0.705 | 1.000 | 0.705 | 0.827 | 0.986 | 1.420 |
| `noisy_blurred` | `lab_pct` | 0.863 | 0.998 | 0.864 | 0.927 | 0.997 | 2.934 |
| `noisy_blurred` | `lch_pct` | 0.841 | 1.000 | 0.841 | 0.913 | 0.993 | 3.172 |
| `noisy_blurred` | `rgb_pct` | 0.846 | 1.000 | 0.846 | 0.916 | 0.989 | 0.410 |
| `noisy_blurred` | `xyz_pct` | 0.651 | 0.994 | 0.653 | 0.788 | 0.953 | 2.812 |
| `close_decoys` | `deltae_pct` | 0.992 | 0.992 | 1.000 | 0.996 | 1.000 | 3.013 |
| `close_decoys` | `hsl_pct` | 0.973 | 0.973 | 1.000 | 0.987 | 1.000 | 1.011 |
| `close_decoys` | `hsv_pct` | 0.842 | 0.842 | 1.000 | 0.914 | 1.000 | 0.924 |
| `close_decoys` | `lab_pct` | 0.785 | 0.785 | 1.000 | 0.880 | 1.000 | 2.651 |
| `close_decoys` | `lch_pct` | 0.712 | 0.712 | 1.000 | 0.832 | 1.000 | 2.907 |
| `close_decoys` | `rgb_pct` | 0.931 | 0.931 | 1.000 | 0.964 | 1.000 | 0.443 |
| `close_decoys` | `xyz_pct` | 0.873 | 0.873 | 1.000 | 0.932 | 1.000 | 2.321 |

## Baseline regression

- **Status:** `passed`

| Algorithm | Metric | Baseline | Current | Delta | Passed | Note |
| --- | --- | --- | --- | --- | --- | --- |
| `deltae_pct` | iou | 0.743 | 0.743 | 0.000 | yes | allowed drop <= 0 |
| `deltae_pct` | f1 | 0.782 | 0.782 | 0.000 | yes | allowed drop <= 0 |
| `deltae_pct` | precision | 0.831 | 0.831 | 0.000 | yes | allowed drop <= 0 |
| `deltae_pct` | recall | 0.745 | 0.745 | 0.000 | yes | allowed drop <= 0 |
| `deltae_pct` | average_precision | 0.959 | 0.959 | 0.000 | yes | allowed drop <= 0 |
| `hsl_pct` | iou | 0.784 | 0.784 | 0.000 | yes | allowed drop <= 0 |
| `hsl_pct` | f1 | 0.806 | 0.806 | 0.000 | yes | allowed drop <= 0 |
| `hsl_pct` | precision | 0.828 | 0.828 | 0.000 | yes | allowed drop <= 0 |
| `hsl_pct` | recall | 0.789 | 0.789 | 0.000 | yes | allowed drop <= 0 |
| `hsl_pct` | average_precision | 0.998 | 0.998 | 0.000 | yes | allowed drop <= 0 |
| `hsv_pct` | iou | 0.743 | 0.743 | 0.000 | yes | allowed drop <= 0 |
| `hsv_pct` | f1 | 0.782 | 0.782 | 0.000 | yes | allowed drop <= 0 |
| `hsv_pct` | precision | 0.807 | 0.807 | 0.000 | yes | allowed drop <= 0 |
| `hsv_pct` | recall | 0.769 | 0.769 | 0.000 | yes | allowed drop <= 0 |
| `hsv_pct` | average_precision | 0.998 | 0.998 | 0.000 | yes | allowed drop <= 0 |
| `lab_pct` | iou | 0.941 | 0.941 | 0.000 | yes | allowed drop <= 0 |
| `lab_pct` | f1 | 0.968 | 0.968 | 0.000 | yes | allowed drop <= 0 |
| `lab_pct` | precision | 0.964 | 0.964 | 0.000 | yes | allowed drop <= 0 |
| `lab_pct` | recall | 0.977 | 0.977 | 0.000 | yes | allowed drop <= 0 |
| `lab_pct` | average_precision | 0.999 | 0.999 | 0.000 | yes | allowed drop <= 0 |
| `lch_pct` | iou | 0.758 | 0.758 | 0.000 | yes | allowed drop <= 0 |
| `lch_pct` | f1 | 0.790 | 0.790 | 0.000 | yes | allowed drop <= 0 |
| `lch_pct` | precision | 0.952 | 0.952 | 0.000 | yes | allowed drop <= 0 |
| `lch_pct` | recall | 0.806 | 0.806 | 0.000 | yes | allowed drop <= 0 |
| `lch_pct` | average_precision | 0.999 | 0.999 | 0.000 | yes | allowed drop <= 0 |
| `rgb_pct` | iou | 0.759 | 0.759 | 0.000 | yes | allowed drop <= 0 |
| `rgb_pct` | f1 | 0.793 | 0.793 | 0.000 | yes | allowed drop <= 0 |
| `rgb_pct` | precision | 0.822 | 0.822 | 0.000 | yes | allowed drop <= 0 |
| `rgb_pct` | recall | 0.771 | 0.771 | 0.000 | yes | allowed drop <= 0 |
| `rgb_pct` | average_precision | 0.962 | 0.962 | 0.000 | yes | allowed drop <= 0 |
| `xyz_pct` | iou | 0.624 | 0.624 | 0.000 | yes | allowed drop <= 0 |
| `xyz_pct` | f1 | 0.680 | 0.680 | 0.000 | yes | allowed drop <= 0 |
| `xyz_pct` | precision | 0.811 | 0.811 | 0.000 | yes | allowed drop <= 0 |
| `xyz_pct` | recall | 0.646 | 0.646 | 0.000 | yes | allowed drop <= 0 |
| `xyz_pct` | average_precision | 0.834 | 0.834 | 0.000 | yes | allowed drop <= 0 |

## Diagnostic images

- `bright_shift`: `experiments/color_distance_v1/diagnostics/bright_shift.png`
- `clean_patches`: `experiments/color_distance_v1/diagnostics/clean_patches.png`
- `close_decoys`: `experiments/color_distance_v1/diagnostics/close_decoys.png`
- `low_contrast`: `experiments/color_distance_v1/diagnostics/low_contrast.png`
- `noisy_blurred`: `experiments/color_distance_v1/diagnostics/noisy_blurred.png`
- `shading_gradient`: `experiments/color_distance_v1/diagnostics/shading_gradient.png`

## Scope and interpretation

Observations in this report are measurements on the declared fixture set and configuration. Interpretations, failed approaches, and architectural decisions are recorded in the persistent knowledge registry under `experiments/knowledge/`.
