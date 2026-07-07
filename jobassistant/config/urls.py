from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.accounts import views_web as accounts_views_web

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/v1/", include("apps.api.urls")),
    path("login/", accounts_views_web.web_login, name="web_login"),
    path("logout/", accounts_views_web.web_logout, name="web_logout"),
    path("", include("apps.jobs.urls_web")),
]
