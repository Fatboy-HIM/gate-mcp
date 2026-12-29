import { useId, type ReactNode } from "react";
import { Icon } from "./layout";
import {
  credentialTitle, feeRange, initials, ratingText, statusTone, whereText,
  type AdvisorCardData, type Availability, type RatingStats, type Review,
} from "./marketplace";
import { formatDate, plural } from "./ui";

/* Pieces shared by Find an accountant (Marketplace.tsx) and the accountant's own area (MarketplaceProfile.tsx). */

/** Initials on a gold tint: there are no profile photos, so nobody is judged by a picture before their record. */
export function Avatar({ name, size = "md" }: { name: string; size?: "sm" | "md" | "lg" }) {
  return <span className={"mp-avatar " + size} aria-hidden="true">{initials(name)}</span>;
}

/** Available for booking, Few slots left, Booked to capacity, Away. The words carry the meaning; the dot only repeats it. */
export function StatusPill({ status, label }: { status: Availability; label: string }) {
  return (
    <span className={"mp-status " + statusTone(status)}>
      <span className="mp-dot" aria-hidden="true" />
      <span className="sr">Availability: </span>{label}
    </span>
  );
}

const STAR = "M12 3.4l2.65 5.37 5.93.86-4.29 4.18 1.01 5.9L12 16.92l-5.3 2.79 1.01-5.9-4.29-4.18 5.93-.86z";
const five = (size: number) => [0, 1, 2, 3, 4].map((i) => (
  <svg key={i} width={size} height={size} viewBox="0 0 24 24" focusable="false"><path d={STAR} /></svg>
));

/** Five stars filled to the value. Decorative: the number and the words beside it say the same. */
export function Stars({ value, size = 14 }: { value: number; size?: number }) {
  const pct = Math.max(0, Math.min(100, (value / 5) * 100));
  return (
    <span className="mp-stars" aria-hidden="true">
      <span className="mp-stars-base">{five(size)}</span>
      <span className="mp-stars-fill" style={{ width: `${pct}%` }}>{five(size)}</span>
    </span>
  );
}

/** "★★★★☆ 4.6 (12)", or why there is no average yet. */
export function RatingLine({ rating, min }: { rating: RatingStats; min: number }) {
  if (rating.average === null) return <span className="mp-rating none">{ratingText(rating, min)}</span>;
  return (
    <span className="mp-rating">
      <Stars value={rating.average} />
      <b className="num" aria-hidden="true">{rating.average.toFixed(1)}</b>
      <span className="num mp-rating-count" aria-hidden="true">({rating.count})</span>
      <span className="sr">{ratingText(rating, min)}</span>
    </span>
  );
}

/** One accountant in the results list. A button when it opens their profile; a plain block for the preview. */
export function AdvisorCard({ a, min, current, onOpen }: { a: AdvisorCardData; min: number; current?: boolean; onOpen?: () => void }) {
  const creds = a.credentials.map(credentialTitle).join(", ");
  const body = (
    <>
      <span className="mp-card-top">
        <Avatar name={a.display_name} />
        <span className="mp-card-id">
          <span className="mp-name">{a.display_name}</span>
          <span className="mp-sub">{a.firm ? a.firm.name : "Works independently"}</span>
        </span>
        <StatusPill status={a.status} label={a.status_label} />
      </span>
      {creds && (
        <span className="mp-creds"><Icon name="check" size={14} /><span className="sr">Checked qualifications: </span>{creds}</span>
      )}
      {a.headline && <span className="mp-headline">{a.headline}</span>}
      <span className="mp-facts">
        <RatingLine rating={a.rating} min={min} />
        <span>{a.response.label}</span>
      </span>
      <span className="mp-facts">
        <span className="num">{feeRange(a.fee_from_ngn, a.fee_to_ngn)}</span>
        <span>{whereText(a)}</span>
        {a.activity && <span>{a.activity}</span>}
      </span>
      {a.why.length > 0 && (
        <span className="mp-why"><span className="sr">Why they match: </span>{a.why.map((w) => <span key={w} className="mp-reason">{w}</span>)}</span>
      )}
    </>
  );
  if (!onOpen) return <div className="mp-card preview">{body}</div>;
  return (
    <button type="button" className={"mp-card" + (current ? " current" : "")} data-item={String(a.id)}
      aria-current={current ? "true" : undefined} onClick={onOpen}>
      {body}
    </button>
  );
}

/** Overall rating and its three parts, each shown only once enough reviews give it. */
export function RatingBreakdown({ rating, min }: { rating: RatingStats; min: number }) {
  const parts: [string, number | null][] = [["Communication", rating.communication], ["Expertise", rating.expertise], ["Value for money", rating.value]];
  return (
    <div className="mp-breakdown">
      <div className="mp-overall">
        {rating.average !== null ? (
          <>
            <span className="mp-overall-figure num">{rating.average.toFixed(1)}</span>
            <span className="mp-overall-side">
              <Stars value={rating.average} size={18} />
              <span className="label">{ratingText(rating, min)}</span>
            </span>
          </>
        ) : (
          <span className="mp-overall-side">
            <b>{rating.count === 0 ? "No reviews yet" : plural(rating.count, "review")}</b>
            <span className="label">An average shows once {plural(min, "client")} {min === 1 ? "has" : "have"} reviewed a finished booking.</span>
          </span>
        )}
      </div>
      {rating.average !== null && (
        <dl className="mp-parts">
          {parts.map(([l, v]) => (
            <div key={l}>
              <dt>{l}</dt>
              <dd>
                {v === null ? <span className="label">Not enough answers yet</span> : (
                  <>
                    <span className="meter mp-meter" aria-hidden="true"><span style={{ width: `${(v / 5) * 100}%` }} /></span>
                    <b className="num">{v.toFixed(1)}</b><span className="sr"> out of 5</span>
                  </>
                )}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}

/** One review: who, what service, when, the stars, the words, and the accountant's reply if any. */
export function ReviewView({ r, advisorName, actions, children }: { r: Review; advisorName: string; actions?: ReactNode; children?: ReactNode }) {
  const id = useId();
  return (
    <article className="mp-review" aria-labelledby={id}>
      <div className="mp-review-head">
        <span className="mp-rating">
          <Stars value={r.rating} />
          <b className="num" aria-hidden="true">{r.rating}</b>
          <span className="sr">{r.rating} out of 5</span>
        </span>
        <span className="mp-verified"><Icon name="check" size={14} />From a finished booking</span>
      </div>
      <h4 id={id} className="mp-review-who">{r.author_name} <span className="label">· {r.service_label} · {formatDate(r.created_at)}</span></h4>
      {r.comment && <p className="mp-review-text">{r.comment}</p>}
      {(r.communication || r.expertise || r.value) && (
        <p className="label mp-review-parts">
          {[r.communication && `Communication ${r.communication}`, r.expertise && `Expertise ${r.expertise}`, r.value && `Value ${r.value}`].filter(Boolean).join(" · ")}
        </p>
      )}
      {r.reply && (
        <div className="mp-reply">
          <b>Reply from {advisorName}</b>{r.reply_at && <span className="label"> · {formatDate(r.reply_at)}</span>}
          <p>{r.reply}</p>
        </div>
      )}
      {children}
      {actions && <div className="row mp-review-actions">{actions}</div>}
    </article>
  );
}

/** A 1 to 5 choice drawn as stars, built from real radio buttons so it works with a keyboard and a screen reader. */
export function StarInput({ legend, value, onChange, optional }: { legend: string; value: number | null; onChange: (v: number | null) => void; optional?: boolean }) {
  const name = useId();
  return (
    <fieldset className="mp-star-input">
      <legend>{legend}{optional && <span className="label"> (optional)</span>}</legend>
      <div className="mp-star-row">
        {[1, 2, 3, 4, 5].map((n) => (
          <label key={n} className={"mp-star-pick" + (value !== null && n <= value ? " on" : "")}>
            <input type="radio" className="sr" name={name} value={n} checked={value === n} onChange={() => onChange(n)} />
            <svg width={28} height={28} viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d={STAR} /></svg>
            <span className="sr">{plural(n, "star")}</span>
          </label>
        ))}
        {value !== null && <span className="label num mp-star-value">{value} out of 5</span>}
        {optional && value !== null && <button type="button" className="btn ghost sm" onClick={() => onChange(null)}>Clear</button>}
      </div>
    </fieldset>
  );
}
