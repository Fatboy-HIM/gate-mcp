import type { AdvisorCardData, MarketOptions } from "./marketplace";

/** Marketplace answers in the shapes app/backend/marketplace/views.py sends, for tests. Override any part. */
export const OPTIONS: MarketOptions = {
  services: [
    { code: "bookkeeping", label: "Bookkeeping and monthly accounts" },
    { code: "tax_advice", label: "Tax advice and planning" },
    { code: "tax_filing", label: "Prepare and file my tax return" },
  ],
  client_types: [{ code: "freelancer", label: "Freelancer or remote worker" }, { code: "business", label: "Small business" }],
  languages: [{ code: "en", label: "English" }, { code: "yo", label: "Yoruba" }],
  states: [{ code: "LA", name: "Lagos" }, { code: "FC", name: "Federal Capital Territory" }],
  bodies: [
    { code: "ICAN", label: "Institute of Chartered Accountants of Nigeria", titles: ["ACA", "FCA"] },
    { code: "CITN", label: "Chartered Institute of Taxation of Nigeria", titles: ["ACTI", "FCTI"] },
    { code: "TAX_AGENT", label: "Accredited tax agent", titles: [""] },
  ],
  rules: { min_requests_for_response_time: 5, min_reviews_for_rating: 3, request_days: 7, inactive_days: 30, review_window_days: 90 },
};

export function card(over: Partial<AdvisorCardData> = {}): AdvisorCardData {
  return {
    id: 1, display_name: "Ngozi Okafor", headline: "Bookkeeping and tax for freelancers", state: "LA", state_name: "Lagos", remote: true,
    years_experience: 12, languages: ["English", "Yoruba"],
    firm: { id: 9, name: "Okafor and Partners", state: "LA", state_name: "Lagos", city: "Ikeja", website: "", about: "", frc_listed: true, frc_checked_at: "2026-11-02T10:00:00Z" },
    services: [{ code: "bookkeeping", label: "Bookkeeping and monthly accounts" }, { code: "tax_advice", label: "Tax advice and planning" }],
    client_types: [{ code: "freelancer", label: "Freelancer or remote worker" }],
    fee_from_ngn: 150000, fee_to_ngn: 400000, status: "available", status_label: "Available for booking", activity: "Active today",
    response: { requests: 14, median_hours: 6.5, within_48h_pct: 86, label: "Usually replies within a day" },
    rating: { count: 12, average: 4.6, communication: 4.8, expertise: 4.7, value: 4.2 },
    credentials: [{ id: 3, body: "ICAN", body_name: "Institute of Chartered Accountants of Nigeria", title: "FCA", year_admitted: 2011, checked_at: "2026-12-03T09:00:00Z" }],
    why: ["Offers bookkeeping and monthly accounts", "Taking new clients"],
    ...over,
  };
}
