"""Reddit .json API topic source (hot/rising/trending)."""

import math
import requests

from .base import TopicCandidate, TopicSource


DEFAULT_SUBREDDITS = [
    "technology", "worldnews", "news", "science", "Futurology",
    "todayilearned", "UpliftingNews", "space", "gadgets", "ArtificialIntelligence",
]


class RedditSource(TopicSource):
    name = "reddit"

    def __init__(self, config: dict = None):
        config = config or {}
        self.subreddits = config.get("subreddits", DEFAULT_SUBREDDITS)
        self.sort = config.get("sort", "hot")  # hot, rising, new, top
        self.use_rising = config.get("use_rising", True)  # mix trending rising posts

    def fetch_topics(self, limit: int = 10) -> list[TopicCandidate]:
        topics = []
        per_sub = max(2, limit // min(len(self.subreddits), 5))

        for sub in self.subreddits[:8]:
            try:
                topics.extend(self._fetch_subreddit(sub, per_sub))
            except Exception:
                continue

        # Also fetch rising for trending mix (higher recency)
        if self.use_rising and self.sort != "rising":
            for sub in self.subreddits[:4]:  # subset for rising
                try:
                    topics.extend(self._fetch_subreddit(sub, per_sub, sort_override="rising"))
                except Exception:
                    continue

        return topics[:limit * 2]

    def _fetch_subreddit(self, subreddit: str, limit: int, sort_override: str = None) -> list[TopicCandidate]:
        sort = sort_override or self.sort
        url = f"https://www.reddit.com/r/{subreddit}/{sort}.json"
        headers = {"User-Agent": "yt-shorts-pipeline/2.0"}
        r = requests.get(url, headers=headers, params={"limit": limit + 5}, timeout=12)
        r.raise_for_status()
        data = r.json()

        topics = []
        for post in data.get("data", {}).get("children", []):
            d = post.get("data", {})
            if d.get("stickied") or d.get("over_18"):
                continue
            title = d.get("title", "").strip()
            if not title or len(title) < 10:
                continue

            score = d.get("score", 0)
            num_comments = d.get("num_comments", 0)
            # Boost: rising/new = more trending; comments = engagement
            engagement = score + (num_comments * 2)
            normalized = min(1.0, math.log10(max(engagement, 1)) / 4)
            if sort == "rising":
                normalized = min(1.0, normalized + 0.2)

            topics.append(TopicCandidate(
                title=title,
                source=f"reddit/r/{subreddit}" + ("/rising" if sort == "rising" else ""),
                trending_score=normalized,
                summary=d.get("selftext", "")[:200],
                url=f"https://reddit.com{d.get('permalink', '')}",
                metadata={"score": score, "num_comments": num_comments},
            ))

        return topics
