# CeeLedger Phase 3: engineering foundation for a production system

Research date: 2026-12-08. No repository code was changed. Not legal or tax advice.

## 0. How to read this file

Labels used on every claim:
- `(src: URL)` means I read that page (or ran that check) in this session and the claim matches it.
- `(local: path)` means I read it in the repo or in an earlier research file in `/tmp/claude-0/s/443427491454/scratchpad/research/`. Those earlier files carry their own source grades.
- `[R]` means a recommendation (my opinion and reasoning, not a fact).
- `UNSOURCED` means my own knowledge or inference. Verify before relying on it.
- `UNVERIFIED` means a fact I looked for and could not confirm.

What I inspected:
- Prototype `ceeledger-v2/index.html` (1,070 lines, 221 KB; React 18 and Babel loaded from cdnjs in the browser; tax bands already stored as kobo integers, e.g. `80000000` = N800,000; `Intl.NumberFormat("en-NG")` already used) (local: `/tmp/claude-0/s/443427491454/scratchpad/ceeledger-v2/index.html`).
- Connector library `ceeledger_sources` (local: `/home/user/gate-mcp/ceeledger_sources`): 21 connectors; 17 are `fixture_tested`, 4 are `csv_only`, none is `verified_live`. All connector tests run offline through a `FakeTransport` against fixtures "shaped from official doc examples", not recorded from live accounts (local: `tests/sources/conftest.py`, `tests/sources/test_gate.py`).
- Earlier research (local): `foundation-architecture.md` (data model, cost basis, NDPA, audit log), `phase2/nigeria-crypto-tax-law.md`, `phase2/nrs-filing-and-api.md`, `phase2/integrations-feasibility.md`, `sources/00-popularity-ranking.md`. This file builds on them and does not repeat their legal findings. Where a legal fact matters to engineering, I cite them.

Fetch limits: Firecrawl credits were exhausted, so I used Treg (page text only). The egress proxy blocks direct curl to most hosts. Several pages were truncated before the section I wanted. Those claims are marked UNSOURCED even where I list the page as background reading.

---

## 1. Ledger data model

### 1.1 Recommendation in one paragraph
[R] Keep the three-layer design from `foundation-architecture.md` (local) and tighten it. Layer 1 is immutable raw records (hash, revision). Layer 2 is a double-entry journal, quantity-denominated per asset, derived and append-only. Layer 3 is rebuildable projections (lots, disposals, tax runs, reconciliation, dashboards). Add one point that earlier research did not make explicit: the asset-quantity ledger and the naira accounting view are two different things. The accountant-facing NGN journal (Zoho, Xero, CSV) must be produced from lot-engine output (proceeds, cost, realised gain) through an export mapping layer. It is not the asset ledger renamed.

### 1.2 Double-entry, per asset and per account
- Model one "ledger" per asset: balancing is checked inside each asset, never across assets. TigerBeetle's data model does exactly this: ledgers partition accounts by currency or asset type, only accounts on the same ledger transact directly, and currency exchange is expressed as atomically linked transfers (src: https://docs.tigerbeetle.com/coding/data-modeling/).
- [R] A swap or P2P sale posts two balanced legs through per-asset clearing accounts (the example in `foundation-architecture.md` section 2.2 is correct). Do not post a single entry that sums NGN and USDT.
- Account identity [R]: `(taxpayer, venue, wallet_or_subaccount, asset, account_type)`. Connector events already carry `account_id`, `source`, `network`, `address` and `tx_hash` (local: `core/models.py`), so this is a mapping, not new data collection.
- [R] Enforce `sum(debits) = sum(credits)` per entry per asset with a deferred constraint trigger in Postgres, plus a nightly job that proves a trial balance of zero per asset per taxpayer. Alert on any non-zero result. This is the structural fix for the "totals do not reconcile" defect class found in the v1 audit (local: `foundation-architecture.md` section 1.1).
- Should the MVP use a dedicated ledger database such as TigerBeetle? [R] No. TigerBeetle's own docs say its ledgers hold only numeric ids and you keep metadata in a separate control-plane database (src: same URL). That means two systems of record for a small team. Postgres with constraints and tests is enough at CeeLedger's scale (UNSOURCED: tens of thousands of events per user over many years, not millions of TPS).
- Asset scales are hard to change later. TigerBeetle says accounts and transfers are immutable and changing a ledger's scale means a new ledger and copying accounts (src: same URL). [R] Choose a generous scale per asset at creation: NGN 2 (kobo) is the legal minor unit, but store NGN valuations at scale 6 or more where rates are applied, and store token amounts at the token's native decimals (BTC 8, USDT 6 on common chains; 18 on EVM natives) (decimals per chain: local `foundation-architecture.md` section 6.1, whose source grade is its own).

### 1.3 Immutable events versus derived state
- Immutable: raw provider payloads (verbatim, SHA-256, revision counter), user-entered adjustments (as events), classification decisions (who or which rule, which version), price and FX observations, tax-run snapshots, export packages.
- Derived and rebuildable: balances, lots, disposals, gain schedules, match suggestions, readiness checks.
- Corrections are reversal plus repost, never UPDATE (same pattern as TigerBeetle's "accounts and transfers are immutable", src above).
- Provider records change after first sight (pending to completed). The library already models `status` and a stable `external_id` (local: `core/models.py`), and `state.py` re-syncs from 2 days before the cursor so late-settling records are picked up (local: `state.py`). [R] Persist these as `raw_record(connection_id, kind, external_id, revision, payload_sha256)` with a unique key on `(connection_id, kind, external_id, payload_sha256)`: an unchanged payload is a no-op, a changed one creates revision n+1 and triggers re-derivation of only the affected entries.
- Defect found in the current code that matters at this step: `LedgerEvent.dedupe_key` is `(source, kind, external_id)` with no tenant or connection component (local: `core/models.py`). That is fine inside one `sync()` call, but two users' order ids can collide in a shared table. [R] The DB key must include `connection_id`.

### 1.4 Restating when rules or prices change (bitemporal)
- Martin Fowler's framing fits exactly: "actual history" (what we now believe happened) versus "record history" (what we believed on a given date), with retroactive corrections and the tax-authority question "what did you report then" (src: https://martinfowler.com/articles/bitemporal-history.html). TigerBeetle documents the same idea via a second timestamp field (src: https://docs.tigerbeetle.com/coding/data-modeling/).
- [R] Concrete design:
  - Every price, FX rate, and rule value has `valid_from/valid_to` (when it applies) and `known_from/superseded_at` (when we learned it). Superseding never deletes.
  - A `tax_run` freezes: input hash, rule-pack version, rate-set version, policy flags, engine git SHA. A filed run is immutable and stays reproducible.
  - A restatement is a new run. Ship a run-diff report: for each disposal, did the change come from a rate-set change, a price change, a user override, a rule change, or a late event? Accountants need this explanation more than the new number.
  - Restating year N changes loss carry-forwards into year N+1 and onward, so recompute forward and show downstream changes before the user confirms.

### 1.5 Lots: FIFO and weighted average
- NRS position (administrative guidance, not statute): FIFO by default, weighted average cost if elected consistently from the start and never switched retrospectively; specific-ID not offered (local: `foundation-architecture.md` section 3.1, citing Circular 2026/21 para 9.3.3(3); circular URLs in section 13).
- [R] Engine design:
  - One pool per `(taxpayer, asset)` by default, with wallet scoping as a policy flag (the NRS text is silent; own-wallet moves are not disposals for individuals) (local: `foundation-architecture.md` section 3.2).
  - Lots are integers (quantity in minor units, basis in USD and NGN at fixed high scale). FIFO is a queue. WAC is a pooled lot whose per-unit cost is a `fractions.Fraction`, rounded once per consumption slice using a stated rounding rule.
  - Splitting proceeds and fees across several consumed lots must conserve totals exactly: allocate by largest-remainder so slices sum to the disposal total to the last minor unit. Property test: sum of slices equals disposal, always.
  - Shortfall (selling more than the pool holds) is a first-class result that blocks export, not a negative lot. Unmatched incoming transfers create a lot with `origin = transfer_in_unknown` and unknown basis, flagged (local: same section).
  - The method election is data: `method`, `elected_from`, `locked_at`. Changing it after lock is refused by the domain layer.
- Multi-year state: a lot bought in 2024 can be consumed in 2027, so lot queues cross years and must be rebuildable "as of" any date. [R] Store sealed year-end lot snapshots inside each `tax_run` for speed and audit, and rebuild from the journal when inputs change.

### 1.6 Transfer matching and fees
- Own-wallet transfers (same owner, no change of beneficial ownership) carry basis and holding period over (local: `foundation-architecture.md` section 3.1, Circular para 7.2.2).
- [R] Matching order: (1) exact join on `tx_hash` when both sides have it, because events already carry `tx_hash`, `address` and `network` (local: `core/models.py`); (2) otherwise a scored match on asset, direction, time gap, amount within the network-fee tolerance, network; (3) leave unmatched in the review queue. Never auto-assume "own wallet" for an unknown address.
- Fees: store gross, fee and net as separate postings with `fee_asset` (the connector model already has `fee_asset` and `fee_qty`, local: `core/models.py`). Treatment is a policy flag with accountant-visible default (acquisition fees added to basis, disposal fees deducted from proceeds, network fees on own transfers as per the policy in `foundation-architecture.md` section 3.2). NRS Circular 2026/03 para 7.1(a) says incidental costs are deducted from proceeds (local: `phase2/nigeria-crypto-tax-law.md` section 16). Record which lot funded a fee.

### 1.7 Price and FX provenance
- Reuse the tier waterfall from `foundation-architecture.md` section 3.2 (user override with evidence, NRS-approved aggregator if one is ever published, CBN NFEM, venue-reported price, previous business day), with these additions [R]:
  - Each observation stores request parameters, response hash, vendor, `licence_flags` (may we cache, may we display, may we put it in an export), fetched_at, and the tier. A vendor licence that forbids caching changes the architecture, so check it before choosing a price vendor. Vendor terms were not read; commercial-use status of free tiers is contradictory in earlier research (local: `phase2/integrations-feasibility.md` section 3).
  - There is no confirmed official machine-readable NFEM feed; earlier research found only the CBN rates page and third-party redistributors (local: `phase2/integrations-feasibility.md` section 2). [R] Build an `fx_rate` importer that ingests dated documents or CSV exports, stores the file hash, and supports manual entry with evidence. Treat any scraper as a convenience that is allowed to fail loudly.
  - A missing Category 1 rate blocks export. A fallback rate downgrades the readiness check to a warning and lists every affected disposal.

### 1.8 Dates, time zone, and year of assessment
- Lagos is UTC+1. I checked in Node 22.23.5: `Intl.DateTimeFormat('en-NG',{timeZone:'Africa/Lagos',dateStyle:'medium',timeStyle:'short'})` formats `2026-12-31T23:30:00Z` as `1 Jan 2027, 00:30`. So a disposal at 23:30 UTC on 31 December is a 2027 disposal in Lagos and a 2026 disposal in UTC (src: local run on this machine, Node v22.23.5, `Intl.supportedValuesOf('timeZone')` includes `Africa/Lagos`). This moves a disposal across tax years.
- [R] Store the UTC instant. Derive `tax_date` using a stated time-zone policy (default `Africa/Lagos`), keep the policy version in the tax run, and put the choice in the sign-off checklist. The law's treatment is not stated in the texts read (UNVERIFIED).
- Year basis: NRS Circular 2026/03 shows 2026 disposals filed on a preceding-year basis, assessed in year of assessment 2027 (Illustration 4 shows a 2026 disposal under "2027 YOA") (local: `phase2/nigeria-crypto-tax-law.md` section 16, primary circular read there; circular URLs in section 13). [R] The model must carry two labels: `disposal_year` (calendar year of `tax_date`) and `year_of_assessment` (a rule-engine function of `disposal_year` and regime). Never name a column "tax_year" without saying which one. Pre-2026 disposals fall under the old regime (flat 10 percent, actual-year basis) per the same circular (local: same section), so the regime function keys on `tax_date`.
- Losses: NRS says digital-asset losses offset only digital-asset gains and carry forward indefinitely (local: `phase2/nigeria-crypto-tax-law.md` section 11 rows 11-12). [R] Model `loss_carryforward(taxpayer, year_of_assessment, amount_ngn)` as a derived table per run, with a visible chain from year to year.

### 1.9 Money as integers or Decimal
- Postgres `bigint` tops out at 9,223,372,036,854,775,807, so an 18-decimal token overflows at about 9.22 tokens (src for the limit: https://www.postgresql.org/docs/current/datatype-numeric.html; the division is mine). `numeric` is exact with up to 131,072 digits before and 16,383 after the decimal point (src: same page).
- [R] Decision:
  - Database: `numeric(78,0)` for integer minor units (covers uint256-sized balances), never `float`/`real`. Rates and per-unit prices as `numeric` with a fixed documented scale, or as integer numerator/denominator pairs where exactness through a chain of multiplications matters.
  - Application: Python `int` for minor units; `fractions.Fraction` inside the lot engine; `Decimal` only at the boundary where connectors parse the provider's string. The existing connectors already parse strings into `Decimal` and never go through `float` (local: `core/models.py` docstring; `connectors/binance.py` `_d`). Keep that, then convert once with `to_minor(asset, Decimal)` that raises if the value has more decimals than the asset scale.
  - JSON on the wire: amounts are strings of integer minor units plus `asset` and `scale`. The prototype's kobo-integer bands show the habit is already there (local: `index.html` line 285).
  - Round only at report lines, with one documented rule stored in the tax run. NRS texts read do not specify one (UNVERIFIED), so make it a policy flag.
- Defect to fix in the current connector code: `_d()` in `binance.py` returns `None` when a value fails to parse (`InvalidOperation`) (local: `connectors/binance.py`). A malformed amount silently becomes "no value". [R] Required amount fields should raise a `ParseError` that quarantines the record (section 3.4). `csv_import.py` already follows the right rule: it collects row errors and never drops silently (local: `csv_import.py` docstring).

---

## 2. Versioned, cited tax-rule engine as data

### 2.1 What good looks like
OpenFisca is the closest public precedent. Its parameters are YAML files holding dated values, with optional `metadata.reference` for the legislative citation, a `unit`, and an `expected` marker for announced future values. It supports marginal-rate scales (brackets with their own dated rates and thresholds) and tells authors to create a parameter for every number in the law instead of hard-coding it. Authors can also write YAML tests (src: https://openfisca.org/doc/coding-the-legislation/legislation_parameters.html and https://openfisca.org/doc/key-concepts/parameters.html). Its own docs note the ordering of dates has no effect and recommend adding a legislative reference to every value (same page).

[R] Borrow the file format and discipline, not the engine. OpenFisca's computing model is vectorial over many persons (docs navigation lists "Vectorial computing", src: same page), which is the wrong shape for sequential, integer-exact lot consumption. Catala (a law-as-code language) exists as an alternative; I did not evaluate it (UNSOURCED).

### 2.2 Proposed rule-pack format [R]
One repo directory `rules/ng/` with YAML, loaded and validated at build time:

```
# rules/ng/pit/bands.yaml
id: ng.pit.bands
type: marginal_rate_scale          # same idea as OpenFisca
unit: {threshold: NGN_minor, rate: fraction}
values:
  - effective_from: 2026-01-01
    known_from: 2026-12-07         # when WE learned this value
    brackets:
      - {up_to: 80000000,   rate: 0}
      - {up_to: 300000000,  rate: 0.15}
      - ...
      - {above: 5000000000, rate: 0.25}
    source:
      instrument: "Nigeria Tax Act 2025, Fourth Schedule"
      section_ref: "s.58 and Fourth Schedule (numbering as printed in the bill copy; certified text unread)"
      url: https://taxsummaries.pwc.com/Nigeria/Individual/Taxes-on-personal-income
      archived_sha256: "<hash of the stored PDF or page>"
      retrieved_at: 2026-12-07
      authority: statute | circular | secondary | unverified
      confidence: verified | single_source | unverified
    owner_review: {by: "<tax professional>", at: null}
```
Rules for the rule pack:
- Every value has `effective_from`, `known_from`, and a `source` block. Values with `authority: unverified` can be used in estimates but a CI check forbids them in a filing export path.
- Two kinds of data: numbers (bands, rates, dates, thresholds, penalties) and policies (booleans or enums that select behaviour). Policies include `usd_referenced_gain`, `stablecoin_gain_mode`, `fee_policy`, `stamp_duty_in_basis`, `wht_credit_enabled`, `method_default`, `tax_date_timezone`, `rounding`. The Circular's enforceability is contested and it states no effective date, so each NRS-circular rule must be a switchable policy, not code (local: `phase2/nigeria-crypto-tax-law.md` sections 1 and 12).
- Regimes key on `tax_date`: pre-2026 (old regime) versus 2026 onward (local: same file, section 16).
- Store the source documents themselves (PDF or page text) in object storage with SHA-256. The hash is what "cited" means when a page later changes.
- Rule changes ship through the normal pull-request path with a required second reviewer who is a tax professional, and the pack gets a semantic version. A `tax_run` records the pack version, so old runs replay.

### 2.3 Golden tests [R]
1. Band tests with exact kobo boundaries. Using the six bands (local: `phase2/nigeria-crypto-tax-law.md` section 11), cumulative tax at the band edges is: 0 at N800,000; N330,000 at N3,000,000; N1,950,000 at N12,000,000; N4,680,000 at N25,000,000; N10,430,000 at N50,000,000; N22,930,000 at N100,000,000 (my arithmetic from those bands). Test one kobo below, at, and above every edge.
2. NRS Illustrations 1-3 from Circular 2026/21 (stamp duty net units; USD-referenced gain with the NAFEM conversion; swap disposal and new basis), as listed in `foundation-architecture.md` section 3.2 (local).
3. Circular 2026/03 Illustration 4 for the year-of-assessment label (local: `phase2/nigeria-crypto-tax-law.md` section 16).
4. Boundary tests for the Lagos time-zone rule (section 1.8): 23:30 UTC on 31 December.
5. Property tests: conservation (sum of slices equals disposal), no negative lots, replay determinism (same inputs and pack give byte-identical output), FIFO versus WAC agree on single-lot cases, run twice with shuffled input order gives the same result. Use Hypothesis or similar (UNSOURCED; not fetched).
6. Each golden file records the source paragraph. If an illustration is later found inconsistent with the certified text, the failing test is the alert.

---

## 3. Ingestion pipeline

### 3.1 What exists today (local)
- A clean `Connector` contract: `ping()`, `verify()` (one authenticated read-only call that flags risky permissions), `fetch(kind, since, until)` yielding `LedgerEvent`, and a provided `sync()` that isolates failures per kind (local: `core/base.py`).
- A shared `HttpClient`: retry on 429 and 5xx with exponential backoff, honours `Retry-After`, `min_interval` throttle, injectable transport and clock (local: `core/http.py`).
- An error taxonomy that maps well to operational handling: `AuthError`, `SourcePermissionError`, `RateLimitError(retry_after)`, `ApiError`, `UnsupportedError` (local: `core/errors.py`).
- File-based cursors with a 2-day overlap that never advance past a failed kind (local: `state.py`).
- Read-only by construction: the Binance connector whitelists paths and issues only GET (local: `connectors/binance.py` docstring and `_ALLOWED_PATHS`).
- Ad hoc per-connector rate constants: Gate `min_interval=0.06`, Bitget and Breet `0.15`, Bybit `0.65`, Busha `0.7` (documented 100 requests per minute), Binance a soft weight cap of 5,400 of a documented 6,000 per minute example (local: connector sources).

### 3.2 Production job model [R]
- Replace "run `sync()` from a CLI" with persisted jobs: `sync_job(connection_id, kind, window_start, window_end, attempt, state, error_class, retry_at)`. A job is idempotent: its natural key is `(connection_id, kind, window_start, window_end, connector_version)`, and writes are upserts on the raw-record key from section 1.3. The in-memory `seen` set in `Connector.sync()` is only a within-call optimisation and cannot be the source of truth.
- Cursors: store per `(connection, kind)`, not a single min across kinds. In `state.since_for()` the slowest kind drags all kinds back, and the saved `_until` key is mixed in with the kind keys (local: `state.py`). [R] Advance each cursor to the end of the window that completed successfully minus a per-kind safety lag, not to the latest event timestamp. A pending P2P order older than the 2-day overlap would otherwise never be revisited. Also re-open any record still in `pending` status on each run, regardless of age.
- Scheduling: daily by default, plus on-demand "sync now", plus a throttled low-priority backfill queue for first connection (history can span years; Binance deposits and withdrawals are queried in 89-day windows, C2C and Convert in 30-day windows per the connector's own notes, local: `connectors/binance.py`). Add jitter per connection so 10,000 daily syncs do not fire at the same minute.
- Queue technology: see section 5.

### 3.3 Rate-limit budgets [R]
Move the ad hoc constants into declarative per-provider policy objects: `{scope: credential|ip|account, unit: requests|weight, per: 60s, burst, soft_cap, backoff}`. Enforce them with a shared token bucket (Postgres advisory locks or Redis) so concurrent workers share one budget per `(provider, credential)` and per egress IP. Binance's own limits are expressed as weights on a per-IP basis and as UID-weighted endpoints (local: connector comments on the fiat endpoint weight of 45,000), so the bucket must support both. Honour `Retry-After` first, then back off.

Egress constraints that affect hosting (local, from connector `SourceInfo`): Yellow Card requires an IP allow-list (`ip_whitelist="required"`), and Binance refuses some cloud and VPN IP ranges and some regions (HTTP 451 or 403) (local: `connectors/binance.py` `region_notes`). [R] Plan for static egress IPs per region from day one, and test each exchange from the actual production egress IP before choosing a host. Whether a Lagos data-centre IP range is accepted by each exchange is UNVERIFIED.

### 3.4 Failure handling and dead letters [R]
Classify by the existing exception types:

| Error | Retry? | Where it goes |
| --- | --- | --- |
| `AuthError`, `SourcePermissionError` | No | Connection marked "needs attention"; user notification with the key-fix steps from `docs/sources/<slug>.md` |
| `RateLimitError` | Yes, after `retry_after` | Delayed job; budget penalty for that credential |
| `ApiError` 5xx or timeout | Yes, exponential backoff with jitter, capped | After N attempts: parked job and a health alert |
| `ParseError` (new) | No | Quarantine table with raw payload, connector version, field path; excluded from the ledger until fixed; counted in the drift metric |
| `UnsupportedError` | No | Informational only |

A "dead-letter" item is never silently discarded. The review UI shows quarantined records so the user can see "3 Binance withdrawals could not be read".

### 3.5 Connector health and drift [R]
- Per-connection and per-provider SLIs: success rate, freshness (age of last successful sync), parse-error ratio, 429 ratio, p95 latency, unknown-field count, missing-field count.
- Schema-drift detection: parse each response through a typed model that tolerates unknown fields but records them (and records missing expected fields). Alert on a non-zero rate, not on the first occurrence. This catches silent vendor changes before totals are wrong. (Pydantic-style `extra=allow` is the usual mechanism; UNSOURCED, not fetched.)
- Live canaries: one dedicated read-only test account per top exchange, run nightly through the production code path with scrubbed recordings. Today 0 of 21 connectors are `verified_live` (local: `catalog.build_catalog()` output), so the catalogue's honest status field should become computed from canary results, not a hand-set string.
- Vendor change watch: hash the vendor's changelog or API-docs page weekly and open a ticket on change. Connectors already record `docs_url` and a read date (local: `core/models.py` `SourceInfo.docs_url`).

### 3.6 Contract tests [R]
Three tiers, all in CI:
1. Fixture tests (exists). Hand-shaped from docs. Good for logic and signing vectors, but they cannot detect that the doc was wrong or out of date, which is exactly the risk for the 17 `fixture_tested` connectors.
2. Recorded cassettes from real accounts (own staff accounts first), scrubbed of keys, addresses and names, replayed offline; re-record on a schedule, and diff the recording against the previous one. Tools such as vcrpy and pytest-recording do this (UNSOURCED; the pages did not load).
3. Schema contracts: a JSON-schema or typed model per endpoint that the cassette and the canary both must satisfy. Where the vendor publishes OpenAPI (Breet's connector notes it read one, local: `connectors/breet.py`), diff against it.

### 3.7 Keeping 21 connectors maintainable [R]
- Tier by usage. Earlier research found Binance, Bybit and OKX dominate Nigerian use, with Quidax, Luno and KuCoin the leading local or regional names by traffic (local: `sources/00-popularity-ranking.md`; the underlying survey was run by Quidax and the sample is unsourced). Put live verification, canaries and cassette refresh effort on those six. Keep the rest at fixture level plus CSV fallback, and say so in the UI.
- Declarative where possible: seven connectors are HMAC-signed REST exchanges with similar shapes (Binance, Bybit, OKX, Gate, MEXC, KuCoin, Bitget; local: `catalog` categories). Extract the signing, pagination, window iteration and status maps into shared helpers and data tables; keep Python only for genuine quirks. The existing `core/pagination.iter_windows` and `core/signing` are the start (local).
- One checklist per connector (permissions, `verify()` risky-permission flags, region notes, history limits, rate policy, canary account, fixture set, CSV fallback, doc date). `SourceInfo` already holds most of it (local: `core/models.py`).
- Treat CSV import as a first-class connector, not a fallback: four platforms are `csv_only`, and `csv_import.py` already refuses to ship presets whose column layout was not confirmed on an official page (local: `csv_import.py` docstring).
- Enforce the safety invariants by test: no connector may issue a non-GET request or call a path outside its allow-list, and `verify()` must report trade or withdraw permissions as risky. [R] Refuse to store a key that has trade or withdraw rights unless the user explicitly overrides after a warning.
- A multi-exchange library such as CCXT could serve as a cross-check; I did not evaluate its coverage of Nigerian P2P venues (UNSOURCED).

---

## 4. Reconciliation and review-queue engine

### 4.1 Current logic (local)
- Library: `p2p_match.match_p2p` scores amount (0.6 exact, 0.4 within a 0.5 percent tolerance), time proximity (up to 0.3, linear over a 6-hour window), reference in narration (+0.2) and counterparty in narration (+0.1), capped at 1.0; "confident" is at least 0.9; matching is greedy, one-to-one, in event-time order (local: `p2p_match.py`).
- Prototype v2: amount 70 percent, timing 30 percent, "high confidence" at 95 percent with a 15-point margin over the runner-up (local: `research/00-SUMMARY.md`).
- Two scoring rules for one concept is a defect waiting to happen. [R] One versioned scoring config, used by both the engine and the UI copy.
- Greedy one-to-one assignment can steal a bank row from a better match later in time order. [R] Generate candidates per event, then solve a global assignment (for example the Hungarian algorithm, UNSOURCED) with the margin rule, and allow one-to-many and many-to-one links (batched settlement, split payments, fees).

### 4.2 Design [R]
Pipeline: candidate generation (blocking on direction, amount window, time window, network) then features then score then global assignment then policy gate (auto-confirm, queue, reject).
- Three problems, three engines, one queue UI (as argued in `foundation-architecture.md` section 4.1, local): crypto leg to bank leg; own-wallet transfer pairs; duplicate or overlapping imports (API versus CSV; `csv_import.find_overlaps` exists, local).
- Deterministic joins first (exact `tx_hash`, exact payment reference), scored matching second.
- Every suggestion stores: algorithm version, feature vector, per-feature contribution, the runner-up and margin, and an input hash. The UI shows the reasons (the library already returns a `reasons` list, local: `p2p_match.Match`).
- Auto-confirm only above a high threshold and a margin, and never for first-seen counterparties or amounts above a user-set ceiling. Bulk-confirm only high-confidence items (the prototype already does this, local: `00-SUMMARY.md`). Targets to track: precision of auto-confirmed matches (aim for 99.5 percent or better; this number is my proposal), queue size, median time to clear.
- Queue ordering: value times uncertainty, then age. Keyboard-first (J/K/Enter, undo) as in the prototype (local: `00-SUMMARY.md`).

### 4.3 User corrections as training data [R]
- Log each decision as a labelled example: accepted, rejected, reassigned, split, with a snapshot of the feature values at decision time (not just IDs, because IDs can later be restated).
- Use them in this order: (1) offline tuning of weights and thresholds by logistic regression with calibration; (2) per-user learned rules shown as explicit, editable rules ("narration contains X means counterparty Y"), never hidden model state; (3) shadow-score any new model next to the live one and promote only if auto-confirm precision does not fall.
- Counterparty name resolution is a record-linkage problem. Splink implements the Fellegi-Sunter model, can learn parameters without labelled data, runs on DuckDB or a PostgreSQL backend, and gives visual diagnostics (src: https://raw.githubusercontent.com/moj-analytical-services/splink/master/README.md). It is a later-phase candidate for deduplicating counterparties. Its README says it works best with several weakly correlated columns, and bank narrations are short strings (same page), so test before committing.
- Privacy: narrations contain third parties' names who never consented (local: `foundation-architecture.md` section 6.2). Train on pseudonymised features by default, keep per-tenant data separated, and make cross-tenant learning opt-in with counsel's view on NDPA (basis not verified).

---

## 5. Stack options, hosting, and residency

### 5.1 Options compared (recommendations are mine; no benchmark data was gathered)

| Option | Strengths | Weaknesses | Fit |
| --- | --- | --- | --- |
| A. Django (Python) modular monolith + React/TS SPA + Postgres + Postgres-backed queue | One language for connectors, ledger, tax engine and workers (connectors are already Python). Built-in auth, admin site (an ops and support console for free), migrations, ORM. Fewest moving parts for a small team. | Admin is not a customer UI; async story is adequate, not elegant. | Best default |
| B. FastAPI (Python) + React/TS + Postgres + Celery or Procrastinate | Typed OpenAPI by default; good for an API-first partner product. | You assemble auth, admin, migrations, permissions yourself. | Good if the API is the product |
| C. Next.js (TypeScript) full stack + Python workers | One frontend language; SSR/edge options. | Two languages and two deployment units; money and tax logic would have to live in Python workers anyway, so the TS server adds little. The product is an authenticated app with no SEO need. | Not for the core; fine for a marketing site |
| D. TS everywhere (NestJS or similar) | One language. | Throws away the Python connector library and its tests; Decimal and integer math libraries are weaker for this job (UNSOURCED). | Only if the team is TS-only |

[R] Recommended default: Option A. Django modular monolith, with `ledger`, `rules`, `connectors`, `recon`, `reports`, `accounts` as separate Django apps with explicit interfaces; DRF or django-ninja for the API (UNSOURCED, not compared); Vite + React + TypeScript SPA for the app; a separate static marketing site. Split services only when a measured bottleneck demands it.

### 5.2 Database, queue, storage, search [R]
- Postgres is the only system of record: JSONB for raw payloads, row-level security keyed on `tenant_id` and `taxpayer_id` (as in `foundation-architecture.md` section 6.4, local), partition large event tables by taxpayer or time later (UNSOURCED).
- Queue: start with a Postgres-backed queue so there is no new infrastructure and enqueueing can join the same transaction as the data change. Procrastinate is a Python task library that uses PostgreSQL for task definitions, locks and dispatch, supports retries, periodic tasks and task locks, and has Django integration; it needs Python 3.11+ and PostgreSQL 15+ (src: https://raw.githubusercontent.com/procrastinate-org/procrastinate/main/README.md). Caveat from the same README: the project says it is looking for additional maintainers, which is a continuity risk. Fallback: Celery with Redis (widely used, UNSOURCED). Temporal is worth reconsidering only if multi-step, human-in-the-loop workflows (for example filing flows spanning days) outgrow job rows; I have no evidence on its operating cost for a small team (UNSOURCED).
- Object storage (S3-compatible): rule source documents, raw import files, generated reports, with object lock or retention for report archives and per-tenant key prefixes. The retention period is six years after the year of assessment for individuals under NTAA s.31(5) (local: `phase2/nigeria-crypto-tax-law.md` section 7, primary text).
- Search: skip a search engine for MVP. Postgres full-text and `pg_trgm` on narrations and counterparties (UNSOURCED) is enough; add a dedicated engine only if the review queue proves slow.

### 5.3 Hosting and data residency (Nigeria)
Facts from earlier research (local: `phase2/integrations-feasibility.md` section 7; secondary sources, some UNVERIFIED there):
- No AWS, Azure or Google Cloud region exists in Nigeria; AWS lists a Lagos Local Zone that extends Cape Town; Nigerian providers include Rack Centre, MainOne/Equinix, Galaxy Backbone, MTN Cloud, Layer3, Nobus. Prices not verified.
- NDPA 2023 Part VIII governs cross-border transfers (adequacy, an NDPC-approved instrument, or narrow exceptions); GAID 2025 became effective 19 Sep 2025 (local: same section).
- A CBN data-localisation circular dated 15 Jun 2026 reportedly requires payment and financial transaction data generated in Nigeria to be stored in Nigeria by 1 Jan 2027, aimed at licensed payment participants; unlicensed tech firms are not expressly named (local: same section, Mondaq/PwC/BusinessDay analysis, not the circular itself). CeeLedger holds bank data via an aggregator, so expect indirect pressure from aggregators and banks.

[R] Recommendation:
1. Build residency-ready: containerised, Terraform or similar, S3-compatible storage, plain Postgres, no hyperscaler-only managed services in the data path. Then "move the region" is a restore plus a DNS change, not a rewrite.
2. Put the primary datastore (bank data, identity flags, ledgers, raw payloads) in Nigeria before bank feeds go to general availability. Private beta can use a nearby region (Cape Town, AWS af-south-1; UNSOURCED for availability and latency) only with a DPIA and a transfer basis documented by counsel.
3. Keep offshore only what is non-personal or pseudonymised: error telemetry, build artefacts, public rule documents.
4. Test every exchange connector from the intended egress IP (section 3.3) before committing to a host.
5. Ask counsel whether CeeLedger is itself in scope of the CBN circular and whether the NDPC treats it as a data controller of major importance (earlier research expects registration, local: `foundation-architecture.md` section 6.2).
Operating cost of a Nigerian data centre for a small team (power, uplink, support SLAs) is UNVERIFIED; get quotes from at least two providers.

---

## 6. Frontend

### 6.1 Migration path from the single file [R]
The prototype loads React 18, ReactDOM and Babel from cdnjs and compiles JSX in the browser (local: `index.html` lines 232-238). That is fine for a prototype and wrong for production: slow first paint on weak phones, a third-party runtime dependency, and no type checking. Steps:
1. Cut the file along the seams that already exist (a `BANDS` constant, a `fifo()` function, a validation list, page components and hash routing, local: `index.html`). Move the pure tax and cost-basis functions first into a TypeScript package with the golden tests from section 2.3, because that code must move to the server anyway; the browser should only render server results. Never let the client compute filings.
2. Vite + React + TypeScript SPA; component library as a separate package.
3. Design tokens: the prototype already uses CSS variables. [R] Keep CSS custom properties as the contract and generate them from one tokens file (JSON). Use headless, accessible primitives (Radix UI or React Aria, UNSOURCED) styled with the tokens, rather than adopting a heavy visual kit.
4. State: TanStack Query for server state; a small store (or React context) for UI state; URL as the state for filters and the active queue item (hash routing exists today). Avoid a global client-side copy of the ledger.

### 6.2 Tables, keyboard, and accessibility
- Accountant tables are the core screen. The W3C ARIA Authoring Practices grid pattern fits keyboard-first use: a grid is one tab stop, arrow keys, Home, End, Page Up and Page Down, and Ctrl+Home/End move between cells, every cell should be focusable, and the author must write the focus management (src: https://www.w3.org/WAI/ARIA/apg/patterns/grid/). The same page says to prefer a plain table pattern when content is not interactive. [R] Use plain `<table>` for read-only reports and the grid pattern only for the editable review and journal tables.
- Virtualisation: render only visible rows with a library such as TanStack Virtual (UNSOURCED, not fetched). Note the interaction with the grid pattern: focus must survive row unmounting, so keep the focused row mounted and test with a screen reader.
- Testing: Playwright documents accessibility testing and says it can catch many classes of accessibility problems (the page extract truncated after "A few examples of problems this can catch include", src: https://playwright.dev/docs/accessibility-testing). Add automated axe checks in the Playwright suite. Automated tools find only a subset of issues (UNSOURCED), so [R] add a manual keyboard and screen-reader pass per release for the queue and the filing pack. Contrast: v2 already uses near-black text on gold because Ceetrine's white-on-gold is about 2.9:1 (local: `00-SUMMARY.md`).

### 6.3 Performance, offline and PWA for low-end Android and slow networks
- Android had 85.96 percent of mobile OS share in Nigeria in November 2026 per StatCounter (src: https://gs.statcounter.com/os-market-share/mobile/nigeria). Device RAM and CPU distribution is UNVERIFIED. [R] Treat a mid-range Android on a congested 3G or 4G connection as the performance baseline.
- [R] Budgets and practices: route-level code splitting; no runtime Babel; ship the compiled bundle with hashed filenames and long-lived cache headers; self-host fonts with `font-display: swap` and a subset; paginate or virtualise any list beyond about 100 rows; prefer server-computed summaries over shipping all events; compress with Brotli (UNSOURCED); enforce a bundle-size budget in CI.
- Core Web Vitals are the standard way to measure this (web.dev lists LCP, CLS and INP as the Core Web Vitals, src: https://web.dev/articles/vitals, page extract truncated before the thresholds). The commonly published "good" thresholds (LCP 2.5 s, INP 200 ms, CLS 0.1) are UNSOURCED here. Measure with real-user monitoring segmented by device class and connection type, not only lab runs.
- PWA and offline [R]: cache the app shell with a service worker so repeat visits load without the network; show the last-synced dashboard and reports read-only offline with a clear "as of" stamp; do not support offline writes in the MVP (queued review decisions would need conflict rules against server restatement). Revisit offline decision queues after the review engine stabilises.

### 6.4 i18n and formatting for en-NG
I ran these in Node 22.23.5 (src: local run, this machine):
- `new Intl.NumberFormat('en-NG',{style:'currency',currency:'NGN'}).format(1234567.891)` gives `₦1,234,567.89`; with `currencyDisplay:'code'` and a negative number it gives `-NGN 5,000.00`.
- `Intl.NumberFormat('en-NG',{notation:'compact'}).format(5500892)` gives `5.5M`. Do not use compact notation in accounting tables.
- `Intl.DateTimeFormat('en-NG').format(new Date('2026-03-31T12:00:00Z'))` gives `31/03/2026` (day first), so en-NG dates are day-month-year; never parse user-typed dates with the default `Date` constructor.
- `Intl.NumberFormat('en-NG').format(123456789012345678901234567890n)` formats a BigInt without precision loss, so BigInt values from the API can be displayed exactly.
- `Intl.NumberFormat.supportedLocalesOf(['en-NG','yo','ig','ha','pcm'])` returned all five on this Node build. Support in a given browser's ICU build, and the quality of Yoruba, Igbo, Hausa and Nigerian Pidgin copy, is UNVERIFIED.
[R] Use `Intl` with a single formatting module: amounts rendered from integer minor units plus scale (no float round trip), dates rendered in an explicit time zone (`Africa/Lagos` by default, matching section 1.8), tabular numerals and right alignment for money. Start with English (en-NG) only; add Pidgin or other languages after the tax vocabulary is stable and professionally reviewed, because mistranslated tax terms are a liability.

---

## 7. Testing, CI/CD, flags, observability

### 7.1 Test pyramid [R]
Heaviest at the bottom, cheapest first:
1. Unit and property tests (money, lots, bands, matchers). Fast, run on every commit.
2. Golden-vector tests for the rule pack and the NRS illustrations (section 2.3).
3. Connector tests: fixtures, cassettes, schema contracts (section 3.6).
4. Integration tests against a real Postgres (not SQLite) covering constraints, row-level security with cross-tenant negative tests, migrations, and the queue.
5. A small number of end-to-end Playwright journeys: connect a source, import, resolve a review item, generate the filing pack, verify its hash.
6. Non-functional: load test of a large account (for example 200,000 events), restore-from-backup drill, accessibility checks.
7. Invariant monitors in production: nightly trial-balance-is-zero and "every filed run is reproducible" replays on a sample.

### 7.2 CI/CD and environments [R]
- Trunk-based development with short-lived branches; CI runs lint, type checks, the pyramid above, dependency and container scans, and a lint rule that forbids `float`, `parseFloat`, `Number()` and `toFixed` in money paths (proposed also in `foundation-architecture.md` section 6.1, local).
- Preview environment per pull request: an ephemeral container plus an ephemeral Postgres database seeded with synthetic data only (the prototype's sample dataset is a starting point), never production data, because bank narrations are personal data (local: `foundation-architecture.md` section 6.2).
- Database migrations follow expand then contract so deploys can roll back.
- Rule-pack releases are separate from code releases but gated by the golden tests and a tax-professional approval.
- Feature flags: start with a simple database-backed flag table scoped by tenant. OpenFeature is an open spec if you later adopt a flag service (UNSOURCED; not fetched). Use flags for: each new connector, each policy default in the rule pack, new matcher versions in shadow mode, export targets.

### 7.3 Observability and SLOs [R]
- Structured logs without payloads, tokens, or full account numbers (policy from `foundation-architecture.md` section 6.6, local); trace each sync job and each tax run end to end with OpenTelemetry (UNSOURCED); one correlation id from API request to job to export.
- Starting SLOs (proposals, to be tuned from real data; no external benchmark was used). Reading list, not verified in this session: https://sre.google/workbook/implementing-slos/ and https://sre.google/workbook/alerting-on-slos/.
  - App availability: 99.5 percent monthly in beta, raise later.
  - Freshness: 95 percent of active connections synced successfully within 24 hours; 99 percent within 72 hours.
  - Filing-pack generation: 99 percent succeed within 60 seconds for a typical account.
  - Correctness invariants: zero tolerance. A non-zero trial balance or a non-reproducible filed run pages someone, regardless of error budget.
  - Reconciliation: auto-confirm precision at or above 99.5 percent on audited samples.
- Status page per connector (healthy, degraded, down) driven by the health metrics in section 3.5, so users see "Binance sync degraded" rather than a wrong number.

---

## 8. Reports and exports

### 8.1 Filing pack and reproducibility [R]
- Source of truth for a pack is a canonical data bundle (JSON of the tax run: lots consumed, disposals, rates used with their tiers and sources, rule-pack version, policy flags, unverified-parameter list, engine git SHA). The PDF is a rendering of that bundle. Hash both the bundle and the final PDF bytes; print the bundle hash on every page footer, and keep a public verification endpoint that recomputes it.
- Determinism checklist: sorted rows with a total order, integer-based formatting, embedded and pinned fonts, creation timestamp taken from the tax run (not wall-clock), no random IDs in layout. Test: render twice, compare bytes.
- PDF engine: HTML-to-PDF on the server. WeasyPrint avoids a headless browser and is reported to offer PDF/A and PDF/UA variants (UNSOURCED; the docs page was not read). Headless Chromium print is the alternative. [R] Spike both on a 300-row schedule and pick on determinism, accessibility tagging and font handling.
- Every pack states what it is not: a computation aid, not an NRS filing; and lists open BLOCK and WARN checks. Do not label anything "Rev360-ready" until a real template is confirmed: earlier research found Excel templates but no public CSV schema or filing API, and is unsure what Rev360 accepts (local: `phase2/nrs-filing-and-api.md`).
- CSV: UTF-8, ISO 8601 dates, decimal strings without thousands separators plus a separate minor-unit column, a header row carrying schema version and run id, one row per lot-consumption slice. Excel quirks (BOM, leading zeros on hashes) should be handled by a tested exporter.

### 8.2 Signing [R]
Tiers, add in order:
1. SHA-256 manifest plus the hash-chained, externally anchored audit log (design in `foundation-architecture.md` section 6.5, local), plus the verification page. Enough for MVP.
2. Detached signature over the bundle with an Ed25519 key held in a KMS or HSM. Standard Webhooks makes the same argument for webhooks: asymmetric signatures let the private key stay in a KMS or HSM and consumers verify with a public key (src: https://raw.githubusercontent.com/standard-webhooks/standard-webhooks/main/spec/standard-webhooks.md).
3. PAdES signature with an RFC 3161 timestamp inside the PDF. pyHanko supports PAdES baseline profiles B-B, B-T, B-LT and B-LTA and RFC 3161 timestamps, but its README says the project is in beta and not yet production-ready (src: https://raw.githubusercontent.com/MatthiasValvekens/pyHanko/master/README.md). Whether NRS or Nigerian accountants will accept or require such signatures is UNVERIFIED (earlier research could not confirm acceptance of e-signed agent mandates, local: `phase2/integrations-feasibility.md` section 6). Do tier 3 only when a named customer asks.

### 8.3 Journal exports (Zoho Books, Xero)
- Generic journal CSV first (no vendor lock, no fees), then Zoho Books, then Xero; QuickBooks last, as in earlier research (local: `phase2/integrations-feasibility.md` section 5, which also lists Xero tier pricing from 2 Mar 2026 with conflicting figures, and the Zoho journal scope `ZohoBooks.accountants.CREATE`).
- Xero Manual Journals facts (src: https://developer.xero.com/documentation/api/accounting/manualjournals): endpoint `https://api.xero.com/api.xro/2.0/ManualJournals`; GET, PUT and POST; fields `Date`, `Status` (draft or posted), `LineAmountTypes`, `Narration`, `JournalLines`, `Url` ("Go to [appName]" link to the source document); in lines, `LineAmount` has debits positive and credits negative, and `AccountCode`, `TaxType` and up to two tracking categories; paging with `page` and `pageSize`; GET requests returning more than 100,000 manual journals are denied. Xero's per-line and per-request limits were not in the extract (UNSOURCED).
- [R] Export design: (1) a chart-of-accounts mapping step is mandatory (account codes in the target must exist); (2) post as DRAFT so the accountant reviews; (3) put the CeeLedger run id and journal id in `Narration` and the `Url` field; (4) record the target's returned journal id in an `export_batch` table so re-export updates or reverses instead of duplicating; (5) after a restatement, export reversing journals rather than editing posted ones; (6) the NGN journal comes from lot-engine output (proceeds, cost, realised gain) through the mapping layer in section 1.1, with accounting policy choices (how a crypto asset is classified and measured) set by the accountant per `phase2/ican-accounting-standards.md` (local; not re-checked here).

---

## 9. API and webhook design

### 9.1 API [R]
- REST with an OpenAPI 3.1 contract generated from code and checked in CI; URL-versioned (`/v1`), additive changes only within a version; deprecation headers.
- Auth: OAuth 2.0 authorization-code (with PKCE) for accountant and partner apps; personal access tokens for partners; scopes mirror the `access_grant` model (module, period, read versus comment, expiry, revocation) from `foundation-architecture.md` section 6.4 (local). TaxPro-type grants never see API keys, aggregator tokens, full identifiers or raw bank payloads. Authorisation is enforced in the API and again by Postgres row-level security.
- Money everywhere as `{ "amount": "123450", "asset": "NGN", "scale": 2 }` strings. Never JSON numbers. Timestamps ISO 8601 UTC, plus `tax_date` and its time-zone policy where relevant.
- Cursor pagination (opaque cursor), `updated_since` for incremental partner sync, and explicit `as_of`/`run_id` parameters so partners can request a frozen tax run rather than live state.
- Idempotency: every POST accepts an `Idempotency-Key`; replays return the stored response. The concept matches the IETF HTTPAPI draft on an Idempotency-Key header (the page failed to load, so I did not verify its current text or status, UNSOURCED) and TigerBeetle's use of ids as idempotency keys for lost-reply retries (src: https://docs.tigerbeetle.com/coding/data-modeling/).
- Rate limits per token and per tenant with `429` and `Retry-After`; long operations (report generation, large exports, re-computation) are asynchronous jobs returning `202` plus a status resource and a `report.ready` event.
- Audit every read of sensitive data and every export, with the grantee identity (design in `foundation-architecture.md` section 6.5, local).
- Sandbox tenant with synthetic data and published example payloads; generate SDKs from the OpenAPI file.

### 9.2 Webhooks (adopt Standard Webhooks) [R]
Standard Webhooks v1.0.0 (Apache 2.0) already specifies most of what is needed (src: https://raw.githubusercontent.com/standard-webhooks/standard-webhooks/main/spec/standard-webhooks.md):
- Headers `webhook-id` (stable across retries, usable as an idempotency key), `webhook-timestamp` (integer Unix seconds; verify within a tolerance to block replay) and `webhook-signature`.
- Signed content is `msg_id.timestamp.payload`; symmetric scheme is HMAC-SHA256 (`v1`, secret prefixed `whsec_`, 24 to 64 random bytes); asymmetric scheme is ed25519 (`v2a`) over the SHA-256 hash, with the endpoint id inside the signed content.
- The signature header is a space-delimited list to allow zero-downtime secret rotation; use a constant-time comparison; verify against the raw body, not a re-serialised JSON.
- Retries with exponential backoff, jitter and a multi-day schedule; success is any 2xx; `410 Gone` disables the endpoint; throttle on 429, 502 and 504; honour `Retry-After`; 15 to 30 second request timeout; notify the consumer through another channel and disable after prolonged failure.
- Thin payloads are advised where access should be audited or restricted: the receiver must call the API to fetch data, so each access is logged and scoped. This matches CeeLedger's access-grant model, so [R] send thin events (`type`, `timestamp`, ids) and never include amounts or counterparty names in a webhook body.
- Enforce HTTPS, support fan-out to several endpoints, and protect delivery against SSRF by sending through an egress proxy and a private subnet (the spec's SSRF section).
Proposed event types: `connection.created`, `connection.degraded`, `connection.needs_attention`, `sync.completed`, `sync.failed`, `review.item.created`, `review.item.resolved`, `taxrun.completed`, `taxrun.superseded`, `report.ready`, `access_grant.created`, `access_grant.revoked`.

### 9.3 Accountant-specific surface [R]
Client list with readiness status per client, read-only ledger and schedule views, comment threads tied to ledger objects, export jobs, and run-diff reports (section 1.4). Time-boxed support access is logged and approval-gated (local: `foundation-architecture.md` section 6.4).

---

## 10. Build order and MVP cut

Assumes 3 to 4 engineers and one part-time tax adviser. Durations are my estimates (UNSOURCED).

| Milestone | Weeks | Deliverable | Exit test |
| --- | --- | --- | --- |
| M0 Decisions and skeleton | 0-2 | Repo, CI, Django project, Postgres schema v0 (asset, account, raw_record, journal, posting), money module, rule-pack loader, ADRs for time zone, rounding, fee policy, pool scope, hosting region. Written questions to a tax professional on every UNVERIFIED legal point that blocks computation. | Trial-balance invariant test passes; `float` lint rule active |
| M1 Ledger and rules core | 2-6 | Journal derivation from normalised events, lot engine (FIFO and WAC), band calculator, year-of-assessment function, golden tests, tax-run snapshots. No UI beyond Django admin. | All golden vectors and property tests pass; replay is byte-identical |
| M2 Ingestion v1 | 4-9 | Persisted jobs, cursors, rate budgets, quarantine; three connectors (Binance, Bybit, OKX) plus the generic CSV importer and bank-statement CSV; connector health dashboard. | Re-run any window with zero duplicates; killed worker resumes; quarantine shows a deliberately broken record |
| M3 Review and reconciliation | 8-12 | Versioned scorer, transfer matcher, bank-to-P2P matcher, review queue API, decision log. | Precision on a hand-labelled set meets the agreed threshold |
| M4 Customer app | 8-14 | Vite/React/TS app: onboarding, connections, review queue (grid pattern), dashboard from server results, readiness checks, a11y and performance budgets in CI. Hosting decision executed. | Playwright journey passes; axe clean; budget met on a throttled mid-range Android profile |
| M5 Reports | 12-16 | Filing-pack PDF and CSV from the bundle, hash and verification page, generic journal CSV, sign-off checklist. | Render twice gives identical bytes; accountant reviews a real pack |
| M6 Accountants and beta | 14-20 | Access grants, accountant read-only portal, API v1 and webhooks, Zoho or Xero export, canaries on top exchanges, SLO dashboards, DPIA and NDPC registration steps done. | Closed beta with real accountants; restore drill passed |

What to cut for the MVP:
- Cut: PAdES signing; Pidgin and other languages; offline writes; native mobile apps; ML for matching (keep rules plus decision logging); dedicated search; Temporal; TigerBeetle; QuickBooks and Sage export; direct NRS filing (no confirmed public API, local: `phase2/nrs-filing-and-api.md`); connectors beyond the top three plus CSV; real-time sync; counterparty entity resolution.
- Do not cut: raw-record immutability, integer money, rule-pack citations, the BLOCK-gated filing pack, audit log, tenant isolation, reproducible runs, the quarantine path, row-level security tests.
- Gating items outside engineering: a tax professional's sign-off on every policy default; a decision on whether any Ceetrine product is a VASP (deadlines 30 Nov and 31 Dec 2026 per the NRS homepage notice, local: `phase2/nigeria-crypto-tax-law.md` section 15); counsel on NDPA and CBN localisation; vendor price-licence terms.

---

## 11. Architecture diagram (text)

```
                 Users (web, low-end Android)           Accountants / partners
                        |                                       |
                 [Vite+React+TS SPA / PWA shell]        [Public API v1 + OAuth, webhooks]
                        |                                       |
                        +------------------+--------------------+
                                           |
                                  [CDN / WAF / TLS]  (static assets, bundle budgets)
                                           |
        +----------------------------------v-----------------------------------+
        |                 Django modular monolith (API + admin)                |
        |  accounts/RBAC+grants | ledger | rules | recon | reports | connectors |
        +--------+-------------------+-------------+-------------+-------------+
                 |                   |             |             |
                 | enqueue (same tx) |             |             | HTML -> PDF, CSV,
                 v                   |             |             | journal export, signing
        [Postgres queue workers] ----+             |             |
          sync jobs, backfill,       |             |             v
          recon, tax runs,           |             |       [Object storage, S3-compatible]
          report jobs, webhooks      |             |        raw imports, reports (retention lock),
                 |                   |             |        rule source docs (SHA-256)
                 v                   v             |
        [Egress proxy, static IPs]  [PostgreSQL, primary in Nigeria]
         rate-limit buckets,         raw_record -> econ_event -> journal/posting
         exchange / bank-aggregator   lots, tax_run (frozen), rate_set, fx, price,
         APIs, price and FX feeds     match_group, review_item, audit_log (hash chain),
                                      row-level security by tenant and taxpayer
                 |
                 v
        [Connectors, 21: HMAC REST, on-chain, CSV]
          verify() -> read-only permission check
          fetch() -> normalised LedgerEvent
          parse errors -> quarantine

   Cross-cutting: rules/ng/*.yaml (dated, cited, hashed) loaded into the rules app;
   golden tests gate releases; KMS holds per-tenant data keys and the report-signing key;
   OpenTelemetry traces + SLO dashboards; canaries for top exchanges; status per connector.
   Offshore (non-personal only): error telemetry, build artefacts.
```

---

## 12. Risk list

| # | Risk | Likelihood | Impact | Mitigation | Evidence |
| --- | --- | --- | --- | --- | --- |
| 1 | NRS rules shift: Circulars are administrative, state no effective date, and enforceability is contested; a Finance Bill 2027 on capital gains is reportedly being drafted | High | High | Rules as dated, cited data; policy flags; run-diff reports; restate forward | local: `phase2/nigeria-crypto-tax-law.md` sections 1, 9, 12 |
| 2 | Certified NTA and NTAA text still unread; section numbers and year-basis wording rest on a bill copy and the circulars | Medium | High | Tax professional reads certified text; rule values carry `confidence`; unverified values blocked from filing exports | local: same file, sections 0, 15, 16 |
| 3 | Wrong year-of-assessment or time-zone boundary puts a disposal in the wrong year | Medium | High | Two explicit labels; Lagos time-zone policy; boundary tests (verified locally that 23:30 UTC on 31 Dec is 1 Jan in Lagos) | section 1.8 |
| 4 | Silent data loss or corruption in connectors (unparsed amounts become `None`, hand-shaped fixtures differ from real responses; 0 of 21 verified live) | High | High | ParseError and quarantine; cassettes; canaries; drift alerts; computed connector status | local: `connectors/binance.py`, `catalog` output |
| 5 | Exchange APIs change or block cloud and Nigerian IPs; API history is limited | High | Medium | Per-connector health, CSV fallback, static egress, vendor change watch; test from production IP | local: connector `region_notes`, `history_limits` |
| 6 | Price and FX provenance gaps: no confirmed official NFEM feed; no published approved-aggregator list; vendor licences may forbid caching | High | High | Evidence-backed manual entry; tiered provenance; block export on missing Category 1 rate; check licences before vendor choice | local: `phase2/integrations-feasibility.md` sections 2-3 |
| 7 | Data-residency and NDPA exposure (CBN localisation from 1 Jan 2027, cross-border transfer rules, breach notification, DPIA, registration) | Medium | High | Residency-ready build; primary datastore in Nigeria before bank feeds GA; DPIA; counsel | local: `phase2/integrations-feasibility.md` section 7; `foundation-architecture.md` section 6.2 |
| 8 | Credential custody: stored exchange keys are a target | Medium | Very high | Read-only keys only; refuse keys with trade or withdraw rights; envelope encryption; no secrets in logs; pen test | local: `foundation-architecture.md` section 6.6 |
| 9 | Perimeter risk: CeeLedger or sibling Ceetrine products might be treated as a VASP | Medium | High | Legal determination; keep ledger separate from any custody or exchange function | local: `phase2/nigeria-crypto-tax-law.md` section 8 |
| 10 | Accountant trust: a wrong or unexplainable number ends adoption | Medium | High | Explainability, run diffs, BLOCK-gated pack, reproducible bundles, exportable evidence | sections 1.4, 4.2, 8 |
| 11 | Queue library continuity (Procrastinate README says it seeks maintainers) | Low-Medium | Medium | Thin queue interface so Celery can replace it | src: Procrastinate README |
| 12 | Signing library maturity (pyHanko README: beta, not production-ready) | Medium | Low-Medium | Defer PAdES; SHA-256 manifest first | src: pyHanko README |
| 13 | Low-end device and slow-network performance misses budgets | Medium | Medium | No runtime Babel; code splitting; RUM by device class; CI budget | section 6.3 |
| 14 | Small-team overreach (21 connectors, three languages, two clouds) | High | High | Tier connectors; one language for core; MVP cut list; defer new infrastructure | sections 3.7, 5, 10 |
| 15 | Third-party personal data in narrations (counterparties) used for analytics or training | Medium | Medium | Pseudonymise; per-tenant isolation; opt-in for any cross-tenant learning | local: `foundation-architecture.md` section 6.2 |

---

## 13. Sources read this session

- TigerBeetle data modeling: https://docs.tigerbeetle.com/coding/data-modeling/
- PostgreSQL numeric types: https://www.postgresql.org/docs/current/datatype-numeric.html
- OpenFisca parameters: https://openfisca.org/doc/coding-the-legislation/legislation_parameters.html and https://openfisca.org/doc/key-concepts/parameters.html
- Fowler, Bitemporal History: https://martinfowler.com/articles/bitemporal-history.html
- Standard Webhooks spec v1.0.0: https://raw.githubusercontent.com/standard-webhooks/standard-webhooks/main/spec/standard-webhooks.md
- Procrastinate README: https://raw.githubusercontent.com/procrastinate-org/procrastinate/main/README.md
- Splink README: https://raw.githubusercontent.com/moj-analytical-services/splink/master/README.md
- pyHanko README: https://raw.githubusercontent.com/MatthiasValvekens/pyHanko/master/README.md
- Xero Manual Journals API: https://developer.xero.com/documentation/api/accounting/manualjournals
- W3C ARIA APG grid pattern: https://www.w3.org/WAI/ARIA/apg/patterns/grid/
- StatCounter Nigeria mobile OS share: https://gs.statcounter.com/os-market-share/mobile/nigeria
- Playwright accessibility testing (truncated): https://playwright.dev/docs/accessibility-testing
- web.dev Web Vitals (truncated, no thresholds): https://web.dev/articles/vitals
- NRS Circular 2026/21 (read in earlier research, not re-read now): https://www.nrs.gov.ng/uploads/Guidelines_on_taxation_of_Virtual_Assets_31_7_26_7cd2ef8dab.pdf
- NRS Circular 2026/03 (read in earlier research, not re-read now): https://www.nrs.gov.ng/uploads/INFORMATION_CIRCULAR_ON_CLARIFICATION_ON_ASCERTAINMENT_OF_CHARGEABLE_GAINS_30_05_2026_revised_165e2ffae7.pdf
- PwC PIT bands (earlier research): https://taxsummaries.pwc.com/Nigeria/Individual/Taxes-on-personal-income
- Local runs: Node 22.23.5 `Intl` checks (section 6.4 and 1.8); Python arithmetic for band cumulatives and the bigint limit.

Fetch failures (so not verified): IETF Idempotency-Key draft (HTTP 503 from the scraper), Binance rate-limit page (empty extract), Beancount booking docs (404 on guessed URLs), pytest-recording README (404). Not attempted: Temporal, Celery, Django, FastAPI, WeasyPrint, vcrpy, OpenTelemetry, OpenFeature, Hypothesis, TanStack Virtual docs.
