from django.conf import settings


def navigation(request):
    user = getattr(request, "user", None)
    return {
        "demo_mode": settings.DEMO_MODE,
        "unread": user.notices.filter(read=False).count() if user and user.is_authenticated else 0,
    }
