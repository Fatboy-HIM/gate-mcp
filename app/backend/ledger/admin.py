from django.contrib import admin

from . import models

for m in (models.Workspace, models.Membership, models.Account, models.NafemRate):
    admin.site.register(m)


@admin.register(models.AuditEntry)
class AuditAdmin(admin.ModelAdmin):
    """Read-only: the audit trail is evidence."""
    list_display = ("workspace", "seq", "ts", "actor", "action")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(models.DataRequest)
class DataRequestAdmin(admin.ModelAdmin):
    """The controller's inbox for requests about personal data. Reply in `response` and set the status."""
    list_display = ("created_at", "username", "kind", "status", "closed_at")
    list_filter = ("status", "kind")
    readonly_fields = ("user", "username", "kind", "detail", "created_at")


@admin.register(models.SecurityEvent)
class SecurityEventAdmin(admin.ModelAdmin):
    list_display = ("at", "username", "kind", "ip")
    list_filter = ("kind",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
