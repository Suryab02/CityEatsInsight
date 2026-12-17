# CityEatsInsight

**Where locals say to eat.** Restaurants, messes and cafes in Indian cities, ranked by what people in each city's subreddit actually recommend, with every opinion linked back to its comment.

## How it works

```
Reddit threads ──► collect ──► extract (AI) ──► combine ──► frontend/public/data/<city>.json ──► static site
```

1. **Collect** (`pipeline/collect.py`): searches each city's subreddits (r/vizag for Visakhapatnam, r/bangalore and r/bengaluru for Bengaluru, and so on; see `pipeline/cities.py`) with a dozen food queries over the last year. Then it reads the comments of up to 60 of the busiest threads.
2. **Extract** (`pipeline/extract.py`): Gemini reads the comments in batches and returns structured mentions (place, area, dishes, category, positive/negative/mixed, a short quote). Every mention points back to a comment id, so it keeps that comment's upvotes, date and link. Mentions are checked against the comment text: a place the comment never names is dropped, and a quote that isn't really in the comment is replaced with the actual sentence. Replies are cached by prompt, so re-runs only pay for new threads.
3. **Combine** (`pipeline/combine.py`): merges spellings of the same place ("Paradise", "Paradise Biryani"), weighs each mention by upvotes and recency (half-life 6 months), and ranks places by positive minus negative weight. Places with few mentions are pulled toward zero, so one glowing comment can't beat twenty good ones. A place needs at least two mentions to be ranked. Places people mostly warn about are listed separately.
4. **Site** (`frontend/`): React + Vite + Tailwind. It reads the static JSON files, so pages load instantly and a visit never calls Reddit or the AI.

A daily GitHub Action (`.github/workflows/refresh-data.yml`) rebuilds every city and commits the new JSON. If a city fails, it keeps its previous file.

## Run it

You need Reddit API credentials (an app at reddit.com/prefs/apps; Reddit now reviews new API access requests) and a Gemini API key.

```bash
pip install -r requirements.txt
cp .env.example .env            # fill in the keys
python -m pipeline.run hyderabad vizag
python -m pipeline.run --all
python -m pipeline.run hyderabad --from-snapshot   # redo the AI + ranking without asking Reddit again
```

```bash
cd frontend
npm install
npm run dev
```

Add a city by adding an entry to `pipeline/cities.py`.

For the scheduled refresh, add `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` and `GEMINI_API_KEY` as repository secrets. Optionally set a `GEMINI_MODEL` variable (default `gemini-2.5-flash`).

## Tests

```bash
pip install pytest && pytest -q
```

The tests use a made-up snapshot and a fake model, so they need no network or keys.
