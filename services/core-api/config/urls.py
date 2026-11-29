from django.contrib import admin
from django.db import connections
from django.http import JsonResponse
from django.urls import include, path
import redis
from config.settings import env


def healthz(_request):
    db_ok = False
    redis_ok = False
    try:
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT 1;")
            db_ok = True
    except Exception:
        pass

    try:
        r = redis.from_url(env.REDIS_LOCK_URL, socket_timeout=1)
        redis_ok = bool(r.ping())
    except Exception:
        pass

    status_code = 200 if (db_ok and redis_ok) else 503
    return JsonResponse(
        {"service": "core-api", "db": db_ok, "redis": redis_ok},
        status=status_code,
    )


urlpatterns = [
    path("admin/", admin.site.urls),
    path("healthz/", healthz, name="healthz"),
    path("api/v1/iam/", include("apps.iam.urls")),
    path("api/v1/clinical/", include("apps.clinical.urls")),
    path("api/v1/billing/", include("apps.billing.urls")),
]
