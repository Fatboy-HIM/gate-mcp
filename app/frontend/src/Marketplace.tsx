import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import { api } from "./api";
import { Icon, twoPane, useSubRoute, useWindowClass } from "./layout";
import {
  addDays, clientTypeFor, credentialTitle, ENGAGEMENT_TONE, engagementNote, feeRange, filterCount, hoursText, NO_QUERY,
  searchPath, sixMonthsFrom, whereText,
  type AdvisorDetail, type Engagement, type MarketOptions, type Query, type Review, type SearchResult,
} from "./marketplace";
import { AdvisorCard, Avatar, RatingBreakdown, ReviewView, StarInput, StatusPill } from "./marketplaceUi";
import { isCancelled, useReauth } from "./reauth";
import type { Profile, Role } from "./types";
import { Callout, Chip, Dialog, Empty, Field, formatDate, LoadError, Loading, message, plural, useLoad } from "./ui";

/*
 * Find an accountant. A short "what do you need" step, then the matches as a Material 3 list-detail screen: one pane below
 * 840 px (the list, or one profile full screen with a Back button), two panes from 840 px (the filters and the list on the
 * left, the open profile on the right). The open profile is kept in the address (#accountants/<id>), so the browser's Back
 * button and Android's back gesture return to the list.
 *
 * Nothing here handles money: the client agrees the fee with the accountant directly, and the screens say so.
 */

interface Props { ws: number; role: Role; profile?: Profile; toast: (m: string) => void }
type Tab = "find" | "requests";
type SetQuery = (patch: Partial<Query>) => void;

const HOW: { k: Query["how"]; l: string }[] = [
  { k: "either", l: "Online or in person" },
  { k: "in_person", l: "In person" },
  { k: "online", l: "Online" },
];

/** The fields of a search, shared by the first step, the side pane and the phone's filter sheet. */
function QueryFields({ opts, q, set, services = "select" }: { opts: MarketOptions; q: Query; set: SetQuery; services?: "select" | "cards" }) {
  return (
    <>
      {services === "cards" ? (
        <fieldset className="mp-service-set">
          <legend className="h-small">What do you need help with?</legend>
          <div className="mp-service-grid">
            {[...opts.services, { code: "", label: "Not sure yet, show me everyone" }].map((s) => (
              <label key={s.code || "any"} className={"choice mp-service" + (q.service === s.code ? " on" : "")}>
                <input type="radio" name="mp-service" value={s.code} checked={q.service === s.code} onChange={() => set({ service: s.code })} />
                <span className="choice-main"><b>{s.label}</b></span>
              </label>
            ))}
          </div>
        </fieldset>
      ) : (
        <Field label="Service">
          {(p) => (
            <select {...p} className="field" value={q.service} onChange={(e) => set({ service: e.target.value })}>
              <option value="">Any service</option>
              {opts.services.map((s) => <option key={s.code} value={s.code}>{s.label}</option>)}
            </select>
          )}
        </Field>
      )}
      <div className="mp-fields">
        <Field label="Who is this for?">
          {(p) => (
            <select {...p} className="field" value={q.client_type} onChange={(e) => set({ client_type: e.target.value })}>
              <option value="">Anyone</option>
              {opts.client_types.map((c) => <option key={c.code} value={c.code}>{c.label}</option>)}
            </select>
          )}
        </Field>
        <Field label="Your state">
          {(p) => (
            <select {...p} className="field" value={q.state} onChange={(e) => set({ state: e.target.value })}>
              <option value="">Any state</option>
              {opts.states.map((s) => <option key={s.code} value={s.code}>{s.name}</option>)}
            </select>
          )}
        </Field>
      </div>
      <div className="field-group">
        <span className="lbl" id="mp-how-l">How would you like to work?</span>
        <div className="seg fill" role="group" aria-labelledby="mp-how-l">
          {HOW.map((h) => (
            <button key={h.k} type="button" aria-pressed={q.how === h.k} onClick={() => set({ how: h.k })}>{h.l}</button>
          ))}
        </div>
        {q.how === "in_person" && !q.state && <p className="hint">Choose your state to see people you can meet.</p>}
      </div>
      <div className="mp-fields">
        <Field label="Language">
          {(p) => (
            <select {...p} className="field" value={q.language} onChange={(e) => set({ language: e.target.value })}>
              <option value="">Any language</option>
              {opts.languages.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
            </select>
          )}
        </Field>
        <Field label="Most you want to pay (₦)" hint="Optional. We hide anyone whose fees start above this.">
          {(p) => <input {...p} className="field num" inputMode="numeric" placeholder="For example 200000" value={q.max_fee} onChange={(e) => set({ max_fee: e.target.value.replace(/[^\d,]/g, "") })} />}
        </Field>
      </div>
    </>
  );
}

function AskStep({ opts, q, set, defaulted, onGo }: { opts: MarketOptions; q: Query; set: SetQuery; defaulted: boolean; onGo: () => void }) {
  return (
    <form className="card mp-ask-step stack" onSubmit={(e) => { e.preventDefault(); onGo(); }}>
      <div>
        <h2>Find the right accountant</h2>
        <p className="lede">Tell us what you need and we will show accountants from firms across Nigeria whose qualifications Cee Ledger has checked.</p>
      </div>
      <QueryFields opts={opts} q={q} set={set} services="cards" />
      {defaulted && q.client_type && <p className="label">We filled in who this is for from your workspace. Change it if it is not right.</p>}
      <div className="row form-actions">
        <button type="submit" className="btn gold">Show accountants</button>
        <span className="label">Free to use. Cee Ledger does not take payments or a cut of any fee.</span>
      </div>
    </form>
  );
}

/** The phone's filters, in a sheet. Changes apply when you press Show results, so the list does not jump while you choose. */
function FilterSheet({ opts, q, onApply, onClose }: { opts: MarketOptions; q: Query; onApply: (q: Query) => void; onClose: () => void }) {
  const [draft, setDraft] = useState<Query>(q);
  const set: SetQuery = (patch) => setDraft((d) => ({ ...d, ...patch }));
  return (
    <Dialog open onClose={onClose} title="Filters" foot={<>
      <button type="button" className="btn" onClick={() => setDraft({ ...NO_QUERY, q: draft.q })}>Clear all</button>
      <button type="button" className="btn gold" onClick={() => onApply(draft)}>Show results</button>
    </>}>
      <div className="stack">
        <QueryFields opts={opts} q={draft} set={set} />
      </div>
    </Dialog>
  );
}

/** "Bookkeeping · Small business · Lagos", what the list is showing, in words. */
function querySummary(opts: MarketOptions, q: Query): string {
  const parts = [
    opts.services.find((s) => s.code === q.service)?.label,
    opts.client_types.find((c) => c.code === q.client_type)?.label,
    opts.states.find((s) => s.code === q.state)?.name,
    q.how === "online" ? "Online" : q.how === "in_person" ? "In person" : undefined,
    opts.languages.find((l) => l.code === q.language)?.label,
    q.max_fee ? `Up to ₦${q.max_fee}` : undefined,
  ].filter((x): x is string => !!x);
  return parts.length ? parts.join(" · ") : "Everyone";
}

function why(name: string, owner: boolean, status: AdvisorDetail["status"]): string | null {
  if (!owner) return "Only the owner of these books can ask an accountant for help. Open books you own to send a request.";
  if (status === "booked") return `${name} is booked to capacity, so they cannot take a new client right now. Try again later, or choose someone who is available.`;
  if (status === "away") return `${name} is away at the moment and is not taking new requests.`;
  if (status === "inactive") return `${name} has not been active lately, so requests to them are paused.`;
  return null;
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return <section className="mp-section"><h3>{title}</h3>{children}</section>;
}

/** One accountant's full profile. */
function AdvisorProfileView({ id, two, opts, owner, onBack, onAsk, onOpen, toast }: {
  id: number; two: boolean; opts: MarketOptions; owner: boolean;
  onBack: () => void; onAsk: (a: AdvisorDetail) => void; onOpen: (id: number) => void; toast: (m: string) => void;
}) {
  const { data: d, error, reload } = useLoad(() => api.get<AdvisorDetail>(`/marketplace/advisors/${id}/`), [id]);
  const [reporting, setReporting] = useState<Review | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { if (d && !two) heading.current?.focus(); }, [d, two]);
  const min = opts.rules.min_reviews_for_rating;
  const back = !two && (
    <div className="detail-bar">
      <button type="button" className="btn ghost back" onClick={onBack}><Icon name="back" size={20} />All accountants</button>
    </div>
  );
  if (error) return <section className="card mp-profile">{back}<LoadError what="This profile" error={error} onRetry={reload} /></section>;
  if (!d) return <section className="card mp-profile">{back}<Loading label="Loading the profile" rows={6} /></section>;

  const blocked = why(d.display_name, owner, d.status);
  const r = d.response;
  const site = d.firm?.website && /^https:\/\//i.test(d.firm.website) ? d.firm.website : null;
  const facts: [string, ReactNode][] = [
    ["Experience", d.years_experience > 0 ? `${plural(d.years_experience, "year")} in practice` : "Not given"],
    ["Where", whereText(d)],
    ["Languages", d.languages.length ? d.languages.join(", ") : "Not given"],
    ["Fees", <><span className="num">{feeRange(d.fee_from_ngn, d.fee_to_ngn)}</span><span className="label mp-fee-note">You agree the fee with them directly. Cee Ledger takes no cut.</span></>],
    ["Works with", d.client_types.length ? d.client_types.map((c) => c.label).join(", ") : "Anyone"],
  ];

  return (
    <section className="card raised mp-profile" aria-labelledby="mp-h">
      {back}
      <div className="mp-profile-body" key={d.id}>
        <header className="mp-profile-head">
          <Avatar name={d.display_name} size="lg" />
          <div className="mp-profile-id">
            <h2 id="mp-h" ref={heading} tabIndex={-1}>{d.display_name}</h2>
            {d.headline && <p className="mp-profile-headline">{d.headline}</p>}
            <p className="mp-firm">
              <span>{d.firm ? d.firm.name : "Works independently"}{d.firm && (d.firm.city || d.firm.state_name) ? `, ${[d.firm.city, d.firm.state_name].filter(Boolean).join(", ")}` : ""}</span>
              {d.firm?.frc_listed && <Chip t="ok">On the FRC audit register</Chip>}
            </p>
            <div className="row mp-status-row">
              <StatusPill status={d.status} label={d.status_label} />
              {d.activity && <span className="label">{d.activity}</span>}
            </div>
          </div>
        </header>

        <div className="mp-ask">
          <button type="button" className="btn gold" disabled={!!blocked} aria-describedby="mp-ask-note" onClick={() => onAsk(d)}>Ask for help</button>
          <p id="mp-ask-note" className="label">{blocked ?? `Asking is free. If ${d.display_name} accepts, you agree the fee with them directly.`}</p>
        </div>

        <Section title="Qualifications">
          {d.credentials.length === 0 ? <p className="label">No checked qualifications yet.</p> : (
            <ul className="mp-cred-list">
              {d.credentials.map((c) => (
                <li key={c.id}>
                  <b>{credentialTitle(c)}</b>
                  <span>{c.body_name}{c.year_admitted ? `, admitted ${c.year_admitted}` : ""}</span>
                  {c.checked_at && <span className="mp-checked"><Icon name="check" size={14} />Checked by Cee Ledger on {formatDate(c.checked_at)}</span>}
                </li>
              ))}
            </ul>
          )}
          <p className="label">We check each membership with the professional body before it shows. A title only shows once it is checked.</p>
        </Section>

        <Section title="At a glance">
          <dl className="dl">{facts.map(([l, v]) => <div key={l}><dt>{l}</dt><dd>{v}</dd></div>)}</dl>
        </Section>

        <Section title="Services">
          {d.services.length === 0 ? <p className="label">No services listed yet.</p> : (
            <ul className="mp-service-list">{d.services.map((s) => <li key={s.code}><Icon name="check" size={16} />{s.label}</li>)}</ul>
          )}
        </Section>

        {d.bio && <Section title="About"><p className="mp-bio">{d.bio}</p></Section>}

        <Section title="Reply time">
          {r.median_hours !== null ? (
            <div className="mp-reply-time">
              <p className="mp-reply-label">{r.label}</p>
              <dl className="mp-reply-stats">
                <div><dt>Typical first reply</dt><dd className="num">{hoursText(r.median_hours)}</dd></div>
                {r.within_48h_pct !== null && <div><dt>Answered within 48 hours</dt><dd className="num">{r.within_48h_pct}%</dd></div>}
              </dl>
              <p className="label">Based on {plural(r.requests, "request")} in the last 90 days. A request nobody answers counts as the full wait.</p>
            </div>
          ) : (
            <div className="mp-reply-time">
              <p className="mp-reply-label">Not enough requests yet</p>
              <p className="label">Reply time shows once {d.display_name} has had {plural(opts.rules.min_requests_for_response_time, "request")} through Cee Ledger in 90 days.</p>
            </div>
          )}
        </Section>

        <Section title="Reviews">
          <RatingBreakdown rating={d.rating} min={min} />
          {d.reviews.length === 0 ? (
            <p className="label">Only clients who finished a booking through Cee Ledger can leave a review, so every review here is from real work.</p>
          ) : (
            <div className="mp-reviews">
              {d.reviews.map((rv) => (
                <ReviewView key={rv.id} r={rv} advisorName={d.display_name}
                  actions={<button type="button" className="btn ghost sm" onClick={() => setReporting(rv)}>Report<span className="sr"> the review by {rv.author_name}</span></button>} />
              ))}
            </div>
          )}
        </Section>

        {d.firm && (d.firm.about || site || d.colleagues.length > 0) && (
          <Section title={`About ${d.firm.name}`}>
            {d.firm.about && <p className="mp-bio">{d.firm.about}</p>}
            {site && <p><a href={site} target="_blank" rel="noopener noreferrer">Visit the firm's website</a></p>}
            {d.colleagues.length > 0 && (
              <>
                <p className="label">Also at {d.firm.name} on Cee Ledger:</p>
                <ul className="mp-colleagues">
                  {d.colleagues.map((c) => (
                    <li key={c.id}>
                      <button type="button" className="mp-colleague" onClick={() => onOpen(c.id)}>
                        <Avatar name={c.display_name} size="sm" />
                        <span><b>{c.display_name}</b>{c.headline && <small>{c.headline}</small>}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </Section>
        )}
      </div>
      {reporting && <ReportDialog review={reporting} onClose={() => setReporting(null)} onDone={() => { setReporting(null); toast("Thanks. Cee Ledger will check this review against the review rules."); }} />}
    </section>
  );
}

function ReportDialog({ review, onClose, onDone }: { review: Review; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api.post(`/marketplace/reviews/${review.id}/report/`, { reason: reason.trim() });
      onDone();
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog open onClose={onClose} title="Report this review" foot={<>
      <button type="button" className="btn" onClick={onClose}>Cancel</button>
      <button type="submit" form="mp-report-form" className="btn gold" disabled={busy || !reason.trim()}>Send report</button>
    </>}>
      <form id="mp-report-form" className="stack" onSubmit={submit}>
        <p className="label">Tell us what is wrong, for example that it is not about this accountant, shares private details or is abusive. The review stays up while we look at it.</p>
        <Field label="What is wrong with it?">
          {(p) => <textarea {...p} className="field" rows={3} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />}
        </Field>
        {err && <Callout tone="danger" role="alert">{err}</Callout>}
      </form>
    </Dialog>
  );
}

/** Ask one accountant for help: which service, a message, how long they may see the books, and the client's own agreement. */
function RequestDialog({ ws, a, prefer, opts, onClose, onSent }: {
  ws: number; a: AdvisorDetail; prefer: string; opts: MarketOptions; onClose: () => void; onSent: (e: Engagement) => void;
}) {
  const confirmed = useReauth();
  const only = a.services.length === 1 ? a.services[0]!.code : "";
  const [service, setService] = useState(a.services.some((s) => s.code === prefer) ? prefer : only);
  const [text, setText] = useState("");
  const [ends, setEnds] = useState(sixMonthsFrom());
  const [agree, setAgree] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const min = addDays(1);
  const max = addDays(730);
  const dateOk = /^\d{4}-\d{2}-\d{2}$/.test(ends) && ends >= min && ends <= max;
  const name = a.display_name;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!agree || !service || !dateOk) return;
    setBusy(true);
    setErr(null);
    try {
      const sent = await confirmed(() => api.post<Engagement>(`/workspaces/${ws}/marketplace/requests/`, {
        advisor: a.id, service, message: text.trim(), share_consent: true, access_ends: ends,
      }));
      onSent(sent);
    } catch (x) {
      if (!isCancelled(x)) setErr(message(x));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open onClose={onClose} title={`Ask ${name} for help`} foot={<>
      <button type="button" className="btn" onClick={onClose}>Cancel</button>
      <button type="submit" form="mp-request-form" className="btn gold" disabled={busy || !agree || !service || !dateOk}>Send request</button>
    </>}>
      <form id="mp-request-form" className="stack" onSubmit={submit}>
        <fieldset className="mp-radio-set">
          <legend className="lbl">What do you need?</legend>
          <div className="choices">
            {a.services.map((s) => (
              <label key={s.code} className={"choice" + (service === s.code ? " on" : "")}>
                <input type="radio" name="mp-req-service" value={s.code} checked={service === s.code} onChange={() => setService(s.code)} />
                <span className="choice-main"><b>{s.label}</b></span>
              </label>
            ))}
          </div>
        </fieldset>
        <Field label="Message" hint={`Optional. Say what you need and by when. ${text.length} of 1000 characters.`}>
          {(p) => <textarea {...p} className="field" rows={4} maxLength={1000} value={text} onChange={(e) => setText(e.target.value)} />}
        </Field>
        <Field label="Their access ends on" hint="If they accept, this is the last day they can open these books. Up to two years from today."
          error={ends && !dateOk ? "Choose a date from tomorrow up to two years from today." : null}>
          {(p) => <input {...p} className="field" type="date" min={min} max={max} value={ends} onChange={(e) => { setEnds(e.target.value); setAgree(false); }} />}
        </Field>
        <Callout tone="info" title="About the fee">
          <p>You agree the fee with {name} directly. Cee Ledger does not take payments or a cut.</p>
        </Callout>
        <label className="mp-consent">
          <input type="checkbox" checked={agree} disabled={!dateOk} onChange={(e) => setAgree(e.target.checked)} />
          <span>If {name} accepts, they can see and work on these books until {dateOk ? formatDate(ends) : "the date above"}. You can end their access any time in Settings.</span>
        </label>
        <p className="label">{name} has {plural(opts.rules.request_days, "day")} to answer. Nothing is shared unless they accept, and they never see your tax identification number.</p>
        {err && <Callout tone="danger" role="alert">{err}</Callout>}
      </form>
    </Dialog>
  );
}

function FinishDialog({ ws, e, onClose, onDone }: { ws: number; e: Engagement; onClose: () => void; onDone: (end: boolean) => void }) {
  const confirmed = useReauth();
  const [end, setEnd] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const name = e.advisor.display_name;
  async function submit(ev: FormEvent) {
    ev.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await confirmed(() => api.post(`/workspaces/${ws}/marketplace/requests/${e.id}/finish/`, { end_access: end }));
      onDone(end);
    } catch (x) {
      if (!isCancelled(x)) setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog open onClose={onClose} title={`Mark the work with ${name} finished`} foot={<>
      <button type="button" className="btn" onClick={onClose}>Cancel</button>
      <button type="submit" form="mp-finish-form" className="btn gold" disabled={busy}>Mark finished</button>
    </>}>
      <form id="mp-finish-form" className="stack" onSubmit={submit}>
        <p className="label">Once it is finished you can leave a review, and {name} gets a place free for another client.</p>
        <fieldset className="mp-radio-set">
          <legend className="lbl">Their access to these books</legend>
          <div className="choices">
            <label className={"choice" + (end ? " on" : "")}>
              <input type="radio" name="mp-end" checked={end} onChange={() => setEnd(true)} />
              <span className="choice-main"><b>End their access now</b><span className="choice-meta">Recommended when the work is done.</span></span>
            </label>
            <label className={"choice" + (!end ? " on" : "")}>
              <input type="radio" name="mp-end" checked={!end} onChange={() => setEnd(false)} />
              <span className="choice-main">
                <b>Keep their access for now</b>
                <span className="choice-meta">{e.access_ends ? `It still ends on ${formatDate(e.access_ends)}.` : "It lasts until you remove it."} You can end it any time in Settings.</span>
              </span>
            </label>
          </div>
        </fieldset>
        {err && <Callout tone="danger" role="alert">{err}</Callout>}
      </form>
    </Dialog>
  );
}

function ReviewDialog({ ws, e, onClose, onDone }: { ws: number; e: Engagement; onClose: () => void; onDone: () => void }) {
  const [rating, setRating] = useState<number | null>(null);
  const [communication, setCommunication] = useState<number | null>(null);
  const [expertise, setExpertise] = useState<number | null>(null);
  const [value, setValue] = useState<number | null>(null);
  const [comment, setComment] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(ev: FormEvent) {
    ev.preventDefault();
    if (rating === null) return;
    setBusy(true);
    setErr(null);
    const body: Record<string, unknown> = { rating, comment: comment.trim() };
    if (communication !== null) body.communication = communication;
    if (expertise !== null) body.expertise = expertise;
    if (value !== null) body.value = value;
    try {
      await api.post(`/workspaces/${ws}/marketplace/requests/${e.id}/review/`, body);
      onDone();
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog open onClose={onClose} title={`Review ${e.advisor.display_name}`} foot={<>
      <button type="button" className="btn" onClick={onClose}>Cancel</button>
      <button type="submit" form="mp-review-form" className="btn gold" disabled={busy || rating === null}>Post review</button>
    </>}>
      <form id="mp-review-form" className="stack" onSubmit={submit}>
        <StarInput legend="Overall" value={rating} onChange={setRating} />
        <StarInput legend="Communication" value={communication} onChange={setCommunication} optional />
        <StarInput legend="Expertise" value={expertise} onChange={setExpertise} optional />
        <StarInput legend="Value for money" value={value} onChange={setValue} optional />
        <Field label="What was it like?" hint={`Optional. ${comment.length} of 1000 characters. Do not include account numbers or other private details.`}>
          {(p) => <textarea {...p} className="field" rows={4} maxLength={1000} value={comment} onChange={(ev) => setComment(ev.target.value)} />}
        </Field>
        <p className="label">Your review shows your first name and the first letter of your surname, the service and the date, marked as from a finished booking. {e.advisor.display_name} can reply.</p>
        {err && <Callout tone="danger" role="alert">{err}</Callout>}
      </form>
    </Dialog>
  );
}

function ClientRequests({ ws, owner, list, error, reload, toast, onView, onFind }: {
  ws: number; owner: boolean; list: Engagement[] | null; error: string | null; reload: () => void; toast: (m: string) => void;
  onView: (id: number) => void; onFind: () => void;
}) {
  const [busy, setBusy] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [finishing, setFinishing] = useState<Engagement | null>(null);
  const [reviewing, setReviewing] = useState<Engagement | null>(null);

  if (!owner) {
    return (
      <Callout tone="info" title="Requests belong to the owner of the books">
        <p>Only the owner of these books can ask an accountant for help or see the requests. Open books you own from the workspace switcher to do that.</p>
      </Callout>
    );
  }
  if (error) return <LoadError what="Your requests" error={error} onRetry={reload} />;
  if (!list) return <Loading label="Loading your requests" rows={3} />;
  if (list.length === 0) {
    return (
      <Empty title="No requests yet" action={<button type="button" className="btn gold" onClick={onFind}>Find an accountant</button>}>
        When you ask an accountant for help, the request and their answer show here.
      </Empty>
    );
  }

  async function withdraw(e: Engagement) {
    setBusy(e.id);
    setErr(null);
    try {
      await api.post(`/workspaces/${ws}/marketplace/requests/${e.id}/withdraw/`);
      toast(`Request to ${e.advisor.display_name} withdrawn.`);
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
      <ul className="mp-requests" aria-label="Your requests">
        {list.map((e) => (
          <li key={e.id} className="card tight mp-request">
            <div className="mp-request-head">
              <Avatar name={e.advisor.display_name} size="sm" />
              <div className="grow">
                <h3>{e.advisor.display_name}</h3>
                <p className="label">{[e.advisor.firm, e.service_label].filter(Boolean).join(" · ")}</p>
              </div>
              <Chip t={ENGAGEMENT_TONE[e.status]}>{e.status_label}</Chip>
            </div>
            <p className="mp-request-note">{engagementNote(e)}</p>
            {e.message && <blockquote className="mp-quote">{e.message}</blockquote>}
            <p className="label">Sent {formatDate(e.created_at)}{e.access_ends ? ` · Access would end ${formatDate(e.access_ends)}` : ""}</p>
            {e.review && (
              <div className="mp-own-review">
                <span className="label">Your review</span>
                <ReviewView r={e.review} advisorName={e.advisor.display_name} />
              </div>
            )}
            <div className="row">
              {e.status === "requested" && <button type="button" className="btn sm" disabled={busy === e.id} onClick={() => void withdraw(e)}>Withdraw request</button>}
              {e.status === "accepted" && <button type="button" className="btn sm gold" onClick={() => setFinishing(e)}>Mark finished</button>}
              {e.can_review && <button type="button" className="btn sm gold" onClick={() => setReviewing(e)}>Write a review</button>}
              <button type="button" className="btn ghost sm" onClick={() => onView(e.advisor.id)}>View profile<span className="sr"> of {e.advisor.display_name}</span></button>
            </div>
          </li>
        ))}
      </ul>
      {finishing && (
        <FinishDialog ws={ws} e={finishing} onClose={() => setFinishing(null)} onDone={(end) => {
          const n = finishing.advisor.display_name;
          setFinishing(null);
          toast(end ? `Marked finished. ${n} no longer has access to these books.` : `Marked finished. ${n} keeps access for now.`);
          reload();
        }} />
      )}
      {reviewing && (
        <ReviewDialog ws={ws} e={reviewing} onClose={() => setReviewing(null)} onDone={() => {
          const n = reviewing.advisor.display_name;
          setReviewing(null);
          toast(`Thanks. Your review is on ${n}'s profile.`);
          reload();
        }} />
      )}
    </div>
  );
}

export function Marketplace({ ws, role, profile, toast }: Props) {
  const opts = useLoad(() => api.get<MarketOptions>("/marketplace/options/"), []);
  const owner = role === "owner";
  const two = twoPane(useWindowClass());
  const { sub, open, close } = useSubRoute("accountants");
  const openId = sub && /^\d+$/.test(sub) ? Number(sub) : null;
  const [tab, setTab] = useState<Tab>("find");
  const [defaultType] = useState(() => clientTypeFor(profile));
  const [q, setQ] = useState<Query>(() => ({ ...NO_QUERY, client_type: defaultType }));
  const [started, setStarted] = useState(openId !== null); // a link to a profile skips the first step
  const [typed, setTyped] = useState("");
  const [sheet, setSheet] = useState(false);
  const [asking, setAsking] = useState<AdvisorDetail | null>(null);
  const lastOpened = useRef<string | null>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const path = searchPath(q);
  const res = useLoad<SearchResult | null>(() => (started ? api.get<SearchResult>(path) : Promise.resolve(null)), [started, path]);
  const reqs = useLoad<Engagement[] | null>(() => (owner ? api.get<Engagement[]>(`/workspaces/${ws}/marketplace/requests/`) : Promise.resolve(null)), [ws, owner]);
  const set: SetQuery = (patch) => setQ((x) => ({ ...x, ...patch }));

  // The name search waits for a pause in typing, so the list is not fetched on every key.
  useEffect(() => {
    const t = window.setTimeout(() => setQ((x) => (x.q === typed ? x : { ...x, q: typed })), 300);
    return () => window.clearTimeout(t);
  }, [typed]);

  // Back from a profile on a phone puts focus on the card that opened it.
  useEffect(() => {
    if (two || openId !== null || !lastOpened.current) return;
    const id = lastOpened.current;
    Array.from(listRef.current?.querySelectorAll<HTMLButtonElement>("button[data-item]") ?? []).find((b) => b.dataset.item === id)?.focus();
  }, [openId, two]);

  if (opts.error) return <LoadError what="The accountant marketplace" error={opts.error} onRetry={opts.reload} />;
  if (!opts.data) return <Loading label="Loading the accountant marketplace" rows={4} />;
  const o = opts.data;
  const min = o.rules.min_reviews_for_rating;
  const waiting = (reqs.data ?? []).filter((e) => e.status === "requested" || e.status === "accepted").length;

  const choose = (id: number) => { lastOpened.current = String(id); setTab("find"); setStarted(true); open(String(id), !two); };
  const tabs: { k: Tab; l: string }[] = [{ k: "find", l: "Search" }, { k: "requests", l: "Your requests" }];
  const onTabKey = (e: KeyboardEvent<HTMLButtonElement>) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const next: Tab = tab === "find" ? "requests" : "find";
    setTab(next);
    document.getElementById(`mp-tab-${next}`)?.focus();
  };

  const profileView = openId !== null && (
    <AdvisorProfileView key={openId} id={openId} two={two} opts={o} owner={owner} toast={toast}
      onBack={close} onAsk={setAsking} onOpen={(id) => open(String(id), !two)} />
  );
  const requestDialog = asking && (
    <RequestDialog ws={ws} a={asking} prefer={q.service} opts={o} onClose={() => setAsking(null)} onSent={(e) => {
      setAsking(null);
      toast(`Request sent to ${e.advisor.display_name}. Their answer will show in Your requests.`);
      reqs.reload();
      if (!two && openId !== null) close();
      setTab("requests");
    }} />
  );

  // A phone shows one profile full screen, without the tabs.
  if (!two && openId !== null) return <>{profileView}{requestDialog}</>;

  const results = res.data;
  const list = (
    <div className="stack tight list-pane mp-list-pane">
      {two ? (
        <div className="card tight mp-filters stack" role="search" aria-label="Filters">
          <div className="row between"><h2 className="h-small">Filters</h2>
            {filterCount(q) > 0 && <button type="button" className="btn ghost sm" onClick={() => setQ({ ...NO_QUERY, q: q.q })}>Clear filters</button>}
          </div>
          <QueryFields opts={o} q={q} set={set} />
        </div>
      ) : (
        <div className="row between mp-filter-bar">
          <p className="label mp-summary">{querySummary(o, q)}</p>
          <button type="button" className="btn sm" aria-haspopup="dialog" onClick={() => setSheet(true)}>
            Filters{filterCount(q) > 0 && <span className="badge-count">{filterCount(q)}</span>}
          </button>
        </div>
      )}
      <div className="tx-search">
        <span className="tx-search-icon" aria-hidden="true"><Icon name="search" size={18} /></span>
        <label className="sr" htmlFor="mp-q">Search by name or firm</label>
        <input id="mp-q" className="field" type="search" placeholder="Search by name or firm" value={typed} onChange={(e) => setTyped(e.target.value)} />
      </div>
      {res.error ? <LoadError what="The matches" error={res.error} onRetry={res.reload} /> : !results ? <Loading label="Finding accountants" rows={4} /> : (
        <>
          <p className="label num mp-count" role="status" aria-live="polite">
            {results.count === 0 ? "No accountants match" : `${plural(results.count, "accountant")} ${results.count === 1 ? "matches" : "match"}`}
            {results.count > results.results.length ? `, showing the first ${results.results.length}` : ""}
          </p>
          {results.results.length === 0 ? (
            <Empty title="Nobody matches yet" action={<button type="button" className="btn" onClick={() => { setTyped(""); setQ({ ...NO_QUERY, q: "" }); }}>Clear the search and filters</button>}>
              Try fewer filters, or choose Online so accountants from other states can help.
            </Empty>
          ) : (
            <ul className="mp-list" ref={listRef} aria-label="Accountants">
              {results.results.map((a) => <li key={a.id}><AdvisorCard a={a} min={min} current={two && openId === a.id} onOpen={() => choose(a.id)} /></li>)}
            </ul>
          )}
          {results.ranking_note && <p className="label mp-ranking">{results.ranking_note}</p>}
        </>
      )}
    </div>
  );

  const placeholder = (
    <section className="card mp-profile placeholder" aria-labelledby="mp-none-h">
      <h2 id="mp-none-h" className="h-small">No profile open</h2>
      <p className="label">Choose an accountant in the list to see their qualifications, reply time and reviews from finished bookings.</p>
    </section>
  );

  const findPanel = !started && openId === null
    ? <AskStep opts={o} q={q} set={set} defaulted={!!defaultType && q.client_type === defaultType} onGo={() => setStarted(true)} />
    : two ? <div className="mp-rec">{list}{profileView || placeholder}</div> : list;

  return (
    <div className="stack mp-page">
      <div className="tabs" role="tablist" aria-label="Accountants">
        {tabs.map((t) => (
          <button key={t.k} id={`mp-tab-${t.k}`} type="button" role="tab" className="tab" aria-selected={tab === t.k} aria-controls={tab === t.k ? `mp-panel-${t.k}` : undefined}
            tabIndex={tab === t.k ? 0 : -1} onKeyDown={onTabKey} onClick={() => setTab(t.k)}>
            {t.l}{t.k === "requests" && waiting > 0 && <span className="badge-count mp-tab-count">{waiting}<span className="sr"> open</span></span>}
          </button>
        ))}
      </div>
      <div id={`mp-panel-${tab}`} role="tabpanel" aria-labelledby={`mp-tab-${tab}`}>
        {tab === "find" ? findPanel : (
          <ClientRequests ws={ws} owner={owner} list={reqs.data} error={reqs.error} reload={reqs.reload} toast={toast}
            onView={choose} onFind={() => setTab("find")} />
        )}
      </div>
      {sheet && <FilterSheet opts={o} q={q} onClose={() => setSheet(false)} onApply={(next) => { setQ(next); setTyped(next.q); setSheet(false); }} />}
      {requestDialog}
    </div>
  );
}
