from datetime import datetime, timezone as dt_timezone

import requests

from apps.connectors.base import BaseJobConnector, ConnectorAvailabilityError, NormalizedJob
from apps.jobs.models import JobSource

API_URL = "https://www.arbeitnow.com/api/job-board-api"


class ArbeitnowConnector(BaseJobConnector):
    """Arbeitnow: free, public, paginated job board API. No key required."""

    slug = "arbeitnow"
    display_name = "Arbeitnow"
    source_type = JobSource.SourceType.FREE_API
    required_config = []

    def check_availability(self) -> bool:
        super().check_availability()
        try:
            resp = requests.get(API_URL, timeout=self.request_timeout_seconds)
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise ConnectorAvailabilityError(f"Arbeitnow unreachable: {exc}") from exc
        return True

    def fetch_jobs(self) -> list[dict]:
        resp = requests.get(API_URL, timeout=self.request_timeout_seconds)
        resp.raise_for_status()
        return resp.json().get("data", [])

    def normalize(self, raw_job: dict) -> NormalizedJob:
        posted_at = None
        if raw_job.get("created_at"):
            try:
                posted_at = datetime.fromtimestamp(int(raw_job["created_at"]), tz=dt_timezone.utc)
            except (ValueError, TypeError):
                posted_at = None

        is_remote = bool(raw_job.get("remote"))
        locations = raw_job.get("location", "") or ""
        return NormalizedJob(
            title=raw_job.get("title", ""),
            description=raw_job.get("description", ""),
            source_url=raw_job.get("url", ""),
            external_id=raw_job.get("slug", ""),
            company_name=raw_job.get("company_name", ""),
            city=locations if not is_remote else "",
            country="" if is_remote else "Unknown",
            is_remote=is_remote,
            work_mode="remote" if is_remote else "onsite",
            skills=raw_job.get("tags", []) or [],
            posted_at=posted_at,
            raw_payload=raw_job,
        )
