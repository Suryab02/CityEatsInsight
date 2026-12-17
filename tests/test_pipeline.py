"""Pipeline tests. They use a made-up snapshot and a fake model: no network, no keys."""

import json
import re
import time

from pipeline.combine import combine, group_mentions
from pipeline.extract import _chunks, extract_mentions
from pipeline.run import build_city, write_index
from pipeline.text import appears_in, fold, name_tokens

NOW = time.time()
DAY = 86400


def comment(cid, body, score=10, days_ago=10):
    return {"id": cid, "body": body, "score": score, "created_utc": NOW - days_ago * DAY,
            "permalink": f"https://www.reddit.com/r/test/comments/t1/x/{cid}/"}


SNAPSHOT = {
    "city": "hyderabad",
    "collected_at": NOW,
    "threads": [
        {
            "id": "t1", "subreddit": "hyderabad", "title": "Best biryani right now?", "body": "",
            "score": 50, "created_utc": NOW - 20 * DAY, "url": "https://www.reddit.com/r/test/comments/t1/",
            "comments": [
                comment("c1", "Shah Ghouse in Tolichowki, the mutton biryani is still the best.", 120, 5),
                comment("c2", "Paradise is overrated now, biryani was dry last time.", 40, 8),
                comment("c3", "Paradise Biryani at Secunderabad was bad, really oily.", 15, 12),
                comment("c4", "Shah Ghouse every time. Get the haleem in Ramzan.", 60, 3),
                comment("c5", "Cafe Niloufer for chai and osmania biscuits, always good.", 80, 2),
                comment("c6", "Niloufer chai is unbeatable early morning.", 30, 40),
                comment("c7", "Order from Swiggy, any place works lol", 2, 4),
            ],
        }
    ],
}

# What a model might answer, including two bad answers that must be dropped.
FAKE_REPLY = {"mentions": [
    {"comment_id": "c1", "place": "Shah Ghouse", "area": "Tolichowki", "dishes": ["Mutton Biryani"],
     "category": "Biryani", "sentiment": "positive", "quote": "the mutton biryani is still the best"},
    {"comment_id": "c2", "place": "Paradise", "area": "", "dishes": ["biryani"], "category": "Biryani",
     "sentiment": "negative", "quote": "Paradise is overrated now"},
    {"comment_id": "c3", "place": "Paradise Biryani", "area": "Secunderabad", "dishes": [], "category": "Biryani",
     "sentiment": "negative", "quote": "a made-up quote that is not in the comment"},
    {"comment_id": "c4", "place": "Shah Ghouse", "area": "", "dishes": ["haleem"], "category": "Biryani",
     "sentiment": "positive", "quote": "Shah Ghouse every time."},
    {"comment_id": "c5", "place": "Cafe Niloufer", "area": "", "dishes": ["chai", "osmania biscuits"],
     "category": "Cafe", "sentiment": "positive", "quote": "always good"},
    {"comment_id": "c6", "place": "Niloufer", "area": "", "dishes": ["chai"], "category": "Cafe",
     "sentiment": "positive", "quote": "Niloufer chai is unbeatable early morning."},
    {"comment_id": "c7", "place": "Swiggy", "area": "", "dishes": [], "category": "Other",
     "sentiment": "positive", "quote": "Order from Swiggy"},
    {"comment_id": "c7", "place": "Bawarchi", "area": "", "dishes": [], "category": "Biryani",
     "sentiment": "positive", "quote": "any place works"},
    {"comment_id": "nope", "place": "Ghost Kitchen", "area": "", "dishes": [], "category": "Other",
     "sentiment": "positive", "quote": "x"},
]}


class FakeModel:
    name = "fake"

    def __init__(self):
        self.calls = 0

    def __call__(self, prompt):
        self.calls += 1
        ids = set(re.findall(r"^\[(\w+)\]", prompt, re.M))
        return {"mentions": [m for m in FAKE_REPLY["mentions"] if m["comment_id"] in ids or m["comment_id"] == "nope"]}


CITY = {"slug": "hyderabad", "name": "Hyderabad", "subreddits": ["hyderabad"]}


def test_text_helpers():
    assert fold("Café Niloufer!") == "cafe niloufer"
    assert name_tokens("Paradise Biryani Restaurant") == {"paradise"}
    assert appears_in("Shah Ghouse Cafe", "went to shah ghouse yesterday")
    assert not appears_in("Bawarchi", "any place works")


def test_extract_drops_invented_places_and_fixes_quotes(tmp_path):
    mentions = extract_mentions(SNAPSHOT, "Hyderabad", FakeModel(), cache_dir=tmp_path, log=lambda *_: None)
    places = [m["place"] for m in mentions]
    assert "Swiggy" not in places          # delivery app
    assert "Bawarchi" not in places        # not named in its comment
    assert "Ghost Kitchen" not in places   # unknown comment id
    assert len(mentions) == 6
    c3 = next(m for m in mentions if m["comment_id"] == "c3")
    assert c3["quote"].startswith("Paradise Biryani at Secunderabad")  # real sentence, not the made-up one
    assert c3["comment_score"] == 15 and c3["url"].endswith("/c3/")
    c1 = next(m for m in mentions if m["comment_id"] == "c1")
    assert c1["dishes"] == ["mutton biryani"]


def test_extract_uses_cache(tmp_path):
    model = FakeModel()
    extract_mentions(SNAPSHOT, "Hyderabad", model, cache_dir=tmp_path, log=lambda *_: None)
    extract_mentions(SNAPSHOT, "Hyderabad", model, cache_dir=tmp_path, log=lambda *_: None)
    assert model.calls == 1


def test_chunks_split_long_threads():
    thread = {**SNAPSHOT["threads"][0], "comments": [comment(f"k{i}", "x" * 1400) for i in range(30)]}
    chunks = list(_chunks(thread))
    assert len(chunks) > 1 and sum(len(c) for c in chunks) == 30


def test_spellings_merge_but_ambiguous_short_names_do_not():
    def m(place):
        return {"place": place}
    groups = group_mentions([m("Paradise"), m("Paradise Biryani"), m("paradise restaurant")])
    assert len(groups) == 1
    groups = group_mentions([m("Bawarchi"), m("Bawarchi RTC"), m("Bawarchi Kukatpally")])
    assert len(groups) == 3
    groups = group_mentions([m("Mehfil Biryani House"), m("Mehfil Seafood Co")])
    assert len(groups) == 2


def test_combine_ranks_and_flags(tmp_path):
    mentions = extract_mentions(SNAPSHOT, "Hyderabad", FakeModel(), cache_dir=tmp_path, log=lambda *_: None)
    data = combine(mentions, CITY, SNAPSHOT, now=NOW)
    names = [p["name"] for p in data["places"]]
    assert names[0] == "Shah Ghouse"
    assert "Cafe Niloufer" in names or "Niloufer" in names
    niloufer = next(p for p in data["places"] if "Niloufer" in p["name"])
    assert niloufer["mentions"] == 2 and niloufer["category"] == "Cafe"
    assert [p["name"] for p in data["avoid"]] == ["Paradise"]
    assert "Paradise" not in names
    shah = data["places"][0]
    assert shah["area"] == "Tolichowki" and shah["approval"] == 1.0 and shah["rank"] == 1
    assert "Shah+Ghouse" in shah["maps_url"]


def test_single_mentions_are_not_ranked():
    one = [{"place": "Lone Cafe", "area": "", "dishes": [], "category": "Cafe", "sentiment": "positive",
            "quote": "", "comment_id": "z", "comment_score": 999, "created_utc": NOW, "url": "u",
            "thread_id": "t", "thread_title": "t"}]
    assert combine(one, CITY, SNAPSHOT, now=NOW)["places"] == []


def test_build_city_writes_files(tmp_path):
    work = tmp_path / "work"
    (work / "snapshots").mkdir(parents=True)
    (work / "snapshots" / "hyderabad.json").write_text(json.dumps(SNAPSHOT))
    out = tmp_path / "out"
    build_city("hyderabad", FakeModel(), out, work, from_snapshot=True, log=lambda *_: None)
    write_index(out)
    index = json.loads((out / "index.json").read_text())
    assert index["cities"][0]["slug"] == "hyderabad"
    assert index["cities"][0]["top"][0] == "Shah Ghouse"
