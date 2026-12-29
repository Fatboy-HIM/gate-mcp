from django.conf import settings
from django.contrib import admin
from django.urls import include, path

urlpatterns = [path("api/", include("ledger.urls")), path("api/", include("marketplace.urls"))]
if settings.DEBUG:  # the admin has no sign-in limits, no second step and no idle timeout, so it is not served in production
    urlpatterns.insert(0, path("admin/", admin.site.urls))
