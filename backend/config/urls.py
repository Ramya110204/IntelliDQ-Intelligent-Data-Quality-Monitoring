"""Root URL configuration for IntelliDQ."""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

from apps.core.views import HealthCheckView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", HealthCheckView.as_view(), name="health-check"),
    path("api/v1/health/", HealthCheckView.as_view(), name="health-check-v1"),
    # OpenAPI / Swagger documentation
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    # Domain API routes
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/datasets/", include("apps.datasets.urls")),
    path("api/v1/profiling/", include("apps.profiling.urls")),
    path("api/v1/quality/", include("apps.quality.urls")),
    path("api/v1/anomalies/", include("apps.anomalies.urls")),
    path("api/v1/cleaning/", include("apps.cleaning.urls")),
    path("api/v1/drift/", include("apps.drift.urls")),
    path("api/v1/reports/", include("apps.reports.urls")),
    path("api/v1/dashboard/", include("apps.dashboard.urls")),
    path("api/v1/audit/", include("apps.core.urls")),
]
