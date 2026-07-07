import requests
from dateutil import parser as date_parser

from apps.connectors.base import BaseJobConnector, ConnectorAvailabilityError, NormalizedJob
from apps.jobs.models import JobSource

API_URL = "https://remotive.com/api/remote-jobs"


class RemotiveConnector(BaseJobConnector):
    """Remotive: free, public, no API key required. https://remotive.com/api-documentation"""

    slug = "remotive"
    display_name = "Remotive"
    source_type = JobSource.SourceType.FREE_API
    required_config = []

    def check_availability(self) -> bool:
        super().check_availability()
        try:
            resp = requests.get(API_URL, timeout=self.request_timeout_seconds, params={"limit": 1})
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise ConnectorAvailabilityError(f"Remotive unreachable: {exc}") from exc
        return True

    def fetch_jobs(self) -> list[dict]:
        resp = requests.get(API_URL, timeout=self.request_timeout_seconds, params={"limit": 100})
        resp.raise_for_status()
        return resp.json().get("jobs", [])

    def normalize(self, raw_job: dict) -> NormalizedJob:
        posted_at = None
        if raw_job.get("publication_date"):
            try:
                posted_at = date_parser.parse(raw_job["publication_date"])
            except (ValueError, TypeError):
                posted_at = None

        tags = raw_job.get("tags") or []
        return NormalizedJob(
            title=raw_job.get("title", ""),
            description=raw_job.get("description", ""),
            source_url=raw_job.get("url", ""),
            external_id=str(raw_job.get("id", "")),
            company_name=raw_job.get("company_name", ""),
            is_remote=True,
            work_mode="remote",
            skills=tags,
            salary_currency="USD",
            posted_at=posted_at,
            raw_payload=raw_job,
        )
