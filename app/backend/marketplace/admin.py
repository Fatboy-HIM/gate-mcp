from django.contrib import admin

from .models import AdvisorProfile, Credential, Engagement, Firm, Review, ReviewReport

for m in (Firm, AdvisorProfile, Credential, Engagement, Review, ReviewReport):
    admin.site.register(m)
