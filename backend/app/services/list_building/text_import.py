# Reads an army list exported as text (the official app's "copy as text"
# format) into its parts, without looking anything up - see
# app/routers/list_import.py for matching them to the data:
#
#   Warcrimes wcw (2,000 Points)            <- the list's name and points
#   Space Marines                           <- header lines: faction, Chapter,
#   Iron Hands                                 detachments, disposition,
#   Medusa's Wrath and Phobos Shadow Force (3 Detachment Points)
#   Purge the Foe                              battle size
#   Strike Force (2,000 Points)
#   CHARACTERS                              <- a section (ignored)
#   Techmarine80 Points                     <- a unit and its listed points
#   • 1x Forge Bolter                       <- an item (its one model's)
#   • Warlord
#   • Enhancements: Adept of the Omnissiah
#   Eliminator Squad85 Points
#   • 1x Eliminator Sergeant                <- a model group: how many of
#   ◦ 1x Las Fusil                             a model, and its items (the
#   • 2x Eliminator                            group's total of each)
#   ◦ 2x Las Fusil

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

_POINTS = re.compile(r"^(?P<name>.*?)\s*[\[(]?(?P<points>\d[\d,]*)\s*(?:points|pts)[\])]?$", re.I)
_COUNTED = re.compile(r"^(?P<count>\d+)\s*x\s+(?P<name>.+)$", re.I)
_ENHANCEMENT = re.compile(r"^enhancements?\s*:\s*(?P<name>.+)$", re.I)
_BULLET = re.compile(r"^(?P<indent>\s*)(?P<mark>[•◦▪\-*+])\s*(?P<text>.*)$")
_CHILD_MARKS = {"◦", "▪"}


@dataclass
class ParsedGroup:
    # A model group: `count` of the model `name`, with the group's items
    # (each the total the group has).
    name: str
    count: int
    items: Counter = field(default_factory=Counter)


@dataclass
class ParsedUnit:
    name: str
    points: int | None = None
    warlord: bool = False
    enhancements: list[str] = field(default_factory=list)
    # Items listed straight under the unit (a one-model unit's), in order.
    items: Counter = field(default_factory=Counter)
    groups: list[ParsedGroup] = field(default_factory=list)


@dataclass
class ParsedList:
    name: str
    points: int | None
    header: list[str] = field(default_factory=list)
    units: list[ParsedUnit] = field(default_factory=list)


def _points(text: str) -> int:
    return int(text.replace(",", ""))


def _is_section(line: str) -> bool:
    # A section heading: "CHARACTERS", "OTHER DATASHEETS", "ALLIED UNITS".
    return any(c.isalpha() for c in line) and line == line.upper() and not _POINTS.match(line)


def split_points(line: str) -> tuple[str, int | None]:
    # "Caanok Var100 Points" -> ("Caanok Var", 100); "Name (2,000 Points)"
    # -> ("Name", 2000); anything else -> (line, None).
    match = _POINTS.match(line.strip())
    if not match or not match["name"].strip():
        return line.strip(), None
    return match["name"].strip(), _points(match["points"])


def parse(text: str) -> ParsedList:
    lines = [line.rstrip() for line in text.replace("\r", "").split("\n")]
    lines = [line for line in lines if line.strip()]
    if not lines:
        raise ValueError("the list is empty")

    name, points = split_points(lines[0])
    parsed = ParsedList(name=name, points=points)

    # The header runs to the first section heading, or else to the line
    # before the first bullet (the first unit).
    body_start = next((i for i, line in enumerate(lines[1:], 1) if _is_section(line.strip())), None)
    if body_start is None:
        first_bullet = next(
            (i for i, line in enumerate(lines) if _BULLET.match(line)), len(lines)
        )
        body_start = max(1, first_bullet - 1)
    parsed.header = [line.strip() for line in lines[1:body_start]]

    unit: ParsedUnit | None = None
    group: ParsedGroup | None = None
    pending: tuple[int, str] | None = None  # a top-level "Nx Name" not yet known as a group

    def settle_pending() -> None:
        # A top-level counted line that got no children: an item of the unit
        # (or a model group with nothing listed - told apart when matched).
        nonlocal pending
        if pending is not None and unit is not None:
            unit.items[pending[1]] += pending[0]
        pending = None

    for raw in lines[body_start:]:
        line = raw.strip()
        bullet = _BULLET.match(raw)
        if bullet is None:
            settle_pending()
            group = None
            if _is_section(line):
                continue
            name, points = split_points(line)
            unit = ParsedUnit(name=name, points=points)
            parsed.units.append(unit)
            continue
        if unit is None:
            continue
        text = bullet["text"].strip()
        child = bullet["mark"] in _CHILD_MARKS or len(bullet["indent"].expandtabs(4)) >= 2
        counted = _COUNTED.match(text)
        if child:
            if pending is not None:
                group = ParsedGroup(name=pending[1], count=pending[0])
                unit.groups.append(group)
                pending = None
            target = group.items if group is not None else unit.items
            if counted:
                target[counted["name"].strip()] += int(counted["count"])
            elif (enhancement := _ENHANCEMENT.match(text)):
                unit.enhancements.append(enhancement["name"].strip())
            elif text.lower() == "warlord":
                unit.warlord = True
            else:
                target[text] += 1
            continue
        settle_pending()
        group = None
        if text.lower() == "warlord":
            unit.warlord = True
        elif (enhancement := _ENHANCEMENT.match(text)):
            unit.enhancements.append(enhancement["name"].strip())
        elif counted:
            pending = (int(counted["count"]), counted["name"].strip())
        else:
            unit.items[text] += 1
    settle_pending()
    return parsed


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def singular_key(name: str) -> str:
    # (Close enough to compare names: "Ironhail Heavy Stubbers" and
    # "Ironhail Heavy Stubber".)
    key = _key(name)
    for plural, single in (("ves", "f"), ("ies", "y"), ("s", "")):
        if key.endswith(plural):
            return key[: -len(plural)] + single
    return key


def find_name(wanted: str, names) -> str | None:
    # The one of `names` that `wanted` names: the same letters and digits,
    # else the same but for a plural.
    names = list(names)
    exact = [n for n in names if _key(n) == _key(wanted)]
    if exact:
        return exact[0]
    loose = [n for n in names if singular_key(n) == singular_key(wanted)]
    return loose[0] if loose else None


def names_in(line: str, names) -> tuple[list[str], list[str]]:
    # The `names` a header line lists ("Medusa's Wrath and Phobos Shadow
    # Force (3 Detachment Points)"), and what's left of it that isn't one -
    # split on "and" and commas.
    text = re.sub(r"\([^)]*\)", "", line).strip()
    found: list[str] = []
    for name in sorted(names, key=len, reverse=True):
        pattern = re.compile(re.escape(name).replace("\\'", "['’]").replace("'", "['’]"), re.I)
        if pattern.search(text):
            found.append(name)
            text = pattern.sub(" , ", text)
    rest = [
        part.strip()
        for part in re.split(r",|\band\b|\+|/", text)
        if part.strip()
    ]
    return found, rest
