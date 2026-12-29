"""Pipeline tests. Made-up threads, a fake Reddit, a fake AI and a fake map server: no network, no keys."""

import json
from collections import Counter
import re
import time
from pathlib import Path

from pipeline.canonical import assign_dishes, assign_places
from pipeline.collect import author_key, collect_updates
from pipeline.combine import combine, is_closed, score_votes, trend, votes
from pipeline.extract import extract_mentions
from pipeline.geocode import Geocoder
from pipeline.run import update_city, write_index
from pipeline.store import CityStore, SharedStore
from pipeline.text import appears_in, fold, name_tokens

NOW = time.time()
DAY = 86400
CITY = {"slug": "hyderabad", "name": "Hyderabad", "subreddits": ["hyderabad"]}
QUIET = dict(log=lambda *_: None)


def c(cid, body, author, score=10, days_ago=10):
    return {"id": cid, "body": body, "score": score, "created_utc": NOW - days_ago * DAY,
            "permalink": f"https://www.reddit.com/r/hyderabad/comments/t1/x/{cid}/", "author": author}


THREAD = {"id": "t1", "title": "Best biryani right now?", "body": "", "score": 50, "num_comments": 8,
          "created_utc": NOW - 20 * DAY, "subreddit": "hyderabad",
          "url": "https://www.reddit.com/r/hyderabad/comments/t1/", "author": "op"}
COMMENTS = [
    c("c1", "Shah Ghouse in Tolichowki, the mutton biryani is still the best.", "ana", 120, 5),
    c("c2", "Paradise is overrated now, biryani was dry last time.", "bob", 40, 8),
    c("c3", "Paradise Biryani at Secunderabad was bad, really oily.", "cat", 15, 12),
    c("c4", "Shah Ghouse every time. Get the haleem in Ramzan.", "dev", 60, 3),
    c("c5", "Cafe Niloufer for chai and osmania biscuits, cheap and always good.", "eve", 80, 2),
    c("c6", "Niloufer chai is unbeatable early morning.", "fay", 30, 40),
    c("c7", "Order from Swiggy, any place works lol", "gus", 2, 4),
    c("c8", "Shah Ghouse Tolichowki again, the chicken biryani too.", "ana", 5, 1),
]

EXTRACT = {
    "c1": [("Shah Ghouse", "Tolichowki", ["Mutton Biryani"], "Biryani", "positive", "the mutton biryani is still the best")],
    "c2": [("Paradise", "", ["biryani"], "Biryani", "negative", "Paradise is overrated now")],
    "c3": [("Paradise Biryani", "Secunderabad", [], "Biryani", "negative", "a made-up quote")],
    "c4": [("Shah Ghouse", "", ["haleem"], "Biryani", "positive", "Shah Ghouse every time.")],
    "c5": [("Cafe Niloufer", "", ["irani chai", "osmania biscuits"], "Cafe", "positive", "always good")],
    "c6": [("Niloufer", "", ["chai"], "Cafe", "positive", "Niloufer chai is unbeatable early morning.")],
    "c7": [("Swiggy", "", [], "Other", "positive", "Order from Swiggy"), ("Bawarchi", "", [], "Biryani", "positive", "x")],
    "c8": [("Shah Ghouse Tolichowki", "", ["chicken biryani"], "Biryani", "positive", "the chicken biryani too")],
}
CANON = {"Shah Ghouse": ("Shah Ghouse", ""), "Shah Ghouse Tolichowki": ("Shah Ghouse", "Tolichowki"),
         "Paradise": ("Paradise", ""), "Paradise Biryani": ("Paradise", "Secunderabad"),
         "Cafe Niloufer": ("Cafe Niloufer", ""), "Niloufer": ("Cafe Niloufer", "")}
DISHES = {"mutton biryani": "biryani", "chicken biryani": "biryani", "biryani": "biryani", "haleem": "haleem",
          "irani chai": "chai", "chai": "chai", "osmania biscuits": "osmania biscuit"}


class FakeModel:
    name = "fake"
    retry_wait = 0

    def __init__(self, fail_names=False):
        self.calls, self.fail_names = Counter(), fail_names

    def __call__(self, prompt, schema=None):
        if schema and "assignments" in schema["properties"]:
            self.calls["names"] += 1
            if self.fail_names:
                raise RuntimeError("quota")
            raws = re.findall(r"^- (.+) \(\d+x", prompt, re.M)
            return {"assignments": [{"raw": r, "place": CANON[r][0], "branch": CANON[r][1], "not_a_place": False}
                                    for r in raws if r in CANON]}
        if schema and "dishes" in schema["properties"]:
            self.calls["dishes"] += 1
            return {"dishes": [{"raw": d, "dish": DISHES.get(d, d)} for d in prompt.split("Dish names:\n")[1].splitlines()]}
        self.calls["extract"] += 1
        out = []
        for cid in re.findall(r"^\[(\w+)\]", prompt, re.M):
            for place, area, dishes, cat, sent, quote in EXTRACT.get(cid, []):
                out.append({"comment_id": cid, "place": place, "area": area, "dishes": dishes, "category": cat,
                            "sentiment": sent, "quote": quote, "price": "cheap" if cid == "c5" else "unknown",
                            "closed": False})
        out.append({"comment_id": "nope", "place": "Ghost Kitchen", "category": "Other", "sentiment": "positive",
                    "quote": "", "price": "unknown", "closed": False})
        return {"mentions": out}





class FakeSource:
    def __init__(self, threads):
        self.threads = threads  # id -> (post, comments)

    def search(self, sub, query, limit, time_filter="year", sort="relevance"):
        return [p for p, _ in self.threads.values()] if query == "biryani" else []

    def comments(self, tid):
        return [{**x, "author": author_key(x["author"], x["id"])} for x in self.threads[tid][1]]


def run_city(tmp_path, source, model, **kw):
    shared = SharedStore(tmp_path / "data")
    data = update_city("hyderabad", model=model, source=source, geocoder=None, data_dir=tmp_path / "data",
                       out_dir=tmp_path / "out", shared=shared, cache_dir=tmp_path / "cache", **QUIET, **kw)
    shared.save()
    return data


# ---- text ---------------------------------------------------------------

def test_text_helpers():
    assert fold("Café Niloufer!") == "cafe niloufer"
    assert name_tokens("Paradise Biryani Restaurant") == {"paradise"}
    assert appears_in("Shah Ghouse Cafe", "went to shah ghouse yesterday")
    assert not appears_in("Bawarchi", "any place works")


# ---- collect + extract ---------------------------------------------------

def test_extract_validates_against_comment_text(tmp_path):
    thread = {**THREAD, "comments": [{**x, "author": author_key(x["author"], x["id"])} for x in COMMENTS]}
    ms = extract_mentions({"threads": [thread]}, "Hyderabad", FakeModel(), cache_dir=tmp_path, **QUIET)
    places = {m["place"] for m in ms}
    assert not places & {"Swiggy", "Bawarchi", "Ghost Kitchen"}
    c3 = next(m for m in ms if m["comment_id"] == "c3")
    assert c3["quote"].startswith("Paradise Biryani at Secunderabad")
    assert next(m for m in ms if m["comment_id"] == "c5")["price"] == "cheap"
    # the same person, two comments: same author key
    assert len({m["author"] for m in ms if m["place"].startswith("Shah")}) == 2


def test_collect_reads_only_new_comments(tmp_path):
    store = CityStore(tmp_path)
    source = FakeSource({"t1": (THREAD, COMMENTS[:4])})
    first = collect_updates(CITY, store, source, now=NOW, **QUIET)
    assert [x["id"] for x in first[0]["comments"]] == ["c1", "c2", "c3", "c4"]
    # nothing new: thread isn't read again
    assert collect_updates(CITY, store, source, now=NOW, **QUIET) == []
    # thread grew: only the new comments come back; old upvotes are refreshed
    grown = dict(THREAD, num_comments=20)
    bumped = [dict(COMMENTS[0], score=500)] + COMMENTS[1:]
    source = FakeSource({"t1": (grown, bumped)})
    second = collect_updates(CITY, store, source, now=NOW, **QUIET)
    assert [x["id"] for x in second[0]["comments"]] == ["c5", "c6", "c7", "c8"]
    assert store.threads["t1"]["comments"]["c1"] == 500


# ---- grouping -------------------------------------------------------------

def _store_with_mentions(tmp_path, model):
    thread = {**THREAD, "comments": [{**x, "author": author_key(x["author"], x["id"])} for x in COMMENTS]}
    store = CityStore(tmp_path / "s")
    store.add_mentions(extract_mentions({"threads": [thread]}, "Hyderabad", model, cache_dir=tmp_path, **QUIET))
    return store


def test_ai_groups_names_and_branches(tmp_path):
    model = FakeModel()
    store = _store_with_mentions(tmp_path, model)
    assign_places(store, "Hyderabad", model, **QUIET)
    raw = store.names["raw"]
    assert raw[fold("Paradise Biryani")] == {"place": "paradise", "branch": "Secunderabad"}
    assert raw[fold("Niloufer")]["place"] == raw[fold("Cafe Niloufer")]["place"]
    calls = model.calls["names"]
    assign_places(store, "Hyderabad", model, **QUIET)  # already decided: no new AI call
    assert model.calls["names"] == calls


def test_word_matching_fallback_when_ai_fails(tmp_path):
    model = FakeModel(fail_names=True)
    store = _store_with_mentions(tmp_path, FakeModel())
    assign_places(store, "Hyderabad", model, **QUIET)
    raw = store.names["raw"]
    assert raw[fold("Paradise Biryani")]["place"] == raw[fold("Paradise")]["place"]
    assert raw[fold("Shah Ghouse Tolichowki")] == {"place": raw[fold("Shah Ghouse")]["place"], "branch": "Tolichowki"}


def test_dish_families(tmp_path):
    model = FakeModel()
    store = _store_with_mentions(tmp_path, model)
    shared = SharedStore(tmp_path / "shared")
    assign_dishes(store, shared, model, **QUIET)
    assert shared.dishes["mutton biryani"] == "biryani" and shared.dishes["irani chai"] == "chai"
    shared2 = SharedStore(tmp_path / "shared2")
    assign_dishes(store, shared2, None, **QUIET)  # no AI: keyword rules
    assert shared2.dishes["chicken biryani"] == "biryani"


# ---- scoring --------------------------------------------------------------

def _m(author, sentiment="positive", thread="t1", score=10, days_ago=10, **kw):
    return {"author": author, "sentiment": sentiment, "thread_id": thread, "comment_score": score,
            "created_utc": NOW - days_ago * DAY, **kw}


def test_one_vote_per_person():
    vs = votes([_m("a"), _m("a"), _m("a"), _m("b")], NOW)
    assert len(vs) == 2


def test_one_thread_pile_on_counts_less_than_spread_out_praise():
    pile_on = score_votes(votes([_m(f"u{i}") for i in range(8)], NOW))
    spread = score_votes(votes([_m(f"u{i}", thread=f"t{i}") for i in range(8)], NOW))
    assert pile_on < spread * 0.6


def test_few_voices_pulled_towards_zero():
    one = score_votes(votes([_m("a", score=500)], NOW))
    many = score_votes(votes([_m(f"u{i}", thread=f"t{i}") for i in range(10)], NOW))
    assert one < many / 4


def test_trend_and_closed():
    old_good = [_m(f"o{i}", days_ago=400) for i in range(4)]
    new_bad = [_m(f"n{i}", "negative", days_ago=20) for i in range(4)]
    assert trend(votes(old_good + new_bad, NOW), NOW) == "worse"
    assert is_closed([_m("a", closed=True, days_ago=5), _m("b", days_ago=50)])
    assert not is_closed([_m("a", closed=True, days_ago=50), _m("b", days_ago=5)])
    assert is_closed([_m("a", closed=True), _m("b", closed=True), _m("c", days_ago=1)])
    assert not is_closed([_m("a", closed=True, branch="RTC"), _m("b", closed=True, branch="RTC")])


# ---- end to end -------------------------------------------------------------

def test_update_city_end_to_end(tmp_path):
    source = FakeSource({"t1": (THREAD, COMMENTS)})
    data = run_city(tmp_path, source, FakeModel())
    names = [p["name"] for p in data["places"]]
    assert names[0] == "Shah Ghouse"
    shah = data["places"][0]
    assert shah["people"] == 2 and shah["mentions"] == 3      # ana twice, dev once
    assert shah["branches"][0]["name"] == "Tolichowki"
    assert {d["name"] for d in shah["dishes"]} == {"biryani", "haleem"}
    niloufer = next(p for p in data["places"] if p["id"] == "cafe-niloufer")
    assert niloufer["people"] == 2 and niloufer["category"] == "Cafe"
    assert [p["name"] for p in data["avoid"]] == ["Paradise"]
    assert "Paradise" not in names
    assert {d["name"] for d in data["dishes"]} <= {"biryani", "chai", "haleem", "osmania biscuit"}

    # stored history: mentions file written, and an offline re-rank gives the same answer
    assert (tmp_path / "data" / "hyderabad" / "mentions.jsonl").exists()
    again = run_city(tmp_path, None, FakeModel(), offline=True)
    assert [p["name"] for p in again["places"]] == names

    write_index(tmp_path / "out")
    index = json.loads((tmp_path / "out" / "index.json").read_text())
    assert index["cities"][0]["top"][0] == "Shah Ghouse"
    assert index["cities"][0]["state"] == "Telangana"
    up = {c["slug"]: c for c in index["upcoming"]}
    assert "hyderabad" not in up and up["chennai"]["aliases"] == ["madras"]


def test_dish_rankings():
    names = {"places": {"a": {"name": "A"}, "b": {"name": "B"}},
             "raw": {"a": {"place": "a", "branch": ""}, "b": {"place": "b", "branch": ""}}}

    def mm(place, author, thread):
        return {"place": place, "author": author, "thread_id": thread, "sentiment": "positive", "comment_score": 5,
                "created_utc": NOW - DAY, "dishes": ["dosa"], "area": "", "category": "South Indian",
                "price": "unknown", "closed": False, "quote": "", "url": f"u{author}{place}", "comment_id": author + place}
    ms = [mm("a", f"x{i}", f"t{i}") for i in range(5)] + [mm("b", f"y{i}", f"s{i}") for i in range(2)]
    data = combine(ms, names, {}, CITY, {"threads": 7, "comments": 7}, now=NOW)
    dosa = data["dishes"][0]
    assert dosa["name"] == "dosa" and [r["id"] for r in dosa["places"]] == ["a", "b"]


# ---- map --------------------------------------------------------------------

def test_geocoder_accepts_only_matching_food_places():
    calls = []

    def fake_get(params):
        calls.append(params)
        q = params.get("q") or params.get("amenity")
        if q == "Hyderabad, India":
            return [{"boundingbox": ["17.2", "17.6", "78.2", "78.7"]}]
        if q.startswith("Shah Ghouse"):
            return [{"type": "restaurant", "name": "Shah Ghouse Cafe", "lat": "17.4", "lon": "78.4",
                     "osm_type": "node", "osm_id": 1}]
        return [{"type": "hospital", "name": "Niloufer Hospital", "lat": "17.3", "lon": "78.4",
                 "osm_type": "way", "osm_id": 2}]

    cache = {}
    g = Geocoder(cache, get=fake_get, delay=0, **QUIET)
    places = [{"id": "shah-ghouse", "name": "Shah Ghouse", "area": "Tolichowki"},
              {"id": "cafe-niloufer", "name": "Cafe Niloufer", "area": ""}]
    assert g.locate_places(CITY, places, now=NOW) == 1
    assert cache["hyderabad:shah-ghouse"]["lat"] == 17.4
    assert cache["hyderabad:cafe-niloufer"]["lat"] is None          # a hospital is not a cafe
    assert calls[1]["viewbox"] == "78.2,17.6,78.7,17.2" and calls[1]["bounded"] == 1
    n = len(calls)
    g.locate_places(CITY, places, now=NOW)                          # both cached: no requests
    assert len(calls) == n
    g.locate_places(CITY, places, now=NOW + 31 * DAY)               # misses retried after 30 days
    assert len(calls) > n


# ---- setup checks and error reporting ------------------------------------------

def test_pick_model_prefers_newest_stable_flash():
    from pipeline.extract import pick_model
    models = [("models/gemini-2.0-flash", ["generateContent"]),
              ("models/gemini-2.5-flash", ["generateContent"]),
              ("models/gemini-2.5-flash-lite", ["generateContent"]),
              ("models/gemini-3.0-flash-image", ["generateContent"]),
              ("models/gemini-3.0-flash", ["generateContent"]),
              ("models/gemini-3.0-pro", ["generateContent"]),
              ("models/text-embedding-004", ["embedContent"])]
    from pipeline.extract import rank_models
    assert pick_model(models) == "gemini-3.5-flash-lite"
    assert rank_models(models)[1] == "gemini-2.5-flash-lite"
    assert rank_models([m for m in models if "lite" not in m[0]])[1] == "gemini-3.0-flash"
    assert pick_model(models, "gemini-2.5-flash") == "gemini-2.5-flash"
    import pytest
    with pytest.raises(RuntimeError, match="not available"):
        pick_model(models, "gemini-1.0-pro")
    assert pick_model([("models/text-embedding-004", ["embedContent"])]) == "gemini-3.5-flash-lite"


def test_all_searches_failing_is_an_error(tmp_path):
    import pytest

    class Broken(FakeSource):
        def search(self, sub, query, limit, time_filter="year", sort="relevance"):
            raise RuntimeError("received 401 HTTP response")

    with pytest.raises(RuntimeError, match="every Reddit search failed.*401"):
        collect_updates(CITY, CityStore(tmp_path), Broken({}), now=NOW, **QUIET)


def test_ai_failures_name_the_first_error(tmp_path):
    import pytest

    class Down(FakeModel):
        def __call__(self, prompt, schema=None):
            raise RuntimeError("429 quota exceeded")

    thread = {**THREAD, "comments": [{**x, "author": "a"} for x in COMMENTS]}
    with pytest.raises(RuntimeError, match="First error: RuntimeError: 429 quota"):
        extract_mentions({"threads": [thread]}, "Hyderabad", Down(), cache_dir=tmp_path, **QUIET)


def test_annotations_only_on_github(monkeypatch, capsys):
    from pipeline import report
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    report.error("hyderabad failed", "line one\nline two")
    assert "::error" not in capsys.readouterr().out
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    report.error("hyderabad failed: 50%", "line one\nline two")
    out = capsys.readouterr().out
    assert "::error title=hyderabad failed%3A 50%25::line one%0Aline two" in out


def test_overloaded_model_falls_back(monkeypatch):
    from pipeline import extract
    monkeypatch.setattr(extract.time, "sleep", lambda s: None)
    m = object.__new__(extract.GeminiModel)  # no client: CI does not install google-genai
    calls = []

    def fake(name, prompt, schema=None):
        calls.append(name)
        if name == "gemini-3.8-flash":
            raise RuntimeError("503 UNAVAILABLE. This model is currently experiencing high demand.")
        return {"mentions": []}

    m._generate = fake
    m._pick_working(["gemini-3.8-flash", "gemini-2.5-flash"])
    assert m.name == "gemini-2.5-flash" and calls.count("gemini-3.8-flash") == 3

    m.name, m.fallbacks = "gemini-3.8-flash", ["gemini-2.5-flash"]
    assert m("hi") == {"mentions": []} and calls[-1] == "gemini-2.5-flash"


def test_rank_models_keeps_fallbacks():
    from pipeline.extract import rank_models
    models = [(f"models/gemini-{v}-flash", ["generateContent"]) for v in ("2.0", "2.5", "3.8")]
    assert rank_models(models) == ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash",
                                   "gemini-2.0-flash"]


def test_retired_model_follows_google_suggestion(monkeypatch):
    from pipeline import extract
    monkeypatch.setattr(extract.time, "sleep", lambda s: None)
    m = object.__new__(extract.GeminiModel)
    calls = []

    def fake(name, prompt, schema=None):
        calls.append(name)
        if name == "gemini-2.5-flash":
            raise RuntimeError("404 NOT_FOUND. This model models/gemini-2.5-flash is no longer available "
                               "to new users. Please update your code to use models/gemini-3.5-flash-lite for")
        return {"mentions": []}

    m._generate = fake
    m._pick_working(["gemini-2.5-flash", "gemini-2.0-flash"])
    # the "retired" answer is retried (it can be a passing fault), then the named replacement is used
    assert m.name == "gemini-3.5-flash-lite" and calls[-1] == "gemini-3.5-flash-lite"
    assert set(calls[:-1]) == {"gemini-2.5-flash"}


def test_model_retired_mid_run_switches(monkeypatch):
    from pipeline import extract
    m = object.__new__(extract.GeminiModel)
    m.name, m.fallbacks = "gemini-2.5-flash-lite", ["gemini-2.0-flash"]
    calls = []

    def fake(name, prompt, schema=None):
        calls.append(name)
        if name == "gemini-2.5-flash-lite":
            raise RuntimeError("404 NOT_FOUND. This model models/gemini-2.5-flash-lite is no longer available to "
                               "new users. Please update your code to use models/gemini-3.5-flash-lite for the")
        return {"mentions": []}

    m._generate = fake
    assert m("a") == {"mentions": []}
    assert m.name == "gemini-3.5-flash-lite"
    m("b")
    assert calls == ["gemini-2.5-flash-lite", "gemini-3.5-flash-lite", "gemini-3.5-flash-lite"]


def test_places_osm_could_not_find_have_no_location(tmp_path):
    run_city(tmp_path, FakeSource({"t1": (THREAD, COMMENTS)}), FakeModel())
    shared = SharedStore(tmp_path / "data")
    shared.geocode["hyderabad:shah-ghouse"] = {"lat": None, "checked": 1}          # cached miss
    shared.geocode["hyderabad:cafe-niloufer"] = {"lat": 17.4, "lon": 78.46, "osm_url": "x"}
    shared.save()
    data = run_city(tmp_path, None, FakeModel(), offline=True)
    by_id = {p["id"]: p for p in data["places"]}
    assert "location" not in by_id["shah-ghouse"]
    assert by_id["cafe-niloufer"]["location"]["lat"] == 17.4


def test_comments_in_failed_ai_batches_are_retried(tmp_path):
    class FlakyOnce(FakeModel):
        down = True

        def __call__(self, prompt, schema=None):
            if schema is None and self.down:          # mention extraction only
                raise RuntimeError("503 UNAVAILABLE")
            return super().__call__(prompt, schema)

    source = FakeSource({"t1": (THREAD, COMMENTS)})
    model = FlakyOnce()
    import pytest
    with pytest.raises(RuntimeError):                  # every batch failed: city fails, nothing marked read
        run_city(tmp_path, source, model)
    store = CityStore(tmp_path / "data" / "hyderabad")
    store.forget_comments("t1", ["c1"])                # no-op on an unknown thread
    model.down = False
    data = run_city(tmp_path, source, model)
    assert data["places"][0]["name"] == "Shah Ghouse"


def test_forget_comments_marks_them_unread(tmp_path):
    store = CityStore(tmp_path)
    store.record_thread({**THREAD, "num_comments": 2}, [{"id": "a", "score": 1}, {"id": "b", "score": 1}])
    store.forget_comments(THREAD["id"], ["a"])
    assert store.seen_comment_ids(THREAD["id"]) == {"b"}
    store.forget_comments(THREAD["id"], ["op-" + THREAD["id"]])
    assert THREAD["id"] not in store.threads


FLAKY_404 = ("404 NOT_FOUND. This model models/gemini-2.5-flash-lite is no longer available to new users. "
             "Please update your code to use models/gemini-3.5-flash-lite for the latest features")


def test_flaky_404_for_current_model_uses_fallback():
    from pipeline import extract
    m = object.__new__(extract.GeminiModel)
    m.name, m.fallbacks = "gemini-3.5-flash-lite", ["gemini-2.5-flash-lite", "gemini-3.8-flash"]
    calls = []

    def fake(name, prompt, schema=None):
        calls.append(name)
        if name != "gemini-3.8-flash":
            raise RuntimeError(FLAKY_404)
        return {"mentions": []}

    m._generate = fake
    assert m("x") == {"mentions": []}
    assert m.name == "gemini-3.5-flash-lite"          # stays on the recommended model
    assert calls == ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-3.8-flash"]


def test_flaky_404_is_retried(monkeypatch):
    from pipeline import extract
    monkeypatch.setattr(extract.time, "sleep", lambda s: None)
    replies = [RuntimeError(FLAKY_404), RuntimeError(FLAKY_404), {"mentions": []}]

    def model(prompt, schema=None):
        r = replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    assert extract.call_with_retry(model, "p", attempts=5) == {"mentions": []}
    # a refused key is not retried
    calls = []

    def refused(prompt, schema=None):
        calls.append(1)
        raise RuntimeError("403 PERMISSION_DENIED")

    import pytest
    with pytest.raises(RuntimeError):
        extract.call_with_retry(refused, "p", attempts=5)
    assert len(calls) == 1


def test_rankings_per_time_window(tmp_path):
    data = run_city(tmp_path, FakeSource({"t1": (THREAD, COMMENTS)}), FakeModel())
    periods = data["periods"]
    assert set(periods) == {"month", "3months", "year"}
    month = [p["id"] for p in periods["month"]["places"]]
    three = [p["id"] for p in periods["3months"]["places"]]
    assert month[0] == "shah-ghouse"
    assert "cafe-niloufer" not in month      # only one of its two fans spoke in the last 30 days
    assert "cafe-niloufer" in three          # both did within 90 days
    assert periods["month"]["places"][0]["rank"] == 1
    assert periods["month"]["people"] < data["stats"]["people"]
    # quotes in a window come only from that window
    oldest = min(q["date"] for p in periods["month"]["places"] for q in p["quotes"])
    assert NOW - oldest <= 30 * DAY


def test_geocoder_falls_back_to_the_neighbourhood():
    def fake_get(params):
        if params.get("q") == "Hyderabad, India":
            return [{"boundingbox": ["17.2", "17.6", "78.2", "78.7"]}]
        if (params.get("q") or "").lower() == "tolichowki, hyderabad":
            return [{"type": "suburb", "name": "Tolichowki", "lat": "17.39", "lon": "78.41"}]
        return []                                    # the place itself is not on OSM

    cache = {"hyderabad:shah-ghouse": {"lat": None, "checked": NOW}}   # miss from the old method
    g = Geocoder(cache, get=fake_get, delay=0, **QUIET)
    assert g.locate_places(CITY, [{"id": "shah-ghouse", "name": "Shah Ghouse", "area": "tolichowki"}], now=NOW) == 1
    pin = cache["hyderabad:shah-ghouse"]
    assert (pin["lat"], pin["approx"]) == (17.39, "Tolichowki")


def test_duplicate_spellings_are_merged(tmp_path):
    from pipeline.canonical import merge_duplicate_places
    from pipeline.text import fold as f
    store = CityStore(tmp_path)
    store.names = {"places": {"shiv-shakti-bakers": {"name": "Shiv Shakti bakers"}, "shivshakti": {"name": "Shivshakti"},
                              "khushal-bakery": {"name": "Khushal bakery"}, "khushaal-bakery": {"name": "Khushaal Bakery"},
                              "shawarma-spot": {"name": "The Shawarma Spot"}, "shawarma-corner": {"name": "Shawarma Corner"}},
                   "raw": {f(n): {"place": pid, "branch": ""} for pid, n in [
                       ("shiv-shakti-bakers", "Shiv Shakti bakers"), ("shivshakti", "Shivshakti"),
                       ("khushal-bakery", "Khushal bakery"), ("khushaal-bakery", "Khushaal Bakery"),
                       ("shawarma-spot", "The Shawarma Spot"), ("shawarma-corner", "Shawarma Corner")]}}
    store.mentions = [{"place": "Shiv Shakti bakers"}, {"place": "Shiv Shakti bakers"}, {"place": "Shivshakti"}]
    assert merge_duplicate_places(store, **QUIET) == 2
    assert store.names["raw"][f("Shivshakti")]["place"] == "shiv-shakti-bakers"   # most mentioned spelling kept
    assert "shawarma-spot" in store.names["places"]                               # dish words alone never merge


def test_spending_limit_stops_requests(tmp_path):
    from pipeline.extract import Budget, BudgetExceeded
    b = Budget(10.0, tmp_path / "spend.json")
    b.check()                                                    # nothing spent yet
    b.add("gemini-3.5-flash-lite", 2_000_000, 400_000)          # priced high: (0.6 + 1.0) USD * 95 = Rs 152
    assert round(b.spent()) == 152
    try:
        b.check()
        raise AssertionError("should have stopped")
    except BudgetExceeded as e:
        assert "spending limit" in str(e)
    assert Budget(None, tmp_path / "x.json").add("m", 10**9, 10**9) is None   # no limit: nothing tracked


def test_used_up_quota_is_named_in_the_error():
    from pipeline import extract
    m = object.__new__(extract.GeminiModel)
    m.name, m.fallbacks = "gemini-3.5-flash-lite", ["gemini-3.8-flash"]

    def fake(name, prompt, schema=None):
        raise RuntimeError("429 RESOURCE_EXHAUSTED. You exceeded your current quota")

    m._generate = fake
    try:
        m("a")
    except RuntimeError as e:
        assert "unavailable right now" in str(e) and "429 RESOURCE_EXHAUSTED" in str(e)
    else:
        raise AssertionError("expected an error")


def test_geocoder_picks_the_branch_near_the_named_area():
    def fake_get(params):
        q = params.get("q") or params.get("amenity")
        if q == "Hyderabad, India":
            return [{"boundingbox": ["17.2", "17.6", "78.2", "78.7"]}]
        if q.lower() == "rtc x roads, hyderabad":
            return [{"type": "suburb", "name": "RTC X Roads", "lat": "17.405", "lon": "78.497"}]
        if q.lower().startswith("himayatnagar"):
            return [{"type": "suburb", "name": "Himayatnagar", "lat": "17.401", "lon": "78.486"}]
        if q.startswith("Bawarchi"):  # a far branch first, then the one people mean
            return [{"type": "restaurant", "name": "Bawarchi", "lat": "17.441", "lon": "78.359", "osm_type": "node", "osm_id": 1},
                    {"type": "restaurant", "name": "Bawarchi", "lat": "17.406", "lon": "78.498", "osm_type": "node", "osm_id": 2}]
        if q.startswith("Dadu"):      # only a far branch
            return [{"type": "bakery", "name": "Dadu's", "lat": "17.447", "lon": "78.364", "osm_type": "node", "osm_id": 3}]
        return []

    cache = {"hyderabad:bawarchi": {"lat": 17.441, "lon": 78.359, "osm_url": "x", "checked": NOW}}  # old far pin
    g = Geocoder(cache, get=fake_get, delay=0, **QUIET)
    g.locate_places(CITY, [{"id": "bawarchi", "name": "Bawarchi", "area": "RTC X Roads"},
                           {"id": "dadus", "name": "Dadu's", "area": "Himayatnagar"}], now=NOW)
    assert cache["hyderabad:bawarchi"]["osm_url"].endswith("/node/2")
    assert cache["hyderabad:dadus"]["approx"] == "Himayatnagar"


def test_a_city_that_lost_most_places_is_not_published(tmp_path):
    import pytest
    from pipeline.run import check_not_shrunk
    path = tmp_path / "x.json"
    path.write_text(json.dumps({"places": [{}] * 80}))
    check_not_shrunk(path, {"places": [{}] * 70})                 # normal churn is fine
    with pytest.raises(RuntimeError, match="from 80 to 10"):
        check_not_shrunk(path, {"places": [{}] * 10})
    check_not_shrunk(tmp_path / "new.json", {"places": [{}] * 3})  # a new city has nothing to compare
