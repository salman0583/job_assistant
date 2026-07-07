from django.db import models


class SchedulerLog(models.Model):
    class Status(models.TextChoices):
        SUCCESS = "success", "Success"
        PARTIAL = "partial", "Partial Success"
        FAILED = "failed", "Failed"

    task_name = models.CharField(max_length=100, db_index=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SUCCESS)
    summary = models.JSONField(default=dict, blank=True)
    started_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "scheduler_logs"
        ordering = ["-started_at"]

    def __str__(self):
        return f"{self.task_name} — {self.status} @ {self.started_at:%Y-%m-%d %H:%M}"
