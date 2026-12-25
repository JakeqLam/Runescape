# Recognition v0.6 tuning pass (dedupe / thresholds)

Evaluated on validation set (4 screenshots, 61 GT) and independent held-out frame
(`heldout_v0.5/heldout_01.png`, 20 GT). Frozen v0.5 baseline artifacts were kept intact;
`benchmark_results.json` was not overwritten.

## Results (probe_results.json)
| Config | Val P/R/F1 | Held-out P/R/F1 | Notes |
|---|---|---|---|
| v0.5 baseline (center dedupe 38 px, min_dist 34, density window 40) | .474/.738/.577 | .419/.650/.510 | baseline |
| + box-IoU dedupe 0.55 | .474/.738/.577 | .419/.650/.510 | no duplicate boxes existed after center dedupe in these frames; safe guard |
| peak min_dist 24, center radius 24, IoU 0.55 | .459/.738/.566 | .419/.650/.510 | more FP, no extra overlapping-goblin TP |
| peak min_dist 20, center radius 22 | .455/.738/.562 | .406/.650/.500 | more FP |
| density window 28/32, lower min_dist | .40-.43 / .70-.74 | .42-.43 / .65 | more FP, no recall gain |
| confidence threshold 6 (with reduced dedupe) | .533/.656/.588 | .400/.500/.444 | precision up, recall drops |
| confidence threshold 8 | .623/.623/.623 | .455/.500/.476 | validation F1 best; held-out recall drops |

## Conclusion
Lowering proposal/dedupe radii did not recover overlapping goblins because the density map
merges them before peak extraction; it only adds false positives. Box-IoU dedupe was kept as a
safe duplicate guard (`DEDUPE_IOU_THRESHOLD=0.55`); baseline peak/dedupe parameters remain
unchanged (values frozen). Further precision/overlap improvement needs model-level work
(new hard negatives / box regression / retraining) rather than post-processing tweaks.
