from django.urls import path

from . import views as v

urlpatterns = [
    path("auth/csrf/", v.csrf),
    path("auth/login/", v.login_view),
    path("auth/logout/", v.logout_view),
    path("auth/me/", v.me),
    path("rates/", v.import_rates),
    path("workspaces/", v.workspaces),
    path("workspaces/<int:pk>/", v.workspace_detail),
    path("workspaces/<int:pk>/transactions/", v.transactions),
    path("workspaces/<int:pk>/review/", v.review),
    path("workspaces/<int:pk>/review/batch/", v.review_batch),
    path("workspaces/<int:pk>/matches/", v.link_one),
    path("workspaces/<int:pk>/gains/", v.gains),
    path("workspaces/<int:pk>/balance-proof/", v.balance_proof),
    path("workspaces/<int:pk>/balance-proof/statement/", v.statement),
    path("workspaces/<int:pk>/balance-proof/explain/", v.explain),
    path("workspaces/<int:pk>/balance-proof/attest/", v.attest),
    path("workspaces/<int:pk>/signoff/<str:step>/", v.signoff),
    path("workspaces/<int:pk>/rules/confirm/", v.confirm_rules),
    path("workspaces/<int:pk>/audit/", v.audit_log),
]
