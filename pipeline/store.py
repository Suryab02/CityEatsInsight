"""Everything the pipeline has learned about a city, kept in the repo under data/<city>/.

    threads.json    every thread read so far: comment count when last read, and the
                    latest upvotes of each comment already sent to the AI
    mentions.jsonl  every place mention ever extracted (one JSON object per line)
    names.json      how raw names map to canonical places (and branches)

Because mentions are kept, each run only reads new threads and new comments, and
the rankings carry history beyond Reddit's one-year search window.
"""

import json
import time
from pathlib import Path

RETENTION_DAYS = 3 * 365


def _read(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True))
    tmp.replace(path)


class CityStore:
    def __init__(self, root: Path):
        self.root = root
        self.threads: dict = _read(root / "threads.json", {})
        self.names: dict = _read(root / "names.json", {"places": {}, "raw": {}})
        self.mentions: list[dict] = []
        path = root / "mentions.jsonl"
        if path.exists():
            self.mentions = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

    # ---- threads -------------------------------------------------------
    def seen_comment_ids(self, thread_id: str) -> set[str]:
        return set(self.threads.get(thread_id, {}).get("comments", {}))

    def record_thread(self, thread: dict, comments: list[dict]) -> None:
        """Remember a thread as read, with the upvotes of all its comments."""
        entry = self.threads.setdefault(thread["id"], {"comments": {}})
        entry.update({k: thread[k] for k in ("title", "url", "subreddit", "created_utc", "num_comments")})
        entry["fetched_at"] = int(time.time())
        entry["comments"].update({c["id"]: c["score"] for c in comments})

    def forget_comments(self, thread_id: str, comment_ids: list[str]) -> None:
        """Mark comments as unread again (their AI batch failed) so the next run retries them."""
        entry = self.threads.get(thread_id)
        if not entry:
            return
        if any(c.startswith("op-") for c in comment_ids):
            # the opening post is only read with a new thread: forget the whole thread
            del self.threads[thread_id]
            return
        for c in comment_ids:
            entry["comments"].pop(c, None)

    def refresh_scores(self) -> None:
        """Copy the latest known upvotes onto stored mentions."""
        for m in self.mentions:
            score = self.threads.get(m["thread_id"], {}).get("comments", {}).get(m["comment_id"])
            if score is not None:
                m["comment_score"] = score

    # ---- mentions ------------------------------------------------------
    def add_mentions(self, mentions: list[dict]) -> int:
        have = {(m["comment_id"], m["place"].lower()) for m in self.mentions}
        new = [m for m in mentions if (m["comment_id"], m["place"].lower()) not in have]
        self.mentions.extend(new)
        return len(new)

    def prune(self, now: float | None = None) -> None:
        cutoff = (now or time.time()) - RETENTION_DAYS * 86400
        self.mentions = [m for m in self.mentions if m["created_utc"] >= cutoff]

    def save(self) -> None:
        _write(self.root / "threads.json", self.threads)
        _write(self.root / "names.json", self.names)
        self.root.mkdir(parents=True, exist_ok=True)
        ordered = sorted(self.mentions, key=lambda m: (m["created_utc"], m["comment_id"], m["place"]))
        (self.root / "mentions.jsonl").write_text(
            "".join(json.dumps(m, ensure_ascii=False, sort_keys=True) + "\n" for m in ordered))


class SharedStore:
    """Data shared by all cities: dish families and map locations."""

    def __init__(self, root: Path):
        self.root = root
        self.dishes: dict = _read(root / "dishes.json", {})
        self.geocode: dict = _read(root / "geocode.json", {})

    def save(self) -> None:
        _write(self.root / "dishes.json", self.dishes)
        _write(self.root / "geocode.json", self.geocode)
