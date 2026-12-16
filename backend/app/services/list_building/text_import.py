# Reads an army list exported as text into blocks, without looking anything
# up - app/routers/list_import.py works out what each block is (the list's
# name, its faction, Chapter, detachments, disposition, battle size, or a
# unit) by matching it to the data. It's meant to be loose: any reasonable
# export, e.g. the official app's
#
#   Warcrimes wcw (2,000 Points)            <- a line: a block
#   Space Marines
#   Medusa's Wrath and Phobos Shadow Force (3 Detachment Points)
#   CHARACTERS                              <- a section heading
#   Techmarine80 Points                     <- a unit and its listed points
#   • 1x Forge Bolter                       <- an item (its one model's)
#   • Warlord
#   • Enhancements: Adept of the Omnissiah
#   Eliminator Squad85 Points
#   • 1x Eliminator Sergeant                <- a model group: how many of
#   ◦ 1x Las Fusil                             a model, and its items (the
#   • 2x Eliminator                            group's total of each)
#   ◦ 2x Las Fusil
#
# its shorter one
#
#   Lokhust Destroyers x6 (190 Points)      <- 6 models, as equipped
#     • Leader: Lokhust Lord                <- a unit attached to it
#   Lokhust Lord (100 Points)
#     • Leading: Lokhust Destroyers         <- the unit it's attached to
#
# or a roster with each unit on one line
#
#   ++ Army Roster (Necrons) [2,000pts] ++
#   Char1: 1x Overlord (110 pts): Warlord, Tachyon arrow, Enhancement: Phylactery
#   Lychguard [160pts]: 10x Lychguard (Warscythe)
#
# A bullet (any of • ◦ ▪ · - * –) is under the one before it (a model
# group's item) when it's marked ◦/▪ or indented more than its unit's first
# bullet. A bullet starts a block of its own - a unit in a bulleted list -
# when there's no line before it, it's in capitals ("- HQ"), it has points
# of its own ("- Necron Warriors (90 pts)"; "+15 pts" is an item's cost),
# or it's no further in than the bullet its block started with.

from __future__ import annotations

import copy
import difflib
import re
from collections import Counter
from dataclasses import dataclass, field

# Points, anywhere in a line: "(110 Points)", "[110pts]", "- 110 pts", "110 Points".
_POINTS = re.compile(
    r"[\[(]?\s*[-–—]?\s*\+?(?P<points>\d[\d,]*)\s*(?:points|pts|pt)\b\.?\s*[\])]?", re.I
)
# A bare "(110)" at the end of a unit's line.
_BARE_POINTS = re.compile(r"\s*[\[(]\s*(?P<points>\d[\d,]*)\s*[\])]\s*$")
_COUNTED = re.compile(r"^(?P<count>\d+)\s*x?\s+(?P<name>\D.*)$", re.I)
_LEAD_COUNT = re.compile(r"^(?P<count>\d+)\s*x\s*(?P<name>\D.*)$", re.I)
# (A unit line's own count needs no "x": "10 Lychguard - 160pts".)
_BARE_COUNT = re.compile(r"^(?P<count>\d+)\s+(?P<name>[^\d\s].*)$")
_REPEAT = re.compile(r"\s*[(\[]\s*[x×]\s*(?P<count>\d+)\s*[)\]]\s*$", re.I)
_TRAIL_COUNT = re.compile(r"^(?P<name>.*?)\s+[x×]\s*(?P<count>\d+)$", re.I)
_LABEL = re.compile(r"^(?:char|unit)\s*\d+\s*[:.)]\s*", re.I)
_ENHANCEMENT = re.compile(r"^(?:enhancements?|upgrades?|relics?)\s*[:\-]\s*(?P<name>.+)$", re.I)
# A detachment rule it's selected for ("Selected: Houndpack Alphas").
_SELECTED = re.compile(r"^(?:selected(?:\s+for)?|detachment\s+rule)\s*[:\-]\s*(?P<name>.+)$", re.I)
_WARLORD = re.compile(r"^warlord\b(?:\s*[:\-]\s*(?:yes|true))?$", re.I)
_LEADING = re.compile(
    r"^(?:leading|leads|attached\s+to|joined\s+to|joins)\s*[:\-]?\s*(?P<name>.+)$", re.I
)
_LEADERS = re.compile(
    r"^(?:leaders?|led\s+by|attached(?:\s+leaders?)?)\s*[:\-]\s*(?P<name>.+)$", re.I
)
_BULLET = re.compile(r"^(?P<indent>\s*)(?P<mark>[•◦▪·\-*–])\s+(?P<text>.*)$")
_CHILD_MARKS = {"◦", "▪"}
# Decorations around a line: "++ Army Roster ++", "## CHARACTERS", "**Lychguard**".
_DECORATION = re.compile(r"^[\s+#*=_~>|]+|[\s+#*=_~|]+$")


@dataclass
class ParsedGroup:
    # A model group: `count` of the model `name`, with the group's items
    # (each the total the group has).
    name: str
    count: int
    items: Counter = field(default_factory=Counter)


@dataclass
class ParsedUnit:
    # A block: a line (`raw`, as written), and what's listed under it or
    # after its colon. Whether it's a unit is decided when it's matched.
    raw: str
    name: str
    points: int | None = None
    # How many models it has ("Lychguard x10", "10x Lychguard"), if it says.
    size: int | None = None
    warlord: bool = False
    enhancements: list[str] = field(default_factory=list)
    # Detachment rules it's selected for (e.g. Houndpack Alphas).
    selected_rules: list[str] = field(default_factory=list)
    # What's listed for it that isn't a model group, in order: items (a
    # one-model unit's), and anything else not understood here (an
    # enhancement or a model, without saying so - matched later).
    items: Counter = field(default_factory=Counter)
    groups: list[ParsedGroup] = field(default_factory=list)
    # The unit it leads ("Leading: Lychguard"), and those leading it
    # ("Leader: Overlord").
    leading: str | None = None
    leaders: list[str] = field(default_factory=list)
    # How many of it the list takes ("Ophydian Destroyers x3 (80 Points)
    # (x2)"): parse gives each its own block.
    copies: int = 1

    @property
    def detailed(self) -> bool:
        # Whether anything's listed for it, or it has a size or points (a
        # header line, or a section heading, has none).
        return bool(
            self.points is not None or self.size is not None or self.warlord
            or self.enhancements or self.selected_rules or self.items or self.groups or self.leading or self.leaders
        )


@dataclass
class ParsedList:
    blocks: list[ParsedUnit] = field(default_factory=list)


def _points(text: str) -> int:
    return int(text.replace(",", ""))


def clean(line: str) -> str:
    # The line without decorations, typographic quotes as plain ones.
    line = line.replace("’", "'").replace("‘", "'").replace(" ", " ")
    line = re.sub(r"\*\*|__|`", "", line)  # (markdown emphasis, anywhere)
    return re.sub(r"\s+", " ", _DECORATION.sub("", line)).strip()


def is_section(line: str) -> bool:
    # A section heading: "CHARACTERS", "OTHER DATASHEETS", "+ HQ +".
    text = clean(line)
    return (
        any(c.isalpha() for c in text) and text == text.upper()
        and not any(c.isdigit() for c in text) and ":" not in text
    )


def split_points(line: str) -> tuple[str, int | None]:
    # "Caanok Var100 Points" -> ("Caanok Var", 100); "Name (2,000 Points)",
    # "Name [2,000pts]" -> ("Name", 2000); anything else -> (line, None).
    text = clean(line)
    matches = list(_POINTS.finditer(text))
    if not matches:
        return text, None
    match = matches[-1]
    rest = (text[: match.start()] + " " + text[match.end():]).strip(" -–—:,")
    return re.sub(r"\s+", " ", rest).strip(), _points(match["points"])


def _has_cost(text: str) -> bool:
    # Whether it has points of its own ("110 pts", "(90)") rather than an
    # added cost ("+15 pts").
    text = clean(text)
    return bool(_BARE_POINTS.search(text)) or any(
        "+" not in m.group(0) for m in _POINTS.finditer(text)
    )


def _strip_points(text: str) -> str:
    # A name without a cost after it ("Phylactery (+15 pts)").
    return split_points(text)[0]


def _split_top(text: str) -> list[str]:
    # Comma-separated parts, not splitting inside brackets.
    parts, depth, current = [], 0, ""
    for char in text:
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth = max(0, depth - 1)
        if char in ",;" and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += char
    parts.append(current)
    return [p.strip() for p in parts if p.strip()]


def _unit_line(line: str) -> ParsedUnit:
    # A line: its name, points, size, and what's listed after its colon
    # ("Overlord (110 pts): Warlord, Tachyon arrow").
    text = _LABEL.sub("", clean(line))
    copies = 1
    # (Taken more than once: a trailing "(x2)".)
    if (repeat := _REPEAT.search(text)):
        copies, text = int(repeat["count"]), text[: repeat.start()]
    # (What it has, on the same line: "Lychguard x10 (160 Points) • Leader: Overlord".)
    text, *details = re.split(r"\s+[•|]\s+", text)
    head, inline = text, ""
    colon = re.search(r":\s", text)
    if colon:
        before = text[: colon.start()]
        # (After a colon that follows the points: what it has.)
        if _POINTS.search(before) or _BARE_POINTS.search(before):
            head, inline = before, text[colon.end():]
    # (After the points: "x2" more of it, or "(Warlord, Tachyon arrow)".)
    if (cost := list(_POINTS.finditer(head))):
        tail = head[cost[-1].end():].strip(" -–—,")
        if (more := re.fullmatch(r"[x×]\s*(\d+)", tail, re.I)):
            head, copies = head[: cost[-1].end()], int(more[1])
        elif (listed := re.fullmatch(r"[(\[](.*)[)\]]", tail)):
            head = head[: cost[-1].end()]
            inline = ", ".join(part for part in (listed[1], inline) if part)
    name, points = split_points(head)
    if points is None and (bare := _BARE_POINTS.search(name)):
        name, points = name[: bare.start()].strip(), _points(bare["points"])
    unit = ParsedUnit(raw=clean(line), name=name, points=points)
    if (count := _LEAD_COUNT.match(unit.name) or _BARE_COUNT.match(unit.name)):
        unit.name, unit.size = count["name"].strip(), int(count["count"])
    elif (count := _TRAIL_COUNT.match(unit.name)):
        unit.name, unit.size = count["name"].strip(), int(count["count"])
    unit.name = unit.name.strip(" -–—:,")
    unit.copies = copies
    group = None
    for part in _split_top(inline):
        group = _detail(unit, part, None) or group
    for part in details:
        _detail(unit, part, None)
    return unit


def _items_in(text: str) -> tuple[str, list[tuple[int | None, str]]]:
    # "Lychguard (Warscythe, 2x Dispersion shield)" -> ("Lychguard",
    # [(None, "Warscythe"), (2, "Dispersion shield")]).
    match = re.match(r"^(?P<name>[^(\[]+?)\s*[(\[](?P<inner>.*)[)\]]\s*$", text)
    if not match:
        return text, []
    items = []
    for part in _split_top(match["inner"]):
        part = _strip_points(part)
        counted = _COUNTED.match(part)
        items.append((int(counted["count"]), counted["name"].strip()) if counted else (None, part))
    return match["name"].strip(), [(n, i) for n, i in items if i]


def _detail(unit: ParsedUnit, text: str, group: ParsedGroup | None) -> ParsedGroup | None:
    # One thing listed for a unit (a bullet, or a part after its colon) -
    # under `group`, if it's one of a model group's items. Returns the model
    # group it starts, if it's one ("10x Lychguard (Warscythe)", its items
    # in brackets).
    text = clean(text)
    if not text:
        return None
    if _WARLORD.match(text):
        unit.warlord = True
    elif (leading := _LEADING.match(text)):
        unit.leading = _strip_points(leading["name"])
    elif (leaders := _LEADERS.match(text)):
        unit.leaders += [_strip_points(n) for n in _split_top(leaders["name"])]
    elif (enhancement := _ENHANCEMENT.match(text)):
        unit.enhancements.append(_strip_points(enhancement["name"]))
    elif (selected := _SELECTED.match(text)):
        unit.selected_rules.append(selected["name"].strip())
    else:
        text = _strip_points(text)
        counted = _COUNTED.match(text)
        count = int(counted["count"]) if counted else None
        name, inner = _items_in(counted["name"].strip() if counted else text)
        if group is not None:
            # (Uncounted under a group of several: one each.)
            group.items[name] += count if count is not None else group.count
            return None
        if inner:
            started = ParsedGroup(name=name, count=count or 1)
            for n, item in inner:
                started.items[item] += n if n is not None else started.count
            unit.groups.append(started)
            return started
        unit.items[name] += count or 1
    return None


def parse(text: str) -> ParsedList:
    lines = [line.rstrip() for line in text.replace("\r", "").split("\n")]
    # (Blank lines, and ones that are only decoration - "+++++".)
    lines = [line for line in lines if clean(line)]
    if not lines:
        raise ValueError("the list is empty")

    parsed = ParsedList()
    unit: ParsedUnit | None = None
    group: ParsedGroup | None = None
    base_indent: int | None = None
    # The indent of the bullet its block started with (-1: a line).
    block_indent = -1
    # A top-level "Nx Name" not yet known as a group (it is if things are
    # listed under it).
    pending: tuple[int, str] | None = None

    def settle_pending() -> None:
        nonlocal pending
        if pending is not None and unit is not None:
            unit.items[pending[1]] += pending[0]
        pending = None

    for raw in lines:
        bullet = _BULLET.match(raw)
        indent = len(bullet["indent"].expandtabs(4)) if bullet else -1
        if (
            bullet is None or unit is None or is_section(bullet["text"])
            or indent <= block_indent
            or (_has_cost(bullet["text"]) and (base_indent is None or indent <= base_indent))
        ):
            settle_pending()
            group = None
            base_indent = None
            block_indent = indent
            unit = _unit_line(bullet["text"] if bullet else raw)
            parsed.blocks.append(unit)
            continue
        text = clean(bullet["text"])
        if base_indent is None:
            base_indent = indent
        child = bullet["mark"] in _CHILD_MARKS or indent > base_indent
        if child and (pending is not None or group is not None):
            if pending is not None:
                group = ParsedGroup(name=pending[1], count=pending[0])
                unit.groups.append(group)
                pending = None
            _detail(unit, text, group)
            continue
        settle_pending()
        group = None
        counted = _COUNTED.match(_strip_points(text))
        if counted and not _items_in(counted["name"])[1]:
            pending = (int(counted["count"]), counted["name"].strip())
        else:
            group = _detail(unit, text, None)
    settle_pending()
    parsed.blocks = [
        taken for block in parsed.blocks
        for taken in [block] + [copy.deepcopy(block) for _ in range(block.copies - 1)]
    ]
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


def close_name(wanted: str, names, cutoff: float = 0.85) -> str | None:
    # find_name, else the closest of `names` (a typo, a dropped word).
    names = list(names)
    found = find_name(wanted, names)
    if found is not None or not _key(wanted):
        return found
    keys = {_key(n): n for n in names}
    near = difflib.get_close_matches(_key(wanted), list(keys), n=1, cutoff=cutoff)
    return keys[near[0]] if near else None


def contains_name(line: str, names) -> list[str]:
    # The `names` that appear in a line as whole words (longest first, not
    # overlapping) - "FACTION KEYWORD: Xenos - Necrons" names Necrons.
    text = " " + re.sub(r"[^a-z0-9]+", " ", clean(line).lower().replace("'", "")) + " "
    found = []
    for name in sorted(names, key=len, reverse=True):
        words = re.sub(r"[^a-z0-9]+", " ", name.lower().replace("'", "")).strip()
        if words and f" {words} " in text:
            found.append(name)
            text = text.replace(f" {words} ", " | ")
    return found


def names_in(line: str, names) -> tuple[list[str], list[str]]:
    # The `names` a header line lists ("Medusa's Wrath and Phobos Shadow
    # Force (3 Detachment Points)"), and what's left of it that isn't one -
    # split on "and", commas, "+", "/" and "&".
    text = re.sub(r"\([^)]*\)|\[[^\]]*\]", "", clean(line)).strip()
    text = re.sub(r"^(?:detachments?)\s*:\s*", "", text, flags=re.I)
    found = contains_name(text, names)
    for name in found:
        words = r"\W+".join(re.escape(w) for w in re.findall(r"[A-Za-z0-9]+", name.replace("'", "")))
        text = re.sub(words.replace(r"\W+", r"[\W']*"), " , ", text.replace("'", ""), flags=re.I)
    rest = [part.strip() for part in re.split(r",|\band\b|\+|/|&", text) if part.strip()]
    return found, rest
