from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db.models import Count
from django.db.models.functions import TruncDate
from django.shortcuts import render
from django.utils import timezone
from datetime import timedelta

from apps.accounts.models import User

from .models import (
    AppliedJob, Company, EmailLog, Job, Location, MatchedJob, SavedJob, SearchHistory, Skill, UserPreference
)
from .unsubscribe import verify_unsubscribe_token


def unsubscribe(request, token):
    try:
        user_id = verify_unsubscribe_token(token)
        user = User.objects.get(id=user_id)
        pref, _ = UserPreference.objects.get_or_create(user=user)
        pref.is_subscribed = False
        pref.save(update_fields=["is_subscribed"])
        return render(request, "dashboard/unsubscribe.html", {"success": True, "email": user.email})
    except (signing.BadSignature, User.DoesNotExist):
        return render(request, "dashboard/unsubscribe.html", {"success": False})


@login_required
def dashboard(request):
    user = request.user
    since = timezone.now() - timedelta(days=14)

    # Search trend: searches per day for the last 14 days (for the chart)
    trend_qs = (
        SearchHistory.objects.filter(user=user, created_at__gte=since)
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(count=Count("id"))
        .order_by("day")
    )
    search_trend = {"labels": [str(row["day"]) for row in trend_qs], "data": [row["count"] for row in trend_qs]}

    # Application funnel: counts per status (for the chart)
    funnel_qs = AppliedJob.objects.filter(user=user).values("status").annotate(count=Count("id"))
    funnel_counts = {row["status"]: row["count"] for row in funnel_qs}
    funnel = {
        "labels": ["Applied", "Interview", "Offer", "Accepted", "Joined", "Rejected"],
        "data": [
            funnel_counts.get("applied", 0),
            funnel_counts.get("interview", 0),
            funnel_counts.get("offer", 0),
            funnel_counts.get("accepted", 0),
            funnel_counts.get("joined", 0),
            funnel_counts.get("rejected", 0),
        ],
    }

    context = {
        "latest_jobs": Job.objects.filter(status=Job.Status.ACTIVE).select_related("company", "location")[:8],
        "matched_jobs": MatchedJob.objects.filter(user=user).select_related(
            "job", "job__company", "job__location"
        ).order_by("-score")[:8],
        "applied_jobs": AppliedJob.objects.filter(user=user).select_related("job")[:6],
        "saved_jobs": SavedJob.objects.filter(user=user).select_related("job")[:6],
        "recent_emails": EmailLog.objects.filter(user=user)[:6],
        "stats": {
            "total_matches": MatchedJob.objects.filter(user=user).count(),
            "total_applied": AppliedJob.objects.filter(user=user).count(),
            "total_saved": SavedJob.objects.filter(user=user).count(),
            "total_searches": SearchHistory.objects.filter(user=user).count(),
        },
        "search_trend_json": search_trend,
        "funnel_json": funnel,
    }
    return render(request, "dashboard/index.html", context)


@login_required
def job_search_page(request):
    context = {
        "companies": Company.objects.order_by("name")[:200],
        "locations": Location.objects.exclude(city="").order_by("city")[:200],
        "skills": Skill.objects.order_by("name")[:200],
    }
    return render(request, "dashboard/search.html", context)


@login_required
def saved_jobs_page(request):
    return render(request, "dashboard/saved_jobs.html")


@login_required
def applied_jobs_page(request):
    return render(request, "dashboard/applied_jobs.html")


@login_required
def connector_health_page(request):
    return render(request, "dashboard/connectors.html")


@login_required
def preferences_page(request):
    return render(request, "dashboard/preferences.html")
