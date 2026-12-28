# Where Cee Ledger keeps personal data

The live list is `DATA_LOCATIONS` in `app/backend/ceeledger/settings.py`, filled from environment variables when the app is
hosted. It feeds the privacy screen and the data protection evidence pack. Until a host is chosen every country reads "not set".

| What | Where | Notes |
|---|---|---|
| Main database: accounts, books, audit trail | Host and country: not set | Phone numbers, tax IDs and two-factor secrets are encrypted at rest |
| Database backups | Not set | CBN's FAQ on its 15 June 2026 circular says backups count as storage for payment operators |
| Uploaded bank statements | Read in memory on the app server; not kept as files | Only the rows the person accepts are saved |
| Email for verification codes | Provider and country: not set | |
| Text messages | Not used yet | Name the provider in the privacy notice before the first message |

Rules to keep in mind:
- **CBN circular PSS/DIR/PUB/CIR/001/004 (15 June 2026), from 1 January 2027:** payment transaction data generated in Nigeria must
  be stored and processed in Nigeria, backups included. It binds licensed payment operators and "participants facilitating
  payments". Cee Ledger moves no money, so it is probably outside it, but bank statements users import hold that data and a bank
  or payment partner may ask. Counsel should confirm before launch.
- **NDPA 2023 s.41:** a transfer abroad needs an adequacy decision or a s.43 condition, and the basis must be recorded (s.41(2)).
  The privacy notice need not name the country (s.27), but it already has a section for it, and it should be filled in truthfully.
- **GAID 2025 Art. 34(2)(f):** each processor contract states where the data is processed.
