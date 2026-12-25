# Phase 3B: color-distance metrics across an expanded generalization fixture set

- **Experiment:** `color-generalization-v1` version `1.0.0`
- **Generated:** 2026-12-25T18:57:16Z
- **Config:** `experiments/color_generalization_v1/config.json`
- **Git commit:** `ad50759`
- **Runtime:** Python 3.12.16, OpenCV 5.1.0, NumPy 2.5.5
- **Fixture set:** `color_generalization_v1` version `1.0.0` (69 fixtures)

Reevaluates the seven Phase 2 normalized color-distance metrics on 69 fixtures spanning diverse target colors, geometries, illumination conditions, backgrounds, resolutions, JPEG compression, partial occlusion, and real-photo/stop-motion composite backgrounds. One global tolerance per metric is calibrated only on the 10 calibration-split fixtures and applied unchanged to development and held-out splits.

> Phase 3B offline experiment. No production/frozen recognizer changes, no live capture/input, and no upstream code execution. Held-out fixtures were not used for threshold selection.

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
      "tolerance_pct": 11.25
    },
    "hsl_pct": {
      "calibration_macro_f1": 0.997348,
      "calibration_macro_iou": 0.994834,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.948341,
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
      "tolerance_pct": 8.75
    },
    "hsv_pct": {
      "calibration_macro_f1": 0.997982,
      "calibration_macro_iou": 0.996045,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.960447,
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
      "tolerance_pct": 11.5
    },
    "lab_pct": {
      "calibration_macro_f1": 0.998402,
      "calibration_macro_iou": 0.996854,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.968543,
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
      "tolerance_pct": 8.75
    },
    "lch_pct": {
      "calibration_macro_f1": 0.998174,
      "calibration_macro_iou": 0.996413,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.964128,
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
      "tolerance_pct": 10.5
    },
    "rgb_pct": {
      "calibration_macro_f1": 0.99988,
      "calibration_macro_iou": 0.999761,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.997612,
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
      "tolerance_pct": 12.5
    },
    "xyz_pct": {
      "calibration_macro_f1": 0.999655,
      "calibration_macro_iou": 0.999312,
      "calibration_max_iou": 1.0,
      "calibration_min_iou": 0.993123,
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
      "tolerance_pct": 5.5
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
  "calibration_policy": "One global 0-100 tolerance per metric maximizes macro mask IoU across calibration-split fixtures only (equal weight per fixture), with macro F1 tie-breaking. Development and held-out fixtures never influence threshold selection.",
  "calibration_split": "calibration",
  "parity_note": "Formulas reuse the Phase 2 clean-room color_math implementation; upstream Simba was not executed. This is clean-room mathematical parity, not runtime binary parity."
}
```

## Aggregate results

| Algorithm | IoU | Precision | Recall | F1 | Accuracy | Pixel AP | Median ms | p95 ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `deltae_pct` | 0.833 | 0.839 | 0.922 | 0.864 | 0.952 | 0.986 | 12.755 | 33.653 |
| `hsl_pct` | 0.707 | 0.712 | 0.748 | 0.722 | 0.929 | 0.980 | 3.603 | 12.064 |
| `hsv_pct` | 0.799 | 0.803 | 0.851 | 0.815 | 0.945 | 0.988 | 4.394 | 12.629 |
| `lab_pct` | 0.852 | 0.857 | 0.894 | 0.867 | 0.965 | 0.999 | 13.083 | 32.756 |
| `lch_pct` | 0.816 | 0.820 | 0.894 | 0.841 | 0.947 | 0.999 | 13.223 | 35.564 |
| `rgb_pct` | 0.838 | 0.850 | 0.886 | 0.858 | 0.957 | 0.973 | 2.991 | 7.166 |
| `xyz_pct` | 0.673 | 0.727 | 0.713 | 0.704 | 0.936 | 0.960 | 12.901 | 33.553 |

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
| `cal_copper_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.008 |
| `cal_copper_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.712 |
| `cal_copper_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 5.764 |
| `cal_copper_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.424 |
| `cal_copper_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.527 |
| `cal_copper_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.297 |
| `cal_copper_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.550 |
| `cal_red_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.214 |
| `cal_red_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.618 |
| `cal_red_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 5.498 |
| `cal_red_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.145 |
| `cal_red_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.625 |
| `cal_red_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.215 |
| `cal_red_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.726 |
| `cal_green_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 15.414 |
| `cal_green_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.616 |
| `cal_green_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 5.356 |
| `cal_green_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.588 |
| `cal_green_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.717 |
| `cal_green_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.946 |
| `cal_green_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.731 |
| `cal_blue_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.916 |
| `cal_blue_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.554 |
| `cal_blue_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.804 |
| `cal_blue_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.434 |
| `cal_blue_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.932 |
| `cal_blue_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.874 |
| `cal_blue_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.443 |
| `cal_yellow_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 33.235 |
| `cal_yellow_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.780 |
| `cal_yellow_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.068 |
| `cal_yellow_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 32.652 |
| `cal_yellow_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 34.137 |
| `cal_yellow_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 7.037 |
| `cal_yellow_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 32.272 |
| `cal_magenta_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.848 |
| `cal_magenta_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.623 |
| `cal_magenta_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.899 |
| `cal_magenta_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.716 |
| `cal_magenta_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.172 |
| `cal_magenta_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.040 |
| `cal_magenta_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.293 |
| `cal_copper_small` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.423 |
| `cal_copper_small` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.308 |
| `cal_copper_small` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.371 |
| `cal_copper_small` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.967 |
| `cal_copper_small` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.375 |
| `cal_copper_small` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.196 |
| `cal_copper_small` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.880 |
| `cal_red_shading_mild` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.386 |
| `cal_red_shading_mild` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.568 |
| `cal_red_shading_mild` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.712 |
| `cal_red_shading_mild` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.003 |
| `cal_red_shading_mild` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.293 |
| `cal_red_shading_mild` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.849 |
| `cal_red_shading_mild` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.427 |
| `cal_green_jpeg70` | `deltae_pct` | 0.989 | 0.995 | 0.994 | 0.994 | 1.000 | 12.394 |
| `cal_green_jpeg70` | `hsl_pct` | 0.948 | 0.980 | 0.967 | 0.973 | 0.996 | 3.972 |
| `cal_green_jpeg70` | `hsv_pct` | 0.960 | 0.990 | 0.970 | 0.980 | 0.997 | 4.445 |
| `cal_green_jpeg70` | `lab_pct` | 0.969 | 0.988 | 0.980 | 0.984 | 0.999 | 13.373 |
| `cal_green_jpeg70` | `lch_pct` | 0.964 | 0.982 | 0.981 | 0.982 | 0.998 | 13.549 |
| `cal_green_jpeg70` | `rgb_pct` | 0.998 | 1.000 | 0.998 | 0.999 | 1.000 | 3.148 |
| `cal_green_jpeg70` | `xyz_pct` | 0.993 | 0.999 | 0.994 | 0.997 | 1.000 | 13.259 |
| `cal_blue_occlusion_mild` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.348 |
| `cal_blue_occlusion_mild` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.456 |
| `cal_blue_occlusion_mild` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.953 |
| `cal_blue_occlusion_mild` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.285 |
| `cal_blue_occlusion_mild` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.784 |
| `cal_blue_occlusion_mild` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.026 |
| `cal_blue_occlusion_mild` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.726 |
| `dev_cyan_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.028 |
| `dev_cyan_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.308 |
| `dev_cyan_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.285 |
| `dev_cyan_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.202 |
| `dev_cyan_clean` | `lch_pct` | 0.957 | 0.957 | 1.000 | 0.978 | 1.000 | 13.164 |
| `dev_cyan_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.909 |
| `dev_cyan_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.781 |
| `dev_orange_decoys_close` | `deltae_pct` | 0.964 | 0.964 | 1.000 | 0.982 | 1.000 | 12.795 |
| `dev_orange_decoys_close` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.339 |
| `dev_orange_decoys_close` | `hsv_pct` | 0.964 | 0.964 | 1.000 | 0.982 | 1.000 | 4.555 |
| `dev_orange_decoys_close` | `lab_pct` | 0.964 | 0.964 | 1.000 | 0.982 | 1.000 | 12.442 |
| `dev_orange_decoys_close` | `lch_pct` | 0.964 | 0.964 | 1.000 | 0.982 | 1.000 | 12.345 |
| `dev_orange_decoys_close` | `rgb_pct` | 0.964 | 0.964 | 1.000 | 0.982 | 1.000 | 2.936 |
| `dev_orange_decoys_close` | `xyz_pct` | 0.964 | 0.964 | 1.000 | 0.982 | 1.000 | 12.522 |
| `dev_blue_texture_bg` | `deltae_pct` | 0.930 | 0.930 | 1.000 | 0.964 | 1.000 | 13.201 |
| `dev_blue_texture_bg` | `hsl_pct` | 0.991 | 0.991 | 1.000 | 0.996 | 1.000 | 3.611 |
| `dev_blue_texture_bg` | `hsv_pct` | 0.998 | 0.998 | 1.000 | 0.999 | 1.000 | 4.380 |
| `dev_blue_texture_bg` | `lab_pct` | 0.965 | 0.965 | 1.000 | 0.982 | 1.000 | 13.169 |
| `dev_blue_texture_bg` | `lch_pct` | 0.902 | 0.902 | 1.000 | 0.949 | 1.000 | 13.117 |
| `dev_blue_texture_bg` | `rgb_pct` | 0.994 | 0.994 | 1.000 | 0.997 | 1.000 | 2.836 |
| `dev_blue_texture_bg` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.573 |
| `dev_green_photo_brick` | `deltae_pct` | 0.668 | 0.668 | 1.000 | 0.801 | 1.000 | 13.198 |
| `dev_green_photo_brick` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.669 |
| `dev_green_photo_brick` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.086 |
| `dev_green_photo_brick` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.858 |
| `dev_green_photo_brick` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.139 |
| `dev_green_photo_brick` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.079 |
| `dev_green_photo_brick` | `xyz_pct` | 0.750 | 0.750 | 1.000 | 0.857 | 1.000 | 13.312 |
| `dev_red_photo_ferns` | `deltae_pct` | 0.919 | 0.919 | 1.000 | 0.958 | 1.000 | 13.201 |
| `dev_red_photo_ferns` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.610 |
| `dev_red_photo_ferns` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.487 |
| `dev_red_photo_ferns` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 17.689 |
| `dev_red_photo_ferns` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.995 |
| `dev_red_photo_ferns` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.019 |
| `dev_red_photo_ferns` | `xyz_pct` | 0.999 | 0.999 | 1.000 | 0.999 | 1.000 | 13.703 |
| `dev_copper_photo_grass` | `deltae_pct` | 0.433 | 0.433 | 1.000 | 0.604 | 1.000 | 13.121 |
| `dev_copper_photo_grass` | `hsl_pct` | 0.999 | 0.999 | 1.000 | 1.000 | 1.000 | 3.417 |
| `dev_copper_photo_grass` | `hsv_pct` | 0.999 | 0.999 | 1.000 | 1.000 | 1.000 | 3.670 |
| `dev_copper_photo_grass` | `lab_pct` | 0.994 | 0.994 | 1.000 | 0.997 | 1.000 | 13.260 |
| `dev_copper_photo_grass` | `lch_pct` | 0.934 | 0.934 | 1.000 | 0.966 | 1.000 | 13.228 |
| `dev_copper_photo_grass` | `rgb_pct` | 0.985 | 0.985 | 1.000 | 0.992 | 1.000 | 3.058 |
| `dev_copper_photo_grass` | `xyz_pct` | 0.976 | 0.976 | 1.000 | 0.988 | 1.000 | 13.037 |
| `dev_magenta_stopmotion_clay` | `deltae_pct` | 0.696 | 0.696 | 1.000 | 0.821 | 1.000 | 12.181 |
| `dev_magenta_stopmotion_clay` | `hsl_pct` | 0.960 | 0.960 | 1.000 | 0.980 | 1.000 | 3.716 |
| `dev_magenta_stopmotion_clay` | `hsv_pct` | 0.954 | 0.954 | 1.000 | 0.976 | 1.000 | 4.513 |
| `dev_magenta_stopmotion_clay` | `lab_pct` | 0.954 | 0.954 | 1.000 | 0.977 | 1.000 | 13.404 |
| `dev_magenta_stopmotion_clay` | `lch_pct` | 0.654 | 0.654 | 1.000 | 0.791 | 1.000 | 13.901 |
| `dev_magenta_stopmotion_clay` | `rgb_pct` | 0.955 | 0.955 | 1.000 | 0.977 | 1.000 | 3.087 |
| `dev_magenta_stopmotion_clay` | `xyz_pct` | 0.915 | 0.915 | 1.000 | 0.956 | 1.000 | 13.456 |
| `dev_teal_stopmotion_iguanodon` | `deltae_pct` | 0.203 | 0.203 | 1.000 | 0.337 | 1.000 | 12.972 |
| `dev_teal_stopmotion_iguanodon` | `hsl_pct` | 0.173 | 0.173 | 1.000 | 0.295 | 1.000 | 3.521 |
| `dev_teal_stopmotion_iguanodon` | `hsv_pct` | 0.176 | 0.176 | 1.000 | 0.300 | 1.000 | 4.230 |
| `dev_teal_stopmotion_iguanodon` | `lab_pct` | 0.184 | 0.184 | 1.000 | 0.310 | 1.000 | 12.602 |
| `dev_teal_stopmotion_iguanodon` | `lch_pct` | 0.175 | 0.175 | 1.000 | 0.298 | 1.000 | 13.876 |
| `dev_teal_stopmotion_iguanodon` | `rgb_pct` | 0.275 | 0.275 | 1.000 | 0.431 | 1.000 | 2.906 |
| `dev_teal_stopmotion_iguanodon` | `xyz_pct` | 0.540 | 0.540 | 1.000 | 0.701 | 1.000 | 12.574 |
| `dev_copper_bright` | `deltae_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.967 | 12.742 |
| `dev_copper_bright` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.712 |
| `dev_copper_bright` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 4.543 |
| `dev_copper_bright` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.768 |
| `dev_copper_bright` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.948 |
| `dev_copper_bright` | `rgb_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.183 | 3.002 |
| `dev_copper_bright` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.183 | 12.482 |
| `dev_red_dark` | `deltae_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.838 |
| `dev_red_dark` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.550 |
| `dev_red_dark` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 4.056 |
| `dev_red_dark` | `lab_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.223 |
| `dev_red_dark` | `lch_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.505 |
| `dev_red_dark` | `rgb_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.140 |
| `dev_red_dark` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.892 | 12.899 |
| `dev_green_gamma_dark` | `deltae_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.658 |
| `dev_green_gamma_dark` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.297 |
| `dev_green_gamma_dark` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 4.106 |
| `dev_green_gamma_dark` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.389 |
| `dev_green_gamma_dark` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.745 |
| `dev_green_gamma_dark` | `rgb_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.232 |
| `dev_green_gamma_dark` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.639 |
| `dev_blue_warm_cast` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.782 |
| `dev_blue_warm_cast` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.384 |
| `dev_blue_warm_cast` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.060 |
| `dev_blue_warm_cast` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.140 |
| `dev_blue_warm_cast` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.088 |
| `dev_blue_warm_cast` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.106 |
| `dev_blue_warm_cast` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.958 |
| `dev_yellow_cool_cast` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.583 |
| `dev_yellow_cool_cast` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.441 |
| `dev_yellow_cool_cast` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.326 |
| `dev_yellow_cool_cast` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.687 |
| `dev_yellow_cool_cast` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.282 |
| `dev_yellow_cool_cast` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.016 |
| `dev_yellow_cool_cast` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.053 |
| `dev_magenta_shading_strong` | `deltae_pct` | 0.993 | 0.994 | 1.000 | 0.997 | 1.000 | 12.857 |
| `dev_magenta_shading_strong` | `hsl_pct` | 0.995 | 0.995 | 1.000 | 0.997 | 1.000 | 3.083 |
| `dev_magenta_shading_strong` | `hsv_pct` | 0.999 | 0.999 | 1.000 | 0.999 | 1.000 | 4.219 |
| `dev_magenta_shading_strong` | `lab_pct` | 0.993 | 0.993 | 1.000 | 0.997 | 1.000 | 13.588 |
| `dev_magenta_shading_strong` | `lch_pct` | 0.983 | 0.983 | 1.000 | 0.991 | 1.000 | 14.000 |
| `dev_magenta_shading_strong` | `rgb_pct` | 0.912 | 1.000 | 0.912 | 0.954 | 1.000 | 3.126 |
| `dev_magenta_shading_strong` | `xyz_pct` | 0.533 | 1.000 | 0.533 | 0.696 | 0.974 | 13.001 |
| `dev_cyan_vignette` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.152 |
| `dev_cyan_vignette` | `hsl_pct` | 0.997 | 1.000 | 0.997 | 0.999 | 1.000 | 3.373 |
| `dev_cyan_vignette` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.082 |
| `dev_cyan_vignette` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.996 |
| `dev_cyan_vignette` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.245 |
| `dev_cyan_vignette` | `rgb_pct` | 0.996 | 1.000 | 0.996 | 0.998 | 1.000 | 2.999 |
| `dev_cyan_vignette` | `xyz_pct` | 0.370 | 1.000 | 0.370 | 0.540 | 1.000 | 13.250 |
| `dev_red_mixed_light` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 36.852 |
| `dev_red_mixed_light` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.873 |
| `dev_red_mixed_light` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.672 |
| `dev_red_mixed_light` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 31.816 |
| `dev_red_mixed_light` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 35.306 |
| `dev_red_mixed_light` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 7.178 |
| `dev_red_mixed_light` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 33.168 |
| `dev_blue_lowcontrast` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.782 |
| `dev_blue_lowcontrast` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.518 |
| `dev_blue_lowcontrast` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 4.392 |
| `dev_blue_lowcontrast` | `lab_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.847 |
| `dev_blue_lowcontrast` | `lch_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.545 |
| `dev_blue_lowcontrast` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.917 |
| `dev_blue_lowcontrast` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.523 |
| `dev_yellow_saturate` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.467 |
| `dev_yellow_saturate` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.197 |
| `dev_yellow_saturate` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.495 |
| `dev_yellow_saturate` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.868 |
| `dev_yellow_saturate` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.136 |
| `dev_yellow_saturate` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.513 |
| `dev_yellow_saturate` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.329 |
| `dev_green_desaturate` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.669 |
| `dev_green_desaturate` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.526 |
| `dev_green_desaturate` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.956 |
| `dev_green_desaturate` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.071 |
| `dev_green_desaturate` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.424 |
| `dev_green_desaturate` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.124 |
| `dev_green_desaturate` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.867 |
| `dev_copper_jpeg20` | `deltae_pct` | 0.938 | 0.946 | 0.991 | 0.968 | 0.998 | 12.094 |
| `dev_copper_jpeg20` | `hsl_pct` | 0.855 | 0.877 | 0.971 | 0.922 | 0.987 | 3.714 |
| `dev_copper_jpeg20` | `hsv_pct` | 0.901 | 0.924 | 0.973 | 0.948 | 0.992 | 5.040 |
| `dev_copper_jpeg20` | `lab_pct` | 0.851 | 0.860 | 0.988 | 0.919 | 0.994 | 14.808 |
| `dev_copper_jpeg20` | `lch_pct` | 0.737 | 0.740 | 0.994 | 0.849 | 0.995 | 13.807 |
| `dev_copper_jpeg20` | `rgb_pct` | 0.973 | 0.992 | 0.981 | 0.986 | 0.999 | 3.330 |
| `dev_copper_jpeg20` | `xyz_pct` | 0.940 | 0.999 | 0.941 | 0.969 | 0.997 | 13.975 |
| `dev_red_blur_noise` | `deltae_pct` | 0.982 | 1.000 | 0.982 | 0.991 | 1.000 | 13.149 |
| `dev_red_blur_noise` | `hsl_pct` | 0.986 | 1.000 | 0.986 | 0.993 | 1.000 | 4.169 |
| `dev_red_blur_noise` | `hsv_pct` | 0.981 | 1.000 | 0.981 | 0.990 | 1.000 | 5.029 |
| `dev_red_blur_noise` | `lab_pct` | 0.978 | 1.000 | 0.978 | 0.989 | 1.000 | 13.697 |
| `dev_red_blur_noise` | `lch_pct` | 0.982 | 1.000 | 0.982 | 0.991 | 1.000 | 13.975 |
| `dev_red_blur_noise` | `rgb_pct` | 0.963 | 1.000 | 0.963 | 0.981 | 1.000 | 3.182 |
| `dev_red_blur_noise` | `xyz_pct` | 0.940 | 1.000 | 0.940 | 0.969 | 1.000 | 13.500 |
| `dev_blue_occlusion25` | `deltae_pct` | 0.997 | 0.997 | 1.000 | 0.998 | 1.000 | 13.328 |
| `dev_blue_occlusion25` | `hsl_pct` | 0.999 | 0.999 | 1.000 | 1.000 | 1.000 | 3.789 |
| `dev_blue_occlusion25` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.430 |
| `dev_blue_occlusion25` | `lab_pct` | 0.986 | 0.986 | 1.000 | 0.993 | 1.000 | 14.248 |
| `dev_blue_occlusion25` | `lch_pct` | 0.974 | 0.974 | 1.000 | 0.987 | 1.000 | 13.858 |
| `dev_blue_occlusion25` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.927 |
| `dev_blue_occlusion25` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.325 |
| `dev_green_occlusion50` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.997 |
| `dev_green_occlusion50` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.778 |
| `dev_green_occlusion50` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.229 |
| `dev_green_occlusion50` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.218 |
| `dev_green_occlusion50` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.941 |
| `dev_green_occlusion50` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.166 |
| `dev_green_occlusion50` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.912 |
| `dev_yellow_tiny` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.970 |
| `dev_yellow_tiny` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.295 |
| `dev_yellow_tiny` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.381 |
| `dev_yellow_tiny` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.006 |
| `dev_yellow_tiny` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.088 |
| `dev_yellow_tiny` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.183 |
| `dev_yellow_tiny` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.842 |
| `dev_magenta_large` | `deltae_pct` | 0.996 | 0.998 | 0.997 | 0.998 | 1.000 | 99.795 |
| `dev_magenta_large` | `hsl_pct` | 0.986 | 0.997 | 0.989 | 0.993 | 1.000 | 48.383 |
| `dev_magenta_large` | `hsv_pct` | 0.987 | 0.998 | 0.989 | 0.993 | 1.000 | 45.054 |
| `dev_magenta_large` | `lab_pct` | 0.987 | 0.999 | 0.987 | 0.993 | 1.000 | 81.058 |
| `dev_magenta_large` | `lch_pct` | 0.987 | 0.999 | 0.988 | 0.993 | 0.999 | 92.211 |
| `dev_magenta_large` | `rgb_pct` | 0.991 | 1.000 | 0.991 | 0.995 | 1.000 | 16.342 |
| `dev_magenta_large` | `xyz_pct` | 0.976 | 1.000 | 0.976 | 0.988 | 1.000 | 80.119 |
| `dev_cyan_portrait` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.755 |
| `dev_cyan_portrait` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.794 |
| `dev_cyan_portrait` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.550 |
| `dev_cyan_portrait` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.499 |
| `dev_cyan_portrait` | `lch_pct` | 0.842 | 0.842 | 1.000 | 0.915 | 1.000 | 14.164 |
| `dev_cyan_portrait` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.146 |
| `dev_cyan_portrait` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.536 |
| `dev_copper_vfx_synth` | `deltae_pct` | 0.987 | 0.987 | 1.000 | 0.993 | 1.000 | 13.287 |
| `dev_copper_vfx_synth` | `hsl_pct` | 0.985 | 0.998 | 0.987 | 0.993 | 1.000 | 3.478 |
| `dev_copper_vfx_synth` | `hsv_pct` | 0.993 | 0.999 | 0.994 | 0.997 | 1.000 | 4.948 |
| `dev_copper_vfx_synth` | `lab_pct` | 0.997 | 0.998 | 0.999 | 0.998 | 1.000 | 14.287 |
| `dev_copper_vfx_synth` | `lch_pct` | 0.996 | 0.997 | 0.999 | 0.998 | 1.000 | 14.119 |
| `dev_copper_vfx_synth` | `rgb_pct` | 0.999 | 1.000 | 0.999 | 1.000 | 1.000 | 3.204 |
| `dev_copper_vfx_synth` | `xyz_pct` | 0.914 | 1.000 | 0.914 | 0.955 | 0.996 | 13.550 |
| `heldout_orange_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.270 |
| `heldout_orange_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.185 |
| `heldout_orange_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.810 |
| `heldout_orange_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.410 |
| `heldout_orange_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.436 |
| `heldout_orange_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.010 |
| `heldout_orange_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.495 |
| `heldout_teal_decoys_close` | `deltae_pct` | 0.759 | 0.759 | 1.000 | 0.863 | 1.000 | 12.648 |
| `heldout_teal_decoys_close` | `hsl_pct` | 0.759 | 0.759 | 1.000 | 0.863 | 1.000 | 3.805 |
| `heldout_teal_decoys_close` | `hsv_pct` | 0.759 | 0.759 | 1.000 | 0.863 | 1.000 | 4.075 |
| `heldout_teal_decoys_close` | `lab_pct` | 0.759 | 0.759 | 1.000 | 0.863 | 1.000 | 14.041 |
| `heldout_teal_decoys_close` | `lch_pct` | 0.759 | 0.759 | 1.000 | 0.863 | 1.000 | 14.778 |
| `heldout_teal_decoys_close` | `rgb_pct` | 0.759 | 0.759 | 1.000 | 0.863 | 1.000 | 3.226 |
| `heldout_teal_decoys_close` | `xyz_pct` | 0.724 | 0.724 | 1.000 | 0.840 | 1.000 | 13.022 |
| `heldout_violet_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 33.678 |
| `heldout_violet_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.104 |
| `heldout_violet_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 14.328 |
| `heldout_violet_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 33.941 |
| `heldout_violet_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 36.502 |
| `heldout_violet_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 7.119 |
| `heldout_violet_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 35.511 |
| `heldout_green_clean` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.091 |
| `heldout_green_clean` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.063 |
| `heldout_green_clean` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.395 |
| `heldout_green_clean` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.979 |
| `heldout_green_clean` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.036 |
| `heldout_green_clean` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.540 |
| `heldout_green_clean` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.309 |
| `heldout_blue_bright` | `deltae_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.187 | 12.428 |
| `heldout_blue_bright` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 4.574 |
| `heldout_blue_bright` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 4.249 |
| `heldout_blue_bright` | `lab_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.325 |
| `heldout_blue_bright` | `lch_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.223 |
| `heldout_blue_bright` | `rgb_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.187 | 3.045 |
| `heldout_blue_bright` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.183 | 13.840 |
| `heldout_copper_dark` | `deltae_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.618 |
| `heldout_copper_dark` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.874 |
| `heldout_copper_dark` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 4.429 |
| `heldout_copper_dark` | `lab_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.923 |
| `heldout_copper_dark` | `lch_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.991 |
| `heldout_copper_dark` | `rgb_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.940 | 2.997 |
| `heldout_copper_dark` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.940 | 13.681 |
| `heldout_yellow_gamma_bright` | `deltae_pct` | 0.990 | 0.990 | 1.000 | 0.995 | 1.000 | 12.343 |
| `heldout_yellow_gamma_bright` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.913 |
| `heldout_yellow_gamma_bright` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.938 |
| `heldout_yellow_gamma_bright` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.826 |
| `heldout_yellow_gamma_bright` | `lch_pct` | 0.999 | 0.999 | 1.000 | 0.999 | 1.000 | 12.815 |
| `heldout_yellow_gamma_bright` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.018 |
| `heldout_yellow_gamma_bright` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.999 | 12.493 |
| `heldout_red_warm_cast` | `deltae_pct` | 0.894 | 0.894 | 1.000 | 0.944 | 1.000 | 13.631 |
| `heldout_red_warm_cast` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.833 |
| `heldout_red_warm_cast` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.136 |
| `heldout_red_warm_cast` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.226 |
| `heldout_red_warm_cast` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.470 |
| `heldout_red_warm_cast` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.303 |
| `heldout_red_warm_cast` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.143 |
| `heldout_cyan_cool_cast` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.457 |
| `heldout_cyan_cool_cast` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.777 |
| `heldout_cyan_cool_cast` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.423 |
| `heldout_cyan_cool_cast` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.693 |
| `heldout_cyan_cool_cast` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.579 |
| `heldout_cyan_cool_cast` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.180 |
| `heldout_cyan_cool_cast` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.575 |
| `heldout_magenta_shading_strong` | `deltae_pct` | 0.996 | 0.996 | 1.000 | 0.998 | 1.000 | 12.717 |
| `heldout_magenta_shading_strong` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.528 |
| `heldout_magenta_shading_strong` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.926 |
| `heldout_magenta_shading_strong` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.103 |
| `heldout_magenta_shading_strong` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.442 |
| `heldout_magenta_shading_strong` | `rgb_pct` | 0.912 | 1.000 | 0.912 | 0.954 | 1.000 | 3.007 |
| `heldout_magenta_shading_strong` | `xyz_pct` | 0.522 | 0.960 | 0.533 | 0.686 | 0.913 | 12.625 |
| `heldout_green_vignette` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.004 |
| `heldout_green_vignette` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.712 |
| `heldout_green_vignette` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 5.124 |
| `heldout_green_vignette` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.654 |
| `heldout_green_vignette` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.606 |
| `heldout_green_vignette` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.921 |
| `heldout_green_vignette` | `xyz_pct` | 0.710 | 1.000 | 0.710 | 0.830 | 1.000 | 12.599 |
| `heldout_teal_spotlight` | `deltae_pct` | 0.711 | 1.000 | 0.711 | 0.831 | 1.000 | 13.361 |
| `heldout_teal_spotlight` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.404 |
| `heldout_teal_spotlight` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.496 |
| `heldout_teal_spotlight` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.322 |
| `heldout_teal_spotlight` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.191 |
| `heldout_teal_spotlight` | `rgb_pct` | 0.612 | 1.000 | 0.612 | 0.759 | 1.000 | 2.922 |
| `heldout_teal_spotlight` | `xyz_pct` | 0.178 | 1.000 | 0.178 | 0.303 | 0.900 | 13.185 |
| `heldout_red_mixed_light` | `deltae_pct` | 0.772 | 0.772 | 1.000 | 0.872 | 1.000 | 30.617 |
| `heldout_red_mixed_light` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.301 |
| `heldout_red_mixed_light` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 9.882 |
| `heldout_red_mixed_light` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 30.761 |
| `heldout_red_mixed_light` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 31.774 |
| `heldout_red_mixed_light` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 6.889 |
| `heldout_red_mixed_light` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 31.098 |
| `heldout_blue_lowcontrast` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.852 |
| `heldout_blue_lowcontrast` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.615 |
| `heldout_blue_lowcontrast` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 4.574 |
| `heldout_blue_lowcontrast` | `lab_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.262 |
| `heldout_blue_lowcontrast` | `lch_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 11.584 |
| `heldout_blue_lowcontrast` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.826 |
| `heldout_blue_lowcontrast` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 12.602 |
| `heldout_yellow_desaturate` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.562 |
| `heldout_yellow_desaturate` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 4.103 |
| `heldout_yellow_desaturate` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 4.939 |
| `heldout_yellow_desaturate` | `lab_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.374 |
| `heldout_yellow_desaturate` | `lch_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.167 |
| `heldout_yellow_desaturate` | `rgb_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 2.914 |
| `heldout_yellow_desaturate` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 13.041 |
| `heldout_copper_saturate` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.989 |
| `heldout_copper_saturate` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 3.556 |
| `heldout_copper_saturate` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 4.437 |
| `heldout_copper_saturate` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 13.219 |
| `heldout_copper_saturate` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.685 |
| `heldout_copper_saturate` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.869 |
| `heldout_copper_saturate` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 12.638 |
| `heldout_violet_jpeg15` | `deltae_pct` | 0.948 | 0.971 | 0.975 | 0.973 | 0.997 | 13.302 |
| `heldout_violet_jpeg15` | `hsl_pct` | 0.882 | 0.980 | 0.899 | 0.937 | 0.991 | 3.645 |
| `heldout_violet_jpeg15` | `hsv_pct` | 0.903 | 0.986 | 0.915 | 0.949 | 0.993 | 3.930 |
| `heldout_violet_jpeg15` | `lab_pct` | 0.858 | 0.987 | 0.868 | 0.924 | 0.991 | 12.920 |
| `heldout_violet_jpeg15` | `lch_pct` | 0.860 | 0.986 | 0.870 | 0.925 | 0.991 | 12.672 |
| `heldout_violet_jpeg15` | `rgb_pct` | 0.918 | 0.996 | 0.921 | 0.957 | 0.997 | 2.924 |
| `heldout_violet_jpeg15` | `xyz_pct` | 0.648 | 1.000 | 0.648 | 0.786 | 0.991 | 13.382 |
| `heldout_orange_jpeg40` | `deltae_pct` | 0.990 | 1.000 | 0.990 | 0.995 | 1.000 | 13.530 |
| `heldout_orange_jpeg40` | `hsl_pct` | 0.938 | 1.000 | 0.938 | 0.968 | 0.998 | 3.568 |
| `heldout_orange_jpeg40` | `hsv_pct` | 0.962 | 1.000 | 0.962 | 0.981 | 1.000 | 4.411 |
| `heldout_orange_jpeg40` | `lab_pct` | 0.961 | 1.000 | 0.961 | 0.980 | 1.000 | 12.987 |
| `heldout_orange_jpeg40` | `lch_pct` | 0.966 | 1.000 | 0.966 | 0.983 | 1.000 | 13.525 |
| `heldout_orange_jpeg40` | `rgb_pct` | 0.965 | 1.000 | 0.965 | 0.982 | 1.000 | 2.965 |
| `heldout_orange_jpeg40` | `xyz_pct` | 0.943 | 1.000 | 0.943 | 0.971 | 1.000 | 13.401 |
| `heldout_green_blur_noise` | `deltae_pct` | 0.973 | 0.985 | 0.988 | 0.986 | 0.999 | 13.135 |
| `heldout_green_blur_noise` | `hsl_pct` | 0.931 | 0.940 | 0.989 | 0.964 | 0.997 | 3.554 |
| `heldout_green_blur_noise` | `hsv_pct` | 0.947 | 0.953 | 0.993 | 0.973 | 0.998 | 5.298 |
| `heldout_green_blur_noise` | `lab_pct` | 0.913 | 0.918 | 0.993 | 0.954 | 0.997 | 14.148 |
| `heldout_green_blur_noise` | `lch_pct` | 0.884 | 0.888 | 0.994 | 0.938 | 0.997 | 13.578 |
| `heldout_green_blur_noise` | `rgb_pct` | 0.968 | 0.975 | 0.992 | 0.984 | 0.999 | 3.027 |
| `heldout_green_blur_noise` | `xyz_pct` | 0.930 | 0.976 | 0.953 | 0.964 | 0.995 | 12.832 |
| `heldout_orange_tiny` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.032 |
| `heldout_orange_tiny` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.373 |
| `heldout_orange_tiny` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.410 |
| `heldout_orange_tiny` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.905 |
| `heldout_orange_tiny` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.985 |
| `heldout_orange_tiny` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.184 |
| `heldout_orange_tiny` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.918 |
| `heldout_magenta_large` | `deltae_pct` | 0.994 | 1.000 | 0.994 | 0.997 | 1.000 | 104.868 |
| `heldout_magenta_large` | `hsl_pct` | 0.994 | 0.999 | 0.996 | 0.997 | 1.000 | 46.033 |
| `heldout_magenta_large` | `hsv_pct` | 0.992 | 1.000 | 0.993 | 0.996 | 1.000 | 45.570 |
| `heldout_magenta_large` | `lab_pct` | 0.980 | 0.999 | 0.980 | 0.990 | 1.000 | 77.597 |
| `heldout_magenta_large` | `lch_pct` | 0.981 | 0.999 | 0.982 | 0.990 | 1.000 | 93.255 |
| `heldout_magenta_large` | `rgb_pct` | 0.975 | 1.000 | 0.975 | 0.988 | 1.000 | 16.012 |
| `heldout_magenta_large` | `xyz_pct` | 0.934 | 1.000 | 0.934 | 0.966 | 1.000 | 75.402 |
| `heldout_cyan_occlusion30` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.641 |
| `heldout_cyan_occlusion30` | `hsl_pct` | 0.981 | 0.981 | 1.000 | 0.990 | 1.000 | 3.424 |
| `heldout_cyan_occlusion30` | `hsv_pct` | 0.987 | 0.987 | 1.000 | 0.994 | 1.000 | 4.072 |
| `heldout_cyan_occlusion30` | `lab_pct` | 0.998 | 0.998 | 1.000 | 0.999 | 1.000 | 11.656 |
| `heldout_cyan_occlusion30` | `lch_pct` | 0.987 | 0.987 | 1.000 | 0.993 | 1.000 | 11.782 |
| `heldout_cyan_occlusion30` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.503 |
| `heldout_cyan_occlusion30` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.313 |
| `heldout_red_occlusion55` | `deltae_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.770 |
| `heldout_red_occlusion55` | `hsl_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.241 |
| `heldout_red_occlusion55` | `hsv_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 3.942 |
| `heldout_red_occlusion55` | `lab_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.540 |
| `heldout_red_occlusion55` | `lch_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 10.881 |
| `heldout_red_occlusion55` | `rgb_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 2.537 |
| `heldout_red_occlusion55` | `xyz_pct` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 11.320 |
| `heldout_yellow_photo_brick` | `deltae_pct` | 0.341 | 0.341 | 1.000 | 0.509 | 1.000 | 10.412 |
| `heldout_yellow_photo_brick` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.198 | 3.357 |
| `heldout_yellow_photo_brick` | `hsv_pct` | 0.208 | 0.208 | 1.000 | 0.344 | 0.267 | 3.680 |
| `heldout_yellow_photo_brick` | `lab_pct` | 0.887 | 0.887 | 1.000 | 0.940 | 1.000 | 11.546 |
| `heldout_yellow_photo_brick` | `lch_pct` | 0.244 | 0.244 | 1.000 | 0.392 | 0.992 | 11.501 |
| `heldout_yellow_photo_brick` | `rgb_pct` | 0.352 | 0.352 | 1.000 | 0.521 | 0.867 | 2.617 |
| `heldout_yellow_photo_brick` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.790 | 11.693 |
| `heldout_green_photo_ferns` | `deltae_pct` | 0.431 | 0.431 | 1.000 | 0.602 | 1.000 | 11.151 |
| `heldout_green_photo_ferns` | `hsl_pct` | 0.395 | 0.395 | 1.000 | 0.566 | 1.000 | 2.898 |
| `heldout_green_photo_ferns` | `hsv_pct` | 0.398 | 0.398 | 1.000 | 0.569 | 1.000 | 3.713 |
| `heldout_green_photo_ferns` | `lab_pct` | 0.465 | 0.465 | 1.000 | 0.635 | 1.000 | 11.611 |
| `heldout_green_photo_ferns` | `lch_pct` | 0.431 | 0.431 | 1.000 | 0.603 | 1.000 | 11.724 |
| `heldout_green_photo_ferns` | `rgb_pct` | 0.396 | 0.396 | 1.000 | 0.567 | 1.000 | 2.637 |
| `heldout_green_photo_ferns` | `xyz_pct` | 0.550 | 0.550 | 1.000 | 0.709 | 1.000 | 11.396 |
| `heldout_copper_photo_grass` | `deltae_pct` | 0.295 | 0.296 | 0.988 | 0.455 | 0.937 | 11.265 |
| `heldout_copper_photo_grass` | `hsl_pct` | 0.800 | 0.825 | 0.964 | 0.889 | 0.980 | 3.481 |
| `heldout_copper_photo_grass` | `hsv_pct` | 0.834 | 0.842 | 0.988 | 0.909 | 0.992 | 3.855 |
| `heldout_copper_photo_grass` | `lab_pct` | 0.905 | 0.921 | 0.981 | 0.950 | 0.994 | 11.807 |
| `heldout_copper_photo_grass` | `lch_pct` | 0.203 | 0.203 | 1.000 | 0.337 | 0.991 | 12.154 |
| `heldout_copper_photo_grass` | `rgb_pct` | 0.754 | 0.757 | 0.995 | 0.860 | 0.994 | 2.473 |
| `heldout_copper_photo_grass` | `xyz_pct` | 0.218 | 0.218 | 0.985 | 0.357 | 0.970 | 11.527 |
| `heldout_blue_photo_gravel` | `deltae_pct` | 0.703 | 0.703 | 1.000 | 0.826 | 0.997 | 10.947 |
| `heldout_blue_photo_gravel` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.533 | 3.306 |
| `heldout_blue_photo_gravel` | `hsv_pct` | 0.933 | 0.933 | 1.000 | 0.965 | 0.993 | 4.345 |
| `heldout_blue_photo_gravel` | `lab_pct` | 0.978 | 0.978 | 1.000 | 0.989 | 0.988 | 11.771 |
| `heldout_blue_photo_gravel` | `lch_pct` | 0.974 | 0.974 | 1.000 | 0.987 | 0.988 | 11.604 |
| `heldout_blue_photo_gravel` | `rgb_pct` | 0.815 | 0.815 | 1.000 | 0.898 | 0.984 | 2.705 |
| `heldout_blue_photo_gravel` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.587 | 11.591 |
| `heldout_magenta_stopmotion_clay` | `deltae_pct` | 0.666 | 0.667 | 0.999 | 0.800 | 0.995 | 11.289 |
| `heldout_magenta_stopmotion_clay` | `hsl_pct` | 0.950 | 0.957 | 0.993 | 0.975 | 0.998 | 2.837 |
| `heldout_magenta_stopmotion_clay` | `hsv_pct` | 0.956 | 0.963 | 0.993 | 0.978 | 0.998 | 3.944 |
| `heldout_magenta_stopmotion_clay` | `lab_pct` | 0.952 | 0.960 | 0.992 | 0.976 | 0.998 | 12.523 |
| `heldout_magenta_stopmotion_clay` | `lch_pct` | 0.673 | 0.675 | 0.996 | 0.805 | 0.992 | 12.316 |
| `heldout_magenta_stopmotion_clay` | `rgb_pct` | 0.950 | 0.956 | 0.994 | 0.974 | 0.999 | 2.527 |
| `heldout_magenta_stopmotion_clay` | `xyz_pct` | 0.854 | 0.894 | 0.951 | 0.921 | 0.985 | 11.533 |
| `heldout_teal_stopmotion_iguanodon` | `deltae_pct` | 0.434 | 0.434 | 1.000 | 0.606 | 1.000 | 10.624 |
| `heldout_teal_stopmotion_iguanodon` | `hsl_pct` | 0.363 | 0.363 | 1.000 | 0.532 | 1.000 | 2.529 |
| `heldout_teal_stopmotion_iguanodon` | `hsv_pct` | 0.377 | 0.377 | 1.000 | 0.547 | 1.000 | 3.357 |
| `heldout_teal_stopmotion_iguanodon` | `lab_pct` | 0.393 | 0.393 | 1.000 | 0.564 | 1.000 | 11.781 |
| `heldout_teal_stopmotion_iguanodon` | `lch_pct` | 0.369 | 0.369 | 1.000 | 0.539 | 1.000 | 11.684 |
| `heldout_teal_stopmotion_iguanodon` | `rgb_pct` | 0.510 | 0.510 | 1.000 | 0.675 | 1.000 | 2.527 |
| `heldout_teal_stopmotion_iguanodon` | `xyz_pct` | 0.726 | 0.726 | 1.000 | 0.841 | 1.000 | 11.554 |
| `heldout_yellow_stopmotion_production` | `deltae_pct` | 0.966 | 0.966 | 1.000 | 0.983 | 0.986 | 10.776 |
| `heldout_yellow_stopmotion_production` | `hsl_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.971 | 3.248 |
| `heldout_yellow_stopmotion_production` | `hsv_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.964 | 3.465 |
| `heldout_yellow_stopmotion_production` | `lab_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.977 | 11.379 |
| `heldout_yellow_stopmotion_production` | `lch_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.976 | 11.704 |
| `heldout_yellow_stopmotion_production` | `rgb_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.977 | 2.494 |
| `heldout_yellow_stopmotion_production` | `xyz_pct` | 0.000 | 0.000 | 0.000 | 0.000 | 0.989 | 11.158 |
| `heldout_copper_vfx_synth` | `deltae_pct` | 0.947 | 0.947 | 0.999 | 0.973 | 0.999 | 11.268 |
| `heldout_copper_vfx_synth` | `hsl_pct` | 0.965 | 0.996 | 0.969 | 0.982 | 0.999 | 3.379 |
| `heldout_copper_vfx_synth` | `hsv_pct` | 0.974 | 0.993 | 0.980 | 0.987 | 0.999 | 3.813 |
| `heldout_copper_vfx_synth` | `lab_pct` | 0.981 | 0.987 | 0.994 | 0.990 | 0.999 | 11.427 |
| `heldout_copper_vfx_synth` | `lch_pct` | 0.984 | 0.986 | 0.998 | 0.992 | 1.000 | 11.257 |
| `heldout_copper_vfx_synth` | `rgb_pct` | 0.963 | 0.968 | 0.994 | 0.981 | 0.999 | 2.661 |
| `heldout_copper_vfx_synth` | `xyz_pct` | 0.864 | 0.966 | 0.890 | 0.927 | 0.986 | 11.655 |
| `heldout_violet_vfx_synth` | `deltae_pct` | 0.987 | 0.997 | 0.990 | 0.993 | 1.000 | 10.816 |
| `heldout_violet_vfx_synth` | `hsl_pct` | 0.974 | 0.997 | 0.977 | 0.987 | 0.999 | 2.697 |
| `heldout_violet_vfx_synth` | `hsv_pct` | 0.971 | 0.998 | 0.973 | 0.985 | 0.999 | 4.394 |
| `heldout_violet_vfx_synth` | `lab_pct` | 0.960 | 0.997 | 0.963 | 0.980 | 0.998 | 13.322 |
| `heldout_violet_vfx_synth` | `lch_pct` | 0.962 | 0.997 | 0.965 | 0.981 | 0.998 | 13.582 |
| `heldout_violet_vfx_synth` | `rgb_pct` | 0.942 | 1.000 | 0.942 | 0.970 | 1.000 | 3.398 |
| `heldout_violet_vfx_synth` | `xyz_pct` | 0.819 | 1.000 | 0.819 | 0.901 | 1.000 | 12.654 |

## Baseline regression

- **Status:** `passed`

| Algorithm | Metric | Baseline | Current | Delta | Passed | Note |
| --- | --- | --- | --- | --- | --- | --- |
| `deltae_pct` | iou | 0.833 | 0.833 | 0.000 | yes | allowed drop <= 0 |
| `deltae_pct` | f1 | 0.864 | 0.864 | 0.000 | yes | allowed drop <= 0 |
| `deltae_pct` | precision | 0.839 | 0.839 | 0.000 | yes | allowed drop <= 0 |
| `deltae_pct` | recall | 0.922 | 0.922 | 0.000 | yes | allowed drop <= 0 |
| `deltae_pct` | average_precision | 0.986 | 0.986 | 0.000 | yes | allowed drop <= 0 |
| `hsl_pct` | iou | 0.707 | 0.707 | 0.000 | yes | allowed drop <= 0 |
| `hsl_pct` | f1 | 0.722 | 0.722 | 0.000 | yes | allowed drop <= 0 |
| `hsl_pct` | precision | 0.712 | 0.712 | 0.000 | yes | allowed drop <= 0 |
| `hsl_pct` | recall | 0.748 | 0.748 | 0.000 | yes | allowed drop <= 0 |
| `hsl_pct` | average_precision | 0.980 | 0.980 | 0.000 | yes | allowed drop <= 0 |
| `hsv_pct` | iou | 0.799 | 0.799 | 0.000 | yes | allowed drop <= 0 |
| `hsv_pct` | f1 | 0.815 | 0.815 | 0.000 | yes | allowed drop <= 0 |
| `hsv_pct` | precision | 0.803 | 0.803 | 0.000 | yes | allowed drop <= 0 |
| `hsv_pct` | recall | 0.851 | 0.851 | 0.000 | yes | allowed drop <= 0 |
| `hsv_pct` | average_precision | 0.988 | 0.988 | 0.000 | yes | allowed drop <= 0 |
| `lab_pct` | iou | 0.852 | 0.852 | 0.000 | yes | allowed drop <= 0 |
| `lab_pct` | f1 | 0.867 | 0.867 | 0.000 | yes | allowed drop <= 0 |
| `lab_pct` | precision | 0.857 | 0.857 | 0.000 | yes | allowed drop <= 0 |
| `lab_pct` | recall | 0.894 | 0.894 | 0.000 | yes | allowed drop <= 0 |
| `lab_pct` | average_precision | 0.999 | 0.999 | 0.000 | yes | allowed drop <= 0 |
| `lch_pct` | iou | 0.816 | 0.816 | 0.000 | yes | allowed drop <= 0 |
| `lch_pct` | f1 | 0.841 | 0.841 | 0.000 | yes | allowed drop <= 0 |
| `lch_pct` | precision | 0.820 | 0.820 | 0.000 | yes | allowed drop <= 0 |
| `lch_pct` | recall | 0.894 | 0.894 | 0.000 | yes | allowed drop <= 0 |
| `lch_pct` | average_precision | 0.999 | 0.999 | 0.000 | yes | allowed drop <= 0 |
| `rgb_pct` | iou | 0.838 | 0.838 | 0.000 | yes | allowed drop <= 0 |
| `rgb_pct` | f1 | 0.858 | 0.858 | 0.000 | yes | allowed drop <= 0 |
| `rgb_pct` | precision | 0.850 | 0.850 | 0.000 | yes | allowed drop <= 0 |
| `rgb_pct` | recall | 0.886 | 0.886 | 0.000 | yes | allowed drop <= 0 |
| `rgb_pct` | average_precision | 0.973 | 0.973 | 0.000 | yes | allowed drop <= 0 |
| `xyz_pct` | iou | 0.673 | 0.673 | 0.000 | yes | allowed drop <= 0 |
| `xyz_pct` | f1 | 0.704 | 0.704 | 0.000 | yes | allowed drop <= 0 |
| `xyz_pct` | precision | 0.727 | 0.727 | 0.000 | yes | allowed drop <= 0 |
| `xyz_pct` | recall | 0.713 | 0.713 | 0.000 | yes | allowed drop <= 0 |
| `xyz_pct` | average_precision | 0.960 | 0.960 | 0.000 | yes | allowed drop <= 0 |

## Scope and interpretation

Observations in this report are measurements on the declared fixture set and configuration. Interpretations, failed approaches, and architectural decisions are recorded in the persistent knowledge registry under `experiments/knowledge/`.
