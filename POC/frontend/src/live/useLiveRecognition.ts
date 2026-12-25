import { useCallback, useEffect, useRef, useState } from "react";
import { request, type Bounds, type DesktopWindow } from "../api";

export type Detection = {
  bbox: [number, number, number, number];
  center: [number, number];
  asset_id: string;
  similarity: number;
  confidence: number;
};
export type Cursor = { x: number; y: number; inside: boolean } | null;
export type Ocr = { text: string; confidence: number; recognized: boolean; region: number[]; crop: string; elapsed_ms: number };
export type RecTimings = { propose_ms?: number; features_ms?: number; post_ms?: number; total_ms?: number };
export type RecFrame = {
  image: string; width: number; height: number; bounds: Bounds;
  capture_ms: number; encode_ms: number; recognition_ms: number; ocr_ms: number; elapsed_ms: number;
  detection_count: number; detections: Detection[]; cursor: Cursor; ocr: Ocr;
  recognition_timings?: RecTimings;
};
export type InputEvent = { seq: number; time: number; backend: string; operation: string; result: string; sent: boolean; dry_run: boolean; error: string | null; resolved: Record<string, unknown> | null };
export type RunnerStatus = {
  running: boolean; clicks: number; plans: number; attempts: number;
  last_target: { bbox?: number[]; asset_id?: string; confidence?: number; similarity?: number } | null;
  last_error: string | null; started_at: number | null; config: Record<string, unknown>;
  inactive?: boolean; inactive_reason?: string | null;
};
export type XpState = { found?: boolean; xp_visible?: boolean; score?: number; digits_pixels?: number; bbox?: number[] | null };
export type FeedEvent = { seq: number; time: number; type: string; message: string; [key: string]: unknown };
export type GoblinSession = {
  started_at?: number; attacks: number; plans: number; gate_attempts: number; gate_rejected: number;
  gate_matched: number; xp_base?: number | null; xp_current?: number | null; xp_gained: number;
  kills: number; kill_xp?: number; breaks_taken?: number; break_active?: boolean;
  break_until?: number | null; looted_bones?: number; loot_misses?: number; feed: FeedEvent[];
};
export type InputState = {
  armed: boolean; dry_run: boolean; backend: "desktop" | "window";
  log: InputEvent[]; runner: RunnerStatus; xp?: XpState; session?: GoblinSession | null;
  uptext_gate?: { ok: boolean; text: string; attack_goblin: boolean; confidence: number; attempts?: number; max_attempts?: number; bbox?: number[] } | null;
  foreground_hwnd: number; cursor: { x: number; y: number } | null;
  dpi: { dpi: number; scale: number; aware: boolean };
};
export type MatchLogEntry = { id: number; time: string; assetId: string; confidence: number; similarity: number; center: [number, number] };

const windowKey = (w: DesktopWindow) => w.id + ":" + w.pid;
const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));
export const LIVE_FPS = 4;
const TRACK_RADIUS_PX = 46;
const TRACK_TTL_MS = 10000;
const MAX_LOG_ENTRIES = 400;

export function useLiveRecognition() {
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
  const [remoteInput, setRemoteInput] = useState(false);
  const [requireUptext, setRequireUptext] = useState(true);
  const [autoResume, setAutoResume] = useState(true);
  const [breaksEnabled, setBreaksEnabled] = useState(true);
  const [lootBones, setLootBones] = useState(true);
  const [anchorX, setAnchorX] = useState("");
  const [anchorY, setAnchorY] = useState("");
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
        const recent = tracks.current.filter(t => nowMs - t.seen <= TRACK_TTL_MS);
        const fresh: MatchLogEntry[] = [];
        for (const d of f.detections) {
          const cx = d.center[0], cy = d.center[1];
          const track = recent.find(t => Math.hypot(t.x - cx, t.y - cy) <= TRACK_RADIUS_PX);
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
        if (fresh.length) setMatchLog(log => [...fresh.reverse(), ...log].slice(0, MAX_LOG_ENTRIES));

        if (!cancelled) timer = setTimeout(sample, Math.max(0, 1000 / LIVE_FPS - (performance.now() - started)));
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
      await request("/input/config", { method: "POST", headers, body: JSON.stringify({ dry_run: false, armed: false, backend: remoteInput ? "window" : "desktop" }) });
      await request("/input/config", { method: "POST", headers, body: JSON.stringify({ armed: true }) });
      await request("/input/goblin/start", {
        method: "POST", headers,
        body: JSON.stringify({
          window_id, pid: Number(pidText), min_confidence: minConfidence,
          cooldown_ms: Math.max(1000, cooldownMs), max_clicks: null, poll_ms: 150, start_delay_ms: 3000,
          require_uptext: requireUptext, auto_resume: autoResume, resume_quiet_ms: 3000,
          breaks_enabled: breaksEnabled, loot_bones: lootBones,
          anchor_client_x: anchorX.trim() === "" ? null : Number(anchorX),
          anchor_client_y: anchorY.trim() === "" ? null : Number(anchorY),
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

  function selectWindow(key: string) {
    setSelected(key); setFrame(null); setError(""); setMessage("");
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

  return {
    windows, selected, selectWindow, selectedWindow, streaming, setStreaming, frame, input, error, message,
    captureFps, recognitionFps, timings, frames, matchLog, minConfidence, setMinConfidence, cooldownMs,
    setCooldownMs, remoteInput, setRemoteInput, requireUptext, setRequireUptext, autoResume, setAutoResume,
    breaksEnabled, setBreaksEnabled, lootBones, setLootBones,
    anchorX, setAnchorX, anchorY, setAnchorY, busy, loading, runner, liveClicking, loopInactive, startCountdown, cursor, hovered,
    clickTarget, isClickTarget, discover, startClicking, stopAll, clearLog, downloadLog,
  };
}
