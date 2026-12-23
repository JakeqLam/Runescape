# RuneScape Vision Studio

A local, read-only computer vision laboratory. Python/OpenCV handles image acquisition
and processing; FastAPI exposes typed contracts to a React/TypeScript GUI.
Project Goblin is the first repeatable image fixture.

## Upgrade the existing repository to v0.2.0

Start from a clean working tree with the v0.1.0 foundation committed.
Extract the v0.2.0 package into the existing repository root (the same directory
as `legacy/`). Replace the previous root README, setup script, dependency
configuration and lockfile with the versions included in this package. Keep Git
history and `legacy/waspscripts/` unchanged. Hidden files must be extracted too.

```powershell
git status --short
powershell -ExecutionPolicy Bypass -File .\setup.ps1
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

The setup synchronizes both committed lockfiles. It does not regenerate them.
Python 3.12.16 and Node 24.24.0 are pinned; uv and fnm manage the runtimes
without changing the global Python or Node installations. Prerequisites: Windows 10/11,
PowerShell, Git, winget (only if uv or fnm are missing), internet access.
The local GUI opens at http://127.0.0.1:5173; API docs at http://127.0.0.1:8000/docs.

## Collaborator quick start (after the upgrade is committed and pushed)

```powershell
git clone https://github.com/JakeqLam/Runescape.git
cd Runescape
powershell -ExecutionPolicy Bypass -File .\setup.ps1
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

## First acceptance test

1. The GUI opens in Fixture mode with the original 66 × 70 goblin image.
2. Toggle **Edges**: the displayed image changes to the actual Canny edge map.
3. Open Notepad or another harmless test window. Keep it visible alongside the browser.
4. Choose **Desktop window**, refresh the list and select the test window.
5. Click **Start preview**. Move and resize the window; the preview dimensions and origin
   should follow the client area. Minimize it: capture should pause with an error.
6. Restore it, refresh/reselect if needed, and start again. Save a snapshot to verify downloads.
7. Press Ctrl+C in the launcher to stop both servers.

The preview captures visible screen pixels, not hidden window contents. If the browser
covers the target, the covering pixels may appear in the preview. Do not select a window
containing private data. Screenshots are processed locally, not persisted automatically.
Images are supplied to the browser as PNG (fixture) or JPEG (live preview).
No game input, automation, process injection, or external connections are implemented.
Respect applicable game rules and terms of service.

## Development

- `uv sync --locked`: synchronize Python dependencies.
- `uv run --locked pytest -q`: backend regression tests.
- `uv run --locked ruff check backend`: lint new Python source only.
- `cd frontend; npm ci; npm run build`: type-check and build React.
- `start.ps1 -NoBrowser`: launch both local servers without opening a tab.

Commit changes to `pyproject.toml` and `uv.lock` together. Commit changes to
`frontend/package.json` and `frontend/package-lock.json` together. Never commit .venv,
node_modules, generated previews, or private screenshots.

See [architecture](docs/ARCHITECTURE.md) and [contributing](CONTRIBUTING.md).

## Legacy

Original Simba/WaspScripts implementation: `legacy/waspscripts/`.
Archive commit: `2a035fb`; original tag: `legacy-waspscripts-v1`.
Historical implementation is retained unchanged.

## Vision Workbench (0.3.0)

Open **Vision Workbench** from the top bar for offline HSV thresholding, pixel inspection, ROI selection, and contour visualization. See [Workbench guide](docs/WORKBENCH.md).

## Asset Library (0.4.1)

Open **Asset Library** from the top bar to capture RuneLite screenshots or import local images, annotate native-resolution crop ROIs, preview GrabCut masks/transparent PNGs, review metadata and quality scores, and save assets under `assets/goblin/`. See [Asset Library guide](docs/ASSETS.md).
