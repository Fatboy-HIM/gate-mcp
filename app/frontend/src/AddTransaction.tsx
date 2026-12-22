import { useMemo, useState } from "react";
import type { FormEvent } from "react";
import { api } from "./api";
import { naira } from "./money";
import type { AccountRow, TxKind } from "./types";
import { Callout, Card, Empty, Field, LoadError, Loading, message, useLoad } from "./ui";

/**
 * One screen to record anything a statement import does not bring in: a cash sale, a client payment, a crypto trade.
 * The choices are written as things that happen, not as ledger terms, so the same screen serves a salary earner,
 * a shop, a freelancer and a trader. Amounts stay strings end to end; the API refuses floats.
 */
interface KindDef { k: TxKind; l: string; hint: string; group: "money" | "crypto"; accounts: AccountRow["kind"][] }
export const KINDS: KindDef[] = [
  { k: "bank_in", l: "Money came in", hint: "A customer paid you, a client settled an invoice, or your salary arrived.", group: "money", accounts: ["bank"] },
  { k: "bank_out", l: "Money went out", hint: "You paid a supplier, rent, a bill or a staff member.", group: "money", accounts: ["bank"] },
  { k: "buy", l: "Bought crypto", hint: "You paid naira, or used a dollar balance, to buy coins.", group: "crypto", accounts: ["exchange", "wallet"] },
  { k: "sale", l: "Sold crypto on an exchange", hint: "The exchange paid you naira for coins.", group: "crypto", accounts: ["exchange", "wallet"] },
  { k: "p2p_sale", l: "Sold crypto to a person (P2P)", hint: "A buyer sent naira to your bank and you released the coins.", group: "crypto", accounts: ["exchange", "wallet"] },
  { k: "swap", l: "Swapped one coin for another", hint: "No naira changed hands. The swap counts as a sale at its dollar value.", group: "crypto", accounts: ["exchange", "wallet"] },
  { k: "reward", l: "Received a reward", hint: "Staking, mining, DeFi yield or an airdrop. Its value on the day it became yours is income.", group: "crypto", accounts: ["exchange", "wallet"] },
];

// NRS Circular 2026/21 para 5.0. Category 6 (sovereign digital currency such as eNaira) is treated as fiat, so it is not offered.
const CATEGORIES = [
  { v: "1", l: "Crypto or exchange token (Bitcoin, Ether and most coins)" },
  { v: "2", l: "Stablecoin tied to a currency (USDT, USDC)" },
  { v: "3", l: "Security token" },
  { v: "4", l: "Utility or governance token" },
  { v: "5", l: "NFT" },
];

/** Kinds a person can make directly with someone else, with no platform in between (NRS Circular 2026/21 para 8.2, Category C). */
export const OFF_PLATFORM_KINDS: TxKind[] = ["buy", "p2p_sale", "swap"];

const AMOUNT = /^\d{1,15}(\.\d{1,2})?$/;
const QTY = /^\d{1,26}(\.\d{1,12})?$/;
const RATE = /^\d{1,10}(\.\d{1,4})?$/;
/** Lets people type amounts the way they write them ("450,000"), and keeps the value a string. */
const clean = (s: string) => s.replace(/[,\s₦$]/g, "");
const today = () => new Date().toISOString().slice(0, 10);

export function AddTransaction({ ws, role, toast, onChanged }: { ws: number; role: "owner" | "accountant"; toast: (m: string) => void; onChanged: () => void }) {
  const accounts = useLoad(() => api.get<AccountRow[]>(`/workspaces/${ws}/accounts/`), [ws]);
  const [kind, setKind] = useState<TxKind | "">("");
  const [account, setAccount] = useState("");
  const [on, setOn] = useState(today());
  const [amount, setAmount] = useState("");
  const [usdValue, setUsdValue] = useState("");
  const [asset, setAsset] = useState("");
  const [units, setUnits] = useState("");
  const [counterAsset, setCounterAsset] = useState("");
  const [counterUnits, setCounterUnits] = useState("");
  const [category, setCategory] = useState("1");
  const [rate, setRate] = useState("");
  const [description, setDescription] = useState("");
  const [reference, setReference] = useState("");
  const [offPlatform, setOffPlatform] = useState(false);
  const [noMarket, setNoMarket] = useState(false);
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const def = KINDS.find((k) => k.k === kind);
  const choices = useMemo(() => (accounts.data ?? []).filter((a) => !a.archived && (!def || def.accounts.includes(a.kind))), [accounts.data, def]);

  if (role !== "owner") return <Callout title="Only the account owner adds transactions">You can read every transaction and review them once they are in.</Callout>;
  if (accounts.error) return <LoadError what="Your accounts" error={accounts.error} onRetry={accounts.reload} />;
  if (!accounts.data) return <Loading label="Loading accounts" />;
  if (accounts.data.filter((a) => !a.archived).length === 0) {
    return <Empty title="Add an account first" action={<a className="btn gold" href="#settings">Open settings</a>}>Every transaction belongs to an account: a bank account, a wallet or an exchange. Add one in Settings, under Accounts.</Empty>;
  }

  const money = def?.group === "money";
  const needsNaira = kind === "bank_in" || kind === "bank_out" || kind === "sale" || kind === "p2p_sale";
  const needsUsd = kind === "swap" || (kind === "reward" && !noMarket);
  const canBeOffPlatform = kind !== "" && OFF_PLATFORM_KINDS.includes(kind);
  const errors: Record<string, string | null> = {
    kind: kind ? null : "Choose what happened.",
    account: account ? null : "Choose the account.",
    on: on && on <= today() ? null : "Enter a date that is not in the future.",
    amount: !needsNaira && kind !== "buy" ? null : kind === "buy" && !clean(amount) && AMOUNT.test(clean(usdValue)) ? null
      : AMOUNT.test(clean(amount)) && Number(clean(amount)) > 0 ? null : "Enter the amount in naira, for example 450,000 or 450000.50.",
    usd: !needsUsd ? null : AMOUNT.test(clean(usdValue)) && Number(clean(usdValue)) > 0 ? null : "Enter the dollar value on the day, for example 250.00.",
    asset: money || !kind ? null : /^[A-Za-z0-9]{2,12}$/.test(asset.trim()) ? null : "Enter the coin's short name, for example BTC or USDT.",
    units: money || !kind ? null : QTY.test(clean(units)) && Number(clean(units)) > 0 ? null : "Enter how many coins, for example 0.015.",
    counter: kind !== "swap" ? null : /^[A-Za-z0-9]{2,12}$/.test(counterAsset.trim()) && QTY.test(clean(counterUnits)) && Number(clean(counterUnits)) > 0 ? null : "Enter the coin you received and how many.",
    rate: !rate.trim() ? null : RATE.test(clean(rate)) && Number(clean(rate)) > 0 ? null : "Enter the rate as naira per dollar, for example 1,550.",
  };
  const show = (k: string) => (tried ? errors[k] : null);
  const valid = Object.values(errors).every((e) => !e);

  async function save(e: FormEvent) {
    e.preventDefault();
    setTried(true);
    setErr(null);
    if (!valid || !def) return;
    const body: Record<string, string> = { account, occurred_on: on, kind: def.k, description: description.trim(), reference: reference.trim() };
    const amt = clean(amount);
    if (amt) body.fiat_amount = def.k === "bank_out" ? "-" + amt : amt;
    if (!money) {
      body.asset = asset.trim().toUpperCase();
      body.units = clean(units);
      if (def.k === "sale" || def.k === "p2p_sale" || def.k === "swap") body.category = category;
    }
    if (clean(usdValue) && (needsUsd || def.k === "buy")) body.usd_amount = clean(usdValue);
    if (def.k === "swap") { body.counter_asset = counterAsset.trim().toUpperCase(); body.counter_units = clean(counterUnits); }
    if (clean(rate)) body.own_rate = clean(rate);
    const extra: Record<string, boolean> = {};
    if (canBeOffPlatform && offPlatform) extra.off_platform = true;
    if (def.k === "reward" && noMarket) extra.no_market_value = true;
    setBusy(true);
    try {
      await api.post(`/workspaces/${ws}/transactions/`, { ...body, ...extra });
      toast(`Saved: ${def.l.toLowerCase()} on ${on}.`);
      onChanged();
      setAmount(""); setUsdValue(""); setUnits(""); setCounterUnits(""); setRate(""); setDescription(""); setReference(""); setOffPlatform(false); setNoMarket(false); setTried(false);
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  const preview = AMOUNT.test(clean(amount)) ? naira(clean(amount)) : null;
  const implied = (kind === "sale" || kind === "p2p_sale" || kind === "buy") && /^(USDT|USDC)$/i.test(asset.trim()) && AMOUNT.test(clean(amount)) && QTY.test(clean(units)) && Number(clean(units)) > 0
    ? naira((Number(clean(amount)) / Number(clean(units))).toFixed(2)) : null;

  return (
    <>
      <p className="lede">Record something your statement import does not bring in: a cash sale, a client payment, a crypto trade. Nothing is final until you save, and every save is written to the audit trail.</p>
      <form className="stack form-page" onSubmit={save} noValidate>
        <Card className="stack">
          <fieldset className="choice-grid" aria-describedby={show("kind") ? "kind-err" : undefined}>
            <legend className="h-small">What happened?</legend>
            {(["money", "crypto"] as const).map((g) => (
              <div key={g} className="choice-group">
                <p className="nav-label-dark">{g === "money" ? "Money in and out" : "Crypto"}</p>
                {KINDS.filter((k) => k.group === g).map((k) => (
                  <label key={k.k} className={"choice" + (kind === k.k ? " on" : "")}>
                    <input type="radio" name="kind" value={k.k} checked={kind === k.k} onChange={() => { setKind(k.k); setAccount(""); setOffPlatform(false); setNoMarket(false); }} />
                    <span className="choice-main"><b>{k.l}</b><span className="choice-meta">{k.hint}</span></span>
                  </label>
                ))}
              </div>
            ))}
            {show("kind") && <p className="error" id="kind-err" role="alert">{show("kind")}</p>}
          </fieldset>
        </Card>
        {def && (
          <Card className="stack">
            <h2 className="h-small">{def.l}</h2>
            <div className="form-grid">
              <Field label="Account" error={show("account")} hint={choices.length === 0 ? `You have no ${def.group === "money" ? "bank account" : "exchange or wallet"} yet. Add one in Settings.` : undefined}>
                {(p) => (
                  <select {...p} className="field" value={account} onChange={(e) => setAccount(e.target.value)}>
                    <option value="">Choose an account</option>
                    {choices.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
                  </select>
                )}
              </Field>
              <Field label={kind === "reward" ? "Date it became yours" : "Date"} error={show("on")}
                hint={kind === "reward" ? "The day you could move or sell it. For a reward held in a staking lock, that is the day it was released to you." : undefined}>
                {(p) => <input {...p} className="field num" type="date" max={today()} value={on} onChange={(e) => setOn(e.target.value)} />}
              </Field>
              {!money && (
                <>
                  <Field label="Coin" hint="Its short name, for example BTC or USDT." error={show("asset")}>
                    {(p) => <input {...p} className="field" autoCapitalize="characters" spellCheck={false} value={asset} onChange={(e) => setAsset(e.target.value)} />}
                  </Field>
                  <Field label={kind === "swap" ? "Coins given" : kind === "buy" || kind === "reward" ? "Coins received" : "Coins sold"} error={show("units")}>
                    {(p) => <input {...p} className="field num" inputMode="decimal" value={units} onChange={(e) => setUnits(e.target.value)} />}
                  </Field>
                </>
              )}
              {kind === "swap" && (
                <>
                  <Field label="Coin received" error={show("counter")}>
                    {(p) => <input {...p} className="field" autoCapitalize="characters" spellCheck={false} value={counterAsset} onChange={(e) => setCounterAsset(e.target.value)} />}
                  </Field>
                  <Field label="Coins received">
                    {(p) => <input {...p} className="field num" inputMode="decimal" value={counterUnits} onChange={(e) => setCounterUnits(e.target.value)} />}
                  </Field>
                </>
              )}
              {(needsNaira || kind === "buy") && (
                <Field label={kind === "bank_out" ? "Amount paid (₦)" : kind === "buy" ? "Naira paid (₦)" : "Amount received (₦)"}
                  hint={preview ? `Reads as ${preview}.` : kind === "buy" ? "Leave empty if you paid from a dollar balance, and enter the dollar value instead." : undefined}
                  error={show("amount")}>
                  {(p) => <input {...p} className="field num" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />}
                </Field>
              )}
              {(needsUsd || kind === "buy") && (
                <Field label={kind === "reward" ? "Dollar value on the day ($)" : kind === "swap" ? "Dollar value of what you received ($)" : "Dollar value, if paid in dollars ($)"} error={show("usd")}>
                  {(p) => <input {...p} className="field num" inputMode="decimal" value={usdValue} onChange={(e) => setUsdValue(e.target.value)} />}
                </Field>
              )}
              {kind === "reward" && (
                <label className="check-row">
                  <input type="checkbox" checked={noMarket} onChange={(e) => { setNoMarket(e.target.checked); if (e.target.checked) setUsdValue(""); }} />
                  <span><b>It had no market price that day</b><span className="label">
                    Only when nobody was trading it and it could not be redeemed. Nothing is taxed now, and the whole amount is taxed when you sell.
                    Keep a note of how you checked, for six years (NRS Circular 2026/21, para 9.6).
                  </span></span>
                </label>
              )}
              {canBeOffPlatform && (
                <label className="check-row">
                  <input type="checkbox" checked={offPlatform} onChange={(e) => setOffPlatform(e.target.checked)} />
                  <span><b>Made directly with a person, with no platform in between</b><span className="label">
                    For example wallet to wallet, through a chat app, or in person. No platform takes tax on these, so you declare them yourself on your annual return
                    (NRS Circular 2026/21, para 8.2). Leave it unticked for a trade on an exchange's P2P market.
                  </span></span>
                </label>
              )}
              {(kind === "sale" || kind === "p2p_sale" || kind === "swap") && (
                <Field label="Type of coin" hint="From NRS Circular 2026/21. It decides whether 1% withholding applies.">
                  {(p) => (
                    <select {...p} className="field" value={category} onChange={(e) => setCategory(e.target.value)}>
                      {CATEGORIES.map((c) => <option key={c.v} value={c.v}>{c.l}</option>)}
                    </select>
                  )}
                </Field>
              )}
              <Field label="Rate on your record (₦ per $, optional)"
                hint={implied ? `Left empty, Cee Ledger shows ${implied}, your price per coin, since one stablecoin is about one dollar.` : "Only if your bank slip or trade shows one. It is shown beside the official CBN rate. Tax always uses the official rate."}
                error={show("rate")}>
                {(p) => <input {...p} className="field num" inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} />}
              </Field>
              <Field label="Description" hint="What a reader needs to recognise it, for example the customer or the invoice.">
                {(p) => <input {...p} className="field" maxLength={200} value={description} onChange={(e) => setDescription(e.target.value)} />}
              </Field>
              <Field label="Reference (optional)" hint="An invoice, receipt or order number.">
                {(p) => <input {...p} className="field" maxLength={80} value={reference} onChange={(e) => setReference(e.target.value)} />}
              </Field>
            </div>
            {err && <Callout tone="danger" title="Not saved" role="alert"><p>{err}</p></Callout>}
            <div className="row form-actions">
              <button className="btn gold" type="submit" disabled={busy}>{busy ? "Saving…" : "Save transaction"}</button>
              {tried && !valid && <span className="label" role="status">Check the fields marked above.</span>}
            </div>
          </Card>
        )}
      </form>
    </>
  );
}
