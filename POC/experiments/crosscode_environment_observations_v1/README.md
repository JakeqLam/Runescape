# Cross-codebase environment observations (`crosscode-environment-observations-v1`)

Read-only observations of the live RuneLite windows, read-only bridge, Target Lens plugin startup, logs and reusable capture/geometry/test interfaces. Key evidence:

- Normal launcher client PID 42976 at Jagex-authenticated Play Now: client 940x609, real canvas 901x578.
- Developer-mode client PID 33620 at legacy login choice: client 804x534, real canvas 765x503.
- Vision Studio bridge `/health` OK and `/state` fresh (`LOGIN_SCREEN`, sequence ~1817, age ~65 ms).
- Target Lens logs `Target Lens starting` and has configured `~/.runelite/target-lens.json`, but the feed file is absent at the login screen with no plugin error logged.
- Normal and developer clients are not environmentally equivalent: only the developer client has bridge/Target Lens plugins, and it is at the legacy login screen.
