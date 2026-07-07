import pytest

from apps.connectors.base import BaseJobConnector, ConnectorAvailabilityError, NormalizedJob
from apps.jobs.models import Job, JobSource


class AlwaysFailsConnector(BaseJobConnector):
    slug = "always_fails"
    display_name = "Always Fails"

    def check_availability(self) -> bool:
        raise ConnectorAvailabilityError("simulated outage")

    def fetch_jobs(self):
        return []

    def normalize(self, raw_job):
        raise NotImplementedError


class WorksFineConnector(BaseJobConnector):
    slug = "works_fine"
    display_name = "Works Fine"

    def fetch_jobs(self):
        return [{"title": "Backend Developer", "url": "https://example.com/1"}]

    def normalize(self, raw_job):
        return NormalizedJob(
            title=raw_job["title"],
            description="A great job",
            source_url=raw_job["url"],
            external_id="1",
            company_name="Acme",
        )


@pytest.mark.django_db
class TestConnectorResilience:
    def test_failing_connector_does_not_raise_and_reports_error(self):
        connector = AlwaysFailsConnector()
        result = connector.run()
        assert result["error"] == "simulated outage"
        connector.source.refresh_from_db()
        assert connector.source.health_status == JobSource.HealthStatus.OFFLINE

    def test_working_connector_creates_a_job(self):
        connector = WorksFineConnector()
        result = connector.run()
        assert result["error"] is None
        assert result["created"] == 1
        assert Job.objects.filter(title="Backend Developer").exists()

    def test_duplicate_run_updates_instead_of_duplicating(self):
        connector = WorksFineConnector()
        connector.run()
        connector.run()
        assert Job.objects.filter(title="Backend Developer").count() == 1
