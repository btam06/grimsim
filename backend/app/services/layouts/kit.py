from __future__ import annotations

from dataclasses import dataclass, field

from app.models import TerrainArea, TerrainFeature
from app.models.terrain import TERRAIN_FEATURE_KINDS
from app.services.in_game.terrain import area_polygon, feature_polygons, is_convex

# The terrain kit every layout places pieces of: its footprints (the
# baseplates - terrain areas) and its terrain (ruin walls and obstacles -
# terrain features), each with how many of it there are. Read from and
# written to terrain_layouts.json's "area_shapes" and "feature_shapes" (see
# app/data/README.md). Positions and sizes are board inches (see
# app/models/terrain.py).

Point = tuple[float, float]


@dataclass
class Footprint:
    # A baseplate: a width x height rectangle centred on where it's placed,
    # or a convex polygon of points relative to it (in order around it).
    name: str
    count: int
    width: float = 0.0
    height: float = 0.0
    points: list[Point] = field(default_factory=list)

    def check(self) -> None:
        if self.count < 1:
            raise ValueError(f"footprint {self.name!r} needs a count of at least 1")
        if self.points:
            if not is_convex(self.points):
                raise ValueError(f"footprint {self.name!r} isn't a convex polygon")
        elif self.width <= 0 or self.height <= 0:
            raise ValueError(f"footprint {self.name!r} needs a width and height, or points")

    def entry(self) -> dict:
        found = {"name": self.name, "count": self.count}
        if self.points:
            found["points"] = [[x, y] for x, y in self.points]
        else:
            found.update(width=self.width, height=self.height)
        return found

    @classmethod
    def from_entry(cls, entry: dict) -> "Footprint":
        return cls(
            name=entry["name"],
            count=entry["count"],
            width=entry.get("width", 0.0),
            height=entry.get("height", 0.0),
            points=[tuple(p) for p in entry.get("points", [])],
        )


@dataclass
class Part:
    # One rectangle of a terrain piece: its top-left corner relative to where
    # the piece is placed, before it's turned, and its size.
    x: float
    y: float
    width: float
    height: float


@dataclass
class Terrain:
    # A ruin wall or obstacle: one or more rectangular parts (e.g. the two
    # legs of an L).
    name: str
    kind: str
    count: int
    parts: list[Part]

    def check(self) -> None:
        if self.kind not in TERRAIN_FEATURE_KINDS:
            raise ValueError(f"terrain {self.name!r} has unknown kind {self.kind!r}")
        if self.count < 1:
            raise ValueError(f"terrain {self.name!r} needs a count of at least 1")
        if not self.parts or any(p.width <= 0 or p.height <= 0 for p in self.parts):
            raise ValueError(f"terrain {self.name!r} needs parts with a size")

    def entry(self) -> dict:
        return {
            "name": self.name,
            "kind": self.kind,
            "count": self.count,
            "parts": [
                {"x": p.x, "y": p.y, "width": p.width, "height": p.height} for p in self.parts
            ],
        }

    @classmethod
    def from_entry(cls, entry: dict) -> "Terrain":
        return cls(
            name=entry["name"],
            kind=entry["kind"],
            count=entry["count"],
            parts=[Part(p["x"], p["y"], p["width"], p["height"]) for p in entry["parts"]],
        )


@dataclass
class Kit:
    footprints: dict[str, Footprint] = field(default_factory=dict)
    terrain: dict[str, Terrain] = field(default_factory=dict)

    @classmethod
    def from_data(cls, data: dict) -> "Kit":
        # From terrain_layouts.json's contents.
        return cls(
            footprints={e["name"]: Footprint.from_entry(e) for e in data.get("area_shapes", [])},
            terrain={e["name"]: Terrain.from_entry(e) for e in data.get("feature_shapes", [])},
        )

    def footprint(self, name: str) -> Footprint:
        if name not in self.footprints:
            raise KeyError(f"the kit has no footprint {name!r}")
        return self.footprints[name]

    def piece(self, name: str) -> Terrain:
        if name not in self.terrain:
            raise KeyError(f"the kit has no terrain {name!r}")
        return self.terrain[name]

    def footprint_polygon(
        self, name: str, x: float, y: float, rotation: float = 0, mirrored: bool = False
    ) -> list[Point]:
        # Its corners on the board, placed at (x, y), flipped then turned.
        from app.seeds.terrain_layouts import area_shape

        shape = area_shape(self.footprint(name).entry())
        return area_polygon(
            TerrainArea(shape=shape, x=x, y=y, rotation=rotation, mirrored=mirrored)
        )

    def terrain_polygons(
        self, name: str, x: float, y: float, rotation: float = 0, mirrored: bool = False
    ) -> list[list[Point]]:
        # Each of its parts' corners on the board, placed at (x, y), flipped
        # then turned about that point.
        from app.seeds.terrain_layouts import feature_shape

        shape = feature_shape(self.piece(name).entry())
        return feature_polygons(
            TerrainFeature(shape=shape, x=x, y=y, rotation=rotation, mirrored=mirrored)
        )
