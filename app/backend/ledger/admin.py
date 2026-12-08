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
