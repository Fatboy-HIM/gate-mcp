# Roqqu - CSV import only

Status: **csv_only**. There is no Roqqu API connector for trade or transaction history, so
`python -m ceeledger_sources verify roqqu` reports "FAIL ... CSV" by design and `sync roqqu` imports nothing.

## Why there is no API sync

Roqqu's official developer site (<https://developers.roqqu.com>, API base `https://api.roqqu.com/prod/v1/`) documents a **merchant wallet-infrastructure API**: token prices, blockchain address/transaction look-ups, generating wallet addresses, sending and receiving tokens, BVN/NIN/bank-account checks, and airtime/data/cable/electricity bill payments. Its full index lists **no endpoint for a user's trades, orders, deposits or withdrawals**.

Its authorisation page also says the one secret key can "perform any API request to Roqqu without restriction". There is **no read-only key**.

**Do not create or paste a Roqqu secret key into CeeLedger.** It cannot help, and it would be a high-risk secret.

## How to get your Roqqu history into CeeLedger

1. In the Roqqu app or web app (<https://app.roqqu.com>) open your transaction / history screens and look for an **export, download or statement** option. *We could not find a public Roqqu help article describing the exact menu, so we cannot give a verified path; treat the app's own menus as the source of truth.*
2. If there is no export, ask Roqqu support (in-app chat) for an **account statement for the date range**.
3. For naira legs, also download your **bank statement** as CSV. Bank narrations let CeeLedger's bank-matching engine pair them with Roqqu buys and sells.
4. For crypto sent to or from Roqqu, the **on-chain side** is visible through the wallet/on-chain connectors (Tron, EVM, Bitcoin) using your deposit and withdrawal addresses.
5. Import the CSV with CeeLedger's CSV importer for exchanges.

## What `ping` does

`python -m ceeledger_sources ping roqqu` makes one unauthenticated `GET https://api.roqqu.com/prod/v1/prices` (documented as public) to show the API host is reachable. It does not use or need a key.

## Security notes

* CeeLedger never asks for a Roqqu password, PIN, OTP or secret key.
* Crop screenshots so they do not show wallet addresses or balances you do not want stored.
