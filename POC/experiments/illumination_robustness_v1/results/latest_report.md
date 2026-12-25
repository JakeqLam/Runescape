# Phase 3C: illumination normalization and adaptive segmentation vs fixed-threshold baselines

- **Experiment:** `illumination-robustness-v1` version `1.0.0`
- **Generated:** 2026-12-25T18:56:45Z
- **Config:** `experiments/illumination_robustness_v1/config.json`
- **Git commit:** `ad50759`
- **Runtime:** Python 3.12.16, OpenCV 5.1.0, NumPy 2.5.5
- **Fixture set:** `color_generalization_v1` version `1.0.0` (69 fixtures)

Compares seven fixed-threshold Phase 2 color-distance baselines with clean-room illumination normalization methods (gray-world, shades-of-gray, LAB lightness percentile/CLAHE, local illumination correction, chroma-only LAB) and adaptive segmentation (per-image Otsu, border-distance ratio calibrated only on calibration split) on the expanded 69-fixture set. Reports fixed-threshold mask metrics and threshold-independent pixel AP/oracle IoU.

> Phase 3C offline experiment. Fixed tolerances/ratios use only the 10 calibration-split fixtures; development/heldout fixtures never contribute to selection. No live capture/input or production changes.

This report contains measured outputs of offline fixtures only. It does not use live capture, input automation, or production integrations.

## Fixtures

| Fixture | Version | Size | SHA-256 prefix | Annotations |
| --- | --- | --- | --- | --- |
| `cal_copper_clean` | 1.0.0 | 320×180 | 0825998c2316 | target_mask (mask) |
| `cal_red_clean` | 1.0.0 | 320×180 | 6422ca05a857 | target_mask (mask) |
| `cal_green_clean` | 1.0.0 | 320×180 | 2b27a463438b | target_mask (mask) |
| `cal_blue_clean` | 1.0.0 | 320×180 | b73aab117cfd | target_mask (mask) |
| `cal_yellow_clean` | 1.0.0 | 480×270 | 850b0bba0ab7 | target_mask (mask) |
| `cal_magenta_clean` | 1.0.0 | 320×180 | 99bff2c6f734 | target_mask (mask) |
| `cal_copper_small` | 1.0.0 | 96×64 | 461cb9a17327 | target_mask (mask) |
| `cal_red_shading_mild` | 1.0.0 | 320×180 | 121be173bb5f | target_mask (mask) |
| `cal_green_jpeg70` | 1.0.0 | 320×180 | d8e20a0dd898 | target_mask (mask) |
| `cal_blue_occlusion_mild` | 1.0.0 | 320×180 | a4aa101a1ec4 | target_mask (mask) |
| `dev_cyan_clean` | 1.0.0 | 320×180 | dac8acfae77e | target_mask (mask) |
| `dev_orange_decoys_close` | 1.0.0 | 320×180 | 02c83fe516c9 | target_mask (mask) |
| `dev_blue_texture_bg` | 1.0.0 | 320×180 | eb57c77ac69a | target_mask (mask) |
| `dev_green_photo_brick` | 1.0.0 | 320×180 | 3b7e015930bc | target_mask (mask) |
| `dev_red_photo_ferns` | 1.0.0 | 320×180 | 3a169f4052e6 | target_mask (mask) |
| `dev_copper_photo_grass` | 1.0.0 | 320×180 | 87279e164134 | target_mask (mask) |
| `dev_magenta_stopmotion_clay` | 1.0.0 | 320×180 | c290cc6e752f | target_mask (mask) |
| `dev_teal_stopmotion_iguanodon` | 1.0.0 | 320×180 | 10d6e6f9e752 | target_mask (mask) |
| `dev_copper_bright` | 1.0.0 | 320×180 | 999e1c23be99 | target_mask (mask) |
| `dev_red_dark` | 1.0.0 | 320×180 | ce3261470b51 | target_mask (mask) |
| `dev_green_gamma_dark` | 1.0.0 | 320×180 | b5c2128c7d65 | target_mask (mask) |
| `dev_blue_warm_cast` | 1.0.0 | 320×180 | 8f2920b5fffa | target_mask (mask) |
| `dev_yellow_cool_cast` | 1.0.0 | 320×180 | efdfea9e781e | target_mask (mask) |
| `dev_magenta_shading_strong` | 1.0.0 | 320×180 | 51e99c55fb02 | target_mask (mask) |
| `dev_cyan_vignette` | 1.0.0 | 320×180 | 927659c9d050 | target_mask (mask) |
| `dev_red_mixed_light` | 1.0.0 | 480×270 | 245f6e12a5e3 | target_mask (mask) |
| `dev_blue_lowcontrast` | 1.0.0 | 320×180 | c412f2d8c948 | target_mask (mask) |
| `dev_yellow_saturate` | 1.0.0 | 320×180 | 98842da078ba | target_mask (mask) |
| `dev_green_desaturate` | 1.0.0 | 320×180 | 585ec3d098f7 | target_mask (mask) |
| `dev_copper_jpeg20` | 1.0.0 | 320×180 | 52dadb16699c | target_mask (mask) |
| `dev_red_blur_noise` | 1.0.0 | 320×180 | 016d4a5f4a6c | target_mask (mask) |
| `dev_blue_occlusion25` | 1.0.0 | 320×180 | e199c18ce7f0 | target_mask (mask) |
| `dev_green_occlusion50` | 1.0.0 | 320×180 | e056f93f2146 | target_mask (mask) |
| `dev_yellow_tiny` | 1.0.0 | 96×64 | b9097c8b6d27 | target_mask (mask) |
| `dev_magenta_large` | 1.0.0 | 640×360 | 3ebd69f8c4a7 | target_mask (mask) |
| `dev_cyan_portrait` | 1.0.0 | 180×320 | c6b611076c67 | target_mask (mask) |
| `dev_copper_vfx_synth` | 1.0.0 | 320×180 | 3baad8ab03ef | target_mask (mask) |
| `heldout_orange_clean` | 1.0.0 | 320×180 | b4c9b9268ad6 | target_mask (mask) |
| `heldout_teal_decoys_close` | 1.0.0 | 320×180 | e36ed5dc5291 | target_mask (mask) |
| `heldout_violet_clean` | 1.0.0 | 480×270 | c0d843019511 | target_mask (mask) |
| `heldout_green_clean` | 1.0.0 | 160×96 | 48aff874dbd0 | target_mask (mask) |
| `heldout_blue_bright` | 1.0.0 | 320×180 | 0aa5a0d7f1df | target_mask (mask) |
| `heldout_copper_dark` | 1.0.0 | 320×180 | 8544e60f1116 | target_mask (mask) |
| `heldout_yellow_gamma_bright` | 1.0.0 | 320×180 | dcea89d118a1 | target_mask (mask) |
| `heldout_red_warm_cast` | 1.0.0 | 320×180 | 2adb9a9af0ff | target_mask (mask) |
| `heldout_cyan_cool_cast` | 1.0.0 | 320×180 | 98f883b9e69d | target_mask (mask) |
| `heldout_magenta_shading_strong` | 1.0.0 | 320×180 | a772d2ec0546 | target_mask (mask) |
| `heldout_green_vignette` | 1.0.0 | 320×180 | 8fd66cd7e482 | target_mask (mask) |
| `heldout_teal_spotlight` | 1.0.0 | 320×180 | 7f30a51cb161 | target_mask (mask) |
| `heldout_red_mixed_light` | 1.0.0 | 480×270 | 3fef1db88aca | target_mask (mask) |
| `heldout_blue_lowcontrast` | 1.0.0 | 320×180 | db8353323a09 | target_mask (mask) |
| `heldout_yellow_desaturate` | 1.0.0 | 320×180 | 0cb26c9d416f | target_mask (mask) |
| `heldout_copper_saturate` | 1.0.0 | 320×180 | d8e6a02bf6fc | target_mask (mask) |
| `heldout_violet_jpeg15` | 1.0.0 | 320×180 | e7b5f9acb0a5 | target_mask (mask) |
| `heldout_orange_jpeg40` | 1.0.0 | 320×180 | f9123506ff8d | target_mask (mask) |
| `heldout_green_blur_noise` | 1.0.0 | 320×180 | 3994e5fe8353 | target_mask (mask) |
| `heldout_orange_tiny` | 1.0.0 | 96×64 | 518fce2d1c78 | target_mask (mask) |
| `heldout_magenta_large` | 1.0.0 | 640×360 | 844d93f73796 | target_mask (mask) |
| `heldout_cyan_occlusion30` | 1.0.0 | 320×180 | e41436b67556 | target_mask (mask) |
| `heldout_red_occlusion55` | 1.0.0 | 320×180 | 4bed89fe6e7c | target_mask (mask) |
| `heldout_yellow_photo_brick` | 1.0.0 | 320×180 | 741ffa45098e | target_mask (mask) |
| `heldout_green_photo_ferns` | 1.0.0 | 320×180 | e0d2cfa1987d | target_mask (mask) |
| `heldout_copper_photo_grass` | 1.0.0 | 320×180 | d39fd0e2d236 | target_mask (mask) |
| `heldout_blue_photo_gravel` | 1.0.0 | 320×180 | e71d00ba794c | target_mask (mask) |
| `heldout_magenta_stopmotion_clay` | 1.0.0 | 320×180 | fe5bb52bad1d | target_mask (mask) |
| `heldout_teal_stopmotion_iguanodon` | 1.0.0 | 320×180 | d80b3aefa76c | target_mask (mask) |
| `heldout_yellow_stopmotion_production` | 1.0.0 | 320×180 | a614015eeb37 | target_mask (mask) |
| `heldout_copper_vfx_synth` | 1.0.0 | 320×180 | 1ca7257e02ab | target_mask (mask) |
| `heldout_violet_vfx_synth` | 1.0.0 | 320×180 | 28094a7e93bf | target_mask (mask) |

## Algorithm setup

```json
{
  "algorithms": {
    "deltae_pct": {
      "calibration_macro_f1": 0.999441,
      "calibration_macro_iou": 0.998888,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.988878,
      "kind": "fixed",
      "metric": "deltae",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 18907
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 9527
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_shading_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 0.994408,
          "fixture_id": "cal_green_jpeg70",
          "fn": 60,
          "fp": 57,
          "iou": 0.988878,
          "precision": 0.994551,
          "recall": 0.994266,
          "tp": 10403
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 8900
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 11.25,
      "transform": "raw"
    },
    "hsl_pct": {
      "calibration_macro_f1": 0.997348,
      "calibration_macro_iou": 0.994834,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.948341,
      "kind": "fixed",
      "metric": "hsl",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 18907
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 9527
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_shading_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 0.973485,
          "fixture_id": "cal_green_jpeg70",
          "fn": 348,
          "fp": 203,
          "iou": 0.948341,
          "precision": 0.980326,
          "recall": 0.96674,
          "tp": 10115
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 8900
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 8.75,
      "transform": "raw"
    },
    "hsv_pct": {
      "calibration_macro_f1": 0.997982,
      "calibration_macro_iou": 0.996045,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.960447,
      "kind": "fixed",
      "metric": "hsv",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 18907
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 9527
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_shading_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 0.979824,
          "fixture_id": "cal_green_jpeg70",
          "fn": 313,
          "fp": 105,
          "iou": 0.960447,
          "precision": 0.989761,
          "recall": 0.970085,
          "tp": 10150
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 8900
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 11.5,
      "transform": "raw"
    },
    "lab_border_adaptive": {
      "border_fraction": 0.04,
      "calibration_macro_f1": 0.998299,
      "calibration_macro_iou": 0.996654,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.966544,
      "kind": "border",
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "border_median_pct": 19.074842,
          "f1": 1.0,
          "fixture_id": "cal_copper_clean",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 7.629937
        },
        {
          "border_median_pct": 21.837673,
          "f1": 1.0,
          "fixture_id": "cal_red_clean",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 8.735069
        },
        {
          "border_median_pct": 19.902485,
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 7.960994
        },
        {
          "border_median_pct": 20.801974,
          "f1": 1.0,
          "fixture_id": "cal_blue_clean",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 8.32079
        },
        {
          "border_median_pct": 30.985946,
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 12.394378
        },
        {
          "border_median_pct": 26.103866,
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 10.441546
        },
        {
          "border_median_pct": 20.07629,
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 8.030516
        },
        {
          "border_median_pct": 22.398318,
          "f1": 1.0,
          "fixture_id": "cal_red_shading_mild",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 8.959327
        },
        {
          "border_median_pct": 21.676777,
          "f1": 0.982987,
          "fixture_id": "cal_green_jpeg70",
          "iou": 0.966544,
          "precision": 0.988594,
          "recall": 0.977444,
          "threshold_pct": 8.670711
        },
        {
          "border_median_pct": 19.867108,
          "f1": 1.0,
          "fixture_id": "cal_blue_occlusion_mild",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 7.946843
        }
      ],
      "ratio": 0.4,
      "selection_method": "max_calibration_macro_iou_ratio_grid",
      "transform": "raw"
    },
    "lab_chroma_only_fixed": {
      "calibration_macro_f1": 0.995122,
      "calibration_macro_iou": 0.990698,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.906983,
      "kind": "fixed",
      "metric": "lab",
      "multipliers": [
        0.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 18907
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 9527
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_shading_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 0.951223,
          "fixture_id": "cal_green_jpeg70",
          "fn": 644,
          "fp": 363,
          "iou": 0.906983,
          "precision": 0.964349,
          "recall": 0.93845,
          "tp": 9819
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 8900
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 6.0,
      "transform": "raw"
    },
    "lab_clahe_l_fixed": {
      "calibration_macro_f1": 0.992364,
      "calibration_macro_iou": 0.985812,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.858119,
      "kind": "fixed",
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 18907
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 9527
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_shading_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 0.923643,
          "fixture_id": "cal_green_jpeg70",
          "fn": 417,
          "fp": 1244,
          "iou": 0.858119,
          "precision": 0.889814,
          "recall": 0.960145,
          "tp": 10046
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 8900
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 8.75,
      "transform": "clahe_l"
    },
    "lab_grayworld_border_adaptive": {
      "border_fraction": 0.04,
      "calibration_macro_f1": 0.988714,
      "calibration_macro_iou": 0.979716,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.797163,
      "kind": "border",
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "border_median_pct": 21.027273,
          "f1": 1.0,
          "fixture_id": "cal_copper_clean",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 13.667728
        },
        {
          "border_median_pct": 25.007426,
          "f1": 1.0,
          "fixture_id": "cal_red_clean",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 16.254827
        },
        {
          "border_median_pct": 18.792964,
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 12.215427
        },
        {
          "border_median_pct": 23.039332,
          "f1": 1.0,
          "fixture_id": "cal_blue_clean",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 14.975566
        },
        {
          "border_median_pct": 31.152128,
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 20.248883
        },
        {
          "border_median_pct": 26.177064,
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 17.015091
        },
        {
          "border_median_pct": 21.108636,
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 13.720613
        },
        {
          "border_median_pct": 25.081858,
          "f1": 1.0,
          "fixture_id": "cal_red_shading_mild",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 16.303208
        },
        {
          "border_median_pct": 22.189737,
          "f1": 0.887135,
          "fixture_id": "cal_green_jpeg70",
          "iou": 0.797163,
          "precision": 0.797711,
          "recall": 0.99914,
          "threshold_pct": 14.423329
        },
        {
          "border_median_pct": 22.056574,
          "f1": 1.0,
          "fixture_id": "cal_blue_occlusion_mild",
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "threshold_pct": 14.336773
        }
      ],
      "ratio": 0.65,
      "selection_method": "max_calibration_macro_iou_ratio_grid",
      "transform": "gray_world"
    },
    "lab_grayworld_fixed": {
      "calibration_macro_f1": 0.987513,
      "calibration_macro_iou": 0.977798,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.777976,
      "kind": "fixed",
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 18907
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 9527
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_shading_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 0.875126,
          "fixture_id": "cal_green_jpeg70",
          "fn": 7,
          "fp": 2977,
          "iou": 0.777976,
          "precision": 0.778382,
          "recall": 0.999331,
          "tp": 10456
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 8900
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 14.75,
      "transform": "gray_world"
    },
    "lab_grayworld_l_fixed": {
      "calibration_macro_f1": 0.648713,
      "calibration_macro_iou": 0.628125,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.0,
      "kind": "fixed",
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 0.0,
          "fixture_id": "cal_red_clean",
          "fn": 10463,
          "fp": 0,
          "iou": 0.0,
          "precision": 0.0,
          "recall": 0.0,
          "tp": 0
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 0.0,
          "fixture_id": "cal_blue_clean",
          "fn": 18907,
          "fp": 0,
          "iou": 0.0,
          "precision": 0.0,
          "recall": 0.0,
          "tp": 0
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 9527
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 0.960298,
          "fixture_id": "cal_red_shading_mild",
          "fn": 799,
          "fp": 0,
          "iou": 0.923628,
          "precision": 1.0,
          "recall": 0.923628,
          "tp": 9663
        },
        {
          "f1": 0.526833,
          "fixture_id": "cal_green_jpeg70",
          "fn": 3,
          "fp": 18786,
          "iou": 0.357619,
          "precision": 0.357656,
          "recall": 0.999713,
          "tp": 10460
        },
        {
          "f1": 0.0,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 8900,
          "fp": 0,
          "iou": 0.0,
          "precision": 0.0,
          "recall": 0.0,
          "tp": 0
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 20.0,
      "transform": "gray_world_l_percentile"
    },
    "lab_grayworld_l_otsu": {
      "calibration_macro_iou": null,
      "kind": "otsu",
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [],
      "selection_method": "unsupervised_per_image_otsu",
      "transform": "gray_world_l_percentile"
    },
    "lab_grayworld_l_std_fixed": {
      "calibration_macro_f1": 0.584621,
      "calibration_macro_iou": 0.512491,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.086007,
      "kind": "fixed",
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 0.307426,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 47138,
          "iou": 0.181632,
          "precision": 0.181632,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 0.158391,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 52646,
          "iou": 0.086007,
          "precision": 0.086007,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 0.494255,
          "fixture_id": "cal_blue_clean",
          "fn": 0,
          "fp": 38693,
          "iou": 0.328247,
          "precision": 0.328247,
          "recall": 1.0,
          "tp": 18907
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 9527
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 0.193738,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 5485,
          "iou": 0.107259,
          "precision": 0.107259,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 0.998852,
          "fixture_id": "cal_red_shading_mild",
          "fn": 24,
          "fp": 0,
          "iou": 0.997706,
          "precision": 1.0,
          "recall": 0.997706,
          "tp": 10438
        },
        {
          "f1": 0.41842,
          "fixture_id": "cal_green_jpeg70",
          "fn": 0,
          "fp": 29086,
          "iou": 0.264558,
          "precision": 0.264558,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 0.275124,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 0,
          "fp": 46898,
          "iou": 0.159504,
          "precision": 0.159504,
          "recall": 1.0,
          "tp": 8900
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 21.75,
      "transform": "gray_world_l_std"
    },
    "lab_grayworld_l_std_otsu": {
      "calibration_macro_iou": null,
      "kind": "otsu",
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [],
      "selection_method": "unsupervised_per_image_otsu",
      "transform": "gray_world_l_std"
    },
    "lab_grayworld_local_fixed": {
      "calibration_macro_f1": 0.705613,
      "calibration_macro_iou": 0.620512,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.104982,
      "kind": "fixed",
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 0.480614,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 22612,
          "iou": 0.316321,
          "precision": 0.316321,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 0.587608,
          "fixture_id": "cal_red_clean",
          "fn": 6110,
          "fp": 0,
          "iou": 0.416037,
          "precision": 1.0,
          "recall": 0.416037,
          "tp": 4353
        },
        {
          "f1": 0.190016,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 42235,
          "iou": 0.104982,
          "precision": 0.104982,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 0.949349,
          "fixture_id": "cal_blue_clean",
          "fn": 14,
          "fp": 2002,
          "iou": 0.903582,
          "precision": 0.904188,
          "recall": 0.99926,
          "tp": 18893
        },
        {
          "f1": 0.945078,
          "fixture_id": "cal_yellow_clean",
          "fn": 992,
          "fp": 0,
          "iou": 0.895875,
          "precision": 1.0,
          "recall": 0.895875,
          "tp": 8535
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 0.382748,
          "fixture_id": "cal_red_shading_mild",
          "fn": 7986,
          "fp": 0,
          "iou": 0.236666,
          "precision": 1.0,
          "recall": 0.236666,
          "tp": 2476
        },
        {
          "f1": 0.54038,
          "fixture_id": "cal_green_jpeg70",
          "fn": 28,
          "fp": 17723,
          "iou": 0.370219,
          "precision": 0.370587,
          "recall": 0.997324,
          "tp": 10435
        },
        {
          "f1": 0.980338,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 0,
          "fp": 357,
          "iou": 0.961435,
          "precision": 0.961435,
          "recall": 1.0,
          "tp": 8900
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 19.25,
      "transform": "gray_world_local_illum"
    },
    "lab_grayworld_otsu": {
      "calibration_macro_iou": null,
      "kind": "otsu",
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [],
      "selection_method": "unsupervised_per_image_otsu",
      "transform": "gray_world"
    },
    "lab_l_percentile_fixed": {
      "calibration_macro_f1": 0.748934,
      "calibration_macro_iou": 0.732392,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.0,
      "kind": "fixed",
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 0.0,
          "fixture_id": "cal_blue_clean",
          "fn": 18907,
          "fp": 0,
          "iou": 0.0,
          "precision": 0.0,
          "recall": 0.0,
          "tp": 0
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 9527
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_shading_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 0.489337,
          "fixture_id": "cal_green_jpeg70",
          "fn": 0,
          "fp": 21838,
          "iou": 0.323922,
          "precision": 0.323922,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 0.0,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 8900,
          "fp": 0,
          "iou": 0.0,
          "precision": 0.0,
          "recall": 0.0,
          "tp": 0
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 20.5,
      "transform": "lab_l_percentile"
    },
    "lab_l_std_fixed": {
      "calibration_macro_f1": 0.707043,
      "calibration_macro_iou": 0.665039,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.0,
      "kind": "fixed",
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 0.307426,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 47138,
          "iou": 0.181632,
          "precision": 0.181632,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 18907
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 9527
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 0.193738,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 5485,
          "iou": 0.107259,
          "precision": 0.107259,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 0.960401,
          "fixture_id": "cal_red_shading_mild",
          "fn": 797,
          "fp": 0,
          "iou": 0.92382,
          "precision": 1.0,
          "recall": 0.92382,
          "tp": 9665
        },
        {
          "f1": 0.608868,
          "fixture_id": "cal_green_jpeg70",
          "fn": 6,
          "fp": 13429,
          "iou": 0.437678,
          "precision": 0.437788,
          "recall": 0.999427,
          "tp": 10457
        },
        {
          "f1": 0.0,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 8900,
          "fp": 0,
          "iou": 0.0,
          "precision": 0.0,
          "recall": 0.0,
          "tp": 0
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 16.0,
      "transform": "lab_l_std"
    },
    "lab_local_illum_fixed": {
      "calibration_macro_f1": 0.897495,
      "calibration_macro_iou": 0.829057,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.549882,
      "kind": "fixed",
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 0.985701,
          "fixture_id": "cal_red_clean",
          "fn": 295,
          "fp": 0,
          "iou": 0.971805,
          "precision": 1.0,
          "recall": 0.971805,
          "tp": 10168
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 0.782769,
          "fixture_id": "cal_blue_clean",
          "fn": 0,
          "fp": 10494,
          "iou": 0.643073,
          "precision": 0.643073,
          "recall": 1.0,
          "tp": 18907
        },
        {
          "f1": 0.786447,
          "fixture_id": "cal_yellow_clean",
          "fn": 3353,
          "fp": 0,
          "iou": 0.648053,
          "precision": 1.0,
          "recall": 0.648053,
          "tp": 6174
        },
        {
          "f1": 0.902271,
          "fixture_id": "cal_magenta_clean",
          "fn": 1863,
          "fp": 0,
          "iou": 0.821944,
          "precision": 1.0,
          "recall": 0.821944,
          "tp": 8600
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 0.860162,
          "fixture_id": "cal_red_shading_mild",
          "fn": 2567,
          "fp": 0,
          "iou": 0.754636,
          "precision": 1.0,
          "recall": 0.754636,
          "tp": 7895
        },
        {
          "f1": 0.709579,
          "fixture_id": "cal_green_jpeg70",
          "fn": 233,
          "fp": 8141,
          "iou": 0.549882,
          "precision": 0.556856,
          "recall": 0.977731,
          "tp": 10230
        },
        {
          "f1": 0.948019,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 0,
          "fp": 976,
          "iou": 0.901175,
          "precision": 0.901175,
          "recall": 1.0,
          "tp": 8900
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 15.0,
      "transform": "local_illum"
    },
    "lab_otsu": {
      "calibration_macro_iou": null,
      "kind": "otsu",
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [],
      "selection_method": "unsupervised_per_image_otsu",
      "transform": "raw"
    },
    "lab_pct": {
      "calibration_macro_f1": 0.998402,
      "calibration_macro_iou": 0.996854,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.968543,
      "kind": "fixed",
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 18907
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 9527
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_shading_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 0.98402,
          "fixture_id": "cal_green_jpeg70",
          "fn": 210,
          "fp": 123,
          "iou": 0.968543,
          "precision": 0.988146,
          "recall": 0.979929,
          "tp": 10253
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 8900
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 8.75,
      "transform": "raw"
    },
    "lab_shades_gray_fixed": {
      "calibration_macro_f1": 0.964718,
      "calibration_macro_iou": 0.947839,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.47839,
      "kind": "fixed",
      "metric": "lab",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 18907
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 9527
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_shading_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 0.647177,
          "fixture_id": "cal_green_jpeg70",
          "fn": 3,
          "fp": 11402,
          "iou": 0.47839,
          "precision": 0.478456,
          "recall": 0.999713,
          "tp": 10460
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 8900
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 21.0,
      "transform": "shades_of_gray"
    },
    "lch_pct": {
      "calibration_macro_f1": 0.998174,
      "calibration_macro_iou": 0.996413,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.964128,
      "kind": "fixed",
      "metric": "lch",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 18907
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 9527
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_shading_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 0.981736,
          "fixture_id": "cal_green_jpeg70",
          "fn": 196,
          "fp": 186,
          "iou": 0.964128,
          "precision": 0.982206,
          "recall": 0.981267,
          "tp": 10267
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 8900
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 10.5,
      "transform": "raw"
    },
    "rgb_pct": {
      "calibration_macro_f1": 0.99988,
      "calibration_macro_iou": 0.999761,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.997612,
      "kind": "fixed",
      "metric": "rgb",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 18907
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 9527
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_shading_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 0.998804,
          "fixture_id": "cal_green_jpeg70",
          "fn": 20,
          "fp": 5,
          "iou": 0.997612,
          "precision": 0.999521,
          "recall": 0.998089,
          "tp": 10443
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 8900
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 12.5,
      "transform": "raw"
    },
    "xyz_pct": {
      "calibration_macro_f1": 0.999655,
      "calibration_macro_iou": 0.999312,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.993123,
      "kind": "fixed",
      "metric": "xyz",
      "multipliers": [
        1.0,
        1.0,
        1.0
      ],
      "per_fixture": [
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_green_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 4954
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 18907
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_yellow_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 9527
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_magenta_clean",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10463
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_copper_small",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 659
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_red_shading_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 10462
        },
        {
          "f1": 0.99655,
          "fixture_id": "cal_green_jpeg70",
          "fn": 65,
          "fp": 7,
          "iou": 0.993123,
          "precision": 0.999327,
          "recall": 0.993788,
          "tp": 10398
        },
        {
          "f1": 1.0,
          "fixture_id": "cal_blue_occlusion_mild",
          "fn": 0,
          "fp": 0,
          "iou": 1.0,
          "precision": 1.0,
          "recall": 1.0,
          "tp": 8900
        }
      ],
      "selection_method": "max_calibration_macro_iou_grid",
      "tolerance_pct": 5.5,
      "transform": "raw"
    }
  },
  "calibration_fixture_ids": [
    "cal_copper_clean",
    "cal_red_clean",
    "cal_green_clean",
    "cal_blue_clean",
    "cal_yellow_clean",
    "cal_magenta_clean",
    "cal_copper_small",
    "cal_red_shading_mild",
    "cal_green_jpeg70",
    "cal_blue_occlusion_mild"
  ],
  "calibration_mask_annotation": "target_mask",
  "calibration_policy": "Fixed tolerances and border threshold ratios are calibrated only on calibration-split fixtures (macro IoU maximization). Otsu uses per-image unsupervised thresholding with no labels. Development/held-out fixtures never contribute to selection.",
  "calibration_split": "calibration",
  "implementation_note": "Clean-room NumPy/OpenCV illumination normalization and adaptive threshold helpers; no upstream scripts were executed and no frozen production recognizer was changed."
}
```

## Aggregate results

| Algorithm | IoU | Precision | Recall | F1 | Accuracy | Pixel AP | Median ms | p95 ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `deltae_pct` | 0.833 | 0.839 | 0.922 | 0.864 | 0.952 | 0.986 | 12.164 | 33.481 |
| `hsl_pct` | 0.707 | 0.712 | 0.748 | 0.722 | 0.929 | 0.980 | 3.385 | 11.187 |
| `hsv_pct` | 0.799 | 0.803 | 0.851 | 0.815 | 0.945 | 0.988 | 4.059 | 13.106 |
| `lab_border_adaptive` | 0.844 | 0.849 | 0.850 | 0.849 | 0.971 | 0.999 | 12.697 | 32.817 |
| `lab_chroma_only_fixed` | 0.740 | 0.753 | 0.783 | 0.761 | 0.954 | 0.996 | 12.341 | 32.458 |
| `lab_clahe_l_fixed` | 0.810 | 0.823 | 0.869 | 0.836 | 0.955 | 0.986 | 13.529 | 34.144 |
| `lab_grayworld_border_adaptive` | 0.841 | 0.851 | 0.880 | 0.860 | 0.966 | 0.969 | 13.553 | 37.135 |
| `lab_grayworld_fixed` | 0.772 | 0.776 | 0.880 | 0.806 | 0.917 | 0.969 | 13.468 | 37.443 |
| `lab_grayworld_l_fixed` | 0.556 | 0.576 | 0.778 | 0.617 | 0.821 | 0.828 | 14.726 | 40.030 |
| `lab_grayworld_l_otsu` | 0.485 | 0.498 | 0.744 | 0.546 | 0.765 | 0.828 | 14.922 | 40.078 |
| `lab_grayworld_l_std_fixed` | 0.393 | 0.395 | 0.926 | 0.484 | 0.505 | 0.749 | 14.301 | 39.709 |
| `lab_grayworld_l_std_otsu` | 0.389 | 0.394 | 0.712 | 0.452 | 0.634 | 0.749 | 14.340 | 40.299 |
| `lab_grayworld_local_fixed` | 0.442 | 0.583 | 0.826 | 0.551 | 0.700 | 0.897 | 18.718 | 61.870 |
| `lab_grayworld_otsu` | 0.524 | 0.525 | 0.680 | 0.563 | 0.851 | 0.969 | 13.596 | 38.078 |
| `lab_l_percentile_fixed` | 0.547 | 0.553 | 0.877 | 0.617 | 0.745 | 0.814 | 13.792 | 36.989 |
| `lab_l_std_fixed` | 0.465 | 0.475 | 0.818 | 0.533 | 0.692 | 0.749 | 13.371 | 36.887 |
| `lab_local_illum_fixed` | 0.592 | 0.699 | 0.878 | 0.696 | 0.805 | 0.937 | 17.518 | 58.589 |
| `lab_otsu` | 0.778 | 0.778 | 0.883 | 0.805 | 0.926 | 0.999 | 12.568 | 34.207 |
| `lab_pct` | 0.852 | 0.857 | 0.894 | 0.867 | 0.965 | 0.999 | 12.312 | 32.977 |
| `lab_shades_gray_fixed` | 0.658 | 0.664 | 0.994 | 0.725 | 0.757 | 0.990 | 14.414 | 41.176 |
| `lch_pct` | 0.816 | 0.820 | 0.894 | 0.841 | 0.947 | 0.999 | 12.399 | 35.311 |
| `rgb_pct` | 0.838 | 0.850 | 0.886 | 0.858 | 0.957 | 0.973 | 2.883 | 7.467 |
| `xyz_pct` | 0.673 | 0.727 | 0.713 | 0.704 | 0.936 | 0.960 | 12.400 | 34.489 |

### Algorithm descriptions

- `deltae_pct`: Phase 2 raw fixed-threshold Simba-style DeltaE baseline.
- `hsl_pct`: Phase 2 raw fixed-threshold HSL baseline.
- `hsv_pct`: Phase 2 raw fixed-threshold HSV baseline.
- `lab_border_adaptive`: Adaptive threshold = calibrated ratio x per-image border median LAB distance.
- `lab_chroma_only_fixed`: Fixed-threshold LAB distance using only a*/b* chroma (L downweighted to zero).
- `lab_clahe_l_fixed`: LAB distance after CLAHE on lightness only.
- `lab_grayworld_border_adaptive`: Adaptive border-ratio threshold after gray-world balancing.
- `lab_grayworld_fixed`: LAB with fixed tolerance after gray-world channel balancing.
- `lab_grayworld_l_fixed`: LAB distance after gray-world plus lightness percentile stretch.
- `lab_grayworld_l_otsu`: Per-image Otsu threshold after gray-world + lightness percentile normalization.
- `lab_grayworld_l_std_fixed`: LAB distance after gray-world plus lightness standardization.
- `lab_grayworld_l_std_otsu`: Per-image Otsu threshold after gray-world + lightness standardization.
- `lab_grayworld_local_fixed`: LAB distance after gray-world plus local illumination flattening.
- `lab_grayworld_otsu`: Per-image Otsu threshold after gray-world balancing.
- `lab_l_percentile_fixed`: LAB distance after 2-98% lightness percentile stretch (a/b preserved).
- `lab_l_std_fixed`: LAB distance after lightness standardization to fixed mean/std (a/b preserved).
- `lab_local_illum_fixed`: LAB distance after low-frequency spatial illumination flattening.
- `lab_otsu`: Per-image Otsu threshold on raw LAB distance map.
- `lab_pct`: Phase 2 raw fixed-threshold LAB baseline.
- `lab_shades_gray_fixed`: LAB with fixed tolerance after p=6 shades-of-gray balancing.
- `lch_pct`: Phase 2 raw fixed-threshold LCh baseline.
- `rgb_pct`: Phase 2 raw fixed-threshold RGB baseline.
- `xyz_pct`: Phase 2 raw fixed-threshold XYZ baseline.

## Per-fixture results

| Fixture | Algorithm | IoU | Precision | Recall | F1 | Pixel AP | Median ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `cal_copper_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.332 |
| `cal_copper_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.625 |
| `cal_copper_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 5.633 |
| `cal_copper_clean` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.337 |
| `cal_copper_clean` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.255 |
| `cal_copper_clean` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.027 |
| `cal_copper_clean` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.441 |
| `cal_copper_clean` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 17.862 |
| `cal_copper_clean` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.092 |
| `cal_copper_clean` | `lab_grayworld_l_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 16.639 |
| `cal_copper_clean` | `lab_grayworld_l_std_fixed` | 0.182 | 0.182 | 1.000 | 0.307 | 0.182 | 15.759 |
| `cal_copper_clean` | `lab_grayworld_l_std_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 0.182 | 16.454 |
| `cal_copper_clean` | `lab_grayworld_local_fixed` | 0.316 | 0.316 | 1.000 | 0.481 | 1.000 | 21.661 |
| `cal_copper_clean` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 14.443 |
| `cal_copper_clean` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.270 |
| `cal_copper_clean` | `lab_l_std_fixed` | 0.182 | 0.182 | 1.000 | 0.307 | 1.000 | 14.642 |
| `cal_copper_clean` | `lab_local_illum_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 18.813 |
| `cal_copper_clean` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.909 |
| `cal_copper_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.443 |
| `cal_copper_clean` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.956 |
| `cal_copper_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.669 |
| `cal_copper_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.417 |
| `cal_copper_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.955 |
| `cal_red_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.333 |
| `cal_red_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.280 |
| `cal_red_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.864 |
| `cal_red_clean` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.526 |
| `cal_red_clean` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.947 |
| `cal_red_clean` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.119 |
| `cal_red_clean` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.845 |
| `cal_red_clean` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.580 |
| `cal_red_clean` | `lab_grayworld_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 17.092 |
| `cal_red_clean` | `lab_grayworld_l_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 16.016 |
| `cal_red_clean` | `lab_grayworld_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.244 |
| `cal_red_clean` | `lab_grayworld_l_std_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 15.523 |
| `cal_red_clean` | `lab_grayworld_local_fixed` | 0.416 | 1.000 | 0.416 | 0.588 | 1.000 | 19.841 |
| `cal_red_clean` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 14.515 |
| `cal_red_clean` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.904 |
| `cal_red_clean` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.835 |
| `cal_red_clean` | `lab_local_illum_fixed` | 0.972 | 1.000 | 0.972 | 0.986 | 1.000 | 18.742 |
| `cal_red_clean` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.869 |
| `cal_red_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.954 |
| `cal_red_clean` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 16.093 |
| `cal_red_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.735 |
| `cal_red_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.384 |
| `cal_red_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.023 |
| `cal_green_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.379 |
| `cal_green_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.860 |
| `cal_green_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.314 |
| `cal_green_clean` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.283 |
| `cal_green_clean` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.811 |
| `cal_green_clean` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.253 |
| `cal_green_clean` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.867 |
| `cal_green_clean` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.419 |
| `cal_green_clean` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.832 |
| `cal_green_clean` | `lab_grayworld_l_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.078 |
| `cal_green_clean` | `lab_grayworld_l_std_fixed` | 0.086 | 0.086 | 1.000 | 0.158 | 0.086 | 15.290 |
| `cal_green_clean` | `lab_grayworld_l_std_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 0.086 | 15.345 |
| `cal_green_clean` | `lab_grayworld_local_fixed` | 0.105 | 0.105 | 1.000 | 0.190 | 1.000 | 19.969 |
| `cal_green_clean` | `lab_grayworld_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.306 |
| `cal_green_clean` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.536 |
| `cal_green_clean` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.007 |
| `cal_green_clean` | `lab_local_illum_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 18.194 |
| `cal_green_clean` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.480 |
| `cal_green_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.460 |
| `cal_green_clean` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.147 |
| `cal_green_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.070 |
| `cal_green_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.774 |
| `cal_green_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.562 |
| `cal_blue_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.076 |
| `cal_blue_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.763 |
| `cal_blue_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.260 |
| `cal_blue_clean` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.966 |
| `cal_blue_clean` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.388 |
| `cal_blue_clean` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.565 |
| `cal_blue_clean` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.924 |
| `cal_blue_clean` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.575 |
| `cal_blue_clean` | `lab_grayworld_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.328 | 14.391 |
| `cal_blue_clean` | `lab_grayworld_l_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 0.328 | 14.196 |
| `cal_blue_clean` | `lab_grayworld_l_std_fixed` | 0.328 | 0.328 | 1.000 | 0.494 | 1.000 | 15.322 |
| `cal_blue_clean` | `lab_grayworld_l_std_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.773 |
| `cal_blue_clean` | `lab_grayworld_local_fixed` | 0.904 | 0.904 | 0.999 | 0.949 | 1.000 | 18.764 |
| `cal_blue_clean` | `lab_grayworld_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.568 |
| `cal_blue_clean` | `lab_l_percentile_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.328 | 14.502 |
| `cal_blue_clean` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.407 |
| `cal_blue_clean` | `lab_local_illum_fixed` | 0.643 | 0.643 | 1.000 | 0.783 | 0.999 | 18.679 |
| `cal_blue_clean` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.607 |
| `cal_blue_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.101 |
| `cal_blue_clean` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.147 |
| `cal_blue_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.675 |
| `cal_blue_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.174 |
| `cal_blue_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.270 |
| `cal_yellow_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 33.731 |
| `cal_yellow_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.262 |
| `cal_yellow_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.301 |
| `cal_yellow_clean` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 32.348 |
| `cal_yellow_clean` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 32.487 |
| `cal_yellow_clean` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 34.652 |
| `cal_yellow_clean` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 37.369 |
| `cal_yellow_clean` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 37.990 |
| `cal_yellow_clean` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 40.186 |
| `cal_yellow_clean` | `lab_grayworld_l_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 40.241 |
| `cal_yellow_clean` | `lab_grayworld_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 39.440 |
| `cal_yellow_clean` | `lab_grayworld_l_std_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 38.059 |
| `cal_yellow_clean` | `lab_grayworld_local_fixed` | 0.896 | 1.000 | 0.896 | 0.945 | 1.000 | 59.028 |
| `cal_yellow_clean` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 37.069 |
| `cal_yellow_clean` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 35.445 |
| `cal_yellow_clean` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 35.295 |
| `cal_yellow_clean` | `lab_local_illum_fixed` | 0.648 | 1.000 | 0.648 | 0.786 | 1.000 | 56.944 |
| `cal_yellow_clean` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 34.129 |
| `cal_yellow_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 32.662 |
| `cal_yellow_clean` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 41.255 |
| `cal_yellow_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 34.621 |
| `cal_yellow_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 7.062 |
| `cal_yellow_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 31.590 |
| `cal_magenta_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.963 |
| `cal_magenta_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.952 |
| `cal_magenta_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.701 |
| `cal_magenta_clean` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.534 |
| `cal_magenta_clean` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.432 |
| `cal_magenta_clean` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.774 |
| `cal_magenta_clean` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.264 |
| `cal_magenta_clean` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.581 |
| `cal_magenta_clean` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.758 |
| `cal_magenta_clean` | `lab_grayworld_l_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.506 |
| `cal_magenta_clean` | `lab_grayworld_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.054 |
| `cal_magenta_clean` | `lab_grayworld_l_std_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 15.303 |
| `cal_magenta_clean` | `lab_grayworld_local_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 18.399 |
| `cal_magenta_clean` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 14.660 |
| `cal_magenta_clean` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.058 |
| `cal_magenta_clean` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.499 |
| `cal_magenta_clean` | `lab_local_illum_fixed` | 0.822 | 1.000 | 0.822 | 0.902 | 1.000 | 17.960 |
| `cal_magenta_clean` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.379 |
| `cal_magenta_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.481 |
| `cal_magenta_clean` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.242 |
| `cal_magenta_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.650 |
| `cal_magenta_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.016 |
| `cal_magenta_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.206 |
| `cal_copper_small` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.916 |
| `cal_copper_small` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.300 |
| `cal_copper_small` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.379 |
| `cal_copper_small` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.907 |
| `cal_copper_small` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.831 |
| `cal_copper_small` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.146 |
| `cal_copper_small` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.002 |
| `cal_copper_small` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.033 |
| `cal_copper_small` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.191 |
| `cal_copper_small` | `lab_grayworld_l_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.202 |
| `cal_copper_small` | `lab_grayworld_l_std_fixed` | 0.107 | 0.107 | 1.000 | 0.194 | 0.107 | 1.138 |
| `cal_copper_small` | `lab_grayworld_l_std_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 0.107 | 1.223 |
| `cal_copper_small` | `lab_grayworld_local_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.280 |
| `cal_copper_small` | `lab_grayworld_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.044 |
| `cal_copper_small` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.086 |
| `cal_copper_small` | `lab_l_std_fixed` | 0.107 | 0.107 | 1.000 | 0.194 | 0.107 | 1.071 |
| `cal_copper_small` | `lab_local_illum_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.116 |
| `cal_copper_small` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.915 |
| `cal_copper_small` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.826 |
| `cal_copper_small` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.088 |
| `cal_copper_small` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.030 |
| `cal_copper_small` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.186 |
| `cal_copper_small` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.846 |
| `cal_red_shading_mild` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.119 |
| `cal_red_shading_mild` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.141 |
| `cal_red_shading_mild` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.755 |
| `cal_red_shading_mild` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.400 |
| `cal_red_shading_mild` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.172 |
| `cal_red_shading_mild` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.549 |
| `cal_red_shading_mild` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.655 |
| `cal_red_shading_mild` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.401 |
| `cal_red_shading_mild` | `lab_grayworld_l_fixed` | 0.924 | 1.000 | 0.924 | 0.960 | 1.000 | 14.425 |
| `cal_red_shading_mild` | `lab_grayworld_l_otsu` | 0.924 | 1.000 | 0.924 | 0.960 | 1.000 | 15.347 |
| `cal_red_shading_mild` | `lab_grayworld_l_std_fixed` | 0.998 | 1.000 | 0.998 | 0.999 | 1.000 | 15.281 |
| `cal_red_shading_mild` | `lab_grayworld_l_std_otsu` | 0.924 | 1.000 | 0.924 | 0.960 | 1.000 | 14.830 |
| `cal_red_shading_mild` | `lab_grayworld_local_fixed` | 0.237 | 1.000 | 0.237 | 0.383 | 1.000 | 19.296 |
| `cal_red_shading_mild` | `lab_grayworld_otsu` | 0.999 | 1.000 | 0.999 | 1.000 | 1.000 | 12.851 |
| `cal_red_shading_mild` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.189 |
| `cal_red_shading_mild` | `lab_l_std_fixed` | 0.924 | 1.000 | 0.924 | 0.960 | 1.000 | 13.250 |
| `cal_red_shading_mild` | `lab_local_illum_fixed` | 0.755 | 1.000 | 0.755 | 0.860 | 1.000 | 17.925 |
| `cal_red_shading_mild` | `lab_otsu` | 0.999 | 1.000 | 0.999 | 0.999 | 1.000 | 13.186 |
| `cal_red_shading_mild` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.247 |
| `cal_red_shading_mild` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.438 |
| `cal_red_shading_mild` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.428 |
| `cal_red_shading_mild` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.088 |
| `cal_red_shading_mild` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.462 |
| `cal_green_jpeg70` | `deltae_pct` | 0.989 | 0.995 | 0.994 | 0.994 | 1.000 | 12.681 |
| `cal_green_jpeg70` | `hsl_pct` | 0.948 | 0.980 | 0.967 | 0.973 | 0.996 | 3.842 |
| `cal_green_jpeg70` | `hsv_pct` | 0.960 | 0.990 | 0.970 | 0.980 | 0.997 | 4.273 |
| `cal_green_jpeg70` | `lab_border_adaptive` | 0.967 | 0.989 | 0.977 | 0.983 | 0.999 | 13.456 |
| `cal_green_jpeg70` | `lab_chroma_only_fixed` | 0.907 | 0.964 | 0.938 | 0.951 | 0.991 | 13.112 |
| `cal_green_jpeg70` | `lab_clahe_l_fixed` | 0.858 | 0.890 | 0.960 | 0.924 | 0.969 | 14.927 |
| `cal_green_jpeg70` | `lab_grayworld_border_adaptive` | 0.797 | 0.798 | 0.999 | 0.887 | 0.998 | 13.543 |
| `cal_green_jpeg70` | `lab_grayworld_fixed` | 0.778 | 0.778 | 0.999 | 0.875 | 0.998 | 14.050 |
| `cal_green_jpeg70` | `lab_grayworld_l_fixed` | 0.358 | 0.358 | 1.000 | 0.527 | 0.654 | 15.024 |
| `cal_green_jpeg70` | `lab_grayworld_l_otsu` | 0.358 | 0.358 | 1.000 | 0.527 | 0.654 | 15.511 |
| `cal_green_jpeg70` | `lab_grayworld_l_std_fixed` | 0.265 | 0.265 | 1.000 | 0.418 | 0.794 | 15.019 |
| `cal_green_jpeg70` | `lab_grayworld_l_std_otsu` | 0.375 | 0.375 | 1.000 | 0.545 | 0.794 | 14.740 |
| `cal_green_jpeg70` | `lab_grayworld_local_fixed` | 0.370 | 0.371 | 0.997 | 0.540 | 0.746 | 19.508 |
| `cal_green_jpeg70` | `lab_grayworld_otsu` | 0.865 | 0.868 | 0.996 | 0.928 | 0.998 | 15.043 |
| `cal_green_jpeg70` | `lab_l_percentile_fixed` | 0.324 | 0.324 | 1.000 | 0.489 | 0.627 | 14.642 |
| `cal_green_jpeg70` | `lab_l_std_fixed` | 0.438 | 0.438 | 0.999 | 0.609 | 0.768 | 13.589 |
| `cal_green_jpeg70` | `lab_local_illum_fixed` | 0.550 | 0.557 | 0.978 | 0.710 | 0.767 | 17.585 |
| `cal_green_jpeg70` | `lab_otsu` | 0.856 | 0.857 | 0.998 | 0.922 | 0.999 | 12.957 |
| `cal_green_jpeg70` | `lab_pct` | 0.969 | 0.988 | 0.980 | 0.984 | 0.999 | 15.095 |
| `cal_green_jpeg70` | `lab_shades_gray_fixed` | 0.478 | 0.478 | 1.000 | 0.647 | 0.994 | 14.455 |
| `cal_green_jpeg70` | `lch_pct` | 0.964 | 0.982 | 0.981 | 0.982 | 0.998 | 13.220 |
| `cal_green_jpeg70` | `rgb_pct` | 0.998 | 1.000 | 0.998 | 0.999 | 1.000 | 3.246 |
| `cal_green_jpeg70` | `xyz_pct` | 0.993 | 0.999 | 0.994 | 0.997 | 1.000 | 13.022 |
| `cal_blue_occlusion_mild` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.484 |
| `cal_blue_occlusion_mild` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.305 |
| `cal_blue_occlusion_mild` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.393 |
| `cal_blue_occlusion_mild` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.834 |
| `cal_blue_occlusion_mild` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.154 |
| `cal_blue_occlusion_mild` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.710 |
| `cal_blue_occlusion_mild` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.444 |
| `cal_blue_occlusion_mild` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.008 |
| `cal_blue_occlusion_mild` | `lab_grayworld_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.160 | 15.752 |
| `cal_blue_occlusion_mild` | `lab_grayworld_l_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 0.160 | 15.768 |
| `cal_blue_occlusion_mild` | `lab_grayworld_l_std_fixed` | 0.160 | 0.160 | 1.000 | 0.275 | 0.160 | 14.364 |
| `cal_blue_occlusion_mild` | `lab_grayworld_l_std_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 0.160 | 14.907 |
| `cal_blue_occlusion_mild` | `lab_grayworld_local_fixed` | 0.961 | 0.961 | 1.000 | 0.980 | 1.000 | 18.501 |
| `cal_blue_occlusion_mild` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 14.149 |
| `cal_blue_occlusion_mild` | `lab_l_percentile_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.157 | 14.164 |
| `cal_blue_occlusion_mild` | `lab_l_std_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.163 | 13.745 |
| `cal_blue_occlusion_mild` | `lab_local_illum_fixed` | 0.901 | 0.901 | 1.000 | 0.948 | 0.958 | 19.122 |
| `cal_blue_occlusion_mild` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.920 |
| `cal_blue_occlusion_mild` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.462 |
| `cal_blue_occlusion_mild` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.074 |
| `cal_blue_occlusion_mild` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.429 |
| `cal_blue_occlusion_mild` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.520 |
| `cal_blue_occlusion_mild` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.289 |
| `dev_cyan_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.359 |
| `dev_cyan_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.443 |
| `dev_cyan_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.179 |
| `dev_cyan_clean` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.128 |
| `dev_cyan_clean` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.016 |
| `dev_cyan_clean` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.850 |
| `dev_cyan_clean` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.799 |
| `dev_cyan_clean` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.292 |
| `dev_cyan_clean` | `lab_grayworld_l_fixed` | 0.957 | 0.957 | 1.000 | 0.978 | 1.000 | 14.376 |
| `dev_cyan_clean` | `lab_grayworld_l_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.243 |
| `dev_cyan_clean` | `lab_grayworld_l_std_fixed` | 0.186 | 0.186 | 1.000 | 0.314 | 1.000 | 15.972 |
| `dev_cyan_clean` | `lab_grayworld_l_std_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.411 |
| `dev_cyan_clean` | `lab_grayworld_local_fixed` | 0.237 | 0.237 | 1.000 | 0.384 | 1.000 | 19.111 |
| `dev_cyan_clean` | `lab_grayworld_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.927 |
| `dev_cyan_clean` | `lab_l_percentile_fixed` | 0.957 | 0.957 | 1.000 | 0.978 | 1.000 | 14.066 |
| `dev_cyan_clean` | `lab_l_std_fixed` | 0.186 | 0.186 | 1.000 | 0.314 | 1.000 | 13.597 |
| `dev_cyan_clean` | `lab_local_illum_fixed` | 0.608 | 0.608 | 1.000 | 0.756 | 1.000 | 18.762 |
| `dev_cyan_clean` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.678 |
| `dev_cyan_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.794 |
| `dev_cyan_clean` | `lab_shades_gray_fixed` | 0.957 | 0.957 | 1.000 | 0.978 | 1.000 | 15.296 |
| `dev_cyan_clean` | `lch_pct` | 0.957 | 0.957 | 1.000 | 0.978 | 1.000 | 12.870 |
| `dev_cyan_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.355 |
| `dev_cyan_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.057 |
| `dev_orange_decoys_close` | `deltae_pct` | 0.964 | 0.964 | 1.000 | 0.982 | 1.000 | 12.959 |
| `dev_orange_decoys_close` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.352 |
| `dev_orange_decoys_close` | `hsv_pct` | 0.964 | 0.964 | 1.000 | 0.982 | 1.000 | 4.394 |
| `dev_orange_decoys_close` | `lab_border_adaptive` | 0.964 | 0.964 | 1.000 | 0.982 | 1.000 | 12.476 |
| `dev_orange_decoys_close` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.236 |
| `dev_orange_decoys_close` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.497 |
| `dev_orange_decoys_close` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.231 |
| `dev_orange_decoys_close` | `lab_grayworld_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.577 |
| `dev_orange_decoys_close` | `lab_grayworld_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 15.200 |
| `dev_orange_decoys_close` | `lab_grayworld_l_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.188 |
| `dev_orange_decoys_close` | `lab_grayworld_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.658 |
| `dev_orange_decoys_close` | `lab_grayworld_l_std_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 14.973 |
| `dev_orange_decoys_close` | `lab_grayworld_local_fixed` | 0.059 | 0.782 | 0.060 | 0.112 | 0.964 | 18.622 |
| `dev_orange_decoys_close` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 14.733 |
| `dev_orange_decoys_close` | `lab_l_percentile_fixed` | 0.964 | 0.964 | 1.000 | 0.982 | 1.000 | 13.797 |
| `dev_orange_decoys_close` | `lab_l_std_fixed` | 0.964 | 0.964 | 1.000 | 0.982 | 1.000 | 14.051 |
| `dev_orange_decoys_close` | `lab_local_illum_fixed` | 0.697 | 0.951 | 0.723 | 0.822 | 0.965 | 17.518 |
| `dev_orange_decoys_close` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.436 |
| `dev_orange_decoys_close` | `lab_pct` | 0.964 | 0.964 | 1.000 | 0.982 | 1.000 | 13.217 |
| `dev_orange_decoys_close` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.658 |
| `dev_orange_decoys_close` | `lch_pct` | 0.964 | 0.964 | 1.000 | 0.982 | 1.000 | 12.204 |
| `dev_orange_decoys_close` | `rgb_pct` | 0.964 | 0.964 | 1.000 | 0.982 | 1.000 | 3.107 |
| `dev_orange_decoys_close` | `xyz_pct` | 0.964 | 0.964 | 1.000 | 0.982 | 1.000 | 12.193 |
| `dev_blue_texture_bg` | `deltae_pct` | 0.930 | 0.930 | 1.000 | 0.964 | 1.000 | 12.975 |
| `dev_blue_texture_bg` | `hsl_pct` | 0.991 | 0.991 | 1.000 | 0.996 | 1.000 | 4.056 |
| `dev_blue_texture_bg` | `hsv_pct` | 0.998 | 0.998 | 1.000 | 0.999 | 1.000 | 4.476 |
| `dev_blue_texture_bg` | `lab_border_adaptive` | 0.998 | 0.998 | 1.000 | 0.999 | 1.000 | 12.972 |
| `dev_blue_texture_bg` | `lab_chroma_only_fixed` | 0.957 | 0.957 | 1.000 | 0.978 | 1.000 | 13.443 |
| `dev_blue_texture_bg` | `lab_clahe_l_fixed` | 0.890 | 0.890 | 1.000 | 0.942 | 0.983 | 14.678 |
| `dev_blue_texture_bg` | `lab_grayworld_border_adaptive` | 0.908 | 0.908 | 1.000 | 0.952 | 0.959 | 13.617 |
| `dev_blue_texture_bg` | `lab_grayworld_fixed` | 0.821 | 0.821 | 1.000 | 0.902 | 0.959 | 15.260 |
| `dev_blue_texture_bg` | `lab_grayworld_l_fixed` | 0.429 | 0.429 | 1.000 | 0.601 | 0.959 | 15.199 |
| `dev_blue_texture_bg` | `lab_grayworld_l_otsu` | 0.429 | 0.429 | 1.000 | 0.601 | 0.959 | 15.826 |
| `dev_blue_texture_bg` | `lab_grayworld_l_std_fixed` | 0.285 | 0.285 | 1.000 | 0.444 | 0.610 | 15.856 |
| `dev_blue_texture_bg` | `lab_grayworld_l_std_otsu` | 0.301 | 0.301 | 1.000 | 0.463 | 0.610 | 15.585 |
| `dev_blue_texture_bg` | `lab_grayworld_local_fixed` | 0.371 | 0.371 | 1.000 | 0.542 | 0.426 | 21.472 |
| `dev_blue_texture_bg` | `lab_grayworld_otsu` | 0.415 | 0.415 | 1.000 | 0.587 | 0.959 | 15.592 |
| `dev_blue_texture_bg` | `lab_l_percentile_fixed` | 0.261 | 0.261 | 1.000 | 0.414 | 1.000 | 16.104 |
| `dev_blue_texture_bg` | `lab_l_std_fixed` | 0.350 | 0.350 | 1.000 | 0.518 | 0.635 | 13.938 |
| `dev_blue_texture_bg` | `lab_local_illum_fixed` | 0.369 | 0.369 | 1.000 | 0.540 | 0.726 | 18.283 |
| `dev_blue_texture_bg` | `lab_otsu` | 0.939 | 0.939 | 1.000 | 0.969 | 1.000 | 13.267 |
| `dev_blue_texture_bg` | `lab_pct` | 0.965 | 0.965 | 1.000 | 0.982 | 1.000 | 13.480 |
| `dev_blue_texture_bg` | `lab_shades_gray_fixed` | 0.377 | 0.377 | 1.000 | 0.548 | 0.950 | 16.529 |
| `dev_blue_texture_bg` | `lch_pct` | 0.902 | 0.902 | 1.000 | 0.949 | 1.000 | 13.838 |
| `dev_blue_texture_bg` | `rgb_pct` | 0.994 | 0.994 | 1.000 | 0.997 | 1.000 | 3.166 |
| `dev_blue_texture_bg` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.889 |
| `dev_green_photo_brick` | `deltae_pct` | 0.668 | 0.668 | 1.000 | 0.801 | 1.000 | 13.266 |
| `dev_green_photo_brick` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.740 |
| `dev_green_photo_brick` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.771 |
| `dev_green_photo_brick` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.551 |
| `dev_green_photo_brick` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.131 |
| `dev_green_photo_brick` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.296 |
| `dev_green_photo_brick` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.981 |
| `dev_green_photo_brick` | `lab_grayworld_fixed` | 0.999 | 0.999 | 1.000 | 1.000 | 1.000 | 14.021 |
| `dev_green_photo_brick` | `lab_grayworld_l_fixed` | 0.262 | 0.262 | 1.000 | 0.416 | 1.000 | 15.583 |
| `dev_green_photo_brick` | `lab_grayworld_l_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.493 |
| `dev_green_photo_brick` | `lab_grayworld_l_std_fixed` | 0.208 | 0.208 | 1.000 | 0.344 | 1.000 | 15.308 |
| `dev_green_photo_brick` | `lab_grayworld_l_std_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 15.236 |
| `dev_green_photo_brick` | `lab_grayworld_local_fixed` | 0.223 | 0.223 | 1.000 | 0.365 | 0.976 | 18.689 |
| `dev_green_photo_brick` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.506 |
| `dev_green_photo_brick` | `lab_l_percentile_fixed` | 0.243 | 0.243 | 1.000 | 0.390 | 1.000 | 14.430 |
| `dev_green_photo_brick` | `lab_l_std_fixed` | 0.792 | 0.792 | 1.000 | 0.884 | 1.000 | 13.786 |
| `dev_green_photo_brick` | `lab_local_illum_fixed` | 0.481 | 0.481 | 1.000 | 0.649 | 1.000 | 17.649 |
| `dev_green_photo_brick` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.697 |
| `dev_green_photo_brick` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.013 |
| `dev_green_photo_brick` | `lab_shades_gray_fixed` | 0.192 | 0.192 | 1.000 | 0.321 | 1.000 | 15.544 |
| `dev_green_photo_brick` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.896 |
| `dev_green_photo_brick` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.925 |
| `dev_green_photo_brick` | `xyz_pct` | 0.750 | 0.750 | 1.000 | 0.857 | 1.000 | 11.768 |
| `dev_red_photo_ferns` | `deltae_pct` | 0.919 | 0.919 | 1.000 | 0.958 | 1.000 | 14.025 |
| `dev_red_photo_ferns` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.094 |
| `dev_red_photo_ferns` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.955 |
| `dev_red_photo_ferns` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.772 |
| `dev_red_photo_ferns` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.725 |
| `dev_red_photo_ferns` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 17.399 |
| `dev_red_photo_ferns` | `lab_grayworld_border_adaptive` | 0.978 | 0.978 | 1.000 | 0.989 | 1.000 | 15.127 |
| `dev_red_photo_ferns` | `lab_grayworld_fixed` | 0.986 | 0.986 | 1.000 | 0.993 | 1.000 | 14.482 |
| `dev_red_photo_ferns` | `lab_grayworld_l_fixed` | 0.807 | 0.807 | 1.000 | 0.893 | 1.000 | 17.659 |
| `dev_red_photo_ferns` | `lab_grayworld_l_otsu` | 0.989 | 0.989 | 1.000 | 0.994 | 1.000 | 16.470 |
| `dev_red_photo_ferns` | `lab_grayworld_l_std_fixed` | 0.584 | 0.584 | 1.000 | 0.737 | 1.000 | 14.086 |
| `dev_red_photo_ferns` | `lab_grayworld_l_std_otsu` | 0.985 | 0.985 | 1.000 | 0.992 | 1.000 | 15.320 |
| `dev_red_photo_ferns` | `lab_grayworld_local_fixed` | 0.692 | 0.692 | 1.000 | 0.818 | 0.998 | 19.300 |
| `dev_red_photo_ferns` | `lab_grayworld_otsu` | 0.992 | 0.992 | 1.000 | 0.996 | 1.000 | 13.611 |
| `dev_red_photo_ferns` | `lab_l_percentile_fixed` | 0.936 | 0.936 | 1.000 | 0.967 | 1.000 | 15.875 |
| `dev_red_photo_ferns` | `lab_l_std_fixed` | 0.988 | 0.988 | 1.000 | 0.994 | 1.000 | 14.480 |
| `dev_red_photo_ferns` | `lab_local_illum_fixed` | 0.989 | 0.989 | 1.000 | 0.994 | 0.998 | 18.870 |
| `dev_red_photo_ferns` | `lab_otsu` | 0.998 | 0.998 | 1.000 | 0.999 | 1.000 | 13.984 |
| `dev_red_photo_ferns` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.271 |
| `dev_red_photo_ferns` | `lab_shades_gray_fixed` | 0.944 | 0.944 | 1.000 | 0.971 | 1.000 | 15.501 |
| `dev_red_photo_ferns` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.220 |
| `dev_red_photo_ferns` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.850 |
| `dev_red_photo_ferns` | `xyz_pct` | 0.999 | 0.999 | 1.000 | 0.999 | 1.000 | 13.669 |
| `dev_copper_photo_grass` | `deltae_pct` | 0.433 | 0.433 | 1.000 | 0.604 | 1.000 | 12.751 |
| `dev_copper_photo_grass` | `hsl_pct` | 0.999 | 0.999 | 1.000 | 1.000 | 1.000 | 3.449 |
| `dev_copper_photo_grass` | `hsv_pct` | 0.999 | 0.999 | 1.000 | 1.000 | 1.000 | 4.083 |
| `dev_copper_photo_grass` | `lab_border_adaptive` | 0.999 | 0.999 | 1.000 | 0.999 | 1.000 | 12.611 |
| `dev_copper_photo_grass` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.223 |
| `dev_copper_photo_grass` | `lab_clahe_l_fixed` | 0.997 | 0.997 | 1.000 | 0.998 | 1.000 | 13.419 |
| `dev_copper_photo_grass` | `lab_grayworld_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 0.215 | 14.377 |
| `dev_copper_photo_grass` | `lab_grayworld_fixed` | 0.166 | 0.166 | 1.000 | 0.285 | 0.215 | 13.165 |
| `dev_copper_photo_grass` | `lab_grayworld_l_fixed` | 0.134 | 0.134 | 1.000 | 0.236 | 0.534 | 16.065 |
| `dev_copper_photo_grass` | `lab_grayworld_l_otsu` | 0.135 | 0.135 | 1.000 | 0.237 | 0.534 | 15.888 |
| `dev_copper_photo_grass` | `lab_grayworld_l_std_fixed` | 0.126 | 0.126 | 1.000 | 0.223 | 0.479 | 15.269 |
| `dev_copper_photo_grass` | `lab_grayworld_l_std_otsu` | 0.137 | 0.137 | 1.000 | 0.242 | 0.479 | 15.954 |
| `dev_copper_photo_grass` | `lab_grayworld_local_fixed` | 0.120 | 0.120 | 1.000 | 0.214 | 0.640 | 20.414 |
| `dev_copper_photo_grass` | `lab_grayworld_otsu` | 0.138 | 0.138 | 1.000 | 0.242 | 0.215 | 15.191 |
| `dev_copper_photo_grass` | `lab_l_percentile_fixed` | 0.172 | 0.172 | 1.000 | 0.293 | 1.000 | 15.039 |
| `dev_copper_photo_grass` | `lab_l_std_fixed` | 0.296 | 0.296 | 1.000 | 0.457 | 1.000 | 14.538 |
| `dev_copper_photo_grass` | `lab_local_illum_fixed` | 0.707 | 0.707 | 1.000 | 0.829 | 0.893 | 18.718 |
| `dev_copper_photo_grass` | `lab_otsu` | 0.144 | 0.144 | 1.000 | 0.251 | 1.000 | 13.002 |
| `dev_copper_photo_grass` | `lab_pct` | 0.994 | 0.994 | 1.000 | 0.997 | 1.000 | 12.780 |
| `dev_copper_photo_grass` | `lab_shades_gray_fixed` | 0.149 | 0.149 | 1.000 | 0.259 | 1.000 | 15.281 |
| `dev_copper_photo_grass` | `lch_pct` | 0.934 | 0.934 | 1.000 | 0.966 | 1.000 | 13.344 |
| `dev_copper_photo_grass` | `rgb_pct` | 0.985 | 0.985 | 1.000 | 0.992 | 1.000 | 2.920 |
| `dev_copper_photo_grass` | `xyz_pct` | 0.976 | 0.976 | 1.000 | 0.988 | 1.000 | 12.775 |
| `dev_magenta_stopmotion_clay` | `deltae_pct` | 0.696 | 0.696 | 1.000 | 0.821 | 1.000 | 13.079 |
| `dev_magenta_stopmotion_clay` | `hsl_pct` | 0.960 | 0.960 | 1.000 | 0.980 | 1.000 | 3.544 |
| `dev_magenta_stopmotion_clay` | `hsv_pct` | 0.954 | 0.954 | 1.000 | 0.976 | 1.000 | 4.883 |
| `dev_magenta_stopmotion_clay` | `lab_border_adaptive` | 0.972 | 0.972 | 1.000 | 0.986 | 1.000 | 13.873 |
| `dev_magenta_stopmotion_clay` | `lab_chroma_only_fixed` | 0.979 | 0.979 | 1.000 | 0.989 | 1.000 | 13.023 |
| `dev_magenta_stopmotion_clay` | `lab_clahe_l_fixed` | 0.963 | 0.963 | 1.000 | 0.981 | 0.999 | 12.890 |
| `dev_magenta_stopmotion_clay` | `lab_grayworld_border_adaptive` | 0.769 | 0.769 | 1.000 | 0.869 | 0.991 | 14.581 |
| `dev_magenta_stopmotion_clay` | `lab_grayworld_fixed` | 0.740 | 0.740 | 1.000 | 0.851 | 0.991 | 14.287 |
| `dev_magenta_stopmotion_clay` | `lab_grayworld_l_fixed` | 0.468 | 0.468 | 1.000 | 0.638 | 0.991 | 15.396 |
| `dev_magenta_stopmotion_clay` | `lab_grayworld_l_otsu` | 0.518 | 0.518 | 1.000 | 0.683 | 0.991 | 14.784 |
| `dev_magenta_stopmotion_clay` | `lab_grayworld_l_std_fixed` | 0.365 | 0.365 | 1.000 | 0.535 | 0.990 | 14.368 |
| `dev_magenta_stopmotion_clay` | `lab_grayworld_l_std_otsu` | 0.480 | 0.480 | 1.000 | 0.648 | 0.990 | 15.658 |
| `dev_magenta_stopmotion_clay` | `lab_grayworld_local_fixed` | 0.432 | 0.432 | 1.000 | 0.604 | 0.827 | 19.056 |
| `dev_magenta_stopmotion_clay` | `lab_grayworld_otsu` | 0.483 | 0.483 | 1.000 | 0.652 | 0.991 | 14.063 |
| `dev_magenta_stopmotion_clay` | `lab_l_percentile_fixed` | 0.299 | 0.299 | 1.000 | 0.460 | 1.000 | 14.918 |
| `dev_magenta_stopmotion_clay` | `lab_l_std_fixed` | 0.429 | 0.429 | 1.000 | 0.601 | 1.000 | 13.404 |
| `dev_magenta_stopmotion_clay` | `lab_local_illum_fixed` | 0.369 | 0.369 | 1.000 | 0.539 | 0.937 | 18.715 |
| `dev_magenta_stopmotion_clay` | `lab_otsu` | 0.895 | 0.895 | 1.000 | 0.945 | 1.000 | 13.429 |
| `dev_magenta_stopmotion_clay` | `lab_pct` | 0.954 | 0.954 | 1.000 | 0.977 | 1.000 | 12.911 |
| `dev_magenta_stopmotion_clay` | `lab_shades_gray_fixed` | 0.319 | 0.319 | 1.000 | 0.484 | 0.999 | 15.084 |
| `dev_magenta_stopmotion_clay` | `lch_pct` | 0.654 | 0.654 | 1.000 | 0.791 | 1.000 | 13.247 |
| `dev_magenta_stopmotion_clay` | `rgb_pct` | 0.955 | 0.955 | 1.000 | 0.977 | 1.000 | 3.243 |
| `dev_magenta_stopmotion_clay` | `xyz_pct` | 0.915 | 0.915 | 1.000 | 0.956 | 1.000 | 13.110 |
| `dev_teal_stopmotion_iguanodon` | `deltae_pct` | 0.203 | 0.203 | 1.000 | 0.337 | 1.000 | 12.889 |
| `dev_teal_stopmotion_iguanodon` | `hsl_pct` | 0.173 | 0.173 | 1.000 | 0.295 | 1.000 | 3.277 |
| `dev_teal_stopmotion_iguanodon` | `hsv_pct` | 0.176 | 0.176 | 1.000 | 0.300 | 1.000 | 4.411 |
| `dev_teal_stopmotion_iguanodon` | `lab_border_adaptive` | 0.998 | 0.998 | 1.000 | 0.999 | 1.000 | 13.130 |
| `dev_teal_stopmotion_iguanodon` | `lab_chroma_only_fixed` | 0.220 | 0.220 | 1.000 | 0.361 | 1.000 | 12.301 |
| `dev_teal_stopmotion_iguanodon` | `lab_clahe_l_fixed` | 0.163 | 0.163 | 1.000 | 0.280 | 0.855 | 13.974 |
| `dev_teal_stopmotion_iguanodon` | `lab_grayworld_border_adaptive` | 0.965 | 0.965 | 1.000 | 0.982 | 1.000 | 15.076 |
| `dev_teal_stopmotion_iguanodon` | `lab_grayworld_fixed` | 0.133 | 0.133 | 1.000 | 0.235 | 1.000 | 14.474 |
| `dev_teal_stopmotion_iguanodon` | `lab_grayworld_l_fixed` | 0.093 | 0.093 | 1.000 | 0.171 | 0.710 | 16.042 |
| `dev_teal_stopmotion_iguanodon` | `lab_grayworld_l_otsu` | 0.182 | 0.182 | 1.000 | 0.309 | 0.710 | 15.370 |
| `dev_teal_stopmotion_iguanodon` | `lab_grayworld_l_std_fixed` | 0.089 | 0.089 | 1.000 | 0.164 | 0.996 | 14.388 |
| `dev_teal_stopmotion_iguanodon` | `lab_grayworld_l_std_otsu` | 0.089 | 0.089 | 1.000 | 0.164 | 0.996 | 14.865 |
| `dev_teal_stopmotion_iguanodon` | `lab_grayworld_local_fixed` | 0.090 | 0.090 | 1.000 | 0.164 | 0.745 | 19.570 |
| `dev_teal_stopmotion_iguanodon` | `lab_grayworld_otsu` | 0.173 | 0.173 | 1.000 | 0.294 | 1.000 | 14.419 |
| `dev_teal_stopmotion_iguanodon` | `lab_l_percentile_fixed` | 0.089 | 0.089 | 1.000 | 0.164 | 0.286 | 13.724 |
| `dev_teal_stopmotion_iguanodon` | `lab_l_std_fixed` | 0.089 | 0.089 | 1.000 | 0.164 | 0.991 | 14.189 |
| `dev_teal_stopmotion_iguanodon` | `lab_local_illum_fixed` | 0.093 | 0.093 | 1.000 | 0.170 | 0.479 | 18.586 |
| `dev_teal_stopmotion_iguanodon` | `lab_otsu` | 0.170 | 0.170 | 1.000 | 0.291 | 1.000 | 13.182 |
| `dev_teal_stopmotion_iguanodon` | `lab_pct` | 0.184 | 0.184 | 1.000 | 0.310 | 1.000 | 12.957 |
| `dev_teal_stopmotion_iguanodon` | `lab_shades_gray_fixed` | 0.089 | 0.089 | 1.000 | 0.164 | 1.000 | 14.930 |
| `dev_teal_stopmotion_iguanodon` | `lch_pct` | 0.175 | 0.175 | 1.000 | 0.298 | 1.000 | 13.228 |
| `dev_teal_stopmotion_iguanodon` | `rgb_pct` | 0.275 | 0.275 | 1.000 | 0.431 | 1.000 | 3.033 |
| `dev_teal_stopmotion_iguanodon` | `xyz_pct` | 0.540 | 0.540 | 1.000 | 0.701 | 1.000 | 13.718 |
| `dev_copper_bright` | `deltae_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.967 | 12.230 |
| `dev_copper_bright` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.923 |
| `dev_copper_bright` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 4.217 |
| `dev_copper_bright` | `lab_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.211 |
| `dev_copper_bright` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.062 |
| `dev_copper_bright` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.534 |
| `dev_copper_bright` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.431 |
| `dev_copper_bright` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.930 |
| `dev_copper_bright` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 16.218 |
| `dev_copper_bright` | `lab_grayworld_l_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.716 |
| `dev_copper_bright` | `lab_grayworld_l_std_fixed` | 0.183 | 0.183 | 1.000 | 0.309 | 1.000 | 15.661 |
| `dev_copper_bright` | `lab_grayworld_l_std_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 15.512 |
| `dev_copper_bright` | `lab_grayworld_local_fixed` | 0.183 | 0.183 | 1.000 | 0.309 | 1.000 | 20.069 |
| `dev_copper_bright` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 14.409 |
| `dev_copper_bright` | `lab_l_percentile_fixed` | 0.958 | 0.958 | 1.000 | 0.978 | 1.000 | 14.375 |
| `dev_copper_bright` | `lab_l_std_fixed` | 0.183 | 0.183 | 1.000 | 0.309 | 1.000 | 15.170 |
| `dev_copper_bright` | `lab_local_illum_fixed` | 0.201 | 0.201 | 1.000 | 0.334 | 1.000 | 20.362 |
| `dev_copper_bright` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.060 |
| `dev_copper_bright` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.339 |
| `dev_copper_bright` | `lab_shades_gray_fixed` | 0.183 | 0.183 | 1.000 | 0.309 | 1.000 | 15.699 |
| `dev_copper_bright` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.306 |
| `dev_copper_bright` | `rgb_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.183 | 2.954 |
| `dev_copper_bright` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.183 | 13.270 |
| `dev_red_dark` | `deltae_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.793 |
| `dev_red_dark` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.556 |
| `dev_red_dark` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 4.473 |
| `dev_red_dark` | `lab_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.190 |
| `dev_red_dark` | `lab_chroma_only_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.896 |
| `dev_red_dark` | `lab_clahe_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 14.384 |
| `dev_red_dark` | `lab_grayworld_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 15.238 |
| `dev_red_dark` | `lab_grayworld_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.947 |
| `dev_red_dark` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.718 |
| `dev_red_dark` | `lab_grayworld_l_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 14.412 |
| `dev_red_dark` | `lab_grayworld_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.960 |
| `dev_red_dark` | `lab_grayworld_l_std_otsu` | 0.190 | 0.190 | 1.000 | 0.319 | 1.000 | 14.377 |
| `dev_red_dark` | `lab_grayworld_local_fixed` | 0.029 | 1.000 | 0.029 | 0.057 | 1.000 | 17.926 |
| `dev_red_dark` | `lab_grayworld_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.719 |
| `dev_red_dark` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.263 |
| `dev_red_dark` | `lab_l_std_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.187 |
| `dev_red_dark` | `lab_local_illum_fixed` | 0.086 | 1.000 | 0.086 | 0.158 | 1.000 | 17.381 |
| `dev_red_dark` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.899 |
| `dev_red_dark` | `lab_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.164 |
| `dev_red_dark` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.956 |
| `dev_red_dark` | `lch_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.774 |
| `dev_red_dark` | `rgb_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 2.576 |
| `dev_red_dark` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.892 | 11.184 |
| `dev_green_gamma_dark` | `deltae_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 10.060 |
| `dev_green_gamma_dark` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.217 |
| `dev_green_gamma_dark` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.750 |
| `dev_green_gamma_dark` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.235 |
| `dev_green_gamma_dark` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.962 |
| `dev_green_gamma_dark` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.599 |
| `dev_green_gamma_dark` | `lab_grayworld_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.078 |
| `dev_green_gamma_dark` | `lab_grayworld_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.296 |
| `dev_green_gamma_dark` | `lab_grayworld_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.242 |
| `dev_green_gamma_dark` | `lab_grayworld_l_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.649 |
| `dev_green_gamma_dark` | `lab_grayworld_l_std_fixed` | 0.331 | 0.331 | 1.000 | 0.497 | 1.000 | 12.534 |
| `dev_green_gamma_dark` | `lab_grayworld_l_std_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.850 |
| `dev_green_gamma_dark` | `lab_grayworld_local_fixed` | 0.083 | 1.000 | 0.083 | 0.153 | 1.000 | 17.604 |
| `dev_green_gamma_dark` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.150 |
| `dev_green_gamma_dark` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.081 |
| `dev_green_gamma_dark` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.369 |
| `dev_green_gamma_dark` | `lab_local_illum_fixed` | 0.530 | 1.000 | 0.530 | 0.693 | 1.000 | 16.525 |
| `dev_green_gamma_dark` | `lab_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.492 |
| `dev_green_gamma_dark` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.749 |
| `dev_green_gamma_dark` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.132 |
| `dev_green_gamma_dark` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.529 |
| `dev_green_gamma_dark` | `rgb_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 2.573 |
| `dev_green_gamma_dark` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 10.795 |
| `dev_blue_warm_cast` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.597 |
| `dev_blue_warm_cast` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.960 |
| `dev_blue_warm_cast` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.133 |
| `dev_blue_warm_cast` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.866 |
| `dev_blue_warm_cast` | `lab_chroma_only_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 10.675 |
| `dev_blue_warm_cast` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.140 |
| `dev_blue_warm_cast` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.978 |
| `dev_blue_warm_cast` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.244 |
| `dev_blue_warm_cast` | `lab_grayworld_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.077 | 13.426 |
| `dev_blue_warm_cast` | `lab_grayworld_l_otsu` | 0.077 | 0.077 | 1.000 | 0.143 | 0.077 | 13.224 |
| `dev_blue_warm_cast` | `lab_grayworld_l_std_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.077 | 13.555 |
| `dev_blue_warm_cast` | `lab_grayworld_l_std_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 0.077 | 13.443 |
| `dev_blue_warm_cast` | `lab_grayworld_local_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 17.008 |
| `dev_blue_warm_cast` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.630 |
| `dev_blue_warm_cast` | `lab_l_percentile_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.077 | 12.191 |
| `dev_blue_warm_cast` | `lab_l_std_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.077 | 11.991 |
| `dev_blue_warm_cast` | `lab_local_illum_fixed` | 0.628 | 1.000 | 0.628 | 0.771 | 1.000 | 17.089 |
| `dev_blue_warm_cast` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.686 |
| `dev_blue_warm_cast` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.434 |
| `dev_blue_warm_cast` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.937 |
| `dev_blue_warm_cast` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.062 |
| `dev_blue_warm_cast` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.574 |
| `dev_blue_warm_cast` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.294 |
| `dev_yellow_cool_cast` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.958 |
| `dev_yellow_cool_cast` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.182 |
| `dev_yellow_cool_cast` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.627 |
| `dev_yellow_cool_cast` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.151 |
| `dev_yellow_cool_cast` | `lab_chroma_only_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 10.949 |
| `dev_yellow_cool_cast` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.579 |
| `dev_yellow_cool_cast` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.709 |
| `dev_yellow_cool_cast` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.797 |
| `dev_yellow_cool_cast` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.060 |
| `dev_yellow_cool_cast` | `lab_grayworld_l_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.607 |
| `dev_yellow_cool_cast` | `lab_grayworld_l_std_fixed` | 0.846 | 0.846 | 1.000 | 0.917 | 1.000 | 13.544 |
| `dev_yellow_cool_cast` | `lab_grayworld_l_std_otsu` | 0.846 | 0.846 | 1.000 | 0.917 | 1.000 | 13.097 |
| `dev_yellow_cool_cast` | `lab_grayworld_local_fixed` | 0.932 | 1.000 | 0.932 | 0.965 | 1.000 | 17.133 |
| `dev_yellow_cool_cast` | `lab_grayworld_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.128 |
| `dev_yellow_cool_cast` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.447 |
| `dev_yellow_cool_cast` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.075 |
| `dev_yellow_cool_cast` | `lab_local_illum_fixed` | 0.367 | 1.000 | 0.367 | 0.537 | 1.000 | 16.337 |
| `dev_yellow_cool_cast` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.436 |
| `dev_yellow_cool_cast` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.875 |
| `dev_yellow_cool_cast` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.221 |
| `dev_yellow_cool_cast` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.332 |
| `dev_yellow_cool_cast` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.640 |
| `dev_yellow_cool_cast` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.222 |
| `dev_magenta_shading_strong` | `deltae_pct` | 0.993 | 0.994 | 1.000 | 0.997 | 1.000 | 11.013 |
| `dev_magenta_shading_strong` | `hsl_pct` | 0.995 | 0.995 | 1.000 | 0.997 | 1.000 | 2.922 |
| `dev_magenta_shading_strong` | `hsv_pct` | 0.999 | 0.999 | 1.000 | 0.999 | 1.000 | 3.818 |
| `dev_magenta_shading_strong` | `lab_border_adaptive` | 0.993 | 0.993 | 1.000 | 0.997 | 1.000 | 12.644 |
| `dev_magenta_shading_strong` | `lab_chroma_only_fixed` | 0.982 | 0.982 | 1.000 | 0.991 | 0.999 | 11.665 |
| `dev_magenta_shading_strong` | `lab_clahe_l_fixed` | 0.947 | 0.957 | 0.989 | 0.973 | 0.994 | 11.888 |
| `dev_magenta_shading_strong` | `lab_grayworld_border_adaptive` | 0.833 | 0.833 | 1.000 | 0.909 | 1.000 | 12.817 |
| `dev_magenta_shading_strong` | `lab_grayworld_fixed` | 0.891 | 0.891 | 1.000 | 0.942 | 1.000 | 12.282 |
| `dev_magenta_shading_strong` | `lab_grayworld_l_fixed` | 0.471 | 0.486 | 0.941 | 0.641 | 0.728 | 13.971 |
| `dev_magenta_shading_strong` | `lab_grayworld_l_otsu` | 0.420 | 0.420 | 1.000 | 0.592 | 0.728 | 13.681 |
| `dev_magenta_shading_strong` | `lab_grayworld_l_std_fixed` | 0.346 | 0.346 | 1.000 | 0.514 | 0.761 | 12.888 |
| `dev_magenta_shading_strong` | `lab_grayworld_l_std_otsu` | 0.379 | 0.379 | 1.000 | 0.550 | 0.761 | 13.355 |
| `dev_magenta_shading_strong` | `lab_grayworld_local_fixed` | 0.536 | 0.538 | 0.994 | 0.698 | 0.725 | 17.379 |
| `dev_magenta_shading_strong` | `lab_grayworld_otsu` | 0.710 | 0.710 | 1.000 | 0.830 | 1.000 | 12.224 |
| `dev_magenta_shading_strong` | `lab_l_percentile_fixed` | 0.357 | 0.357 | 1.000 | 0.526 | 0.713 | 12.958 |
| `dev_magenta_shading_strong` | `lab_l_std_fixed` | 0.474 | 0.474 | 1.000 | 0.643 | 0.650 | 11.553 |
| `dev_magenta_shading_strong` | `lab_local_illum_fixed` | 0.688 | 0.694 | 0.987 | 0.815 | 0.894 | 16.295 |
| `dev_magenta_shading_strong` | `lab_otsu` | 0.873 | 0.873 | 1.000 | 0.932 | 1.000 | 11.204 |
| `dev_magenta_shading_strong` | `lab_pct` | 0.993 | 0.993 | 1.000 | 0.997 | 1.000 | 11.117 |
| `dev_magenta_shading_strong` | `lab_shades_gray_fixed` | 0.534 | 0.534 | 1.000 | 0.696 | 0.998 | 12.495 |
| `dev_magenta_shading_strong` | `lch_pct` | 0.983 | 0.983 | 1.000 | 0.991 | 1.000 | 12.049 |
| `dev_magenta_shading_strong` | `rgb_pct` | 0.912 | 1.000 | 0.912 | 0.954 | 1.000 | 2.406 |
| `dev_magenta_shading_strong` | `xyz_pct` | 0.533 | 1.000 | 0.533 | 0.696 | 0.974 | 11.347 |
| `dev_cyan_vignette` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.568 |
| `dev_cyan_vignette` | `hsl_pct` | 0.997 | 1.000 | 0.997 | 0.999 | 1.000 | 2.874 |
| `dev_cyan_vignette` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.405 |
| `dev_cyan_vignette` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.712 |
| `dev_cyan_vignette` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.165 |
| `dev_cyan_vignette` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.403 |
| `dev_cyan_vignette` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.878 |
| `dev_cyan_vignette` | `lab_grayworld_fixed` | 0.751 | 0.751 | 1.000 | 0.858 | 1.000 | 13.446 |
| `dev_cyan_vignette` | `lab_grayworld_l_fixed` | 0.271 | 0.271 | 1.000 | 0.427 | 1.000 | 14.530 |
| `dev_cyan_vignette` | `lab_grayworld_l_otsu` | 0.549 | 0.549 | 1.000 | 0.708 | 1.000 | 14.902 |
| `dev_cyan_vignette` | `lab_grayworld_l_std_fixed` | 0.190 | 0.190 | 1.000 | 0.319 | 0.835 | 14.415 |
| `dev_cyan_vignette` | `lab_grayworld_l_std_otsu` | 0.192 | 0.192 | 1.000 | 0.322 | 0.835 | 14.574 |
| `dev_cyan_vignette` | `lab_grayworld_local_fixed` | 0.188 | 0.188 | 1.000 | 0.317 | 0.999 | 18.120 |
| `dev_cyan_vignette` | `lab_grayworld_otsu` | 0.962 | 1.000 | 0.962 | 0.981 | 1.000 | 12.544 |
| `dev_cyan_vignette` | `lab_l_percentile_fixed` | 0.214 | 0.214 | 1.000 | 0.353 | 1.000 | 14.689 |
| `dev_cyan_vignette` | `lab_l_std_fixed` | 0.188 | 0.188 | 1.000 | 0.317 | 0.760 | 13.888 |
| `dev_cyan_vignette` | `lab_local_illum_fixed` | 0.208 | 0.208 | 1.000 | 0.344 | 0.991 | 18.494 |
| `dev_cyan_vignette` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.450 |
| `dev_cyan_vignette` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.736 |
| `dev_cyan_vignette` | `lab_shades_gray_fixed` | 0.192 | 0.192 | 1.000 | 0.322 | 1.000 | 14.758 |
| `dev_cyan_vignette` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.434 |
| `dev_cyan_vignette` | `rgb_pct` | 0.996 | 1.000 | 0.996 | 0.998 | 1.000 | 2.998 |
| `dev_cyan_vignette` | `xyz_pct` | 0.370 | 1.000 | 0.370 | 0.540 | 1.000 | 12.357 |
| `dev_red_mixed_light` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 30.263 |
| `dev_red_mixed_light` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 8.857 |
| `dev_red_mixed_light` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.480 |
| `dev_red_mixed_light` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 31.547 |
| `dev_red_mixed_light` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 31.828 |
| `dev_red_mixed_light` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 31.876 |
| `dev_red_mixed_light` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 35.069 |
| `dev_red_mixed_light` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 35.300 |
| `dev_red_mixed_light` | `lab_grayworld_l_fixed` | 0.728 | 1.000 | 0.728 | 0.843 | 0.972 | 37.757 |
| `dev_red_mixed_light` | `lab_grayworld_l_otsu` | 0.814 | 1.000 | 0.814 | 0.898 | 0.972 | 39.700 |
| `dev_red_mixed_light` | `lab_grayworld_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 39.477 |
| `dev_red_mixed_light` | `lab_grayworld_l_std_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 39.459 |
| `dev_red_mixed_light` | `lab_grayworld_local_fixed` | 0.521 | 1.000 | 0.521 | 0.685 | 0.998 | 62.739 |
| `dev_red_mixed_light` | `lab_grayworld_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 38.276 |
| `dev_red_mixed_light` | `lab_l_percentile_fixed` | 0.914 | 0.996 | 0.918 | 0.955 | 0.984 | 36.960 |
| `dev_red_mixed_light` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 37.950 |
| `dev_red_mixed_light` | `lab_local_illum_fixed` | 0.952 | 0.997 | 0.955 | 0.976 | 0.999 | 59.385 |
| `dev_red_mixed_light` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 34.241 |
| `dev_red_mixed_light` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 32.918 |
| `dev_red_mixed_light` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 39.857 |
| `dev_red_mixed_light` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 35.193 |
| `dev_red_mixed_light` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 6.814 |
| `dev_red_mixed_light` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 32.660 |
| `dev_blue_lowcontrast` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.750 |
| `dev_blue_lowcontrast` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.269 |
| `dev_blue_lowcontrast` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.799 |
| `dev_blue_lowcontrast` | `lab_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.412 |
| `dev_blue_lowcontrast` | `lab_chroma_only_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.971 |
| `dev_blue_lowcontrast` | `lab_clahe_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.607 |
| `dev_blue_lowcontrast` | `lab_grayworld_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 14.011 |
| `dev_blue_lowcontrast` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.835 |
| `dev_blue_lowcontrast` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.008 |
| `dev_blue_lowcontrast` | `lab_grayworld_l_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 15.022 |
| `dev_blue_lowcontrast` | `lab_grayworld_l_std_fixed` | 0.187 | 0.187 | 1.000 | 0.315 | 1.000 | 14.003 |
| `dev_blue_lowcontrast` | `lab_grayworld_l_std_otsu` | 0.187 | 0.187 | 1.000 | 0.315 | 1.000 | 14.091 |
| `dev_blue_lowcontrast` | `lab_grayworld_local_fixed` | 0.219 | 0.219 | 1.000 | 0.359 | 1.000 | 20.881 |
| `dev_blue_lowcontrast` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.940 |
| `dev_blue_lowcontrast` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.054 |
| `dev_blue_lowcontrast` | `lab_l_std_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.970 |
| `dev_blue_lowcontrast` | `lab_local_illum_fixed` | 0.897 | 1.000 | 0.897 | 0.946 | 1.000 | 17.262 |
| `dev_blue_lowcontrast` | `lab_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.725 |
| `dev_blue_lowcontrast` | `lab_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.557 |
| `dev_blue_lowcontrast` | `lab_shades_gray_fixed` | 0.187 | 0.187 | 1.000 | 0.315 | 1.000 | 15.940 |
| `dev_blue_lowcontrast` | `lch_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.292 |
| `dev_blue_lowcontrast` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.997 |
| `dev_blue_lowcontrast` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.934 |
| `dev_yellow_saturate` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.904 |
| `dev_yellow_saturate` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 2.973 |
| `dev_yellow_saturate` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.644 |
| `dev_yellow_saturate` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.905 |
| `dev_yellow_saturate` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.546 |
| `dev_yellow_saturate` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.316 |
| `dev_yellow_saturate` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.128 |
| `dev_yellow_saturate` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.542 |
| `dev_yellow_saturate` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.990 |
| `dev_yellow_saturate` | `lab_grayworld_l_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.623 |
| `dev_yellow_saturate` | `lab_grayworld_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.266 |
| `dev_yellow_saturate` | `lab_grayworld_l_std_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.646 |
| `dev_yellow_saturate` | `lab_grayworld_local_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 18.900 |
| `dev_yellow_saturate` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.226 |
| `dev_yellow_saturate` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.505 |
| `dev_yellow_saturate` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.083 |
| `dev_yellow_saturate` | `lab_local_illum_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 18.479 |
| `dev_yellow_saturate` | `lab_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.947 |
| `dev_yellow_saturate` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.509 |
| `dev_yellow_saturate` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.017 |
| `dev_yellow_saturate` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.246 |
| `dev_yellow_saturate` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.847 |
| `dev_yellow_saturate` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.401 |
| `dev_green_desaturate` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.158 |
| `dev_green_desaturate` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.325 |
| `dev_green_desaturate` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 4.012 |
| `dev_green_desaturate` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.697 |
| `dev_green_desaturate` | `lab_chroma_only_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.259 |
| `dev_green_desaturate` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.633 |
| `dev_green_desaturate` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.543 |
| `dev_green_desaturate` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 18.723 |
| `dev_green_desaturate` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.538 |
| `dev_green_desaturate` | `lab_grayworld_l_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 15.678 |
| `dev_green_desaturate` | `lab_grayworld_l_std_fixed` | 0.076 | 0.076 | 1.000 | 0.142 | 0.077 | 16.276 |
| `dev_green_desaturate` | `lab_grayworld_l_std_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 0.077 | 15.312 |
| `dev_green_desaturate` | `lab_grayworld_local_fixed` | 0.836 | 0.836 | 1.000 | 0.911 | 1.000 | 19.054 |
| `dev_green_desaturate` | `lab_grayworld_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.129 |
| `dev_green_desaturate` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 18.424 |
| `dev_green_desaturate` | `lab_l_std_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.077 | 14.276 |
| `dev_green_desaturate` | `lab_local_illum_fixed` | 0.760 | 1.000 | 0.760 | 0.864 | 1.000 | 16.989 |
| `dev_green_desaturate` | `lab_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.232 |
| `dev_green_desaturate` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.988 |
| `dev_green_desaturate` | `lab_shades_gray_fixed` | 0.836 | 0.836 | 1.000 | 0.911 | 1.000 | 13.902 |
| `dev_green_desaturate` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.036 |
| `dev_green_desaturate` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.233 |
| `dev_green_desaturate` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.652 |
| `dev_copper_jpeg20` | `deltae_pct` | 0.938 | 0.946 | 0.991 | 0.968 | 0.998 | 12.859 |
| `dev_copper_jpeg20` | `hsl_pct` | 0.855 | 0.877 | 0.971 | 0.922 | 0.987 | 3.754 |
| `dev_copper_jpeg20` | `hsv_pct` | 0.901 | 0.924 | 0.973 | 0.948 | 0.992 | 4.053 |
| `dev_copper_jpeg20` | `lab_border_adaptive` | 0.938 | 0.992 | 0.946 | 0.968 | 0.994 | 13.093 |
| `dev_copper_jpeg20` | `lab_chroma_only_fixed` | 0.636 | 0.665 | 0.937 | 0.778 | 0.931 | 13.100 |
| `dev_copper_jpeg20` | `lab_clahe_l_fixed` | 0.552 | 0.576 | 0.928 | 0.711 | 0.670 | 13.495 |
| `dev_copper_jpeg20` | `lab_grayworld_border_adaptive` | 0.815 | 0.882 | 0.915 | 0.898 | 0.965 | 14.273 |
| `dev_copper_jpeg20` | `lab_grayworld_fixed` | 0.476 | 0.478 | 0.988 | 0.645 | 0.965 | 13.447 |
| `dev_copper_jpeg20` | `lab_grayworld_l_fixed` | 0.126 | 0.127 | 0.973 | 0.224 | 0.130 | 15.454 |
| `dev_copper_jpeg20` | `lab_grayworld_l_otsu` | 0.128 | 0.130 | 0.916 | 0.227 | 0.130 | 15.499 |
| `dev_copper_jpeg20` | `lab_grayworld_l_std_fixed` | 0.108 | 0.108 | 0.999 | 0.195 | 0.141 | 14.857 |
| `dev_copper_jpeg20` | `lab_grayworld_l_std_otsu` | 0.124 | 0.125 | 0.917 | 0.220 | 0.141 | 15.358 |
| `dev_copper_jpeg20` | `lab_grayworld_local_fixed` | 0.136 | 0.136 | 0.998 | 0.239 | 0.698 | 20.244 |
| `dev_copper_jpeg20` | `lab_grayworld_otsu` | 0.184 | 0.184 | 0.999 | 0.311 | 0.965 | 13.568 |
| `dev_copper_jpeg20` | `lab_l_percentile_fixed` | 0.108 | 0.108 | 1.000 | 0.195 | 0.130 | 13.543 |
| `dev_copper_jpeg20` | `lab_l_std_fixed` | 0.115 | 0.116 | 0.938 | 0.206 | 0.118 | 13.841 |
| `dev_copper_jpeg20` | `lab_local_illum_fixed` | 0.176 | 0.176 | 0.999 | 0.299 | 0.927 | 17.961 |
| `dev_copper_jpeg20` | `lab_otsu` | 0.690 | 0.692 | 0.996 | 0.817 | 0.994 | 13.055 |
| `dev_copper_jpeg20` | `lab_pct` | 0.851 | 0.860 | 0.988 | 0.919 | 0.994 | 12.743 |
| `dev_copper_jpeg20` | `lab_shades_gray_fixed` | 0.107 | 0.107 | 1.000 | 0.194 | 0.940 | 14.459 |
| `dev_copper_jpeg20` | `lch_pct` | 0.737 | 0.740 | 0.994 | 0.849 | 0.995 | 12.251 |
| `dev_copper_jpeg20` | `rgb_pct` | 0.973 | 0.992 | 0.981 | 0.986 | 0.999 | 2.866 |
| `dev_copper_jpeg20` | `xyz_pct` | 0.940 | 0.999 | 0.941 | 0.969 | 0.997 | 12.803 |
| `dev_red_blur_noise` | `deltae_pct` | 0.982 | 1.000 | 0.982 | 0.991 | 1.000 | 12.882 |
| `dev_red_blur_noise` | `hsl_pct` | 0.986 | 1.000 | 0.986 | 0.993 | 1.000 | 3.642 |
| `dev_red_blur_noise` | `hsv_pct` | 0.981 | 1.000 | 0.981 | 0.990 | 1.000 | 4.191 |
| `dev_red_blur_noise` | `lab_border_adaptive` | 0.988 | 1.000 | 0.988 | 0.994 | 1.000 | 13.994 |
| `dev_red_blur_noise` | `lab_chroma_only_fixed` | 0.951 | 1.000 | 0.951 | 0.975 | 1.000 | 13.118 |
| `dev_red_blur_noise` | `lab_clahe_l_fixed` | 0.970 | 0.999 | 0.971 | 0.985 | 1.000 | 13.763 |
| `dev_red_blur_noise` | `lab_grayworld_border_adaptive` | 0.980 | 1.000 | 0.981 | 0.990 | 1.000 | 14.677 |
| `dev_red_blur_noise` | `lab_grayworld_fixed` | 0.943 | 1.000 | 0.943 | 0.971 | 1.000 | 14.253 |
| `dev_red_blur_noise` | `lab_grayworld_l_fixed` | 0.419 | 0.925 | 0.433 | 0.590 | 0.818 | 15.523 |
| `dev_red_blur_noise` | `lab_grayworld_l_otsu` | 0.579 | 0.911 | 0.614 | 0.734 | 0.818 | 16.618 |
| `dev_red_blur_noise` | `lab_grayworld_l_std_fixed` | 0.600 | 0.647 | 0.893 | 0.750 | 0.872 | 14.788 |
| `dev_red_blur_noise` | `lab_grayworld_l_std_otsu` | 0.685 | 0.834 | 0.793 | 0.813 | 0.872 | 14.328 |
| `dev_red_blur_noise` | `lab_grayworld_local_fixed` | 0.247 | 0.816 | 0.261 | 0.396 | 0.746 | 19.454 |
| `dev_red_blur_noise` | `lab_grayworld_otsu` | 0.990 | 0.996 | 0.994 | 0.995 | 1.000 | 14.126 |
| `dev_red_blur_noise` | `lab_l_percentile_fixed` | 0.779 | 0.827 | 0.931 | 0.875 | 0.890 | 14.963 |
| `dev_red_blur_noise` | `lab_l_std_fixed` | 0.569 | 0.910 | 0.603 | 0.726 | 0.894 | 13.942 |
| `dev_red_blur_noise` | `lab_local_illum_fixed` | 0.459 | 0.827 | 0.508 | 0.629 | 0.816 | 17.922 |
| `dev_red_blur_noise` | `lab_otsu` | 0.992 | 0.994 | 0.999 | 0.996 | 1.000 | 13.249 |
| `dev_red_blur_noise` | `lab_pct` | 0.978 | 1.000 | 0.978 | 0.989 | 1.000 | 13.283 |
| `dev_red_blur_noise` | `lab_shades_gray_fixed` | 0.738 | 0.999 | 0.739 | 0.849 | 0.997 | 14.618 |
| `dev_red_blur_noise` | `lch_pct` | 0.982 | 1.000 | 0.982 | 0.991 | 1.000 | 13.784 |
| `dev_red_blur_noise` | `rgb_pct` | 0.963 | 1.000 | 0.963 | 0.981 | 1.000 | 2.963 |
| `dev_red_blur_noise` | `xyz_pct` | 0.940 | 1.000 | 0.940 | 0.969 | 1.000 | 13.370 |
| `dev_blue_occlusion25` | `deltae_pct` | 0.997 | 0.997 | 1.000 | 0.998 | 1.000 | 12.543 |
| `dev_blue_occlusion25` | `hsl_pct` | 0.999 | 0.999 | 1.000 | 1.000 | 1.000 | 3.629 |
| `dev_blue_occlusion25` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.863 |
| `dev_blue_occlusion25` | `lab_border_adaptive` | 0.987 | 0.987 | 1.000 | 0.993 | 1.000 | 13.547 |
| `dev_blue_occlusion25` | `lab_chroma_only_fixed` | 0.967 | 0.967 | 1.000 | 0.983 | 1.000 | 13.999 |
| `dev_blue_occlusion25` | `lab_clahe_l_fixed` | 0.928 | 0.928 | 1.000 | 0.963 | 0.992 | 13.333 |
| `dev_blue_occlusion25` | `lab_grayworld_border_adaptive` | 0.839 | 0.839 | 1.000 | 0.913 | 1.000 | 14.272 |
| `dev_blue_occlusion25` | `lab_grayworld_fixed` | 0.839 | 0.839 | 1.000 | 0.913 | 1.000 | 14.707 |
| `dev_blue_occlusion25` | `lab_grayworld_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.165 | 14.513 |
| `dev_blue_occlusion25` | `lab_grayworld_l_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 0.165 | 15.593 |
| `dev_blue_occlusion25` | `lab_grayworld_l_std_fixed` | 0.207 | 0.207 | 1.000 | 0.343 | 0.397 | 15.016 |
| `dev_blue_occlusion25` | `lab_grayworld_l_std_otsu` | 0.210 | 0.210 | 1.000 | 0.347 | 0.397 | 14.603 |
| `dev_blue_occlusion25` | `lab_grayworld_local_fixed` | 0.424 | 0.424 | 1.000 | 0.595 | 0.689 | 18.158 |
| `dev_blue_occlusion25` | `lab_grayworld_otsu` | 0.670 | 0.670 | 1.000 | 0.802 | 1.000 | 14.602 |
| `dev_blue_occlusion25` | `lab_l_percentile_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.162 | 15.263 |
| `dev_blue_occlusion25` | `lab_l_std_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.324 | 14.486 |
| `dev_blue_occlusion25` | `lab_local_illum_fixed` | 0.553 | 0.553 | 1.000 | 0.712 | 0.926 | 19.305 |
| `dev_blue_occlusion25` | `lab_otsu` | 0.959 | 0.959 | 1.000 | 0.979 | 1.000 | 15.276 |
| `dev_blue_occlusion25` | `lab_pct` | 0.986 | 0.986 | 1.000 | 0.993 | 1.000 | 14.594 |
| `dev_blue_occlusion25` | `lab_shades_gray_fixed` | 0.486 | 0.486 | 1.000 | 0.654 | 0.903 | 15.816 |
| `dev_blue_occlusion25` | `lch_pct` | 0.974 | 0.974 | 1.000 | 0.987 | 1.000 | 14.938 |
| `dev_blue_occlusion25` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.100 |
| `dev_blue_occlusion25` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.809 |
| `dev_green_occlusion50` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.861 |
| `dev_green_occlusion50` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.549 |
| `dev_green_occlusion50` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.840 |
| `dev_green_occlusion50` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.243 |
| `dev_green_occlusion50` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.590 |
| `dev_green_occlusion50` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.231 |
| `dev_green_occlusion50` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.487 |
| `dev_green_occlusion50` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.933 |
| `dev_green_occlusion50` | `lab_grayworld_l_fixed` | 0.726 | 0.726 | 1.000 | 0.841 | 0.894 | 15.770 |
| `dev_green_occlusion50` | `lab_grayworld_l_otsu` | 0.894 | 0.894 | 1.000 | 0.944 | 0.894 | 14.697 |
| `dev_green_occlusion50` | `lab_grayworld_l_std_fixed` | 0.163 | 0.163 | 1.000 | 0.281 | 0.894 | 14.981 |
| `dev_green_occlusion50` | `lab_grayworld_l_std_otsu` | 0.163 | 0.163 | 1.000 | 0.281 | 0.894 | 14.315 |
| `dev_green_occlusion50` | `lab_grayworld_local_fixed` | 0.778 | 0.778 | 1.000 | 0.875 | 0.998 | 20.171 |
| `dev_green_occlusion50` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.035 |
| `dev_green_occlusion50` | `lab_l_percentile_fixed` | 0.620 | 0.620 | 1.000 | 0.765 | 0.894 | 14.621 |
| `dev_green_occlusion50` | `lab_l_std_fixed` | 0.196 | 0.196 | 1.000 | 0.327 | 0.894 | 13.214 |
| `dev_green_occlusion50` | `lab_local_illum_fixed` | 0.985 | 0.985 | 1.000 | 0.992 | 1.000 | 18.125 |
| `dev_green_occlusion50` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.049 |
| `dev_green_occlusion50` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.836 |
| `dev_green_occlusion50` | `lab_shades_gray_fixed` | 0.894 | 0.894 | 1.000 | 0.944 | 1.000 | 14.392 |
| `dev_green_occlusion50` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.096 |
| `dev_green_occlusion50` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.822 |
| `dev_green_occlusion50` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.847 |
| `dev_yellow_tiny` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.905 |
| `dev_yellow_tiny` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.347 |
| `dev_yellow_tiny` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.416 |
| `dev_yellow_tiny` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.979 |
| `dev_yellow_tiny` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.828 |
| `dev_yellow_tiny` | `lab_clahe_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 1.485 |
| `dev_yellow_tiny` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.039 |
| `dev_yellow_tiny` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.995 |
| `dev_yellow_tiny` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.254 |
| `dev_yellow_tiny` | `lab_grayworld_l_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 1.315 |
| `dev_yellow_tiny` | `lab_grayworld_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.099 |
| `dev_yellow_tiny` | `lab_grayworld_l_std_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.183 |
| `dev_yellow_tiny` | `lab_grayworld_local_fixed` | 0.507 | 1.000 | 0.507 | 0.673 | 1.000 | 1.259 |
| `dev_yellow_tiny` | `lab_grayworld_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.098 |
| `dev_yellow_tiny` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.043 |
| `dev_yellow_tiny` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.162 |
| `dev_yellow_tiny` | `lab_local_illum_fixed` | 0.423 | 1.000 | 0.423 | 0.595 | 1.000 | 1.559 |
| `dev_yellow_tiny` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.877 |
| `dev_yellow_tiny` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.892 |
| `dev_yellow_tiny` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.163 |
| `dev_yellow_tiny` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.981 |
| `dev_yellow_tiny` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.228 |
| `dev_yellow_tiny` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.884 |
| `dev_magenta_large` | `deltae_pct` | 0.996 | 0.998 | 0.997 | 0.998 | 1.000 | 94.010 |
| `dev_magenta_large` | `hsl_pct` | 0.986 | 0.997 | 0.989 | 0.993 | 1.000 | 44.572 |
| `dev_magenta_large` | `hsv_pct` | 0.987 | 0.998 | 0.989 | 0.993 | 1.000 | 42.792 |
| `dev_magenta_large` | `lab_border_adaptive` | 0.989 | 0.998 | 0.991 | 0.994 | 1.000 | 78.805 |
| `dev_magenta_large` | `lab_chroma_only_fixed` | 0.969 | 0.998 | 0.971 | 0.984 | 0.998 | 78.414 |
| `dev_magenta_large` | `lab_clahe_l_fixed` | 0.949 | 0.992 | 0.956 | 0.974 | 0.998 | 79.619 |
| `dev_magenta_large` | `lab_grayworld_border_adaptive` | 0.817 | 0.818 | 0.999 | 0.900 | 0.999 | 89.222 |
| `dev_magenta_large` | `lab_grayworld_fixed` | 0.935 | 0.939 | 0.995 | 0.966 | 0.999 | 90.434 |
| `dev_magenta_large` | `lab_grayworld_l_fixed` | 0.650 | 0.650 | 1.000 | 0.788 | 0.999 | 99.215 |
| `dev_magenta_large` | `lab_grayworld_l_otsu` | 0.927 | 0.930 | 0.996 | 0.962 | 0.999 | 95.264 |
| `dev_magenta_large` | `lab_grayworld_l_std_fixed` | 0.407 | 0.407 | 1.000 | 0.579 | 0.969 | 90.461 |
| `dev_magenta_large` | `lab_grayworld_l_std_otsu` | 0.531 | 0.531 | 0.999 | 0.694 | 0.969 | 93.927 |
| `dev_magenta_large` | `lab_grayworld_local_fixed` | 0.461 | 0.474 | 0.942 | 0.631 | 0.618 | 138.557 |
| `dev_magenta_large` | `lab_grayworld_otsu` | 0.930 | 0.934 | 0.996 | 0.964 | 0.999 | 85.504 |
| `dev_magenta_large` | `lab_l_percentile_fixed` | 0.551 | 0.551 | 1.000 | 0.711 | 1.000 | 83.619 |
| `dev_magenta_large` | `lab_l_std_fixed` | 0.657 | 0.658 | 0.998 | 0.793 | 0.951 | 79.686 |
| `dev_magenta_large` | `lab_local_illum_fixed` | 0.465 | 0.574 | 0.709 | 0.635 | 0.659 | 129.305 |
| `dev_magenta_large` | `lab_otsu` | 0.969 | 0.971 | 0.998 | 0.984 | 1.000 | 81.802 |
| `dev_magenta_large` | `lab_pct` | 0.987 | 0.999 | 0.987 | 0.993 | 1.000 | 82.792 |
| `dev_magenta_large` | `lab_shades_gray_fixed` | 0.578 | 0.578 | 1.000 | 0.733 | 0.999 | 92.243 |
| `dev_magenta_large` | `lch_pct` | 0.987 | 0.999 | 0.988 | 0.993 | 0.999 | 89.233 |
| `dev_magenta_large` | `rgb_pct` | 0.991 | 1.000 | 0.991 | 0.995 | 1.000 | 15.905 |
| `dev_magenta_large` | `xyz_pct` | 0.976 | 1.000 | 0.976 | 0.988 | 1.000 | 77.578 |
| `dev_cyan_portrait` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.815 |
| `dev_cyan_portrait` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.623 |
| `dev_cyan_portrait` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.726 |
| `dev_cyan_portrait` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.969 |
| `dev_cyan_portrait` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.032 |
| `dev_cyan_portrait` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.594 |
| `dev_cyan_portrait` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.868 |
| `dev_cyan_portrait` | `lab_grayworld_fixed` | 0.095 | 0.095 | 1.000 | 0.174 | 1.000 | 14.017 |
| `dev_cyan_portrait` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.218 |
| `dev_cyan_portrait` | `lab_grayworld_l_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 15.064 |
| `dev_cyan_portrait` | `lab_grayworld_l_std_fixed` | 0.092 | 0.092 | 1.000 | 0.169 | 1.000 | 15.126 |
| `dev_cyan_portrait` | `lab_grayworld_l_std_otsu` | 0.095 | 0.095 | 1.000 | 0.174 | 1.000 | 15.229 |
| `dev_cyan_portrait` | `lab_grayworld_local_fixed` | 0.094 | 0.094 | 1.000 | 0.172 | 1.000 | 18.955 |
| `dev_cyan_portrait` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.928 |
| `dev_cyan_portrait` | `lab_l_percentile_fixed` | 0.842 | 0.842 | 1.000 | 0.915 | 1.000 | 13.627 |
| `dev_cyan_portrait` | `lab_l_std_fixed` | 0.095 | 0.095 | 1.000 | 0.173 | 0.095 | 14.444 |
| `dev_cyan_portrait` | `lab_local_illum_fixed` | 0.094 | 0.094 | 1.000 | 0.171 | 1.000 | 17.650 |
| `dev_cyan_portrait` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.446 |
| `dev_cyan_portrait` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.181 |
| `dev_cyan_portrait` | `lab_shades_gray_fixed` | 0.095 | 0.095 | 1.000 | 0.173 | 1.000 | 14.371 |
| `dev_cyan_portrait` | `lch_pct` | 0.842 | 0.842 | 1.000 | 0.915 | 1.000 | 12.682 |
| `dev_cyan_portrait` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.762 |
| `dev_cyan_portrait` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.989 |
| `dev_copper_vfx_synth` | `deltae_pct` | 0.987 | 0.987 | 1.000 | 0.993 | 1.000 | 12.864 |
| `dev_copper_vfx_synth` | `hsl_pct` | 0.985 | 0.998 | 0.987 | 0.993 | 1.000 | 3.427 |
| `dev_copper_vfx_synth` | `hsv_pct` | 0.993 | 0.999 | 0.994 | 0.997 | 1.000 | 4.469 |
| `dev_copper_vfx_synth` | `lab_border_adaptive` | 0.995 | 1.000 | 0.995 | 0.997 | 1.000 | 12.525 |
| `dev_copper_vfx_synth` | `lab_chroma_only_fixed` | 0.928 | 0.953 | 0.973 | 0.963 | 0.992 | 13.471 |
| `dev_copper_vfx_synth` | `lab_clahe_l_fixed` | 0.886 | 0.931 | 0.948 | 0.940 | 0.976 | 14.718 |
| `dev_copper_vfx_synth` | `lab_grayworld_border_adaptive` | 0.974 | 0.977 | 0.997 | 0.987 | 1.000 | 15.691 |
| `dev_copper_vfx_synth` | `lab_grayworld_fixed` | 0.838 | 0.838 | 1.000 | 0.912 | 1.000 | 13.424 |
| `dev_copper_vfx_synth` | `lab_grayworld_l_fixed` | 0.115 | 0.115 | 0.998 | 0.206 | 0.599 | 15.667 |
| `dev_copper_vfx_synth` | `lab_grayworld_l_otsu` | 0.159 | 0.160 | 0.970 | 0.274 | 0.599 | 15.846 |
| `dev_copper_vfx_synth` | `lab_grayworld_l_std_fixed` | 0.077 | 0.077 | 1.000 | 0.144 | 0.080 | 14.827 |
| `dev_copper_vfx_synth` | `lab_grayworld_l_std_otsu` | 0.031 | 0.035 | 0.214 | 0.061 | 0.080 | 14.971 |
| `dev_copper_vfx_synth` | `lab_grayworld_local_fixed` | 0.125 | 0.125 | 1.000 | 0.222 | 0.997 | 19.570 |
| `dev_copper_vfx_synth` | `lab_grayworld_otsu` | 0.986 | 0.991 | 0.995 | 0.993 | 1.000 | 14.761 |
| `dev_copper_vfx_synth` | `lab_l_percentile_fixed` | 0.091 | 0.091 | 1.000 | 0.167 | 0.472 | 14.014 |
| `dev_copper_vfx_synth` | `lab_l_std_fixed` | 0.078 | 0.079 | 0.833 | 0.145 | 0.081 | 14.005 |
| `dev_copper_vfx_synth` | `lab_local_illum_fixed` | 0.371 | 0.371 | 1.000 | 0.541 | 1.000 | 18.942 |
| `dev_copper_vfx_synth` | `lab_otsu` | 0.988 | 0.988 | 1.000 | 0.994 | 1.000 | 13.001 |
| `dev_copper_vfx_synth` | `lab_pct` | 0.997 | 0.998 | 0.999 | 0.998 | 1.000 | 13.561 |
| `dev_copper_vfx_synth` | `lab_shades_gray_fixed` | 0.110 | 0.110 | 1.000 | 0.198 | 0.996 | 17.713 |
| `dev_copper_vfx_synth` | `lch_pct` | 0.996 | 0.997 | 0.999 | 0.998 | 1.000 | 13.174 |
| `dev_copper_vfx_synth` | `rgb_pct` | 0.999 | 1.000 | 0.999 | 1.000 | 1.000 | 2.940 |
| `dev_copper_vfx_synth` | `xyz_pct` | 0.914 | 1.000 | 0.914 | 0.955 | 0.996 | 13.042 |
| `heldout_orange_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.543 |
| `heldout_orange_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.656 |
| `heldout_orange_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.372 |
| `heldout_orange_clean` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.612 |
| `heldout_orange_clean` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.942 |
| `heldout_orange_clean` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.433 |
| `heldout_orange_clean` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.344 |
| `heldout_orange_clean` | `lab_grayworld_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 14.072 |
| `heldout_orange_clean` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.567 |
| `heldout_orange_clean` | `lab_grayworld_l_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 15.341 |
| `heldout_orange_clean` | `lab_grayworld_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.989 |
| `heldout_orange_clean` | `lab_grayworld_l_std_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.706 |
| `heldout_orange_clean` | `lab_grayworld_local_fixed` | 0.164 | 1.000 | 0.164 | 0.282 | 0.990 | 19.507 |
| `heldout_orange_clean` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 14.561 |
| `heldout_orange_clean` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.793 |
| `heldout_orange_clean` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.536 |
| `heldout_orange_clean` | `lab_local_illum_fixed` | 0.776 | 0.940 | 0.816 | 0.874 | 0.982 | 18.543 |
| `heldout_orange_clean` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.140 |
| `heldout_orange_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.399 |
| `heldout_orange_clean` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.489 |
| `heldout_orange_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.775 |
| `heldout_orange_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.278 |
| `heldout_orange_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.709 |
| `heldout_teal_decoys_close` | `deltae_pct` | 0.759 | 0.759 | 1.000 | 0.863 | 1.000 | 13.572 |
| `heldout_teal_decoys_close` | `hsl_pct` | 0.759 | 0.759 | 1.000 | 0.863 | 1.000 | 3.092 |
| `heldout_teal_decoys_close` | `hsv_pct` | 0.759 | 0.759 | 1.000 | 0.863 | 1.000 | 4.617 |
| `heldout_teal_decoys_close` | `lab_border_adaptive` | 0.805 | 0.805 | 1.000 | 0.892 | 1.000 | 12.521 |
| `heldout_teal_decoys_close` | `lab_chroma_only_fixed` | 0.805 | 0.805 | 1.000 | 0.892 | 1.000 | 13.409 |
| `heldout_teal_decoys_close` | `lab_clahe_l_fixed` | 0.805 | 0.805 | 1.000 | 0.892 | 1.000 | 12.826 |
| `heldout_teal_decoys_close` | `lab_grayworld_border_adaptive` | 0.759 | 0.759 | 1.000 | 0.863 | 0.759 | 14.671 |
| `heldout_teal_decoys_close` | `lab_grayworld_fixed` | 0.759 | 0.759 | 1.000 | 0.863 | 0.759 | 13.818 |
| `heldout_teal_decoys_close` | `lab_grayworld_l_fixed` | 0.687 | 0.687 | 1.000 | 0.814 | 0.930 | 15.845 |
| `heldout_teal_decoys_close` | `lab_grayworld_l_otsu` | 0.759 | 0.759 | 1.000 | 0.863 | 0.930 | 14.842 |
| `heldout_teal_decoys_close` | `lab_grayworld_l_std_fixed` | 0.075 | 0.075 | 1.000 | 0.140 | 0.076 | 14.695 |
| `heldout_teal_decoys_close` | `lab_grayworld_l_std_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 0.076 | 15.149 |
| `heldout_teal_decoys_close` | `lab_grayworld_local_fixed` | 0.077 | 0.077 | 1.000 | 0.143 | 0.759 | 19.104 |
| `heldout_teal_decoys_close` | `lab_grayworld_otsu` | 0.759 | 0.759 | 1.000 | 0.863 | 0.759 | 13.277 |
| `heldout_teal_decoys_close` | `lab_l_percentile_fixed` | 0.687 | 0.687 | 1.000 | 0.814 | 0.882 | 13.792 |
| `heldout_teal_decoys_close` | `lab_l_std_fixed` | 0.076 | 0.076 | 1.000 | 0.141 | 0.077 | 12.892 |
| `heldout_teal_decoys_close` | `lab_local_illum_fixed` | 0.312 | 0.312 | 1.000 | 0.475 | 0.882 | 17.325 |
| `heldout_teal_decoys_close` | `lab_otsu` | 0.805 | 0.805 | 1.000 | 0.892 | 1.000 | 13.153 |
| `heldout_teal_decoys_close` | `lab_pct` | 0.759 | 0.759 | 1.000 | 0.863 | 1.000 | 13.385 |
| `heldout_teal_decoys_close` | `lab_shades_gray_fixed` | 0.075 | 0.075 | 1.000 | 0.140 | 0.882 | 14.534 |
| `heldout_teal_decoys_close` | `lch_pct` | 0.759 | 0.759 | 1.000 | 0.863 | 1.000 | 12.658 |
| `heldout_teal_decoys_close` | `rgb_pct` | 0.759 | 0.759 | 1.000 | 0.863 | 1.000 | 2.935 |
| `heldout_teal_decoys_close` | `xyz_pct` | 0.724 | 0.724 | 1.000 | 0.840 | 1.000 | 13.007 |
| `heldout_violet_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 32.139 |
| `heldout_violet_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.687 |
| `heldout_violet_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.225 |
| `heldout_violet_clean` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 31.762 |
| `heldout_violet_clean` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 32.390 |
| `heldout_violet_clean` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 35.172 |
| `heldout_violet_clean` | `lab_grayworld_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 38.102 |
| `heldout_violet_clean` | `lab_grayworld_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 37.763 |
| `heldout_violet_clean` | `lab_grayworld_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.334 | 34.908 |
| `heldout_violet_clean` | `lab_grayworld_l_otsu` | 0.334 | 0.334 | 1.000 | 0.500 | 0.334 | 40.711 |
| `heldout_violet_clean` | `lab_grayworld_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 40.650 |
| `heldout_violet_clean` | `lab_grayworld_l_std_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 42.118 |
| `heldout_violet_clean` | `lab_grayworld_local_fixed` | 0.331 | 1.000 | 0.331 | 0.497 | 0.968 | 61.387 |
| `heldout_violet_clean` | `lab_grayworld_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 38.370 |
| `heldout_violet_clean` | `lab_l_percentile_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.334 | 35.958 |
| `heldout_violet_clean` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 34.998 |
| `heldout_violet_clean` | `lab_local_illum_fixed` | 0.474 | 0.474 | 1.000 | 0.643 | 0.998 | 56.232 |
| `heldout_violet_clean` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 33.955 |
| `heldout_violet_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 34.142 |
| `heldout_violet_clean` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 40.993 |
| `heldout_violet_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 35.152 |
| `heldout_violet_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 8.357 |
| `heldout_violet_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 36.586 |
| `heldout_green_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.147 |
| `heldout_green_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.896 |
| `heldout_green_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.098 |
| `heldout_green_clean` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.417 |
| `heldout_green_clean` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.254 |
| `heldout_green_clean` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.357 |
| `heldout_green_clean` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.011 |
| `heldout_green_clean` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.261 |
| `heldout_green_clean` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.861 |
| `heldout_green_clean` | `lab_grayworld_l_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.458 |
| `heldout_green_clean` | `lab_grayworld_l_std_fixed` | 0.124 | 0.124 | 1.000 | 0.221 | 1.000 | 3.168 |
| `heldout_green_clean` | `lab_grayworld_l_std_otsu` | 0.123 | 0.123 | 1.000 | 0.218 | 1.000 | 3.388 |
| `heldout_green_clean` | `lab_grayworld_local_fixed` | 0.466 | 0.466 | 1.000 | 0.636 | 1.000 | 3.405 |
| `heldout_green_clean` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.317 |
| `heldout_green_clean` | `lab_l_percentile_fixed` | 0.904 | 0.904 | 1.000 | 0.949 | 1.000 | 2.465 |
| `heldout_green_clean` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.367 |
| `heldout_green_clean` | `lab_local_illum_fixed` | 0.997 | 0.997 | 1.000 | 0.998 | 1.000 | 3.153 |
| `heldout_green_clean` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.129 |
| `heldout_green_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.202 |
| `heldout_green_clean` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.382 |
| `heldout_green_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.957 |
| `heldout_green_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.390 |
| `heldout_green_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.018 |
| `heldout_blue_bright` | `deltae_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.187 | 13.934 |
| `heldout_blue_bright` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.632 |
| `heldout_blue_bright` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.688 |
| `heldout_blue_bright` | `lab_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.344 |
| `heldout_blue_bright` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.465 |
| `heldout_blue_bright` | `lab_clahe_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 14.389 |
| `heldout_blue_bright` | `lab_grayworld_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.462 |
| `heldout_blue_bright` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.587 |
| `heldout_blue_bright` | `lab_grayworld_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.455 |
| `heldout_blue_bright` | `lab_grayworld_l_otsu` | 0.187 | 0.187 | 1.000 | 0.315 | 1.000 | 13.841 |
| `heldout_blue_bright` | `lab_grayworld_l_std_fixed` | 0.187 | 0.187 | 1.000 | 0.315 | 1.000 | 13.079 |
| `heldout_blue_bright` | `lab_grayworld_l_std_otsu` | 0.187 | 0.187 | 1.000 | 0.315 | 1.000 | 12.946 |
| `heldout_blue_bright` | `lab_grayworld_local_fixed` | 0.299 | 0.299 | 1.000 | 0.461 | 0.947 | 17.750 |
| `heldout_blue_bright` | `lab_grayworld_otsu` | 0.187 | 0.187 | 1.000 | 0.315 | 1.000 | 12.434 |
| `heldout_blue_bright` | `lab_l_percentile_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.187 | 11.472 |
| `heldout_blue_bright` | `lab_l_std_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.187 | 11.781 |
| `heldout_blue_bright` | `lab_local_illum_fixed` | 0.423 | 0.423 | 1.000 | 0.595 | 0.982 | 16.456 |
| `heldout_blue_bright` | `lab_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.770 |
| `heldout_blue_bright` | `lab_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.667 |
| `heldout_blue_bright` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.127 |
| `heldout_blue_bright` | `lch_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.691 |
| `heldout_blue_bright` | `rgb_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.187 | 2.481 |
| `heldout_blue_bright` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.183 | 10.923 |
| `heldout_copper_dark` | `deltae_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.598 |
| `heldout_copper_dark` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.607 |
| `heldout_copper_dark` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.941 |
| `heldout_copper_dark` | `lab_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.526 |
| `heldout_copper_dark` | `lab_chroma_only_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.800 |
| `heldout_copper_dark` | `lab_clahe_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.259 |
| `heldout_copper_dark` | `lab_grayworld_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.525 |
| `heldout_copper_dark` | `lab_grayworld_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.394 |
| `heldout_copper_dark` | `lab_grayworld_l_fixed` | 0.997 | 0.997 | 1.000 | 0.999 | 1.000 | 12.757 |
| `heldout_copper_dark` | `lab_grayworld_l_otsu` | 0.997 | 0.997 | 1.000 | 0.999 | 1.000 | 13.736 |
| `heldout_copper_dark` | `lab_grayworld_l_std_fixed` | 0.341 | 0.341 | 1.000 | 0.509 | 1.000 | 12.674 |
| `heldout_copper_dark` | `lab_grayworld_l_std_otsu` | 0.342 | 0.342 | 1.000 | 0.509 | 1.000 | 13.331 |
| `heldout_copper_dark` | `lab_grayworld_local_fixed` | 0.507 | 0.938 | 0.525 | 0.673 | 0.971 | 17.794 |
| `heldout_copper_dark` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.592 |
| `heldout_copper_dark` | `lab_l_percentile_fixed` | 0.997 | 0.997 | 1.000 | 0.999 | 0.997 | 12.353 |
| `heldout_copper_dark` | `lab_l_std_fixed` | 0.341 | 0.341 | 1.000 | 0.509 | 1.000 | 12.952 |
| `heldout_copper_dark` | `lab_local_illum_fixed` | 0.156 | 0.859 | 0.160 | 0.270 | 0.936 | 16.922 |
| `heldout_copper_dark` | `lab_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.500 |
| `heldout_copper_dark` | `lab_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.438 |
| `heldout_copper_dark` | `lab_shades_gray_fixed` | 0.964 | 0.964 | 1.000 | 0.982 | 1.000 | 14.110 |
| `heldout_copper_dark` | `lch_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.633 |
| `heldout_copper_dark` | `rgb_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.940 | 2.563 |
| `heldout_copper_dark` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.940 | 11.359 |
| `heldout_yellow_gamma_bright` | `deltae_pct` | 0.990 | 0.990 | 1.000 | 0.995 | 1.000 | 10.851 |
| `heldout_yellow_gamma_bright` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.259 |
| `heldout_yellow_gamma_bright` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.933 |
| `heldout_yellow_gamma_bright` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.139 |
| `heldout_yellow_gamma_bright` | `lab_chroma_only_fixed` | 0.978 | 0.978 | 1.000 | 0.989 | 1.000 | 11.080 |
| `heldout_yellow_gamma_bright` | `lab_clahe_l_fixed` | 0.965 | 0.965 | 1.000 | 0.982 | 0.994 | 12.943 |
| `heldout_yellow_gamma_bright` | `lab_grayworld_border_adaptive` | 0.845 | 0.845 | 1.000 | 0.916 | 1.000 | 13.001 |
| `heldout_yellow_gamma_bright` | `lab_grayworld_fixed` | 0.947 | 0.947 | 1.000 | 0.973 | 1.000 | 13.435 |
| `heldout_yellow_gamma_bright` | `lab_grayworld_l_fixed` | 0.665 | 0.665 | 1.000 | 0.798 | 0.991 | 14.305 |
| `heldout_yellow_gamma_bright` | `lab_grayworld_l_otsu` | 0.380 | 0.380 | 1.000 | 0.550 | 0.991 | 14.460 |
| `heldout_yellow_gamma_bright` | `lab_grayworld_l_std_fixed` | 0.415 | 0.415 | 1.000 | 0.586 | 0.995 | 13.727 |
| `heldout_yellow_gamma_bright` | `lab_grayworld_l_std_otsu` | 0.377 | 0.377 | 1.000 | 0.548 | 0.995 | 13.341 |
| `heldout_yellow_gamma_bright` | `lab_grayworld_local_fixed` | 0.417 | 0.480 | 0.762 | 0.589 | 0.584 | 18.071 |
| `heldout_yellow_gamma_bright` | `lab_grayworld_otsu` | 0.434 | 0.434 | 1.000 | 0.605 | 1.000 | 12.121 |
| `heldout_yellow_gamma_bright` | `lab_l_percentile_fixed` | 0.455 | 0.455 | 1.000 | 0.626 | 0.998 | 13.133 |
| `heldout_yellow_gamma_bright` | `lab_l_std_fixed` | 0.596 | 0.596 | 1.000 | 0.747 | 1.000 | 12.186 |
| `heldout_yellow_gamma_bright` | `lab_local_illum_fixed` | 0.530 | 0.604 | 0.812 | 0.693 | 0.802 | 17.071 |
| `heldout_yellow_gamma_bright` | `lab_otsu` | 0.861 | 0.861 | 1.000 | 0.925 | 1.000 | 11.878 |
| `heldout_yellow_gamma_bright` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.592 |
| `heldout_yellow_gamma_bright` | `lab_shades_gray_fixed` | 0.595 | 0.595 | 1.000 | 0.746 | 1.000 | 13.243 |
| `heldout_yellow_gamma_bright` | `lch_pct` | 0.999 | 0.999 | 1.000 | 0.999 | 1.000 | 10.972 |
| `heldout_yellow_gamma_bright` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.544 |
| `heldout_yellow_gamma_bright` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.999 | 12.070 |
| `heldout_red_warm_cast` | `deltae_pct` | 0.894 | 0.894 | 1.000 | 0.944 | 1.000 | 11.511 |
| `heldout_red_warm_cast` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.182 |
| `heldout_red_warm_cast` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.904 |
| `heldout_red_warm_cast` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.467 |
| `heldout_red_warm_cast` | `lab_chroma_only_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.454 |
| `heldout_red_warm_cast` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.584 |
| `heldout_red_warm_cast` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.371 |
| `heldout_red_warm_cast` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.013 |
| `heldout_red_warm_cast` | `lab_grayworld_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.829 |
| `heldout_red_warm_cast` | `lab_grayworld_l_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.786 |
| `heldout_red_warm_cast` | `lab_grayworld_l_std_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.084 | 13.431 |
| `heldout_red_warm_cast` | `lab_grayworld_l_std_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 0.084 | 12.983 |
| `heldout_red_warm_cast` | `lab_grayworld_local_fixed` | 0.856 | 1.000 | 0.856 | 0.923 | 1.000 | 17.188 |
| `heldout_red_warm_cast` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.417 |
| `heldout_red_warm_cast` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 16.152 |
| `heldout_red_warm_cast` | `lab_l_std_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.084 | 14.488 |
| `heldout_red_warm_cast` | `lab_local_illum_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 18.502 |
| `heldout_red_warm_cast` | `lab_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.409 |
| `heldout_red_warm_cast` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.059 |
| `heldout_red_warm_cast` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.486 |
| `heldout_red_warm_cast` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.578 |
| `heldout_red_warm_cast` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.950 |
| `heldout_red_warm_cast` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.947 |
| `heldout_cyan_cool_cast` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.776 |
| `heldout_cyan_cool_cast` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 2.962 |
| `heldout_cyan_cool_cast` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.059 |
| `heldout_cyan_cool_cast` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.738 |
| `heldout_cyan_cool_cast` | `lab_chroma_only_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.098 |
| `heldout_cyan_cool_cast` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.095 |
| `heldout_cyan_cool_cast` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.691 |
| `heldout_cyan_cool_cast` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.786 |
| `heldout_cyan_cool_cast` | `lab_grayworld_l_fixed` | 0.814 | 0.814 | 1.000 | 0.898 | 1.000 | 15.204 |
| `heldout_cyan_cool_cast` | `lab_grayworld_l_otsu` | 0.814 | 0.814 | 1.000 | 0.898 | 1.000 | 14.905 |
| `heldout_cyan_cool_cast` | `lab_grayworld_l_std_fixed` | 0.076 | 0.076 | 1.000 | 0.141 | 1.000 | 15.429 |
| `heldout_cyan_cool_cast` | `lab_grayworld_l_std_otsu` | 0.077 | 0.077 | 1.000 | 0.142 | 1.000 | 14.702 |
| `heldout_cyan_cool_cast` | `lab_grayworld_local_fixed` | 0.161 | 0.161 | 1.000 | 0.277 | 1.000 | 18.718 |
| `heldout_cyan_cool_cast` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.703 |
| `heldout_cyan_cool_cast` | `lab_l_percentile_fixed` | 0.814 | 0.814 | 1.000 | 0.898 | 1.000 | 13.710 |
| `heldout_cyan_cool_cast` | `lab_l_std_fixed` | 0.077 | 0.077 | 1.000 | 0.142 | 0.814 | 13.509 |
| `heldout_cyan_cool_cast` | `lab_local_illum_fixed` | 0.997 | 0.997 | 1.000 | 0.999 | 1.000 | 17.222 |
| `heldout_cyan_cool_cast` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.066 |
| `heldout_cyan_cool_cast` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.130 |
| `heldout_cyan_cool_cast` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.516 |
| `heldout_cyan_cool_cast` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.104 |
| `heldout_cyan_cool_cast` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.054 |
| `heldout_cyan_cool_cast` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.986 |
| `heldout_magenta_shading_strong` | `deltae_pct` | 0.996 | 0.996 | 1.000 | 0.998 | 1.000 | 12.359 |
| `heldout_magenta_shading_strong` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.779 |
| `heldout_magenta_shading_strong` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.544 |
| `heldout_magenta_shading_strong` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.427 |
| `heldout_magenta_shading_strong` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.342 |
| `heldout_magenta_shading_strong` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.297 |
| `heldout_magenta_shading_strong` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.247 |
| `heldout_magenta_shading_strong` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.108 |
| `heldout_magenta_shading_strong` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.640 |
| `heldout_magenta_shading_strong` | `lab_grayworld_l_otsu` | 0.999 | 1.000 | 0.999 | 0.999 | 1.000 | 15.428 |
| `heldout_magenta_shading_strong` | `lab_grayworld_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.565 |
| `heldout_magenta_shading_strong` | `lab_grayworld_l_std_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 16.242 |
| `heldout_magenta_shading_strong` | `lab_grayworld_local_fixed` | 0.999 | 0.999 | 1.000 | 0.999 | 1.000 | 19.345 |
| `heldout_magenta_shading_strong` | `lab_grayworld_otsu` | 0.999 | 1.000 | 0.999 | 1.000 | 1.000 | 16.285 |
| `heldout_magenta_shading_strong` | `lab_l_percentile_fixed` | 0.262 | 0.262 | 1.000 | 0.415 | 1.000 | 13.925 |
| `heldout_magenta_shading_strong` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.771 |
| `heldout_magenta_shading_strong` | `lab_local_illum_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 18.171 |
| `heldout_magenta_shading_strong` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.653 |
| `heldout_magenta_shading_strong` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.146 |
| `heldout_magenta_shading_strong` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.363 |
| `heldout_magenta_shading_strong` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.147 |
| `heldout_magenta_shading_strong` | `rgb_pct` | 0.912 | 1.000 | 0.912 | 0.954 | 1.000 | 3.053 |
| `heldout_magenta_shading_strong` | `xyz_pct` | 0.522 | 0.960 | 0.533 | 0.686 | 0.913 | 13.441 |
| `heldout_green_vignette` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.753 |
| `heldout_green_vignette` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.654 |
| `heldout_green_vignette` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.389 |
| `heldout_green_vignette` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.504 |
| `heldout_green_vignette` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.962 |
| `heldout_green_vignette` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.385 |
| `heldout_green_vignette` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.501 |
| `heldout_green_vignette` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.389 |
| `heldout_green_vignette` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.252 |
| `heldout_green_vignette` | `lab_grayworld_l_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.009 |
| `heldout_green_vignette` | `lab_grayworld_l_std_fixed` | 0.188 | 0.188 | 1.000 | 0.316 | 1.000 | 14.547 |
| `heldout_green_vignette` | `lab_grayworld_l_std_otsu` | 0.185 | 0.185 | 1.000 | 0.312 | 1.000 | 13.801 |
| `heldout_green_vignette` | `lab_grayworld_local_fixed` | 0.972 | 0.983 | 0.988 | 0.986 | 0.999 | 18.933 |
| `heldout_green_vignette` | `lab_grayworld_otsu` | 0.998 | 1.000 | 0.998 | 0.999 | 1.000 | 13.415 |
| `heldout_green_vignette` | `lab_l_percentile_fixed` | 0.326 | 0.326 | 1.000 | 0.492 | 1.000 | 13.283 |
| `heldout_green_vignette` | `lab_l_std_fixed` | 0.189 | 0.189 | 1.000 | 0.318 | 1.000 | 13.782 |
| `heldout_green_vignette` | `lab_local_illum_fixed` | 0.947 | 0.947 | 1.000 | 0.973 | 0.990 | 17.587 |
| `heldout_green_vignette` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.710 |
| `heldout_green_vignette` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.115 |
| `heldout_green_vignette` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.334 |
| `heldout_green_vignette` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.470 |
| `heldout_green_vignette` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.823 |
| `heldout_green_vignette` | `xyz_pct` | 0.710 | 1.000 | 0.710 | 0.830 | 1.000 | 12.501 |
| `heldout_teal_spotlight` | `deltae_pct` | 0.711 | 1.000 | 0.711 | 0.831 | 1.000 | 12.694 |
| `heldout_teal_spotlight` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.161 |
| `heldout_teal_spotlight` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.461 |
| `heldout_teal_spotlight` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.322 |
| `heldout_teal_spotlight` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.519 |
| `heldout_teal_spotlight` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.169 |
| `heldout_teal_spotlight` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.144 |
| `heldout_teal_spotlight` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.259 |
| `heldout_teal_spotlight` | `lab_grayworld_l_fixed` | 0.551 | 0.551 | 1.000 | 0.711 | 1.000 | 14.500 |
| `heldout_teal_spotlight` | `lab_grayworld_l_otsu` | 0.977 | 0.977 | 1.000 | 0.988 | 1.000 | 14.678 |
| `heldout_teal_spotlight` | `lab_grayworld_l_std_fixed` | 0.334 | 0.334 | 1.000 | 0.500 | 1.000 | 14.102 |
| `heldout_teal_spotlight` | `lab_grayworld_l_std_otsu` | 0.944 | 1.000 | 0.944 | 0.971 | 1.000 | 14.601 |
| `heldout_teal_spotlight` | `lab_grayworld_local_fixed` | 0.351 | 0.351 | 1.000 | 0.520 | 0.950 | 18.592 |
| `heldout_teal_spotlight` | `lab_grayworld_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.775 |
| `heldout_teal_spotlight` | `lab_l_percentile_fixed` | 0.334 | 0.334 | 1.000 | 0.500 | 0.980 | 13.092 |
| `heldout_teal_spotlight` | `lab_l_std_fixed` | 0.334 | 0.334 | 1.000 | 0.500 | 0.999 | 14.267 |
| `heldout_teal_spotlight` | `lab_local_illum_fixed` | 0.397 | 0.397 | 1.000 | 0.568 | 0.995 | 17.934 |
| `heldout_teal_spotlight` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.701 |
| `heldout_teal_spotlight` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.980 |
| `heldout_teal_spotlight` | `lab_shades_gray_fixed` | 0.334 | 0.334 | 1.000 | 0.500 | 1.000 | 15.096 |
| `heldout_teal_spotlight` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.594 |
| `heldout_teal_spotlight` | `rgb_pct` | 0.612 | 1.000 | 0.612 | 0.759 | 1.000 | 3.188 |
| `heldout_teal_spotlight` | `xyz_pct` | 0.178 | 1.000 | 0.178 | 0.303 | 0.900 | 12.766 |
| `heldout_red_mixed_light` | `deltae_pct` | 0.772 | 0.772 | 1.000 | 0.872 | 1.000 | 35.165 |
| `heldout_red_mixed_light` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.465 |
| `heldout_red_mixed_light` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.854 |
| `heldout_red_mixed_light` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 34.736 |
| `heldout_red_mixed_light` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 32.584 |
| `heldout_red_mixed_light` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 32.823 |
| `heldout_red_mixed_light` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 36.589 |
| `heldout_red_mixed_light` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 36.409 |
| `heldout_red_mixed_light` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 40.449 |
| `heldout_red_mixed_light` | `lab_grayworld_l_otsu` | 0.136 | 0.136 | 1.000 | 0.240 | 1.000 | 38.297 |
| `heldout_red_mixed_light` | `lab_grayworld_l_std_fixed` | 0.198 | 0.198 | 1.000 | 0.331 | 1.000 | 38.510 |
| `heldout_red_mixed_light` | `lab_grayworld_l_std_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 40.156 |
| `heldout_red_mixed_light` | `lab_grayworld_local_fixed` | 0.876 | 0.876 | 1.000 | 0.934 | 1.000 | 58.726 |
| `heldout_red_mixed_light` | `lab_grayworld_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 37.500 |
| `heldout_red_mixed_light` | `lab_l_percentile_fixed` | 0.114 | 0.122 | 0.657 | 0.205 | 0.684 | 40.725 |
| `heldout_red_mixed_light` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 36.247 |
| `heldout_red_mixed_light` | `lab_local_illum_fixed` | 0.980 | 0.980 | 1.000 | 0.990 | 1.000 | 56.617 |
| `heldout_red_mixed_light` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 31.746 |
| `heldout_red_mixed_light` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 30.476 |
| `heldout_red_mixed_light` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 39.959 |
| `heldout_red_mixed_light` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 36.561 |
| `heldout_red_mixed_light` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 7.060 |
| `heldout_red_mixed_light` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 34.430 |
| `heldout_blue_lowcontrast` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.820 |
| `heldout_blue_lowcontrast` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.697 |
| `heldout_blue_lowcontrast` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 4.237 |
| `heldout_blue_lowcontrast` | `lab_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.958 |
| `heldout_blue_lowcontrast` | `lab_chroma_only_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.028 |
| `heldout_blue_lowcontrast` | `lab_clahe_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.261 |
| `heldout_blue_lowcontrast` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.010 |
| `heldout_blue_lowcontrast` | `lab_grayworld_fixed` | 0.808 | 0.808 | 1.000 | 0.894 | 1.000 | 13.586 |
| `heldout_blue_lowcontrast` | `lab_grayworld_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.078 | 14.984 |
| `heldout_blue_lowcontrast` | `lab_grayworld_l_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 0.078 | 14.692 |
| `heldout_blue_lowcontrast` | `lab_grayworld_l_std_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.078 | 14.301 |
| `heldout_blue_lowcontrast` | `lab_grayworld_l_std_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 0.078 | 14.871 |
| `heldout_blue_lowcontrast` | `lab_grayworld_local_fixed` | 0.091 | 0.091 | 1.000 | 0.167 | 1.000 | 19.913 |
| `heldout_blue_lowcontrast` | `lab_grayworld_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.704 |
| `heldout_blue_lowcontrast` | `lab_l_percentile_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.078 | 12.972 |
| `heldout_blue_lowcontrast` | `lab_l_std_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.078 | 14.060 |
| `heldout_blue_lowcontrast` | `lab_local_illum_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 18.328 |
| `heldout_blue_lowcontrast` | `lab_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.909 |
| `heldout_blue_lowcontrast` | `lab_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.062 |
| `heldout_blue_lowcontrast` | `lab_shades_gray_fixed` | 0.672 | 0.672 | 1.000 | 0.804 | 1.000 | 14.166 |
| `heldout_blue_lowcontrast` | `lch_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.424 |
| `heldout_blue_lowcontrast` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.002 |
| `heldout_blue_lowcontrast` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.453 |
| `heldout_yellow_desaturate` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.387 |
| `heldout_yellow_desaturate` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.449 |
| `heldout_yellow_desaturate` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.764 |
| `heldout_yellow_desaturate` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.025 |
| `heldout_yellow_desaturate` | `lab_chroma_only_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.784 |
| `heldout_yellow_desaturate` | `lab_clahe_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.663 |
| `heldout_yellow_desaturate` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.165 |
| `heldout_yellow_desaturate` | `lab_grayworld_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.632 |
| `heldout_yellow_desaturate` | `lab_grayworld_l_fixed` | 0.998 | 0.998 | 1.000 | 0.999 | 1.000 | 14.699 |
| `heldout_yellow_desaturate` | `lab_grayworld_l_otsu` | 0.903 | 0.903 | 1.000 | 0.949 | 1.000 | 13.999 |
| `heldout_yellow_desaturate` | `lab_grayworld_l_std_fixed` | 0.865 | 0.865 | 1.000 | 0.928 | 1.000 | 12.697 |
| `heldout_yellow_desaturate` | `lab_grayworld_l_std_otsu` | 0.953 | 0.953 | 1.000 | 0.976 | 1.000 | 12.434 |
| `heldout_yellow_desaturate` | `lab_grayworld_local_fixed` | 0.124 | 0.758 | 0.129 | 0.221 | 0.762 | 16.285 |
| `heldout_yellow_desaturate` | `lab_grayworld_otsu` | 0.991 | 0.991 | 1.000 | 0.995 | 1.000 | 11.959 |
| `heldout_yellow_desaturate` | `lab_l_percentile_fixed` | 0.966 | 0.966 | 1.000 | 0.983 | 1.000 | 11.863 |
| `heldout_yellow_desaturate` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.637 |
| `heldout_yellow_desaturate` | `lab_local_illum_fixed` | 0.221 | 0.871 | 0.228 | 0.362 | 0.821 | 16.212 |
| `heldout_yellow_desaturate` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.372 |
| `heldout_yellow_desaturate` | `lab_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 10.249 |
| `heldout_yellow_desaturate` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.465 |
| `heldout_yellow_desaturate` | `lch_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.070 |
| `heldout_yellow_desaturate` | `rgb_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 2.470 |
| `heldout_yellow_desaturate` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 10.416 |
| `heldout_copper_saturate` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.156 |
| `heldout_copper_saturate` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 2.398 |
| `heldout_copper_saturate` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.334 |
| `heldout_copper_saturate` | `lab_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 10.351 |
| `heldout_copper_saturate` | `lab_chroma_only_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 10.146 |
| `heldout_copper_saturate` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.694 |
| `heldout_copper_saturate` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.300 |
| `heldout_copper_saturate` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.858 |
| `heldout_copper_saturate` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.675 |
| `heldout_copper_saturate` | `lab_grayworld_l_otsu` | 0.188 | 0.188 | 1.000 | 0.316 | 1.000 | 12.679 |
| `heldout_copper_saturate` | `lab_grayworld_l_std_fixed` | 0.188 | 0.188 | 1.000 | 0.316 | 1.000 | 12.377 |
| `heldout_copper_saturate` | `lab_grayworld_l_std_otsu` | 0.188 | 0.188 | 1.000 | 0.316 | 1.000 | 12.477 |
| `heldout_copper_saturate` | `lab_grayworld_local_fixed` | 0.238 | 0.238 | 1.000 | 0.385 | 0.997 | 16.133 |
| `heldout_copper_saturate` | `lab_grayworld_otsu` | 0.188 | 0.188 | 1.000 | 0.316 | 1.000 | 11.361 |
| `heldout_copper_saturate` | `lab_l_percentile_fixed` | 0.188 | 0.188 | 1.000 | 0.316 | 1.000 | 11.418 |
| `heldout_copper_saturate` | `lab_l_std_fixed` | 0.188 | 0.188 | 1.000 | 0.316 | 0.188 | 10.645 |
| `heldout_copper_saturate` | `lab_local_illum_fixed` | 0.221 | 0.221 | 1.000 | 0.361 | 0.998 | 15.087 |
| `heldout_copper_saturate` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.338 |
| `heldout_copper_saturate` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.548 |
| `heldout_copper_saturate` | `lab_shades_gray_fixed` | 0.188 | 0.188 | 1.000 | 0.316 | 1.000 | 12.561 |
| `heldout_copper_saturate` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.925 |
| `heldout_copper_saturate` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.351 |
| `heldout_copper_saturate` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.384 |
| `heldout_violet_jpeg15` | `deltae_pct` | 0.948 | 0.971 | 0.975 | 0.973 | 0.997 | 10.753 |
| `heldout_violet_jpeg15` | `hsl_pct` | 0.882 | 0.980 | 0.899 | 0.937 | 0.991 | 2.852 |
| `heldout_violet_jpeg15` | `hsv_pct` | 0.903 | 0.986 | 0.915 | 0.949 | 0.993 | 3.780 |
| `heldout_violet_jpeg15` | `lab_border_adaptive` | 0.890 | 0.974 | 0.913 | 0.942 | 0.991 | 11.018 |
| `heldout_violet_jpeg15` | `lab_chroma_only_fixed` | 0.701 | 0.994 | 0.704 | 0.824 | 0.986 | 10.671 |
| `heldout_violet_jpeg15` | `lab_clahe_l_fixed` | 0.799 | 0.981 | 0.812 | 0.888 | 0.983 | 11.523 |
| `heldout_violet_jpeg15` | `lab_grayworld_border_adaptive` | 0.788 | 0.790 | 0.997 | 0.882 | 0.991 | 11.210 |
| `heldout_violet_jpeg15` | `lab_grayworld_fixed` | 0.832 | 0.836 | 0.994 | 0.908 | 0.991 | 11.292 |
| `heldout_violet_jpeg15` | `lab_grayworld_l_fixed` | 0.249 | 0.450 | 0.357 | 0.398 | 0.471 | 11.892 |
| `heldout_violet_jpeg15` | `lab_grayworld_l_otsu` | 0.249 | 0.450 | 0.357 | 0.398 | 0.471 | 12.579 |
| `heldout_violet_jpeg15` | `lab_grayworld_l_std_fixed` | 0.082 | 0.134 | 0.173 | 0.151 | 0.090 | 12.119 |
| `heldout_violet_jpeg15` | `lab_grayworld_l_std_otsu` | 0.061 | 0.130 | 0.105 | 0.116 | 0.090 | 12.357 |
| `heldout_violet_jpeg15` | `lab_grayworld_local_fixed` | 0.697 | 0.699 | 0.997 | 0.821 | 0.961 | 16.889 |
| `heldout_violet_jpeg15` | `lab_grayworld_otsu` | 0.839 | 0.843 | 0.994 | 0.912 | 0.991 | 12.285 |
| `heldout_violet_jpeg15` | `lab_l_percentile_fixed` | 0.264 | 0.470 | 0.376 | 0.418 | 0.506 | 11.053 |
| `heldout_violet_jpeg15` | `lab_l_std_fixed` | 0.035 | 0.153 | 0.043 | 0.067 | 0.101 | 11.180 |
| `heldout_violet_jpeg15` | `lab_local_illum_fixed` | 0.809 | 0.927 | 0.863 | 0.894 | 0.958 | 15.590 |
| `heldout_violet_jpeg15` | `lab_otsu` | 0.861 | 0.870 | 0.988 | 0.925 | 0.991 | 10.219 |
| `heldout_violet_jpeg15` | `lab_pct` | 0.858 | 0.987 | 0.868 | 0.924 | 0.991 | 10.153 |
| `heldout_violet_jpeg15` | `lab_shades_gray_fixed` | 0.804 | 0.871 | 0.912 | 0.891 | 0.962 | 12.260 |
| `heldout_violet_jpeg15` | `lch_pct` | 0.860 | 0.986 | 0.870 | 0.925 | 0.991 | 10.439 |
| `heldout_violet_jpeg15` | `rgb_pct` | 0.918 | 0.996 | 0.921 | 0.957 | 0.997 | 2.293 |
| `heldout_violet_jpeg15` | `xyz_pct` | 0.648 | 1.000 | 0.648 | 0.786 | 0.991 | 10.481 |
| `heldout_orange_jpeg40` | `deltae_pct` | 0.990 | 1.000 | 0.990 | 0.995 | 1.000 | 10.064 |
| `heldout_orange_jpeg40` | `hsl_pct` | 0.938 | 1.000 | 0.938 | 0.968 | 0.998 | 2.879 |
| `heldout_orange_jpeg40` | `hsv_pct` | 0.962 | 1.000 | 0.962 | 0.981 | 1.000 | 3.649 |
| `heldout_orange_jpeg40` | `lab_border_adaptive` | 0.981 | 1.000 | 0.981 | 0.990 | 1.000 | 10.345 |
| `heldout_orange_jpeg40` | `lab_chroma_only_fixed` | 0.925 | 1.000 | 0.925 | 0.961 | 0.999 | 10.203 |
| `heldout_orange_jpeg40` | `lab_clahe_l_fixed` | 0.950 | 1.000 | 0.950 | 0.974 | 1.000 | 10.765 |
| `heldout_orange_jpeg40` | `lab_grayworld_border_adaptive` | 0.933 | 0.999 | 0.934 | 0.965 | 0.996 | 11.660 |
| `heldout_orange_jpeg40` | `lab_grayworld_fixed` | 0.859 | 1.000 | 0.859 | 0.924 | 0.996 | 10.654 |
| `heldout_orange_jpeg40` | `lab_grayworld_l_fixed` | 0.870 | 0.981 | 0.884 | 0.930 | 0.977 | 13.193 |
| `heldout_orange_jpeg40` | `lab_grayworld_l_otsu` | 0.665 | 0.674 | 0.981 | 0.799 | 0.977 | 13.044 |
| `heldout_orange_jpeg40` | `lab_grayworld_l_std_fixed` | 0.593 | 0.610 | 0.955 | 0.745 | 0.958 | 12.197 |
| `heldout_orange_jpeg40` | `lab_grayworld_l_std_otsu` | 0.484 | 0.492 | 0.966 | 0.652 | 0.958 | 12.101 |
| `heldout_orange_jpeg40` | `lab_grayworld_local_fixed` | 0.131 | 0.706 | 0.139 | 0.232 | 0.673 | 16.292 |
| `heldout_orange_jpeg40` | `lab_grayworld_otsu` | 0.958 | 0.989 | 0.968 | 0.978 | 0.996 | 11.763 |
| `heldout_orange_jpeg40` | `lab_l_percentile_fixed` | 0.829 | 0.830 | 0.999 | 0.907 | 0.980 | 12.053 |
| `heldout_orange_jpeg40` | `lab_l_std_fixed` | 0.872 | 0.876 | 0.996 | 0.932 | 0.995 | 11.271 |
| `heldout_orange_jpeg40` | `lab_local_illum_fixed` | 0.378 | 0.777 | 0.424 | 0.549 | 0.779 | 14.995 |
| `heldout_orange_jpeg40` | `lab_otsu` | 0.994 | 0.997 | 0.997 | 0.997 | 1.000 | 10.727 |
| `heldout_orange_jpeg40` | `lab_pct` | 0.961 | 1.000 | 0.961 | 0.980 | 1.000 | 10.258 |
| `heldout_orange_jpeg40` | `lab_shades_gray_fixed` | 0.948 | 0.994 | 0.953 | 0.973 | 0.996 | 12.454 |
| `heldout_orange_jpeg40` | `lch_pct` | 0.966 | 1.000 | 0.966 | 0.983 | 1.000 | 11.226 |
| `heldout_orange_jpeg40` | `rgb_pct` | 0.965 | 1.000 | 0.965 | 0.982 | 1.000 | 2.446 |
| `heldout_orange_jpeg40` | `xyz_pct` | 0.943 | 1.000 | 0.943 | 0.971 | 1.000 | 11.148 |
| `heldout_green_blur_noise` | `deltae_pct` | 0.973 | 0.985 | 0.988 | 0.986 | 0.999 | 10.500 |
| `heldout_green_blur_noise` | `hsl_pct` | 0.931 | 0.940 | 0.989 | 0.964 | 0.997 | 2.870 |
| `heldout_green_blur_noise` | `hsv_pct` | 0.947 | 0.953 | 0.993 | 0.973 | 0.998 | 3.452 |
| `heldout_green_blur_noise` | `lab_border_adaptive` | 0.949 | 0.962 | 0.986 | 0.974 | 0.997 | 10.811 |
| `heldout_green_blur_noise` | `lab_chroma_only_fixed` | 0.687 | 0.702 | 0.968 | 0.814 | 0.929 | 11.553 |
| `heldout_green_blur_noise` | `lab_clahe_l_fixed` | 0.576 | 0.598 | 0.942 | 0.731 | 0.794 | 11.440 |
| `heldout_green_blur_noise` | `lab_grayworld_border_adaptive` | 0.717 | 0.751 | 0.942 | 0.835 | 0.940 | 11.470 |
| `heldout_green_blur_noise` | `lab_grayworld_fixed` | 0.703 | 0.729 | 0.951 | 0.825 | 0.940 | 13.153 |
| `heldout_green_blur_noise` | `lab_grayworld_l_fixed` | 0.316 | 0.317 | 0.994 | 0.480 | 0.346 | 13.246 |
| `heldout_green_blur_noise` | `lab_grayworld_l_otsu` | 0.308 | 0.308 | 0.997 | 0.471 | 0.346 | 14.050 |
| `heldout_green_blur_noise` | `lab_grayworld_l_std_fixed` | 0.246 | 0.246 | 1.000 | 0.395 | 0.354 | 12.843 |
| `heldout_green_blur_noise` | `lab_grayworld_l_std_otsu` | 0.295 | 0.296 | 0.994 | 0.456 | 0.354 | 13.972 |
| `heldout_green_blur_noise` | `lab_grayworld_local_fixed` | 0.317 | 0.330 | 0.891 | 0.481 | 0.335 | 17.029 |
| `heldout_green_blur_noise` | `lab_grayworld_otsu` | 0.385 | 0.386 | 0.998 | 0.556 | 0.940 | 12.443 |
| `heldout_green_blur_noise` | `lab_l_percentile_fixed` | 0.247 | 0.247 | 1.000 | 0.396 | 0.395 | 12.795 |
| `heldout_green_blur_noise` | `lab_l_std_fixed` | 0.278 | 0.278 | 1.000 | 0.436 | 0.354 | 11.706 |
| `heldout_green_blur_noise` | `lab_local_illum_fixed` | 0.350 | 0.352 | 0.986 | 0.518 | 0.502 | 16.314 |
| `heldout_green_blur_noise` | `lab_otsu` | 0.508 | 0.508 | 1.000 | 0.674 | 0.997 | 10.589 |
| `heldout_green_blur_noise` | `lab_pct` | 0.913 | 0.918 | 0.993 | 0.954 | 0.997 | 11.523 |
| `heldout_green_blur_noise` | `lab_shades_gray_fixed` | 0.354 | 0.355 | 0.998 | 0.523 | 0.902 | 12.941 |
| `heldout_green_blur_noise` | `lch_pct` | 0.884 | 0.888 | 0.994 | 0.938 | 0.997 | 11.515 |
| `heldout_green_blur_noise` | `rgb_pct` | 0.968 | 0.975 | 0.992 | 0.984 | 0.999 | 2.363 |
| `heldout_green_blur_noise` | `xyz_pct` | 0.930 | 0.976 | 0.953 | 0.964 | 0.995 | 11.741 |
| `heldout_orange_tiny` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.983 |
| `heldout_orange_tiny` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.306 |
| `heldout_orange_tiny` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.389 |
| `heldout_orange_tiny` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.921 |
| `heldout_orange_tiny` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.953 |
| `heldout_orange_tiny` | `lab_clahe_l_fixed` | 0.902 | 1.000 | 0.902 | 0.948 | 1.000 | 1.554 |
| `heldout_orange_tiny` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.239 |
| `heldout_orange_tiny` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.033 |
| `heldout_orange_tiny` | `lab_grayworld_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.263 |
| `heldout_orange_tiny` | `lab_grayworld_l_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 1.206 |
| `heldout_orange_tiny` | `lab_grayworld_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.122 |
| `heldout_orange_tiny` | `lab_grayworld_l_std_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 1.140 |
| `heldout_orange_tiny` | `lab_grayworld_local_fixed` | 0.492 | 1.000 | 0.492 | 0.660 | 1.000 | 1.242 |
| `heldout_orange_tiny` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 1.043 |
| `heldout_orange_tiny` | `lab_l_percentile_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.102 |
| `heldout_orange_tiny` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.036 |
| `heldout_orange_tiny` | `lab_local_illum_fixed` | 0.780 | 1.000 | 0.780 | 0.877 | 1.000 | 1.248 |
| `heldout_orange_tiny` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.973 |
| `heldout_orange_tiny` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.984 |
| `heldout_orange_tiny` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.099 |
| `heldout_orange_tiny` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.959 |
| `heldout_orange_tiny` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.285 |
| `heldout_orange_tiny` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.984 |
| `heldout_magenta_large` | `deltae_pct` | 0.994 | 1.000 | 0.994 | 0.997 | 1.000 | 66.176 |
| `heldout_magenta_large` | `hsl_pct` | 0.994 | 0.999 | 0.996 | 0.997 | 1.000 | 28.764 |
| `heldout_magenta_large` | `hsv_pct` | 0.992 | 1.000 | 0.993 | 0.996 | 1.000 | 29.384 |
| `heldout_magenta_large` | `lab_border_adaptive` | 0.985 | 0.999 | 0.986 | 0.993 | 1.000 | 59.335 |
| `heldout_magenta_large` | `lab_chroma_only_fixed` | 0.928 | 0.999 | 0.929 | 0.963 | 0.999 | 57.743 |
| `heldout_magenta_large` | `lab_clahe_l_fixed` | 0.979 | 0.998 | 0.980 | 0.989 | 1.000 | 62.011 |
| `heldout_magenta_large` | `lab_grayworld_border_adaptive` | 0.960 | 0.960 | 1.000 | 0.979 | 1.000 | 79.666 |
| `heldout_magenta_large` | `lab_grayworld_fixed` | 0.973 | 0.974 | 0.999 | 0.986 | 1.000 | 61.968 |
| `heldout_magenta_large` | `lab_grayworld_l_fixed` | 0.798 | 0.927 | 0.851 | 0.887 | 0.928 | 66.525 |
| `heldout_magenta_large` | `lab_grayworld_l_otsu` | 0.816 | 0.869 | 0.929 | 0.898 | 0.928 | 74.533 |
| `heldout_magenta_large` | `lab_grayworld_l_std_fixed` | 0.091 | 0.092 | 0.919 | 0.168 | 0.600 | 69.723 |
| `heldout_magenta_large` | `lab_grayworld_l_std_otsu` | 0.097 | 0.097 | 1.000 | 0.176 | 0.600 | 107.720 |
| `heldout_magenta_large` | `lab_grayworld_local_fixed` | 0.923 | 0.934 | 0.988 | 0.960 | 0.994 | 124.133 |
| `heldout_magenta_large` | `lab_grayworld_otsu` | 0.957 | 0.958 | 1.000 | 0.978 | 1.000 | 66.000 |
| `heldout_magenta_large` | `lab_l_percentile_fixed` | 0.879 | 0.903 | 0.971 | 0.936 | 0.938 | 65.229 |
| `heldout_magenta_large` | `lab_l_std_fixed` | 0.027 | 0.121 | 0.033 | 0.052 | 0.576 | 64.986 |
| `heldout_magenta_large` | `lab_local_illum_fixed` | 0.900 | 0.993 | 0.906 | 0.947 | 0.998 | 113.353 |
| `heldout_magenta_large` | `lab_otsu` | 0.986 | 0.987 | 0.999 | 0.993 | 1.000 | 65.624 |
| `heldout_magenta_large` | `lab_pct` | 0.980 | 0.999 | 0.980 | 0.990 | 1.000 | 66.668 |
| `heldout_magenta_large` | `lab_shades_gray_fixed` | 0.790 | 0.790 | 1.000 | 0.883 | 1.000 | 78.041 |
| `heldout_magenta_large` | `lch_pct` | 0.981 | 0.999 | 0.982 | 0.990 | 1.000 | 77.979 |
| `heldout_magenta_large` | `rgb_pct` | 0.975 | 1.000 | 0.975 | 0.988 | 1.000 | 14.242 |
| `heldout_magenta_large` | `xyz_pct` | 0.934 | 1.000 | 0.934 | 0.966 | 1.000 | 74.351 |
| `heldout_cyan_occlusion30` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.330 |
| `heldout_cyan_occlusion30` | `hsl_pct` | 0.981 | 0.981 | 1.000 | 0.990 | 1.000 | 3.132 |
| `heldout_cyan_occlusion30` | `hsv_pct` | 0.987 | 0.987 | 1.000 | 0.994 | 1.000 | 4.031 |
| `heldout_cyan_occlusion30` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.738 |
| `heldout_cyan_occlusion30` | `lab_chroma_only_fixed` | 0.713 | 0.713 | 1.000 | 0.832 | 1.000 | 11.165 |
| `heldout_cyan_occlusion30` | `lab_clahe_l_fixed` | 0.652 | 0.652 | 1.000 | 0.789 | 0.993 | 12.459 |
| `heldout_cyan_occlusion30` | `lab_grayworld_border_adaptive` | 0.861 | 0.861 | 1.000 | 0.925 | 1.000 | 11.418 |
| `heldout_cyan_occlusion30` | `lab_grayworld_fixed` | 0.614 | 0.614 | 1.000 | 0.760 | 1.000 | 11.646 |
| `heldout_cyan_occlusion30` | `lab_grayworld_l_fixed` | 0.175 | 0.175 | 1.000 | 0.297 | 0.713 | 13.100 |
| `heldout_cyan_occlusion30` | `lab_grayworld_l_otsu` | 0.210 | 0.210 | 1.000 | 0.347 | 0.713 | 12.833 |
| `heldout_cyan_occlusion30` | `lab_grayworld_l_std_fixed` | 0.123 | 0.123 | 1.000 | 0.219 | 0.495 | 12.768 |
| `heldout_cyan_occlusion30` | `lab_grayworld_l_std_otsu` | 0.197 | 0.197 | 1.000 | 0.329 | 0.495 | 12.461 |
| `heldout_cyan_occlusion30` | `lab_grayworld_local_fixed` | 0.164 | 0.164 | 1.000 | 0.281 | 0.933 | 16.537 |
| `heldout_cyan_occlusion30` | `lab_grayworld_otsu` | 0.799 | 0.799 | 1.000 | 0.888 | 1.000 | 12.434 |
| `heldout_cyan_occlusion30` | `lab_l_percentile_fixed` | 0.158 | 0.158 | 1.000 | 0.272 | 0.546 | 12.521 |
| `heldout_cyan_occlusion30` | `lab_l_std_fixed` | 0.152 | 0.152 | 1.000 | 0.264 | 0.418 | 13.344 |
| `heldout_cyan_occlusion30` | `lab_local_illum_fixed` | 0.309 | 0.309 | 1.000 | 0.472 | 0.906 | 16.042 |
| `heldout_cyan_occlusion30` | `lab_otsu` | 0.996 | 0.996 | 1.000 | 0.998 | 1.000 | 10.662 |
| `heldout_cyan_occlusion30` | `lab_pct` | 0.998 | 0.998 | 1.000 | 0.999 | 1.000 | 10.816 |
| `heldout_cyan_occlusion30` | `lab_shades_gray_fixed` | 0.148 | 0.148 | 1.000 | 0.258 | 1.000 | 12.561 |
| `heldout_cyan_occlusion30` | `lch_pct` | 0.987 | 0.987 | 1.000 | 0.993 | 1.000 | 11.016 |
| `heldout_cyan_occlusion30` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.509 |
| `heldout_cyan_occlusion30` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.690 |
| `heldout_red_occlusion55` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 9.676 |
| `heldout_red_occlusion55` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.774 |
| `heldout_red_occlusion55` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.319 |
| `heldout_red_occlusion55` | `lab_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.290 |
| `heldout_red_occlusion55` | `lab_chroma_only_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.360 |
| `heldout_red_occlusion55` | `lab_clahe_l_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.814 |
| `heldout_red_occlusion55` | `lab_grayworld_border_adaptive` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.289 |
| `heldout_red_occlusion55` | `lab_grayworld_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.189 |
| `heldout_red_occlusion55` | `lab_grayworld_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.721 | 12.909 |
| `heldout_red_occlusion55` | `lab_grayworld_l_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 0.721 | 12.673 |
| `heldout_red_occlusion55` | `lab_grayworld_l_std_fixed` | 0.916 | 0.916 | 1.000 | 0.956 | 1.000 | 12.608 |
| `heldout_red_occlusion55` | `lab_grayworld_l_std_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.484 |
| `heldout_red_occlusion55` | `lab_grayworld_local_fixed` | 0.831 | 1.000 | 0.831 | 0.907 | 1.000 | 17.720 |
| `heldout_red_occlusion55` | `lab_grayworld_otsu` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.004 |
| `heldout_red_occlusion55` | `lab_l_percentile_fixed` | 0.773 | 0.773 | 1.000 | 0.872 | 0.773 | 13.040 |
| `heldout_red_occlusion55` | `lab_l_std_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.795 |
| `heldout_red_occlusion55` | `lab_local_illum_fixed` | 0.969 | 1.000 | 0.969 | 0.984 | 1.000 | 15.623 |
| `heldout_red_occlusion55` | `lab_otsu` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.059 |
| `heldout_red_occlusion55` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.262 |
| `heldout_red_occlusion55` | `lab_shades_gray_fixed` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.806 |
| `heldout_red_occlusion55` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.488 |
| `heldout_red_occlusion55` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.689 |
| `heldout_red_occlusion55` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.920 |
| `heldout_yellow_photo_brick` | `deltae_pct` | 0.341 | 0.341 | 1.000 | 0.509 | 1.000 | 11.325 |
| `heldout_yellow_photo_brick` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.198 | 3.268 |
| `heldout_yellow_photo_brick` | `hsv_pct` | 0.208 | 0.208 | 1.000 | 0.344 | 0.267 | 4.024 |
| `heldout_yellow_photo_brick` | `lab_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.162 |
| `heldout_yellow_photo_brick` | `lab_chroma_only_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.998 | 12.081 |
| `heldout_yellow_photo_brick` | `lab_clahe_l_fixed` | 0.878 | 0.878 | 1.000 | 0.935 | 1.000 | 12.525 |
| `heldout_yellow_photo_brick` | `lab_grayworld_border_adaptive` | 0.998 | 0.998 | 1.000 | 0.999 | 1.000 | 13.442 |
| `heldout_yellow_photo_brick` | `lab_grayworld_fixed` | 0.999 | 0.999 | 1.000 | 1.000 | 1.000 | 12.888 |
| `heldout_yellow_photo_brick` | `lab_grayworld_l_fixed` | 0.559 | 0.559 | 1.000 | 0.718 | 1.000 | 14.154 |
| `heldout_yellow_photo_brick` | `lab_grayworld_l_otsu` | 0.844 | 0.844 | 1.000 | 0.916 | 1.000 | 15.298 |
| `heldout_yellow_photo_brick` | `lab_grayworld_l_std_fixed` | 0.524 | 0.524 | 1.000 | 0.688 | 1.000 | 13.750 |
| `heldout_yellow_photo_brick` | `lab_grayworld_l_std_otsu` | 0.996 | 0.996 | 1.000 | 0.998 | 1.000 | 14.183 |
| `heldout_yellow_photo_brick` | `lab_grayworld_local_fixed` | 0.601 | 0.601 | 1.000 | 0.750 | 0.991 | 19.056 |
| `heldout_yellow_photo_brick` | `lab_grayworld_otsu` | 0.972 | 0.972 | 1.000 | 0.986 | 1.000 | 14.064 |
| `heldout_yellow_photo_brick` | `lab_l_percentile_fixed` | 0.191 | 0.191 | 1.000 | 0.321 | 0.997 | 16.869 |
| `heldout_yellow_photo_brick` | `lab_l_std_fixed` | 0.210 | 0.210 | 1.000 | 0.348 | 1.000 | 14.230 |
| `heldout_yellow_photo_brick` | `lab_local_illum_fixed` | 0.199 | 0.199 | 1.000 | 0.332 | 0.926 | 16.420 |
| `heldout_yellow_photo_brick` | `lab_otsu` | 0.198 | 0.198 | 1.000 | 0.330 | 1.000 | 12.714 |
| `heldout_yellow_photo_brick` | `lab_pct` | 0.887 | 0.887 | 1.000 | 0.940 | 1.000 | 12.863 |
| `heldout_yellow_photo_brick` | `lab_shades_gray_fixed` | 0.281 | 0.281 | 1.000 | 0.439 | 1.000 | 14.264 |
| `heldout_yellow_photo_brick` | `lch_pct` | 0.244 | 0.244 | 1.000 | 0.392 | 0.992 | 13.032 |
| `heldout_yellow_photo_brick` | `rgb_pct` | 0.352 | 0.352 | 1.000 | 0.521 | 0.867 | 2.663 |
| `heldout_yellow_photo_brick` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.790 | 12.842 |
| `heldout_green_photo_ferns` | `deltae_pct` | 0.431 | 0.431 | 1.000 | 0.602 | 1.000 | 12.696 |
| `heldout_green_photo_ferns` | `hsl_pct` | 0.395 | 0.395 | 1.000 | 0.566 | 1.000 | 3.265 |
| `heldout_green_photo_ferns` | `hsv_pct` | 0.398 | 0.398 | 1.000 | 0.569 | 1.000 | 3.805 |
| `heldout_green_photo_ferns` | `lab_border_adaptive` | 0.998 | 0.998 | 1.000 | 0.999 | 1.000 | 13.132 |
| `heldout_green_photo_ferns` | `lab_chroma_only_fixed` | 0.744 | 0.744 | 1.000 | 0.853 | 1.000 | 14.593 |
| `heldout_green_photo_ferns` | `lab_clahe_l_fixed` | 0.483 | 0.483 | 1.000 | 0.652 | 0.988 | 14.581 |
| `heldout_green_photo_ferns` | `lab_grayworld_border_adaptive` | 0.999 | 0.999 | 1.000 | 0.999 | 1.000 | 13.422 |
| `heldout_green_photo_ferns` | `lab_grayworld_fixed` | 0.731 | 0.731 | 1.000 | 0.844 | 1.000 | 13.463 |
| `heldout_green_photo_ferns` | `lab_grayworld_l_fixed` | 0.259 | 0.259 | 1.000 | 0.411 | 1.000 | 15.921 |
| `heldout_green_photo_ferns` | `lab_grayworld_l_otsu` | 0.370 | 0.370 | 1.000 | 0.540 | 1.000 | 15.464 |
| `heldout_green_photo_ferns` | `lab_grayworld_l_std_fixed` | 0.215 | 0.215 | 1.000 | 0.353 | 1.000 | 14.853 |
| `heldout_green_photo_ferns` | `lab_grayworld_l_std_otsu` | 0.358 | 0.358 | 1.000 | 0.527 | 1.000 | 14.769 |
| `heldout_green_photo_ferns` | `lab_grayworld_local_fixed` | 0.258 | 0.258 | 1.000 | 0.410 | 0.815 | 17.951 |
| `heldout_green_photo_ferns` | `lab_grayworld_otsu` | 0.360 | 0.360 | 1.000 | 0.530 | 1.000 | 13.784 |
| `heldout_green_photo_ferns` | `lab_l_percentile_fixed` | 0.199 | 0.199 | 1.000 | 0.332 | 1.000 | 14.249 |
| `heldout_green_photo_ferns` | `lab_l_std_fixed` | 0.217 | 0.217 | 1.000 | 0.356 | 1.000 | 13.314 |
| `heldout_green_photo_ferns` | `lab_local_illum_fixed` | 0.218 | 0.218 | 1.000 | 0.359 | 0.881 | 16.912 |
| `heldout_green_photo_ferns` | `lab_otsu` | 0.296 | 0.296 | 1.000 | 0.457 | 1.000 | 12.873 |
| `heldout_green_photo_ferns` | `lab_pct` | 0.465 | 0.465 | 1.000 | 0.635 | 1.000 | 11.748 |
| `heldout_green_photo_ferns` | `lab_shades_gray_fixed` | 0.203 | 0.203 | 1.000 | 0.337 | 1.000 | 13.736 |
| `heldout_green_photo_ferns` | `lch_pct` | 0.431 | 0.431 | 1.000 | 0.603 | 1.000 | 11.876 |
| `heldout_green_photo_ferns` | `rgb_pct` | 0.396 | 0.396 | 1.000 | 0.567 | 1.000 | 3.124 |
| `heldout_green_photo_ferns` | `xyz_pct` | 0.550 | 0.550 | 1.000 | 0.709 | 1.000 | 15.669 |
| `heldout_copper_photo_grass` | `deltae_pct` | 0.295 | 0.296 | 0.988 | 0.455 | 0.937 | 11.730 |
| `heldout_copper_photo_grass` | `hsl_pct` | 0.800 | 0.825 | 0.964 | 0.889 | 0.980 | 3.081 |
| `heldout_copper_photo_grass` | `hsv_pct` | 0.834 | 0.842 | 0.988 | 0.909 | 0.992 | 3.576 |
| `heldout_copper_photo_grass` | `lab_border_adaptive` | 0.911 | 0.987 | 0.922 | 0.954 | 0.994 | 12.142 |
| `heldout_copper_photo_grass` | `lab_chroma_only_fixed` | 0.890 | 0.976 | 0.910 | 0.942 | 0.987 | 11.555 |
| `heldout_copper_photo_grass` | `lab_clahe_l_fixed` | 0.918 | 0.945 | 0.970 | 0.957 | 0.992 | 11.285 |
| `heldout_copper_photo_grass` | `lab_grayworld_border_adaptive` | 0.000 | 0.500 | 0.000 | 0.000 | 0.093 | 11.869 |
| `heldout_copper_photo_grass` | `lab_grayworld_fixed` | 0.001 | 0.001 | 0.008 | 0.002 | 0.093 | 11.570 |
| `heldout_copper_photo_grass` | `lab_grayworld_l_fixed` | 0.003 | 0.004 | 0.027 | 0.006 | 0.095 | 13.403 |
| `heldout_copper_photo_grass` | `lab_grayworld_l_otsu` | 0.003 | 0.003 | 0.024 | 0.006 | 0.095 | 13.409 |
| `heldout_copper_photo_grass` | `lab_grayworld_l_std_fixed` | 0.005 | 0.005 | 0.041 | 0.009 | 0.094 | 12.282 |
| `heldout_copper_photo_grass` | `lab_grayworld_l_std_otsu` | 0.005 | 0.006 | 0.047 | 0.010 | 0.094 | 13.138 |
| `heldout_copper_photo_grass` | `lab_grayworld_local_fixed` | 0.011 | 0.012 | 0.093 | 0.021 | 0.092 | 20.760 |
| `heldout_copper_photo_grass` | `lab_grayworld_otsu` | 0.007 | 0.008 | 0.069 | 0.014 | 0.093 | 11.876 |
| `heldout_copper_photo_grass` | `lab_l_percentile_fixed` | 0.104 | 0.104 | 1.000 | 0.188 | 0.980 | 11.985 |
| `heldout_copper_photo_grass` | `lab_l_std_fixed` | 0.150 | 0.150 | 1.000 | 0.260 | 0.995 | 11.403 |
| `heldout_copper_photo_grass` | `lab_local_illum_fixed` | 0.143 | 0.143 | 1.000 | 0.251 | 0.964 | 16.057 |
| `heldout_copper_photo_grass` | `lab_otsu` | 0.908 | 0.926 | 0.980 | 0.952 | 0.994 | 10.825 |
| `heldout_copper_photo_grass` | `lab_pct` | 0.905 | 0.921 | 0.981 | 0.950 | 0.994 | 11.671 |
| `heldout_copper_photo_grass` | `lab_shades_gray_fixed` | 0.093 | 0.093 | 1.000 | 0.171 | 0.810 | 12.860 |
| `heldout_copper_photo_grass` | `lch_pct` | 0.203 | 0.203 | 1.000 | 0.337 | 0.991 | 11.362 |
| `heldout_copper_photo_grass` | `rgb_pct` | 0.754 | 0.757 | 0.995 | 0.860 | 0.994 | 2.396 |
| `heldout_copper_photo_grass` | `xyz_pct` | 0.218 | 0.218 | 0.985 | 0.357 | 0.970 | 11.200 |
| `heldout_blue_photo_gravel` | `deltae_pct` | 0.703 | 0.703 | 1.000 | 0.826 | 0.997 | 10.310 |
| `heldout_blue_photo_gravel` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.533 | 2.486 |
| `heldout_blue_photo_gravel` | `hsv_pct` | 0.933 | 0.933 | 1.000 | 0.965 | 0.993 | 3.586 |
| `heldout_blue_photo_gravel` | `lab_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 0.988 | 10.673 |
| `heldout_blue_photo_gravel` | `lab_chroma_only_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.973 | 10.609 |
| `heldout_blue_photo_gravel` | `lab_clahe_l_fixed` | 0.983 | 0.984 | 1.000 | 0.992 | 0.987 | 11.665 |
| `heldout_blue_photo_gravel` | `lab_grayworld_border_adaptive` | 0.996 | 0.996 | 1.000 | 0.998 | 1.000 | 11.115 |
| `heldout_blue_photo_gravel` | `lab_grayworld_fixed` | 0.996 | 0.996 | 1.000 | 0.998 | 1.000 | 11.604 |
| `heldout_blue_photo_gravel` | `lab_grayworld_l_fixed` | 0.942 | 0.942 | 1.000 | 0.970 | 1.000 | 12.713 |
| `heldout_blue_photo_gravel` | `lab_grayworld_l_otsu` | 0.997 | 0.997 | 1.000 | 0.998 | 1.000 | 12.735 |
| `heldout_blue_photo_gravel` | `lab_grayworld_l_std_fixed` | 0.585 | 0.585 | 1.000 | 0.738 | 1.000 | 12.812 |
| `heldout_blue_photo_gravel` | `lab_grayworld_l_std_otsu` | 0.994 | 0.994 | 1.000 | 0.997 | 1.000 | 12.740 |
| `heldout_blue_photo_gravel` | `lab_grayworld_local_fixed` | 0.590 | 0.590 | 1.000 | 0.742 | 0.926 | 15.789 |
| `heldout_blue_photo_gravel` | `lab_grayworld_otsu` | 0.993 | 0.993 | 1.000 | 0.997 | 1.000 | 11.651 |
| `heldout_blue_photo_gravel` | `lab_l_percentile_fixed` | 0.363 | 0.363 | 1.000 | 0.533 | 0.989 | 11.138 |
| `heldout_blue_photo_gravel` | `lab_l_std_fixed` | 0.411 | 0.411 | 1.000 | 0.582 | 0.990 | 12.236 |
| `heldout_blue_photo_gravel` | `lab_local_illum_fixed` | 0.380 | 0.380 | 1.000 | 0.551 | 0.932 | 16.186 |
| `heldout_blue_photo_gravel` | `lab_otsu` | 0.580 | 0.580 | 1.000 | 0.734 | 0.988 | 11.280 |
| `heldout_blue_photo_gravel` | `lab_pct` | 0.978 | 0.978 | 1.000 | 0.989 | 0.988 | 11.106 |
| `heldout_blue_photo_gravel` | `lab_shades_gray_fixed` | 0.447 | 0.447 | 1.000 | 0.618 | 1.000 | 12.905 |
| `heldout_blue_photo_gravel` | `lch_pct` | 0.974 | 0.974 | 1.000 | 0.987 | 0.988 | 11.347 |
| `heldout_blue_photo_gravel` | `rgb_pct` | 0.815 | 0.815 | 1.000 | 0.898 | 0.984 | 2.523 |
| `heldout_blue_photo_gravel` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.587 | 11.336 |
| `heldout_magenta_stopmotion_clay` | `deltae_pct` | 0.666 | 0.667 | 0.999 | 0.800 | 0.995 | 10.945 |
| `heldout_magenta_stopmotion_clay` | `hsl_pct` | 0.950 | 0.957 | 0.993 | 0.975 | 0.998 | 2.998 |
| `heldout_magenta_stopmotion_clay` | `hsv_pct` | 0.956 | 0.963 | 0.993 | 0.978 | 0.998 | 3.383 |
| `heldout_magenta_stopmotion_clay` | `lab_border_adaptive` | 0.966 | 0.987 | 0.979 | 0.983 | 0.998 | 13.228 |
| `heldout_magenta_stopmotion_clay` | `lab_chroma_only_fixed` | 0.941 | 0.990 | 0.950 | 0.970 | 0.997 | 10.947 |
| `heldout_magenta_stopmotion_clay` | `lab_clahe_l_fixed` | 0.951 | 0.970 | 0.980 | 0.975 | 0.997 | 11.090 |
| `heldout_magenta_stopmotion_clay` | `lab_grayworld_border_adaptive` | 0.798 | 0.805 | 0.990 | 0.888 | 0.992 | 12.586 |
| `heldout_magenta_stopmotion_clay` | `lab_grayworld_fixed` | 0.753 | 0.757 | 0.992 | 0.859 | 0.992 | 12.025 |
| `heldout_magenta_stopmotion_clay` | `lab_grayworld_l_fixed` | 0.473 | 0.474 | 1.000 | 0.643 | 0.993 | 12.493 |
| `heldout_magenta_stopmotion_clay` | `lab_grayworld_l_otsu` | 0.528 | 0.529 | 0.999 | 0.691 | 0.993 | 13.719 |
| `heldout_magenta_stopmotion_clay` | `lab_grayworld_l_std_fixed` | 0.367 | 0.367 | 1.000 | 0.537 | 0.991 | 12.489 |
| `heldout_magenta_stopmotion_clay` | `lab_grayworld_l_std_otsu` | 0.482 | 0.482 | 0.999 | 0.651 | 0.991 | 12.220 |
| `heldout_magenta_stopmotion_clay` | `lab_grayworld_local_fixed` | 0.456 | 0.458 | 0.993 | 0.626 | 0.900 | 16.339 |
| `heldout_magenta_stopmotion_clay` | `lab_grayworld_otsu` | 0.486 | 0.486 | 0.999 | 0.654 | 0.992 | 11.315 |
| `heldout_magenta_stopmotion_clay` | `lab_l_percentile_fixed` | 0.275 | 0.275 | 1.000 | 0.431 | 0.998 | 12.482 |
| `heldout_magenta_stopmotion_clay` | `lab_l_std_fixed` | 0.397 | 0.397 | 1.000 | 0.568 | 0.998 | 11.115 |
| `heldout_magenta_stopmotion_clay` | `lab_local_illum_fixed` | 0.348 | 0.349 | 0.998 | 0.517 | 0.962 | 15.371 |
| `heldout_magenta_stopmotion_clay` | `lab_otsu` | 0.854 | 0.856 | 0.998 | 0.921 | 0.998 | 11.173 |
| `heldout_magenta_stopmotion_clay` | `lab_pct` | 0.952 | 0.960 | 0.992 | 0.976 | 0.998 | 10.924 |
| `heldout_magenta_stopmotion_clay` | `lab_shades_gray_fixed` | 0.307 | 0.307 | 1.000 | 0.469 | 0.997 | 13.057 |
| `heldout_magenta_stopmotion_clay` | `lch_pct` | 0.673 | 0.675 | 0.996 | 0.805 | 0.992 | 10.553 |
| `heldout_magenta_stopmotion_clay` | `rgb_pct` | 0.950 | 0.956 | 0.994 | 0.974 | 0.999 | 2.397 |
| `heldout_magenta_stopmotion_clay` | `xyz_pct` | 0.854 | 0.894 | 0.951 | 0.921 | 0.985 | 10.432 |
| `heldout_teal_stopmotion_iguanodon` | `deltae_pct` | 0.434 | 0.434 | 1.000 | 0.606 | 1.000 | 10.615 |
| `heldout_teal_stopmotion_iguanodon` | `hsl_pct` | 0.363 | 0.363 | 1.000 | 0.532 | 1.000 | 2.770 |
| `heldout_teal_stopmotion_iguanodon` | `hsv_pct` | 0.377 | 0.377 | 1.000 | 0.547 | 1.000 | 4.028 |
| `heldout_teal_stopmotion_iguanodon` | `lab_border_adaptive` | 0.992 | 0.992 | 1.000 | 0.996 | 1.000 | 10.732 |
| `heldout_teal_stopmotion_iguanodon` | `lab_chroma_only_fixed` | 0.444 | 0.444 | 1.000 | 0.615 | 1.000 | 10.810 |
| `heldout_teal_stopmotion_iguanodon` | `lab_clahe_l_fixed` | 0.333 | 0.333 | 1.000 | 0.500 | 0.948 | 11.783 |
| `heldout_teal_stopmotion_iguanodon` | `lab_grayworld_border_adaptive` | 0.986 | 0.986 | 1.000 | 0.993 | 1.000 | 11.731 |
| `heldout_teal_stopmotion_iguanodon` | `lab_grayworld_fixed` | 0.289 | 0.289 | 1.000 | 0.448 | 1.000 | 11.776 |
| `heldout_teal_stopmotion_iguanodon` | `lab_grayworld_l_fixed` | 0.191 | 0.191 | 1.000 | 0.320 | 0.996 | 12.125 |
| `heldout_teal_stopmotion_iguanodon` | `lab_grayworld_l_otsu` | 0.354 | 0.354 | 1.000 | 0.523 | 0.996 | 12.470 |
| `heldout_teal_stopmotion_iguanodon` | `lab_grayworld_l_std_fixed` | 0.187 | 0.187 | 1.000 | 0.315 | 0.999 | 12.012 |
| `heldout_teal_stopmotion_iguanodon` | `lab_grayworld_l_std_otsu` | 0.618 | 0.618 | 1.000 | 0.764 | 0.999 | 12.556 |
| `heldout_teal_stopmotion_iguanodon` | `lab_grayworld_local_fixed` | 0.184 | 0.184 | 1.000 | 0.311 | 0.764 | 15.867 |
| `heldout_teal_stopmotion_iguanodon` | `lab_grayworld_otsu` | 0.414 | 0.414 | 1.000 | 0.585 | 1.000 | 11.963 |
| `heldout_teal_stopmotion_iguanodon` | `lab_l_percentile_fixed` | 0.183 | 0.183 | 1.000 | 0.309 | 0.482 | 10.948 |
| `heldout_teal_stopmotion_iguanodon` | `lab_l_std_fixed` | 0.185 | 0.185 | 1.000 | 0.313 | 0.979 | 11.707 |
| `heldout_teal_stopmotion_iguanodon` | `lab_local_illum_fixed` | 0.203 | 0.203 | 1.000 | 0.338 | 0.668 | 15.276 |
| `heldout_teal_stopmotion_iguanodon` | `lab_otsu` | 0.385 | 0.385 | 1.000 | 0.556 | 1.000 | 10.631 |
| `heldout_teal_stopmotion_iguanodon` | `lab_pct` | 0.393 | 0.393 | 1.000 | 0.564 | 1.000 | 10.494 |
| `heldout_teal_stopmotion_iguanodon` | `lab_shades_gray_fixed` | 0.185 | 0.185 | 1.000 | 0.313 | 1.000 | 11.972 |
| `heldout_teal_stopmotion_iguanodon` | `lch_pct` | 0.369 | 0.369 | 1.000 | 0.539 | 1.000 | 11.075 |
| `heldout_teal_stopmotion_iguanodon` | `rgb_pct` | 0.510 | 0.510 | 1.000 | 0.675 | 1.000 | 2.315 |
| `heldout_teal_stopmotion_iguanodon` | `xyz_pct` | 0.726 | 0.726 | 1.000 | 0.841 | 1.000 | 10.641 |
| `heldout_yellow_stopmotion_production` | `deltae_pct` | 0.966 | 0.966 | 1.000 | 0.983 | 0.986 | 10.657 |
| `heldout_yellow_stopmotion_production` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.971 | 3.151 |
| `heldout_yellow_stopmotion_production` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.964 | 3.491 |
| `heldout_yellow_stopmotion_production` | `lab_border_adaptive` | 0.000 | 0.000 | 0.000 | 0.000 | 0.977 | 11.038 |
| `heldout_yellow_stopmotion_production` | `lab_chroma_only_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.969 | 10.397 |
| `heldout_yellow_stopmotion_production` | `lab_clahe_l_fixed` | 0.000 | 0.000 | 0.000 | 0.000 | 0.974 | 11.332 |
| `heldout_yellow_stopmotion_production` | `lab_grayworld_border_adaptive` | 0.952 | 0.952 | 1.000 | 0.975 | 0.976 | 11.201 |
| `heldout_yellow_stopmotion_production` | `lab_grayworld_fixed` | 0.945 | 0.945 | 1.000 | 0.972 | 0.976 | 11.275 |
| `heldout_yellow_stopmotion_production` | `lab_grayworld_l_fixed` | 0.544 | 0.544 | 1.000 | 0.705 | 0.971 | 12.634 |
| `heldout_yellow_stopmotion_production` | `lab_grayworld_l_otsu` | 0.106 | 0.106 | 1.000 | 0.191 | 0.971 | 12.951 |
| `heldout_yellow_stopmotion_production` | `lab_grayworld_l_std_fixed` | 0.160 | 0.160 | 1.000 | 0.276 | 0.977 | 12.397 |
| `heldout_yellow_stopmotion_production` | `lab_grayworld_l_std_otsu` | 0.730 | 0.730 | 1.000 | 0.844 | 0.977 | 12.322 |
| `heldout_yellow_stopmotion_production` | `lab_grayworld_local_fixed` | 0.646 | 0.646 | 1.000 | 0.785 | 0.932 | 15.962 |
| `heldout_yellow_stopmotion_production` | `lab_grayworld_otsu` | 0.108 | 0.108 | 1.000 | 0.195 | 0.976 | 11.287 |
| `heldout_yellow_stopmotion_production` | `lab_l_percentile_fixed` | 0.308 | 0.308 | 1.000 | 0.471 | 0.973 | 11.824 |
| `heldout_yellow_stopmotion_production` | `lab_l_std_fixed` | 0.858 | 0.858 | 1.000 | 0.923 | 0.979 | 11.254 |
| `heldout_yellow_stopmotion_production` | `lab_local_illum_fixed` | 0.901 | 0.905 | 0.995 | 0.948 | 0.925 | 15.020 |
| `heldout_yellow_stopmotion_production` | `lab_otsu` | 0.107 | 0.107 | 1.000 | 0.194 | 0.977 | 10.681 |
| `heldout_yellow_stopmotion_production` | `lab_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.977 | 10.322 |
| `heldout_yellow_stopmotion_production` | `lab_shades_gray_fixed` | 0.184 | 0.184 | 1.000 | 0.310 | 0.976 | 13.119 |
| `heldout_yellow_stopmotion_production` | `lch_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.976 | 10.813 |
| `heldout_yellow_stopmotion_production` | `rgb_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.977 | 2.484 |
| `heldout_yellow_stopmotion_production` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.989 | 10.082 |
| `heldout_copper_vfx_synth` | `deltae_pct` | 0.947 | 0.947 | 0.999 | 0.973 | 0.999 | 10.678 |
| `heldout_copper_vfx_synth` | `hsl_pct` | 0.965 | 0.996 | 0.969 | 0.982 | 0.999 | 2.932 |
| `heldout_copper_vfx_synth` | `hsv_pct` | 0.974 | 0.993 | 0.980 | 0.987 | 0.999 | 3.707 |
| `heldout_copper_vfx_synth` | `lab_border_adaptive` | 0.978 | 0.993 | 0.985 | 0.989 | 0.999 | 11.179 |
| `heldout_copper_vfx_synth` | `lab_chroma_only_fixed` | 0.916 | 0.965 | 0.947 | 0.956 | 0.990 | 10.532 |
| `heldout_copper_vfx_synth` | `lab_clahe_l_fixed` | 0.896 | 0.944 | 0.947 | 0.945 | 0.979 | 11.884 |
| `heldout_copper_vfx_synth` | `lab_grayworld_border_adaptive` | 0.934 | 0.935 | 0.999 | 0.966 | 0.999 | 12.014 |
| `heldout_copper_vfx_synth` | `lab_grayworld_fixed` | 0.757 | 0.757 | 1.000 | 0.862 | 0.999 | 11.897 |
| `heldout_copper_vfx_synth` | `lab_grayworld_l_fixed` | 0.111 | 0.111 | 0.998 | 0.200 | 0.465 | 13.061 |
| `heldout_copper_vfx_synth` | `lab_grayworld_l_otsu` | 0.139 | 0.140 | 0.987 | 0.245 | 0.465 | 13.188 |
| `heldout_copper_vfx_synth` | `lab_grayworld_l_std_fixed` | 0.077 | 0.077 | 1.000 | 0.144 | 0.084 | 12.129 |
| `heldout_copper_vfx_synth` | `lab_grayworld_l_std_otsu` | 0.036 | 0.039 | 0.292 | 0.069 | 0.084 | 13.129 |
| `heldout_copper_vfx_synth` | `lab_grayworld_local_fixed` | 0.118 | 0.118 | 1.000 | 0.212 | 0.996 | 16.874 |
| `heldout_copper_vfx_synth` | `lab_grayworld_otsu` | 0.975 | 0.984 | 0.991 | 0.987 | 0.999 | 12.320 |
| `heldout_copper_vfx_synth` | `lab_l_percentile_fixed` | 0.095 | 0.095 | 1.000 | 0.173 | 0.472 | 12.037 |
| `heldout_copper_vfx_synth` | `lab_l_std_fixed` | 0.080 | 0.082 | 0.779 | 0.149 | 0.085 | 12.168 |
| `heldout_copper_vfx_synth` | `lab_local_illum_fixed` | 0.463 | 0.463 | 1.000 | 0.633 | 0.999 | 15.312 |
| `heldout_copper_vfx_synth` | `lab_otsu` | 0.945 | 0.946 | 0.999 | 0.972 | 0.999 | 11.198 |
| `heldout_copper_vfx_synth` | `lab_pct` | 0.981 | 0.987 | 0.994 | 0.990 | 0.999 | 10.644 |
| `heldout_copper_vfx_synth` | `lab_shades_gray_fixed` | 0.092 | 0.092 | 1.000 | 0.168 | 0.997 | 13.968 |
| `heldout_copper_vfx_synth` | `lch_pct` | 0.984 | 0.986 | 0.998 | 0.992 | 1.000 | 11.845 |
| `heldout_copper_vfx_synth` | `rgb_pct` | 0.963 | 0.968 | 0.994 | 0.981 | 0.999 | 2.455 |
| `heldout_copper_vfx_synth` | `xyz_pct` | 0.864 | 0.966 | 0.890 | 0.927 | 0.986 | 11.125 |
| `heldout_violet_vfx_synth` | `deltae_pct` | 0.987 | 0.997 | 0.990 | 0.993 | 1.000 | 10.934 |
| `heldout_violet_vfx_synth` | `hsl_pct` | 0.974 | 0.997 | 0.977 | 0.987 | 0.999 | 2.826 |
| `heldout_violet_vfx_synth` | `hsv_pct` | 0.971 | 0.998 | 0.973 | 0.985 | 0.999 | 3.961 |
| `heldout_violet_vfx_synth` | `lab_border_adaptive` | 0.965 | 0.995 | 0.970 | 0.982 | 0.998 | 12.886 |
| `heldout_violet_vfx_synth` | `lab_chroma_only_fixed` | 0.890 | 0.996 | 0.893 | 0.942 | 0.994 | 11.392 |
| `heldout_violet_vfx_synth` | `lab_clahe_l_fixed` | 0.730 | 0.987 | 0.737 | 0.844 | 0.982 | 12.189 |
| `heldout_violet_vfx_synth` | `lab_grayworld_border_adaptive` | 0.838 | 0.844 | 0.992 | 0.912 | 0.996 | 15.477 |
| `heldout_violet_vfx_synth` | `lab_grayworld_fixed` | 0.925 | 0.938 | 0.985 | 0.961 | 0.996 | 12.756 |
| `heldout_violet_vfx_synth` | `lab_grayworld_l_fixed` | 0.232 | 0.282 | 0.564 | 0.376 | 0.397 | 13.090 |
| `heldout_violet_vfx_synth` | `lab_grayworld_l_otsu` | 0.146 | 0.151 | 0.831 | 0.255 | 0.397 | 13.475 |
| `heldout_violet_vfx_synth` | `lab_grayworld_l_std_fixed` | 0.197 | 0.201 | 0.897 | 0.329 | 0.311 | 13.151 |
| `heldout_violet_vfx_synth` | `lab_grayworld_l_std_otsu` | 0.168 | 0.169 | 0.953 | 0.288 | 0.311 | 13.191 |
| `heldout_violet_vfx_synth` | `lab_grayworld_local_fixed` | 0.414 | 0.423 | 0.953 | 0.586 | 0.832 | 17.091 |
| `heldout_violet_vfx_synth` | `lab_grayworld_otsu` | 0.839 | 0.845 | 0.992 | 0.913 | 0.996 | 12.547 |
| `heldout_violet_vfx_synth` | `lab_l_percentile_fixed` | 0.150 | 0.163 | 0.639 | 0.260 | 0.262 | 12.690 |
| `heldout_violet_vfx_synth` | `lab_l_std_fixed` | 0.118 | 0.172 | 0.276 | 0.212 | 0.171 | 11.544 |
| `heldout_violet_vfx_synth` | `lab_local_illum_fixed` | 0.629 | 0.664 | 0.923 | 0.773 | 0.914 | 15.918 |
| `heldout_violet_vfx_synth` | `lab_otsu` | 0.896 | 0.900 | 0.996 | 0.945 | 0.998 | 11.083 |
| `heldout_violet_vfx_synth` | `lab_pct` | 0.960 | 0.997 | 0.963 | 0.980 | 0.998 | 11.464 |
| `heldout_violet_vfx_synth` | `lab_shades_gray_fixed` | 0.324 | 0.324 | 1.000 | 0.490 | 0.997 | 13.919 |
| `heldout_violet_vfx_synth` | `lch_pct` | 0.962 | 0.997 | 0.965 | 0.981 | 0.998 | 11.808 |
| `heldout_violet_vfx_synth` | `rgb_pct` | 0.942 | 1.000 | 0.942 | 0.970 | 1.000 | 2.404 |
| `heldout_violet_vfx_synth` | `xyz_pct` | 0.819 | 1.000 | 0.819 | 0.901 | 1.000 | 11.511 |

## Baseline regression

- **Status:** `baseline_created`

## Scope and interpretation

Observations in this report are measurements on the declared fixture set and configuration. Interpretations, failed approaches, and architectural decisions are recorded in the persistent knowledge registry under `experiments/knowledge/`.
