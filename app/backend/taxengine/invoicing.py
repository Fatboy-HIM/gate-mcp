"""Invoice arithmetic and the NRS Invoice Reference Number (IRN).

Pure functions, Decimal only, like the rest of the engine.

VAT. The standard rate is 7.5%, set by the Nigeria Tax Act 2025, s.148, and used in NRS Information
Circular 2026/05 (VAT, 29 June 2026), Illustration 6. Exempt supplies (s.186) and zero-rated supplies
(s.187) carry no VAT; they are kept apart because a VAT return reports them separately. A supply on which
VAT is suspended (Thirteenth Schedule: the Minister may delay or suspend VAT on some goods by gazetted order)
also carries no VAT while the suspension lasts, and is kept as its own category for the same reason.
Input VAT is recoverable only on purchases used for taxable supplies (s.156(5)); a zero-rated supplier may
ask for a refund (s.156(4)); an exempt supplier recovers nothing. The Act does not say how input VAT on a
suspended supply is treated, so input_vat_recoverable returns None for it: an accountant decides.

Rounding. Each line's net amount is rounded to the kobo. VAT is then worked out once per VAT category on
the sum of those nets, and rounded once. Rounding VAT on every line and adding the results can drift by a
kobo or more on long invoices; working per category is the usual UBL convention and keeps the VAT on the
invoice equal to rate x taxable amount. NRS publishes no rounding rule (checked 20 Dec 2026), and some
accredited providers add up VAT taken from each line instead, so confirm the method with the chosen
partner: the two can differ by a kobo.

IRN. NRS builds the IRN from the invoice number, the business's Service ID and the issue date, joined with
hyphens, for example INV001-94ND90NR-20240611 (NRS MBS Technical Description, v1.0). The hyphen is the
separator, so the invoice number here is limited to letters and digits. That is stricter than NRS may be;
confirm against NRS's naming convention page and the partner's sandbox before relaxing it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from .money import dec, mul, to_kobo

VAT_STANDARD_RATE = dec("0.075")  # Nigeria Tax Act 2025 s.148; NRS Information Circular 2026/05, Illustration 6

STANDARD = "standard"
ZERO_RATED = "zero_rated"
EXEMPT = "exempt"
SUSPENDED = "suspended"
VAT_CATEGORIES = (STANDARD, ZERO_RATED, EXEMPT, SUSPENDED)

# NRS invoice type codes, from NRS's own invoice-types list: 381 commercial invoice, 380 credit note, 384 debit note.
# These differ from the UN/EDIFACT 1001 list (where 380 is an invoice and 381 a credit note); follow NRS.
INVOICE = "381"
CREDIT_NOTE = "380"
DEBIT_NOTE = "384"
INVOICE_TYPES = (INVOICE, CREDIT_NOTE, DEBIT_NOTE)

_NUMBER = re.compile(r"^[A-Za-z0-9]{1,30}$")
_SERVICE_ID = re.compile(r"^[A-Za-z0-9]{8}$")
_IRN = re.compile(r"^([A-Za-z0-9]{1,30})-([A-Za-z0-9]{8})-(\d{8})$")


class InvoiceError(ValueError):
    """An invoice input that cannot be right. The message is safe to show a person."""


def vat_rate(category, standard_rate=VAT_STANDARD_RATE):
    if category == STANDARD:
        return dec(standard_rate)
    if category in (ZERO_RATED, EXEMPT, SUSPENDED):
        return dec("0")
    raise InvoiceError("Unknown VAT category %r." % (category,))


def input_vat_recoverable(category):
    """Can input VAT on purchases used for this kind of supply be recovered? True, False, or None where the Act is silent."""
    if category in (STANDARD, ZERO_RATED):
        return True
    if category == EXEMPT:
        return False
    if category == SUSPENDED:
        return None
    raise InvoiceError("Unknown VAT category %r." % (category,))


@dataclass(frozen=True)
class Line:
    quantity: object
    unit_price: object
    vat_category: str = STANDARD
    discount: object = "0"  # an amount off this line, before VAT


@dataclass(frozen=True)
class LineResult:
    net: object        # quantity x unit price - discount, rounded to the kobo
    vat_category: str
    vat_rate: object


@dataclass(frozen=True)
class Totals:
    lines: tuple
    net_total: object                  # sum of line nets (UBL: line extension amount)
    vat_by_category: dict = field(default_factory=dict)  # category -> (taxable amount, VAT)
    vat_total: object = None
    payable: object = None             # net + VAT


def line_net(line: Line, standard_rate=VAT_STANDARD_RATE) -> LineResult:
    qty, price, disc = dec(line.quantity), dec(line.unit_price), dec(line.discount)
    if qty <= 0:
        raise InvoiceError("Quantity must be more than zero.")
    if price < 0:
        raise InvoiceError("Unit price can't be negative.")
    if disc < 0:
        raise InvoiceError("Discount can't be negative.")
    gross = mul(qty, price)
    if disc > gross:
        raise InvoiceError("Discount can't be more than the line amount.")
    rate = vat_rate(line.vat_category, standard_rate)
    return LineResult(net=to_kobo(gross - disc), vat_category=line.vat_category, vat_rate=rate)


def invoice_totals(lines, standard_rate=VAT_STANDARD_RATE) -> Totals:
    """Totals for one invoice, credit note or debit note. Amounts are always positive: the type code,
    not the sign, says whether a document reduces or increases what the buyer owes."""
    if not lines:
        raise InvoiceError("An invoice needs at least one line.")
    results = tuple(line_net(l, standard_rate) for l in lines)
    by_cat = {}
    for r in results:
        taxable, _ = by_cat.get(r.vat_category, (dec("0"), None))
        by_cat[r.vat_category] = (taxable + r.net, r.vat_rate)
    vat_by_category = {cat: (taxable, to_kobo(mul(taxable, rate))) for cat, (taxable, rate) in by_cat.items()}
    net_total = sum((r.net for r in results), dec("0"))
    vat_total = sum((v for _, v in vat_by_category.values()), dec("0"))
    return Totals(lines=results, net_total=net_total, vat_by_category=vat_by_category, vat_total=vat_total, payable=net_total + vat_total)


def check_invoice_number(number: str) -> str:
    if not isinstance(number, str) or not _NUMBER.match(number):
        raise InvoiceError("Invoice numbers use letters and digits only, up to 30 characters, for example INV0001.")
    return number


def check_service_id(service_id: str) -> str:
    if not isinstance(service_id, str) or not _SERVICE_ID.match(service_id):
        raise InvoiceError("The NRS Service ID is 8 letters or digits, as shown in your IRN template on the NRS portal.")
    return service_id.upper()


def build_irn(number: str, service_id: str, issue_date: date) -> str:
    """INV001 + 94ND90NR + 11 June 2024 -> INV001-94ND90NR-20240611."""
    if not isinstance(issue_date, date):
        raise InvoiceError("The issue date must be a date.")
    return "%s-%s-%s" % (check_invoice_number(number), check_service_id(service_id), issue_date.strftime("%Y%m%d"))


def parse_irn(irn: str):
    """Split an IRN into (number, service ID, issue date). Raises InvoiceError if it is not well formed."""
    m = _IRN.match(irn or "")
    if not m:
        raise InvoiceError("That is not a well-formed IRN.")
    number, service_id, ymd = m.groups()
    try:
        issued = date(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:]))
    except ValueError:
        raise InvoiceError("The date inside that IRN is not a real date.") from None
    return number, service_id.upper(), issued
