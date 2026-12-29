"""Turn stored mentions into rankings.

Fairness rules:
- One vote per person per place: if someone praises a place in five comments, it
  counts once (with their most-upvoted comment's weight).
- Diminishing returns inside a thread: the 1st vote for a place in a thread counts
  fully, the 2nd 1/sqrt(2), the 3rd 1/sqrt(3)... so one pile-on thread can't
  decide the city.
- A vote's weight grows with the comment's upvotes (log scale) and fades with age
  (half-life one year).
- Score = net (positive minus negative) weight, pulled towards zero for places
  that few people have talked about.

Also computed: places reported closed (left out of rankings), places whose recent
reviews are clearly worse or better than older ones, price level, branches, and a
separate ranking for each popular dish.
"""

import math
import time
from collections import Counter, defaultdict
from urllib.parse import quote_plus

from .text import fold, is_packaged_brand, tidy_name

HALF_LIFE_DAYS = 365
TRENDING_DAYS = 30
RECENT_DAYS = 180
MIN_VOTERS = 2
PRIOR = 3              # how hard few-vote places are pulled towards zero
TOP_PLACES = 80
# Rankings that use only comments from a recent window, next to the all-time one.
PERIODS = [("month", 30), ("3months", 90), ("year", 365)]
PERIOD_TOP = 40
QUOTES_PER_PLACE = 4
VALUE = {"positive": 1.0, "mixed": 0.25, "negative": -1.0}
PRICE_SIGN = {"cheap": "₹", "mid": "₹₹", "pricey": "₹₹₹"}


def mention_weight(m: dict, now: float) -> float:
    upvotes = 1 + math.log1p(max(m["comment_score"], 0))
    age_days = max(now - m["created_utc"], 0) / 86400
    return upvotes * 0.5 ** (age_days / HALF_LIFE_DAYS)


def votes(ms: list[dict], now: float) -> list[dict]:
    """One vote per author: their average opinion, weighted by their strongest comment."""
    by_author = defaultdict(list)
    for m in ms:
        by_author[m["author"]].append(m)
    out = []
    for author, group in by_author.items():
        best = max(group, key=lambda m: mention_weight(m, now))
        value = sum(VALUE[m["sentiment"]] for m in group) / len(group)
        sentiment = "positive" if value > 0.5 else "negative" if value < -0.3 else "mixed"
        out.append({"author": author, "value": value, "sentiment": sentiment,
                    "weight": mention_weight(best, now), "thread": best["thread_id"],
                    "created_utc": max(m["created_utc"] for m in group)})
    return out


def score_votes(vs: list[dict]) -> float:
    by_thread = defaultdict(list)
    for v in vs:
        by_thread[v["thread"]].append(v)
    net = 0.0
    for thread_votes in by_thread.values():
        for i, v in enumerate(sorted(thread_votes, key=lambda v: v["weight"], reverse=True), 1):
            net += v["value"] * v["weight"] / math.sqrt(i)
    n = len(vs)
    return net * n / (n + PRIOR)


def _approval(vs):
    pos = sum(1 for v in vs if v["sentiment"] == "positive")
    neg = sum(1 for v in vs if v["sentiment"] == "negative")
    return pos / (pos + neg) if pos + neg else None


def trend(vs: list[dict], now: float) -> str | None:
    recent = [v for v in vs if now - v["created_utc"] <= RECENT_DAYS * 86400]
    older = [v for v in vs if now - v["created_utc"] > RECENT_DAYS * 86400]
    a_recent, a_older = _approval(recent), _approval(older)
    if len(recent) < 3 or len(older) < 3 or a_recent is None or a_older is None:
        return None
    if a_recent - a_older <= -0.3:
        return "worse"
    if a_recent - a_older >= 0.3:
        return "better"
    return None


def is_closed(ms: list[dict]) -> bool:
    """Closed if two people say so, or one does and nobody has praised it since."""
    claims = [m for m in ms if m.get("closed") and not m.get("branch")]
    if not claims:
        return False
    if len({m["author"] for m in claims}) >= 2:
        return True
    last_claim = max(m["created_utc"] for m in claims)
    return not any(m["created_utc"] > last_claim and m["sentiment"] != "negative" for m in ms)


def _mode(values, minimum=1):
    c = Counter(v for v in values if v)
    if not c:
        return ""
    value, n = c.most_common(1)[0]
    return value if n >= minimum else ""


def _quotes(ms: list[dict]) -> list[dict]:
    seen, quotes = set(), []
    for m in sorted(ms, key=lambda m: m["comment_score"], reverse=True):
        if m["quote"] and m["author"] not in seen:
            seen.add(m["author"])
            quotes.append({"text": m["quote"], "sentiment": m["sentiment"], "upvotes": m["comment_score"],
                           "url": m["url"], "date": int(m["created_utc"]), "branch": m.get("branch", "")})
    negative = [q for q in quotes if q["sentiment"] == "negative"][:1]
    picked = [q for q in quotes if q not in negative][: QUOTES_PER_PLACE - len(negative)] + negative
    return sorted(picked, key=lambda q: q["upvotes"], reverse=True)


def build_place(pid: str, name: str, ms: list[dict], city_name: str, now: float, geo: dict | None,
                city_words=frozenset()) -> dict:
    name = tidy_name(name, [m["place"] for m in ms], city_words)
    vs = votes(ms, now)
    counts = Counter(v["sentiment"] for v in vs)

    branches = defaultdict(list)
    for m in ms:
        if m.get("branch"):
            branches[m["branch"]].append(m)
    branch_list = []
    for b, bms in sorted(branches.items(), key=lambda kv: -len({m["author"] for m in kv[1]})):
        bv = votes(bms, now)
        branch_list.append({"name": b, "people": len(bv),
                            "positive": sum(v["sentiment"] == "positive" for v in bv),
                            "negative": sum(v["sentiment"] == "negative" for v in bv)})

    dishes = Counter()
    for v_author, group in _by_author(ms).items():
        dishes.update({d for m in group for d in m["dish_families"]})

    area = _mode([m.get("branch") or m.get("area") for m in ms])
    approval = _approval(vs)
    place = {
        "id": pid,
        "name": name,
        "aliases": sorted({m["place"] for m in ms if fold(m["place"]) != fold(name)})[:5],
        "category": _mode([m["category"] for m in ms if m["category"] != "Other"]) or "Other",
        "area": area,
        "branches": branch_list[:6],
        "price": PRICE_SIGN.get(_mode([m.get("price") for m in ms if m.get("price") != "unknown"], minimum=2), ""),
        "dishes": [{"name": d, "people": c} for d, c in dishes.most_common(5)],
        "people": len(vs),
        "mentions": len(ms),
        "threads": len({m["thread_id"] for m in ms}),
        "positive": counts["positive"],
        "mixed": counts["mixed"],
        "negative": counts["negative"],
        "approval": round(approval, 2) if approval is not None else None,
        "score": round(score_votes(vs), 3),
        "trend": trend(vs, now),
        "closed": is_closed(ms),
        "recent_people": len({m["author"] for m in ms if now - m["created_utc"] <= TRENDING_DAYS * 86400}),
        "last_mentioned": int(max(m["created_utc"] for m in ms)),
        "quotes": _quotes(ms),
        "maps_url": "https://www.google.com/maps/search/?api=1&query="
                    + quote_plus(" ".join(x for x in (name, area, city_name) if x)),
    }
    if geo and geo.get("lat") is not None and geo.get("lon") is not None:  # misses are cached too
        place["location"] = {"lat": geo["lat"], "lon": geo["lon"], "osm": geo.get("osm_url", "")}
        if geo.get("approx"):
            place["location"]["approx"] = geo["approx"]  # pinned at its neighbourhood, not the exact door
    return place


def _by_author(ms):
    out = defaultdict(list)
    for m in ms:
        out[m["author"]].append(m)
    return out


def resolve(mentions: list[dict], names: dict, dish_map: dict) -> dict[str, list[dict]]:
    """Attach canonical place, branch and dish families; group by place id."""
    grouped = defaultdict(list)
    for m in mentions:
        a = names["raw"].get(fold(m["place"]))
        if not a or not a.get("place") or is_packaged_brand(names["places"].get(a["place"], {}).get("name", "")):
            continue
        families = sorted({dish_map.get(fold(d), fold(d)) for d in m["dishes"]} - {""})
        grouped[a["place"]].append({**m, "branch": a.get("branch", ""), "dish_families": families})
    return grouped


def dish_rankings(grouped: dict, ranked_ids: set, now: float, limit=24) -> list[dict]:
    per_dish = defaultdict(lambda: defaultdict(list))
    for pid, ms in grouped.items():
        if pid not in ranked_ids:
            continue
        for m in ms:
            for d in m["dish_families"]:
                per_dish[d][pid].append(m)
    out = []
    for dish, places in per_dish.items():
        rows = []
        for pid, ms in places.items():
            vs = votes(ms, now)
            if len(vs) < MIN_VOTERS:
                continue
            s = score_votes(vs)
            if s > 0:
                rows.append({"id": pid, "score": round(s, 3), "people": len(vs),
                             "positive": sum(v["sentiment"] == "positive" for v in vs),
                             "negative": sum(v["sentiment"] == "negative" for v in vs)})
        if len(rows) >= 2:
            rows.sort(key=lambda r: r["score"], reverse=True)
            people = len({m["author"] for ms in places.values() for m in ms})
            out.append({"slug": dish.replace(" ", "-"), "name": dish, "people": people, "places": rows[:12]})
    return sorted(out, key=lambda d: d["people"], reverse=True)[:limit]


def combine(mentions: list[dict], names: dict, dish_map: dict, city: dict, stats: dict,
            geocode: dict | None = None, now: float | None = None) -> dict:
    now = now or time.time()
    geocode = geocode or {}
    grouped = resolve(mentions, names, dish_map)
    places = _build_places(grouped, names, city, now, geocode)
    open_places = [p for p in places if not p["closed"]]
    ranked = _rank(open_places, TOP_PLACES)
    ranked_ids = {p["id"] for p in ranked}

    avoid = sorted([p for p in open_places if p["negative"] >= 2 and p["negative"] > p["positive"]],
                   key=lambda p: p["score"])[:8]
    closed = sorted([p for p in places if p["closed"]], key=lambda p: -p["people"])[:10]
    trending = sorted([p for p in ranked if p["recent_people"] >= 2],
                      key=lambda p: (p["recent_people"] / p["people"], p["recent_people"]), reverse=True)[:6]
    worse = [p for p in ranked if p["trend"] == "worse"][:6]

    closed_ids = {p["id"] for p in places if p["closed"]}
    periods = {key: period_ranking(mentions, names, dish_map, city, now, geocode, days, closed_ids)
               for key, days in PERIODS}

    return {
        "slug": city["slug"],
        "name": city["name"],
        "subreddits": city["subreddits"],
        "generated_at": int(now),
        "stats": {**stats, "people": len({m["author"] for m in mentions}), "mentions": len(mentions),
                  "places": len(places)},
        "places": ranked,
        "avoid": avoid,
        "closed": [{"id": p["id"], "name": p["name"], "area": p["area"]} for p in closed],
        "trending": [p["id"] for p in trending],
        "worse": [p["id"] for p in worse],
        "dishes": dish_rankings(grouped, ranked_ids, now),
        "categories": [c for c, _ in Counter(p["category"] for p in ranked).most_common()],
        "periods": periods,
    }


def _build_places(grouped, names, city, now, geocode, skip=frozenset()) -> list[dict]:
    city_words = {fold(w) for w in (city["slug"], city["name"], *city.get("aliases", ()))}
    return [build_place(pid, names["places"][pid]["name"], ms, city["name"], now, geocode.get(f"{city['slug']}:{pid}"),
                        city_words)
            for pid, ms in grouped.items()
            if pid not in skip and len({m["author"] for m in ms}) >= MIN_VOTERS]


def _rank(places: list[dict], limit: int) -> list[dict]:
    ranked = sorted((p for p in places if p["score"] > 0), key=lambda p: p["score"], reverse=True)[:limit]
    for i, p in enumerate(ranked, 1):
        p["rank"] = i
    return ranked


def period_ranking(mentions, names, dish_map, city, now, geocode, days, closed_ids) -> dict:
    """Rank places from only the comments of the last `days` days (quotes come from that window too).
    Places reported closed overall stay out."""
    recent = [m for m in mentions if now - m["created_utc"] <= days * 86400]
    ranked = _rank(_build_places(resolve(recent, names, dish_map), names, city, now, geocode, closed_ids), PERIOD_TOP)
    return {"days": days, "people": len({m["author"] for m in recent}), "mentions": len(recent), "places": ranked}
