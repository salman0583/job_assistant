import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("jobassistant")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# Beat schedule lives here so adding a new periodic task never touches
# the scheduler engine itself (extensibility requirement).
app.conf.beat_schedule = {
    "collect-jobs-hourly": {
        "task": "apps.connectors.tasks.run_all_connectors",
        "schedule": int(os.environ.get("JOB_COLLECTION_INTERVAL_MINUTES", 60)) * 60,
    },
    "send-daily-emails": {
        "task": "apps.jobs.tasks.send_daily_digest_emails",
        "schedule": 24 * 60 * 60,
    },
    "send-weekly-emails": {
        "task": "apps.jobs.tasks.send_weekly_digest_emails",
        "schedule": 24 * 60 * 60,  # task itself checks day-of-week == Monday
    },
    "cleanup-expired-jobs": {
        "task": "apps.jobs.tasks.cleanup_expired_jobs",
        "schedule": 24 * 60 * 60,
    },
    "retry-failed-emails": {
        "task": "apps.jobs.tasks.retry_failed_emails",
        "schedule": 30 * 60,
    },
}
