# illumination-robustness-v1 — distribution and failure analysis

- Fixture set: `color_generalization_v1` version `1.0.0` (69 fixtures)
- Split counts: `calibration`=10, `development`=27, `heldout`=32
- Result file: `C:\Users\jlam2\code\Runescape\experiments\illumination_robustness_v1\results\latest.json`

Generated companion analysis for the Phase 3 experiment. Metrics are offline fixture
measurements only. `oracle_iou` is the best mask IoU over all score thresholds for that
fixture (threshold-independent ceiling); `threshold_gap = oracle_iou - fixed_iou`.

## Overall distributions (all splits)

| Algorithm | IoU mean | IoU med | IoU p10 | IoU worst | AP med | AP worst | Oracle IoU med | Thr. gap med | Time med ms | Time p95 ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `lab_pct` | 0.852 | 1.000 | 0.147 | 0.000 | 1.000 | 0.977 | 1.000 | 0.000 | 11.280 | 27.466 |
| `rgb_pct` | 0.838 | 1.000 | 0.220 | 0.000 | 1.000 | 0.183 | 1.000 | 0.000 | 2.707 | 6.290 |
| `lch_pct` | 0.816 | 0.996 | 0.140 | 0.000 | 1.000 | 0.976 | 1.000 | 0.001 | 11.657 | 29.797 |
| `deltae_pct` | 0.833 | 0.994 | 0.332 | 0.000 | 1.000 | 0.187 | 1.000 | 0.001 | 11.074 | 26.050 |
| `lab_grayworld_fixed` | 0.772 | 0.973 | 0.001 | 0.000 | 1.000 | 0.093 | 1.000 | 0.010 | 12.323 | 28.647 |
| `lab_shades_gray_fixed` | 0.658 | 0.836 | 0.141 | 0.075 | 1.000 | 0.810 | 1.000 | 0.106 | 13.538 | 32.791 |
| `lab_l_percentile_fixed` | 0.547 | 0.455 | 0.072 | 0.000 | 1.000 | 0.077 | 0.998 | 0.157 | 12.759 | 28.609 |
| `lab_clahe_l_fixed` | 0.810 | 0.997 | 0.000 | 0.000 | 1.000 | 0.670 | 1.000 | 0.000 | 12.437 | 27.398 |
| `lab_local_illum_fixed` | 0.592 | 0.553 | 0.200 | 0.086 | 0.998 | 0.479 | 0.977 | 0.238 | 16.855 | 50.338 |
| `lab_grayworld_l_fixed` | 0.556 | 0.559 | 0.000 | 0.000 | 1.000 | 0.077 | 1.000 | 0.160 | 13.703 | 35.280 |
| `lab_grayworld_local_fixed` | 0.442 | 0.371 | 0.093 | 0.011 | 0.997 | 0.092 | 0.947 | 0.316 | 17.433 | 54.203 |
| `lab_chroma_only_fixed` | 0.740 | 0.978 | 0.000 | 0.000 | 1.000 | 0.929 | 1.000 | 0.001 | 11.322 | 25.973 |
| `lab_otsu` | 0.778 | 0.996 | 0.000 | 0.000 | 1.000 | 0.977 | 1.000 | 0.002 | 11.601 | 27.191 |
| `lab_grayworld_otsu` | 0.524 | 0.486 | 0.000 | 0.000 | 1.000 | 0.093 | 1.000 | 0.285 | 12.845 | 29.945 |
| `lab_grayworld_l_otsu` | 0.485 | 0.380 | 0.000 | 0.000 | 1.000 | 0.077 | 1.000 | 0.160 | 13.853 | 32.395 |
| `lab_border_adaptive` | 0.844 | 1.000 | 0.000 | 0.000 | 1.000 | 0.977 | 1.000 | 0.000 | 11.574 | 25.951 |
| `lab_grayworld_border_adaptive` | 0.841 | 1.000 | 0.000 | 0.000 | 1.000 | 0.093 | 1.000 | 0.000 | 12.724 | 30.099 |

## Split: `calibration`

| Algorithm | N | IoU mean | IoU med | IoU p10 | IoU worst | AP mean | AP med | AP worst | Oracle med | Thr. gap med | Fail IoU<.5 / AP<.5 | Worst IoU fixture |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `lab_pct` | 10 | 0.997 | 1.000 | 0.997 | 0.969 | 1.000 | 1.000 | 0.999 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |
| `rgb_pct` | 10 | 1.000 | 1.000 | 1.000 | 0.998 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |
| `lch_pct` | 10 | 0.996 | 1.000 | 0.996 | 0.964 | 1.000 | 1.000 | 0.998 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |
| `deltae_pct` | 10 | 0.999 | 1.000 | 0.999 | 0.989 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |
| `lab_grayworld_fixed` | 10 | 0.978 | 1.000 | 0.978 | 0.778 | 1.000 | 1.000 | 0.998 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |
| `lab_shades_gray_fixed` | 10 | 0.948 | 1.000 | 0.948 | 0.478 | 0.999 | 1.000 | 0.994 | 1.000 | 0.000 | 1 / 0 | `cal_green_jpeg70` |
| `lab_l_percentile_fixed` | 10 | 0.732 | 1.000 | 0.000 | 0.000 | 0.811 | 1.000 | 0.157 | 1.000 | 0.000 | 3 / 2 | `cal_blue_clean` |
| `lab_clahe_l_fixed` | 10 | 0.986 | 1.000 | 0.986 | 0.858 | 0.997 | 1.000 | 0.969 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |
| `lab_local_illum_fixed` | 10 | 0.829 | 0.862 | 0.634 | 0.550 | 0.972 | 1.000 | 0.767 | 1.000 | 0.031 | 0 / 0 | `cal_green_jpeg70` |
| `lab_grayworld_l_fixed` | 10 | 0.628 | 0.962 | 0.000 | 0.000 | 0.814 | 1.000 | 0.160 | 1.000 | 0.038 | 4 / 2 | `cal_red_clean` |
| `lab_grayworld_local_fixed` | 10 | 0.621 | 0.656 | 0.223 | 0.105 | 0.975 | 1.000 | 0.746 | 1.000 | 0.155 | 5 / 0 | `cal_green_clean` |
| `lab_chroma_only_fixed` | 10 | 0.991 | 1.000 | 0.991 | 0.907 | 0.999 | 1.000 | 0.991 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |
| `lab_otsu` | 10 | 0.985 | 1.000 | 0.985 | 0.856 | 1.000 | 1.000 | 0.999 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |
| `lab_grayworld_otsu` | 10 | 0.486 | 0.433 | 0.000 | 0.000 | 1.000 | 1.000 | 0.998 | 1.000 | 0.549 | 5 / 0 | `cal_copper_clean` |
| `lab_grayworld_l_otsu` | 10 | 0.628 | 0.962 | 0.000 | 0.000 | 0.814 | 1.000 | 0.160 | 1.000 | 0.038 | 4 / 2 | `cal_red_clean` |
| `lab_border_adaptive` | 10 | 0.997 | 1.000 | 0.997 | 0.967 | 1.000 | 1.000 | 0.999 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |
| `lab_grayworld_border_adaptive` | 10 | 0.980 | 1.000 | 0.980 | 0.797 | 1.000 | 1.000 | 0.998 | 1.000 | 0.000 | 0 / 0 | `cal_green_jpeg70` |

## Split: `development`

| Algorithm | N | IoU mean | IoU med | IoU p10 | IoU worst | AP mean | AP med | AP worst | Oracle med | Thr. gap med | Fail IoU<.5 / AP<.5 | Worst IoU fixture |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `lab_pct` | 27 | 0.883 | 1.000 | 0.584 | 0.000 | 1.000 | 1.000 | 0.994 | 1.000 | 0.000 | 3 / 0 | `dev_red_dark` |
| `rgb_pct` | 27 | 0.852 | 0.999 | 0.165 | 0.000 | 0.970 | 1.000 | 0.183 | 1.000 | 0.000 | 4 / 1 | `dev_copper_bright` |
| `lch_pct` | 27 | 0.855 | 0.987 | 0.462 | 0.000 | 1.000 | 1.000 | 0.995 | 1.000 | 0.002 | 3 / 0 | `dev_red_dark` |
| `deltae_pct` | 27 | 0.804 | 0.993 | 0.122 | 0.000 | 0.999 | 1.000 | 0.967 | 1.000 | 0.003 | 5 / 0 | `dev_copper_bright` |
| `lab_grayworld_fixed` | 27 | 0.726 | 0.935 | 0.057 | 0.000 | 0.968 | 1.000 | 0.215 | 1.000 | 0.049 | 7 / 1 | `dev_orange_decoys_close` |
| `lab_shades_gray_fixed` | 27 | 0.591 | 0.578 | 0.109 | 0.089 | 0.992 | 1.000 | 0.903 | 1.000 | 0.405 | 12 / 0 | `dev_teal_stopmotion_iguanodon` |
| `lab_l_percentile_fixed` | 27 | 0.606 | 0.779 | 0.091 | 0.000 | 0.837 | 1.000 | 0.077 | 1.000 | 0.064 | 11 / 5 | `dev_blue_warm_cast` |
| `lab_clahe_l_fixed` | 27 | 0.824 | 1.000 | 0.098 | 0.000 | 0.980 | 1.000 | 0.670 | 1.000 | 0.000 | 4 / 0 | `dev_red_dark` |
| `lab_local_illum_fixed` | 27 | 0.524 | 0.481 | 0.143 | 0.086 | 0.934 | 1.000 | 0.479 | 0.995 | 0.267 | 14 / 1 | `dev_red_dark` |
| `lab_grayworld_l_fixed` | 27 | 0.543 | 0.471 | 0.000 | 0.000 | 0.836 | 1.000 | 0.077 | 1.000 | 0.168 | 14 / 3 | `dev_orange_decoys_close` |
| `lab_grayworld_local_fixed` | 27 | 0.390 | 0.247 | 0.087 | 0.029 | 0.891 | 0.998 | 0.426 | 0.962 | 0.389 | 18 / 1 | `dev_red_dark` |
| `lab_chroma_only_fixed` | 27 | 0.763 | 0.982 | 0.000 | 0.000 | 0.997 | 1.000 | 0.931 | 1.000 | 0.001 | 6 / 0 | `dev_red_dark` |
| `lab_otsu` | 27 | 0.764 | 0.992 | 0.000 | 0.000 | 1.000 | 1.000 | 0.994 | 1.000 | 0.003 | 6 / 0 | `dev_green_gamma_dark` |
| `lab_grayworld_otsu` | 27 | 0.505 | 0.483 | 0.000 | 0.000 | 0.968 | 1.000 | 0.215 | 1.000 | 0.330 | 14 / 1 | `dev_orange_decoys_close` |
| `lab_grayworld_l_otsu` | 27 | 0.474 | 0.429 | 0.000 | 0.000 | 0.836 | 1.000 | 0.077 | 1.000 | 0.131 | 14 / 3 | `dev_red_dark` |
| `lab_border_adaptive` | 27 | 0.882 | 0.999 | 0.563 | 0.000 | 1.000 | 1.000 | 0.994 | 1.000 | 0.000 | 3 / 0 | `dev_copper_bright` |
| `lab_grayworld_border_adaptive` | 27 | 0.810 | 0.980 | 0.000 | 0.000 | 0.968 | 1.000 | 0.215 | 1.000 | 0.009 | 4 / 1 | `dev_copper_photo_grass` |

## Split: `heldout`

| Algorithm | N | IoU mean | IoU med | IoU p10 | IoU worst | AP mean | AP med | AP worst | Oracle med | Thr. gap med | Fail IoU<.5 / AP<.5 | Worst IoU fixture |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `lab_pct` | 32 | 0.781 | 0.979 | 0.000 | 0.000 | 0.998 | 1.000 | 0.977 | 1.000 | 0.012 | 7 / 0 | `heldout_blue_bright` |
| `rgb_pct` | 32 | 0.775 | 0.964 | 0.035 | 0.000 | 0.967 | 1.000 | 0.187 | 1.000 | 0.020 | 6 / 1 | `heldout_blue_bright` |
| `lch_pct` | 32 | 0.727 | 0.978 | 0.000 | 0.000 | 0.998 | 1.000 | 0.976 | 1.000 | 0.013 | 9 / 0 | `heldout_blue_bright` |
| `deltae_pct` | 32 | 0.806 | 0.980 | 0.350 | 0.000 | 0.972 | 1.000 | 0.187 | 1.000 | 0.006 | 6 / 1 | `heldout_blue_bright` |
| `lab_grayworld_fixed` | 32 | 0.747 | 0.935 | 0.000 | 0.000 | 0.961 | 1.000 | 0.093 | 1.000 | 0.030 | 6 / 1 | `heldout_orange_clean` |
| `lab_shades_gray_fixed` | 32 | 0.625 | 0.731 | 0.152 | 0.075 | 0.985 | 1.000 | 0.810 | 1.000 | 0.260 | 14 / 0 | `heldout_teal_decoys_close` |
| `lab_l_percentile_fixed` | 32 | 0.440 | 0.292 | 0.096 | 0.000 | 0.795 | 0.980 | 0.078 | 0.970 | 0.216 | 21 / 7 | `heldout_violet_clean` |
| `lab_clahe_l_fixed` | 32 | 0.744 | 0.934 | 0.000 | 0.000 | 0.988 | 1.000 | 0.794 | 1.000 | 0.016 | 7 / 0 | `heldout_blue_bright` |
| `lab_local_illum_fixed` | 32 | 0.575 | 0.468 | 0.205 | 0.143 | 0.928 | 0.973 | 0.502 | 0.910 | 0.229 | 17 / 0 | `heldout_copper_photo_grass` |
| `lab_grayworld_l_fixed` | 32 | 0.545 | 0.555 | 0.000 | 0.000 | 0.825 | 0.998 | 0.078 | 0.998 | 0.139 | 14 / 7 | `heldout_violet_clean` |
| `lab_grayworld_local_fixed` | 32 | 0.430 | 0.383 | 0.119 | 0.011 | 0.877 | 0.964 | 0.092 | 0.896 | 0.340 | 21 / 2 | `heldout_copper_photo_grass` |
| `lab_chroma_only_fixed` | 32 | 0.642 | 0.890 | 0.000 | 0.000 | 0.994 | 1.000 | 0.929 | 1.000 | 0.051 | 10 / 0 | `heldout_copper_dark` |
| `lab_otsu` | 32 | 0.724 | 0.927 | 0.011 | 0.000 | 0.998 | 1.000 | 0.977 | 1.000 | 0.029 | 8 / 0 | `heldout_blue_bright` |
| `lab_grayworld_otsu` | 32 | 0.551 | 0.622 | 0.000 | 0.000 | 0.961 | 1.000 | 0.093 | 1.000 | 0.158 | 16 / 1 | `heldout_orange_clean` |
| `lab_grayworld_l_otsu` | 32 | 0.450 | 0.344 | 0.000 | 0.000 | 0.825 | 0.998 | 0.078 | 0.998 | 0.181 | 19 / 7 | `heldout_orange_clean` |
| `lab_border_adaptive` | 32 | 0.763 | 0.989 | 0.000 | 0.000 | 0.998 | 1.000 | 0.977 | 1.000 | 0.003 | 7 / 0 | `heldout_blue_bright` |
| `lab_grayworld_border_adaptive` | 32 | 0.824 | 0.991 | 0.072 | 0.000 | 0.961 | 1.000 | 0.093 | 1.000 | 0.003 | 4 / 1 | `heldout_violet_clean` |

## Calibration-only selection summary

| Algorithm | Method | Selected | Cal macro IoU | Cal min IoU | Cal fixtures |
| --- | --- | --- | --- | --- | --- |
| `lab_pct` | max_calibration_macro_iou_grid | 8.750 | 0.997 | 0.969 | 10 |
| `rgb_pct` | max_calibration_macro_iou_grid | 12.500 | 1.000 | 0.998 | 10 |
| `lch_pct` | max_calibration_macro_iou_grid | 10.500 | 0.996 | 0.964 | 10 |
| `deltae_pct` | max_calibration_macro_iou_grid | 11.250 | 0.999 | 0.989 | 10 |
| `lab_grayworld_fixed` | max_calibration_macro_iou_grid | 14.750 | 0.978 | 0.778 | 10 |
| `lab_shades_gray_fixed` | max_calibration_macro_iou_grid | 21.000 | 0.948 | 0.478 | 10 |
| `lab_l_percentile_fixed` | max_calibration_macro_iou_grid | 20.500 | 0.732 | 0.000 | 10 |
| `lab_clahe_l_fixed` | max_calibration_macro_iou_grid | 8.750 | 0.986 | 0.858 | 10 |
| `lab_local_illum_fixed` | max_calibration_macro_iou_grid | 15.000 | 0.829 | 0.550 | 10 |
| `lab_grayworld_l_fixed` | max_calibration_macro_iou_grid | 20.000 | 0.628 | 0.000 | 10 |
| `lab_grayworld_local_fixed` | max_calibration_macro_iou_grid | 19.250 | 0.621 | 0.105 | 10 |
| `lab_chroma_only_fixed` | max_calibration_macro_iou_grid | 6.000 | 0.991 | 0.907 | 10 |
| `lab_otsu` | unsupervised_per_image_otsu | — | — | — | 0 |
| `lab_grayworld_otsu` | unsupervised_per_image_otsu | — | — | — | 0 |
| `lab_grayworld_l_otsu` | unsupervised_per_image_otsu | — | — | — | 0 |
| `lab_border_adaptive` | max_calibration_macro_iou_ratio_grid | 0.400 | 0.997 | 0.967 | 10 |
| `lab_grayworld_border_adaptive` | max_calibration_macro_iou_ratio_grid | 0.650 | 0.980 | 0.797 | 10 |

## Held-out failure-category breakdown (mean IoU / mean AP)

| Category | `lab_pct` | `rgb_pct` | `lch_pct` | `deltae_pct` | `lab_grayworld_fixed` | `lab_shades_gray_fixed` | `lab_l_percentile_fixed` | `lab_clahe_l_fixed` | `lab_local_illum_fixed` | `lab_grayworld_l_fixed` | `lab_grayworld_local_fixed` | `lab_chroma_only_fixed` | `lab_otsu` | `lab_grayworld_otsu` | `lab_grayworld_l_otsu` | `lab_border_adaptive` | `lab_grayworld_border_adaptive` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `blur` | 0.94 / 1.00 (n=2) | 0.96 / 1.00 (n=2) | 0.92 / 1.00 (n=2) | 0.98 / 1.00 (n=2) | 0.81 / 0.97 (n=2) | 0.34 / 0.95 (n=2) | 0.20 / 0.33 (n=2) | 0.65 / 0.89 (n=2) | 0.49 / 0.71 (n=2) | 0.27 / 0.37 (n=2) | 0.37 / 0.58 (n=2) | 0.79 / 0.96 (n=2) | 0.70 / 1.00 (n=2) | 0.61 / 0.97 (n=2) | 0.23 / 0.37 (n=2) | 0.96 / 1.00 (n=2) | 0.78 / 0.97 (n=2) |
| `bright` | 0.00 / 1.00 (n=1) | 0.00 / 0.19 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 0.19 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.00 / 0.19 (n=1) | 0.00 / 1.00 (n=1) | 0.42 / 0.98 (n=1) | 0.00 / 1.00 (n=1) | 0.30 / 0.95 (n=1) | 1.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.19 / 1.00 (n=1) | 0.19 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) |
| `brightness` | 0.00 / 1.00 (n=2) | 0.00 / 0.56 (n=2) | 0.00 / 1.00 (n=2) | 0.00 / 0.59 (n=2) | 0.50 / 1.00 (n=2) | 0.98 / 1.00 (n=2) | 0.50 / 0.59 (n=2) | 0.00 / 1.00 (n=2) | 0.29 / 0.96 (n=2) | 0.50 / 1.00 (n=2) | 0.40 / 0.96 (n=2) | 0.50 / 1.00 (n=2) | 0.00 / 1.00 (n=2) | 0.09 / 1.00 (n=2) | 0.59 / 1.00 (n=2) | 0.00 / 1.00 (n=2) | 0.00 / 1.00 (n=2) |
| `close_decoys` | 0.76 / 1.00 (n=1) | 0.76 / 1.00 (n=1) | 0.76 / 1.00 (n=1) | 0.76 / 1.00 (n=1) | 0.76 / 0.76 (n=1) | 0.08 / 0.88 (n=1) | 0.69 / 0.88 (n=1) | 0.80 / 1.00 (n=1) | 0.31 / 0.88 (n=1) | 0.69 / 0.93 (n=1) | 0.08 / 0.76 (n=1) | 0.80 / 1.00 (n=1) | 0.80 / 1.00 (n=1) | 0.76 / 0.76 (n=1) | 0.76 / 0.93 (n=1) | 0.80 / 1.00 (n=1) | 0.76 / 0.76 (n=1) |
| `color_temperature` | 1.00 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 0.95 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 0.91 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 0.41 / 1.00 (n=2) | 0.51 / 1.00 (n=2) | 0.00 / 1.00 (n=2) | 0.50 / 1.00 (n=2) | 0.00 / 1.00 (n=2) | 0.91 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 1.00 / 1.00 (n=2) |
| `compression` | 0.94 / 1.00 (n=6) | 0.92 / 1.00 (n=6) | 0.78 / 1.00 (n=6) | 0.81 / 0.99 (n=6) | 0.70 / 0.85 (n=6) | 0.51 / 0.96 (n=6) | 0.41 / 0.81 (n=6) | 0.92 / 0.99 (n=6) | 0.51 / 0.94 (n=6) | 0.42 / 0.65 (n=6) | 0.39 / 0.77 (n=6) | 0.88 / 0.99 (n=6) | 0.92 / 1.00 (n=6) | 0.70 / 0.85 (n=6) | 0.40 / 0.65 (n=6) | 0.95 / 1.00 (n=6) | 0.74 / 0.85 (n=6) |
| `cool_cast` | 0.99 / 0.99 (n=2) | 0.91 / 0.99 (n=2) | 0.99 / 0.99 (n=2) | 0.85 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 0.72 / 1.00 (n=2) | 0.59 / 0.99 (n=2) | 0.99 / 0.99 (n=2) | 0.69 / 0.97 (n=2) | 0.88 / 1.00 (n=2) | 0.38 / 0.96 (n=2) | 0.00 / 0.99 (n=2) | 0.79 / 0.99 (n=2) | 0.50 / 1.00 (n=2) | 0.91 / 1.00 (n=2) | 0.50 / 0.99 (n=2) | 1.00 / 1.00 (n=2) |
| `dark` | 0.00 / 1.00 (n=1) | 0.00 / 0.94 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.96 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.16 / 0.94 (n=1) | 1.00 / 1.00 (n=1) | 0.51 / 0.97 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) |
| `decoys` | 0.76 / 1.00 (n=1) | 0.76 / 1.00 (n=1) | 0.76 / 1.00 (n=1) | 0.76 / 1.00 (n=1) | 0.76 / 0.76 (n=1) | 0.08 / 0.88 (n=1) | 0.69 / 0.88 (n=1) | 0.80 / 1.00 (n=1) | 0.31 / 0.88 (n=1) | 0.69 / 0.93 (n=1) | 0.08 / 0.76 (n=1) | 0.80 / 1.00 (n=1) | 0.80 / 1.00 (n=1) | 0.76 / 0.76 (n=1) | 0.76 / 0.93 (n=1) | 0.80 / 1.00 (n=1) | 0.76 / 0.76 (n=1) |
| `desaturate` | 0.00 / 0.99 (n=2) | 0.00 / 0.99 (n=2) | 0.00 / 0.99 (n=2) | 0.98 / 0.99 (n=2) | 0.47 / 0.99 (n=2) | 0.59 / 0.99 (n=2) | 0.64 / 0.99 (n=2) | 0.00 / 0.99 (n=2) | 0.56 / 0.87 (n=2) | 0.77 / 0.99 (n=2) | 0.39 / 0.85 (n=2) | 0.00 / 0.98 (n=2) | 0.55 / 0.99 (n=2) | 0.55 / 0.99 (n=2) | 0.50 / 0.99 (n=2) | 0.50 / 0.99 (n=2) | 0.98 / 0.99 (n=2) |
| `family:flat_colored` | 1.00 / 1.00 (n=4) | 1.00 / 1.00 (n=4) | 1.00 / 1.00 (n=4) | 1.00 / 1.00 (n=4) | 0.75 / 1.00 (n=4) | 0.80 / 1.00 (n=4) | 0.52 / 0.83 (n=4) | 0.98 / 1.00 (n=4) | 0.62 / 1.00 (n=4) | 0.75 / 0.83 (n=4) | 0.38 / 0.99 (n=4) | 0.75 / 1.00 (n=4) | 1.00 / 1.00 (n=4) | 0.30 / 1.00 (n=4) | 0.13 / 0.83 (n=4) | 0.75 / 1.00 (n=4) | 0.75 / 1.00 (n=4) |
| `family:flat_neutral` | 0.70 / 1.00 (n=11) | 0.76 / 0.92 (n=11) | 0.70 / 1.00 (n=11) | 0.76 / 0.93 (n=11) | 0.78 / 0.98 (n=11) | 0.80 / 0.99 (n=11) | 0.62 / 0.80 (n=11) | 0.71 / 1.00 (n=11) | 0.72 / 0.98 (n=11) | 0.53 / 0.88 (n=11) | 0.48 / 0.96 (n=11) | 0.61 / 1.00 (n=11) | 0.62 / 1.00 (n=11) | 0.45 / 0.98 (n=11) | 0.60 / 0.88 (n=11) | 0.71 / 1.00 (n=11) | 0.79 / 0.98 (n=11) |
| `family:gradient` | 0.95 / 1.00 (n=3) | 0.94 / 1.00 (n=3) | 0.95 / 1.00 (n=3) | 0.91 / 1.00 (n=3) | 0.94 / 1.00 (n=3) | 0.93 / 0.99 (n=3) | 0.21 / 0.73 (n=3) | 0.93 / 0.99 (n=3) | 0.93 / 0.99 (n=3) | 0.75 / 0.82 (n=3) | 0.86 / 0.99 (n=3) | 0.90 / 1.00 (n=3) | 0.95 / 1.00 (n=3) | 0.95 / 1.00 (n=3) | 0.46 / 0.82 (n=3) | 0.96 / 1.00 (n=3) | 0.93 / 1.00 (n=3) |
| `family:photo` | 0.81 / 1.00 (n=4) | 0.58 / 0.96 (n=4) | 0.46 / 0.99 (n=4) | 0.44 / 0.98 (n=4) | 0.68 / 0.77 (n=4) | 0.26 / 0.95 (n=4) | 0.21 / 0.99 (n=4) | 0.82 / 0.99 (n=4) | 0.24 / 0.93 (n=4) | 0.44 / 0.77 (n=4) | 0.36 / 0.71 (n=4) | 0.41 / 0.99 (n=4) | 0.50 / 1.00 (n=4) | 0.58 / 0.77 (n=4) | 0.55 / 0.77 (n=4) | 0.48 / 1.00 (n=4) | 0.75 / 0.77 (n=4) |
| `family:stopmotion` | 0.45 / 0.99 (n=3) | 0.49 / 0.99 (n=3) | 0.35 / 0.99 (n=3) | 0.69 / 0.99 (n=3) | 0.66 / 0.99 (n=3) | 0.23 / 0.99 (n=3) | 0.26 / 0.82 (n=3) | 0.43 / 0.97 (n=3) | 0.48 / 0.85 (n=3) | 0.40 / 0.99 (n=3) | 0.43 / 0.87 (n=3) | 0.46 / 0.99 (n=3) | 0.45 / 0.99 (n=3) | 0.34 / 0.99 (n=3) | 0.33 / 0.99 (n=3) | 0.65 / 0.99 (n=3) | 0.91 / 0.99 (n=3) |
| `family:texture_noise` | 0.77 / 1.00 (n=5) | 0.79 / 1.00 (n=5) | 0.77 / 1.00 (n=5) | 0.99 / 1.00 (n=5) | 0.62 / 0.99 (n=5) | 0.61 / 0.98 (n=5) | 0.53 / 0.78 (n=5) | 0.63 / 0.96 (n=5) | 0.36 / 0.76 (n=5) | 0.60 / 0.81 (n=5) | 0.23 / 0.66 (n=5) | 0.66 / 0.99 (n=5) | 0.87 / 1.00 (n=5) | 0.71 / 0.99 (n=5) | 0.49 / 0.81 (n=5) | 0.99 / 1.00 (n=5) | 0.87 / 0.99 (n=5) |
| `family:vfx_stage` | 0.97 / 1.00 (n=2) | 0.95 / 1.00 (n=2) | 0.97 / 1.00 (n=2) | 0.97 / 1.00 (n=2) | 0.84 / 1.00 (n=2) | 0.21 / 1.00 (n=2) | 0.12 / 0.37 (n=2) | 0.81 / 0.98 (n=2) | 0.55 / 0.96 (n=2) | 0.17 / 0.43 (n=2) | 0.27 / 0.91 (n=2) | 0.90 / 0.99 (n=2) | 0.92 / 1.00 (n=2) | 0.91 / 1.00 (n=2) | 0.14 / 0.43 (n=2) | 0.97 / 1.00 (n=2) | 0.89 / 1.00 (n=2) |
| `gamma` | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.99 / 1.00 (n=1) | 0.95 / 1.00 (n=1) | 0.59 / 1.00 (n=1) | 0.46 / 1.00 (n=1) | 0.96 / 0.99 (n=1) | 0.53 / 0.80 (n=1) | 0.66 / 0.99 (n=1) | 0.42 / 0.58 (n=1) | 0.98 / 1.00 (n=1) | 0.86 / 1.00 (n=1) | 0.43 / 1.00 (n=1) | 0.38 / 0.99 (n=1) | 1.00 / 1.00 (n=1) | 0.85 / 1.00 (n=1) |
| `illumination` | 0.74 / 1.00 (n=12) | 0.72 / 0.91 (n=12) | 0.68 / 1.00 (n=12) | 0.70 / 0.93 (n=12) | 0.90 / 1.00 (n=12) | 0.77 / 1.00 (n=12) | 0.40 / 0.83 (n=12) | 0.74 / 1.00 (n=12) | 0.67 / 0.96 (n=12) | 0.63 / 0.92 (n=12) | 0.56 / 0.95 (n=12) | 0.50 / 1.00 (n=12) | 0.55 / 1.00 (n=12) | 0.63 / 1.00 (n=12) | 0.69 / 0.92 (n=12) | 0.58 / 1.00 (n=12) | 0.82 / 1.00 (n=12) |
| `jpeg` | 0.94 / 1.00 (n=6) | 0.92 / 1.00 (n=6) | 0.78 / 1.00 (n=6) | 0.81 / 0.99 (n=6) | 0.70 / 0.85 (n=6) | 0.51 / 0.96 (n=6) | 0.41 / 0.81 (n=6) | 0.92 / 0.99 (n=6) | 0.51 / 0.94 (n=6) | 0.42 / 0.65 (n=6) | 0.39 / 0.77 (n=6) | 0.88 / 0.99 (n=6) | 0.92 / 1.00 (n=6) | 0.70 / 0.85 (n=6) | 0.40 / 0.65 (n=6) | 0.95 / 1.00 (n=6) | 0.74 / 0.85 (n=6) |
| `low_contrast` | 0.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.81 / 1.00 (n=1) | 0.67 / 1.00 (n=1) | 0.00 / 0.08 (n=1) | 0.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.00 / 0.08 (n=1) | 0.09 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.00 / 0.08 (n=1) | 0.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) |
| `mixed_lighting` | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.77 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.11 / 0.68 (n=1) | 1.00 / 1.00 (n=1) | 0.98 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.88 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.14 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) |
| `noise` | 0.94 / 1.00 (n=2) | 0.96 / 1.00 (n=2) | 0.92 / 1.00 (n=2) | 0.98 / 1.00 (n=2) | 0.81 / 0.97 (n=2) | 0.34 / 0.95 (n=2) | 0.20 / 0.33 (n=2) | 0.65 / 0.89 (n=2) | 0.49 / 0.71 (n=2) | 0.27 / 0.37 (n=2) | 0.37 / 0.58 (n=2) | 0.79 / 0.96 (n=2) | 0.70 / 1.00 (n=2) | 0.61 / 0.97 (n=2) | 0.23 / 0.37 (n=2) | 0.96 / 1.00 (n=2) | 0.78 / 0.97 (n=2) |
| `noise_blur` | 0.94 / 1.00 (n=2) | 0.96 / 1.00 (n=2) | 0.92 / 1.00 (n=2) | 0.98 / 1.00 (n=2) | 0.81 / 0.97 (n=2) | 0.34 / 0.95 (n=2) | 0.20 / 0.33 (n=2) | 0.65 / 0.89 (n=2) | 0.49 / 0.71 (n=2) | 0.27 / 0.37 (n=2) | 0.37 / 0.58 (n=2) | 0.79 / 0.96 (n=2) | 0.70 / 1.00 (n=2) | 0.61 / 0.97 (n=2) | 0.23 / 0.37 (n=2) | 0.96 / 1.00 (n=2) | 0.78 / 0.97 (n=2) |
| `occlusion` | 1.00 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 0.99 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 0.81 / 1.00 (n=2) | 0.57 / 1.00 (n=2) | 0.47 / 0.66 (n=2) | 0.83 / 1.00 (n=2) | 0.64 / 0.95 (n=2) | 0.09 / 0.72 (n=2) | 0.50 / 0.97 (n=2) | 0.86 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 0.40 / 1.00 (n=2) | 0.10 / 0.72 (n=2) | 1.00 / 1.00 (n=2) | 0.93 / 1.00 (n=2) |
| `photo_composite` | 0.65 / 0.99 (n=7) | 0.54 / 0.97 (n=7) | 0.41 / 0.99 (n=7) | 0.55 / 0.99 (n=7) | 0.67 / 0.87 (n=7) | 0.24 / 0.97 (n=7) | 0.23 / 0.92 (n=7) | 0.65 / 0.98 (n=7) | 0.34 / 0.89 (n=7) | 0.42 / 0.87 (n=7) | 0.39 / 0.77 (n=7) | 0.43 / 0.99 (n=7) | 0.48 / 0.99 (n=7) | 0.48 / 0.87 (n=7) | 0.46 / 0.87 (n=7) | 0.55 / 0.99 (n=7) | 0.82 / 0.87 (n=7) |
| `real_photo` | 0.81 / 1.00 (n=4) | 0.58 / 0.96 (n=4) | 0.46 / 0.99 (n=4) | 0.44 / 0.98 (n=4) | 0.68 / 0.77 (n=4) | 0.26 / 0.95 (n=4) | 0.21 / 0.99 (n=4) | 0.82 / 0.99 (n=4) | 0.24 / 0.93 (n=4) | 0.44 / 0.77 (n=4) | 0.36 / 0.71 (n=4) | 0.41 / 0.99 (n=4) | 0.50 / 1.00 (n=4) | 0.58 / 0.77 (n=4) | 0.55 / 0.77 (n=4) | 0.48 / 1.00 (n=4) | 0.75 / 0.77 (n=4) |
| `resolution_large` | 0.98 / 1.00 (n=1) | 0.98 / 1.00 (n=1) | 0.98 / 1.00 (n=1) | 0.99 / 1.00 (n=1) | 0.97 / 1.00 (n=1) | 0.79 / 1.00 (n=1) | 0.88 / 0.94 (n=1) | 0.98 / 1.00 (n=1) | 0.90 / 1.00 (n=1) | 0.80 / 0.93 (n=1) | 0.92 / 0.99 (n=1) | 0.93 / 1.00 (n=1) | 0.99 / 1.00 (n=1) | 0.96 / 1.00 (n=1) | 0.82 / 0.93 (n=1) | 0.99 / 1.00 (n=1) | 0.96 / 1.00 (n=1) |
| `resolution_tiny` | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.90 / 1.00 (n=1) | 0.78 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.49 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) |
| `saturate` | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.19 / 1.00 (n=1) | 0.19 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.22 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.24 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.19 / 1.00 (n=1) | 0.19 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) |
| `saturation` | 0.33 / 0.99 (n=3) | 0.33 / 0.99 (n=3) | 0.33 / 0.99 (n=3) | 0.99 / 1.00 (n=3) | 0.65 / 0.99 (n=3) | 0.46 / 0.99 (n=3) | 0.49 / 0.99 (n=3) | 0.33 / 0.99 (n=3) | 0.45 / 0.91 (n=3) | 0.85 / 0.99 (n=3) | 0.34 / 0.90 (n=3) | 0.00 / 0.99 (n=3) | 0.70 / 0.99 (n=3) | 0.43 / 0.99 (n=3) | 0.40 / 0.99 (n=3) | 0.33 / 0.99 (n=3) | 0.98 / 0.99 (n=3) |
| `shading` | 1.00 / 1.00 (n=1) | 0.91 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.26 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) |
| `spotlight` | 1.00 / 1.00 (n=1) | 0.61 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.71 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.33 / 1.00 (n=1) | 0.33 / 0.98 (n=1) | 1.00 / 1.00 (n=1) | 0.40 / 0.99 (n=1) | 0.55 / 1.00 (n=1) | 0.35 / 0.95 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.98 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) |
| `stop_motion` | 0.45 / 0.99 (n=3) | 0.49 / 0.99 (n=3) | 0.35 / 0.99 (n=3) | 0.69 / 0.99 (n=3) | 0.66 / 0.99 (n=3) | 0.23 / 0.99 (n=3) | 0.26 / 0.82 (n=3) | 0.43 / 0.97 (n=3) | 0.48 / 0.85 (n=3) | 0.40 / 0.99 (n=3) | 0.43 / 0.87 (n=3) | 0.46 / 0.99 (n=3) | 0.45 / 0.99 (n=3) | 0.34 / 0.99 (n=3) | 0.33 / 0.99 (n=3) | 0.65 / 0.99 (n=3) | 0.91 / 0.99 (n=3) |
| `strong_compression` | 0.86 / 0.99 (n=1) | 0.92 / 1.00 (n=1) | 0.86 / 0.99 (n=1) | 0.95 / 1.00 (n=1) | 0.83 / 0.99 (n=1) | 0.80 / 0.96 (n=1) | 0.26 / 0.51 (n=1) | 0.80 / 0.98 (n=1) | 0.81 / 0.96 (n=1) | 0.25 / 0.47 (n=1) | 0.70 / 0.96 (n=1) | 0.70 / 0.99 (n=1) | 0.86 / 0.99 (n=1) | 0.84 / 0.99 (n=1) | 0.25 / 0.47 (n=1) | 0.89 / 0.99 (n=1) | 0.79 / 0.99 (n=1) |
| `strong_occlusion` | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.77 / 0.77 (n=1) | 1.00 / 1.00 (n=1) | 0.97 / 1.00 (n=1) | 0.00 / 0.72 (n=1) | 0.83 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.00 / 1.00 (n=1) | 0.00 / 0.72 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) |
| `synthetic_vfx` | 0.97 / 1.00 (n=2) | 0.95 / 1.00 (n=2) | 0.97 / 1.00 (n=2) | 0.97 / 1.00 (n=2) | 0.84 / 1.00 (n=2) | 0.21 / 1.00 (n=2) | 0.12 / 0.37 (n=2) | 0.81 / 0.98 (n=2) | 0.55 / 0.96 (n=2) | 0.17 / 0.43 (n=2) | 0.27 / 0.91 (n=2) | 0.90 / 0.99 (n=2) | 0.92 / 1.00 (n=2) | 0.91 / 1.00 (n=2) | 0.14 / 0.43 (n=2) | 0.97 / 1.00 (n=2) | 0.89 / 1.00 (n=2) |
| `vignette` | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.33 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 0.95 / 0.99 (n=1) | 1.00 / 1.00 (n=1) | 0.97 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) | 1.00 / 1.00 (n=1) |
| `warm_cast` | 0.94 / 1.00 (n=2) | 0.68 / 0.93 (n=2) | 0.62 / 1.00 (n=2) | 0.62 / 1.00 (n=2) | 1.00 / 1.00 (n=2) | 0.64 / 1.00 (n=2) | 0.60 / 1.00 (n=2) | 0.94 / 1.00 (n=2) | 0.60 / 0.96 (n=2) | 0.28 / 1.00 (n=2) | 0.73 / 1.00 (n=2) | 0.00 / 1.00 (n=2) | 0.10 / 1.00 (n=2) | 0.49 / 1.00 (n=2) | 0.92 / 1.00 (n=2) | 0.50 / 1.00 (n=2) | 1.00 / 1.00 (n=2) |

## Worst held-out/development fixtures per algorithm

### `lab_pct`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `heldout_yellow_stopmotion_production` | heldout | 0.000 | 0.977 | 0.977 | stopmotion | desaturate | background, color, desaturate, photo_composite, real_image, saturation, stop_motion |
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

### `lch_pct`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `heldout_yellow_stopmotion_production` | heldout | 0.000 | 0.976 | 0.976 | stopmotion | desaturate | background, color, desaturate, photo_composite, real_image, saturation, stop_motion |
| `dev_red_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |
| `dev_blue_lowcontrast` | development | 0.000 | 1.000 | 1.000 | flat_neutral | low_contrast | illumination, low_contrast |
| `heldout_blue_bright` | heldout | 0.000 | 1.000 | 1.000 | flat_neutral | bright | bright, brightness, illumination |
| `heldout_copper_dark` | heldout | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |

### `deltae_pct`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `heldout_blue_bright` | heldout | 0.000 | 0.187 | 0.187 | flat_neutral | bright | bright, brightness, illumination |
| `dev_copper_bright` | development | 0.000 | 0.967 | 0.967 | flat_neutral | bright | bright, brightness, illumination |
| `dev_red_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |
| `dev_green_gamma_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | gamma | gamma, illumination |
| `heldout_copper_dark` | heldout | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |

### `lab_grayworld_fixed`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `dev_orange_decoys_close` | development | 0.000 | 1.000 | 1.000 | flat_neutral | none | close_decoys, decoys, unseen_color |
| `dev_red_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |
| `dev_green_gamma_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | gamma | gamma, illumination |
| `heldout_orange_clean` | heldout | 0.000 | 1.000 | 1.000 | flat_neutral | none | clean, unseen_color |
| `heldout_violet_clean` | heldout | 0.000 | 1.000 | 1.000 | flat_colored | none | clean, resolution_standard, unseen_color |

### `lab_shades_gray_fixed`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `heldout_teal_decoys_close` | heldout | 0.075 | 0.882 | 0.882 | flat_neutral | none | close_decoys, decoys, unseen_color |
| `dev_teal_stopmotion_iguanodon` | development | 0.089 | 1.000 | 1.000 | stopmotion | none | background, photo_composite, real_image, stop_motion, unseen_color |
| `heldout_copper_vfx_synth` | heldout | 0.092 | 0.997 | 0.946 | vfx_stage | vfx_style | compression, jpeg, synthetic_vfx, vfx |
| `heldout_copper_photo_grass` | heldout | 0.093 | 0.810 | 0.678 | photo | none | background, compression, jpeg, photo_composite, real_photo |
| `dev_cyan_portrait` | development | 0.095 | 1.000 | 1.000 | flat_colored | none | resolution, resolution_portrait |

### `lab_l_percentile_fixed`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `dev_blue_warm_cast` | development | 0.000 | 0.077 | 0.077 | flat_neutral | warm_cast | color_temperature, illumination, warm_cast |
| `heldout_blue_lowcontrast` | heldout | 0.000 | 0.078 | 0.078 | flat_neutral | low_contrast | illumination, low_contrast |
| `dev_blue_occlusion25` | development | 0.000 | 0.162 | 0.162 | texture_noise | none | occlusion, texture |
| `heldout_blue_bright` | heldout | 0.000 | 0.187 | 0.187 | flat_neutral | bright | bright, brightness, illumination |
| `heldout_violet_clean` | heldout | 0.000 | 0.334 | 0.334 | flat_colored | none | clean, resolution_standard, unseen_color |

### `lab_clahe_l_fixed`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `heldout_yellow_stopmotion_production` | heldout | 0.000 | 0.974 | 0.973 | stopmotion | desaturate | background, color, desaturate, photo_composite, real_image, saturation, stop_motion |
| `dev_red_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |
| `dev_blue_lowcontrast` | development | 0.000 | 1.000 | 1.000 | flat_neutral | low_contrast | illumination, low_contrast |
| `dev_yellow_tiny` | development | 0.000 | 1.000 | 1.000 | flat_neutral | none | resolution, resolution_tiny |
| `heldout_blue_bright` | heldout | 0.000 | 1.000 | 1.000 | flat_neutral | bright | bright, brightness, illumination |

### `lab_local_illum_fixed`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `dev_red_dark` | development | 0.086 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |
| `dev_teal_stopmotion_iguanodon` | development | 0.093 | 0.479 | 0.318 | stopmotion | none | background, photo_composite, real_image, stop_motion, unseen_color |
| `dev_cyan_portrait` | development | 0.094 | 1.000 | 1.000 | flat_colored | none | resolution, resolution_portrait |
| `heldout_copper_photo_grass` | heldout | 0.143 | 0.964 | 0.853 | photo | none | background, compression, jpeg, photo_composite, real_photo |
| `heldout_copper_dark` | heldout | 0.156 | 0.936 | 0.930 | flat_neutral | dark | brightness, dark, illumination |

### `lab_grayworld_l_fixed`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `dev_blue_warm_cast` | development | 0.000 | 0.077 | 0.077 | flat_neutral | warm_cast | color_temperature, illumination, warm_cast |
| `heldout_blue_lowcontrast` | heldout | 0.000 | 0.078 | 0.078 | flat_neutral | low_contrast | illumination, low_contrast |
| `dev_blue_occlusion25` | development | 0.000 | 0.165 | 0.165 | texture_noise | none | occlusion, texture |
| `heldout_violet_clean` | heldout | 0.000 | 0.334 | 0.334 | flat_colored | none | clean, resolution_standard, unseen_color |
| `heldout_red_occlusion55` | heldout | 0.000 | 0.721 | 0.721 | flat_neutral | none | occlusion, strong_occlusion |

### `lab_grayworld_local_fixed`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `heldout_copper_photo_grass` | heldout | 0.011 | 0.092 | 0.092 | photo | none | background, compression, jpeg, photo_composite, real_photo |
| `dev_red_dark` | development | 0.029 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |
| `dev_orange_decoys_close` | development | 0.059 | 0.964 | 0.962 | flat_neutral | none | close_decoys, decoys, unseen_color |
| `heldout_teal_decoys_close` | heldout | 0.077 | 0.759 | 0.759 | flat_neutral | none | close_decoys, decoys, unseen_color |
| `dev_green_gamma_dark` | development | 0.083 | 1.000 | 1.000 | flat_neutral | gamma | gamma, illumination |

### `lab_chroma_only_fixed`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `heldout_yellow_stopmotion_production` | heldout | 0.000 | 0.969 | 0.969 | stopmotion | desaturate | background, color, desaturate, photo_composite, real_image, saturation, stop_motion |
| `heldout_blue_photo_gravel` | heldout | 0.000 | 0.973 | 0.973 | photo | cool_cast | background, cool_cast, illumination, photo_composite, real_photo |
| `heldout_yellow_photo_brick` | heldout | 0.000 | 0.998 | 0.998 | photo | warm_cast | background, illumination, photo_composite, real_photo, warm_cast |
| `dev_red_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |
| `dev_blue_warm_cast` | development | 0.000 | 1.000 | 1.000 | flat_neutral | warm_cast | color_temperature, illumination, warm_cast |

### `lab_otsu`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `dev_green_gamma_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | gamma | gamma, illumination |
| `dev_blue_lowcontrast` | development | 0.000 | 1.000 | 1.000 | flat_neutral | low_contrast | illumination, low_contrast |
| `dev_yellow_saturate` | development | 0.000 | 1.000 | 1.000 | flat_colored | saturate | color, saturate, saturation |
| `dev_green_desaturate` | development | 0.000 | 1.000 | 1.000 | flat_colored | desaturate | color, desaturate, saturation |
| `heldout_blue_bright` | heldout | 0.000 | 1.000 | 1.000 | flat_neutral | bright | bright, brightness, illumination |

### `lab_grayworld_otsu`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `dev_orange_decoys_close` | development | 0.000 | 1.000 | 1.000 | flat_neutral | none | close_decoys, decoys, unseen_color |
| `dev_green_photo_brick` | development | 0.000 | 1.000 | 1.000 | photo | none | background, photo_composite, real_photo |
| `dev_copper_bright` | development | 0.000 | 1.000 | 1.000 | flat_neutral | bright | bright, brightness, illumination |
| `dev_green_gamma_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | gamma | gamma, illumination |
| `dev_blue_warm_cast` | development | 0.000 | 1.000 | 1.000 | flat_neutral | warm_cast | color_temperature, illumination, warm_cast |

### `lab_grayworld_l_otsu`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `heldout_blue_lowcontrast` | heldout | 0.000 | 0.078 | 0.078 | flat_neutral | low_contrast | illumination, low_contrast |
| `dev_blue_occlusion25` | development | 0.000 | 0.165 | 0.165 | texture_noise | none | occlusion, texture |
| `heldout_red_occlusion55` | heldout | 0.000 | 0.721 | 0.721 | flat_neutral | none | occlusion, strong_occlusion |
| `dev_red_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |
| `dev_green_gamma_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | gamma | gamma, illumination |

### `lab_border_adaptive`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `heldout_yellow_stopmotion_production` | heldout | 0.000 | 0.977 | 0.977 | stopmotion | desaturate | background, color, desaturate, photo_composite, real_image, saturation, stop_motion |
| `heldout_blue_photo_gravel` | heldout | 0.000 | 0.988 | 0.988 | photo | cool_cast | background, cool_cast, illumination, photo_composite, real_photo |
| `dev_copper_bright` | development | 0.000 | 1.000 | 1.000 | flat_neutral | bright | bright, brightness, illumination |
| `dev_red_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |
| `dev_blue_lowcontrast` | development | 0.000 | 1.000 | 1.000 | flat_neutral | low_contrast | illumination, low_contrast |

### `lab_grayworld_border_adaptive`
| Fixture | Split | IoU | AP | Oracle IoU | Family | Perturbation | Tags |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `dev_copper_photo_grass` | development | 0.000 | 0.215 | 0.215 | photo | none | background, photo_composite, real_photo |
| `dev_red_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | dark | brightness, dark, illumination |
| `dev_green_gamma_dark` | development | 0.000 | 1.000 | 1.000 | flat_neutral | gamma | gamma, illumination |
| `dev_blue_lowcontrast` | development | 0.000 | 1.000 | 1.000 | flat_neutral | low_contrast | illumination, low_contrast |
| `heldout_violet_clean` | heldout | 0.000 | 1.000 | 1.000 | flat_colored | none | clean, resolution_standard, unseen_color |
