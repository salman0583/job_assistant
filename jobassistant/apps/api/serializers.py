from rest_framework import serializers

from apps.jobs.models import (
    AppliedJob,
    Company,
    Job,
    JobSource,
    Location,
    MatchedJob,
    SavedJob,
    Skill,
    UserPreference,
)


class CompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ("id", "name", "website", "logo_url", "industry")


class LocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Location
        fields = ("id", "city", "state", "country", "is_remote")


class JobSerializer(serializers.ModelSerializer):
    company = CompanySerializer(read_only=True)
    location = LocationSerializer(read_only=True)
    skills = serializers.SlugRelatedField(many=True, read_only=True, slug_field="name")
    source_name = serializers.CharField(source="source.name", read_only=True)

    class Meta:
        model = Job
        fields = (
            "id", "title", "description", "company", "location", "skills",
            "work_mode", "experience_min_years", "experience_max_years",
            "salary_min", "salary_max", "salary_currency",
            "source_url", "source_name", "status", "posted_at",
        )


class MatchedJobSerializer(serializers.ModelSerializer):
    job = JobSerializer(read_only=True)

    class Meta:
        model = MatchedJob
        fields = ("id", "job", "score", "score_breakdown", "notified", "created_at")


class SavedJobSerializer(serializers.ModelSerializer):
    job_detail = JobSerializer(source="job", read_only=True)

    class Meta:
        model = SavedJob
        fields = ("id", "job", "job_detail", "notes", "tags", "saved_at")
        extra_kwargs = {"job": {"write_only": True}}


class AppliedJobSerializer(serializers.ModelSerializer):
    job_detail = JobSerializer(source="job", read_only=True)

    class Meta:
        model = AppliedJob
        fields = (
            "id", "job", "job_detail", "status", "resume_used",
            "applied_date", "interview_date", "notes", "updated_at",
        )
        extra_kwargs = {"job": {"write_only": True}}


class UserPreferenceSerializer(serializers.ModelSerializer):
    skills = serializers.SlugRelatedField(many=True, slug_field="name", queryset=Skill.objects.all(), required=False)

    class Meta:
        model = UserPreference
        fields = (
            "job_titles", "skills", "preferred_locations", "work_modes",
            "experience_years", "expected_salary_min", "notice_period_days",
            "preferred_companies", "excluded_companies", "keywords",
            "email_frequency", "max_jobs_per_email", "is_subscribed",
        )


class JobSourceHealthSerializer(serializers.ModelSerializer):
    class Meta:
        model = JobSource
        fields = (
            "name", "slug", "source_type", "is_enabled", "health_status",
            "last_success_at", "last_failure_at", "last_failure_reason",
            "avg_response_time_ms", "success_rate",
        )
