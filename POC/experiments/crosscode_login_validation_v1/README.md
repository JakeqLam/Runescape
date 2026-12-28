# Cross-codebase login handler validation (`crosscode-login-handler-v1`)

Offline/live-fixture validation record for the adapted OpenCVBot login/logout handler.

- Fixtures: `opencvbot/tests/fixtures/login_play_now_live.png`, `login_choice_live.png` and `login_observations.json` (sanitized real RuneLite frames; hashes recorded).
- Baseline: original `POC/backend/app/runelite_auth.py` returned `disconnected` for the Jagex Play Now fixture and `connecting` for the legacy login-choice fixture; `detect_canvas_width` returned full client widths 940/804 instead of real canvas widths 901/765.
- Experiment: adapted `opencvbot/login.py` adds real-canvas geometry resolution and an explicit `login_choice` state; both live fixtures classify correctly and geometry is exact.
- Validation: `uv run --locked pytest -q opencvbot/tests` -> 156 passed; `uv run --locked ruff check opencvbot --no-cache` -> clean; original POC auth tests -> 15 passed.
- Result: stored in `results/latest.json`; decision accepted with partial live coverage (no human-operated transition sequence during this run).
