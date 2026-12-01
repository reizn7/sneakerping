"""Read top r/SneakersIndia and r/SneakerheadsIndia threads through Reddit's official API (read-only).

Setup (once, about 5 minutes):
  1. Logged into Reddit, open https://www.reddit.com/prefs/apps → "create another app" → type "script",
     redirect uri http://localhost:8080. Copy the client id (under the app name) and the secret.
  2. Add to .env:  REDDIT_CLIENT_ID=...  REDDIT_CLIENT_SECRET=...
Run:
  uv run --group research python scripts/reddit_voc.py            # defaults below
  uv run --group research python scripts/reddit_voc.py --per-query 5 --comments 10

Writes one markdown file per thread to docs/voc-raw/reddit/ plus index.csv. Read-only: app-only
OAuth, no posting or voting. PRAW respects Reddit's rate limits.
"""

from __future__ import annotations

import argparse
import csv
import os
import re
from datetime import UTC, datetime
from pathlib import Path

import praw
from praw.models import Submission

SUBREDDITS = ["SneakersIndia", "SneakerheadsIndia"]
QUERIES = [
    "size", "UK 10", "UK 11", "UK 6", "restock", "EORS", "Myntra sale", "Nykaa", "Ajio",
    "fake", "legit check", "not delivered", "refund",
    "Dawntown", "Hypefly", "Mainstreet", "Crepdog", "Culture Circle", "Superkicks", "VegNonVeg",
    "where to buy", "price drop",
]
OUT = Path("docs/voc-raw/reddit")


def load_env(path: Path = Path(".env")) -> None:
    if path.exists():
        for line in path.read_text().splitlines():
            m = re.match(r"\s*([A-Z_]+)\s*=\s*(.*)\s*$", line)
            if m and m.group(1) not in os.environ:
                os.environ[m.group(1)] = m.group(2)


def thread_markdown(s: Submission, n_comments: int) -> str:
    created = datetime.fromtimestamp(s.created_utc, UTC).date().isoformat()
    lines = [f"# {s.title}", "",
             f"r/{s.subreddit.display_name} · {created} · score {s.score} · {s.num_comments} comments",
             f"https://www.reddit.com{s.permalink}", ""]
    if s.selftext:
        lines += [s.selftext.strip(), ""]
    s.comment_sort = "top"
    s.comments.replace_more(limit=0)
    lines.append("## Top comments")
    for c in list(s.comments)[:n_comments]:
        body = c.body.strip().replace("\n", "\n  ")
        lines.append(f"- ({c.score}) {body}")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-query", type=int, default=4, help="top threads per query per subreddit")
    ap.add_argument("--comments", type=int, default=15)
    ap.add_argument("--time", default="year", choices=["month", "year", "all"])
    args = ap.parse_args()

    load_env()
    reddit = praw.Reddit(
        client_id=os.environ["REDDIT_CLIENT_ID"],
        client_secret=os.environ["REDDIT_CLIENT_SECRET"],
        user_agent="script:sneakerping-voc:v0.1 (read-only research)",
    )
    reddit.read_only = True

    OUT.mkdir(parents=True, exist_ok=True)
    seen: dict[str, tuple[Submission, str]] = {}
    for sub in SUBREDDITS:
        for q in QUERIES:
            for s in reddit.subreddit(sub).search(q, sort="top", time_filter=args.time,
                                                   limit=args.per_query):
                seen.setdefault(s.id, (s, q))
        print(f"r/{sub}: {len(seen)} unique threads so far")

    with (OUT / "index.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "subreddit", "date", "score", "comments", "query", "title", "url"])
        for sid, (s, q) in seen.items():
            (OUT / f"{sid}.md").write_text(thread_markdown(s, args.comments), encoding="utf-8")
            w.writerow([sid, s.subreddit.display_name,
                        datetime.fromtimestamp(s.created_utc, UTC).date().isoformat(),
                        s.score, s.num_comments, q, s.title, f"https://www.reddit.com{s.permalink}"])
    print(f"wrote {len(seen)} threads to {OUT}/")


if __name__ == "__main__":
    main()
