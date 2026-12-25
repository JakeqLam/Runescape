import type { DesktopWindow } from "../api";
import type { Cursor, InputState, RunnerStatus } from "./useLiveRecognition";

export function InteractionPanel({ runner, input, cooldownMs, liveClicking, loopInactive, startCountdown, clickTarget, cursor, selectedWindow }: {
  runner: RunnerStatus | undefined;
  input: InputState | null;
  cooldownMs: number;
  liveClicking: boolean;
  loopInactive: boolean;
  startCountdown: number;
  clickTarget: RunnerStatus["last_target"] | undefined;
  cursor: Cursor | undefined;
  selectedWindow: DesktopWindow | undefined;
}) {
  return (
    <>
      <div className="section-divider" />
      <div className="section-head">Click loop</div>
      <dl>
        <dt>State</dt><dd>{loopInactive ? "inactive (XP detected)" : liveClicking ? (startCountdown > 0 ? `starting in ${startCountdown}s` : "clicking") : "stopped"}</dd>
        <dt>XP box</dt><dd>{input?.xp?.xp_visible ? `XP numbers visible (score ${Number(input.xp.score ?? 0).toFixed(2)})` : input?.xp?.found ? `panel found, no digits (score ${Number(input.xp.score ?? 0).toFixed(2)})` : input?.xp?.score !== undefined ? `not seen (score ${Number(input.xp.score).toFixed(2)})` : "watching…"}</dd>
        <dt>Clicks sent</dt><dd>{runner?.clicks ?? 0}</dd>
        <dt>UpText gate</dt><dd>{input?.uptext_gate ? `${input.uptext_gate.ok ? "matched" : "waiting"} · ${input.uptext_gate.text || "no text"}${input.uptext_gate.attempts ? ` (${input.uptext_gate.attempts}/${input.uptext_gate.max_attempts ?? "?"})` : ""}` : "—"}</dd>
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
    </>
  );
}

export function InputEventList({ input }: { input: InputState | null }) {
  return (
    <>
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
    </>
  );
}
