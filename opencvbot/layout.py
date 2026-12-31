"""UI regions of the Old School RuneScape client area.

Detection has to ignore everything the client draws on top of the 3D scene
(minimap, chatbox, inventory panel, RuneLite toolbars...).  RuneLite's
resizable interface uses **fixed pixel sizes** for its HUD pieces (chatbox,
minimap, side panel, tab bar), anchored to the window edges - only the 3D
viewport grows/shrinks with the window.  The ``resizable`` layout therefore
stores pixel rectangles anchored to the edges, measured on real 1920x1032
captures; it stays correct when the client window is resized or moved.
The classic 765x503 ``fixed`` layout scales its UI with the canvas, so its
zones are stored as fractions.
"""

from __future__ import annotations

from dataclasses import dataclass

Rect = tuple[int, int, int, int]


@dataclass(frozen=True)
class AnchoredRect:
    """Pixel rectangle anchored to a client-area edge.

    ``anchor``: ``"tl"``, ``"tr"``, ``"bl"``, ``"br"`` use ``x/y`` as the
    distance of the rectangle from that corner; ``"top"`` is a full-width
    strip of height ``h``; ``"right"`` is a full-height strip of width ``w``.
    """

    anchor: str
    x: int = 0
    y: int = 0
    w: int = 0
    h: int = 0

    def pixels(self, width: int, height: int) -> Rect | None:
        if self.anchor == "top":
            x1, y1, x2, y2 = 0, 0, width, min(height, self.h)
        elif self.anchor == "right":
            x1, y1, x2, y2 = max(0, width - self.w), 0, width, height
        elif self.anchor == "tl":
            x1, y1, x2, y2 = self.x, self.y, self.x + self.w, self.y + self.h
        elif self.anchor == "tr":
            x2 = width - self.x
            x1 = x2 - self.w
            y1, y2 = self.y, self.y + self.h
        elif self.anchor == "bl":
            x1, x2 = self.x, self.x + self.w
            y2 = height - self.y
            y1 = y2 - self.h
        elif self.anchor == "br":
            x2 = width - self.x
            x1 = x2 - self.w
            y2 = height - self.y
            y1 = y2 - self.h
        else:
            raise ValueError(f"unknown anchor {self.anchor!r}")
        x1 = max(0, min(width, x1))
        x2 = max(0, min(width, x2))
        y1 = max(0, min(height, y1))
        y2 = max(0, min(height, y2))
        if x2 <= x1 or y2 <= y1:
            return None
        return int(x1), int(y1), int(x2), int(y2)


# Resizable RuneLite UI, measured on 1920x1032 captures (fixed UI pixel sizes).
_RESIZABLE_ANCHORED: tuple[AnchoredRect, ...] = (
    # RuneLite in-client toolbar strip along the top edge (22 px)
    AnchoredRect("top", h=22),
    # minimap, compass, status orbs and world-map button (top-right 252x239)
    AnchoredRect("tr", x=0, y=0, w=252, h=239),
    # XP tracker bar left of the minimap
    AnchoredRect("tr", x=215, y=29, w=177, h=39),
    # RuneLite sidebar icons on the far right edge (25 px wide strip)
    AnchoredRect("right", w=25),
    # chatbox with its filter tabs (bottom-left 535x212)
    AnchoredRect("bl", x=0, y=0, w=535, h=212),
    # side panel: inventory, settings, prayers, ... (bottom-right 215x305)
    AnchoredRect("br", x=8, y=0, w=215, h=305),
    # tab bar underneath the side panel (bottom-right 576x37)
    AnchoredRect("br", x=0, y=0, w=576, h=37),
    # top-left activity / target overlay widgets
    AnchoredRect("tl", x=0, y=20, w=115, h=58),
)

_FIXED_FRACTIONS: tuple[tuple[float, float, float, float], ...] = (
    # minimap, compass and orbs (top of the right side panel in the
    # Fixed - Classic 765x503 interface)
    (0.700, 0.0, 1.0, 0.340),
    # chatbox and chat tabs (bottom-left)
    (0.0, 0.680, 0.700, 1.0),
    # side panel, tab bar and minimap column (whole right side)
    (0.700, 0.0, 1.0, 1.0),
)


#: Resizable minimap circle in fixed UI pixels: (distance of centre from
#: right edge, centre y, radius).  Re-measured by fitting the minimap ring on
#: five 1307x667 frames: centre x = 1197..1198 (width-110), y = 110, strong
#: inner ring radius ~76, outer rim ~82 (the old width-102 value was ~8 px too
#: far right and biased every minimap dot offset / projection).
_RESIZABLE_MINIMAP_PX = (110, 110, 82)
#: In current RuneLite resizable captures the minimap is anchored to the game
#: canvas (not the outer client frame): its centre is a fixed distance from the
#: canvas top/right edges.  Measuring against the canvas avoids being shifted
#: by the right sidebar width.
_RESIZABLE_MINIMAP_CANVAS_MARGIN = 83
#: Fixed - Classic 765x503 minimap geometry, fitted live from Target Lens NPC
#: minimap coordinates (centre ~639,82, residual <1 px; 4 px per world tile,
#: because the fixed-classic minimap is 2x more zoomed than resizable) and
#: the on-screen map disc (~70 px radius).
_FIXED_MINIMAP_FRACTIONS = (0.835, 0.163, 0.092)


@dataclass(frozen=True)
class UiLayout:
    """A named set of HUD exclusion zones."""

    name: str
    fractions: tuple[tuple[float, float, float, float], ...] = ()
    anchored: tuple[AnchoredRect, ...] = ()

    @property
    def entry_count(self) -> int:
        return len(self.fractions) + len(self.anchored)

    def exclusions(self, width: int, height: int) -> list[Rect]:
        """Return pixel rectangles ``(x1, y1, x2, y2)`` for a client area."""
        if width <= 0 or height <= 0:
            raise ValueError("width and height must be positive")
        rects: list[Rect] = []
        for x1, y1, x2, y2 in self.fractions:
            px1 = max(0, min(width - 1, round(x1 * width)))
            py1 = max(0, min(height - 1, round(y1 * height)))
            px2 = max(px1 + 1, min(width, round(x2 * width)))
            py2 = max(py1 + 1, min(height, round(y2 * height)))
            rects.append((px1, py1, px2, py2))
        for entry in self.anchored:
            rect = entry.pixels(width, height)
            if rect is not None:
                rects.append(rect)
        return rects


RESIZABLE = UiLayout("resizable", anchored=_RESIZABLE_ANCHORED)
FIXED = UiLayout("fixed", fractions=_FIXED_FRACTIONS)
LAYOUTS: dict[str, UiLayout] = {"resizable": RESIZABLE, "fixed": FIXED}
FIXED_CLASSIC_CANVAS = (765, 503)


def is_fixed_classic_canvas(width: int, height: int) -> bool:
    """True when the feed reports the Fixed - Classic 765x503 canvas."""
    return (int(width), int(height)) == FIXED_CLASSIC_CANVAS


def is_fixed_classic_snapshot(snapshot: object | None) -> bool:
    """True when a Target Lens snapshot is in Fixed - Classic layout.

    The plugin reports ``client.isResized()``; a resizable client can also
    have a 765x503 canvas right after switching layout (RuneLite keeps the
    current game size), so the explicit resized flag wins when present.  The
    canvas-size check remains as a fallback for older plugin jars.
    """
    if snapshot is None:
        return False
    resized = getattr(snapshot, "is_resized", None)
    if resized is True:
        return False
    if resized is False:
        return True
    return is_fixed_classic_canvas(
        int(getattr(snapshot, "canvas_w", 0) or 0),
        int(getattr(snapshot, "canvas_h", 0) or 0),
    )


def resolve_layout(width: int, height: int, name: str = "auto") -> UiLayout:
    """Pick a UI layout.

    ``name`` is ``"resizable"``, ``"fixed"``, ``"auto"`` (resizable at any
    canvas size; fixed must be selected explicitly) or ``"none"``.  For
    ``"none"`` an empty layout is returned so nothing is excluded.
    """
    key = name.lower()
    if key == "none":
        return UiLayout("none")
    if key in LAYOUTS:
        return LAYOUTS[key]
    if key == "auto":
        return RESIZABLE
    raise ValueError(
        f"unknown layout {name!r}; expected auto, resizable, fixed or none"
    )


def inventory_slot_center(
    canvas_width: int,
    canvas_height: int,
    slot: int,
    *,
    layout: str = "auto",
) -> tuple[int, int]:
    """Canvas-local centre of a 28-slot backpack cell for the layout.

    Slots are 4 columns x 7 rows in reading order (slot 0 = top-left).  The
    grid is fixed-size 42x36 px cells; in Fixed - Classic centres are
    ``(canvas_w - 187 + 42*col, 230 + 36*row)`` and in resizable the grid is
    anchored to the bottom-right side panel ``(canvas_w - 177 + 42*col,
    canvas_h - 271 + 36*row)``.  Measured from real fixed/resizable captures.
    """
    if slot < 0 or slot >= 28:
        raise ValueError(f"inventory slot must be 0..27, got {slot}")
    width = max(1, int(canvas_width))
    height = max(1, int(canvas_height))
    resolved = resolve_layout(width, height, layout).name
    col, row = slot % 4, slot // 4
    if resolved == "fixed":
        x = width - 187 + 42 * col
        y = 230 + 36 * row
    else:
        x = width - 177 + 42 * col
        y = height - 271 + 36 * row
    return int(x), int(y)


#: Inventory tab centres measured from live captures.
#: Fixed - Classic 765x503: 4th (backpack) tab in the top row at (639, 181).
_FIXED_INVENTORY_TAB_FRACTIONS = (639 / 765, 181 / 503)
#: Resizable layout: tab row is anchored to the bottom-right side panel; the
#: 4th (inventory) tab centre is 144 px from the right and 310 px from the
#: bottom of the canvas (1920x1032 capture -> (1776, 722)).
_RESIZABLE_INVENTORY_TAB_OFFSET = (144, 310)


def inventory_tab_center(
    canvas_width: int,
    canvas_height: int,
    *,
    layout: str = "auto",
) -> tuple[int, int]:
    """Canvas-local centre of the inventory (backpack) side-panel tab."""
    width = max(1, int(canvas_width))
    height = max(1, int(canvas_height))
    resolved = resolve_layout(width, height, layout).name
    if resolved == "fixed":
        return (
            round(_FIXED_INVENTORY_TAB_FRACTIONS[0] * width),
            round(_FIXED_INVENTORY_TAB_FRACTIONS[1] * height),
        )
    return (
        max(0, width - _RESIZABLE_INVENTORY_TAB_OFFSET[0]),
        max(0, height - _RESIZABLE_INVENTORY_TAB_OFFSET[1]),
    )


def frame_canvas_rect(
    hwnd: int | None, frame_width: int, frame_height: int
) -> tuple[int, int, int, int]:
    """Return ``(x, y, width, height)`` of the game canvas in a client frame.

    Captures cover the whole RuneLite client area (title bar, empty margins and
    the sidebar included).  The AWT game canvas is a child rectangle inside it;
    in classic fixed mode, for example, it is 765x503 even when the window is
    wider because the sidebar is open.  Falls back to the whole frame when the
    live child cannot be resolved (offline tests or a minimised window).
    """
    frame_width = int(frame_width)
    frame_height = int(frame_height)
    if hwnd is not None and frame_width > 0 and frame_height > 0:
        try:
            from opencvbot import win32

            canvas = win32.find_game_canvas(int(hwnd))
            client = win32.get_client_rect(int(hwnd))
        except Exception:  # noqa: BLE001 - optional live geometry
            canvas = None
            client = None
        if canvas is not None and client is not None:
            canvas_rect = win32.capture_space_rect(
                int(hwnd), (canvas[1], canvas[2], canvas[3], canvas[4])
            )
            client_rect = win32.capture_space_rect(int(hwnd), client)
            x = int(canvas_rect[0]) - int(client_rect[0])
            y = int(canvas_rect[1]) - int(client_rect[1])
            width = int(canvas_rect[2])
            height = int(canvas_rect[3])
            if (
                x >= 0
                and y >= 0
                and width > 0
                and height > 0
                and x + width <= frame_width
                and y + height <= frame_height
            ):
                return x, y, width, height
    return 0, 0, max(0, frame_width), max(0, frame_height)


def frame_exclusions(
    hwnd: int | None,
    frame_width: int,
    frame_height: int,
    name: str = "auto",
) -> tuple[tuple[int, int, int, int], ...]:
    """HUD exclusion rectangles in captured client-frame coordinates.

    Layout zones are defined in game-canvas coordinates, so they are shifted
    by the live canvas origin.  Anything outside the canvas (title bar, black
    margins, RuneLite sidebar) is excluded as well so detected boxes and hover
    candidates are restricted to the real game area.
    """
    frame_width = int(frame_width)
    frame_height = int(frame_height)
    x, y, width, height = frame_canvas_rect(hwnd, frame_width, frame_height)
    if width <= 0 or height <= 0:
        return ()
    layout_name = name
    if layout_name.lower() == "auto":
        layout_name = "fixed" if is_fixed_classic_canvas(width, height) else "resizable"
    zones = [
        (x1 + x, y1 + y, x2 + x, y2 + y)
        for x1, y1, x2, y2 in resolve_layout(width, height, layout_name).exclusions(
            width, height
        )
    ]
    if x > 0:
        zones.append((0, 0, x, frame_height))
    if x + width < frame_width:
        zones.append((x + width, 0, frame_width, frame_height))
    if y > 0:
        zones.append((0, 0, frame_width, y))
    if y + height < frame_height:
        zones.append((0, y + height, frame_width, frame_height))
    return tuple(zones)


def minimap_geometry_in_canvas(
    canvas_width: int,
    canvas_height: int,
    canvas_offset: tuple[int, int] = (0, 0),
    layout: str = "auto",
) -> tuple[int, int, int]:
    """Return minimap geometry in client/frame pixels for the game canvas.

    ``canvas_offset`` is the canvas top-left in client/frame pixels.  In the
    resizable layout the RuneLite minimap sits a fixed 83 px from the canvas
    top and right edges, independent of the surrounding sidebar/toolbar
    width.  In Fixed - Classic the minimap is anchored to the top of the
    right-hand side panel and scales with the 765x503 canvas.
    """
    ox, oy = int(canvas_offset[0]), int(canvas_offset[1])
    resolved = resolve_layout(
        max(1, int(canvas_width)), max(1, int(canvas_height)), layout
    ).name
    ox, oy = int(canvas_offset[0]), int(canvas_offset[1])
    if resolved == "fixed":
        fx, fy, fr = _FIXED_MINIMAP_FRACTIONS
        return (
            ox + max(0, round(fx * int(canvas_width))),
            oy + max(0, round(fy * int(canvas_height))),
            max(8, round(fr * int(canvas_width))),
        )
    margin = _RESIZABLE_MINIMAP_CANVAS_MARGIN
    cx = ox + max(0, int(canvas_width) - margin)
    cy = oy + margin
    return cx, cy, _RESIZABLE_MINIMAP_PX[2]


def exclusions_in_frame(
    width: int,
    height: int,
    layout: str = "auto",
    *,
    canvas_offset: tuple[int, int] | None = None,
    canvas_size: tuple[int, int] | None = None,
) -> list[Rect]:
    """HUD exclusion rectangles in captured client-frame pixels.

    The game canvas can sit inside a larger RuneLite window (custom chrome,
    toolbar and an expandable RuneLite sidebar).  Both the resizable HUD and
    the fixed classic HUD are anchored to the *canvas* edges, so compute their
    rectangles in canvas coordinates and shift them into the client frame.
    """
    resolved = resolve_layout(width, height, layout)
    if canvas_offset is None or canvas_size is None:
        return resolved.exclusions(width, height)
    cw, ch = int(canvas_size[0]), int(canvas_size[1])
    if cw <= 0 or ch <= 0:
        return resolved.exclusions(width, height)
    if layout.lower() == "auto":
        resolved = resolve_layout(cw, ch, "auto")
    if resolved.name == "none":
        return []
    ox, oy = int(canvas_offset[0]), int(canvas_offset[1])
    rects: list[Rect] = []
    for x1, y1, x2, y2 in resolved.exclusions(cw, ch):
        if (
            resolved.name == "resizable"
            and x1 == 0
            and x2 == cw
            and y1 == 0
            and y2 == 22
        ):
            # RuneLite's top toolbar lives in client-frame pixels above the
            # canvas; keep it excluded without eating the top of the playfield.
            rects.append((0, 0, width, min(height, 22)))
            continue
        nx1 = max(0, min(width, x1 + ox))
        nx2 = max(0, min(width, x2 + ox))
        ny1 = max(0, min(height, y1 + oy))
        ny2 = max(0, min(height, y2 + oy))
        if nx2 > nx1 and ny2 > ny1:
            rects.append((nx1, ny1, nx2, ny2))
    return rects


def minimap_geometry(
    width: int, height: int, layout: str = "auto"
) -> tuple[int, int, int]:
    """Return ``(centre_x, centre_y, radius)`` of the minimap in client pixels.

    Recorded travel routes express minimap clicks relative to this circle, so
    as long as recording and replay use the same geometry function the clicks
    land on the same minimap points.  The player marker stays at the circle's
    centre, which is what makes minimap walking direction-based.
    """
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive")
    resolved = resolve_layout(width, height, layout).name
    if resolved == "fixed":
        fx, fy, fr = _FIXED_MINIMAP_FRACTIONS
        return (
            max(0, round(fx * width)),
            max(0, round(fy * height)),
            max(8, round(fr * width)),
        )
    right, cy, radius = _RESIZABLE_MINIMAP_PX
    cx = max(0, width - right)
    cy = min(max(0, height), cy)
    return cx, cy, max(8, radius)
