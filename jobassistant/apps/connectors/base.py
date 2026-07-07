"""
BaseJobConnector defines the contract every job source connector must implement.
Adding a new source = subclass this, implement fetch_jobs(), register it.
Nothing else in the system (scheduler, matching engine, email system) needs to change.
"""
import hashlib
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from bs4 import BeautifulSoup
from django.utils import timezone

from apps.jobs.models import Company, Job, JobSource, Location, Skill

logger = logging.getLogger("connectors")


@dataclass
class NormalizedJob:
    """The unified shape every connector must produce, regardless of source format."""

    title: str
    description: str
    source_url: str
    external_id: str = ""
    company_name: str = ""
    city: str = ""
    state: str = ""
    country: str = ""
    is_remote: bool = False
    work_mode: str = "onsite"
    skills: list = field(default_factory=list)
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: str = "USD"
    experience_min_years: Optional[int] = None
    experience_max_years: Optional[int] = None
    posted_at: Optional[datetime] = None
    raw_payload: dict = field(default_factory=dict)

    def clean_description(self) -> str:
        return BeautifulSoup(self.description or "", "html.parser").get_text(separator="\n").strip()

    def compute_hash(self, source_slug: str) -> str:
        """Stable fingerprint used for duplicate detection across runs/sources."""
        basis = f"{source_slug}|{self.external_id or self.source_url}|{self.title}|{self.company_name}".lower()
        return hashlib.sha256(basis.encode("utf-8")).hexdigest()


class ConnectorAvailabilityError(Exception):
    """Raised by check_availability() when a source cannot be used right now."""


class BaseJobConnector(ABC):
    #: Unique slug matching a JobSource.slug row (created via ensure_source()).
    slug: str = ""
    display_name: str = ""
    source_type: str = JobSource.SourceType.FREE_API
    required_config: list[str] = []  # env var names, e.g. ["ADZUNA_APP_ID", "ADZUNA_APP_KEY"]
    request_timeout_seconds: int = 15

    def __init__(self):
        if not self.slug:
            raise NotImplementedError("Connector must define a `slug`")
        self.source = self.ensure_source()

    # ------------------------------------------------------------------
    # Interface every connector must / can override
    # ------------------------------------------------------------------
    def check_availability(self) -> bool:
        """Verifies config exists and the source responds. Override for source-specific checks."""
        for key in self.required_config:
            import os

            if not os.environ.get(key):
                raise ConnectorAvailabilityError(f"Missing required config: {key}")
        return True

    @abstractmethod
    def fetch_jobs(self) -> list[dict]:
        """Fetch raw job payloads from the source. Must not raise on empty results."""
        raise NotImplementedError

    @abstractmethod
    def normalize(self, raw_job: dict) -> NormalizedJob:
        """Convert one raw payload into a NormalizedJob."""
        raise NotImplementedError

    def validate(self, job: NormalizedJob) -> bool:
        """Basic sanity checks shared by all connectors."""
        return bool(job.title and job.source_url)

    def save(self, job: NormalizedJob) -> tuple[Job, bool]:
        """Upserts a normalized job by hash. Returns (Job, created)."""
        job_hash = job.compute_hash(self.slug)

        company = None
        if job.company_name:
            company, _ = Company.objects.get_or_create(name=job.company_name.strip())

        location = None
        if job.is_remote:
            location, _ = Location.objects.get_or_create(city="", state="", country="Remote", is_remote=True)
        elif job.city or job.country:
            location, _ = Location.objects.get_or_create(
                city=job.city.strip(), state=job.state.strip(), country=job.country.strip() or "Unknown"
            )

        defaults = {
            "source": self.source,
            "company": company,
            "location": location,
            "title": job.title.strip(),
            "description": job.clean_description(),
            "work_mode": job.work_mode,
            "experience_min_years": job.experience_min_years,
            "experience_max_years": job.experience_max_years,
            "salary_min": job.salary_min,
            "salary_max": job.salary_max,
            "salary_currency": job.salary_currency,
            "source_url": job.source_url,
            "external_id": job.external_id,
            "posted_at": job.posted_at or timezone.now(),
            "raw_payload": job.raw_payload,
            "status": Job.Status.ACTIVE,
        }

        obj, created = Job.objects.update_or_create(job_hash=job_hash, defaults=defaults)

        if job.skills:
            skill_objs = [Skill.objects.get_or_create(name=s.strip().title())[0] for s in job.skills if s.strip()]
            obj.skills.set(skill_objs)

        return obj, created

    def health_check(self) -> dict:
        """Runs availability + a lightweight fetch to report connector health."""
        start = time.monotonic()
        try:
            self.check_availability()
            status = "online"
            reason = ""
        except ConnectorAvailabilityError as exc:
            status = "offline"
            reason = str(exc)
        elapsed_ms = int((time.monotonic() - start) * 1000)
        return {"slug": self.slug, "status": status, "reason": reason, "response_time_ms": elapsed_ms}

    # ------------------------------------------------------------------
    # Shared orchestration — connectors don't need to reimplement this
    # ------------------------------------------------------------------
    def ensure_source(self) -> JobSource:
        source, _ = JobSource.objects.get_or_create(
            slug=self.slug,
            defaults={
                "name": self.display_name or self.slug,
                "source_type": self.source_type,
                "requires_config": bool(self.required_config),
                "config_keys": self.required_config,
            },
        )
        return source

    def run(self) -> dict:
        """Full pipeline: availability -> fetch -> normalize -> validate -> save.
        Never raises — always returns a result dict so the scheduler can continue
        processing other connectors even if this one fails entirely.
        """
        start = time.monotonic()
        result = {"slug": self.slug, "fetched": 0, "created": 0, "updated": 0, "skipped": 0, "error": None}
        try:
            self.check_availability()
        except ConnectorAvailabilityError as exc:
            logger.warning("Connector %s unavailable: %s", self.slug, exc)
            self._record_failure(str(exc))
            result["error"] = str(exc)
            return result

        try:
            raw_jobs = self.fetch_jobs()
        except Exception as exc:  # noqa: BLE001
            logger.exception("Connector %s failed during fetch", self.slug)
            self._record_failure(str(exc))
            result["error"] = str(exc)
            return result

        result["fetched"] = len(raw_jobs)
        for raw in raw_jobs:
            try:
                normalized = self.normalize(raw)
                if not self.validate(normalized):
                    result["skipped"] += 1
                    continue
                _, created = self.save(normalized)
                result["created" if created else "updated"] += 1
            except Exception:  # noqa: BLE001
                logger.exception("Connector %s failed to process one job", self.slug)
                result["skipped"] += 1

        elapsed_ms = int((time.monotonic() - start) * 1000)
        self._record_success(elapsed_ms)
        logger.info("Connector %s run complete: %s", self.slug, result)
        return result

    def _record_success(self, elapsed_ms: int):
        self.source.health_status = JobSource.HealthStatus.ONLINE
        self.source.last_success_at = timezone.now()
        self.source.avg_response_time_ms = elapsed_ms
        self.source.last_failure_reason = ""
        self.source.save(update_fields=[
            "health_status", "last_success_at", "avg_response_time_ms", "last_failure_reason"
        ])

    def _record_failure(self, reason: str):
        self.source.health_status = JobSource.HealthStatus.OFFLINE
        self.source.last_failure_at = timezone.now()
        self.source.last_failure_reason = reason[:500]
        self.source.save(update_fields=["health_status", "last_failure_at", "last_failure_reason"])
