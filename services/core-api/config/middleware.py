from django.db import connection
from django.http import JsonResponse
from django.core.cache import cache


class KubernetesHealthCheckMiddleware:
    """
    Answers kubelet readiness/liveness probes at /healthz/ before CommonMiddleware
    validates the Host header (since kubelet sends the dynamic Pod CNI IP as Host).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path in ("/healthz", "/healthz/"):
            db_ok = False
            redis_ok = False
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT 1;")
                db_ok = True
            except Exception:
                pass

            try:
                cache.set("_k8s_healthz", "1", timeout=5)
                redis_ok = cache.get("_k8s_healthz") == "1"
            except Exception:
                pass

            status_code = 200 if (db_ok and redis_ok) else 503
            return JsonResponse(
                {"service": "core-api", "postgres": db_ok, "redis": redis_ok},
                status=status_code,
            )

        return self.get_response(request)