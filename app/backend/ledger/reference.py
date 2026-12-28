"""Reference lists that the app shows beside a person's records. Each list says where it came from and when it was checked.

These are facts about the outside world, so they go stale. Each entry carries the source it rests on, and the screens show the
"checked on" date, so nobody mistakes a list for a live register.
"""
from datetime import date

# ── Which state tax office takes an individual's return ──
# Nigeria Tax Administration Act 2025, s.3(2)(a) and the First Schedule, paras 2, 6 and 7: a resident individual's income tax is
# administered by the tax authority of the state (or the FCT) where they had their place, or principal place, of residence on
# 1 January of the year. A hotel or other temporary lodging is not a place of residence (para 12). Non-residents and members of
# the armed forces file with the NRS instead (s.3(1)(a)).
RESIDENCE_RULE = ("Your return goes to the tax office of the state where you lived on 1 January of the tax year "
                  "(Nigeria Tax Administration Act 2025, s.3(2)(a) and First Schedule).")
STATES_CHECKED_ON = date(2026, 12, 28)

# (code, state, tax office, website). Only Lagos and the FCT were confirmed against the office's own material on the checked
# date; every other office name follows the usual "<State> State Internal Revenue Service" form or a list published by a bank
# (secondary), so the app tells the person to confirm it with the state before filing.
_STATES = [
    ("AB", "Abia", "Abia State Internal Revenue Service", ""),
    ("AD", "Adamawa", "Adamawa State Internal Revenue Service", ""),
    ("AK", "Akwa Ibom", "Akwa Ibom State Internal Revenue Service", ""),
    ("AN", "Anambra", "Anambra State Internal Revenue Service", ""),
    ("BA", "Bauchi", "Bauchi State Internal Revenue Service", ""),
    ("BY", "Bayelsa", "Bayelsa State Board of Internal Revenue", ""),
    ("BE", "Benue", "Benue State Internal Revenue Service", ""),
    ("BO", "Borno", "Borno State Internal Revenue Service", ""),
    ("CR", "Cross River", "Cross River State Internal Revenue Service", ""),
    ("DE", "Delta", "Delta State Internal Revenue Service", ""),
    ("EB", "Ebonyi", "Ebonyi State Internal Revenue Service", ""),
    ("ED", "Edo", "Edo State Internal Revenue Service", ""),
    ("EK", "Ekiti", "Ekiti State Internal Revenue Service", ""),
    ("EN", "Enugu", "Enugu State Internal Revenue Service", ""),
    ("GO", "Gombe", "Gombe State Internal Revenue Service", ""),
    ("IM", "Imo", "Imo State Internal Revenue Service", ""),
    ("JI", "Jigawa", "Jigawa State Internal Revenue Service", ""),
    ("KD", "Kaduna", "Kaduna State Internal Revenue Service", ""),
    ("KN", "Kano", "Kano State Internal Revenue Service", ""),
    ("KT", "Katsina", "Katsina State Internal Revenue Service", ""),
    ("KE", "Kebbi", "Kebbi State Internal Revenue Service", ""),
    ("KO", "Kogi", "Kogi State Internal Revenue Service", ""),
    ("KW", "Kwara", "Kwara State Internal Revenue Service", ""),
    ("LA", "Lagos", "Lagos State Internal Revenue Service (LIRS)", "https://lirs.net"),
    ("NA", "Nasarawa", "Nasarawa State Internal Revenue Service", ""),
    ("NI", "Niger", "Niger State Internal Revenue Service", ""),
    ("OG", "Ogun", "Ogun State Internal Revenue Service", ""),
    ("ON", "Ondo", "Ondo State Internal Revenue Service", ""),
    ("OS", "Osun", "Osun State Internal Revenue Service", ""),
    ("OY", "Oyo", "Oyo State Board of Internal Revenue", ""),
    ("PL", "Plateau", "Plateau State Internal Revenue Service", ""),
    ("RI", "Rivers", "Rivers State Board of Internal Revenue", ""),
    ("SO", "Sokoto", "Sokoto State Internal Revenue Service", ""),
    ("TA", "Taraba", "Taraba State Board of Internal Revenue", ""),
    ("YO", "Yobe", "Yobe State Internal Revenue Service", ""),
    ("ZA", "Zamfara", "Zamfara State Internal Revenue Service", ""),
    ("FC", "Federal Capital Territory", "FCT Internal Revenue Service (FCT-IRS)", "https://fctirs.gov.ng"),
]
CONFIRMED_STATES = {"LA", "FC"}
STATES = {code: {"code": code, "state": s, "office": o, "website": w, "confirmed": code in CONFIRMED_STATES} for code, s, o, w in _STATES}
STATE_CHOICES = [(code, s) for code, s, _, _ in _STATES]


def tax_office(code):
    return STATES.get(code)


# ── SEC Nigeria registration of virtual-asset platforms ──
# Investments and Securities Act 2025: virtual and digital assets are securities, and operating a digital asset exchange or VASP
# in Nigeria without SEC registration is unlawful (SEC statement, Abuja, 10 December 2026). Approval in principle under the
# Accelerated Regulatory Incubation Program (ARIP) "is not a final licence" (SEC circulars, July 2026).
SEC_CHECKED_ON = date(2026, 12, 28)
SEC_STATUS_LABELS = {
    "registered": "Registered with SEC Nigeria",
    "approval_in_principle": "SEC approval in principle (ARIP), not yet fully registered",
    "not_registered": "Not registered with SEC Nigeria",
    "not_found": "No SEC registration found",
}
# key: (name shown, status, date or None, source)
_PLATFORMS = [
    ("quidax", "Quidax", "registered", date(2026, 12, 10), "SEC statement of 10 Dec 2026 (full registration as a digital asset exchange)"),
    ("luno", "Luno", "registered", date(2026, 12, 10), "SEC statement of 10 Dec 2026 (Luno FinTech Nigeria Limited)"),
    ("blockchain_com", "Blockchain.com", "registered", date(2026, 12, 10), "SEC statement of 10 Dec 2026 (BC Access (Nigeria) Limited)"),
    ("busha", "Busha", "approval_in_principle", None, "SEC Registered FinTech Operators page (ARIP)"),
    ("kucoin", "KuCoin", "approval_in_principle", date(2026, 7, 3), "SEC ARIP circular published 3 Jul 2026 (KuCoin Nigeria Ltd)"),
    ("trovotech", "Trovotech", "approval_in_principle", date(2026, 7, 2), "SEC ARIP circular of 2 Jul 2026"),
    ("bitbarter", "Bitbarter", "approval_in_principle", date(2026, 7, 2), "SEC ARIP circular of 2 Jul 2026"),
    ("binance", "Binance", "not_registered", date(2023, 7, 28), "SEC warning of 28 Jul 2023: not registered or regulated by the Commission"),
    ("bybit", "Bybit", "not_found", None, "Not in the SEC pages checked"),
    ("bitget", "Bitget", "not_found", None, "Not in the SEC pages checked"),
    ("okx", "OKX", "not_found", None, "Not in the SEC pages checked"),
    ("roqqu", "Roqqu", "not_found", None, "Not in the SEC pages checked"),
    ("breet", "Breet", "not_found", None, "Not in the SEC pages checked"),
    ("yellow_card", "Yellow Card", "not_found", None, "Reported by the press as admitted to ARIP in Aug 2026; no SEC notice found"),
]
PLATFORMS = {k: {"key": k, "name": n, "status": st, "status_label": SEC_STATUS_LABELS[st], "since": d, "source": src,
                 "checked_on": SEC_CHECKED_ON} for k, n, st, d, src in _PLATFORMS}
PLATFORM_CHOICES = [(k, n) for k, n, *_ in _PLATFORMS]


def platform(key):
    return PLATFORMS.get(key)


# ── When e-invoicing applies, by turnover ──
# NRS public notice on the e-invoicing (Merchant-Buyer Solution) roll-out, as summarised by KPMG Nigeria (Feb 2026). The NRS
# notice itself was not found online on 28 Dec 2026, so the app labels these dates as a secondary source. Legal basis: Nigeria
# Tax Administration Act 2025 s.23 (electronic fiscal system); s.104 sets the penalty for not using it.
EINVOICING_SOURCE = "NRS public notice on e-invoicing roll-out, as summarised by KPMG Nigeria (Feb 2026); NTAA 2025 s.23"
EINVOICING_BANDS = {
    "large": {"label": "Turnover above ₦5 billion", "go_live": None, "go_live_note": "Already live", "enforcement": "April to June 2026"},
    "medium": {"label": "Turnover ₦1 billion to ₦5 billion", "go_live": date(2026, 7, 1), "go_live_note": "", "enforcement": "January to March 2027"},
    "emerging": {"label": "Turnover below ₦1 billion", "go_live": date(2027, 7, 1), "go_live_note": "", "enforcement": "January to March 2028"},
}
TURNOVER_BAND_CHOICES = [(k, v["label"]) for k, v in EINVOICING_BANDS.items()]
