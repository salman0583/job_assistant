import os

import requests
from bs4 import BeautifulSoup
from datetime import datetime, timezone as dt_timezone

from apps.connectors.base import BaseJobConnector, ConnectorAvailabilityError, NormalizedJob
from apps.jobs.models import JobSource

API_TEMPLATE = "https://api.lever.co/v0/postings/{company}?mode=json"


class LeverConnector(BaseJobConnector):
    """
    Lever's public postings API — the same official, free, unauthenticated
    endpoint Lever-hosted career pages use to render their own listings.
    Configure via LEVER_COMPANY_SLUGS (comma-separated, e.g. "netflix,spotify").
    """

    slug = "lever"
    display_name = "Lever Job Boards"
    source_type = JobSource.SourceType.CAREER_PAGE
    required_config = []

    def _company_slugs(self) -> list[str]:
        raw = os.environ.get("LEVER_COMPANY_SLUGS", "")
        return [c.strip() for c in raw.split(",") if c.strip()]

    def check_availability(self) -> bool:
        super().check_availability()
        if not self._company_slugs():
            raise ConnectorAvailabilityError("No LEVER_COMPANY_SLUGS configured")
        return True

    def fetch_jobs(self) -> list[dict]:
        all_jobs = []
        for company in self._company_slugs():
            try:
                resp = requests.get(API_TEMPLATE.format(company=company), timeout=self.request_timeout_seconds)
                resp.raise_for_status()
                for job in resp.json():
                    job["_company_slug"] = company
                    all_jobs.append(job)
            except requests.RequestException:
                continue
        return all_jobs

    def normalize(self, raw_job: dict) -> NormalizedJob:
        categories = raw_job.get("categories", {}) or {}
        location_name = categories.get("location", "") or ""
        is_remote = "remote" in location_name.lower()
        description_html = raw_job.get("descriptionHtml", raw_job.get("description", ""))
        description = BeautifulSoup(description_html, "html.parser").get_text(separator="\n").strip()

        posted_at = None
        created_at_ms = raw_job.get("createdAt")
        if created_at_ms:
            try:
                posted_at = datetime.fromtimestamp(int(created_at_ms) / 1000, tz=dt_timezone.utc)
            except (ValueError, TypeError):
                posted_at = None

        return NormalizedJob(
            title=raw_job.get("text", ""),
            description=description,
            source_url=raw_job.get("hostedUrl", ""),
            external_id=raw_job.get("id", ""),
            company_name=raw_job.get("_company_slug", "").replace("-", " ").title(),
            city=location_name if not is_remote else "",
            is_remote=is_remote,
            work_mode="remote" if is_remote else "onsite",
            skills=[categories.get("team", "")] if categories.get("team") else [],
            posted_at=posted_at,
            raw_payload={k: v for k, v in raw_job.items() if isinstance(v, (str, int, float, bool))},
        )
