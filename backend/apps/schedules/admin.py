from django.contrib import admin

from apps.schedules.models import FormSchedule


@admin.register(FormSchedule)
class FormScheduleAdmin(admin.ModelAdmin):
    list_display = ("name", "organization", "frequency", "is_active", "last_run_at")
    list_filter = ("frequency", "is_active", "organization")
    search_fields = ("name", "form_template__name")
    filter_horizontal = ("patients",)
