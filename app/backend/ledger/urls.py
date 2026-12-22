from django.urls import path

from . import views as v
from . import views_more as m
from . import views_compliance as c
from . import views_security as s

urlpatterns = [
    path("auth/csrf/", v.csrf),
    path("auth/login/", s.login_view),
    path("auth/login/code/", s.login_code_view),
    path("auth/reauth/", s.reauth),
    path("auth/password/", s.change_password),
    path("auth/logout/", v.logout_view),
    path("auth/me/", v.me),
    path("rates/", v.import_rates),
    path("workspaces/", v.workspaces),
    path("workspaces/<int:pk>/", v.workspace_detail),
    path("workspaces/<int:pk>/transactions/", v.transactions),
    path("workspaces/<int:pk>/statement-import/", v.statement_import),
    path("workspaces/<int:pk>/debit-suggestions/", v.debit_suggestions),
    path("workspaces/<int:pk>/review/", v.review),
    path("workspaces/<int:pk>/review/batch/", v.review_batch),
    path("workspaces/<int:pk>/matches/", v.link_one),
    path("workspaces/<int:pk>/sales/<int:tx>/credits/", v.sale_credits),
    path("workspaces/<int:pk>/rewards/<int:tx>/value/", v.reward_value),
    path("workspaces/<int:pk>/gains/", v.gains),
    path("workspaces/<int:pk>/rates/", v.rates),
    path("workspaces/<int:pk>/balance-proof/", v.balance_proof),
    path("workspaces/<int:pk>/balance-proof/statement/", v.statement),
    path("workspaces/<int:pk>/balance-proof/explain/", v.explain),
    path("workspaces/<int:pk>/balance-proof/attest/", v.attest),
    path("workspaces/<int:pk>/signoff/<str:step>/", v.signoff),
    path("workspaces/<int:pk>/rules/confirm/", v.confirm_rules),
    path("workspaces/<int:pk>/audit/", v.audit_log),
    # accountant's own area
    path("workspaces/<int:pk>/accountant/", m.accountant_overview),
    path("workspaces/<int:pk>/accountant/notes/", m.accountant_notes),
    # settings tools
    path("workspaces/<int:pk>/team/", m.team),
    path("workspaces/<int:pk>/invitations/", m.invitations),
    path("workspaces/<int:pk>/invitations/<int:iid>/cancel/", m.invitation_cancel),
    path("invitations/<int:iid>/<str:answer>/", m.invitation_answer),
    path("workspaces/<int:pk>/team/<int:mid>/", m.team_member),
    path("workspaces/<int:pk>/accounts/", m.accounts),
    path("workspaces/<int:pk>/accounts/<int:aid>/", m.account_detail),
    path("workspaces/<int:pk>/export/", m.export),
    path("rates/summary/", m.rates_summary),
    path("privacy/requests/", m.data_requests),
    path("health/", m.health),
    # staff tools for the company's data protection duties
    path("staff/breaches/", c.breaches),
    path("staff/breaches/<int:bid>/", c.breach_detail),
    path("staff/data-requests/", c.data_requests),
    path("staff/data-requests/<int:rid>/reply/", c.data_request_reply),
    path("staff/data-requests/<int:rid>/erase/", c.data_request_erase),
    path("staff/retention/", c.retention_report),
    path("staff/workspaces/<int:pk>/legal-hold/", c.legal_hold),
    # account security
    path("security/", s.security_status),
    path("security/email/", s.email_send),
    path("security/email/verify/", s.email_verify),
    path("security/phone/", s.phone_send),
    path("security/phone/verify/", s.phone_verify),
    path("security/mfa/start/", s.mfa_start),
    path("security/mfa/confirm/", s.mfa_confirm),
    path("security/mfa/recovery/", s.mfa_recovery),
    path("security/mfa/disable/", s.mfa_disable),
]
