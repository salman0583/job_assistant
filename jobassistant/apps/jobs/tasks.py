import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import strip_tags

from apps.accounts.models import User

from .matching import refresh_matches_for_all_users
from .models import EmailLog, Job, MatchedJob, UserPreference
from .unsubscribe import build_unsubscribe_url

logger = logging.getLogger("email")


def _build_and_send_digest(user: User, jobs_qs, frequency_label: str) -> EmailLog:
    top_jobs = list(jobs_qs[: user.preference.max_jobs_per_email])
    subject = f"{len(top_jobs)} new job matches for you — {frequency_label} digest"

    html_body = render_to_string(
        "emails/job_digest.html",
        {
            "user": user,
            "jobs": top_jobs,
            "job_count": len(top_jobs),
            "unsubscribe_url": build_unsubscribe_url(user),
        },
    )
    text_body = strip_tags(html_body)

    log = EmailLog.objects.create(user=user, subject=subject, job_count=len(top_jobs))
    try:
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[user.email],
        )
        msg.attach_alternative(html_body, "text/html")
        msg.send(fail_silently=False)
        log.status = EmailLog.Status.SENT
        log.sent_at = timezone.now()
        logger.info("Sent %s digest email to %s (%d jobs)", frequency_label, user.email, len(top_jobs))
    except Exception as exc:  # noqa: BLE001
        log.status = EmailLog.Status.FAILED
        log.error_message = str(exc)
        logger.exception("Failed to send digest email to %s", user.email)
    log.save()
    return log


def _send_digest_for_frequency(frequency: str, label: str) -> dict:
    """Shared implementation for daily/weekly digest sends — one code path, two schedules."""
    preferences = UserPreference.objects.filter(
        is_subscribed=True, email_frequency=frequency
    ).select_related("user")

    sent, skipped = 0, 0
    for pref in preferences:
        user = pref.user
        matches = (
            MatchedJob.objects.filter(user=user, notified=False, job__status=Job.Status.ACTIVE)
            .select_related("job", "job__company", "job__location")
            .order_by("-score")
        )
        if not matches.exists():
            skipped += 1
            continue

        job_list = [m.job for m in matches]
        _build_and_send_digest(user, job_list, label)
        matches.update(notified=True)
        sent += 1

    logger.info("%s digest run complete: sent=%d skipped=%d", label.capitalize(), sent, skipped)
    return {"sent": sent, "skipped": skipped}


@shared_task(bind=True, max_retries=3, default_retry_delay=300)
def send_daily_digest_emails(self):
    """Sends a personalized digest to every subscribed 'daily' user with unread matches."""
    return _send_digest_for_frequency(UserPreference.Frequency.DAILY, "daily")


@shared_task(bind=True, max_retries=3, default_retry_delay=300)
def send_weekly_digest_emails(self):
    """
    Runs from the same daily beat tick as the daily job, but only actually sends
    on Mondays — this keeps the scheduler config simple (one cron-like entry)
    while still respecting each user's chosen cadence.
    """
    if timezone.now().weekday() != 0:  # 0 = Monday
        logger.info("Skipping weekly digest — not Monday.")
        return {"sent": 0, "skipped": 0, "reason": "not_monday"}
    return _send_digest_for_frequency(UserPreference.Frequency.WEEKLY, "weekly")


@shared_task
def send_instant_match_email(user_id: int, matched_job_ids: list[int]):
    """
    Triggered immediately (not on a schedule) right after the matching engine
    finds new matches for a user whose preference.email_frequency == 'instant'.
    """
    try:
        user = User.objects.select_related("preference").get(id=user_id)
    except User.DoesNotExist:
        return {"sent": False, "reason": "user_not_found"}

    matches = (
        MatchedJob.objects.filter(id__in=matched_job_ids, notified=False)
        .select_related("job", "job__company", "job__location")
        .order_by("-score")
    )
    if not matches.exists():
        return {"sent": False, "reason": "no_unnotified_matches"}

    job_list = [m.job for m in matches]
    _build_and_send_digest(user, job_list, "instant")
    matches.update(notified=True)
    return {"sent": True, "count": len(job_list)}


@shared_task
def retry_failed_emails():
    """Retries emails that failed, with a cap to avoid infinite retry loops."""
    failed_logs = EmailLog.objects.filter(status=EmailLog.Status.FAILED, retry_count__lt=3)
    retried = 0
    for log in failed_logs:
        try:
            html_body = render_to_string(
                "emails/job_digest.html",
                {
                    "user": log.user,
                    "jobs": [],
                    "job_count": log.job_count,
                    "unsubscribe_url": build_unsubscribe_url(log.user),
                },
            )
            msg = EmailMultiAlternatives(
                subject=log.subject,
                body=strip_tags(html_body),
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[log.user.email],
            )
            msg.attach_alternative(html_body, "text/html")
            msg.send(fail_silently=False)
            log.status = EmailLog.Status.SENT
            log.sent_at = timezone.now()
        except Exception as exc:  # noqa: BLE001
            log.error_message = str(exc)
        finally:
            log.retry_count += 1
            log.save()
            retried += 1
    logger.info("Retried %d failed emails", retried)
    return retried


@shared_task
def refresh_job_matches():
    """Recomputes match scores for all subscribed users. Runs after every collection sweep."""
    result = refresh_matches_for_all_users()
    logger.info("Match refresh complete: %s", result)
    return result


@shared_task
def cleanup_expired_jobs():
    """Marks stale jobs as expired and archives very old ones."""
    now = timezone.now()
    expired = Job.objects.filter(status=Job.Status.ACTIVE, expires_at__lt=now)
    expired_count = expired.update(status=Job.Status.EXPIRED)

    archive_cutoff = now - timedelta(days=90)
    archived = Job.objects.filter(status=Job.Status.EXPIRED, updated_at__lt=archive_cutoff)
    archived_count = archived.update(status=Job.Status.ARCHIVED)

    logger.info("Cleanup complete: expired=%d archived=%d", expired_count, archived_count)
    return {"expired": expired_count, "archived": archived_count}
