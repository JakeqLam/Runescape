import type { MatchLogEntry } from "./useLiveRecognition";

export function MatchLogPanel({ entries, onDownload, onClear }: {
  entries: MatchLogEntry[];
  onDownload: () => void;
  onClear: () => void;
}) {
  return (
    <>
      <div className="section-divider" />
      <div className="section-head">Match log ({entries.length})</div>
      <div className="log-actions">
        <button className="quiet small" disabled={!entries.length} onClick={onDownload}>Download CSV</button>
        <button className="quiet small" disabled={!entries.length} onClick={onClear}>Clear</button>
      </div>
      <div className="match-log">
        {entries.map(e => (
          <div key={e.id} className="match-row" title={`center (${e.center[0]}, ${e.center[1]})`}>
            <span className="match-time">{e.time}</span>
            <span className="match-id">{e.assetId}</span>
            <span className="match-score">sim {e.similarity.toFixed(2)}</span>
            <span className="match-score">conf {e.confidence.toFixed(1)}</span>
          </div>
        ))}
        {!entries.length && <p className="hint">New matches appear here as they are first seen; positions within 46 px re-use the same track for 10 s. Download CSV to keep a session log.</p>}
      </div>
    </>
  );
}
