from django.contrib import admin

from apps.forms.models import FormTemplate, FormVersion


class FormVersionInline(admin.TabularInline):
    model = FormVersion
    extra = 0
    fields = ("version", "status", "published_at", "summary")
    readonly_fields = ("version", "status", "published_at", "summary")
    show_change_link = True


@admin.register(FormTemplate)
class FormTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "organization", "status", "created_at")
    list_filter = ("status", "organization")
    search_fields = ("name", "slug")
    inlines = [FormVersionInline]


@admin.register(FormVersion)
class FormVersionAdmin(admin.ModelAdmin):
    list_display = ("template", "version", "status", "published_at")
    list_filter = ("status", "organization")
    search_fields = ("template__name",)
    readonly_fields = ("summary", "created_at", "updated_at")

    def has_change_permission(self, request, obj=None) -> bool:
        # Published versions are immutable, including from the admin.
        if obj is not None and obj.status == "PUBLISHED":
            return False
        return super().has_change_permission(request, obj)
