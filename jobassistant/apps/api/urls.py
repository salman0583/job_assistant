from django.urls import path, include
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("saved-jobs", views.SavedJobViewSet, basename="saved-jobs")
router.register("applied-jobs", views.AppliedJobViewSet, basename="applied-jobs")

urlpatterns = [
    path("auth/", include("apps.accounts.urls")),
    path("jobs/search/", views.JobSearchView.as_view(), name="job-search"),
    path("jobs/matched/", views.MatchedJobListView.as_view(), name="job-matched"),
    path("imports/", views.JobImportView.as_view(), name="job-import"),
    path("preferences/", views.UserPreferenceView.as_view(), name="user-preferences"),
    path("connectors/health/", views.ConnectorHealthView.as_view(), name="connector-health"),
    path("", include(router.urls)),
]
