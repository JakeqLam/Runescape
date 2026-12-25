import { useEffect, useRef, useState, type PointerEvent } from "react";
import { request } from "./api";

type Orientation = "N" | "NE" | "E" | "SE" | "S" | "SW" | "W" | "NW" | "unknown";
type ReviewStatus = "pending" | "approved" | "rejected";
type Bounds = { left: number; top: number; width: number; height: number };
type Frame = { image: string; width: number; height: number };
type Crop = { x: number; y: number; width: number; height: number };
type Parameters = { padding_px: number; iterations: number };

type WindowInfo = {
  id: string; pid: number; title: string; minimized: boolean; bounds: Bounds | null;
  is_runelite: boolean; application: string | null;
};
type WindowsResponse = {
  windows: WindowInfo[]; runelite_count: number; runelite_available: boolean;
  preselected_id: string | null;
};
type SourceMeta = {
  type: "window_capture" | "imported_image"; application: string | null;
  window_title: string | null; window_id?: string; pid?: number;
  original_filename?: string | null;
};
type ScreenshotSource = {
  image: string; width: number; height: number; screenshot: string;
  source_sha256: string; source: SourceMeta; bounds?: Bounds; elapsed_ms?: number;
};
type Segmentation = {
  method: string; parameters: Parameters; status: "succeeded" | "failed";
  failure_details: string | null; foreground_pixels: number;
  foreground_coverage_pct: number; connected_components: number;
  sharpness: { method: string; value: number }; attempts?: unknown[];
};
type Checksums = { original_sha256: string; mask_sha256: string | null; asset_sha256: string | null };
type Preview = {
  original: Frame; mask: Frame | null; asset: Frame | null;
  segmentation: Segmentation; checksums: Checksums; parameters: Parameters;
  preview_token: string; crop: Crop; source_sha256: string; elapsed_ms: number;
};
type FileSpec = { path: string; sha256: string };
type AssetEntry = {
  id: string; category: string; created_at: string;
  source: {
    type: string; application: string | null; window_title: string | null;
    screenshot: string; screenshot_sha256: string; image_width: number;
    image_height: number; crop: Crop; crop_width: number; crop_height: number;
    original_filename?: string;
  };
  visual: {
    orientation: Orientation; pose: string | null; camera_perspective: string | null;
    camera_zoom: string | null; notes: string;
  };
  segmentation: Segmentation;
  quality: { human_score: number | null; review_status: ReviewStatus };
  benchmark: { recognition_score: number | null; benchmark_id: string | null };
  files: { original: FileSpec; mask: FileSpec | null; asset: FileSpec | null };
};
type AssetsResponse = {
  categories: string[]; default_category: string; category: string;
  grabcut: Parameters; assets: AssetEntry[]; contact_sheet_url: string | null;
};

const orientations: Orientation[] = ["unknown", "N", "NE", "E", "SE", "S", "SW", "W", "NW"];
const reviewStatuses: ReviewStatus[] = ["pending", "approved", "rejected"];
const windowKey = (window: WindowInfo) => `${window.id}:${window.pid}`;
const errorText = (error: unknown) => error instanceof Error ? error.message : String(error);

function readFileDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("Unable to read selected file."));
    reader.readAsDataURL(file);
  });
}

function assetFileUrl(asset: AssetEntry, kind: "original" | "mask" | "asset") {
  return `/api/assets/${encodeURIComponent(asset.category)}/${asset.id}/files/${kind}`;
}

function AssetCard({ asset, retryParams, onChanged }: {
  asset: AssetEntry; retryParams: Parameters; onChanged: () => Promise<void>;
}) {
  const [reviewStatus, setReviewStatus] = useState<ReviewStatus>(asset.quality.review_status);
  const [humanScore, setHumanScore] = useState(
    asset.quality.human_score === null ? "" : String(asset.quality.human_score),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    setReviewStatus(asset.quality.review_status);
    setHumanScore(asset.quality.human_score === null ? "" : String(asset.quality.human_score));
  }, [asset.id, asset.quality.review_status, asset.quality.human_score]);

  async function applyReview() {
    setError("");
    let score: number | null = null;
    if (humanScore.trim() !== "") {
      const parsed = Number(humanScore);
      if (!Number.isInteger(parsed) || parsed < 0 || parsed > 100) {
        setError("Quality score must be an integer from 0 to 100.");
        return;
      }
      score = parsed;
    }
    setBusy(true);
    try {
      await request<AssetEntry>(`/assets/${encodeURIComponent(asset.category)}/${asset.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ human_score: score, review_status: reviewStatus }),
      });
      await onChanged();
    } catch (caught) {
      setError(errorText(caught));
    } finally {
      setBusy(false);
    }
  }

  async function retryMask() {
    setBusy(true);
    setError("");
    try {
      await request<AssetEntry>(`/assets/${encodeURIComponent(asset.category)}/${asset.id}/retry`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(retryParams),
      });
      await onChanged();
    } catch (caught) {
      setError(errorText(caught));
    } finally {
      setBusy(false);
    }
  }

  const seg = asset.segmentation;
  const sourceLabel = asset.source.type === "window_capture"
    ? `${asset.source.application ?? "Unknown application"}${asset.source.window_title ? ` — ${asset.source.window_title}` : ""}`
    : `Imported file ${asset.source.original_filename ?? asset.source.screenshot}`;

  return (
    <article className="gallery-card">
      <div className="panel-head">
        <div><h3>{asset.id}</h3><p>{asset.visual.orientation} · score {asset.quality.human_score ?? "—"} · {asset.quality.review_status}</p></div>
        <span className={seg.status === "succeeded" ? "dot connected" : "dot disconnected"} title={seg.status} />
      </div>
      <div className="asset-panels gallery-panels">
        <figure><figcaption>Original</figcaption><img src={assetFileUrl(asset, "original")} alt={`${asset.id} original crop`} /></figure>
        <figure>
          <figcaption>Mask</figcaption>
          {asset.files.mask ? <img src={assetFileUrl(asset, "mask")} alt={`${asset.id} binary mask`} /> : <div className="asset-missing">Unavailable</div>}
        </figure>
        <figure className="checker-panel">
          <figcaption>Transparent</figcaption>
          {asset.files.asset ? <img src={assetFileUrl(asset, "asset")} alt={`${asset.id} transparent asset`} /> : <div className="asset-missing">Unavailable</div>}
        </figure>
      </div>
      <div className="asset-meta">
        <div><strong>Source:</strong> {sourceLabel}</div>
        <div><strong>Crop:</strong> {asset.source.crop_width} × {asset.source.crop_height} at ({asset.source.crop.x}, {asset.source.crop.y})</div>
        <div><strong>Segmentation:</strong> {seg.status} · {seg.foreground_pixels} px ({seg.foreground_coverage_pct}%) · {seg.connected_components} component(s)</div>
        {seg.failure_details && <div><strong>Failure:</strong> {seg.failure_details}</div>}
        <div><strong>Sharpness:</strong> {seg.sharpness.value} ({seg.sharpness.method}) · <strong>Benchmark:</strong> {asset.benchmark.recognition_score ?? "—"}</div>
        {asset.visual.pose && <div><strong>Pose:</strong> {asset.visual.pose}</div>}
        {asset.visual.camera_perspective && <div><strong>Perspective:</strong> {asset.visual.camera_perspective}</div>}
        {asset.visual.camera_zoom && <div><strong>Zoom:</strong> {asset.visual.camera_zoom}</div>}
        {asset.visual.notes && <div><strong>Notes:</strong> {asset.visual.notes}</div>}
      </div>
      <div className="asset-actions">
        <select aria-label={`Review status for ${asset.id}`} value={reviewStatus} onChange={event => setReviewStatus(event.target.value as ReviewStatus)}>
          {reviewStatuses.map(status => <option key={status} value={status}>{status}</option>)}
        </select>
        <input aria-label={`Quality score for ${asset.id}`} type="number" min={0} max={100} step={1} placeholder="0–100" value={humanScore} onChange={event => setHumanScore(event.target.value)} />
        <button className="secondary small" disabled={busy} onClick={() => void applyReview()}>Apply review</button>
        {seg.status === "failed" && <button className="quiet small" disabled={busy} onClick={() => void retryMask()}>Retry mask</button>}
      </div>
      {error && <div className="notice error" role="alert">{error}</div>}
    </article>
  );
}

export function AssetLibrary({ close }: { close: () => void }) {
  const [categories, setCategories] = useState<string[]>(["goblin"]);
  const [category, setCategory] = useState("goblin");
  const [padding, setPadding] = useState(12);
  const [iterations, setIterations] = useState(5);
  const configLoaded = useRef(false);

  const [windows, setWindows] = useState<WindowInfo[]>([]);
  const [windowMeta, setWindowMeta] = useState<WindowsResponse | null>(null);
  const [selectedKey, setSelectedKey] = useState("");
  const [loadingWindows, setLoadingWindows] = useState(false);
  const [windowError, setWindowError] = useState("");
  const [capturing, setCapturing] = useState(false);
  const [importing, setImporting] = useState(false);
  const [captureError, setCaptureError] = useState("");

  const [source, setSource] = useState<ScreenshotSource | null>(null);
  const [crop, setCrop] = useState<Crop | null>(null);
  const [dragStart, setDragStart] = useState<[number, number] | null>(null);
  const [dragCurrent, setDragCurrent] = useState<[number, number] | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [previewBusy, setPreviewBusy] = useState(false);
  const [previewError, setPreviewError] = useState("");

  const [orientation, setOrientation] = useState<Orientation>("unknown");
  const [pose, setPose] = useState("");
  const [perspective, setPerspective] = useState("");
  const [zoom, setZoom] = useState("");
  const [notes, setNotes] = useState("");
  const [humanScore, setHumanScore] = useState("");
  const [reviewStatus, setReviewStatus] = useState<ReviewStatus>("pending");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [saveMessage, setSaveMessage] = useState("");

  const [assetsList, setAssetsList] = useState<AssetEntry[]>([]);
  const [galleryError, setGalleryError] = useState("");
  const [sheetVersion, setSheetVersion] = useState(0);
  const [hasSheet, setHasSheet] = useState(false);

  const selectedWindow = windows.find(window => windowKey(window) === selectedKey) ?? null;

  async function loadAssets(selected?: string) {
    try {
      const path = selected ? `/assets?category=${encodeURIComponent(selected)}` : "/assets";
      const data = await request<AssetsResponse>(path);
      setCategories(data.categories);
      setCategory(data.category);
      if (!configLoaded.current) {
        setPadding(data.grabcut.padding_px);
        setIterations(data.grabcut.iterations);
        configLoaded.current = true;
      }
      setAssetsList(data.assets);
      setHasSheet(data.assets.length > 0);
      setSheetVersion(version => version + 1);
      setGalleryError("");
    } catch (caught) {
      setGalleryError(errorText(caught));
    }
  }

  async function loadWindows(keepSelection = false) {
    setLoadingWindows(true);
    setWindowError("");
    try {
      const data = await request<WindowsResponse>("/assets/windows");
      setWindows(data.windows);
      setWindowMeta(data);
      setSelectedKey(previous => {
        if (keepSelection && previous && data.windows.some(window => windowKey(window) === previous)) return previous;
        if (data.preselected_id) {
          const match = data.windows.find(window => window.id === data.preselected_id);
          if (match) return windowKey(match);
        }
        return keepSelection && previous && data.windows.some(window => windowKey(window) === previous) ? previous : "";
      });
    } catch (caught) {
      setWindows([]);
      setWindowMeta(null);
      setSelectedKey("");
      setWindowError(errorText(caught));
    } finally {
      setLoadingWindows(false);
    }
  }

  useEffect(() => {
    void loadAssets();
    void loadWindows();
  }, []);

  function applySource(next: ScreenshotSource) {
    setSource(next);
    setCrop(null);
    setDragStart(null);
    setDragCurrent(null);
    setPreview(null);
    setPreviewError("");
    setSaveError("");
    setSaveMessage("");
  }

  async function captureScreenshot() {
    if (!selectedWindow) return;
    setCapturing(true);
    setCaptureError("");
    try {
      const data = await request<ScreenshotSource>("/assets/capture", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ window_id: selectedWindow.id, pid: selectedWindow.pid }),
      });
      applySource(data);
    } catch (caught) {
      setCaptureError(errorText(caught));
      void loadWindows(true);
    } finally {
      setCapturing(false);
    }
  }

  async function importFile(file: File) {
    setImporting(true);
    setCaptureError("");
    try {
      const dataUrl = await readFileDataUrl(file);
      const data = await request<ScreenshotSource>("/assets/screenshots/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename: file.name, image: dataUrl }),
      });
      applySource(data);
    } catch (caught) {
      setCaptureError(errorText(caught));
    } finally {
      setImporting(false);
    }
  }

  useEffect(() => {
    if (!source || !crop) {
      setPreview(null);
      setPreviewError("");
      setPreviewBusy(false);
      return;
    }
    const controller = new AbortController();
    setPreview(null);
    setPreviewBusy(true);
    setPreviewError("");
    const timer = setTimeout(() => {
      request<Preview>("/assets/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          screenshot: source.screenshot, crop, padding_px: padding, iterations,
        }),
        signal: controller.signal,
      })
        .then(result => {
          if (!controller.signal.aborted) {
            setPreview(result);
            setPreviewError("");
          }
        })
        .catch(caught => {
          if (!controller.signal.aborted) {
            setPreview(null);
            setPreviewError(errorText(caught));
          }
        })
        .finally(() => {
          if (!controller.signal.aborted) setPreviewBusy(false);
        });
    }, 150);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [source, crop, padding, iterations]);

  function imagePoint(event: PointerEvent<HTMLImageElement>): [number, number] {
    const bounds = event.currentTarget.getBoundingClientRect();
    const image = source!;
    return [
      Math.max(0, Math.min(image.width - 1, Math.floor((event.clientX - bounds.left) * image.width / bounds.width))),
      Math.max(0, Math.min(image.height - 1, Math.floor((event.clientY - bounds.top) * image.height / bounds.height))),
    ];
  }

  function finishDragging(event: PointerEvent<HTMLImageElement>) {
    if (!dragStart) return;
    const point = imagePoint(event);
    const x = Math.min(dragStart[0], point[0]);
    const y = Math.min(dragStart[1], point[1]);
    const width = Math.abs(dragStart[0] - point[0]) + 1;
    const height = Math.abs(dragStart[1] - point[1]) + 1;
    setCrop({ x, y, width, height });
    setDragStart(null);
    setDragCurrent(null);
  }

  const activeRect: Crop | null = dragStart && dragCurrent
    ? {
        x: Math.min(dragStart[0], dragCurrent[0]),
        y: Math.min(dragStart[1], dragCurrent[1]),
        width: Math.abs(dragStart[0] - dragCurrent[0]) + 1,
        height: Math.abs(dragStart[1] - dragCurrent[1]) + 1,
      }
    : crop;

  function changeCrop(key: keyof Crop, value: string) {
    if (!crop) return;
    const number = Number(value);
    const safe = Number.isFinite(number) ? Math.floor(number) : 0;
    setCrop({ ...crop, [key]: key === "width" || key === "height" ? Math.max(1, safe) : Math.max(0, safe) });
  }

  function changeCategory(next: string) {
    setCategory(next);
    void loadAssets(next);
  }

  async function saveAsset() {
    if (!source || !crop || !preview || previewBusy) return;
    setSaveError("");
    setSaveMessage("");
    let score: number | null = null;
    if (humanScore.trim() !== "") {
      const parsed = Number(humanScore);
      if (!Number.isInteger(parsed) || parsed < 0 || parsed > 100) {
        setSaveError("Human quality score must be an integer from 0 to 100.");
        return;
      }
      score = parsed;
    }
    setSaving(true);
    try {
      const entry = await request<AssetEntry>("/assets", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          category,
          screenshot: source.screenshot,
          source: source.source,
          crop,
          padding_px: preview.parameters.padding_px,
          iterations: preview.parameters.iterations,
          preview_token: preview.preview_token,
          visual: {
            orientation,
            pose: pose.trim() || null,
            camera_perspective: perspective.trim() || null,
            camera_zoom: zoom.trim() || null,
            notes: notes.trim(),
          },
          quality: { human_score: score, review_status: reviewStatus },
        }),
      });
      setSaveMessage(`Saved ${entry.id} under assets/${category}/. Select another ROI or capture again.`);
      setCrop(null);
      setPreview(null);
      setPose("");
      setPerspective("");
      setZoom("");
      setNotes("");
      setHumanScore("");
      setReviewStatus("pending");
      await loadAssets(category);
    } catch (caught) {
      setSaveError(errorText(caught));
    } finally {
      setSaving(false);
    }
  }

  const canSave = Boolean(source && crop && preview && !previewBusy && !saving);

  return (
    <div className="app asset-library">
      <header className="topbar">
        <div className="brand">
          <div className="mark" aria-hidden="true"><span /></div>
          <div><h1>Asset Library</h1><div className="subbrand">Offline reference collection · v0.4.1 · {category}</div></div>
        </div>
        <button className="quiet" onClick={close}>Back to capture</button>
      </header>

      <div className="asset-layout">
        <aside className="sidebar">
          <div className="section-head">Capture target</div>
          <div className="label-row"><label htmlFor="asset-window">Application window</label><button className="quiet small" onClick={() => void loadWindows(true)} disabled={loadingWindows}>{loadingWindows ? "Scanning…" : "Refresh"}</button></div>
          <select id="asset-window" value={selectedKey} onChange={event => { setSelectedKey(event.target.value); setCaptureError(""); }}>
            <option value="">Choose a window…</option>
            {windows.map(window => (
              <option key={windowKey(window)} value={windowKey(window)}>
                {window.title}{window.is_runelite ? " [RuneLite]" : ""}{window.minimized ? " (minimized)" : ""} · PID {window.pid}
              </option>
            ))}
          </select>
          {selectedWindow && (
            <div className="asset-meta">
              <div><strong>Title:</strong> {selectedWindow.title}</div>
              <div><strong>Application:</strong> {selectedWindow.application ?? "Unknown"}</div>
              <div><strong>Window size:</strong> {selectedWindow.bounds ? `${selectedWindow.bounds.width} × ${selectedWindow.bounds.height}` : "Unavailable"}</div>
              {selectedWindow.minimized && <div className="notice">Selected window is minimized. Restore it before capturing.</div>}
            </div>
          )}
          {windowError && <div className="notice error" role="alert">{windowError}</div>}
          {windowMeta && !windowMeta.runelite_available && <div className="notice">RuneLite window not found. Select another window explicitly to capture.</div>}
          {windowMeta && windowMeta.runelite_count > 1 && selectedWindow?.is_runelite !== true && <div className="notice">Multiple RuneLite windows found. Select the target window explicitly.</div>}
          <button className="primary full" disabled={!selectedWindow || capturing || Boolean(selectedWindow?.minimized)} onClick={() => void captureScreenshot()}>{capturing ? "Capturing…" : "Capture screenshot"}</button>
          <div className="notice">Capture uses visible screen pixels (MSS). Overlapping windows may contaminate the screenshot. Keep the selected window unobstructed.</div>
          {captureError && <div className="notice error" role="alert">{captureError}</div>}

          <div className="section-divider" />
          <div className="section-head">Local image import</div>
          <label className="input-label">Import PNG, JPEG, or WebP<input type="file" accept="image/png,image/jpeg,image/webp" disabled={importing} onChange={event => { const file = event.target.files?.[0]; if (file) void importFile(file); event.target.value = ""; }} /></label>

          <div className="section-divider" />
          <div className="section-head">Asset category</div>
          <select aria-label="Asset category" value={category} onChange={event => changeCategory(event.target.value)}>
            {categories.map(item => <option key={item} value={item}>{item}</option>)}
          </select>

          <div className="section-divider" />
          <div className="section-head">GrabCut settings</div>
          <label className="input-label">Padding (px) <span>0–256</span></label>
          <input type="number" min={0} max={256} value={padding} onChange={event => setPadding(Math.max(0, Math.min(256, Math.floor(Number(event.target.value) || 0))))} />
          <label className="input-label">Iterations <span>1–20</span></label>
          <input type="number" min={1} max={20} value={iterations} onChange={event => setIterations(Math.max(1, Math.min(20, Math.floor(Number(event.target.value) || 1))))} />
          <p className="hint">Preview and save use these exact parameters. Saved assets go to assets/{category}/.</p>
          <div className="sidebar-footer"><span className="dot connected" /> Local-only asset workflow</div>
        </aside>

        <main className="main">
          <section className="asset-section">
            <div className="panel-head">
              <div>
                <h2>Screenshot ROI</h2>
                <p>{source ? `${source.width} × ${source.height} native pixels · ${source.source.type === "window_capture" ? "window capture" : "imported image"}` : "Capture or import a screenshot to begin"}</p>
              </div>
              {source && <span className="asset-meta">{source.source.application ?? source.source.window_title ?? source.source.original_filename ?? "Imported"}</span>}
            </div>
            {source ? (
              <>
                <div className="screenshot-wrap image-wrap">
                  <img
                    src={source.image}
                    alt="Selected source screenshot for ROI annotation"
                    draggable={false}
                    onPointerDown={event => {
                      const point = imagePoint(event);
                      setDragStart(point);
                      setDragCurrent(point);
                      event.currentTarget.setPointerCapture(event.pointerId);
                    }}
                    onPointerMove={event => { if (dragStart) setDragCurrent(imagePoint(event)); }}
                    onPointerUp={finishDragging}
                    onPointerCancel={() => { setDragStart(null); setDragCurrent(null); }}
                  />
                  {activeRect && source && (
                    <div className="roi-outline" style={{
                      left: `${100 * activeRect.x / source.width}%`,
                      top: `${100 * activeRect.y / source.height}%`,
                      width: `${100 * activeRect.width / source.width}%`,
                      height: `${100 * activeRect.height / source.height}%`,
                    }} />
                  )}
                </div>
                <p className="hint">Drag a rectangle around the target. ROI is stored in native source pixels and is never resized.</p>
                {crop && (
                  <div className="crop-inputs">
                    {(["x", "y", "width", "height"] as const).map(key => (
                      <label key={key}>{key}<input type="number" min={key === "width" || key === "height" ? 1 : 0} value={crop[key]} onChange={event => changeCrop(key, event.target.value)} /></label>
                    ))}
                  </div>
                )}
              </>
            ) : (
              <div className="empty"><div className="viewfinder" aria-hidden="true">＋</div><h3>No screenshot loaded</h3><p>Select a RuneLite window and capture manually, or import a local screenshot.</p></div>
            )}
          </section>

          {(previewBusy || previewError || preview) && (
            <section className="asset-section">
              <div className="panel-head">
                <div><h2>Foreground preview</h2><p>{previewBusy ? "Running GrabCut on the padded local ROI…" : preview?.segmentation.status === "succeeded" ? "GrabCut mask ready for review" : "Segmentation result"}</p></div>
              </div>
              {previewError && <div className="notice error" role="alert">{previewError}</div>}
              {preview && (
                <>
                  {preview.segmentation.status === "failed" && (
                    <div className="notice">Segmentation failed: {preview.segmentation.failure_details}. The original crop is preserved and can still be saved for later retry.</div>
                  )}
                  <div className="asset-panels">
                    <figure><figcaption>Original crop · {preview.original.width} × {preview.original.height}</figcaption><img src={preview.original.image} alt="Original crop preview" /></figure>
                    <figure><figcaption>Binary mask</figcaption>{preview.mask ? <img src={preview.mask.image} alt="Binary foreground mask preview" /> : <div className="asset-missing">No mask</div>}</figure>
                    <figure className="checker-panel"><figcaption>Transparent PNG</figcaption>{preview.asset ? <img src={preview.asset.image} alt="Transparent PNG preview" /> : <div className="asset-missing">No transparent PNG</div>}</figure>
                  </div>
                  <p className="hint">
                    Diagnostics: {preview.segmentation.foreground_pixels} foreground px ({preview.segmentation.foreground_coverage_pct}%), {preview.segmentation.connected_components} connected component(s), sharpness {preview.segmentation.sharpness.value} ({preview.segmentation.sharpness.method}). Coverage is a segmentation diagnostic, not recognition confidence.
                  </p>
                </>
              )}
            </section>
          )}

          <section className="asset-section">
            <div className="panel-head"><div><h2>Metadata and save</h2><p>Human review metadata is separate from automatic segmentation diagnostics</p></div></div>
            <div className="form-grid">
              <label>Orientation<select value={orientation} onChange={event => setOrientation(event.target.value as Orientation)}>{orientations.map(value => <option key={value} value={value}>{value}</option>)}</select></label>
              <label>Animation pose<input type="text" maxLength={64} placeholder="idle, walking…" value={pose} onChange={event => setPose(event.target.value)} /></label>
              <label>Camera perspective<input type="text" maxLength={64} placeholder="top-down" value={perspective} onChange={event => setPerspective(event.target.value)} /></label>
              <label>Camera zoom<input type="text" maxLength={32} placeholder="fixed / max" value={zoom} onChange={event => setZoom(event.target.value)} /></label>
              <label>Human quality score (0–100)<input type="number" min={0} max={100} step={1} placeholder="unscored" value={humanScore} onChange={event => setHumanScore(event.target.value)} /></label>
              <label>Review status<select value={reviewStatus} onChange={event => setReviewStatus(event.target.value as ReviewStatus)}>{reviewStatuses.map(status => <option key={status} value={status}>{status}</option>)}</select></label>
            </div>
            <label className="input-label notes-label">Notes<textarea maxLength={2000} rows={2} value={notes} onChange={event => setNotes(event.target.value)} /></label>
            {saveError && <div className="notice error" role="alert">{saveError}</div>}
            {saveMessage && <div className="notice">{saveMessage}</div>}
            <div className="asset-actions">
              <button className="primary" disabled={!canSave} onClick={() => void saveAsset()}>{saving ? "Saving…" : "Save asset"}</button>
              <span className="hint">The reviewed preview token is verified against the cached preview; stale or expired previews are rejected.</span>
            </div>
          </section>

          <section className="asset-section">
            <div className="panel-head">
              <div><h2>Asset gallery · {category}</h2><p>Rejected and failed assets remain visible for audit and retry</p></div>
              <button className="quiet small" onClick={() => void loadAssets(category)}>Refresh gallery</button>
            </div>
            {galleryError && <div className="notice error" role="alert">{galleryError}</div>}
            {!assetsList.length && <p className="hint">No saved assets in this category yet.</p>}
            {assetsList.length > 0 && (
              <>
                <div className="contact-sheet-wrap">
                  <div className="section-head">Contact sheet</div>
                  {hasSheet && <img src={`/api/assets/${encodeURIComponent(category)}/contact-sheet?t=${sheetVersion}`} alt={`${category} asset contact sheet`} />}
                </div>
                <div className="asset-gallery">
                  {assetsList.map(asset => (
                    <AssetCard key={asset.id} asset={asset} retryParams={{ padding_px: padding, iterations }} onChanged={() => loadAssets(category)} />
                  ))}
                </div>
              </>
            )}
          </section>
        </main>
      </div>
    </div>
  );
}
