# RuneScape Computer Vision

Python/OpenCV foundation for image recognition, offline visual testing and diagnostics.

## Windows setup

Prerequisites: Git, PowerShell, winget (if uv is not installed), internet access and repository access.

Extract the installation package into the existing repository root, alongside `legacy/`. Run:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

The first maintainer run generates `uv.lock` if absent. Review and commit it together with the other setup files before onboarding collaborators. Subsequent runs use the lockfile without updating it.

## Collaborator onboarding

```powershell
 git clone https://github.com/JakeqLam/Runescape.git
 cd Runescape
 powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Python 3.12.16 is pinned. uv provisions a local `.venv` and installs OpenCV, NumPy, pytest and Ruff. Never commit `.venv`.

## Development

- `uv sync --locked` — synchronize after pulling changes.
- `uv run python` — run Python.
- `uv run pytest` — run tests once added.
- `uv run ruff check .` — lint.
- `uv add <package>` — add a runtime dependency; commit pyproject.toml and uv.lock together.
- Use feature branches and pull requests; avoid unrelated refactors.

## Legacy

Original WaspScripts implementation: `legacy/waspscripts/`. Archive commit: `2a035fb`; original tag: `legacy-waspscripts-v1`. Keep legacy files unchanged. New work uses Python and OpenCV and should respect applicable game rules.
