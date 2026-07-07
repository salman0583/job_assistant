from django.contrib import admin

from .models import (
    AppliedJob,
    Company,
    EmailLog,
    Job,
    JobSource,
    Location,
    MatchedJob,
    Notification,
    SavedJob,
    SearchHistory,
    Skill,
    UserPreference,
)


@admin.register(JobSource)
class JobSourceAdmin(admin.ModelAdmin):
    list_display = ("name", "source_type", "is_enabled", "health_status", "success_rate", "last_success_at")
    list_filter = ("source_type", "is_enabled", "health_status")
    readonly_fields = (
        "last_success_at", "last_failure_at", "last_failure_reason", "avg_response_time_ms", "success_rate"
    )


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ("title", "company", "location", "source", "status", "posted_at")
    list_filter = ("status", "work_mode", "source")
    search_fields = ("title", "company__name", "external_id", "job_hash")
    autocomplete_fields = ("company", "location")
    date_hierarchy = "posted_at"


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    search_fields = ("name",)
    list_display = ("name", "industry", "created_at")


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    search_fields = ("city", "country")
    list_display = ("city", "state", "country", "is_remote")


admin.site.register(Skill)
admin.site.register(SavedJob)
admin.site.register(AppliedJob)
admin.site.register(MatchedJob)
admin.site.register(Notification)
admin.site.register(EmailLog)
admin.site.register(SearchHistory)
admin.site.register(UserPreference)
