from django.contrib import admin

from apps.submissions.models import Submission, SubmissionDraft


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = ("patient", "form_version", "revision", "status", "submitted_at")
    list_filter = ("status", "organization")
    search_fields = ("patient__patient_number", "patient__last_name")
    readonly_fields = ("answers", "created_at", "updated_at", "submitted_at")

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        # Submissions are evidence: they are never edited through the admin.
        return False


@admin.register(SubmissionDraft)
class SubmissionDraftAdmin(admin.ModelAdmin):
    list_display = ("assignment", "patient", "last_saved_at", "save_count")
    readonly_fields = ("answers", "created_at", "updated_at")
