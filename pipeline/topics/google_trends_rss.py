"""Google Trends RSS — real-time trending search queries (no pytrends required)."""

import xml.etree.ElementTree as ET

import requests

from .base import TopicCandidate, TopicSource

# Traffic string to score: "500+" -> 0.6, "1000+" -> 0.8, "2000+" -> 0.95
TRAFFIC_SCORE = {
    "500+": 0.6,
    "1000+": 0.8,
    "2000+": 0.95,
    "5000+": 0.98,
    "10000+": 1.0,
}


class GoogleTrendsRSSSource(TopicSource):
    """Fetches trending searches from Google Trends RSS (no API key needed)."""

    name = "google_trends_rss"

    def __init__(self, config: dict = None):
        config = config or {}
        self.geo = config.get("geo", "US")
        self._url = f"https://trends.google.com/trending/rss?geo={self.geo}"

    @property
    def is_available(self) -> bool:
        return True

    def fetch_topics(self, limit: int = 10) -> list[TopicCandidate]:
        topics = []
        try:
            r = requests.get(
                self._url,
                headers={"User-Agent": "yt-shorts-pipeline/2.0"},
                timeout=15,
            )
            r.raise_for_status()
            root = ET.fromstring(r.content)
        except Exception:
            return []

        ns = {"ht": "https://trends.google.com/trending/rss"}
        channel = root.find("channel")
        if channel is None:
            return []

        for item in channel.findall("item")[:limit * 2]:
            title_el = item.find("title")
            title = (title_el.text or "").strip() if title_el is not None else ""
            if not title or len(title) < 3:
                continue

            # Parse traffic for score
            traffic_el = item.find("ht:approx_traffic", ns)
            traffic = (traffic_el.text or "").strip() if traffic_el is not None else ""
            score = TRAFFIC_SCORE.get(traffic, 0.7)

            # Prefer first news_item title (more descriptive for Shorts)
            news_item = item.find("ht:news_item", ns)
            if news_item is not None:
                news_title_el = news_item.find("ht:news_item_title", ns)
                news_url_el = news_item.find("ht:news_item_url", ns)
                if news_title_el is not None and (news_title_el.text or "").strip():
                    display_title = (news_title_el.text or "").strip()
                    if len(display_title) >= 15:
                        title = display_title
                url = (news_url_el.text or "").strip() if news_url_el is not None else ""
            else:
                url = ""

            # Skip very short or generic titles
            if len(title) < 10:
                continue

            topics.append(TopicCandidate(
                title=title,
                source=f"google_trends_rss/{self.geo}",
                trending_score=score,
                summary="",
                url=url or f"https://trends.google.com/trending/rss?geo={self.geo}",
            ))

        return topics[:limit]
