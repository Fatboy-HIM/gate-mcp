import { naira } from "./money";
import type { Profile } from "./types";
import { formatDate, plural } from "./ui";

/*
 * The accountant marketplace: the shapes the server sends (app/backend/marketplace/views.py) and the small rules for
 * showing them, kept apart from the screens so they can be tested on their own.
 */

export interface Coded { code: string; label: string }
export interface MarketOptions {
  services: Coded[];
  client_types: Coded[];
  languages: Coded[];
  states: { code: string; name: string }[];
  bodies: { code: string; label: string; titles: string[] }[];
  rules: { min_requests_for_response_time: number; min_reviews_for_rating: number; request_days: number; inactive_days: number; review_window_days: number };
}

export interface Firm {
  id: number; name: string; state: string; state_name: string; city: string; website: string; about: string;
  frc_listed: boolean; frc_checked_at: string | null;
}

export type Availability = "available" | "few_slots" | "booked" | "away" | "inactive";

export interface PublicCredential { id: number; body: string; body_name: string; title: string; year_admitted: number | null; checked_at: string | null }
export interface ResponseStats { requests: number; median_hours: number | null; within_48h_pct: number | null; label: string }
export interface RatingStats { count: number; average: number | null; communication: number | null; expertise: number | null; value: number | null }

export interface AdvisorCardData {
  id: number; display_name: string; headline: string; firm: Firm | null;
  state: string; state_name: string; remote: boolean; years_experience: number; languages: string[];
  services: Coded[]; client_types: Coded[];
  fee_from_ngn: number | null; fee_to_ngn: number | null;
  status: Availability; status_label: string; activity: "Active today" | "Active this week" | null;
  response: ResponseStats; rating: RatingStats; credentials: PublicCredential[]; why: string[];
}

export interface Review {
  id: number; rating: number; communication: number | null; expertise: number | null; value: number | null;
  comment: string; author_name: string; service_label: string; verified_booking: true; created_at: string;
  reply: string; reply_at: string | null;
}

export interface AdvisorDetail extends AdvisorCardData {
  bio: string;
  reviews: Review[];
  colleagues: { id: number; display_name: string; headline: string }[];
}

export interface SearchResult { count: number; results: AdvisorCardData[]; ranking_note: string }

export type EngagementStatus = "requested" | "accepted" | "declined" | "withdrawn" | "expired" | "completed";
interface EngagementBase {
  id: number; service: string; service_label: string; status: EngagementStatus; status_label: string; message: string;
  access_ends: string | null; created_at: string; expires_at: string; responded_at: string | null; completed_at: string | null; decline_reason: string;
}
export interface Engagement extends EngagementBase {
  advisor: { id: number; display_name: string; firm: string };
  review: Review | null;
  can_review: boolean;
}
export interface IncomingRequest extends EngagementBase {
  client: { workspace: number; name: string; requested_by: string; profile: string };
}

export type CredentialStatus = "pending" | "verified" | "rejected";
export interface OwnCredential extends PublicCredential { member_number: string; status: CredentialStatus; status_label: string; check_note: string }

export interface MyProfile extends AdvisorCardData {
  bio: string; published: boolean; publish_consent_at: string | null; listed: boolean;
  capacity: number; open_clients: number; away: boolean; away_until: string | null; show_activity: boolean;
  services_chosen: string[]; client_types_chosen: string[]; languages_chosen: string[];
  all_credentials: OwnCredential[]; firm_id: number | null;
  held_back: { code: string; label: string; reason: string }[];
}

/** What the search asks for. Empty strings mean "any". */
export interface Query {
  service: string; client_type: string; state: string;
  /** "either": online or in person; "in_person": only people based in the chosen state; "online": only people who work remotely. */
  how: "either" | "in_person" | "online";
  language: string; max_fee: string; q: string;
}
export const NO_QUERY: Query = { service: "", client_type: "", state: "", how: "either", language: "", max_fee: "", q: "" };

/** The address of the search for a query. Pure, so the mapping can be tested. */
export function searchPath(q: Query): string {
  const p = new URLSearchParams();
  if (q.service) p.set("service", q.service);
  if (q.client_type) p.set("client_type", q.client_type);
  if (q.state) p.set("state", q.state);
  if (q.how === "online") p.set("remote", "1");
  else if (q.how === "in_person" && q.state) p.set("remote", "0");
  if (q.language) p.set("language", q.language);
  const fee = q.max_fee.replace(/[₦,\s]/g, "");
  if (/^\d+$/.test(fee)) p.set("max_fee", fee);
  if (q.q.trim()) p.set("q", q.q.trim());
  const s = p.toString();
  return "/marketplace/advisors/" + (s ? "?" + s : "");
}

/** How many of the optional filters are set, for the badge on the Filters button. */
export const filterCount = (q: Query) =>
  [q.service, q.client_type, q.state, q.language, q.max_fee.trim()].filter(Boolean).length + (q.how !== "either" ? 1 : 0);

/** The workspace's "who are these books for" answer, as the marketplace's nearest kind of client. */
export function clientTypeFor(p: Profile | undefined): string {
  switch (p) {
    case "personal": case "freelancer": case "trader": case "business": return p;
    case "multicurrency": return "business";
    default: return "";
  }
}

/** "FCA · ICAN". A body that awards no title (an accredited tax agent) shows the body's name instead. */
export function credentialTitle(c: { body: string; body_name: string; title: string }): string {
  if (!c.title) return c.body_name;
  return `${c.title} · ${c.body === "OTHER" ? c.body_name : c.body}`;
}

/** "₦150,000 to ₦400,000", "From ₦150,000", "Up to ₦400,000", or that the fee is agreed directly. */
export function feeRange(from: number | null, to: number | null): string {
  const n = (v: number) => naira(String(Math.round(v)), 0);
  if (from !== null && to !== null) return from === to ? n(from) : `${n(from)} to ${n(to)}`;
  if (from !== null) return `From ${n(from)}`;
  if (to !== null) return `Up to ${n(to)}`;
  return "Fee agreed with you";
}

/** Colour of the availability pill. Always shown with its words, never colour alone. */
export function statusTone(s: Availability): "ok" | "warn" | "mute" {
  return s === "available" ? "ok" : s === "few_slots" ? "warn" : "mute";
}

/** Whether a new request can be sent. Booked and away profiles show, but cannot be asked. */
export const canBeAsked = (s: Availability) => s === "available" || s === "few_slots";

/** The rating in words: an average only from the minimum number of reviews, otherwise why there is none. */
export function ratingText(r: RatingStats, min: number): string {
  if (r.average !== null) return `Rated ${r.average.toFixed(1)} out of 5 from ${plural(r.count, "review")}`;
  if (r.count === 0) return "No reviews yet";
  return `${plural(r.count, "review")}, rating shows after ${min}`;
}

/** Where they work: "Lagos, also works online", "Works online", or "Lagos". */
export function whereText(a: { state_name: string; remote: boolean }): string {
  if (a.state_name && a.remote) return `${a.state_name}, also works online`;
  if (a.state_name) return a.state_name;
  return a.remote ? "Works online" : "Location not given";
}

/** "6.5 hours", "45 minutes", "2 days". */
export function hoursText(h: number): string {
  if (h < 1) return plural(Math.max(1, Math.round(h * 60)), "minute");
  if (h < 48) return plural(Number.isInteger(h) ? h : Number(h.toFixed(1)), "hour");
  return plural(Math.round(h / 24), "day");
}

export function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  const first = words[0]?.[0] ?? "";
  const last = words.length > 1 ? words[words.length - 1]?.[0] ?? "" : "";
  return (first + last).toUpperCase() || "?";
}

/** A date six months from today, as YYYY-MM-DD in local time. */
export function sixMonthsFrom(today: Date = new Date()): string {
  const d = new Date(today.getFullYear(), today.getMonth() + 6, today.getDate());
  if (d.getDate() !== today.getDate()) d.setDate(0); // 31 August plus six months is the last day of February
  return isoDay(d);
}

export function isoDay(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function addDays(days: number, from: Date = new Date()): string {
  return isoDay(new Date(from.getFullYear(), from.getMonth(), from.getDate() + days));
}

export const ENGAGEMENT_TONE: Record<EngagementStatus, "ok" | "warn" | "mute" | "info" | "gold"> = {
  requested: "info", accepted: "ok", completed: "gold", declined: "mute", withdrawn: "mute", expired: "mute",
};

/** The client's plain words for where a request stands. */
export function engagementNote(e: Engagement): string {
  const who = e.advisor.display_name;
  switch (e.status) {
    case "requested": return `Waiting for ${who} to answer. The request closes on ${formatDate(e.expires_at)} if they do not.`;
    case "accepted": return `${who} is working on your books${e.access_ends ? ` and has access until ${formatDate(e.access_ends)}` : ""}.`;
    case "declined": return `${who} could not take this on${e.decline_reason ? `: ${e.decline_reason}` : "."}`;
    case "withdrawn": return "You withdrew this request.";
    case "expired": return `${who} did not answer in time, so the request closed. Nothing was shared.`;
    case "completed": return `Finished on ${formatDate(e.completed_at)}.`;
  }
}
