"""Merge mentions of the same place and rank places.

Spellings are matched on their distinctive words ("Paradise", "Paradise Biryani" and
"paradise restaurant" are one place). A short name joins a longer one only when it
fits exactly one longer name, so "Bawarchi" doesn't swallow two different Bawarchis.

Each mention is weighted by how much the comment was upvoted and how recent it is.
Ranking uses positive minus negative weight, shrunk towards zero for places with
few mentions, so one glowing comment can't beat twenty good ones.
"""

import math
import time
from collections import Counter, defaultdict
from urllib.parse import quote_plus

from .text import fold, name_tokens

HALF_LIFE_DAYS = 180
TRENDING_DAYS = 30
MIN_MENTIONS = 2
TOP_PLACES = 60
QUOTES_PER_PLACE = 4
SENTIMENT_VALUE = {"positive": 1.0, "mixed": 0.25, "negative": -1.0}


def mention_weight(m: dict, now: float) -> float:
    upvotes = 1 + math.log1p(max(m["comment_score"], 0))
    age_days = max(now - m["created_utc"], 0) / 86400
    recency = 0.5 ** (age_days / HALF_LIFE_DAYS)
    return upvotes * recency


def group_mentions(mentions: list[dict]) -> list[list[dict]]:
    by_key: dict[frozenset, list[dict]] = defaultdict(list)
    for m in mentions:
        key = name_tokens(m["place"]) or frozenset([fold(m["place"])])
        by_key[key].append(m)

    def spelled_inside(short_key, long_key) -> bool:
        # every word of some short spelling, generic ones included, is in some long spelling:
        # "Paradise" fits "Paradise Food Court", "Sample Biryani House" doesn't fit "Sample Seafood Co"
        shorts = [set(fold(m["place"]).split()) for m in by_key[short_key]]
        longs = [set(fold(m["place"]).split()) for m in by_key[long_key]]
        return any(s <= l for s in shorts for l in longs)

    keys = sorted(by_key, key=len, reverse=True)
    target = {k: k for k in keys}
    for short in keys:
        supersets = [k for k in keys if len(k) > len(short) and short < k and spelled_inside(short, k)]
        # follow each superset to where it was itself merged
        roots = {target[k] for k in supersets}
        if len(roots) == 1:
            target[short] = roots.pop()

    groups: dict[frozenset, list[dict]] = defaultdict(list)
    for k, ms in by_key.items():
        groups[target[k]].extend(ms)
    return list(groups.values())


def _most_common(values, default=""):
    values = [v for v in values if v]
    return Counter(values).most_common(1)[0][0] if values else default


def _display_name(ms: list[dict]) -> str:
    # the spelling people use most; ties go to the shorter, cleaner one
    counts = Counter(m["place"].strip() for m in ms)
    return sorted(counts, key=lambda n: (-counts[n], len(n)))[0]


def build_place(ms: list[dict], city_name: str, now: float) -> dict:
    name = _display_name(ms)
    weights = [mention_weight(m, now) for m in ms]
    pos = sum(w for m, w in zip(ms, weights) if m["sentiment"] == "positive")
    neg = sum(w for m, w in zip(ms, weights) if m["sentiment"] == "negative")
    net = sum(w * SENTIMENT_VALUE[m["sentiment"]] for m, w in zip(ms, weights))

    n = len(ms)
    confidence = n / (n + 3)  # few mentions -> score pulled towards zero
    score = net * confidence

    dish_counts = Counter(d for m in ms for d in m["dishes"])
    recent = sum(1 for m in ms if now - m["created_utc"] <= TRENDING_DAYS * 86400)
    sentiments = Counter(m["sentiment"] for m in ms)

    # quotes: most upvoted first, at most one per comment, mix of opinions
    quotes, used = [], set()
    for m in sorted(ms, key=lambda m: m["comment_score"], reverse=True):
        if m["quote"] and m["comment_id"] not in used:
            used.add(m["comment_id"])
            quotes.append({"text": m["quote"], "sentiment": m["sentiment"], "upvotes": m["comment_score"],
                           "url": m["url"], "date": int(m["created_utc"]), "thread": m["thread_title"]})
    negative_quotes = [q for q in quotes if q["sentiment"] == "negative"][:1]
    quotes = (quotes[:QUOTES_PER_PLACE - len(negative_quotes)] + negative_quotes)
    quotes = list({q["url"]: q for q in quotes}.values())

    area = _most_common(m["area"] for m in ms)
    return {
        "id": fold(name).replace(" ", "-"),
        "name": name,
        "aliases": sorted({m["place"] for m in ms} - {name})[:5],
        "category": _most_common(m["category"] for m in ms if m["category"] != "Other") or "Other",
        "area": area,
        "dishes": [{"name": d, "count": c} for d, c in dish_counts.most_common(5)],
        "mentions": n,
        "threads": len({m["thread_id"] for m in ms}),
        "positive": sentiments["positive"],
        "negative": sentiments["negative"],
        "mixed": sentiments["mixed"],
        "approval": round(pos / (pos + neg), 2) if pos + neg else None,
        "score": round(score, 3),
        "recent_mentions": recent,
        "last_mentioned": int(max(m["created_utc"] for m in ms)),
        "quotes": quotes,
        "maps_url": "https://www.google.com/maps/search/?api=1&query="
                    + quote_plus(" ".join(x for x in (name, area, city_name) if x)),
    }


def combine(mentions: list[dict], city: dict, snapshot: dict, now: float | None = None) -> dict:
    now = now or time.time()
    places = [build_place(g, city["name"], now) for g in group_mentions(mentions)]
    places = [p for p in places if p["mentions"] >= MIN_MENTIONS]

    ranked = sorted([p for p in places if p["score"] > 0], key=lambda p: p["score"], reverse=True)[:TOP_PLACES]
    for i, p in enumerate(ranked, 1):
        p["rank"] = i

    # places people mostly warn about
    avoid = sorted([p for p in places if p["negative"] >= 2 and p["negative"] > p["positive"]],
                   key=lambda p: p["score"])[:8]

    # talked about a lot lately compared with their history
    trending = sorted([p for p in ranked if p["recent_mentions"] >= 2],
                      key=lambda p: (p["recent_mentions"] / p["mentions"], p["recent_mentions"]),
                      reverse=True)[:6]

    dishes = Counter()
    for m in mentions:
        dishes.update(m["dishes"])

    threads = snapshot["threads"]
    return {
        "slug": city["slug"],
        "name": city["name"],
        "subreddits": city["subreddits"],
        "generated_at": int(now),
        "collected_at": int(snapshot.get("collected_at", now)),
        "stats": {
            "threads": len(threads),
            "comments": sum(len(t["comments"]) for t in threads),
            "mentions": len(mentions),
            "places": len(places),
        },
        "places": ranked,
        "avoid": avoid,
        "trending": [p["id"] for p in trending],
        "top_dishes": [{"name": d, "count": c} for d, c in dishes.most_common(12)],
        "categories": [c for c, _ in Counter(p["category"] for p in ranked).most_common()],
    }
