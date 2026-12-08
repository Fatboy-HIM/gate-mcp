"""Offline tests for the generic CSV fallback. All fixture rows are synthetic."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from ceeledger_sources import csv_import as ci
from ceeledger_sources.core.models import Kind, LedgerEvent, Side

from .conftest import FIXTURES

CSV = FIXTURES / "csv"
D = Decimal


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------- decimals
@pytest.mark.parametrize("text,value,unit", [
    ("1234.5", D("1234.5"), None),
    ("1,234,567.89", D("1234567.89"), None),
    ("₦1,234,567.89", D("1234567.89"), "NGN"),
    ("-₦1,000", D("-1000"), "NGN"),
    ("NGN 1 234,50", D("1234.50"), "NGN"),
    ("N5,000", D("5000"), "NGN"),
    ("1.234,56", D("1234.56"), None),
    ("1,5", D("1.5"), None),
    ("0,500", D("0.500"), None),
    ("1,234", D("1234"), None),            # thousands, documented heuristic
    ("1.234.567", D("1234567"), None),
    ("(1,000.00)", D("-1000.00"), None),
    ("0.005 BTC", D("0.005"), "BTC"),
    ("100usdt", D("100"), "USDT"),
    ("1E-8", D("1E-8"), None),
    ("+7", D("7"), None),
    ("1 000", D("1000"), None),
    (".5", D("0.5"), None),
])
def test_parse_amount_ok(text, value, unit):
    v, u = ci.parse_amount(text)
    assert v == value and isinstance(v, Decimal)
    assert u == unit


@pytest.mark.parametrize("text", ["", "-", "N/A", None, "  ", "NaN"])
def test_parse_amount_null(text):
    assert ci.parse_amount(text) == (None, None)


@pytest.mark.parametrize("text", ["abc", "1,2,3", "12,34,567", "1.2.3.4", "1..2", "Infinity"])
def test_parse_amount_rejects(text):
    with pytest.raises(ValueError):
        ci.parse_amount(text)


def test_decimal_comma_override():
    assert ci.parse_decimal("1,234", decimal_comma=True) == D("1.234")
    assert ci.parse_decimal("1.234,5", decimal_comma=True) == D("1234.5")
    assert ci.parse_decimal("1,234.5", decimal_comma=False) == D("1234.5")


def test_no_float_precision_loss():
    assert ci.parse_decimal("0.1") + ci.parse_decimal("0.2") == D("0.3")


# ---------------------------------------------------------------------------- template profile
def test_template_import_roundtrip():
    rep = ci.ImportReport()
    evs = ci.import_csv(CSV / "template_iso.csv", ci.CEELEDGER_TEMPLATE, report=rep)
    assert rep.ok and rep.imported == 3 and rep.rows_read == 3
    e1, e2, e3 = evs
    assert (e1.kind, e1.side, e1.external_id) == (Kind.P2P_ORDER, Side.BUY, "T-1")
    assert e1.ts == utc(2025, 3, 1, 10, 0)
    assert e1.base_asset == "USDT" and e1.base_qty == D("100")
    assert e1.quote_asset == "NGN" and e1.quote_qty == D("155000") and e1.price == D("1550")
    assert e1.counterparty == "synthetic_seller_a" and e1.payment_reference == "REF-0001"
    assert e2.side is Side.SELL and e2.fee_qty == D("0.1") and e2.fee_asset == "USDT"
    assert e3.kind is Kind.DEPOSIT and e3.side is None and e3.base_qty == D("0.00150000")
    assert e1.raw["id"] == "T-1"                         # original row kept
    assert e1.source == "csv" and e1.dedupe_key == ("csv", "p2p_order", "T-1")


def test_accepts_text_bytes_and_bom():
    text = (CSV / "template_iso.csv").read_text()
    a = ci.import_csv(text, ci.CEELEDGER_TEMPLATE)
    b = ci.import_csv(("﻿" + text).encode("utf-8"), ci.CEELEDGER_TEMPLATE)
    c = ci.import_csv(str(CSV / "template_iso.csv"), ci.CEELEDGER_TEMPLATE)
    assert [e.external_id for e in a] == [e.external_id for e in b] == [e.external_id for e in c]


# ---------------------------------------------------------------------------- generic, Naira, semicolons
def test_generic_naira_semicolon_dmy_proven_by_value():
    rep = ci.ImportReport()
    evs = ci.import_csv(CSV / "generic_naira_semicolon.csv", ci.GENERIC, report=rep)
    assert rep.ok and rep.date_order == "dmy"
    e1, e2, e3 = evs
    assert e1.ts == utc(2025, 11, 14, 22, 13, 20)
    assert (e1.base_asset, e1.quote_asset) == ("USDT", "NGN")
    assert e1.side is Side.BUY and e1.price == D("1550.00") and e1.quote_qty == D("155000.00")
    assert e1.fee_qty == D("0.1") and e1.fee_asset == "USDT"
    assert e2.side is Side.SELL and e2.quote_qty == D("78415.13")
    assert e3.base_qty == D("1000") and e3.quote_qty == D("1570000")
    assert rep.columns["base_qty"] == "Amount (USDT)"
    assert any("no id column" in w for w in rep.warnings)
    assert all(e.external_id.startswith("csv-") for e in evs)


def test_synthetic_ids_are_stable_and_distinguish_identical_rows():
    text = ("Date,Side,Asset,Amount,Total\n"
            "2025-01-01 10:00:00,Buy,BTC,0.1,100\n"
            "2025-01-01 10:00:00,Buy,BTC,0.1,100\n")
    a = ci.import_csv(text)
    b = ci.import_csv(text)
    assert [e.external_id for e in a] == [e.external_id for e in b]
    assert len({e.external_id for e in a}) == 2          # identical fills are both kept


def test_utc_offset_for_naive_local_times():
    prof = ci.Profile.from_mapping("lagos", {}, utc_offset_hours=1)
    text = "Date,Side,Asset,Amount,Total\n2025-01-01 10:00:00,Buy,BTC,1,5\n2025-01-01 10:00:00+00:00,Buy,BTC,1,5\n"
    e1, e2 = ci.import_csv(text, prof)
    assert e1.ts == utc(2025, 1, 1, 9, 0)                # naive WAT -> UTC
    assert e2.ts == utc(2025, 1, 1, 10, 0)               # explicit offset wins


# ---------------------------------------------------------------------------- dates
def test_ambiguous_dates_are_flagged_not_guessed():
    rep = ci.ImportReport()
    evs = ci.import_csv(CSV / "ambiguous_dates.csv", ci.GENERIC, report=rep, strict=False)
    assert evs == []
    assert rep.date_order == "ambiguous"
    assert [e.code for e in rep.errors] == ["ambiguous_date"] * 2
    assert any("NOT guessed" in w for w in rep.warnings)
    with pytest.raises(ci.CsvImportError) as ei:
        ci.import_csv(CSV / "ambiguous_dates.csv", ci.GENERIC)
    assert ei.value.report.errors[0].code == "ambiguous_date"


def test_explicit_day_first_resolves_ambiguity():
    dmy = ci.import_csv(CSV / "ambiguous_dates.csv", ci.GENERIC, day_first=True)
    mdy = ci.import_csv(CSV / "ambiguous_dates.csv", ci.GENERIC, day_first=False)
    assert dmy[0].ts == utc(2025, 2, 1, 10) and mdy[0].ts == utc(2025, 1, 2, 10)
    prof = ci.Profile.from_mapping("dm", {}, day_first=True)
    assert ci.import_csv(CSV / "ambiguous_dates.csv", prof)[1].ts == utc(2025, 4, 3, 11)


def test_ambiguity_settled_by_other_rows_and_equal_parts():
    text = "Date,Side,Asset,Amount,Total\n05/05/2025,Buy,BTC,1,1\n01/02/2025,Buy,BTC,1,1\n31/01/2025,Buy,BTC,1,1\n"
    evs = ci.import_csv(text)                            # 31/01 proves DD/MM for the whole column
    assert [e.ts.date().isoformat() for e in evs] == ["2025-05-05", "2025-02-01", "2025-01-31"]
    mdy = "Date,Side,Asset,Amount,Total\n01/02/2025,Buy,BTC,1,1\n01/31/2025,Buy,BTC,1,1\n"
    assert ci.import_csv(mdy)[0].ts.date().isoformat() == "2025-01-02"


def test_conflicting_slash_formats_flagged():
    text = "Date,Side,Asset,Amount,Total\n31/01/2025,Buy,BTC,1,1\n01/31/2025,Buy,BTC,1,1\n"
    rep = ci.ImportReport()
    ci.import_csv(text, report=rep, strict=False)
    assert rep.date_order == "conflict" and {e.code for e in rep.errors} == {"inconsistent_date_format"}


@pytest.mark.parametrize("raw,expected", [
    ("2025-03-01T10:00:00Z", utc(2025, 3, 1, 10)),
    ("2025-03-01 10:00:00.250", utc(2025, 3, 1, 10, 0, 0, 250000)),
    ("2025-03-01T11:00:00+01:00", utc(2025, 3, 1, 10)),
    ("2025/03/01 10:00", utc(2025, 3, 1, 10)),
    ("1700000000", utc(2023, 11, 14, 22, 13, 20)),
    ("1700000000123", utc(2023, 11, 14, 22, 13, 20, 123000)),
    ("14 Nov 2023 22:13:20", utc(2023, 11, 14, 22, 13, 20)),
    ("Nov 14, 2023", utc(2023, 11, 14)),
    ("14/11/2023 10:15 PM", utc(2023, 11, 14, 22, 15)),
    ("14.11.2023 22:13", utc(2023, 11, 14, 22, 13)),
])
def test_date_formats(raw, expected):
    text = f'Date,Side,Asset,Amount,Total\n"{raw}",Buy,BTC,1,1\n'
    assert ci.import_csv(text)[0].ts == expected


def test_bad_date_reported():
    rep = ci.ImportReport()
    ci.import_csv("Date,Side,Asset,Amount,Total\n2025-13-45,Buy,BTC,1,1\nsoon,Buy,BTC,1,1\n",
                  report=rep, strict=False)
    assert [e.code for e in rep.errors] == ["bad_date", "bad_date"]


# ---------------------------------------------------------------------------- buy/sell inference, kinds
def test_signed_quantities_and_explicit_kind_profile():
    prof = ci.Profile.from_mapping("signed", {}, default_kind=Kind.TRADE)
    rep = ci.ImportReport()
    evs = ci.import_csv(CSV / "preamble_signed.csv", prof, report=rep, strict=False)
    assert rep.header_line == 4 and rep.blank_rows == 1       # preamble skipped, header found
    assert len(evs) == 1 and evs[0].side is Side.SELL and evs[0].base_qty == D("0.5")
    assert [e.code for e in rep.errors] == ["cannot_infer_side"]   # +0.25 has no side: refuse to guess
    transfers = ci.import_csv(CSV / "preamble_signed.csv",
                              ci.Profile.from_mapping("t", {}, default_kind=Kind.TRANSFER))
    assert len(transfers) == 2 and all(e.side is None for e in transfers)


def test_type_column_words_map_to_kinds_and_sides():
    text = ("Date,Type,Coin,Amount\n"
            "2025-01-01 10:00:00,Deposit,BTC,1\n"
            "2025-01-01 10:01:00,Withdrawal,BTC,1\n"
            "2025-01-01 10:02:00,Staking reward,ETH,0.01\n"
            "2025-01-01 10:03:00,Naira deposit,NGN,50000\n"
            "2025-01-01 10:04:00,Sold,BTC,1\n"
            "2025-01-01 10:05:00,Convert,BTC,1\n")
    evs = ci.import_csv(text)
    assert [e.kind for e in evs] == [Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.REWARD, Kind.FIAT_DEPOSIT,
                                     Kind.TRADE, Kind.CONVERT]
    assert evs[4].side is Side.SELL


def test_pair_splitting():
    text = ("Date,Symbol,Side,Amount,Price\n2025-01-01,BTCUSDT,Buy,0.5,100\n"
            "2025-01-02,ETH-NGN,Sell,2,5000\n2025-01-03,XYZ,Buy,1,1\n")
    rep = ci.ImportReport()
    evs = ci.import_csv(text, report=rep, strict=False)
    assert (evs[0].base_asset, evs[0].quote_asset, evs[0].quote_qty) == ("BTC", "USDT", D("50.0"))
    assert (evs[1].base_asset, evs[1].quote_asset) == ("ETH", "NGN")
    assert [e.code for e in rep.errors] == ["bad_pair"]


def test_price_derived_from_total_and_defaults():
    prof = ci.Profile.from_mapping("d", {}, defaults={"quote_asset": "ngn", "network": "TRC20", "account_id": "wallet2"})
    ev = ci.import_csv("Date,Side,Asset,Amount,Total\n2025-01-01,Buy,usdt,4,6200\n", prof)[0]
    assert ev.price == D("1550") and ev.quote_asset == "NGN" and ev.base_asset == "USDT"
    assert ev.network == "TRC20" and ev.account_id == "wallet2"


# ---------------------------------------------------------------------------- per-row error report
def test_every_row_is_accounted_for():
    rep = ci.ImportReport()
    evs = ci.import_csv(CSV / "mixed_errors.csv", ci.GENERIC, report=rep, strict=False)
    assert rep.rows_read == 8 and rep.blank_rows == 1
    assert rep.imported == len(evs) == 3
    assert rep.imported + len(rep.errors) == rep.rows_read          # nothing silently dropped
    assert [(e.line, e.code) for e in rep.errors] == [
        (3, "bad_decimal"), (4, "bad_date"), (5, "unknown_type"), (6, "unknown_status"), (7, "zero_qty")]
    assert rep.errors[0].raw["Order Number"] == "A2" and rep.errors[0].column == "base_qty"
    assert [e.external_id for e in evs] == ["A1", "A1:2", "A7"]       # repeated id kept, not collapsed
    assert any("repeated in file" in w for w in rep.warnings)
    assert evs[2].status == "cancelled"
    assert len({e.dedupe_key for e in evs}) == 3


def test_strict_mode_raises_with_report():
    with pytest.raises(ci.CsvImportError) as ei:
        ci.import_csv(CSV / "mixed_errors.csv", ci.GENERIC)
    assert len(ei.value.report.errors) == 5 and ei.value.report.imported == 3


def test_short_row_reported():
    rep = ci.ImportReport()
    ci.import_csv("Date,Side,Asset,Amount\n2025-01-01,Buy\n", report=rep, strict=False)
    assert [e.code for e in rep.errors] == ["bad_row_width"]


def test_unusable_headers_raise_with_help():
    with pytest.raises(ci.CsvImportError, match="could not find columns"):
        ci.import_csv("foo,bar\n1,2\n", ci.GENERIC)
    with pytest.raises(ci.CsvImportError, match="empty"):
        ci.import_csv("\n\n", ci.GENERIC)


def test_from_mapping_explicit_columns():
    prof = ci.Profile.from_mapping("custom", {"ts": "When", "base_qty": "Units", "base_asset": "Token",
                                              "side": "Direction"})
    ev = ci.import_csv("When,Token,Units,Direction\n2025-01-01,BTC,2,BUY\n", prof)[0]
    assert ev.base_qty == D("2") and ev.side is Side.BUY
    with pytest.raises(ValueError):
        ci.Profile.from_mapping("bad", {"nonsense": "x"})


# ---------------------------------------------------------------------------- presets / detection
def test_presets_require_provenance():
    for p in ci.PRESETS.values():                        # every shipped preset is confirmed
        assert p.confirmed_url.startswith("https://") and p.confirmed_on
    with pytest.raises(ValueError):
        ci.register_preset(ci.Profile(name="x", source="x", columns={"ts": ("t",)}))
    with pytest.raises(ValueError):
        ci.register_preset(ci.Profile(name="x", source="x", columns={"ts": ("t",)},
                                      confirmed_url="https://example.invalid/help"))


def test_register_preset_roundtrip_and_detection_prefers_preset():
    prof = ci.Profile(name="synthetic_preset", source="synth", columns=dict(ci.GENERIC.columns),
                      confirmed_url="https://example.invalid/help", confirmed_on="2026-12-08")
    ci.register_preset(prof)
    try:
        det = ci.detect_profile(["Date", "Side", "Asset", "Amount", "Total"])
        assert det.profile is prof                       # tie with GENERIC -> preset wins
    finally:
        ci.PRESETS.pop("synthetic_preset")


def test_detect_profile_confidence():
    prof, conf = ci.detect_profile(["date_utc", "id", "type", "side", "asset", "quantity", "quote_asset",
                                    "quote_quantity", "price", "fee", "fee_asset", "status"])
    assert prof is ci.CEELEDGER_TEMPLATE and conf > 0.8
    prof, conf = ci.detect_profile(["Date", "Pair", "Side", "Price (NGN)", "Amount (USDT)", "Total (NGN)", "Fee"])
    assert prof is ci.GENERIC and conf > 0.6
    prof, conf = ci.detect_profile(["foo", "bar", "baz"])
    assert prof is None and conf < 0.3
    prof, conf = ci.detect_profile(["Date", "Colour", "Shoe size", "Mood"])   # only a date column
    assert conf < 0.5
    assert ci.detect_profile([]) == (None, 0.0)


# ---------------------------------------------------------------------------- dedupe + overlap
def _ev(id_, ts, qty, *, kind=Kind.TRADE, side=Side.BUY, asset="USDT", source="binance"):
    return LedgerEvent(source=source, kind=kind, external_id=id_, ts=ts, side=side, base_asset=asset,
                       base_qty=D(qty))


def test_dedupe_against_keys_and_events():
    evs = ci.import_csv(CSV / "template_iso.csv", ci.CEELEDGER_TEMPLATE)
    known = {("csv", "p2p_order", "T-1")}
    new, dups = ci.dedupe_against(evs, known)
    assert [e.external_id for e in dups] == ["T-1"] and [e.external_id for e in new] == ["T-2", "T-3"]
    new2, dups2 = ci.dedupe_against(evs + evs[:1], [evs[1]])      # LedgerEvent as existing; in-batch repeat
    assert [e.external_id for e in dups2] == ["T-2", "T-1"] and [e.external_id for e in new2] == ["T-1", "T-3"]
    assert ci.dedupe_against(evs)[1] == []


def test_overlap_same_id():
    t = utc(2025, 3, 1, 10)
    api = [_ev("111", t, "100")]
    csv_ = [_ev("111", t + timedelta(hours=5), "999", source="csv")]      # same id beats time/qty mismatch
    rep = ci.find_overlaps(api, csv_)
    assert [o.reason for o in rep.covered] == ["same_id"] and rep.uncovered == []


def test_overlap_asset_qty_within_two_minutes():
    t = utc(2025, 3, 1, 10)
    api = [_ev("a1", t, "100"), _ev("a2", t + timedelta(minutes=30), "50", side=Side.SELL)]
    csv_ = [
        _ev("c1", t + timedelta(seconds=119), "100", source="csv"),                # covered (119s)
        _ev("c2", t + timedelta(minutes=30, seconds=121), "50", side=Side.SELL, source="csv"),  # 121s: outside
        _ev("c3", t + timedelta(hours=2), "7", source="csv"),                      # genuinely new
    ]
    rep = ci.find_overlaps(api, csv_)
    assert [o.csv_event.external_id for o in rep.covered] == ["c1"]
    assert rep.covered[0].reason == "same_asset_qty_time" and rep.covered[0].seconds_apart == 119
    assert [e.external_id for e in rep.uncovered] == ["c2", "c3"]
    assert "1 CSV rows already covered" in rep.summary()
    assert rep.api_first == t


def test_overlap_requires_exact_qty_asset_and_compatible_direction():
    t = utc(2025, 3, 1, 10)
    api = [_ev("a1", t, "100")]
    rep = ci.find_overlaps(api, [_ev("c", t, "100.01", source="csv"),
                                 _ev("d", t, "100", asset="BTC", source="csv"),
                                 _ev("e", t, "100", side=Side.SELL, source="csv")])
    assert rep.covered == [] and len(rep.uncovered) == 3
    dep = _ev("f", t, "100", kind=Kind.DEPOSIT, side=None, source="csv")        # unknown/compatible? deposit = inflow
    assert ci.find_overlaps(api, [dep]).covered                                 # buy ~ deposit direction, same qty/time


def test_overlap_one_api_event_covers_only_one_csv_row():
    t = utc(2025, 3, 1, 10)
    api = [_ev("a1", t, "10")]
    csv_ = [_ev("c1", t + timedelta(seconds=10), "10", source="csv"), _ev("c2", t + timedelta(seconds=40), "10", source="csv")]
    rep = ci.find_overlaps(api, csv_)
    assert len(rep.covered) == 1 and [e.external_id for e in rep.uncovered] == ["c2"]


def test_overlap_reports_rows_older_than_api_history_and_source_option():
    t = utc(2025, 3, 1, 10)
    api = [_ev("a1", t, "10")]
    old = _ev("old", t - timedelta(days=200), "3", source="csv")
    rep = ci.find_overlaps(api, [old])
    assert rep.before_api_history == [old] and rep.api_first == t and rep.api_last == t
    twin = _ev("x", t, "10", source="csv")
    assert ci.find_overlaps(api, [twin]).covered
    assert not ci.find_overlaps(api, [twin], compare_source=True).covered
    assert ci.find_overlaps([], [twin]).uncovered == [twin]


def test_end_to_end_import_then_overlap():
    api = [LedgerEvent(source="binance", kind=Kind.P2P_ORDER, external_id="B1", ts=utc(2025, 3, 1, 10, 1),
                       side=Side.BUY, base_asset="USDT", base_qty=D("100"))]
    csv_events = ci.import_csv(CSV / "template_iso.csv", ci.CEELEDGER_TEMPLATE)
    rep = ci.find_overlaps(api, csv_events)
    assert [e.external_id for e in rep.covered_events] == ["T-1"]
    assert [e.external_id for e in rep.uncovered] == ["T-2", "T-3"]
