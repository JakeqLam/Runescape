import { useLiveRecognition } from "./live/useLiveRecognition";
import { InspectorMetrics } from "./live/InspectorMetrics";
import { InputEventList, InteractionPanel } from "./live/InteractionPanel";
import { LiveFeedPanel } from "./live/LiveFeedPanel";
import { MatchLogPanel } from "./live/MatchLogPanel";

const windowKey = (w: { id: string; pid: number }) => w.id + ":" + w.pid;

export function LiveRecognition({ close }: { close: () => void }) {
  const {
    windows, selected, selectWindow, selectedWindow, streaming, setStreaming, frame, input, error, message,
    captureFps, recognitionFps, timings, frames, matchLog, minConfidence, setMinConfidence, cooldownMs,
    setCooldownMs, remoteInput, setRemoteInput, requireUptext, setRequireUptext, autoResume, setAutoResume,
    breaksEnabled, setBreaksEnabled, lootBones, setLootBones,
    anchorX, setAnchorX, anchorY, setAnchorY, busy, loading, runner, liveClicking, loopInactive, startCountdown,
    cursor, hovered, clickTarget, isClickTarget, discover, startClicking, stopAll, clearLog, downloadLog,
  } = useLiveRecognition();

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
          <select id="live-window" value={selected} disabled={liveClicking} onChange={e => { setStreaming(false); selectWindow(e.target.value); }}>
            <option value="">Choose a window…</option>
            {windows.map(w => <option key={windowKey(w)} value={windowKey(w)}>{w.title}{w.minimized ? " (minimized)" : ""} · {w.pid}</option>)}
          </select>
          {selectedWindow?.minimized && <div className="notice">Restore the selected window before capturing.</div>}

          <div className="section-divider" />
          <div className="section-head">Clicking</div>
          <button className="primary full" disabled={!selectedWindow || busy || liveClicking} onClick={() => void startClicking()}>
            {loopInactive ? "Inactive — press Stop" : liveClicking ? (startCountdown > 0 ? `Starting in ${startCountdown} s…` : "Clicking goblins…") : "Start clicking goblins"}
          </button>
          <button className="secondary full" disabled={(!streaming && !liveClicking && !input?.armed) || busy} onClick={() => void stopAll()}>Stop</button>
          <div className="notice">
            {loopInactive
              ? `Inactive: ${runner?.inactive_reason ?? "XP detected"} — script sleeping and not clicking. Press Stop to reset.`
              : liveClicking
                ? (startCountdown > 0
                  ? `Starting in ${startCountdown} s — switch to RuneLite now and keep it foreground.`
                  : (runner?.last_error
                    ? `Loop: ${runner.last_error}`
                    : `Live: ${runner?.clicks ?? 0} click(s) sent · sleeping ${(cooldownMs / 1000).toFixed(0)} s between clicks. Watching XP box for numbers.`))
                : "One click arms input, waits 3 s so you can switch to RuneLite, then hovers each highest-confidence goblin, checks the Attack Goblin UpText and clicks once every 10 s. XP in the tracker pauses/inactivates the script; with auto-resume it resumes after the XP box clears."}
          </div>
          <div className="inline-inputs">
            <label>Min confidence <input type="number" step={0.5} value={minConfidence} disabled={liveClicking} onChange={e => setMinConfidence(+e.target.value)} /></label>
            <label>Sleep between clicks (ms) <input type="number" min={1000} step={500} value={cooldownMs} disabled={liveClicking} onChange={e => setCooldownMs(Math.max(1000, +e.target.value || 10000))} /></label>
          </div>
          <div className="inline-inputs">
            <label>Anchor X (client px, optional) <input type="number" min={0} value={anchorX} disabled={liveClicking} onChange={e => setAnchorX(e.target.value)} /></label>
            <label>Anchor Y (client px, optional) <input type="number" min={0} value={anchorY} disabled={liveClicking} onChange={e => setAnchorY(e.target.value)} /></label>
          </div>
          <label className="check-row"><input type="checkbox" checked={remoteInput} disabled={liveClicking} onChange={e => setRemoteInput(e.target.checked)} /> Remote input (window messages for clicks; RuneLite must be foreground with pointer inside)</label>
          <label className="check-row"><input type="checkbox" checked={requireUptext} disabled={liveClicking} onChange={e => setRequireUptext(e.target.checked)} /> Require ?Attack Goblin? UpText before clicking</label>
          <label className="check-row"><input type="checkbox" checked={autoResume} disabled={liveClicking} onChange={e => setAutoResume(e.target.checked)} /> Auto-resume after XP box clears</label>
          <label className="check-row"><input type="checkbox" checked={breaksEnabled} disabled={liveClicking} onChange={e => setBreaksEnabled(e.target.checked)} /> Human-like random breaks (45?120s interval, 2?6s duration)</label>
          <label className="check-row"><input type="checkbox" checked={lootBones} disabled={liveClicking} onChange={e => setLootBones(e.target.checked)} /> Loot bones after kills (UpText-gated)</label>
          <button className="quiet full" disabled={!selectedWindow || liveClicking} onClick={() => setStreaming((s: boolean) => !s)}>{streaming ? "Pause live preview" : "Preview live only (no clicks)"}</button>
          <p className="hint">Live preview updates ~4 FPS. The click loop runs in Python and continues even when the browser is behind RuneLite. Remote window clicks require RuneLite foreground with the pointer inside the client; the UpText gate still uses desktop hover.</p>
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
          <InspectorMetrics frame={frame} streaming={streaming} captureFps={captureFps} recognitionFps={recognitionFps} timings={timings} />
          <InteractionPanel runner={runner} input={input} cooldownMs={cooldownMs} liveClicking={liveClicking}
            loopInactive={loopInactive} startCountdown={startCountdown} clickTarget={clickTarget} cursor={cursor}
            selectedWindow={selectedWindow} />
          <LiveFeedPanel input={input} />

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

          <MatchLogPanel entries={matchLog} onDownload={downloadLog} onClear={clearLog} />
          <InputEventList input={input} />
        </aside>
      </div>
    </div>
  );
}
