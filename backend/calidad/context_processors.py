from django.conf import settings


def sistema(request):
    """Variables globales para las plantillas."""
    return {
        "STREAM_URL": settings.BFISH["STREAM_URL"],
        "POLLING_MS": settings.BFISH["POLLING_MS"],
        "SESION_SEGUNDOS": settings.SESSION_COOKIE_AGE,
    }
