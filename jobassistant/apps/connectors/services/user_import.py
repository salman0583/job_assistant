"""
Fully compliant way to bring in listings from platforms that don't offer a
free/scrapeable API (LinkedIn, Naukri, Indeed, Foundit, Glassdoor, etc.):
the user exports their own search results/saved jobs and imports the file here.
No authentication bypass, no scraping, no ToS violation — the user already has
legitimate access to this data.

Supports: .csv, .json, .xml
Expected (flexible) columns/keys per row: title, company, location, url/link,
description, salary_min, salary_max, posted_at, remote (true/false), skills
(comma-separated or list).
"""
import csv
import io
import json
import xml.etree.ElementTree as ET

from dateutil import parser as date_parser

from apps.connectors.base import BaseJobConnector, NormalizedJob
from apps.jobs.models import JobSource


class UserImportConnector(BaseJobConnector):
    """
    Not part of the scheduled sweep (CONNECTOR_REGISTRY) — it's invoked on demand
    from the import API endpoint when a user uploads a file. Reuses the same
    save()/validate() pipeline as every scheduled connector so dedup, skill
    normalization, and dashboard display all behave identically.
    """

    slug = "user_import"
    display_name = "User Imported Data"
    source_type = JobSource.SourceType.USER_IMPORT
    required_config = []

    def fetch_jobs(self) -> list[dict]:
        # Not used in the on-demand flow — see import_file() below.
        return []

    def normalize(self, raw_job: dict) -> NormalizedJob:
        posted_at = None
        if raw_job.get("posted_at"):
            try:
                posted_at = date_parser.parse(str(raw_job["posted_at"]))
            except (ValueError, TypeError):
                posted_at = None

        skills = raw_job.get("skills", [])
        if isinstance(skills, str):
            skills = [s.strip() for s in skills.split(",") if s.strip()]

        is_remote = str(raw_job.get("remote", "")).strip().lower() in ("true", "1", "yes", "remote")

        return NormalizedJob(
            title=raw_job.get("title", "").strip(),
            description=raw_job.get("description", "") or "",
            source_url=raw_job.get("url", raw_job.get("link", "")) or "",
            external_id=raw_job.get("id", "") or raw_job.get("job_id", ""),
            company_name=raw_job.get("company", "") or raw_job.get("company_name", ""),
            city=raw_job.get("location", "") or raw_job.get("city", ""),
            country=raw_job.get("country", ""),
            is_remote=is_remote,
            work_mode="remote" if is_remote else "onsite",
            skills=skills,
            salary_min=self._safe_float(raw_job.get("salary_min")),
            salary_max=self._safe_float(raw_job.get("salary_max")),
            posted_at=posted_at,
            raw_payload={k: v for k, v in raw_job.items() if isinstance(v, (str, int, float, bool))},
        )

    @staticmethod
    def _safe_float(value):
        try:
            return float(value) if value not in (None, "") else None
        except (TypeError, ValueError):
            return None

    # ------------------------------------------------------------------
    # On-demand entry points used by the import API view
    # ------------------------------------------------------------------
    def import_file(self, file_bytes: bytes, file_format: str) -> dict:
        """Parses the uploaded file and saves every valid row. Never raises."""
        try:
            rows = self._parse(file_bytes, file_format)
        except Exception as exc:  # noqa: BLE001
            return {"error": f"Could not parse file: {exc}", "imported": 0, "skipped": 0}

        imported, skipped = 0, 0
        for row in rows:
            try:
                normalized = self.normalize(row)
                if not self.validate(normalized):
                    skipped += 1
                    continue
                self.save(normalized)
                imported += 1
            except Exception:  # noqa: BLE001
                skipped += 1
        return {"error": None, "imported": imported, "skipped": skipped, "total_rows": len(rows)}

    def _parse(self, file_bytes: bytes, file_format: str) -> list[dict]:
        file_format = file_format.lower().lstrip(".")
        if file_format == "csv":
            text = file_bytes.decode("utf-8-sig")
            return list(csv.DictReader(io.StringIO(text)))
        if file_format == "json":
            data = json.loads(file_bytes.decode("utf-8"))
            return data if isinstance(data, list) else data.get("jobs", [data])
        if file_format == "xml":
            root = ET.fromstring(file_bytes)
            rows = []
            # Accepts <jobs><job>...</job></jobs> or any repeated child element.
            children = list(root) if root.tag.lower() in ("jobs", "root") else [root]
            for child in children:
                rows.append({el.tag: (el.text or "").strip() for el in child})
            return rows
        raise ValueError(f"Unsupported format: {file_format}")
