# The Munitorum Field Manual (https://40k-rules.warhammer-community.com -
# it was https://mfm.warhammer-community.com, which redirects there): GW's
# points values for every faction, as a web app - an index page linking a
# page per faction (/en/<slug>; the index also links core-rules and
# update-log, which have no units). Each page is server-rendered by Next.js,
# and its content is in the page's React Server Components payload (the
# `self.__next_f.push([1, "..."])` scripts): rows of `<id>:<json>`, where an
# element is ["$", tag, key, props] and "$L<id>" / "$<id>" point at another
# row. Unit names and their points are in rows of their own, so the payload
# is resolved into one tree first, then read by the markup's classes.
#
# A page can hold more than one payload (each push its own stream, with its
# own row ids - the same id meaning different rows in each): a push that
# starts with a row already seen starts a new one, and each is resolved on
# its own.
#
# A unit's entry: a header (its name, uppercase - and, if its points changed
# in this version, a ▲ or ▼ after it), then sections - each a
# heading and a list of "<label> ... <n> pts" lines:
#   "YOUR UNIT COSTS" / "YOUR 1ST TO 2ND UNITS COST" / "YOUR 3RD + UNIT COSTS"
#       ("N model(s)" lines: the cost at that starting strength, for that
#       copy of the unit in an army on - see unit_points.py)
#   "WARGEAR OPTIONS" ("per <item>" lines: on top, per item taken)
#   "LEADER" / "SUPPORT" / "BODYGUARD UNITS UPDATED" (not points: ignored)
#
# A page's units come under a heading ("UNITS"), and some pages list them
# all again under "EVERY MODEL HAS THE IMPERIUM KEYWORD": what each costs in
# an army of another faction (e.g. Inquisitor Draxus, allied in) - its
# entry's `ally_costs`. The same cards also turn up outside either heading,
# with either cost: on such a page, only those under a heading are read.
#
# Fetching needs only the standard library. Importing what's fetched is
# unit_points.py (next to this).

from __future__ import annotations

import html
import json
import re
import urllib.request
from dataclasses import asdict, dataclass, field

BASE = "https://40k-rules.warhammer-community.com"
LOCALE = "en"
# (A browser-like agent: the site serves the same page either way, but some
# CDNs turn away a bare urllib one.)
USER_AGENT = "Mozilla/5.0 (compatible; grimsim points import)"


@dataclass
class UnitCost:
    # The unit's cost at `models` starting strength, for its `from_copy`th
    # copy in an army on (1: every copy, unless a later tier says otherwise).
    # `composition`: the models by name, when the line names them ("1 Sword
    # Brother, 4 Neophytes, 5 Initiates" - `models` their total) rather than
    # "N models"; two lines can have the same total (e.g. 6 Wolf Guard
    # Headtakers, or 3 and 3 Hunting Wolves).
    from_copy: int
    models: int
    points: int
    composition: list[tuple[int, str]] | None = None


@dataclass
class WargearCost:
    # Per item taken, on top of the unit's cost - a weapon, a piece of
    # wargear, or (a "+ 1 <model>" line under a unit's costs) a model added.
    name: str
    points: int


@dataclass
class UnitEntry:
    name: str
    costs: list[UnitCost] = field(default_factory=list)
    wargear: list[WargearCost] = field(default_factory=list)
    # "▲" or "▼" if its points went up or down in this version.
    change: str | None = None
    # Its costs in an army of another faction whose every model has
    # `ally_keyword` (IMPERIUM), if the page lists them.
    ally_costs: list[UnitCost] = field(default_factory=list)
    ally_keyword: str | None = None
    # The heading it's under on its page ("UNITS"; "PLAGUE LEGIONS": another
    # faction's units this one's armies can include).
    section: str | None = None


@dataclass
class FactionPage:
    slug: str
    title: str
    version: str | None
    units: list[UnitEntry]
    # Lines that weren't understood ("<section>: <label> <points>"), to check.
    unparsed: list[str] = field(default_factory=list)

    def to_json(self) -> dict:
        return asdict(self)


def fetch(url: str, timeout: float = 30) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8")


def faction_slugs(index_html: str, locale: str = LOCALE) -> list[str]:
    # The faction pages the index links to, in its order.
    found = []
    for slug in re.findall(rf'href="/{locale}/([a-z0-9-]+)"', index_html):
        if slug not in found:
            found.append(slug)
    return found


# --- the RSC payload ---------------------------------------------------------


_ROW = re.compile(r"(?m)^([0-9a-f]+):(.*)$")


def _rows_of(stream: str) -> dict[str, object]:
    # A stream's rows, by id: each JSON (rows that aren't - module
    # references, text chunks - are left out).
    rows: dict[str, object] = {}
    for match in _ROW.finditer(stream):
        body = match.group(2)
        if body[:1] not in ("[", "{", '"'):
            continue
        try:
            rows[match.group(1)] = json.loads(body)
        except json.JSONDecodeError:
            continue
    return rows


def payloads(page_html: str) -> list[dict[str, object]]:
    # Each of the page's payloads' rows (see the top).
    streams: list[str] = []
    seen: set[str] = set()
    for chunk in re.findall(r"self\.__next_f\.push\((\[.*?\])\)</script>", page_html, flags=re.S):
        try:
            entry = json.loads(chunk)
        except json.JSONDecodeError:
            continue
        if len(entry) < 2 or not isinstance(entry[1], str):
            continue
        first = re.match(r"([0-9a-f]+):", entry[1])
        if not streams or (first and first.group(1) in seen):
            streams.append("")
            seen = set()
        streams[-1] += entry[1]
        seen.update(m.group(1) for m in _ROW.finditer(entry[1]))
    return [_rows_of(stream) for stream in streams]


def payload_rows(page_html: str) -> dict[str, object]:
    # The first payload's rows.
    found = payloads(page_html)
    return found[0] if found else {}


@dataclass
class Node:
    tag: str
    key: str | None
    cls: str
    children: list

    def text(self) -> str:
        return text_of(self.children)


_REF = re.compile(r"\$L?([0-9a-f]+)")


def resolve(value, rows: dict, seen: frozenset = frozenset()):
    # The value with each row reference replaced by its row, and each element
    # as a Node (its children always a list).
    if isinstance(value, str):
        match = _REF.fullmatch(value)
        if match and match.group(1) in rows and match.group(1) not in seen:
            ref = match.group(1)
            return resolve(rows[ref], rows, seen | {ref})
        return value
    if isinstance(value, list):
        if len(value) == 4 and value[0] == "$" and isinstance(value[3], dict):
            props = value[3]
            children = resolve(props.get("children"), rows, seen)
            if not isinstance(children, list):
                children = [] if children is None else [children]
            return Node(
                tag=str(value[1]), key=value[2], cls=props.get("className") or "",
                children=children,
            )
        return [resolve(v, rows, seen) for v in value]
    return value


def text_of(value) -> str:
    if isinstance(value, str):
        return "" if value.startswith("$") else html.unescape(value)
    if isinstance(value, Node):
        return value.text()
    if isinstance(value, list):
        return " ".join(t for t in (text_of(v) for v in value) if t.strip()).strip()
    return ""


def walk(value):
    if isinstance(value, Node):
        yield value
        for child in value.children:
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


# --- a faction page ----------------------------------------------------------

# (After a ▲/▼ and the change, if it changed: "▲ (+10) 65 pts".)
_POINTS = re.compile(r"^(?:[▲▼]\s*\([+-]?\d+\)\s*)?(\d[\d,]*)\s*pts$", re.I)
_MODELS = re.compile(r"^(\d+)\s+models?$", re.I)
_PART = re.compile(r"^(\d+)\s+(\D.*)$")
_EXTRA = re.compile(r"^\+\s*(\d+)\s+(\D.*)$")
_FROM_COPY = re.compile(r"(\d+)(?:ST|ND|RD|TH)\s*\+", re.I)
_VERSION = re.compile(r"^v\d+(?:\.\d+)*$")
_ALLY_SECTION = re.compile(r"^EVERY MODEL HAS THE\s+(.+?)\s+KEYWORD$", re.I)


def ally_keyword(heading: str | None) -> str | None:
    # "EVERY MODEL HAS THE IMPERIUM KEYWORD" -> "IMPERIUM"; any other: None.
    match = _ALLY_SECTION.match(clean(heading or ""))
    return match.group(1).upper() if match else None


def _header(node: Node) -> Node | None:
    # A unit entry's header: its first child, the name in large (the header
    # itself, or a span in it - one with a ▲/▼ after the name).
    first = next((c for c in node.children if isinstance(c, Node)), None)
    if first is None:
        return None
    if "text-xl" in first.cls:
        return first
    if any(isinstance(c, Node) and "text-xl" in c.cls for c in first.children):
        return first
    return None


def _is_unit(node: Node) -> bool:
    # A unit's entry: a card whose first child is its name's header.
    if node.tag != "div" or "print:break-inside-avoid-page" not in node.cls:
        return False
    return _header(node) is not None


def _name_and_change(header: Node) -> tuple[str, str | None]:
    spans = [c for c in header.children if isinstance(c, Node)]
    name = next((c for c in spans if "text-xl" in c.cls), None)
    if name is None:
        return header.text(), None
    change = next((c.text() for c in spans if c is not name and c.text() in ("▲", "▼")), None)
    return name.text(), change


def _sections(unit: Node):
    # Each section of a unit's entry: (heading, [(label, points text)]).
    for node in walk(unit.children[1:]):
        if node.tag != "div" or "space-y-1" not in node.cls:
            continue
        heading = None
        lines = []
        for child in walk(node.children):
            if heading is None and child.tag in ("div", "span") and (
                "bg-slate-200" in child.cls or "justify-between" in child.cls
            ):
                heading = child.text()
            elif child.tag == "li":
                spans = [c for c in child.children if isinstance(c, Node) and c.tag == "span"]
                if len(spans) >= 2:
                    lines.append((spans[0].text(), spans[-1].text()))
                else:
                    lines.append((child.text(), ""))
        if heading:
            yield heading, lines


def clean(name: str) -> str:
    # Typographic apostrophes as plain ones, spaces collapsed.
    return re.sub(r"\s+", " ", name.replace("\u2019", "'").replace("\u2018", "'")).strip()


def points_of(text: str) -> int | None:
    match = _POINTS.match(text.strip())
    return int(match.group(1).replace(",", "")) if match else None


def composition_of(label: str) -> list[tuple[int, str]] | None:
    # "1 Sword Brother, 4 Neophytes" -> [(1, "Sword Brother"), (4, "Neophytes")].
    parts = []
    for part in label.split(","):
        match = _PART.match(part.strip())
        if not match:
            return None
        parts.append((int(match.group(1)), clean(match.group(2))))
    return parts or None


def from_copy(heading: str) -> int:
    # "YOUR 3RD + UNIT COSTS" -> 3; "YOUR UNIT COSTS", "YOUR 1ST TO 2ND
    # UNITS COST" -> 1.
    match = _FROM_COPY.search(heading)
    return int(match.group(1)) if match else 1


def parse_unit(unit: Node, unparsed: list[str]) -> UnitEntry:
    name, change = _name_and_change(_header(unit))
    entry = UnitEntry(name=clean(name), change=change)
    for heading, lines in _sections(unit):
        upper = heading.upper()
        if "COST" in upper:
            copy = from_copy(upper)
            for label, points in lines:
                label, cost = clean(label), points_of(points)
                models, extra = _MODELS.match(label), _EXTRA.match(label)
                parts = None if (models or extra) else composition_of(label)
                if cost is None:
                    unparsed.append(f"{entry.name} / {heading}: {label} {points}")
                elif models:
                    entry.costs.append(UnitCost(copy, int(models.group(1)), cost))
                elif extra:
                    # (Per model added: "+ 1 Tidewall Defence Platform".)
                    if not any(w.name == clean(extra.group(2)) for w in entry.wargear):
                        entry.wargear.append(
                            WargearCost(clean(extra.group(2)), cost // int(extra.group(1)))
                        )
                elif parts:
                    entry.costs.append(UnitCost(copy, sum(n for n, _ in parts), cost, parts))
                else:
                    unparsed.append(f"{entry.name} / {heading}: {label} {points}")
        elif "WARGEAR" in upper:
            for label, points in lines:
                cost = points_of(points)
                name = clean(re.sub(r"^per\s+", "", label.strip(), flags=re.I))
                if cost is not None and name:
                    entry.wargear.append(WargearCost(name, cost))
                else:
                    unparsed.append(f"{entry.name} / {heading}: {label} {points}")
        # (LEADER, SUPPORT, BODYGUARD...: who it attaches to - not points.)
    return entry


def parse_faction(slug: str, page_html: str) -> FactionPage:
    unparsed: list[str] = []
    title, version = slug, None
    # Each card by its key, with the heading it's under (None: none before it
    # in its row's tree). (The same card is reachable from more than one
    # row, and can be in more than one payload.)
    cards: dict[tuple[str | None, str], Node] = {}
    for rows in payloads(page_html):
        for row in rows.values():
            tree = resolve(row, rows)
            section = None
            for node in walk(tree):
                if node.tag == "h1" and title == slug:
                    title = node.text() or slug
                if version is None and _VERSION.match(node.text()) and not node.children[1:]:
                    version = node.text()
                if node.tag == "h3":
                    section = clean(node.text())
                if _is_unit(node):
                    key = node.key or text_of(node.children[:1])
                    cards.setdefault((section, key), node)
    allied = any(ally_keyword(section) for section, _ in cards)
    units: dict[str, UnitEntry] = {}
    for (section, key), node in cards.items():
        if ally_keyword(section) or (allied and section is None):
            continue
        if key not in units:
            units[key] = parse_unit(node, unparsed)
            units[key].section = section
    for (section, key), node in cards.items():
        keyword = ally_keyword(section)
        if keyword and key in units and not units[key].ally_costs:
            ally = parse_unit(node, [])
            units[key].ally_costs = ally.costs
            units[key].ally_keyword = keyword
    # (Detachments' cards look like units' - with no costs.)
    units = {k: u for k, u in units.items() if u.costs or u.wargear}
    return FactionPage(slug=slug, title=title, version=version,
                       units=list(units.values()), unparsed=unparsed)


def fetch_all(locale: str = LOCALE, only: list[str] | None = None) -> list[FactionPage]:
    # Every faction page the index links to (or just `only`'s slugs), parsed.
    slugs = faction_slugs(fetch(f"{BASE}/{locale}"), locale)
    if only:
        slugs = [s for s in slugs if s in only]
    return [parse_faction(slug, fetch(f"{BASE}/{locale}/{slug}")) for slug in slugs]
