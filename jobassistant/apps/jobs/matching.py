"""
Weighted-scoring match engine. Each signal contributes a weighted percentage;
the total (capped at 100) becomes the job's MatchedJob.score for a user.
"""
import logging

from .models import Job, MatchedJob, UserPreference

logger = logging.getLogger("django")

WEIGHTS = {
    "title": 35,
    "skills": 30,
    "location": 15,
    "experience": 10,
    "salary": 5,
    "company_preference": 5,
}


def _title_score(pref: UserPreference, job: Job) -> float:
    if not pref.job_titles:
        return 0.0
    title_lower = job.title.lower()
    for wanted in pref.job_titles:
        if wanted.lower() in title_lower or title_lower in wanted.lower():
            return WEIGHTS["title"]
    # partial word overlap as a fallback
    wanted_words = {w for t in pref.job_titles for w in t.lower().split()}
    job_words = set(title_lower.split())
    overlap = wanted_words & job_words
    if overlap:
        return WEIGHTS["title"] * (len(overlap) / max(len(wanted_words), 1))
    return 0.0


def _skills_score(pref_skill_names: set, job: Job) -> float:
    if not pref_skill_names:
        return 0.0
    job_skill_names = {s.lower() for s in job.skills.values_list("name", flat=True)}
    if not job_skill_names:
        return 0.0
    overlap = pref_skill_names & job_skill_names
    return WEIGHTS["skills"] * (len(overlap) / len(pref_skill_names)) if overlap else 0.0


def _location_score(pref: UserPreference, job: Job) -> float:
    if job.work_mode == "remote" and "remote" in (pref.work_modes or []):
        return WEIGHTS["location"]
    if not job.location:
        return 0.0
    preferred_cities = {loc.city.lower() for loc in pref.preferred_locations.all() if loc.city}
    if job.location.city and job.location.city.lower() in preferred_cities:
        return WEIGHTS["location"]
    if job.work_mode in (pref.work_modes or []):
        return WEIGHTS["location"] * 0.5
    return 0.0


def _experience_score(pref: UserPreference, job: Job) -> float:
    if pref.experience_years is None or job.experience_min_years is None:
        return WEIGHTS["experience"] * 0.5  # neutral when unknown
    if job.experience_min_years <= pref.experience_years <= (job.experience_max_years or job.experience_min_years + 3):
        return WEIGHTS["experience"]
    return 0.0


def _salary_score(pref: UserPreference, job: Job) -> float:
    if not pref.expected_salary_min or not job.salary_min:
        return WEIGHTS["salary"] * 0.5
    return WEIGHTS["salary"] if job.salary_min >= pref.expected_salary_min else 0.0


def _company_score(pref: UserPreference, job: Job) -> float:
    company_name = (job.company.name if job.company else "").lower()
    if not company_name:
        return 0.0
    excluded = {c.lower() for c in (pref.excluded_companies or [])}
    if company_name in excluded:
        return -100.0  # hard exclude
    preferred = {c.lower() for c in (pref.preferred_companies or [])}
    return WEIGHTS["company_preference"] if company_name in preferred else 0.0


def score_job_for_preference(pref: UserPreference, job: Job) -> tuple[float, dict]:
    pref_skill_names = {s.lower() for s in pref.skills.values_list("name", flat=True)}
    breakdown = {
        "title": round(_title_score(pref, job), 2),
        "skills": round(_skills_score(pref_skill_names, job), 2),
        "location": round(_location_score(pref, job), 2),
        "experience": round(_experience_score(pref, job), 2),
        "salary": round(_salary_score(pref, job), 2),
        "company_preference": round(_company_score(pref, job), 2),
    }
    total = max(0.0, min(100.0, sum(breakdown.values())))
    return total, breakdown


def refresh_matches_for_user(
    pref: UserPreference, candidate_jobs=None, min_score: float = 40.0
) -> tuple[int, list[int]]:
    """(Re)computes MatchedJob rows for one user against active jobs.
    Returns (count, list_of_newly_created_matched_job_ids) — the latter is used
    to trigger instant-frequency emails without re-querying for "new" matches.
    """
    candidate_jobs = candidate_jobs if candidate_jobs is not None else Job.objects.filter(status=Job.Status.ACTIVE)
    count = 0
    new_ids = []
    for job in candidate_jobs.select_related("company", "location").prefetch_related("skills"):
        score, breakdown = score_job_for_preference(pref, job)
        if score < min_score:
            continue
        matched, created = MatchedJob.objects.update_or_create(
            user=pref.user, job=job, defaults={"score": score, "score_breakdown": breakdown}
        )
        if created:
            new_ids.append(matched.id)
        count += 1
    return count, new_ids


def refresh_matches_for_all_users(min_score: float = 40.0) -> dict:
    total = 0
    for pref in UserPreference.objects.filter(is_subscribed=True).select_related("user").prefetch_related(
        "skills", "preferred_locations"
    ):
        try:
            created_count, new_ids = refresh_matches_for_user(pref, min_score=min_score)
            total += created_count
            if new_ids and pref.email_frequency == UserPreference.Frequency.INSTANT:
                from .tasks import send_instant_match_email

                send_instant_match_email.delay(pref.user_id, new_ids)
        except Exception:  # noqa: BLE001
            logger.exception("Matching failed for user %s", pref.user.email)
    return {"matches_created_or_updated": total}
