import type { RecFrame, RecTimings } from "./useLiveRecognition";

export function InspectorMetrics({ frame, streaming, captureFps, recognitionFps, timings }: {
  frame: RecFrame | null;
  streaming: boolean;
  captureFps: number;
  recognitionFps: number;
  timings: RecTimings;
}) {
  return (
    <>
      <div className="section-head">Recognizer metrics</div>
      <div className="metrics">
        <div><span>Capture FPS</span><strong>{streaming ? captureFps.toFixed(1) : "—"}</strong></div>
        <div><span>Recognition FPS</span><strong>{streaming ? recognitionFps.toFixed(1) : "—"}</strong></div>
        <div><span>Matches</span><strong>{frame?.detection_count ?? "—"}</strong></div>
        <div><span>Recognition</span><strong>{frame ? frame.recognition_ms.toFixed(0) + " ms" : "—"}</strong></div>
      </div>
      <p className="hint">Profile: proposals {timings.propose_ms?.toFixed(0) ?? "—"} ms · features {timings.features_ms?.toFixed(0) ?? "—"} ms · post {timings.post_ms?.toFixed(0) ?? "—"} ms · capture {frame?.capture_ms.toFixed(0) ?? "—"} ms · frame {frame?.elapsed_ms.toFixed(0) ?? "—"} ms</p>
    </>
  );
}
