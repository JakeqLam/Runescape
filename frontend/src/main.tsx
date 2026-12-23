import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { request, type DesktopWindow, type Frame, type Health } from "./api";
import "./styles.css";
import { Workbench } from "./Workbench";
import { AssetLibrary } from "./AssetLibrary";
import { LiveRecognition } from "./LiveRecognition";

type Source = "window" | "fixture";
type Mode = "source" | "edges";
const windowKey = (w: DesktopWindow) => w.id + ":" + w.pid;
const errorText = (e: unknown) => e instanceof Error ? e.message : String(e);

function App() {
  const [workbench, setWorkbench] = useState(false);
  const [assetLibrary, setAssetLibrary] = useState(false);
  const [liveRecognition, setLiveRecognition] = useState(false);
  const [workbenchFrame, setWorkbenchFrame] = useState<Frame>();
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState("");
  const [source, setSource] = useState<Source>("fixture");
  const [windows, setWindows] = useState<DesktopWindow[]>([]);
  const [selected, setSelected] = useState("");
  const [windowError, setWindowError] = useState("");
  const [loadingWindows, setLoadingWindows] = useState(false);
  const [frame, setFrame] = useState<Frame | null>(null);
  const [mode, setMode] = useState<Mode>("source");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [fpsLimit, setFpsLimit] = useState(5);
  const [actualFps, setActualFps] = useState<number | null>(null);
  const [frameCount, setFrameCount] = useState(0);
  const [fit, setFit] = useState(true);
  const [refreshHealth, setRefreshHealth] = useState(0);
  const selectedWindow = windows.find(w => windowKey(w) === selected);
  const activeId = selectedWindow?.id;
  const activePid = selectedWindow?.pid;

  useEffect(() => {
    const controller = new AbortController();
    request<Health>("/health", { signal: controller.signal })
      .then(h => { setHealth(h); setHealthError(""); })
      .catch(e => { if (!controller.signal.aborted) { setHealth(null); setHealthError(errorText(e)); } });
    return () => controller.abort();
  }, [refreshHealth]);

  async function discover() {
    setLoadingWindows(true);
    setWindowError("");
    setRunning(false);
    setActualFps(null);
    try {
      const result = await request<{ windows: DesktopWindow[] }>("/windows");
      setWindows(result.windows);
      if (!result.windows.some(w => windowKey(w) === selected)) {
        setSelected("");
      }
    } catch (e) { setWindowError(errorText(e)); }
    finally { setLoadingWindows(false); }
  }

  useEffect(() => {
    if (source === "window" && !activeId) setFrame(null);
  }, [source, activeId]);

  function chooseSource(next: Source) {
    if (next === source) return;
    setRunning(false); setFrame(null); setError(""); setFrameCount(0); setActualFps(null);
    setSource(next);
    if (next === "window") void discover();
  }

  useEffect(() => {
    if (source !== "fixture") return;
    const controller = new AbortController();
    setError(""); setFrame(null);
    request<Frame>("/fixtures/goblin?mode=" + mode, { signal: controller.signal })
      .then(f => { if (!controller.signal.aborted) { setFrame(f); setFrameCount(1); } })
      .catch(e => { if (!controller.signal.aborted) setError(errorText(e)); });
    return () => controller.abort();
  }, [source, mode, refreshHealth]);

  useEffect(() => {
    if (source !== "window" || !running || !activeId || !activePid) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let previous = 0;
    async function sample() {
      const started = performance.now();
      try {
        const f = await request<Frame>("/capture", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ window_id: activeId, pid: activePid }),
          signal: controller.signal,
        });
        if (controller.signal.aborted) return;
        const now = performance.now();
        setFrame(f); setFrameCount(n => n + 1); setError("");
        if (previous) setActualFps(1000 / (now - previous));
        previous = now;
        timer = setTimeout(sample, Math.max(0, 1000 / fpsLimit - (now - started)));
      } catch (e) {
        if (controller.signal.aborted) return;
        setError(errorText(e)); setRunning(false); setActualFps(null);
      }
    }
    void sample();
    return () => { controller.abort(); if (timer !== undefined) clearTimeout(timer); };
  }, [source, running, activeId, activePid, fpsLimit]);

  function saveSnapshot() {
    if (!frame) return;
    const a = document.createElement("a");
    a.href = frame.image;
    a.download = `vision-${source}-${new Date().toISOString().replace(/[:.]/g, "-")}.${frame.image.startsWith("data:image/jpeg") ? "jpg" : "png"}`;
    a.click();
  }

  const status = error ? "Error" : source === "fixture" ? (frame ? "Fixture loaded" : "Loading") : running ? "Capturing" : frame ? "Paused" : "Idle";
  const bounds = frame?.bounds;
  if (liveRecognition) return <LiveRecognition close={() => setLiveRecognition(false)} />;
  if (assetLibrary) return <AssetLibrary close={() => setAssetLibrary(false)} />;
  if (workbench) return <Workbench initial={workbenchFrame} close={() => setWorkbench(false)} />;
  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <div className="mark" aria-hidden="true"><span /></div>
          <div><h1>Vision Studio</h1><div className="subbrand">RuneScape computer vision lab</div></div>
        </div>
        <div className="backend-status">
          <button className="quiet" onClick={() => { setRunning(false); setLiveRecognition(true); }}>Live Recognition</button>
          <button className="quiet" onClick={() => { setRunning(false); setAssetLibrary(true); }}>Asset Library</button>
          <button className="quiet" onClick={() => { setRunning(false); setWorkbenchFrame(source === "window" ? frame ?? undefined : undefined); setWorkbench(true); }}>Vision Workbench</button>
          <span className={health ? "dot connected" : "dot disconnected"} />
          <span>{health ? "Backend online" : "Backend unavailable"}</span>
          <button className="quiet small" onClick={() => setRefreshHealth(n => n + 1)}>Retry</button>
        </div>
      </header>
      {healthError && <div className="global-error" role="alert">Cannot reach the local API: {healthError}. Run start.ps1 and retry.</div>}
      <div className="workspace">
        <aside className="sidebar">
          <div className="section-head">Capture source</div>
          <div className="source-picker">
            <button className={source === "window" ? "source active" : "source"} onClick={() => chooseSource("window")}>
              <span className="source-icon window-icon" aria-hidden="true" /> <div><strong>Desktop window</strong><small>Live client-area preview</small></div>
            </button>
            <button className={source === "fixture" ? "source active" : "source"} onClick={() => chooseSource("fixture")}>
              <span className="source-icon fixture-icon" aria-hidden="true">▧</span> <div><strong>Image fixture</strong><small>Offline processing</small></div>
            </button>
          </div>
          <div className="section-divider" />
          {source === "window" ? <>
            <div className="label-row"><label htmlFor="window">Application</label><button className="quiet small" onClick={discover} disabled={loadingWindows}>{loadingWindows ? "Scanning…" : "Refresh"}</button></div>
            <select id="window" value={selected} onChange={e => { setRunning(false); setActualFps(null); setSelected(e.target.value); setFrame(null); setFrameCount(0); setError(""); }}>
              <option value="">Choose a window…</option>
              {windows.map(w => <option key={windowKey(w)} value={windowKey(w)}>{w.title}{w.minimized ? " (minimized)" : ""} · {w.pid}</option>)}
            </select>
            {windowError && <div className="notice error">{windowError}</div>}
            {selectedWindow?.minimized && <div className="notice">Restore the selected window before capturing.</div>}
            <label htmlFor="fps" className="input-label">Preview rate <span>{fpsLimit} FPS max</span></label>
            <input id="fps" type="range" min={1} max={10} value={fpsLimit} onChange={e => setFpsLimit(Number(e.target.value))} />
            <button className={running ? "secondary full" : "primary full"} disabled={!selectedWindow || !health?.desktop_capture} onClick={() => { setError(""); setActualFps(null); setRunning(r => !r); }}>{running ? "Pause preview" : "Start preview"}</button>
            <div className="notice">Keep the selected window visible and unobstructed. Preview stops if it closes or becomes unavailable.</div>
          </> : <>
            <label className="input-label">Selected fixture</label>
            <div className="fixture-card"><img src={source === "fixture" && mode === "source" && frame ? frame.image : "/goblin.webp"} alt="Goblin fixture" /><div><strong>Goblin</strong><small>Original reference image</small></div></div>
            <label className="input-label">Processing mode</label>
            <div className="segment">
              <button className={mode === "source" ? "selected" : ""} onClick={() => setMode("source")}>Source</button>
              <button className={mode === "edges" ? "selected" : ""} onClick={() => setMode("edges")}>Edges</button>
            </div>
            <p className="hint">Edges uses OpenCV Canny detection on the fixture.</p>
          </>}
          <div className="sidebar-footer"><span className="dot connected" /> Read-only capture</div>
        </aside>

        <main className="main">
          <div className="panel-head">
            <div><h2>{source === "fixture" ? "Fixture viewer" : "Window preview"}</h2><p>{source === "fixture" ? "Goblin · " + (mode === "edges" ? "Edge map" : "Original image") : selectedWindow?.title ?? "Select a desktop window"}</p></div>
            <button className="quiet" onClick={() => setFit(v => !v)}>{fit ? "Actual pixels" : "Fit to view"}</button>
          </div>
          <div className="preview">
            {frame ? <img className={(fit ? "frame fit" : "frame native") + (source === "fixture" ? " fixture-frame" : "")} style={source === "fixture" ? { imageRendering: "pixelated" } : undefined} src={frame.image} alt={source === "fixture" ? "Processed goblin image" : "Selected window preview"} /> :
              <div className="empty"><div className="viewfinder" aria-hidden="true">＋</div><h3>{source === "window" ? "No frame captured" : "Waiting for fixture"}</h3><p>{source === "window" ? "Choose an application and start the preview." : "Connect to the backend to load the image."}</p></div>}
          </div>
          {error && <div className="notice error" role="alert">{error}</div>}
          <div className="preview-footer">
            <div className="status-line"><span className={error ? "dot disconnected" : running || frame ? "dot connected" : "dot"} /> {status}{frame && source === "window" && !running ? " · last frame" : ""}</div>
            <button className="secondary" disabled={!frame} onClick={saveSnapshot}>Save snapshot</button>
          </div>
        </main>

        <aside className="inspector">
          <div className="section-head">Diagnostics</div>
          <div className="big-metric"><span>Resolution</span><strong>{frame ? `${frame.width} × ${frame.height}` : "—"}</strong><small>Physical pixels</small></div>
          <div className="metrics">
            <div><span>Preview FPS</span><strong>{actualFps === null || !running ? "—" : actualFps.toFixed(1)}</strong></div>
            <div><span>Backend time</span><strong>{frame ? frame.elapsed_ms.toFixed(1) + " ms" : "—"}</strong></div>
            <div><span>Frames received</span><strong>{frameCount}</strong></div>
            <div><span>Origin (x, y)</span><strong>{bounds ? `${bounds.left}, ${bounds.top}` : "—"}</strong></div>
          </div>
          <div className="section-divider" />
          <div className="section-head">Engine</div>
          <dl>
            <dt>OpenCV</dt><dd>{health?.opencv ?? "—"}</dd>
            <dt>Backend</dt><dd>FastAPI</dd>
            <dt>Platform</dt><dd>{health?.platform ?? "—"}</dd>
            <dt>Version</dt><dd>{health?.version ?? "0.2.0"}</dd>
          </dl>
          {source === "window" && selectedWindow && <><div className="section-divider" /><div className="section-head">Window identity</div><dl><dt>HWND</dt><dd>{selectedWindow.id}</dd><dt>Process ID</dt><dd>{selectedWindow.pid}</dd></dl></>}
        </aside>
      </div>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
