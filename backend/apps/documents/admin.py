from django.contrib import admin

from apps.documents.models import Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("original_filename", "patient", "status", "size_bytes", "created_at")
    list_filter = ("status", "organization")
    search_fields = ("original_filename", "storage_key")
    readonly_fields = ("storage_key", "checksum", "created_at", "updated_at", "uploaded_at")
