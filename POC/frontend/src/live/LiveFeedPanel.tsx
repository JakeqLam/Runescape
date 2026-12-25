import type { InputState } from "./useLiveRecognition";

export function LiveFeedPanel({ input }: { input: InputState | null }) {
  const session = input?.session;
  const feed = [...(session?.feed ?? [])].reverse().slice(0, 24);
  const timeOf = (t: number) => new Date(t * 1000).toLocaleTimeString([], { hour12: false });
  return (
    <>
      <div className="section-divider" />
      <div className="section-head">Goblin session feed</div>
      <dl>
        <dt>Goblins killed (est.)</dt><dd>{session?.kills ?? 0}</dd>
        <dt>XP gained</dt><dd>{session?.xp_gained ?? 0}</dd>
        <dt>Attacks sent</dt><dd>{session?.attacks ?? 0}</dd>
        <dt>Bones looted</dt><dd>{session?.looted_bones ?? 0}</dd>
        <dt>Gate rejected</dt><dd>{session?.gate_rejected ?? 0} / {session?.gate_attempts ?? 0}</dd>
        <dt>Break</dt><dd>{session?.break_active ? (session.break_until ? `active (until ${timeOf(session.break_until)})` : "active") : "none"}</dd>
      </dl>
      <div className="match-log feed-log">
        {feed.length ? feed.map(event => (
          <div key={event.seq} className="feed-row">
            <span className="match-time">{timeOf(event.time)}</span>
            <span className={"feed-tag feed-" + event.type}>{event.type}</span>
            <span className="feed-message">{event.message}</span>
          </div>
        )) : <p className="hint">No session events yet.</p>}
      </div>
    </>
  );
}
