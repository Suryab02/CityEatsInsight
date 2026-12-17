"""Turn comments into structured place mentions with an AI model.

Each comment is sent with an id; the model returns mentions that point back to a
comment id, so every mention keeps that comment's upvotes, date and link. Mentions
are then checked against the comment text: a place the comment never names is
dropped, and a quote that isn't in the comment is replaced by the real sentence.
"""

import hashlib
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .text import NOT_PLACES, appears_in, fold, is_verbatim, sentence_with

PROMPT_VERSION = "v1"
CHUNK_CHARS = 12_000
MAX_COMMENT_CHARS = 1_500

CATEGORIES = [
    "Biryani", "South Indian", "North Indian", "Street Food", "Cafe",
    "Bakery & Desserts", "Fine Dining", "Budget Meals", "Seafood",
    "Chinese & Asian", "Fast Food", "Bar & Pub", "Vegetarian", "Other",
]
SENTIMENTS = ["positive", "negative", "mixed"]

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "mentions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "comment_id": {"type": "string"},
                    "place": {"type": "string"},
                    "area": {"type": "string"},
                    "dishes": {"type": "array", "items": {"type": "string"}},
                    "category": {"type": "string", "enum": CATEGORIES},
                    "sentiment": {"type": "string", "enum": SENTIMENTS},
                    "quote": {"type": "string"},
                },
                "required": ["comment_id", "place", "category", "sentiment", "quote"],
            },
        }
    },
    "required": ["mentions"],
}

INSTRUCTIONS = """You read Reddit comments from the {city} subreddit about where to eat.
List every specific, named restaurant, cafe, mess, bakery, street stall or food place that a comment
gives an opinion about. One mention per place per comment.

For each mention:
- comment_id: the id in square brackets before the comment.
- place: the place's usual name as locals write it (e.g. "Shah Ghouse", not "shah ghouse cafe & restaurant tolichowki").
  Use only names that appear in that comment. Skip generic references ("a mess near my office", "any Irani cafe"),
  delivery apps, chains mentioned only in passing, and places outside {city}.
- area: the neighbourhood or road if the comment gives one, else "".
- dishes: dishes the comment names for this place (short, e.g. "mutton biryani", "filter coffee"); [] if none.
- category: the best fit from the allowed list.
- sentiment: positive if recommended, negative if warned against, mixed if both.
- quote: a short exact phrase copied from the comment (under 25 words) that shows the opinion.

Return {{"mentions": []}} if no comment names a place."""


def _chunks(thread: dict):
    """Split a thread into prompt-sized groups of comments (the opening post counts as one)."""
    items = []
    if thread.get("body"):
        items.append({"id": "op", "body": thread["body"], "score": thread["score"],
                      "created_utc": thread["created_utc"], "permalink": thread["url"]})
    items.extend(thread["comments"])

    chunk, size = [], 0
    for c in items:
        text = c["body"][:MAX_COMMENT_CHARS]
        if chunk and size + len(text) > CHUNK_CHARS:
            yield chunk
            chunk, size = [], 0
        chunk.append(c)
        size += len(text) + 12
    if chunk:
        yield chunk


def _prompt(city_name: str, thread: dict, chunk: list[dict]) -> str:
    lines = [INSTRUCTIONS.format(city=city_name), "", f"THREAD TITLE: {thread['title']}", "", "COMMENTS:"]
    for c in chunk:
        body = c["body"][:MAX_COMMENT_CHARS].replace("\n", " ")
        lines.append(f"[{c['id']}] {body}")
    return "\n".join(lines)


class GeminiModel:
    """Calls Gemini with a JSON schema so the reply is always parseable."""

    def __init__(self, model: str | None = None):
        from google import genai
        from google.genai import types

        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("Missing environment variable: GEMINI_API_KEY")
        self.client = genai.Client(api_key=key)
        self.types = types
        self.name = model or os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    def __call__(self, prompt: str) -> dict:
        response = self.client.models.generate_content(
            model=self.name,
            contents=prompt,
            config=self.types.GenerateContentConfig(
                temperature=0.1,
                response_mime_type="application/json",
                response_json_schema=RESPONSE_SCHEMA,
            ),
        )
        return json.loads(response.text)


def _call_with_retry(model, prompt: str, attempts: int = 4) -> dict:
    for i in range(attempts):
        try:
            return model(prompt)
        except Exception:
            if i == attempts - 1:
                raise
            time.sleep(2 ** (i + 1))


def _clean(raw: dict, thread: dict, chunk: list[dict]) -> list[dict]:
    by_id = {c["id"]: c for c in chunk}
    seen, out = set(), []
    for m in raw.get("mentions", []) or []:
        c = by_id.get(str(m.get("comment_id", "")).strip("[] "))
        place = " ".join(str(m.get("place", "")).split())
        if not c or not (2 <= len(place) <= 60) or fold(place) in NOT_PLACES:
            continue
        if not appears_in(place, c["body"]):
            continue  # the comment never names it: don't trust it
        if (c["id"], fold(place)) in seen:
            continue
        seen.add((c["id"], fold(place)))

        quote = str(m.get("quote", "")).strip().strip('"')
        if not is_verbatim(quote, c["body"]):
            quote = sentence_with(place, c["body"])

        sentiment = m.get("sentiment") if m.get("sentiment") in SENTIMENTS else "mixed"
        category = m.get("category") if m.get("category") in CATEGORIES else "Other"
        dishes = [" ".join(str(d).split()).lower() for d in (m.get("dishes") or []) if str(d).strip()]

        out.append({
            "place": place,
            "area": " ".join(str(m.get("area", "") or "").split()),
            "dishes": [d for d in dishes if 2 <= len(d) <= 40][:4],
            "category": category,
            "sentiment": sentiment,
            "quote": quote,
            "comment_id": c["id"],
            "comment_score": c["score"],
            "created_utc": c["created_utc"],
            "url": c["permalink"],
            "thread_id": thread["id"],
            "thread_title": thread["title"],
        })
    return out


def extract_mentions(snapshot: dict, city_name: str, model, cache_dir: Path | None = None,
                     workers: int = 4, log=print) -> list[dict]:
    """Return every validated mention in the snapshot. Replies are cached by prompt hash."""
    jobs = [(t, chunk, _prompt(city_name, t, chunk)) for t in snapshot["threads"] for chunk in _chunks(t)]
    model_name = getattr(model, "name", "model")
    if cache_dir:
        cache_dir.mkdir(parents=True, exist_ok=True)

    def run(job):
        thread, chunk, prompt = job
        key = hashlib.sha256(f"{PROMPT_VERSION}|{model_name}|{prompt}".encode()).hexdigest()[:32]
        path = cache_dir / f"{key}.json" if cache_dir else None
        if path and path.exists():
            raw = json.loads(path.read_text())
        else:
            try:
                raw = _call_with_retry(model, prompt)
            except Exception as e:
                log(f"  AI step failed on thread {thread['id']}: {e}")
                return None
            if path:
                path.write_text(json.dumps(raw))
        return _clean(raw, thread, chunk)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(run, jobs))

    failed = sum(r is None for r in results)
    if jobs and failed / len(jobs) > 0.5:
        raise RuntimeError(f"AI step failed on {failed} of {len(jobs)} batches; keeping the previous data")
    log(f"  {len(jobs)} batches read, {failed} failed")
    return [m for r in results if r for m in r]
