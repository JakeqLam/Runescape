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
    # minimap, compass and orbs (top-left in fixed mode)
    (0.0, 0.0, 0.300, 0.360),
    # chatbox (bottom-left)
    (0.0, 0.660, 0.700, 1.0),
    # side panel and tab bar (whole right side)
    (0.670, 0.0, 1.0, 1.0),
)

_AUTO_RESIZABLE_MIN_WIDTH = 1000

#: Resizable minimap circle in fixed UI pixels: (distance of centre from
#: right edge, centre y, radius).  Re-measured by fitting the minimap ring on
#: five 1307x667 frames: centre x = 1197..1198 (width-110), y = 110, strong
#: inner ring radius ~76, outer rim ~82 (the old width-102 value was ~8 px too
#: far right and biased every minimap dot offset / projection).
_RESIZABLE_MINIMAP_PX = (110, 110, 82)
_FIXED_MINIMAP_FRACTIONS = (0.137, 0.160, 0.094)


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


def resolve_layout(width: int, height: int, name: str = "auto") -> UiLayout:
    """Pick a UI layout.

    ``name`` is ``"resizable"``, ``"fixed"``, ``"auto"`` (resizable for clients
    at least 1000 px wide, fixed otherwise) or ``"none"``.  For ``"none"`` an
    empty layout is returned so nothing is excluded.
    """
    key = name.lower()
    if key == "none":
        return UiLayout("none")
    if key in LAYOUTS:
        return LAYOUTS[key]
    if key == "auto":
        return RESIZABLE if width >= _AUTO_RESIZABLE_MIN_WIDTH else FIXED
    raise ValueError(
        f"unknown layout {name!r}; expected auto, resizable, fixed or none"
    )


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
