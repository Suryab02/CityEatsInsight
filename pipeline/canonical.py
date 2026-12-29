"""Decide which raw names are the same place, and which dish strings are the same dish.

Places: once per run, the AI sees the city's known places and the names it hasn't
mapped yet, and assigns each new name to an existing place or a new one. A branch
("Bawarchi, RTC X Roads") stays attached to its mention, so a chain is ranked once
while each branch keeps its own reviews. Decisions are stored, so a name is only
ever decided once. If the AI step fails, a word-matching rule decides instead.

Dishes: variants are grouped into the family people search for
("chicken dum biryani" -> "biryani"), shared across all cities.
"""

import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher

from .extract import call_with_retry
from .text import fold, name_tokens, squashed

BATCH = 120

PLACE_SCHEMA = {
    "type": "object",
    "properties": {"assignments": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "raw": {"type": "string"},
            "place": {"type": "string"},
            "branch": {"type": "string"},
            "not_a_place": {"type": "boolean"},
        },
        "required": ["raw", "place", "branch", "not_a_place"],
    }}},
    "required": ["assignments"],
}

PLACE_PROMPT = """You are cleaning restaurant names people wrote in Reddit comments about {city}.

Known places (canonical names):
{known}

New names, with how often each was written and areas mentioned with it:
{new}

For every new name return:
- raw: the new name exactly as given.
- place: the canonical name. If it is a known place (any spelling, abbreviation, or a branch of it),
  use the known name exactly. If several new names are the same place, give them the same canonical name.
  Otherwise give the clean, commonly used name in Title Case (e.g. "Shah Ghouse", not "shah ghouse hotel tolichowki").
  Fix obvious misspellings, keep the place's own styling ("HotBox", "MTR"), and leave out the city name.
- branch: the branch or neighbourhood if the name includes one ("RTC X Roads"), else "".
- not_a_place: true if it is a generic description, a dish, a chain category, a delivery app, or a place that
  doesn't serve food (a mall, cinema, park or shop), not one eatery.
Different businesses that merely share a word are NOT the same place."""

DISH_SCHEMA = {
    "type": "object",
    "properties": {"dishes": {"type": "array", "items": {
        "type": "object",
        "properties": {"raw": {"type": "string"}, "dish": {"type": "string"}},
        "required": ["raw", "dish"],
    }}},
    "required": ["dishes"],
}

DISH_PROMPT = """Group these dish names, written in Reddit comments about Indian food places, into the
dish people would search for. Use short lowercase names.
- Variants of one dish share a name: "mutton biryani", "chicken dum biryani" -> "biryani";
  "masala dosa", "ghee roast dosa" -> "dosa"; "irani chai", "tea" -> "chai".
- Keep distinct dishes distinct: "haleem", "osmania biscuit", "filter coffee", "mandi".
- Use "" for things that are not a dish ("food", "ambience", "service", "buffet").

Dish names:
{names}"""

# Used when the AI step is unavailable.
DISH_FAMILIES = [
    "biryani", "dosa", "idli", "vada", "haleem", "mandi", "kebab", "shawarma", "momos", "pizza", "burger",
    "pani puri", "chaat", "thali", "paratha", "naan", "butter chicken", "filter coffee", "coffee", "chai",
    "ice cream", "falooda", "pastry", "cake", "noodles", "fried rice", "sandwich", "pasta", "rolls",
    "fish", "prawns", "crab", "pav bhaji", "vada pav", "dal", "paneer", "lassi", "juice",
]


def _slug(name: str, taken: set[str]) -> str:
    base = fold(name).replace(" ", "-") or "place"
    slug, i = base, 2
    while slug in taken:
        slug, i = f"{base}-{i}", i + 1
    return slug


def _new_place(names: dict, canonical: str) -> str:
    for pid, p in names["places"].items():
        if fold(p["name"]) == fold(canonical):
            return pid
    pid = _slug(canonical, set(names["places"]))
    names["places"][pid] = {"name": canonical}
    return pid


def _rule_assign(names: dict, raw: str) -> dict:
    """Fallback: join a known place whose distinctive words match, else start a new one."""
    tokens = name_tokens(raw)
    if not tokens:
        return {"place": None, "branch": ""}
    words = set(fold(raw).split())
    for pid, p in names["places"].items():
        known = name_tokens(p["name"])
        if known == tokens or (known and known < tokens and set(fold(p["name"]).split()) <= words):
            extra = [w for w in fold(raw).split() if w not in set(fold(p["name"]).split())]
            branch = " ".join(w for w in extra if w in tokens).title()
            return {"place": pid, "branch": branch}
    return {"place": _new_place(names, raw.strip()), "branch": ""}


DISH_WORDS = {f.replace(" ", "") for f in DISH_FAMILIES} | {"burger", "burgers", "pizzas", "shawarma", "chaat", "momos"}


def _same_name(a: str, b: str) -> bool:
    """'Shiv Shakti bakers' = 'Shivshakti', 'Khushaal Bakery' = 'Khushal bakery'; short names must match exactly."""
    if min(len(a), len(b)) < 6 or a in DISH_WORDS or b in DISH_WORDS:  # 'Shawarma Spot' is not 'Shawarma Corner'
        return False
    return a == b or SequenceMatcher(None, a, b).ratio() >= 0.9


def merge_duplicate_places(store, log=print) -> int:
    """Join places that differ only in spacing or a letter, keeping the most mentioned spelling.
    A safety net for when the AI grouping is unavailable or misses one."""
    names = store.names
    counts = Counter()
    for m in store.mentions:
        pid = names["raw"].get(fold(m["place"]), {}).get("place")
        if pid:
            counts[pid] += 1
    order = sorted(names["places"], key=lambda pid: -counts[pid])
    keys = {pid: squashed(names["places"][pid]["name"]) for pid in order}
    joined = {pid: fold(names["places"][pid]["name"]).replace(" ", "") for pid in order}  # 'bake house' = 'bakehouse'
    merged = {}
    for i, pid in enumerate(order):
        if pid in merged:
            continue
        for other in order[i + 1:]:
            if other not in merged and (_same_name(keys[pid], keys[other])
                                        or (len(joined[pid]) >= 6 and joined[pid] == joined[other])):
                merged[other] = pid
    for entry in names["raw"].values():
        if entry.get("place") in merged:
            entry["place"] = merged[entry["place"]]
    for pid in merged:
        del names["places"][pid]
    if merged:
        log(f"  merged {len(merged)} duplicate spellings")
    return len(merged)


def assign_places(store, city_name: str, model, log=print) -> None:
    """Map every unmapped raw place name in the store to a canonical place."""
    names = store.names
    counts = Counter(m["place"] for m in store.mentions)
    areas = defaultdict(Counter)
    for m in store.mentions:
        if m.get("area"):
            areas[m["place"]][m["area"]] += 1
    pending = [r for r, _ in counts.most_common() if fold(r) not in names["raw"]]
    if not pending:
        merge_duplicate_places(store, log)
        return

    for start in range(0, len(pending), BATCH):
        batch = pending[start:start + BATCH]
        known_list = sorted((p["name"] for p in names["places"].values()), key=str.lower)[:400]
        prompt = PLACE_PROMPT.format(
            city=city_name,
            known="\n".join(f"- {n}" for n in known_list) or "(none yet)",
            new="\n".join(f"- {r} ({counts[r]}x" + (f"; {', '.join(a for a, _ in areas[r].most_common(2))}" if areas[r] else "") + ")"
                          for r in batch),
        )
        try:
            reply = call_with_retry(model, prompt, PLACE_SCHEMA) if model else {"assignments": []}
        except Exception as e:
            log(f"  name grouping failed, using word matching: {e}")
            reply = {"assignments": []}

        decided = {}
        by_raw = {fold(r): r for r in batch}
        for a in reply.get("assignments", []):
            raw = by_raw.get(fold(str(a.get("raw", ""))))
            place = " ".join(str(a.get("place", "")).split())
            if not raw:
                continue
            if a.get("not_a_place") or not name_tokens(place):
                decided[raw] = {"place": None, "branch": ""}
            else:
                decided[raw] = {"place": _new_place(names, place), "branch": " ".join(str(a.get("branch", "")).split())}
        for raw in batch:
            names["raw"][fold(raw)] = decided.get(raw) or _rule_assign(names, raw)
    log(f"  {len(pending)} new names grouped into {len(names['places'])} places")
    merge_duplicate_places(store, log)


def _rule_dish(raw: str) -> str:
    f = fold(raw)
    for family in sorted(DISH_FAMILIES, key=len, reverse=True):
        if re.search(rf"\b{re.escape(family)}\b", f):
            return family
    return f


def assign_dishes(store, shared, model, log=print) -> None:
    pending = sorted({fold(d) for m in store.mentions for d in m["dishes"]} - set(shared.dishes))
    for start in range(0, len(pending), 200):
        batch = pending[start:start + 200]
        try:
            reply = call_with_retry(model, DISH_PROMPT.format(names="\n".join(batch)), DISH_SCHEMA) if model else {}
        except Exception as e:
            log(f"  dish grouping failed, using word matching: {e}")
            reply = {}
        decided = {fold(str(d.get("raw", ""))): fold(str(d.get("dish", ""))) for d in reply.get("dishes", [])}
        for raw in batch:
            shared.dishes[raw] = decided[raw] if raw in decided else _rule_dish(raw)
