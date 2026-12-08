import { useState } from "react";
import { api } from "./api";
import type { PendingInvitation } from "./types";
import { Callout, formatDate, message } from "./ui";

/** Offers of accountant access sent to this person's verified email address. Nothing is shared until they accept. */
export function Invitations({ invites, onAnswered, toast }: { invites: PendingInvitation[]; onAnswered: () => void; toast: (m: string) => void }) {
  const [busy, setBusy] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  if (invites.length === 0) return null;

  async function answer(i: PendingInvitation, accept: boolean) {
    setBusy(i.id);
    setErr(null);
    try {
      await api.post(`/invitations/${i.id}/${accept ? "accept" : "decline"}/`);
      toast(accept ? `Invitation accepted. You can now open ${i.workspace}` : "Invitation declined.");
      onAnswered();
    } catch (e) {
      setErr(message(e));
      onAnswered(); // the offer may have been withdrawn, so refresh the list
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="stack tight" aria-label="Invitations">
      {invites.map((i) => (
        <Callout key={i.id} tone="info" title={`${i.from} has invited you to ${i.workspace}`}>
          <p>
            You would see their books as an accountant: you can check balances, confirm the tax rules and approve a filing pack. You will not see their tax identification number.
            {i.access_ends ? ` Access would end on ${formatDate(i.access_ends)}.` : ""} Accountants sign in with two-factor authentication, so you will be asked to set that up if you have not already.
          </p>
          <div className="row">
            <button className="btn gold sm" disabled={busy === i.id} onClick={() => answer(i, true)}>Accept</button>
            <button className="btn sm" disabled={busy === i.id} onClick={() => answer(i, false)}>Decline</button>
          </div>
        </Callout>
      ))}
      {err && <Callout tone="danger" role="alert">{err}</Callout>}
    </div>
  );
}
