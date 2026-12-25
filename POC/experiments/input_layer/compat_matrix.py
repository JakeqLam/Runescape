"""Measure background/foreground message delivery against the controlled test window.

Runs only against tools/input_test_window.py (never against unrelated applications).
No physical mouse movement is performed; WindowInput uses PostMessageW.
"""
from __future__ import annotations

import ctypes
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from backend.app.input import WindowInput  # noqa: E402

user32 = ctypes.windll.user32


def spawn(log: Path, x: int, y: int, w: int, h: int, title: str, topmost: bool = False):
    log.write_text("", encoding="utf-8")
    args = [sys.executable, str(ROOT / "tools" / "input_test_window.py"), "--log", str(log),
            "--x", str(x), "--y", str(y), "--width", str(w), "--height", str(h), "--title", title]
    if topmost:
        args.append("--topmost")
    proc = subprocess.Popen(args, cwd=str(ROOT))
    deadline = time.time() + 8
    while time.time() < deadline:
        text = log.read_text(encoding="utf-8").strip()
        if text:
            return proc, json.loads(text.splitlines()[0])
        time.sleep(0.05)
    proc.terminate()
    raise RuntimeError("test window did not start")


def read_events(log: Path) -> list[dict]:
    time.sleep(0.25)
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]


def send_and_measure(hwnd: int, client_x: int, client_y: int) -> dict:
    target = WindowInput(hwnd)
    point = (client_x + 60, client_y + 60)
    target.move(*point)
    target.click("left")
    target.scroll(1)
    target.double_click("right")
    return target


def measure(hwnd: int, ready: dict, log: Path) -> dict:
    log.write_text("", encoding="utf-8")
    error = None
    try:
        send_and_measure(hwnd, ready["client_x"], ready["client_y"])
    except Exception as exc:  # noqa: BLE001
        error = f"{type(exc).__name__}: {exc}"
    events = sorted({e["type"] for e in read_events(log) if e["type"] != "ready"})
    return {"events": events, "error": error}


def main() -> None:
    results = {}

    # 1. Foreground
    log1 = OUT / "_win1.jsonl"
    proc1, ready1 = spawn(log1, 200, 200, 420, 300, "Vision Test Primary")
    time.sleep(0.3)
    user32.SetForegroundWindow(ready1["hwnd"])
    results["foreground"] = measure(ready1["hwnd"], ready1, log1)

    # 2. Unfocused: another window is foreground.
    log2 = OUT / "_win2.jsonl"
    proc2, ready2 = spawn(log2, 700, 300, 420, 300, "Vision Test Other")
    time.sleep(0.3)
    user32.SetForegroundWindow(ready2["hwnd"])
    results["unfocused"] = measure(ready1["hwnd"], ready1, log1)

    # 3. Partially obscured: topmost other window covers the left half.
    log3 = OUT / "_win3.jsonl"
    proc3, ready3 = spawn(log3, 200, 200, 220, 300, "Vision Test Obscurer Partial", topmost=True)
    time.sleep(0.4)
    results["partially_obscured"] = measure(ready1["hwnd"], ready1, log1)

    # 4. Fully obscured: topmost window covers the whole primary window.
    log4 = OUT / "_win4.jsonl"
    proc4, ready4 = spawn(log4, 180, 180, 500, 360, "Vision Test Obscurer Full", topmost=True)
    time.sleep(0.4)
    results["fully_obscured"] = measure(ready1["hwnd"], ready1, log1)

    # 5. Minimized
    user32.ShowWindow(ready1["hwnd"], 6)  # SW_MINIMIZE
    time.sleep(0.4)
    results["minimized"] = measure(ready1["hwnd"], ready1, log1)

    for p in (proc1, proc2, proc3, proc4):
        p.terminate()
    report = {
        "note": "WindowInput.PostMessageW against controlled Win32 test window; no physical mouse input.",
        "events_probed": ["move", "lbutton_down/up", "wheel", "rbutton_down/up"],
        "received_events": results,
        "matrix": {state: ("rejected: " + r["error"] if r["error"] else
                           ("received" if len(r["events"]) >= 4 else ("partial" if r["events"] else "none")))
                   for state, r in results.items()},
    }
    (OUT / "compat_matrix.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
