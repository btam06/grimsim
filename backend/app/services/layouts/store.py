from __future__ import annotations

import json
from pathlib import Path

from app.seeds import data_files
from app.services.layouts.builder import LayoutBuilder
from app.services.layouts.kit import Footprint, Kit, Terrain

# terrain_layouts.json (see app/data/README.md) for an import script to
# change: the kit's footprints and terrain, the deployments, and the layouts
# for each pairing of dispositions. Changes are made in memory and written
# by save(); the next startup's seeding then brings the database in line
# (app/seeds/terrain_layouts.py: new layouts added, changed ones replaced -
# games already using them keep theirs - and ones no longer here removed).
#
#     store = LayoutFile()
#     b = store.builder("Take & Hold Mirror A", "Take and Hold", "Take and Hold",
#                       deployment="Search and Destroy")
#     ...place its footprints and terrain (see builder.py)...
#     store.replace_matchup("Take and Hold", "Take and Hold", [b.build(), ...])
#     store.save()

SECTIONS = ("area_shapes", "feature_shapes", "deployments", "layouts")


class LayoutFile:
    def __init__(self, path: Path | None = None):
        self.path = path or data_files.data_dir() / "terrain_layouts.json"
        data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        self.data = {key: list(data.get(key, [])) for key in SECTIONS}

    # --- the kit ---

    @property
    def kit(self) -> Kit:
        return Kit.from_data(self.data)

    def put_footprint(self, footprint: Footprint) -> None:
        # Adds it to the kit, or replaces the one of that name.
        footprint.check()
        _put(self.data["area_shapes"], footprint.entry())

    def put_terrain(self, terrain: Terrain) -> None:
        terrain.check()
        _put(self.data["feature_shapes"], terrain.entry())

    def remove_footprint(self, name: str) -> None:
        self._unused(name, "areas")
        _remove(self.data["area_shapes"], name)

    def remove_terrain(self, name: str) -> None:
        self._unused(name, "features")
        _remove(self.data["feature_shapes"], name)

    def _unused(self, name: str, key: str) -> None:
        users = [l["name"] for l in self.data["layouts"] if any(p["shape"] == name for p in l[key])]
        if users:
            raise ValueError(f"{name!r} is still placed by {', '.join(users)}")

    # --- deployments ---

    @property
    def deployment_names(self) -> set[str]:
        return {d["name"] for d in self.data["deployments"]}

    def put_deployment(self, name: str, attacker_zone: list, defender_zone: list) -> None:
        _put(
            self.data["deployments"],
            {
                "name": name,
                "attacker_zone": [list(p) for p in attacker_zone],
                "defender_zone": [list(p) for p in defender_zone],
            },
        )

    # --- layouts ---

    def builder(
        self, name: str, attacker: str, defender: str, deployment: str | None = None
    ) -> LayoutBuilder:
        # A builder for a layout placing this file's kit.
        return LayoutBuilder(
            self.kit, name, attacker, defender, deployment, deployments=self.deployment_names
        )

    def layout(self, name: str) -> dict | None:
        return next((l for l in self.data["layouts"] if l["name"] == name), None)

    def matchup(self, attacker: str, defender: str) -> list[dict]:
        # The layouts for that attacker and defender (as written; a game uses
        # a layout either way round).
        return [
            l
            for l in self.data["layouts"]
            if (l["attacker_disposition"], l["defender_disposition"]) == (attacker, defender)
        ]

    def put(self, layout: dict) -> None:
        # Adds a built layout, or replaces the one of that name.
        self._check(layout)
        _put(self.data["layouts"], layout)

    def remove(self, name: str) -> None:
        _remove(self.data["layouts"], name)

    def replace_matchup(self, attacker: str, defender: str, layouts: list[dict]) -> None:
        # Makes these the matchup's layouts: the ones it had that aren't
        # among them (by name) go. Either way round: a Take and Hold vs
        # Purge the Foe import replaces Purge the Foe vs Take and Hold ones.
        for layout in layouts:
            if {layout["attacker_disposition"], layout["defender_disposition"]} != {attacker, defender}:
                raise ValueError(f"layout {layout['name']!r} isn't for {attacker} vs {defender}")
        names = {l["name"] for l in layouts}
        for old in self.matchup(attacker, defender) + (
            self.matchup(defender, attacker) if attacker != defender else []
        ):
            if old["name"] not in names:
                self.remove(old["name"])
        for layout in layouts:
            self.put(layout)

    def _check(self, layout: dict) -> None:
        # (A layout made by a builder of another file, or by hand, must still
        # fit this file's kit and deployments.)
        b = self.builder(
            layout["name"], layout["attacker_disposition"], layout["defender_disposition"],
            layout.get("deployment"),
        )
        areas = [
            b.footprint(a["shape"], a["x"], a["y"], a.get("rotation", 0), a.get("mirrored", False))
            for a in layout.get("areas", [])
        ]
        for f in layout.get("features", []):
            b.terrain(f["shape"], f["x"], f["y"], f.get("rotation", 0), f.get("mirrored", False))
        for o in layout.get("objectives", []):
            if not o["areas"] or any(not 0 <= i < len(areas) for i in o["areas"]):
                raise ValueError(f"layout {layout['name']!r}: objective without its footprints")
            b.objective(o["kind"], [areas[i] for i in o["areas"]], o["x"], o["y"])
        b.build()

    def save(self) -> None:
        self.path.write_text(json.dumps(self.data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def _put(entries: list[dict], entry: dict) -> None:
    for i, old in enumerate(entries):
        if old["name"] == entry["name"]:
            entries[i] = entry
            return
    entries.append(entry)


def _remove(entries: list[dict], name: str) -> None:
    entries[:] = [e for e in entries if e["name"] != name]
