"""RSS/Atom feed topic source — latest news and trends."""

from .base import TopicCandidate, TopicSource


DEFAULT_FEEDS = [
    "https://hnrss.org/frontpage",
    "https://feeds.bbci.co.uk/news/world/rss.xml",
    "https://feeds.reuters.com/reuters/topNews",
    "https://techcrunch.com/feed/",
    "https://www.theverge.com/rss/index.xml",
    "https://feeds.arstechnica.com/arstechnica/index",
    "https://www.wired.com/feed/rss",
    "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en",
    "https://www.cbsnews.com/latest/rss/main",
    "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml",
    "https://www.pbs.org/newshour/feeds/rss/headlines",
]


class RSSSource(TopicSource):
    name = "rss"

    def __init__(self, config: dict = None):
        config = config or {}
        self.feeds = config.get("feeds", DEFAULT_FEEDS)

    @property
    def is_available(self) -> bool:
        try:
            import feedparser  # noqa: F401
            return True
        except ImportError:
            return False

    def fetch_topics(self, limit: int = 10) -> list[TopicCandidate]:
        import feedparser

        topics = []
        per_feed = max(2, limit // min(len(self.feeds), 4))

        for feed_url in self.feeds[:8]:
            try:
                feed = feedparser.parse(feed_url, request_headers={"User-Agent": "yt-shorts-pipeline/2.0"})
                feed_name = feed.feed.get("title", feed_url)[:25]
                for i, entry in enumerate(feed.entries[:per_feed]):
                    title = (entry.get("title") or "").strip()
                    if not title or len(title) < 15:
                        continue
                    # Recency boost: earlier entries = more recent = higher score
                    recency = max(0.4, 0.9 - (i * 0.1))
                    topics.append(TopicCandidate(
                        title=title,
                        source=f"rss/{feed_name}",
                        trending_score=recency,
                        summary=(entry.get("summary") or entry.get("description") or "")[:200],
                        url=entry.get("link", ""),
                    ))
            except Exception:
                continue

        return topics[:limit * 2]
