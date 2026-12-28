"""Build the bundled chatbox OCR glyph atlas from annotated real frames.

Run from the repository root:

    uv run --locked python -m opencvbot.tools.build_chat_ocr_atlas
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

from opencvbot.chat_ocr import CANVAS_SIZE, extract_line_glyphs, pad_glyph

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CALIBRATION = (
    REPO_ROOT
    / "experiments"
    / "tutorial_island"
    / "datasets"
    / "ocr"
    / "chat_font_calibration_v1.json"
)
DEFAULT_OUTPUT = REPO_ROOT / "opencvbot" / "assets" / "chat_ocr" / "font_atlas_v1.npz"


def build_atlas(calibration_path: Path, output_path: Path) -> dict:
    calibration = json.loads(calibration_path.read_text(encoding="utf-8"))
    data_root = calibration_path.resolve().parents[2]
    templates: dict[str, list[np.ndarray]] = {}
    stats = []
    for frame_entry in calibration.get("frames", []):
        frame_path = data_root / frame_entry["path"]
        actual_sha = hashlib.sha256(frame_path.read_bytes()).hexdigest()
        if actual_sha != frame_entry.get("sha256"):
            raise ValueError(f"hash mismatch for {frame_path}")
        frame = cv2.imread(str(frame_path), cv2.IMREAD_COLOR)
        if frame is None:
            raise RuntimeError(f"could not read {frame_path}")
        crop_mode = bool(frame_entry.get("crop_mode", False))
        extracted = extract_line_glyphs(
            frame, detect_panel(frame, crop_mode), dark_threshold=100
        )
        expected_lines = list(frame_entry.get("lines", []))
        frame_stats = {
            "frame_id": frame_entry["id"],
            "extracted_lines": len(extracted),
            "expected_lines": len(expected_lines),
            "used_lines": 0,
            "skipped_lines": 0,
            "added_glyphs": 0,
        }
        if len(extracted) == len(expected_lines):
            pairs = zip(extracted, expected_lines, strict=True)
        else:
            pairs = []
            frame_stats["alignment"] = "line_count_mismatch"
        for line, expected in pairs:
            expected_chars = [char for char in expected if char != " "]
            glyphs = line["glyphs"]
            if len(glyphs) != len(expected_chars):
                frame_stats["skipped_lines"] += 1
                continue
            frame_stats["used_lines"] += 1
            for glyph, char in zip(glyphs, expected_chars, strict=True):
                padded = pad_glyph(glyph)
                bucket = templates.setdefault(char, [])
                if not any(np.array_equal(padded, existing) for existing in bucket):
                    bucket.append(padded)
                    frame_stats["added_glyphs"] += 1
        stats.append(frame_stats)
    masks = []
    chars = []
    for char in sorted(templates):
        for mask in templates[char]:
            masks.append(mask)
            chars.append(char)
    if not masks:
        raise RuntimeError("no OCR templates extracted from calibration frames")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        output_path,
        masks=np.stack(masks).astype(np.uint8),
        chars=np.array(chars, dtype="<U1"),
    )
    return {
        "output": str(output_path),
        "canvas_size": CANVAS_SIZE,
        "template_count": len(masks),
        "alphabet": sorted(templates),
        "frames": stats,
    }


def detect_panel(frame: np.ndarray, crop_mode: bool) -> tuple[int, int, int, int]:
    from opencvbot.chat_ocr import detect_panel_rect

    rect = detect_panel_rect(frame, crop_mode=crop_mode)
    if rect is None:
        raise RuntimeError("calibration frame has no detectable chatbox panel")
    return rect


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calibration", type=Path, default=DEFAULT_CALIBRATION)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    summary = build_atlas(args.calibration, args.output)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
