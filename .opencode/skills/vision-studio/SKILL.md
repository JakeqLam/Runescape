---
name: Vision Studio
description: Work on the RuneScape Vision Studio repo (FastAPI/OpenCV backend + React frontend). Use for live recognition, goblin assets, window capture, input/click loop, OCR, benchmarks, or UI changes.
---

# Vision Studio

Local Windows RuneScape computer-vision lab: MSS captures the client area, FastAPI/OpenCV
recognizes curated goblin assets, and a React UI renders live overlays, match logs, OCR and an
explicitly-armed mouse click loop.

## Operating rules

1. **Read-only by default.** Capture and recognition never modify the game client. Mouse input
   lives in `backend/app/input.py` + `interaction.py` and must stay behind dry-run + explicit
   arming + target/foreground validation. Do not add anti-cheat bypasses or background injection.
2. **Preserve the frozen v0.5 recognizer.** Do not change `recognition.py` math, thresholds,
   `recognition_model.npz`, `uptext_atlas.npz`, `xp_template.png`, or
   `experiments/recognition_v0.5.0/benchmark_results.json` without an explicit tuning milestone;
   re-run the benchmark and compare before/after if you do.
3. **Preserve `legacy/waspscripts/`** and its Git history.
4. **Dependencies:** edit only through `uv add`/`uv sync`; never hand-edit `uv.lock` or
   `frontend/package-lock.json`. Python 3.12.16 / Node 24.24.0, uv + fnm.
5. **Local only:** bind loopback, keep test screenshots local, don't commit private captures or
   generated previews (`outputs/`, `logs/`, `.venv/`, `node_modules/`).
6. **Verify before finishing:** `uv run --locked pytest -q`, `uv run --locked ruff check backend`,
   `cd frontend && npm run build`. Check the git diff stays focused.

## Repository map

| Area | Location |
|---|---|
| FastAPI app + routes | `backend/app/main.py`, `api/system.py`, `api/input_routes.py`, `assets.py`, `workbench.py` |
| Services / lifecycle | `backend/app/services.py`, `interaction.py` |
| Window capture | `backend/app/windows.py`, `capture.py`, `coordinates.py` |
| Recognition / OCR / XP | `backend/app/recognition.py`, `ocr.py`, `xp_watch.py` |
| Input + click loop | `backend/app/input.py`, `interaction.py` |
| Frontend | `frontend/src/main.tsx`, `LiveRecognition.tsx`, `live/*`, `AssetLibrary.tsx` |
| Docs | `docs/ARCHITECTURE.md`, `docs/WORKBENCH.md`, `docs/ASSETS.md`, `docs/recognition_v0.5.md`, `docs/INPUT_LAYER.md` |
| Experiments | `experiments/README.md`, `experiments/recognition_v0.5.0/`, `experiments/heldout_v0.5/`, `experiments/input_layer/` |

## Read these when relevant

- Architecture, services, routes, ownership boundaries, frontend hooks/components:
  `references/architecture.md`
- Dev setup, commands, capture pipeline, coordinate transforms:
  `references/setup-and-capture.md`
- Recognition, assets, scores, benchmarks, held-out set, OCR limits:
  `references/recognition.md`
- Input subsystem, safety, click loop, XP watcher, compatibility matrix,
  testing/history/known limitations:
  `references/input-and-history.md`

Docs in `docs/` are the source of truth; update them alongside behavior changes. Distinguish verified
behavior (covered by tests or cited experiments) from proposals.
