import os

import requests
from bs4 import BeautifulSoup
from dateutil import parser as date_parser

from apps.connectors.base import BaseJobConnector, ConnectorAvailabilityError, NormalizedJob
from apps.jobs.models import JobSource

API_TEMPLATE = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"


class GreenhouseConnector(BaseJobConnector):
    """
    Greenhouse Job Board API: a free, public, unauthenticated JSON API that
    powers the career pages of thousands of real companies (e.g. Stripe,
    Airbnb, Figma). This is the *official*, compliant way to pull those
    companies' listings — not scraping, since Greenhouse designed this
    endpoint for exactly this purpose.

    Configure which companies to pull via GREENHOUSE_BOARD_TOKENS (comma-
    separated board tokens — the same slug that appears in the company's
    Greenhouse career page URL, e.g. boards.greenhouse.io/<token>).
    """

    slug = "greenhouse"
    display_name = "Greenhouse Job Boards"
    source_type = JobSource.SourceType.CAREER_PAGE
    required_config = []  # optional: unconfigured just means zero boards to pull

    def _board_tokens(self) -> list[str]:
        raw = os.environ.get("GREENHOUSE_BOARD_TOKENS", "")
        return [t.strip() for t in raw.split(",") if t.strip()]

    def check_availability(self) -> bool:
        super().check_availability()
        if not self._board_tokens():
            raise ConnectorAvailabilityError("No GREENHOUSE_BOARD_TOKENS configured")
        return True

    def fetch_jobs(self) -> list[dict]:
        all_jobs = []
        for token in self._board_tokens():
            try:
                resp = requests.get(API_TEMPLATE.format(token=token), timeout=self.request_timeout_seconds)
                resp.raise_for_status()
                for job in resp.json().get("jobs", []):
                    job["_board_token"] = token
                    all_jobs.append(job)
            except requests.RequestException:
                # One bad board token shouldn't blank out the others.
                continue
        return all_jobs

    def normalize(self, raw_job: dict) -> NormalizedJob:
        location_name = (raw_job.get("location") or {}).get("name", "")
        is_remote = "remote" in location_name.lower()
        description_html = raw_job.get("content", "")
        description = BeautifulSoup(description_html, "html.parser").get_text(separator="\n").strip()

        posted_at = None
        if raw_job.get("updated_at"):
            try:
                posted_at = date_parser.parse(raw_job["updated_at"])
            except (ValueError, TypeError):
                posted_at = None

        return NormalizedJob(
            title=raw_job.get("title", ""),
            description=description,
            source_url=raw_job.get("absolute_url", ""),
            external_id=str(raw_job.get("id", "")),
            company_name=raw_job.get("_board_token", "").replace("-", " ").title(),
            city=location_name if not is_remote else "",
            is_remote=is_remote,
            work_mode="remote" if is_remote else "onsite",
            posted_at=posted_at,
            raw_payload={k: v for k, v in raw_job.items() if isinstance(v, (str, int, float, bool))},
        )
