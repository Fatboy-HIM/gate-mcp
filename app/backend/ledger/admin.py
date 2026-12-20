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
    list_display = ("created_at", "username", "kind", "status", "due_on", "closed_at")
    list_filter = ("status", "kind")
    readonly_fields = ("user", "username", "kind", "detail", "created_at", "due_on")


@admin.register(models.BreachRecord)
class BreachAdmin(admin.ModelAdmin):
    """The breach record (NDPA s.40(8)). In production use /api/staff/breaches/, since the admin is not served."""
    list_display = ("title", "aware_at", "risk", "ndpc_due_at", "ndpc_notified_at", "people_notified_at", "closed_at")
    list_filter = ("risk",)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(models.RateChange)
class RateChangeAdmin(admin.ModelAdmin):
    list_display = ("at", "on", "old_rate", "new_rate", "new_source", "by_username")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(models.SecurityEvent)
class SecurityEventAdmin(admin.ModelAdmin):
    list_display = ("at", "username", "kind", "ip")
    list_filter = ("kind",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
