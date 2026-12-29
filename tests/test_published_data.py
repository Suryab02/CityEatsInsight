"""The JSON files the site serves must always be complete and safe to show."""

import json
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parent.parent / "frontend" / "public" / "data"
CITY_FILES = sorted(p for p in DATA.glob("*.json") if p.name != "index.json")


def test_index_lists_every_city_file():
    index = json.loads((DATA / "index.json").read_text())
    assert {c["slug"] for c in index["cities"]} == {p.stem for p in CITY_FILES}


@pytest.mark.parametrize("path", CITY_FILES, ids=lambda p: p.stem)
def test_city_file_is_complete(path):
    d = json.loads(path.read_text())
    for key in ("slug", "name", "subreddits", "generated_at", "stats", "places", "dishes", "categories"):
        assert key in d, key
    assert d["slug"] == path.stem and d["places"]
    assert [p["rank"] for p in d["places"]] == list(range(1, len(d["places"]) + 1))
    assert len({p["id"] for p in d["places"]}) == len(d["places"])
    for p in d["places"]:
        assert p["name"].strip() and p["people"] >= p["positive"] >= 0
        assert p["maps_url"].startswith("https://")
        for q in p["quotes"]:
            assert q["url"].startswith("https://") and q["text"].strip()
        if "location" in p:
            assert -90 <= p["location"]["lat"] <= 90 and -180 <= p["location"]["lon"] <= 180
