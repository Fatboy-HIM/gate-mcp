import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MarketplaceProfile } from "./MarketplaceProfile";
import type { MyProfile } from "./marketplace";
import { card, OPTIONS } from "./test-marketplace";

function mine(over: Partial<MyProfile> = {}): MyProfile {
  return {
    ...card({ id: 21, display_name: "Ifeoma Nwosu", status: "available", status_label: "Available for booking" }),
    bio: "", published: false, publish_consent_at: null, listed: false,
    capacity: 5, open_clients: 1, away: false, away_until: null, show_activity: true,
    services_chosen: ["bookkeeping", "tax_filing"], client_types_chosen: ["freelancer"], languages_chosen: ["en"],
    all_credentials: [
      { id: 1, body: "ICAN", body_name: "Institute of Chartered Accountants of Nigeria", title: "FCA", year_admitted: 2011, checked_at: "2026-12-03T09:00:00Z",
        member_number: "FCA-01234", status: "verified", status_label: "Checked", check_note: "ICAN members' register" },
      { id: 2, body: "CITN", body_name: "Chartered Institute of Taxation of Nigeria", title: "ACTI", year_admitted: null, checked_at: null,
        member_number: "CITN-777", status: "pending", status_label: "Waiting for a check", check_note: "" },
      { id: 3, body: "ANAN", body_name: "Association of National Accountants of Nigeria", title: "CNA", year_admitted: null, checked_at: "2026-12-10T09:00:00Z",
        member_number: "ANAN-55", status: "rejected", status_label: "Could not be confirmed", check_note: "The number is not on the ANAN register." },
    ],
    firm_id: 9,
    held_back: [{ code: "tax_filing", label: "Prepare and file my tax return", reason: "Shown once a CITN membership or tax agent accreditation is checked." }],
    ...over,
  };
}

function serve(profile: MyProfile | null) {
  const sent: { method: string; url: string; body?: Record<string, unknown> }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status });
    if (method !== "GET") {
      sent.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) as Record<string, unknown> : undefined });
      if (url === "/api/marketplace/me/publish/") return json({ profile: mine({ published: true, listed: true, publish_consent_at: "2026-12-29T10:00:00Z" }) });
      return json({ profile });
    }
    if (url === "/api/marketplace/options/") return json(OPTIONS);
    if (url === "/api/marketplace/me/") return json({ profile });
    if (url === "/api/marketplace/me/requests/") return json([]);
    if (url.startsWith("/api/marketplace/advisors/")) return json({ ...profile, reviews: [], colleagues: [] });
    return json({});
  }));
  return sent;
}

afterEach(() => vi.unstubAllGlobals());

describe("For accountants", () => {
  it("publishes only after the accountant ticks the agreement", async () => {
    const sent = serve(mine());
    const toast = vi.fn();
    render(<MarketplaceProfile toast={toast} onWorkspacesChanged={() => {}} />);
    expect(await screen.findByText("Not published")).toBeInTheDocument();
    const publish = screen.getByRole("button", { name: "Publish my profile" });
    const consent = screen.getByRole("checkbox", { name: /Show my profile, firm and checked qualifications to people looking for an accountant on Cee Ledger/ });
    expect(consent).not.toBeChecked();
    expect(publish).toBeDisabled();
    await userEvent.click(consent);
    expect(publish).toBeEnabled();
    await userEvent.click(publish);
    await waitFor(() => expect(sent[0]).toEqual({ method: "POST", url: "/api/marketplace/me/publish/", body: { consent: true } }));
    expect(await screen.findByText("Listed")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Hide my profile" })).toBeInTheDocument();
    expect(toast).toHaveBeenCalledWith("Your profile is published. People looking for an accountant can find you now.");
  });

  it("shows each qualification's check in words", async () => {
    serve(mine());
    render(<MarketplaceProfile toast={() => {}} onWorkspacesChanged={() => {}} />);
    await userEvent.click(await screen.findByRole("tab", { name: "Qualifications" }));
    const list = screen.getByRole("list", { name: "Your qualifications" });
    const items = within(list).getAllByRole("listitem");
    expect(within(items[0]!).getByText("Checked")).toHaveClass("chip", "ok");
    expect(within(items[0]!).getByText(/Checked on 3 Dec 2026/)).toBeInTheDocument();
    expect(within(items[1]!).getByText("Waiting for a check")).toHaveClass("chip", "info");
    expect(within(items[2]!).getByText("Could not be confirmed")).toHaveClass("chip", "bad");
    expect(within(items[2]!).getByText("What we found: The number is not on the ANAN register.")).toBeInTheDocument();
  });

  it("offers only the titles the chosen body awards", async () => {
    serve(mine());
    render(<MarketplaceProfile toast={() => {}} onWorkspacesChanged={() => {}} />);
    await userEvent.click(await screen.findByRole("tab", { name: "Qualifications" }));
    const form = screen.getByRole("form", { name: "Add a qualification" });
    await userEvent.selectOptions(within(form).getByLabelText("Professional body"), "CITN");
    const titles = within(within(form).getByLabelText("Title")).getAllByRole("option").map((o) => o.textContent);
    expect(titles).toEqual(["Choose your title", "ACTI", "FCTI"]);
    await userEvent.selectOptions(within(form).getByLabelText("Professional body"), "TAX_AGENT");
    expect(within(form).queryByLabelText("Title")).toBeNull();
  });

  it("says why a chosen service is held back, and shows places taken", async () => {
    serve(mine());
    render(<MarketplaceProfile toast={() => {}} onWorkspacesChanged={() => {}} />);
    expect(await screen.findByText("Not shown yet. Shown once a CITN membership or tax agent accreditation is checked.")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "1 of 5 places taken" })).toBeInTheDocument();
  });

  it("starts a new profile from nothing, and needs a name", async () => {
    serve(null);
    render(<MarketplaceProfile toast={() => {}} onWorkspacesChanged={() => {}} />);
    expect(await screen.findByRole("heading", { name: "List your practice on Cee Ledger" })).toBeInTheDocument();
    const create = screen.getByRole("button", { name: "Create my profile" });
    expect(create).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Your name as clients see it"), "Ifeoma Nwosu");
    expect(create).toBeEnabled();
  });
});
