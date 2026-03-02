"""Google Trends topic source via pytrends."""

from .base import TopicCandidate, TopicSource


class GoogleTrendsSource(TopicSource):
    name = "google_trends"

    def __init__(self, config: dict = None):
        config = config or {}
        self.geo = config.get("geo", "IN")

    @property
    def is_available(self) -> bool:
        try:
            from pytrends.request import TrendReq  # noqa: F401
            return True
        except ImportError:
            return False

    def fetch_topics(self, limit: int = 10) -> list[TopicCandidate]:
        from pytrends.request import TrendReq

        pytrends = TrendReq(hl="en-US", tz=330)
        pn = self._geo_to_pn()
        try:
            trending = pytrends.trending_searches(pn=pn)
        except Exception:
            trending = pytrends.trending_searches(pn="united_states")

        topics = []
        for i, row in trending.head(limit).iterrows():
            title = str(row[0]).strip()
            if not title or len(title) < 3:
                continue
            # Top trends get highest score
            score = max(0.3, 1.0 - (i * 0.04))
            topics.append(TopicCandidate(
                title=title,
                source=f"google_trends/{pn}",
                trending_score=score,
            ))
        return topics

    def _geo_to_pn(self) -> str:
        """Convert geo code to pytrends pn parameter."""
        geo_map = {
            "IN": "india",
            "US": "united_states",
            "GB": "united_kingdom",
            "AU": "australia",
            "CA": "canada",
        }
        return geo_map.get(str(self.geo).upper(), "united_states")
