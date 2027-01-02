"""Shared RuneLite client/session detection infrastructure.

This module is the single source of truth for login-screen classification,
session-state interpretation, client/window selection and canvas geometry.  It
is shared by the OpenCVBot login handler, the QH-002 world observer and the
standalone Tutorial Island application without importing any application UI
or configuration.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np

#: UI click locations as fractions of the game canvas (left of the RuneLite sidebar).
CLICK_RATIOS = {
    "disconnect_ok": (0.500, 0.598),
    "play_now": (0.500, 0.523),
    "lobby_play": (0.500, 0.688),
    "logout_door": (0.842, 0.962),
    "minimap_x": (0.969, 0.032),
    "logout": (0.841, 0.863),
}

REGIONS = {
    "play_button": (0.36, 0.46, 0.64, 0.59),
    "lobby_button": (0.35, 0.60, 0.65, 0.77),
    # Resizable layout anchors the red logout button near the bottom-right;
    # fixed-classic places the same button at y ~.83-.89, just above the tabs.
    "logout_button": (0.74, 0.80, 0.96, 0.93),
    "logout_button_fixed": (0.74, 0.82, 0.94, 0.90),
    "welcome": (0.27, 0.31, 0.70, 0.42),
}

AUTH_STATES = (
    "play_now",
    "disconnected",
    "connecting",
    "lobby",
    "in_game",
    "logout_panel",
    "logout_panel_locked",
    "login_choice",
    "unknown",
)

LOGGED_IN_STATES = frozenset({"in_game", "logout_panel", "logout_panel_locked"})
LOGGED_OUT_STATES = frozenset({"play_now", "disconnected", "lobby", "login_choice"})
EXPLICIT_VISUAL_STATES = frozenset(
    {
        "play_now",
        "disconnected",
        "lobby",
        "logout_panel",
        "logout_panel_locked",
        "in_game",
    }
)

# An OSRS in-game canvas is dominated by the warm/green world palette (grass,
# earth, stone, wood), including fixed-classic Tutorial Island rooms where the
# legacy yellow-region threshold can be absent.  Real login/choice/disconnect
# screens are predominantly cool/desaturated blue-grey art.
IN_GAME_WARM_FRACTION = 0.35
IN_GAME_MIN_BRIGHTNESS = 40.0

STATE_CONFIDENCE = {
    "in_game": 0.9,
    "logout_panel": 0.8,
    "logout_panel_locked": 0.8,
    "play_now": 0.9,
    "lobby": 0.9,
    "disconnected": 0.75,
    "login_choice": 0.75,
    "connecting": 0.0,
    "unknown": 0.0,
}

AUTHENTICATION_GUIDANCE = {
    "play_now": (
        "Logged out at the Play Now screen. Use the user-initiated Log in "
        "button to click Play Now / Click Here To Play; credentials are never "
        "entered by this app."
    ),
    "disconnected": (
        "Disconnected dialog detected. Dismiss it and retry the login flow "
        "(user-initiated); credentials remain manual."
    ),
    "connecting": "Client is connecting or loading; wait for the screen to settle.",
    "lobby": (
        "Logged-out lobby detected. Use the user-initiated login action to "
        "click Click Here To Play."
    ),
    "login_choice": (
        "Legacy New User / Existing User screen detected. Complete Jagex "
        "Account authentication manually in RuneLite; this app never handles "
        "account credentials."
    ),
    "in_game": "Character is logged in and in game.",
    "logout_panel": (
        "Character is logged in with the logout/world-switcher panel open."
    ),
    "logout_panel_locked": (
        "Character is logged in with the logout panel open, but the logout "
        "button is disabled (usually the 10 second post-combat logout delay)."
    ),
    "unknown": (
        "Unrecognized authentication/game screen. Capture a fresh frame or "
        "complete authentication manually."
    ),
}


def detect_canvas_width(image: np.ndarray) -> int:
    """Find the game canvas width, excluding the dark RuneLite sidebar on the right."""
    if not isinstance(image, np.ndarray) or image.ndim != 3 or image.shape[1] == 0:
        return 0
    width = int(image.shape[1])
    dark_columns = (image.max(axis=2) < 55).mean(axis=0)
    start = width
    while start > 0 and dark_columns[start - 1] >= 0.55:
        start -= 1
    if 0 < start < width and width - start >= max(80, int(width * 0.12)):
        return start
    return width


def _region_fractions(
    image: np.ndarray,
    canvas_width: int,
    region: tuple[float, float, float, float],
) -> dict[str, float]:
    height = int(image.shape[0])
    fx0, fy0, fx1, fy1 = region
    x0 = max(0, min(canvas_width, round(fx0 * canvas_width)))
    x1 = max(x0, min(canvas_width, round(fx1 * canvas_width)))
    y0 = max(0, min(height, round(fy0 * height)))
    y1 = max(y0, min(height, round(fy1 * height)))
    patch = image[y0:y1, x0:x1]
    if patch.size == 0:
        return {"white": 0.0, "yellow": 0.0, "red": 0.0, "mean_v": 0.0}
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    hue, sat, val = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    white = ((sat < 50) & (val > 170)).mean()
    yellow = ((hue >= 18) & (hue <= 38) & (sat > 100) & (val > 120)).mean()
    red = (((hue <= 10) | (hue >= 170)) & (sat > 100) & (val > 50)).mean()
    return {
        "white": round(float(white), 4),
        "yellow": round(float(yellow), 4),
        "red": round(float(red), 4),
        "mean_v": round(float(val.mean()), 1),
    }


def screen_features(
    image: np.ndarray, canvas_width: int | None = None
) -> dict[str, Any]:
    """Return compact colour-region features used by :func:`detect_auth_state`."""
    cw = int(canvas_width) if canvas_width is not None else detect_canvas_width(image)
    cw = max(1, min(cw, int(image.shape[1])))
    canvas_hsv = cv2.cvtColor(image[:, :cw], cv2.COLOR_BGR2HSV)
    hue = canvas_hsv[:, :, 0]
    sat = canvas_hsv[:, :, 1]
    val = canvas_hsv[:, :, 2]
    warm_fraction = float(((hue >= 8) & (hue <= 90) & (sat >= 60) & (val >= 40)).mean())
    return {
        "canvas_width": cw,
        "mean_brightness": round(float(val.mean()), 1),
        "warm_fraction": round(warm_fraction, 4),
        **{
            name: _region_fractions(image, cw, region)
            for name, region in REGIONS.items()
        },
    }


def _auth_state_from_features(features: dict[str, Any]) -> str:
    play = features["play_button"]
    lobby = features["lobby_button"]
    logout = features["logout_button"]
    logout_fixed = features.get("logout_button_fixed", logout)
    welcome = features["welcome"]
    button_features = [
        region for region in (logout, logout_fixed) if region["red"] >= 0.20
    ]
    if button_features:
        if any(region["white"] >= 0.015 for region in button_features):
            return "logout_panel"
        return "logout_panel_locked"
    if lobby["red"] >= 0.45:
        return "lobby"
    if play["white"] >= 0.015 and play["yellow"] < 0.05 and play["red"] < 0.05:
        return (
            "play_now"
            if welcome["yellow"] >= 0.0003 or play["yellow"] >= 0.005
            else "disconnected"
        )
    if (
        logout["red"] < 0.05
        and logout_fixed["red"] < 0.05
        and (
            play["yellow"] >= 0.08
            or lobby["yellow"] >= 0.08
            or welcome["yellow"] >= 0.08
        )
    ):
        return "in_game"
    if (
        features["mean_brightness"] >= 60
        and play["red"] < 0.05
        and lobby["red"] < 0.05
        and logout["red"] < 0.05
        and logout_fixed["red"] < 0.05
        and play["yellow"] >= 0.01
        and play["white"] < 0.01
        and lobby["white"] >= 0.05
    ):
        # Legacy RuneLite login choice (New User / Existing User) is bright
        # with yellow header text but no white Play Now button.  It is not a
        # connecting state; Jagex-account auth or manual credentials are needed.
        return "login_choice"
    if (
        logout["red"] < 0.20
        and features.get("warm_fraction", 0.0) >= IN_GAME_WARM_FRACTION
        and features["mean_brightness"] >= IN_GAME_MIN_BRIGHTNESS
    ):
        return "in_game"
    if (
        features["mean_brightness"] >= 60
        and play["red"] < 0.05
        and lobby["red"] < 0.05
        and logout["red"] < 0.05
    ):
        return "connecting"
    return "unknown"


def detect_auth_state(image: np.ndarray, canvas_width: int | None = None) -> str:
    """Classify the current RuneLite authentication/game screen."""
    return _auth_state_from_features(screen_features(image, canvas_width))


@dataclass(frozen=True)
class SessionState:
    """Canonical visual/feed-combined RuneLite session state."""

    visual_state: str
    effective_state: str
    logged_in: bool | None
    confidence: float = 0.0
    canvas_width: int | None = None
    mean_brightness: float | None = None
    feed_used: bool = False
    diagnostics: tuple[str, ...] = ()

    @property
    def guidance(self) -> str:
        return authentication_guidance(self.effective_state)

    @property
    def label(self) -> str:
        login = (
            "logged_in"
            if self.logged_in is True
            else "logged_out"
            if self.logged_in is False
            else "unknown"
        )
        return f"{self.effective_state} ({login})"

    def to_dict(self) -> dict[str, Any]:
        return {
            "visual_state": self.visual_state,
            "effective_state": self.effective_state,
            "logged_in": self.logged_in,
            "confidence": self.confidence,
            "canvas_width": self.canvas_width,
            "mean_brightness": self.mean_brightness,
            "feed_used": self.feed_used,
            "label": self.label,
            "guidance": self.guidance,
            "diagnostics": list(self.diagnostics),
        }


def authentication_guidance(state: str | SessionState) -> str:
    key = state.effective_state if isinstance(state, SessionState) else str(state)
    return AUTHENTICATION_GUIDANCE.get(key, AUTHENTICATION_GUIDANCE["unknown"])


def resolve_effective_state(visual: str, snapshot: Any | None = None) -> str:
    """Combine visual classification with fresh Target Lens game-state hints.

    A direct visual state (including ``in_game``) always wins; the feed only
    fills in an ``unknown``/``connecting`` visual result.  This prevents a
    transient ``CONNECTION_LOST`` feed value from overriding an already-rendered
    in-game frame while the client is transitioning.
    """
    if visual in EXPLICIT_VISUAL_STATES:
        return visual
    if snapshot is not None:
        if getattr(snapshot, "logged_in", False):
            return "in_game"
        if getattr(snapshot, "game_state", None) == "CONNECTION_LOST":
            return "disconnected"
        if getattr(snapshot, "game_state", None) in {
            "LOGGING_IN",
            "LOADING",
            "HOPPING",
        }:
            return "connecting"
    return visual


def classify_session_state(
    visual_state: str,
    *,
    snapshot: Any | None = None,
    canvas_width: int | None = None,
    mean_brightness: float | None = None,
) -> SessionState:
    effective = resolve_effective_state(visual_state, snapshot)
    if effective in LOGGED_IN_STATES:
        logged_in: bool | None = True
    elif effective in LOGGED_OUT_STATES:
        logged_in = False
    else:
        logged_in = None
    confidence = STATE_CONFIDENCE.get(effective, 0.0)
    feed_used = bool(snapshot is not None and effective != visual_state)
    diagnostics = [
        f"visual_state={visual_state}",
        f"effective_state={effective}",
        (
            "state_mapped_from_pixel_regions"
            if feed_used
            else "state_from_visual_or_feed"
        ),
    ]
    if logged_in is None:
        diagnostics.append("indeterminate_state_abstained")
    return SessionState(
        visual_state=visual_state,
        effective_state=effective,
        logged_in=logged_in,
        confidence=confidence,
        canvas_width=canvas_width,
        mean_brightness=mean_brightness,
        feed_used=feed_used,
        diagnostics=tuple(diagnostics),
    )


def detect_session_state(
    frame: np.ndarray,
    *,
    snapshot: Any | None = None,
    canvas_width: int | None = None,
) -> SessionState:
    features = screen_features(frame, canvas_width)
    visual = _auth_state_from_features(features)
    return classify_session_state(
        visual,
        snapshot=snapshot,
        canvas_width=int(features["canvas_width"]),
        mean_brightness=float(features["mean_brightness"]),
    )


def auth_click_point(
    key: str, canvas_width: int, canvas_height: int
) -> tuple[int, int]:
    """Return the canvas-local click point for a named authentication control."""
    if key not in CLICK_RATIOS:
        raise KeyError(f"Unknown auth click target: {key}")
    fx, fy = CLICK_RATIOS[key]
    return (
        max(0, min(canvas_width - 1, round(fx * canvas_width))),
        max(0, min(canvas_height - 1, round(fy * canvas_height))),
    )


@dataclass(frozen=True)
class GameClient:
    """One visible RuneLite/OSRS game window descriptor."""

    hwnd: int
    title: str
    pid: int
    rect: tuple[int, int, int, int]
    character: str | None = None

    @property
    def label(self) -> str:
        return f"PID {self.pid} | {self.title} | {self.rect[2]}x{self.rect[3]}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "hwnd": self.hwnd,
            "title": self.title,
            "pid": self.pid,
            "rect": list(self.rect),
            "character": self.character,
            "label": self.label,
        }


def list_game_clients() -> list[GameClient]:
    """List visible game windows using the shared OpenCVBot window manager."""
    from opencvbot import win32

    clients: list[GameClient] = []
    for hwnd, title, pid, rect in win32.list_game_windows():
        clients.append(
            GameClient(
                hwnd=int(hwnd),
                title=str(title),
                pid=int(pid),
                rect=(int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3])),
                character=win32.game_window_character(str(title)),
            )
        )
    return clients


def select_game_client(
    clients: list[GameClient] | tuple[GameClient, ...],
    *,
    hwnd: int | None = None,
    pid: int | None = None,
    title: str | None = None,
    title_hint: str | None = None,
) -> GameClient | None:
    """Select a game client by hwnd, PID, exact title or title substring."""
    if hwnd is not None:
        wanted_hwnd = int(hwnd)
        return next((item for item in clients if item.hwnd == wanted_hwnd), None)
    if pid is not None:
        wanted_pid = int(pid)
        return next((item for item in clients if item.pid == wanted_pid), None)
    if title is not None:
        return next((item for item in clients if item.title == title), None)
    if title_hint:
        hint = title_hint.lower()
        return next((item for item in clients if hint in item.title.lower()), None)
    return clients[0] if clients else None


def target_feed_for_client(client: GameClient | None) -> Any | None:
    """Optional read-only TargetFeed filtered to this client's character."""
    if client is None:
        return None
    from opencvbot.plugin_feed import TargetFeed

    return TargetFeed(max_age=5.0, player_name=client.character)


def canvas_geometry(
    hwnd: int | None,
    frame: np.ndarray,
    snapshot: Any | None = None,
) -> tuple[int, int, int, int]:
    """Return ``(origin_x, origin_y, width, height)`` for the game canvas.

    The real AWT canvas child is authoritative on Windows; Target Lens feed
    geometry is only a fallback when no live canvas child is found.
    """
    from opencvbot import win32

    frame_h, frame_w = int(frame.shape[0]), int(frame.shape[1])
    if hwnd is not None and win32.IS_WINDOWS:
        try:
            canvas = win32.find_game_canvas(int(hwnd))
        except Exception:  # noqa: BLE001 - best-effort geometry lookup
            canvas = None
        if canvas is not None:
            left, top, width, height = win32.capture_space_rect(
                int(hwnd), (canvas[1], canvas[2], canvas[3], canvas[4])
            )
            if 0 < width <= frame_w and 0 < height <= frame_h:
                if (
                    snapshot is not None
                    and getattr(snapshot, "canvas_screen", None) is not None
                    and 0 < int(getattr(snapshot, "canvas_w", 0) or 0) <= frame_w
                    and 0 < int(getattr(snapshot, "canvas_h", 0) or 0) <= frame_h
                    and abs(left - int(snapshot.canvas_screen[0])) <= 3
                    and abs(top - int(snapshot.canvas_screen[1])) <= 3
                    and abs(width - int(snapshot.canvas_w)) <= 3
                    and abs(height - int(snapshot.canvas_h)) <= 3
                ):
                    # Same canvas, but the feed carries the exact logical size
                    # (avoids a 1 px DPI rounding difference in physical rects).
                    return (
                        int(snapshot.canvas_screen[0]),
                        int(snapshot.canvas_screen[1]),
                        int(snapshot.canvas_w),
                        int(snapshot.canvas_h),
                    )
                return int(left), int(top), int(width), int(height)
    if (
        snapshot is not None
        and getattr(snapshot, "canvas_screen", None) is not None
        and 0 < int(getattr(snapshot, "canvas_w", 0) or 0) <= frame_w
        and 0 < int(getattr(snapshot, "canvas_h", 0) or 0) <= frame_h
    ):
        return (
            int(snapshot.canvas_screen[0]),
            int(snapshot.canvas_screen[1]),
            int(snapshot.canvas_w),
            int(snapshot.canvas_h),
        )
    if hwnd is not None and win32.IS_WINDOWS:
        try:
            rect = win32.get_client_rect(int(hwnd))
        except Exception:  # noqa: BLE001 - best-effort geometry lookup
            rect = None
        if rect is not None:
            frame_origin = win32.capture_space_rect(int(hwnd), rect)
            return (
                int(frame_origin[0]),
                int(frame_origin[1]),
                detect_canvas_width(frame),
                frame_h,
            )
    return 0, 0, detect_canvas_width(frame), frame_h


def canvas_view(
    frame: np.ndarray,
    geometry: tuple[int, int, int, int],
    hwnd: int | None = None,
) -> np.ndarray:
    """Crop a captured client frame to the game canvas when geometry is known."""
    from opencvbot import win32

    origin_x, origin_y, width, height = geometry
    local_x, local_y = int(origin_x), int(origin_y)
    if hwnd is not None and win32.IS_WINDOWS:
        try:
            rect = win32.get_client_rect(int(hwnd))
        except Exception:  # noqa: BLE001 - offline tests / fake hwnd
            rect = None
        if rect is not None:
            frame_origin = win32.capture_space_rect(int(hwnd), rect)
            local_x -= int(frame_origin[0])
            local_y -= int(frame_origin[1])
    frame_h, frame_w = int(frame.shape[0]), int(frame.shape[1])
    if (
        width > 0
        and height > 0
        and 0 <= local_x
        and 0 <= local_y
        and local_x + width <= frame_w
        and local_y + height <= frame_h
    ):
        return frame[local_y : local_y + height, local_x : local_x + width]
    return frame


def analyze_window_frame(
    frame: np.ndarray,
    hwnd: int | None,
    snapshot: Any | None = None,
    *,
    geometry: tuple[int, int, int, int] | None = None,
) -> tuple[tuple[int, int, int, int], SessionState]:
    """Resolve canvas geometry and shared session state from one frame."""
    resolved_geometry = (
        geometry if geometry is not None else canvas_geometry(hwnd, frame, snapshot)
    )
    view = canvas_view(frame, resolved_geometry, hwnd)
    if view is frame:
        state = detect_session_state(
            frame, snapshot=snapshot, canvas_width=resolved_geometry[2]
        )
    else:
        state = detect_session_state(
            view, snapshot=snapshot, canvas_width=view.shape[1]
        )
    return resolved_geometry, state


def probe_window_session(
    hwnd: int,
    *,
    feed: Any | None = None,
    capture: Any | None = None,
) -> SessionState:
    """Read one frame from a live window and classify shared session state.

    Read-only: this never sends input, moves the mouse or launches RuneLite.
    """
    from opencvbot import win32

    frame = None
    if capture is not None:
        frame = capture.grab()
    else:
        frame = win32.capture_window(int(hwnd))
    if frame is None:
        raise RuntimeError(f"could not capture window hwnd={hwnd}")
    snapshot = None
    if feed is not None:
        try:
            snapshot = feed.read()
        except Exception:  # noqa: BLE001 - optional telemetry must not break probe
            snapshot = None
    _, state = analyze_window_frame(frame, int(hwnd), snapshot)
    return state


@dataclass(frozen=True)
class SessionRedactionResult:
    frame: np.ndarray
    redacted: bool
    reason: str
    regions: tuple[tuple[int, int, int, int], ...] = field(default_factory=tuple)


def redact_login_identity(
    frame: np.ndarray,
    state: SessionState,
    geometry: tuple[int, int, int, int],
) -> SessionRedactionResult:
    """Redact the character-name strip under Play Now on login captures.

    Credentials (passwords/tokens) are never requested or handled by this
    project; this prevents account display names under the Play Now button from
    entering recorded/sample frames.  Only the known login-screen character
    strip is painted with sampled button-background pixels.
    """
    if state.effective_state != "play_now" or not isinstance(frame, np.ndarray):
        return SessionRedactionResult(frame, False, "not_play_now")
    height, width = frame.shape[:2]
    # Canvas-relative box measured from the real 765x503 login layout; it covers
    # the character line below the Play Now label, not the button label itself.
    origin_x, origin_y, canvas_w, canvas_h = geometry
    if canvas_w <= 0 or canvas_h <= 0:
        return SessionRedactionResult(frame, False, "no_canvas_geometry")
    # Convert canvas screen geometry to frame-local coordinates.  When the frame
    # is already cropped to canvas, origin corresponds to frame (0,0); callers
    # pass adjust_geometry accordingly in capture code.
    local_x = int(origin_x)
    local_y = int(origin_y)
    x1 = max(0, min(width, local_x + round(0.435 * canvas_w)))
    x2 = max(x1, min(width, local_x + round(0.565 * canvas_w)))
    y1 = max(0, min(height, local_y + round(0.520 * canvas_h)))
    y2 = max(y1, min(height, local_y + round(0.585 * canvas_h)))
    if x2 - x1 < 8 or y2 - y1 < 4:
        return SessionRedactionResult(frame, False, "redaction_region_outside_frame")
    sampled = frame.copy()
    margin = 4
    samples = []
    for y in range(max(0, y1 - margin), min(height, y2 + margin)):
        for x in range(max(0, x1 - margin), min(width, x2 + margin)):
            if x1 <= x < x2 and y1 <= y < y2:
                continue
            samples.append(frame[y, x])
    fill = (
        np.median(np.asarray(samples, dtype=np.float32), axis=0).astype(np.uint8)
        if samples
        else np.median(
            sampled[
                max(0, y1 - 2) : min(height, y2 + 2),
                max(0, x1 - 2) : min(width, x2 + 2),
            ].reshape(-1, 3),
            axis=0,
        ).astype(np.uint8)
    )
    sampled[y1:y2, x1:x2] = fill
    return SessionRedactionResult(
        sampled, True, "play_now_character_strip", ((x1, y1, x2, y2),)
    )
