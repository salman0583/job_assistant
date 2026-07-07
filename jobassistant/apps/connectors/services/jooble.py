import os

import requests
from dateutil import parser as date_parser

from apps.connectors.base import BaseJobConnector, ConnectorAvailabilityError, NormalizedJob
from apps.jobs.models import JobSource

API_URL_TEMPLATE = "https://jooble.org/api/{key}"


class JoobleConnector(BaseJobConnector):
    """
    Jooble offers a free API tier (registration required, no cost).
    Auto-skips cleanly if JOOBLE_API_KEY is not set — never blocks the sweep.
    """

    slug = "jooble"
    display_name = "Jooble"
    source_type = JobSource.SourceType.OFFICIAL_API
    required_config = ["JOOBLE_API_KEY"]
    default_keywords = "software developer"

    def check_availability(self) -> bool:
        super().check_availability()
        try:
            resp = requests.post(
                API_URL_TEMPLATE.format(key=os.environ.get("JOOBLE_API_KEY", "")),
                json={"keywords": self.default_keywords, "page": "1"},
                timeout=self.request_timeout_seconds,
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise ConnectorAvailabilityError(f"Jooble unreachable or key invalid: {exc}") from exc
        return True

    def fetch_jobs(self) -> list[dict]:
        resp = requests.post(
            API_URL_TEMPLATE.format(key=os.environ.get("JOOBLE_API_KEY", "")),
            json={"keywords": self.default_keywords, "page": "1"},
            timeout=self.request_timeout_seconds,
        )
        resp.raise_for_status()
        return resp.json().get("jobs", [])

    def normalize(self, raw_job: dict) -> NormalizedJob:
        posted_at = None
        if raw_job.get("updated"):
            try:
                posted_at = date_parser.parse(raw_job["updated"])
            except (ValueError, TypeError):
                posted_at = None

        return NormalizedJob(
            title=raw_job.get("title", ""),
            description=raw_job.get("snippet", ""),
            source_url=raw_job.get("link", ""),
            external_id=raw_job.get("id", ""),
            company_name=raw_job.get("company", ""),
            city=raw_job.get("location", ""),
            salary_currency="USD",
            posted_at=posted_at,
            raw_payload=raw_job,
        )
