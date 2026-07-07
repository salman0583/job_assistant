from django.contrib import admin

from .models import SchedulerLog


@admin.register(SchedulerLog)
class SchedulerLogAdmin(admin.ModelAdmin):
    list_display = ("task_name", "status", "started_at")
    list_filter = ("status", "task_name")
    readonly_fields = [f.name for f in SchedulerLog._meta.fields]

    def has_add_permission(self, request):
        return False
