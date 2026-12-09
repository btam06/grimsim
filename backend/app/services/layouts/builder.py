from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from app.models.terrain import OBJECTIVE_KINDS
from app.seeds.dispositions import NAMES as DISPOSITIONS
from app.services.layouts.kit import Kit, Point

# Builds one layout from the kit, for an import script: footprints and
# terrain placed in board inches (x 0-60, y 0-44, rotations clockwise,
# mirrored = flipped before it's turned - see app/models/terrain.py), the
# layout's objectives on its footprints, and its deployment.
#
#     b = LayoutBuilder(kit, "Take & Hold Mirror A", "Take and Hold", "Take and Hold",
#                       deployment="Search and Destroy")
#     ruin = b.footprint("Large ruin", 10.5, 33.2, rotation=90)
#     b.terrain("Ruin wall CD (6.47 x 2.88)", 12.0, 30.1, rotation=-90)
#     b.terrain("Barricade L tall (1.83 x 2.93)", 2.5, -4.75, rotation=0, on=ruin)
#     b.objective("attacker_home", ruin)
#     layout = b.build()   # a terrain_layouts.json layout entry; raises if it isn't right
#
# Terrain can be placed on the board, or in a footprint's own frame (`on=`):
# x across and y down the footprint from its centre, before it's flipped and
# turned with it. check() lists what's wrong (build() refuses to make a
# layout with any of it): shapes the kit hasn't got or more of one than it
# has, pieces off the board, footprints overlapping, terrain not standing on
# a footprint, and objectives that aren't on this layout's footprints.

BOARD = (60.0, 44.0)
# How far a piece may stick out past the board's edge, or a terrain piece's
# middle lie off every footprint (rails bridging two baseplates do), before
# it's an error.
EDGE_SLACK = 0.1
OFF_FOOTPRINT = 2.0
# Footprints may touch, and overlap this much: abutting baseplates on the
# Event Companion's own maps overlap by up to about an eighth of an inch.
OVERLAP_SLACK = 0.15


class LayoutError(ValueError):
    def __init__(self, name: str, problems: list[str]):
        super().__init__(f"layout {name!r}: " + "; ".join(problems))
        self.problems = problems


@dataclass
class Placed:
    shape: str
    x: float
    y: float
    rotation: float = 0.0
    mirrored: bool = False
    index: int = 0  # its place in the layout's areas or features

    def entry(self) -> dict:
        found = {
            "shape": self.shape,
            "x": round(self.x, 2),
            "y": round(self.y, 2),
            "rotation": round(_angle(self.rotation), 2),
        }
        if self.mirrored:
            found["mirrored"] = True
        return found


@dataclass
class Objective:
    kind: str
    footprints: list[Placed]
    x: float
    y: float


@dataclass
class LayoutBuilder:
    kit: Kit
    name: str
    attacker_disposition: str
    defender_disposition: str
    deployment: str | None = None
    deployments: set[str] | None = None  # known deployment names, to check against
    footprints: list[Placed] = field(default_factory=list)
    terrain_pieces: list[Placed] = field(default_factory=list)
    objectives: list[Objective] = field(default_factory=list)

    def footprint(
        self, shape: str, x: float, y: float, rotation: float = 0, mirrored: bool = False
    ) -> Placed:
        self.kit.footprint(shape)
        placed = Placed(shape, x, y, rotation, mirrored, index=len(self.footprints))
        self.footprints.append(placed)
        return placed

    def terrain(
        self,
        shape: str,
        x: float,
        y: float,
        rotation: float = 0,
        mirrored: bool = False,
        on: Placed | None = None,
    ) -> Placed:
        # On the board, or (on=) in that footprint's frame.
        self.kit.piece(shape)
        if on is not None:
            x, y, rotation, mirrored = to_board(on, x, y, rotation, mirrored)
        placed = Placed(shape, x, y, rotation, mirrored, index=len(self.terrain_pieces))
        self.terrain_pieces.append(placed)
        return placed

    def objective(
        self,
        kind: str,
        footprints: Placed | list[Placed],
        x: float | None = None,
        y: float | None = None,
    ) -> Objective:
        # On one footprint or several (a centre made of two halves). Its
        # marker is at (x, y), or the middle of its footprints.
        found = [footprints] if isinstance(footprints, Placed) else list(footprints)
        if x is None or y is None:
            corners = [p for f in found for p in self.footprint_polygon(f)]
            x = sum(p[0] for p in corners) / len(corners) if corners else 0.0
            y = sum(p[1] for p in corners) / len(corners) if corners else 0.0
        objective = Objective(kind, found, x, y)
        self.objectives.append(objective)
        return objective

    def footprint_polygon(self, placed: Placed) -> list[Point]:
        return self.kit.footprint_polygon(
            placed.shape, placed.x, placed.y, placed.rotation, placed.mirrored
        )

    def terrain_polygons(self, placed: Placed) -> list[list[Point]]:
        return self.kit.terrain_polygons(
            placed.shape, placed.x, placed.y, placed.rotation, placed.mirrored
        )

    def check(self) -> list[str]:
        problems = []
        for side, name in (("attacker", self.attacker_disposition),
                           ("defender", self.defender_disposition)):
            if name not in DISPOSITIONS:
                problems.append(f"unknown {side} disposition {name!r}")
        if self.deployments is not None and self.deployment not in self.deployments:
            problems.append(f"unknown deployment {self.deployment!r}")
        for placed, kind, count in (
            (self.footprints, "footprint", lambda n: self.kit.footprint(n).count),
            (self.terrain_pieces, "terrain", lambda n: self.kit.piece(n).count),
        ):
            for name, used in Counter(p.shape for p in placed).items():
                if used > count(name):
                    problems.append(f"{used} x {kind} {name!r}, but the kit has {count(name)}")
        footprints = [self.footprint_polygon(f) for f in self.footprints]
        for f, polygon in zip(self.footprints, footprints):
            if not _on_board(polygon):
                problems.append(f"footprint {f.shape!r} at ({f.x:.2f}, {f.y:.2f}) is off the board")
        for i, a in enumerate(footprints):
            for j in range(i + 1, len(footprints)):
                if _overlap(a, footprints[j]) > OVERLAP_SLACK:
                    f, g = self.footprints[i], self.footprints[j]
                    problems.append(
                        f"footprints {f.shape!r} at ({f.x:.2f}, {f.y:.2f}) and "
                        f"{g.shape!r} at ({g.x:.2f}, {g.y:.2f}) overlap"
                    )
        for t in self.terrain_pieces:
            parts = self.terrain_polygons(t)
            if not all(_on_board(p) for p in parts):
                problems.append(f"terrain {t.shape!r} at ({t.x:.2f}, {t.y:.2f}) is off the board")
            middle = _middle([p for part in parts for p in part])
            if footprints and min(_outside(middle, f) for f in footprints) > OFF_FOOTPRINT:
                problems.append(
                    f"terrain {t.shape!r} at ({t.x:.2f}, {t.y:.2f}) isn't on a footprint"
                )
        for o in self.objectives:
            if o.kind not in OBJECTIVE_KINDS:
                problems.append(f"objective of unknown kind {o.kind!r}")
            if not o.footprints or any(
                not any(f is p for p in self.footprints) for f in o.footprints
            ):
                problems.append(f"{o.kind} objective isn't on this layout's footprints")
        if self.objectives:
            kinds = {o.kind for o in self.objectives}
            for home in ("attacker_home", "defender_home"):
                if home not in kinds:
                    problems.append(f"no {home} objective")
        return problems

    def build(self) -> dict:
        # The layout as a terrain_layouts.json entry.
        problems = self.check()
        if problems:
            raise LayoutError(self.name, problems)
        entry = {
            "name": self.name,
            "attacker_disposition": self.attacker_disposition,
            "defender_disposition": self.defender_disposition,
        }
        if self.deployment:
            entry["deployment"] = self.deployment
        entry["areas"] = [f.entry() for f in self.footprints]
        entry["features"] = [t.entry() for t in self.terrain_pieces]
        entry["objectives"] = [
            {
                "kind": o.kind,
                "x": round(o.x, 2),
                "y": round(o.y, 2),
                "areas": [f.index for f in o.footprints],
            }
            for o in self.objectives
        ]
        return entry


def to_board(
    footprint: Placed, x: float, y: float, rotation: float = 0, mirrored: bool = False
) -> tuple[float, float, float, bool]:
    # A pose in a footprint's frame as one on the board: flipped with it if
    # it's mirrored, then turned and moved with it.
    if footprint.mirrored:
        x, rotation, mirrored = -x, -rotation, not mirrored
    c, s = math.cos(math.radians(footprint.rotation)), math.sin(math.radians(footprint.rotation))
    return (
        footprint.x + x * c - y * s,
        footprint.y + x * s + y * c,
        _angle(footprint.rotation + rotation),
        mirrored,
    )


def _angle(degrees: float) -> float:
    # In (-180, 180].
    turned = (degrees + 180.0) % 360.0 - 180.0
    return 180.0 if math.isclose(turned, -180.0) else turned


def _on_board(polygon: list[Point]) -> bool:
    return all(
        -EDGE_SLACK <= x <= BOARD[0] + EDGE_SLACK and -EDGE_SLACK <= y <= BOARD[1] + EDGE_SLACK
        for x, y in polygon
    )


def _middle(points: list[Point]) -> Point:
    return sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points)


def _outside(point: Point, polygon: list[Point]) -> float:
    # How far a point is outside a convex polygon (0 if inside).
    if _inside(point, polygon):
        return 0.0
    return min(_to_segment(point, a, b) for a, b in zip(polygon, polygon[1:] + polygon[:1]))


def _inside(point: Point, polygon: list[Point]) -> bool:
    signs = set()
    for (ax, ay), (bx, by) in zip(polygon, polygon[1:] + polygon[:1]):
        cross = (bx - ax) * (point[1] - ay) - (by - ay) * (point[0] - ax)
        if abs(cross) > 1e-9:
            signs.add(cross > 0)
    return len(signs) <= 1


def _to_segment(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _overlap(a: list[Point], b: list[Point]) -> float:
    # How deep two convex polygons overlap: the least push along any edge
    # normal that separates them (0 if they don't).
    depth = math.inf
    for polygon in (a, b):
        for (ax, ay), (bx, by) in zip(polygon, polygon[1:] + polygon[:1]):
            nx, ny = by - ay, ax - bx
            length = math.hypot(nx, ny)
            if length == 0:
                continue
            nx, ny = nx / length, ny / length
            pa = [x * nx + y * ny for x, y in a]
            pb = [x * nx + y * ny for x, y in b]
            gap = min(max(pa) - min(pb), max(pb) - min(pa))
            if gap <= 0:
                return 0.0
            depth = min(depth, gap)
    return depth
