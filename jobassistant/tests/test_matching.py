import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.jobs.matching import refresh_matches_for_user, score_job_for_preference
from apps.jobs.models import Company, Job, JobSource, MatchedJob, Skill, UserPreference


@pytest.mark.django_db
class TestMatchingEngine:
    def _make_job(self, title="Python Developer", skills=None):
        source, _ = JobSource.objects.get_or_create(slug="test_source", defaults={"name": "Test Source"})
        company = Company.objects.create(name="TestCo")
        job = Job.objects.create(
            source=source,
            company=company,
            title=title,
            description="desc",
            source_url="https://example.com/job",
            job_hash=f"hash-{title}",
            posted_at=timezone.now(),
        )
        for s in skills or []:
            skill, _ = Skill.objects.get_or_create(name=s)
            job.skills.add(skill)
        return job

    def test_exact_title_match_scores_high_on_title_component(self):
        user = User.objects.create_user(email="dev@example.com", password="Password987!")
        pref, _ = UserPreference.objects.get_or_create(user=user)
        pref.job_titles = ["Python Developer"]
        pref.save()

        job = self._make_job(title="Python Developer")
        score, breakdown = score_job_for_preference(pref, job)
        assert breakdown["title"] == 35

    def test_unrelated_title_scores_zero_on_title_component(self):
        user = User.objects.create_user(email="dev2@example.com", password="Password987!")
        pref, _ = UserPreference.objects.get_or_create(user=user)
        pref.job_titles = ["HR Executive"]
        pref.save()

        job = self._make_job(title="Python Developer")
        _, breakdown = score_job_for_preference(pref, job)
        assert breakdown["title"] == 0.0

    def test_excluded_company_forces_low_score(self):
        user = User.objects.create_user(email="dev3@example.com", password="Password987!")
        pref, _ = UserPreference.objects.get_or_create(user=user)
        pref.job_titles = ["Python Developer"]
        pref.excluded_companies = ["TestCo"]
        pref.save()

        job = self._make_job(title="Python Developer")
        score, _ = score_job_for_preference(pref, job)
        assert score == 0.0  # clamped, never negative

    def test_refresh_matches_creates_matched_job_rows(self):
        user = User.objects.create_user(email="dev4@example.com", password="Password987!")
        pref, _ = UserPreference.objects.get_or_create(user=user)
        pref.job_titles = ["Python Developer"]
        pref.save()

        self._make_job(title="Python Developer")
        count, new_ids = refresh_matches_for_user(pref, min_score=0)
        assert count == 1
        assert len(new_ids) == 1
        assert MatchedJob.objects.filter(user=user).count() == 1
