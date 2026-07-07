from django.conf import settings
from django.db import models


class Skill(models.Model):
    name = models.CharField(max_length=100, unique=True, db_index=True)

    class Meta:
        db_table = "skills"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Location(models.Model):
    city = models.CharField(max_length=100, db_index=True)
    state = models.CharField(max_length=100, blank=True)
    country = models.CharField(max_length=100, db_index=True)
    is_remote = models.BooleanField(default=False)

    class Meta:
        db_table = "locations"
        unique_together = ("city", "state", "country")
        indexes = [models.Index(fields=["city", "country"])]

    def __str__(self):
        if self.is_remote:
            return "Remote"
        return ", ".join(filter(None, [self.city, self.state, self.country]))


class Company(models.Model):
    name = models.CharField(max_length=255, unique=True, db_index=True)
    website = models.URLField(blank=True)
    logo_url = models.URLField(blank=True)
    industry = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "companies"
        ordering = ["name"]

    def __str__(self):
        return self.name


class JobSource(models.Model):
    """Represents a connector-backed origin of job listings."""

    class SourceType(models.TextChoices):
        FREE_API = "free_api", "Free Public API"
        RSS = "rss", "RSS Feed"
        OFFICIAL_API = "official_api", "Official Paid/Partner API"
        USER_IMPORT = "user_import", "User Imported Data"
        CAREER_PAGE = "career_page", "Company Career Page"

    class HealthStatus(models.TextChoices):
        ONLINE = "online", "Online"
        DEGRADED = "degraded", "Degraded"
        OFFLINE = "offline", "Offline"
        UNKNOWN = "unknown", "Unknown"

    name = models.CharField(max_length=100, unique=True, db_index=True)
    slug = models.SlugField(max_length=100, unique=True)
    source_type = models.CharField(max_length=20, choices=SourceType.choices, default=SourceType.FREE_API)
    base_url = models.URLField(blank=True)
    is_enabled = models.BooleanField(default=True)
    requires_config = models.BooleanField(default=False)
    config_keys = models.JSONField(default=list, blank=True, help_text="Env var names this connector needs")

    health_status = models.CharField(max_length=10, choices=HealthStatus.choices, default=HealthStatus.UNKNOWN)
    last_success_at = models.DateTimeField(null=True, blank=True)
    last_failure_at = models.DateTimeField(null=True, blank=True)
    last_failure_reason = models.TextField(blank=True)
    avg_response_time_ms = models.PositiveIntegerField(null=True, blank=True)
    success_rate = models.FloatField(default=0.0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "job_sources"

    def __str__(self):
        return self.name


class Job(models.Model):
    class WorkMode(models.TextChoices):
        REMOTE = "remote", "Remote"
        HYBRID = "hybrid", "Hybrid"
        ONSITE = "onsite", "Work From Office"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        EXPIRED = "expired", "Expired"
        ARCHIVED = "archived", "Archived"

    source = models.ForeignKey(JobSource, on_delete=models.PROTECT, related_name="jobs")
    company = models.ForeignKey(Company, on_delete=models.SET_NULL, null=True, related_name="jobs")
    location = models.ForeignKey(Location, on_delete=models.SET_NULL, null=True, related_name="jobs")
    skills = models.ManyToManyField(Skill, blank=True, related_name="jobs")

    title = models.CharField(max_length=255, db_index=True)
    description = models.TextField()
    work_mode = models.CharField(max_length=10, choices=WorkMode.choices, default=WorkMode.ONSITE)
    experience_min_years = models.PositiveSmallIntegerField(null=True, blank=True)
    experience_max_years = models.PositiveSmallIntegerField(null=True, blank=True)
    salary_min = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    salary_max = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    salary_currency = models.CharField(max_length=10, default="USD")

    # Every listing must link back to where the user can actually apply.
    source_url = models.URLField(max_length=1000)
    external_id = models.CharField(max_length=255, blank=True, db_index=True)
    job_hash = models.CharField(max_length=64, unique=True, db_index=True, help_text="SHA256 for dedup")

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    posted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    raw_payload = models.JSONField(default=dict, blank=True, help_text="Original normalized payload for audit/debug")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "jobs"
        indexes = [
            models.Index(fields=["title", "status"]),
            models.Index(fields=["status", "posted_at"]),
            models.Index(fields=["source", "external_id"]),
        ]
        ordering = ["-posted_at"]

    def __str__(self):
        return f"{self.title} @ {self.company or 'Unknown'}"


class UserPreference(models.Model):
    class Frequency(models.TextChoices):
        DAILY = "daily", "Daily"
        WEEKLY = "weekly", "Weekly"
        INSTANT = "instant", "Instant"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="preference")
    job_titles = models.JSONField(default=list, blank=True)
    skills = models.ManyToManyField(Skill, blank=True, related_name="user_preferences")
    preferred_locations = models.ManyToManyField(Location, blank=True, related_name="preferred_by")
    work_modes = models.JSONField(default=list, blank=True, help_text="Subset of remote/hybrid/onsite")

    experience_years = models.PositiveSmallIntegerField(null=True, blank=True)
    expected_salary_min = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    notice_period_days = models.PositiveSmallIntegerField(null=True, blank=True)

    preferred_companies = models.JSONField(default=list, blank=True)
    excluded_companies = models.JSONField(default=list, blank=True)
    keywords = models.JSONField(default=list, blank=True)

    email_frequency = models.CharField(max_length=10, choices=Frequency.choices, default=Frequency.DAILY)
    max_jobs_per_email = models.PositiveSmallIntegerField(default=10)
    is_subscribed = models.BooleanField(default=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "user_preferences"

    def __str__(self):
        return f"Preferences for {self.user.email}"


class SavedJob(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_jobs")
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="saved_by")
    notes = models.TextField(blank=True)
    tags = models.JSONField(default=list, blank=True)
    saved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "saved_jobs"
        unique_together = ("user", "job")

    def __str__(self):
        return f"{self.user.email} saved {self.job.title}"


class AppliedJob(models.Model):
    class Status(models.TextChoices):
        APPLIED = "applied", "Applied"
        INTERVIEW = "interview", "Interview"
        REJECTED = "rejected", "Rejected"
        OFFER = "offer", "Offer"
        ACCEPTED = "accepted", "Accepted"
        JOINED = "joined", "Joining"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="applied_jobs")
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="applications")
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.APPLIED, db_index=True)
    resume_used = models.CharField(max_length=255, blank=True)
    applied_date = models.DateField(null=True, blank=True)
    interview_date = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "applied_jobs"
        unique_together = ("user", "job")

    def __str__(self):
        return f"{self.user.email} -> {self.job.title} ({self.status})"


class MatchedJob(models.Model):
    """Precomputed match score between a user and a job, refreshed by the matching engine."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="matched_jobs")
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="matches")
    score = models.FloatField(db_index=True)
    score_breakdown = models.JSONField(default=dict, blank=True)
    notified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "matched_jobs"
        unique_together = ("user", "job")
        indexes = [models.Index(fields=["user", "score"])]
        ordering = ["-score"]


class Notification(models.Model):
    class Type(models.TextChoices):
        NEW_MATCH = "new_match", "New Job Match"
        APPLICATION_UPDATE = "application_update", "Application Update"
        SYSTEM = "system", "System"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    notification_type = models.CharField(max_length=25, choices=Type.choices, default=Type.NEW_MATCH)
    title = models.CharField(max_length=255)
    body = models.TextField(blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at"]


class EmailLog(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        RETRYING = "retrying", "Retrying"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="email_logs")
    subject = models.CharField(max_length=255)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED, db_index=True)
    job_count = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True)
    retry_count = models.PositiveSmallIntegerField(default=0)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "email_logs"
        ordering = ["-created_at"]


class SearchHistory(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="search_history")
    query = models.CharField(max_length=255, blank=True)
    filters = models.JSONField(default=dict, blank=True)
    result_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "search_history"
        ordering = ["-created_at"]
