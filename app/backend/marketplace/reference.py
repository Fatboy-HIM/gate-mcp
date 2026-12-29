"""Fixed lists the marketplace uses, and the rules that tie a service to the qualification it needs.

Why some services need a particular check (research notes in docs/research/marketplace/rules-2026-12-29.md):
  * audit and assurance: the FRC's National Audit and Assurance Firms Register has been live since 1 April 2026, and the FRC
    says an audit or assurance engagement by a firm not on it is invalid. So "audit" shows only for a firm whose FRC listing
    staff have checked.
  * filing a tax return for someone: NTAA 2025 s.33 treats a return as properly filed only when the taxpayer or an
    accredited tax agent files it (SimmonsCooper Partners, 9 Feb 2026; the accreditation rules are still to be prescribed).
    So "tax_filing" shows only for someone with a checked CITN membership or a checked tax agent accreditation.
  * titles: the ANAN Act s.17(2) and CITN Act s.19(2) make it an offence for a non-member to use the body's title, and the
    marketplace treats every body's titles (ICAN's ACA and FCA too) the same way: a title shows only once its membership is checked.
"""

BODIES = [
    ("ICAN", "Institute of Chartered Accountants of Nigeria"),
    ("ANAN", "Association of National Accountants of Nigeria"),
    ("CITN", "Chartered Institute of Taxation of Nigeria"),
    ("TAX_AGENT", "Accredited tax agent"),
    ("ACCA", "ACCA (UK)"),
    ("ICAEW", "ICAEW (UK)"),
    ("CIMA", "CIMA"),
    ("OTHER", "Other professional body"),
]
BODY_LABEL = dict(BODIES)

# Titles a checked membership may show. Only these, so nobody types a title the body does not award.
TITLES = {
    "ICAN": ["ACA", "FCA"],
    "ANAN": ["CNA", "FCNA"],
    "CITN": ["ACTI", "FCTI"],
    "TAX_AGENT": [""],
    "ACCA": ["ACCA", "FCCA"],
    "ICAEW": ["ACA", "FCA"],
    "CIMA": ["ACMA", "FCMA"],
    "OTHER": [""],
}

SERVICES = [
    ("bookkeeping", "Bookkeeping and monthly accounts"),
    ("tax_advice", "Tax advice and planning"),
    ("tax_filing", "Prepare and file my tax return"),
    ("crypto_p2p", "Crypto and P2P trading records"),
    ("payroll", "Payroll and PAYE"),
    ("vat_einvoicing", "VAT and NRS e-invoicing"),
    ("year_end", "Year-end accounts and financial statements"),
    ("audit", "Statutory audit or assurance"),
    ("business_setup", "Business registration and setup"),
    ("proof_of_funds", "Proof of funds and bank statements review"),
]
SERVICE_LABEL = dict(SERVICES)

CLIENT_TYPES = [
    ("personal", "Salary and personal investments"),
    ("freelancer", "Freelancer or remote worker"),
    ("trader", "Trader or P2P merchant"),
    ("business", "Small business"),
    ("company", "Larger company"),
]
CLIENT_TYPE_LABEL = dict(CLIENT_TYPES)

LANGUAGES = [("en", "English"), ("pcm", "Nigerian Pidgin"), ("yo", "Yoruba"), ("ig", "Igbo"), ("ha", "Hausa"), ("fr", "French")]
LANGUAGE_LABEL = dict(LANGUAGES)

# A checked credential is good for this long, then it is checked again (ANAN and ICAN practising licences renew yearly).
CREDENTIAL_VALID_DAYS = 365


def service_requirement(code):
    """What a profile must have, beyond offering the service, before it can be listed for it. None means nothing extra."""
    if code == "audit":
        return "frc_firm"
    if code == "tax_filing":
        return "tax_agent"
    return None
