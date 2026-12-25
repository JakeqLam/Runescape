# Offline Experiment Harness

Reusable, production-isolated infrastructure for evidence-driven computer-vision research.
It uses only the standard library plus the repository's already pinned OpenCV and NumPy.

## Safety boundary

- Everything here runs on local files or deterministic synthetic arrays.
- Experiment modules must not import capture, input, authentication, network, or game-client
  integrations. The initial color-distance experiment imports only harness modules, NumPy and OpenCV.
- No upstream Simba/SRL-T/WaspLib/legacy WaspScripts code is executed or copied.
- Generated diagnostics are for offline, non-private fixtures. Do not commit private captures.
- The frozen v0.5 recognizer and its artifacts are untouched.

## Components

| Module | Responsibility |
|---|---|
| `fixtures.py` | Load versioned fixture manifests, verify SHA-256 hashes, decode images and masks/box annotations |
| `config.py` | Validate schema-versioned JSON experiment configurations, timing and regression rules |
| `metrics.py` | Mask IoU/Dice/precision/recall/F1/accuracy, pixel average precision, greedy box matching, timing stats |
| `diagnostics.py` | TP/FP/FN overlays and per-fixture diagnostic grids |
| `report.py` | Human-readable Markdown generated from result JSON |
| `runner.py` | Algorithm registration, timed repeats, metrics, baseline comparison, persisted results |
| `knowledge.py` | Validate and render the persistent knowledge registry |
| `cli.py` | `run`, `validate-fixtures`, `knowledge validate`, `knowledge report`, `render-report` |

## Experiment contract

A configuration is JSON with `schema_version: 1` and fields such as:

- `experiment_id`, `version`, `title`, `description`, optional `note`;
- `fixture_manifest`, `fixture_set_id`, `fixture_set_version`;
- `algorithms_module` pointing to a Python module that exports
  `build_algorithms(config, fixture_set) -> (algorithms_dict, setup_info_dict)`;
- `algorithms`: list of `{id, params}` entries matching the returned dictionary;
- `timing`: `{warmup, repetitions}`;
- `output`: `{result, report, diagnostics}` paths relative to the config;
- optional `regression`: `{baseline_path, metrics, min_delta, check_latency, latency_factor, latency_abs_ms}`.

An algorithm object exposes `run(image, fixture, params)` and returns an `AlgorithmResult`:

- `mask`: optional boolean `H×W` array for mask metrics;
- `score`: optional higher-is-positive `H×W` map for pixel average precision;
- `boxes`: optional list of `{bbox: [x1,y1,x2,y2], score}` for box metrics;
- `metadata`: JSON-serializable algorithm settings recorded per run.

The runner records environment versions, Git commit, fixture hashes, configuration parameters,
per-fixture metrics, aggregate metrics, timing summaries, baseline comparison and diagnostic paths.

## Metrics semantics

- Empty-vs-empty masks are treated as perfect (`IoU=1`); empty predictions with non-empty ground truth
  have precision `0`.
- IoU is intersection over union; Dice is `2TP/(2TP+FP+FN)`; F1 uses precision/recall.
- Pixel AP is threshold-free ranking quality over every pixel score and does not imply a fixed threshold
  will transfer. Report both AP and fixed-threshold mask metrics.
- Box matching is greedy by descending score with configurable IoU threshold.
- Timing is local wall-clock measurement from `perf_counter_ns`; latency regression checks are optional
  because they depend on hardware/load.

## Commands

```powershell
# Validate fixture hashes
uv run --locked python -m experiments.harness validate-fixtures `
  --manifest experiments/fixtures/v1/manifest.json

# Run the initial experiment (after baseline exists)
uv run --locked python -m experiments.harness run `
  --config experiments/color_distance_v1/config.json

# Create/replace a baseline intentionally
uv run --locked python -m experiments.harness run `
  --config experiments/color_distance_v1/config.json --write-baseline

# Validate and render knowledge
uv run --locked python -m experiments.harness knowledge validate `
  --registry experiments/knowledge/knowledge.json
uv run --locked python -m experiments.harness knowledge report `
  --registry experiments/knowledge/knowledge.json `
  --output experiments/knowledge/REPORT.md
```

## Adding an experiment

1. Create `experiments/<name>/` with a versioned config, algorithm module implementing
   `build_algorithms`, and a short README describing hypotheses and protocol.
2. Reuse an existing fixture set or add a new versioned fixture set under `experiments/fixtures/<version>/`
   with hashes and ground-truth annotations. Never overwrite an existing fixture version in place.
3. Run with `--write-baseline` once, inspect diagnostics/result, then run normally to verify regression.
4. Add tests for new metrics/fixtures/algorithms.
5. Add hypotheses and evidence-linked findings to `experiments/knowledge/knowledge.json`; update
   the generated knowledge report.
