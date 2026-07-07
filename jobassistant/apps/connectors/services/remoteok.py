from datetime import datetime, timezone as dt_timezone

import requests

from apps.connectors.base import BaseJobConnector, ConnectorAvailabilityError, NormalizedJob
from apps.jobs.models import JobSource

API_URL = "https://remoteok.com/api"
HEADERS = {"User-Agent": "JobSearchAssistant/1.0 (self-hosted; +https://example.com)"}


class RemoteOKConnector(BaseJobConnector):
    """RemoteOK: free public JSON feed. First array element is metadata, not a job."""

    slug = "remoteok"
    display_name = "Remote OK"
    source_type = JobSource.SourceType.FREE_API
    required_config = []

    def check_availability(self) -> bool:
        super().check_availability()
        try:
            resp = requests.get(API_URL, headers=HEADERS, timeout=self.request_timeout_seconds)
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise ConnectorAvailabilityError(f"RemoteOK unreachable: {exc}") from exc
        return True

    def fetch_jobs(self) -> list[dict]:
        resp = requests.get(API_URL, headers=HEADERS, timeout=self.request_timeout_seconds)
        resp.raise_for_status()
        data = resp.json()
        return [row for row in data if isinstance(row, dict) and row.get("id")]

    def normalize(self, raw_job: dict) -> NormalizedJob:
        posted_at = None
        if raw_job.get("epoch"):
            try:
                posted_at = datetime.fromtimestamp(int(raw_job["epoch"]), tz=dt_timezone.utc)
            except (ValueError, TypeError):
                posted_at = None

        salary_min = raw_job.get("salary_min")
        salary_max = raw_job.get("salary_max")
        return NormalizedJob(
            title=raw_job.get("position", raw_job.get("title", "")),
            description=raw_job.get("description", ""),
            source_url=raw_job.get("url", f"https://remoteok.com/remote-jobs/{raw_job.get('id', '')}"),
            external_id=str(raw_job.get("id", "")),
            company_name=raw_job.get("company", ""),
            is_remote=True,
            work_mode="remote",
            skills=raw_job.get("tags", []) or [],
            salary_min=float(salary_min) if salary_min else None,
            salary_max=float(salary_max) if salary_max else None,
            posted_at=posted_at,
            raw_payload=raw_job,
        )
