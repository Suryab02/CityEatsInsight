"""Turn comments into structured place mentions with an AI model.

Each comment is sent with an id; the model returns mentions that point back to a
comment id, so every mention keeps that comment's upvotes, date and link. Mentions
are then checked against the comment text: a place the comment never names is
dropped, and a quote that isn't in the comment is replaced by the real sentence.
"""

import hashlib
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .text import NOT_PLACES, appears_in, fold, is_packaged_brand, is_verbatim, sentence_with

PROMPT_VERSION = "v2"
CHUNK_CHARS = 36_000   # comments per AI request; bigger = fewer requests, which keeps us inside the free daily limit
MAX_COMMENT_CHARS = 1_500

CATEGORIES = [
    "Biryani", "South Indian", "North Indian", "Street Food", "Cafe",
    "Bakery & Desserts", "Fine Dining", "Budget Meals", "Seafood",
    "Chinese & Asian", "Fast Food", "Bar & Pub", "Vegetarian", "Other",
]
SENTIMENTS = ["positive", "negative", "mixed"]
PRICES = ["cheap", "mid", "pricey", "unknown"]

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
                    "price": {"type": "string", "enum": PRICES},
                    "closed": {"type": "boolean"},
                },
                "required": ["comment_id", "place", "category", "sentiment", "quote", "price", "closed"],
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
- price: cheap, mid or pricey only if the comment says or clearly implies it (prices, "budget", "expensive"); else unknown.
- closed: true only if the comment says the place (or this branch) has shut down for good.

Return {{"mentions": []}} if no comment names a place."""


def _chunks(thread: dict):
    """Split a thread into prompt-sized groups of comments."""
    items = thread["comments"]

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


DEFAULT_MODEL = "gemini-3.5-flash-lite"


def pick_model(models: list, wanted: str | None = None) -> str:
    return rank_models(models, wanted)[0]


def rank_models(models: list, wanted: str | None = None) -> list[str]:
    """Order the Gemini models this key can use, best choice first.

    `models` holds (name, supported_actions) pairs. A requested model is used if it is
    available. Otherwise "flash-lite" models come first (cheap, high quota, rarely
    overloaded, and enough for pulling names out of comments), then plain "flash"
    models, newest first within each, so a retired or busy model has fallbacks.
    """
    usable = [n.removeprefix("models/") for n, actions in models
              if not actions or "generateContent" in actions]
    if wanted:
        if wanted.removeprefix("models/") in usable:
            return [wanted.removeprefix("models/")]
        raise RuntimeError(f"GEMINI_MODEL '{wanted}' is not available to this key. "
                           f"Available flash models: {', '.join(n for n in usable if 'flash' in n) or 'none'}")

    def version(name):
        m = re.search(r"gemini-(\d+(?:\.\d+)?)", name)
        return float(m.group(1)) if m else 0.0

    stable = [n for n in usable if re.fullmatch(r"gemini-[\d.]+-flash(-lite)?(-latest|-\d{3})?", n)]
    if not stable:
        stable = [n for n in usable if "flash" in n
                  and not any(w in n for w in ("image", "tts", "audio", "live", "embedding"))]
    if not stable:
        return [DEFAULT_MODEL]
    ranked = sorted(stable, key=lambda n: ("lite" not in n, -version(n), len(n)))[:6]
    # the model Google currently recommends goes first, even if the list names it differently
    return [DEFAULT_MODEL] + [n for n in ranked if n != DEFAULT_MODEL]


def suggested_model(e: Exception) -> str | None:
    """Google's 404 for a retired model names its replacement ('use models/X')."""
    m = re.search(r"use models/([\w.-]+)", str(e))
    return m.group(1).rstrip(".") if m else None


BUSY = ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "overloaded", "high demand")


def _is_retired(e: Exception) -> bool:
    text = str(e)
    return "404" in text and ("no longer available" in text or "not found" in text.lower())


def _is_busy(e: Exception) -> bool:
    return any(word in str(e) for word in BUSY)


def _hint(e: Exception) -> str:
    text = str(e)
    if "429" in text or "RESOURCE_EXHAUSTED" in text:
        return "The free quota for this key is used up; wait a day or enable billing in Google AI Studio."
    if _is_busy(e):
        return "Google's servers are overloaded right now; the next run will try again."
    if "403" in text or "PERMISSION_DENIED" in text or "API_KEY_INVALID" in text:
        return "The key was refused; check the GEMINI_API_KEY secret."
    return "See the error above."


CACHE_ROOT = Path(__file__).resolve().parent / ".cache"

# ---- spending limit ------------------------------------------------------------
# With billing on, AI_BUDGET_INR caps what one workflow run may spend. Every reply's real
# token counts are priced and added to a file shared by the run's
# per-city processes; once the total reaches the limit, no further request is sent.
# (input, output) USD per million tokens: Google's listed flash-lite price, and a high guess for
# other models; the rupee rate is rounded up, so the estimate errs slightly high
USD_PER_M_TOKENS = {"lite": (0.30, 2.50), "other": (1.00, 8.00)}
INR_PER_USD = 95  # rounded up


class BudgetExceeded(RuntimeError):
    pass


class Budget:
    def __init__(self, limit_inr: float | None, path: Path):
        self.limit, self.path = limit_inr, path

    @classmethod
    def from_env(cls) -> "Budget":
        limit = float(os.getenv("AI_BUDGET_INR") or 0) or None
        run = os.getenv("GITHUB_RUN_ID", "local")
        return cls(limit, CACHE_ROOT / f"spend-{run}.json")

    def spent(self) -> float:
        try:
            return json.loads(self.path.read_text())["inr"]
        except (OSError, ValueError, KeyError):
            return 0.0

    def check(self) -> None:
        if self.limit and self.spent() >= self.limit:
            raise BudgetExceeded(f"AI spending limit reached: Rs {self.spent():.0f} of Rs {self.limit:.0f} "
                                 "for this run; the rest is left for the next run")

    def add(self, model: str, tokens_in: int, tokens_out: int) -> None:
        if not self.limit:
            return
        cost_in, cost_out = USD_PER_M_TOKENS["lite" if "lite" in model else "other"]
        inr = (tokens_in * cost_in + tokens_out * cost_out) / 1e6 * INR_PER_USD
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"inr": self.spent() + inr}))


class GeminiModel:
    """Calls Gemini with a JSON schema so the reply is always parseable."""

    def __init__(self, model: str | None = None, check: bool = True):
        from google import genai
        from google.genai import types

        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY is not set. Add it as a repository secret.")
        # without a time limit one stuck reply hangs the whole run; a timeout is retried
        self.client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=120_000))
        self.types = types
        self.budget = Budget.from_env()
        self.budget.check()
        wanted = model or os.getenv("GEMINI_MODEL") or None
        self.name = wanted or DEFAULT_MODEL
        self.fallbacks: list[str] = []
        if check:
            self._pick_working(self._choose(wanted))

    def _choose(self, wanted):
        try:
            models = [(m.name, m.supported_actions or []) for m in self.client.models.list()]
        except Exception as e:
            raise RuntimeError(f"Gemini refused the API key ({_short(e)}). "
                               "Check the GEMINI_API_KEY secret, or create a new key in Google AI Studio.") from e
        return rank_models(models, wanted)

    def _pick_working(self, candidates: list[str]) -> None:
        """Use the first candidate that answers a small test request; keep the rest as fallbacks."""
        errors, candidates = [], list(candidates)
        i = -1
        while i + 1 < len(candidates):
            i += 1
            name = candidates[i]
            try:
                reply = call_with_retry(lambda p, s: self._generate(name, p, s),
                                        "Return an empty list of mentions.", RESPONSE_SCHEMA, attempts=3)
            except Exception as e:
                errors.append(e)
                print(f"Gemini model {name} not usable now: {_short(e)}", flush=True)
                alt = suggested_model(e)
                if alt and alt not in candidates:
                    candidates.insert(i + 1, alt)
                continue
            if isinstance(reply, dict):
                self.name, self.fallbacks = name, candidates[i + 1:]
                return
        last = errors[-1] if errors else RuntimeError("no reply")
        raise RuntimeError(f"No Gemini model answered a test request (tried {', '.join(candidates)}; "
                           f"last error {_short(last)}). {_hint(last)}") from last

    def __call__(self, prompt: str, schema: dict | None = None) -> dict:
        name = self.name
        try:
            return self._generate(name, prompt, schema)
        except Exception as e:
            alt = suggested_model(e) if _is_retired(e) else None
            if alt and alt != name:
                # Google retires models gradually, so this can start in the middle of a run:
                # move every later request to the replacement it names
                if self.name == name:
                    print(f"Gemini model {name} was retired; switching to {alt}", flush=True)
                    self.name = alt
                    self.fallbacks = [f for f in self.fallbacks if f != alt]
                return self._generate(self.name, prompt, schema)
            # Google sometimes answers a request for the recommended model with a "retired"
            # 404 about an older one; like an overload, that passes, so treat it the same way
            if not ((_is_busy(e) or _is_retired(e)) and self.fallbacks):
                raise
            last = e
        # the main model is overloaded: try the fallbacks once each
        for name in self.fallbacks:
            try:
                return self._generate(name, prompt, schema)
            except Exception as e:
                if not (_is_busy(e) or _is_retired(e)):
                    raise
                last = e
        # say why (a 429 means the free daily quota is used up), so the run log shows it
        raise RuntimeError(f"Gemini models {self.name} and {', '.join(self.fallbacks)} are all "
                           f"unavailable right now. Last error: {_short(last)}")

    def _generate(self, name: str, prompt: str, schema: dict | None = None) -> dict:
        budget = getattr(self, "budget", None)
        if budget:
            budget.check()
        response = self.client.models.generate_content(
            model=name,
            contents=prompt,
            config=self.types.GenerateContentConfig(
                temperature=0.1,
                response_mime_type="application/json",
                response_json_schema=schema or RESPONSE_SCHEMA,
            ),
        )
        if budget and response.usage_metadata:
            u = response.usage_metadata
            budget.add(name, u.prompt_token_count or 0,
                       (u.candidates_token_count or 0) + (getattr(u, "thoughts_token_count", 0) or 0))
        return json.loads(response.text)


def _short(e: Exception) -> str:
    text = " ".join(str(e).split())
    return f"{type(e).__name__}: {text[:300]}"


def call_with_retry(model, prompt: str, schema: dict | None = None, attempts: int = 4) -> dict:
    wait = getattr(model, "retry_wait", 5 if attempts < 4 else 2)
    for i in range(attempts):
        try:
            return model(prompt, schema) if schema else model(prompt)
        except BudgetExceeded:
            raise
        except Exception as e:
            # a retired model, refused key or bad request will not fix itself by waiting
            permanent = any(c in str(e) for c in ("403", "400 INVALID")) or (
                "404" in str(e) and "no longer available" not in str(e))
            if i == attempts - 1 or permanent:
                raise
            time.sleep(wait * 2 ** i)


def _clean(raw: dict, thread: dict, chunk: list[dict]) -> list[dict]:
    by_id = {c["id"]: c for c in chunk}
    seen, out = set(), []
    for m in raw.get("mentions", []) or []:
        c = by_id.get(str(m.get("comment_id", "")).strip("[] "))
        place = " ".join(str(m.get("place", "")).split())
        if not c or not (2 <= len(place) <= 60) or (fold(place) in NOT_PLACES or is_packaged_brand(place)):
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
            "price": m.get("price") if m.get("price") in PRICES else "unknown",
            "closed": bool(m.get("closed")),
            "author": c.get("author") or f"anon-{c['id']}",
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


def extract_mentions(updates: dict, city_name: str, model, cache_dir: Path | None = None,
                     workers: int = 4, log=print, failed_out: list | None = None) -> list[dict]:
    """Return every validated mention in {"threads": [...]}. Replies are cached by prompt hash."""
    jobs = [(t, chunk, _prompt(city_name, t, chunk)) for t in updates["threads"] for chunk in _chunks(t)]
    model_name = getattr(model, "name", "model")
    if cache_dir:
        cache_dir.mkdir(parents=True, exist_ok=True)

    errors: list[str] = []

    def run(job):
        thread, chunk, prompt = job
        key = hashlib.sha256(f"{PROMPT_VERSION}|{model_name}|{prompt}".encode()).hexdigest()[:32]
        path = cache_dir / f"{key}.json" if cache_dir else None
        if path and path.exists():
            raw = json.loads(path.read_text())
        else:
            try:
                raw = call_with_retry(model, prompt, attempts=5)
            except Exception as e:
                errors.append(_short(e))
                if failed_out is not None:
                    failed_out.append((thread["id"], [c["id"] for c in chunk]))
                log(f"  AI step failed on thread {thread['id']}: {_short(e)}")
                return None
            if path:
                path.write_text(json.dumps(raw))
        return _clean(raw, thread, chunk)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(run, jobs))

    failed = sum(r is None for r in results)
    if jobs and failed / len(jobs) > 0.5:
        raise RuntimeError(f"AI step failed on {failed} of {len(jobs)} batches; keeping the previous data. "
                           f"First error: {errors[0] if errors else 'unknown'}")
    log(f"  {len(jobs)} batches read, {failed} failed")
    return [m for r in results if r for m in r]
