import os

import feedparser
from dateutil import parser as date_parser

from apps.connectors.base import BaseJobConnector, ConnectorAvailabilityError, NormalizedJob
from apps.jobs.models import JobSource


class RSSConnector(BaseJobConnector):
    """
    Generic, compliant connector for any source that publishes an RSS/Atom feed
    (government portals, many company career pages, niche job boards).

    Configure one or more feed URLs via the RSS_FEED_URLS env var
    (comma-separated). This is how new RSS-based sources are added without
    writing any code — fully data-driven, per the extensibility requirement.
    """

    slug = "rss_feeds"
    display_name = "RSS Job Feeds"
    source_type = JobSource.SourceType.RSS
    required_config = []  # optional: if RSS_FEED_URLS is empty, this connector just yields no jobs

    def _feed_urls(self) -> list[str]:
        raw = os.environ.get("RSS_FEED_URLS", "")
        return [u.strip() for u in raw.split(",") if u.strip()]

    def check_availability(self) -> bool:
        super().check_availability()
        if not self._feed_urls():
            # Not an error — this connector is simply unconfigured. Skip quietly.
            raise ConnectorAvailabilityError("No RSS_FEED_URLS configured")
        return True

    def fetch_jobs(self) -> list[dict]:
        entries = []
        for feed_url in self._feed_urls():
            parsed = feedparser.parse(feed_url)
            for entry in parsed.entries:
                entry_dict = dict(entry)
                entry_dict["_feed_url"] = feed_url
                entries.append(entry_dict)
        return entries

    def normalize(self, raw_job: dict) -> NormalizedJob:
        posted_at = None
        if raw_job.get("published"):
            try:
                posted_at = date_parser.parse(raw_job["published"])
            except (ValueError, TypeError):
                posted_at = None

        return NormalizedJob(
            title=raw_job.get("title", ""),
            description=raw_job.get("summary", ""),
            source_url=raw_job.get("link", ""),
            external_id=raw_job.get("id", raw_job.get("link", "")),
            company_name=raw_job.get("author", ""),
            posted_at=posted_at,
            raw_payload={k: v for k, v in raw_job.items() if isinstance(v, (str, int, float, bool))},
        )
