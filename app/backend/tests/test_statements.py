"""The statement reader, on synthetic files. Nothing here is a real bank's layout: headings follow common
Nigerian bank and money-app wording, and the point is that the reader copes with the variations."""
import io
import zipfile
from datetime import date
from decimal import Decimal as D

import pytest

from ledger import statements as st

HEAD = "Trans Date,Value Date,Narration,Reference,Debit,Credit,Balance"


def csv_bytes(lines, head=HEAD, enc="utf-8"):
    return ("\n".join([head, *lines]) + "\n").encode(enc)


def test_csv_with_separate_debit_and_credit_columns():
    p = st.read_statement(csv_bytes([
        '01/11/2026,01/11/2026,NIP/JOHN DOE/4410,S1,,"149,800.00","1,149,800.00"',
        '02/11/2026,02/11/2026,SMS ALERT FEE,S2,"4.00",,"1,149,796.00"',
        '03/11/2026,03/11/2026,TRF TO OPAY,S3,"₦100,000.00",,"1,049,796.00"',
    ]))
    assert p.kind == "csv" and [r.amount for r in p.rows] == [D("149800.00"), D("-4.00"), D("-100000.00")]
    assert p.rows[0].on == date(2026, 11, 1) and p.rows[0].reference == "S1" and p.balance_breaks == []
    assert p.opening == D("1000000.00") and p.closing == D("1049796.00")


def test_semicolons_signed_amount_and_a_utf8_bom():
    data = "﻿Date;Description;Amount;Balance\n05-Nov-2026;Credit alert;1 500,00;x\n".encode("utf-8")
    with pytest.raises(st.StatementError):  # a comma used as the decimal mark is not guessed at
        st.read_statement(data)
    ok = "﻿Date;Description;Amount;Balance\n05-Nov-2026;Credit alert;1500.00;5000.00\n06-Nov-2026;POS;-250.50;4749.50\n".encode("utf-8")
    p = st.read_statement(ok)
    assert [r.amount for r in p.rows] == [D("1500.00"), D("-250.50")] and p.rows[1].on == date(2026, 11, 6)


def test_amount_formats():
    for raw, want in [("1,234.50", "1234.50"), ("(1,234.50)", "-1234.50"), ("-1234.5", "-1234.50"), ("₦1,234.50", "1234.50"), ("NGN 1,234.50", "1234.50"),
                      ("1,234.50 Cr", "1234.50"), ("1,234.50DR", "-1234.50"), ("−1,234.50", "-1234.50"), (1234.5, "1234.50"), ("0.00", "0.00")]:
        assert st.parse_money(raw) == D(want), raw
    assert st.parse_money("") is None and st.parse_money("-") is None and st.parse_money(None) is None
    with pytest.raises(ValueError):
        st.parse_money("12ab")


def test_date_formats_and_excel_serials():
    assert st.parse_date("05/11/2026") == date(2026, 11, 5)  # day first
    assert st.parse_date("05/11/2026", month_first=True) == date(2026, 5, 11)
    assert st.parse_date("2026-11-05T14:03:55") == date(2026, 11, 5)
    assert st.parse_date("05/11/2026 14:03:55") == date(2026, 11, 5)
    assert st.parse_date("5 Nov 2026") == date(2026, 11, 5) and st.parse_date("05-Nov-26") == date(2026, 11, 5)
    assert st.parse_date(46331) == date(2026, 11, 5)
    assert st.parse_date("not a date") is None and st.parse_date("") is None


def test_ambiguous_dates_are_flagged_and_month_first_files_are_recognised():
    amb = st.read_statement(csv_bytes(['03/04/2026,,A,,,"100.00",'], head="Date,Value Date,Narration,Ref,Debit,Credit,Balance"))
    assert amb.rows[0].on == date(2026, 4, 3) and any("cannot be told" in w for w in amb.warnings)
    us = st.read_statement(csv_bytes(['11/25/2026,,A,,,"100.00",', '12/01/2026,,B,,,"50.00",'], head="Date,Value Date,Narration,Ref,Debit,Credit,Balance"))
    assert [r.on for r in us.rows] == [date(2026, 11, 25), date(2026, 12, 1)] and any("month/day/year" in w for w in us.warnings)
    sure = st.read_statement(csv_bytes(['25/11/2026,,A,,,"100.00",'], head="Date,Value Date,Narration,Ref,Debit,Credit,Balance"))
    assert not sure.warnings


def test_heading_junk_totals_and_opening_closing_lines():
    lines = ["GUARANTY TRUST BANK,,,,,,", "Account statement 01/11/2026 to 30/11/2026,,,,,,", ",,,,,,", HEAD,
             ",,Opening Balance,,,,\"1,000.00\"", "01/11/2026,,Credit,R1,,\"500.00\",\"1,500.00\"", "02/11/2026,,Debit,R2,\"200.00\",,\"1,300.00\"", ",,Closing Balance,,,,\"1,300.00\"", "Total,,,,200.00,500.00,"]
    p = st.read_statement(("\n".join(lines) + "\n").encode())
    assert len(p.rows) == 2 and p.opening == D("1000.00") and p.closing == D("1300.00") and p.skipped >= 3


def test_a_wrapped_narration_joins_the_line_above_and_unreadable_amounts_are_reported():
    p = st.read_statement(csv_bytes(['01/11/2026,,TRANSFER FROM,R1,,"500.00",', ',,A LONG NAME CONTINUED,,,,', '02/11/2026,,Bad,R2,"abc",,'] ))
    assert p.rows[0].description == "TRANSFER FROM A LONG NAME CONTINUED" and len(p.rows) == 1
    assert any("Line 4" in w for w in p.warnings)


def test_balance_chain_is_checked_in_either_order_and_breaks_are_named():
    ok = st.read_statement(csv_bytes(['01/11/2026,,A,,,"100.00","1,100.00"', '02/11/2026,,B,,"50.00",,"1,050.00"', '03/11/2026,,C,,,"10.00","1,060.00"']))
    assert ok.balance_breaks == []
    newest_first = st.read_statement(csv_bytes(['03/11/2026,,C,,,"10.00","1,060.00"', '02/11/2026,,B,,"50.00",,"1,050.00"', '01/11/2026,,A,,,"100.00","1,100.00"']))
    assert newest_first.balance_breaks == [] and newest_first.closing == D("1060.00") and newest_first.opening == D("1000.00")
    gap = st.read_statement(csv_bytes(['01/11/2026,,A,,,"100.00","1,100.00"', '03/11/2026,,C,,,"10.00","1,500.00"']))
    assert gap.balance_breaks == [3] and any("running balance" in w for w in gap.warnings)


def test_files_that_are_not_statements_are_refused_in_plain_words():
    for data, code in [(b"", "empty"), (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"x" * 20, "old_excel"), (b"\x00\x01\x02binary", "unsupported"), (b"just,some\nrandom,text\n", "no_header")]:
        with pytest.raises(st.StatementError) as e:
            st.read_statement(data)
        assert e.value.code == code
    with pytest.raises(st.StatementError) as e:
        st.read_statement(b"x" * (st.MAX_BYTES + 1))
    assert e.value.code == "too_large"


def test_the_type_comes_from_the_bytes_not_the_name():
    assert st.sniff(b"%PDF-1.7 ...") == "pdf" and st.sniff(b"PK\x03\x04....") == "xlsx" and st.sniff(b"a,b\n1,2\n") == "csv"


# ── Excel ──
def xlsx_bytes(rows, extra_sheet_first=False):
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    if extra_sheet_first:
        ws.title = "Cover"
        ws.append(["Statement of account"])
        ws = wb.create_sheet("Transactions")
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_xlsx_with_real_dates_numbers_and_a_cover_sheet():
    data = xlsx_bytes([["Customer: A B"], ["Date", "Description", "Debit", "Credit", "Balance"], [date(2026, 11, 1), "Credit", None, 500, 1500], [date(2026, 11, 2), "Debit", 200.25, None, 1299.75]], extra_sheet_first=True)
    p = st.read_statement(data)
    assert p.kind == "xlsx" and [r.amount for r in p.rows] == [D("500.00"), D("-200.25")] and p.balance_breaks == []


def test_xlsx_dates_as_text_and_as_excel_serial_numbers():
    p = st.read_statement(xlsx_bytes([["Date", "Narration", "Amount"], ["05/11/2026", "A", "1,000.00"], [46332, "B", -20]]))
    assert [r.on for r in p.rows] == [date(2026, 11, 5), date(2026, 11, 6)]


def test_an_xlsx_that_unpacks_to_far_more_than_its_size_is_refused(monkeypatch):
    monkeypatch.setattr(st, "MAX_XLSX_UNPACKED", 10)
    with pytest.raises(st.StatementError) as e:
        st.read_statement(xlsx_bytes([["Date", "Debit"], [date(2026, 1, 1), 1]]))
    assert e.value.code == "too_large"


def test_a_zip_that_is_not_a_workbook_is_refused():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("hello.txt", "hi")
    with pytest.raises(st.StatementError) as e:
        st.read_statement(buf.getvalue())
    assert e.value.code == "unsupported"


# ── PDF ──
def pdf_bytes(pages, password=None):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.pdfencrypt import StandardEncryption
    from reportlab.platypus import PageBreak, SimpleDocTemplate, Table, TableStyle

    buf = io.BytesIO()
    kw = {"encrypt": StandardEncryption(password, canPrint=1)} if password else {}
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), **kw)
    story = []
    for i, rows in enumerate(pages):
        t = Table(rows)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)]))
        story += [t] + ([PageBreak()] if i < len(pages) - 1 else [])
    doc.build(story)
    return buf.getvalue()


PDF_HEAD = ["Date", "Narration", "Debit", "Credit", "Balance"]


def test_pdf_table_across_pages_with_the_heading_repeated():
    data = pdf_bytes([[PDF_HEAD, ["01/11/2026", "Credit", "", "500.00", "1,500.00"]], [PDF_HEAD, ["02/11/2026", "Debit", "200.00", "", "1,300.00"]]])
    p = st.read_statement(data)
    assert p.kind == "pdf" and [r.amount for r in p.rows] == [D("500.00"), D("-200.00")] and p.balance_breaks == []


def test_pdf_with_a_password():
    data = pdf_bytes([[PDF_HEAD, ["01/11/2026", "Credit", "", "500.00", "500.00"]]], password="s3cret")
    with pytest.raises(st.StatementError) as e:
        st.read_statement(data)
    assert e.value.code == "password" and "needs a password" in str(e.value)
    with pytest.raises(st.StatementError) as e:
        st.read_statement(data, "wrong")
    assert e.value.code == "password" and "does not open" in str(e.value)
    assert len(st.read_statement(data, "s3cret").rows) == 1


def test_a_pdf_with_no_table_says_so():
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(100, 700, "Scanned image goes here")
    c.save()
    with pytest.raises(st.StatementError) as e:
        st.read_statement(buf.getvalue())
    assert e.value.code in ("no_table", "no_header")


# ── the import endpoint and debit suggestions ──
from decimal import Decimal as D2  # noqa: E402

from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402

from ledger.models import Transaction  # noqa: E402
from taxengine import Money, suggest_debit_labels  # noqa: E402
from .conftest import mk  # noqa: E402

CSV = csv_bytes([
    '01/11/2026,,NIP/JOHN DOE/4410,S1,,"149,800.00",',
    '02/11/2026,,SMS ALERT FEE,S2,"4.00",,',
    '03/11/2026,,POS PURCHASE,S3,"2,500.00",,',
    '03/11/2026,,POS PURCHASE,S3,"2,500.00",,',
])


def _post(api, users, ws, accounts, data=CSV, **extra):
    f = SimpleUploadedFile("statement.csv", data, content_type="text/csv")
    body = {"file": f, "account": accounts["gtb"].pk, **extra}
    return api(users[0]).post("/api/workspaces/%d/statement-import/" % ws.pk, body, format="multipart")


def test_preview_changes_nothing_and_commit_adds_the_rows_once(ws, accounts, users, api):
    r = _post(api, users, ws, accounts)
    assert r.status_code == 200 and r.json()["counts"] == {"new": 4, "duplicate": 0, "possible": 0, "empty": 0} and not Transaction.objects.exists()
    r = _post(api, users, ws, accounts, commit="1")
    assert r.json()["added"] == 4 and Transaction.objects.filter(source="statement").count() == 4  # two identical POS rows are two rows
    kinds = sorted(Transaction.objects.values_list("kind", flat=True))
    assert kinds == ["bank_in", "bank_out", "bank_out", "bank_out"]
    again = _post(api, users, ws, accounts, commit="1").json()
    assert again["added"] == 0 and again["counts"]["duplicate"] == 4 and Transaction.objects.count() == 4


def test_an_overlapping_statement_adds_only_the_new_lines(ws, accounts, users, api):
    _post(api, users, ws, accounts, commit="1")
    more = csv_bytes(['03/11/2026,,POS PURCHASE,S3,"2,500.00",,', '03/11/2026,,POS PURCHASE,S3,"2,500.00",,', '04/11/2026,,TRANSFER,S4,,"1,000.00",'])
    r = _post(api, users, ws, accounts, data=more, commit="1").json()
    assert r["added"] == 1 and r["counts"]["duplicate"] == 2


def test_a_row_typed_by_hand_is_held_back_unless_the_owner_says_otherwise(ws, accounts, users, api):
    mk(ws, accounts["gtb"], "bank_in", "2026-11-01", fiat_amount=D2("149800.00"))
    r = _post(api, users, ws, accounts, commit="1").json()
    assert r["counts"]["possible"] == 1 and r["added"] == 3
    r = _post(api, users, ws, accounts, commit="1", include_possible="1").json()
    assert r["added"] == 1


def test_import_is_owner_only_and_respects_the_lock_and_the_account(ws, accounts, users, api):
    f = SimpleUploadedFile("s.csv", CSV, content_type="text/csv")
    assert api(users[1]).post("/api/workspaces/%d/statement-import/" % ws.pk, {"file": f, "account": accounts["gtb"].pk}, format="multipart").status_code == 403
    assert _post(api, users, ws, {"gtb": accounts["bin"]}).status_code == 400  # an exchange is not a bank account
    bad = _post(api, users, ws, accounts, data=b"nothing useful here\n")
    assert bad.status_code == 422 and bad.json()["code"] == "no_header"
    from django.utils import timezone
    from ledger.models import SignOff
    now = timezone.now()
    SignOff.objects.update_or_create(workspace=ws, defaults={"prepared_by": users[0], "prepared_at": now, "approved_by": users[1], "approved_at": now, "locked": True})
    assert _post(api, users, ws, accounts, commit="1").status_code == 409


def test_the_date_order_can_be_chosen_by_the_person(ws, accounts, users, api):
    data = csv_bytes(['03/04/2026,,A,,,"100.00",'], head="Date,Value Date,Narration,Ref,Debit,Credit,Balance")
    assert _post(api, users, ws, accounts, data=data).json()["rows"][0]["on"] == "2026-04-03"
    assert _post(api, users, ws, accounts, data=data, date_order="mdy").json()["rows"][0]["on"] == "2026-03-04"


def test_the_import_writes_an_audit_entry(ws, accounts, users, api):
    from ledger.models import AuditEntry
    _post(api, users, ws, accounts, commit="1")
    assert AuditEntry.objects.filter(workspace=ws, action__startswith="Imported 4 bank rows into GTBank").exists()


def test_suggestions_for_debits_are_made_only_when_the_evidence_is_clear(ws, accounts, users, api):
    mk(ws, accounts["gtb"], "bank_out", "2026-11-02", fiat_amount=D2("-4.00"), description="SMS ALERT FEE")
    mk(ws, accounts["gtb"], "bank_out", "2026-11-03", fiat_amount=D2("-100000.00"), description="TRF TO OPAY")
    mk(ws, accounts["opay"], "bank_in", "2026-11-03", fiat_amount=D2("100000.00"))
    mk(ws, accounts["gtb"], "bank_out", "2026-11-05", fiat_amount=D2("-250000.00"), description="NIP/EXCHANGE")
    mk(ws, accounts["bin"], "buy", "2026-11-05", asset="BTC", units=D2("0.01"), fiat_amount=D2("250000.00"))
    mk(ws, accounts["gtb"], "bank_out", "2026-11-06", fiat_amount=D2("-7000.00"), description="SCHOOL FEES")
    got = {s["description"]: s["label"] for s in api(users[0]).get("/api/workspaces/%d/debit-suggestions/" % ws.pk).json()}
    assert got == {"SMS ALERT FEE": "Bank charges", "TRF TO OPAY": "Moved between my own accounts", "NIP/EXCHANGE": "Paid for crypto"}
    ids = [s["id"] for s in api(users[0]).get("/api/workspaces/%d/debit-suggestions/" % ws.pk).json()]
    r = api(users[0]).post("/api/workspaces/%d/debit-suggestions/" % ws.pk, {"ids": ids + [999999]}, format="json").json()
    assert r["applied"] == 3 and r["skipped"] == [999999]
    assert Transaction.objects.filter(description="SCHOOL FEES", label="").exists()  # left for the person
    assert api(users[0]).get("/api/workspaces/%d/debit-suggestions/" % ws.pk).json() == []
    assert api(users[1]).get("/api/workspaces/%d/debit-suggestions/" % ws.pk).status_code == 403


def test_two_equally_good_candidates_give_no_suggestion():
    from datetime import date as d
    deb = [Money("d1", D2("100"), d(2026, 11, 3), "a", "TRF")]
    two = [Money("c1", D2("100"), d(2026, 11, 3), "b"), Money("c2", D2("100"), d(2026, 11, 3), "c")]
    assert suggest_debit_labels(deb, [], two) == {}
    assert suggest_debit_labels(deb, [Money("p1", D2("100"), d(2026, 11, 3)), Money("p2", D2("100"), d(2026, 11, 4))], []) == {}
    assert "d1" in suggest_debit_labels(deb, [Money("p1", D2("100"), d(2026, 11, 3))], [])


# ── one unsigned Amount column, and a web page saved as .xls ──
def test_the_direction_comes_from_the_balance_when_the_amount_has_no_sign():
    head = "Date,Narration,Amount,Balance"
    p = st.read_statement(csv_bytes(['01/11/2026,Opening Balance,,"1,000.00"', '02/11/2026,CREDIT,"500.00","1,500.00"', '03/11/2026,DEBIT,"200.00","1,300.00"'], head=head))
    assert [r.amount for r in p.rows] == [D("500.00"), D("-200.00")] and p.balance_breaks == []
    newest_first = st.read_statement(csv_bytes(['03/11/2026,DEBIT,"200.00","1,300.00"', '02/11/2026,CREDIT,"500.00","1,500.00"', '01/11/2026,Opening Balance,,"1,000.00"'], head=head))
    assert sorted(r.amount for r in newest_first.rows) == [D("-200.00"), D("500.00")]
    unprovable = st.read_statement(csv_bytes(['01/11/2026,Opening Balance,,"1,000.00"', '02/11/2026,CREDIT,"500.00","1,500.00"', '03/11/2026,MYSTERY,"75.00","9,999.00"'], head=head))
    assert len(unprovable.rows) == 1 and any("Line 4" in w for w in unprovable.warnings)


def test_a_web_page_saved_as_xls_is_named_for_what_it_is():
    with pytest.raises(st.StatementError) as e:
        st.read_statement(b"<html><body><table><tr><td>Date</td></tr></table></body></html>")
    assert e.value.code == "html"
