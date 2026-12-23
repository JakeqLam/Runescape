# Recognition experiment log (v0.5 baseline)

Frozen baseline artifacts for reference and reproduction. See `docs/recognition_v0.5.md` for the
full architecture, score mathematics, data provenance, leakage analysis and limitations.

## Folders
- `recognition_v0.5.0/` ? scripts and data used to develop the v0.5 recognition baseline:
  - `proposal_util.py`, `clf_probe.py` ? colour-density proposals and patch classifier training probe.
  - `ref_peak_labels.json` ? manual labels for 480 density peaks on the 4 reference screenshots
    (164 goblin, 309 non-goblin, 7 uncertain).
  - `gt_work/gt_simple.json` ? reviewed ground truth for the 4 validation screenshots (61 goblins).
  - `gt_work/ground_truth.json` ? documented validation ground truth (with ignore entry).
  - `benchmark.py`, `benchmark_results.json` ? validation benchmark of the frozen engine.
  - `pr_curves.py`, `pr_curve_results.json`, `pr_curve_validation.png`, `pr_curve_heldout.png` ?
    precision?recall curves over confidence thresholds.
  - `pipeline_probe.py`, `train_probe.py`, `eval_clf.py`, `fast_proto.py` ? earlier probes kept
    for history; they are not required to run the baseline.
  - `gt_work/*.png` / `*.npy` ? large intermediate review images and arrays (git-ignored).
- `heldout_v0.5/` ? fresh live captures taken after the baseline freeze:
  - `captures.json`, `heldout_01.png` (annotated), `heldout_02.png`, `heldout_03.png` (unlabelled).
  - `ground_truth.json` ? 20 manually reviewed goblins in `heldout_01.png` plus ignored partials.
  - `heldout01_gt_proposal.json` ? box list used to build the reviewed annotations.

## Reproduce
```powershell
uv run --locked python experiments/recognition_v0.5.0/benchmark.py
uv run --locked python experiments/recognition_v0.5.0/pr_curves.py
```

## Leakage statement
Classifier weights were trained only on the 4 reference screenshots and 13 good reference crops.
The 4 evaluation screenshots were used for validation and hand-parameter selection (HUD mask,
thresholds, gates), so they are a validation benchmark, not a pristine test set.
`heldout_v0.5/heldout_01.png` was captured after the implementation freeze and annotated without
tuning on it; it is the independent held-out evaluation frame. Only one annotated frame is
available, so held-out metrics have wide uncertainty.
