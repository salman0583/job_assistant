from django.urls import path
from django.views.generic import RedirectView

from . import views_web

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="dashboard", permanent=False)),
    path("dashboard/", views_web.dashboard, name="dashboard"),
    path("search/", views_web.job_search_page, name="job_search_page"),
    path("saved/", views_web.saved_jobs_page, name="saved_jobs_page"),
    path("applications/", views_web.applied_jobs_page, name="applied_jobs_page"),
    path("connectors/", views_web.connector_health_page, name="connector_health_page"),
    path("preferences/", views_web.preferences_page, name="preferences_page"),
    path("unsubscribe/<str:token>/", views_web.unsubscribe, name="unsubscribe"),
]
