from __future__ import annotations

from dataclasses import dataclass

# Board coordinates from a layout map, for an import script tracing one:
# board inches are x 0-60 left to right, y 0-44 top to bottom, rotations
# clockwise (see app/models/terrain.py).
#
# A MapFrame is where the board's edges are on the map image (pixels, any
# resolution) and whether the map is portrait - 44" across and 60" down, as
# the layout cards print it, turned a quarter anticlockwise onto the board
# (the map's top edge is the board's left edge). Each axis gets its own
# pixels-per-inch from the frame, so a slightly stretched scan still lines up.


@dataclass(frozen=True)
class MapFrame:
    left: float
    top: float
    right: float
    bottom: float
    portrait: bool = True

    @property
    def size(self) -> tuple[float, float]:
        # The map's width and height in inches.
        return (44.0, 60.0) if self.portrait else (60.0, 44.0)

    @property
    def pixels_per_inch(self) -> tuple[float, float]:
        width, height = self.size
        return (self.right - self.left) / width, (self.bottom - self.top) / height

    def map_inches(self, px: float, py: float) -> tuple[float, float]:
        # A pixel as inches across and down the map.
        across, down = self.pixels_per_inch
        return (px - self.left) / across, (py - self.top) / down

    def board(self, px: float, py: float) -> tuple[float, float]:
        # A pixel as a board point.
        u, v = self.map_inches(px, py)
        return (v, 44.0 - u) if self.portrait else (u, v)

    def pixel(self, x: float, y: float) -> tuple[float, float]:
        # A board point as a pixel (the inverse of board).
        u, v = (44.0 - y, x) if self.portrait else (x, y)
        across, down = self.pixels_per_inch
        return self.left + u * across, self.top + v * down

    def rotation(self, degrees: float) -> float:
        # A rotation on the map (clockwise) as one on the board, in (-180, 180].
        turned = degrees - 90.0 if self.portrait else degrees
        turned = (turned + 180.0) % 360.0 - 180.0
        return 180.0 if turned == -180.0 else turned
