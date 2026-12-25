"""Find places on OpenStreetMap (Nominatim) so they can be shown on a map.

Follows Nominatim's usage policy: at most one request per second, an identifying
User-Agent, and every answer cached (a miss is retried after 30 days). Searches are
limited to the city's bounding box, and a result is only accepted if OSM lists it as
a food place whose name shares a distinctive word with ours. Coverage of Indian
restaurants on OSM is patchy, so many places will have no location.
"""

import json
import os
import time
import urllib.parse
import urllib.request

from .text import name_tokens

ENDPOINT = "https://nominatim.openstreetmap.org/search"
RETRY_MISS_DAYS = 30
MAX_LOOKUPS_PER_RUN = 150
FOOD_TYPES = {"restaurant", "cafe", "fast_food", "food_court", "bakery", "ice_cream", "bar", "pub",
              "confectionery", "deli", "pastry", "biergarten"}


def http_get(params: dict) -> list:
    url = ENDPOINT + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "User-Agent": os.getenv("NOMINATIM_USER_AGENT") or "CityEatsInsight/2.0",
        "Accept-Language": "en",
    })
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


class Geocoder:
    def __init__(self, cache: dict, get=http_get, delay: float = 1.1, log=print):
        self.cache, self.get, self.delay, self.log = cache, get, delay, log
        self._last = 0.0

    def _request(self, params: dict) -> list:
        wait = self._last + self.delay - time.time()
        if wait > 0:
            time.sleep(wait)
        self._last = time.time()
        return self.get({**params, "format": "jsonv2", "countrycodes": "in"})

    def city_box(self, city: dict) -> str | None:
        key = f"city:{city['slug']}"
        if key not in self.cache:
            res = self._request({"q": f"{city['name']}, India", "limit": 1})
            if not res:
                return None
            s, n, w, e = res[0]["boundingbox"]
            self.cache[key] = {"viewbox": f"{w},{n},{e},{s}"}
        return self.cache[key]["viewbox"]

    def locate_places(self, city: dict, places: list[dict], now: float | None = None) -> int:
        """Look up ranked places that have no cached answer. Returns how many were found."""
        now = now or time.time()
        try:
            box = self.city_box(city)
        except Exception as e:
            self.log(f"  map lookup unavailable: {e}")
            return 0
        if not box:
            return 0
        found = lookups = 0
        for p in places:
            key = f"{city['slug']}:{p['id']}"
            cached = self.cache.get(key)
            if cached and (cached.get("lat") is not None or now - cached.get("checked", 0) < RETRY_MISS_DAYS * 86400):
                continue
            if lookups >= MAX_LOOKUPS_PER_RUN:
                break
            lookups += 1
            try:
                hit = self._find(p, box)
            except Exception as e:
                self.log(f"  map lookup failed for {p['name']}: {e}")
                break  # stop politely; the rest are tried next run
            self.cache[key] = hit or {"lat": None, "checked": int(now)}
            found += bool(hit)
        if lookups:
            self.log(f"  map: {found} of {lookups} new places found on OpenStreetMap")
        return found

    def _find(self, place: dict, box: str) -> dict | None:
        queries = [f"{place['name']} {place['area']}".strip()] if place.get("area") else []
        queries.append(place["name"])
        want = name_tokens(place["name"])
        for q in queries:
            for r in self._request({"q": q, "viewbox": box, "bounded": 1, "limit": 5}):
                osm_type = r.get("type") or r.get("addresstype")
                name = r.get("name") or r.get("display_name", "").split(",")[0]
                if osm_type in FOOD_TYPES and want & name_tokens(name):
                    return {"lat": float(r["lat"]), "lon": float(r["lon"]), "osm_name": name,
                            "osm_url": f"https://www.openstreetmap.org/{r['osm_type']}/{r['osm_id']}",
                            "checked": int(time.time())}
        return None

