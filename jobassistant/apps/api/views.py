from django.db.models import Q
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import filters, generics, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser
from rest_framework.views import APIView

from apps.connectors.services.user_import import UserImportConnector
from apps.jobs.models import AppliedJob, Job, JobSource, MatchedJob, SavedJob, SearchHistory, UserPreference

from .serializers import (
    AppliedJobSerializer,
    JobSerializer,
    JobSourceHealthSerializer,
    MatchedJobSerializer,
    SavedJobSerializer,
    UserPreferenceSerializer,
)


class JobSearchView(generics.ListAPIView):
    """
    Full-text-ish search + structured filters over active jobs.
    Supports: ?search=, ?work_mode=, ?location=, ?company=, ?source=,
              ?salary_min=, ?experience_max=, ?ordering=
    """

    serializer_class = JobSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["title", "description", "company__name", "skills__name"]
    ordering_fields = ["posted_at", "salary_min", "created_at"]
    filterset_fields = ["work_mode", "source__slug", "company__name"]

    def get_queryset(self):
        qs = Job.objects.filter(status=Job.Status.ACTIVE).select_related("company", "location", "source").distinct()
        params = self.request.query_params

        location = params.get("location")
        if location:
            qs = qs.filter(Q(location__city__icontains=location) | Q(location__country__icontains=location))

        salary_min = params.get("salary_min")
        if salary_min:
            qs = qs.filter(salary_min__gte=salary_min)

        experience_max = params.get("experience_max")
        if experience_max:
            qs = qs.filter(experience_min_years__lte=experience_max)

        posted_after = params.get("posted_after")
        if posted_after:
            qs = qs.filter(posted_at__gte=posted_after)

        return qs

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        if request.user.is_authenticated:
            SearchHistory.objects.create(
                user=request.user,
                query=request.query_params.get("search", ""),
                filters=dict(request.query_params),
                result_count=response.data.get("count", 0) if isinstance(response.data, dict) else 0,
            )
        return response


class MatchedJobListView(generics.ListAPIView):
    serializer_class = MatchedJobSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return MatchedJob.objects.filter(user=self.request.user).select_related(
            "job", "job__company", "job__location"
        )


class SavedJobViewSet(viewsets.ModelViewSet):
    serializer_class = SavedJobSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return SavedJob.objects.filter(user=self.request.user).select_related("job", "job__company")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class AppliedJobViewSet(viewsets.ModelViewSet):
    serializer_class = AppliedJobSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return AppliedJob.objects.filter(user=self.request.user).select_related("job", "job__company")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class UserPreferenceView(generics.RetrieveUpdateAPIView):
    serializer_class = UserPreferenceSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        pref, _ = UserPreference.objects.get_or_create(user=self.request.user)
        return pref


@extend_schema(request=None, responses={201: None})
class JobImportView(APIView):
    """
    Upload a CSV/JSON/XML export from LinkedIn/Naukri/Indeed/etc.
    POST multipart form: file=<upload>, format=csv|json|xml (optional — inferred
    from filename extension if omitted).
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser]

    def post(self, request):
        upload = request.FILES.get("file")
        if not upload:
            return Response({"detail": "No file provided"}, status=400)

        file_format = request.data.get("format") or upload.name.rsplit(".", 1)[-1]
        connector = UserImportConnector()
        result = connector.import_file(upload.read(), file_format)
        status_code = 400 if result.get("error") else 201
        return Response(result, status=status_code)


@extend_schema(responses={200: JobSourceHealthSerializer(many=True)})
class ConnectorHealthView(APIView):
    """Monitoring dashboard data: connector status, sync history, error rates."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        sources = JobSource.objects.all().values(
            "name", "slug", "source_type", "is_enabled", "health_status",
            "last_success_at", "last_failure_at", "last_failure_reason",
            "avg_response_time_ms", "success_rate",
        )
        return Response(list(sources))
