# Ethereum, BNB Smart Chain, Polygon and other EVM wallets - import guide

CeeLedger reads your **public wallet address** through the Etherscan API (V2, one key for many chains). No seed phrase, no exchange key, nothing can be sent or signed.

## What is imported

| On-chain event | Imported as | Network label |
| --- | --- | --- |
| ETH / BNB / POL ... received or sent | Deposit / Withdrawal (gas fee stored on withdrawals) | `ERC20` (Ethereum), `BEP20` (BNB Smart Chain), `POLYGON`, `ARBITRUM`, `BASE`, `OPTIMISM`, `LINEA` |
| USDT, USDC, DAI received or sent | Deposit / Withdrawal | same |
| Move between two of your own addresses | Transfer (imported once) | same |

Amounts are scaled by each token's own decimals, taken from the explorer response: **USDT has 6 decimals on Ethereum but 18 on BNB Smart Chain**, and both are handled.

### What is ignored (on purpose)

- Zero-value transfers (also used for "address poisoning" scams) and failed transactions.
- Incoming amounts below **0.01** (dust) - set *dust_min* to change. Outgoing money is never dropped for being small.
- Tokens that are not on the allow-list. Default allow-list (matched by **contract address**, because fake tokens copy the symbol "USDT"):
  - Ethereum: USDT, USDC, DAI - BNB Smart Chain: USDT, USDC - Polygon: USDT, USDC.
  - Add more with *Extra tokens*: `56:0xContractAddress` (chain id, colon, contract). Turn the list off with *Import every token* = `true` (look-alikes then appear as `USDT(0x666666...)`).
- Not imported: "internal" native transfers sent by smart contracts, NFTs, gas of failed transactions.

## Find your wallet address

MetaMask / Trust Wallet / Rabby: tap your account name and copy the address (`0x` + 40 characters). The same address works on Ethereum, BNB Smart Chain and Polygon. Several wallets: separate by commas.

## Get a free Etherscan API key (required)

1. Sign up at <https://etherscan.io/register> and open <https://etherscan.io/apidashboard>.
2. *Add* a new API key and copy it. New keys can take a few minutes to start working.
3. Paste it in *Etherscan API key*. One key covers every supported chain (the connector sends `chainid`).

Free plan (Etherscan docs, 2026-12): **3 calls per second, 100,000 calls per day, selected chains only**. Etherscan answers without a key with `Missing/Invalid API Key`, so a key is required.

### BNB Smart Chain (BEP20 USDT) needs a paid plan

Etherscan lists **BNB Smart Chain (56), Base, OP and Avalanche as "Paid Tier Only"**. Ethereum, Polygon, Arbitrum, Linea and many more are free. With a free key the BSC request fails with *"Free API access is not supported for this chain"*; CeeLedger then still imports your free chains and tells you which chain was skipped. Options: upgrade (the Lite plan is the cheapest), or enter BSC activity another way (exchange connector or CSV). The old BscScan keys no longer work; Etherscan V2 keys replaced them.

Choose chains with the *Chains* setting: `1` (Ethereum), `56` (BNB), `137` (Polygon), `42161` (Arbitrum) or names like `ethereum,polygon`. Other chains: `43114:AVAX` (id and native symbol).

## Privacy

- Addresses are public: **anyone can see the full history and balance of an address.** Linking it to your CeeLedger profile ties your name to that history. Use only wallets you want to account for.
- Etherscan sees your key, your IP and the addresses you query. The key is stored as a secret and never shown in logs or exports.

## Limits

- Free: 3 calls/s, 100,000/day. The importer throttles itself to about 3 calls/s and backs off on rate-limit replies.
- Long histories are read in blocks of 1,000 records starting from your sync window (not page-by-page), so very active wallets do not hit Etherscan's 10,000-record result window.
- Confirmed transactions, UTC timestamps.

## Troubleshooting

| Message | Cause | Fix |
| --- | --- | --- |
| "Not a valid EVM address" | Not `0x` + 40 hex characters | Re-copy the address. |
| "Etherscan rejected the API key: Missing/Invalid API Key" | No key, typo, or key created minutes ago | Re-paste; wait 10 minutes after creating it. |
| "Too many invalid api key attempts" | 5 wrong keys in 30 s | Wait 30 s, fix the key. |
| "chain 56 needs a paid Etherscan plan" | BNB Smart Chain is paid-only | Upgrade, or remove `56` from *Chains*. |
| "Max rate limit reached" | More than 3 calls/s from several apps sharing a key | The importer retries; use a separate key. |
| "Community Free API limit reached" | Shared free pool exhausted | Wait for the reset time in the message or use your own key. |
| USDT missing | Different token contract or below dust | Add it under *Extra tokens*, lower *dust_min*. |
| Native fee missing on a token send | Gas for token transfers is only recorded on native sends | Known limitation. |
