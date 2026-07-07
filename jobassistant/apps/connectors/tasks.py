import logging

from celery import shared_task

from apps.connectors.registry import get_enabled_connectors
from apps.scheduler.models import SchedulerLog

logger = logging.getLogger("scheduler")


@shared_task(bind=True)
def run_all_connectors(self):
    """
    Runs every enabled connector. Each connector's run() already never raises,
    so one failing source (unreachable, misconfigured, rate-limited) can never
    stop the others or crash the scheduler.
    """
    results = []
    for connector in get_enabled_connectors():
        result = connector.run()
        results.append(result)

    total_created = sum(r["created"] for r in results)
    total_updated = sum(r["updated"] for r in results)
    total_errors = sum(1 for r in results if r["error"])

    SchedulerLog.objects.create(
        task_name="run_all_connectors",
        status=SchedulerLog.Status.SUCCESS if total_errors == 0 else SchedulerLog.Status.PARTIAL,
        summary={
            "connectors_run": len(results),
            "connectors_failed": total_errors,
            "jobs_created": total_created,
            "jobs_updated": total_updated,
            "details": results,
        },
    )
    logger.info(
        "Connector sweep complete: %d run, %d failed, %d created, %d updated",
        len(results), total_errors, total_created, total_updated,
    )

    if total_created or total_updated:
        from apps.jobs.tasks import refresh_job_matches

        refresh_job_matches.delay()

    return {"created": total_created, "updated": total_updated, "errors": total_errors}
