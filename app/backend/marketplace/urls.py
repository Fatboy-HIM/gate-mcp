from django.urls import path

from . import views as v

urlpatterns = [
    path("marketplace/options/", v.options),
    path("marketplace/advisors/", v.advisors),
    path("marketplace/advisors/<int:aid>/", v.advisor_detail),
    path("marketplace/firms/<int:fid>/", v.firm_detail),
    path("marketplace/me/", v.me),
    path("marketplace/me/credentials/", v.me_credentials),
    path("marketplace/me/credentials/<int:cid>/", v.me_credential),
    path("marketplace/me/requests/", v.me_requests),
    path("marketplace/me/requests/<int:eid>/<str:action>/", v.me_request_action),
    path("marketplace/me/reviews/<int:rid>/reply/", v.me_review_reply),
    path("marketplace/me/<str:action>/", v.me_publish),
    path("marketplace/reviews/<int:rid>/report/", v.review_report),
    path("marketplace/staff/checks/", v.staff_checks),
    path("marketplace/staff/credentials/<int:cid>/", v.staff_credential),
    path("marketplace/staff/firms/<int:fid>/frc/", v.staff_firm_frc),
    path("marketplace/staff/reviews/<int:rid>/hide/", v.staff_review_hide),
    path("workspaces/<int:pk>/marketplace/requests/", v.ws_requests),
    path("workspaces/<int:pk>/marketplace/requests/<int:eid>/<str:action>/", v.ws_request_action),
]
