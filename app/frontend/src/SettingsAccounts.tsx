import { useState, type FormEvent } from "react";
import { api } from "./api";
import { naira } from "./money";
import { PlatformChip } from "./platform";
import type { AccountRow, ReferenceLists, Role } from "./types";
import { Callout, Card, Chip, Dialog, Empty, Field, formatDate, LoadError, Loading, message, useLoad } from "./ui";

const KIND: Record<AccountRow["kind"], string> = { bank: "Bank account", exchange: "Exchange", wallet: "Crypto wallet" };
const MONEY = /^\d{1,18}(\.\d{1,2})?$/;

interface Props { ws: number; role: Role; toast: (m: string) => void; onChanged: () => void }

type Platforms = ReferenceLists["platforms"];

function AccountForm({ ws, existing, platforms, onClose, onSaved }: { ws: number; existing: AccountRow | null; platforms: Platforms | null; onClose: () => void; onSaved: () => void }) {
  const [name, setName] = useState(existing?.name ?? "");
  const [kind, setKind] = useState<AccountRow["kind"]>(existing?.kind ?? "bank");
  const [opening, setOpening] = useState(existing && existing.opening_balance !== "0.00" ? existing.opening_balance : "");
  const [asOf, setAsOf] = useState(existing?.opening_as_of ?? "");
  const [platform, setPlatform] = useState(existing?.platform ?? "");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const isBank = (existing?.kind ?? kind) === "bank";
  const openingOk = opening === "" || MONEY.test(opening);
  const valid = name.trim() !== "" && openingOk && (!isBank || opening === "" || asOf !== "");
  const chosen = platform ? (platforms ?? []).find((x) => x.key === platform) ?? null : null;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    const body: Record<string, string | null> = { name: name.trim(), opening_balance: opening === "" ? "0" : opening, opening_as_of: asOf === "" ? null : asOf };
    if (!isBank) body.platform = platform;  // a bank account has no exchange platform, and the server refuses one
    try {
      if (existing) await api.patch(`/workspaces/${ws}/accounts/${existing.id}/`, body);
      else await api.post(`/workspaces/${ws}/accounts/`, { ...body, kind });
      onSaved();
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open
      onClose={onClose}
      title={existing ? `Edit ${existing.name}` : "Add an account"}
      foot={<>
        <button type="button" className="btn" onClick={onClose}>Cancel</button>
        <button type="submit" form="account-form" className="btn gold" disabled={busy || !valid}>{existing ? "Save changes" : "Add account"}</button>
      </>}
    >
      <form id="account-form" className="stack" onSubmit={submit}>
        <Field label="Name" hint="For example GTBank current account, Binance or Ledger wallet.">{(p) => <input {...p} className="field" value={name} onChange={(e) => setName(e.target.value)} maxLength={80} />}</Field>
        {!existing && (
          <Field label="Type">
            {(p) => (
              <select {...p} className="field" value={kind} onChange={(e) => setKind(e.target.value as AccountRow["kind"])}>
                <option value="bank">Bank account (naira)</option>
                <option value="exchange">Exchange</option>
                <option value="wallet">Crypto wallet</option>
              </select>
            )}
          </Field>
        )}
        {!isBank && (
          <Field label="Platform" hint={chosen ? undefined : "Which exchange or wallet provider this is. Cee Ledger then shows its registration status with SEC Nigeria. Leave it empty for a wallet you hold yourself."}>
            {(p) => (
              <select {...p} className="field" value={platform} onChange={(e) => setPlatform(e.target.value)}>
                <option value="">Not on the list, or a wallet you hold yourself</option>
                {(platforms ?? []).map((x) => <option key={x.key} value={x.key}>{x.name}</option>)}
              </select>
            )}
          </Field>
        )}
        {!isBank && chosen && <PlatformChip p={chosen} />}
        {isBank && (
          <>
            <Field label="Opening balance" hint="What the account held at the start date below, in naira. Leave empty if it started at zero." error={openingOk ? null : "Enter an amount such as 470000 or 470000.50."}>
              {(p) => <input {...p} className="field num" inputMode="decimal" value={opening} onChange={(e) => setOpening(e.target.value)} />}
            </Field>
            <Field label="Opening balance date" hint="The balance proof checks the account from this date.">
              {(p) => <input {...p} className="field" type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} />}
            </Field>
          </>
        )}
        {err && <Callout tone="danger" role="alert">{err}</Callout>}
      </form>
    </Dialog>
  );
}

export function SettingsAccounts({ ws, role, toast, onChanged }: Props) {
  const { data, error, reload } = useLoad(() => api.get<AccountRow[]>(`/workspaces/${ws}/accounts/`), [ws]);
  const ref = useLoad(() => api.get<ReferenceLists>("/reference/"), []);
  const [form, setForm] = useState<AccountRow | "new" | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const owner = role === "owner";

  async function archive(a: AccountRow, archived: boolean) {
    setProblem(null);
    try {
      await api.patch(`/workspaces/${ws}/accounts/${a.id}/`, { archived });
      toast(archived ? `${a.name} archived.` : `${a.name} restored.`);
      reload();
      onChanged();
    } catch (x) {
      setProblem(message(x));
    }
  }

  if (error) return <LoadError what="Accounts" error={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading accounts" />;
  const live = data.filter((a) => !a.archived);
  const old = data.filter((a) => a.archived);

  const table = (rows: AccountRow[]) => (
    <div className="tablewrap">
      <table>
        <thead><tr><th>Account</th><th>Type</th><th className="r">Opening balance</th><th className="r">Rows</th>{owner && <th><span className="sr">Actions</span></th>}</tr></thead>
        <tbody>
          {rows.map((a) => (
            <tr key={a.id}>
              <td>{a.name}</td>
              <td>
                {KIND[a.kind]}
                {a.kind !== "bank" && (a.platform_status
                  ? <div><span className="label">{a.platform_status.name}</span><br /><PlatformChip p={a.platform_status} /></div>
                  : <div className="label">No platform chosen</div>)}
              </td>
              <td className="r num">{a.kind === "bank" ? <>{naira(a.opening_balance)}<span className="label"> on {formatDate(a.opening_as_of) || "no date"}</span></> : <span className="label">Not used</span>}</td>
              <td className="r num">{a.rows}</td>
              {owner && (
                <td className="r">
                  <div className="row end">
                    <button className="btn sm" onClick={() => setForm(a)}>Edit</button>
                    <button className="btn sm ghost" onClick={() => archive(a, !a.archived)}>{a.archived ? "Restore" : "Archive"}</button>
                  </div>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );

  return (
    <div className="stack">
      <div className="row between">
        <p className="label grow">
          The bank accounts, exchanges and wallets your transactions come from. Archiving hides an account from new work and from the balance proof. Its history stays.
          For an exchange, the SEC Nigeria status comes from Cee Ledger's own list, which says where each status came from and when it was checked. Confirm it on SEC Nigeria's website before you rely on it.
        </p>
        {owner && <button className="btn gold" onClick={() => setForm("new")}>Add account</button>}
      </div>
      {problem && <Callout tone="danger" role="alert">{problem}</Callout>}
      {live.length === 0 ? (
        <Empty title="No accounts yet" action={owner ? <button className="btn gold" onClick={() => setForm("new")}>Add your first account</button> : undefined}>
          Add the bank accounts and exchanges you trade with so transactions can be matched and balances checked.
        </Empty>
      ) : (
        <Card className="flush">{table(live)}</Card>
      )}
      {old.length > 0 && (
        <details>
          <summary>Archived accounts <Chip t="mute">{old.length}</Chip></summary>
          <Card className="flush">{table(old)}</Card>
        </details>
      )}
      {form && (
        <AccountForm
          ws={ws}
          existing={form === "new" ? null : form}
          platforms={ref.data?.platforms ?? null}
          onClose={() => setForm(null)}
          onSaved={() => { toast(form === "new" ? "Account added." : "Account saved."); setForm(null); reload(); onChanged(); }}
        />
      )}
    </div>
  );
}
