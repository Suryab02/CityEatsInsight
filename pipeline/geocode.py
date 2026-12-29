"""Find places on OpenStreetMap (Nominatim) so they can be shown on a map.

Follows Nominatim's usage policy: at most one request per second, an identifying
User-Agent, and every answer cached (a miss is retried after 30 days). Searches are
limited to the city's bounding box, and a result is only accepted if OSM lists it as
a food place whose name shares a distinctive word with ours.

Each place is tried three ways: OSM's point-of-interest search, then name + area, then
the name alone. OSM lists few restaurants in some cities, so a place that is still not
found but whose neighbourhood is known gets an approximate pin at that neighbourhood
(marked "approx", and shown differently on the map).

Chains have many branches on OSM. When people name a neighbourhood, the branch nearest
to it is used; if no branch is near it, the place gets the approximate neighbourhood pin
rather than a far-away branch, so "near me" distances stay honest.
"""

import json
import math
import os
import time
import urllib.parse
import urllib.request

from .text import fold, name_tokens

ENDPOINT = "https://nominatim.openstreetmap.org/search"
RETRY_MISS_DAYS = 30
MAX_LOOKUPS_PER_RUN = 150
VERSION = 3  # answers from an older lookup method are tried again
NEAR_AREA_KM = 5  # a chain's branch this close to the neighbourhood people name is the one they mean
FOOD_TYPES = {"restaurant", "cafe", "fast_food", "food_court", "bakery", "ice_cream", "bar", "pub",
              "confectionery", "deli", "pastry", "biergarten", "canteen", "marketplace", "dairy",
              "tea", "coffee", "beverages", "sweets", "hotel"}
AREA_TYPES = {"suburb", "neighbourhood", "quarter", "residential", "road", "square", "locality",
              "city_district", "hamlet", "village", "town", "marketplace", "commercial"}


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
            if self._settled(self.cache.get(key), now):
                continue
            if lookups >= MAX_LOOKUPS_PER_RUN:
                break
            lookups += 1
            try:
                hit = self._find(p, city, box) or self._near_area(p, city, box)
            except Exception as e:
                self.log(f"  map lookup failed for {p['name']}: {e}")
                break  # stop politely; the rest are tried next run
            self.cache[key] = {**(hit or {"lat": None}), "checked": int(now), "v": VERSION}
            found += bool(hit)
        if lookups:
            self.log(f"  map: {found} of {lookups} places pinned")
        return found

    @staticmethod
    def _settled(cached: dict | None, now: float) -> bool:
        """An exact pin is kept; a miss, an approximate pin or a pin from an older method is retried."""
        if not cached:
            return False
        if cached.get("lat") is not None and not cached.get("approx") and cached.get("v", 1) >= VERSION:
            return True
        return cached.get("v", 1) >= VERSION and now - cached.get("checked", 0) < RETRY_MISS_DAYS * 86400

    def _find(self, place: dict, city: dict, box: str) -> dict | None:
        area = _area(place, city)
        spot = self._area_spot(area, city, box) if area else None
        searches = [{"amenity": place["name"], "city": city["name"]}]
        if area:
            searches.append({"q": f"{place['name']}, {area}"})
        searches.append({"q": place["name"]})
        want = name_tokens(place["name"])
        first = None
        for params in searches:
            for r in self._request({**params, "viewbox": box, "bounded": 1, "limit": 5}):
                name = r.get("name") or r.get("display_name", "").split(",")[0]
                if (r.get("type") or r.get("addresstype")) in FOOD_TYPES and want & name_tokens(name):
                    hit = {"lat": float(r["lat"]), "lon": float(r["lon"]), "osm_name": name,
                           "osm_url": f"https://www.openstreetmap.org/{r['osm_type']}/{r['osm_id']}"}
                    if not spot or km_between(spot, hit) <= NEAR_AREA_KM:
                        return hit
                    first = first or hit
        return None if spot else first  # with a known neighbourhood, its pin beats a far branch

    def _area_spot(self, area: str, city: dict, box: str) -> dict | None:
        key = f"area:{city['slug']}:{fold(area)}"
        if key not in self.cache:
            res = [r for r in self._request({"q": f"{area}, {city['name']}", "viewbox": box, "bounded": 1, "limit": 3})
                   if (r.get("type") or r.get("addresstype")) in AREA_TYPES]
            self.cache[key] = {"lat": float(res[0]["lat"]), "lon": float(res[0]["lon"])} if res else {"lat": None}
        spot = self.cache[key]
        return spot if spot["lat"] is not None else None

    def _near_area(self, place: dict, city: dict, box: str) -> dict | None:
        area = _area(place, city)
        spot = self._area_spot(area, city, box) if area else None
        return {"lat": spot["lat"], "lon": spot["lon"], "approx": area.title()} if spot else None


def _area(place: dict, city: dict) -> str:
    area = place.get("area", "").split(",")[0].strip()
    return "" if fold(area) == fold(city["name"]) else area


def km_between(a: dict, b: dict) -> float:
    rad = math.pi / 180
    h = (math.sin((b["lat"] - a["lat"]) * rad / 2) ** 2
         + math.cos(a["lat"] * rad) * math.cos(b["lat"] * rad) * math.sin((b["lon"] - a["lon"]) * rad / 2) ** 2)
    return 12742 * math.asin(math.sqrt(h))
