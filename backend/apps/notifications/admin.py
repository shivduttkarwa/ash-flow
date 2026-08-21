from django.contrib import admin

from apps.notifications.models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = (
        "notification_type",
        "channel",
        "status",
        "recipient_user",
        "recipient_patient",
        "created_at",
    )
    list_filter = ("channel", "status", "notification_type", "organization")
    search_fields = ("subject", "to_email", "to_phone")
    readonly_fields = ("created_at", "updated_at", "sent_at", "read_at", "attempts")
