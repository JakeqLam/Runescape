# Upstream Architecture Study: Simba, SRL-T, WaspLib, and Legacy WaspScripts

**Date:** 2026-12-23  
**Scope:** Read-only architectural study of the available archives and the checked-in legacy scripts, focused on transferable engineering and computer-vision ideas for this Python/OpenCV workbench.  
**Constraints honored:** No upstream script, compiler, plugin, executable, or game client was executed. No production code, lockfile, fixture, or frozen v0.5 baseline artifact was modified. No credentials were copied or printed. No live capture, input automation, or detection-evasion work was performed.

## Evidence legend

- **[D] Documented:** stated by an upstream README, comment, changelog, or version file.
- **[V] Statically validated:** directly confirmed by reading the cited file at the cited location and/or by deterministic local checks such as archive SHA-256 hashing. This is not runtime validation.
- **[I] Inferred:** our interpretation, design implication, or proposed experiment. It is not a claim about observed upstream runtime behavior.

None of the upstream CV code was executed in this study. Runtime performance, exact numerical parity, and DPI/client behavior remain unvalidated and are candidates for the offline experiments in Section 4.

---

## 1. Source inventory and dependency map

### 1.1 Versions, licenses, and provenance

| Source | Version / provenance | Archive SHA-256 (where applicable) | License | Static size |
|---|---|---|---|---|
| **Simba** | Simba `2000` (`Source/simba.inc:26-27`); Pascal/Lazarus runtime with Lape scripting | `532FF2424C5989C57533EF48FEABB59F1289A4A237B3640E99278373AC4C8328` (`VSCodeSimba-x64 (1).zip`) | GNU GPL v3 (`COPYING:1-2`); matching/FFT units additionally carry Apache-2.0 headers, e.g. `Source/simba.matchtemplate.pas:1-16` | 286 `.pas` files plus 67 `.simba` examples/tests/docs; 46 scripts under `Tests/` |
| **SRL-T** | `v0.1.3` dated 2026-07-20 (`CHANGELOG.md:1`); originally based on SRL-Development | `9E10CF4264C81168A88C9239490E9C7B020573EF1AF4EB55A3D4119097D80E5F` (`SRL-T-master.zip`) | GNU GPL v3 (`LICENCE:1-2`) | 88 `.simba` files, bundled plugins, docs generator, no runtime test suite |
| **WaspLib legacy v1** | `v0.1.1` dated 2026-07-15 (`CHANGELOG.md:1`); compile workflow downloads Simba 1400 (`WaspLib-master/.github/workflows/compile.yml:7-8`) and includes SRL-T | `3B956C9B0B6DB434ADEBF361DDF176623E8A9B789CDC6A360A6810A7AC370493` (`WaspLib-master.zip`) | GNU GPL v3 (`LICENSE:1-2`) | 148 `.simba` files, bundled plugins, `optional/` module tree |
| **WaspLib modern v2** | `2026.10.20-7ad045c` (`version.simba:41-52`); targets Simba 2.0 and is self-contained | `0EB07E56EC09C031F8FF01AF936D0205A46C4F42CD9DCA644530A852EDDF5A16` (`WaspLib-main.zip`) | GNU GPL v3 (`LICENSE:1-2`) | 164 `.simba` files, `tests/000.simba`, `tools/agents/`, no SRL-T dependency |
| **Legacy WaspScripts** | Tag `legacy-waspscripts-v1`, archive commit `2a035fb` (`README.md:72-75`) | `Runescape-legacy-archive.zip` in Downloads; checked into `legacy/waspscripts/` | No license file in the supplied snapshot; treat as all-rights-reserved unless clarified | 45 `.simba` scripts (6,799 lines), 3 text templates; no tests or version manifest |

The local archive names `WaspLib-master` and `WaspLib-main` are misleading if read as branch order: the archive named **master** contains the older **v0.1.1** wrapper over SRL-T, while the archive named **main** contains the **2026.10.20** Simba 2.0 rewrite. This report uses "WaspLib v1" and "WaspLib v2" to avoid ambiguity.

### 1.2 Dependency and ownership map

```text
Simba 2000 (Pascal/Lape runtime, native plugins, image/finder kernels)
├── SRL-T v0.1.3 (record-oriented library; Simba 1.4 APIs; bundled plugins; legacy assets/cache)
│   └── WaspLib v1 v0.1.1 (adds optional handlers, interfaces, base script/reporting)
└── WaspLib v2 2026.10.20 (own Client/Interfaces/Minimap/MainScreen/Projection/Walker/Finders;
    uses Simba 2.0 image/match-template/OCR primitives; cache-reader and assets are submodules/external)

Legacy WaspScripts (45 procedural scripts)
└── includes old `WaspLib/osrs.simba`; depends on older APIs, map chunks/assets, and external plugins
```

- **[V]** Simba separates the script-facing API (`Source/script/imports/simba.import_*.pas`) from the CV kernels (`simba.finder_color.pas`, `simba.finder_image.pas`, `simba.matchtemplate*.pas`, `simba.image_filters.pas`, `simba.pixelocr.pas`) and target abstractions (`simba.target*.pas`). Script imports bind Lape objects to native implementations; for example `Source/script/imports/simba.import_image.pas:1623-1635` and `:1844-1845` register `TImage.FindColor`/`TImage.FindImage` wrappers.
- **[V]** SRL-T is explicitly the core used by WaspLib v1 (`SRL-T-master/README.md:1-15`; `WaspLib-master/WaspLib-master/main.simba:1-28`).
- **[D]** WaspLib v2 says it replaces both SRL-T and the original WaspLib for Simba 2.0 (`WaspLib-main/WaspLib-main/README.md`; `main.simba:1-9`).
- **[V]** WaspScripts legacy is a snapshot of individual scripts, not a library; they include `WaspLib/osrs.simba` directly and duplicate setup/reporting code per script.

### 1.3 Access limitations observed

- **Online docs unavailable:** `https://docs.waspscripts.com/index.html` could not be retrieved from this environment (WebFetch transport error and PowerShell `Invoke-WebRequest` connection failure). Findings therefore rely on in-repo docs/comments and source code, not the rendered site.
- **WaspLib v2 submodules absent from the zip:** `wasplib-docs/` is empty and `utils/cache-reader/` is not present, despite `.gitmodules` referencing `WaspScripts/wasp-docs` and `WaspScripts/cache-reader.git`. Cache/CRC internals and the rendered documentation tree could not be inspected.
- **Legacy snapshot lacks a license and manifest:** no `LICENSE`, `README`, or version file exists inside `legacy/waspscripts/`; provenance comes from the parent README.
- **Legacy scripts contain inline account/profile fields.** Their values are not reproduced here and should not be copied into any fixture, log, example, or test.

---

## 2. Findings catalog

Each finding records its source, underlying principle, dependencies/assumptions, workbench relevance, and limits or validation opportunities.

### F01 — Simba is a layered runtime with script bindings separated from CV kernels

- **Evidence/source:** [V] Simba 2000, `Source/script/imports/` vs `Source/simba.finder_color.pas`, `Source/simba.finder_image.pas`, `Source/simba.matchtemplate.pas`, `Source/simba.target.pas`; package format in `PACKAGES.md`; [D] README describes Pascal/Lape and plugin architecture.
- **Principle:** Keep acquisition/target identity, image operations, and script-facing glue in separate modules. `TSimbaTarget` owns target kinds (desktop, image, window, plugin) and exposes uniform image-data access; finders consume a pixel buffer instead of knowing where it came from. Script imports only marshal parameters/results.
- **Dependencies/assumptions:** Pixel buffers are BGRA (`TColorBGRA`); dimensions and search bounds are integers; alpha=0 is meaningful as transparency for some finders but ignored when comparing pixel color. Plugins/targets can be added without rewriting finders.
- **Workbench application:** [I] This validates our existing backend ownership boundary (`capture.py`/`windows.py` → frame buffer → OpenCV → API). A clean internal `Frame`/`Target` abstraction would make offline image files, synthetic arrays, and captured client frames interchangeable for experiments without introducing another public framework layer.
- **Limits/validation:** Static architecture only. The `.simbapackage` system and plugin loading were not exercised. Proposed experiment: verify that a single frame-loading adapter can feed fixture images and synthetic tensors identically, with deterministic dtype/channel order (BGRA vs BGR) tests.

### F02 — Simba normalizes color-space distances to a common 0–100 tolerance scale with channel weights and hue gating

- **Evidence/source:** [V] Simba 2000, `Source/simba.colormath_conversion.pas:112-238` (D65 RGB→XYZ/LAB, LCH, HSV, HSL); `Source/simba.colormath_distance.pas:47-154, 214-249`; [D] `DocGen/source/tutorials/Color Finding.rst` describes RGB/HSL/HSV/XYZ/LAB/LCH/DeltaE, multipliers, and percentage tolerance.
- **Principle:** Color comparison is a pluggable metric `d(color1, color2, multiplers) / maxDistance(multiplers) * 100`, so a single user-facing tolerance has consistent meaning across spaces. Channel multipliers weight what matters (for example suppress a noisy blue channel). HSV/HSL/LCH hue difference is multiplied by saturation/chroma and forced to zero for near-gray colors, avoiding huge apparent hue distances when hue is meaningless (`simba.colormath_distance.pas:58-73, 80-96, 128-149`). LAB is computed with D65 white normalization and gamma lookup tables.
- **Dependencies/assumptions:** Max distances depend on the chosen space and multipliers; the conversion is parameterized for integer 8-bit channels; tolerance is inclusive `<= Tolerance` in finders (`simba.finder_color.pas:146, 156, 183`). The DeltaE implementation is an approximate CIE94-like formula, not a claim of full perceptual uniformity.
- **Workbench application:** [I] Our current workbench exposes OpenCV HSV thresholds (H 0–179, S/V 0–255) and a custom colour-model likelihood. Adding an optional normalized distance adapter could unify diagnostics and template matching, and channel multipliers are a simple way to trade off chroma vs luminance in low-light captures. LAB/DeltaE metrics are worth testing for cross-client lighting variation.
- **Limits/validation:** [V] Static formulas differ from OpenCV's default HSV ranges (Simba uses H 0–360, S/V 0–100); direct numeric comparison requires explicit unit conversion. `Tests/finder_color.simba` has fixed-count regression expectations for seven spaces with a 1% total-pixel tolerance, but those counts are tied to one synthetic HSL circle. Proposed experiments E1/E9: compare metric ranking, mask IoU, and threshold transfer under synthetic brightness/contrast/hue shifts.

### F03 — Simba’s color finder is a row-sliced, cache-friendly scan with a deliberately simple edge heuristic

- **Evidence/source:** [V] Simba 2000, `Source/simba.finder_color.pas:63-170` (template macro for scan/distance cache), `:173-252` (buffer search and target slicing), `:524-545` (`FindEdgesOnBuffer`), `:562-...` (`GetBrightnessOnBuffer`); [V] `Source/simba.threading.pas`/`simba.multiprocessing.pas` define worker slicing; `Source/simba.finder_color.pas:243-245` calls `SlicesForColorFinder`.
- **Principle:** Search the image row-major, compare each pixel to the target label using the selected metric, cache the last pixel’s distance to avoid recomputation for equal neighboring colors, and append matching coordinates to a preallocated point buffer. Target surfaces expose contiguous BGRA rows so workers process disjoint row slices and merge results. Count/search limits can early-exit. `FindEdges` is not Canny/Sobel: it marks a pixel if it is not similar to its right or lower neighbor (`:536-543`), a cheap directional discontinuity detector.
- **Dependencies/assumptions:** Assumes contiguous row-major pixels and thread-safe sliced buffers; tolerance uses the same 0–100 metric scale; cache compares BGRA ignoring alpha (`:153`). Edge search assumes horizontal/vertical local differences are sufficient.
- **Workbench application:** [I] Useful performance ideas for offline batch experiments: row-based parallelism, precomputed color-space buffers, and early exit via a result cap. The simple neighbor-difference edge is a fast saliency baseline, but it should not replace our Canny edge diagnostic when edge continuity matters.
- **Limits/validation:** [V] Static code only; threading and boundary handling not run. Edge semantics differ from Canny and from grayscale Sobel in `simba.image_filters.pas:132-171`. Proposed E1: compare color-space scans and edge heuristics on the original goblin fixture and synthetic gradients, including exact boundary behavior at image borders.

### F04 — Simba separates tolerance-based image search from normalized-template matching, with alpha masks, FFT correlation, integral images, and reusable caches

- **Evidence/source:** [V] Simba 2000:
  - Exact/tolerance image search: `Source/simba.finder_image.pas:44-79` (preconvert template colors to chosen space, mark alpha=0 as transparent), `:98-120` (compare every non-transparent template pixel), `:176-198` (sliding scan), `:206-258` (sliced parallel target search), `:261-278` (`FindTemplateOnTarget` uses `TM_CCOEFF_NORMED`);
  - Template matching: `Source/simba.matchtemplate.pas:29-36` formulas; `Source/simba.matchtemplate_helpers.pas:49-130` FFT-based `CrossCorr`, `CrossCorrRGB`, `MaskFromTemplate`; `Source/simba.matchtemplate_sqdiff.pas:49-152` (sum-of-squares via prefix sums and masked variant); `Source/simba.matchtemplate_ccoeff.pas:135-176` (masked zero-mean correlation); `Source/simba.matchtemplate.pas:72-99` row-sliced multithreading; `Source/simba.matchtemplate_ccoeff.pas:184-289` and `Source/simba.matchtemplate_sqdiff.pas:160-294` row-slice FFT caches with `TEnterableLock`.
- **Principle:** Two matching families solve different problems:
  1. **Tolerance-based image search** (transparent pixels skipped) is fast, simple, and directly thresholdable in the 0–100 color-distance units, but is sensitive to shape/scale changes and does not normalize brightness/contrast.
  2. **Normalized template matching** uses FFT cross-correlation for speed and supports a mask derived from template alpha; `CCOEFF_NORMED` subtracts means and normalizes, while `SQDIFF` uses window sum of squares from integral images. Caching stores FFTs of row slices so one container can be searched repeatedly with different templates.
- **Dependencies/assumptions:** Template must fit inside image (`simba.matchtemplate.pas:101-109`); matching assumes additive channels, consistent alpha-mask semantics, and enough variance in window/template for normalization. `TImage.Compare` (`Source/simba.image.pas:596-680`) computes equal-size zero-mean RGB correlation and raises on dimension mismatch; its denominator has no explicit epsilon guard (`:679`), so constant templates/windows are a numerical edge case. `SumsPd` (`simba.matchtemplate_matrix.pas:87-123`) builds prefix sums used by SQDIFF.
- **Workbench application:** [I] Our v0.5 recognizer already uses masked ZNCC for asset matching. Simba’s cache design is directly relevant to batch experiments that repeatedly search the same screenshot with a bank of templates; the exact-tolerance finder is a useful low-complexity baseline for deterministic synthetic tests.
- **Limits/validation:** [V] Static only. `Tests/matchtemplatemask.simba` asserts cached vs uncached results within 0.05 and expected minima/maxima, which is a strong precedent for parity testing. Proposed E3/E4: compare OpenCV `matchTemplate` modes against Simba-style masked behavior; stress constant/low-variance patches, alpha masks, cache reuse across templates, and argmax ties. Note FFT cross-correlation rounding differs across implementations; tolerance must be established empirically.

### F05 — Simba provides a compact toolbox of classical filters and a fixed-font pixel OCR pipeline

- **Evidence/source:** [V] Simba 2000:
  - Filters: `Source/simba.image_filters.pas:38-61` grayscale (0.299/0.587/0.114), `:63-83` brightness, `:107-130` posterize, `:132-171` 3×3 Sobel magnitude, `:225-302` box blur with integral-image path for radius ≥9, `:305-498` three-pass approximate Gaussian blur, `:501-584` Otsu histogram threshold, `:586-620` adaptive mean via integral image, `:633-686` Sauvola local mean/std threshold, `:706-772` color replacement/binarization;
  - Pixel OCR: `Source/simba.pixelocr.pas:1-10` fixed-font assumptions, `:25-39` glyph point/shadow/background data, `:89-101` RGB similarity and shadow heuristic, `:126-241` named/shadow comparison, `:257-313` greedy left-to-right recognition, `:333-405` glyph loading from bitmap files, `:407-445` text→TPA glyph synthesis.
- **Principle:** Filters are simple, deterministic pixel operations implemented over raw byte/color arrays. Thresholding uses global histogram statistics (Otsu) or local moment estimates (adaptive mean/Sauvola via integral images). Pixel OCR does not train a classifier: it stores sparse foreground and background/shadow pixel masks per glyph, compares every template against the current crop using a first-pixel color reference, rejects background collisions, and selects the glyph with the most hits. It is optimized for blocky, non-antialiased, fixed-size game fonts.
- **Dependencies/assumptions:** OCR assumes the exact font bitmap, fixed spacing, uniform text color (or a consistent shadow), no scaling/rotation, and no anti-aliasing. `MaxWalk`, `MaxLen`, and `Whitelist` bound search; background errors are capped at roughly 50% of background points. Sauvola uses local mean/variance windows and `C` parameter (`:633-686`). Otsu assumes a bimodal-ish histogram; Sobel operates on grayscale.
- **Workbench application:** [I] Otsu/adaptive/Sauvola are candidates for preprocessing small UI text strips before OCR, especially under varying client lighting. Sparse glyph-mask matching is attractive for tiny fixed-font labels where deep OCR is overkill, but the workbench should keep confidence semantics explicit. The Sobel and Gaussian implementations provide reference formulas for parity tests against OpenCV.
- **Limits/validation:** [V] Pixel OCR source itself labels the method "simple crude" and fixed-font. `Tests/finder_color.simba` exercises color finders, not OCR; OCR has no dedicated unit tests visible. Proposed E6/E9: measure OCR character/edit accuracy on the existing UpText atlas and synthetic anti-aliased/scaled/noisy text; compare thresholding methods with mask IoU on local fixtures and never tune on the held-out set.

### F06 — SRL-T uses self-contained include guards, record extension, and mutable global service records

- **Evidence/source:** [V] SRL-T v0.1.3, `main.simba:1-120` (startup asset check, `TSRL.Setup`, include guards, global `SRL`); `utils/base.simba:5-20` (`TSRLBaseRecord` with `Name`, `DisableDebugging`, `DebugLn`, `Fatal`); `utils/math/color.simba:53-72` (save/restore global tolerance speed and modifiers around color search); `main/map/map.simba`/`main/walker/walker.simba` (record fields for caches, similarity, bounds); `main/debug.simba:7-264` (overloaded debug overlays and graph plotting).
- **Principle:** Every `.simba` include is guarded and can be compiled standalone by including `SRL-T/main.simba`; library components are Pascal `record` types extended with methods/`override`, with a few mutable global variables (`SRL`, `Options`, `Minimap`, `MainScreen`, `Map`, `Walker`). `TSRL.Setup` is a virtual-ish initialization hook for derived records. Legacy color helpers preserve global Simba tolerance state by saving CTS/multipliers before calling the runtime and restoring them in a `finally`-style sequence.
- **Dependencies/assumptions:** Relies on Simba 1.4/Lape legacy APIs (`SetColorToleranceSpeed`, `FindColorsTolerance`, `TMufasaBitmap`), bundled native plugins, and writable `Data/Assets` + `Data/Cache` directories (`main.simba:22-24`, `:48-50`). Assumes single-threaded script ownership of global tolerance state except where saved/restored.
- **Workbench application:** [I] Include guards and small focused modules are good library hygiene. The save/restore pattern is a warning for our own experiments: avoid global OpenCV/color-settings mutation; prefer explicit parameter objects or context managers. The overloaded `Debug`/`PlotGraph` ideas align with offline visual diagnostics and metric plots.
- **Limits/validation:** [V] Static only; no runtime tests. Global singletons make parallel experimental runs harder to isolate. Proposed E0/E1: ensure every experiment creates its own parameter object and records settings per run rather than relying on process-wide state.

### F07 — WaspLib v2 is a self-contained rewrite with first-class read-only capability flags

- **Evidence/source:** [D] WaspLib v2 2026.10.20-7ad045c, `main.simba:1-60` (tribute/inspired-by statement, compiler directives), `main/fakeinput.simba:15-30` (`WL_DISABLE_FAKE_INPUT`, `WL_READ_ONLY`, `WL_TEST` implications), `main/interfaces/setup.simba:150-260` (setup skips input for read-only/test and configures interfaces), `tools/agents/probe.simba:1-25` (read-only probe prelude), `tools/agents/act.simba` (input-capable action prelude); `AGENTS.md:1-120` (agent workflow rules).
- **Principle:** WaspLib v2 drops the SRL-T dependency and owns its client/interface/projection/walker/finder stack. It treats input capability as an explicit build-time capability: defining `WL_READ_ONLY` disables fake input, and `WL_TEST` implies read-only; setup skips input-adjacent changes when read-only. Diagnostics are split into a read-only `probe` prelude and a separate `act` prelude, with documentation stating probes must not send input and must not ask/write/print credentials.
- **Dependencies/assumptions:** Simba 2.0; external Wasp plugins (`libtpaex`, `libremoteinput`, `waspinput`, etc., loaded by `{$loadlib}`); cache-reader/assets submodules not included in the archive; platform branches appear in client detection/fake-input code and the release workflow, though the active test matrix is Windows and Linux x64 (`main/client.simba:66-93`, `.github/workflows/release.yml:80-105`).
- **Workbench application:** [I] This is the closest upstream precedent for our workbench’s safety posture: default read-only code paths, separate diagnostics from actions, explicit capability flags, and screenshot saving (`SaveAnonymousScreenshot` redacts display name/XP bar, `main/interfaces/setup.simba:106-126`). Our environment already defaults input to dry-run and arming; this reinforces adding a single read-only capability object to future backend services instead of scattered booleans.
- **Limits/validation:** [V] Static only; not compiled or run. The read-only flag is a compile-time library concern, not a runtime security boundary; plugins and external tools remain separate attack surfaces. Proposed E0: add an assertion that every experimental module imports no input module (static import check) and that every generated artifact records `read_only=true`.

### F08 — Legacy WaspScripts show the cost of procedural scripts with inline global state and fixed waits

- **Evidence/source:** [V] WaspScripts legacy `legacy-waspscripts-v1` (archive commit `2a035fb`):
  - `BankStandingV2.simba:32-147` — per-script progress printer, login/break setup omitted or duplicated, `init` loop with fixed `Sleep(3000)`, `Sleep(10000)`, inline item settings, `TerminateScript` on count condition;
  - `Combat/MobSlayer.simba:53-67, 181-246, 338-430` — global `isAttacking`, timers, XP fail-safe, area/player checks, large `init()`; contains inline account/profile variables (values omitted);
  - `Mining/HotMining.simba:44-48, 179-192, 223-290` — hard-coded global map points and `TRSObject` creation with `Finder.ColorClusters`; repeated fixed sleeps and compass resets;
  - `Combat/gemstoneDebug.simba`, `Farming/titheDebug.simba`, `Mining/motherdebug.simba` — debug scripts that loop `Map.Position()`, print coordinates, and draw targets with `ShowOnTarget`.
- **Principle:** The legacy scripts are procedural single-purpose automations. Each script owns its configuration, global variables, setup functions, reporting, and loop in one file. There is little reuse across scripts and no explicit state machine or test fixture. Hard-coded global coordinates, fixed sleeps, and UI text/color checks make behavior brittle and behavioral evidence hard to isolate. Debugging is largely "run a debug script and watch the overlay."
- **Dependencies/assumptions:** Old WaspLib/SRL-T API, map chunk data, gameplay state, external assets. The scripts also contain antiban and live interaction logic; these are explicitly out of scope for transfer.
- **Workbench application:** [I] Keep the legacy files read-only and use them only as negative/contrast examples: do not carry forward procedural globals, fixed sleeps, plaintext credentials, or gameplay-coupled heuristics. The one useful pattern is the tiny debug harness: print `Map.Position()` and overlay a target while iterating, which maps to our offline visualization and metrics log.
- **Limits/validation:** [V] Static only. No tests or manifests exist in the snapshot. Proposed E0: define fixture manifests and schema-versioned experiment logs so each experiment is reproducible without a live client.

### F09 — WaspLib v2’s ColorFinder composes color clusters, morphological filtering, clustering, shape filters, and zoom-normalized sizes

- **Evidence/source:** [V] WaspLib v2 `main/interfaces/mainscreen/finders/colorfinder.simba:89-268` (`TColorFinderTransformer`, `Normalize`, `Process`), `:271-342` (`TColorFinder`, `_FindHelper`, `Find`), `:344-473` (area/polygon variants); `main/projection/projection.simba:767-809` (`MainScreen.NormalizeDistance`).
- **Principle:** Rather than returning raw color matches, a finder can be a small pipeline:
  1. search one or more `TColorTolerance` colors;
  2. for a **color cluster**, find primary and secondary color point sets and keep primary points within a normalized distance of secondary points (`colorfinder.simba:293-310`);
  3. apply morphological `Grow` then `Erode` to point sets (`:224-229`);
  4. group points by a `Distance` radius (`tpa.Cluster(Self.Distance)`, `:233-236`);
  5. filter clusters by minimum-area-rectangle long/short side ranges (`:241-267`);
  6. sort by size/weight and return bounding clusters.
  Size, distance, grow/erode, and side filters are specified at a 50%-zoom reference and normalized to current zoom via `MainScreen.NormalizeDistance`, which itself uses the `MM2MS` projection and a normalizer (`projection.simba:797-809`).
- **Dependencies/assumptions:** Simba 2.0 point-array operations (`Grow`, `Erode`, `Cluster`, `PointsNearby`, `MinAreaRect`) and the projection/zoom state; normalized distances assume the current mainscreen bounds and zoom are known and valid. The pipeline assumes color clusters are spatially meaningful local evidence, which fails for repeated textures without shape/context gates.
- **Workbench application:** [I] This is a direct blueprint for an offline CV pipeline block in the workbench: color threshold → proximity/co-occurrence pair (for example, metal + brown or text + shadow) → morphological open/close → connected-component clustering → geometry/shape filters → confidence/ranking. It also suggests storing design parameters in reference units and scaling at runtime rather than hard-coding per-resolution pixel sizes.
- **Limits/validation:** [V] Static only. `TColorFinder` contains no visible tests; the point-array operations are implemented in Simba and were not executed. Proposed E2: ablate each stage on local fixtures and synthetic masks; measure IoU, component count stability, and latency; test zoom-normalization error at boundary sizes and degenerate clusters.

### F10 — Item matching combines border alignment, cleanup filters, and two generations of candidate keys

- **Evidence/source:**
  - [V] SRL-T v0.1.3 `main/finders/itemfinder/itemfinder.simba:25-80` (asset zip + SHA-1 cache path + database), `:91-111` (32-bit FNV-1a-like hash over non-transparent pixel colors: basis `$811C9DC5`, prime `$1000193`, skipping `$0`), `:297-354` (extract/load sprites, remove shadow color, deduplicate equal images), `:356-426` (`CompareItems`: align borders, compare border points ignoring top stack rows, copy template, clear stack/shadow/border colors, `TM_CCORR_NORMED`), `:428-490` (`FindAll` over slot boxes); `main/finders/itemfinder/hash-generator.simba` (asset preprocessing and collision accounting).
  - [V] WaspLib v2 `utils/imagecompare.simba:26-110` (pluggable `Align`/`Clean`/`Filter` hooks; `Compare` delegates to `TImage.Compare`; `FindMatch` uses masked `TM_CCOEFF_NORMED`), `main/finders/itemfinder.simba:35-102` (border alignment, border-point filtering), `:145-172` (database/cache setup), `:296-305` and `:457-497` (asset images + `GetHash` using cache sprite CRC/mask points); `utils/database.simba:1-120` (lazy inverse indexes).
- **Principle:** Game sprites have invariant structure (border pixels, stack text mask, shadow color) that can be normalized before comparison. Old SRL-T uses a fast uint32 hash for candidate image grouping, then a border-aligned color-cleaned normalized cross-correlation. Modern WaspLib moves alignment/cleanup into callbacks on a generic `TImageCompareUtils`, uses Simba 2.0 `TImage.Compare` (zero-mean normalized correlation) as the similarity core, and derives candidate keys from cache sprite CRC and sprite mask points. Both separate **candidate retrieval** (hash/CRC/database) from **verification** (aligned cleaned compare).
- **Dependencies/assumptions:** Exact sprite assets, item borders, shadow/stack colors, fixed slot dimensions, client-specific color constants (`ITEM_BORDER`, `ITEM_SHADOW`; see `utils/item.simba:52-100`). Hash/CRC methods assume removal of background/stack cues and consistent rendering; 32-bit hash has collision risk and should not be the sole acceptance test. `TImageCompareUtils.Compare` has a subtle API contract: declaration uses `out similarity` (`imagecompare.simba:39`) but callers initialize it with a threshold and the function compares `match >= similarity` then overwrites it (`:61-66`; call site `itemfinder.simba:300-301`). This behaves like in/out threshold state despite the `out` spelling and should be treated as an interface pitfall when porting.
- **Workbench application:** [I] The two-stage design (cheap key/candidate index → costly alignment + masked correlation) is directly applicable to our asset library if it grows beyond 13 references. The border/stack-mask normalization is a clean example of using domain invariants to remove nuisance pixels before similarity scoring. Our frozen v0.5 score is already masked ZNCC; this finding suggests adding an optional alignment stage as a new experiment, not modifying the frozen recognizer.
- **Limits/validation:** [V] Static only; item assets/cache-reader submodule unavailable. Hash collision behavior of SRL-T’s image hash can be estimated offline on a sprite/decal dataset. Proposed E4: compare exact hash, border-aligned masked ZNCC, and generic masked `matchTemplate` under translation, small scale, brightness shifts, stack-number overlays, and occlusions; report top-1 accuracy and false-positive rate at fixed thresholds.

### F11 — OCR robustness comes from glyph-confusion normalization, not only pixel matching

- **Evidence/source:** [V] WaspLib v2 `utils/ocr.simba:26-165` (`TPixelFont.SameGlyph`, `SameText`, `ReplaceAlignedGlyphs`, `NormalizeGlyphs`), `:189-315` (`TOCR` wrappers: `Recognize`, `RecognizeStatic`, `RecognizeLines`, `RecognizeShadow`, `RecognizeNumber`, `Locate`), `main/interfaces/setup.simba:221-230` (sets UpText OCR tolerance 25, shadow tolerance 65, whitelist); [V] Simba 2000 `Source/simba.pixelocr.pas` (see F05); [V] SRL-T `main/ocr/ocr.simba:1-46` loads external `libsimpleocr` plugin and font archive.
- **Principle:** Fixed-font OCR has systematic confusions because distinct characters share identical or near-identical pixel masks (for example `O`/`0`, `I`/`l`/`1`). WaspLib normalizes text against a known character set by comparing glyph similarity rather than Unicode identity, and can force replacements where glyphs are identical. OCR wrappers also convert color-defined text into binary images before recognition, and the shadow variant uses shadow pixel positions to recover the adjacent text color. SRL-T instead delegates to a native `libsimpleocr` plugin with preloaded `TFontSet` assets.
- **Dependencies/assumptions:** Exact font bitmaps, stable text color/shadow, fixed glyph spacing, no anti-aliasing or scaling; `SameGlyph` depends on a precomputed glyph similarity matrix; whitelists restrict valid symbols; `RecognizeShadow` assumes shadow pixels are consistently offset by one pixel.
- **Workbench application:** [I] Our UpText OCR prototype already stores an atlas and requires every glyph to pass correlation/margin checks. Adding a confusion-set layer (only when constrained by a known grammar/whitelist) could reduce systematic `I/l/1` errors without retraining. Keep confidence separate from normalization; do not silently rewrite arbitrary text.
- **Limits/validation:** [V] Static only. SRL-T plugin behavior unavailable; WaspLib docs show examples but no tests. Proposed E6: evaluate on `backend/app/uptext_atlas.npz` plus synthetic fonts/anti-aliased/scaled/noisy variants; measure character error rate, confusion matrix, and false normalization rate; compare confidence calibration before/after.

### F12 — Map localization uses coarse-to-fine normalized template matching plus explicit local/global coordinate spaces

- **Evidence/source:** [V] SRL-T v0.1.3 `main/map/map.simba:97-120` (cache setup from downscaled map + minimap sample), `:425-473` (`ScaledSearch`), `:478-524` (`FullSearch`: crop local slice, downsample, mask-center template, `TM_CCOEFF_NORMED`), `:526-...` (`Position` chooses best candidate and tracks similarity); `main/map/maploader.simba:1532-1640` (`LocalIndex`, `GlobalIndex`, `GetGlobal`, `GetLocal`); `main/walker/walker.simba:389-471` (analogous walker search). WaspLib v2 `main/position/map/map.simba:246-317` (`ScaledSearch` with cached `MatchTemplateCache`, NMS fill of 5×5 windows, region filters), `:334-397` (`Position`: clean/rotate minimap, top candidate full searches, choose best similarity, map local→global, optional normalization), `main/position/imagemap.simba:99-209` (simple image-map coarse/fine search with 40/80 px windows), `main/position/map/maploader.simba:135-250` (explicit local/global coordinate transforms).
- **Principle:** Large-map position recovery is treated as a coarse-to-fine search: downsample map+query, run normalized correlation once on the downscaled grid, take top-K peaks with non-maximum suppression, optionally apply region masks/filters, then refine each candidate in a small local crop at native/half resolution and accept the best score. Coordinates are explicitly projected between a compact **local** joined map and original **global** map space, with region offsets preserved. Cache objects reuse FFTs of row slices for repeated downscaled searches.
- **Dependencies/assumptions:** Static map images/chunks, known downscale factor, query sample radius and border padding, minimap orientation normalization, filter polygons (exclude UI/out-of-bounds), and an approximate similarity threshold. Repeated/uniform textures can create ambiguous global peaks; coarse search needs enough surrounding context. Map data is external (`assets`/cache submodule) and absent from the zip.
- **Workbench application:** [I] The pattern is general for offline localization: search a small template in a large canvas with downscaled top-K proposal + local refinement; record the similarity map as a diagnostic artifact. The explicit local/global coordinate transform layer is a strong model for our image/ROI/client/desktop coordinate modules: name each space, document conversion formulas, and test inverse round-trips.
- **Limits/validation:** [V] Static only; maps and cache-reader not available. Proposed E5/E7: benchmark coarse-to-fine vs exhaustive search on synthetic and local map-like images across repeated textures, noise, rotation, and scale; assert local/global coordinate round-trip error and filter behavior at region borders. WaspLib’s `WL_DEBUG_MAP` overlay (`main/position/map/map.simba` debug blocks) is a useful visual diagnostic precedent.

### F13 — Projection code preserves multiple mathematical models and makes zoom/rotation/inverse transforms explicit

- **Evidence/source:** [V] SRL-T v0.1.3 `main/mm2ms.simba:47-78, 129-247` (center/orientation preprocessing, `MM2MS.Run`, rectangle expansion), `main/mm2ms_projector.simba:26-88` (fixed vs resizable constants, `LookAtRH`, `PerspectiveFovRH`, `RotationYawPitchRoll`, scale mapping, zoom table, `Transform`); WaspLib v2 `main/projection/mm2ms.simba:64-130` (record, zoom/eye tables), `:133-229` (manual inverse view/projection matrices), `:231-305` (`Setup`, `UpdateViewMatrix`, `Update`), `:307-338` (minimap offset + final screen transform), `:341-387` (reverse unprojection via near/far NDC points), `main/projection/camera.simba:20-34` (fixed-point sine/cosine tables, pitch bounds), `:36-91` (setup constants per fixed/resizable modes), `:109-167` (`Update`, yaw/pitch inverse transform using `Sar` fixed-point arithmetic, viewport offset), `main/projection/projection.simba:71-127` (projector abstraction `CAMERA`/`MM2MS`), `:743-809` (main→minimap point and normalized distance), `:421-445` (`ZoomQuad` cached per zoom).
- **Principle:** Two complementary models are maintained: a perspective-matrix projector (`MM2MS`, with explicit world/view/projection matrices, cached inverse matrices, and ray/NDC unprojection) and a fixed-point camera model (`RSCamera`) that mirrors the game client's integer trig/yaw/pitch math. Both parameterize viewport bounds, client mode, zoom scale, and rotation; zoom-dependent distances and mainscreen↔minimap mappings are normalized through the projection rather than hard-coded. `RSCamera` comments explicitly distinguish accuracy for minimap→mainscreen versus `MM2MS` for the reverse.
- **Dependencies/assumptions:** Client mode/bounds, current zoom level, minimap center/compass angle, fixed reference dimensions (765×503, 513/335 scale constants), integer fixed-point trig assumptions (`Sar` shifts by 16), and known pitch ranges. `RSCamera` assumes exact client camera constants; `MM2MS` uses per-zoom empirical eye/scale tables. Both require UI-derived state and are coupled to game rendering.
- **Workbench application:** [I] Even without a game camera, the API design is transferable: a projection service with explicit `world→screen` and `screen→world` operations, cached matrices/zoom quads, and scale-normalized design units. Our coordinate layer can adopt the same “named space + forward/inverse + reference-size normalization” structure for image/ROI/client/desktop transforms.
- **Limits/validation:** [V] Static only; no matrices or tables were executed. Fixed-point rounding, off-by-one centering, and behavior at z=0/horizon are unverified. Proposed E7: implement an independent synthetic camera model in Python/OpenCV and compare matrix vs fixed-point formulations on a 3D lattice; test inverse round-trip, zoom scaling, aspect-ratio changes, pitch limits, and degenerate depth.

### F14 — Testing and diagnostics vary sharply across generations; the strongest patterns are numeric regression, cache parity, compile matrices, and visual replay

- **Evidence/source:**
  - [V] Simba 2000: `Tests/RunTests/tester.simba` discovers `Tests/*.simba`, runs each script via `RunSimbaScript`, reports pass/fail counts; 46 `.simba` test scripts exist. `Tests/finder_color.simba` asserts fixed count results for seven color spaces with 1% pixel tolerance; `Tests/matchtemplatemask.simba` asserts cached vs uncached match matrices against expected min/max within 0.05; `Tests/finder_dtm.simba` and `Tests/finder_bitmap.simba` check exact/limit outputs. `Tests/finder_bitmap.simba:56-77` contains a `Halt;` at line 62 before later tolerance assertions, so those later checks are statically unreachable in that file.
  - [V] WaspLib v2: `.github/workflows/release.yml` lists tests from `tests/*.simba` and runs each across Windows Win32/Win64 and Linux x64 matrices (`release.yml:80-105`); macOS job branches exist but the macOS matrix entries are commented out. `tests/000.simba` is a compile/smoke test under `WL_TEST`; `tools/run_tests.simba` is a local runner. `utils/logger.simba` provides timestamped file logging with log rotation/deduplication; `main/listeners/` runs periodic checks in a thread and warns when listeners exceed interval; `main/recorder/` and `tools/framerecorder.simba` capture frame sequences/video; `main/position/map/mapdebugger.simba` renders map/graph/filter diagnostics interactively; `main/interfaces/setup.simba:106-126` redacts account identifiers in anonymous screenshots.
  - [V] SRL-T v0.1.3: `.github/workflows/compile.yml` only compiles `osr.simba` with Simba 1400; no runtime tests found. `main/debug.simba` offers overloaded target overlays and `PlotGraph`; `docs/docgen/` generates docs from comments.
  - [V] WaspLib v1: compile-only workflow (`WaspLib-master/.github/workflows/compile.yml:1-20`) and docs workflow; no runtime tests found.
  - [V] Legacy WaspScripts: no tests; only ad-hoc debug scripts (`Combat/gemstoneDebug.simba`, `Farming/titheDebug.simba`, `Mining/motherdebug.simba`) that print positions/overlays.
- **Principle:** The most reusable quality patterns are: (a) small deterministic assertions with explicit numeric tolerances, (b) parity tests between optimized/cached and simple paths, (c) compile/run matrices across platforms, (d) structured logging with timing/performance warnings, and (e) visual artifacts for human review. Coverage is uneven: even a mature runtime test suite can contain unreachable assertions, and library wrappers may have only compile coverage.
- **Dependencies/assumptions:** Tests assume Simba runtime, asset fixtures, and stable image literals; CI matrices depend on downloading Simba builds and external plugins/assets. Upstream tests were not executed here.
- **Workbench application:** [I] Mirror Simba’s cache-parity and fixed-count/round-trip test style in Python experiments: test scalar color metrics, cached vs uncached template matching, and every coordinate transform against explicit tolerances. Adopt structured JSONL experiment logs (already present in the workbench) and redacted screenshot artifacts; add a visual diff/overlay for failures. Avoid `Halt`-style early exits that silently skip later assertions.
- **Limits/validation:** [V] Static inspection only. Exact test coverage and pass state are unknown. Proposed E0: add a test-lint that asserts every test file reaches all declared assertions (for example, no unconditional early return/halt before checks).

### F15 — State management, persistence, and agent guidance emphasize explicit ownership but carry legacy global risks

- **Evidence/source:** [V] SRL-T `utils/math/color.simba:53-72` (save/restore global tolerance state), `main/basescript` equivalent in WaspLib v1 `main/basescript.simba:25-250` (script counters, timers, actions/profit, report throttling), `utils/base.simba:5-20`; WaspLib v2 `utils/config.simba:18-72` (JSON config record), `utils/database.simba:1-240` (columnar files + lazy hash indexes + versioned cache dirs), `utils/profiles.simba` (profile array/update rules; credential-bearing and out of scope), `utils/assets.simba` (HTTP asset manifest/hash sync; external network), `utils/logger.simba:37-109` (log rotation), `utils/ocr.simba`; SRL-T `main/finders/itemfinder/itemfinder.simba:44-80` (SHA-1 of asset zip determines cache dir); WaspLib v2 `AGENTS.md:1-120` (explicit compile/run/probe/action rules, credential prohibition, API lookup by grep, code style) and `.simbapackage` manifests; Simba `DocGen/source/tutorials/*.rst`, `Source` XML docs/comments; SRL-T/WaspLib v1 inline `(* ... *)` docs processed by `docs/docgen/docgen.py` (extracts comments, builds Sphinx/MyST markdown/RST).
- **Principle:** Persistent state is partitioned by filename/version/hash: logs rotate by count/age, database columns can build lazy inverse indexes, asset zips are content-addressed by hash, and config is explicit JSON/INI. Documentation lives near code and is generated into Sphinx sites. Agent rules are executable process constraints (read-only probes, no credential access, compile/run commands, style).
- **Dependencies/assumptions:** Writable Simba data directories, external asset/HTTP services, and credentials for live login in upstream (not used here). Legacy scripts rely on global mutable state and inline profile fields; WaspLib v2 improves modularity but still uses process-wide singletons (`Target`, `Client`, `Options`, `Map`, etc.) and remote asset updates.
- **Workbench application:** [I] Keep content-addressed/versioned experiment artifacts and append-only JSONL logs; avoid global mutable configuration; keep local-only defaults and no automatic persistence of private captures. Our `AGENTS.md` and skill references are already aligned with WaspLib’s agent-rule philosophy; adding a short “upstream study conventions” section is optional, not required. Explicitly do not transfer profile/login, credential storage, asset auto-download, or antiban/input code.
- **Limits/validation:** [V] Static only. Some docs are stale or dependent on missing submodules; `AGENTS.md` rules are instructions, not enforced by the compiler. Proposed E0: encode experiment provenance (git revision, input hashes, parameters, seed, output hash) and test that no input/credential module is imported by offline experiments.

---

## 3. Transferable lessons for the Python/OpenCV workbench

1. **Keep pure vision kernels separate from capture/state/API.** Simba’s finder kernels, SRL-T/WaspLib’s record components, and our backend contract all benefit from a single frame abstraction and narrow return types.
2. **Treat color distance as a parameterized metric, not a single threshold recipe.** Normalize distances to a common scale, make channel weighting explicit, and gate hue by saturation/chroma. Validate conversions against OpenCV’s HSV ranges.
3. **Use cheap proposals and expensive verification.** Two-stage item matching and coarse-to-fine map search both reduce cost: hash/CRC/color proposal first, aligned masked correlation second; downsampled template search first, local native-resolution verification second.
4. **Model morphological and geometric post-processing explicitly.** Color masks benefit from proximity/co-occurrence pairs, grow/erode, cluster radius, and shape/size gates. Store design sizes in reference coordinates and normalize them rather than hard-coding pixels.
5. **Make numerical edge cases first-class.** Constant patches, zero-variance templates, ties, alpha masks, floor/round behavior, cache parity, and boundary pixels are where implementations diverge. Add explicit epsilon/NaN policy and parity tests.
6. **Keep capability flags and diagnostics read-only by default.** WaspLib’s `WL_READ_ONLY`/probe split aligns with our dry-run/arming model. Prefer a single `ReadOnly`/capability object over scattered conditionals, and keep offline experiments import-isolated from input code.
7. **Use redacted visual diagnostics and structured logs.** Overlays and similarity heatmaps are invaluable, but screenshots must redact names/private fields and remain local. Cache/algorithm diagnostics should emit machine-readable metrics alongside images.
8. **Do not transfer gameplay-coupled or risky patterns.** Exclude antiban behavior, fake-input/injection code, account credential management, RuneLite profile modification/process termination, and hard-coded game-state heuristics from the workbench. Those are documented here only to explain upstream architecture and boundaries.
9. **Be precise about license boundaries.** Simba, SRL-T, WaspLib v1/v2 are GPLv3 (with Apache-2.0 notices in some Simba matching/FFT units); legacy WaspScripts has no license file in the supplied snapshot. Reuse mathematical ideas with clean-room Python implementations; do not copy code, assets, or plugins without checking license obligations and attribution.

---

## 4. Prioritized list of offline computer vision experiments

### Cross-cutting prerequisites (P0)

- **E0 — Experiment harness and provenance ledger.** Use only local fixtures, existing screenshots in the repository, and synthetic images derived locally. Each run records git revision, input file SHA-256, transform parameters, random seed, code/parameter version, and JSONL metrics. Keep validation/reference and held-out sets separated; never tune on `experiments/heldout_v0.5/heldout_01.png`. Enforce that offline experiment modules do not import `input.py`, OS input libraries, network clients, or credential/profile modules. Add a static check that every assertion in a test is reachable.
- **Metrics shared by experiments:** latency (median/p95), peak memory where practical, mask IoU, box/component precision/recall at fixed IoU, argmax agreement, score error (mean/max), and stability under deterministic perturbations. Prefer effect sizes with confidence intervals over single-run numbers.

### P0 — Do first (high leverage, low risk)

#### E1 — Color-space distance and tolerance transfer

- **Inspiration:** Simba `simba.colormath_distance.pas` (weighted normalized 0–100 distances, hue gating), `simba.finder_color.pas`; the workbench HSV/contour analyzer.
- **Question:** Do LAB/DeltaE/weighted RGB metrics produce more stable masks than HSV thresholds under client-like lighting and color shifts, and can tolerances transfer across screenshots?
- **Protocol:** Use reference fixture crops plus synthetic brightness/contrast/gamma/slight hue/saturation shifts (seeded, no held-out). Compare RGB, HSV, LAB, LCH, and approximate DeltaE with equal and tuned channel weights; compute pairwise distance matrices, mask IoU vs a hand-labelled color region, false-positive/negative counts, and threshold sensitivity curves.
- **Decision output:** Recommend whether to add a normalized color-distance diagnostic beside existing HSV bounds; document which metric is most stable and its failure modes.
- **Guardrails:** No changes to frozen recognition; all synthetic transforms reproducible; no tuning against held-out data.

#### E2 — Color-mask post-processing ablation

- **Inspiration:** WaspLib v2 `TColorFinder`/`TColorFinderTransformer` (color clusters, grow/erode, cluster distance, min-area-rect side filters, zoom normalization).
- **Question:** Which post-processing stages improve component precision/recall and stability on local fixtures and synthetic masks?
- **Protocol:** Generate masks from E1 labels, then ablate: raw points → proximity pair (primary/secondary) → grow only → grow+erode → clustering distance → shape/size filter. Evaluate on local fixture images and synthetic scenes with repeated textures, overlapping components, and scale changes.
- **Decision output:** A minimal default pipeline and parameter table expressed in reference pixels; reject stages that add latency without measurable benefit.
- **Guardrails:** Keep “connected color region” distinct from semantic detection; inspect overlays locally and do not persist private captures.

#### E3 — Masked template matching, cache parity, and degenerate-input stress

- **Inspiration:** Simba `matchtemplate_ccoeff`, `matchtemplate_sqdiff`, `finder_image`, and `TImage.Compare`; WaspLib `imagecompare`/`itemfinder`.
- **Question:** Which OpenCV template-matching formulation best reproduces masked normalized correlation, and where do cached/approximate paths diverge?
- **Protocol:** On synthetic images plus local crops, compare OpenCV `TM_CCOEFF_NORMED`, `TM_CCORR_NORMED`, `TM_SQDIFF_NORMED`, and a Python masked zero-mean implementation across translations, brightness/contrast changes, alpha masks, and repeated patterns. Test constant-color/flat templates, zero-variance windows, ties, tiny templates, and cache reuse across multiple templates (reuse source FFTs where possible). Measure score error, argmax agreement, and latency.
- **Decision output:** A reference implementation and tolerance bounds for parity tests; explicit behavior for undefined normalization (return 0/1/NaN policy).
- **Guardrails:** Do not modify frozen v0.5 similarity; experiment lives under `experiments/` with generated outputs ignored.

#### E4 — Image-similarity ladder for asset/item matching

- **Inspiration:** SRL-T FNV-1a-like image hash + border-aligned `TM_CCORR_NORMED`; WaspLib v2 cache CRC + `TImage.Compare` (zero-mean normalized RGB correlation) + align/clean/filter hooks.
- **Question:** How much accuracy is gained by candidate hashing plus alignment/cleanup over direct masked correlation, and how collision-prone is a 32-bit image hash?
- **Protocol:** Build a small local dataset from existing goblin assets/crops and synthetic decoys (brightness, shift, small scale, overlay patches). Evaluate exact match, 32-bit hash candidate retrieval (precision/recall/collision rate), tolerance-based template matching, and masked ZNCC with/without alignment/cleanup. Include a hold-out split by source capture, not random crops from the same image.
- **Decision output:** Guidance for asset-library indexing and whether an alignment stage is worth adding to future (non-frozen) pipelines.
- **Guardrails:** No upstream sprites/assets copied; no live capture; no held-out tuning.

### P1 — Next (strong value, more implementation/validation work)

#### E5 — Coarse-to-fine static image localization

- **Inspiration:** SRL-T `TMap.ScaledSearch`/`FullSearch`; WaspLib `TMap`/`TImageMap` with top-K NMS and local refinement.
- **Question:** What speed/accuracy trade-off does downscaled top-K proposal plus local refinement give versus exhaustive search on large canvases with repeated textures and partial occlusion?
- **Protocol:** Assemble synthetic or local non-private map-like canvases from screenshots/patterns; extract query patches at known offsets/scales/rotations. Compare exhaustive `matchTemplate`, coarse search at 1/2–1/8 scale with top-K non-max suppression, local refinement at 1/2 and 1/1 scale, and filter masks. Report top-1 recall, localization error (px), candidate recall@K, and latency.
- **Decision output:** Recommended coarse scale, K, NMS radius, and minimum similarity for offline template search tools.
- **Guardrails:** Test on images without private content; no game map assets unless license/provenance are clear.

#### E6 — Fixed-font glyph OCR with alias normalization and shadow scoring

- **Inspiration:** Simba `simba.pixelocr.pas`; WaspLib v2 `utils/ocr.simba` (`SameGlyph`, `NormalizeGlyphs`, `RecognizeShadow`); existing `uptext_atlas.npz`.
- **Question:** Can a sparse glyph-mask matcher plus constrained glyph-confusion normalization match or exceed the current UpText prototype, and how does it degrade under anti-aliasing, blur, scale, and noise?
- **Protocol:** Split existing atlas samples by source screenshot; construct synthetic perturbations (1-px shifts, blur, contrast, scale, added background noise, simulated shadow offset). Compare sparse-mask matching, normalized correlation, and the current atlas pipeline. Measure exact-string accuracy, character error rate, confusion matrix, confidence calibration, and false-normalization rate when applying alias rules.
- **Decision output:** Whether to keep the specialized atlas, add alias constraints for whitelisted grammars, or prefer a learned OCR path.
- **Guardrails:** Never silently rewrite arbitrary text; evaluate normalization only under explicit whitelist/grammar; do not tune on held-out capture.

#### E7 — Projection, coordinate-transform, and reference-unit invariants

- **Inspiration:** SRL-T `mm2ms`/`mm2ms_projector`; WaspLib `MM2MS`, `RSCamera`, `ZoomQuad`, `NormalizeDistance`, map local/global transforms; workbench `coordinates.py`.
- **Question:** Can our coordinate-space transformations be specified and verified as composable forward/inverse functions independent of live window capture?
- **Protocol:** Build synthetic 3D lattices and 2D quads; implement matrix perspective projection and fixed-point-like integer trig version; test forward/inverse round-trip, zoom/scale changes, aspect-ratio and viewport offsets, boundary clipping, and minimal visual-size normalization. For 2D workbench coordinates, test image/ROI/preview/client/desktop round-trips at different DPI scales and negative-origin virtual desktops (using synthetic metadata only).
- **Decision output:** A pure geometry module/test matrix for image/ROI mapping and optional 3D camera experiments; documented rounding/center conventions.
- **Guardrails:** No real window movement or input; synthetic coordinate metadata only.

### P2 — Exploratory / lower priority

#### E8 — Temporal pixel-shift and change-score calibration

- **Inspiration:** WaspLib v1 `utils/pixelshift.simba` (`GetColorPixelShift`, `CalculatePixelShift` concept), Simba `TImage.PixelDifference`/similarity metrics.
- **Question:** How well do frame-difference metrics within a color-selected ROI distinguish real object motion/animation from camera pan, lighting flicker, and compression noise?
- **Protocol:** Use existing static images with synthetic affine shifts, brightness pulses, JPEG recompression, and composited moving patches; evaluate raw pixel difference, thresholded difference, normalized cross-correlation, and phase-correlation/global-motion compensation. Report ROC/AUC and score distributions per transform.
- **Decision output:** Whether temporal change scores add value for offline diagnostics or should remain out of scope.

#### E9 — Illumination-robust thresholding bake-off

- **Inspiration:** Simba `simba.image_filters.pas` (Otsu, adaptive mean, Sauvola, Sobel, approximate Gaussian blur), WaspLib `ReplaceColorBinary` OCR preprocessing.
- **Question:** Which binarization/preprocessing combination is most stable for small UI text and colored foreground masks under gradients, shadows, and compression?
- **Protocol:** Use local text strips/atlas samples plus synthetic illumination gradients, blur, and noise; compare global Otsu, adaptive mean, Sauvola, HSV/lab color masking, and Gaussian/box denoising. Measure IoU against clean masks, OCR character accuracy (if paired with E6), and runtime.
- **Decision output:** A default preprocessing recommendation for offline OCR/mask diagnostics, with known failure modes on low-contrast or textured backgrounds.

---

## 5. Risks, exclusions, and non-goals

- **No detection evasion:** Upstream antiban code (`main/antiban/*`), fake-input/injection plugins, randomized humanization, and game-state heuristics are not transferable to this workbench. They were inspected only to understand architecture and safety boundaries.
- **No live automation or client modification:** No upstream script or binary was run; no mouse/keyboard input, window injection, profile mutation, or client process control was performed or proposed.
- **No credential handling:** Legacy scripts and WaspLib profiles contain login/PIN fields or flows. They are excluded from the workbench. Diagnostics must redact display names and private UI regions before saving artifacts.
- **License/attribution:** Simba, SRL-T, WaspLib v1, and WaspLib v2 are GPLv3 (with Apache-2.0 notices in some Simba matching/FFT files). Legacy WaspScripts has no license file in the supplied snapshot and should be treated conservatively. This report cites upstream only for study; do not copy code, assets, fonts, or plugins into the workbench without license review and attribution.
- **External dependencies absent:** The WaspLib docs/cache-reader submodules, game assets, maps, fonts, plugins, and the online docs site were unavailable. Cache/CRC behavior and runtime performance therefore remain hypotheses.

---

## 6. Validation log

Deterministic checks performed locally without running upstream code:

- Computed SHA-256 hashes of the supplied ZIP archives (Section 1.1).
- Extracted archives to a temporary read-only study directory outside the repository; did not modify them.
- Read and cited source files at the line ranges listed in Section 2.
- Counted 46 `.simba` files under Simba `Tests/`; confirmed `Tests/RunTests/tester.simba` exists.
- Confirmed `Halt;` at `Tests/finder_bitmap.simba:62` precedes later tolerance assertions.
- Confirmed WaspLib v2 `version.simba` values (`2026`, `10`, `20`, `7ad045c`).
- Attempted `https://docs.waspscripts.com/index.html`; retrieval failed from this environment.
- Local workbench checks after adding only this report: `uv run --locked pytest -q` passed 105 tests (one non-blocking FastAPI/Starlette httpx deprecation warning); `uv run --locked ruff check backend` passed; `cd frontend && npm run build` passed.
- At study completion, only this report had been added; existing user modifications were left untouched. Phase 2 additions are documented separately in `docs/research/phase-2-learning-report.md`.
