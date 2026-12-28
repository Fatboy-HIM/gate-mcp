import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Review } from "./Review";
import { resetWidth, setWidth } from "./test-width";
import type { ReviewItem } from "./types";

const item = (id: string, type: ReviewItem["type"], tx: number | null, stake: string | null, description: string, severity: ReviewItem["severity"] = "WARN"): ReviewItem => ({
  id, type, severity, tx, stake, when: "2026-11-08", title: "Title for " + id, description,
});
const items = [
  item("sale:1", "sale", 1, "546000.00", "P2P sale BY-3310", "BLOCK"),
  item("debit:3", "debit", 3, "75000.00", "POS purchase Lekki"),
  item("rules", "rules", null, null, ""),
];

function mockApi(batch: unknown = { categorised: 1 }) {
  const calls: { url: string; body?: string }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url, body: init?.body as string | undefined });
    const data = url.endsWith("/review/") ? { items, total_stake_ngn: "621000.00" } : url.endsWith("/debit-suggestions/") ? [] : batch;
    return new Response(JSON.stringify(data), { status: 200 });
  }));
  return calls;
}

// The open item lives in the address (#review/<item>), so each test starts with none open.
beforeEach(() => history.replaceState(null, "", "#review"));
afterEach(() => vi.unstubAllGlobals());

/** Two panes (the default when the window size cannot be read): open an item by choosing it in the queue. */
const openSale = () => userEvent.click(screen.getByText("P2P sale BY-3310", { selector: ".what" }));

describe("Review", () => {
  it("shows the total, plain dates and the reason a sale is flagged", async () => {
    mockApi();
    render(<Review ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    expect(await screen.findByText("₦621,000")).toBeInTheDocument();
    expect(screen.getAllByText("8 Nov 2026").length).toBeGreaterThan(0);
    await openSale();
    expect(screen.getByText(/has no bank payment linked to it/)).toBeInTheDocument();
    expect(screen.getByText(/3 items open, 1 blocking the pack/)).toBeInTheDocument();
  });

  it("uses the same verb in the button and the toast when marking a debit", async () => {
    const calls = mockApi({ categorised: 1 });
    const toast = vi.fn();
    render(<Review ws={1} role="owner" toast={toast} onChanged={() => {}} />);
    await screen.findByText("₦621,000");
    await userEvent.click(screen.getByText("POS purchase Lekki", { selector: ".what" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Mark as business expense" }).at(-1)!);
    await waitFor(() => expect(toast).toHaveBeenCalledWith("Marked 1 debit as business expense."));
    expect(JSON.parse(calls.find((c) => c.url.endsWith("/batch/"))!.body!)).toMatchObject({ action: "categorise", ids: [3] });
  });

  it("tells the owner what to do when no exact match is found", async () => {
    mockApi({ linked: 0, left_for_review: [1], unknown_ids: [] });
    const toast = vi.fn();
    render(<Review ws={1} role="owner" toast={toast} onChanged={() => {}} />);
    await screen.findByText("₦621,000");
    await openSale();
    await userEvent.click(screen.getByRole("button", { name: "Link exact match" }));
    await waitFor(() => expect(toast).toHaveBeenCalledWith("No exact match found. The sale stays in the queue for you to check."));
  });

  it("gives the accountant no actions and says why", async () => {
    mockApi();
    render(<Review ws={1} role="accountant" toast={() => {}} onChanged={() => {}} />);
    await screen.findByText("₦621,000");
    await openSale();
    expect(screen.queryByRole("button", { name: "Link exact match" })).toBeNull();
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(screen.getByText(/The account owner links and categorises items/)).toBeInTheDocument();
  });

  it("filters the queue to blocking items", async () => {
    mockApi();
    render(<Review ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    await screen.findByText("₦621,000");
    await userEvent.click(screen.getByRole("button", { name: /^Blocks pack/ }));
    expect(screen.queryByText("POS purchase Lekki")).toBeNull();
  });

  it("sends a withholding item to the Year end page, and gives a gift with no cost its own advice", async () => {
    const wht = { ...item("wht:tx5", "wht", 5, "9100.00", "Add the platform's receipt for the 1% withheld."), title: "Withholding with no receipt" };
    const gift = { ...item("detail:11", "detail", 11, null, "A gift you received needs its dollar cost.", "BLOCK"), title: "Gift needs its cost" };
    vi.stubGlobal("fetch", vi.fn(async (url: string) => new Response(JSON.stringify(url.endsWith("/review/") ? { items: [wht, gift], total_stake_ngn: "9100.00" } : []), { status: 200 })));
    render(<Review ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    await userEvent.click(await screen.findByRole("button", { name: /Withholding with no receipt/ }));
    expect(screen.getByRole("link", { name: "Add the receipt on Year end" })).toHaveAttribute("href", "#yearend");
    expect(screen.getByText(/credited against your year's tax only when you hold its receipt/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Gift needs its cost/ }));
    expect(screen.getByText(/A gift you received needs its cost in dollars: what the giver last paid/)).toBeInTheDocument();
  });
});

describe("Review as list-detail", () => {
  it("shows a placeholder in the detail pane until an item is chosen, when both panes fit", async () => {
    mockApi();
    render(<Review ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    expect(await screen.findByRole("heading", { name: "No item open" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Open the first item that blocks the pack" }));
    expect(screen.getByRole("heading", { level: 2, name: "P2P sale BY-3310" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /P2P sale BY-3310/, current: true })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Back to the queue" })).toBeNull();
  });

  it("on a phone shows the queue or one item, with a Back button that returns to the same place in the queue", async () => {
    setWidth(390);
    try {
      mockApi();
      render(<Review ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
      await screen.findByText("₦621,000");
      expect(screen.queryByRole("heading", { name: "No item open" })).toBeNull();
      const itemButton = () => screen.getByText("POS purchase Lekki", { selector: ".what" }).closest("button")!;
      const row = itemButton();
      expect(row).not.toHaveAttribute("aria-current");
      await userEvent.click(row);
      const heading = screen.getByRole("heading", { level: 2, name: "POS purchase Lekki" });
      expect(heading).toHaveFocus();
      expect(screen.queryByRole("list", { name: "Items to review" })).toBeNull();
      expect(screen.getByText("Item 2 of 3")).toBeInTheDocument();
      expect(location.hash).toBe("#review/debit%3A3");
      await userEvent.click(screen.getByRole("button", { name: "Back to the queue" }));
      expect(await screen.findByRole("list", { name: "Items to review" })).toBeInTheDocument();
      await waitFor(() => expect(itemButton()).toHaveFocus());
      await waitFor(() => expect(location.hash).toBe("#review"));
    } finally {
      resetWidth();
    }
  });
});
