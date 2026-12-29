# CityEatsInsight

**Where locals say to eat.** Restaurants, messes, cafes and street stalls in Indian cities, ranked by what people in each city's subreddit actually recommend. Every opinion links back to its comment.

## How it works

```
Reddit ─► collect (new threads/comments only) ─► extract (AI) ─► data/<city>/mentions.jsonl  (kept forever)
                                                                        │
          OpenStreetMap ◄─ locate ◄─ rank ◄─ group names + dishes (AI) ◄┘
                                       │
                                       ▼
                     frontend/public/data/<city>.json ─► static site
```

**Collect** (`pipeline/collect.py`): searches each city's real subreddits (r/visakhapatnam for Visakhapatnam, r/bangalore and r/bengaluru for Bengaluru; see `pipeline/cities.py`). It reads a thread only if it's new or has gained comments, and sends only unseen comments to the AI. Commenters are stored as one-way hashes, never usernames.

**Extract** (`pipeline/extract.py`): Gemini returns structured mentions: place, area, dishes, category, opinion, price level, "has closed", and a short quote. Each mention is tied to a comment id and checked against that comment's text. A place the comment never names is dropped, and an invented quote is replaced with the real sentence.

**Store** (`data/`): every mention is kept (pruned after 3 years). Each run only pays for what's new, and rankings keep history beyond Reddit's one-year search window.

**Group** (`pipeline/canonical.py`): once per run, the AI maps new raw names onto the city's known places ("Paradise Biryani Secunderabad" → Paradise, branch Secunderabad). Each decision is stored, so a name is only decided once. Dish variants are grouped into families ("chicken dum biryani" → biryani). If the AI step fails, word-matching rules decide.

**Rank** (`pipeline/combine.py`):
- One vote per person per place.
- Within one thread, the 2nd vote for a place counts 1/√2, the 3rd 1/√3, and so on, so one pile-on thread can't decide the city.
- Votes are weighted by upvotes (log scale) and age (half-life 1 year).
- Places with few voters are pulled towards zero.
- Places reported closed are left out. Places whose last six months are clearly worse (or better) than before get flagged.
- Each popular dish gets its own ranking, built only from what people said about that dish.

**Locate** (`pipeline/geocode.py`): looks places up on OpenStreetMap's Nominatim within the city's bounds. It sends at most one request per second, caches every answer, and accepts only results tagged as food places with a matching name. Each place is tried by OSM's point-of-interest search, then name + area, then name alone. OSM coverage in India is patchy, so a place still not found but with a known neighbourhood gets an approximate (dashed) pin there; every place also keeps a Google Maps search link.

**Site** (`frontend/`): React + Vite + Tailwind. It has top places with search, category and price filters, rankings by dish, and a map. Visitors never trigger Reddit or AI calls.

A daily GitHub Action (`.github/workflows/refresh-data.yml`, 14:47 IST, just after the free Gemini quota resets) updates the cities updated longest ago first, until the free quota (about 10 cities a day) is used up, so each city is refreshed every few days, and commits `data/` and the site files. If a city fails, it keeps its previous files.

## Run it

You need Reddit API credentials (Reddit reviews new API access requests) and a Gemini API key.

```bash
pip install -r requirements.txt
cp .env.example .env                       # fill in the keys
python -m pipeline.run hyderabad vizag     # read new threads, extract, rank, locate
python -m pipeline.run --all
python -m pipeline.run hyderabad --offline # re-rank and re-pin stored mentions; no Reddit, no AI quota
python -m pipeline.run --all --no-map      # skip OpenStreetMap
```

```bash
cd frontend && npm install && npm run dev
```

To add a city, add an entry to `pipeline/cities.py`.

For the scheduled refresh, add these repository secrets: `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` and `GEMINI_API_KEY`. Optional repository variables: `GEMINI_MODEL` (default `gemini-3.5-flash-lite`) and `NOMINATIM_USER_AGENT`. OpenStreetMap asks for an app name with a contact URL or email.

## Tests

```bash
pip install pytest && pytest -q
```

The tests use made-up threads, a fake Reddit, a fake AI and a fake map server, so they need no network or keys.
`tests/test_published_data.py` also checks every file the site serves: ranks in order, unique ids,
https-only links and sane map pins.

## Safeguards

- **Bad runs never reach the site.** A city that finds no places, or would suddenly lose more than half of
  them, keeps its previous rankings. Each city is its own process with a 45-minute limit.
- **Free AI quota.** When Gemini's free daily quota runs out, the run stops cleanly and the remaining cities
  wait for the next day. Oldest cities go first, so all of them stay fresh.
- **Pushes are retried** a few times, since GitHub occasionally rejects one for a moment.
- **The page never goes blank.** A crash shows a reload button instead.
- **Security headers** (CSP, no framing, no tracking permissions) are set in `frontend/vercel.json`.
  Location is allowed only for this site, for "Near me", and never leaves the browser.
- **Link previews and search.** Each city page is built with its own title, description, canonical link and
  preview image, plus `sitemap.xml` and `robots.txt`.
- **Dependencies** get grouped monthly update PRs from Dependabot; CI checks each one.
