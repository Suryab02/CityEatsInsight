"""Collect food threads and their comments from a city's subreddits.

The output is a plain "snapshot" dict, saved to disk, so the slower AI step can be
re-run on it without asking Reddit again.
"""

import os
import time

from .cities import SEARCH_QUERIES

THREADS_PER_QUERY = 15
MAX_THREADS = 60
MAX_COMMENTS_PER_THREAD = 80
MIN_COMMENT_CHARS = 15


def reddit_client():
    import praw  # imported here so tests and offline runs don't need it

    missing = [k for k in ("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET") if not os.getenv(k)]
    if missing:
        raise RuntimeError(f"Missing environment variables: {', '.join(missing)}")
    return praw.Reddit(
        client_id=os.environ["REDDIT_CLIENT_ID"],
        client_secret=os.environ["REDDIT_CLIENT_SECRET"],
        user_agent=os.getenv("USER_AGENT", "CityEatsInsight/2.0 (food rankings from public threads)"),
        check_for_async=False,
    )


def _comment(c) -> dict | None:
    body = (getattr(c, "body", "") or "").strip()
    if len(body) < MIN_COMMENT_CHARS or body in ("[deleted]", "[removed]"):
        return None
    return {
        "id": c.id,
        "body": body,
        "score": int(getattr(c, "score", 0) or 0),
        "created_utc": float(c.created_utc),
        "permalink": f"https://www.reddit.com{c.permalink}",
    }


def collect_city(city: dict, reddit=None, log=print) -> dict:
    """Return a snapshot: {"city", "collected_at", "threads": [{..., "comments": [...]}]}."""
    reddit = reddit or reddit_client()
    seen: dict[str, object] = {}

    for sub_name in city["subreddits"]:
        sub = reddit.subreddit(sub_name)
        for query in SEARCH_QUERIES:
            try:
                for post in sub.search(query, sort="relevance", time_filter="year", limit=THREADS_PER_QUERY):
                    if post.id not in seen and post.num_comments >= 3:
                        seen[post.id] = post
            except Exception as e:  # one failed search shouldn't sink the city
                log(f"  r/{sub_name} search '{query}' failed: {e}")
            time.sleep(0.5)

    # Busiest threads first: they carry the most opinions.
    posts = sorted(seen.values(), key=lambda p: p.num_comments, reverse=True)[:MAX_THREADS]
    log(f"  {len(seen)} threads found, reading comments of {len(posts)}")

    threads = []
    for post in posts:
        try:
            post.comments.replace_more(limit=0)
            comments = [x for x in (_comment(c) for c in post.comments.list()) if x]
        except Exception as e:
            log(f"  could not read comments of {post.id}: {e}")
            continue
        comments.sort(key=lambda c: c["score"], reverse=True)
        threads.append({
            "id": post.id,
            "subreddit": str(post.subreddit),
            "title": post.title,
            "body": (post.selftext or "").strip(),
            "score": int(post.score),
            "created_utc": float(post.created_utc),
            "url": f"https://www.reddit.com{post.permalink}",
            "comments": comments[:MAX_COMMENTS_PER_THREAD],
        })

    return {"city": city["slug"], "collected_at": time.time(), "threads": threads}
