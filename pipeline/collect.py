"""Find food threads in a city's subreddits and read only what is new.

A thread is read when it hasn't been seen before, or when it has gained enough
comments since the last read. Only comments not already sent to the AI are
returned; the upvotes of old comments are refreshed in the store.
"""

import hashlib
import os
import time

from .store import RETENTION_DAYS
from .cities import SEARCH_QUERIES

THREADS_PER_QUERY = 20
OLD_THREADS_PER_QUERY = 10   # also look further back than a year, for classic recommendation threads
NEW_THREADS_PER_QUERY = 10   # and the newest posts of the past month, so recent rankings stay current
MORE_COMMENTS_LOADS = 8      # big threads hide replies behind "load more comments"; open this many
MAX_READS_PER_RUN = 60
MIN_COMMENT_CHARS = 15
REREAD_GROWTH = 5          # re-read a thread once it has this many more comments...
REREAD_MAX_AGE_DAYS = 120  # ...and is younger than this


def author_key(name: str | None, comment_id: str) -> str:
    """A stable, non-reversible id for a commenter, so one person counts once per place."""
    if not name or name in ("[deleted]", "AutoModerator"):
        return f"anon-{comment_id}"
    return hashlib.sha256(f"cityeats:{name.lower()}".encode()).hexdigest()[:12]


class PrawSource:
    """Reddit through PRAW. Tests use a fake with the same two methods."""

    def __init__(self):
        import praw

        missing = [k for k in ("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET") if not os.getenv(k)]
        if missing:
            raise RuntimeError(f"Missing environment variables: {', '.join(missing)}")
        self.reddit = praw.Reddit(
            client_id=os.environ["REDDIT_CLIENT_ID"],
            client_secret=os.environ["REDDIT_CLIENT_SECRET"],
            user_agent=os.getenv("USER_AGENT") or "CityEatsInsight/2.0",
            check_for_async=False,
        )

    def check(self, subreddit: str) -> None:
        """Make one cheap request so bad keys fail straight away with a clear message."""
        from prawcore import exceptions as pe

        try:
            next(iter(self.reddit.subreddit(subreddit).new(limit=1)), None)
        except pe.OAuthException as e:
            raise RuntimeError(f"Reddit refused the client ID/secret ({e}). Check the REDDIT_CLIENT_ID and "
                               "REDDIT_CLIENT_SECRET secrets, and that the Reddit app type is 'script'.") from e
        except pe.ResponseException as e:
            status = getattr(e.response, "status_code", "?")
            hint = {401: "the keys were not accepted; check both Reddit secrets",
                    403: "Reddit blocked this app; it may not be approved for API access yet",
                    429: "Reddit is rate limiting; try again later"}.get(status, "unexpected response")
            raise RuntimeError(f"Reddit answered HTTP {status}: {hint}.") from e
        except pe.RequestException as e:
            raise RuntimeError(f"Could not reach Reddit ({e}).") from e

    def search(self, subreddit: str, query: str, limit: int, time_filter: str = "year",
               sort: str = "relevance") -> list[dict]:
        out = []
        for p in self.reddit.subreddit(subreddit).search(query, sort=sort, time_filter=time_filter, limit=limit):
            out.append({"id": p.id, "title": p.title, "body": (p.selftext or "").strip(),
                        "score": int(p.score), "num_comments": int(p.num_comments),
                        "created_utc": float(p.created_utc), "subreddit": str(p.subreddit),
                        "url": f"https://www.reddit.com{p.permalink}",
                        "author": author_key(str(p.author) if p.author else None, p.id)})
        time.sleep(0.5)
        return out

    def comments(self, thread_id: str) -> list[dict]:
        post = self.reddit.submission(id=thread_id)
        # PRAW waits on its own when Reddit's rate limit is near, so these extra requests are safe
        post.comments.replace_more(limit=MORE_COMMENTS_LOADS, threshold=3)
        out = []
        for c in post.comments.list():
            body = (c.body or "").strip()
            if len(body) < MIN_COMMENT_CHARS or body in ("[deleted]", "[removed]"):
                continue
            out.append({"id": c.id, "body": body, "score": int(c.score or 0),
                        "created_utc": float(c.created_utc),
                        "permalink": f"https://www.reddit.com{c.permalink}",
                        "author": author_key(str(c.author) if c.author else None, c.id)})
        return out


def _needs_read(post: dict, store, now: float) -> bool:
    if now - post["created_utc"] > RETENTION_DAYS * 86400:   # older than what we keep
        return False
    known = store.threads.get(post["id"])
    if not known:
        return post["num_comments"] >= 3
    grown = post["num_comments"] - known.get("num_comments", 0) >= REREAD_GROWTH
    young = now - post["created_utc"] <= REREAD_MAX_AGE_DAYS * 86400
    return grown and young


def collect_updates(city: dict, store, source, log=print, now: float | None = None) -> list[dict]:
    """Return threads holding only comments the AI hasn't seen yet (the opening post counts once)."""
    now = now or time.time()
    found: dict[str, dict] = {}
    errors, searches = [], 0
    for sub in city["subreddits"]:
        for query in SEARCH_QUERIES:
            searches += 1
            try:
                for post in source.search(sub, query, THREADS_PER_QUERY):
                    found.setdefault(post["id"], post)
                for post in source.search(sub, query, OLD_THREADS_PER_QUERY, time_filter="all"):
                    found.setdefault(post["id"], post)
                for post in source.search(sub, query, NEW_THREADS_PER_QUERY, time_filter="month", sort="new"):
                    found.setdefault(post["id"], post)
            except Exception as e:
                errors.append(f"r/{sub} '{query}': {type(e).__name__}: {e}")
                log(f"  r/{sub} search '{query}' failed: {e}")
    if errors and len(errors) == searches:
        raise RuntimeError(f"every Reddit search failed; first error: {errors[0]}")

    to_read = sorted((p for p in found.values() if _needs_read(p, store, now)),
                     key=lambda p: (now - p["created_utc"] <= 90 * 86400, p["num_comments"]),
                     reverse=True)[:MAX_READS_PER_RUN]
    log(f"  {len(found)} threads found, {len(to_read)} new or grown")

    updates = []
    for post in to_read:
        try:
            comments = source.comments(post["id"])
        except Exception as e:
            log(f"  could not read {post['id']}: {e}")
            continue
        seen = store.seen_comment_ids(post["id"])
        is_new_thread = post["id"] not in store.threads
        store.record_thread(post, comments)
        new_comments = [c for c in comments if c["id"] not in seen]
        if is_new_thread and post["body"]:
            new_comments.insert(0, {"id": "op-" + post["id"], "body": post["body"], "score": post["score"],
                                    "created_utc": post["created_utc"], "permalink": post["url"],
                                    "author": post["author"]})
        if new_comments:
            updates.append({**post, "comments": new_comments})
    store.refresh_scores()
    return updates
