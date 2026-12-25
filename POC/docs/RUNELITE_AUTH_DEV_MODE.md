# RuneLite Developer-Mode Jagex Account Authentication Compatibility

Date: 2026-12-25
Status: discovery + launcher compatibility fix validated; **credentialed login is intentionally left
to the human operator**. The bridge remains read-only; the harness does not read, extract, log or
store credentials, and does not alter account security controls.

## Official references reviewed

- [Using Jagex Accounts](https://github.com/runelite/runelite/wiki/Using-Jagex-Accounts)
- [Using the client developer tools](https://github.com/runelite/runelite/wiki/Using-the-client-developer-tools)

Official documentation says developer tools require `--developer-mode` and `-ea` (`--debug`
recommended for extra logging). For Jagex Accounts, launch via the IDE/developer workflow, open the
Jagex auth sidebar panel, click **Add Jagex Account**, complete the Jagex login in the window that
opens, select the character, and click **Play Now**. Subsequent launches only require selecting
the character and **Play Now**. Legacy `credentials.properties` should be removed; the modern
client uses the Jagex Auth panel/session store.

## Findings

1. **The cached RuneLite 1.13.10 client distribution does expose the panel/plugin.**
   `%USERPROFILE%\.runelite\repository2\client-1.13.10.jar` contains:
   - `net/runelite/client/plugins/jagexauth/JagexAuthPlugin.class`
   - `net/runelite/client/plugins/jagexauth/JagexAuthPanel.class`
   - `net/runelite/client/plugins/jagexauth/icon.png`
   - `net/runelite/client/rs/auth/JagexAuthService.class` and related auth/session classes

   `JagexAuthPlugin` is a hidden `developerPlugin = true` plugin. In developer mode it adds the
   "Jagex Accounts" sidebar button, so the official IDE build is **not** required merely to see
   or open the panel.

2. **The cached official-launcher distribution is missing RuneLite's separate JagexAuth helper
   artifact.** `JagexAuthService.getJagexAuthURL()` resolves either:
   - the `runelite.jagexauth` system property (a path override), or
   - the class resource `/net/runelite/jagexauth/JagexAuth-Win-amd64.exe` on Windows.

   The cached `repository2` has no `jagexauth` jar and the cached client jar has no
   `net/runelite/jagexauth/*` executable resource. The official Gradle build
   (`runelite-client/build.gradle.kts`) adds it as `runtimeOnly(libs.rl.jagexauth)`, i.e.
   `net.runelite:jagexauth:0.3` from `https://repo.runelite.net`.

   Earlier attempts in the client log failed with:

   ```text
   JagexAuthPanel - Unable to add Jagex account
   java.lang.RuntimeException: jagexauth not found
       at net.runelite.client.rs.auth.JagexAuthService.launchJagexAuth(...)
   ```

   This matches the missing runtime artifact; the panel itself was present and clickable.

3. **Compatibility fix in `runelite-plugin/run_dev_client.ps1`:**
   - Downloads/caches the official `net.runelite:jagexauth:0.3` jar under
     `outputs/runelite-dev-deps/jagexauth-0.3.jar` (Git-ignored), verifies SHA-256
     `36048b7c23726906bd2cba4318ab56a4d9d330a7392ce5fd63910379d941ad18`, and adds it to the
     direct developer-mode client classpath.
   - Supports `-JagexAuthJar <path>` for a locally supplied copy and `-NoJagexAuth` to skip it
     (bridge-only launch; Add Jagex Account will not work).
   - Keeps `-ea --developer-mode` and omits `-Drunelite.launcher.version` so sideloading works.

## Supported launch procedure

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\runelite-plugin\run_dev_client.ps1 -Port 8765
```

Then, **manually as the human operator**:

1. In the RuneLite window, click the **Jagex Accounts** sidebar icon.
2. Click **Add Jagex Account**.
3. Complete the official Jagex login in the window that opens.
4. Select the character and click **Play Now**.

Do not automate credential entry or inspect `jagex-accounts.dat` / Windows Credential Manager
entries. The harness only supplies the official RuneLite auth helper and observes read-only game
state after the operator logs in.

## Validation performed

- Fetched and inspected the official wiki pages and upstream `JagexAuthService.java` /
  `runelite-client/build.gradle.kts` sources.
- Verified cached client jar class presence and absence of the `JagexAuth-Win-*.exe` resource.
- Reflection probe against `JagexAuthService.getJagexAuthURL()`:
  - without `jagexauth-0.3.jar`: `null`
  - with official jar: `jar:file:/.../jagexauth-0.3.jar!/net/runelite/jagexauth/JagexAuth-Win-amd64.exe`
- Ran updated `run_dev_client.ps1`:
  - downloaded/cached official jar; SHA-256 verified
  - dev client launched (PID 36936), plugin loaded, bridge `/health` `ok=true`,
    `/state` fresh at `LOGIN_SCREEN` (canvas `765×503`), no new `jagexauth not found` error
    during launch
- **Operator-completed authentication validated (2026-12-25):** after the human operator completed
  the manual auth flow, the same dev client reached `game_state=LOGGED_IN` (`logged_in=true`,
  player/NPCs/ground items/skills/inventory/events live). The agent did not enter credentials or
  inspect account/session files; see `docs/RUNELITE_BRIDGE_POC.md` for live snapshot/event details
  and observed field limitations.
- **Not automated by agent:** actual Add Jagex Account → Jagex login → character selection flow;
  this remains an explicit human-operator step.

## Security / boundary notes

- Official RuneLite/Jagex auth flow and session storage remain untouched.
- No credentials, tokens, cookies or account session files were read or logged.
- The read-only bridge plugin does not access auth state or credentials; it only exposes
  read-only game state/events after login.
- `outputs/runelite-dev-deps/jagexauth-0.3.jar` is the official RuneLite runtime artifact and is
  Git-ignored; it is not committed.
- RuneLite client/auth versions can change; update the artifact version/hash in the launcher if
  RuneLite updates its `rl-jagexauth` dependency.
