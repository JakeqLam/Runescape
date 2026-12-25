# color-generalization-v1 — distribution and failure analysis

- Fixture set: `color_generalization_v1` version `1.0.0` (69 fixtures)
- Split counts: `calibration`=10, `development`=27, `heldout`=32
- Result file: `C:\Users\jlam2\code\Runescape\experiments\color_generalization_v1\results\latest.json`

Generated companion analysis for the Phase 3 experiment. Metrics are offline fixture
measurements only. `oracle_iou` is the best mask IoU over all score thresholds for that
fixture (threshold-independent ceiling); `threshold_gap = oracle_iou - fixed_iou`.

## Overall distributions (all splits)

| Algorithm | IoU mean | IoU med | IoU p10 | IoU worst | AP med | AP worst | Oracle IoU med | Thr. gap med | Time med ms | Time p95 ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `deltae_pct` | 0.833 | 0.994 | 0.332 | 0.000 | 1.000 | 0.187 | 1.000 | 0.001 | 12.755 | 33.653 |
| `hsl_pct` | 0.707 | 0.986 | 0.000 | 0.000 | 1.000 | 0.198 | 1.000 | 0.003 | 3.603 | 12.064 |
| `hsv_pct` | 0.799 | 0.999 | 0.000 | 0.000 | 1.000 | 0.267 | 1.000 | 0.000 | 4.394 | 12.629 |
| `lab_pct` | 0.852 | 1.000 | 0.147 | 0.000 | 1.000 | 0.977 | 1.000 | 0.000 | 13.083 | 32.756 |
| `lch_pct` | 0.816 | 0.996 | 0.140 | 0.000 | 1.000 | 0.976 | 1.000 | 0.001 | 13.223 | 35.564 |
| `rgb_pct` | 0.838 | 1.000 | 0.220 | 0.000 | 1.000 | 0.183 | 1.000 | 0.000 | 2.991 | 7.166 |
| `xyz_pct` | 0.673 | 0.934 | 0.000 | 0.000 | 1.000 | 0.183 | 1.000 | 0.037 | 12.901 | 33.553 |

## Split: `calibration`

| Algorithm | N | IoU mean | IoU med | IoU p10 | IoU worst | AP mean | AP med | AP worst | Oracle med | Thr. gap med | Fail IoU<.5 / AP<.5 | Worst IoU fixture |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `deltae_pct` | 10 | 0.999 | 1.000 | 0.999 | 0.989 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |
| `hsl_pct` | 10 | 0.995 | 1.000 | 0.995 | 0.948 | 1.000 | 1.000 | 0.996 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |
| `hsv_pct` | 10 | 0.996 | 1.000 | 0.996 | 0.960 | 1.000 | 1.000 | 0.997 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |
| `lab_pct` | 10 | 0.997 | 1.000 | 0.997 | 0.969 | 1.000 | 1.000 | 0.999 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |
| `lch_pct` | 10 | 0.996 | 1.000 | 0.996 | 0.964 | 1.000 | 1.000 | 0.998 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |
| `rgb_pct` | 10 | 1.000 | 1.000 | 1.000 | 0.998 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |
| `xyz_pct` | 10 | 0.999 | 1.000 | 0.999 | 0.993 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |

## Split: `development`

| Algorithm | N | IoU mean | IoU med | IoU p10 | IoU worst | AP mean | AP med | AP worst | Oracle med | Thr. gap med | Fail IoU<.5 / AP<.5 | Worst IoU fixture |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `deltae_pct` | 27 | 0.804 | 0.993 | 0.122 | 0.000 | 0.999 | 1.000 | 0.967 | 1.000 | 0.003 | 5 / 0 | `dev_copper_bright` |
| `hsl_pct` | 27 | 0.701 | 0.991 | 0.000 | 0.000 | 0.999 | 1.000 | 0.987 | 1.000 | 0.003 | 8 / 0 | `dev_copper_bright` |
| `hsv_pct` | 27 | 0.776 | 0.999 | 0.000 | 0.000 | 1.000 | 1.000 | 0.992 | 1.000 | 0.001 | 6 / 0 | `dev_copper_bright` |
| `lab_pct` | 27 | 0.883 | 1.000 | 0.584 | 0.000 | 1.000 | 1.000 | 0.994 | 1.000 | 0.000 | 3 / 0 | `dev_red_dark` |
| `lch_pct` | 27 | 0.855 | 0.987 | 0.462 | 0.000 | 1.000 | 1.000 | 0.995 | 1.000 | 0.002 | 3 / 0 | `dev_red_dark` |
| `rgb_pct` | 27 | 0.852 | 0.999 | 0.165 | 0.000 | 0.970 | 1.000 | 0.183 | 1.000 | 0.000 | 4 / 1 | `dev_copper_bright` |
| `xyz_pct` | 27 | 0.697 | 0.940 | 0.000 | 0.000 | 0.964 | 1.000 | 0.183 | 1.000 | 0.036 | 7 / 1 | `dev_copper_bright` |

## Split: `heldout`

| Algorithm | N | IoU mean | IoU med | IoU p10 | IoU worst | AP mean | AP med | AP worst | Oracle med | Thr. gap med | Fail IoU<.5 / AP<.5 | Worst IoU fixture |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `deltae_pct` | 32 | 0.806 | 0.980 | 0.350 | 0.000 | 0.972 | 1.000 | 0.187 | 1.000 | 0.006 | 6 / 1 | `heldout_blue_bright` |
| `hsl_pct` | 32 | 0.623 | 0.934 | 0.000 | 0.000 | 0.958 | 1.000 | 0.198 | 1.000 | 0.025 | 12 / 1 | `heldout_blue_bright` |
| `hsv_pct` | 32 | 0.756 | 0.972 | 0.000 | 0.000 | 0.975 | 1.000 | 0.267 | 1.000 | 0.008 | 8 / 1 | `heldout_blue_bright` |
| `lab_pct` | 32 | 0.781 | 0.979 | 0.000 | 0.000 | 0.998 | 1.000 | 0.977 | 1.000 | 0.012 | 7 / 0 | `heldout_blue_bright` |
| `lch_pct` | 32 | 0.727 | 0.978 | 0.000 | 0.000 | 0.998 | 1.000 | 0.976 | 1.000 | 0.013 | 9 / 0 | `heldout_blue_bright` |
| `rgb_pct` | 32 | 0.775 | 0.964 | 0.035 | 0.000 | 0.967 | 1.000 | 0.187 | 1.000 | 0.020 | 6 / 1 | `heldout_blue_bright` |
| `xyz_pct` | 32 | 0.551 | 0.717 | 0.000 | 0.000 | 0.945 | 1.000 | 0.183 | 0.994 | 0.224 | 12 / 1 | `heldout_blue_bright` |

## Calibration-only selection summary

| Algorithm | Method | Selected | Cal macro IoU | Cal min IoU | Cal fixtures |
| --- | --- | --- | --- | --- | --- |
| `deltae_pct` | max_calibration_macro_iou_grid | 11.250 | 0.999 | 0.989 | 10 |
| `hsl_pct` | max_calibration_macro_iou_grid | 8.750 | 0.995 | 0.948 | 10 |
| `hsv_pct` | max_calibration_macro_iou_grid | 11.500 | 0.996 | 0.960 | 10 |
| `lab_pct` | max_calibration_macro_iou_grid | 8.750 | 0.997 | 0.969 | 10 |
| `lch_pct` | max_calibration_macro_iou_grid | 10.500 | 0.996 | 0.964 | 10 |
| `rgb_pct` | max_calibration_macro_iou_grid | 12.500 | 1.000 | 0.998 | 10 |
| `xyz_pct` | max_calibration_macro_iou_grid | 5.500 | 0.999 | 0.993 | 10 |

## Held-out failure-category breakdown (mean IoU / mean AP)

| Category | `deltae_pct` | `hsl_pct` | `hsv_pct` | `lab_pct` | `lch_pct` | `rgb_pct` | `xyz_pct` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `blur` | 0.98 / 1.00 (n=2) | 0.95 / 1.00 (n=2) | 0.96 / 1.00 (n=2) | 0.94 / 1.00 (n=2) | 0.92 / 1.00 (n=2) | 0.96 / 1.00 (n=2) | 0.87 / 1.00 (n=2) |
| `bright` | 0.00 / 0.19 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 0.19 (n=1) | 0.00 / 0.18 (n=1) |
| `brightness` | 0.00 / 0.59 (n=2) | 0.00 / 1.00 (n=2) | 0.00 / 1.00 (n=2) | 0.00 / 1.00 (n=2) | 0.00 / 1.00 (n=2) | 0.00 / 0.56 (n=2) | 0.00 / 0.56 (n=2) |
| `close_decoys` | 0.76 / 1.00 (n=1) | 0.76 / 1.00 (n=1) | 0.76 / 1.00 (n=1) | 0.76 / 1.00 (n=1) | 0.76 / 1.00 (n=1) | 0.76 / 1.00 (n=1) | 0.72 / 1.00 (n=1) |
| `color_temperature` | 0.95 / 1.00 (n=2) | 0.00 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 0.00 / 1.00 (n=2) |
| `compression` | 0.81 / 0.99 (n=6) | 0.92 / 0.99 (n=6) | 0.94 / 1.00 (n=6) | 0.94 / 1.00 (n=6) | 0.78 / 1.00 (n=6) | 0.92 / 1.00 (n=6) | 0.74 / 0.99 (n=6) |
| `cool_cast` | 0.85 / 1.00 (n=2) | 0.00 / 0.77 (n=2) | 0.97 / 1.00 (n=2) | 0.99 / 0.99 (n=2) | 0.99 / 0.99 (n=2) | 0.91 / 0.99 (n=2) | 0.00 / 0.79 (n=2) |
| `dark` | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 0.94 (n=1) | 0.00 / 0.94 (n=1) |
| `decoys` | 0.76 / 1.00 (n=1) | 0.76 / 1.00 (n=1) | 0.76 / 1.00 (n=1) | 0.76 / 1.00 (n=1) | 0.76 / 1.00 (n=1) | 0.76 / 1.00 (n=1) | 0.72 / 1.00 (n=1) |
| `desaturate` | 0.98 / 0.99 (n=2) | 0.00 / 0.99 (n=2) | 0.00 / 0.98 (n=2) | 0.00 / 0.99 (n=2) | 0.00 / 0.99 (n=2) | 0.00 / 0.99 (n=2) | 0.00 / 0.99 (n=2) |
| `family:flat_colored` | 1.00 / 1.00 (n=4) | 0.75 / 1.00 (n=4) | 1.00 / 1.00 (n=4) | 1.00 / 1.00 (n=4) | 1.00 / 1.00 (n=4) | 1.00 / 1.00 (n=4) | 1.00 / 1.00 (n=4) |
| `family:flat_neutral` | 0.76 / 0.93 (n=11) | 0.52 / 1.00 (n=11) | 0.70 / 1.00 (n=11) | 0.70 / 1.00 (n=11) | 0.70 / 1.00 (n=11) | 0.76 / 0.92 (n=11) | 0.41 / 0.91 (n=11) |
| `family:gradient` | 0.91 / 1.00 (n=3) | 0.96 / 1.00 (n=3) | 0.97 / 1.00 (n=3) | 0.95 / 1.00 (n=3) | 0.95 / 1.00 (n=3) | 0.94 / 1.00 (n=3) | 0.72 / 0.97 (n=3) |
| `family:photo` | 0.44 / 0.98 (n=4) | 0.30 / 0.68 (n=4) | 0.59 / 0.81 (n=4) | 0.81 / 1.00 (n=4) | 0.46 / 0.99 (n=4) | 0.58 / 0.96 (n=4) | 0.19 / 0.84 (n=4) |
| `family:stopmotion` | 0.69 / 0.99 (n=3) | 0.44 / 0.99 (n=3) | 0.44 / 0.99 (n=3) | 0.45 / 0.99 (n=3) | 0.35 / 0.99 (n=3) | 0.49 / 0.99 (n=3) | 0.53 / 0.99 (n=3) |
| `family:texture_noise` | 0.99 / 1.00 (n=5) | 0.77 / 1.00 (n=5) | 0.78 / 1.00 (n=5) | 0.77 / 1.00 (n=5) | 0.77 / 1.00 (n=5) | 0.79 / 1.00 (n=5) | 0.57 / 1.00 (n=5) |
| `family:vfx_stage` | 0.97 / 1.00 (n=2) | 0.97 / 1.00 (n=2) | 0.97 / 1.00 (n=2) | 0.97 / 1.00 (n=2) | 0.97 / 1.00 (n=2) | 0.95 / 1.00 (n=2) | 0.84 / 0.99 (n=2) |
| `gamma` | 0.99 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) |
| `illumination` | 0.70 / 0.93 (n=12) | 0.42 / 0.89 (n=12) | 0.68 / 0.94 (n=12) | 0.74 / 1.00 (n=12) | 0.68 / 1.00 (n=12) | 0.72 / 0.91 (n=12) | 0.20 / 0.86 (n=12) |
| `jpeg` | 0.81 / 0.99 (n=6) | 0.92 / 0.99 (n=6) | 0.94 / 1.00 (n=6) | 0.94 / 1.00 (n=6) | 0.78 / 1.00 (n=6) | 0.92 / 1.00 (n=6) | 0.74 / 0.99 (n=6) |
| `low_contrast` | 1.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) |
| `mixed_lighting` | 0.77 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) |
| `noise` | 0.98 / 1.00 (n=2) | 0.95 / 1.00 (n=2) | 0.96 / 1.00 (n=2) | 0.94 / 1.00 (n=2) | 0.92 / 1.00 (n=2) | 0.96 / 1.00 (n=2) | 0.87 / 1.00 (n=2) |
| `noise_blur` | 0.98 / 1.00 (n=2) | 0.95 / 1.00 (n=2) | 0.96 / 1.00 (n=2) | 0.94 / 1.00 (n=2) | 0.92 / 1.00 (n=2) | 0.96 / 1.00 (n=2) | 0.87 / 1.00 (n=2) |
| `occlusion` | 1.00 / 1.00 (n=2) | 0.99 / 1.00 (n=2) | 0.99 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 0.99 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 1.00 / 1.00 (n=2) |
| `photo_composite` | 0.55 / 0.99 (n=7) | 0.36 / 0.81 (n=7) | 0.53 / 0.89 (n=7) | 0.65 / 0.99 (n=7) | 0.41 / 0.99 (n=7) | 0.54 / 0.97 (n=7) | 0.34 / 0.90 (n=7) |
| `real_photo` | 0.44 / 0.98 (n=4) | 0.30 / 0.68 (n=4) | 0.59 / 0.81 (n=4) | 0.81 / 1.00 (n=4) | 0.46 / 0.99 (n=4) | 0.58 / 0.96 (n=4) | 0.19 / 0.84 (n=4) |
| `resolution_large` | 0.99 / 1.00 (n=1) | 0.99 / 1.00 (n=1) | 0.99 / 1.00 (n=1) | 0.98 / 1.00 (n=1) | 0.98 / 1.00 (n=1) | 0.98 / 1.00 (n=1) | 0.93 / 1.00 (n=1) |
| `resolution_tiny` | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) |
| `saturate` | 1.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) |
| `saturation` | 0.99 / 1.00 (n=3) | 0.00 / 0.99 (n=3) | 0.33 / 0.99 (n=3) | 0.33 / 0.99 (n=3) | 0.33 / 0.99 (n=3) | 0.33 / 0.99 (n=3) | 0.33 / 1.00 (n=3) |
| `shading` | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.91 / 1.00 (n=1) | 0.52 / 0.91 (n=1) |
| `spotlight` | 0.71 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.61 / 1.00 (n=1) | 0.18 / 0.90 (n=1) |
| `stop_motion` | 0.69 / 0.99 (n=3) | 0.44 / 0.99 (n=3) | 0.44 / 0.99 (n=3) | 0.45 / 0.99 (n=3) | 0.35 / 0.99 (n=3) | 0.49 / 0.99 (n=3) | 0.53 / 0.99 (n=3) |
| `strong_compression` | 0.95 / 1.00 (n=1) | 0.88 / 0.99 (n=1) | 0.90 / 0.99 (n=1) | 0.86 / 0.99 (n=1) | 0.86 / 0.99 (n=1) | 0.92 / 1.00 (n=1) | 0.65 / 0.99 (n=1) |
| `strong_occlusion` | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) |
| `synthetic_vfx` | 0.97 / 1.00 (n=2) | 0.97 / 1.00 (n=2) | 0.97 / 1.00 (n=2) | 0.97 / 1.00 (n=2) | 0.97 / 1.00 (n=2) | 0.95 / 1.00 (n=2) | 0.84 / 0.99 (n=2) |
| `vignette` | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.71 / 1.00 (n=1) |
| `warm_cast` | 0.62 / 1.00 (n=2) | 0.00 / 0.60 (n=2) | 0.60 / 0.63 (n=2) | 0.94 / 1.00 (n=2) | 0.62 / 1.00 (n=2) | 0.68 / 0.93 (n=2) | 0.00 / 0.89 (n=2) |

## Worst held-out/development fixtures per algorithm

### `deltae_pct`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `heldout_blue_bright` | heldout | 0.000 | 0.187 | 0.187 | flat_neutral | bright | bright, brightness, illumination |
| `dev_copper_bright` | development | 0.000 | 0.967 | 0.967 | flat_neutral | bright | bright, brightness, illumination |
| `dev_red_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |
| `dev_green_gamma_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | gamma | gamma, illumination |
| `heldout_copper_dark` | heldout | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |

### `hsl_pct`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `heldout_yellow_photo_brick` | heldout | 0.000 | 0.198 | 0.198 | photo | warm_cast | background, illumination, photo_composite, real_photo, warm_cast |
| `heldout_blue_photo_gravel` | heldout | 0.000 | 0.533 | 0.533 | photo | cool_cast | background, cool_cast, illumination, photo_composite, real_photo |
| `heldout_yellow_stopmotion_production` | heldout | 0.000 | 0.971 | 0.971 | stopmotion | desaturate | background, color, desaturate, photo_composite, real_image, saturation, stop_motion |
| `dev_copper_bright` | development | 0.000 | 1.000 | 1.000 | flat_neutral | bright | bright, brightness, illumination |
| `dev_red_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |

### `hsv_pct`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `heldout_yellow_stopmotion_production` | heldout | 0.000 | 0.964 | 0.964 | stopmotion | desaturate | background, color, desaturate, photo_composite, real_image, saturation, stop_motion |
| `dev_copper_bright` | development | 0.000 | 1.000 | 1.000 | flat_neutral | bright | bright, brightness, illumination |
| `dev_red_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |
| `dev_green_gamma_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | gamma | gamma, illumination |
| `dev_blue_lowcontrast` | development | 0.000 | 1.000 | 1.000 | flat_neutral | low_contrast | illumination, low_contrast |

### `lab_pct`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `heldout_yellow_stopmotion_production` | heldout | 0.000 | 0.977 | 0.977 | stopmotion | desaturate | background, color, desaturate, photo_composite, real_image, saturation, stop_motion |
| `dev_red_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |
| `dev_blue_lowcontrast` | development | 0.000 | 1.000 | 1.000 | flat_neutral | low_contrast | illumination, low_contrast |
| `heldout_blue_bright` | heldout | 0.000 | 1.000 | 1.000 | flat_neutral | bright | bright, brightness, illumination |
| `heldout_copper_dark` | heldout | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |

### `lch_pct`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `heldout_yellow_stopmotion_production` | heldout | 0.000 | 0.976 | 0.976 | stopmotion | desaturate | background, color, desaturate, photo_composite, real_image, saturation, stop_motion |
| `dev_red_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |
| `dev_blue_lowcontrast` | development | 0.000 | 1.000 | 1.000 | flat_neutral | low_contrast | illumination, low_contrast |
| `heldout_blue_bright` | heldout | 0.000 | 1.000 | 1.000 | flat_neutral | bright | bright, brightness, illumination |
| `heldout_copper_dark` | heldout | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |

### `rgb_pct`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `dev_copper_bright` | development | 0.000 | 0.183 | 0.183 | flat_neutral | bright | bright, brightness, illumination |
| `heldout_blue_bright` | heldout | 0.000 | 0.187 | 0.187 | flat_neutral | bright | bright, brightness, illumination |
| `heldout_copper_dark` | heldout | 0.000 | 0.940 | 0.940 | flat_neutral | dark | brightness, dark, illumination |
| `heldout_yellow_stopmotion_production` | heldout | 0.000 | 0.977 | 0.977 | stopmotion | desaturate | background, color, desaturate, photo_composite, real_image, saturation, stop_motion |
| `dev_red_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |

### `xyz_pct`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `dev_copper_bright` | development | 0.000 | 0.183 | 0.183 | flat_neutral | bright | bright, brightness, illumination |
| `heldout_blue_bright` | heldout | 0.000 | 0.183 | 0.183 | flat_neutral | bright | bright, brightness, illumination |
| `heldout_blue_photo_gravel` | heldout | 0.000 | 0.587 | 0.587 | photo | cool_cast | background, cool_cast, illumination, photo_composite, real_photo |
| `heldout_yellow_photo_brick` | heldout | 0.000 | 0.790 | 0.790 | photo | warm_cast | background, illumination, photo_composite, real_photo, warm_cast |
| `dev_red_dark` | development | 0.000 | 0.892 | 0.892 | flat_neutral | dark | brightness, dark, illumination |
