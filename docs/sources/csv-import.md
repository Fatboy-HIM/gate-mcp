# CSV import (generic fallback)

Module: `ceeledger_sources/csv_import.py` - tests: `tests/sources/test_csv_import.py` - fixtures: `tests/sources/fixtures/csv/` (synthetic rows only).

Use it when a platform has no API connector, the API lacks history (e.g. P2P older than the API window), or the user has old exports from a closed platform (Paxful, NoOnes, Patricia).

## Presets: none shipped yet (deliberate)
`PRESETS` is empty. A preset must carry `confirmed_url` (official help page) and `confirmed_on`; `register_preset()` refuses anything else. On 2026-12-07 I checked the official export pages for Binance (support FAQ "How to Generate Transaction History"), Bybit (Help Center "How to Self-Export My Account Data", "P2P on Bybit FAQ"), Gate (Help Center "How to View Trade History"), Quidax and Luno statements. They explain *how* to export (formats, 3-month/6-month windows, 30 downloads a day on Gate) but none publishes the CSV column headers, so no layout is "confirmed from an official page". KuCoin, OKX, Busha and Breet export pages were not confirmed either. Third-party samples exist but do not meet the bar. To add a preset: download a real export, read the headers, cite the official page, then call `register_preset(Profile(..., confirmed_url=..., confirmed_on=...))` and add a test with a synthetic file using those headers.

Until then users get: `GENERIC` (alias guess), `CEELEDGER_TEMPLATE` (our downloadable template), and `Profile.from_mapping()` for a UI column mapper.

## API
```python
from ceeledger_sources import csv_import as ci
rep = ci.ImportReport()
events = ci.import_csv("export.csv", ci.GENERIC, report=rep, strict=False)   # or text / bytes / Path
rep.errors      # [RowError(line, code, message, column, raw)] - every row not imported
rep.columns     # {'base_qty': 'Amount (USDT)', ...} - show this mapping to the user to confirm
rep.warnings, rep.date_order, rep.blank_rows, rep.unmapped_headers
```
* `strict=True` (default) raises `CsvImportError` (with `.report`) if any row fails. Unusable headers always raise.
* `rows_read == imported + len(errors)`; blank lines are counted separately in `blank_rows`.
* `detect_profile(header_row) -> (profile | None, confidence)`; confidence = 0.55 x header coverage + 0.45 x core-field coverage, x0.4 if a required field is missing. Under 0.3 returns `None`. Preset beats GENERIC on ties. Always show the detected mapping before importing.

### Profile
`name, source, columns{field: aliases}, default_kind, date_formats, day_first, utc_offset_hours, decimal_comma, defaults, required, confirmed_url, confirmed_on`. Header matching is case-insensitive, ignores punctuation, and understands `Amount (USDT)` (the bracketed unit becomes the asset if no asset column exists). Naive times are converted with `utc_offset_hours` (use `1` for WAT exports); explicit offsets/`Z` always win.

## Rules
* **Dates**: ISO, `YYYY/MM/DD`, epoch s/ms, `14 Nov 2023`, `DD/MM/YYYY`, `MM/DD/YYYY`. For slash dates the whole column is scanned: any value with a part > 12 settles the order. If nothing settles it, rows are **errors with code `ambiguous_date`** and a warning is added - never guessed. Resolve with `day_first=True/False` or `Profile.day_first`. A column that proves both orders yields `inconsistent_date_format` errors.
* **Numbers** (Decimal only): `1,234,567.89`, `₦1,234.50`, `NGN 1 234,50`, `(1,000)` negative, `0.005 BTC`, `1E-8`. `1,234` is read as thousands, `1,5` and `0,500` as decimal comma; override with `decimal_comma=True/False` when a file is known. Empty / `-` / `N/A` / `NaN` = missing.
* **Buy/sell**: from a side/type column (buy, sold, bid...), else from signed quantity (negative = sell). TRADE and P2P rows with no indicator are errors `cannot_infer_side`.
* **Type column** words map to kinds (deposit, withdrawal, fiat/naira deposit, convert, staking/airdrop = reward, transfer, p2p). Unknown type/status/side words are row errors, not defaults.
* **IDs**: a mapped id column is used; repeats inside one file get `:2`, `:3` suffixes (warned) so the sync layer cannot collapse real rows. With no id column ids are `csv-<hash of time/asset/amount/side>` (+ counter for identical rows) - stable only while exported values do not change.
* `raw` keeps the original row. Quantities, quote amounts, prices, fees are positive; `price`/`quote_qty` are derived from each other when one is missing.

## Avoiding double counting
```python
new, dups = ci.dedupe_against(events, existing_keys)     # keys = (source, kind, external_id) or LedgerEvents
report = ci.find_overlaps(api_events, events)            # window=timedelta(minutes=2)
report.covered      # [Overlap(csv_event, api_event, reason, seconds_apart)] -> skip these rows
report.uncovered    # genuinely new rows
report.before_api_history   # new rows older than the API's first record = what the CSV adds
```
A CSV row is covered if an API event has the same `external_id`, or the same base asset and exactly the same base quantity within 2 minutes with a compatible direction (buy/deposit vs sell/withdrawal). Each API event covers at most one CSV row. `compare_source` defaults to False because a generic profile's source (`csv`) differs from the connector slug. Limits: quantities must match exactly (an export rounded differently will look uncovered); ids differ between API and CSV for some venues, so the time/qty rule is the main net. Recommend to users, as Koinly does: one method per source, or import CSV only for dates before the API's first record.

Dry-run flow: `import_csv(strict=False)` -> show `report.columns`/`errors` -> `find_overlaps(api_events, events)` -> show "N already covered, M new, K older than API history" -> commit `report.uncovered`.
