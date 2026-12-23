# Vision Studio engineering guide

Goal: reliable local image acquisition, reproducible computer-vision diagnostics, and explicit
opt-in interaction primitives.

**Before working in this repository, load the `vision-studio` skill** (`.opencode/skills/vision-studio/SKILL.md`)
and read its references for architecture, capture/coordinates, recognition, and input/safety details.

- Preserve `legacy/waspscripts/` and its Git history.
- Python 3.12.16 / uv, Node 24.24.0 / fnm, npm. Use committed locks; never edit lockfiles by hand.
  Add Python dependencies only with `uv add`.
- Backend owns acquisition, geometry, OpenCV, validation and contracts. Frontend owns presentation;
  keep processing in the backend. Document contract changes and update TypeScript types.
- Use physical client-area pixels, not hardcoded screen coordinates. Re-resolve window identity and
  geometry every capture. Do not assume obscured/minimized windows can be captured.
- Bind local services to loopback only. Capture is read-only: keep screenshots local, don't persist
  them automatically, and don't commit private captures or generated previews (`outputs/`, `logs/`).
- Input is explicit opt-in: dry-run by default, arming required for real mouse events, target/foreground
  validation, stop/release controls, and button release on errors. No anti-cheat bypasses, injection,
  or autonomous gameplay expansion without an explicit user request. Tests must never move the real
  mouse or interact with unrelated applications.
- Preserve the frozen v0.5 recognition baseline: `backend/app/recognition.py` math/thresholds,
  `recognition_model.npz`, `uptext_atlas.npz`, `xp_template.png`, and
  `experiments/recognition_v0.5.0/benchmark_results.json`. Do not tune against the held-out set.
- Use the original goblin as a golden ingestion fixture; distinguish edges from object recognition.
- Add fixture or synthetic regression tests to new perception/input/coordinate functions.
- Run the three checks in `CONTRIBUTING.md` (`uv run --locked pytest -q`,
  `uv run --locked ruff check backend`, `cd frontend && npm run build`). Avoid unrelated formatting
  changes and keep changes focused.
- Keep docs (`docs/`) and the `vision-studio` skill references current when behavior, contracts, or
  limitations change. Do not commit, push, or discard user work unless explicitly authorized.
