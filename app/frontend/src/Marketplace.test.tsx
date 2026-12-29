import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Marketplace } from "./Marketplace";
import {
  canBeAsked, clientTypeFor, credentialTitle, feeRange, NO_QUERY, ratingText, searchPath, sixMonthsFrom,
  type AdvisorCardData, type AdvisorDetail,
} from "./marketplace";
import { card, OPTIONS } from "./test-marketplace";

const ADVISORS = [
  card(),
  card({ id: 2, display_name: "Emeka Obi", firm: null, status: "few_slots", status_label: "Few slots left", activity: null, fee_from_ngn: 80000, fee_to_ngn: null,
    rating: { count: 2, average: null, communication: null, expertise: null, value: null }, why: ["A few slots left"],
    credentials: [{ id: 4, body: "TAX_AGENT", body_name: "Accredited tax agent", title: "", year_admitted: null, checked_at: "2026-12-01T09:00:00Z" }] }),
  card({ id: 3, display_name: "Tola Ade", status: "booked", status_label: "Booked to capacity", fee_from_ngn: null, fee_to_ngn: null,
    rating: { count: 0, average: null, communication: null, expertise: null, value: null }, why: [],
    response: { requests: 1, median_hours: null, within_48h_pct: null, label: "Not enough requests yet" } }),
];

const detail = (a: AdvisorCardData): AdvisorDetail => ({ ...a, bio: "I keep books for creative freelancers.", reviews: [], colleagues: [] });

function serve() {
  const calls: { method: string; url: string; body?: Record<string, unknown> }[] = [];
  const requests: unknown[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) as Record<string, unknown> : undefined;
    calls.push({ method, url, body });
    const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status });
    if (url === "/api/marketplace/options/") return json(OPTIONS);
    if (url.startsWith("/api/marketplace/advisors/?") || url === "/api/marketplace/advisors/") {
      return json({ count: ADVISORS.length, results: ADVISORS, ranking_note: "Ranked by fit with what you asked for. Nobody pays for a higher place." });
    }
    const one = /^\/api\/marketplace\/advisors\/(\d+)\/$/.exec(url);
    if (one) return json(detail(ADVISORS.find((a) => a.id === Number(one[1]))!));
    if (url === "/api/workspaces/1/marketplace/requests/" && method === "POST") {
      const row = {
        id: 50, service: body!.service, service_label: "Bookkeeping and monthly accounts", status: "requested", status_label: "Waiting for the accountant",
        message: body!.message, access_ends: body!.access_ends, created_at: "2026-12-29T10:00:00Z", expires_at: "2027-01-05T10:00:00Z",
        responded_at: null, completed_at: null, decline_reason: "", advisor: { id: 1, display_name: "Ngozi Okafor", firm: "Okafor and Partners" }, review: null, can_review: false,
      };
      requests.unshift(row);
      return json(row, 201);
    }
    if (url === "/api/workspaces/1/marketplace/requests/") return json(requests);
    return json({});
  }));
  return calls;
}

beforeEach(() => { location.hash = "#accountants"; });
afterEach(() => { vi.unstubAllGlobals(); location.hash = ""; });

describe("marketplace rules", () => {
  it("builds the search address from what was asked", () => {
    expect(searchPath(NO_QUERY)).toBe("/marketplace/advisors/");
    expect(searchPath({ ...NO_QUERY, service: "bookkeeping", client_type: "business", state: "LA", how: "in_person", max_fee: "200,000" }))
      .toBe("/marketplace/advisors/?service=bookkeeping&client_type=business&state=LA&remote=0&max_fee=200000");
    expect(searchPath({ ...NO_QUERY, how: "online", q: " okafor " })).toBe("/marketplace/advisors/?remote=1&q=okafor");
    // "In person" means nothing without a state, so it is not sent.
    expect(searchPath({ ...NO_QUERY, how: "in_person" })).toBe("/marketplace/advisors/");
  });

  it("shows an average only from three reviews, and says why otherwise", () => {
    const r = (count: number, average: number | null) => ratingText({ count, average, communication: null, expertise: null, value: null }, 3);
    expect(r(0, null)).toBe("No reviews yet");
    expect(r(2, null)).toBe("2 reviews, rating shows after 3");
    expect(r(12, 4.6)).toBe("Rated 4.6 out of 5 from 12 reviews");
  });

  it("formats fees, titles and the default client type", () => {
    expect(feeRange(150000, 400000)).toBe("₦150,000 to ₦400,000");
    expect(feeRange(80000, null)).toBe("From ₦80,000");
    expect(feeRange(null, null)).toBe("Fee agreed with you");
    expect(credentialTitle({ body: "ICAN", body_name: "Institute of Chartered Accountants of Nigeria", title: "FCA" })).toBe("FCA · ICAN");
    expect(credentialTitle({ body: "TAX_AGENT", body_name: "Accredited tax agent", title: "" })).toBe("Accredited tax agent");
    expect(clientTypeFor("multicurrency")).toBe("business");
    expect(clientTypeFor("")).toBe("");
    expect(canBeAsked("booked")).toBe(false);
    expect(canBeAsked("few_slots")).toBe(true);
  });

  it("defaults access to six months, keeping to the end of a short month", () => {
    expect(sixMonthsFrom(new Date(2026, 11, 29))).toBe("2027-06-29");
    expect(sixMonthsFrom(new Date(2026, 7, 31))).toBe("2027-02-28");
  });
});

describe("Find an accountant", () => {
  it("asks what is needed, then lists matches with their availability, checked titles, fees and ratings", async () => {
    const calls = serve();
    render(<Marketplace ws={1} role="owner" profile="freelancer" toast={() => {}} />);
    expect(await screen.findByRole("heading", { name: "Find the right accountant" })).toBeInTheDocument();
    expect(screen.getByLabelText("Who is this for?")).toHaveValue("freelancer");
    await userEvent.click(screen.getByRole("radio", { name: "Bookkeeping and monthly accounts" }));
    await userEvent.click(screen.getByRole("button", { name: "Show accountants" }));

    const list = await screen.findByRole("list", { name: "Accountants" });
    expect(calls.some((c) => c.url === "/api/marketplace/advisors/?service=bookkeeping&client_type=freelancer")).toBe(true);
    const ngozi = within(list).getByRole("button", { name: /Ngozi Okafor/ });
    expect(within(ngozi).getByText("Available for booking")).toHaveClass("mp-status", "ok");
    expect(within(ngozi).getByText("FCA · ICAN")).toBeInTheDocument();
    expect(within(ngozi).getByText("4.6")).toBeInTheDocument();
    expect(within(ngozi).getByText("Rated 4.6 out of 5 from 12 reviews")).toBeInTheDocument();
    expect(within(ngozi).getByText("₦150,000 to ₦400,000")).toBeInTheDocument();
    expect(within(ngozi).getByText("Usually replies within a day")).toBeInTheDocument();
    expect(within(ngozi).getByText("Taking new clients")).toBeInTheDocument();
    expect(within(ngozi).getByText("Active today")).toBeInTheDocument();

    const emeka = within(list).getByRole("button", { name: /Emeka Obi/ });
    expect(within(emeka).getByText("Few slots left")).toHaveClass("mp-status", "warn");
    expect(within(emeka).getByText("2 reviews, rating shows after 3")).toBeInTheDocument();
    expect(within(emeka).queryByText(/out of 5/)).toBeNull();
    expect(within(emeka).getByText("Accredited tax agent")).toBeInTheDocument();
    expect(within(emeka).getByText("Works independently")).toBeInTheDocument();

    const tola = within(list).getByRole("button", { name: /Tola Ade/ });
    expect(within(tola).getByText("Booked to capacity")).toHaveClass("mp-status", "mute");
    expect(within(tola).getByText("No reviews yet")).toBeInTheDocument();
    expect(within(tola).getByText("Fee agreed with you")).toBeInTheDocument();

    expect(screen.getByText(/Nobody pays for a higher place/)).toBeInTheDocument();
  });

  it("shows a full profile, and a booked accountant cannot be asked", async () => {
    serve();
    location.hash = "#accountants/3";
    render(<Marketplace ws={1} role="owner" profile="freelancer" toast={() => {}} />);
    const profile = await screen.findByRole("region", { name: "Tola Ade" });
    const ask = within(profile).getByRole("button", { name: "Ask for help" });
    expect(ask).toBeDisabled();
    expect(within(profile).getByText(/booked to capacity, so they cannot take a new client right now/)).toBeInTheDocument();
    expect(within(profile).getByText("On the FRC audit register")).toBeInTheDocument();
    expect(within(profile).getByText("Checked by Cee Ledger on 3 Dec 2026")).toBeInTheDocument();
    expect(within(profile).getByText("Not enough requests yet")).toBeInTheDocument();
  });

  it("shows reply time from enough requests and the rating parts", async () => {
    serve();
    location.hash = "#accountants/1";
    render(<Marketplace ws={1} role="owner" toast={() => {}} />);
    const profile = await screen.findByRole("region", { name: "Ngozi Okafor" });
    expect(within(profile).getByRole("button", { name: "Ask for help" })).toBeEnabled();
    expect(within(profile).getByText("6.5 hours")).toBeInTheDocument();
    expect(within(profile).getByText("86%")).toBeInTheDocument();
    expect(within(profile).getByText("Based on 14 requests in the last 90 days. A request nobody answers counts as the full wait.")).toBeInTheDocument();
    expect(within(profile).getByText("Communication")).toBeInTheDocument();
    expect(within(profile).getByText("4.8")).toBeInTheDocument();
  });

  it("will not send a request until the client ticks the agreement themselves, then lists it", async () => {
    const calls = serve();
    const toast = vi.fn();
    location.hash = "#accountants/1";
    render(<Marketplace ws={1} role="owner" profile="freelancer" toast={toast} />);
    const profile = await screen.findByRole("region", { name: "Ngozi Okafor" });
    await userEvent.click(within(profile).getByRole("button", { name: "Ask for help" }));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("You agree the fee with Ngozi Okafor directly. Cee Ledger does not take payments or a cut.")).toBeInTheDocument();
    const send = within(dialog).getByRole("button", { name: "Send request" });
    const consent = within(dialog).getByRole("checkbox", { name: /If Ngozi Okafor accepts, they can see and work on these books until/ });
    expect(consent).not.toBeChecked();
    expect(send).toBeDisabled();
    await userEvent.click(within(dialog).getByRole("radio", { name: "Bookkeeping and monthly accounts" }));
    expect(send).toBeDisabled();
    await userEvent.type(within(dialog).getByLabelText("Message"), "Monthly books for my design studio.");
    await userEvent.click(consent);
    expect(send).toBeEnabled();
    await userEvent.click(send);

    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    const post = calls.find((c) => c.method === "POST")!;
    expect(post.url).toBe("/api/workspaces/1/marketplace/requests/");
    expect(post.body).toEqual({ advisor: 1, service: "bookkeeping", message: "Monthly books for my design studio.", share_consent: true, access_ends: sixMonthsFrom() });
    expect(toast).toHaveBeenCalledWith("Request sent to Ngozi Okafor. Their answer will show in Your requests.");
    const mine = await screen.findByRole("list", { name: "Your requests" });
    expect(within(mine).getByText("Waiting for the accountant")).toBeInTheDocument();
    expect(within(mine).getByRole("button", { name: "Withdraw request" })).toBeInTheDocument();
  });

  it("does not offer requests on books the person only works on as an accountant", async () => {
    serve();
    location.hash = "#accountants/1";
    render(<Marketplace ws={1} role="accountant" toast={() => {}} />);
    const profile = await screen.findByRole("region", { name: "Ngozi Okafor" });
    expect(within(profile).getByRole("button", { name: "Ask for help" })).toBeDisabled();
    expect(within(profile).getByText(/Only the owner of these books can ask an accountant for help/)).toBeInTheDocument();
  });
});
