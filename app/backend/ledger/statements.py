"""Read a bank statement (CSV, XLSX or PDF) into plain rows.

Pure functions: no Django, no database. The caller decides what to do with the rows.

What it will not do: guess. A date it cannot read, an amount it cannot read, or a file it does not
recognise is reported, never filled in. The preview screen shows everything before anything is saved.
The file type comes from the first bytes of the file, never from its name.
"""
from __future__ import annotations

import csv
import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, List, Optional

MAX_BYTES = 10 * 1024 * 1024          # the uploaded file
MAX_XLSX_UNPACKED = 60 * 1024 * 1024  # an xlsx is a zip: refuse one that expands far beyond its size
MAX_ROWS = 20000
MAX_PDF_PAGES = 300
CENT = Decimal("0.01")


class StatementError(Exception):
    """The file cannot be read. The message is written for the person who uploaded it."""

    def __init__(self, message: str, code: str = "unreadable"):
        super().__init__(message)
        self.code = code


@dataclass
class ParsedRow:
    line: int                      # position in the file, for pointing at a problem
    on: date
    description: str
    reference: str
    amount: Decimal                # credits positive, debits negative
    balance: Optional[Decimal] = None


@dataclass
class Parsed:
    kind: str                                  # csv, xlsx or pdf
    rows: List[ParsedRow] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    skipped: int = 0                           # lines that were not transactions (headings, totals, blank)
    columns: dict = field(default_factory=dict)  # what each column was read as, for the preview
    opening: Optional[Decimal] = None
    closing: Optional[Decimal] = None
    balance_breaks: List[int] = field(default_factory=list)  # lines where the running balance does not follow


# ── reading the file into a table of cells ──
def sniff(data: bytes) -> str:
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:4] == b"PK\x03\x04":
        return "xlsx"
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise StatementError("This is an old Excel (.xls) file. Open it in Excel, save it as .xlsx or .csv, and upload that.", "old_excel")
    if data[:512].lstrip().lower().startswith((b"<html", b"<!doctype html", b"<table", b"<?xml")):
        raise StatementError("This file is a web page saved with an Excel name. Open it in Excel, save it as .xlsx or .csv, and upload that.", "html")
    if b"\x00" in data[:4096]:
        raise StatementError("This file is not a statement Cee Ledger can read. Upload a PDF, an Excel (.xlsx) file or a CSV.", "unsupported")
    return "csv"


def _csv_table(data: bytes) -> list:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:  # cp1252 leaves a few bytes undefined; latin-1 never fails
        text = data.decode("latin-1")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return [list(r) for r in csv.reader(io.StringIO(text), dialect)]


def _xlsx_table(data: bytes) -> list:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            if len(infos) > 500 or sum(i.file_size for i in infos) > MAX_XLSX_UNPACKED:
                raise StatementError("This Excel file is too large to read safely. Export a shorter period.", "too_large")
            if "xl/workbook.xml" not in z.namelist():
                raise StatementError("This file is not an Excel workbook.", "unsupported")
    except zipfile.BadZipFile:
        raise StatementError("This Excel file is damaged. Download the statement again.", "unreadable") from None
    from openpyxl import load_workbook  # imported here so a missing optional library only affects Excel files

    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:
        raise StatementError("This Excel file could not be opened. Download the statement again.", "unreadable") from None
    best: list = []
    try:
        for ws in wb.worksheets:
            rows = [list(r) for _, r in zip(range(MAX_ROWS + 50), ws.iter_rows(values_only=True))]
            if _find_header(rows)[0] is not None:
                return rows
            if len(rows) > len(best):
                best = rows
    finally:
        wb.close()
    return best


def _pdf_table(data: bytes, password: Optional[str]) -> list:
    import pdfplumber
    from pdfminer.pdfdocument import PDFPasswordIncorrect

    try:
        pdf = pdfplumber.open(io.BytesIO(data), password=password or None)
    except Exception as e:  # pdfplumber wraps pdfminer's errors, so look at the cause as well
        if isinstance(e, PDFPasswordIncorrect) or any(isinstance(a, PDFPasswordIncorrect) for a in e.args):
            raise StatementError("This PDF needs a password." if not password else "That password does not open this PDF.", "password") from None
        raise StatementError("This PDF could not be opened. Download the statement again.", "unreadable") from None
    rows: list = []
    with pdf:
        if len(pdf.pages) > MAX_PDF_PAGES:
            raise StatementError("This PDF has too many pages. Export a shorter period.", "too_large")
        for page in pdf.pages:
            tables = page.extract_tables()
            if not tables:  # statements without ruled lines: fall back to the position of the text
                tables = page.extract_tables({"vertical_strategy": "text", "horizontal_strategy": "text"})
            for t in tables:
                rows.extend([[(c or "").replace("\n", " ").strip() for c in r] for r in t])
    if not rows:
        raise StatementError("No table was found in this PDF. If it is a scan or a photo, it cannot be read. Download the statement as Excel or CSV instead.", "no_table")
    return rows


# ── headings ──
_ALIASES = {
    "date": {"date", "transdate", "transactiondate", "trandate", "txndate", "postdate", "posteddate", "postingdate", "bookingdate", "datetime", "transactiontime", "datetimeutc"},
    "value_date": {"valuedate", "valdate", "valuedt"},
    "description": {"description", "narration", "narrative", "remarks", "remark", "particulars", "details", "transactiondetails", "transactiondescription", "transactionnarration"},
    "reference": {"reference", "ref", "refno", "referenceno", "referencenumber", "transactionreference", "transactionid", "txnid", "sessionid", "chequeno", "chequenumber", "instrumentno"},
    "debit": {"debit", "debits", "debitamount", "withdrawal", "withdrawals", "withdrawn", "moneyout", "paidout", "amountout", "dr"},
    "credit": {"credit", "credits", "creditamount", "deposit", "deposits", "moneyin", "paidin", "amountin", "cr"},
    "amount": {"amount", "transactionamount", "amountngn", "amountn"},
    "balance": {"balance", "runningbalance", "closingbalance", "availablebalance", "ledgerbalance", "balancengn", "balancen"},
    "kind": {"type", "drcr", "crdr", "creditdebit", "debitcredit", "transactiontype", "trantype", "indicator"},
}
_ALIAS_OF = {a: k for k, names in _ALIASES.items() for a in names}


def _norm(cell: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(cell if cell is not None else "").lower())


def _find_header(rows: list):
    """The first row (in the top 60) that names a date and at least one amount column. Returns (index, {field: column})."""
    for i, row in enumerate(rows[:60]):
        cols: dict = {}
        for j, cell in enumerate(row):
            f = _ALIAS_OF.get(_norm(cell))
            if f and f not in cols:
                cols[f] = j
        if "date" in cols and ({"debit", "credit"} & cols.keys() or "amount" in cols):
            return i, cols
    return None, {}


# ── cells to values ──
_MONEY_JUNK = re.compile(r"(?i)(ngn|naira|₦|\bn(?=\d))")


def parse_money(cell: Any) -> Optional[Decimal]:
    """1,234.50  (1,234.50)  -1234.5  ₦1,234.50  1,234.50 Cr  1234.50DR. Empty and dashes mean no amount. Raises ValueError otherwise."""
    if cell is None:
        return None
    if isinstance(cell, bool):
        raise ValueError("not an amount")
    if isinstance(cell, (int, float, Decimal)):
        return Decimal(str(cell)).quantize(CENT, ROUND_HALF_UP)
    s = str(cell).strip().replace("−", "-").replace(" ", " ")
    if s in ("", "-", "--", "—", "n/a", "N/A"):
        return None
    sign = 1
    low = s.lower()
    if low.endswith("dr") or low.endswith("dr."):
        sign, s = -1, s[: low.rfind("dr")]
    elif low.endswith("cr") or low.endswith("cr."):
        s = s[: low.rfind("cr")]
    s = _MONEY_JUNK.sub("", s).replace(",", "").replace(" ", "")
    if s.startswith("(") and s.endswith(")"):
        sign, s = -sign, s[1:-1]
    if s.startswith("-"):
        sign, s = -sign, s[1:]
    elif s.startswith("+"):
        s = s[1:]
    if not re.fullmatch(r"\d+(\.\d+)?|\.\d+", s):
        raise ValueError("not an amount")
    return (sign * Decimal(s)).quantize(CENT, ROUND_HALF_UP)


_DATE_FORMATS_DAY_FIRST = ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y")
_DATE_FORMATS_MONTH_FIRST = ("%m/%d/%Y", "%m-%d-%Y", "%m/%d/%y")
_DATE_FORMATS_OTHER = ("%Y-%m-%d", "%Y/%m/%d", "%d-%b-%Y", "%d %b %Y", "%d-%b-%y", "%d %B %Y", "%d-%B-%Y", "%b %d, %Y", "%B %d, %Y", "%d/%b/%Y")
_NUMERIC_DATE = re.compile(r"^\s*(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})")


def _clip_time(s: str) -> str:
    s = s.strip()
    if re.match(r"\d{4}-\d{2}-\d{2}T", s):
        return s[:10]
    return re.split(r"\s+(?=\d{1,2}:\d{2})", s)[0]  # "05/11/2026 14:03:55" -> "05/11/2026"


def parse_date(cell: Any, month_first: bool = False) -> Optional[date]:
    if cell is None or cell == "":
        return None
    if isinstance(cell, datetime):
        return cell.date()
    if isinstance(cell, date):
        return cell
    if isinstance(cell, (int, float)) and not isinstance(cell, bool):
        if 20000 < cell < 80000:  # an Excel serial day number
            return (datetime(1899, 12, 30) + timedelta(days=int(cell))).date()
        return None
    s = _clip_time(str(cell))
    for fmt in (_DATE_FORMATS_MONTH_FIRST if month_first else _DATE_FORMATS_DAY_FIRST) + _DATE_FORMATS_OTHER:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _month_first(rows: list, col: int) -> tuple:
    """(month_first, ambiguous). Day-first is the Nigerian norm. Switch only if the file proves otherwise."""
    first_big = second_big = seen = 0
    for r in rows:
        v = r[col] if col < len(r) else None
        m = _NUMERIC_DATE.match(str(v)) if isinstance(v, str) else None
        if not m:
            continue
        seen += 1
        a, b = int(m.group(1)), int(m.group(2))
        first_big += a > 12
        second_big += b > 12
    if second_big and not first_big:
        return True, False
    return False, bool(seen) and not first_big and not second_big


# ── the table to transactions ──
_BALANCE_LINES = re.compile(r"(?i)(opening|closing|brought forward|carried forward|b/f|c/f|balance (b|c)/?f)")


def parse_table(rows: list, kind: str, month_first: Optional[bool] = None) -> Parsed:
    out = Parsed(kind=kind)
    head, cols = _find_header(rows)
    if head is None:
        raise StatementError("Cee Ledger could not find the column headings (a date column and debit, credit or amount columns). "
                             "Check that this is a statement with a transaction table, or send a sample to be supported.", "no_header")
    out.columns = {f: str(rows[head][j]).strip() for f, j in cols.items()}
    body = rows[head + 1:]
    if len(body) > MAX_ROWS:
        raise StatementError("This statement has more than %d lines. Export a shorter period." % MAX_ROWS, "too_large")
    if month_first is None:
        month_first, ambiguous = _month_first(body, cols["date"])
        chosen = False
    else:  # the person chose the order, so nothing is guessed or warned about
        ambiguous, chosen = False, True
    if month_first and not chosen:
        out.warnings.append("Dates look like month/day/year in this file, so they were read that way. Check the first rows in the preview.")
    elif ambiguous:
        out.warnings.append("Every date is day and month 12 or lower, so it cannot be told whether they are day/month or month/day. They were read as day/month/year. Check the first rows in the preview.")
    heading_norm = [_norm(c) for c in rows[head]]

    def cell(r, f):
        j = cols.get(f)
        return r[j] if j is not None and j < len(r) else None

    last: Optional[ParsedRow] = None
    for n, r in enumerate(body, start=head + 2):
        if not any(str(c or "").strip() for c in r):
            continue
        if [_norm(c) for c in r][: len(heading_norm)] == heading_norm:
            continue  # the heading row repeated at the top of every PDF page
        text = " ".join(str(c).strip() for c in r if c not in (None, ""))
        on = parse_date(cell(r, "date"), month_first)
        try:
            debit, credit, amt = parse_money(cell(r, "debit")), parse_money(cell(r, "credit")), parse_money(cell(r, "amount"))
            bal = parse_money(cell(r, "balance"))
        except ValueError:
            debit = credit = amt = bal = None
            if on is not None:
                out.warnings.append(f"Line {n} was left out: an amount could not be read ({text[:60]}).")
                out.skipped += 1
                continue
        if _BALANCE_LINES.search(text) and (on is None or (debit is None and credit is None and amt is None)):
            if bal is not None or amt is not None:
                v = bal if bal is not None else amt
                if re.search(r"(?i)opening|brought forward|b/f", text) and out.opening is None:
                    out.opening = v
                elif re.search(r"(?i)closing|carried forward|c/f", text):
                    out.closing = v
            out.skipped += 1
            continue
        if amt is not None and debit is None and credit is None:
            kind_cell = str(cell(r, "kind") or "").strip().lower()
            if kind_cell.startswith(("d", "w")):
                amt = -abs(amt)
            elif kind_cell.startswith(("c", "dep")):
                amt = abs(amt)
            money = amt
        elif debit is not None or credit is not None:
            money = (credit or Decimal(0)) - abs(debit or Decimal(0))
        else:
            money = None
        if on is None or money is None:
            desc_only = str(cell(r, "description") or "").strip()
            if last is not None and on is None and money is None and desc_only:
                last.description = (last.description + " " + desc_only).strip()  # a narration that wrapped onto the next line
            else:
                out.skipped += 1
            continue
        if money == 0:
            out.skipped += 1
            continue
        last = ParsedRow(line=n, on=on, description=str(cell(r, "description") or "").strip(), reference=str(cell(r, "reference") or "").strip(), amount=money, balance=bal)
        out.rows.append(last)
    if not out.rows:
        raise StatementError("No transactions were found under the column headings. Check the file is the statement itself.", "empty")
    if "amount" in cols and not ({"debit", "credit", "kind"} & cols.keys()):
        _infer_directions(out)
    _check_balances(out)
    return out


def _infer_directions(p: Parsed) -> None:
    """Some banks print one unsigned Amount column and leave the direction to the running balance (money in raises it, money out lowers it).
    When no row carries a sign, work the direction out from the balance. A row whose direction cannot be proved is left out and reported."""
    rows = p.rows
    if not rows or any(r.amount < 0 for r in rows) or any(r.balance is None for r in rows):
        return
    def fits(order):
        return sum(1 for a, b in zip(order, order[1:]) if abs(b.balance - a.balance) == b.amount)
    chrono = list(reversed(rows)) if fits(list(reversed(rows))) > fits(rows) else rows
    keep = []
    for i, r in enumerate(chrono):
        before = chrono[i - 1].balance if i else p.opening
        if before is not None and r.balance - before == r.amount:
            keep.append(r)
        elif before is not None and before - r.balance == r.amount:
            r.amount = -r.amount
            keep.append(r)
        else:
            p.skipped += 1
            p.warnings.append(f"Line {r.line} was left out: whether it was money in or out could not be worked out from the balance.")
    p.rows = [r for r in rows if r in keep]
    if not p.rows:
        raise StatementError("The direction of the lines could not be worked out. Export a statement with separate debit and credit columns.", "empty")


def _check_balances(p: Parsed) -> None:
    """If the statement has a running balance, every row should follow from the one before it. A break means a row is missing or misread."""
    rows = [r for r in p.rows if r.balance is not None]
    if len(rows) < 2 or len(rows) < len(p.rows) * 0.8:
        return
    forward = sum(1 for a, b in zip(rows, rows[1:]) if a.balance + b.amount != b.balance)
    backward = sum(1 for a, b in zip(rows, rows[1:]) if b.balance + a.amount != a.balance)  # newest first
    newest_first = backward < forward
    chrono = list(reversed(rows)) if newest_first else rows
    p.balance_breaks = [b.line for a, b in zip(chrono, chrono[1:]) if a.balance + b.amount != b.balance][:20]
    if p.opening is None:
        p.opening = chrono[0].balance - chrono[0].amount
    if p.closing is None:
        p.closing = chrono[-1].balance
    if p.balance_breaks:
        p.warnings.append(f"The running balance does not follow at {len(p.balance_breaks)} place(s). Lines may be missing or misread; check the lines marked in the preview.")


def read_statement(data: bytes, password: Optional[str] = None, month_first: Optional[bool] = None) -> Parsed:
    """Entry point: bytes in, rows out. Raises StatementError with a message for the person."""
    if not data:
        raise StatementError("The file is empty.", "empty")
    if len(data) > MAX_BYTES:
        raise StatementError("The file is larger than %d MB. Export a shorter period." % (MAX_BYTES // 1024 // 1024), "too_large")
    kind = sniff(data)
    table = {"csv": lambda: _csv_table(data), "xlsx": lambda: _xlsx_table(data), "pdf": lambda: _pdf_table(data, password)}[kind]()
    return parse_table(table, kind, month_first)
