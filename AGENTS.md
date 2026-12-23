# Vision Studio engineering guide

Goal: reliable, read-only local image acquisition and reproducible computer vision diagnostics.

- Preserve `legacy/waspscripts/` and its Git history.
- Python 3.12.16 / uv, Node 24.24.0 / fnm, npm. Use committed locks; never edit lockfiles by hand.
- Backend owns acquisition, geometry, OpenCV, validation and contracts. Frontend owns presentation;
  keep processing in the backend. Document contract changes and update TypeScript types.
- Use physical client-area pixels, not hardcoded screen coordinates. Re-resolve window identity
  and geometry every capture. Do not assume obscured/minimized windows can be captured.
- Bind local services to loopback only. Capture is explicit and read-only. Keep screenshots local
  and do not store them automatically. Do not add game input or bypass mechanisms.
- Use the original goblin as a golden ingestion fixture; distinguish edges from object recognition.
- Add fixture or synthetic regression tests to new perception functions.
- Run the three checks in CONTRIBUTING.md. Avoid unrelated formatting changes. Keep changes focused.
