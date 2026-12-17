"""Build city rankings.

    python -m pipeline.run hyderabad vizag          # collect + extract + combine
    python -m pipeline.run --all                     # every city in cities.py
    python -m pipeline.run hyderabad --from-snapshot # reuse the last Reddit snapshot

Writes frontend/public/data/<slug>.json and frontend/public/data/index.json.
A city that fails keeps its previous file.
"""

import argparse
import json
import sys
import time
from pathlib import Path

from .cities import CITIES, get_city
from .collect import collect_city
from .combine import combine
from .extract import GeminiModel, extract_mentions

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "frontend" / "public" / "data"
WORK_DIR = ROOT / "pipeline" / ".cache"


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    tmp.replace(path)


def write_index(out_dir: Path) -> None:
    cities = []
    for f in sorted(out_dir.glob("*.json")):
        if f.name == "index.json":
            continue
        d = json.loads(f.read_text())
        cities.append({
            "slug": d["slug"], "name": d["name"], "generated_at": d["generated_at"],
            "places": len(d["places"]), "threads": d["stats"]["threads"],
            "top": [p["name"] for p in d["places"][:3]],
        })
    write_json(out_dir / "index.json", {"cities": cities})


def build_city(slug: str, model, out_dir: Path, work_dir: Path, from_snapshot=False,
               reddit=None, log=print) -> dict:
    city = get_city(slug)
    snap_path = work_dir / "snapshots" / f"{slug}.json"
    if from_snapshot:
        snapshot = json.loads(snap_path.read_text())
    else:
        snapshot = collect_city(city, reddit=reddit, log=log)
        write_json(snap_path, snapshot)
    if not snapshot["threads"]:
        raise RuntimeError("no threads found")

    mentions = extract_mentions(snapshot, city["name"], model, cache_dir=work_dir / "extract", log=log)
    data = combine(mentions, city, snapshot)
    if not data["places"]:
        raise RuntimeError("no places ranked; keeping the previous data")
    write_json(out_dir / f"{slug}.json", data)
    return data


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cities", nargs="*")
    ap.add_argument("--all", action="store_true", help="build every city in cities.py")
    ap.add_argument("--from-snapshot", action="store_true", help="reuse the saved Reddit snapshot")
    ap.add_argument("--out", type=Path, default=OUT_DIR)
    args = ap.parse_args(argv)

    slugs = list(CITIES) if args.all else args.cities
    if not slugs:
        ap.error("name at least one city, or pass --all")

    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass

    model = GeminiModel()
    failures = []
    for slug in slugs:
        start = time.time()
        print(f"{slug}:")
        try:
            data = build_city(slug, model, args.out, WORK_DIR, from_snapshot=args.from_snapshot)
            top = ", ".join(p["name"] for p in data["places"][:3])
            print(f"  {len(data['places'])} places ranked in {time.time() - start:.0f}s (top: {top})")
        except Exception as e:
            failures.append(slug)
            print(f"  FAILED: {e}")

    write_index(args.out)
    if failures:
        print(f"Failed: {', '.join(failures)}")
    return 1 if failures and len(failures) == len(slugs) else 0


if __name__ == "__main__":
    sys.exit(main())
