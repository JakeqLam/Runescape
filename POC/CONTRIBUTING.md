# Contributing

- Work from a short-lived feature branch; use focused pull requests.
- Backend owner: `backend/app/`, tests, OpenCV and window services.
- Frontend owner: `frontend/src/`, view components and API consumption.
- Both developers review changes to API contracts, launchers and dependency lockfiles.
- Test against harmless windows or checked-in, non-sensitive fixtures; do not commit captured private data.
- Run `uv run --locked pytest -q`, `uv run --locked ruff check backend` and
  `npm run build` from frontend before a PR.
- Exact Python and Node pins are a shared team decision. Review lockfile diffs.
- Keep legacy code unchanged. Do not introduce unrelated whitespace or formatting refactors.
