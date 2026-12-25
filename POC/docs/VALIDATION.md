# Validation — v0.2.0

Verified in a Linux development environment using Python 3.12.16 and Node 24.24.0.

- Python lockfile resolves and installs successfully. OpenCV reports 5.1.0,
  NumPy 2.5.5, pytest 9.2.0, and Ruff 0.17.8 (matches the previous baseline).
- `uv run --locked pytest -q`: 8 passed. The current FastAPI/Starlette test-client
  dependency emits a non-blocking httpx deprecation warning.
- `uv run --locked ruff check backend`: passed.
- `npm ci` and `npm run build`: passed.
- Real browser smoke test: source fixture, Canny edge mode, snapshot download,
  non-Windows fallback, simulated Windows selection/resizing/pause, no JavaScript errors.
- Original goblin asset is byte-for-byte unchanged.
- Windows NumPy/OpenCV and optional Vite build-tool binaries are in the lockfiles.

Not yet verified on physical Windows: PowerShell setup/launcher, actual HWND enumeration,
MSS capture, multi-monitor DPI and movement/resizing, and collaborator onboarding.
Follow the acceptance checklist in README.md on Windows before treating live capture
as production-ready. The simulated test does not exercise native Windows APIs.
