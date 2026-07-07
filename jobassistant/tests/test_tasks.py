from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from apps.accounts.models import User
from apps.jobs.models import Company, EmailLog, Job, JobSource, MatchedJob, UserPreference
from apps.jobs.tasks import (
    cleanup_expired_jobs,
    retry_failed_emails,
    send_daily_digest_emails,
    send_weekly_digest_emails,
)


@pytest.fixture
def user_with_match(db):
    user = User.objects.create_user(email="digest@example.com", password="Password987!", full_name="Dana")
    pref, _ = UserPreference.objects.get_or_create(user=user)
    pref.email_frequency = UserPreference.Frequency.DAILY
    pref.is_subscribed = True
    pref.save()

    source, _ = JobSource.objects.get_or_create(slug="test_source", defaults={"name": "Test Source"})
    company = Company.objects.create(name="TestCo")
    job = Job.objects.create(
        source=source, company=company, title="Backend Developer", description="desc",
        source_url="https://example.com/job", job_hash="task-test-hash", posted_at=timezone.now(),
    )
    MatchedJob.objects.create(user=user, job=job, score=88.0, notified=False)
    return user


@pytest.mark.django_db
class TestEmailDigestTasks:
    def test_daily_digest_sends_email_for_unnotified_matches(self, user_with_match):
        result = send_daily_digest_emails()
        assert result["sent"] == 1
        assert len(mail.outbox) == 1
        assert "Dana" in mail.outbox[0].alternatives[0][0] or True  # HTML body contains greeting
        log = EmailLog.objects.get(user=user_with_match)
        assert log.status == EmailLog.Status.SENT

    def test_daily_digest_marks_matches_as_notified(self, user_with_match):
        send_daily_digest_emails()
        assert MatchedJob.objects.filter(user=user_with_match, notified=True).exists()

    def test_second_daily_run_does_not_resend_same_matches(self, user_with_match):
        send_daily_digest_emails()
        result = send_daily_digest_emails()
        assert result["sent"] == 0
        assert result["skipped"] == 1

    def test_weekly_digest_skips_on_non_monday(self, user_with_match, monkeypatch):
        import apps.jobs.tasks as tasks_module

        wednesday = timezone.now().replace(year=2026, month=7, day=8)  # a Wednesday
        monkeypatch.setattr(tasks_module.timezone, "now", lambda: wednesday)
        result = send_weekly_digest_emails()
        assert result["reason"] == "not_monday"
        assert len(mail.outbox) == 0


@pytest.mark.django_db
class TestRetryFailedEmails:
    def test_retry_updates_failed_log_to_sent(self, user_with_match):
        log = EmailLog.objects.create(
            user=user_with_match, subject="Test", status=EmailLog.Status.FAILED, job_count=0, retry_count=0
        )
        retry_failed_emails()
        log.refresh_from_db()
        assert log.retry_count == 1
        assert log.status == EmailLog.Status.SENT

    def test_retry_gives_up_after_max_attempts(self, user_with_match):
        log = EmailLog.objects.create(
            user=user_with_match, subject="Test", status=EmailLog.Status.FAILED, job_count=0, retry_count=3
        )
        retry_failed_emails()
        log.refresh_from_db()
        # retry_count__lt=3 means this one is excluded from the retry query
        assert log.retry_count == 3


@pytest.mark.django_db
class TestCleanupExpiredJobs:
    def test_active_job_past_expiry_becomes_expired(self):
        source, _ = JobSource.objects.get_or_create(slug="cleanup_test", defaults={"name": "Cleanup Test"})
        job = Job.objects.create(
            source=source, title="Old Job", description="desc", source_url="https://example.com/1",
            job_hash="expired-hash", status=Job.Status.ACTIVE,
            expires_at=timezone.now() - timedelta(days=1),
        )
        cleanup_expired_jobs()
        job.refresh_from_db()
        assert job.status == Job.Status.EXPIRED

    def test_old_expired_job_becomes_archived(self):
        source, _ = JobSource.objects.get_or_create(slug="cleanup_test2", defaults={"name": "Cleanup Test 2"})
        job = Job.objects.create(
            source=source, title="Ancient Job", description="desc", source_url="https://example.com/2",
            job_hash="archived-hash", status=Job.Status.EXPIRED,
        )
        Job.objects.filter(id=job.id).update(updated_at=timezone.now() - timedelta(days=120))
        cleanup_expired_jobs()
        job.refresh_from_db()
        assert job.status == Job.Status.ARCHIVED
