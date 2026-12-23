import { useCallback, useEffect, useRef, useState } from "react";
import { request, type DesktopWindow, type Bounds } from "./api";

type Detection = {
  bbox: [number, number, number, number];
  center: [number, number];
  asset_id: string;
  similarity: number;
  confidence: number;
};
type Cursor = { x: number; y: number; inside: boolean } | null;
type Ocr = { text: string; confidence: number; recognized: boolean; region: number[]; crop: string; elapsed_ms: number };
type RecFrame = {
  image: string;
  width: number;
  height: number;
  bounds: Bounds;
  capture_ms: number;
  encode_ms: number;
  recognition_ms: number;
  ocr_ms: number;
  elapsed_ms: number;
  detection_count: number;
  detections: Detection[];
  cursor: Cursor;
  ocr: Ocr;
};
type RecTimings = { propose_ms?: number; features_ms?: number; post_ms?: number; total_ms?: number };

const windowKey = (w: DesktopWindow) => w.id + ":" + w.pid;
const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));
const FPS = 5;

export function LiveRecognition({ close }: { close: () => void }) {
  const [windows, setWindows] = useState<DesktopWindow[]>([]);
  const [selected, setSelected] = useState("");
  const [running, setRunning] = useState(false);
  const [frame, setFrame] = useState<RecFrame | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [captureFps, setCaptureFps] = useState(0);
  const [recognitionFps, setRecognitionFps] = useState(0);
  const [timings, setTimings] = useState<RecTimings>({});
  const [frames, setFrames] = useState(0);
  const captureTimes = useRef<number[]>([]);
  const recognitionTimes = useRef<number[]>([]);
  const selectedWindow = windows.find(w => windowKey(w) === selected);

  const discover = useCallback(async () => {
    setLoading(true);
    try {
      const result = await request<{ windows: DesktopWindow[] }>("/windows");
      setWindows(result.windows);
      setSelected(prev => (result.windows.some(w => windowKey(w) === prev) ? prev : ""));
      setError("");
    } catch (e) {
      setError(errorText(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void discover(); }, [discover]);

  useEffect(() => {
    if (!running || !selectedWindow) return;
    const [window_id, pidText] = selected.split(":");
    const pid = Number(pidText);
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let cancelled = false;

    async function sample() {
      const started = performance.now();
      try {
        const f = await request<RecFrame & { recognition_timings?: RecTimings }>("/capture", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ window_id, pid, recognize: true }),
          signal: controller.signal,
        });
        if (cancelled) return;
        const now = performance.now();
        captureTimes.current.push(now);
        recognitionTimes.current.push(now);
        captureTimes.current = captureTimes.current.filter(t => now - t <= 2000);
        recognitionTimes.current = recognitionTimes.current.filter(t => now - t <= 2000);
        setCaptureFps(captureTimes.current.length / 2);
        setRecognitionFps(recognitionTimes.current.length / 2);
        setFrame(f);
        setFrames(n => n + 1);
        setError("");
        setTimings((f as RecFrame & { recognition_timings?: RecTimings }).recognition_timings ?? {});
        if (!cancelled) {
          timer = setTimeout(sample, Math.max(0, 1000 / FPS - (performance.now() - started)));
        }
      } catch (e) {
        if (cancelled || controller.signal.aborted) return;
        setError(errorText(e));
        setRunning(false);
      }
    }
    void sample();
    return () => {
      cancelled = true;
      controller.abort();
      if (timer !== undefined) clearTimeout(timer);
    };
  }, [running, selected, selectedWindow]);

  function toggle() {
    if (running) {
      setRunning(false);
      return;
    }
    captureTimes.current = [];
    recognitionTimes.current = [];
    setCaptureFps(0);
    setRecognitionFps(0);
    setFrames(0);
    setError("");
    setRunning(true);
  }

  const hovered = frame && frame.cursor?.inside
    ? frame.detections.find(d =>
        frame.cursor!.x >= d.bbox[0] && frame.cursor!.x <= d.bbox[2] &&
        frame.cursor!.y >= d.bbox[1] && frame.cursor!.y <= d.bbox[3])
    : undefined;

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <div className="mark" aria-hidden="true"><span /></div>
          <div><h1>Live Recognition</h1><div className="subbrand">Read-only window capture · OpenCV goblin recognition</div></div>
        </div>
        <div className="backend-status">
          <button className="quiet" onClick={() => { setRunning(false); close(); }}>Back to capture</button>
        </div>
      </header>
      <div className="workspace live-workspace">
        <aside className="sidebar">
          <div className="section-head">Capture source</div>
          <div className="label-row"><label htmlFor="live-window">Application</label><button className="quiet small" onClick={() => void discover()} disabled={loading}>{loading ? "Scanning…" : "Refresh"}</button></div>
          <select id="live-window" value={selected} onChange={e => { setRunning(false); setSelected(e.target.value); setFrame(null); setError(""); }}>
            <option value="">Choose a window…</option>
            {windows.map(w => <option key={windowKey(w)} value={windowKey(w)}>{w.title}{w.minimized ? " (minimized)" : ""} · {w.pid}</option>)}
          </select>
          {selectedWindow?.minimized && <div className="notice">Restore the selected window before capturing.</div>}
          <button className={running ? "secondary full" : "primary full"} disabled={!selectedWindow || selectedWindow.minimized} onClick={toggle}>{running ? "Stop recognition" : "Start recognition"}</button>
          <p className="hint">Capture and recognition run locally at a target of {FPS} FPS. No mouse or keyboard input is sent to the game; annotations are drawn in Vision Studio only.</p>
          <div className="section-divider" />
          <div className="section-head">Controls</div>
          <label className="input-label">Target rate <span>{FPS} FPS</span></label>
          <div className="segment"><button className="selected" disabled>Recognition overlay</button><button disabled>Read-only</button></div>
          <div className="sidebar-footer"><span className={running ? "dot connected" : "dot"} /> {running ? "Recognizing" : "Stopped"}</div>
        </aside>

        <main className="main">
          <div className="panel-head">
            <div><h2>Live preview</h2><p>{selectedWindow?.title ?? "Select a desktop window"}</p></div>
            <span className="hint">Detections: {frame?.detection_count ?? 0}</span>
          </div>
          <div className="live-preview">
            {frame ? (
              <div className="live-wrap">
                <img className="live-frame" src={frame.image} alt="Live window preview with recognition overlay" />
                <svg className="live-overlay" viewBox={`0 0 ${frame.width} ${frame.height}`} preserveAspectRatio="none">
                  {frame.detections.map((d, i) => {
                    const active = hovered === d;
                    const [x0, y0, x1, y1] = d.bbox;
                    return (
                      <g key={i}>
                        <rect x={x0} y={y0} width={Math.max(1, x1 - x0)} height={Math.max(1, y1 - y0)}
                          fill={active ? "rgba(255,224,102,0.18)" : "rgba(126,244,207,0.06)"}
                          stroke={active ? "#ffe066" : "#7ef4cf"} strokeWidth={active ? 5 : 3} />
                        <rect x={x0} y={Math.max(0, y0 - 30)} width={Math.min(430, 14 + (d.asset_id.length + 14) * 17)} height={28}
                          fill={active ? "#ffe066" : "#0d1a17"} opacity={0.92} />
                        <text x={x0 + 6} y={Math.max(20, y0 - 10)} fontSize={20} fontWeight={700}
                          fill={active ? "#1b1b0a" : "#b7ffe8"} fontFamily="ui-monospace,Consolas,monospace">
                          {d.asset_id} · {d.similarity.toFixed(2)}
                        </text>
                      </g>
                    );
                  })}
                  {frame.cursor?.inside && (
                    <g pointerEvents="none">
                      <circle cx={frame.cursor.x} cy={frame.cursor.y} r={14} fill="none" stroke="#ff6b6b" strokeWidth={3} />
                      <line x1={frame.cursor.x - 24} y1={frame.cursor.y} x2={frame.cursor.x + 24} y2={frame.cursor.y} stroke="#ff6b6b" strokeWidth={3} />
                      <line x1={frame.cursor.x} y1={frame.cursor.y - 24} x2={frame.cursor.x} y2={frame.cursor.y + 24} stroke="#ff6b6b" strokeWidth={3} />
                    </g>
                  )}
                </svg>
              </div>
            ) : (
              <div className="empty"><div className="viewfinder" aria-hidden="true">＋</div><h3>No frame captured</h3><p>Choose the RuneLite window and start recognition.</p></div>
            )}
          </div>
          {error && <div className="notice error" role="alert">{error}</div>}
          <div className="preview-footer">
            <div className="status-line"><span className={error ? "dot disconnected" : running || frame ? "dot connected" : "dot"} /> {error ? "Error" : running ? "Recognizing" : frame ? "Paused" : "Idle"} · frame {frames}</div>
            <button className="secondary" disabled={!frame} onClick={() => frame && setRunning(false)}>Stop</button>
          </div>
        </main>

        <aside className="inspector live-inspector">
          <div className="section-head">Recognizer metrics</div>
          <div className="metrics">
            <div><span>Capture FPS</span><strong>{running ? captureFps.toFixed(1) : "—"}</strong></div>
            <div><span>Recognition FPS</span><strong>{running ? recognitionFps.toFixed(1) : "—"}</strong></div>
            <div><span>Detections</span><strong>{frame?.detection_count ?? "—"}</strong></div>
            <div><span>Recognition</span><strong>{frame ? frame.recognition_ms.toFixed(0) + " ms" : "—"}</strong></div>
            <div><span>Capture</span><strong>{frame ? frame.capture_ms.toFixed(0) + " ms" : "—"}</strong></div>
            <div><span>Frame total</span><strong>{frame ? frame.elapsed_ms.toFixed(0) + " ms" : "—"}</strong></div>
          </div>
          <p className="hint">Profile: proposals {timings.propose_ms?.toFixed(0) ?? "—"} ms · features {timings.features_ms?.toFixed(0) ?? "—"} ms · post {timings.post_ms?.toFixed(0) ?? "—"} ms · encode {frame?.encode_ms.toFixed(0) ?? "—"} ms</p>

          <div className="section-divider" />
          <div className="section-head">Cursor</div>
          <dl>
            <dt>Position</dt><dd>{frame?.cursor ? `${frame.cursor.x}, ${frame.cursor.y}` : "—"}</dd>
            <dt>Inside window</dt><dd>{frame?.cursor ? (frame.cursor.inside ? "yes" : "no") : "—"}</dd>
            <dt>Hovered detection</dt><dd>{hovered ? `${hovered.asset_id} (${hovered.similarity.toFixed(2)})` : "—"}</dd>
          </dl>

          <div className="section-divider" />
          <div className="section-head">UpText (OCR)</div>
          <div className="uptext-panel">
            {frame?.ocr?.crop && <img src={frame.ocr.crop} alt="Captured UpText strip" />}
            <div className="uptext-result">
              <strong>{frame?.ocr?.recognized ? frame.ocr.text : "—"}</strong>
              <small>{frame ? `confidence margin ${frame.ocr.confidence.toFixed(2)} · ${frame.ocr.elapsed_ms.toFixed(1)} ms` : "no frame"}</small>
            </div>
          </div>
          <p className="hint">OCR is a limited glyph-atlas prototype (currently trained on the saved "Walk here" samples). Unrecognized text is reported as —.</p>

          <div className="section-divider" />
          <div className="section-head">Detections ({frame?.detection_count ?? 0})</div>
          <div className="det-list">
            {frame?.detections.map((d, i) => (
              <div key={i} className={"det-row" + (hovered === d ? " active" : "")}>
                <span>{d.asset_id}</span>
                <span>{d.similarity.toFixed(2)}</span>
                <span>conf {d.confidence.toFixed(1)}</span>
              </div>
            ))}
            {!frame?.detections.length && <p className="hint">No detections.</p>}
          </div>
        </aside>
      </div>
    </div>
  );
}
