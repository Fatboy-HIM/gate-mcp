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
  { k: "reward", l: "Received a reward", hint: "Staking, mining or an airdrop. Its dollar value on the day is income. If it had no value you could realise, leave the value empty: its cost is then nil.", group: "crypto", accounts: ["exchange", "wallet"] },
  { k: "income", l: "Received crypto as pay or income", hint: "A client or employer paid you in crypto. Its dollar value on the day is your income.", group: "crypto", accounts: ["exchange", "wallet"] },
  { k: "spend", l: "Paid for goods or services in crypto", hint: "Spending coins counts as selling them at the dollar value of what you bought.", group: "crypto", accounts: ["exchange", "wallet"] },
  { k: "liquidation", l: "Coins sold by a lender to cover a loan", hint: "Collateral was liquidated and the proceeds went to the loan. Enter the naira value it was sold for.", group: "crypto", accounts: ["exchange", "wallet"] },
  { k: "gift_out", l: "Gave coins as a gift", hint: "No tax for the giver. The coins leave your records and use up your oldest holdings first.", group: "crypto", accounts: ["exchange", "wallet"] },
  { k: "gift_in", l: "Received coins as a gift", hint: "No tax on receipt. Enter the giver's cost in dollars (or the value on the day if you do not know it). Ask your accountant which applies.", group: "crypto", accounts: ["exchange", "wallet"] },
  { k: "convert", l: "Wrapped or bridged a coin (same position)", hint: "For example ETH to WETH, or a staking receipt token. No sale happens and your original cost carries over. Not for exchanging into a different coin: use Swap for that.", group: "crypto", accounts: ["exchange", "wallet"] },
];

// NRS Circular 2026/21 para 5.0. Category 6 (sovereign digital currency such as eNaira) is treated as fiat, so it is not offered.
const CATEGORIES = [
  { v: "1", l: "Crypto or exchange token (Bitcoin, Ether and most coins)" },
  { v: "2", l: "Stablecoin tied to a currency (USDT, USDC)" },
  { v: "3", l: "Security token" },
  { v: "4", l: "Utility or governance token" },
  { v: "5", l: "NFT" },
];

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
  const needsNaira = kind === "bank_in" || kind === "bank_out" || kind === "sale" || kind === "p2p_sale" || kind === "liquidation";
  const needsUsd = kind === "swap" || kind === "reward" || kind === "spend" || kind === "income" || kind === "gift_in";
  const twoCoins = kind === "swap" || kind === "convert";
  const hasCategory = kind === "sale" || kind === "p2p_sale" || kind === "liquidation" || kind === "swap" || kind === "spend";
  const errors: Record<string, string | null> = {
    kind: kind ? null : "Choose what happened.",
    account: account ? null : "Choose the account.",
    on: on && on <= today() ? null : "Enter a date that is not in the future.",
    amount: !needsNaira && kind !== "buy" ? null : kind === "buy" && !clean(amount) && AMOUNT.test(clean(usdValue)) ? null
      : AMOUNT.test(clean(amount)) && Number(clean(amount)) > 0 ? null : "Enter the amount in naira, for example 450,000 or 450000.50.",
    usd: !needsUsd ? null : kind === "reward" && !clean(usdValue) ? null : kind === "gift_in" && AMOUNT.test(clean(usdValue)) ? null
      : AMOUNT.test(clean(usdValue)) && Number(clean(usdValue)) > 0 ? null : "Enter the dollar value on the day, for example 250.00.",
    asset: money || !kind ? null : /^[A-Za-z0-9]{2,12}$/.test(asset.trim()) ? null : "Enter the coin's short name, for example BTC or USDT.",
    units: money || !kind ? null : QTY.test(clean(units)) && Number(clean(units)) > 0 ? null : "Enter how many coins, for example 0.015.",
    counter: !twoCoins ? null : /^[A-Za-z0-9]{2,12}$/.test(counterAsset.trim()) && QTY.test(clean(counterUnits)) && Number(clean(counterUnits)) > 0 ? null : "Enter the coin you received and how many.",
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
      if (hasCategory) body.category = category;
    }
    if (clean(usdValue) && (needsUsd || def.k === "buy")) body.usd_amount = clean(usdValue);
    if (twoCoins) { body.counter_asset = counterAsset.trim().toUpperCase(); body.counter_units = clean(counterUnits); }
    if (clean(rate)) body.own_rate = clean(rate);
    setBusy(true);
    try {
      await api.post(`/workspaces/${ws}/transactions/`, body);
      toast(`Saved: ${def.l.toLowerCase()} on ${on}.`);
      onChanged();
      setAmount(""); setUsdValue(""); setUnits(""); setCounterUnits(""); setRate(""); setDescription(""); setReference(""); setTried(false);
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
                    <input type="radio" name="kind" value={k.k} checked={kind === k.k} onChange={() => { setKind(k.k); setAccount(""); }} />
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
              <Field label="Date" error={show("on")}>
                {(p) => <input {...p} className="field num" type="date" max={today()} value={on} onChange={(e) => setOn(e.target.value)} />}
              </Field>
              {!money && (
                <>
                  <Field label="Coin" hint="Its short name, for example BTC or USDT." error={show("asset")}>
                    {(p) => <input {...p} className="field" autoCapitalize="characters" spellCheck={false} value={asset} onChange={(e) => setAsset(e.target.value)} />}
                  </Field>
                  <Field label={kind === "swap" || kind === "convert" ? "Coins given" : kind === "buy" || kind === "reward" || kind === "income" || kind === "gift_in" ? "Coins received" : kind === "gift_out" ? "Coins given away" : kind === "spend" ? "Coins spent" : "Coins sold"} error={show("units")}>
                    {(p) => <input {...p} className="field num" inputMode="decimal" value={units} onChange={(e) => setUnits(e.target.value)} />}
                  </Field>
                </>
              )}
              {twoCoins && (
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
                <Field label={kind === "bank_out" ? "Amount paid (₦)" : kind === "buy" ? "Naira paid (₦)" : kind === "liquidation" ? "Naira the coins were sold for (₦)" : "Amount received (₦)"}
                  hint={preview ? `Reads as ${preview}.` : kind === "buy" ? "Leave empty if you paid from a dollar balance, and enter the dollar value instead." : undefined}
                  error={show("amount")}>
                  {(p) => <input {...p} className="field num" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />}
                </Field>
              )}
              {(needsUsd || kind === "buy") && (
                <Field label={kind === "reward" || kind === "income" ? "Dollar value on the day ($)" : kind === "swap" ? "Dollar value of what you received ($)" : kind === "spend" ? "Dollar value of what you bought ($)" : kind === "gift_in" ? "Giver's cost, or value on the day ($)" : "Dollar value, if paid in dollars ($)"} error={show("usd")}>
                  {(p) => <input {...p} className="field num" inputMode="decimal" value={usdValue} onChange={(e) => setUsdValue(e.target.value)} />}
                </Field>
              )}
              {hasCategory && (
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
