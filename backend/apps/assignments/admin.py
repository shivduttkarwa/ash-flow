from django.contrib import admin

from apps.assignments.models import FormAssignment


@admin.register(FormAssignment)
class FormAssignmentAdmin(admin.ModelAdmin):
    list_display = ("patient", "form_template", "status", "due_at", "assigned_at")
    list_filter = ("status", "priority", "organization")
    search_fields = ("patient__patient_number", "patient__last_name", "form_template__name")
    readonly_fields = ("created_at", "updated_at", "period_key")
    autocomplete_fields = ("patient",)
