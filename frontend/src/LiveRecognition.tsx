import { useCallback, useEffect, useRef, useState } from "react";
import { request, type Bounds, type DesktopWindow } from "./api";

type Detection = {
  bbox: [number, number, number, number];
  center: [number, number];
  asset_id: string;
  similarity: number;
  confidence: number;
};
type Cursor = { x: number; y: number; inside: boolean } | null;
type Ocr = { text: string; confidence: number; recognized: boolean; region: number[]; crop: string; elapsed_ms: number };
type RecTimings = { propose_ms?: number; features_ms?: number; post_ms?: number; total_ms?: number };
type RecFrame = {
  image: string; width: number; height: number; bounds: Bounds;
  capture_ms: number; encode_ms: number; recognition_ms: number; ocr_ms: number; elapsed_ms: number;
  detection_count: number; detections: Detection[]; cursor: Cursor; ocr: Ocr;
  recognition_timings?: RecTimings;
};
type InputEvent = { seq: number; time: number; backend: string; operation: string; result: string; sent: boolean; dry_run: boolean; error: string | null; resolved: Record<string, unknown> | null };
type RunnerStatus = {
  running: boolean; clicks: number; plans: number; attempts: number;
  last_target: { bbox?: number[]; asset_id?: string; confidence?: number; similarity?: number } | null;
  last_error: string | null; started_at: number | null; config: Record<string, unknown>;
  inactive?: boolean; inactive_reason?: string | null;
};
type XpState = { found?: boolean; xp_visible?: boolean; score?: number; digits_pixels?: number; bbox?: number[] | null };
type InputState = {
  armed: boolean; dry_run: boolean; backend: "desktop" | "window";
  log: InputEvent[]; runner: RunnerStatus; xp?: XpState;
  foreground_hwnd: number; cursor: { x: number; y: number } | null;
  dpi: { dpi: number; scale: number; aware: boolean };
};
type MatchLogEntry = { id: number; time: string; assetId: string; confidence: number; similarity: number; center: [number, number] };

const windowKey = (w: DesktopWindow) => w.id + ":" + w.pid;
const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));
const FPS = 4;

export function LiveRecognition({ close }: { close: () => void }) {
  const [windows, setWindows] = useState<DesktopWindow[]>([]);
  const [selected, setSelected] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [frame, setFrame] = useState<RecFrame | null>(null);
  const [input, setInput] = useState<InputState | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [captureFps, setCaptureFps] = useState(0);
  const [recognitionFps, setRecognitionFps] = useState(0);
  const [timings, setTimings] = useState<RecTimings>({});
  const [frames, setFrames] = useState(0);
  const [matchLog, setMatchLog] = useState<MatchLogEntry[]>([]);
  const [minConfidence, setMinConfidence] = useState(8);
  const [cooldownMs, setCooldownMs] = useState(10000);
  const [busy, setBusy] = useState(false);
  const captureTimes = useRef<number[]>([]);
  const recognitionTimes = useRef<number[]>([]);
  const tracks = useRef<{ x: number; y: number; seen: number }[]>([]);
  const logSeq = useRef(0);
  const selectedWindow = windows.find(w => windowKey(w) === selected);
  const runner = input?.runner;

  const discover = useCallback(async () => {
    setLoading(true);
    try {
      const result = await request<{ windows: DesktopWindow[] }>("/windows");
      setWindows(result.windows);
      setSelected(prev => (result.windows.some(w => windowKey(w) === prev) ? prev : ""));
      setError("");
    } catch (e) { setError(errorText(e)); } finally { setLoading(false); }
  }, []);

  const refreshInput = useCallback(async () => {
    try {
      const s = await request<InputState>("/input/state");
      setInput(s);
      if (!s.runner.running && !s.dry_run && s.armed) {
        // runner finished or stopped by another control; keep UI in sync if disarmed
      }
    } catch (e) { setError(errorText(e)); }
  }, []);

  useEffect(() => { void discover(); void refreshInput(); }, [discover, refreshInput]);
  useEffect(() => {
    const id = setInterval(() => { void refreshInput(); }, 700);
    return () => clearInterval(id);
  }, [refreshInput]);

  // Live recognition feed (independent of the backend click loop).
  useEffect(() => {
    if (!streaming || !selectedWindow) return;
    const [window_id, pidText] = selected.split(":");
    const pid = Number(pidText);
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let cancelled = false;

    async function sample() {
      const started = performance.now();
      try {
        const f = await request<RecFrame>("/capture", {
          method: "POST", headers: { "Content-Type": "application/json" },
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
        setTimings(f.recognition_timings ?? {});

        const nowMs = Date.now();
        const recent = tracks.current.filter(t => nowMs - t.seen <= 10000);
        const fresh: MatchLogEntry[] = [];
        for (const d of f.detections) {
          const cx = d.center[0], cy = d.center[1];
          const track = recent.find(t => Math.hypot(t.x - cx, t.y - cy) <= 46);
          if (track) { track.x = cx; track.y = cy; track.seen = nowMs; continue; }
          recent.push({ x: cx, y: cy, seen: nowMs });
          const stamp = new Date(nowMs);
          fresh.push({
            id: ++logSeq.current,
            time: stamp.toLocaleTimeString([], { hour12: false }) + "." + String(stamp.getMilliseconds()).padStart(3, "0"),
            assetId: d.asset_id, confidence: d.confidence, similarity: d.similarity,
            center: [Math.round(cx), Math.round(cy)],
          });
        }
        tracks.current = recent;
        if (fresh.length) setMatchLog(log => [...fresh.reverse(), ...log].slice(0, 400));

        if (!cancelled) timer = setTimeout(sample, Math.max(0, 1000 / FPS - (performance.now() - started)));
      } catch (e) {
        if (cancelled || controller.signal.aborted) return;
        setError(errorText(e));
      }
    }
    void sample();
    return () => { cancelled = true; controller.abort(); if (timer !== undefined) clearTimeout(timer); };
  }, [streaming, selected, selectedWindow]);

  async function startClicking() {
    if (!selectedWindow) { setError("Choose a window first."); return; }
    const [window_id, pidText] = selected.split(":");
    setBusy(true); setError(""); setMessage("");
    const headers = { "Content-Type": "application/json" };
    try {
      await request("/input/config", { method: "POST", headers, body: JSON.stringify({ dry_run: false, armed: false }) });
      await request("/input/config", { method: "POST", headers, body: JSON.stringify({ armed: true }) });
      await request("/input/goblin/start", {
        method: "POST", headers,
        body: JSON.stringify({
          window_id, pid: Number(pidText), min_confidence: minConfidence,
          cooldown_ms: Math.max(1000, cooldownMs), max_clicks: null, poll_ms: 150, start_delay_ms: 3000,
        }),
      });
      setStreaming(true);
      setMessage(`Armed. Clicking starts in 3 seconds and repeats every ${(Math.max(1000, cooldownMs) / 1000).toFixed(1)} s — switch to the RuneLite window now and keep it in the foreground.`);
      void refreshInput();
    } catch (e) { setError(errorText(e)); } finally { setBusy(false); }
  }

  async function stopAll() {
    setBusy(true);
    try {
      await request("/input/stop", { method: "POST" });
      setStreaming(false);
      setMessage("Stopped: click loop stopped, buttons released, input disarmed.");
      setError("");
      void refreshInput();
    } catch (e) { setError(errorText(e)); } finally { setBusy(false); }
  }

  function clearLog() { setMatchLog([]); }

  function downloadLog() {
    const header = "time,asset_id,similarity,confidence,x,y";
    const rows = matchLog.map(e => [e.time, e.assetId, e.similarity.toFixed(3), e.confidence.toFixed(2), e.center[0], e.center[1]].join(","));
    const blob = new Blob([[header, ...rows].join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `vision-match-log-${new Date().toISOString().replace(/[:.]/g, "-")}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const cursor = frame?.cursor;
  const hovered = frame && cursor?.inside
    ? frame.detections.find(d => cursor.x >= d.bbox[0] && cursor.x <= d.bbox[2] && cursor.y >= d.bbox[1] && cursor.y <= d.bbox[3])
    : undefined;
  const clickTarget = runner?.last_target;
  const isClickTarget = (d: Detection) => {
    if (!clickTarget?.bbox) return false;
    const [x0, y0, x1, y1] = clickTarget.bbox;
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    return Math.hypot(d.center[0] - cx, d.center[1] - cy) <= 30;
  };
  const liveClicking = Boolean(runner?.running);
  const loopInactive = Boolean(runner?.inactive);
  const startCountdown = runner?.running && runner.started_at ? Math.max(0, Math.ceil(3 - (Date.now() / 1000 - runner.started_at))) : 0;

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <div className="mark" aria-hidden="true"><span /></div>
          <div><h1>Live Recognition</h1><div className="subbrand">Read-only capture · goblin matching · one-click clicking</div></div>
        </div>
        <div className="backend-status">
          <button className="quiet" onClick={() => { if (streaming) void stopAll(); close(); }}>Back to capture</button>
        </div>
      </header>
      <div className="workspace live-workspace">
        <aside className="sidebar">
          <div className="section-head">Target window</div>
          <div className="label-row"><label htmlFor="live-window">Application</label><button className="quiet small" onClick={() => void discover()} disabled={loading}>{loading ? "Scanning…" : "Refresh"}</button></div>
          <select id="live-window" value={selected} disabled={liveClicking} onChange={e => { setSelected(e.target.value); setFrame(null); setError(""); setMessage(""); }}>
            <option value="">Choose a window…</option>
            {windows.map(w => <option key={windowKey(w)} value={windowKey(w)}>{w.title}{w.minimized ? " (minimized)" : ""} · {w.pid}</option>)}
          </select>
          {selectedWindow?.minimized && <div className="notice">Restore the selected window before capturing.</div>}

          <div className="section-divider" />
          <div className="section-head">Clicking</div>
          <button className="primary full" disabled={!selectedWindow || busy || liveClicking} onClick={() => void startClicking()}>
            {liveClicking ? (startCountdown > 0 ? `Starting in ${startCountdown} s…` : "Clicking goblins…") : "Start clicking goblins"}
          </button>
          <button className="secondary full" disabled={(!streaming && !liveClicking && !input?.armed) || busy} onClick={() => void stopAll()}>Stop</button>
          <div className="notice">
            {liveClicking
              ? (startCountdown > 0
                ? `Starting in ${startCountdown} s — switch to RuneLite now and keep it foreground.`
                : (runner?.last_error
                  ? `Loop: ${runner.last_error}`
                  : `Live: ${runner?.clicks ?? 0} click(s) sent · sleeping ${(cooldownMs / 1000).toFixed(0)} s between clicks.`))
              : "One click arms input, waits 3 s so you can switch to RuneLite, then clicks the highest-confidence goblin once every 10 s. RuneLite must stay foreground."}
          </div>
          <div className="inline-inputs">
            <label>Min confidence <input type="number" step={0.5} value={minConfidence} disabled={liveClicking} onChange={e => setMinConfidence(+e.target.value)} /></label>
            <label>Sleep between clicks (ms) <input type="number" min={1000} step={500} value={cooldownMs} disabled={liveClicking} onChange={e => setCooldownMs(Math.max(1000, +e.target.value || 10000))} /></label>
          </div>
          <button className="quiet full" disabled={!selectedWindow || liveClicking} onClick={() => setStreaming(s => !s)}>{streaming ? "Pause live preview" : "Preview live only (no clicks)"}</button>
          <p className="hint">Live preview updates ~4 FPS. The click loop runs in Python and continues even when the browser is behind RuneLite.</p>
          <div className="sidebar-footer"><span className={liveClicking || streaming ? "dot connected" : "dot"} /> {liveClicking ? "Clicking" : streaming ? "Previewing" : "Idle"}</div>
        </aside>

        <main className="main">
          <div className="panel-head">
            <div><h2>Live window</h2><p>{selectedWindow?.title ?? "Select a desktop window"}</p></div>
            <span className="hint">Matches: {frame?.detection_count ?? 0} · click target: {clickTarget?.asset_id ?? "—"}</span>
          </div>
          <div className="live-preview">
            {frame ? (
              <div className="live-wrap">
                <img className="live-frame" src={frame.image} alt="Live window preview with recognition overlay" />
                <svg className="live-overlay" viewBox={`0 0 ${frame.width} ${frame.height}`} preserveAspectRatio="none">
                  {frame.detections.map((d, i) => {
                    const active = hovered === d;
                    const target = isClickTarget(d);
                    const [x0, y0, x1, y1] = d.bbox;
                    const stroke = target ? "#ff6b6b" : active ? "#ffe066" : "#7ef4cf";
                    return (
                      <g key={i}>
                        <rect x={x0} y={y0} width={Math.max(1, x1 - x0)} height={Math.max(1, y1 - y0)}
                          fill={target ? "rgba(255,107,107,0.16)" : active ? "rgba(255,224,102,0.18)" : "rgba(126,244,207,0.06)"}
                          stroke={stroke} strokeWidth={target || active ? 5 : 3} />
                        <rect x={x0} y={Math.max(0, y0 - 30)} width={Math.min(460, 16 + (d.asset_id.length + 20) * 17)} height={28}
                          fill={target ? "#3a1b1b" : active ? "#ffe066" : "#0d1a17"} opacity={0.92} />
                        <text x={x0 + 6} y={Math.max(20, y0 - 10)} fontSize={20} fontWeight={700}
                          fill={target ? "#ffc9c9" : active ? "#1b1b0a" : "#b7ffe8"} fontFamily="ui-monospace,Consolas,monospace">
                          {(target ? "CLICK " : "") + d.asset_id + " · " + d.similarity.toFixed(2)}
                        </text>
                      </g>
                    );
                  })}
                  {cursor?.inside && (
                    <g pointerEvents="none">
                      <circle cx={cursor.x} cy={cursor.y} r={14} fill="none" stroke="#ff6b6b" strokeWidth={3} />
                      <line x1={cursor.x - 24} y1={cursor.y} x2={cursor.x + 24} y2={cursor.y} stroke="#ff6b6b" strokeWidth={3} />
                      <line x1={cursor.x} y1={cursor.y - 24} x2={cursor.x} y2={cursor.y + 24} stroke="#ff6b6b" strokeWidth={3} />
                    </g>
                  )}
                </svg>
              </div>
            ) : (
              <div className="empty"><div className="viewfinder" aria-hidden="true">＋</div><h3>No frame captured</h3><p>Choose the RuneLite window and press “Start clicking goblins” or “Preview live only”.</p></div>
            )}
          </div>
          {error && <div className="notice error" role="alert">{error}</div>}
          {message && <div className="notice">{message}</div>}
          <div className="preview-footer">
            <div className="status-line"><span className={error ? "dot disconnected" : streaming || liveClicking ? "dot connected" : "dot"} /> {error ? "Error" : liveClicking ? "Clicking + recognizing" : streaming ? "Previewing" : "Idle"} · frame {frames}</div>
            <span className="hint">Cursor {cursor ? `${cursor.x}, ${cursor.y}` : "—"} · hovered {hovered ? `${hovered.asset_id} ${hovered.similarity.toFixed(2)}` : "—"}</span>
          </div>
        </main>

        <aside className="inspector live-inspector">
          <div className="section-head">Recognizer metrics</div>
          <div className="metrics">
            <div><span>Capture FPS</span><strong>{streaming ? captureFps.toFixed(1) : "—"}</strong></div>
            <div><span>Recognition FPS</span><strong>{streaming ? recognitionFps.toFixed(1) : "—"}</strong></div>
            <div><span>Matches</span><strong>{frame?.detection_count ?? "—"}</strong></div>
            <div><span>Recognition</span><strong>{frame ? frame.recognition_ms.toFixed(0) + " ms" : "—"}</strong></div>
          </div>
          <p className="hint">Profile: proposals {timings.propose_ms?.toFixed(0) ?? "—"} ms · features {timings.features_ms?.toFixed(0) ?? "—"} ms · post {timings.post_ms?.toFixed(0) ?? "—"} ms · capture {frame?.capture_ms.toFixed(0) ?? "—"} ms · frame {frame?.elapsed_ms.toFixed(0) ?? "—"} ms</p>

          <div className="section-divider" />
          <div className="section-head">Click loop</div>
          <dl>
            <dt>State</dt><dd>{loopInactive ? "inactive (XP detected)" : liveClicking ? (startCountdown > 0 ? `starting in ${startCountdown}s` : "clicking") : "stopped"}</dd>
            <dt>XP box</dt><dd>{input?.xp?.xp_visible ? `XP numbers visible (score ${Number(input.xp.score ?? 0).toFixed(2)})` : input?.xp?.found ? `panel found, no digits (score ${Number(input.xp.score ?? 0).toFixed(2)})` : input?.xp?.score !== undefined ? `not seen (score ${Number(input.xp.score).toFixed(2)})` : "watching?"}</dd>
            <dt>Clicks sent</dt><dd>{runner?.clicks ?? 0}</dd>
            <dt>Sleep between clicks</dt><dd>{((runner?.config?.cooldown_ms as number) ?? cooldownMs) / 1000} s</dd>
            <dt>Last target</dt><dd>{clickTarget ? `${clickTarget.asset_id} · conf ${Number(clickTarget.confidence).toFixed(1)} · sim ${Number(clickTarget.similarity).toFixed(2)}` : "—"}</dd>
            <dt>Last error</dt><dd>{runner?.last_error ?? "—"}</dd>
          </dl>

          <div className="section-divider" />
          <div className="section-head">Target</div>
          <dl>
            <dt>HWND</dt><dd>{selectedWindow?.id ?? "—"}</dd>
            <dt>DPI</dt><dd>{input ? `${input.dpi.dpi} (×${input.dpi.scale})` : "—"}</dd>
            <dt>Backend</dt><dd>{input?.backend ?? "—"}</dd>
            <dt>Cursor (client)</dt><dd>{cursor ? `${cursor.x}, ${cursor.y}` : "—"}</dd>
            <dt>Foreground</dt><dd>{input ? (input.foreground_hwnd === Number(selectedWindow?.id) ? "target window" : `other (${input.foreground_hwnd})`) : "—"}</dd>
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
          <p className="hint">OCR prototype currently recognizes only glyphs from “Walk here”; other text is shown as —.</p>

          <div className="section-divider" />
          <div className="section-head">Detections ({frame?.detection_count ?? 0})</div>
          <div className="det-list">
            {frame?.detections.map((d, i) => (
              <div key={i} className={"det-row" + (hovered === d || isClickTarget(d) ? " active" : "")}>
                <span>{isClickTarget(d) ? "→ " : ""}{d.asset_id}</span>
                <span>{d.similarity.toFixed(2)}</span>
                <span>conf {d.confidence.toFixed(1)}</span>
              </div>
            ))}
            {!frame?.detections.length && <p className="hint">No detections.</p>}
          </div>

          <div className="section-divider" />
          <div className="section-head">Match log ({matchLog.length})</div>
          <div className="log-actions">
            <button className="quiet small" disabled={!matchLog.length} onClick={downloadLog}>Download CSV</button>
            <button className="quiet small" disabled={!matchLog.length} onClick={clearLog}>Clear</button>
          </div>
          <div className="match-log">
            {matchLog.map(e => (
              <div key={e.id} className="match-row" title={`center (${e.center[0]}, ${e.center[1]})`}>
                <span className="match-time">{e.time}</span>
                <span className="match-id">{e.assetId}</span>
                <span className="match-score">sim {e.similarity.toFixed(2)}</span>
                <span className="match-score">conf {e.confidence.toFixed(1)}</span>
              </div>
            ))}
            {!matchLog.length && <p className="hint">New matches appear here as they are first seen; positions within 46 px re-use the same track for 10 s. Download CSV to keep a session log.</p>}
          </div>

          <div className="section-divider" />
          <div className="section-head">Input events ({input?.log.length ?? 0})</div>
          <div className="match-log">
            {[...(input?.log ?? [])].reverse().slice(0, 12).map(e => (
              <div key={e.seq} className="match-row">
                <span className="match-time">{e.operation}</span>
                <span className="match-id">{e.result}</span>
                <span className="match-score">{e.error ? e.error.slice(0, 24) : e.backend}</span>
              </div>
            ))}
            {!input?.log.length && <p className="hint">No input events yet.</p>}
          </div>
        </aside>
      </div>
    </div>
  );
}
