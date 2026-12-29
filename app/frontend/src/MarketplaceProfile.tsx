import { useCallback, useEffect, useState, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import { api } from "./api";
import { WithPane } from "./layout";
import {
  ENGAGEMENT_TONE, credentialTitle,
  type AdvisorDetail, type Coded, type CredentialStatus, type IncomingRequest, type MarketOptions, type MyProfile, type Review,
} from "./marketplace";
import { AdvisorCard, RatingBreakdown, ReviewView, StatusPill } from "./marketplaceUi";
import { Callout, Card, Chip, Dialog, Empty, Field, formatDate, LoadError, Loading, message, plural, Switch, useLoad } from "./ui";

/*
 * For accountants: the person's own marketplace profile. Set it up, add qualifications for Cee Ledger to check, choose how
 * many clients to take at once, go away for a while, publish it (with their own agreement, which they can take back), answer
 * requests and reply to reviews. Open to anyone signed in: being listed depends on a checked qualification, not on a role.
 */

interface Props { toast: (m: string) => void; onWorkspacesChanged: () => void }
type PTab = "requests" | "profile" | "qualifications" | "reviews";
type Saved = { profile: MyProfile };

export const CRED_STATUS: Record<CredentialStatus, { t: "info" | "ok" | "bad"; l: string }> = {
  pending: { t: "info", l: "Waiting for a check" },
  verified: { t: "ok", l: "Checked" },
  rejected: { t: "bad", l: "Could not be confirmed" },
};

const digits = (s: string) => s.replace(/[^\d]/g, "");

function CheckGroup({ legend, hint, options, value, onChange, note }: {
  legend: string; hint?: string; options: Coded[]; value: string[]; onChange: (v: string[]) => void; note?: (code: string) => ReactNode;
}) {
  const toggle = (code: string, on: boolean) => onChange(on ? [...value, code] : value.filter((c) => c !== code));
  return (
    <fieldset className="mp-check-group">
      <legend className="lbl">{legend}</legend>
      {hint && <p className="hint">{hint}</p>}
      <div className="mp-check-grid">
        {options.map((o) => (
          <label key={o.code} className={"choice mp-check" + (value.includes(o.code) ? " on" : "")}>
            <input type="checkbox" checked={value.includes(o.code)} onChange={(e) => toggle(o.code, e.target.checked)} />
            <span className="choice-main"><b>{o.label}</b>{note?.(o.code)}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

interface Form {
  display_name: string; headline: string; bio: string; years: string; state: string; remote: boolean;
  languages: string[]; services: string[]; client_types: string[]; fee_from: string; fee_to: string;
  firm: "keep" | "none" | "new"; firm_name: string; firm_state: string; firm_city: string;
}

function formFrom(p: MyProfile | null): Form {
  return {
    display_name: p?.display_name ?? "", headline: p?.headline ?? "", bio: p?.bio ?? "", years: p ? String(p.years_experience) : "",
    state: p?.state ?? "", remote: p?.remote ?? true,
    languages: p?.languages_chosen ?? ["en"], services: p?.services_chosen ?? [], client_types: p?.client_types_chosen ?? [],
    fee_from: p?.fee_from_ngn != null ? String(p.fee_from_ngn) : "", fee_to: p?.fee_to_ngn != null ? String(p.fee_to_ngn) : "",
    firm: p?.firm ? "keep" : "none", firm_name: "", firm_state: "", firm_city: "",
  };
}

/** Create (POST) or change (PATCH) the profile's details. */
function ProfileForm({ opts, profile, onSaved }: { opts: MarketOptions; profile: MyProfile | null; onSaved: (p: MyProfile) => void }) {
  const [f, setF] = useState<Form>(() => formFrom(profile));
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (patch: Partial<Form>) => setF((x) => ({ ...x, ...patch }));
  const held = (code: string) => profile?.held_back.find((h) => h.code === code);
  const feeErr = f.fee_from && f.fee_to && Number(f.fee_to) < Number(f.fee_from) ? "The top of the range is below the bottom." : null;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    const body: Record<string, unknown> = {
      display_name: f.display_name.trim(), headline: f.headline.trim(), bio: f.bio.trim(), years_experience: Number(f.years || 0),
      state: f.state, remote: f.remote, languages: f.languages, services: f.services, client_types: f.client_types,
      fee_from_ngn: f.fee_from ? Number(f.fee_from) : null, fee_to_ngn: f.fee_to ? Number(f.fee_to) : null,
    };
    if (f.firm === "none" && profile?.firm) body.firm = null;
    if (f.firm === "new") body.firm = { name: f.firm_name.trim(), state: f.firm_state, city: f.firm_city.trim() };
    try {
      const r = profile ? await api.patch<Saved>("/marketplace/me/", body) : await api.post<Saved>("/marketplace/me/", body);
      onSaved(r.profile);
      if (f.firm === "new") set({ firm: "keep", firm_name: "", firm_state: "", firm_city: "" });
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="stack mp-form" onSubmit={submit} aria-label={profile ? "Your profile details" : "Set up your profile"}>
      <div className="form-grid">
        <Field label="Your name as clients see it">{(p) => <input {...p} className="field" maxLength={80} autoComplete="name" value={f.display_name} onChange={(e) => set({ display_name: e.target.value })} />}</Field>
        <Field label="One line about your work" hint="For example: Tax and bookkeeping for freelancers and small businesses.">
          {(p) => <input {...p} className="field" maxLength={120} value={f.headline} onChange={(e) => set({ headline: e.target.value })} />}
        </Field>
      </div>
      <Field label="About you" hint={`Optional. How you work, who you help and what clients can expect. ${f.bio.length} of 1200 characters.`}>
        {(p) => <textarea {...p} className="field" rows={5} maxLength={1200} value={f.bio} onChange={(e) => set({ bio: e.target.value })} />}
      </Field>
      <div className="form-grid">
        <Field label="Years in practice">{(p) => <input {...p} className="field num" inputMode="numeric" maxLength={2} value={f.years} onChange={(e) => set({ years: digits(e.target.value) })} />}</Field>
        <Field label="State you work from">
          {(p) => (
            <select {...p} className="field" value={f.state} onChange={(e) => set({ state: e.target.value })}>
              <option value="">Not given</option>
              {opts.states.map((s) => <option key={s.code} value={s.code}>{s.name}</option>)}
            </select>
          )}
        </Field>
      </div>
      <Switch checked={f.remote} onChange={(v) => set({ remote: v })}>I work with clients online, wherever they are</Switch>

      <CheckGroup legend="Services you offer" hint="Choose at least one before you publish." options={opts.services} value={f.services} onChange={(v) => set({ services: v })}
        note={(code) => { const h = held(code); return h ? <span className="mp-held">Not shown yet. {h.reason}</span> : null; }} />
      <CheckGroup legend="Who you work with" options={opts.client_types} value={f.client_types} onChange={(v) => set({ client_types: v })} />
      <CheckGroup legend="Languages you work in" options={opts.languages} value={f.languages} onChange={(v) => set({ languages: v })} />

      <div className="form-grid">
        <Field label="Fees from (₦)" hint="Optional. A typical starting fee.">{(p) => <input {...p} className="field num" inputMode="numeric" value={f.fee_from} onChange={(e) => set({ fee_from: digits(e.target.value) })} />}</Field>
        <Field label="Fees up to (₦)" hint="Optional." error={feeErr}>{(p) => <input {...p} className="field num" inputMode="numeric" value={f.fee_to} onChange={(e) => set({ fee_to: digits(e.target.value) })} />}</Field>
      </div>
      <p className="label">Clients agree the fee with you directly. Cee Ledger does not take payments or a cut.</p>

      <fieldset className="mp-radio-set">
        <legend className="lbl">Your firm</legend>
        <div className="choices">
          {profile?.firm && (
            <label className={"choice" + (f.firm === "keep" ? " on" : "")}>
              <input type="radio" name="mp-firm" checked={f.firm === "keep"} onChange={() => set({ firm: "keep" })} />
              <span className="choice-main"><b>{profile.firm.name}</b><span className="choice-meta">{profile.firm.frc_listed ? "On the FRC audit register" : "Your current firm"}</span></span>
            </label>
          )}
          <label className={"choice" + (f.firm === "none" ? " on" : "")}>
            <input type="radio" name="mp-firm" checked={f.firm === "none"} onChange={() => set({ firm: "none" })} />
            <span className="choice-main"><b>I work on my own</b></span>
          </label>
          <label className={"choice" + (f.firm === "new" ? " on" : "")}>
            <input type="radio" name="mp-firm" checked={f.firm === "new"} onChange={() => set({ firm: "new" })} />
            <span className="choice-main"><b>Add my firm</b><span className="choice-meta">Audit and assurance shows only once we have checked the firm on the FRC register.</span></span>
          </label>
        </div>
      </fieldset>
      {f.firm === "new" && (
        <div className="form-grid">
          <Field label="Firm name">{(p) => <input {...p} className="field" maxLength={120} value={f.firm_name} onChange={(e) => set({ firm_name: e.target.value })} />}</Field>
          <Field label="Firm's state">
            {(p) => (
              <select {...p} className="field" value={f.firm_state} onChange={(e) => set({ firm_state: e.target.value })}>
                <option value="">Not given</option>
                {opts.states.map((s) => <option key={s.code} value={s.code}>{s.name}</option>)}
              </select>
            )}
          </Field>
          <Field label="Town or city">{(p) => <input {...p} className="field" maxLength={80} value={f.firm_city} onChange={(e) => set({ firm_city: e.target.value })} />}</Field>
        </div>
      )}

      {err && <Callout tone="danger" role="alert">{err}</Callout>}
      <div className="row form-actions">
        <button type="submit" className="btn gold" disabled={busy || !f.display_name.trim() || !!feeErr || (f.firm === "new" && !f.firm_name.trim())}>
          {profile ? "Save changes" : "Create my profile"}
        </button>
        {!profile && <span className="label">Nobody sees it until you publish it.</span>}
      </div>
    </form>
  );
}

function Qualifications({ opts, profile, onChange, toast }: { opts: MarketOptions; profile: MyProfile; onChange: (p: MyProfile) => void; toast: (m: string) => void }) {
  const [body, setBody] = useState("");
  const [title, setTitle] = useState("");
  const [other, setOther] = useState("");
  const [number, setNumber] = useState("");
  const [year, setYear] = useState("");
  const [removing, setRemoving] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const chosen = opts.bodies.find((b) => b.code === body);
  const titles = (chosen?.titles ?? []).filter(Boolean);
  const thisYear = new Date().getFullYear();
  const yearErr = year && (Number(year) < 1960 || Number(year) > thisYear) ? `Enter a year from 1960 to ${thisYear}.` : null;
  const ready = !!body && (titles.length === 0 || !!title) && (body !== "OTHER" || !!other.trim()) && number.trim().length >= 2 && !yearErr;

  async function add(e: FormEvent) {
    e.preventDefault();
    if (!ready) return;
    setBusy(true);
    setErr(null);
    try {
      const r = await api.post<Saved>("/marketplace/me/credentials/", {
        body, title, member_number: number.trim(), year_admitted: year ? Number(year) : null, other_body_name: body === "OTHER" ? other.trim() : "",
      });
      onChange(r.profile);
      toast(`Added. Cee Ledger will check it with ${body === "OTHER" ? other.trim() : chosen?.label ?? "the professional body"} before it shows on your profile.`);
      setBody(""); setTitle(""); setOther(""); setNumber(""); setYear("");
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: number) {
    setBusy(true);
    setErr(null);
    try {
      const r = await api.del<Saved>(`/marketplace/me/credentials/${id}/`);
      onChange(r.profile);
      setRemoving(null);
      toast("Qualification removed.");
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <Callout tone="info" title="Why we check">
        <p>The laws that set up ICAN, ANAN and CITN make it an offence for a non-member to use their titles, and only an accredited tax agent or the taxpayer may file a return. So a title shows only after Cee Ledger has checked your membership with the body, and each check lasts a year.</p>
      </Callout>
      {profile.all_credentials.length === 0 ? (
        <Empty title="No qualifications yet">Add your membership of ICAN, ANAN, CITN or another body below. Your profile shows in search once one is checked.</Empty>
      ) : (
        <ul className="mp-own-creds" aria-label="Your qualifications">
          {profile.all_credentials.map((c) => {
            const st = CRED_STATUS[c.status];
            return (
              <li key={c.id} className="card tight">
                <div className="row between top">
                  <div className="grow">
                    <h3>{credentialTitle(c)}</h3>
                    <p className="label">{c.body_name} · Membership number {c.member_number}{c.year_admitted ? ` · Admitted ${c.year_admitted}` : ""}</p>
                  </div>
                  <Chip t={st.t}>{st.l}</Chip>
                </div>
                {c.status === "verified" && c.checked_at && <p className="label">Checked on {formatDate(c.checked_at)}. It shows on your profile.</p>}
                {c.status === "pending" && <p className="label">We usually check within a few working days. It does not show until then.</p>}
                {c.check_note && c.status === "rejected" && <p className="mp-check-note">What we found: {c.check_note}</p>}
                <div className="row">
                  {removing === c.id ? (
                    <>
                      <span className="label">Remove this qualification?</span>
                      <button type="button" className="btn sm danger" disabled={busy} onClick={() => void remove(c.id)}>Remove</button>
                      <button type="button" className="btn sm" onClick={() => setRemoving(null)}>Keep it</button>
                    </>
                  ) : (
                    <button type="button" className="btn ghost sm" onClick={() => setRemoving(c.id)}>Remove<span className="sr"> {credentialTitle(c)}</span></button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}

      <Card>
        <h3>Add a qualification</h3>
        <form className="stack" onSubmit={add} aria-label="Add a qualification">
          <div className="form-grid">
            <Field label="Professional body">
              {(p) => (
                <select {...p} className="field" value={body} onChange={(e) => { setBody(e.target.value); setTitle(""); }}>
                  <option value="">Choose a body</option>
                  {opts.bodies.map((b) => <option key={b.code} value={b.code}>{b.label}</option>)}
                </select>
              )}
            </Field>
            {titles.length > 0 && (
              <Field label="Title">
                {(p) => (
                  <select {...p} className="field" value={title} onChange={(e) => setTitle(e.target.value)}>
                    <option value="">Choose your title</option>
                    {titles.map((t) => <option key={t} value={t}>{t}</option>)}
                  </select>
                )}
              </Field>
            )}
            {body === "OTHER" && <Field label="Name of the body">{(p) => <input {...p} className="field" maxLength={80} value={other} onChange={(e) => setOther(e.target.value)} />}</Field>}
            <Field label="Membership number" hint="As the body issued it. Only you and Cee Ledger staff see it.">
              {(p) => <input {...p} className="field" maxLength={40} autoComplete="off" value={number} onChange={(e) => setNumber(e.target.value)} />}
            </Field>
            <Field label="Year admitted" hint="Optional." error={yearErr}>
              {(p) => <input {...p} className="field num" inputMode="numeric" maxLength={4} value={year} onChange={(e) => setYear(digits(e.target.value))} />}
            </Field>
          </div>
          {err && <Callout tone="danger" role="alert">{err}</Callout>}
          <div><button type="submit" className="btn gold" disabled={busy || !ready}>Add for checking</button></div>
        </form>
      </Card>
    </div>
  );
}

function DeclineDialog({ r, onClose, onDone }: { r: IncomingRequest; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api.post(`/marketplace/me/requests/${r.id}/decline/`, { reason: reason.trim() });
      onDone();
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog open onClose={onClose} title={`Decline ${r.client.name}`} foot={<>
      <button type="button" className="btn" onClick={onClose}>Cancel</button>
      <button type="submit" form="mp-decline-form" className="btn gold" disabled={busy}>Decline request</button>
    </>}>
      <form id="mp-decline-form" className="stack" onSubmit={submit}>
        <p className="label">They will see that you could not take this on. Nothing of theirs was shared with you.</p>
        <Field label="Reason" hint={`Optional, and shown to them. For example: I am not taking payroll work this quarter. ${reason.length} of 200 characters.`}>
          {(p) => <textarea {...p} className="field" rows={3} maxLength={200} value={reason} onChange={(e) => setReason(e.target.value)} />}
        </Field>
        {err && <Callout tone="danger" role="alert">{err}</Callout>}
      </form>
    </Dialog>
  );
}

function Incoming({ list, error, reload, toast, onAnswered }: {
  list: IncomingRequest[] | null; error: string | null; reload: () => void; toast: (m: string) => void; onAnswered: (accepted: boolean) => void;
}) {
  const [busy, setBusy] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [declining, setDeclining] = useState<IncomingRequest | null>(null);
  if (error) return <LoadError what="Your requests" error={error} onRetry={reload} />;
  if (!list) return <Loading label="Loading your requests" rows={3} />;
  if (list.length === 0) return <Empty title="No requests yet">When someone asks you for help through Cee Ledger, the request shows here. You have the number of days shown on each request to answer.</Empty>;

  async function act(r: IncomingRequest, action: "accept" | "finish") {
    setBusy(r.id);
    setErr(null);
    try {
      await api.post(`/marketplace/me/requests/${r.id}/${action}/`);
      toast(action === "accept" ? `You accepted. ${r.client.name} is now in your workspace switcher.` : "Marked finished. That frees a place for a new client.");
      onAnswered(action === "accept");
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(null);
      reload();
    }
  }

  return (
    <div className="stack">
      {err && <Callout tone="danger" role="alert">{err}</Callout>}
      <ul className="mp-requests" aria-label="Requests to you">
        {list.map((r) => (
          <li key={r.id} className="card tight mp-request">
            <div className="mp-request-head">
              <div className="grow">
                <h3>{r.client.name}</h3>
                <p className="label">{[r.service_label, r.client.profile, `Asked by ${r.client.requested_by}`].filter(Boolean).join(" · ")}</p>
              </div>
              <Chip t={ENGAGEMENT_TONE[r.status]}>{r.status_label}</Chip>
            </div>
            {r.message && <blockquote className="mp-quote">{r.message}</blockquote>}
            <p className="label">
              Sent {formatDate(r.created_at)}
              {r.status === "requested" ? ` · Answer by ${formatDate(r.expires_at)}` : ""}
              {r.access_ends ? ` · Access until ${formatDate(r.access_ends)}` : ""}
            </p>
            {r.status === "declined" && r.decline_reason && <p className="label">Your reason: {r.decline_reason}</p>}
            <div className="row">
              {r.status === "requested" && (
                <>
                  <button type="button" className="btn sm gold" disabled={busy === r.id} onClick={() => void act(r, "accept")}>Accept<span className="sr"> {r.client.name}</span></button>
                  <button type="button" className="btn sm" disabled={busy === r.id} onClick={() => setDeclining(r)}>Decline<span className="sr"> {r.client.name}</span></button>
                </>
              )}
              {r.status === "accepted" && <button type="button" className="btn sm" disabled={busy === r.id} onClick={() => void act(r, "finish")}>Mark finished<span className="sr"> for {r.client.name}</span></button>}
            </div>
            {r.status === "requested" && <p className="label">If you accept, you get accountant access to their books until the date above. Agree your fee with them directly.</p>}
          </li>
        ))}
      </ul>
      {declining && <DeclineDialog r={declining} onClose={() => setDeclining(null)} onDone={() => { setDeclining(null); toast("Request declined."); reload(); }} />}
    </div>
  );
}

function ReplyBox({ review, onDone }: { review: Review; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState(review.reply);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (!open) return <div className="row"><button type="button" className="btn ghost sm" onClick={() => setOpen(true)}>{review.reply ? "Change your reply" : "Reply"}</button></div>;
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api.post(`/marketplace/me/reviews/${review.id}/reply/`, { reply: text.trim() });
      setOpen(false);
      onDone();
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="stack tight mp-reply-form" onSubmit={submit}>
      <Field label={`Your reply to ${review.author_name}`} hint="Shown under the review. Keep it polite and leave out anything private about the client.">
        {(p) => <textarea {...p} className="field" rows={3} maxLength={1000} value={text} onChange={(e) => setText(e.target.value)} />}
      </Field>
      {err && <Callout tone="danger" role="alert">{err}</Callout>}
      <div className="row">
        <button type="submit" className="btn sm gold" disabled={busy || !text.trim()}>Post reply</button>
        <button type="button" className="btn sm" onClick={() => setOpen(false)}>Cancel</button>
      </div>
    </form>
  );
}

function MyReviews({ detail, error, reload, min, toast }: { detail: AdvisorDetail | null; error: string | null; reload: () => void; min: number; toast: (m: string) => void }) {
  if (error) return <LoadError what="Your reviews" error={error} onRetry={reload} />;
  if (!detail) return <Loading label="Loading your reviews" rows={3} />;
  return (
    <div className="stack">
      <Card><RatingBreakdown rating={detail.rating} min={min} /></Card>
      {detail.reviews.length === 0 ? (
        <Empty title="No reviews yet">Clients can review you once the work they booked through Cee Ledger is marked finished.</Empty>
      ) : (
        <div className="mp-reviews card">
          {detail.reviews.map((r) => (
            <ReviewView key={r.id} r={r} advisorName={detail.display_name}>
              <ReplyBox review={r} onDone={() => { toast("Reply posted."); reload(); }} />
            </ReviewView>
          ))}
        </div>
      )}
    </div>
  );
}

/** Whether the profile is public, and the agreement that makes it so. */
function Listing({ profile, onChange, toast }: { profile: MyProfile; onChange: (p: MyProfile) => void; toast: (m: string) => void }) {
  const [agree, setAgree] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const checked = profile.all_credentials.some((c) => c.status === "verified");

  async function go(action: "publish" | "unpublish") {
    setBusy(true);
    setErr(null);
    try {
      const r = await api.post<Saved>(`/marketplace/me/${action}/`, action === "publish" ? { consent: true } : {});
      onChange(r.profile);
      setAgree(false);
      toast(action === "unpublish" ? "Your profile is hidden. Nobody new can find you or send you a request."
        : r.profile.listed ? "Your profile is published. People looking for an accountant can find you now."
          : "Published. It shows in search once one of your qualifications is checked.");
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  const state = profile.listed
    ? { t: "ok" as const, l: "Listed", d: "People looking for an accountant on Cee Ledger can find you and send you requests." }
    : profile.published
      ? { t: "warn" as const, l: "Published, not in search yet", d: "Your profile shows in search once at least one of your qualifications is checked." }
      : { t: "mute" as const, l: "Not published", d: checked ? "Only you can see your profile." : "Only you can see your profile. Add a qualification for us to check, then publish." };

  return (
    <Card className="mp-listing">
      <div className="row between top">
        <div className="grow">
          <h2 className="h-small">Your marketplace profile</h2>
          <p className="label">{state.d}</p>
        </div>
        <Chip t={state.t}>{state.l}</Chip>
      </div>
      {profile.published ? (
        <div className="row">
          {profile.publish_consent_at && <span className="label">Published with your agreement on {formatDate(profile.publish_consent_at)}.</span>}
          <button type="button" className="btn sm" disabled={busy} onClick={() => void go("unpublish")}>Hide my profile</button>
        </div>
      ) : (
        <div className="stack tight">
          <label className="mp-consent">
            <input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
            <span>Show my profile, firm and checked qualifications to people looking for an accountant on Cee Ledger. You can hide it again any time.</span>
          </label>
          {profile.services_chosen.length === 0 && <p className="label">Choose at least one service in Profile before you publish.</p>}
          <div><button type="button" className="btn gold" disabled={busy || !agree || profile.services_chosen.length === 0} onClick={() => void go("publish")}>Publish my profile</button></div>
        </div>
      )}
      {err && <Callout tone="danger" role="alert">{err}</Callout>}
    </Card>
  );
}

/** How many clients at once, time away, and whether to show recent activity. */
function Availability({ profile, onChange }: { profile: MyProfile; onChange: (p: MyProfile) => void }) {
  const [cap, setCap] = useState(String(profile.capacity));
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => setCap(String(profile.capacity)), [profile.capacity]);
  const capN = Number(cap);
  const capOk = /^\d+$/.test(cap) && capN >= 1 && capN <= 200;
  const used = Math.min(profile.open_clients, profile.capacity);
  const free = Math.max(0, profile.capacity - profile.open_clients);

  async function patch(body: Record<string, unknown>) {
    setBusy(true);
    setErr(null);
    try {
      const r = await api.patch<Saved>("/marketplace/me/", body);
      onChange(r.profile);
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="mp-availability">
      <div className="row between">
        <h2 className="h-small">Availability</h2>
        <StatusPill status={profile.status} label={profile.status_label} />
      </div>
      <div className="mp-capacity">
        <p><b className="num">{profile.open_clients} of {profile.capacity}</b> places taken <span className="label num">· {free} open</span></p>
        <div className="meter" role="img" aria-label={`${profile.open_clients} of ${profile.capacity} places taken`}>
          <span style={{ width: `${profile.capacity ? (used / profile.capacity) * 100 : 0}%` }} />
        </div>
        <p className="label">When every place is taken you show as booked to capacity, and people can see you but not send a request.</p>
      </div>
      <form className="row mp-cap-form" onSubmit={(e) => { e.preventDefault(); if (capOk) void patch({ capacity: capN }); }}>
        <Field label="Clients you take at once" error={cap && !capOk ? "From 1 to 200." : null}>
          {(p) => <input {...p} className="field num" inputMode="numeric" maxLength={3} value={cap} onChange={(e) => setCap(digits(e.target.value))} />}
        </Field>
        <button type="submit" className="btn sm" disabled={busy || !capOk || capN === profile.capacity}>Save</button>
      </form>
      <Switch checked={profile.away} onChange={(v) => void patch({ away: v })}>I am away</Switch>
      <p className="label mp-switch-hint">While you are away people can still see your profile, but cannot send you new requests.</p>
      {profile.away && (
        <Field label="Back on" hint="Optional. You show as available again after this date.">
          {(p) => <input {...p} className="field" type="date" value={profile.away_until ?? ""} onChange={(e) => void patch({ away_until: e.target.value || null })} />}
        </Field>
      )}
      <Switch checked={profile.show_activity} onChange={(v) => void patch({ show_activity: v })}>Show when I was last active</Switch>
      <p className="label mp-switch-hint">People see Active today or Active this week, never an exact time.</p>
      {err && <Callout tone="danger" role="alert">{err}</Callout>}
    </Card>
  );
}

const PTABS: { k: PTab; l: string }[] = [
  { k: "requests", l: "Requests" },
  { k: "profile", l: "Profile" },
  { k: "qualifications", l: "Qualifications" },
  { k: "reviews", l: "Reviews" },
];

export function MarketplaceProfile({ toast, onWorkspacesChanged }: Props) {
  const opts = useLoad(() => api.get<MarketOptions>("/marketplace/options/"), []);
  const [profile, setProfile] = useState<MyProfile | null | undefined>(undefined);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [tab, setTab] = useState<PTab | null>(null);
  const load = useCallback(() => {
    api.get<{ profile: MyProfile | null }>("/marketplace/me/").then((r) => { setProfile(r.profile); setLoadErr(null); }, (e) => setLoadErr(message(e)));
  }, []);
  useEffect(load, [load]);
  const has = !!profile;
  const pid = profile?.id ?? null;
  const incoming = useLoad<IncomingRequest[] | null>(() => (has ? api.get<IncomingRequest[]>("/marketplace/me/requests/") : Promise.resolve(null)), [has]);
  const mine = useLoad<AdvisorDetail | null>(() => (pid !== null ? api.get<AdvisorDetail>(`/marketplace/advisors/${pid}/`) : Promise.resolve(null)), [pid]);

  if (opts.error) return <LoadError what="The accountant marketplace" error={opts.error} onRetry={opts.reload} />;
  if (loadErr && profile === undefined) return <LoadError what="Your marketplace profile" error={loadErr} onRetry={load} />;
  if (!opts.data || profile === undefined) return <Loading label="Loading your marketplace profile" rows={4} />;
  const o = opts.data;

  if (profile === null) {
    return (
      <div className="stack loose mp-own">
        <Card className="mp-intro">
          <h2>List your practice on Cee Ledger</h2>
          <p>Individuals and businesses keeping their books on Cee Ledger can find you, see your checked qualifications, reply time and reviews, and ask you for help. It is free. Cee Ledger does not take payments or a cut of your fees.</p>
          <ol className="pane-steps">
            <li>Set up your profile below.</li>
            <li>Add your qualifications. We check each one with the professional body.</li>
            <li>Publish when you are ready. You can hide it again any time.</li>
          </ol>
        </Card>
        <Card>
          <h2 className="h-small">Set up your profile</h2>
          <ProfileForm opts={o} profile={null} onSaved={(p) => { setProfile(p); setTab("qualifications"); toast("Profile created. Add your qualifications next."); }} />
        </Card>
      </div>
    );
  }

  const current: PTab = tab ?? (profile.published ? "requests" : "profile");
  const waiting = (incoming.data ?? []).filter((r) => r.status === "requested").length;
  const onTabKey = (e: KeyboardEvent<HTMLButtonElement>) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const i = PTABS.findIndex((t) => t.k === current);
    const next = PTABS[(i + (e.key === "ArrowRight" ? 1 : PTABS.length - 1)) % PTABS.length]!.k;
    setTab(next);
    document.getElementById(`mpp-tab-${next}`)?.focus();
  };
  const changed = (p: MyProfile) => { setProfile(p); mine.reload(); };

  const pane = (
    <>
      <Availability profile={profile} onChange={changed} />
      <Card className="mp-preview">
        <h2 className="h-small">How people see you</h2>
        <AdvisorCard a={profile} min={o.rules.min_reviews_for_rating} />
        <p className="label">Only checked qualifications, and the services you can offer, show to people searching.</p>
      </Card>
    </>
  );

  return (
    <WithPane label="Availability and preview" pane={pane}>
      <div className="stack mp-own">
        <Listing profile={profile} onChange={changed} toast={toast} />
        <div className="tabs" role="tablist" aria-label="Your marketplace profile">
          {PTABS.map((t) => (
            <button key={t.k} id={`mpp-tab-${t.k}`} type="button" role="tab" className="tab" aria-selected={current === t.k}
              aria-controls={current === t.k ? "mpp-panel" : undefined} tabIndex={current === t.k ? 0 : -1} onKeyDown={onTabKey} onClick={() => setTab(t.k)}>
              {t.l}{t.k === "requests" && waiting > 0 && <span className="badge-count mp-tab-count">{waiting}<span className="sr"> waiting</span></span>}
            </button>
          ))}
        </div>
        <div id="mpp-panel" role="tabpanel" aria-labelledby={`mpp-tab-${current}`}>
          {current === "requests" && (
            <Incoming list={incoming.data} error={incoming.error} reload={incoming.reload} toast={toast}
              onAnswered={(accepted) => { load(); if (accepted) onWorkspacesChanged(); }} />
          )}
          {current === "profile" && <Card><ProfileForm key={profile.id} opts={o} profile={profile} onSaved={(p) => { changed(p); toast("Profile saved."); }} /></Card>}
          {current === "qualifications" && <Qualifications opts={o} profile={profile} onChange={changed} toast={toast} />}
          {current === "reviews" && <MyReviews detail={mine.data} error={mine.error} reload={mine.reload} min={o.rules.min_reviews_for_rating} toast={toast} />}
        </div>
        <p className="label">{plural(o.rules.request_days, "day")} to answer each request. Profiles not used for {plural(o.rules.inactive_days, "day")} leave search until you sign in again.</p>
      </div>
    </WithPane>
  );
}
