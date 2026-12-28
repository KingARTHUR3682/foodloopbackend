from .models import Notification


def unread_notifications(request):
    if (
        not request.user.is_authenticated
        or not request.user.is_active
    ):
        return {
            "unread_notification_count": 0
        }

    count = Notification.objects.filter(
        user=request.user,
        is_read=False,
    ).count()

    return {
        "unread_notification_count": count
    }
