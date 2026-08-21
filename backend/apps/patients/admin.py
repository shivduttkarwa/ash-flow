from django.contrib import admin

from apps.patients.models import AccessChallenge, Patient, PatientAccess, PatientNote


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ("patient_number", "full_name", "organization", "status", "created_at")
    list_filter = ("status", "organization")
    search_fields = ("patient_number", "first_name", "last_name", "email", "phone")
    readonly_fields = ("created_at", "updated_at", "archived_at")


@admin.register(PatientAccess)
class PatientAccessAdmin(admin.ModelAdmin):
    list_display = ("patient", "delivery_channel", "expires_at", "revoked_at", "use_count")
    list_filter = ("delivery_channel", "organization")
    search_fields = ("patient__patient_number", "patient__last_name")
    readonly_fields = ("token_hash", "created_at", "updated_at", "last_used_at", "use_count")


@admin.register(AccessChallenge)
class AccessChallengeAdmin(admin.ModelAdmin):
    list_display = ("access", "channel", "expires_at", "attempts", "consumed_at")
    readonly_fields = ("code_hash", "created_at", "updated_at")


@admin.register(PatientNote)
class PatientNoteAdmin(admin.ModelAdmin):
    list_display = ("patient", "author", "created_at")
    search_fields = ("patient__patient_number", "body")
