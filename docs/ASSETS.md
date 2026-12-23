# Asset Library (v0.4.1)

The Asset Library collects native-resolution reference crops from manually captured RuneLite
screenshots or imported local images, previews OpenCV GrabCut masks, and saves reviewed assets
into `assets/<category>/`.

## Workflow

1. Open **Asset Library** from the Vision Studio top bar.
2. Select the RuneLite window if one is available (auto-selected when exactly one RuneLite
   window is visible). If no RuneLite window is found, explicitly select another visible window;
   the app never falls back to full-desktop capture.
3. Click **Capture screenshot** manually. Keep the target window unobstructed: capture uses MSS
   visible-screen pixels, so overlapping windows can contaminate a screenshot.
4. Or import a local PNG, JPEG, or WebP screenshot. Imported files max out at four megapixels and
   the existing 12 MB encoded input limit; full-scene copies are stored in gitignored
   `outputs/screenshots/`.
5. Drag a rectangle around the target. Coordinates are native source pixels. Numeric crop inputs
   allow adjustment.
6. Review the generated preview: original crop, binary mask, and transparent PNG over a
   checkerboard. Preview uses the current GrabCut padding and iteration settings.
7. Enter visual metadata, human quality score (0–100, optional), and review status. Save the
   asset. The backend caches the exact encoded preview result in memory (bounded capacity and
   expiration); save verifies the token against the source checksum, ROI, GrabCut parameters,
   and cached result, then writes that exact result without rerunning GrabCut. Expired,
   evicted, or mismatched preview tokens are rejected with `409`.
8. Repeat with another ROI on the same screenshot or capture/import another screenshot.
9. Review saved assets in the gallery. Rejected and failed-segmentation assets remain visible.
   Metadata/status/score changes and failed-mask retries keep the same asset ID.

No gameplay input, automation, live recognition, or automatic character discovery is included.

## RuneLite targeting and provenance

- A window is recognized as RuneLite when its title starts with `RuneLite`, such as
  `RuneLite - AzDestroy0r`. Character names are never hardcoded.
- Exactly one visible RuneLite window is preselected. Multiple matches require manual selection.
  Zero matches show a clear notice and require explicit selection of another window.
- Every capture reuses the existing Win32 `WindowService` validation (identity, visibility,
  minimized state, client bounds), DPI-aware physical client area, and MSS capture path.
  Closed, minimized, or unavailable windows fail with a clear error and never fall back to the
  full desktop.
- Provenance records the actual source application (process executable name when available,
  with title-based RuneLite fallback), window title, window ID/PID when applicable, source
  screenshot identifier, source SHA-256, source dimensions, and crop coordinates/dimensions.

## Directory structure

```text
assets/
  fixtures/                 # existing original goblin fixture; unchanged
  <category>/
    original/<asset_id>.png # lossless native-resolution original crop
    masked/<asset_id>.png   # RGBA transparent PNG (original RGB + binary alpha)
    masks/<asset_id>.png    # binary 0/255 foreground mask
    manifest.json
    contact-sheet.png

outputs/screenshots/        # gitignored full-scene screenshots and imports
```

- Default category: `goblin`. Configure more with `VISION_ASSET_CATEGORIES`.
- Category names must match `^[a-z][a-z0-9_-]{0,31}$`; paths are validated against traversal.
- Asset IDs are category-prefixed sequential IDs (`goblin_0001`, …). Existing files are skipped,
  never overwritten.
- Generated reference assets are saved directly under `assets/<category>/` but are not
  automatically committed. Keep full-scene screenshots and temporary files in gitignored
  `outputs/`.

## Segmentation

- Crops are extracted at native resolution and saved without resizing, sharpening, recoloring,
  or other modification.
- GrabCut runs on a padded local region around the ROI (default padding `12` px, clipped to
  source bounds), not on the whole screenshot. The ROI rectangle initializes GrabCut inside that
  local region; the resulting mask is cropped back to the exact ROI.
- A binary mask is exported separately. The transparent PNG is RGBA with the binary mask as
  alpha and original RGB values unchanged.
- Diagnostics recorded per asset: foreground pixel count, coverage percentage, connected
  component count, and Laplacian variance sharpness with method name.
- Failed segmentation (empty foreground mask or OpenCV exception) still saves the original crop
  and a manifest entry with `segmentation.status = "failed"` and failure details. Mask/transparent
  paths and checksums are `null`. Retry reuses the same asset ID and source crop and appends to
  `segmentation.attempts`.
- `segmentation.attempts` preserves each preview/save/retry attempt summary.
- Preview results are cached in memory by token with bounded capacity (default 64 entries,
  LRU eviction) and expiration (default 300 seconds from preview creation). The token binds
  the source SHA-256, ROI, GrabCut parameters, and encoded original/mask/transparent PNG
  checksums and status. Save reuses the cached bytes and diagnostics; later nondeterministic
  GrabCut output cannot cause false stale-preview errors.

### Limitations

- The preview cache is process-local and in-memory. Restarting the backend, using another
  worker process, or letting a preview expire or be evicted invalidates its token; regenerate
  the preview before saving.
- GrabCut relies on color/contrast separation and local context; low-contrast characters,
  uniform backgrounds, cluttered overlapping sprites, or characters touching the ROI boundary
  can fail or produce partial masks.
- Coverage is not recognition confidence and does not verify object identity.
- Segmentation diagnostics are not ground truth. Manual review remains required.
- MSS captures visible screen pixels only; obscured or overlapping windows can contaminate
  screenshots. Window discovery/capture is Windows-only.
- Imported images are limited to four megapixels/12 MB encoded input; live client-area capture
  is limited to 16 megapixels.

## Manifest schema

Each category maintains `assets/<category>/manifest.json` with `schema_version: 1`,
`category`, and `assets` entries containing:

- **Identity:** `id`, `category`, `created_at`
- **Source provenance:** `source.type` (`window_capture`/`imported_image`), `source.application`,
  `source.window_title`, `source.screenshot`, `source.screenshot_sha256`, `source.image_width`,
  `source.image_height`, `source.crop`, `source.crop_width`, `source.crop_height`, plus
  `window_id`/`pid` or `original_filename` where applicable
- **Visual metadata:** `visual.orientation` (`N`, `NE`, `E`, `SE`, `S`, `SW`, `W`, `NW`,
  `unknown`), optional `pose`, `camera_perspective`, `camera_zoom`, and `notes`
- **Segmentation:** `method`, `parameters`, `status`, `failure_details`, `foreground_pixels`,
  `foreground_coverage_pct`, `connected_components`, `sharpness`, and `attempts`
- **Quality/evaluation:** nullable `quality.human_score` (0–100 integer), `quality.review_status`
  (`pending`/`approved`/`rejected`), and separate nullable `benchmark.recognition_score`/
  `benchmark.benchmark_id` (not fabricated by this release)
- **File integrity:** relative paths and SHA-256 checksums for `original`, `mask` (when
  available), and `asset` (when available)

### Quality score semantics

- Human quality score is a nullable 0–100 manual judgment; it is never derived from coverage,
  segmentation, or benchmark results.
- Review status tracks human acceptance (`pending`, `approved`, `rejected`).
- Recognition benchmark scores are a separate offline evaluation field and are never treated as
  asset quality or automatically populated.

### Duplicate prevention

- Duplicate detection is per-category and based on the original crop PNG SHA-256. Saving an exact
  duplicate returns `409` with the existing asset ID and writes nothing.
- Identical binary masks alone do not cause duplicate rejection when original crops differ.
- Mask/transparent file checksums are stored for integrity verification but are not used as the
  sole duplicate key.

### Manifest and concurrency guarantees

- File writes for new assets use exclusive creation. Failed writes clean up newly created files,
  and manifest entries are committed only after files exist.
- Manifest and contact sheet updates are staged to temporary files and applied with atomic
  `os.replace`; failed manifest updates remove newly created asset files and leave no misleading
  entry.
- Updates within one backend process are serialized by a per-category `threading.RLock`, so
  concurrent requests in that process do not lose manifest updates or reuse asset IDs.
- **Scope limit:** this locking is process-local. It does not coordinate multiple backend
  processes/workers sharing the same asset root. Run a single backend process for this library;
  multi-process writes would require an external lock and are not supported.

## Configuration

Environment variables:

- `VISION_ASSET_ROOT` — asset root (default: repository `assets/`)
- `VISION_ASSET_SCREENSHOT_DIR` — full-scene screenshot storage (default: `outputs/screenshots`)
- `VISION_ASSET_CATEGORIES` — comma-separated category slugs (default: `goblin`)
- `VISION_ASSET_GRABCUT_PADDING` — default padding in pixels, `0–256` (default: `12`)
- `VISION_ASSET_GRABCUT_ITERATIONS` — default GrabCut iterations, `1–20` (default: `5`)

## Consuming approved assets for future benchmarks

Offline benchmark/evaluation code should:

1. Read `assets/<category>/manifest.json`.
2. Select entries with `quality.review_status == "approved"` and
   `segmentation.status == "succeeded"` (never use pending/rejected or failed entries as ground
   truth).
3. Load `files.asset.path` (RGBA transparent PNG) and, when original pixels are needed,
   `files.original.path` (lossless original crop) relative to the category directory.
4. Verify each file SHA-256 against the manifest before using it.
5. Keep evaluation screenshots separate from these reference assets; do not use evaluation
   screenshots to build the reference library.

## Testing

```powershell
uv run --locked pytest -q
uv run --locked ruff check backend
Set-Location frontend
npm run build
```
