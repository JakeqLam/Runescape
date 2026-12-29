# Tutorial Island Live Playbook — Tools and Patterns That Worked

**Scope:** Practical handoff from the successful live `SuperHehe` run. These patterns worked on a Windows RuneLite fixed-classic client (`765×503` canvas, off-screen) with OpenCVBot + Target Lens. Always use only an authorized client/account.

## 1. Environment and commands

- Working directory: `C:/Users/jlam2/code/Runescape`
- Python env: `uv run --locked ...` or `.venv\Scripts\python.exe`
- On memory-pressure/OpenBLAS import errors, set:

```powershell
$env:OPENBLAS_NUM_THREADS='1'
```

- Core modules that worked:
  - `experiments/live_client.py` — live action CLI committed at `dc28cc1`
  - `opencvbot/background.py` — `BackgroundMouse` posted messages (off-screen clicks)
  - `opencvbot/plugin_feed.py` — typed TargetFeed reader; pass `player_name="SuperHehe"`
  - `opencvbot/webwalk.py` — `minimap_click_point` / coordinate navigation
  - `opencvbot/session.py` — shared session/client discovery and canvas mapping
  - `opencvbot/win32.py` — window/canvas geometry, `find_game_canvas`, `find_game_window`
  - `tutorialisland/capture.py` — `capture_window_frame`
- Evidence/outputs from the run:
  - `tutorial_island_data/live_client/actions.jsonl` (267 logged actions + before/after player positions)
  - `tutorial_island_data/live_client/latest.png` (final mainland chat/log evidence)
  - `tutorial_island_data/live_client/fast_arrow_click.py` (ad-hoc moving-target helper; adjust PID)
  - `logs/experiments.jsonl` (TI-005 and earlier ledger entries; no live completion entry)

## 2. Daily live loop

```powershell
$env:OPENBLAS_NUM_THREADS='1'

# Capture fresh frame + TargetFeed summary and write latest.png/latest_grid.png
uv run --locked python -m experiments.live_client --character SuperHehe observe

# Click a canvas coordinate (left; use --button right for menu-open tests)
uv run --locked python -m experiments.live_client --character SuperHehe `
  click-canvas 300 449 --wait 1.0

# Click nearest reachable TargetFeed object/NPC by substring
uv run --locked python -m experiments.live_client --character SuperHehe `
  click-feed Gate --kind object --wait 3.0

# Minimap navigation toward a world tile
uv run --locked python -m experiments.live_client --character SuperHehe `
  click-minimap-to 3111 9530 --wait 8.0
```

`--pid` defaults to `40096`; always pass `--character SuperHehe` because the shared `~/.runelite/target-lens.json` alternates with other clients (e.g. `AzDestroy0r`).

### Important timing rule

`live_client.click_canvas` calls `observe()` before posting the click for logging. That is useful for evidence but means **do not pass coordinates copied from an older screenshot unless the target is static**. For moving NPCs/targets, use a fresh in-process capture→click loop (see arrow helper below) or verify no movement first.

## 3. TargetFeed facts that worked

- `FeedSnapshot` gives player world/yaw/plane, yaw/camera yaw, objects/categories, NPCs, reachability, raw hit/hull/screen coords.
- Exported objects that helped: `Door`, `Gate`, `Bank booth`, tree/fishing spots. Gate/door exports only when they carry an `Open` action.
- Generic tutorial NPCs (Survival Expert, Quest Guide, Mining Instructor, Combat Instructor, Account Guide, Brother Brace, Magic Instructor) were **not** reliably exported. Use screenshots + menu scan/hover.
- Player world coordinates and yaw are reliable anchors for navigation even when screen vision is ambiguous.
- Filter raw JSON by `player.name == "SuperHehe"` and poll; shared writes can be stale/interleaved.

## 4. Techniques that solved hard problems

### 4.1 Moving NPC / bright tutorial arrow clicker

Saved working helper: `tutorial_island_data/live_client/fast_arrow_click.py`. Key trick: strict HUD-yellow mask `r>235 & g>220 & b<140`, component area 60–500, width 14–32, height 8–22, click 18 px below arrow bottom. Broad HSV yellow picks up scene gold highlights and fails.

The tutorial arrow blinks on/off; loop ~80 frames at 40 ms until a valid component appears, click immediately in the same process, then capture after.

### 4.2 Right-click menu scanner (occluded/moving NPC/object identification)

Holding the right button down keeps the context menu open long enough for Target Lens to export it. Exact pattern that worked:

```python
import ctypes, json, os, random, time
from opencvbot import win32, session
from opencvbot.background import (
    BackgroundMouse, WM_MOUSEMOVE, WM_RBUTTONDOWN, WM_RBUTTONUP, MK_RBUTTON,
)

pid = 40096
client = session.select_game_client(session.list_game_clients(), pid=pid)
c = win32.find_game_canvas(client.hwnd)
canvas_hwnd = c[0]
mouse = BackgroundMouse(client.hwnd, guard=lambda: True, rng=random.Random())
feed_path = os.path.expanduser("~/.runelite/target-lens.json")
user32 = ctypes.WinDLL("user32", use_last_error=True)

def esc():
    user32.PostMessageW(canvas_hwnd, 0x0100, 0x1B, 0)
    user32.PostMessageW(canvas_hwnd, 0x0101, 0x1B, 0)

def raw_menu():
    try:
        return json.load(open(feed_path)).get("menu")
    except Exception:
        return None

def menu_at(cx, cy):
    x, y = c[1] + cx, c[2] + cy
    mouse._post(WM_MOUSEMOVE, 0, x, y)
    time.sleep(0.005)
    mouse._post(WM_RBUTTONDOWN, MK_RBUTTON, x, y)
    found = None
    deadline = time.time() + 0.08
    while time.time() < deadline:
        m = raw_menu()
        if m and m.get("y", -999) <= cy <= m.get("y", -999) + m.get("height", 0) \
             and m.get("x", -999) <= cx <= m.get("x", -999) + m.get("width", 0):
            found = m
            break
        time.sleep(0.004)
    mouse._post(WM_RBUTTONUP, 0, x, y)
    esc()
    time.sleep(0.01)
    return found
```

Scan a grid, check `entries` for `Talk-to`, `Open`, `Attack`, etc., then ESC and click the confirmed coordinate immediately. This was essential for `Brother Brace` and `Magic Instructor`. Avoid leaving a menu open between scans; ESC + wait for raw menu `None` prevents stale-menu false positives.

### 4.3 Minimap navigation and quest scroll handling

- `click-minimap-to world_x world_y` uses live yaw/player position and `minimap_click_point` to click toward a tile. Repeated waypoint clicks were more reliable than one distant click around walls.
- Clicking minimap is also a safe way to move/invalidate UI: after quest-complete scroll persisted despite clicking the scroll and pressing Esc, a minimap click moved the player and cleared the scroll.
- Rotating camera with `BackgroundMouse.rotate_camera` works using posted middle drag; read yaw back from TargetFeed. Camera orientation changes every screen coordinate, so invalidate any cached screen positions.

### 4.4 Dialogue / UI interaction sequence that worked

- Bottom dialogue `Click here to continue` consistently at canvas `(300,449)` (sometimes `(293,449)`/`(250,449)` based on text length). 85 logged clicks at `(300,449)` worked.
- Tabs (top row around y≈185; bottom row around y≈480 for account/menu icons) were stable in fixed-classic layout.
- Inventory items: click item directly to equip/use; equipment tab at `(672,185)`; magic book at `(750,195)`; spell icons at y≈322 (`H` ≈575, Wind Strike ≈711).
- Magic Wind Strike: click icon `(711,322)`, then click a chicken sprite directly. The spell selection can be lost/changed by other interactions; do not assume it persists across movement/clicks. Control-guide overlay hides/absorbs top-left clicks; move/rotate camera or stand so target is outside overlay.
- Quest complete scroll: advancing chat to “To the mainland!” does not itself close the scroll. Minimap click cleared it and moved the player.

### 4.5 Hover probing

Post `WM_MOUSEMOVE` and wait ~150 ms; top-left hover text (when not covered by tutorial guide) tells default action, e.g. `Walk here / 1 more options` or `Cast Wind Strike ->`. Screenshot crop of the top-left strip is enough to verify targetability without clicking.

## 5. Observed pitfalls and fixes

| Pitfall | Symptom | Fix that worked |
|---|---|---|
| Off-screen window | OS `SendInput`/real cursor awkward | `BackgroundMouse` posted messages at screen coords; `find_game_canvas` gives origin |
| Shared TargetFeed | Coordinates belong to other client or stale | Poll/read with `player_name="SuperHehe"`; raw feed checks |
| Top-left control guide overlay | Click swallows/no change | Move/rotate view so target is outside overlay; inspect interface/occlusion |
| Moving NPC / camera change | Click moves player instead of interacting | Fresh-frame→click in same process; menu scan; re-observe after any movement |
| Target arrow blink | Frame sometimes has no arrow | Loop frames at ~40 ms; strict RGB yellow; click immediately |
| Broad yellow HSV picks gold scenery | False arrow targets | Strict `r>235,g>220,b<140` + component area/shape filter |
| TargetFeed `hit` for caged chickens | Click lands on floor/wall | Use visible sprite target; target detection/verification needed |
| Fixed-classic serif dialogue OCR | OCR returns empty/abstains | Multimodal screenshot reading; do not claim OCR success; build dedicated font/vision reader |
| Quest scroll overlay | Clicks appear blocked | Minimap click moved player/cleared overlay; report modal in interface state |
| OpenBLAS memory error | `cv2`/numpy import fails | `$env:OPENBLAS_NUM_THREADS='1'` |
| Background right-click menu | Menu disappears before next command | Hold right button down, poll raw `menu`, release + ESC within same process |

## 6. Sequential flow that completed Tutorial Island (evidence checkpoints)

1. Starting house door → path to Survival Expert → net → shrimp fishing → skill menu → Survival Expert dialogue → firebox/axe → tree → tinderbox+logs → fire → cook shrimp.
2. Master Chef: ingredients → mix flour/water → bread dough → range → music.
3. Quest Guide: quest journal → dialogue → ladder down to dungeon.
4. Mining Instructor: pickaxe → tin rock → copper rock → furnace → bronze bar → hammer → anvil → bronze dagger → gate.
5. Combat Instructor: equipment tab/stats, dagger→shortsword+shield, combat tab, gate into rat pen, melee rat kill, gate out, talk instructor, ranged bow+arrows, shoot rat from outside, ladder up north via minimap/overworld.
6. Bank: open bank booth, close, poll booth/history, exit door.
7. Account Guide: account management icon at bottom `(610,480)`, dialogue/options.
8. Brother Brace: chapel, prayer menu/icon, dialogue.
9. Magic Instructor: magic tab/book, dialogue gives runes; Wind Strike/icon/chicken (final cast was human-performed in this run); completion scroll; final dialogue; decline Ironman; Yes to mainland; Home Teleport; arrived Lumbridge `[3221, 3218]`.

## 7. Known limitations to hand off

- `actions.jsonl` logs only `live_client.py`; ad-hoc scripts and the human cast are not fully captured and it has no semantic success field.
- No committed video/frame-by-frame evidence; final evidence is in ignored `tutorial_island_data/live_client/`.
- OCR for fixed-classic serif text still abstains; generic entity detection is absent; spatial/indexed tracking is absent.
- Replaying live requires a fresh authorized Tutorial Island account/client. Code/harness artifacts are reproducible from the repository; exact live state is not.

See `tooling-gap-retrospective.md` for the proposed tool contracts and build order.
