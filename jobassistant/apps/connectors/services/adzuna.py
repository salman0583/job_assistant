import os

import requests
from dateutil import parser as date_parser

from apps.connectors.base import BaseJobConnector, ConnectorAvailabilityError, NormalizedJob
from apps.jobs.models import JobSource

API_URL_TEMPLATE = "https://api.adzuna.com/v1/api/jobs/{country}/search/1"


class AdzunaConnector(BaseJobConnector):
    """
    Adzuna offers a free developer tier (registration required, no cost).
    If ADZUNA_APP_ID / ADZUNA_APP_KEY are not set, this connector reports
    itself unavailable and the scheduler skips it — it never blocks the run.
    """

    slug = "adzuna"
    display_name = "Adzuna"
    source_type = JobSource.SourceType.OFFICIAL_API
    required_config = ["ADZUNA_APP_ID", "ADZUNA_APP_KEY"]
    default_country = "us"

    def check_availability(self) -> bool:
        super().check_availability()  # raises if env vars are missing
        try:
            resp = requests.get(
                API_URL_TEMPLATE.format(country=self.default_country),
                params=self._auth_params() | {"results_per_page": 1},
                timeout=self.request_timeout_seconds,
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise ConnectorAvailabilityError(f"Adzuna unreachable or credentials invalid: {exc}") from exc
        return True

    def _auth_params(self) -> dict:
        return {
            "app_id": os.environ.get("ADZUNA_APP_ID", ""),
            "app_key": os.environ.get("ADZUNA_APP_KEY", ""),
            "content-type": "application/json",
        }

    def fetch_jobs(self) -> list[dict]:
        resp = requests.get(
            API_URL_TEMPLATE.format(country=self.default_country),
            params=self._auth_params() | {"results_per_page": 50},
            timeout=self.request_timeout_seconds,
        )
        resp.raise_for_status()
        return resp.json().get("results", [])

    def normalize(self, raw_job: dict) -> NormalizedJob:
        posted_at = None
        if raw_job.get("created"):
            try:
                posted_at = date_parser.parse(raw_job["created"])
            except (ValueError, TypeError):
                posted_at = None

        location = raw_job.get("location", {}) or {}
        area = location.get("area", []) or []
        city = area[-1] if area else ""

        return NormalizedJob(
            title=raw_job.get("title", ""),
            description=raw_job.get("description", ""),
            source_url=raw_job.get("redirect_url", ""),
            external_id=str(raw_job.get("id", "")),
            company_name=(raw_job.get("company", {}) or {}).get("display_name", ""),
            city=city,
            country=self.default_country.upper(),
            salary_min=raw_job.get("salary_min"),
            salary_max=raw_job.get("salary_max"),
            posted_at=posted_at,
            raw_payload=raw_job,
        )
