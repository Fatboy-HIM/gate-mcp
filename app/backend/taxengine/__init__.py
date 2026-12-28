"""Cee Ledger tax engine.

Pure Python, no Django imports, no floats. Every function takes plain values and returns plain
values, so the same code runs in the API, in batch jobs and in tests.

The rules implemented here follow NRS Information Circular 2026/21 (Guidelines on the Taxation of
Virtual Assets, 31 July 2026). Paragraph numbers are cited where a rule is applied. Items the
circular leaves open are exposed as parameters, never hard-coded: see docs/research/phase5.
"""
from .money import dec, to_kobo, div, mul  # noqa: F401
from .rates import RateTable, MissingRate, ResolvedRate  # noqa: F401
from .gains import (  # noqa: F401
    Method, Acquisition, Disposal, Computation, DisposalResult, LotUse,
    purchase, received_with_fmv, compute,
)
from .annual import net_by_year, apply_loss_carry_forward, YearNet, YearTax  # noqa: F401
from .bands import BANDS_NTA_2025, tax_on, TaxResult  # noqa: F401
from .withholding import (  # noqa: F401
    WHT_DISPOSAL_RATE, WHT_INCOME_RATE, STAMP_DUTY_RATE, WHT_CATEGORIES, RATE_SCHEDULE, DatedRate,
    expected_disposal_wht, disposal_wht, reconcile_wht, net_units_after_stamp_duty, rate_on, receipt_gaps,
)
from .matching import score_candidate, plan_exact_matches, Candidate, Money, suggest_debit_labels, LABEL_BUY, LABEL_CHARGES, LABEL_OWN  # noqa: F401
from .proof import prove, proof_signature, Proof  # noqa: F401
from .integrity import canonical_json, fingerprint, chain_hash, verify_chain, GENESIS  # noqa: F401
from .invoicing import (  # noqa: F401
    VAT_STANDARD_RATE, VAT_CATEGORIES, INVOICE_TYPES, InvoiceError, Line, Totals,
    invoice_totals, input_vat_recoverable, build_irn, parse_irn, check_invoice_number, check_service_id,
)
