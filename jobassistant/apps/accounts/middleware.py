from .models import AuditLog

SENSITIVE_PREFIXES = ("/api/v1/auth/", "/admin/")


class AuditLogMiddleware:
    """Logs authentication and admin actions for security review."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith(SENSITIVE_PREFIXES) and request.method in ("POST", "PUT", "PATCH", "DELETE"):
            try:
                AuditLog.objects.create(
                    user=request.user if getattr(request, "user", None) and request.user.is_authenticated else None,
                    action=f"{request.method} {request.path}",
                    path=request.path,
                    method=request.method,
                    ip_address=self._get_client_ip(request),
                    status_code=response.status_code,
                )
            except Exception:
                # Auditing must never break the request/response cycle.
                pass
        return response

    @staticmethod
    def _get_client_ip(request):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.META.get("REMOTE_ADDR")
