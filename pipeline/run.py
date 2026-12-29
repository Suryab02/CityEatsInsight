"""Update city rankings.

    python -m pipeline.run hyderabad vizag     # read new Reddit threads, extract, rank
    python -m pipeline.run --all               # every city in cities.py
    python -m pipeline.run hyderabad --offline # re-rank from stored mentions only (no Reddit)
    python -m pipeline.run --all --no-map      # skip OpenStreetMap lookups

Stored data lives in data/ (commit it: it is the history). The site reads
frontend/public/data/<city>.json and index.json. A city that fails keeps its
previous files.
"""

import argparse
import json
import sys
import time
import traceback
from pathlib import Path

from . import report
from .canonical import assign_dishes, assign_places
from .cities import CITIES, get_city
from .collect import PrawSource, collect_updates
from .combine import combine
from .extract import GeminiModel, extract_mentions
from .geocode import Geocoder
from .store import CityStore, SharedStore

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUT_DIR = ROOT / "frontend" / "public" / "data"
CACHE_DIR = ROOT / "pipeline" / ".cache" / "extract"


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    tmp.replace(path)


def write_index(out_dir: Path) -> None:
    cities = []
    for f in sorted(out_dir.glob("*.json")):
        if f.name == "index.json":
            continue
        d = json.loads(f.read_text())
        info = CITIES.get(d["slug"], {})
        cities.append({
            "slug": d["slug"], "name": d["name"], "generated_at": d["generated_at"],
            "state": info.get("state", ""), "aliases": info.get("aliases", []),
            "places": len(d["places"]), "people": d["stats"]["people"],
            "top": [p["name"] for p in d["places"][:3]],
            "dishes": [x["name"] for x in d["dishes"][:4]],
        })
    built = {c["slug"] for c in cities}
    upcoming = [{"slug": slug, "name": c["name"], "state": c.get("state", ""), "aliases": c.get("aliases", [])}
                for slug, c in CITIES.items() if slug not in built]
    write_json(out_dir / "index.json", {"cities": cities, "upcoming": upcoming})


def check_not_shrunk(path: Path, data: dict) -> None:
    """Refuse to publish a city that suddenly lost most of its places: that points to a
    broken run (Reddit or the AI misbehaving), and the page people see should stay good."""
    try:
        before = len(json.loads(path.read_text())["places"])
    except (OSError, ValueError, KeyError):
        return
    after = len(data["places"])
    if before >= 20 and after < before / 2:
        raise RuntimeError(f"rankings would drop from {before} to {after} places; keeping the previous rankings")


def update_city(slug: str, *, model, source, geocoder, data_dir: Path, out_dir: Path,
                shared: SharedStore, offline=False, cache_dir: Path | None = CACHE_DIR, log=print) -> dict:
    city = get_city(slug)
    store = CityStore(data_dir / slug)

    if not offline:
        updates = collect_updates(city, store, source, log=log)
        failed: list = []
        new = extract_mentions({"threads": updates}, city["name"], model, cache_dir=cache_dir, log=log,
                               failed_out=failed)
        for thread_id, comment_ids in failed:
            store.forget_comments(thread_id, comment_ids)
        log(f"  {store.add_mentions(new)} new mentions")
        if failed:
            report.warning(f"{slug}: some AI batches failed",
                           f"{len(failed)} batches will be retried next run")
    store.prune()
    if not store.mentions:
        raise RuntimeError("no mentions stored yet")

    assign_places(store, city["name"], model, log=log)
    assign_dishes(store, shared, model, log=log)

    stats = {"threads": len(store.threads),
             "comments": sum(len(t.get("comments", {})) for t in store.threads.values())}
    data = combine(store.mentions, store.names, shared.dishes, city, stats, shared.geocode)
    if geocoder and data["places"]:
        if geocoder.locate_places(city, data["places"]):
            data = combine(store.mentions, store.names, shared.dishes, city, stats, shared.geocode)

    store.save()  # history is kept even if ranking finds nothing new
    if not data["places"]:
        raise RuntimeError("no places ranked; keeping the previous rankings")
    check_not_shrunk(out_dir / f"{slug}.json", data)
    write_json(out_dir / f"{slug}.json", data)
    return data


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cities", nargs="*")
    ap.add_argument("--all", action="store_true", help="every city in cities.py")
    ap.add_argument("--offline", action="store_true",
                    help="re-rank stored mentions and update map pins; uses neither Reddit nor the AI")
    ap.add_argument("--no-map", action="store_true", help="skip OpenStreetMap lookups")
    args = ap.parse_args(argv)

    slugs = list(CITIES) if args.all else args.cities
    if not slugs:
        ap.error("name at least one city, or pass --all")
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass

    # check both services before spending time on any city
    model = source = None
    if not args.offline:
        try:
            model = GeminiModel()
            print(f"Gemini model: {model.name}")
        except Exception as e:
            report.error("Gemini setup failed", str(e))
            return 1
        try:
            source = PrawSource()
            source.check(get_city(slugs[0])["subreddits"][0])
        except Exception as e:
            report.error("Reddit setup failed", str(e))
            return 1
    shared = SharedStore(DATA_DIR)
    geocoder = None if args.no_map else Geocoder(shared.geocode)

    failures = []
    for slug in slugs:
        start = time.time()
        print(f"{slug}:")
        try:
            data = update_city(slug, model=model, source=source, geocoder=geocoder, data_dir=DATA_DIR,
                               out_dir=OUT_DIR, shared=shared, offline=args.offline)
            top = ", ".join(p["name"] for p in data["places"][:3])
            report.notice(f"{slug} updated", f"{len(data['places'])} places ranked in {time.time() - start:.0f}s "
                                             f"(top: {top})")
        except Exception as e:
            failures.append(slug)
            traceback.print_exc()
            report.error(f"{slug} failed", f"{type(e).__name__}: {e}")
        shared.save()

    write_index(OUT_DIR)
    if failures:
        report.warning("Some cities failed", ", ".join(failures))
    return 1 if failures and len(failures) == len(slugs) else 0


if __name__ == "__main__":
    sys.exit(main())
