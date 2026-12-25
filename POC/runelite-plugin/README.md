# RuneLite Read-Only Bridge POC

Experimental local-only RuneLite 1.13.10 developer-mode plugin. It exposes read-only snapshots
and events on `http://127.0.0.1:8765` for Vision Studio. See
[`docs/RUNELITE_BRIDGE_POC.md`](../docs/RUNELITE_BRIDGE_POC.md) for the full discovery notes,
schema, verified results, and limitations.

**Boundary:** read-only getters/events only; no menu actions, no input, no widget mutation,
no detection evasion. This is not a Plugin Hub plugin and is not a Jagex/ToS approval.

## Prerequisites

- RuneLite 1.13.10 installed at `%LOCALAPPDATA%\RuneLite` with cached jars in
  `%USERPROFILE%\.runelite\repository2`.
- A JDK 11+ `javac.exe`/`jar.exe` for building. The bundled RuneLite JRE has no compiler.
  Pass `-JdkHome` if `JAVA_HOME` is not set.

## Build and install

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File runelite-plugin\build.ps1 `
  -JdkHome "<path-to-jdk11>" -Install
```

Outputs `outputs/vision-studio-bridge.jar` (Git-ignored) and, with `-Install`, copies it to
`%USERPROFILE%\.runelite\sideloaded-plugins\vision-studio-bridge.jar`.

## Launch a developer-mode client

The official RuneLite launcher disables developer mode by setting
`-Drunelite.launcher.version`. Use the direct bundled-JRE launcher instead:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File runelite-plugin\run_dev_client.ps1 -Port 8765
```

The script launches `net.runelite.client.RuneLite` with `-ea --developer-mode` and the cached
classpath. It also downloads/caches the official `net.runelite:jagexauth:0.3` runtime artifact
(`outputs/runelite-dev-deps/jagexauth-0.3.jar`) so the Jagex Accounts sidebar panel works; the
cached official-launcher jars omit that helper. For a second client use another port (e.g.
`-Port 8766`). The plugin binds only to `127.0.0.1`. Logs go to
`outputs/runelite-dev-client.{out,err}.log` in the repository root (Git-ignored).

### Jagex Account authentication (manual operator step)

1. Launch with the script above.
2. Click the **Jagex Accounts** sidebar icon, then **Add Jagex Account**.
3. Complete the official Jagex login window manually, select the character, and click **Play Now**.

The harness does not read or store credentials or automate this login. Use `-NoJagexAuth` for a
bridge-only launch without the auth helper, or `-JagexAuthJar <path>` to supply a local official
jar. Details and validation: [`docs/RUNELITE_AUTH_DEV_MODE.md`](../docs/RUNELITE_AUTH_DEV_MODE.md).

## Verify

```powershell
Invoke-RestMethod http://127.0.0.1:8765/health
Invoke-RestMethod http://127.0.0.1:8765/state
```

Or through Vision Studio (backend on `127.0.0.1:8000`):

- `GET /api/bridge/health`
- `GET /api/bridge/state`
- `GET /api/bridge/events?since=0`

## Notes

- The plugin publishes cached snapshots from the RuneLite client thread every ~250 ms; HTTP
  handlers only read the cached JSON.
- `BeforeRender` publishes snapshots even at the login screen; in-game `GameTick` also refreshes.
- `health_ratio`/`health_scale` is a fraction; use `health_fraction` for normalized values and
  confirm deaths via despawn/`is_dead`/hitsplat events. Live observation showed `health_ratio=-1`
  for most unengaged NPCs and actor `canvas` projections `null` in one in-game frame; treat those
  fields as provisional.
- Stop the dev client after testing; normal RuneLite launcher instances are unaffected.
